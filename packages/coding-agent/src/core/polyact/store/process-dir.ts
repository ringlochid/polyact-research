// Where the files of one PolyAct process live (harness_design.md 3.1).

import { join } from "node:path";

/** Paths of the files that make up one process directory. */
export interface ProcessDir {
	readonly root: string;
	/** The process's identity and settings. */
	readonly meta: string;
	/** The leading system message every context of the process starts with, written once. */
	readonly system: string;
	/** What the task's own programs printed about themselves when the process was created, written once. */
	readonly programUsage: string;
	/** The data: nodes, marks and everything the scheduler sends, committed in batches. */
	readonly nodes: string;
	/** Events written before they are queued for the scheduler. */
	readonly events: string;
	/** One row per model call. */
	readonly usage: string;
	/** The plan checklist, replaced as a whole. */
	readonly plan: string;
	/** Every tool output in full, one file each; level-2 placeholders name them by their whole path. */
	readonly outputs: string;
	/** Where the workspaces opened beside the shared one are checked out. */
	readonly workspaces: string;
	/** The file of one thread: every item it received or produced, in arrival order. */
	thread(threadId: string): string;
	/** The process file of one scheduler wake. */
	scheduler(nodeId: string): string;
}

/** Resolve the file layout under `root`. Creates nothing. */
export function processDir(root: string): ProcessDir {
	return {
		root,
		meta: join(root, "process.json"),
		system: join(root, "system.json"),
		programUsage: join(root, "task-programs.txt"),
		nodes: join(root, "nodes.jsonl"),
		events: join(root, "events.jsonl"),
		usage: join(root, "usage.jsonl"),
		plan: join(root, "plan.json"),
		outputs: join(root, "outputs"),
		workspaces: join(root, "workspaces"),
		thread: (threadId) => join(root, "threads", `${threadId}.jsonl`),
		scheduler: (nodeId) => join(root, "scheduler", `${nodeId}.jsonl`),
	};
}
