// What the data says right now: every node and its status, the threads, and the log's order
// (proposal 3.4, 3.7). Computed from nodes.jsonl alone, so it can always be recomputed.

import type { DataRecord, NodePart, NodeSizes, PlanItem, SchedulerEvent, SchedulerPart } from "./data-file.ts";
import type { NodeOutcome } from "./thread-file.ts";

/** The five states of a thread's node (proposal 3.7). */
export type NodeStatus = "pending" | "running" | "uncommitted" | "merged" | "abandoned";

/** A node's answer, as its thread recorded it. */
export interface NodeAnswer {
	outcome: NodeOutcome;
	parts: NodePart[];
	sizes: NodeSizes;
	items: [number, number];
	workspaceCommit?: string;
}

/** A question sent to a thread, with everything known about it so far. */
export interface ThreadNode {
	kind: "thread";
	id: string;
	thread: string;
	question: string;
	title: string;
	status: NodeStatus;
	answer?: NodeAnswer;
	/** The scheduler's verdict on the answer: merged unless the wake that judged it abandoned it. */
	verdict?: { by: string; how: "merged" | "abandoned"; reason: string };
	/**
	 * Set when the node is abandoned: by the verdict on its answer, or by a later wake, after it was merged.
	 * The two differ only in what the log already shows of the node (see `loggedNodeQa`).
	 */
	abandoned?: { by: string; reason: string };
}

/** One wake of the scheduler. */
export interface SchedulerNode {
	kind: "scheduler";
	id: string;
	events: SchedulerEvent[];
	parts: SchedulerPart[];
	sizes: NodeSizes;
}

export type ProcessNode = ThreadNode | SchedulerNode;

export interface ThreadInfo {
	id: string;
	workspace: string;
	/** The batch of the wake that opened the thread. */
	openedBy: string;
	/** The thread's nodes, oldest first. */
	nodes: string[];
	/**
	 * Set when one of the thread's nodes was abandoned (proposal 3.4): the thread is given no further
	 * question. `node` is the abandoned node, `by` the scheduler node that abandoned it.
	 */
	closed?: { by: string; node: string };
}

/** A message of the user to the process, as a committed wake had it among its events (proposal 3.7). */
export interface UserMessage {
	id: string;
	/** The scheduler node that has its words. */
	node: string;
	text: string;
	/** The scheduler node that answered it, once one has. */
	answeredIn?: string;
}

export interface ProcessView {
	nodes: Map<string, ProcessNode>;
	threads: Map<string, ThreadInfo>;
	/** The user's messages to the process, oldest first. */
	userMessages: UserMessage[];
	/** Node ids in log order: judged answers and scheduler nodes, as their batches committed. */
	log: string[];
	/**
	 * The summary node the log is shown from, and its place in `log` (proposal 3.3.2, case two). The entries
	 * before it are compacted: they are rows of the state table and can be mounted, and no log shows them.
	 */
	summary?: { node: string; at: number };
	/** The plan checklist as the scheduler last wrote it, and the scheduler node that did. */
	plan?: { items: PlanItem[]; by: string };
	/** Records of batches without a commit, by batch. Only the awake scheduler's batch is alive; older ones failed. */
	uncommitted: Map<string, DataRecord[]>;
}

/** The workspace every process has: the directory the user started it in. */
export const SHARED_WORKSPACE = "main";

/** Compute the view of a process from its records. Uncommitted batches change nothing but `uncommitted`. */
export function buildProcessView(records: readonly DataRecord[]): ProcessView {
	const view: ProcessView = {
		nodes: new Map(),
		threads: new Map(),
		userMessages: [],
		log: [],
		uncommitted: new Map(),
	};
	for (const record of records) {
		switch (record.type) {
			case "answer":
				applyAnswer(view, record);
				break;
			case "commit": {
				const batch = view.uncommitted.get(record.batch) ?? [];
				view.uncommitted.delete(record.batch);
				applyBatch(view, batch);
				break;
			}
			default: {
				const batch = view.uncommitted.get(record.batch);
				if (batch) batch.push(record);
				else view.uncommitted.set(record.batch, [record]);
			}
		}
	}
	return view;
}

/** The number for the next thread node (`#n`). Numbers used by failed wakes stay unused. */
export function nextNodeNumber(records: readonly DataRecord[]): number {
	let highest = 0;
	for (const record of records) {
		if (record.type === "send" && record.delivery === "question") {
			highest = Math.max(highest, Number(record.node.slice(1)));
		}
	}
	return highest + 1;
}

/** The number for the next scheduler node (`S<n>`): one per wake that reached its end. */
export function nextSchedulerNumber(records: readonly DataRecord[]): number {
	return records.filter((record) => record.type === "scheduler_node").length + 1;
}

/** The name for the next thread: A, B, ... Z, AA, AB, ... Names used by failed wakes stay unused. */
export function nextThreadId(records: readonly DataRecord[]): string {
	let opened = records.filter((record) => record.type === "send" && record.opens).length;
	let name = "";
	do {
		name = String.fromCharCode(65 + (opened % 26)) + name;
		opened = Math.floor(opened / 26) - 1;
	} while (opened >= 0);
	return name;
}

/** The name for the next workspace opened beside the shared one: w1, w2, ... */
export function nextWorkspaceName(records: readonly DataRecord[]): string {
	const opened = new Set<string>();
	for (const record of records) {
		if (record.type === "send" && record.opens && record.opens.workspace !== SHARED_WORKSPACE) {
			opened.add(record.opens.workspace);
		}
	}
	return `w${opened.size + 1}`;
}

function applyAnswer(view: ProcessView, record: Extract<DataRecord, { type: "answer" }>): void {
	const node = view.nodes.get(record.node);
	// The thread only starts a node it read from a committed batch, so the node is known.
	if (node?.kind !== "thread") throw new Error(`Answer for unknown node ${record.node}`);
	node.answer = {
		outcome: record.outcome,
		parts: record.parts,
		sizes: record.sizes,
		items: record.items,
		...(record.workspaceCommit === undefined ? {} : { workspaceCommit: record.workspaceCommit }),
	};
	node.status = "uncommitted";
}

// A batch enters the log in a fixed order: the answers it judged, then the scheduler's own node.
function applyBatch(view: ProcessView, batch: DataRecord[]): void {
	const own = batch.find((record) => record.type === "scheduler_node");
	// A commit is only written after the scheduler's node, so a committed batch has one.
	if (own?.type !== "scheduler_node") throw new Error("Committed batch without a scheduler node");
	const marks = new Map<string, Extract<DataRecord, { type: "mark" }>>();
	for (const record of batch) {
		if (record.type === "mark") marks.set(record.node, record);
	}

	for (const event of own.events) {
		// A node that failed or was stopped is judged like an answer: it enters the log either way.
		if (event.type !== "answer" && event.type !== "failed") continue;
		const node = view.nodes.get(event.node);
		if (node?.kind !== "thread") throw new Error(`Judged unknown node ${event.node}`);
		const mark = marks.get(event.node);
		marks.delete(event.node);
		if (mark) {
			node.verdict = { by: own.node, how: "abandoned", reason: mark.reason };
			abandon(view, node, own.node, mark.reason);
		} else {
			node.status = "merged";
			node.verdict = { by: own.node, how: "merged", reason: "" };
		}
		view.log.push(node.id);
	}
	// A mark left over names a node that an earlier wake merged.
	for (const mark of marks.values()) {
		const node = view.nodes.get(mark.node);
		if (node?.kind !== "thread") throw new Error(`Abandoned unknown node ${mark.node}`);
		abandon(view, node, own.node, mark.reason);
	}

	view.nodes.set(own.node, {
		kind: "scheduler",
		id: own.node,
		events: own.events,
		parts: own.parts,
		sizes: own.sizes,
	});
	view.log.push(own.node);
	// A wake that was asked for a summary of the log answered with it: the log is shown from its node on.
	if (own.events.some((event) => event.type === "log_full")) {
		view.summary = { node: own.node, at: view.log.length - 1 };
	}

	for (const record of batch) {
		if (record.type === "send") applySend(view, record);
		else if (record.type === "plan") view.plan = { items: record.items, by: own.node };
	}
	for (const event of own.events) {
		if (event.type === "user") view.userMessages.push({ id: event.id, node: own.node, text: event.text });
	}
	const asked = batch.some((record) => record.type === "send" && record.delivery === "question");
	for (const id of answeredMessages(view, own, asked)) {
		const message = view.userMessages.find((known) => known.id === id);
		// An id the scheduler made up names nothing.
		if (message && message.answeredIn === undefined) message.answeredIn = own.node;
	}
}

// The user messages a wake answered (proposal 3.7). The scheduler says which in the mark of its reply:
// [to user u2]. Where it names none, a wake that sent no question and ended with a reply to the user leaves
// nothing to judge in two cases. When no node is at work or waiting for its verdict, the process comes to
// rest with that reply: it answered every message still open. While work is under way, it answered the
// messages that woke it; a reply about one of several pieces of work, with none named, counts for nothing.
function answeredMessages(
	view: ProcessView,
	own: Extract<DataRecord, { type: "scheduler_node" }>,
	asked: boolean,
): string[] {
	const replies = own.parts.filter((part) => part.kind === "reply");
	const named = replies.flatMap((reply) => reply.answers ?? []);
	if (named.length > 0 || asked || replies.at(-1)?.mark !== "to_user") return named;
	for (const node of view.nodes.values()) {
		if (node.kind === "thread" && (node.status === "running" || node.status === "uncommitted")) {
			return own.events.flatMap((event) => (event.type === "user" ? [event.id] : []));
		}
	}
	return view.userMessages.flatMap((message) => (message.answeredIn === undefined ? [message.id] : []));
}

function applySend(view: ProcessView, record: Extract<DataRecord, { type: "send" }>): void {
	if (record.opens) {
		view.threads.set(record.thread, {
			id: record.thread,
			workspace: record.opens.workspace,
			openedBy: record.batch,
			nodes: [],
		});
	}
	// A steer joins the node in progress; the thread records it in its own file when it arrives.
	if (record.delivery === "steer") return;
	const thread = view.threads.get(record.thread);
	if (!thread) throw new Error(`Question for unknown thread ${record.thread}`);
	thread.nodes.push(record.node);
	view.nodes.set(record.node, {
		kind: "thread",
		id: record.node,
		thread: record.thread,
		question: record.text,
		title: record.title,
		status: "running",
	});
}

// Abandoning is three things and no more (proposal 3.4): the node counts as abandoned, with the reason; the
// thread that made it is closed; and the state table shows both. No other node is abandoned with it, and no
// context is rewritten.
function abandon(view: ProcessView, node: ThreadNode, by: string, reason: string): void {
	node.status = "abandoned";
	node.abandoned = { by, reason };
	const thread = view.threads.get(node.thread);
	// A node's thread was opened by the send that created the node.
	if (!thread) throw new Error(`Node ${node.id} of unknown thread ${node.thread}`);
	thread.closed ??= { by, node: node.id };
}
