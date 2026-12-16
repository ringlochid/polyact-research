// A thread: one logical agent of a process (proposal 2.1). It owns the thread's file, the runner that works
// on its nodes one at a time, and the commands a node left running in the background. The process that holds
// a thread reaches it through this class; an application only ever gets the handle `handle()` returns, which
// can steer the thread and nothing else (harness_design.md 3.11).

import type { AgentEvent } from "@earendil-works/pi-agent-core";
import type { SystemMessage } from "@earendil-works/pi-ai";
import { DEFAULT_COMPACTION_SETTINGS, shouldCompact } from "../../compaction/compaction.ts";
import type { ToolDefinition } from "../../extensions/types.ts";
import { wrapToolDefinitions } from "../../tools/tool-definition-wrapper.ts";
import type { ProcessThread } from "../application.ts";
import type { TableSeen } from "../render/state-table.ts";
import type { EndedThinking } from "../render/thread-context.ts";
import type { ProcessDir } from "../store/process-dir.ts";
import {
	type NodeOutcome,
	type SteerSource,
	type StopReason,
	ThreadFile,
	type ThreadItem,
} from "../store/thread-file.ts";
import { BackgroundCommands, type BackgroundSettings } from "../tools/background-commands.ts";
import { compactConventionally } from "./conventional-compaction.ts";
import type { ModelSetup } from "./model-setup.ts";
import { type RetrySettings, Runner, type RunnerLimits } from "./runner.ts";

// Observation masking keeps the tool outputs of this many of the latest model calls in full (experiment_plan.md 2).
const MASK_KEPT_TURNS = 10;

// What the single agent is told when observation masking replaced tool outputs: the wording of what a thread of
// form P is told after its outputs became placeholders (scheduler/process.ts), and where the files are.
function maskedNotice(processRoot: string): string {
	return `Your context was compacted to fit the window: the tool outputs older than your last ${MASK_KEPT_TURNS} model calls are one-line placeholders now. A placeholder names the file with the full output; these files are under ${processRoot}, and read reaches them. Read that file to get one output back, and only the outputs you still need: what you read fills the context again.`;
}

/** What a thread is doing at this instant, as far as sending to it is concerned. */
export type ThreadActivity =
	| { state: "idle" }
	/** In a node that can still take a steer. */
	| { state: "working"; node: string }
	/** The node has decided to end, or has ended and its answer is on its way to whoever judges it. */
	| { state: "ending"; node: string };

/** One of the thread's own nodes moves to a lower level; at level 3 the node becomes `text`. */
export type LevelChange = { node: string; level: 2 } | { node: string; level: 3; text: string };

/** One lowering of a thread's nodes: the levels it changes, and the table that replaces the plans and tables delivered so far. */
export interface Lowering {
	tier: 1 | 2;
	changes: readonly LevelChange[];
	table: string;
}

// The items a lowering appends to the thread's file.
function loweringItems({ tier, changes, table }: Lowering): ThreadItem[] {
	return [...changes.map((change): ThreadItem => ({ type: "level", ...change })), { type: "compaction", tier, table }];
}

/** What a thread is given ahead of a question: delivered text, a new start of the log, or a level for one of its own nodes. */
export type GivenItem = Extract<ThreadItem, { type: "delivered" | "log_start" | "level" }>;

export interface ThreadOptions {
	id: string;
	/** The copy of the files the thread works in; fixed for its life. */
	workspace: string;
	dir: ProcessDir;
	/** The thread's tool list, in declaration order; its bash tool hands long commands to `background`. */
	definitions: (background: BackgroundCommands) => ToolDefinition<any, any>[];
	/** The leading system message. Asked for only when the thread's file is new. */
	system: (definitions: ToolDefinition<any, any>[]) => SystemMessage;
	modelSetup: ModelSetup;
	retry: RetrySettings;
	/** Limits of one node. */
	limits: RunnerLimits;
	/** The window setting the thread's context is held to. */
	windowTokens: number;
	endedThinking: EndedThinking;
	background: BackgroundSettings;
	/** Tokens the thread's context held when an earlier run of the process left it; estimated unless given. */
	contextTokens?: number;
	/** Asked when a node is about to end; a returned promise makes it wait (see the runner). */
	beforeEnd?: () => Promise<void> | undefined;
	/** Called before every model request: the place to make the thread's context smaller. */
	beforeRequest?: (thread: Thread) => void | Promise<void>;
	/** Asked while a node goes on: the state table's changes the thread has not been shown (see the runner). */
	tableChanges?: (thread: Thread) => string | undefined;
	/** Receives the loop's events, for live output. */
	onEvent?: (event: AgentEvent) => void;
	/** A node ended and its `end` item is in the file. The thread counts as in the node until this returns. */
	onNodeEnded: (node: string, outcome: NodeOutcome) => void;
	/** A background command ended while the thread was not at work in a node: nobody in the thread can hear of it. */
	onIdleCommandEnded: (notice: string) => void;
}

/** One thread of a process. */
export class Thread {
	readonly id: string;
	readonly workspace: string;
	/** Log entries the thread has been given; undefined before its first node. */
	logSeen: number | undefined;
	/** The summary node the thread's log starts at; undefined while it starts at the log's first node. */
	logSummary: string | undefined;
	/** The state table as the thread was last shown it; undefined while it has been shown none in this run. */
	tableSeen: TableSeen | undefined;
	private readonly options: ThreadOptions;
	private readonly file: ThreadFile;
	private readonly runner: Runner;
	private readonly background: BackgroundCommands;
	/** The node in progress, from its start until `onNodeEnded` has returned. */
	private current: { node: string; done: Promise<void> } | undefined;
	/** The node that was told to wrap up because its window is almost full: once per node. */
	private toldToWrapUp: string | undefined;

	/** Open the thread, writing its leading system message when its file is new. */
	constructor(options: ThreadOptions) {
		this.options = options;
		this.id = options.id;
		this.workspace = options.workspace;
		this.background = new BackgroundCommands(options.background, (notice) => {
			if (this.activity.state === "working") this.runner.steer("harness", notice);
			else options.onIdleCommandEnded(notice);
		});
		const definitions = options.definitions(this.background);
		this.file = new ThreadFile(options.id, options.dir.thread(options.id));
		if (this.file.items.length === 0) this.file.append({ type: "system", message: options.system(definitions) });
		for (const item of this.file.items) {
			if (item.type === "delivered" && item.logUpTo !== undefined) this.logSeen = item.logUpTo;
			else if (item.type === "log_start") {
				this.logSeen = item.logUpTo;
				this.logSummary = item.summary;
			}
		}
		this.runner = new Runner({
			thread: this.file,
			dir: options.dir,
			model: options.modelSetup.model,
			streamFn: options.modelSetup.streamFn,
			tools: wrapToolDefinitions(definitions),
			request: options.modelSetup.request,
			retry: options.retry,
			limits: options.limits,
			windowTokens: options.windowTokens,
			endedThinking: options.endedThinking,
			contextTokens: options.contextTokens,
			beforeEnd: options.beforeEnd,
			beforeRequest: () => options.beforeRequest?.(this),
			tableChanges: () => options.tableChanges?.(this),
			onEvent: options.onEvent,
		});
	}

	/** Every item of the thread's file, oldest first. */
	get items(): readonly ThreadItem[] {
		return this.file.items;
	}

	/** The node in progress, if any. */
	get node(): string | undefined {
		return this.current?.node;
	}

	/** What the thread is doing right now. */
	get activity(): ThreadActivity {
		if (!this.current) return { state: "idle" };
		const working = this.runner.runningNode === this.current.node && !this.runner.ending;
		return { state: working ? "working" : "ending", node: this.current.node };
	}

	/** True while a node is in progress or one of the thread's commands still runs in the background. */
	get busy(): boolean {
		return this.current !== undefined || this.background.running().length > 0;
	}

	/** Tokens the thread's context holds now. */
	get contextTokens(): number {
		return this.runner.contextTokens;
	}

	/** Whole minutes since the thread last got a model reply or a tool result. */
	get quietMinutes(): number {
		return Math.floor((Date.now() - this.runner.lastActivityAt) / 60_000);
	}

	/** The thread as an application may hold it. */
	handle(): ProcessThread {
		return { id: this.id, activity: () => this.activity, steer: (text) => this.steerAsUser(text) };
	}

	/**
	 * Start `node` with `question`. `ahead` appends what the thread is given before the question (with
	 * `give`); it runs once the thread counts as in the node, so a state table rendered there shows it at work.
	 */
	start(node: string, question: string, ahead: () => void): void {
		const started: { node: string; done: Promise<void> } = { node, done: Promise.resolve() };
		this.current = started;
		ahead();
		started.done = this.runner.runNode(node, question).then((outcome) => this.ended(node, outcome));
	}

	/**
	 * End a node that an earlier run of the process left in the middle. Its context cannot be continued
	 * reliably (a tool call may have no result), so it ends as aborted and whoever judges nodes decides.
	 */
	endUnfinished(node: string): void {
		const outcome: NodeOutcome = { status: "stopped", reason: "aborted" };
		this.file.append({ type: "end", node, outcome });
		this.options.onNodeEnded(node, outcome);
	}

	/** Resolves when the node in progress has ended and been reported; at once when there is none. */
	settled(): Promise<void> {
		return this.current?.done ?? Promise.resolve();
	}

	/** Append what the thread is given ahead of its next question. */
	give(item: GivenItem): void {
		// A new start of the log replaces what was delivered before it, a change no model call counts.
		const after = item.type === "log_start" ? this.runner.sizeWith([item]) : undefined;
		this.file.append(item);
		if (after !== undefined) this.runner.contextRebuilt(after);
	}

	/** Queue a steer for the node in progress; it reaches the model after the current batch of tool calls. */
	steer(source: SteerSource, text: string): void {
		this.runner.steer(source, text);
	}

	/** End the node in progress now, recorded as stopped for `reason`, and kill the thread's commands. */
	stop(reason: StopReason): void {
		this.runner.stop(reason);
		this.background.killAll();
	}

	/** Kill the commands still running in the background: nothing further is asked of the thread. */
	close(): void {
		this.background.killAll();
	}

	/** One line per command of the thread that is still running in the background. */
	runningCommands(): string[] {
		return this.background.running();
	}

	/** The display level of each of the thread's own nodes in its context, oldest first. */
	held(): Array<{ node: string; level: 1 | 2 | 3 }> {
		const held = new Map<string, 1 | 2 | 3>();
		for (const item of this.file.items) {
			if (item.type === "question") held.set(item.node, 1);
			else if (item.type === "level") held.set(item.node, item.level);
		}
		return [...held].map(([node, level]) => ({ node, level }));
	}

	/** Tokens the context would hold after `lower` with this lowering, estimated (see the runner's `sizeWith`). */
	sizeAfter(lowering: Lowering): number {
		return this.runner.sizeWith(loweringItems(lowering));
	}

	/**
	 * Lower the levels of the thread's own nodes to fit its window (proposal 3.3.2, case one). The lowering's
	 * table replaces the plans and state tables delivered so far; `after` is what the context then holds
	 * (`sizeAfter`).
	 */
	lower(lowering: Lowering, after: number): void {
		for (const item of loweringItems(lowering)) this.file.append(item);
		this.runner.contextRebuilt(after);
	}

	/** True once the node in progress was told to wrap up: from then on nothing more is lowered for it. */
	get wrappingUp(): boolean {
		return this.current !== undefined && this.toldToWrapUp === this.current.node;
	}

	/** Tell the node in progress, once, to stop and write its answer because nothing more can be lowered. */
	tellToWrapUp(text: string): void {
		const node = this.current?.node;
		if (node === undefined || this.toldToWrapUp === node) return;
		this.toldToWrapUp = node;
		this.runner.steer("harness", text);
	}

	/**
	 * Observation masking (form S with `--context mask`, harness_design.md 3.5): past pi's line, the tool outputs
	 * older than the last MASK_KEPT_TURNS model calls become one-line placeholders naming the files with their
	 * full text, the user's and the assistant's messages stay, and the agent is told so. When that does not bring
	 * the context below the line, it is compacted the conventional way.
	 */
	async maskOrSummarize(): Promise<void> {
		const { windowTokens, dir } = this.options;
		if (!shouldCompact(this.runner.contextTokens, windowTokens, DEFAULT_COMPACTION_SETTINGS)) return;
		const calls = this.file.items.flatMap((item, index) =>
			item.type === "message" && item.message.role === "assistant" ? [index] : [],
		);
		const masked = Math.max(0, ...this.file.items.map((item) => (item.type === "mask" ? item.before : 0)));
		const before = calls.length > MASK_KEPT_TURNS ? calls[calls.length - MASK_KEPT_TURNS] : 0;
		if (before <= masked) {
			await this.summarize("nothing_new");
			return;
		}
		const added: ThreadItem[] = [
			{ type: "mask", before },
			{ type: "steer", node: this.current?.node ?? "", source: "harness", text: maskedNotice(dir.root) },
		];
		const after = this.runner.sizeWith(added);
		if (shouldCompact(after, windowTokens, DEFAULT_COMPACTION_SETTINGS)) {
			await this.summarize("not_enough");
			return;
		}
		for (const item of added) this.file.append(item);
		this.runner.contextRebuilt(after);
	}

	/**
	 * Conventional compaction, for the forms without display levels (harness_design.md 3.5): a no-op below pi's line.
	 * `masking` says why observation masking compacts instead, for the record.
	 */
	async summarize(masking?: "not_enough" | "nothing_new"): Promise<void> {
		const after = await compactConventionally({
			thread: this.file,
			outputs: this.options.dir.outputs,
			contextTokens: this.runner.contextTokens,
			windowTokens: this.options.windowTokens,
			modelSetup: this.options.modelSetup,
			usagePath: this.options.dir.usage,
			who: this.id,
			node: this.current?.node ?? "",
			...(masking === undefined ? {} : { masking }),
		});
		if (after !== undefined) this.runner.contextRebuilt(after);
	}

	// A steer of the user goes straight into the node in progress (proposal 3.2); without one there is
	// nothing it could be part of, and the caller sends the message to the process instead.
	private steerAsUser(text: string): boolean {
		if (this.activity.state !== "working") return false;
		this.runner.steer("user", text);
		return true;
	}

	private ended(node: string, outcome: NodeOutcome): void {
		this.options.onNodeEnded(node, outcome);
		this.current = undefined;
	}
}
