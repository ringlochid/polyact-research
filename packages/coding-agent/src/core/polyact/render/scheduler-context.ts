// The three parts only a scheduler's context has: the nodes in progress, the size of the context itself, and
// the events that woke it (harness_design.md 3.2: [log] [nodes in progress] [state table] [own size] [events]).
// The log is one message and everything after it another, so that the next wake reads the log from the cache.

import type { SchedulerEvent } from "../store/data-file.ts";
import type { ProcessView } from "../store/process-view.ts";
import { loggedNodeQa } from "./log.ts";
import { logFullQuestion } from "./log-summary.ts";
import { type NodeQa, threadNodeText } from "./node-text.ts";
import { formatTokens } from "./token-estimate.ts";

/** The first line of the events; the shared prompt tells a context that ends with it that it is the scheduler. */
export const EVENTS_HEADING = "Events for the scheduler";

/**
 * The line after the state table that tells the scheduler how large its own context is as the wake starts
 * (proposal 3.7). A thread reads the same of its own row; the scheduler has no row.
 */
export function renderOwnSize(tokens: number, windowTokens: number): string {
	const percent = Math.round((tokens / windowTokens) * 100);
	return `Your context as this wake starts: ${formatTokens(tokens)} tokens, ${percent}% of the window (${formatTokens(windowTokens)}).`;
}

/** The nodes threads are working on right now, each as its question and what it has said so far. */
export function renderBusyNodes(nodes: readonly NodeQa[]): string {
	if (nodes.length === 0) return "Nodes in progress: none";
	const texts = nodes.map((node) => threadNodeText({ ...node, note: { state: "running" } }));
	return ["Nodes in progress:", ...texts].join("\n\n");
}

/**
 * Where the words of the user's messages that woke a scheduler stand in its context: among the events, or at
 * the end of the log, in the opening of the wake's own node (`schedulerNodeOpening`).
 */
export type UserWords = "in_full" | "in_log";

/**
 * The events of one wake, as the scheduler's question. An answer is shown in full, because it is not in the
 * log before this wake has judged it. `saidBefore` holds what an earlier, failed attempt at these events
 * already told the user.
 */
export function renderEvents(
	view: ProcessView,
	wake: string,
	events: readonly SchedulerEvent[],
	saidBefore: readonly string[],
	userWords: UserWords,
): string {
	const texts = [`${EVENTS_HEADING} (wake ${wake}, ${events.length} ${events.length === 1 ? "event" : "events"}):`];
	for (const event of events) {
		const shownInLog = event.type === "user" && userWords === "in_log";
		texts.push(
			shownInLog
				? `The user wrote (${event.id}): the message is at the end of the log above, under [${wake} · scheduler].`
				: eventText(view, event),
		);
	}
	for (const said of saidBefore) {
		texts.push(`An earlier attempt at this wake failed after it had already told the user: ${said}`);
	}
	return texts.join("\n\n");
}

function eventText(view: ProcessView, event: SchedulerEvent): string {
	switch (event.type) {
		case "user":
			return `The user wrote (${event.id}):\n${event.text}`;
		case "answer":
			return `Thread ${event.thread} answered ${event.node}. Judge it.\n${nodeText(view, event.node)}`;
		case "failed":
			return `Thread ${event.thread} could not continue ${event.node}: ${event.error}\n${nodeText(view, event.node)}`;
		case "command_done":
			return `A background command of thread ${event.thread} ended:\n${event.text}`;
		case "log_full":
			return logFullQuestion(event);
	}
}

function nodeText(view: ProcessView, id: string): string {
	const node = view.nodes.get(id);
	// A thread only answers a node it read from a committed batch, so the view has it.
	if (node?.kind !== "thread") throw new Error(`Event for unknown node ${id}`);
	return threadNodeText(loggedNodeQa(node));
}
