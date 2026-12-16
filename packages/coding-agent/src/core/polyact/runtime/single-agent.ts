// Form S: a process with one thread and no scheduler (harness_design.md 3.7). The baseline shares everything
// below the scheduler with PolyAct: tools, thread, runner, thread file, usage log. A message of the user is
// the thread's next question; the thread's answer goes to the user as it is. When its context comes close to
// the window it is compacted the conventional way, or, with observation masking, its older tool outputs are
// masked first (harness_design.md 3.5). With the `subagent` tool (a control), a task the agent delegates is done by
// a further thread of the process: a context of its own that starts from the task alone and has the same work
// tools, whose last message is the tool's result.

import { existsSync } from "node:fs";
import type { AgentEvent } from "@earendil-works/pi-agent-core";
import { getAgentDir } from "../../../config.ts";
import type { ToolDefinition } from "../../extensions/types.ts";
import { loadProjectContextFiles } from "../../resource-loader.ts";
import type { Process, ProcessEnd, ProcessThread } from "../application.ts";
import type { EndedThinking } from "../render/thread-context.ts";
import type { SchedulerEvent } from "../store/data-file.ts";
import { EventLog } from "../store/event-log.ts";
import type { ProcessDir } from "../store/process-dir.ts";
import { SHARED_WORKSPACE } from "../store/process-view.ts";
import type { NodeOutcome, StopReason } from "../store/thread-file.ts";
import type { BackgroundSettings } from "../tools/background-commands.ts";
import {
	createSubagentToolDefinition,
	type Subagent,
	type SubagentAgent,
	type SubagentResult,
} from "../tools/subagent-tool.ts";
import { TASK_PROGRAMS_SECTION } from "../tools/task-program-tool.ts";
import type { Todo } from "../tools/todo-tool.ts";
import { createWorkToolDefinitions, type WorkTarget } from "../tools/work-tools.ts";
import { INTERMEDIATE_REPLIES_RULE, type IntermediateReplies } from "./intermediate-replies.ts";
import type { ModelSetup } from "./model-setup.ts";
import type { RetrySettings, RunnerLimits } from "./runner.ts";
import { buildSystemMessage } from "./system-message.ts";
import { Thread } from "./thread.ts";

export interface SingleAgentOptions {
	dir: ProcessDir;
	/** What the tools act on: one directory, or several tasks. */
	target: WorkTarget;
	modelSetup: ModelSetup;
	retry: RetrySettings;
	/** Limits of one node: the answer to one message. */
	limits: RunnerLimits;
	/** The context window compaction is measured against. */
	windowTokens: number;
	/** How the context is made smaller at pi's line. */
	context: SingleContext;
	/** Whether the thinking of ended nodes stays in the context. */
	endedThinking: EndedThinking;
	/** When a command moves to the background, and when it is killed. */
	background: BackgroundSettings;
	/** Whether the agent has the `todo` checklist. */
	todo: Todo;
	/** Whether the agent is asked for intermediate replies. */
	intermediateReplies: IntermediateReplies;
	/** Whether the agent has the `subagent` tool of pi's example extension. */
	subagent: Subagent;
	/**
	 * What the task's programs printed about themselves when the process was created: the words the scheduler and
	 * the threads of the other forms are given (tools/task-program-tool.ts); empty when there are none.
	 */
	taskProgramUsage: string;
	/** Receives each answer as soon as it is written. */
	onToUser?: (text: string) => void;
	/** Receives the loop events of the thread, under its name. */
	onProgress?: (who: string, event: AgentEvent) => void;
	/** Receives how each node ended. */
	onNodeEnded?: (thread: string, node: string, outcome: NodeOutcome) => void;
}

/**
 * How the single agent's context is made smaller at pi's line: "compact" is pi's conventional compaction, "mask"
 * observation masking with that compaction where masking is not enough (form S-mask, experiment_plan.md 2).
 */
export type SingleContext = "compact" | "mask";

/** The single agent's thread: the only one of form S, unless the agent has subagents. */
export const SINGLE_THREAD_ID = "main";

// The one node of a subagent's thread.
const SUBAGENT_NODE = "n1";

/** One agent answering the user's messages one after another in a single growing context. */
export class SingleAgent implements Process {
	private readonly options: SingleAgentOptions;
	private readonly events: EventLog;
	private readonly thread: Thread;
	/** The subagents at work now. */
	private readonly subagents = new Set<Thread>();
	private subagentsStarted = 0;
	private stopped: StopReason | undefined;

	/** Open the process's thread; a node an earlier run left in the middle is ended as aborted. */
	constructor(options: SingleAgentOptions) {
		this.options = options;
		this.events = new EventLog(options.dir.events);
		this.thread = this.openThread(
			SINGLE_THREAD_ID,
			options.subagent === "on"
				? [createSubagentToolDefinition((agent, task, signal) => this.runSubagent(agent, task, signal))]
				: [],
			{},
			(node, outcome) => {
				if (outcome.status === "answered") options.onToUser?.(outcome.answer);
				options.onNodeEnded?.(SINGLE_THREAD_ID, node, outcome);
			},
		);
		const unfinished = this.unfinishedNode();
		if (unfinished !== undefined) this.thread.endUnfinished(unfinished);
	}

	/** Queue a message of the user: the thread's next question once the earlier ones are answered. */
	submit(text: string): void {
		this.events.add({ type: "user", id: this.events.nextUserId(), text });
	}

	/** The one thread; steering it reaches the node in progress. */
	threads(): ProcessThread[] {
		return [this.thread.handle()];
	}

	/** Answer the waiting messages one after another. A node that fails or hits its limit does not hold back the next. */
	async runUntilIdle(): Promise<ProcessEnd> {
		for (;;) {
			if (this.stopped) return { status: "stopped", reason: this.stopped };
			const [next] = this.events.pending();
			if (!next) return { status: "idle" };
			const asked = this.thread.items.filter((item) => item.type === "question").length;
			const node = `n${asked + 1}`;
			// Taken before the node runs: a later run of the process must not ask the same question again.
			this.events.markHandled([next], node);
			// Only `submit` writes this process's events, so every one of them is a message of the user.
			const { text } = next.event as Extract<SchedulerEvent, { type: "user" }>;
			this.thread.start(node, text, () => {});
			await this.thread.settled();
		}
	}

	/** End the node in progress now; it is recorded as stopped for `reason`. */
	stop(reason: StopReason): void {
		this.stopped ??= reason;
		for (const subagent of this.subagents) subagent.stop(reason);
		this.thread.stop(reason);
	}

	/** Kill the commands still running in the background. */
	close(): void {
		for (const subagent of this.subagents) subagent.close();
		this.thread.close();
	}

	// A thread with the work tools and pi's prompt: the agent's own, or a subagent's. `tools` follow the work
	// tools; `sections` follow the sections every such thread has.
	private openThread(
		id: string,
		tools: ToolDefinition<any, any>[],
		sections: Record<string, string>,
		onNodeEnded: (node: string, outcome: NodeOutcome) => void,
	): Thread {
		const options = this.options;
		const cwd = options.target.kind === "directory" ? options.target.cwd : undefined;
		return new Thread({
			id,
			workspace: SHARED_WORKSPACE,
			dir: options.dir,
			definitions: (background) => [
				...createWorkToolDefinitions(options.target, background, options.todo),
				...tools,
			],
			system: (definitions) =>
				buildSystemMessage({
					cwd,
					definitions,
					// A task's project files are in its container, at a commit of its own: none is loaded.
					contextFiles: cwd === undefined ? [] : loadProjectContextFiles({ cwd, agentDir: getAgentDir() }),
					ownSections: {
						...(options.intermediateReplies === "on" ? { intermediate_replies: INTERMEDIATE_REPLIES_RULE } : {}),
						...(options.taskProgramUsage.length > 0 ? { [TASK_PROGRAMS_SECTION]: options.taskProgramUsage } : {}),
						...sections,
					},
				}),
			modelSetup: options.modelSetup,
			retry: options.retry,
			limits: options.limits,
			windowTokens: options.windowTokens,
			endedThinking: options.endedThinking,
			background: options.background,
			beforeRequest: (thread) => (options.context === "mask" ? thread.maskOrSummarize() : thread.summarize()),
			onEvent: (event) => options.onProgress?.(id, event),
			onNodeEnded,
			// A command that ends after its node did has nobody to tell: the next message starts a new node.
			onIdleCommandEnded: () => {},
		});
	}

	// One delegated task: a new thread that knows the agent's prompt and the task and nothing of the conversation,
	// as the extension's separate `pi` process does. It has the work tools and no `subagent` tool of its own.
	private async runSubagent(
		agent: SubagentAgent,
		task: string,
		signal: AbortSignal | undefined,
	): Promise<SubagentResult> {
		if (signal?.aborted || this.stopped) {
			return { status: "aborted", reason: "Subagent was aborted before starting", output: "" };
		}
		let id: string;
		do {
			this.subagentsStarted += 1;
			id = `sub${this.subagentsStarted}`;
			// An earlier run of the process may have left threads of the same names.
		} while (existsSync(this.options.dir.thread(id)));
		let outcome: NodeOutcome | undefined;
		// pi's `--append-system-prompt` puts the agent's prompt in this section.
		const thread = this.openThread(id, [], { addendum: agent.systemPrompt }, (_node, ended) => {
			outcome = ended;
		});
		const abort = (): void => thread.stop("aborted");
		this.subagents.add(thread);
		signal?.addEventListener("abort", abort, { once: true });
		try {
			// The words the extension gives a task in.
			thread.start(SUBAGENT_NODE, `Task: ${task}`, () => {});
			await thread.settled();
		} finally {
			signal?.removeEventListener("abort", abort);
			this.subagents.delete(thread);
			thread.close();
		}
		// `settled` resolves after the node's end was reported.
		const ended = outcome as NodeOutcome;
		if (ended.status === "answered") return { status: "completed", output: ended.answer };
		if (ended.status === "failed") return { status: "failed", reason: ended.error, output: "" };
		return { status: ended.reason === "aborted" ? "aborted" : "failed", reason: ended.reason, output: "" };
	}

	private unfinishedNode(): string | undefined {
		let open: string | undefined;
		for (const item of this.thread.items) {
			if (item.type === "question") open = item.node;
			else if (item.type === "end") open = undefined;
		}
		return open;
	}
}
