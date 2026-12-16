// The log: committed nodes shown at level 3, in the order their batches committed (proposal 3.1, 3.4).
// It only grows at the end, so every context that starts with it shares the same bytes. Only a summary of
// the log moves its start: from then on it is shown from the summary node.

import type { ProcessView, ThreadNode } from "../store/process-view.ts";
import { type NodeQa, schedulerNodeText, threadNodeText } from "./node-text.ts";

export interface LogSegmentOptions {
	/** Number of log entries the reader already has; undefined for a reader that starts now. */
	after?: number;
	/** Leave out this thread's nodes: it holds them itself, at their own level. */
	exceptThread?: string;
}

/**
 * A thread's node as the log shows it: with the note when its answer was abandoned as it entered the log. A
 * node abandoned later keeps the text it entered with (the log only appends); the abandoning node says so.
 */
export function loggedNodeQa(node: ThreadNode): NodeQa {
	return {
		id: node.id,
		thread: node.thread,
		question: node.question,
		parts: node.answer?.parts ?? [],
		outcome: node.answer?.outcome,
		...(node.verdict?.how === "abandoned"
			? { note: { state: "abandoned" as const, reason: node.verdict.reason } }
			: {}),
	};
}

/** A thread's node as question and answer, with the note that it is abandoned and why, whenever that was decided. */
export function judgedNodeQa(node: ThreadNode): NodeQa {
	const qa = loggedNodeQa(node);
	return node.abandoned ? { ...qa, note: { state: "abandoned", reason: node.abandoned.reason } } : qa;
}

/**
 * The part of the log a reader has not seen yet, as one text. A reader that starts now gets the log as it is
 * shown: all of it, or from the latest summary node on (proposal 3.3.2, case two). A reader that continues
 * gets what was appended since, and no more of it than is shown.
 */
export function renderLogSegment(view: ProcessView, options: LogSegmentOptions = {}): string {
	const texts: string[] = [];
	for (const id of view.log.slice(Math.max(options.after ?? 0, view.summary?.at ?? 0))) {
		const node = view.nodes.get(id);
		// Every log entry was put into `nodes` by the batch that logged it.
		if (!node) throw new Error(`Log entry ${id} has no node`);
		switch (node.kind) {
			case "thread":
				if (node.thread !== options.exceptThread) texts.push(threadNodeText(loggedNodeQa(node)));
				break;
			case "scheduler":
				texts.push(schedulerNodeText(node));
				break;
		}
	}
	return texts.join("\n\n");
}
