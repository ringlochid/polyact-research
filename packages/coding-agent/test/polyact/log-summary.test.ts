import { describe, expect, it } from "vitest";
import { idRanges, logFullLine, logFullQuestion } from "../../src/core/polyact/render/log-summary.ts";
import { logFullEvent } from "../../src/core/polyact/scheduler/log-summary.ts";
import type { DataRecord, SchedulerEvent } from "../../src/core/polyact/store/data-file.ts";
import { buildProcessView } from "../../src/core/polyact/store/process-view.ts";

const sizes = { level1: 0, level2: 0, level3: 0 };

// One committed wake: the scheduler node `S<number>` with these events and one short answer.
function wake(number: number, events: SchedulerEvent[]): DataRecord[] {
	const batch = `b${number}`;
	return [
		{
			type: "scheduler_node",
			batch,
			node: `S${number}`,
			events,
			parts: [{ kind: "reply", mark: "answer", text: "Noted." }],
			sizes,
		},
		{ type: "commit", batch },
	];
}

const said = (number: number, text: string): DataRecord[] => wake(number, [{ type: "user", id: `u${number}`, text }]);

describe("when the log is due for a summary", () => {
	const records = [...said(1, "a".repeat(1000)), ...said(2, "b".repeat(1000)), ...said(3, "c".repeat(300))];

	it("is not while the log takes a third of the window or less", () => {
		expect(logFullEvent(buildProcessView(records), 10_000)).toBeUndefined();
	});

	it("is once it takes more, and the event names the nodes the summary replaces", () => {
		const event = logFullEvent(buildProcessView(records), 1500);
		expect(event).toMatchObject({ type: "log_full", windowTokens: 1500, nodes: ["S1", "S2", "S3"] });
		expect(event?.tokens).toBeGreaterThan(500);
		expect(event).not.toHaveProperty("earlier");
	});

	it("keeps what the user said last word for word, newest first up to a fifth of the window", () => {
		// A fifth of 1,500 tokens is 1,200 characters: the last message whole, 900 of the one before, none of the first.
		const event = logFullEvent(buildProcessView(records), 1500);
		expect(event?.said).toEqual([
			{ id: "u2", node: "S2", text: "b".repeat(900), cut: true },
			{ id: "u3", node: "S3", text: "c".repeat(300), cut: false },
		]);
	});

	it("keeps the beginning of a message larger than the budget, where the rules of a whole session stand", () => {
		// One message given at once: its rules, then more tasks than a fifth of the window holds.
		const atOnce = said(1, `Rules for every answer.\n${"t".repeat(3000)}`);
		const event = logFullEvent(buildProcessView(atOnce), 1500);
		expect(event?.said).toEqual([
			{ id: "u1", node: "S1", text: `Rules for every answer.\n${"t".repeat(1200 - 24)}`, cut: true },
		]);
	});

	it("counts what the user said straight to a thread among the user's messages", () => {
		const steered: DataRecord[] = [
			{
				type: "send",
				batch: "b1",
				node: "#1",
				thread: "A",
				delivery: "question",
				text: "Write it.",
				title: "write it",
				opens: { workspace: "main" },
			},
			...said(1, "Write the report."),
			{
				type: "answer",
				node: "#1",
				thread: "A",
				outcome: { status: "answered", answer: "x".repeat(4000) },
				parts: [{ kind: "steer", source: "user", text: "Use British spelling." }],
				sizes,
				items: [1, 4],
			},
			...wake(2, [{ type: "answer", node: "#1", thread: "A" }]),
		];
		expect(logFullEvent(buildProcessView(steered), 1500)?.said).toEqual([
			{ id: "u1", node: "S1", text: "Write the report.", cut: false },
			{ node: "#1", thread: "A", text: "Use British spelling.", cut: false },
		]);
	});

	describe("after a summary", () => {
		const summary = wake(4, [
			{ type: "log_full", tokens: 600, windowTokens: 1500, nodes: ["S1", "S2", "S3"], said: [] },
		]);

		it("is not again while the log is that summary alone, however large", () => {
			const view = buildProcessView([...records, ...summary]);
			expect(logFullEvent(view, 30)).toBeUndefined();
		});

		it("is again once more was logged, and takes the earlier summary in", () => {
			const view = buildProcessView([...records, ...summary, ...said(5, "d".repeat(2400))]);
			expect(logFullEvent(view, 1500)).toMatchObject({ nodes: ["S4", "S5"], earlier: "S4" });
		});
	});
});

describe("the texts of a log summary", () => {
	const event: Extract<SchedulerEvent, { type: "log_full" }> = {
		type: "log_full",
		tokens: 90_000,
		windowTokens: 250_000,
		nodes: ["S1", "#1", "S2", "#3", "S3", "S5"],
		earlier: "S1",
		said: [{ id: "u2", node: "S3", text: "Keep the old API.", cut: false }],
	};

	it("writes node ids as ranges, thread nodes first", () => {
		expect(idRanges(event.nodes)).toBe("#1, #3, S1 to S3, S5");
		expect(idRanges([])).toBe("");
	});

	it("asks the wake for the summary: what it replaces, the headings, the earlier summary, the user's words", () => {
		const question = logFullQuestion(event);
		expect(question).toContain("The log is full: it holds 90.0K tokens, 36% of the window");
		expect(question).toContain("in place of #1, #3, S1 to S3, S5");
		expect(question).toContain("S1 is an earlier summary: carry over what still holds of it");
		expect(question).toContain("Requirements: every requirement, constraint and preference of the user");
		expect(
			question.endsWith("The user's last messages, word for word, oldest first:\n\n[u2, S3] Keep the old API."),
		).toBe(true);
	});

	it("leaves in the log what the summary stands for and the user's words, not the instructions", () => {
		expect(logFullLine(event)).toBe(
			[
				"The log had grown to 90.0K tokens, 36% of the window. This node's answer is a summary that stands for #1, #3, S1 to S3, S5 from here on; those nodes are rows marked compacted in the state table, and mount reads them.",
				"The user's last messages, word for word, oldest first:",
				"[u2, S3] Keep the old API.",
			].join("\n"),
		);
	});
});
