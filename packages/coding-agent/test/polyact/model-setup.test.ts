// The cache marker a request to Anthropic gets at the end of its first user message, the shared log.

import { describe, expect, it } from "vitest";
import { markSharedLog } from "../../src/core/polyact/runtime/model-setup.ts";

const MARK = { type: "ephemeral" };

// A request as pi builds it: markers on the system prompt, the last tool and the last message.
function request(firstContent: unknown = [{ type: "text", text: "the log" }]) {
	return {
		system: [{ type: "text", text: "system prompt", cache_control: MARK }],
		tools: [
			{ type: "custom", name: "read" },
			{ type: "custom", name: "send", cache_control: MARK },
		],
		messages: [
			{ role: "user", content: firstContent },
			{ role: "assistant", content: [{ type: "text", text: "an answer" }] },
			{ role: "user", content: [{ type: "text", text: "the question", cache_control: MARK }] },
		],
	};
}

describe("a cache marker at the end of the shared log", () => {
	it("marks the last block of the first user message with pi's own marker", () => {
		const marked = request();
		markSharedLog(marked);
		expect(marked.messages[0].content).toEqual([{ type: "text", text: "the log", cache_control: MARK }]);
	});

	it("turns a first user message given as text into a marked block", () => {
		const marked = request("the log");
		markSharedLog(marked);
		expect(marked.messages[0].content).toEqual([{ type: "text", text: "the log", cache_control: MARK }]);
	});

	it("adds nothing when the request already has four markers", () => {
		const full = request([
			{ type: "text", text: "the log" },
			{ type: "text", text: "more", cache_control: MARK },
		]);
		const before = JSON.stringify(full);
		markSharedLog(full);
		expect(JSON.stringify(full)).toBe(before);
	});

	it("adds nothing when caching is off and pi set no marker", () => {
		const plain = {
			system: [{ type: "text", text: "system prompt" }],
			messages: [
				{ role: "user", content: [{ type: "text", text: "the log" }] },
				{ role: "user", content: [{ type: "text", text: "the question" }] },
			],
		};
		const before = JSON.stringify(plain);
		markSharedLog(plain);
		expect(JSON.stringify(plain)).toBe(before);
	});

	it("leaves a request whose only user message is the last one to pi's marker", () => {
		const single = {
			system: [{ type: "text", text: "system prompt", cache_control: MARK }],
			messages: [{ role: "user", content: [{ type: "text", text: "the task", cache_control: MARK }] }],
		};
		const before = JSON.stringify(single);
		markSharedLog(single);
		expect(JSON.stringify(single)).toBe(before);
	});
});
