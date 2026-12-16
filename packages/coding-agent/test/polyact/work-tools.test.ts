import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { AgentTool } from "@earendil-works/pi-agent-core";
import { contentText } from "@earendil-works/pi-ai";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { BackgroundCommands } from "../../src/core/polyact/tools/background-commands.ts";
import { createWorkToolDefinitions } from "../../src/core/polyact/tools/work-tools.ts";
import { wrapToolDefinitions } from "../../src/core/tools/tool-definition-wrapper.ts";

describe("work tools on several tasks", () => {
	let root: string;
	let tools: Map<string, AgentTool<any>>;

	beforeEach(() => {
		root = mkdtempSync(join(tmpdir(), "polyact-tasks-"));
		for (const name of ["one", "two", "process"]) mkdirSync(join(root, name));
		writeFileSync(join(root, "one", "name.txt"), "task one\n", "utf8");
		writeFileSync(join(root, "two", "name.txt"), "task two\n", "utf8");
		writeFileSync(join(root, "process", "output.txt"), "kept output\n", "utf8");
		const definitions = createWorkToolDefinitions(
			{
				kind: "tasks",
				tasks: [
					{ id: "t1", cwd: join(root, "one") },
					{ id: "t2", cwd: join(root, "two") },
				],
				processRoot: join(root, "process"),
			},
			new BackgroundCommands({ foregroundMs: 60_000, totalSeconds: 120 }, () => {}),
			"on",
		);
		tools = new Map(wrapToolDefinitions(definitions).map((tool) => [tool.name, tool]));
	});

	afterEach(() => {
		rmSync(root, { recursive: true, force: true });
	});

	const call = async (name: string, args: Record<string, unknown>): Promise<string> => {
		const tool = tools.get(name);
		if (!tool) throw new Error(`No tool ${name}`);
		const result = await tool.execute("call-1", args);
		return contentText(result.content);
	};

	it("leaves the todo checklist out unless it is on", () => {
		const definitions = createWorkToolDefinitions(
			{ kind: "directory", cwd: root },
			new BackgroundCommands({ foregroundMs: 60_000, totalSeconds: 120 }, () => {}),
			"off",
		);
		expect(definitions.map((definition) => definition.name)).toEqual(["read", "bash", "edit", "write", "background"]);
	});

	it("declares the same tools as for one directory, each with a leading task parameter", () => {
		expect([...tools.keys()]).toEqual(["read", "bash", "edit", "write", "background", "todo"]);
		for (const name of ["read", "bash", "edit", "write"]) {
			const parameters = tools.get(name)?.parameters as { properties: Record<string, unknown>; required: string[] };
			expect(Object.keys(parameters.properties)[0]).toBe("task");
			expect(parameters.required).toContain("task");
		}
		const background = tools.get("background")?.parameters as { properties: Record<string, unknown> };
		expect(Object.keys(background.properties)).not.toContain("task");
	});

	it("acts in the place of the task a call names", async () => {
		expect(await call("read", { task: "t1", path: "name.txt" })).toContain("task one");
		expect(await call("read", { task: "t2", path: "name.txt" })).toContain("task two");

		await call("write", { task: "t2", path: "new.txt", content: "written\n" });
		expect(readFileSync(join(root, "two", "new.txt"), "utf8")).toBe("written\n");

		await call("edit", { task: "t1", path: "name.txt", edits: [{ oldText: "task one", newText: "changed" }] });
		expect(readFileSync(join(root, "one", "name.txt"), "utf8")).toBe("changed\n");
		expect(readFileSync(join(root, "two", "name.txt"), "utf8")).toBe("task two\n");

		expect(await call("bash", { task: "t2", command: "cat name.txt" })).toContain("task two");
	});

	it("reads the process's own files whatever the task", async () => {
		const path = join(root, "process", "output.txt");
		expect(await call("read", { task: "t1", path })).toContain("kept output");
		expect(await call("read", { task: "t2", path })).toContain("kept output");
	});

	it("refuses a task that does not exist", async () => {
		await expect(call("bash", { task: "t9", command: "true" })).rejects.toThrow(
			'There is no task "t9". Tasks: t1, t2.',
		);
	});
});

describe("commands of the local shell when memory runs out", () => {
	let root: string;
	let bash: AgentTool<any>;

	beforeEach(() => {
		root = mkdtempSync(join(tmpdir(), "polyact-oom-"));
		const definitions = createWorkToolDefinitions(
			{ kind: "directory", cwd: root },
			new BackgroundCommands({ foregroundMs: 60_000, totalSeconds: 120 }, () => {}),
			"off",
		);
		const tool = wrapToolDefinitions(definitions).find((candidate) => candidate.name === "bash");
		if (!tool) throw new Error("No bash tool");
		bash = tool;
	});

	afterEach(() => {
		rmSync(root, { recursive: true, force: true });
	});

	it("adds nothing to what a command prints, also where the score cannot be set", async () => {
		const result = await bash.execute("call-1", { command: "echo one; echo two >&2" });
		expect(contentText(result.content).trim().split(/\r?\n/)).toEqual(["one", "two"]);
	});

	it.runIf(process.platform === "linux")("makes the command and its children the first to be ended", async () => {
		const result = await bash.execute("call-1", {
			command: "cat /proc/self/oom_score_adj; bash -c 'cat /proc/self/oom_score_adj'",
		});
		expect(contentText(result.content).trim().split("\n")).toEqual(["1000", "1000"]);
	});
});
