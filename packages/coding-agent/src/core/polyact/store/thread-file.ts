// A thread's file: every item the thread received or produced, in arrival order (harness_design.md 3.1).
// It is both the process file of the thread's nodes and the record of how its context grew.

import type { AssistantMessage, SystemMessage, ToolResultMessage } from "@earendil-works/pi-ai";
import { appendJsonl, readJsonl } from "./jsonl-file.ts";

/** Who sent a steer into a running node. */
export type SteerSource = "user" | "scheduler" | "harness";

/**
 * Why a node failed: a model call that kept failing, a model that refused the request, or a context that
 * was still larger than the window after everything that makes it smaller.
 */
export type FailureCause = "error" | "refusal" | "over_window";

/** Why a process, and with it every node in progress, was stopped from outside. */
export type StopReason = "aborted" | "time_limit";

/** How a node ended. */
export type NodeOutcome =
	| { status: "answered"; answer: string }
	/** At its own turn limit, or stopped from outside: its own or the process's time limit, or an abort. */
	| { status: "stopped"; reason: "turn_limit" | StopReason }
	| { status: "failed"; cause: FailureCause; error: string };

/** One entry of a thread file. A thread's context is a rendering of these, in order. */
export type ThreadItem =
	/** The leading system message: prompt sections and tool declarations. */
	| { type: "system"; message: SystemMessage }
	/**
	 * Text delivered to the thread as it is: a log segment, the plan checklist, the state table, a table change.
	 * A log segment records how many log entries the thread has seen once it is delivered.
	 */
	| { type: "delivered"; kind: "log" | "plan" | "table" | "table_change"; text: string; logUpTo?: number }
	/**
	 * The log as the thread is shown it starts again, at the summary node `summary` (proposal 3.3.2, case two).
	 * `text` is the log from that node on; it is shown right after the system message. The log segments, plans
	 * and state tables delivered before this item are no longer shown; the thread's own nodes stay as they are.
	 */
	| { type: "log_start"; summary: string; text: string; logUpTo: number }
	/** A question starts a node. */
	| { type: "question"; node: string; text: string }
	/** A message the thread produced inside a node: an assistant reply or a tool result. */
	| { type: "message"; node: string; message: AssistantMessage | ToolResultMessage }
	/** A steer enters a running node. */
	| { type: "steer"; node: string; source: SteerSource; text: string }
	/** A failed or aborted model call. Kept for the record, never rendered. */
	| { type: "failure"; node: string; message: AssistantMessage }
	/** The node ended. When it was answered, the answer is the text of its last assistant message. */
	| { type: "end"; node: string; outcome: NodeOutcome }
	/**
	 * One of the thread's own nodes is shown at a lower level from now on, to fit the thread's window.
	 * Level 2 covers what the node had produced up to this item; what a running node adds later is shown in full.
	 */
	| { type: "level"; node: string; level: 2 }
	/** At level 3 the node is this text; it is fixed here so that later renderings give the same bytes. */
	| { type: "level"; node: string; level: 3; text: string }
	/**
	 * The thread's context was rebuilt to fit its window (proposal 3.3.2, case one). The plans and state
	 * tables delivered before this item are no longer shown; `table` is the one that replaces them.
	 */
	| { type: "compaction"; tier: 1 | 2; table: string }
	/**
	 * Conventional compaction, for the forms without display levels (harness_design.md 3.5): from here on the
	 * context is the system message, this summary, and the items from index `firstKept` on. With observation
	 * masking, `masking` says why it was compacted instead: masking would not have brought the context under the
	 * line, or there was nothing new to mask.
	 */
	| {
			type: "summary";
			summary: string;
			firstKept: number;
			tokensBefore: number;
			masking?: "not_enough" | "nothing_new";
	  }
	/**
	 * Observation masking, for form S with `--context mask` (harness_design.md 3.5): from here on every tool
	 * output before item index `before` is shown as a one-line placeholder naming the file with its full text.
	 */
	| { type: "mask"; before: number };

/** Append-only item list of one thread, kept in memory and on disk. */
export class ThreadFile {
	readonly threadId: string;
	readonly path: string;
	private readonly entries: ThreadItem[];

	constructor(threadId: string, path: string) {
		this.threadId = threadId;
		this.path = path;
		this.entries = readJsonl<ThreadItem>(path);
	}

	/** Every item so far, oldest first. */
	get items(): readonly ThreadItem[] {
		return this.entries;
	}

	/** Append one item to disk and to memory, and return its index. */
	append(item: ThreadItem): number {
		appendJsonl(this.path, item);
		this.entries.push(item);
		return this.entries.length - 1;
	}
}
