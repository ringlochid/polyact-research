// What an application holds of PolyAct (harness_design.md 3.11): a process, whatever its form, and the
// threads inside it as handles. The two ways in differ on purpose (proposal 3.2). A message to the process is
// the default: an event for whoever decides in that form (the scheduler; in form S the one thread, as its
// next question). A message to a thread is a steer into the node that thread is working on. An application
// never touches a thread's file, its runner or the scheduler.

import { SingleAgent, type SingleContext } from "./runtime/single-agent.ts";
import type { ThreadActivity } from "./runtime/thread.ts";
import { PolyActProcess, type ProcessOptions } from "./scheduler/process.ts";
import type { ProcessForm } from "./store/process-meta.ts";
import type { StopReason } from "./store/thread-file.ts";
import type { Subagent } from "./tools/subagent-tool.ts";

/** Why `runUntilIdle` returned. */
export type ProcessEnd =
	/** Nothing is in progress and no message is waiting. */
	| { status: "idle" }
	| { status: "stopped"; reason: StopReason }
	/**
	 * The scheduler cannot go on with the events it has, which stay queued: its wake failed several times in
	 * a row, or its context did not fit the window ("The context window is not enough", not tried again).
	 */
	| { status: "failed"; error: string };

/** A thread as an application sees it: a logical agent inside a process, with no files and no run of its own. */
export interface ProcessThread {
	readonly id: string;
	/** What the thread is doing right now. */
	activity(): ThreadActivity;
	/**
	 * Say something to the thread as the user. It becomes part of the node the thread is working on and does
	 * not wake the scheduler. False when the thread is not at work in a node: the message was not taken.
	 */
	steer(text: string): boolean;
}

/** One process, in any form. */
export interface Process {
	/** Hand in a message of the user. It is written down before it is queued, so it survives a restart. */
	submit(text: string): void;
	/** The threads the process has now. */
	threads(): ProcessThread[];
	/** Work until nothing is in progress and no message is waiting. Call it again after a later `submit`. */
	runUntilIdle(): Promise<ProcessEnd>;
	/** Stop everything in progress; `runUntilIdle` returns once the nodes in progress have ended. */
	stop(reason: StopReason): void;
	/** Kill what still runs in the background: nothing further is asked of the process in this run. */
	close(): void;
}

/**
 * The options of a process with a scheduler; form S uses the part that concerns its one thread, and
 * `singleContext` and `subagent`, which only it has.
 */
export type OpenProcessOptions = Omit<ProcessOptions, "form"> & {
	form: ProcessForm;
	singleContext: SingleContext;
	subagent: Subagent;
};

/** Open the process in `options.dir` in the given form; an existing process is continued. */
export function openProcess(options: OpenProcessOptions): Process {
	const { form, singleContext, subagent, ...shared } = options;
	if (form !== "S") return new PolyActProcess({ ...shared, form });
	const { dir, files } = options;
	return new SingleAgent({
		dir,
		target:
			files.kind === "directory"
				? { kind: "directory", cwd: files.cwd }
				: { kind: "tasks", tasks: files.tasks, processRoot: dir.root },
		modelSetup: options.modelSetup,
		retry: options.retry,
		limits: options.threadLimits,
		windowTokens: options.windowTokens,
		context: singleContext,
		endedThinking: options.endedThinking,
		background: options.background,
		todo: options.todo,
		intermediateReplies: options.intermediateReplies,
		subagent,
		taskProgramUsage: options.taskProgramUsage,
		onToUser: options.onToUser,
		onProgress: options.onProgress,
		onNodeEnded: options.onNodeEnded,
	});
}
