import { fauxAssistantMessage, fauxText } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { type OpenProcessOptions, openProcess } from "../../src/core/polyact/application.ts";
import type { ProcessForm } from "../../src/core/polyact/store/process-meta.ts";
import type { NodeOutcome } from "../../src/core/polyact/store/thread-file.ts";
import { createProcessFixture, type ProcessFixture, sendNew, toolUse } from "./process-fixture.ts";

describe("the application's side of a process", () => {
	let fx: ProcessFixture;
	let nodes: Array<{ thread: string; node: string; outcome: NodeOutcome["status"] }>;

	beforeEach(() => {
		fx = createProcessFixture();
		nodes = [];
	});

	afterEach(() => {
		fx.cleanup();
	});

	function options(form: ProcessForm): OpenProcessOptions {
		return {
			form,
			dir: fx.test.dir,
			processId: "test-process",
			files: { kind: "directory", cwd: fx.cwd, workspaceRoot: fx.test.dir.workspaces },
			modelSetup: fx.test.modelSetup,
			schedulerModelSetup: fx.test.modelSetup,
			retry: { maxRetries: 0, baseDelayMs: 1, maxAgentDelayMs: 1 },
			threadLimits: { maxTurns: 20, maxDurationMs: 60_000 },
			schedulerLimits: { maxTurns: 20, maxDurationMs: 60_000 },
			endedThinking: "remove",
			todo: "off",
			intermediateReplies: "off",
			tableChanges: "abandoned",
			taskPrograms: [],
			taskProgramUsage: "",
			singleContext: "compact",
			subagent: "off",
			windowTokens: 100_000,
			background: { foregroundMs: 60_000, totalSeconds: 120 },
			onToUser: (text) => fx.toUser.push(text),
			onNodeEnded: (thread, node, outcome) => nodes.push({ thread, node, outcome: outcome.status }),
		};
	}

	it("is the same for a process with a scheduler and for a single agent", async () => {
		fx.script({
			scheduler: [
				toolUse(fauxText("[intent] One thread."), sendNew("Say hello.", "say hello")),
				fauxAssistantMessage("[answer] Sent."),
				fauxAssistantMessage("[to user] Hello was said, see #1."),
			],
			A: [fauxAssistantMessage("Hello.")],
		});
		const withScheduler = openProcess(options("P"));
		withScheduler.submit("Say hello");
		expect(await withScheduler.runUntilIdle()).toEqual({ status: "idle" });
		withScheduler.close();

		expect(withScheduler.threads().map((thread) => thread.id)).toEqual(["A"]);
		expect(fx.toUser).toEqual(["Hello was said, see #1.\n\n#1:\nHello."]);
		expect(nodes).toEqual([{ thread: "A", node: "#1", outcome: "answered" }]);
	});

	it("gives a single agent's answer to the user as it is", async () => {
		fx.test.faux.setResponses([fauxAssistantMessage("Hello.")]);
		const single = openProcess(options("S"));
		single.submit("Say hello");
		expect(await single.runUntilIdle()).toEqual({ status: "idle" });
		single.close();

		expect(single.threads().map((thread) => thread.id)).toEqual(["main"]);
		expect(fx.toUser).toEqual(["Hello."]);
		expect(nodes).toEqual([{ thread: "main", node: "n1", outcome: "answered" }]);
	});
});
