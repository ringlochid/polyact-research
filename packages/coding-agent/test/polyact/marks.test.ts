import { describe, expect, it } from "vitest";
import { parseMarkedReplies } from "../../src/core/polyact/scheduler/marks.ts";

describe("marked replies", () => {
	it("splits a text at the marks that start a line", () => {
		const text = "[judgement] #1 is fine.\nIt passed the tests.\n[intent] Next: the docs.\n  [To User] Half done.";
		expect(parseMarkedReplies(text, "answer")).toEqual([
			{ kind: "reply", mark: "judgement", text: "#1 is fine.\nIt passed the tests." },
			{ kind: "reply", mark: "intent", text: "Next: the docs." },
			{ kind: "reply", mark: "to_user", text: "Half done." },
		]);
	});

	it("gives text ahead of the first mark the default the caller chose", () => {
		expect(parseMarkedReplies("Looking at it.\n[answer] Sent #2.", "intent")).toEqual([
			{ kind: "reply", mark: "intent", text: "Looking at it." },
			{ kind: "reply", mark: "answer", text: "Sent #2." },
		]);
	});

	it("reads the spellings models actually write", () => {
		expect(parseMarkedReplies("[ judgement ] Fine.\n[Judgment] Also fine.\n[to-user] Done.", "answer")).toEqual([
			{ kind: "reply", mark: "judgement", text: "Fine." },
			{ kind: "reply", mark: "judgement", text: "Also fine." },
			{ kind: "reply", mark: "to_user", text: "Done." },
		]);
	});

	it("keeps the user messages a reply to the user names in its mark", () => {
		const text =
			"[to user u2] Task two is done, see #4.\n[To User: u3, U5] Both are in #6.\n[to user] Still working.";
		expect(parseMarkedReplies(text, "answer")).toEqual([
			{ kind: "reply", mark: "to_user", text: "Task two is done, see #4.", answers: ["u2"] },
			{ kind: "reply", mark: "to_user", text: "Both are in #6.", answers: ["u3", "u5"] },
			{ kind: "reply", mark: "to_user", text: "Still working." },
		]);
	});

	it("reads ids only in a mark to the user", () => {
		expect(parseMarkedReplies("[answer u2] Sent #2.", "intent")).toEqual([
			{ kind: "reply", mark: "intent", text: "[answer u2] Sent #2." },
		]);
	});

	it("leaves a mark in the middle of a line alone and drops empty replies", () => {
		expect(parseMarkedReplies("The node said [answer] twice.\n[intent]\n", "answer")).toEqual([
			{ kind: "reply", mark: "answer", text: "The node said [answer] twice." },
		]);
	});
});
