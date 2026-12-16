import { existsSync } from "node:fs";
import { fauxAssistantMessage, fauxText, fauxToolCall, streamSimple } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { renderLogSegment } from "../../src/core/polyact/render/log.ts";
import type { ModelSetup } from "../../src/core/polyact/runtime/model-setup.ts";
import type { ProcessOptions } from "../../src/core/polyact/scheduler/process.ts";
import { EventLog } from "../../src/core/polyact/store/event-log.ts";
import { readUsage } from "../../src/core/polyact/store/usage-log.ts";
import { type ScriptStep, userTexts } from "./helpers.ts";
import {
	createProcessFixture,
	gate,
	type ProcessFixture,
	pause,
	sendNew,
	sendTo,
	toolResults,
	toolUse,
} from "./process-fixture.ts";

describe("PolyAct process", () => {
	let fx: ProcessFixture;

	beforeEach(() => {
		fx = createProcessFixture();
	});

	afterEach(() => {
		fx.cleanup();
	});

	describe("one task from start to idle", () => {
		async function runOneTask(overrides: Partial<ProcessOptions> = {}): Promise<void> {
			fx.script({
				scheduler: [
					toolUse(
						fauxText("[intent] One small task: hand it to one thread."),
						sendNew("Create hello.txt.", "create hello.txt"),
					),
					fauxAssistantMessage("[answer] Sent #1 to thread A."),
					fauxAssistantMessage("[to user] hello.txt is created, see #1."),
				],
				A: [fauxAssistantMessage("Created hello.txt with one line.")],
			});
			const process = fx.open(overrides);
			process.submit("Please create hello.txt");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });
		}

		it("commits the wake, runs the thread, judges the answer in the next wake and goes idle", async () => {
			await runOneTask();

			expect(fx.records().map((record) => record.type)).toEqual([
				"send",
				"scheduler_node",
				"commit",
				"answer",
				"scheduler_node",
				"commit",
			]);
			const now = fx.view();
			expect(now.log).toEqual(["S1", "#1", "S2"]);
			expect(now.nodes.get("#1")).toMatchObject({
				status: "merged",
				verdict: { by: "S2", how: "merged" },
			});
			expect(new EventLog(fx.test.dir.events).pending()).toEqual([]);
			// The node the reply points to reaches the user as the thread wrote it.
			expect(fx.toUser).toEqual(["hello.txt is created, see #1.\n\n#1:\nCreated hello.txt with one line."]);
		});

		it("shows the log as questions and answers with the scheduler's replies and actions", async () => {
			await runOneTask();

			expect(renderLogSegment(fx.view())).toBe(
				[
					"[S1 · scheduler]",
					"The user wrote (u1): Please create hello.txt",
					"[intent] One small task: hand it to one thread.",
					"- sent #1 to the new thread A: create hello.txt",
					"[answer] Sent #1 to thread A.",
					"",
					"[#1 · thread A]",
					"Question #1: Create hello.txt.",
					"Answer #1: Created hello.txt with one line.",
					"",
					"[S2 · scheduler]",
					"Thread A answered #1.",
					"[to user] hello.txt is created, see #1.",
				].join("\n"),
			);
		});

		it("gives the thread the shared system message, the log, the state table and then the question", async () => {
			await runOneTask();

			const items = fx.threadItems("A");
			expect(items.map((item) => item.type)).toEqual([
				"system",
				"delivered",
				"delivered",
				"question",
				"message",
				"end",
			]);
			expect(items[0]).toEqual(fx.schedulerItems("S1")[0]);
			expect(items[1]).toMatchObject({ kind: "log", logUpTo: 1 });
			expect(items[2]).toMatchObject({ kind: "table" });
			if (items[2].type !== "delivered") throw new Error("The third item must be the state table");
			expect(items[2].text).toContain("A (you)  |  running");
			expect(items[2].text).toContain(`You are thread A. Your working directory is ${fx.cwd} (workspace main).`);
			// The wake that sent the question has committed: the node is running, and listed once.
			const rows = items[2].text.split("\n");
			expect(rows.filter((row) => row.startsWith("#1  |"))).toEqual([
				"#1  |  A  |  running  |  0  |  0  |  -  |  create hello.txt",
			]);
			expect(rows.slice(rows.indexOf("User messages"), rows.indexOf("User messages") + 3)).toEqual([
				"User messages",
				"id  |  node  |  status  |  first line",
				"u1  |  S1  |  not answered  |  Please create hello.txt",
			]);
		});

		it("shows the scheduler the message it wakes for as not answered, and the next wake that it was", async () => {
			await runOneTask();
			const first = fx.schedulerItems("S1").find((item) => item.type === "delivered" && item.kind === "table");
			if (first?.type !== "delivered") throw new Error("The wake starts with its state");
			expect(first.text).toContain("u1  |  -  |  not answered  |  Please create hello.txt");
			// The second wake sent nothing and ended with a reply to the user: that answered what the user asked.
			expect(fx.view().userMessages).toEqual([
				{ id: "u1", node: "S1", text: "Please create hello.txt", answeredIn: "S2" },
			]);
		});

		it("ends the scheduler's context with the events, the answer in full", async () => {
			await runOneTask();

			const question = fx.schedulerItems("S2").find((item) => item.type === "question");
			expect(question).toMatchObject({
				node: "S2",
				text: [
					"Events for the scheduler (wake S2, 1 event):",
					"",
					"Thread A answered #1. Judge it.",
					"[#1 · thread A]",
					"Question #1: Create hello.txt.",
					"Answer #1: Created hello.txt with one line.",
				].join("\n"),
			});
		});

		it("counts the scheduler's model calls under its own name", async () => {
			await runOneTask();

			expect(readUsage(fx.test.dir.usage).map((row) => [row.who, row.node])).toEqual([
				["scheduler", "S1"],
				["scheduler", "S1"],
				["A", "#1"],
				["scheduler", "S2"],
			]);
		});

		it("calls the scheduler's own model when the process mixes two", async () => {
			const threads = fx.test.modelSetup;
			await runOneTask({ schedulerModelSetup: { ...threads, model: { ...threads.model, id: "faux-scheduler" } } });

			expect(readUsage(fx.test.dir.usage).map((row) => [row.who, row.model])).toEqual([
				["scheduler", "faux-scheduler"],
				["scheduler", "faux-scheduler"],
				["A", "faux-1"],
				["scheduler", "faux-scheduler"],
			]);
		});

		// The threads' setup and the scheduler's, of one model; each notes its name on every call made with it.
		function namedSetups(): { threads: ModelSetup; scheduler: ModelSetup; calls: string[] } {
			const calls: string[] = [];
			const named = (name: string): ModelSetup => ({
				...fx.test.modelSetup,
				streamFn: (model, context, options) => {
					calls.push(name);
					return streamSimple(model, context, options);
				},
			});
			return { threads: named("threads"), scheduler: named("scheduler"), calls };
		}

		it("shows a wake that only the user woke the opening of its own node at the end of its log", async () => {
			await runOneTask();

			// The first wake has no log yet: its log is the opening of S1, the text S2's log starts with.
			const [, log, , question] = fx.schedulerItems("S1");
			expect(log).toMatchObject({
				type: "delivered",
				kind: "log",
				text: "[S1 · scheduler]\nThe user wrote (u1): Please create hello.txt",
			});
			expect(question).toMatchObject({
				type: "question",
				text: [
					"Events for the scheduler (wake S1, 1 event):",
					"",
					"The user wrote (u1): the message is at the end of the log above, under [S1 · scheduler].",
				].join("\n"),
			});
			const later = fx.schedulerItems("S2")[1];
			if (log.type !== "delivered" || later.type !== "delivered") throw new Error("Both wakes start with a log");
			expect(later.text.startsWith(`${log.text}\n`)).toBe(true);
			// An answer enters the log before the node of the wake that judges it: S2's log does not open S2.
			expect(later.text).not.toContain("[S2 · scheduler]");
		});

		it("sends the requests of a process with one thread by one cache key, the scheduler's", async () => {
			const setups = namedSetups();
			await runOneTask({ modelSetup: setups.threads, schedulerModelSetup: setups.scheduler });

			expect(setups.calls).toEqual(["scheduler", "scheduler", "scheduler", "scheduler"]);
		});

		it("keeps a thread that was opened alone on the scheduler's key when another thread is opened later", async () => {
			const setups = namedSetups();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread first."), sendNew("Part one.", "part one")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(
						fauxText("[judgement] One is done; a second part is left."),
						sendNew("Part two.", "part two"),
						sendTo("A", "Part three.", "part three"),
					),
					fauxAssistantMessage("[answer] Sent."),
					// The two answers arrive in one wake or in two.
					fauxAssistantMessage("[to user] Judged."),
					fauxAssistantMessage("[to user] Judged."),
				],
				A: [fauxAssistantMessage("One done."), fauxAssistantMessage("Three done.")],
				B: [fauxAssistantMessage("Two done.")],
			});
			const process = fx.open({ modelSetup: setups.threads, schedulerModelSetup: setups.scheduler });
			process.submit("Do the parts");
			await process.runUntilIdle();

			// Only B, opened when A already existed, goes by the threads' key: one call.
			expect(setups.calls.filter((name) => name === "threads")).toHaveLength(1);
		});

		it("sends the scheduler's requests by its own key and those of threads opened together by theirs", async () => {
			const setups = namedSetups();
			fx.script({
				scheduler: [
					toolUse(
						fauxText("[intent] Two threads."),
						sendNew("Part one.", "part one"),
						sendNew("Part two.", "part two"),
					),
					fauxAssistantMessage("[answer] Sent."),
					// The two answers arrive in one wake or in two.
					fauxAssistantMessage("[to user] Judged."),
					fauxAssistantMessage("[to user] Judged."),
				],
				A: [fauxAssistantMessage("One done.")],
				B: [fauxAssistantMessage("Two done.")],
			});
			const process = fx.open({ modelSetup: setups.threads, schedulerModelSetup: setups.scheduler });
			process.submit("Do both parts");
			await process.runUntilIdle();

			// The first wake cannot know that it will open two threads: it is on the scheduler's key like every wake.
			expect(setups.calls.slice(0, 2)).toEqual(["scheduler", "scheduler"]);
			const later = setups.calls.slice(2);
			expect(later.filter((name) => name === "threads")).toHaveLength(2);
			expect(later.filter((name) => name === "scheduler").length).toBeGreaterThanOrEqual(1);
		});
	});

	describe("the two checks on the scheduler's tool calls", () => {
		it("refuses the first send of a wake that has written nothing, once", async () => {
			fx.script({
				scheduler: [
					toolUse(sendNew("Do it.", "first try"), sendNew("Do more.", "first try, second call")),
					toolUse(fauxText("[intent] Hand it to one thread."), sendNew("Do it.", "second try")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Done.")],
			});
			const process = fx.open();
			process.submit("Do it");
			await process.runUntilIdle();

			const results = toolResults(fx.schedulerItems("S1"));
			expect(results[0]).toContain("First write your [intent]");
			expect(results[1]).toContain("First write your [intent]");
			expect(results[2]).toBe("Question #1 goes to the new thread A when this wake ends.");
			expect(fx.records().filter((record) => record.type === "send")).toHaveLength(1);
		});

		it("lets a send through when the same reply has text ahead of it", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("Hand it to one thread."), sendNew("Do it.", "do it")),
					fauxAssistantMessage("Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Done.")],
			});
			const process = fx.open();
			process.submit("Do it");
			await process.runUntilIdle();

			// Unmarked text is an intent in the middle of a wake and the answer at its end.
			expect(fx.view().nodes.get("S1")).toMatchObject({
				parts: [
					{ kind: "reply", mark: "intent", text: "Hand it to one thread." },
					{ kind: "action", text: "sent #1 to the new thread A: do it" },
					{ kind: "reply", mark: "answer", text: "Sent." },
				],
			});
		});

		it("refuses the scheduler's work tools and a thread's scheduler tools", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] Look first."), fauxToolCall("bash", { command: "ls" })),
					toolUse(sendNew("List the files.", "list files")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [
					toolUse(sendNew("Help me.", "help")),
					// Without the title the schema would refuse it first; the thread must hear the real reason at once.
					toolUse(fauxToolCall("send", { to: "scheduler", text: "Listed." })),
					fauxAssistantMessage("Listed."),
				],
			});
			const process = fx.open();
			process.submit("List the files");
			await process.runUntilIdle();

			expect(toolResults(fx.schedulerItems("S1"))[0]).toContain("You are the scheduler and do no work yourself");
			const refused = toolResults(fx.threadItems("A"));
			expect(refused[0]).toContain("send, mark and plan are the scheduler's tools");
			expect(refused[1]).toContain("send, mark and plan are the scheduler's tools");
			expect(fx.view().threads.size).toBe(1);
		});
	});

	describe("a wake whose reply holds only a judgement or an intent", () => {
		const harnessSteers = (batch: string): string[] =>
			fx.schedulerItems(batch).flatMap((item) => (item.type === "steer" ? [`${item.source}: ${item.text}`] : []));

		it("is called again with nothing appended when it has sent nothing, and goes on in the same wake", async () => {
			let roles: string[] = [];
			fx.script({
				scheduler: [
					fauxAssistantMessage("[intent] I'll have one thread do it."),
					(context) => {
						roles = context.messages.map((message) => message.role);
						return toolUse(sendNew("Do it.", "do it"));
					},
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Done.")],
			});
			const process = fx.open();
			process.submit("Do it");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			// The second request ends with the scheduler's own reply: the harness said nothing in between.
			expect(roles.at(-1)).toBe("assistant");
			expect(harnessSteers("S1")).toEqual([]);
			expect(fx.view().nodes.get("S1")).toMatchObject({
				parts: [
					{ kind: "reply", mark: "intent", text: "I'll have one thread do it." },
					{ kind: "action", text: "sent #1 to the new thread A: do it" },
					{ kind: "reply", mark: "answer", text: "Sent #1." },
				],
			});
			expect(fx.view().nodes.get("#1")).toMatchObject({ status: "merged" });
		});

		it("ends on the third such reply and is reminded then, once: the next one is taken as it is", async () => {
			fx.script({
				scheduler: [
					fauxAssistantMessage("[judgement] Nothing to judge yet."),
					fauxAssistantMessage("[intent] I'll have one thread do it."),
					fauxAssistantMessage("[intent] One thread will do it."),
					fauxAssistantMessage("[intent] It will be one thread."),
				],
			});
			const process = fx.open();
			process.submit("Do it");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			const steers = harnessSteers("S1");
			expect(steers).toHaveLength(1);
			expect(steers[0]).toContain("harness: Your wake is ending on an [intent], and it has sent nothing");
			expect(fx.view().log).toEqual(["S1"]);
			expect(fx.view().threads.size).toBe(0);
		});

		it("ends on what follows it: unmarked text is the wake's answer, and the user is still unanswered", async () => {
			fx.script({
				scheduler: [
					fauxAssistantMessage("[intent] I'll have one thread do it."),
					fauxAssistantMessage("Nothing to do after all."),
					fauxAssistantMessage("[to user] Nothing to do."),
				],
			});
			const process = fx.open();
			process.submit("Do it");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			const steers = harnessSteers("S1");
			expect(steers).toHaveLength(1);
			expect(steers[0]).toContain("nothing in this wake has reached the user");
			expect(fx.toUser).toEqual(["Nothing to do."]);
		});

		it("ends as before on a reply that also holds text for the user", async () => {
			fx.script({
				scheduler: [fauxAssistantMessage("[judgement] Nothing to do.\n[to user] Nothing to do.")],
			});
			const process = fx.open();
			process.submit("Do it");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			expect(harnessSteers("S1")).toEqual([]);
			expect(fx.toUser).toEqual(["Nothing to do."]);
		});

		it("ends on it once the wake has sent a question", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Do it.", "do it")),
					fauxAssistantMessage("[intent] Waiting for #1."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Done.")],
			});
			const process = fx.open();
			process.submit("Do it");
			await process.runUntilIdle();

			expect(harnessSteers("S1")).toEqual([]);
		});
	});

	describe("a wake that ends the work with nothing said to the user", () => {
		const harnessSteers = (batch: string): string[] =>
			fx
				.schedulerItems(batch)
				.flatMap((item) => (item.type === "steer" && item.source === "harness" ? [item.text] : []));
		const firstWake = [
			toolUse(fauxText("[intent] One thread."), sendNew("Write the report.", "write the report")),
			fauxAssistantMessage("[answer] Sent #1."),
		];

		it("is told, when its last text has no mark, that the user's message is not answered", async () => {
			fx.script({
				scheduler: [
					...firstWake,
					// GPT-6.1 Sol's way of ending a single task: a report for the user, without a mark.
					fauxAssistantMessage("The report is written, in #1."),
					fauxAssistantMessage("[to user] The report is written, in #1."),
				],
				A: [fauxAssistantMessage("Report written.")],
			});
			const process = fx.open();
			process.submit("Write the report");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			expect(harnessSteers("S2")).toEqual([
				"Your wake is ending with nothing sent and no thread at work, and the user's message u1 is not answered: nothing in this wake has reached the user. Only text marked [to user] goes to the user.",
			]);
			expect(fx.toUser.at(-1)).toContain("The report is written, in #1.");
			expect(fx.view().userMessages).toEqual([expect.objectContaining({ id: "u1", answeredIn: "S2" })]);
		});

		it("is told so when its last text is marked [answer], and decides what to do itself", async () => {
			fx.script({
				scheduler: [
					...firstWake,
					fauxAssistantMessage("[answer] #1 is merged."),
					// Told the facts, it may as well send more work: the reminder decides nothing.
					toolUse(fauxText("[intent] A check first."), sendNew("Check the report.", "check the report")),
					fauxAssistantMessage("[answer] Sent #2."),
					fauxAssistantMessage("[to user] The report is written and checked."),
				],
				A: [fauxAssistantMessage("Report written.")],
				B: [fauxAssistantMessage("Checked.")],
			});
			const process = fx.open();
			process.submit("Write the report");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			expect(harnessSteers("S2")).toHaveLength(1);
			expect(fx.view().nodes.get("#2")).toMatchObject({ thread: "B", status: "merged" });
			expect(fx.toUser.at(-1)).toContain("The report is written and checked.");
		});

		it("is reminded once: a wake that ends the same way again is taken as it is", async () => {
			fx.script({
				scheduler: [
					...firstWake,
					fauxAssistantMessage("[answer] #1 is merged."),
					fauxAssistantMessage("Nothing more."),
				],
				A: [fauxAssistantMessage("Report written.")],
			});
			const process = fx.open();
			process.submit("Write the report");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			expect(harnessSteers("S2")).toHaveLength(1);
			expect(fx.view().userMessages[0].answeredIn).toBeUndefined();
		});

		it("is not reminded when it has told the user", async () => {
			fx.script({
				scheduler: [...firstWake, fauxAssistantMessage("[to user] The report is written, in #1.")],
				A: [fauxAssistantMessage("Report written.")],
			});
			const process = fx.open();
			process.submit("Write the report");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			expect(harnessSteers("S2")).toEqual([]);
		});
	});

	describe("intermediate replies", () => {
		const threadRules = async (intermediateReplies: "on" | "off") => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread does it."), sendNew("Do it.", "do it")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Did it.")],
			});
			const process = fx.open({ intermediateReplies });
			process.submit("Do it");
			await process.runUntilIdle();
			const system = fx.threadItems("A")[0];
			if (system.type !== "system") throw new Error("The first item must be the system message");
			return system.message.sections?.polyact;
		};

		it("are not spoken of unless the process asks for them", async () => {
			expect(await threadRules("off")).not.toContain("write a short line of ordinary text now and then");
		});

		it("are asked of the threads when the process asks for them", async () => {
			const rules = await threadRules("on");
			expect(rules).toContain("write a short line of ordinary text now and then");
			expect(rules).toContain("The scheduler reads these while you work");
		});
	});

	describe("the task's own programs", () => {
		const run = async (
			taskPrograms: string[],
			scheduler: ScriptStep[],
			thread: ScriptStep[],
			taskProgramUsage = "",
		) => {
			fx.script({ scheduler, A: thread });
			const process = fx.open({ taskPrograms, taskProgramUsage });
			process.submit("Do it");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });
			const system = fx.threadItems("A")[0];
			if (system.type !== "system") throw new Error("The first item must be the system message");
			return {
				prompt: system.message.sections?.polyact ?? "",
				tools: system.message.sections?.tools ?? "",
				usage: system.message.sections?.task_programs,
			};
		};
		const oneThread = [
			toolUse(fauxText("[intent] One thread does it."), sendNew("Do it.", "do it")),
			fauxAssistantMessage("[answer] Sent."),
		];

		it("are not spoken of, and no tool is declared, unless the process is given some", async () => {
			const { prompt, tools, usage } = await run(
				[],
				[...oneThread, fauxAssistantMessage("[to user] Done.")],
				[fauxAssistantMessage("Did it.")],
			);

			expect(prompt).not.toContain("task_program");
			expect(tools).not.toContain("task_program");
			expect(usage).toBeUndefined();
			expect(prompt).toContain("- send, mark and plan are the scheduler's tools; your calls to them are refused.");
		});

		it("can be run by the scheduler, and nothing else can", async () => {
			const { prompt, tools } = await run(
				["node"],
				[
					...oneThread,
					toolUse(
						fauxText("[judgement] It is done."),
						fauxToolCall("task_program", { command: "node --version" }),
						fauxToolCall("task_program", { command: "node --version; ls" }),
						fauxToolCall("task_program", { command: "ls" }),
					),
					fauxAssistantMessage("[to user] Done."),
				],
				[fauxAssistantMessage("Did it.")],
			);

			expect(prompt).toContain(
				"The programs the task itself provides (node) are the exception: task_program runs one of them and returns what it prints.",
			);
			expect(prompt).toContain("- send, mark, plan and task_program are the scheduler's tools");
			expect(tools).toContain("task_program");
			const [ran, chained, other] = toolResults(fx.schedulerItems("S2"));
			expect(ran).toMatch(/^v\d+\./);
			expect(chained).toContain("Not run. Only the programs the task provides can be run here (node)");
			expect(other).toContain("Not run. Only the programs the task provides can be run here (node)");
		});

		it("stand in the shared system prompt with what they printed about themselves, when the process was given that", async () => {
			const text = "The task provides programs of its own.\n\n$ node --help\nUsage: node [options]";
			const { prompt, usage } = await run(
				["node"],
				[...oneThread, fauxAssistantMessage("[to user] Done.")],
				[fauxAssistantMessage("Did it.")],
				text,
			);

			// A section of its own, under the tag and in the words the single agent is given (single-agent.test.ts).
			expect(usage).toBe(`<task_programs>\n${text}\n</task_programs>`);
			expect(prompt).not.toContain("Usage: node");
			// The scheduler's wake starts from the same system message as the thread.
			const system = fx.schedulerItems("S1")[0];
			if (system.type !== "system") throw new Error("The first item must be the system message");
			expect(system.message.sections?.task_programs).toBe(usage);
		});

		it("are run by a thread with bash: its call of the scheduler's tool is refused", async () => {
			await run(
				["node"],
				[...oneThread, fauxAssistantMessage("[to user] Done.")],
				[toolUse(fauxToolCall("task_program", { command: "node --version" })), fauxAssistantMessage("Did it.")],
			);

			expect(toolResults(fx.threadItems("A"))).toEqual([
				"task_program is the scheduler's tool, and you are a thread: run the program with bash.",
			]);
		});
	});

	describe("the todo checklist", () => {
		const firstThread = async (todo: "on" | "off") => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread does it."), sendNew("Do it.", "do it")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Did it.")],
			});
			const process = fx.open({ todo });
			process.submit("Do it");
			await process.runUntilIdle();
			const system = fx.threadItems("A")[0];
			if (system.type !== "system") throw new Error("The first item must be the system message");
			return system.message;
		};

		it("is neither declared nor spoken of unless the process has it", async () => {
			const message = await firstThread("off");
			expect(message.toolsAdded?.map((tool) => tool.name)).not.toContain("todo");
			expect(message.sections?.polyact).not.toContain("todo");
		});

		it("is declared to every context and explained to the threads when the process has it", async () => {
			const message = await firstThread("on");
			expect(message.toolsAdded?.map((tool) => tool.name)).toContain("todo");
			expect(message.sections?.polyact).toContain("todo is your own checklist");
		});
	});

	describe("a wake that fails", () => {
		it("commits nothing, keeps its events and leaves its numbers unused", async () => {
			const failed = fauxAssistantMessage("", { stopReason: "error", errorMessage: "model down" });
			fx.script({
				scheduler: [
					toolUse(fauxText("[to user] Starting."), sendNew("Do it.", "do it")),
					failed,
					toolUse(fauxText("[intent] Again."), sendNew("Do it.", "do it")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				B: [fauxAssistantMessage("Done.")],
			});
			const process = fx.open();
			process.submit("Do it");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			// The failed attempt used #1 and the name A; nothing of it was delivered.
			expect(existsSync(fx.test.dir.thread("A"))).toBe(false);
			expect([...fx.view().threads.keys()]).toEqual(["B"]);
			expect(fx.view().log).toEqual(["S1", "#2", "S2"]);
			expect(existsSync(fx.test.dir.scheduler("S1.2"))).toBe(true);
			const retried = fx.schedulerItems("S1.2").find((item) => item.type === "question");
			expect(retried).toMatchObject({
				text: expect.stringContaining(
					"An earlier attempt at this wake failed after it had already told the user: Starting.",
				),
			});
		});

		it("stops the process after three failed wakes in a row", async () => {
			const failed = (): ScriptStep => fauxAssistantMessage("", { stopReason: "error", errorMessage: "model down" });
			fx.script({ scheduler: [failed(), failed(), failed()] });
			const process = fx.open();
			process.submit("Do it");

			expect(await process.runUntilIdle()).toEqual({
				status: "failed",
				error: "The scheduler's wake S1 failed: model down",
			});
			expect(new EventLog(fx.test.dir.events).pending()).toHaveLength(1);
			expect(fx.records()).toEqual([]);
			expect(readUsage(fx.test.dir.usage)).toHaveLength(3);
		});

		it("ends the nodes in progress when the scheduler cannot go on", async () => {
			const failed = (): ScriptStep => fauxAssistantMessage("", { stopReason: "error", errorMessage: "model down" });
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write the report.", "write the report")),
					fauxAssistantMessage("[answer] Sent."),
					failed(),
					failed(),
					failed(),
				],
				A: [
					async () => {
						// The message wakes the scheduler while the thread is still at work.
						process.submit("And a summary, please");
						await pause(200);
						return fauxAssistantMessage("Never seen.");
					},
				],
			});
			process.submit("Write the report");

			expect(await process.runUntilIdle()).toEqual({
				status: "failed",
				error: "The scheduler's wake S2 failed: model down",
			});
			expect(fx.threadItems("A").at(-1)).toEqual({
				type: "end",
				node: "#1",
				outcome: { status: "stopped", reason: "aborted" },
			});
			expect(process.threads().map((thread) => thread.activity())).toEqual([{ state: "idle" }]);
		});

		it("ends the process at once, without another attempt, when the wake's context does not fit the window", async () => {
			fx.script({ scheduler: [fauxAssistantMessage("[to user] Never asked.")] });
			// Smaller than the shared system message alone.
			const process = fx.open({ windowTokens: 500 });
			process.submit("Do it");

			const end = await process.runUntilIdle();
			expect(end).toMatchObject({ status: "failed" });
			if (end.status !== "failed") throw new Error("The process must have failed");
			expect(end.error).toMatch(
				/^The scheduler's wake S1 failed: The context window is not enough: the context holds \d+ tokens and the window is 500 tokens\.$/,
			);
			// One attempt: the request was not sent, and its aborted call is the only one on record.
			expect(existsSync(fx.test.dir.scheduler("S1.2"))).toBe(false);
			expect(readUsage(fx.test.dir.usage)).toHaveLength(1);
			expect(new EventLog(fx.test.dir.events).pending()).toHaveLength(1);
		});
	});

	describe("judging", () => {
		it("shows an abandoned node with the reason in the log and closes its thread", async () => {
			let newThreadContext: string[] = [];
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Fix the bug.", "fix the bug")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(
						fauxText("[judgement] #1 changed the wrong file."),
						fauxToolCall("mark", { node: "#1", reason: "changed the wrong file" }),
						sendTo("A", "Fix it in parser.ts instead.", "fix in parser.ts"),
					),
					toolUse(fauxText("[intent] A new thread."), sendNew("Fix it in parser.ts instead.", "fix in parser.ts")),
					fauxAssistantMessage("[answer] Abandoned #1, asked a new thread."),
					fauxAssistantMessage("[to user] Fixed, see #2; #1 changed the wrong file."),
				],
				A: [fauxAssistantMessage("Fixed it in lexer.ts.")],
				B: [
					(context) => {
						newThreadContext = userTexts(context);
						return fauxAssistantMessage("Fixed it in parser.ts.");
					},
				],
			});
			const process = fx.open();
			process.submit("Fix the bug");
			await process.runUntilIdle();

			const now = fx.view();
			expect(now.nodes.get("#1")).toMatchObject({
				status: "abandoned",
				verdict: { reason: "changed the wrong file" },
			});
			expect(now.threads.get("A")).toMatchObject({ closed: { by: "S2", node: "#1" } });
			expect(now.nodes.get("#2")).toMatchObject({ status: "merged", thread: "B" });
			// The user gets the answer the reply points to; the abandoned one it mentions is not passed on.
			expect(fx.toUser.at(-1)).toBe("Fixed, see #2; #1 changed the wrong file.\n\n#2:\nFixed it in parser.ts.");
			expect(toolResults(fx.schedulerItems("S2"))).toEqual([
				"#1 is abandoned when this wake ends, and thread A is closed with it: further work goes to a new thread.",
				'Thread A is closed: its node #1 was abandoned. Send the question to "new"; a new thread starts from the log, which has that node and the reason. Nothing was sent.',
				"Question #2 goes to the new thread B when this wake ends.",
			]);
			// The new thread starts from the log, which has the abandoned node and the reason, and its table shows A closed.
			expect(
				newThreadContext.some((text) => text.includes("[#1 · thread A · abandoned: changed the wrong file]")),
			).toBe(true);
			expect(
				newThreadContext.some((text) =>
					text.includes("- abandoned #1 and closed thread A: changed the wrong file"),
				),
			).toBe(true);
			expect(newThreadContext.some((text) => /\nA {2}\| {2}closed {2}\|/.test(text))).toBe(true);
			// Nothing in the closed thread's own context was rewritten.
			expect(fx.threadItems("A").some((item) => item.type === "level")).toBe(false);
		});

		// Two threads at work; thread A answers, the next wake judges #1 and thread B goes on with a tool call.
		async function judgedBesideWork(
			tableChanges: ProcessOptions["tableChanges"],
			judge: ScriptStep,
			goesOn: boolean,
		): Promise<string[]> {
			const judged = gate();
			let afterChange: string[] = [];
			const lastOfB: ScriptStep = (context) => {
				afterChange = userTexts(context);
				return fauxAssistantMessage("Tests written.");
			};
			fx.script({
				scheduler: [
					toolUse(
						fauxText("[intent] Two threads."),
						sendNew("Write the parser.", "write the parser"),
						sendNew("Write its tests.", "write the tests"),
					),
					fauxAssistantMessage("[answer] Sent."),
					judge,
					() => {
						judged.open();
						return fauxAssistantMessage("[answer] Judged #1.");
					},
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("Parser written.")],
				B: [
					async () => {
						// Still at work when the wake that judges #1 commits.
						await judged.opened;
						await pause(50);
						return goesOn
							? toolUse(fauxToolCall("read", { path: "missing.txt" }))
							: fauxAssistantMessage("Tests written.");
					},
					lastOfB,
				],
			});
			const process = fx.open({ tableChanges });
			process.submit("Write a parser with tests");
			await process.runUntilIdle();
			return afterChange;
		}

		const abandonFirst = toolUse(
			fauxText("[judgement] #1 is the wrong parser."),
			fauxToolCall("mark", { node: "#1", reason: "wrong grammar" }),
		);
		// An answer that is not abandoned is merged; the plan call only keeps the wake at two model calls.
		const mergeFirst = toolUse(
			fauxText("[judgement] #1 is fine."),
			fauxToolCall("plan", { items: [{ text: "tests", status: "in_progress" }] }),
		);
		const changesOf = (thread: string) =>
			fx.threadItems(thread).filter((item) => item.type === "delivered" && item.kind === "table_change");

		it("shows a thread at work that another thread's node was abandoned, with its next request", async () => {
			const afterChange = await judgedBesideWork("abandoned", abandonFirst, true);
			// The row has the table's columns: the node is answered, so its three sizes are known.
			expect(afterChange.at(-1)?.split("\n")).toEqual([
				"State table, changed while you work:",
				"id  |  thread  |  status  |  level 1  |  level 2  |  level 3  |  title",
				expect.stringMatching(
					/^#1 {2}\| {2}A {2}\| {2}abandoned: wrong grammar( {2}\| {2}\d+){3} {2}\| {2}write the parser$/,
				),
				"Closed (given no further question): thread A",
				expect.stringMatching(
					/^Your context now: [\d.]+K? \/ [\d.]+K \(\d+%\), the limit at which it is made smaller\.$/,
				),
			]);
			// A itself was idle and is closed: nothing reaches it any more.
			expect(changesOf("A")).toHaveLength(0);
		});

		it("does not make a node go on for a change of the table", async () => {
			await judgedBesideWork("all", abandonFirst, false);
			expect(changesOf("B")).toHaveLength(0);
			expect(readUsage(fx.test.dir.usage).filter((row) => row.who === "B")).toHaveLength(1);
		});

		it("shows every change of a node's status only when the process asks for all changes", async () => {
			expect(await judgedBesideWork("abandoned", mergeFirst, true)).not.toContain(
				"State table, changed while you work:",
			);
			expect(changesOf("B")).toHaveLength(0);
		});

		it("shows a thread at work that another thread's node was merged when the process asks for all changes", async () => {
			const afterChange = await judgedBesideWork("all", mergeFirst, true);
			expect(afterChange.at(-1)?.split("\n")).toEqual([
				"State table, changed while you work:",
				"id  |  thread  |  status  |  level 1  |  level 2  |  level 3  |  title",
				expect.stringMatching(/^#1 {2}\| {2}A {2}\| {2}merged( {2}\| {2}\d+){3} {2}\| {2}write the parser$/),
				expect.stringMatching(
					/^Your context now: [\d.]+K? \/ [\d.]+K \(\d+%\), the limit at which it is made smaller\.$/,
				),
			]);
		});

		it("tells a thread at work its own size once it has grown into the next quarter of its limit", async () => {
			let afterOutput: string[] = [];
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Print the data.", "print the data")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [
					// About 7,500 tokens of output: past a quarter of the limit of a 40,000-token window (23,616).
					toolUse(fauxToolCall("bash", { command: `node -e "process.stdout.write('x'.repeat(30000))"` })),
					(context) => {
						afterOutput = userTexts(context);
						return fauxAssistantMessage("Printed.");
					},
				],
			});
			const process = fx.open({ windowTokens: 40_000 });
			process.submit("Print the data");
			await process.runUntilIdle();
			expect(afterOutput.at(-1)).toMatch(
				/^Your context now: [\d.]+K \/ 23\.6K \(\d+%\), the limit at which it is made smaller\.$/,
			);
		});

		it("abandons a merged node of the log by itself and closes its thread", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Step one.", "step one")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(fauxText("[intent] Go on."), sendTo("A", "Step two.", "step two")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(
						fauxText("[judgement] Step one was wrong all along."),
						fauxToolCall("mark", { node: "1", reason: "wrong approach" }),
					),
					fauxAssistantMessage("[to user] Step one is abandoned."),
				],
				A: [fauxAssistantMessage("One done."), fauxAssistantMessage("Two done.")],
			});
			const process = fx.open();
			process.submit("Two steps");
			await process.runUntilIdle();

			expect(fx.view().nodes.get("#1")).toMatchObject({
				status: "abandoned",
				abandoned: { by: "S3", reason: "wrong approach" },
			});
			// #2 was judged by the same wake and stays merged: abandoning takes no other node with it.
			expect(fx.view().nodes.get("#2")).toMatchObject({ status: "merged" });
			expect(fx.view().threads.get("A")).toMatchObject({ closed: { by: "S3", node: "#1" } });
			expect(toolResults(fx.schedulerItems("S3"))[0]).toBe(
				"#1 is abandoned when this wake ends, and thread A is closed with it: further work goes to a new thread.",
			);
		});

		it("refuses to abandon a node of the thread the wake has just sent a question", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Step one.", "step one")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(
						fauxText("[intent] Go on."),
						sendTo("A", "Step two.", "step two"),
						fauxToolCall("mark", { node: "#1", reason: "wrong approach" }),
					),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("One done."), fauxAssistantMessage("Two done.")],
			});
			const process = fx.open();
			process.submit("Two steps");
			await process.runUntilIdle();

			expect(toolResults(fx.schedulerItems("S2"))[1]).toBe(
				"Abandoning #1 closes thread A, and this wake has already sent it question #2. Nothing was marked.",
			);
			expect(fx.view().nodes.get("#1")).toMatchObject({ status: "merged" });
			expect(fx.view().threads.get("A")?.closed).toBeUndefined();
		});
	});

	describe("sending to a thread at work", () => {
		it("holds the thread's end until the wake commits, then delivers the steer", async () => {
			const firstReply = gate();
			let answeredBeforeCommit: boolean | undefined;
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write the report.", "write the report")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(
						fauxText("[intent] Pass the user's change on to A."),
						sendTo("A", "Write it in French.", "in French"),
					),
					async () => {
						// The thread now tries to end while this wake has an uncommitted steer for it.
						firstReply.open();
						await pause(50);
						answeredBeforeCommit = fx.records().some((record) => record.type === "answer");
						return fauxAssistantMessage("[answer] Steered A.");
					},
					fauxAssistantMessage("[to user] The report is written in French."),
				],
				A: [
					async () => {
						process.submit("In French, please");
						await firstReply.opened;
						return fauxAssistantMessage("Report written in English.");
					},
					fauxAssistantMessage("Report rewritten in French."),
				],
			});
			process.submit("Write the report");
			await process.runUntilIdle();

			expect(answeredBeforeCommit).toBe(false);
			const types = fx
				.threadItems("A")
				.slice(3)
				.map((item) => (item.type === "delivered" ? `delivered ${item.kind}` : item.type));
			// The steer arrives alone: nothing of the log comes with it.
			expect(types).toEqual(["question", "message", "steer", "message", "end"]);
			expect(fx.view().nodes.get("#1")).toMatchObject({
				answer: {
					outcome: { status: "answered", answer: "Report rewritten in French." },
					parts: [
						{ kind: "reply", text: "Report written in English." },
						{ kind: "steer", source: "scheduler", text: "Write it in French." },
					],
				},
			});
			expect(fx.view().log).toEqual(["S1", "S2", "#1", "S3"]);
		});

		it("gives a steered thread what entered the log meanwhile with its next question, not with the steer", async () => {
			const firstReply = gate();
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write the report.", "write the report")),
					fauxAssistantMessage("[answer] Sent."),
					toolUse(
						fauxText("[intent] Pass the user's change on to A."),
						sendTo("A", "Write it in French.", "in French"),
					),
					() => {
						firstReply.open();
						return fauxAssistantMessage("[answer] Steered A.");
					},
					toolUse(fauxText("[intent] A knows the report."), sendTo("A", "Add a summary.", "add a summary")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] The report is written, with a summary."),
				],
				A: [
					async () => {
						process.submit("In French, please");
						await firstReply.opened;
						return fauxAssistantMessage("Report written in English.");
					},
					fauxAssistantMessage("Report rewritten in French."),
					fauxAssistantMessage("Summary added."),
				],
			});
			process.submit("Write the report");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			const items = fx.threadItems("A");
			const firstEnd = items.findIndex((item) => item.type === "end");
			const logs = items.flatMap((item, index) => (item.type === "delivered" && item.kind === "log" ? [index] : []));
			// One segment ahead of each question, none inside the first node, where the steer arrived.
			expect(logs).toEqual([1, firstEnd + 1]);
			const later = items[firstEnd + 1];
			if (later.type !== "delivered") throw new Error("The thread must get a second log segment");
			// The wake that steered it and the wake that judged its answer: everything logged since its first question.
			expect(later.logUpTo).toBe(4);
			expect(later.text.startsWith("[S2 · scheduler]")).toBe(true);
			expect(later.text).toContain("[S3 · scheduler]");
		});

		it("takes what the user says to the thread as a steer, without waking the scheduler", async () => {
			let taken: boolean | undefined;
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write the report.", "write the report")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] The report is written."),
				],
				A: [
					() => {
						taken = process
							.threads()
							.find((thread) => thread.id === "A")
							?.steer("Keep it to one page.");
						return fauxAssistantMessage("Report written, three pages.");
					},
					(context) => {
						expect(userTexts(context).at(-1)).toBe("[steer from the user]\nKeep it to one page.");
						return fauxAssistantMessage("Report cut to one page.");
					},
				],
			});
			process.submit("Write the report");
			await process.runUntilIdle();

			expect(taken).toBe(true);
			// Two wakes only: the user's first message, and the answer. The steer woke nobody.
			expect(fx.view().log).toEqual(["S1", "#1", "S2"]);
			expect(renderLogSegment(fx.view())).toContain("Steer from the user: Keep it to one page.");
			const [thread] = process.threads();
			expect(thread.activity()).toEqual({ state: "idle" });
			// No node is in progress, so there is nothing the message could join: it is not taken.
			expect(thread.steer("One more thing")).toBe(false);
			expect(fx.threadItems("A").filter((item) => item.type === "steer")).toHaveLength(1);
		});

		it("refuses a send to a thread that finished after the wake started", async () => {
			const firstReply = gate();
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write the report.", "write the report")),
					fauxAssistantMessage("[answer] Sent."),
					async () => {
						// The thread ends while this wake is thinking about what to send it.
						firstReply.open();
						await pause(50);
						return toolUse(
							fauxText("[intent] Pass the change on to A."),
							sendTo("A", "Write it in French.", "in French"),
						);
					},
					fauxAssistantMessage("[answer] A had finished; waiting for its answer."),
					toolUse(fauxText("[intent] Now A is idle."), sendTo("A", "Translate it to French.", "translate")),
					fauxAssistantMessage("[answer] Sent #2."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [
					async () => {
						process.submit("In French, please");
						await firstReply.opened;
						return fauxAssistantMessage("Report written in English.");
					},
					fauxAssistantMessage("Translated."),
				],
			});
			process.submit("Write the report");
			await process.runUntilIdle();

			expect(toolResults(fx.schedulerItems("S2"))).toEqual([
				"Thread A finished #1 after you woke up; its answer arrives with the next events. Nothing was sent.",
			]);
			expect(fx.view().log).toEqual(["S1", "S2", "#1", "S3", "#2", "S4"]);
			expect(fx.view().nodes.get("S2")).toMatchObject({
				parts: [
					{ kind: "reply", mark: "intent" },
					{ kind: "reply", mark: "answer" },
				],
			});
		});

		it("refuses a second question for the same thread in one wake, and an unknown thread", async () => {
			fx.script({
				scheduler: [
					toolUse(
						fauxText("[intent] Two questions."),
						sendNew("Part one.", "part one"),
						sendTo("A", "Part two.", "part two"),
						sendTo("Z", "Part three.", "part three"),
					),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("One done.")],
			});
			const process = fx.open();
			process.submit("Three parts");
			await process.runUntilIdle();

			const results = toolResults(fx.schedulerItems("S1"));
			expect(results[1]).toContain("Thread A already gets question #1 from this wake");
			expect(results[2]).toBe('There is no thread "Z". Threads: none yet. Use "new" to open one. Nothing was sent.');
		});

		it("sends every entry of one call that can be sent, and says which could not", async () => {
			fx.script({
				scheduler: [
					toolUse(
						fauxText("[intent] Two independent parts."),
						fauxToolCall("send", {
							questions: [
								{ to: "new", text: "Part one.", title: "part one" },
								{ to: "Z", text: "Part two.", title: "part two" },
								{ to: "new", text: "Part three.", title: "part three" },
							],
						}),
					),
					fauxAssistantMessage("[answer] Sent two parts."),
					fauxAssistantMessage("[answer] One is back."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [fauxAssistantMessage("One done.")],
				B: [fauxAssistantMessage("Three done.")],
			});
			const process = fx.open();
			process.submit("Three parts");
			await process.runUntilIdle();

			expect(toolResults(fx.schedulerItems("S1"))).toEqual([
				[
					"1. Question #1 goes to the new thread A when this wake ends.",
					'2. Not sent: There is no thread "Z". Threads: none yet. Use "new" to open one.',
					"3. Question #2 goes to the new thread B when this wake ends.",
				].join("\n"),
			]);
			expect(fx.view().nodes.get("S1")).toMatchObject({
				parts: [
					{ kind: "reply", mark: "intent" },
					{ kind: "action", text: "sent #1 to the new thread A: part one" },
					{ kind: "action", text: "sent #2 to the new thread B: part three" },
					{ kind: "reply", mark: "answer" },
				],
			});
			expect(fx.view().nodes.get("#1")).toMatchObject({ thread: "A", status: "merged" });
			expect(fx.view().nodes.get("#2")).toMatchObject({ thread: "B", status: "merged" });
		});
	});

	describe("several threads", () => {
		const twoParts = [
			toolUse(
				fauxText("[intent] Two independent parts."),
				sendNew("Part one.", "part one"),
				sendNew("Part two.", "part two"),
			),
			fauxAssistantMessage("[answer] Sent #1 and #2."),
			fauxAssistantMessage("[to user] Both parts are done."),
		];
		const write = (path: string) => fauxToolCall("write", { path, content: "done" });

		it("runs the questions of one wake at the same time", async () => {
			// A answers only when B has been asked: both nodes are going at that moment.
			const secondAtWork = gate();
			const afterAnswers = () =>
				fx.records().filter((record) => record.type === "answer").length === 2
					? fauxAssistantMessage("[to user] Both parts are done.")
					: fauxAssistantMessage("[answer] Waiting for the other part.");
			fx.script({
				// The two answers arrive in one wake or in two.
				scheduler: [...twoParts.slice(0, 2), afterAnswers, afterAnswers],
				A: [
					toolUse(write("one.txt")),
					async () => {
						await secondAtWork.opened;
						return fauxAssistantMessage("One done.");
					},
				],
				B: [
					() => {
						secondAtWork.open();
						return fauxAssistantMessage("Two done.");
					},
				],
			});
			const process = fx.open();
			process.submit("Two parts");
			await process.runUntilIdle();

			expect(fx.view().nodes.get("#1")).toMatchObject({ status: "merged" });
			expect(fx.view().nodes.get("#2")).toMatchObject({ status: "merged" });
			expect(fx.toUser.at(-1)).toBe("Both parts are done.");
		});

		it("sends the first request of the other threads a wake opened once the first thread has its first reply", async () => {
			const order: string[] = [];
			const step =
				(name: string, reply: ReturnType<typeof fauxAssistantMessage>): ScriptStep =>
				async () => {
					order.push(`${name} sent`);
					await pause(20);
					order.push(`${name} replied`);
					return reply;
				};
			fx.script({
				scheduler: [...twoParts],
				A: [step("A1", toolUse(write("one.txt"))), step("A2", fauxAssistantMessage("One done."))],
				B: [step("B1", fauxAssistantMessage("Two done."))],
			});
			const process = fx.open();
			process.submit("Two parts");
			await process.runUntilIdle();

			// B waits for A's first reply and for nothing more: A's node is still going when B asks.
			expect(order.slice(0, 3)).toEqual(["A1 sent", "A1 replied", "B1 sent"]);
			expect(order.indexOf("B1 sent")).toBeLessThan(order.indexOf("A2 replied"));
		});

		it("lets the other threads go when the first one ends without a reply", async () => {
			fx.script({
				// The failure and the answer may wake the scheduler together or one after the other.
				scheduler: [
					...twoParts.slice(0, 2),
					fauxAssistantMessage("[to user] Part one failed."),
					fauxAssistantMessage("[to user] Part two is done."),
				],
				A: [fauxAssistantMessage("", { stopReason: "error", errorMessage: "400 bad request" })],
				B: [fauxAssistantMessage("Two done.")],
			});
			const process = fx.open();
			const started = Date.now();
			process.submit("Two parts");
			await process.runUntilIdle();

			expect(fx.view().nodes.get("#2")).toMatchObject({ status: "merged" });
			expect(Date.now() - started).toBeLessThan(5_000);
		});
	});

	describe("a process that is opened again", () => {
		it("continues its threads where their files end", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Step one.", "step one")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Step one is done."),
				],
				A: [fauxAssistantMessage("One done.")],
			});
			const first = fx.open();
			first.submit("Step one");
			await first.runUntilIdle();

			let secondContext: string[] = [];
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] A knows the code."), sendTo("A", "Step two.", "step two")),
					fauxAssistantMessage("[answer] Sent."),
					fauxAssistantMessage("[to user] Step two is done."),
				],
				A: [
					(context) => {
						secondContext = userTexts(context);
						return fauxAssistantMessage("Two done.");
					},
				],
			});
			const second = fx.open();
			second.submit("Step two");
			expect(await second.runUntilIdle()).toEqual({ status: "idle" });

			expect(fx.view().log).toEqual(["S1", "#1", "S2", "S3", "#2", "S4"]);
			// The thread keeps its first node in full and gets the scheduler nodes it has not seen: S2 and S3.
			expect(secondContext.some((text) => text.endsWith("\n\nStep one."))).toBe(true);
			const laterLog = fx.threadItems("A").filter((item) => item.type === "delivered" && item.kind === "log")[1];
			if (laterLog?.type !== "delivered") throw new Error("The thread must get a second log segment");
			expect(laterLog.logUpTo).toBe(4);
			expect(laterLog.text.startsWith("[S2 · scheduler]")).toBe(true);
			expect(laterLog.text).toContain("[S3 · scheduler]");
		});

		it("ends a node the earlier run was stopped in and tells the scheduler", async () => {
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Long work.", "long work")),
					fauxAssistantMessage("[answer] Sent."),
				],
				A: [
					async () => {
						process.stop("aborted");
						await pause(20);
						return fauxAssistantMessage("Never seen.");
					},
				],
			});
			process.submit("Long work");
			expect(await process.runUntilIdle()).toEqual({ status: "stopped", reason: "aborted" });
			expect(fx.view().nodes.get("#1")).toMatchObject({
				status: "uncommitted",
				answer: { outcome: { status: "stopped" } },
			});

			fx.script({ scheduler: [fauxAssistantMessage("[to user] The work was stopped before it finished.")] });
			expect(await fx.open().runUntilIdle()).toEqual({ status: "idle" });
			const question = fx.schedulerItems("S2").find((item) => item.type === "question");
			expect(question).toMatchObject({
				text: expect.stringContaining("Thread A could not continue #1: stopped (aborted)"),
			});
			expect(fx.view().log).toEqual(["S1", "#1", "S2"]);
		});
	});
});
