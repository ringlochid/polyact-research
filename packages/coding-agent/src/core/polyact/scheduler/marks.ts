// Reads the marks the scheduler starts its replies with (proposal 3.5, harness_design.md 3.6).
// The model writes the mark as text on both providers; OpenAI's own phase label cannot tell an intent
// from a mid-wake message to the user.

import type { ReplyMark, SchedulerPart } from "../store/data-file.ts";

type Reply = Extract<SchedulerPart, { kind: "reply" }>;

// Models vary the spelling a little ("[ judgement ]", "[Judgment]", "[to-user]"); all of these are the mark.
// A [to user] mark may name the user messages the reply answers: "[to user u2]", "[to user: u2, u3]".
const MARK = /^\s*\[\s*(judgement|judgment|intent|answer|to[ _-]?user((?:[\s,:]+u\d+)*))\s*\]/i;

function markOf(label: string): ReplyMark {
	const word = label.toLowerCase();
	if (word.startsWith("judg")) return "judgement";
	if (word.startsWith("to")) return "to_user";
	return word === "intent" ? "intent" : "answer";
}

/**
 * Split one assistant text into its marked replies. A mark opens a reply at the start of a line; the reply
 * runs until the next mark. Text before the first mark gets `unmarked`: an intent in the middle of a wake,
 * the answer when it is the wake's last message. A reply to the user carries the user messages its mark names.
 */
export function parseMarkedReplies(text: string, unmarked: ReplyMark): Reply[] {
	const replies: Reply[] = [];
	let mark = unmarked;
	let answers: string[] = [];
	let lines: string[] = [];
	const close = (): void => {
		const body = lines.join("\n").trim();
		if (body.length > 0)
			replies.push({ kind: "reply", mark, text: body, ...(answers.length > 0 ? { answers } : {}) });
		lines = [];
	};
	for (const line of text.split("\n")) {
		const found = MARK.exec(line);
		if (!found) {
			lines.push(line);
			continue;
		}
		close();
		mark = markOf(found[1]);
		answers = (found[2] ?? "").toLowerCase().match(/u\d+/g) ?? [];
		lines.push(line.slice(found[0].length));
	}
	close();
	return replies;
}
