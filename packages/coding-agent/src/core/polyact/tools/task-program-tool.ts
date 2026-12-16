// task_program: the scheduler's way to the programs a task brings for whoever works on it (harness_design.md
// 3.6). A task can put a program into its environment and name it in its statement, for example a timer for the
// task's budget. A thread runs such a program with bash. The scheduler runs no command, so it could not, and what
// the program says is then missing from its judgement. The harness tells the scheduler nothing about time; this
// tool lets it ask the task.
//
// The process is given the names of the task's programs (`--task-programs`); the tool runs a command that is one
// of those names and its arguments, and nothing else. It is declared to every context of the process, like the
// scheduler's other tools, and a thread's copy refuses every call.
//
// What a program says about itself is a fact about the task that every context needs for as long as it works: the
// unit of the number a timer prints, say. A context that asks the program loses the answer again: a thread's tool
// outputs become placeholders when its context is lowered, and a scheduler's are gone with its wake. So a program
// can be named with the arguments that make it describe itself (`--task-programs task-timer:--help`): it is run
// with them once,
// when the process is created, and what it prints stands in the system prompt of every context, in every form
// alike (`taskProgramUsage`). The single agent is told the same words as the scheduler and the threads. A process
// that is given no such arguments, which is every process whose task has no program, is told nothing.

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { type Static, Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";
import type { BashOperations } from "../../tools/bash.ts";

/** The tool's name. */
export const TASK_PROGRAM_TOOL = "task_program";

/** A program's name as `--task-programs` takes it: a bare name, no path. */
export const PROGRAM_NAME = /^[A-Za-z0-9][A-Za-z0-9_.-]*$/;

// The arguments a command may carry: plain words. A quote, a space inside an argument, a variable, a pipe or a
// second command would hand the scheduler a shell, and with it the work it is meant to leave to threads.
const ARGUMENT = /^[A-Za-z0-9_.,:=@%+/-]+$/;

// No example of a command: given one here, a model ran exactly that and never the `--help` the task's statement
// names, and read the bare number it got back as it stood.
const COMMAND = "The program's name and its arguments, as the task's statement or the program's own help gives them";
const programSchema = Type.Object({ command: Type.String({ description: COMMAND }) });
const programSchemaTasks = (ids: string) =>
	Type.Object({
		task: Type.String({ description: `Id of the task whose program to run: one of ${ids}` }),
		command: Type.String({ description: COMMAND }),
	});

/** A call of the tool: the command, and the task it is run for where the process has several. */
export type TaskProgramInput = Static<typeof programSchema> & { task?: string };

/** Runs a checked command in the task's environment and returns what it printed. */
export type RunTaskProgram = (input: TaskProgramInput, signal: AbortSignal | undefined) => Promise<string>;

/**
 * Why `command` is not run, or undefined when it is one of the task's programs with plain arguments.
 */
export function refusedProgram(names: readonly string[], command: string): string | undefined {
	const [program, ...args] = command.trim().split(/\s+/);
	if (names.includes(program) && args.every((arg) => ARGUMENT.test(arg))) return undefined;
	return `Not run. Only the programs the task provides can be run here (${names.join(", ")}): the command is the program's name and its arguments, nothing else. For any other command, send a thread.`;
}

// One of the task's own programs, run for the scheduler or for its usage: how long it may take, and how much of
// what it prints is kept. Such a program reports a fact (the time left in a budget); neither limit was met in the runs.
const PROGRAM_TIMEOUT_SECONDS = 60;
const PROGRAM_OUTPUT_CHARS = 4000;

/** Run `command`, which has passed `refusedProgram`, in `cwd`: what it printed, cut to a fixed length, and how it exited. */
export async function runProgram(
	operations: BashOperations,
	cwd: string,
	command: string,
	signal?: AbortSignal,
): Promise<{ printed: string; exitCode: number | null }> {
	const chunks: Buffer[] = [];
	const { exitCode } = await operations.exec(command.trim(), cwd, {
		onData: (data) => chunks.push(data),
		signal,
		timeout: PROGRAM_TIMEOUT_SECONDS,
	});
	const printed = Buffer.concat(chunks).toString("utf8").trim();
	return {
		printed: printed.length > PROGRAM_OUTPUT_CHARS ? `${printed.slice(0, PROGRAM_OUTPUT_CHARS)}\n[cut]` : printed,
		exitCode,
	};
}

/** The tag of the system prompt section that holds what the task's programs printed about themselves. */
export const TASK_PROGRAMS_SECTION = "task_programs";

/**
 * What every context of a process is told about the task's programs: what each of `commands` (a program and the
 * arguments that make it print its usage, `task-timer --help`) printed in `cwd`. The commands are run once,
 * when the process is created; the text is stored at `path` and read from there by every later run, so that a
 * context opened later starts with the same bytes as the first one. A command that fails or prints nothing ends
 * the start: the setting names a way of asking that this task's program does not have.
 */
export async function taskProgramUsage(
	path: string,
	commands: readonly string[],
	operations: BashOperations,
	cwd: string,
): Promise<string> {
	if (existsSync(path)) return readFileSync(path, "utf8");
	const printed: string[] = [];
	for (const command of commands) {
		const run = await runProgram(operations, cwd, command);
		if (run.exitCode !== 0 || run.printed.length === 0) {
			throw new Error(
				`--task-programs: \`${command}\` ${run.exitCode === 0 ? "printed nothing" : `exited with code ${run.exitCode}`}`,
			);
		}
		printed.push(`$ ${command}\n${run.printed}`);
	}
	const text = `The task provides programs of its own. This is what each printed about itself when this process started:\n\n${printed.join("\n\n")}`;
	mkdirSync(dirname(path), { recursive: true });
	writeFileSync(path, text, "utf8");
	return text;
}

/**
 * The tool for a process whose task provides the programs `names`. `run` is the awake scheduler's way into the
 * task's environment; a thread gets the same declaration without one, and its calls are refused. `taskIds` names
 * the tasks when the process has several, each with an environment of its own.
 */
export function createTaskProgramToolDefinition(
	names: readonly string[],
	taskIds: readonly string[] | undefined,
	run: RunTaskProgram | undefined,
): ToolDefinition<typeof programSchema | ReturnType<typeof programSchemaTasks>, undefined> {
	const refusal = `${TASK_PROGRAM_TOOL} is the scheduler's tool, and you are a thread: run the program with bash.`;
	return {
		name: TASK_PROGRAM_TOOL,
		label: TASK_PROGRAM_TOOL,
		description: `Scheduler only. Run one of the programs the task itself provides (${names.join(", ")}) and get what it prints. The command is the program's name and its arguments; no other command is run.`,
		promptSnippet: `Scheduler only: run one of the task's own programs (${names.join(", ")})`,
		parameters: taskIds === undefined ? programSchema : programSchemaTasks(taskIds.join(", ")),
		// A thread is refused before its arguments are checked, as with send, mark and plan.
		prepareArguments: run
			? undefined
			: (): never => {
					throw new Error(refusal);
				},
		execute: async (_toolCallId, input: TaskProgramInput, signal) => {
			if (!run) throw new Error(refusal);
			const refused = refusedProgram(names, input.command);
			if (refused !== undefined) {
				return { content: [{ type: "text" as const, text: refused }], details: undefined, isError: true };
			}
			return { content: [{ type: "text" as const, text: await run(input, signal) }], details: undefined };
		},
	};
}
