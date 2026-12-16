import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Context } from "@earendil-works/pi-ai";
import { fauxAssistantMessage, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SingleAgent, type SingleAgentOptions } from "../../src/core/polyact/runtime/single-agent.ts";
import { EventLog } from "../../src/core/polyact/store/event-log.ts";
import { openProcessMeta } from "../../src/core/polyact/store/process-meta.ts";
import { type NodeOutcome, ThreadFile } from "../../src/core/polyact/store/thread-file.ts";
import { readUsage } from "../../src/core/polyact/store/usage-log.ts";
import { createTestProcess, type TestProcess, userTexts } from "./helpers.ts";

describe("single agent (form S)", () => {
	let test: TestProcess;
	let cwd: string;
	/** What was said to the user, and how each node ended, in order. */
	let toUser: string[];
	let outcomes: NodeOutcome[];

	beforeEach(() => {
		test = createTestProcess();
		toUser = [];
		outcomes = [];
		cwd = join(test.dir.root, "repo");
		mkdirSync(cwd);
		writeFileSync(join(cwd, "AGENTS.md"), "Use tabs.", "utf8");
		// Keeps the developer's own global AGENTS.md out of the prompt.
		vi.stubEnv("PI_CODING_AGENT_DIR", join(test.dir.root, "agent"));
	});

	afterEach(() => {
		test.cleanup();
	});

	function createAgent(overrides: Partial<SingleAgentOptions> = {}): SingleAgent {
		return new SingleAgent({
			dir: test.dir,
			target: { kind: "directory", cwd },
			modelSetup: test.modelSetup,
			retry: { maxRetries: 0, baseDelayMs: 1, maxAgentDelayMs: 1 },
			limits: { maxTurns: 10, maxDurationMs: 60_000 },
			windowTokens: 100_000,
			context: "compact",
			endedThinking: "remove",
			background: { foregroundMs: 60_000, totalSeconds: 120 },
			todo: "off",
			intermediateReplies: "off",
			subagent: "off",
			taskProgramUsage: "",
			onToUser: (text) => toUser.push(text),
			onNodeEnded: (_thread, _node, outcome) => outcomes.push(outcome),
			...overrides,
		});
	}

	it("has the todo checklist only when the process asks for it", () => {
		createAgent({ todo: "on" });
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		expect(first.message.toolsAdded?.map((tool) => tool.name).at(-1)).toBe("todo");
	});

	it("is not asked for intermediate replies unless the process asks for them", () => {
		createAgent();
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		expect(first.message.sections?.intermediate_replies).toBeUndefined();
	});

	it("is asked for intermediate replies in a section of its own when the process asks for them", () => {
		createAgent({ intermediateReplies: "on" });
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		expect(first.message.sections?.intermediate_replies).toContain(
			"write a short line of ordinary text now and then",
		);
		// The section is the agent's own: its message still names the directory it works in.
		expect(first.message.sections?.cwd).toBeDefined();
	});

	it("is told nothing of the task's programs unless the process was given what they printed", () => {
		createAgent();
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		expect(first.message.sections?.task_programs).toBeUndefined();
	});

	it("is told what the task's programs printed about themselves, in a section of its own", () => {
		const usage = "The task provides programs of its own.\n\n$ timer --help\ntimer remaining   seconds left";
		createAgent({ taskProgramUsage: usage });
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		// The tag and the words are those the scheduler and the threads of the other forms are given (process.test.ts).
		expect(first.message.sections?.task_programs).toBe(`<task_programs>\n${usage}\n</task_programs>`);
		// The agent has no tool for them: it runs them with bash.
		expect(first.message.toolsAdded?.map((tool) => tool.name)).not.toContain("task_program");
	});

	async function ask(agent: SingleAgent, question: string): Promise<void> {
		agent.submit(question);
		expect(await agent.runUntilIdle()).toEqual({ status: "idle" });
	}

	function threadItems() {
		return new ThreadFile("main", test.dir.thread("main")).items;
	}

	it("starts the thread with pi's prompt, the project instructions, the coding tools and background", () => {
		createAgent();
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		expect(first.message.toolsAdded?.map((tool) => tool.name)).toEqual([
			"read",
			"bash",
			"edit",
			"write",
			"background",
		]);
		expect(Object.keys(first.message.sections ?? {})).toEqual([
			"preamble",
			"tools",
			"rules",
			"project_context",
			"cwd",
		]);
		expect(first.message.sections?.project_context).toContain("Use tabs.");
	});

	it("runs the real tools in the working directory", async () => {
		test.faux.setResponses([
			fauxAssistantMessage([fauxToolCall("write", { path: "hello.txt", content: "hi" })], { stopReason: "toolUse" }),
			fauxAssistantMessage("Wrote hello.txt."),
		]);

		await ask(createAgent(), "Create hello.txt");

		expect(outcomes).toEqual([{ status: "answered", answer: "Wrote hello.txt." }]);
		expect(toUser).toEqual(["Wrote hello.txt."]);
		expect(readFileSync(join(cwd, "hello.txt"), "utf8")).toBe("hi");
	});

	it("compacts the conventional way at the window's limit: a summary, then the latest part as it was", async () => {
		const big = "x".repeat(60_000);
		let lastContext: string[] = [];
		test.faux.setResponses([
			fauxAssistantMessage([fauxToolCall("write", { path: "one.txt", content: big })], { stopReason: "toolUse" }),
			fauxAssistantMessage([fauxToolCall("write", { path: "two.txt", content: big })], { stopReason: "toolUse" }),
			// The summary call: the cut falls inside the only turn, so pi asks for a summary of the turn's first half.
			fauxAssistantMessage("## Original Request\nWrite two big files."),
			(context) => {
				lastContext = context.messages.map((message) => JSON.stringify(message.content));
				return fauxAssistantMessage("Both written.");
			},
		]);

		// The line is the window less pi's reserve of 16,384: the two files (15,000 tokens each) cross it, one
		// does not. A cut needs 20,000 tokens to keep, and what is kept has to fit the window.
		await ask(createAgent({ windowTokens: 40_000 }), "Write two big files");

		expect(outcomes).toEqual([{ status: "answered", answer: "Both written." }]);
		const summary = threadItems().find((item) => item.type === "summary");
		expect(summary).toMatchObject({ firstKept: 2 });
		expect(summary).not.toHaveProperty("masking");
		expect(lastContext[1]).toContain("Write two big files.");
		expect(lastContext[1]).toContain("Turn Context (split turn)");
		expect(lastContext.some((text) => text.includes('Write two big files"'))).toBe(false);
		expect(lastContext.filter((text) => text.includes('"name":"write"'))).toHaveLength(2);
		expect(readUsage(test.dir.usage).map((row) => row.summary ?? false)).toEqual([false, false, true, false]);
	});

	it("compacts in front of the assistant message whose tool results alone exceed what is kept", async () => {
		// Two files of 45,000 characters: read in one message, their results are more than the 20,000 tokens a
		// cut keeps, and no user or assistant message stands behind them.
		const line = `${"y".repeat(49)}\n`;
		writeFileSync(join(cwd, "a.txt"), line.repeat(900), "utf8");
		writeFileSync(join(cwd, "b.txt"), line.repeat(900), "utf8");
		let lastContext: string[] = [];
		test.faux.setResponses([
			fauxAssistantMessage([fauxToolCall("write", { path: "one.txt", content: "x".repeat(60_000) })], {
				stopReason: "toolUse",
			}),
			fauxAssistantMessage([fauxToolCall("read", { path: "a.txt" }), fauxToolCall("read", { path: "b.txt" })], {
				stopReason: "toolUse",
			}),
			fauxAssistantMessage("## Original Request\nWrite one file, read two."),
			(context) => {
				lastContext = context.messages.map((message) => JSON.stringify(message.content));
				return fauxAssistantMessage("Done.");
			},
		]);

		// The line is 50,000 less 16,384: the written file (15,000 tokens) stays under it, the two results on top
		// (22,500 tokens) cross it.
		await ask(createAgent({ windowTokens: 50_000 }), "Write one file, read two");

		expect(outcomes).toEqual([{ status: "answered", answer: "Done." }]);
		const items = threadItems();
		const reads = items.findIndex(
			(item) =>
				item.type === "message" &&
				item.message.role === "assistant" &&
				JSON.stringify(item.message.content).includes('"name":"read"'),
		);
		expect(items.find((item) => item.type === "summary")).toMatchObject({ firstKept: reads });
		expect(lastContext.filter((text) => text.includes("yyyyyyyyyy"))).toHaveLength(2);
		expect(lastContext.some((text) => text.includes('"name":"write"'))).toBe(false);
		expect(readUsage(test.dir.usage).map((row) => row.summary ?? false)).toEqual([false, false, true, false]);
	});

	describe("with observation masking", () => {
		const read = (path: string) => fauxAssistantMessage([fauxToolCall("read", { path })], { stopReason: "toolUse" });
		const lines = (letter: string) => `${letter.repeat(49)}\n`.repeat(900);
		let lastContext: string[];

		beforeEach(() => {
			// 45,000 characters each: 11,250 tokens a read.
			for (const name of ["a", "b"]) writeFileSync(join(cwd, `${name}.txt`), lines(name), "utf8");
			writeFileSync(join(cwd, "small.txt"), "small", "utf8");
			lastContext = [];
		});

		const answer = (context: Context) => {
			lastContext = context.messages.map((message) => JSON.stringify(message.content));
			return fauxAssistantMessage("Read them.");
		};

		function maskingAgent(): SingleAgent {
			return createAgent({ windowTokens: 36_000, context: "mask", limits: { maxTurns: 20, maxDurationMs: 60_000 } });
		}

		function assistantIndexes(): number[] {
			return threadItems().flatMap((item, index) =>
				item.type === "message" && item.message.role === "assistant" ? [index] : [],
			);
		}

		it("shows the tool outputs older than the last ten model calls as placeholders and does not compact", async () => {
			test.faux.setResponses([
				read("a.txt"),
				...Array.from({ length: 10 }, () => read("small.txt")),
				read("b.txt"),
				answer,
			]);

			// The line is 36,000 less 16,384: one large read stays under it, the second crosses it. With the first
			// one masked the context is under the line again.
			await ask(maskingAgent(), "Read a.txt, small.txt ten times, then b.txt");

			expect(outcomes).toEqual([{ status: "answered", answer: "Read them." }]);
			const items = threadItems();
			const calls = assistantIndexes();
			// Twelve calls: the outputs of the first two are older than the last ten.
			expect(items.filter((item) => item.type === "mask")).toEqual([{ type: "mask", before: calls[2] }]);
			expect(items.some((item) => item.type === "summary")).toBe(false);
			expect(lastContext.filter((text) => text.includes("aaaaaaaaaa"))).toHaveLength(0);
			expect(lastContext.filter((text) => text.includes("bbbbbbbbbb"))).toHaveLength(1);
			// The placeholder names the output's file by its whole path (as JSON writes it here), and the file has it.
			const file = join(test.dir.outputs, `main-${calls[0] + 1}.txt`);
			const named = JSON.stringify(`full text in ${file}]`).slice(1, -1);
			expect(lastContext.some((text) => text.includes(named))).toBe(true);
			// The agent is told, after the last output and before the request.
			expect(lastContext.at(-1)).toContain("older than your last 10 model calls are one-line placeholders now");
			expect(readFileSync(file, "utf8")).toContain("aaaaaaaaaa");
			expect(readUsage(test.dir.usage).some((row) => row.summary)).toBe(false);
		});

		it("compacts the conventional way when masking does not bring the context under the line", async () => {
			test.faux.setResponses([
				read("small.txt"),
				read("a.txt"),
				...Array.from({ length: 8 }, () => read("small.txt")),
				read("b.txt"),
				// The summary of the first half of the only turn.
				fauxAssistantMessage("## Original Request\nRead the files."),
				answer,
			]);

			// Eleven calls: masking would replace only the first output, which is short; both large reads are among
			// the last ten.
			await ask(maskingAgent(), "Read small.txt, a.txt, small.txt eight times, then b.txt");

			expect(outcomes).toEqual([{ status: "answered", answer: "Read them." }]);
			const items = threadItems();
			expect(items.some((item) => item.type === "mask")).toBe(false);
			// Recorded as masking that was not enough: counted apart from a compaction with nothing to mask.
			expect(items.filter((item) => item.type === "summary")).toEqual([
				expect.objectContaining({ type: "summary", masking: "not_enough" }),
			]);
			expect(readUsage(test.dir.usage).filter((row) => row.summary)).toHaveLength(1);
		});

		it("compacts the conventional way when there is nothing new to mask, and says so", async () => {
			test.faux.setResponses([
				read("a.txt"),
				read("b.txt"),
				fauxAssistantMessage("## Original Request\nRead the files."),
				answer,
			]);

			// Two calls: both large reads are among the last ten, so there is no output to mask.
			await ask(maskingAgent(), "Read a.txt and b.txt");

			expect(outcomes).toEqual([{ status: "answered", answer: "Read them." }]);
			const items = threadItems();
			expect(items.some((item) => item.type === "mask")).toBe(false);
			expect(items.filter((item) => item.type === "summary")).toEqual([
				expect.objectContaining({ type: "summary", masking: "nothing_new" }),
			]);
		});
	});

	it("continues the same thread when the process is opened again", async () => {
		test.faux.setResponses([fauxAssistantMessage("One."), fauxAssistantMessage("Two.")]);

		await ask(createAgent(), "first");
		await ask(createAgent(), "second");

		const items = threadItems();
		expect(items.filter((item) => item.type === "system")).toHaveLength(1);
		expect(items.flatMap((item) => (item.type === "question" ? [item.node] : []))).toEqual(["n1", "n2"]);
	});

	it("answers the waiting messages one after another, a failed one not holding back the next", async () => {
		test.faux.setResponses([
			fauxAssistantMessage("", { stopReason: "error", errorMessage: "bad request" }),
			fauxAssistantMessage("Two."),
		]);
		const agent = createAgent();
		agent.submit("first");
		agent.submit("second");

		expect(await agent.runUntilIdle()).toEqual({ status: "idle" });

		expect(outcomes.map((outcome) => outcome.status)).toEqual(["failed", "answered"]);
		expect(toUser).toEqual(["Two."]);
		expect(new EventLog(test.dir.events).pending()).toEqual([]);
	});

	it("writes a message down when it is handed in, so that a later run of the process answers it", async () => {
		test.faux.setResponses([fauxAssistantMessage("One.")]);
		createAgent().submit("first");

		expect(new EventLog(test.dir.events).pending()).toHaveLength(1);
		expect(await createAgent().runUntilIdle()).toEqual({ status: "idle" });

		expect(toUser).toEqual(["One."]);
	});

	it("takes what the user says to the thread as a steer into the node in progress", async () => {
		const agent = createAgent();
		let taken: boolean | undefined;
		test.faux.setResponses([
			() => {
				taken = agent.threads()[0].steer("In French, please.");
				return fauxAssistantMessage("Written in English.");
			},
			(context) => {
				expect(userTexts(context).at(-1)).toBe("[steer from the user]\nIn French, please.");
				return fauxAssistantMessage("Rewritten in French.");
			},
		]);

		await ask(agent, "Write the note");

		expect(taken).toBe(true);
		expect(toUser).toEqual(["Rewritten in French."]);
		// Without a node in progress there is nothing the message could join.
		expect(agent.threads()[0].steer("And shorter.")).toBe(false);
	});

	it("ends a node an earlier run left in the middle as aborted, and goes on with the next message", async () => {
		createAgent();
		new ThreadFile("main", test.dir.thread("main")).append({ type: "question", node: "n1", text: "first" });
		test.faux.setResponses([fauxAssistantMessage("Two.")]);

		await ask(createAgent(), "second");

		expect(outcomes).toEqual([
			{ status: "stopped", reason: "aborted" },
			{ status: "answered", answer: "Two." },
		]);
		expect(threadItems().flatMap((item) => (item.type === "end" ? [item.node] : []))).toEqual(["n1", "n2"]);
	});

	it("stops the node in progress and leaves the later messages waiting", async () => {
		const agent = createAgent();
		test.faux.setResponses([
			() => {
				agent.stop("time_limit");
				return fauxAssistantMessage("Never seen.");
			},
		]);
		agent.submit("first");
		agent.submit("second");

		expect(await agent.runUntilIdle()).toEqual({ status: "stopped", reason: "time_limit" });

		expect(outcomes).toEqual([{ status: "stopped", reason: "time_limit" }]);
		expect(new EventLog(test.dir.events).pending()).toHaveLength(1);
	});

	it("has the subagent tool only when the process asks for it", () => {
		createAgent({ subagent: "on" });
		const [first] = threadItems();
		if (first.type !== "system") throw new Error("The first item must be the system message");
		expect(first.message.toolsAdded?.map((tool) => tool.name)).toEqual([
			"read",
			"bash",
			"edit",
			"write",
			"background",
			"subagent",
		]);
	});

	it("has a delegated task done by a thread of its own that starts from the task alone", async () => {
		let subagentGiven: string[] = [];
		test.faux.setResponses([
			fauxAssistantMessage([fauxToolCall("subagent", { agent: "worker", task: "Create hello.txt" })], {
				stopReason: "toolUse",
			}),
			// The subagent's two calls.
			(context) => {
				subagentGiven = userTexts(context);
				return fauxAssistantMessage([fauxToolCall("write", { path: "hello.txt", content: "hi" })], {
					stopReason: "toolUse",
				});
			},
			fauxAssistantMessage("## Completed\nWrote hello.txt."),
			(context) => fauxAssistantMessage(`Delegated. It said: ${userTexts(context).at(-1) ?? ""}`),
		]);

		await ask(createAgent({ subagent: "on" }), "Please create hello.txt, it is a long story");

		expect(readFileSync(join(cwd, "hello.txt"), "utf8")).toBe("hi");
		// The subagent was given the task in the extension's words, and nothing of the conversation.
		expect(subagentGiven).toEqual(["Task: Create hello.txt"]);
		const subagent = new ThreadFile("sub1", test.dir.thread("sub1")).items;
		const [system] = subagent;
		if (system.type !== "system") throw new Error("The first item must be the system message");
		expect(system.message.sections?.addendum).toContain("You are a worker agent with full capabilities.");
		expect(system.message.toolsAdded?.map((tool) => tool.name)).not.toContain("subagent");
		expect(subagent.at(-1)).toEqual({
			type: "end",
			node: "n1",
			outcome: { status: "answered", answer: "## Completed\nWrote hello.txt." },
		});
		// Its last message is the tool's result; only the agent's own answer goes to the user.
		const result = threadItems().find((item) => item.type === "message" && item.message.role === "toolResult");
		expect(JSON.stringify(result)).toContain("## Completed\\nWrote hello.txt.");
		expect(toUser).toHaveLength(1);
		expect(outcomes).toHaveLength(1);
		// Every model call of the process is in its usage log, under the thread that made it.
		expect(readUsage(test.dir.usage).map((row) => row.who)).toEqual(["main", "sub1", "sub1", "main"]);
	});

	it("stops a subagent at work when the process is stopped", async () => {
		const agent = createAgent({ subagent: "on" });
		test.faux.setResponses([
			fauxAssistantMessage([fauxToolCall("subagent", { agent: "worker", task: "Never ends" })], {
				stopReason: "toolUse",
			}),
			() => {
				agent.stop("time_limit");
				return fauxAssistantMessage("Never seen.");
			},
		]);
		agent.submit("first");

		expect(await agent.runUntilIdle()).toEqual({ status: "stopped", reason: "time_limit" });

		expect(outcomes).toEqual([{ status: "stopped", reason: "time_limit" }]);
		expect(new ThreadFile("sub1", test.dir.thread("sub1")).items.at(-1)).toEqual({
			type: "end",
			node: "n1",
			outcome: { status: "stopped", reason: "time_limit" },
		});
	});
});

describe("process.json", () => {
	let test: TestProcess;

	beforeEach(() => {
		test = createTestProcess();
	});

	afterEach(() => {
		test.cleanup();
	});

	const settings = {
		form: "S",
		provider: "faux",
		model: "faux-1",
		reasoning: "medium",
		endedThinking: "remove",
	} as const;

	it("creates the process once and reads it back afterwards", () => {
		const created = openProcessMeta(test.dir.meta, settings);
		expect(existsSync(test.dir.meta)).toBe(true);
		expect(openProcessMeta(test.dir.meta, settings)).toEqual(created);
	});

	it("refuses to continue a process with other settings", () => {
		openProcessMeta(test.dir.meta, settings);
		expect(() => openProcessMeta(test.dir.meta, { ...settings, model: "faux-2" })).toThrow(
			'created with model "faux-1", not "faux-2"',
		);
	});
});
