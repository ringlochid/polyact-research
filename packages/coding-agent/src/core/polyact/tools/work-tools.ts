// The tools that do the work: pi's coding tools, with long commands moving to the background, and the
// agent's own checklist when the process has one. The single agent and every thread get the same list
// (experiment_plan.md, section 2: all forms share the work tools). When the process was given several
// tasks, each with files of its own, every call of a coding tool names its task.

import { isAbsolute, relative, resolve } from "node:path";
import { Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";
import { createCodingToolDefinitions } from "../../tools/index.ts";
import type { TaskEnvironment } from "../workspace/execution-environment.ts";
import type { BackgroundCommands } from "./background-commands.ts";
import { createTodoToolDefinition, type Todo } from "./todo-tool.ts";

/** What the work tools act on. */
export type WorkTarget =
	/** One directory on this machine. */
	| { kind: "directory"; cwd: string }
	/**
	 * Several tasks: every call says which one it acts on. The process's own files (the outputs that
	 * placeholders name) are on this machine under `processRoot`; `read` reaches them whatever the task.
	 */
	| { kind: "tasks"; tasks: TaskEnvironment[]; processRoot: string };

/**
 * read, bash, edit and write on `target`, the `background` tool for the commands `background` holds, and
 * the `todo` checklist when it is on.
 */
export function createWorkToolDefinitions(
	target: WorkTarget,
	background: BackgroundCommands,
	todo: Todo,
): ToolDefinition<any, any>[] {
	const own = [background.definition(), ...(todo === "on" ? [createTodoToolDefinition()] : [])];
	if (target.kind === "directory") return [...codingTools({ cwd: target.cwd }, background), ...own];

	const perTask = new Map(target.tasks.map((task) => [task.id, codingTools(task, background)]));
	const ids = [...perTask.keys()].join(", ");
	const processFiles = codingTools({ cwd: target.processRoot }, background);
	// The first task's definitions stand for all: the tasks differ in where the tools act, not in the tools.
	const tools = codingTools(target.tasks[0], background).map((base, index) =>
		withTaskParameter(base, ids, (task, input) => {
			if (base.name === "read" && isInside(target.processRoot, input.path)) return processFiles[index];
			return perTask.get(task)?.[index];
		}),
	);
	return [...tools, ...own];
}

// Run before every command of the local shell: the command, and what it starts, becomes what the kernel ends
// first when memory runs out. Inside a task's container the harness shares the container's memory limit with
// the commands the model runs, and the kernel had ended the harness instead of the test run that filled the
// memory. A process may always raise its own score;
// where there is no such file (not Linux) the line does nothing.
const END_FIRST_WHEN_OUT_OF_MEMORY = "{ echo 1000 > /proc/self/oom_score_adj; } 2>/dev/null";

function codingTools(
	place: Pick<TaskEnvironment, "cwd" | "operations">,
	background: BackgroundCommands,
): ToolDefinition<any, any>[] {
	const { cwd, operations } = place;
	return createCodingToolDefinitions(cwd, {
		read: { operations: operations?.read },
		bash: {
			operations: operations?.bash,
			// A command in a container (`operations`) does not share the harness's memory limit.
			commandPrefix: operations?.bash === undefined ? END_FIRST_WHEN_OUT_OF_MEMORY : undefined,
			// The PI_* variables describe a pi session; there is none here.
			exposeSessionEnvironment: false,
			background,
		},
		edit: { operations: operations?.edit },
		write: { operations: operations?.write },
	});
}

// `base` with a leading `task` parameter; `pick` returns the definition that acts for a call.
function withTaskParameter(
	base: ToolDefinition<any, any>,
	ids: string,
	pick: (task: string, input: Record<string, unknown>) => ToolDefinition<any, any> | undefined,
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
			// The schema-checked arguments of the model: `task` is a string, but any string.
			const { task, ...input } = params as { task: string } & Record<string, unknown>;
			const definition = pick(task.trim(), input);
			if (!definition) throw new Error(`There is no task "${task}". Tasks: ${ids}.`);
			return definition.execute(toolCallId, input, signal, onUpdate, ctx);
		},
	};
}

// Whether an argument of the model names a file under `root` on this machine.
function isInside(root: string, path: unknown): boolean {
	if (typeof path !== "string" || !isAbsolute(path)) return false;
	const within = relative(root, resolve(path));
	return !within.startsWith("..") && !isAbsolute(within);
}
