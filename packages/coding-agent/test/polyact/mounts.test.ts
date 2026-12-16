import { fauxAssistantMessage, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Mounts } from "../../src/core/polyact/scheduler/mounts.ts";
import { DataFile } from "../../src/core/polyact/store/data-file.ts";
import type { ThreadItem } from "../../src/core/polyact/store/thread-file.ts";
import { createTestProcess, type TestProcess } from "./helpers.ts";

describe("what one mount may return", () => {
	let test: TestProcess;

	beforeEach(() => {
		test = createTestProcess();
	});

	afterEach(() => {
		test.cleanup();
	});

	// Thread A is at work on #1 and has read 4,000 characters so far.
	const items: ThreadItem[] = [
		{ type: "question", node: "#1", text: "Read it." },
		{
			type: "message",
			node: "#1",
			message: fauxAssistantMessage([fauxToolCall("read", { path: "big.txt" }, { id: "call-1" })], {
				stopReason: "toolUse",
			}),
		},
		{
			type: "message",
			node: "#1",
			message: {
				role: "toolResult",
				toolCallId: "call-1",
				toolName: "read",
				content: [{ type: "text", text: "y".repeat(4000) }],
				isError: false,
				timestamp: 1,
			},
		},
	];

	function mounts(windowTokens: number): Mounts {
		const data = new DataFile(test.dir.nodes);
		data.append({
			type: "send",
			batch: "b1",
			node: "#1",
			thread: "A",
			delivery: "question",
			text: "Read it.",
			title: "read it",
			opens: { workspace: "main" },
		});
		data.append({
			type: "scheduler_node",
			batch: "b1",
			node: "S1",
			events: [{ type: "user", id: "u1", text: "Read it" }],
			parts: [],
			sizes: { level1: 0, level2: 0, level3: 0 },
		});
		data.append({ type: "commit", batch: "b1" });
		return new Mounts({ data, dir: test.dir, windowTokens, threadItems: () => items });
	}

	it("is everything asked for while the reader's context has room for it", () => {
		const text = mounts(100_000).read("B", { nodes: ["#1"], level: 1 }, 50_000);
		expect(text.startsWith("[#1 · thread A · level 1]\nQuestion #1: Read it.")).toBe(true);
		expect(text).toContain("y".repeat(4000));
		expect(text).not.toContain("[cut here");
	});

	it("is cut to the room the reader's context still has, and says so", () => {
		const text = mounts(100_000).read("B", { nodes: ["#1"], level: 1 }, 100);
		const [kept, note] = text.split("\n[cut here: ");
		expect(kept).toHaveLength(400);
		expect(note).toMatch(/^the mount was \d+ characters and 400 fit\. One mount takes at most 40% of the window/);
	});

	it("is cut to four tenths of the window when the reader has more room than that", () => {
		const text = mounts(1000).read("B", { nodes: ["#1"], level: 1 }, 50_000);
		expect(text.split("\n[cut here: ")[0]).toHaveLength(1600);
	});

	it("is nothing but the note when the reader's context has no room left", () => {
		const text = mounts(100_000).read("B", { nodes: ["#1"], level: 1 }, -200);
		expect(text.startsWith("\n[cut here: the mount was")).toBe(true);
		expect(text).toContain("and 0 fit");
	});

	it("gives a thread that mounts the node it is working on the way to one output, not the node", () => {
		for (const level of [1, 2, 3] as const) {
			expect(mounts(100_000).read("A", { nodes: ["#1"], level }, 50_000)).toBe(
				"[#1] This is the node you are working on: your context holds all of it, and mounting it adds nothing. Where one of its tool outputs is shown as a one-line placeholder, read the file the placeholder names to get that one output back.",
			);
		}
	});

	it("does not count a cut mount as read: mounting again gives the node from its start", () => {
		const all = mounts(100_000);
		all.read("B", { nodes: ["#1"], level: 1 }, 100);
		const again = all.read("B", { nodes: ["#1"], level: 1 }, 50_000);
		expect(again.startsWith("[#1 · thread A · level 1]\nQuestion #1: Read it.")).toBe(true);
		// A mount that was returned whole is remembered: the next one has only what was added since.
		expect(all.read("B", { nodes: ["#1"], level: 1 }, 50_000)).toBe(
			"[#1 · thread A · level 1 · only what was added since your last mount]\n(nothing new)",
		);
	});
});
