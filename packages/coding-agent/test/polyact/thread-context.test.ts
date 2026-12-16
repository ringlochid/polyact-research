import { join } from "node:path";
import type { ToolResultMessage } from "@earendil-works/pi-ai";
import { fauxAssistantMessage, fauxText, fauxThinking, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { describe, expect, it } from "vitest";
import { renderThreadContext } from "../../src/core/polyact/render/thread-context.ts";
import type { ThreadItem } from "../../src/core/polyact/store/thread-file.ts";
import { testSystemMessage } from "./helpers.ts";

// The process's directory of full tool outputs: a placeholder names a file in it by its whole path.
const OUTPUTS = join("/process", "outputs");

const call = fauxToolCall("echo", { text: "hi" }, { id: "call-1" });
const working = fauxAssistantMessage([fauxThinking("let me look"), fauxText("Looking."), call], {
	stopReason: "toolUse",
	timestamp: 1,
});
const done = fauxAssistantMessage([fauxThinking("all good"), fauxText("Done.")], { timestamp: 2 });

const inProgress: ThreadItem[] = [
	{ type: "system", message: testSystemMessage([]) },
	{ type: "delivered", kind: "log", text: "log so far" },
	{ type: "question", node: "n1", text: "Fix the bug" },
	{ type: "message", node: "n1", message: working },
	{
		type: "message",
		node: "n1",
		message: {
			role: "toolResult",
			toolCallId: "call-1",
			toolName: "echo",
			content: [{ type: "text", text: "hi" }],
			isError: false,
			timestamp: 1,
		},
	},
	{ type: "steer", node: "n1", source: "scheduler", text: "Also run the tests" },
	{
		type: "failure",
		node: "n1",
		message: fauxAssistantMessage("", { stopReason: "error", errorMessage: "overloaded" }),
	},
	{ type: "message", node: "n1", message: done },
];

describe("thread context rendering", () => {
	it("renders items in order and leaves failures out", () => {
		const messages = renderThreadContext(inProgress, "A", "remove", OUTPUTS);
		expect(messages.map((message) => message.role)).toEqual([
			"system",
			"user",
			"user",
			"assistant",
			"toolResult",
			"user",
			"assistant",
		]);
		expect(messages[1]).toEqual({ role: "user", content: [{ type: "text", text: "log so far" }], timestamp: 0 });
		expect(messages[5]).toEqual({
			role: "user",
			content: [{ type: "text", text: "[steer from the scheduler]\nAlso run the tests" }],
			timestamp: 0,
		});
	});

	it("keeps thinking while the node is in progress", () => {
		const messages = renderThreadContext(inProgress, "A", "remove", OUTPUTS);
		expect(messages[3]).toBe(working);
		expect(messages[6]).toBe(done);
	});

	it("drops thinking once the node has ended", () => {
		const ended: ThreadItem[] = [
			...inProgress,
			{ type: "end", node: "n1", outcome: { status: "answered", answer: "Done." } },
		];
		const messages = renderThreadContext(ended, "A", "remove", OUTPUTS);
		expect(messages[3]).toEqual({ ...working, content: [fauxText("Looking."), call] });
		expect(messages[6]).toEqual({ ...done, content: [fauxText("Done.")] });
	});

	it("keeps an ended node's thinking when the setting says so, but not in what was lowered", () => {
		const ended: ThreadItem[] = [
			...inProgress,
			{ type: "end", node: "n1", outcome: { status: "answered", answer: "Done." } },
		];
		const kept = renderThreadContext(ended, "A", "keep", OUTPUTS);
		expect(kept[3]).toBe(working);
		expect(kept[6]).toBe(done);

		const lowered = renderThreadContext([...ended, { type: "level", node: "n1", level: 2 }], "A", "keep", OUTPUTS);
		expect(JSON.stringify(lowered)).not.toContain('"thinking"');
	});

	it("leaves out an ended node's message that was thinking only", () => {
		const items: ThreadItem[] = [
			{ type: "question", node: "n1", text: "q" },
			{ type: "message", node: "n1", message: fauxAssistantMessage([fauxThinking("hm")]) },
			{ type: "end", node: "n1", outcome: { status: "answered", answer: "" } },
		];
		expect(renderThreadContext(items, "A", "remove", OUTPUTS).map((message) => message.role)).toEqual(["user"]);
	});

	it("gives the same bytes for the same items", () => {
		expect(JSON.stringify(renderThreadContext(inProgress, "A", "remove", OUTPUTS))).toBe(
			JSON.stringify(renderThreadContext(inProgress, "A", "remove", OUTPUTS)),
		);
	});

	it("only appends when items are appended inside a node", () => {
		const before = renderThreadContext(inProgress.slice(0, 5), "A", "remove", OUTPUTS);
		const after = renderThreadContext(inProgress, "A", "remove", OUTPUTS);
		expect(JSON.stringify(after.slice(0, before.length))).toBe(JSON.stringify(before));
	});
});

describe("levels of a thread's own nodes", () => {
	const ended: ThreadItem[] = [
		...inProgress,
		{ type: "end", node: "n1", outcome: { status: "answered", answer: "Done." } },
	];

	it("keeps a short tool output as it is at level 2, with the replies and calls", () => {
		const messages = renderThreadContext([...ended, { type: "level", node: "n1", level: 2 }], "A", "remove", OUTPUTS);
		expect(messages.map((message) => message.role)).toEqual([
			"system",
			"user",
			"user",
			"assistant",
			"toolResult",
			"user",
			"assistant",
		]);
		expect(messages[3]).toEqual({ ...working, content: [fauxText("Looking."), call] });
		// "hi" is shorter than the placeholder that would stand for it, so replacing it would save nothing.
		expect(messages[4]).toMatchObject({
			role: "toolResult",
			toolCallId: "call-1",
			content: [{ type: "text", text: "hi" }],
		});
	});

	it("replaces a long tool output by a placeholder that names what the call said it does", () => {
		const described = fauxToolCall(
			"bash",
			{ command: "npm test", description: "Run the\nunit tests" },
			{ id: "call-2" },
		);
		const items: ThreadItem[] = [
			{ type: "question", node: "n1", text: "Fix the bug" },
			{ type: "message", node: "n1", message: fauxAssistantMessage([described], { stopReason: "toolUse" }) },
			{
				type: "message",
				node: "n1",
				message: {
					role: "toolResult",
					toolCallId: "call-2",
					toolName: "bash",
					content: [{ type: "text", text: "x".repeat(1000) }],
					isError: false,
					timestamp: 1,
				},
			},
			{ type: "message", node: "n1", message: done },
			{ type: "end", node: "n1", outcome: { status: "answered", answer: "Done." } },
			{ type: "level", node: "n1", level: 2 },
		];
		const messages = renderThreadContext(items, "A", "remove", OUTPUTS);
		expect(messages[2]).toMatchObject({
			content: [
				{
					type: "text",
					text: `[output of bash (Run the unit tests) omitted: 1000 characters, succeeded; node n1 of thread A; full text in ${join(OUTPUTS, "A-2.txt")}]`,
				},
			],
		});
	});

	it("shows the tool outputs before a mask as placeholders and everything else as it was", () => {
		const output = (id: string): ToolResultMessage => ({
			role: "toolResult",
			toolCallId: id,
			toolName: "bash",
			content: [{ type: "text", text: "x".repeat(1000) }],
			isError: false,
			timestamp: 1,
		});
		const first = fauxAssistantMessage(
			[
				fauxThinking("first look"),
				fauxToolCall("bash", { command: "ls", description: "List files" }, { id: "call-2" }),
			],
			{ stopReason: "toolUse" },
		);
		const second = fauxAssistantMessage([fauxToolCall("bash", { command: "cat a" }, { id: "call-3" })], {
			stopReason: "toolUse",
		});
		const items: ThreadItem[] = [
			{ type: "question", node: "n1", text: "Look around" },
			{ type: "message", node: "n1", message: first },
			{ type: "message", node: "n1", message: output("call-2") },
			{ type: "message", node: "n1", message: second },
			{ type: "message", node: "n1", message: output("call-3") },
			{ type: "mask", before: 3 },
		];
		const messages = renderThreadContext(items, "main", "remove", OUTPUTS);
		expect(messages).toHaveLength(5);
		// The node is in progress: its replies, calls and thinking stay.
		expect(messages[1]).toEqual(first);
		expect(messages[2]).toMatchObject({
			content: [
				{
					type: "text",
					text: `[output of bash (List files) omitted: 1000 characters, succeeded; node n1 of thread main; full text in ${join(OUTPUTS, "main-2.txt")}]`,
				},
			],
		});
		expect(messages[3]).toEqual(second);
		expect(messages[4]).toEqual(output("call-3"));
	});

	it("shows the node as one text at level 3, where its question was", () => {
		const messages = renderThreadContext(
			[
				...ended,
				{ type: "level", node: "n1", level: 2 },
				{ type: "level", node: "n1", level: 3, text: "[n1] Q and A" },
			],
			"A",
			"remove",
			OUTPUTS,
		);
		expect(messages.map((message) => message.role)).toEqual(["system", "user", "user"]);
		expect(messages[2]).toEqual({ role: "user", content: [{ type: "text", text: "[n1] Q and A" }], timestamp: 0 });
	});

	it("leaves the items before a downgraded node untouched", () => {
		const second: ThreadItem[] = [
			...ended,
			{ type: "question", node: "n2", text: "Next" },
			{ type: "message", node: "n2", message: fauxAssistantMessage("Second.", { timestamp: 3 }) },
			{ type: "end", node: "n2", outcome: { status: "answered", answer: "Second." } },
		];
		const before = renderThreadContext(second, "A", "remove", OUTPUTS);
		const after = renderThreadContext(
			[...second, { type: "level", node: "n2", level: 3, text: "[n2]" }],
			"A",
			"remove",
			OUTPUTS,
		);
		expect(JSON.stringify(after.slice(0, 7))).toBe(JSON.stringify(before.slice(0, 7)));
		expect(after).toHaveLength(8);
	});
});

describe("a log that starts again at a summary", () => {
	const texts = (items: ThreadItem[]): string[] =>
		renderThreadContext(items, "A", "remove", OUTPUTS).flatMap((message) =>
			message.role === "user" && typeof message.content !== "string"
				? message.content.flatMap((block) => (block.type === "text" ? [block.text] : []))
				: [],
		);
	const before: ThreadItem[] = [
		{ type: "system", message: testSystemMessage([]) },
		{ type: "delivered", kind: "log", text: "old log 1", logUpTo: 1 },
		{ type: "delivered", kind: "plan", text: "old plan" },
		{ type: "delivered", kind: "table", text: "old table" },
		{ type: "question", node: "#1", text: "First" },
		{ type: "message", node: "#1", message: fauxAssistantMessage("One.", { timestamp: 1 }) },
		{ type: "end", node: "#1", outcome: { status: "answered", answer: "One." } },
		{ type: "delivered", kind: "log", text: "old log 2", logUpTo: 4 },
		{ type: "delivered", kind: "table_change", text: "old change" },
	];
	const restarted: ThreadItem[] = [
		...before,
		{ type: "log_start", summary: "S4", text: "[S4] summary and what followed", logUpTo: 8 },
		{ type: "delivered", kind: "plan", text: "new plan" },
		{ type: "delivered", kind: "table", text: "new table" },
		{ type: "question", node: "#5", text: "Second" },
	];

	it("puts that log after the system message and drops what was delivered before, keeping the thread's own nodes", () => {
		expect(texts(restarted)).toEqual(["[S4] summary and what followed", "First", "new plan\n\nnew table\n\nSecond"]);
		const messages = renderThreadContext(restarted, "A", "remove", OUTPUTS);
		expect(messages.map((message) => message.role)).toEqual(["system", "user", "user", "assistant", "user"]);
	});

	it("shows a question as one message with the plan and the table delivered ahead of it, and the log as its own", () => {
		expect(texts(before)).toEqual(["old log 1", "old plan\n\nold table\n\nFirst", "old log 2", "old change"]);
		// A table no question follows is still shown.
		expect(texts(before.slice(0, 4))).toEqual(["old log 1", "old plan\n\nold table"]);
	});

	it("goes on appending after it: later log segments and table changes are shown where they arrive", () => {
		const later: ThreadItem[] = [
			...restarted,
			{ type: "delivered", kind: "table_change", text: "new change" },
			{ type: "delivered", kind: "log", text: "new log", logUpTo: 9 },
		];
		expect(texts(later).slice(-3)).toEqual(["new plan\n\nnew table\n\nSecond", "new change", "new log"]);
	});

	it("drops the table a compaction carried when the log starts again after it", () => {
		const compacted: ThreadItem[] = [
			...before,
			{ type: "level", node: "#1", level: 3, text: "[#1] Q and A" },
			{ type: "compaction", tier: 1, table: "table of the compaction" },
			{ type: "log_start", summary: "S4", text: "[S4] summary", logUpTo: 8 },
			{ type: "delivered", kind: "table", text: "new table" },
		];
		expect(texts(compacted)).toEqual(["[S4] summary", "[#1] Q and A", "new table"]);
	});
});
