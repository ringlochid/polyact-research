import { fauxAssistantMessage, fauxText } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { EventLog } from "../../src/core/polyact/store/event-log.ts";
import { userTexts } from "./helpers.ts";
import { createProcessFixture, type ProcessFixture, sendNew, sendTo, toolResults, toolUse } from "./process-fixture.ts";

describe("PolyAct process: the log outgrows a third of the window", () => {
	let fx: ProcessFixture;
	// What the contexts held when the model was called: the summary wake, the wake after it, and the two threads.
	let summaryWake: string[];
	let nextWake: string[];
	let askedAgain: string[];
	let opened: string[];

	beforeEach(() => {
		fx = createProcessFixture();
	});

	afterEach(() => {
		fx.cleanup();
	});

	// A window of 60,000 tokens: the log is full past 20,000. The report thread A writes is 22,000 tokens.
	const report = `REPORT ${"lorem ipsum ".repeat(7333)}`;

	async function run(): Promise<void> {
		const process = fx.open({ windowTokens: 60_000 });
		fx.script({
			scheduler: [
				toolUse(fauxText("[intent] One thread writes it."), sendNew("Write the report.", "write the report")),
				fauxAssistantMessage("[answer] Sent #1."),
				// S2 judges #1. The user writes again while it is awake.
				() => {
					process.submit("Add a chapter on costs.");
					return fauxAssistantMessage("[answer] #1 is merged.");
				},
				// S3 is asked for the summary, and tries to send first.
				toolUse(fauxText("[intent] The chapter first."), sendNew("Add the chapter.", "add the chapter")),
				(context) => {
					summaryWake = userTexts(context);
					return fauxAssistantMessage("[answer] Goal: a report in British spelling. Done: the report, in #1.");
				},
				// S4 gets the user's second message; S5 and S6 judge the two answers.
				(context) => {
					nextWake = userTexts(context);
					return toolUse(
						fauxText("[intent] A knows the report."),
						sendTo("A", "Add a chapter on costs.", "add the chapter"),
					);
				},
				fauxAssistantMessage("[answer] Sent #2."),
				toolUse(fauxText("[intent] A fresh pair of eyes."), sendNew("Check the spelling.", "check the spelling")),
				fauxAssistantMessage("[answer] Sent #3."),
				fauxAssistantMessage("[to user] The report has its chapter, in British spelling."),
			],
			A: [
				fauxAssistantMessage(report),
				(context) => {
					askedAgain = userTexts(context);
					return fauxAssistantMessage("Chapter added.");
				},
			],
			B: [
				(context) => {
					opened = userTexts(context);
					return fauxAssistantMessage("The spelling is British.");
				},
			],
		});
		process.submit("Write the report. Use British spelling.");
		expect(await process.runUntilIdle()).toEqual({ status: "idle" });
	}

	it("wakes the scheduler for the summary alone, ahead of what else is waiting", async () => {
		await run();

		const summary = fx.view().nodes.get("S3");
		expect(summary).toMatchObject({
			kind: "scheduler",
			events: [
				{
					type: "log_full",
					windowTokens: 60_000,
					nodes: ["S1", "#1", "S2"],
					said: [{ node: "S1", text: "Write the report. Use British spelling.", cut: false }],
				},
			],
			parts: [
				{ mark: "intent" },
				{ mark: "answer", text: "Goal: a report in British spelling. Done: the report, in #1." },
			],
		});
		expect(fx.view().nodes.get("S4")).toMatchObject({
			events: [{ type: "user", id: "u2", text: "Add a chapter on costs." }],
		});
		expect(fx.view().summary).toEqual({ node: "S3", at: 3 });
		expect(new EventLog(fx.test.dir.events).pending()).toEqual([]);
	});

	it("refuses to send in that wake and tells it what the summary is for", async () => {
		await run();

		expect(toolResults(fx.schedulerItems("S3"))).toEqual([
			"This wake only writes the summary of the log: nothing is sent, marked or planned in it. Write the summary as your last message; whatever else is waiting comes with your next wake.",
		]);
		expect(fx.view().nodes.has("#2")).toBe(true);
		expect(fx.view().nodes.get("#2")).toMatchObject({ thread: "A", question: "Add a chapter on costs." });
		const question = summaryWake.at(-1);
		expect(question).toContain("Events for the scheduler (wake S3, 1 event):");
		expect(question).toContain("The log is full: it holds");
		expect(question).toContain("in place of #1, S1 to S2");
		expect(question).toContain("[u1, S1] Write the report. Use British spelling.");
	});

	it("starts the scheduler's next context with the summary node and tells it its own size", async () => {
		await run();

		expect(nextWake[0].startsWith("[S3 · scheduler]\nThe log had grown to")).toBe(true);
		expect(nextWake[0]).toContain("[u1, S1] Write the report. Use British spelling.");
		expect(nextWake[0]).toContain("[answer] Goal: a report in British spelling. Done: the report, in #1.");
		expect(nextWake.some((text) => text.includes("REPORT lorem ipsum"))).toBe(false);
		const state = nextWake[1].split("\n");
		expect(state).toContain("#1  |  A  |  merged, compacted  |  22.0K  |  22.0K  |  22.0K  |  write the report");
		expect(nextWake[1]).toMatch(
			/Log: starts with the summary S3, which replaces #1, S1 to S2 \(rows marked compacted; mount them to read them\); 1 nodes, \d+ tokens, \d+% of the window/,
		);
		// The size line ends the state; the events follow it in the same message.
		const events = state.findIndex((line) => line.startsWith("Events for the scheduler"));
		expect(state[events - 2]).toMatch(
			/^Your context as this wake starts: [\d.]+K tokens, \d+% of the window \(60\.0K\)\.$/,
		);
		expect(nextWake).toHaveLength(2);
	});

	it("lists a scheduler node with its three sizes and a title made of its events", async () => {
		await run();

		const rows = nextWake[1].split("\n").filter((line) => line.startsWith("S"));
		expect(rows[0]).toMatch(
			/^S1 {2}\| {2}scheduler {2}\| {2}merged, compacted( {2}\| {2}\d+){3} {2}\| {2}user message u1$/,
		);
		// The wake that judged the report has it in its question: its steps are far larger than its log text.
		expect(rows[1]).toMatch(
			/^S2 {2}\| {2}scheduler {2}\| {2}merged, compacted {2}\| {2}22\.\dK {2}\| {2}22\.\dK {2}\| {2}\d+ {2}\| {2}answer #1$/,
		);
		expect(rows[2]).toMatch(
			/^S3 {2}\| {2}scheduler {2}\| {2}merged( {2}\| {2}[\d.]+K?){3} {2}\| {2}summary of the log up to S2$/,
		);
	});

	it("moves a thread that is asked again to the summary, keeping its own node", async () => {
		await run();

		const types = fx.threadItems("A").map((item) => item.type);
		expect(types.slice(0, 4)).toEqual(["system", "delivered", "delivered", "question"]);
		expect(types.slice(6, 9)).toEqual(["log_start", "delivered", "question"]);
		expect(fx.threadItems("A")[6]).toMatchObject({ summary: "S3", logUpTo: 5 });
		// The context: the log from the summary on, the thread's own first question, and one message with the
		// new table and the new question.
		expect(askedAgain.map((text) => text.slice(0, 24))).toEqual([
			"[S3 · scheduler]\nThe log",
			"Write the report.",
			"Log: starts with the sum",
		]);
		expect(askedAgain[2].endsWith("Question #2 from the scheduler follows.\n\nAdd a chapter on costs.")).toBe(true);
		expect(askedAgain[0]).toContain("[S4 · scheduler]\nThe user wrote (u2): Add a chapter on costs.");
		expect(askedAgain.filter((text) => text.includes("You are thread A."))).toHaveLength(1);
	});

	it("starts a new thread from the summary", async () => {
		await run();

		expect(fx.threadItems("B").map((item) => item.type)).toEqual([
			"system",
			"log_start",
			"delivered",
			"question",
			"message",
			"end",
		]);
		expect(opened[0].startsWith("[S3 · scheduler]\nThe log had grown to")).toBe(true);
		// What was logged after the summary follows it, the other thread's node among it.
		expect(opened[0]).toContain("[#2 · thread A]\nQuestion #2: Add a chapter on costs.\nAnswer #2: Chapter added.");
		expect(opened.some((text) => text.includes("REPORT lorem ipsum"))).toBe(false);
	});
});
