// Level 3 of a node: the text it is shown as in the log and in other contexts (proposal 3.3, 3.4).
// All text here is read by the model, so it is English (harness_design.md 3.3).

import type { NodePart, ReplyMark, SchedulerEvent, SchedulerPart } from "../store/data-file.ts";
import type { SchedulerNode } from "../store/process-view.ts";
import type { NodeOutcome, SteerSource } from "../store/thread-file.ts";
import { logFullLine } from "./log-summary.ts";

/** A thread's node as level 3 needs it; a node in progress has no outcome yet. */
export interface NodeQa {
	id: string;
	thread: string;
	question: string;
	parts: readonly NodePart[];
	outcome?: NodeOutcome;
	/** Of a node in progress: the latest tool call that says what it does. */
	latestCall?: string;
	/** Shown in the first line: why the node does not count, or that it is still running. */
	note?: { state: "abandoned" | "running"; reason?: string };
}

/** The mark a scheduler reply starts with. */
export const REPLY_MARKS: Record<ReplyMark, string> = {
	judgement: "[judgement]",
	intent: "[intent]",
	to_user: "[to user]",
	answer: "[answer]",
};

// Stands where a steer arrived before the thread had said anything.
const NO_REPLY_YET = "(no reply before this steer)";

/** A thread's node as question and answer, with its steers and every intermediate reply. */
export function threadNodeText(node: NodeQa): string {
	const lines = [nodeHeader(node), `Question ${node.id}: ${node.question}`];
	node.parts.forEach((part, index) => {
		if (part.kind === "steer") {
			if (node.parts[index - 1]?.kind !== "reply") lines.push(NO_REPLY_YET);
			lines.push(`${steerLabel(part.source)}: ${part.text}`);
			return;
		}
		lines.push(`Reply: ${part.text}`);
	});
	if (node.outcome) lines.push(outcomeLine(node.id, node.outcome));
	else if (node.latestCall !== undefined) lines.push(`Latest call: ${node.latestCall}`);
	return lines.join("\n");
}

/**
 * How a scheduler's node opens: its header and the events that woke it. A wake's own log ends with this text
 * (scheduler/process.ts), so the node's text must go on from it without a change.
 */
export function schedulerNodeOpening(id: string, events: readonly SchedulerEvent[]): string {
	return [`[${id} · scheduler]`, ...events.map(eventLine)].join("\n");
}

/** A scheduler's node: the events that woke it, then its marked replies and its actions in order. */
export function schedulerNodeText(node: Pick<SchedulerNode, "id" | "events" | "parts">): string {
	const lines = [schedulerNodeOpening(node.id, node.events)];
	for (const part of node.parts) {
		lines.push(part.kind === "reply" ? `${replyMark(part)} ${part.text}` : `- ${part.text}`);
	}
	return lines.join("\n");
}

// The mark of a reply as the log shows it: a reply to the user keeps the messages it named.
function replyMark(reply: Extract<SchedulerPart, { kind: "reply" }>): string {
	return reply.answers === undefined ? REPLY_MARKS[reply.mark] : `[to user ${reply.answers.join(" ")}]`;
}

function nodeHeader(node: NodeQa): string {
	const base = `${node.id} · thread ${node.thread}`;
	if (!node.note) return `[${base}]`;
	return node.note.reason ? `[${base} · ${node.note.state}: ${node.note.reason}]` : `[${base} · ${node.note.state}]`;
}

function steerLabel(source: SteerSource): string {
	switch (source) {
		case "user":
			return "Steer from the user";
		case "scheduler":
			return "Steer from the scheduler";
		case "harness":
			return "Reminder from the harness";
	}
}

function outcomeLine(id: string, outcome: NodeOutcome): string {
	switch (outcome.status) {
		case "answered":
			return `Answer ${id}: ${outcome.answer}`;
		case "stopped":
			return `No answer ${id}: stopped (${outcome.reason.replace("_", " ")}).`;
		case "failed":
			return `No answer ${id}: failed (${outcome.error}).`;
	}
}

function eventLine(event: SchedulerEvent): string {
	switch (event.type) {
		case "user":
			return `The user wrote (${event.id}): ${event.text}`;
		case "answer":
			return `Thread ${event.thread} answered ${event.node}.`;
		case "failed":
			return `Thread ${event.thread} could not continue ${event.node}: ${event.error}`;
		case "command_done":
			return `A background command of thread ${event.thread} ended: ${event.text}`;
		case "log_full":
			return logFullLine(event);
	}
}
