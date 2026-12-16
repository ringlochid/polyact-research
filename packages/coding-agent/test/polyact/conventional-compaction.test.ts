import { join } from "node:path";
import type { AgentMessage } from "@earendil-works/pi-agent-core";
import type { AssistantMessage, ToolResultMessage } from "@earendil-works/pi-ai";
import { fauxAssistantMessage } from "@earendil-works/pi-ai/compat";
import { afterEach, describe, expect, it } from "vitest";
import { estimateTokens } from "../../src/core/compaction/compaction.ts";
import { renderThreadContext } from "../../src/core/polyact/render/thread-context.ts";
import { compactConventionally } from "../../src/core/polyact/runtime/conventional-compaction.ts";
import { ThreadFile } from "../../src/core/polyact/store/thread-file.ts";
import { createTestProcess, echoTool, type TestProcess, testSystemMessage } from "./helpers.ts";

// A single agent's thread: one question, then sixteen calls whose results are 8,000 characters each (pi's estimate:
// 2,000 tokens a result).
function singleAgentThread(test: TestProcess): ThreadFile {
	const thread = new ThreadFile("main", test.dir.thread("main"));
	thread.append({ type: "system", message: testSystemMessage([echoTool]) });
	thread.append({ type: "question", node: "n1", text: "Do the work." });
	for (let call = 1; call <= 16; call += 1) {
		const assistant: AssistantMessage = {
			...fauxAssistantMessage([{ type: "toolCall", id: `call${call}`, name: "echo", arguments: { text: "go" } }], {
				stopReason: "toolUse",
			}),
		};
		const result: ToolResultMessage = {
			role: "toolResult",
			toolCallId: `call${call}`,
			toolName: "echo",
			content: [{ type: "text", text: "r".repeat(8_000) }],
			isError: false,
			timestamp: 0,
		};
		thread.append({ type: "message", node: "n1", message: assistant });
		thread.append({ type: "message", node: "n1", message: result });
	}
	return thread;
}

function estimateOf(messages: AgentMessage[]): number {
	return messages.reduce((sum, message) => sum + estimateTokens(message), 0);
}

describe("conventional compaction (forms S and F)", () => {
	const tests: TestProcess[] = [];
	afterEach(() => {
		for (const test of tests.splice(0)) test.cleanup();
	});

	async function compactAt(scale: number): Promise<{ firstKept: number; kept: number; after: number }> {
		const test = createTestProcess();
		tests.push(test);
		// The summary call; pi may ask for a second one for the first half of a turn the cut falls into.
		test.faux.setResponses([
			fauxAssistantMessage("## Goal\nDo the work."),
			fauxAssistantMessage("## Turn\nWorking."),
		]);
		const thread = singleAgentThread(test);
		const estimated = estimateOf(renderThreadContext(thread.items, "main", "keep", test.dir.outputs));
		const after = await compactConventionally({
			thread,
			outputs: test.dir.outputs,
			contextTokens: Math.round(estimated * scale),
			windowTokens: 40_000,
			modelSetup: test.modelSetup,
			usagePath: test.dir.usage,
			who: "main",
			node: "n1",
		});
		const summary = thread.items.find((item) => item.type === "summary");
		if (summary?.type !== "summary" || after === undefined) throw new Error("No compaction was done");
		const keptMessages = thread.items
			.slice(summary.firstKept)
			.flatMap((item) => (item.type === "message" ? [item.message] : []));
		return { firstKept: summary.firstKept, kept: estimateOf(keptMessages), after };
	}

	it("summarizes the tool outputs that observation masking replaced as their placeholders", async () => {
		const test = createTestProcess();
		tests.push(test);
		let request = "";
		test.faux.setResponses([
			(context) => {
				request = JSON.stringify(context.messages);
				return fauxAssistantMessage("## Turn\nWorking.");
			},
		]);
		const thread = singleAgentThread(test);
		// Call k is at index 2k and its result at 2k + 1: the results of calls 1 to 12 are masked.
		thread.append({ type: "mask", before: 26 });
		const estimated = estimateOf(renderThreadContext(thread.items, "main", "keep", test.dir.outputs));
		// Counted three times the estimate, the four results shown in full are more than the 20,000 tokens kept.
		const after = await compactConventionally({
			thread,
			outputs: test.dir.outputs,
			contextTokens: estimated * 3,
			windowTokens: 40_000,
			modelSetup: test.modelSetup,
			usagePath: test.dir.usage,
			who: "main",
			node: "n1",
		});

		expect(after).toBeDefined();
		expect(thread.items.at(-1)).toMatchObject({ type: "summary", firstKept: 28 });
		// What is summarized is the first half of the turn as the context showed it: twelve placeholders, and the
		// result of call 13 (cut to pi's 2,000 characters a tool result in a summary request).
		// The request is JSON, so the path stands in it as JSON writes it.
		const named = JSON.stringify(`full text in ${join(test.dir.outputs, "main-")}`).slice(1, -1);
		expect(request.split(named).length - 1).toBe(12);
		expect(request.split("r".repeat(2_000)).length - 1).toBe(1);
	});

	// pi walks back until 20,000 tokens are reached, then moves the cut forward to the next assistant message, so
	// what is kept is 20,000 less at most one tool result (2,000 here).
	it("keeps about 20,000 tokens by pi's estimate when the API counts the context as estimated", async () => {
		const { kept, after } = await compactAt(1);
		expect(kept).toBeGreaterThan(18_000);
		expect(kept).toBeLessThanOrEqual(20_000);
		expect(after).toBeGreaterThanOrEqual(kept);
	});

	it("keeps about 20,000 tokens as the API counts them when the API counts twice pi's estimate", async () => {
		const asEstimated = await compactAt(1);
		const counted = await compactAt(2);
		// The cut moves towards the newest messages: half as much is kept by pi's estimate.
		expect(counted.firstKept).toBeGreaterThan(asEstimated.firstKept);
		expect(counted.kept).toBeGreaterThan(8_000);
		expect(counted.kept).toBeLessThanOrEqual(10_000);
		// What the context holds afterwards is reported as the API would count it: under pi's line at the window.
		expect(counted.after).toBeGreaterThanOrEqual(2 * counted.kept);
		expect(counted.after).toBeLessThan(40_000 - 16_384);
	});
});
