import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runPolyactCommand } from "../../src/core/polyact/command.ts";
import { processDir } from "../../src/core/polyact/store/process-dir.ts";

describe("polyact command: the task's own programs", () => {
	let root: string;

	beforeEach(() => {
		root = mkdtempSync(join(tmpdir(), "polyact-command-"));
	});

	afterEach(() => {
		rmSync(root, { recursive: true, force: true });
	});

	// Every run here ends before a model is called: at the arguments, at the program, or at a provider nobody has.
	const run = (form: string, programs: string, more: string[] = []): Promise<number> =>
		runPolyactCommand([
			"--process-dir",
			join(root, "process"),
			"--cwd",
			root,
			"--form",
			form,
			"--provider",
			"no-such-provider",
			"--task-programs",
			programs,
			...more,
			"Do it",
		]);

	it("runs a program given with usage arguments once, for the single agent as for the forms with a scheduler", async () => {
		for (const form of ["S", "P"]) {
			rmSync(join(root, "process"), { recursive: true, force: true });
			await expect(run(form, "node:--version")).rejects.toThrow();

			const text = readFileSync(processDir(join(root, "process")).programUsage, "utf8");
			expect(text).toMatch(
				/^The task provides programs of its own\. This is what each printed about itself when this process started:\n\n\$ node --version\nv\d+\.\d+\.\d+$/,
			);
		}
	});

	it("asks no program that is given by name alone", async () => {
		await expect(run("S", "node")).rejects.toThrow();

		expect(existsSync(processDir(join(root, "process")).programUsage)).toBe(false);
	});

	it("creates no process when a program does not take its usage arguments", async () => {
		await expect(run("P", "node:--no-such-option")).rejects.toThrow(
			/--task-programs: `node --no-such-option` exited with code \d+/,
		);

		expect(existsSync(join(root, "process"))).toBe(false);
	});

	it("takes plain words as usage arguments, and none for a process with several tasks", async () => {
		await expect(run("P", "node:--version;ls")).rejects.toThrow(
			'--task-programs: usage arguments are plain words, not "node --version;ls"',
		);
		await expect(run("P", "/bin/node:--version")).rejects.toThrow(
			'--task-programs takes program names, not "/bin/node"',
		);
		const tasks = join(root, "tasks.json");
		writeFileSync(tasks, JSON.stringify([{ id: "t1", container: "c1", cwd: "/app" }]), "utf8");
		await expect(run("P", "node:--version", ["--tasks-file", tasks])).rejects.toThrow(
			"--task-programs: a program's usage arguments do not work with --tasks-file",
		);
		expect(existsSync(join(root, "process"))).toBe(false);
	});
});
