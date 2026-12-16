import type { AgentTool } from "@earendil-works/pi-agent-core";
import { contentText, type TranscriptContext } from "@earendil-works/pi-ai";
import { fauxAssistantMessage, fauxText, fauxThinking, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
	type ReplyDecision,
	Runner,
	type RunnerLimits,
	type RunnerOptions,
} from "../../src/core/polyact/runtime/runner.ts";
import { ThreadFile } from "../../src/core/polyact/store/thread-file.ts";
import { readUsage } from "../../src/core/polyact/store/usage-log.ts";
import { createTestProcess, echoTool, type TestProcess, testSystemMessage } from "./helpers.ts";

const LIMITS: RunnerLimits = { maxTurns: 20, maxDurationMs: 60_000 };

describe("runner", () => {
	let test: TestProcess;
	let thread: ThreadFile;

	beforeEach(() => {
		test = createTestProcess();
		thread = new ThreadFile("t1", test.dir.thread("t1"));
	});

	afterEach(() => {
		test.cleanup();
	});

	function createRunner(
		tools: AgentTool<any>[] = [echoTool],
		limits: RunnerLimits = LIMITS,
		windowTokens = 100_000,
		extra: Partial<RunnerOptions> = {},
	): Runner {
		thread.append({ type: "system", message: testSystemMessage(tools) });
		return new Runner({
			thread,
			dir: test.dir,
			model: test.modelSetup.model,
			streamFn: test.modelSetup.streamFn,
			tools,
			request: test.modelSetup.request,
			retry: { maxRetries: 2, baseDelayMs: 1, maxAgentDelayMs: 5 },
			limits,
			windowTokens,
			endedThinking: "remove",
			...extra,
		});
	}

	function userTexts(context: TranscriptContext): string[] {
		return context.messages
			.filter((message) => message.role === "user")
			.map((message) => contentText(message.content));
	}

	describe("a node", () => {
		it("records the question, every message and the outcome in the thread file", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				fauxAssistantMessage([fauxText("Calling echo."), fauxToolCall("echo", { text: "hi" })], {
					stopReason: "toolUse",
				}),
				fauxAssistantMessage("The tool said hi."),
			]);

			const outcome = await runner.runNode("n1", "Say hi");

			expect(outcome).toEqual({ status: "answered", answer: "The tool said hi." });
			expect(thread.items.map((item) => item.type)).toEqual([
				"system",
				"question",
				"message",
				"message",
				"message",
				"end",
			]);
			expect(thread.items.at(-1)).toEqual({ type: "end", node: "n1", outcome });
			expect(new ThreadFile("t1", test.dir.thread("t1")).items).toEqual(thread.items);
		});

		it("writes one usage row per model call", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				fauxAssistantMessage([fauxToolCall("echo", { text: "hi" })], { stopReason: "toolUse" }),
				fauxAssistantMessage("Done."),
			]);

			await runner.runNode("n1", "Say hi");

			const rows = readUsage(test.dir.usage);
			expect(rows.map((row) => [row.who, row.node, row.stopReason])).toEqual([
				["t1", "n1", "toolUse"],
				["t1", "n1", "stop"],
			]);
		});

		it("refuses a second node while one is running", async () => {
			const runner = createRunner();
			test.faux.setResponses([fauxAssistantMessage("Done.")]);
			const first = runner.runNode("n1", "one");
			await expect(runner.runNode("n2", "two")).rejects.toThrow("already running node n1");
			await first;
		});
	});

	describe("context", () => {
		it("keeps thinking inside the node and drops it for the next node", async () => {
			const runner = createRunner();
			const thinkingCounts: number[] = [];
			const countThinking = (context: TranscriptContext): void => {
				let count = 0;
				for (const message of context.messages) {
					if (message.role !== "assistant") continue;
					count += message.content.filter((block) => block.type === "thinking").length;
				}
				thinkingCounts.push(count);
			};
			test.faux.setResponses([
				fauxAssistantMessage([fauxThinking("plan"), fauxToolCall("echo", { text: "hi" })], {
					stopReason: "toolUse",
				}),
				(context) => {
					countThinking(context);
					return fauxAssistantMessage([fauxThinking("wrap up"), fauxText("First answer.")]);
				},
				(context) => {
					countThinking(context);
					return fauxAssistantMessage("Second answer.");
				},
			]);

			await runner.runNode("n1", "one");
			await runner.runNode("n2", "two");

			expect(thinkingCounts).toEqual([1, 0]);
		});
	});

	describe("steers", () => {
		it("delivers a queued steer before the next model call and records it", async () => {
			const runner = createRunner();
			let seen: string[] = [];
			test.faux.setResponses([
				(context) => {
					seen = userTexts(context);
					return fauxAssistantMessage("Stopped.");
				},
			]);

			runner.steer("scheduler", "Stop and report");
			await runner.runNode("n1", "Work");

			expect(seen).toEqual(["Work", "[steer from the scheduler]\nStop and report"]);
			expect(thread.items[2]).toEqual({ type: "steer", node: "n1", source: "scheduler", text: "Stop and report" });
		});
	});

	describe("empty answer", () => {
		it("reminds once when the last message has no text", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				fauxAssistantMessage([fauxThinking("done, I think")]),
				fauxAssistantMessage("Here it is."),
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "answered", answer: "Here it is." });
			const steers = thread.items.filter((item) => item.type === "steer");
			expect(steers).toHaveLength(1);
			expect(steers[0]).toMatchObject({ source: "harness" });
		});

		it("lets a second empty answer pass", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				fauxAssistantMessage([fauxThinking("hm")]),
				fauxAssistantMessage([fauxThinking("still nothing")]),
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "answered", answer: "" });
			expect(thread.items.filter((item) => item.type === "steer")).toHaveLength(1);
		});
	});

	describe("a reply without a tool call", () => {
		// The first reply closes nothing, whatever follows is the answer.
		function firstGoesOn(): () => ReplyDecision {
			let asked = 0;
			return () => (asked++ === 0 ? { action: "continue" } : { action: "end" });
		}

		it("is the answer when nobody is asked about it", async () => {
			const runner = createRunner();
			test.faux.setResponses([fauxAssistantMessage("[intent] Look at both halves.")]);

			expect(await runner.runNode("n1", "Work")).toEqual({
				status: "answered",
				answer: "[intent] Look at both halves.",
			});
		});

		it("that closes nothing is followed by one more request with nothing appended", async () => {
			const runner = createRunner(undefined, undefined, undefined, { decideReply: firstGoesOn() });
			let roles: string[] = [];
			let users: string[] = [];
			test.faux.setResponses([
				fauxAssistantMessage("[intent] Look at both halves."),
				(context) => {
					roles = context.messages.map((message) => message.role);
					users = userTexts(context);
					return fauxAssistantMessage("The answer.");
				},
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "answered", answer: "The answer." });
			// The second request ends with the model's own reply: no line of the harness stands between the two.
			expect(roles).toEqual(["system", "user", "assistant"]);
			expect(users).toEqual(["Work"]);
			expect(thread.items.map((item) => item.type)).toEqual(["system", "question", "message", "message", "end"]);
		});

		it("that closes nothing does not end the node for a steer that is queued meanwhile", async () => {
			const runner = createRunner(undefined, undefined, undefined, { decideReply: firstGoesOn() });
			let users: string[] = [];
			test.faux.setResponses([
				() => {
					runner.steer("scheduler", "One more thing");
					return fauxAssistantMessage("[intent] Look at both halves.");
				},
				(context) => {
					users = userTexts(context);
					return fauxAssistantMessage("The answer.");
				},
			]);

			await runner.runNode("n1", "Work");

			expect(users).toEqual(["Work", "[steer from the scheduler]\nOne more thing"]);
		});

		it("is tried again after a failed call that followed a reply that closed nothing", async () => {
			const runner = createRunner(undefined, undefined, undefined, { decideReply: firstGoesOn() });
			test.faux.setResponses([
				fauxAssistantMessage("[intent] Look at both halves."),
				fauxAssistantMessage("", { stopReason: "error", errorMessage: "overloaded" }),
				fauxAssistantMessage("The answer."),
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "answered", answer: "The answer." });
			expect(thread.items.map((item) => item.type)).toEqual([
				"system",
				"question",
				"message",
				"failure",
				"message",
				"end",
			]);
		});

		it("with no text is never asked about: the reminder for an empty answer stays as it is", async () => {
			let asked = 0;
			const runner = createRunner(undefined, undefined, undefined, {
				decideReply: () => {
					asked += 1;
					return { action: "end" };
				},
			});
			test.faux.setResponses([fauxAssistantMessage([fauxThinking("done, I think")]), fauxAssistantMessage("Here.")]);

			expect(await runner.runNode("n1", "Work")).toEqual({ status: "answered", answer: "Here." });
			expect(asked).toBe(1);
		});

		it("is not asked about while the node has a tool call to run", async () => {
			let asked = 0;
			const runner = createRunner(undefined, undefined, undefined, {
				decideReply: () => {
					asked += 1;
					return { action: "end" };
				},
			});
			test.faux.setResponses([
				fauxAssistantMessage([fauxText("[intent] Look at both halves."), fauxToolCall("echo", { text: "hi" })], {
					stopReason: "toolUse",
				}),
				fauxAssistantMessage("The answer."),
			]);

			expect(await runner.runNode("n1", "Work")).toEqual({ status: "answered", answer: "The answer." });
			expect(asked).toBe(1);
		});
	});

	describe("model errors", () => {
		it("retries a transient error and keeps the failed call out of the context", async () => {
			const runner = createRunner();
			let roles: string[] = [];
			test.faux.setResponses([
				fauxAssistantMessage("", { stopReason: "error", errorMessage: "overloaded" }),
				(context) => {
					roles = context.messages.map((message) => message.role);
					return fauxAssistantMessage("Recovered.");
				},
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "answered", answer: "Recovered." });
			expect(roles).toEqual(["system", "user"]);
			expect(thread.items.map((item) => item.type)).toEqual(["system", "question", "failure", "message", "end"]);
			expect(readUsage(test.dir.usage)).toHaveLength(2);
		});

		it("counts errors in a row: a call that succeeds gives the node its whole budget back", async () => {
			const runner = createRunner();
			const overloaded = fauxAssistantMessage("", { stopReason: "error", errorMessage: "overloaded" });
			const echo = fauxAssistantMessage([fauxToolCall("echo", { text: "hi" })], { stopReason: "toolUse" });
			// Four errors against a budget of two, never more than two in a row.
			test.faux.setResponses([overloaded, overloaded, echo, overloaded, overloaded, fauxAssistantMessage("Done.")]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "answered", answer: "Done." });
		});

		it("fails the node when the error is not transient", async () => {
			const runner = createRunner();
			test.faux.setResponses([fauxAssistantMessage("", { stopReason: "error", errorMessage: "invalid request" })]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "failed", cause: "error", error: "invalid request" });
		});

		it("fails the node when retries run out", async () => {
			const runner = createRunner();
			const overloaded = fauxAssistantMessage("", { stopReason: "error", errorMessage: "overloaded" });
			test.faux.setResponses([overloaded, overloaded, overloaded]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "failed", cause: "error", error: "overloaded" });
			expect(test.faux.state.callCount).toBe(3);
		});
	});

	describe("refusals", () => {
		it("fails the node with the cause when the provider reports a refusal as an error, without retrying", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				{
					...fauxAssistantMessage("", { stopReason: "error", errorMessage: "Not something I can help with." }),
					rawStopReason: "refusal",
				},
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({
				status: "failed",
				cause: "refusal",
				error: "The model refused the request: Not something I can help with.",
			});
			expect(test.faux.state.callCount).toBe(1);
		});

		it("fails the node with the cause when the refusal arrives as the reply's text", async () => {
			const runner = createRunner();
			test.faux.setResponses([{ ...fauxAssistantMessage("I can't do that."), rawStopReason: "refusal" }]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({
				status: "failed",
				cause: "refusal",
				error: "The model refused the request: I can't do that.",
			});
		});
	});

	describe("the context's size", () => {
		it("is estimated before the first model call, and includes what others wrote into the thread file", () => {
			const runner = createRunner();
			const atStart = runner.contextTokens;

			thread.append({ type: "delivered", kind: "log", text: "x".repeat(400) });

			expect(atStart).toBeGreaterThan(0);
			expect(runner.contextTokens).toBe(atStart + 100);
		});

		it("is the provider's count after a model call, plus the tool results since", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				fauxAssistantMessage([fauxToolCall("echo", { text: "y".repeat(800) })], { stopReason: "toolUse" }),
				fauxAssistantMessage("Done."),
			]);

			await runner.runNode("n1", "Echo");

			const [, last] = readUsage(test.dir.usage);
			expect(runner.contextTokens).toBe(last.prompt + last.output);
		});
	});

	describe("limits", () => {
		it("fails the node instead of sending a first request that is larger than the window", async () => {
			const runner = createRunner([echoTool], LIMITS, 5);
			test.faux.setResponses([fauxAssistantMessage("Never sent.")]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toMatchObject({
				status: "failed",
				cause: "over_window",
				error: expect.stringMatching(
					/^The context window is not enough: the context holds \d+ tokens and the window is 5 tokens\.$/,
				),
			});
			expect(thread.items.map((item) => item.type)).toEqual(["system", "question", "failure", "end"]);
		});

		it("fails the node when what it added makes the context larger than the window", async () => {
			// The system message and the question fit; the tool's output (1,000 tokens) does not, and nothing
			// makes this context smaller.
			const runner = createRunner([echoTool], LIMITS, 600);
			const big = fauxAssistantMessage([fauxToolCall("echo", { text: "x".repeat(4000) })], {
				stopReason: "toolUse",
			});
			test.faux.setResponses([big, big]);

			const outcome = await runner.runNode("n1", "Loop");

			expect(outcome).toMatchObject({ status: "failed", cause: "over_window" });
			// The second request reaches the provider already aborted, and is recorded as a failed call.
			expect(thread.items.map((item) => item.type)).toEqual([
				"system",
				"question",
				"message",
				"message",
				"failure",
				"end",
			]);
			expect(thread.items.at(-1)).toEqual({ type: "end", node: "n1", outcome });
		});

		it("fails the node with the cause when the provider says the context is too long", async () => {
			const runner = createRunner();
			test.faux.setResponses([
				fauxAssistantMessage("", {
					stopReason: "error",
					errorMessage: "Your input exceeds the context window of this model",
				}),
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({
				status: "failed",
				cause: "over_window",
				error: "The context window is not enough: Your input exceeds the context window of this model",
			});
		});

		it("stops the node at the turn limit", async () => {
			const runner = createRunner([echoTool], { maxTurns: 2, maxDurationMs: 60_000 });
			const callAgain = fauxAssistantMessage([fauxToolCall("echo", { text: "again" })], { stopReason: "toolUse" });
			test.faux.setResponses([callAgain, callAgain, callAgain]);

			const outcome = await runner.runNode("n1", "Loop");

			expect(outcome).toEqual({ status: "stopped", reason: "turn_limit" });
			expect(test.faux.state.callCount).toBe(2);
			expect(thread.items.at(-1)).toEqual({ type: "end", node: "n1", outcome });
		});

		it("stops the node at once when told to, and records the reason given", async () => {
			let runner: Runner | undefined;
			const abortingTool: AgentTool<any> = {
				...echoTool,
				execute: async () => {
					runner?.stop("time_limit");
					return { content: [{ type: "text", text: "aborted" }], details: undefined };
				},
			};
			runner = createRunner([abortingTool]);
			test.faux.setResponses([
				fauxAssistantMessage([fauxToolCall("echo", { text: "x" })], { stopReason: "toolUse" }),
				fauxAssistantMessage("Never sent."),
			]);

			const outcome = await runner.runNode("n1", "Work");

			expect(outcome).toEqual({ status: "stopped", reason: "time_limit" });
		});
	});
});
