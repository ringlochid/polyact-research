// A PolyAct process: its threads, the scheduler's event queue, and the one loop that wakes the scheduler
// and delivers what a committed wake sent (harness_design.md 3.6).

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import type { AgentEvent } from "@earendil-works/pi-agent-core";
import type { SystemMessage } from "@earendil-works/pi-ai";
import { getAgentDir } from "../../../config.ts";
import type { ToolDefinition } from "../../extensions/types.ts";
import { loadProjectContextFiles } from "../../resource-loader.ts";
import { createLocalBashOperations } from "../../tools/bash.ts";
import { wrapToolDefinitions } from "../../tools/tool-definition-wrapper.ts";
import type { Process, ProcessEnd, ProcessThread } from "../application.ts";
import { judgedNodeQa, renderLogSegment } from "../render/log.ts";
import { summarizeNode } from "../render/node-summary.ts";
import { type NodeQa, schedulerNodeOpening, threadNodeText } from "../render/node-text.ts";
import { renderPlan } from "../render/plan.ts";
import { renderBusyNodes, renderEvents, renderOwnSize } from "../render/scheduler-context.ts";
import {
	renderOwnContext,
	renderStateTable,
	renderTableChanges,
	type TableChanges,
	type ThreadRuntime,
	tableSeen,
} from "../render/state-table.ts";
import type { EndedThinking } from "../render/thread-context.ts";
import { estimateTokens, tokensOfChars } from "../render/token-estimate.ts";
import type { IntermediateReplies } from "../runtime/intermediate-replies.ts";
import type { ModelSetup } from "../runtime/model-setup.ts";
import type { RetrySettings, RunnerLimits } from "../runtime/runner.ts";
import { buildSystemMessage } from "../runtime/system-message.ts";
import { type LevelChange, type Lowering, Thread } from "../runtime/thread.ts";
import { DataFile, type SendRecord } from "../store/data-file.ts";
import { EventLog, type NumberedEvent } from "../store/event-log.ts";
import type { ProcessDir } from "../store/process-dir.ts";
import { buildProcessView, nextSchedulerNumber, type ProcessView, SHARED_WORKSPACE } from "../store/process-view.ts";
import type { NodeOutcome, StopReason } from "../store/thread-file.ts";
import { readUsage } from "../store/usage-log.ts";
import { BackgroundCommands, type BackgroundSettings } from "../tools/background-commands.ts";
import { createMountToolDefinition, type MountInput } from "../tools/mount-tool.ts";
import {
	createSchedulerToolDefinitions,
	SCHEDULER_TOOL_NAMES,
	type SchedulerActions,
} from "../tools/scheduler-tools.ts";
import {
	createTaskProgramToolDefinition,
	type RunTaskProgram,
	runProgram,
	TASK_PROGRAM_TOOL,
	TASK_PROGRAMS_SECTION,
	type TaskProgramInput,
} from "../tools/task-program-tool.ts";
import type { Todo } from "../tools/todo-tool.ts";
import { createWorkToolDefinitions, type WorkTarget } from "../tools/work-tools.ts";
import type { TaskEnvironment } from "../workspace/execution-environment.ts";
import { type FilesLayout, openWorkspaces, type Workspaces } from "../workspace/workspaces.ts";
import { forwardEvents } from "./forward.ts";
import { logFullEvent } from "./log-summary.ts";
import { Mounts } from "./mounts.ts";
import { polyactPrompt, type SchedulerForm } from "./prompt.ts";
import { type HeldNode, type PlannedLevel, planCompaction } from "./thread-compaction.ts";
import { type FailedWake, Wake } from "./wake.ts";

/** What a process works on (harness_design.md 3.7). */
export type ProcessFiles =
	/** The directory the user started the process in: the shared copy. Workspaces are checked out under `workspaceRoot`. */
	| { kind: "directory"; cwd: string; workspaceRoot: string }
	/** Several tasks, each with its files in a place of its own; every call of a work tool names its task. */
	| { kind: "tasks"; tasks: TaskEnvironment[] };

export interface ProcessOptions {
	/** P decides everything by model; T and F fix part of the scheduler's behaviour. */
	form: SchedulerForm;
	dir: ProcessDir;
	/** The process's id: sets its workspace branches apart from another process's. */
	processId: string;
	files: ProcessFiles;
	/** The threads' model. */
	modelSetup: ModelSetup;
	/**
	 * The scheduler's model under the scheduler's own cache key: the threads' model, unless the process mixes
	 * two. Which key a wake goes by is decided wake by wake (see `schedulerSetup`).
	 */
	schedulerModelSetup: ModelSetup;
	retry: RetrySettings;
	/** Limits of one thread node, and of one scheduler wake. */
	threadLimits: RunnerLimits;
	schedulerLimits: RunnerLimits;
	/** The context window sizes are measured against. */
	windowTokens: number;
	/** Whether a thread keeps the thinking of its ended nodes. Fixed for the life of the process. */
	endedThinking: EndedThinking;
	/** When a thread's command moves to the background, and when it is killed. */
	background: BackgroundSettings;
	/** Whether the threads have the `todo` checklist. Fixed for the life of the process. */
	todo: Todo;
	/** Whether the threads are asked for intermediate replies. Fixed for the life of the process. */
	intermediateReplies: IntermediateReplies;
	/** Which changes of the state table a thread at work is shown. Fixed for the life of the process. */
	tableChanges: TableChanges;
	/**
	 * The programs the task provides for whoever works on it, by name; none for most tasks. The scheduler runs
	 * them with `task_program` (tools/task-program-tool.ts). Fixed for the life of the process.
	 */
	taskPrograms: readonly string[];
	/**
	 * What the task's programs printed about themselves when the process was created, as every context's system
	 * prompt has it (tools/task-program-tool.ts); empty when the process was given no way of asking them.
	 */
	taskProgramUsage: string;
	/** Receives each scheduler reply marked [to user] as soon as it is written. */
	onToUser?: (text: string) => void;
	/** Receives the loop events of the scheduler ("scheduler") and of every thread (its name). */
	onProgress?: (who: string, event: AgentEvent) => void;
	/** Receives how each node of a thread ended. */
	onNodeEnded?: (thread: string, node: string, outcome: NodeOutcome) => void;
}

// A wake that keeps failing on the same events would otherwise spend without end.
const MAX_FAILED_WAKES = 3;

// How long the threads that a wake opened wait for the first of them (see `deliver`). A first reply takes three
// to eight seconds; after twenty the first thread is retrying or hung, and waiting on costs more than it saves.
const LEAD_WAIT_MS = 20_000;

// pi's reserve: a context is at its limit when it comes this close to the window (harness_design.md 3.5).
const WINDOW_RESERVE = 16_384;

// A compaction is enough when it brings the context down to this share of the limit; one that only just
// gets below the line would be repeated, and paid for, a few calls later. My choice, left to the experiments.
const ENOUGH_SHARE = 0.8;

// What a thread is told when its context was lowered, by tier (thread-compaction.ts). After tier 2 the way back
// to one output is its file: a thread that was only told to mount brought its whole running node back, and
// the context was lowered again at once.
const COMPACTED: Record<1 | 2, string> = {
	1: "Your context was compacted to fit the window: your earlier nodes are shown shorter now. Mount one of them to see more of it.",
	2: "Your context was compacted to fit the window: the tool outputs you have had so far in this node are one-line placeholders now, and your earlier nodes are down to question and answer. A placeholder names the file with the full output. Read that file to get one output back, and only the outputs you still need: what you read fills the context again.",
};

// The sections follow pi's summary prompt (harness_design.md 3.5): this answer is all that is left of the node.
const WRAP_UP_REMINDER =
	"Your context window is almost full. Stop working and write your answer now, so that a new thread can continue from it: the goal, constraints and preferences, progress (done, in progress, blocked), key decisions, next steps, and what must be kept. Copy exact file paths, function names and error texts. Say plainly that the work is unfinished.";

/** One process: a scheduler that is woken by events, and the threads it sends questions to. */
export class PolyActProcess implements Process {
	private readonly options: ProcessOptions;
	private readonly data: DataFile;
	private readonly events: EventLog;
	private readonly system: SystemMessage;
	/** The workspaces of the directory; undefined when the process works on tasks. */
	private readonly workspaces: Workspaces | undefined;
	/** The tasks the process works on; none when it works on a directory. */
	private readonly tasks: TaskEnvironment[];
	private readonly opened = new Map<string, Thread>();
	/** Tokens each context held after its last successful model call before this run. */
	private readonly earlierContext = new Map<string, number>();
	// The threads a wake opened at once (see `deliver`): what each of the later ones waits for before its first
	// request, and how the first one lets them go.
	private readonly waitsForLead = new Map<string, Promise<void>>();
	private readonly leads = new Map<string, () => void>();
	private readonly mounts: Mounts;
	private wake: Wake | undefined;
	private wakeEnded: Promise<void> | undefined;
	/** What failed attempts at the pending events already told the user. */
	private saidToUser: string[] = [];
	private stopped: StopReason | undefined;
	private wakeLoop: (() => void) | undefined;

	/** Open the process in `options.dir`, creating its shared system message when it is new. */
	constructor(options: ProcessOptions) {
		this.options = options;
		this.data = new DataFile(options.dir.nodes);
		this.events = new EventLog(options.dir.events);
		const files = options.files;
		this.tasks = files.kind === "tasks" ? files.tasks : [];
		this.workspaces =
			files.kind === "directory"
				? openWorkspaces({ cwd: files.cwd, root: files.workspaceRoot, processId: options.processId })
				: undefined;
		this.mounts = new Mounts({
			data: this.data,
			dir: options.dir,
			windowTokens: options.windowTokens,
			threadItems: (thread) => this.thread(thread).items,
		});
		this.system = this.openSystemMessage();
		for (const row of readUsage(options.dir.usage)) {
			if (row.stopReason !== "error" && row.stopReason !== "aborted") {
				this.earlierContext.set(row.who, row.prompt + row.output);
			}
		}
		const view = this.view();
		for (const thread of view.threads.values()) this.openThread(thread.id, thread.workspace, view);
	}

	/** Queue a message of the user for the scheduler. */
	submit(text: string): void {
		this.events.add({ type: "user", id: this.events.nextUserId(), text });
		this.wakeLoop?.();
	}

	/** The threads the scheduler has opened so far. */
	threads(): ProcessThread[] {
		return [...this.opened.values()].map((thread) => thread.handle());
	}

	/** Stop everything in progress; `runUntilIdle` returns once the threads have ended their nodes. */
	stop(reason: StopReason): void {
		this.stopped ??= reason;
		this.wake?.abort();
		for (const thread of this.opened.values()) thread.stop(reason);
		this.wakeLoop?.();
	}

	/** Kill the commands threads left running in the background. */
	close(): void {
		for (const thread of this.opened.values()) thread.close();
	}

	/**
	 * Wake the scheduler for the waiting events, again and again, until no thread is running and no event
	 * is waiting. This is the only consumer of the event queue.
	 */
	async runUntilIdle(): Promise<ProcessEnd> {
		this.resume();
		let failures = 0;
		for (;;) {
			if (this.stopped) {
				await Promise.all([...this.opened.values()].map((thread) => thread.settled()));
				return { status: "stopped", reason: this.stopped };
			}
			const pending = this.wakeable();
			if (pending.length === 0) {
				// A command in the background is work in progress too: its end is an event.
				if (![...this.opened.values()].some((thread) => thread.busy)) return { status: "idle" };
				await new Promise<void>((resolve) => {
					this.wakeLoop = resolve;
				});
				continue;
			}
			const failed = await this.runWake(pending);
			if (failed === undefined) failures = 0;
			else if (!this.stopped) {
				// The same events make the same context: a wake that did not fit the window is not tried again
				// (proposal 3.3.2). Any other failure may pass, so it is.
				if (failed.cause === "over_window" || ++failures >= MAX_FAILED_WAKES) {
					// Nobody is left to judge what the threads at work would still do: their nodes end here too.
					// Left running, they went on calling the model until each had finished on its own.
					for (const thread of this.opened.values()) thread.stop("aborted");
					await Promise.all([...this.opened.values()].map((thread) => thread.settled()));
					return { status: "failed", error: failed.error };
				}
			}
		}
	}

	// The waiting events the scheduler is woken for now. A full log comes first and alone: that wake only
	// writes the summary, and the wake after it judges the rest from the shorter log. A forwarding scheduler
	// takes one message of the user at a time and none while its thread is at work: the message waits and
	// becomes the next question, which is what the single agent does with it. Forwarded as a steer, three
	// tasks sent one by one ended up in one node, and F is there to be compared with the single agent.
	private wakeable(): NumberedEvent[] {
		const pending = this.events.pending();
		const full = pending.find((numbered) => numbered.event.type === "log_full");
		if (full) return [full];
		if (this.options.form !== "F") return pending;
		let free = this.opened.values().next().value?.node === undefined;
		return pending.filter((numbered) => {
			if (numbered.event.type !== "user") return true;
			const taken = free;
			free = false;
			return taken;
		});
	}

	private view(): ProcessView {
		return buildProcessView(this.data.records);
	}

	// The message is stored so that a context opened later starts with the same bytes as the first one.
	private openSystemMessage(): SystemMessage {
		const { dir, files } = this.options;
		if (existsSync(dir.system)) return JSON.parse(readFileSync(dir.system, "utf8")) as SystemMessage;
		const cwd = files.kind === "directory" ? files.cwd : undefined;
		const message = buildSystemMessage({
			cwd,
			definitions: this.definitions(
				this.target(SHARED_WORKSPACE),
				new BackgroundCommands(this.options.background, () => {}),
				{ mount: () => "" },
			),
			// A task's project files are in its container, at a commit of its own: none is loaded.
			contextFiles: cwd === undefined ? [] : loadProjectContextFiles({ cwd, agentDir: getAgentDir() }),
			sharedSections: {
				polyact: polyactPrompt(
					this.options.form,
					files.kind,
					this.options.todo,
					this.options.intermediateReplies,
					this.options.tableChanges,
					this.options.taskPrograms,
				),
				// A section of its own, so that the single agent is given the same words under the same tag.
				...(this.options.taskProgramUsage.length > 0
					? { [TASK_PROGRAMS_SECTION]: this.options.taskProgramUsage }
					: {}),
			},
		});
		mkdirSync(dirname(dir.system), { recursive: true });
		writeFileSync(dir.system, `${JSON.stringify(message)}\n`, "utf8");
		return message;
	}

	// The one tool list of the process, in its fixed order. Which tools act, and on what, differs by context.
	private definitions(
		target: WorkTarget,
		background: BackgroundCommands,
		bindings: { scheduler?: SchedulerActions; mount: (input: MountInput) => string; program?: RunTaskProgram },
	): ToolDefinition<any, any>[] {
		const programs = this.options.taskPrograms;
		return [
			...createWorkToolDefinitions(target, background, this.options.todo),
			...createSchedulerToolDefinitions(bindings.scheduler, this.layout()),
			createMountToolDefinition(bindings.mount),
			// Declared only to a process whose task has programs of its own, so every other process keeps its tool list.
			...(programs.length === 0
				? []
				: [
						createTaskProgramToolDefinition(
							programs,
							this.workspaces ? undefined : this.tasks.map((task) => task.id),
							bindings.program,
						),
					]),
		];
	}

	// Runs one of the task's own programs where a thread's bash would run it: in the shared copy of the files, or
	// in the container of the task the call names. The command has passed the tool's check.
	private async runTaskProgram(input: TaskProgramInput, signal: AbortSignal | undefined): Promise<string> {
		const { files } = this.options;
		const place =
			files.kind === "directory" ? { cwd: files.cwd } : this.tasks.find((task) => task.id === input.task?.trim());
		if (!place) {
			throw new Error(`There is no task "${input.task}". Tasks: ${this.tasks.map((task) => task.id).join(", ")}.`);
		}
		const operations = ("operations" in place ? place.operations?.bash : undefined) ?? createLocalBashOperations();
		const { printed, exitCode } = await runProgram(operations, place.cwd, input.command, signal);
		const ended = exitCode === 0 ? "" : `\n(exit code ${exitCode})`;
		return `${printed.length > 0 ? printed : "(no output)"}${ended}`;
	}

	// What the work tools of a thread in `workspace` act on.
	private target(workspace: string): WorkTarget {
		const cwd = this.workspaces?.ensure(workspace);
		if (cwd !== undefined) return { kind: "directory", cwd };
		return { kind: "tasks", tasks: this.tasks, processRoot: this.options.dir.root };
	}

	// The scheduler's work tools are declared like everyone's. Of them it may only use read, and only on the
	// process's own files: its tools are rooted there.
	private schedulerTarget(): WorkTarget {
		const root = this.options.dir.root;
		if (this.workspaces) return { kind: "directory", cwd: root };
		return { kind: "tasks", tasks: this.tasks.map((task) => ({ id: task.id, cwd: root })), processRoot: root };
	}

	private layout(): FilesLayout {
		if (!this.workspaces) return "task_containers";
		return this.workspaces.isolated ? "worktrees" : "one_copy";
	}

	private openThread(id: string, workspace: string, view: ProcessView): Thread {
		const thread: Thread = new Thread({
			id,
			workspace,
			dir: this.options.dir,
			definitions: (background) =>
				this.definitions(this.target(workspace), background, {
					mount: (input) => this.mounts.read(id, input, this.room(thread.contextTokens)),
				}),
			system: () => this.system,
			modelSetup: this.threadSetup(id, view),
			retry: this.options.retry,
			limits: this.options.threadLimits,
			windowTokens: this.options.windowTokens,
			endedThinking: this.options.endedThinking,
			background: this.options.background,
			contextTokens: this.earlierContext.get(id),
			// A thread cannot end while the awake scheduler has an uncommitted steer for it (harness_design.md 3.4).
			beforeEnd: () => (this.wake?.holds(id) ? this.wakeEnded : undefined),
			beforeRequest: async () => {
				const lead = this.waitsForLead.get(id);
				this.waitsForLead.delete(id);
				await lead;
				// F is checked against S, so it meets the window's limit the way S does.
				return this.options.form === "F" ? thread.summarize() : this.fitWindow(thread);
			},
			tableChanges: () => this.tableChanges(thread),
			onEvent: (event) => {
				if (event.type === "message_end" && event.message.role === "assistant") this.leads.get(id)?.();
				this.options.onProgress?.(id, event);
			},
			onNodeEnded: (node, outcome) => this.nodeEnded(thread, node, outcome),
			// Nobody in the thread can hear of it, so the scheduler does (harness_design.md 3.8).
			onIdleCommandEnded: (notice) => {
				this.events.add({ type: "command_done", thread: id, text: notice });
				this.wakeLoop?.();
			},
		});
		this.opened.set(id, thread);
		return thread;
	}

	private thread(id: string): Thread {
		const thread = this.opened.get(id);
		// Every thread of the view is opened by the constructor or by the delivery that created it.
		if (!thread) throw new Error(`No thread ${id}`);
		return thread;
	}

	// Tokens a context that holds `contextTokens` can still take before it is at its limit.
	private room(contextTokens: number): number {
		return this.options.windowTokens - WINDOW_RESERVE - contextTokens;
	}

	// Picks up what an earlier run of the process left unfinished (harness_design.md 3.6, "committed, not read").
	private resume(): void {
		const view = this.view();
		for (const node of view.nodes.values()) {
			if (node.kind !== "thread" || node.status !== "running") continue;
			const thread = this.thread(node.thread);
			if (thread.node !== undefined) continue;
			const asked = thread.items.some((item) => item.type === "question" && item.node === node.id);
			if (asked) thread.endUnfinished(node.id);
			else this.startNode(thread, node.id, node.question, view);
		}
	}

	// Returns a wake that failed. A failed wake committed nothing, so its events stay queued.
	private async runWake(pending: NumberedEvent[]): Promise<FailedWake | undefined> {
		const { dir, windowTokens } = this.options;
		if (this.options.form === "F") {
			this.forward(pending);
			return undefined;
		}
		this.removeMergedWorkspaces();
		const view = this.view();
		const node = `S${nextSchedulerNumber(this.data.records)}`;
		// A failed attempt leaves its process file behind; the next attempt gets a file of its own.
		let batch = node;
		for (let attempt = 2; existsSync(dir.scheduler(batch)); attempt += 1) batch = `${node}.${attempt}`;
		const events = pending.map((numbered) => numbered.event);
		// The next wake reads from the cache what this wake's request has before its last message
		// (harness_design.md 3.2). The log grows by this wake's own node, which opens with the events that woke
		// it. When those are messages of the user alone, the opening is known now and nothing enters the log
		// before it, so it is shown at the log's end and the next wake's log goes on from there. An answer a wake
		// judges enters the log before the wake's node (`applyBatch`): such a wake shows its events in full.
		const opensLog = events.every((event) => event.type === "user");
		const logged = renderLogSegment(view);
		const log = opensLog
			? [logged, schedulerNodeOpening(node, events)].filter((text) => text.length > 0).join("\n\n")
			: logged;
		const state = [renderBusyNodes(this.busyNodes()), renderPlan(view.plan), this.stateTable(view)].join("\n\n");
		const question = renderEvents(view, node, events, this.saidToUser, opensLog ? "in_log" : "in_full");
		// The scheduler has no row in the table, so it is told its own size in a line after it: an estimate of
		// everything the wake starts with, taken the way a context no model call has counted is.
		const own = tokensOfChars(JSON.stringify(this.system).length + log.length + state.length + question.length);

		const wake: Wake = new Wake({
			node,
			batch,
			events,
			view,
			system: this.system,
			log,
			state: `${state}\n\n${renderOwnSize(own, windowTokens)}`,
			question,
			data: this.data,
			dir,
			modelSetup: this.options.schedulerModelSetup,
			tools: (actions) =>
				wrapToolDefinitions(
					// The scheduler never runs a command; the registry only completes the tool list.
					this.definitions(this.schedulerTarget(), new BackgroundCommands(this.options.background, () => {}), {
						scheduler: actions,
						mount: (input) => this.mounts.read(batch, input, this.room(wake.contextTokens)),
						program: (input, signal) => this.runTaskProgram(input, signal),
					}),
				),
			allowedTools: new Set([
				...SCHEDULER_TOOL_NAMES,
				"mount",
				...(this.options.taskPrograms.length === 0 ? [] : [TASK_PROGRAM_TOOL]),
			]),
			retry: this.options.retry,
			limits: this.options.schedulerLimits,
			windowTokens,
			files: this.layout(),
			reuseThreads: this.options.form === "P",
			activity: (thread) => this.opened.get(thread)?.activity ?? { state: "idle" },
			// Nothing wakes the scheduler again once this wake commits: no thread at work or with a command still
			// running, and no event came in while it was awake.
			comesToRest: () =>
				![...this.opened.values()].some((thread) => thread.busy) && this.events.pending().length <= pending.length,
			onToUser: this.options.onToUser,
			onEvent: (event) => this.options.onProgress?.("scheduler", event),
		});
		let release = (): void => {};
		this.wakeEnded = new Promise<void>((resolve) => {
			release = resolve;
		});
		this.wake = wake;
		const result = await wake.run();
		if (result.status === "committed") {
			this.events.markHandled(pending, node);
			this.saidToUser = [];
			const committed = this.view();
			writeFileSync(dir.plan, `${JSON.stringify(committed.plan ?? { items: [] }, null, "\t")}\n`, "utf8");
			// Steers are queued before the held threads are released, so a released thread finds its steer.
			this.deliver(result.sends, committed);
			// The log grows only here, so here it is measured: past its share of the window, the next wake sums it up.
			const full = logFullEvent(committed, windowTokens);
			if (full) this.events.add(full);
		} else {
			this.saidToUser.push(...result.saidToUser);
		}
		this.wake = undefined;
		release();
		return result.status === "failed" ? result : undefined;
	}

	// The model setup, and with it the cache key, of a thread. The scheduler's requests go by a key of their
	// own, on which it keeps its log in the cache while many threads crowd theirs (command.ts). The process's
	// first thread joins the scheduler on that key when the wake that opened it opened no other: in a process
	// with one thread nothing crowds a key, and on one key the two wakes and the thread read from each other
	// the start they share, which under two keys they seldom do. The scheduler does
	// not join the threads instead: its first wake would then go by their key, and when that wake opens many
	// threads the later wakes cannot go on from what it left (harness_design.md 3.2, "cache key"). A scheduler
	// on another model shares no cache with the threads under any key.
	private threadSetup(id: string, view: ProcessView): ModelSetup {
		const { modelSetup, schedulerModelSetup } = this.options;
		if (schedulerModelSetup.model.id !== modelSetup.model.id) return modelSetup;
		const [first, second] = view.threads.values();
		const openedAlone = first?.id === id && second?.openedBy !== first.openedBy;
		return openedAlone ? schedulerModelSetup : modelSetup;
	}

	// Form F: the wake of a scheduler that only forwards; code does it, no model is called.
	private forward(pending: NumberedEvent[]): void {
		const node = `S${nextSchedulerNumber(this.data.records)}`;
		const forwarded = forwardEvents({
			node,
			batch: node,
			events: pending.map((numbered) => numbered.event),
			records: this.data.records,
			view: this.view(),
		});
		for (const record of forwarded.records) this.data.append(record);
		this.events.markHandled(pending, node);
		for (const text of forwarded.toUser) this.options.onToUser?.(text);
		const sends = forwarded.records.filter((record) => record.type === "send");
		this.deliver(sends, this.view());
	}

	private deliver(sends: readonly SendRecord[], view: ProcessView): void {
		this.leadFirst(sends.flatMap((send) => (send.opens && send.delivery === "question" ? [send.thread] : [])));
		for (const send of sends) {
			const thread = send.opens
				? this.openThread(send.thread, send.opens.workspace, view)
				: this.thread(send.thread);
			if (send.delivery === "question") {
				this.startNode(thread, send.node, send.text, view);
				continue;
			}
			const activity = thread.activity;
			// The node ended at a limit or with an error while the scheduler was awake: nobody is left to
			// read the steer. The event of that ending tells the next wake.
			if (activity.state !== "working" || activity.node !== send.node) continue;
			// A steer arrives alone: what entered the log since the thread's question reaches it with its next
			// question (proposal 3.4), and until then the state table's changes name the nodes that ended. Sent
			// with the log's new part, a steer that came after the log had been summarised brought the whole log
			// from the summary on, on top of the log the thread had: three such steers into one node left a thread
			// with four logs, 62K tokens against a window of 60K, and its node failed for the window.
			thread.steer("scheduler", send.text);
		}
	}

	// The threads that one wake opens start from the same bytes: the tools, the system prompt and the log. The
	// first of them sends its request at once; the others send theirs when its first reply is in, and read that
	// start from the cache. Sent at the same moment, many of them read nothing of it; sent after the first reply,
	// all of them do. A fixed head start is not enough: requests sent 1.5 seconds after the first one can still
	// read nothing. A thread of form T is given no log, so it has nothing to wait for.
	private leadFirst(opened: string[]): void {
		if (opened.length < 2 || this.options.form === "T") return;
		const [lead, ...others] = opened;
		const replied = new Promise<void>((resolve) => {
			const timer = setTimeout(resolve, LEAD_WAIT_MS);
			this.leads.set(lead, () => {
				clearTimeout(timer);
				this.leads.delete(lead);
				resolve();
			});
		});
		for (const thread of others) this.waitsForLead.set(thread, replied);
	}

	// What changed in the state table since `thread` was last shown it (proposal 3.7): the rows, the threads
	// that were closed, and its own size once it has grown into the next quarter of its limit (a thread otherwise
	// sees its size only when a question or a compaction brings it a whole table). The thread's runner asks while
	// the node goes on anyway, so a change costs no model call of its own. A thread of form T is given nothing but
	// its question, and it was never shown a table.
	private tableChanges(thread: Thread): string | undefined {
		const seen = thread.tableSeen;
		if (seen === undefined) return undefined;
		const quarter = this.contextQuarter(thread);
		const changed = seen.records !== this.data.records.length;
		if (!changed && quarter <= seen.contextQuarter) return undefined;
		const view = this.view();
		thread.tableSeen = tableSeen(view, this.data.records.length, quarter);
		const rows = changed ? renderTableChanges(view, seen, this.options.tableChanges, thread.id) : undefined;
		if (rows === undefined && quarter <= seen.contextQuarter) return undefined;
		const size = renderOwnContext(thread.contextTokens, this.options.windowTokens - WINDOW_RESERVE);
		return rows === undefined ? size : `${rows}\n${size}`;
	}

	private contextQuarter(thread: Thread): number {
		return Math.floor((thread.contextTokens / (this.options.windowTokens - WINDOW_RESERVE)) * 4);
	}

	// A question arrives behind what the thread has not seen yet: the new part of the log, the plan and the
	// state table (harness_design.md 3.2). The log is a message of its own; the plan, the table and the
	// question are shown as one (see renderThreadContext).
	private startNode(thread: Thread, node: string, question: string, view: ProcessView): void {
		this.workspaces?.ensure(thread.workspace);
		const next = `Question ${node} from the scheduler follows.`;
		thread.start(node, question, () => {
			if (this.options.form === "T") {
				// The form of an ordinary subagent: nothing but where it works and the question.
				thread.give({ type: "delivered", kind: "table", text: `${this.role(thread)} ${next}` });
				return;
			}
			this.giveLog(thread, view);
			if (view.plan) thread.give({ type: "delivered", kind: "plan", text: renderPlan(view.plan) });
			// The thread counts as in the node by now, so its own row of the table shows it at work.
			const text = `${this.stateTable(view, thread.id)}\n\n${this.role(thread)} ${next}`;
			thread.give({ type: "delivered", kind: "table", text });
			thread.tableSeen = tableSeen(view, this.data.records.length, this.contextQuarter(thread));
		});
	}

	// The end of a thread's context says which thread it is and where it works (harness_design.md 3.3):
	// the system message is shared, so it cannot.
	private role(thread: Thread): string {
		const target = this.target(thread.workspace);
		const shared = this.target(SHARED_WORKSPACE);
		const outputFiles = `The files that placeholders name are under ${this.options.dir.root}`;
		if (target.kind === "tasks" || shared.kind === "tasks") {
			return `You are thread ${thread.id}. Your tools act in the container of the task you name in \`task\`. ${outputFiles} on the harness's machine; read reaches them whatever the task.`;
		}
		return [
			`You are thread ${thread.id}. Your working directory is ${target.cwd} (workspace ${thread.workspace}).`,
			...(thread.workspace === SHARED_WORKSPACE ? [] : [`The shared copy of the files is ${shared.cwd}.`]),
			`${outputFiles}.`,
		].join(" ");
	}

	// What a thread is given of the log, which is ahead of a question and at no other time. Usually the part it
	// has not seen. Once the log has been summarised since the thread's own log began, the thread starts from
	// the summary too (proposal 3.3.2, case two): the log from the summary node on takes the place of every
	// segment it was given before, at the price of its cache, once. A thread at work is never switched; it is
	// switched here.
	private giveLog(thread: Thread, view: ProcessView): void {
		const summary = view.summary?.node;
		if (summary === undefined || thread.logSummary === summary) {
			const text = renderLogSegment(view, { after: thread.logSeen, exceptThread: thread.id });
			if (text.length > 0) thread.give({ type: "delivered", kind: "log", text, logUpTo: view.log.length });
			thread.logSeen = view.log.length;
			return;
		}
		const text = renderLogSegment(view, { exceptThread: thread.id });
		thread.give({ type: "log_start", summary, text, logUpTo: view.log.length });
		thread.logSummary = summary;
		thread.logSeen = view.log.length;
	}

	// The node's answer becomes a fact in the data at once; the event asks the scheduler to judge it.
	private nodeEnded(thread: Thread, node: string, outcome: NodeOutcome): void {
		// A first thread that ended without a reply (a failed call, a stop) holds the others no longer.
		this.leads.get(thread.id)?.();
		const summary = summarizeNode(thread.items, { id: node, thread: thread.id }, outcome);
		const workspaceCommit = this.workspaces?.head(thread.workspace);
		this.data.append({
			type: "answer",
			node,
			thread: thread.id,
			outcome,
			parts: summary.parts,
			sizes: summary.sizes,
			items: summary.items,
			...(workspaceCommit === undefined ? {} : { workspaceCommit }),
		});
		if (outcome.status === "answered") this.events.add({ type: "answer", node, thread: thread.id });
		else {
			const error = outcome.status === "failed" ? outcome.error : `stopped (${outcome.reason.replace("_", " ")})`;
			this.events.add({ type: "failed", thread: thread.id, node, error });
		}
		this.options.onNodeEnded?.(thread.id, node, outcome);
		this.wakeLoop?.();
	}

	// Lowers the levels of a thread's own nodes when its context has reached the limit (harness_design.md 3.5).
	// Runs before the thread's next model request. The scheduler cannot ask for it: a thread whose context
	// has grown is left, and the work goes to a new thread, which starts from the log.
	private fitWindow(thread: Thread): void {
		// The reminder is sent when nothing more can be lowered by much. Lowering again after it would save the
		// little the node has read since and rebuild the whole cache for it, at every request of a node that
		// does not stop; so the node is left as it is, to write its answer or to fail for the window.
		if (thread.wrappingUp) return;
		const limit = this.options.windowTokens - WINDOW_RESERVE;
		const used = thread.contextTokens;
		if (used < limit) return;

		const view = this.view();
		// Only the state table is renewed; what entered the log meanwhile arrives with the next question.
		const table = `${this.stateTable(view, thread.id)}\n\n${this.role(thread)}`;
		const lowering = (tier: 1 | 2, planned: readonly PlannedLevel[]): Lowering => ({
			tier,
			changes: planned.map((change): LevelChange => {
				if (change.level === 2) return { node: change.node, level: 2 };
				const node = view.nodes.get(change.node);
				// Only ended nodes go to level 3, and an ended node has its answer in the data.
				if (node?.kind !== "thread") throw new Error(`No node ${change.node}`);
				return { node: change.node, level: 3, text: threadNodeText(judgedNodeQa(node)) };
			}),
			table: `${COMPACTED[tier]}\n\n${table}`,
		});
		// A running node keeps growing in full after it was lowered, so it can always be lowered again.
		const nodes = thread.held().map(({ node, level }): HeldNode => {
			const running = node === thread.node;
			return { id: node, level: running ? 1 : level, running };
		});
		// What a tier leaves is the context rendered with its changes: besides the nodes' steps, a lowering drops
		// thinking and the plans and tables delivered before, which no size of a node holds.
		const plan = planCompaction(nodes, used, limit * ENOUGH_SHARE, (tier, planned) =>
			thread.sizeAfter(lowering(tier, planned)),
		);
		if (plan.changes.length > 0) {
			thread.lower(lowering(plan.tier, plan.changes), plan.after);
			thread.tableSeen = tableSeen(view, this.data.records.length, this.contextQuarter(thread));
		}
		if (!plan.enough) thread.tellToWrapUp(WRAP_UP_REMINDER);
	}

	// A workspace whose changes are all in the shared copy and that no running thread uses is removed
	// (proposal 3.6). A thread that works in it again gets it checked out afresh.
	private removeMergedWorkspaces(): void {
		for (const name of this.freeWorkspaces()) {
			if (!this.workspaces?.hasUnmerged(name)) this.workspaces?.remove(name);
		}
	}

	private freeWorkspaces(): string[] {
		const all = new Set<string>();
		const inUse = new Set<string>();
		for (const thread of this.opened.values()) {
			all.add(thread.workspace);
			if (thread.node !== undefined) inUse.add(thread.workspace);
		}
		return [...all].filter((name) => name !== SHARED_WORKSPACE && !inUse.has(name));
	}

	private busyNodes(): NodeQa[] {
		const busy: NodeQa[] = [];
		for (const thread of this.opened.values()) {
			const id = thread.node;
			if (id === undefined) continue;
			const summary = summarizeNode(thread.items, { id, thread: thread.id });
			busy.push({
				id,
				thread: thread.id,
				question: summary.question,
				parts: summary.parts,
				latestCall: summary.latestCall,
			});
		}
		return busy;
	}

	private stateTable(view: ProcessView, reader?: string): string {
		const threads = new Map<string, ThreadRuntime>();
		for (const thread of this.opened.values()) threads.set(thread.id, this.runtime(thread));
		const lastNode = (workspace: string): string => {
			const nodes = [...view.threads.values()].filter((thread) => thread.workspace === workspace);
			return nodes.flatMap((thread) => thread.nodes).at(-1) ?? "-";
		};
		return renderStateTable({
			view,
			threads,
			pending: (this.wake?.pendingQuestions() ?? []).map((send) => ({
				node: send.node,
				thread: send.thread,
				title: send.title,
			})),
			// An event is handled when its wake commits, and from then on the view has the message.
			arriving: this.events
				.pending()
				.flatMap(({ event }) => (event.type === "user" ? [{ id: event.id, text: event.text }] : [])),
			logTokens: estimateTokens(renderLogSegment(view)),
			windowTokens: this.options.windowTokens,
			files: this.layout(),
			backgroundCommands: [...this.opened.values()].flatMap((thread) =>
				thread.runningCommands().map((command) => `${thread.id} ${command}`),
			),
			freeWorkspaces: this.freeWorkspaces()
				.filter((name) => this.workspaces?.hasUnmerged(name))
				.map((name) => ({ name, lastNode: lastNode(name), unmerged: true })),
			...(reader === undefined ? {} : { reader }),
		});
	}

	private runtime(thread: Thread): ThreadRuntime {
		const branch = this.workspaces?.branch(thread.workspace);
		const workspace = branch === undefined ? thread.workspace : `${thread.workspace} (branch ${branch})`;
		const id = thread.node;
		const runtime: ThreadRuntime = {
			running: id !== undefined,
			model: this.options.modelSetup.model.id,
			windowTokens: this.options.windowTokens,
			limitTokens: this.options.windowTokens - WINDOW_RESERVE,
			contextTokens: thread.contextTokens,
			held: thread.held(),
			workspace: this.workspaces ? workspace : "-",
		};
		if (id === undefined) return runtime;
		const summary = summarizeNode(thread.items, { id, thread: thread.id });
		return {
			...runtime,
			quietMinutes: thread.quietMinutes,
			current: {
				node: id,
				sizes: summary.sizes,
				replies: summary.replies,
				calls: summary.calls,
				steered: summary.userSteered,
			},
		};
	}
}
