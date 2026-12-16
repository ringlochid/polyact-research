// The runner: one thread's wrapper around pi's loop function (harness_design.md 3.4).
// It replaces pi's `Agent` and `AgentSession`: the thread file is the only copy of the history,
// and every request's context is rendered from it. The single agent, a thread and the scheduler
// are three uses of it.

import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import {
	type AgentContext,
	type AgentEvent,
	type AgentLoopConfig,
	type AgentMessage,
	type AgentTool,
	runAgentLoopContinue,
	type StreamFn,
	type ThinkingLevel,
} from "@earendil-works/pi-agent-core";
import {
	type Api,
	type AssistantMessage,
	contentText,
	isContextOverflow,
	type Model,
	retryDelayMs,
} from "@earendil-works/pi-ai";
import { isRetryableAssistantError } from "@earendil-works/pi-ai/compat";
import { sleep } from "../../../utils/sleep.ts";
import { convertToLlm } from "../../messages.ts";
import { type EndedThinking, outputFilePath, renderThreadContext, steerText } from "../render/thread-context.ts";
import { tokensOfChars } from "../render/token-estimate.ts";
import type { ProcessDir } from "../store/process-dir.ts";
import type { NodeOutcome, SteerSource, StopReason, ThreadFile, ThreadItem } from "../store/thread-file.ts";
import { promptTokens, recordUsage } from "../store/usage-log.ts";

/** Model request settings, the same for every call of a runner. */
export interface RequestSettings {
	/** "off" has no place here: a request without reasoning carries no setting at all. */
	reasoning: Exclude<ThinkingLevel, "off">;
	maxTokens: number;
	/** The provider's cache key: the threads of a process share one, its scheduler has another (command.ts). */
	sessionId: string;
	/** True sends the whole context every time instead of continuing a server-side response. */
	disableContinuation: boolean;
	/** A call that receives nothing for this long is ended as failed, and retried like any transient error. */
	timeoutMs: number;
	/** Changes the provider's request just before it is sent: cache markers where the provider needs them (model-setup.ts). */
	onPayload?: (payload: unknown) => unknown;
}

/** Retry budget for transient model errors in a row; pi's `settings.retry` shape. */
export interface RetrySettings {
	maxRetries: number;
	baseDelayMs: number;
	maxAgentDelayMs: number;
}

/** Hard limits of one node. */
export interface RunnerLimits {
	maxTurns: number;
	maxDurationMs: number;
}

export interface RunnerOptions {
	thread: ThreadFile;
	dir: ProcessDir;
	model: Model<Api>;
	streamFn: StreamFn;
	tools: AgentTool<any>[];
	request: RequestSettings;
	retry: RetrySettings;
	limits: RunnerLimits;
	/** The window setting: a request whose context is larger is not sent, and the node fails. */
	windowTokens: number;
	/** Whether the thinking of the thread's ended nodes stays in its context. */
	endedThinking: EndedThinking;
	/** Tokens the thread's context held when an earlier run of the process left it; estimated unless given. */
	contextTokens?: number;
	/** Name under which the model calls are counted; the thread's id unless given. */
	who?: string;
	/** Called before a tool runs. Returning a reason refuses the call; the model gets the reason as an error. */
	checkToolCall?: (call: ToolCallCheck) => string | undefined;
	/**
	 * Asked for each reply that has text and no tool call, the reply a node otherwise ends on. Without it every
	 * such reply is the node's answer.
	 */
	decideReply?: (reply: AssistantMessage) => ReplyDecision;
	/**
	 * Asked when the node is about to end. A returned promise makes the node wait and ask again; the node
	 * then continues instead of ending when something was queued meanwhile (a steer the scheduler committed).
	 */
	beforeEnd?: () => Promise<void> | undefined;
	/**
	 * Called before every model request, ahead of rendering the context: the place to lower the levels of
	 * the thread's nodes when the context is about to outgrow the window (harness_design.md 3.5).
	 */
	beforeRequest?: () => void | Promise<void>;
	/**
	 * Asked when the node goes on to another model request anyway (a batch of tool calls has ended, or
	 * something is queued): what changed in the state table since the thread was last shown it, if anything.
	 * It is delivered ahead of what is queued. Asking never makes a node go on that was about to end.
	 */
	tableChanges?: () => string | undefined;
	/** Receives the loop's events, for live output. */
	onEvent?: (event: AgentEvent) => void;
}

/** A tool call about to run, with the assistant message it is part of. */
export interface ToolCallCheck {
	name: string;
	args: unknown;
	message: AssistantMessage;
}

/**
 * What a node does with a reply that has text and no tool call (harness_design.md 3.4). Pi's loop ends when a
 * reply calls no tool and its turn-end hook asks for nothing more; this is what the hook is asked on.
 */
export type ReplyDecision =
	/** The node ends on the reply: its text is the answer. */
	| { action: "end" }
	/** The reply closes nothing: the model is called once more with the context as it is. Nothing is appended. */
	| { action: "continue" };

/** Something that reaches a running node after its current batch of tool calls. */
type Queued =
	| { type: "steer"; source: SteerSource; text: string }
	| { type: "delivered"; kind: "table_change"; text: string };

// How every error starts that ends a node because its context does not fit: whether the runner found it
// before sending or the provider reported it (proposal 3.3.2).
const WINDOW_NOT_ENOUGH = "The context window is not enough";

// Sent once per node when the model stops without writing anything: the answer is the node's
// level-3 display, so an empty one loses the node for everyone else.
const EMPTY_ANSWER_REMINDER =
	"Your last message had no text. Write your answer now: what you did, what you found, and what is left.";

/** Runs the nodes of one thread, one at a time. */
export class Runner {
	private readonly options: RunnerOptions;
	private readonly queue: Queued[] = [];
	private abortController: AbortController | undefined;
	private currentNode: string | undefined;
	/** How the node in progress ends once its aborted loop has returned. */
	private cut: NodeOutcome | undefined;
	private closing = false;
	/** Tokens of the context at the last count: the provider's at a model call, an estimate before the first. */
	private contextSize: number;
	/** How many of the thread's items that count covers. */
	private countedItems: number;
	private activityAt = Date.now();

	constructor(options: RunnerOptions) {
		this.options = options;
		this.contextSize = options.contextTokens ?? this.estimate();
		this.countedItems = options.thread.items.length;
	}

	/** The node this runner is working on, if any. */
	get runningNode(): string | undefined {
		return this.currentNode;
	}

	/** True once the node in progress has decided to end: nothing sent to it from now on would reach it. */
	get ending(): boolean {
		return this.closing;
	}

	/**
	 * Tokens the thread's context holds now: the last count, plus an estimate (four characters a token) of
	 * the items that reached the thread since, whoever wrote them.
	 */
	get contextTokens(): number {
		const { thread } = this.options;
		let chars = 0;
		for (let index = this.countedItems; index < thread.items.length; index++)
			chars += shownChars(thread.items[index]);
		return this.contextSize + tokensOfChars(chars);
	}

	/** Tell the runner what the context holds after its nodes were lowered; the next model call corrects it. */
	contextRebuilt(tokens: number): void {
		this.contextSize = tokens;
		this.countedItems = this.options.thread.items.length;
	}

	/**
	 * Tokens the context would hold with `extra` appended to the thread, for a change no model call counts: one
	 * that rewrites what is already in the context. It is estimated as what would be sent, scaled by the tokens
	 * the context holds now over the same estimate of it. Unscaled, the estimate is not in the provider's tokens:
	 * a Luna thread of code and tool calls that the provider counted at 41,872 tokens was estimated at 61,768.
	 */
	sizeWith(extra: readonly ThreadItem[]): number {
		return Math.ceil((this.contextTokens * this.estimate(extra)) / this.estimate());
	}

	// A context no provider has counted is taken to be as large as what would be sent.
	private estimate(extra: readonly ThreadItem[] = []): number {
		return tokensOfChars(JSON.stringify(this.context(extra).messages).length);
	}

	/** When the thread last got a model reply or a tool result. */
	get lastActivityAt(): number {
		return this.activityAt;
	}

	/** Queue a steer; it reaches the model after the current batch of tool calls. */
	steer(source: SteerSource, text: string): void {
		this.queue.push({ type: "steer", source, text });
	}

	/** End the node in progress now; it is recorded as stopped for `reason`. */
	stop(reason: StopReason): void {
		this.cutShort({ status: "stopped", reason });
	}

	// The first reason wins: a node that is over its window is not turned into a stopped one by a later stop.
	private cutShort(outcome: NodeOutcome): void {
		if (this.currentNode === undefined) return;
		this.cut ??= outcome;
		this.abortController?.abort();
	}

	/** Start a node with `question`, run it to its end and record how it ended. */
	async runNode(node: string, question: string): Promise<NodeOutcome> {
		if (this.currentNode !== undefined) {
			throw new Error(`Thread ${this.options.thread.threadId} is already running node ${this.currentNode}`);
		}
		this.currentNode = node;
		this.activityAt = Date.now();
		this.abortController = new AbortController();
		try {
			this.options.thread.append({ type: "question", node, text: question });
			const outcome = await this.runToEnd(node, this.abortController.signal);
			this.options.thread.append({ type: "end", node, outcome });
			return outcome;
		} finally {
			this.currentNode = undefined;
			this.cut = undefined;
			this.closing = false;
			this.abortController = undefined;
		}
	}

	private async runToEnd(node: string, signal: AbortSignal): Promise<NodeOutcome> {
		const { thread, limits, retry, windowTokens } = this.options;
		const startedAt = Date.now();
		let turns = 0;
		let retries = 0;
		let reminded = false;
		let limitHit: "turn_limit" | "time_limit" | undefined;
		let last: AssistantMessage | undefined;
		// The loop asks for steers once before the node's first request, then after every turn.
		let requestFollows = true;
		// What the node does with its latest reply, when that reply has text and no tool call.
		let decision: ReplyDecision | undefined;

		const config: AgentLoopConfig = {
			...this.options.request,
			model: this.options.model,
			convertToLlm,
			prepareRequest: async () => {
				await this.options.beforeRequest?.();
				// Checked after `beforeRequest` made the context as small as it can. The loop cannot end here,
				// so the request starts with an aborted signal: the provider is entered, nothing is sent.
				if (this.contextTokens > windowTokens) {
					this.cutShort({
						status: "failed",
						cause: "over_window",
						error: `${WINDOW_NOT_ENOUGH}: the context holds ${this.contextTokens} tokens and the window is ${windowTokens} tokens.`,
					});
				}
				return { context: this.context() };
			},
			finishTurn: (turn) => {
				turns += 1;
				requestFollows = turn.toolResults.length > 0;
				decision = undefined;
				if (turns >= limits.maxTurns) limitHit = "turn_limit";
				else if (Date.now() - startedAt >= limits.maxDurationMs) limitHit = "time_limit";
				if (limitHit) return { action: "end" };
				// A reply without tool results called no tool. A failed call is no reply: the loop has ended on it.
				const failed = turn.message.stopReason === "error" || turn.message.stopReason === "aborted";
				if (!requestFollows && !failed && contentText(turn.message.content).trim().length > 0) {
					decision = this.options.decideReply?.(turn.message);
				}
				return decision?.action === "continue" ? { action: "continue" } : undefined;
			},
			getSteeringMessages: async () => {
				if (requestFollows || this.queue.length > 0) this.queueTableChanges();
				return this.deliverQueued(node);
			},
			getFollowUpMessages: async () => {
				// The reply closed nothing, so the node is not ending: the loop makes one more request with the
				// context as it is, and what was queued meanwhile goes with it.
				if (decision?.action === "continue") {
					decision = undefined;
					if (this.queue.length === 0) return [];
					this.queueTableChanges();
					return this.deliverQueued(node);
				}
				// No await between the last "nothing to wait for" and `closing`: whoever checks `ending` after
				// that sees the decision, and whoever made the node wait was seen by it.
				for (let wait = this.options.beforeEnd?.(); wait; wait = this.options.beforeEnd?.()) await wait;
				if (this.queue.length > 0) {
					this.queueTableChanges();
					return this.deliverQueued(node);
				}
				if (reminded || !last || contentText(last.content).trim().length > 0) {
					this.closing = true;
					return [];
				}
				reminded = true;
				this.steer("harness", EMPTY_ANSWER_REMINDER);
				return this.deliverQueued(node);
			},
			beforeToolCall: async ({ toolCall, args, assistantMessage }) => {
				const reason = this.options.checkToolCall?.({ name: toolCall.name, args, message: assistantMessage });
				return reason === undefined ? undefined : { block: true, reason };
			},
		};
		const emit = (event: AgentEvent): void => {
			this.options.onEvent?.(event);
			if (event.type !== "message_end") return;
			const message = event.message;
			this.activityAt = Date.now();
			if (message.role === "toolResult") {
				const index = thread.append({ type: "message", node, message });
				// The full output gets a file of its own: level 2 shows a placeholder that points here.
				const outputPath = outputFilePath(this.options.dir.outputs, thread.threadId, index);
				mkdirSync(dirname(outputPath), { recursive: true });
				writeFileSync(outputPath, contentText(message.content), "utf8");
			} else if (message.role === "assistant") {
				last = message;
				recordUsage(this.options.dir.usage, this.options.who ?? thread.threadId, node, message);
				const failed = message.stopReason === "error" || message.stopReason === "aborted";
				thread.append(failed ? { type: "failure", node, message } : { type: "message", node, message });
				if (failed) return;
				// The budget is for errors in a row, as in pi's own session: a node of sixty calls that met three
				// errors far apart used to fail on the third.
				retries = 0;
				// After the append: the provider's count covers this reply too.
				this.contextRebuilt(promptTokens(message) + message.usage.output);
			}
		};

		for (;;) {
			last = undefined;
			// Pi's entry refuses a context whose last message is the assistant's, which is how the context ends
			// after a reply that closed nothing. Every request takes its context from `prepareRequest`, so the
			// entry is given the same context without those last replies.
			const context = this.context();
			let end = context.messages.length;
			while (end > 0 && context.messages[end - 1].role === "assistant") end -= 1;
			const entry = { ...context, messages: context.messages.slice(0, end) };
			await runAgentLoopContinue(entry, config, emit, signal, this.options.streamFn);
			if (this.cut) return this.cut;
			if (limitHit) return { status: "stopped", reason: limitHit };
			// `last` is assigned in `emit`, which the compiler cannot see.
			const final = last as AssistantMessage | undefined;
			if (!final) return { status: "failed", cause: "error", error: "The model returned no message" };
			// A refusal is the model's decision, not a fault of the call: never retried, and counted on its own.
			if (final.rawStopReason === "refusal") {
				const said = final.errorMessage ?? contentText(final.content);
				return { status: "failed", cause: "refusal", error: `The model refused the request: ${said}` };
			}
			if (final.stopReason !== "error" && final.stopReason !== "aborted") {
				return { status: "answered", answer: contentText(final.content) };
			}
			const error = final.errorMessage ?? `Model call ended with ${final.stopReason}`;
			if (isContextOverflow(final)) {
				return { status: "failed", cause: "over_window", error: `${WINDOW_NOT_ENOUGH}: ${error}` };
			}
			if (retries >= retry.maxRetries || !isRetryableAssistantError(final)) {
				return { status: "failed", cause: "error", error };
			}
			retries += 1;
			try {
				// Each wait is drawn between half and all of pi's backoff, so that contexts that failed at the same
				// moment do not try again together: six threads of one session once hit the rate limit in the same
				// second, retried in step and used up their retries together.
				await sleep(retryDelayMs(retry, retries) * (0.5 + Math.random() / 2), signal);
			} catch {
				// Only `cutShort` aborts the signal, and it says how the node ends.
				return this.cut ?? { status: "stopped", reason: "aborted" };
			}
		}
	}

	private context(extra: readonly ThreadItem[] = []): AgentContext {
		const { thread, tools, endedThinking, dir } = this.options;
		const messages = renderThreadContext([...thread.items, ...extra], thread.threadId, endedThinking, dir.outputs);
		return { messages, tools };
	}

	// The state table's changes go to the front: a steer that is queued stays the last thing the model reads.
	private queueTableChanges(): void {
		const text = this.options.tableChanges?.();
		if (text !== undefined) this.queue.unshift({ type: "delivered", kind: "table_change", text });
	}

	// Each item is written before the loop sees its message, so the next render already holds it.
	private deliverQueued(node: string): AgentMessage[] {
		const delivered: AgentMessage[] = [];
		for (const queued of this.queue.splice(0)) {
			const text = queued.type === "steer" ? steerText(queued.source, queued.text) : queued.text;
			this.options.thread.append(
				queued.type === "steer"
					? { type: "steer", node, source: queued.source, text: queued.text }
					: { type: "delivered", kind: queued.kind, text: queued.text },
			);
			delivered.push({ role: "user", content: [{ type: "text", text }], timestamp: 0 });
		}
		return delivered;
	}
}

// Characters an item adds to the rendered context when it arrives after the last count. Assistant replies
// are never in that part: a count is taken at each of them.
function shownChars(item: ThreadItem): number {
	switch (item.type) {
		case "system":
			return JSON.stringify(item.message).length;
		case "delivered":
		case "question":
			return item.text.length;
		case "steer":
			return steerText(item.source, item.text).length;
		case "message":
			return contentText(item.message.content).length;
		default:
			return 0;
	}
}
