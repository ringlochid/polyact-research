import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { fauxAssistantMessage } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { type Lowering, Thread, type ThreadOptions } from "../../src/core/polyact/runtime/thread.ts";
import type { NodeOutcome } from "../../src/core/polyact/store/thread-file.ts";
import { createWorkToolDefinitions } from "../../src/core/polyact/tools/work-tools.ts";
import { createTestProcess, type TestProcess, testSystemMessage, userTexts } from "./helpers.ts";

describe("thread", () => {
	let test: TestProcess;
	let cwd: string;
	let ended: Array<{ node: string; outcome: NodeOutcome }>;

	beforeEach(() => {
		test = createTestProcess();
		cwd = join(test.dir.root, "repo");
		mkdirSync(cwd);
		ended = [];
	});

	afterEach(() => {
		test.cleanup();
	});

	function openThread(overrides: Partial<ThreadOptions> = {}): Thread {
		return new Thread({
			id: "A",
			workspace: "main",
			dir: test.dir,
			definitions: (background) => createWorkToolDefinitions({ kind: "directory", cwd }, background, "off"),
			system: () => testSystemMessage([]),
			modelSetup: test.modelSetup,
			retry: { maxRetries: 0, baseDelayMs: 1, maxAgentDelayMs: 1 },
			limits: { maxTurns: 10, maxDurationMs: 60_000 },
			windowTokens: 100_000,
			endedThinking: "remove",
			background: { foregroundMs: 60_000, totalSeconds: 120 },
			onNodeEnded: (node, outcome) => ended.push({ node, outcome }),
			onIdleCommandEnded: () => {},
			...overrides,
		});
	}

	describe("a node", () => {
		it("is in progress from its start until its end has been reported", async () => {
			let whileReported: string | undefined;
			const thread: Thread = openThread({
				onNodeEnded: () => {
					whileReported = thread.activity.state;
				},
			});
			let whileWorking: string | undefined;
			test.faux.setResponses([
				() => {
					whileWorking = thread.activity.state;
					return fauxAssistantMessage("Done.");
				},
			]);
			expect(thread.activity).toEqual({ state: "idle" });

			thread.start("#1", "Do it", () => {});
			expect(thread.node).toBe("#1");
			await thread.settled();

			expect(whileWorking).toBe("working");
			// The answer is on its way to whoever judges it: a steer could no longer reach the node.
			expect(whileReported).toBe("ending");
			expect(thread.activity).toEqual({ state: "idle" });
			expect(thread.busy).toBe(false);
		});

		it("is given what `ahead` appends before its question", async () => {
			const thread = openThread();
			test.faux.setResponses([
				(context) => {
					expect(userTexts(context)).toEqual(["The log so far.", "Do it"]);
					return fauxAssistantMessage("Done.");
				},
			]);

			thread.start("#1", "Do it", () => {
				thread.give({ type: "delivered", kind: "log", text: "The log so far.", logUpTo: 4 });
			});
			await thread.settled();

			expect(ended).toEqual([{ node: "#1", outcome: { status: "answered", answer: "Done." } }]);
		});

		it("that an earlier run left in the middle ends as aborted", () => {
			const thread = openThread();

			thread.endUnfinished("#1");

			expect(ended).toEqual([{ node: "#1", outcome: { status: "stopped", reason: "aborted" } }]);
			expect(thread.items.at(-1)).toMatchObject({ type: "end", node: "#1" });
		});
	});

	describe("the handle an application gets", () => {
		it("steers the node in progress as the user, and takes nothing when there is none", async () => {
			const thread = openThread();
			const handle = thread.handle();
			let taken: boolean | undefined;
			test.faux.setResponses([
				() => {
					taken = handle.steer("Shorter, please.");
					return fauxAssistantMessage("A long answer.");
				},
				fauxAssistantMessage("A short answer."),
			]);
			expect(handle.steer("Too early.")).toBe(false);

			thread.start("#1", "Write it", () => {});
			await thread.settled();

			expect(taken).toBe(true);
			expect(handle.activity()).toEqual({ state: "idle" });
			expect(thread.items.filter((item) => item.type === "steer")).toEqual([
				{ type: "steer", node: "#1", source: "user", text: "Shorter, please." },
			]);
		});
	});

	describe("what a reopened thread knows from its file", () => {
		it("is how much of the log it has seen and the level of each of its nodes", async () => {
			const first = openThread();
			test.faux.setResponses([fauxAssistantMessage("One."), fauxAssistantMessage("Two.")]);
			first.start("#1", "First", () => first.give({ type: "delivered", kind: "log", text: "Log.", logUpTo: 3 }));
			await first.settled();
			first.start("#2", "Second", () => {});
			await first.settled();
			first.lower(
				{ tier: 1, changes: [{ node: "#1", level: 3, text: "[#1] First -> One." }], table: "The table." },
				500,
			);

			const again = openThread();

			expect(again.logSeen).toBe(3);
			expect(again.held()).toEqual([
				{ node: "#1", level: 3 },
				{ node: "#2", level: 1 },
			]);
			expect(again.items.at(-1)).toEqual({ type: "compaction", tier: 1, table: "The table." });
		});
	});

	describe("a size no provider has counted", () => {
		const lowering: Lowering = {
			tier: 1,
			changes: [{ node: "#1", level: 3, text: "[#1] First -> One." }],
			table: "The table.",
		};

		// A thread with one ended node behind a long log; its question is long too. Reopened with the provider's
		// count of its context at `scale` times what a thread opened without a count estimates.
		async function reopened(scale: number): Promise<Thread> {
			const first = openThread();
			test.faux.setResponses([fauxAssistantMessage("One.")]);
			first.start("#1", "First. ".repeat(4000), () =>
				first.give({ type: "delivered", kind: "log", text: "Log. ".repeat(4000), logUpTo: 3 }),
			);
			await first.settled();
			return openThread({ contextTokens: openThread().contextTokens * scale });
		}

		it("after a lowering is what the lowered context is estimated at, when the provider counts as estimated", async () => {
			const thread = await reopened(1);
			const before = thread.contextTokens;
			const after = thread.sizeAfter(lowering);
			thread.lower(lowering, after);

			expect(openThread().contextTokens).toBe(after);
			expect(after).toBeLessThan(before - 6000);
		});

		it("after a lowering is in the provider's tokens when the provider counts twice the estimate", async () => {
			const once = await reopened(1);
			const twice = openThread({ contextTokens: 2 * once.contextTokens });
			expect(twice.sizeAfter(lowering)).toBe(2 * once.sizeAfter(lowering));
		});

		it("after a new start of the log is in the provider's tokens", async () => {
			const thread = await reopened(2);
			const before = thread.contextTokens;
			thread.give({ type: "log_start", summary: "S2", text: "The log, summarized.", logUpTo: 5 });

			// The long log gave way to its summary.
			expect(thread.contextTokens).toBe(2 * openThread().contextTokens);
			expect(thread.contextTokens).toBeLessThan(before - 2 * 4000);
		});
	});

	describe("the reminder to wrap up", () => {
		it("reaches a node once", async () => {
			const thread = openThread();
			test.faux.setResponses([
				() => {
					thread.tellToWrapUp("Wrap up.");
					thread.tellToWrapUp("Wrap up.");
					return fauxAssistantMessage("Working.");
				},
				fauxAssistantMessage("Wrapped up."),
			]);

			thread.start("#1", "Do it", () => {});
			await thread.settled();

			expect(thread.items.filter((item) => item.type === "steer")).toEqual([
				{ type: "steer", node: "#1", source: "harness", text: "Wrap up." },
			]);
		});
	});
});
