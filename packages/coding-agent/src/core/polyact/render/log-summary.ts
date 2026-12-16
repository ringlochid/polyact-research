// The texts of a log summary (proposal 3.3.2, case two): what the wake that writes it is asked, and how the
// event that asked for it reads in the log from then on. Both are read by the model, so they are English.

import type { SchedulerEvent, UserQuote } from "../store/data-file.ts";
import { formatTokens } from "./token-estimate.ts";

/** The event that asks for a summary of the log. */
export type LogFullEvent = Extract<SchedulerEvent, { type: "log_full" }>;

// The headings follow pi's summary prompt (core/compaction/compaction.ts), changed for these readers: the
// result is pointed to by node, what the user was told has a heading of its own, and the next steps are left
// to the plan, which is kept beside the log.
const SECTIONS = `Write it for a reader who has seen none of what it replaces, under these headings, each kept short:
Goal: what the user wants, in the user's terms.
Requirements: every requirement, constraint and preference of the user that still holds, in the user's words where the wording matters.
Done: each finished part, the node that holds its result, and how it was checked.
In progress: what each running node is about and why it was sent.
Open: what is left to do; what failed or was abandoned, and why.
Decisions: what was decided and why, by the user or by you.
Told to the user: what the user has been told, and what they were asked and have not answered.
Keep: exact file paths, names, commands and error texts that later work needs.
Write only what the log, the nodes in progress and the state table say. Leave out the plan, which is kept beside the log, and the user's messages quoted below, which stay with this node word for word.`;

/** The question of the wake that writes the summary: what it is for, what to write, and the user's last words. */
export function logFullQuestion(event: LogFullEvent): string {
	return [
		`The log is full: it holds ${logSize(event)}, and every context starts with it. This wake does one thing: it writes the summary that takes the log's place. send, mark and plan are refused in it; whatever else is waiting comes with your next wake.`,
		`Your last message is the summary. Mark it [answer] and say nothing to the user. From now on every context starts with this node in place of ${idRanges(event.nodes)}: your own wakes, new threads, and a thread that is asked again. Those nodes stay in the state table as rows marked compacted and can be mounted at any level, so point to them by id instead of copying them.`,
		...(event.earlier === undefined
			? []
			: [`${event.earlier} is an earlier summary: carry over what still holds of it and bring it up to date.`]),
		SECTIONS,
		...quotes(event.said),
	].join("\n\n");
}

/** The event as the log shows it from then on: the first lines of the summary node, ahead of the summary. */
export function logFullLine(event: LogFullEvent): string {
	return [
		`The log had grown to ${logSize(event)}. This node's answer is a summary that stands for ${idRanges(event.nodes)} from here on; those nodes are rows marked compacted in the state table, and mount reads them.`,
		...quotes(event.said),
	].join("\n");
}

/** Node ids as short ranges, thread nodes first: "#1 to #3, #5, S1 to S4". */
export function idRanges(ids: readonly string[]): string {
	const ranges: string[] = [];
	for (const prefix of ["#", "S"]) {
		const numbers = ids
			.filter((id) => id.startsWith(prefix))
			.map((id) => Number(id.slice(1)))
			.sort((a, b) => a - b);
		let first = numbers[0];
		numbers.forEach((number, index) => {
			if (numbers[index + 1] === number + 1) return;
			ranges.push(first === number ? `${prefix}${number}` : `${prefix}${first} to ${prefix}${number}`);
			first = numbers[index + 1];
		});
	}
	return ranges.join(", ");
}

function logSize(event: LogFullEvent): string {
	const percent = Math.round((event.tokens / event.windowTokens) * 100);
	return `${formatTokens(event.tokens)} tokens, ${percent}% of the window`;
}

function quotes(said: readonly UserQuote[]): string[] {
	if (said.length === 0) return [];
	const lines = said.map((quote) => {
		const said = quote.id === undefined ? quote.node : `${quote.id}, ${quote.node}`;
		const where = quote.thread === undefined ? said : `${said}, said to thread ${quote.thread}`;
		const cut = quote.cut ? ` [cut here; mount ${quote.node} for the whole message]` : "";
		return `[${where}] ${quote.text}${cut}`;
	});
	return ["The user's last messages, word for word, oldest first:", ...lines];
}
