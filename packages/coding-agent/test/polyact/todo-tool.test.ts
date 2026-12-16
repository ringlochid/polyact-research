import { contentText } from "@earendil-works/pi-ai";
import { describe, expect, it } from "vitest";
import { createTodoToolDefinition } from "../../src/core/polyact/tools/todo-tool.ts";
import { wrapToolDefinitions } from "../../src/core/tools/tool-definition-wrapper.ts";

describe("todo", () => {
	const [todo] = wrapToolDefinitions([createTodoToolDefinition()]);

	const record = async (statuses: Array<"pending" | "in_progress" | "done">): Promise<string> => {
		const items = statuses.map((status, index) => ({ text: `step ${index + 1}`, status }));
		return contentText((await todo.execute("call-1", { items })).content);
	};

	it("answers with how much is done and the step in progress", async () => {
		expect(await record(["done", "pending", "in_progress"])).toBe(
			"Checklist recorded: 1 of 3 steps done. Next: step 3",
		);
	});

	it("names the first step that is left when none is in progress", async () => {
		expect(await record(["done", "pending", "pending"])).toBe("Checklist recorded: 1 of 3 steps done. Next: step 2");
	});

	it("says so when every step is done", async () => {
		expect(await record(["done", "done"])).toBe("Checklist recorded: all 2 steps are done.");
	});
});
