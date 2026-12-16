// The work tools of stock pi in a stitched session (experiment_plan.md, section 2: the external control "stock
// pi" on sessions). Each task of a session has a container of its own, and stock pi has no way into several:
// this extension registers read, bash, edit and write again, under their own names, as pi's example
// `examples/extensions/ssh.ts` does for a remote machine. Each takes a leading `task` parameter and acts in that
// task's container through `docker exec`, the way form S's tools do (`src/core/polyact/tools/work-tools.ts`,
// `src/core/polyact/workspace/execution-environment.ts`): the same added sentence in the description, the same
// commands in the container. pi's code, prompt, loop and compaction are not touched.
//
// The tasks are in the JSON file that POLYACT_STOCK_TASKS names ([{id, container, cwd, user?}, ...], as
// stock_pi_session.py writes it). Without that variable the extension does nothing and pi keeps its own tools:
// on a single task pi runs inside the task's container. The subagents of pi's subagent example are pi processes
// of their own; they inherit the variable and find this extension in the same agent directory.

import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import {
	type BashOperations,
	createBashToolDefinition,
	createEditToolDefinition,
	createReadToolDefinition,
	createWriteToolDefinition,
	type EditOperations,
	type ExtensionAPI,
	type ReadOperations,
	type ToolDefinition,
	type WriteOperations,
} from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

interface ContainerTask {
	id: string;
	container: string;
	cwd: string;
	user?: string;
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
			{ stdio: [input === undefined ? "ignore" : "pipe", "pipe", "pipe"] },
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

// Ending the `docker exec` client leaves the command running inside the container: every command carries a
// variable of its own, and killing it means killing every process in the container that carries it.
const KILL_MARKED = `for pass in 1 2; do
	for f in /proc/[0-9]*/environ; do
		if grep -qa -- "$0" "$f" 2>/dev/null; then p=\${f#/proc/}; kill -9 "\${p%/environ}" 2>/dev/null; fi
	done
done`;

// The bash tool's backend with the contract of pi's local one: resolves with the exit code, rejects with
// "aborted" or "timeout:<seconds>".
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

interface Operations {
	read: ReadOperations;
	bash: BashOperations;
	edit: EditOperations;
	write: WriteOperations;
}

function containerOperations(task: ContainerTask): Operations {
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
	};
}

// pi's four coding tools acting in one task's container.
function taskTools(task: ContainerTask): ToolDefinition<any, any>[] {
	const operations = containerOperations(task);
	return [
		createReadToolDefinition(task.cwd, { operations: operations.read }),
		createBashToolDefinition(task.cwd, { operations: operations.bash }),
		createEditToolDefinition(task.cwd, { operations: operations.edit }),
		createWriteToolDefinition(task.cwd, { operations: operations.write }),
	];
}

// `base` with a leading `task` parameter; the definition of the named task acts for a call.
function withTaskParameter(
	base: ToolDefinition<any, any>,
	ids: string,
	pick: (task: string) => ToolDefinition<any, any> | undefined,
): ToolDefinition<any, any> {
	const prepare = base.prepareArguments;
	return {
		...base,
		description: `${base.description} The \`task\` parameter chooses the task: the tool acts in that task's container, and paths are paths inside it.`,
		parameters: Type.Object({
			task: Type.String({ description: `Id of the task to act in: one of ${ids}` }),
			...base.parameters.properties,
		}),
		...(prepare === undefined
			? {}
			: {
					// The tool's own preparation knows nothing of `task`: it gets the rest and `task` is put back.
					prepareArguments: (args: unknown) => {
						const { task, ...rest } = args as Record<string, unknown>;
						return { ...(prepare(rest) as Record<string, unknown>), task };
					},
				}),
		execute: (toolCallId, params, signal, onUpdate, ctx) => {
			const { task, ...input } = params as { task: string } & Record<string, unknown>;
			const definition = pick(task.trim());
			if (!definition) throw new Error(`There is no task "${task}". Tasks: ${ids}.`);
			return definition.execute(toolCallId, input, signal, onUpdate, ctx);
		},
	};
}

export default function (pi: ExtensionAPI): void {
	const file = process.env.POLYACT_STOCK_TASKS;
	if (!file) return;
	// Written by stock_pi_session.py for this session; a wrong file is a broken run, so it is not caught.
	const tasks = JSON.parse(readFileSync(file, "utf8")) as ContainerTask[];
	const perTask = new Map(tasks.map((task) => [task.id, taskTools(task)]));
	const ids = [...perTask.keys()].join(", ");
	// The first task's definitions stand for all: the tasks differ in where the tools act, not in the tools.
	taskTools(tasks[0]).forEach((base, index) => {
		pi.registerTool(withTaskParameter(base, ids, (task) => perTask.get(task)?.[index]));
	});
}
