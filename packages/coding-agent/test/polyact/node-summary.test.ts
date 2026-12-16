import { fauxAssistantMessage, fauxText, fauxThinking, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { describe, expect, it } from "vitest";
import { summarizeNode } from "../../src/core/polyact/render/node-summary.ts";
import { threadNodeText } from "../../src/core/polyact/render/node-text.ts";
import type { NodeOutcome, ThreadItem } from "../../src/core/polyact/store/thread-file.ts";

const call = fauxToolCall("echo", { text: "hi" }, { id: "call-1" });
const outcome: NodeOutcome = { status: "answered", answer: "All done." };
const items: ThreadItem[] = [
	{ type: "question", node: "#1", text: "Earlier question" },
	{ type: "end", node: "#1", outcome: { status: "answered", answer: "" } },
	{ type: "question", node: "#2", text: "Migrate jobs/" },
	{
		type: "message",
		node: "#2",
		message: fauxAssistantMessage([fauxThinking("hm"), fauxText("Reading the code."), call]),
	},
	{
		type: "message",
		node: "#2",
		message: {
			role: "toolResult",
			toolCallId: "call-1",
			toolName: "echo",
			content: [{ type: "text", text: "x".repeat(4000) }],
			isError: false,
			timestamp: 1,
		},
	},
	{ type: "message", node: "#2", message: fauxAssistantMessage("Half of it is migrated.") },
	{ type: "steer", node: "#2", source: "user", text: "Use 30 seconds for every timeout." },
	{ type: "steer", node: "#2", source: "harness", text: "Your last message had no text." },
	{ type: "message", node: "#2", message: fauxAssistantMessage("All done.") },
	{ type: "end", node: "#2", outcome },
];

describe("node summary", () => {
	const summary = summarizeNode(items, { id: "#2", thread: "B" }, outcome, 5000);

	it("collects the replies and steers of the node, without the answer and the harness's reminders", () => {
		expect(summary.question).toBe("Migrate jobs/");
		expect(summary.parts).toEqual([
			{ kind: "reply", text: "Reading the code." },
			{ kind: "reply", text: "Half of it is migrated." },
			{ kind: "steer", source: "user", text: "Use 30 seconds for every timeout." },
		]);
		expect(summary).toMatchObject({ replies: 3, calls: 1, userSteered: true, items: [2, 9] });
	});

	it("takes level 1 from the provider's count and estimates levels 2 and 3 from their text", () => {
		expect(summary.sizes.level1).toBe(5000);
		expect(summary.sizes.level2).toBeLessThan(200);
		expect(summary.sizes.level3).toBeLessThan(summary.sizes.level2 + 60);
		expect(summarizeNode(items, { id: "#2", thread: "B" }, outcome).sizes.level1).toBeGreaterThan(1000);
	});
});

describe("level 3 of a thread's node", () => {
	const summary = summarizeNode(items, { id: "#2", thread: "B" }, outcome);
	const node = { id: "#2", thread: "B", question: summary.question, parts: summary.parts, outcome };

	it("keeps every reply and each steer in the order they came", () => {
		expect(threadNodeText(node)).toBe(
			[
				"[#2 · thread B]",
				"Question #2: Migrate jobs/",
				"Reply: Reading the code.",
				"Reply: Half of it is migrated.",
				"Steer from the user: Use 30 seconds for every timeout.",
				"Answer #2: All done.",
			].join("\n"),
		);
	});

	it("puts a placeholder where a steer came before any reply", () => {
		const text = threadNodeText({
			...node,
			parts: [{ kind: "steer", source: "scheduler", text: "Stop and report." }],
		});
		expect(text).toContain("(no reply before this steer)\nSteer from the scheduler: Stop and report.");
	});

	it("shows a running node with its replies so far", () => {
		const text = threadNodeText({
			id: "#2",
			thread: "B",
			question: "Migrate jobs/",
			parts: summary.parts.slice(0, 2),
			note: { state: "running" },
		});
		expect(text).toBe(
			"[#2 · thread B · running]\nQuestion #2: Migrate jobs/\nReply: Reading the code.\nReply: Half of it is migrated.",
		);
	});

	it("shows a running node with the latest call that says what it does", () => {
		const running: ThreadItem[] = [
			{ type: "question", node: "#3", text: "Run the suite" },
			{
				type: "message",
				node: "#3",
				message: fauxAssistantMessage([
					fauxToolCall("bash", { command: "npm test", description: "Run the unit tests" }, { id: "call-2" }),
					fauxToolCall("bash", { command: "ls" }, { id: "call-3" }),
				]),
			},
		];
		const { parts, latestCall } = summarizeNode(running, { id: "#3", thread: "B" });
		expect(latestCall).toBe("bash: Run the unit tests");
		const text = threadNodeText({
			id: "#3",
			thread: "B",
			question: "Run the suite",
			parts,
			latestCall,
			note: { state: "running" },
		});
		expect(text).toBe("[#3 · thread B · running]\nQuestion #3: Run the suite\nLatest call: bash: Run the unit tests");
	});
});
