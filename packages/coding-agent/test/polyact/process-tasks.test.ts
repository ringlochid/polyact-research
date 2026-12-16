import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fauxAssistantMessage, fauxText, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createProcessFixture, type ProcessFixture, sendNew, toolResults, toolUse } from "./process-fixture.ts";

describe("PolyAct process on several tasks", () => {
	let fx: ProcessFixture;
	let one: string;
	let two: string;

	beforeEach(() => {
		fx = createProcessFixture();
		one = join(fx.test.dir.root, "task-one");
		two = join(fx.test.dir.root, "task-two");
		mkdirSync(one);
		mkdirSync(two);
	});

	afterEach(() => {
		fx.cleanup();
	});

	const open = () =>
		fx.open({
			files: {
				kind: "tasks",
				tasks: [
					{ id: "t1", cwd: one },
					{ id: "t2", cwd: two },
				],
			},
		});

	it("lets two threads work at the same time, each in the task its calls name", async () => {
		const afterAnswers = () =>
			fx.records().filter((record) => record.type === "answer").length === 2
				? fauxAssistantMessage("[to user] Both tasks are done.")
				: fauxAssistantMessage("[answer] Waiting for the other task.");
		fx.script({
			scheduler: [
				toolUse(
					fauxText("[intent] One thread per task."),
					sendNew("Do task t1.", "task t1"),
					sendNew("Do task t2.", "task t2"),
				),
				fauxAssistantMessage("[answer] Sent #1 and #2."),
				// The two answers arrive in one wake or in two.
				afterAnswers,
				afterAnswers,
			],
			A: [
				toolUse(fauxToolCall("write", { task: "t1", path: "done.txt", content: "one\n" })),
				fauxAssistantMessage("Task t1 is done."),
			],
			B: [
				toolUse(fauxToolCall("write", { task: "t2", path: "done.txt", content: "two\n" })),
				fauxAssistantMessage("Task t2 is done."),
			],
		});
		const process = open();
		process.submit("Two tasks: t1 and t2.");
		expect(await process.runUntilIdle()).toEqual({ status: "idle" });

		expect(readFileSync(join(one, "done.txt"), "utf8")).toBe("one\n");
		expect(readFileSync(join(two, "done.txt"), "utf8")).toBe("two\n");
		expect(fx.toUser.at(-1)).toBe("Both tasks are done.");

		const table = fx.threadItems("A").find((item) => item.type === "delivered" && item.kind === "table");
		expect(table).toMatchObject({
			text: expect.stringContaining(
				"You are thread A. Your tools act in the container of the task you name in `task`.",
			),
		});
		expect(table).toMatchObject({ text: expect.stringContaining("Workspaces: none. Every task has its files") });
		const system = fx.threadItems("A")[0];
		if (system.type !== "system") throw new Error("The first item must be the system message");
		expect(system.message.sections?.polyact).toContain("- Tasks: each task of the user has a container of its own");
		expect(system.message.sections?.polyact).not.toContain("Workspaces:");
		expect(system.message.sections?.cwd).toBeUndefined();
		// There is no workspace to name, so send is declared without the parameter.
		const send = system.message.toolsAdded?.find((tool) => tool.name === "send");
		expect(JSON.stringify(send?.parameters)).toContain('"title"');
		expect(JSON.stringify(send?.parameters)).not.toContain("workspace");
	});

	it("refuses a workspace for a new thread", async () => {
		fx.script({
			scheduler: [
				toolUse(fauxText("[intent] A workspace of its own."), sendNew("Do task t1.", "task t1", "new")),
				fauxAssistantMessage("[to user] Nothing was started."),
			],
		});
		const process = open();
		process.submit("One task.");
		await process.runUntilIdle();

		expect(toolResults(fx.schedulerItems("S1"))[0]).toContain("There are no workspaces here");
		expect(fx.view().threads.size).toBe(0);
	});
});
