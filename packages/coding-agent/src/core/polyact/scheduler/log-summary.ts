// When the log is due for a summary, and what the event that asks the scheduler for one carries (proposal
// 3.3.2, case two). The wake that handles the event writes the summary; its texts are in render/log-summary.ts.

import { renderLogSegment } from "../render/log.ts";
import type { LogFullEvent } from "../render/log-summary.ts";
import { CHARS_PER_TOKEN, estimateTokens } from "../render/token-estimate.ts";
import type { UserQuote } from "../store/data-file.ts";
import type { ProcessView } from "../store/process-view.ts";

// The log is the first part of every context, so what it takes is taken from all of them. The line is the
// user's: a third of the window.
const LOG_FULL_AT = 3;

// What the user said last stays word for word, up to a fifth of the window. A session given at once states all of
// its tasks in its first message, and at 60K that message is 4,300 to 10,200 tokens on QnA (the largest repository's
// 17,000), 5,000 to 15,000 for SWE-bench Pro's ten tasks: a fifth (12,000) keeps all but the largest whole. It is the
// largest share that leaves the summarized log below four fifths of its line, a third of the window, with a summary of
// up to 3,000 tokens (the longest written so far: 2,900), so that the next summary is not due at once. A message
// that does not fit is kept from its beginning, where the rules of a whole session stand. A share, so that a
// smaller window keeps less (harness_design.md 3.5).
const QUOTED_PART = 5;

/**
 * The event that asks for a summary of the log, when the log as it is shown has outgrown its share of the
 * window. Undefined when it has not, or when nothing was logged since the last summary: summing up a summary
 * alone gains nothing, and would be asked for again at once.
 */
export function logFullEvent(view: ProcessView, windowTokens: number): LogFullEvent | undefined {
	const shownFrom = view.summary?.at ?? 0;
	if (view.summary && view.log.length - shownFrom < 2) return undefined;
	const tokens = estimateTokens(renderLogSegment(view));
	if (tokens * LOG_FULL_AT <= windowTokens) return undefined;
	return {
		type: "log_full",
		tokens,
		windowTokens,
		nodes: view.log.slice(shownFrom),
		...(view.summary ? { earlier: view.summary.node } : {}),
		said: lastSaid(view, Math.floor((windowTokens * CHARS_PER_TOKEN) / QUOTED_PART)),
	};
}

// What the user said, taken newest first until `maxChars` are used up and returned oldest first. The message
// that does not fit is cut to what is left, as Codex does.
function lastSaid(view: ProcessView, maxChars: number): UserQuote[] {
	const said: UserQuote[] = [];
	let left = maxChars;
	for (const quote of everythingSaid(view).reverse()) {
		if (left <= 0) break;
		const cut = quote.text.length > left;
		said.unshift({ ...quote, text: cut ? quote.text.slice(0, left) : quote.text, cut });
		left -= quote.text.length;
	}
	return said;
}

// Every message of the user in the log, oldest first: the events of scheduler nodes, and the steers the user
// sent straight into a thread's node. Compacted nodes are read too; the data keeps them.
function everythingSaid(view: ProcessView): Array<Omit<UserQuote, "cut">> {
	const said: Array<Omit<UserQuote, "cut">> = [];
	for (const id of view.log) {
		const node = view.nodes.get(id);
		if (node?.kind === "scheduler") {
			for (const event of node.events) {
				if (event.type === "user") said.push({ id: event.id, node: id, text: event.text });
			}
		} else if (node?.kind === "thread") {
			for (const part of node.answer?.parts ?? []) {
				if (part.kind === "steer" && part.source === "user") {
					said.push({ node: id, thread: node.thread, text: part.text });
				}
			}
		}
	}
	return said;
}
