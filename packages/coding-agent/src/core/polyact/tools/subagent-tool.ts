// subagent: the tool of pi's subagent example extension (examples/extensions/subagent), for the control that
// gives the single agent a subagent tool. The tool's name, its three modes and the texts it answers with are the
// extension's. Four things differ; the first two because of where a process runs:
//
//  - The extension starts a `pi` process for every subagent, which works on this machine's files. A process's
//    tools may act in the containers of several tasks, so a subagent here is a context of its own inside the
//    process, with the single agent's work tools (`run`, given by the single agent).
//  - The extension finds its agents in files under the user's and the project's agent directories and has
//    parameters for that (agentScope, confirmProjectAgents, cwd). A process has no such directories: the one
//    agent is the extension's general-purpose `worker`, with its prompt, and the tool says so.
//  - The extension takes at most 8 tasks in one parallel call and runs 4 of them at a time. The threads of form
//    P have no such limits, and with them the single agent's time could not be set beside P's. So one call takes
//    up to 32 tasks, more than the largest session given at once has (experiment_plan.md 4.4: 24), and runs
//    them all at once.
//  - The extension's description says "isolated context" and no more. Here it adds what opencode's `task` tool
//    says of its subagents: each starts with a fresh context, the task should hold a highly detailed description,
//    and the subagent is not aware of the user's intent. Without it the single agent handed over a title for a
//    task the user had described at length (six development sessions: 37 to 239 characters a task for about
//    3,500 in the user's message; 13 of 40 subagents in five of them answered that they could not tell what was
//    asked).

import { type Static, Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";
import { DEFAULT_MAX_BYTES, DEFAULT_MAX_LINES, truncateHead } from "../../tools/truncate.ts";

/** Whether the single agent has the `subagent` tool. Fixed for a process's life. */
export type Subagent = "off" | "on";

/** An agent a task can be delegated to. */
export interface SubagentAgent {
	name: string;
	description: string;
	/** Appended to the subagent's system prompt, as the extension appends it. */
	systemPrompt: string;
}

/** The extension's `worker` (examples/extensions/subagent/agents/worker.md); its model is the process's. */
export const WORKER_AGENT: SubagentAgent = {
	name: "worker",
	description: "General-purpose subagent with full capabilities, isolated context",
	systemPrompt: `You are a worker agent with full capabilities. You operate in an isolated context window to handle delegated tasks without polluting the main conversation.

Work autonomously to complete the assigned task. Use all available tools as needed.

Output format when finished:

## Completed
What was done.

## Files Changed
- \`path/to/file.ts\` - what changed

## Notes (if any)
Anything the main agent should know.

If handing off to another agent (e.g. reviewer), include:
- Exact file paths changed
- Key functions/types touched (short list)`,
};

const AGENTS: readonly SubagentAgent[] = [WORKER_AGENT];

/** How one subagent ended: its last text, or why there is none. */
export type SubagentResult =
	| { status: "completed"; output: string }
	/** `reason` is what the extension shows as the stop reason: aborted, a limit, or the error. */
	| { status: "failed" | "aborted"; reason: string; output: string };

/** Runs `task` in a context of its own with the agent's prompt; `signal` ends it early. */
export type RunSubagent = (
	agent: SubagentAgent,
	task: string,
	signal: AbortSignal | undefined,
) => Promise<SubagentResult>;

// What "isolated context" means for the one who delegates, said in the tool's description in the words of
// opencode's `task` tool (its usage notes 4 and 6), less what that tool has and this one has not (resuming a
// subagent by id). See the top of the file.
const TASK_IS_ALL =
	"Each subagent starts with a fresh context: the task should contain a highly detailed task description for the subagent to perform autonomously and should specify exactly what information the subagent should return in its final and only message. The subagent is not aware of the user's intent.";

// The tasks one parallel call takes; they all run at once (see the top of the file).
const MAX_PARALLEL_TASKS = 32;
// The extension's limits on what a call answers with.
const PER_TASK_OUTPUT_CAP = 50 * 1024;
const TRUNCATION_NOTICE_RESERVE = 256;

const taskItem = Type.Object({
	agent: Type.String({ description: "Name of the agent to invoke" }),
	task: Type.String({ description: "Task to delegate to the agent" }),
});

const chainItem = Type.Object({
	agent: Type.String({ description: "Name of the agent to invoke" }),
	task: Type.String({ description: "Task with optional {previous} placeholder for prior output" }),
});

const subagentSchema = Type.Object({
	agent: Type.Optional(Type.String({ description: "Name of the agent to invoke (for single mode)" })),
	task: Type.Optional(Type.String({ description: "Task to delegate (for single mode)" })),
	tasks: Type.Optional(Type.Array(taskItem, { description: "Array of {agent, task} for parallel execution" })),
	chain: Type.Optional(Type.Array(chainItem, { description: "Array of {agent, task} for sequential execution" })),
});

type SubagentInput = Static<typeof subagentSchema>;

function text(value: string) {
	return { content: [{ type: "text" as const, text: value }], details: undefined };
}

function available(): string {
	return AGENTS.map((agent) => `"${agent.name}"`).join(", ");
}

// What the main agent reads of a subagent that did not complete.
function failureEvidence(result: Exclude<SubagentResult, { status: "completed" }>): string {
	const output = result.output.trim();
	return output ? `Error: ${result.reason}\n\nAssistant output: ${output}` : `Error: ${result.reason}`;
}

function resultOutput(result: SubagentResult): string {
	return result.status === "completed" ? result.output || "(no output)" : failureEvidence(result);
}

function truncateParallelOutput(output: string): string {
	const byteLength = Buffer.byteLength(output, "utf8");
	if (byteLength <= PER_TASK_OUTPUT_CAP) return output;
	let truncated = output.slice(0, PER_TASK_OUTPUT_CAP);
	while (Buffer.byteLength(truncated, "utf8") > PER_TASK_OUTPUT_CAP) truncated = truncated.slice(0, -1);
	return `${truncated}\n\n[Output truncated: ${byteLength - Buffer.byteLength(truncated, "utf8")} bytes omitted.]`;
}

function truncateModelOutput(output: string): string {
	const initial = truncateHead(output);
	if (!initial.truncated) return output;
	const body = truncateHead(output, {
		maxLines: DEFAULT_MAX_LINES - 2,
		maxBytes: DEFAULT_MAX_BYTES - TRUNCATION_NOTICE_RESERVE,
	});
	const notice = `[Output truncated: ${initial.totalBytes - body.outputBytes} bytes omitted.]`;
	return body.content ? `${body.content}\n\n${notice}` : notice;
}

/** The `subagent` tool; `run` carries out one delegated task. */
export function createSubagentToolDefinition(run: RunSubagent): ToolDefinition<typeof subagentSchema, undefined> {
	const delegate = async (name: string, task: string, signal: AbortSignal | undefined): Promise<SubagentResult> => {
		const agent = AGENTS.find((candidate) => candidate.name === name);
		if (!agent) {
			return { status: "failed", reason: `Unknown agent: "${name}". Available agents: ${available()}.`, output: "" };
		}
		return run(agent, task, signal);
	};
	return {
		name: "subagent",
		label: "Subagent",
		description: [
			"Delegate tasks to specialized subagents with isolated context.",
			TASK_IS_ALL,
			"Modes: single (agent + task), parallel (tasks array), chain (sequential with {previous} placeholder).",
			`Agents: ${AGENTS.map((agent) => `${agent.name} (${agent.description})`).join(", ")}.`,
		].join(" "),
		parameters: subagentSchema,
		execute: async (_toolCallId, input: SubagentInput, signal) => {
			const chain = input.chain ?? [];
			const tasks = input.tasks ?? [];
			const single = input.agent && input.task ? { agent: input.agent, task: input.task } : undefined;
			if (Number(chain.length > 0) + Number(tasks.length > 0) + Number(single !== undefined) !== 1) {
				throw new Error(`Invalid parameters. Provide exactly one mode.\nAvailable agents: ${available()}`);
			}

			if (chain.length > 0) {
				let previous = "";
				for (const [index, step] of chain.entries()) {
					const result = await delegate(step.agent, step.task.replace(/\{previous\}/g, previous), signal);
					if (result.status !== "completed") {
						throw new Error(
							truncateModelOutput(
								`Chain stopped at step ${index + 1} (${step.agent}): ${failureEvidence(result)}`,
							),
						);
					}
					previous = result.output;
				}
				return text(truncateModelOutput(previous || "(no output)"));
			}

			if (tasks.length > 0) {
				if (tasks.length > MAX_PARALLEL_TASKS) {
					throw new Error(`Too many parallel tasks (${tasks.length}). Max is ${MAX_PARALLEL_TASKS}.`);
				}
				const results = await Promise.all(tasks.map((item) => delegate(item.agent, item.task, signal)));
				const succeeded = results.filter((result) => result.status === "completed").length;
				const summaries = results.map(
					(result, index) =>
						`### [${tasks[index].agent}] ${result.status}\n\n${truncateParallelOutput(resultOutput(result))}`,
				);
				return text(`Parallel: ${succeeded}/${results.length} succeeded\n\n${summaries.join("\n\n---\n\n")}`);
			}

			// The mode count above leaves only this one.
			const { agent, task } = single as { agent: string; task: string };
			const result = await delegate(agent, task, signal);
			if (result.status !== "completed") {
				throw new Error(truncateModelOutput(`Agent ${result.status}: ${failureEvidence(result)}`));
			}
			return text(truncateModelOutput(result.output || "(no output)"));
		},
	};
}
