// nodes.jsonl: the process's data, one append-only list of records (harness_design.md 3.1, proposal 3.4).
// The log and the state table are computed from it. It is also the scheduler's outbox: what a wake sends is
// appended at once and counts only after the wake's "commit" record.

import { appendJsonl, readJsonl } from "./jsonl-file.ts";
import type { NodeOutcome, SteerSource } from "./thread-file.ts";

/** Something the user said, word for word, and the node it is part of. */
export interface UserQuote {
	/** The message's id, when it was said to the process and not to a thread. */
	id?: string;
	/** The scheduler node it was an event of, or the thread node it was steered into. */
	node: string;
	/** Set when it was said to a thread. */
	thread?: string;
	text: string;
	/** True when `text` is only the start of what was said: the budget for quotes ended there. */
	cut: boolean;
}

/** What woke the scheduler: the question half of a scheduler node. */
export type SchedulerEvent =
	/** A message of the user to the process. `id` numbers these messages as they arrive: u1, u2, ... */
	| { type: "user"; id: string; text: string }
	| { type: "answer"; node: string; thread: string }
	| { type: "failed"; thread: string; node: string; error: string }
	| { type: "command_done"; thread: string; text: string }
	/**
	 * The log has outgrown its share of the window (proposal 3.3.2, case two): the wake writes the summary
	 * that replaces `nodes`, the log as it is shown now. `earlier` is the summary that log starts with, if
	 * any. `said` is what the user said last, oldest first; it stays with the summary word for word.
	 */
	| { type: "log_full"; tokens: number; windowTokens: number; nodes: string[]; earlier?: string; said: UserQuote[] };

/** The marks a scheduler reply can carry (proposal 3.5). */
export type ReplyMark = "judgement" | "intent" | "to_user" | "answer";

/**
 * One piece of a scheduler node, in the order it happened: a marked reply, or an action listed by code.
 * `answers` holds the user messages a [to user] reply names in its mark.
 */
export type SchedulerPart =
	| { kind: "reply"; mark: ReplyMark; text: string; answers?: string[] }
	| { kind: "action"; text: string };

/** One piece of a thread node between its question and its answer, in order. */
export type NodePart = { kind: "reply"; text: string } | { kind: "steer"; source: SteerSource; text: string };

/** One entry of the plan checklist (proposal 3.8). */
export interface PlanItem {
	text: string;
	status: "pending" | "in_progress" | "done";
}

/** Token sizes of a node at the three display levels. */
export interface NodeSizes {
	level1: number;
	level2: number;
	level3: number;
}

/** One line of nodes.jsonl. Records with a `batch` belong to a scheduler wake and count once it commits. */
export type DataRecord =
	/** The scheduler sends a question (to an idle or new thread) or a steer (to a busy one). */
	| {
			type: "send";
			batch: string;
			/** The new node for a question; the node in progress for a steer. */
			node: string;
			thread: string;
			delivery: "question" | "steer";
			text: string;
			/** One line for the state table, written by the scheduler. */
			title: string;
			/** Set when the send opens a thread: the workspace it works in. */
			opens?: { workspace: string };
	  }
	/** The scheduler abandons a node: an answer it judges, or a node already in the log. */
	| { type: "mark"; batch: string; node: string; reason: string }
	/** The scheduler replaces the plan checklist as a whole. */
	| { type: "plan"; batch: string; items: PlanItem[] }
	/** The scheduler's own node, written when its wake ends. */
	| {
			type: "scheduler_node";
			batch: string;
			node: string;
			events: SchedulerEvent[];
			parts: SchedulerPart[];
			sizes: NodeSizes;
	  }
	/** Ends a batch: from here on its records are in the log and are delivered. */
	| { type: "commit"; batch: string }
	/** A thread's node ended. A fact, valid at once; it enters the log when a scheduler wake has judged it. */
	| {
			type: "answer";
			node: string;
			thread: string;
			outcome: NodeOutcome;
			parts: NodePart[];
			sizes: NodeSizes;
			/** First and last index of the node's items in the thread file. */
			items: [number, number];
			/** The workspace's commit when the node ended, when the workspace is a git checkout. */
			workspaceCommit?: string;
	  };

/** A question or a steer the scheduler sent. */
export type SendRecord = Extract<DataRecord, { type: "send" }>;

/** The append-only data of one process, kept in memory and on disk. */
export class DataFile {
	readonly path: string;
	private readonly entries: DataRecord[];

	constructor(path: string) {
		this.path = path;
		this.entries = readJsonl<DataRecord>(path);
	}

	/** Every record so far, oldest first, committed or not. */
	get records(): readonly DataRecord[] {
		return this.entries;
	}

	/** Append one record to disk and to memory, and return its index. */
	append(record: DataRecord): number {
		appendJsonl(this.path, record);
		this.entries.push(record);
		return this.entries.length - 1;
	}
}
