import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { taskProgramUsage } from "../../src/core/polyact/tools/task-program-tool.ts";
import type { BashOperations } from "../../src/core/tools/bash.ts";

describe("what the task's programs print about themselves", () => {
	let root: string;
	/** The commands run so far, each with the directory it ran in. */
	let ran: string[];

	beforeEach(() => {
		root = mkdtempSync(join(tmpdir(), "polyact-usage-"));
		ran = [];
	});

	afterEach(() => {
		rmSync(root, { recursive: true, force: true });
	});

	// A shell that prints `printed[command]` and exits with 0, or with 2 for a command it does not know.
	const shell = (printed: Record<string, string>): BashOperations => ({
		exec: async (command, cwd, { onData }) => {
			ran.push(`${cwd}: ${command}`);
			if (!(command in printed)) return { exitCode: 2 };
			onData(Buffer.from(printed[command]));
			return { exitCode: 0 };
		},
	});

	it("is asked once, when the process is created, and stored", async () => {
		const path = join(root, "process", "task-programs.txt");
		const timer = "timer: a fixed budget.\n\n  timer remaining   seconds left\n";
		const text = await taskProgramUsage(
			path,
			["timer --help", "quota help"],
			shell({ "timer --help": timer, "quota help": "quota: bytes left" }),
			"/task",
		);

		expect(text).toBe(
			"The task provides programs of its own. This is what each printed about itself when this process started:\n\n" +
				"$ timer --help\ntimer: a fixed budget.\n\n  timer remaining   seconds left\n\n" +
				"$ quota help\nquota: bytes left",
		);
		expect(ran).toEqual(["/task: timer --help", "/task: quota help"]);
		expect(readFileSync(path, "utf8")).toBe(text);
	});

	it("is read from the process's file by a later run: the programs are not asked again", async () => {
		const path = join(root, "task-programs.txt");
		const first = await taskProgramUsage(path, ["timer --help"], shell({ "timer --help": "seconds" }), "/task");
		ran = [];

		expect(await taskProgramUsage(path, ["timer --help"], shell({ "timer --help": "minutes" }), "/task")).toBe(first);
		expect(ran).toEqual([]);
	});

	it("ends the start when a program does not take the arguments or prints nothing", async () => {
		const path = join(root, "task-programs.txt");

		await expect(taskProgramUsage(path, ["timer --usage"], shell({}), "/task")).rejects.toThrow(
			"--task-programs: `timer --usage` exited with code 2",
		);
		await expect(
			taskProgramUsage(path, ["timer --help"], shell({ "timer --help": "  \n" }), "/task"),
		).rejects.toThrow("--task-programs: `timer --help` printed nothing");
		expect(existsSync(path)).toBe(false);
	});
});
