// One wake of the scheduler: a single agent call that judges the answers in its events, says what it
// intends and sends questions (harness_design.md 3.6). What it sends is appended to the data at once under
// the wake's batch and counts only after the commit record written here when the wake ends.

import { isAbsolute, relative, resolve } from "node:path";
import type { AgentEvent, AgentTool } from "@earendil-works/pi-agent-core";
import { type AssistantMessage, contentText, type SystemMessage } from "@earendil-works/pi-ai";
import { schedulerNodeSizes } from "../render/node-summary.ts";
import type { ModelSetup } from "../runtime/model-setup.ts";
import {
	type ReplyDecision,
	type RetrySettings,
	Runner,
	type RunnerLimits,
	type ToolCallCheck,
} from "../runtime/runner.ts";
import type { ThreadActivity } from "../runtime/thread.ts";
import type { DataFile, DataRecord, SchedulerEvent, SchedulerPart, SendRecord } from "../store/data-file.ts";
import type { ProcessDir } from "../store/process-dir.ts";
import {
	nextNodeNumber,
	nextThreadId,
	nextWorkspaceName,
	type ProcessView,
	SHARED_WORKSPACE,
} from "../store/process-view.ts";
import { type FailureCause, ThreadFile, type ThreadItem } from "../store/thread-file.ts";
import type {
	ActionResult,
	MarkInput,
	PlanInput,
	SchedulerActions,
	SendEntry,
	SendInput,
} from "../tools/scheduler-tools.ts";
import type { FilesLayout } from "../workspace/workspaces.ts";
import { parseMarkedReplies } from "./marks.ts";

export interface WakeOptions {
	/** The scheduler node this wake becomes when it commits: S1, S2, ... */
	node: string;
	/** Names this attempt's records in the data and its process file. A failed attempt's batch is not used again. */
	batch: string;
	events: readonly SchedulerEvent[];
	/** The process as the committed data shows it when the wake starts. */
	view: ProcessView;
	/** The context: the shared system message, the log, the nodes in progress with the plan and the state table, the events. */
	system: SystemMessage;
	log: string;
	state: string;
	question: string;
	data: DataFile;
	dir: ProcessDir;
	modelSetup: ModelSetup;
	/** The tool list every context of the process has, with the scheduler's tools acting on this wake. */
	tools: (actions: SchedulerActions) => AgentTool<any>[];
	/** The tools the scheduler may call. Everything else is declared to it like to everyone, and refused. */
	allowedTools: ReadonlySet<string>;
	retry: RetrySettings;
	limits: RunnerLimits;
	/** The window setting of the scheduler's own context. */
	windowTokens: number;
	/** Only with worktrees can a workspace be opened beside the shared one. */
	files: FilesLayout;
	/** False in the form where every question opens a new thread (T). */
	reuseThreads: boolean;
	activity: (thread: string) => ThreadActivity;
	/** Whether the process comes to rest once this wake commits, unless the wake sends something. */
	comesToRest: () => boolean;
	/** Receives each reply marked [to user] as soon as it is written. */
	onToUser?: (text: string) => void;
	onEvent?: (event: AgentEvent) => void;
}

/** A wake that ended without committing: why, and what it had already told the user. */
export interface FailedWake {
	status: "failed";
	/** A failed model call's cause, or "stopped" for a wake that hit its limit or was aborted. */
	cause: FailureCause | "stopped";
	error: string;
	saidToUser: string[];
}

/** How a wake ended. Only a committed wake changed anything. */
export type WakeResult = { status: "committed"; sends: SendRecord[] } | FailedWake;

const WORK_REFUSAL =
	"You are the scheduler and do no work yourself: this tool is for threads. Send a thread to do it, or use what the log and the events already say.";

const READ_REFUSAL =
	"The scheduler reads only the files of this process (the paths that placeholders and the state table name). To learn what is in the workspace, send a thread.";

const INTENT_REFUSAL =
	"Nothing was sent. First write your [intent]: one or two sentences on what you see and how you want to proceed. Then call send again.";

// A wake that ends on an [intent] has announced a step and not taken it; with no thread at work the process
// stops there with nothing done.
// Such a reply does not end the wake any more (`decideReply`); this line is for a wake that keeps writing them.
const OPEN_INTENT_REMINDER =
	"Your wake is ending on an [intent], and it has sent nothing: what you intend has not been started. Call send now, or end the wake with [to user] or [answer].";

// A wake that ends the work without a word to the user leaves the user with nothing: the process comes to rest there. Its last text, unmarked or marked [answer], goes nowhere.
// The reminder states the facts and decides nothing.
function unansweredReminder(open: readonly string[]): string {
	const which = open.length === 1 ? `message ${open[0]} is` : `messages ${open.join(", ")} are`;
	return `Your wake is ending with nothing sent and no thread at work, and the user's ${which} not answered: nothing in this wake has reached the user. Only text marked [to user] goes to the user.`;
}

const SUMMARY_REFUSAL =
	"This wake only writes the summary of the log: nothing is sent, marked or planned in it. Write the summary as your last message; whatever else is waiting comes with your next wake.";

// How often a wake is called again after a reply that holds only judgements and intents: once for each of the
// two. A wake that writes a third such reply ends on it, and the reminders before the end apply. On three
// recorded wakes that had ended on such a reply (GPT-6 Sol once, Luna twice), GPT-6.1 Sol called send in nine
// of nine replays when it was called again with nothing appended.
const MAX_OPEN_REPLIES = 2;

/** A scheduler wake in progress. */
export class Wake implements SchedulerActions {
	private readonly options: WakeOptions;
	private readonly file: ThreadFile;
	private readonly runner: Runner;
	/** The node each thread was in when the context was put together; `send` compares against it. */
	private readonly snapshot = new Map<string, string | undefined>();
	private readonly sends: SendRecord[] = [];
	/** The threads this wake's marks close, each with the node that was abandoned. */
	private readonly closes = new Map<string, string>();
	/** The lines each tool call adds to the scheduler's node, one per accepted action, by tool call id. */
	private readonly actions = new Map<string, string[]>();
	private readonly saidToUser: string[] = [];
	/** True for the wake that was asked for a summary of the log: it writes that and does nothing else. */
	private readonly summarizes: boolean;
	private wroteText = false;
	/** Whether the last reply so far closes with text marked [intent]. */
	private endsOnIntent = false;
	/** Whether this wake has been reminded of something before it ends: once per wake, whichever reminder it was. */
	private reminded = false;
	/** How many replies that held only judgements and intents the wake was called again after. */
	private openReplies = 0;
	private committed = false;
	/** "refusing" lasts for the one assistant message whose sends came before any text. */
	private intentCheck: "open" | "refusing" | "done" = "open";

	/** Put the wake's context together; nothing runs before `run`. */
	constructor(options: WakeOptions) {
		this.options = options;
		this.summarizes = options.events.some((event) => event.type === "log_full");
		for (const thread of options.view.threads.keys()) {
			const activity = options.activity(thread);
			this.snapshot.set(thread, activity.state === "idle" ? undefined : activity.node);
		}
		this.file = new ThreadFile(options.batch, options.dir.scheduler(options.batch));
		this.file.append({ type: "system", message: options.system });
		if (options.log.length > 0) this.file.append({ type: "delivered", kind: "log", text: options.log });
		this.file.append({ type: "delivered", kind: "table", text: options.state });
		this.runner = new Runner({
			thread: this.file,
			dir: options.dir,
			model: options.modelSetup.model,
			streamFn: options.modelSetup.streamFn,
			tools: options.tools(this),
			request: options.modelSetup.request,
			retry: options.retry,
			limits: options.limits,
			windowTokens: options.windowTokens,
			// A wake is one node, and the setting only concerns nodes that have ended.
			endedThinking: "remove",
			who: "scheduler",
			checkToolCall: (call) => this.check(call),
			decideReply: (reply) => this.decideReply(reply),
			beforeEnd: () => this.remindBeforeEnd(),
			onEvent: (event) => this.watch(event),
		});
	}

	// A reply that holds only judgements and intents, in a wake that has sent nothing, has closed nothing: it says
	// what the wake has seen and what it is about to do. The wake is called again with nothing appended, where it
	// used to end there and be told to call send. A reply with anything else in it (text for the user, an answer,
	// unmarked text at the end) ends the wake as before, and so does any reply once the wake has sent something.
	private decideReply(reply: AssistantMessage): ReplyDecision {
		if (this.summarizes || this.sends.length > 0 || this.openReplies >= MAX_OPEN_REPLIES) return { action: "end" };
		const replies = parseMarkedReplies(contentText(reply.content), "answer");
		const open = replies.length > 0 && replies.every((part) => part.mark === "judgement" || part.mark === "intent");
		if (!open) return { action: "end" };
		this.openReplies += 1;
		return { action: "continue" };
	}

	/** Run the wake to its end. On success its node and the commit record are in the data when this returns. */
	async run(): Promise<WakeResult> {
		const { node, batch, events, data } = this.options;
		const outcome = await this.runner.runNode(node, this.options.question);
		if (outcome.status !== "answered") {
			const how = outcome.status === "failed" ? outcome.error : `stopped (${outcome.reason})`;
			return {
				status: "failed",
				cause: outcome.status === "failed" ? outcome.cause : "stopped",
				error: `The scheduler's wake ${node} failed: ${how}`,
				saidToUser: this.saidToUser,
			};
		}
		const own = { id: node, events: [...events], parts: this.parts(this.file.items) };
		const sizes = schedulerNodeSizes(this.file.items, own);
		data.append({ type: "scheduler_node", batch, node, events: own.events, parts: own.parts, sizes });
		data.append({ type: "commit", batch });
		this.committed = true;
		return { status: "committed", sends: this.sends };
	}

	/** Abort the wake; it ends as failed and commits nothing. */
	abort(): void {
		this.runner.stop("aborted");
	}

	/** Tokens the wake's context holds now. */
	get contextTokens(): number {
		return this.runner.contextTokens;
	}

	/** Whether this wake has sent a steer to `thread`: the thread must not end before the wake does. */
	holds(thread: string): boolean {
		return this.sends.some((send) => send.delivery === "steer" && send.thread === thread);
	}

	/**
	 * The questions this wake has sent and not committed yet, for the state table ("pending"). None once the
	 * wake has committed: the view has them then, and a thread that is given its question in that moment would
	 * read its own node twice, as running and as pending.
	 */
	pendingQuestions(): SendRecord[] {
		return this.committed ? [] : this.sends.filter((send) => send.delivery === "question");
	}

	/**
	 * The `send` tool: each entry is a question for an idle or new thread, or a steer for a thread at work.
	 * An entry stands on its own: one that cannot be sent says why, and the others go out.
	 */
	send(toolCallId: string, input: SendInput): ActionResult {
		const results = input.questions.map((entry) => this.sendOne(toolCallId, entry));
		if (results.length === 1) {
			const [only] = results;
			return only.ok ? only : refused(`${only.text} Nothing was sent.`);
		}
		const lines = results.map((result, index) => `${index + 1}. ${result.ok ? "" : "Not sent: "}${result.text}`);
		return { ok: results.every((result) => result.ok), text: lines.join("\n") };
	}

	// One entry of a `send` call. A refusal says why; `send` adds that the entry was not sent.
	private sendOne(toolCallId: string, input: SendEntry): ActionResult {
		const { data, batch } = this.options;
		if (input.to.trim().toLowerCase() === "new") {
			const workspace = this.workspaceFor(input.workspace);
			if (!workspace.ok) return workspace;
			const thread = nextThreadId(data.records);
			const node = `#${nextNodeNumber(data.records)}`;
			const where = workspace.created
				? ` in the new workspace ${workspace.name}`
				: workspace.name === SHARED_WORKSPACE
					? ""
					: ` in workspace ${workspace.name}`;
			this.record(toolCallId, `sent ${node} to the new thread ${thread}${where}: ${input.title}`, {
				type: "send",
				batch,
				node,
				thread,
				delivery: "question",
				text: input.text,
				title: input.title,
				opens: { workspace: workspace.name },
			});
			const copy = workspace.created ? ", a copy of the files at the shared copy's last commit" : "";
			return accepted(`Question ${node} goes to the new thread ${thread}${where}${copy} when this wake ends.`);
		}

		const thread = input.to.trim().replace(/^thread\s+/i, "");
		const asked = this.sends.find((send) => send.delivery === "question" && send.thread === thread);
		if (asked) {
			return refused(
				`Thread ${thread} already gets question ${asked.node} from this wake, and a thread works on one question at a time.`,
			);
		}
		if (!this.snapshot.has(thread)) {
			const names = [...this.snapshot.keys()].join(", ") || "none yet";
			return refused(`There is no thread "${input.to}". Threads: ${names}. Use "new" to open one.`);
		}
		const own = this.options.view.threads.get(thread)?.workspace;
		if (input.workspace !== undefined && input.workspace !== own) {
			return refused(
				`Thread ${thread} works in ${own} and keeps it. To work in another workspace, open a new thread there.`,
			);
		}
		const before = this.snapshot.get(thread);
		const now = this.options.activity(thread);
		if (now.state === "working" && now.node === before) {
			this.record(toolCallId, `steered ${now.node} of thread ${thread}: ${input.title}`, {
				type: "send",
				batch,
				node: now.node,
				thread,
				delivery: "steer",
				text: input.text,
				title: input.title,
			});
			return accepted(`The steer reaches thread ${thread} in ${now.node} when this wake ends.`);
		}
		if (now.state === "idle" && before === undefined) {
			if (!this.options.reuseThreads) {
				return refused(
					`In this process every question goes to a new thread, so thread ${thread} is not asked again. Send it to "new".`,
				);
			}
			const abandoned = this.closes.get(thread) ?? this.options.view.threads.get(thread)?.closed?.node;
			if (abandoned !== undefined) {
				return refused(
					`Thread ${thread} is closed: its node ${abandoned} was abandoned. Send the question to "new"; a new thread starts from the log, which has that node and the reason.`,
				);
			}
			const node = `#${nextNodeNumber(data.records)}`;
			this.record(toolCallId, `sent ${node} to thread ${thread}: ${input.title}`, {
				type: "send",
				batch,
				node,
				thread,
				delivery: "question",
				text: input.text,
				title: input.title,
			});
			return accepted(`Question ${node} goes to thread ${thread} when this wake ends.`);
		}
		// The state changed since the context was put together (harness_design.md 3.6, "send checks the state first").
		return refused(`Thread ${thread} finished ${before} after you woke up; its answer arrives with the next events.`);
	}

	/**
	 * The `mark` tool: abandon an answer in this wake's events, or a node that is already in the log.
	 * Abandoning a node closes the thread that made it (proposal 3.4).
	 */
	mark(toolCallId: string, input: MarkInput): ActionResult {
		const { batch, events, view } = this.options;
		const node = input.node.trim().startsWith("#") ? input.node.trim() : `#${input.node.trim()}`;
		const reason = input.reason.trim();
		if (reason.length === 0) return refused("Give the reason: it is what the log shows on the abandoned node.");
		const target = view.nodes.get(node);
		const judged = events.some(
			(event) => (event.type === "answer" || event.type === "failed") && event.node === node,
		);
		if (target?.kind !== "thread" || !(judged || target.status === "merged")) {
			return refused(`${node} is neither an answer in this wake's events nor a merged node of the log.`);
		}
		const thread = target.thread;
		const asked = this.sends.find((send) => send.delivery === "question" && send.thread === thread);
		if (asked) {
			return refused(
				`Abandoning ${node} closes thread ${thread}, and this wake has already sent it question ${asked.node}. Nothing was marked.`,
			);
		}
		this.closes.set(thread, node);
		this.act(toolCallId, `abandoned ${node} and closed thread ${thread}: ${reason}`, {
			type: "mark",
			batch,
			node,
			reason,
		});
		const activity = this.options.activity(thread);
		const closed =
			activity.state === "idle"
				? `thread ${thread} is closed with it`
				: `thread ${thread} is closed once it has ended ${activity.node}`;
		return accepted(`${node} is abandoned when this wake ends, and ${closed}: further work goes to a new thread.`);
	}

	/** The `plan` tool: replace the plan checklist. */
	plan(toolCallId: string, input: PlanInput): ActionResult {
		const count = `${input.items.length} ${input.items.length === 1 ? "entry" : "entries"}`;
		this.act(toolCallId, `wrote the plan (${count})`, {
			type: "plan",
			batch: this.options.batch,
			items: input.items,
		});
		return accepted("The plan is replaced when this wake ends.");
	}

	// The workspace a new thread gets: the shared one, a new one, or one that exists already.
	private workspaceFor(
		asked: string | undefined,
	): (ActionResult & { ok: false }) | { ok: true; name: string; created: boolean } {
		const name = asked?.trim() ?? SHARED_WORKSPACE;
		if (name === SHARED_WORKSPACE) return { ok: true, name, created: false };
		if (this.options.files === "one_copy") {
			return {
				ok: false,
				text: `The files are not in a git repository, so there is only the shared copy "${SHARED_WORKSPACE}".`,
			};
		}
		if (this.options.files === "task_containers") {
			return {
				ok: false,
				text: "There are no workspaces here: every task has its files in a container of its own, and the tools reach it by their `task` parameter. Send without `workspace`.",
			};
		}
		if (name.toLowerCase() === "new") {
			return { ok: true, name: nextWorkspaceName(this.options.data.records), created: true };
		}
		const known = new Set([...this.options.view.threads.values()].map((thread) => thread.workspace));
		for (const send of this.sends) if (send.opens) known.add(send.opens.workspace);
		if (known.has(name)) return { ok: true, name, created: false };
		return {
			ok: false,
			text: `There is no workspace "${name}". Workspaces: ${[...known].join(", ") || SHARED_WORKSPACE}. Use "new" to open one.`,
		};
	}

	private record(toolCallId: string, action: string, send: SendRecord): void {
		this.sends.push(send);
		this.act(toolCallId, action, send);
	}

	private act(toolCallId: string, action: string, record: DataRecord): void {
		this.options.data.append(record);
		const actions = this.actions.get(toolCallId);
		if (actions) actions.push(action);
		else this.actions.set(toolCallId, [action]);
	}

	// The checks before a scheduler's tool runs (harness_design.md 3.3, 3.6).
	private check(call: ToolCallCheck): string | undefined {
		if (call.name === "read") return this.readsProcessFile(call.args) ? undefined : READ_REFUSAL;
		if (!this.options.allowedTools.has(call.name)) return WORK_REFUSAL;
		if (call.name === "mount") return undefined;
		if (this.summarizes) return SUMMARY_REFUSAL;
		if (call.name !== "send") return undefined;
		if (this.intentCheck === "refusing") return INTENT_REFUSAL;
		// Text in the same reply, ahead of the call, counts as the intent.
		const wrote = this.wroteText || contentText(call.message.content).trim().length > 0;
		if (wrote || this.intentCheck === "done") return undefined;
		this.intentCheck = "refusing";
		return INTENT_REFUSAL;
	}

	// Asked when the wake is about to end. One reminder at most: a wake that ends the same way again is taken as it is.
	// An [intent] with nothing sent comes first; else the process coming to rest with the user's messages unanswered
	// and nothing said to the user in this wake.
	private remindBeforeEnd(): undefined {
		if (this.reminded || this.sends.length > 0 || this.summarizes) return;
		if (this.endsOnIntent) {
			this.reminded = true;
			this.runner.steer("harness", OPEN_INTENT_REMINDER);
			return;
		}
		if (this.saidToUser.length > 0 || !this.options.comesToRest()) return;
		const { view, events } = this.options;
		const open = [
			...view.userMessages.flatMap((message) => (message.answeredIn === undefined ? [message.id] : [])),
			...events.flatMap((event) => (event.type === "user" ? [event.id] : [])),
		];
		if (open.length === 0) return;
		this.reminded = true;
		this.runner.steer("harness", unansweredReminder(open));
	}

	// The scheduler's read tool is rooted at the process directory and must stay inside it. The arguments
	// have passed the read tool's schema, which has `path`.
	private readsProcessFile(args: unknown): boolean {
		const root = this.options.dir.root;
		const inside = relative(root, resolve(root, (args as { path: string }).path));
		return !inside.startsWith("..") && !isAbsolute(inside);
	}

	private watch(event: AgentEvent): void {
		this.options.onEvent?.(event);
		if (event.type === "message_start" && event.message.role === "assistant" && this.intentCheck === "refusing") {
			// The refused reply is over: a wake is refused for at most one reply.
			this.intentCheck = "done";
		}
		if (event.type !== "message_end" || event.message.role !== "assistant") return;
		if (event.message.stopReason === "error" || event.message.stopReason === "aborted") return;
		const text = contentText(event.message.content);
		// Unmarked text at the end of a wake is its answer, so only an explicit mark counts here.
		this.endsOnIntent = parseMarkedReplies(text, "answer").at(-1)?.mark === "intent";
		if (text.trim().length === 0) return;
		this.wroteText = true;
		// Only an explicit mark makes a reply go to the user, so the default for unmarked text does not matter here.
		for (const reply of parseMarkedReplies(text, "intent")) {
			if (reply.mark !== "to_user") continue;
			this.saidToUser.push(reply.text);
			this.options.onToUser?.(this.forUser(reply.text));
		}
	}

	// What the user is shown of a reply marked [to user]: its text, then the answer of each thread node it names,
	// as the thread wrote it (proposal 3.5: a result is pointed to, not retold). The scheduler's node keeps the
	// reply as written, since the log already has the answer.
	private forUser(text: string): string {
		const abandonedNow = new Set(this.closes.values());
		const answers: string[] = [];
		for (const id of new Set(text.match(/#\d+/g))) {
			const node = this.options.view.nodes.get(id);
			if (node?.kind !== "thread" || node.abandoned !== undefined || abandonedNow.has(id)) continue;
			const outcome = node.answer?.outcome;
			if (outcome?.status === "answered") answers.push(`${id}:\n${outcome.answer}`);
		}
		return [text, ...answers].join("\n\n");
	}

	// The scheduler's node: its replies and its accepted actions in the order they happened. Unmarked text is
	// an intent in the middle of the wake and the answer at its end (harness_design.md 3.6).
	private parts(items: readonly ThreadItem[]): SchedulerPart[] {
		const messages = items.flatMap((item) =>
			item.type === "message" && item.message.role === "assistant" ? [item.message] : [],
		);
		const parts: SchedulerPart[] = [];
		messages.forEach((message, index) => {
			const unmarked = index === messages.length - 1 ? "answer" : "intent";
			parts.push(...parseMarkedReplies(contentText(message.content), unmarked));
			for (const block of message.content) {
				if (block.type !== "toolCall") continue;
				for (const action of this.actions.get(block.id) ?? []) parts.push({ kind: "action", text: action });
			}
		});
		return parts;
	}
}

function accepted(text: string): ActionResult {
	return { ok: true, text };
}

function refused(text: string): ActionResult {
	return { ok: false, text };
}
