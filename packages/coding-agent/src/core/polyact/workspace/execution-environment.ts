// The execution environment (harness_design.md 3.7): where a task's files are read and written and where its
// commands run. On this machine that is pi's own file and shell access. For a task whose files are in a
// container the harness stays outside and reaches in through `docker exec`; that is how several tasks, each
// in a container of its own, are given to one process (experiment_plan.md, section 4).

import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import type { BashOperations } from "../../tools/bash.ts";
import type { EditOperations } from "../../tools/edit.ts";
import type { ReadOperations } from "../../tools/read.ts";
import type { WriteOperations } from "../../tools/write.ts";

/** How the four coding tools reach the files and the shell. */
export interface ToolOperations {
	read: ReadOperations;
	bash: BashOperations;
	edit: EditOperations;
	write: WriteOperations;
}

/** One task's place: the id the model names it by, its repository, and how the tools reach it. */
export interface TaskEnvironment {
	id: string;
	/** The task's repository: where relative paths and commands start. */
	cwd: string;
	/** pi's local file and shell access when absent. */
	operations?: ToolOperations;
}

/** A task whose files are in a running container. */
export interface ContainerTask {
	id: string;
	/** Name or id of the container. */
	container: string;
	/** The task's repository inside the container. */
	cwd: string;
	/** The user the tools act as; the container's default when absent. */
	user?: string;
}

/** The environment of a task in a container: every file access and command is a `docker exec`. */
export function containerEnvironment(task: ContainerTask): TaskEnvironment {
	const readFile = (path: string): Promise<Buffer> => dockerExec(task, ["cat", "--", path]);
	const writeFile = async (path: string, content: string): Promise<void> => {
		await dockerExec(task, ["sh", "-c", 'cat > "$0"', path], content);
	};
	const check = async (path: string, test: string, failure: string): Promise<void> => {
		await dockerExec(task, ["sh", "-c", test, path]).catch(() => {
			throw new Error(`${failure}: ${path}`);
		});
	};
	return {
		id: task.id,
		cwd: task.cwd,
		operations: {
			read: { readFile, access: (path) => check(path, 'test -r "$0"', "No such file, or it cannot be read") },
			edit: {
				readFile,
				writeFile,
				access: (path) => check(path, 'test -r "$0" && test -w "$0"', "No such file, or it cannot be changed"),
			},
			write: {
				writeFile,
				mkdir: async (dir) => {
					await dockerExec(task, ["mkdir", "-p", "--", dir]);
				},
			},
			bash: { exec: (command, cwd, options) => runCommand(task, command, cwd, options) },
		},
	};
}

function userArgs(task: ContainerTask): string[] {
	return task.user === undefined ? [] : ["-u", task.user];
}

// Runs a program in the container and returns what it printed; rejects with its error output when it fails.
function dockerExec(task: ContainerTask, argv: string[], input?: string): Promise<Buffer> {
	return new Promise((resolve, reject) => {
		const child = spawn(
			"docker",
			["exec", ...(input === undefined ? [] : ["-i"]), ...userArgs(task), task.container, ...argv],
			{
				stdio: [input === undefined ? "ignore" : "pipe", "pipe", "pipe"],
			},
		);
		const out: Buffer[] = [];
		const err: Buffer[] = [];
		child.stdout?.on("data", (chunk: Buffer) => out.push(chunk));
		child.stderr?.on("data", (chunk: Buffer) => err.push(chunk));
		child.on("error", reject);
		child.on("close", (code) => {
			if (code === 0) resolve(Buffer.concat(out));
			else reject(new Error(Buffer.concat(err).toString("utf8").trim() || `docker exec exited with code ${code}`));
		});
		child.stdin?.end(input);
	});
}

// Ending the `docker exec` client leaves the command running inside the container. So every command gets a
// variable of its own in its environment, which its children inherit, and killing it means killing every
// process in the container that carries the variable. Two passes: a process may start a child between the
// scan and its own death.
const KILL_MARKED = `for pass in 1 2; do
	for f in /proc/[0-9]*/environ; do
		if grep -qa -- "$0" "$f" 2>/dev/null; then p=\${f#/proc/}; kill -9 "\${p%/environ}" 2>/dev/null; fi
	done
done`;

// The bash tool's backend, with the contract of pi's local one: resolves with the exit code, rejects with
// "aborted" or "timeout:<seconds>". The local shell environment pi passes is of no use in the container.
function runCommand(
	task: ContainerTask,
	command: string,
	cwd: string,
	options: { onData: (data: Buffer) => void; signal?: AbortSignal; timeout?: number },
): Promise<{ exitCode: number | null }> {
	return new Promise((resolve, reject) => {
		if (options.signal?.aborted) {
			reject(new Error("aborted"));
			return;
		}
		const marker = `POLYACT_COMMAND=${randomUUID()}`;
		const child = spawn(
			"docker",
			["exec", "-w", cwd, "-e", marker, ...userArgs(task), task.container, "bash", "-c", command],
			{ stdio: ["ignore", "pipe", "pipe"] },
		);
		let ending: "aborted" | "timeout" | undefined;
		const kill = (why: "aborted" | "timeout"): void => {
			ending ??= why;
			// As root: the scan reads the environment of every process in the container.
			spawn("docker", ["exec", "-u", "0", task.container, "bash", "-c", KILL_MARKED, marker], { stdio: "ignore" });
		};
		const onAbort = (): void => kill("aborted");
		options.signal?.addEventListener("abort", onAbort, { once: true });
		const timer =
			options.timeout !== undefined && options.timeout > 0
				? setTimeout(() => kill("timeout"), options.timeout * 1000)
				: undefined;
		const settle = (): void => {
			clearTimeout(timer);
			options.signal?.removeEventListener("abort", onAbort);
		};
		child.stdout.on("data", options.onData);
		child.stderr.on("data", options.onData);
		child.on("error", (error) => {
			settle();
			reject(error);
		});
		child.on("close", (code) => {
			settle();
			if (ending === "aborted") reject(new Error("aborted"));
			else if (ending === "timeout") reject(new Error(`timeout:${options.timeout}`));
			else resolve({ exitCode: code });
		});
	});
}
