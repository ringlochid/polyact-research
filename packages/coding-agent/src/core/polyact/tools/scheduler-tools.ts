// The scheduler's tools: send, mark and plan (proposal 3.5). They are declared to every context of
// a process, because all contexts share one tool list; a thread's copies refuse every call.

import { type Static, Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";
import type { FilesLayout } from "../workspace/workspaces.ts";

const entryFields = {
	to: Type.String({ description: 'Name of a thread (A, B, ...), or "new" to open a thread' }),
	text: Type.String({ description: "The question, or the steer for a running thread" }),
	title: Type.String({ description: "One line for the state table" }),
};

const entryWithWorkspace = Type.Object({
	...entryFields,
	workspace: Type.Optional(
		Type.String({
			description:
				'Only with to "new". Leave it out for "main", the shared copy of the files: right whenever no other thread changes files at the same time. "new": a separate checkout for a thread that changes files while another does; untracked files such as installed dependencies are missing there. Or the name of an existing workspace, to continue the work in it.',
		}),
	),
});

const QUESTIONS = "Every question and steer of this call, one entry for each thread it goes to";

// send takes a list. With one question a call, a model may write one call a reply, and a wake that opens twenty
// threads then takes more than twenty model calls before a thread can start. With a list the same request comes
// back as one call with twenty entries.
const sendSchema = Type.Object({ questions: Type.Array(entryWithWorkspace, { description: QUESTIONS, minItems: 1 }) });

// Where every task has a container of its own there are no workspaces, the prompt says so, and send is
// declared without the parameter. Declared with it, Luna named a workspace in 10 to 20 sends of every session
// of twenty tasks, was refused and sent again; Sol never did.
const sendSchemaTasks = Type.Object({
	questions: Type.Array(Type.Object(entryFields), { description: QUESTIONS, minItems: 1 }),
});

// mark only abandons. It used to take a verdict, "abandon" or "merge", and merging was what happened without
// a call as well: a model could spend a model call on a mark that merged for most of its answers.
const markSchema = Type.Object({
	node: Type.String({ description: "Node id, for example #3" }),
	reason: Type.String({ description: "Why the node is abandoned. The log shows it on the node" }),
});

const planSchema = Type.Object({
	items: Type.Array(
		Type.Object({
			text: Type.String(),
			status: Type.Union([Type.Literal("pending"), Type.Literal("in_progress"), Type.Literal("done")]),
		}),
		{ description: "The whole plan; it replaces the previous one" },
	),
});

export type SendInput = Static<typeof sendSchema>;
/** One question or steer of a `send` call. */
export type SendEntry = Static<typeof entryWithWorkspace>;
export type MarkInput = Static<typeof markSchema>;
export type PlanInput = Static<typeof planSchema>;

/** What a scheduler tool tells the model: accepted, or refused with the reason. */
export interface ActionResult {
	ok: boolean;
	text: string;
}

/** The wake a scheduler tool call acts on. */
export interface SchedulerActions {
	send(toolCallId: string, input: SendInput): ActionResult;
	mark(toolCallId: string, input: MarkInput): ActionResult;
	plan(toolCallId: string, input: PlanInput): ActionResult;
}

/** Names of the scheduler's tools: the ones an awake scheduler may call besides mount. */
export const SCHEDULER_TOOL_NAMES: ReadonlySet<string> = new Set(["send", "mark", "plan"]);

const THREAD_REFUSAL =
	"send, mark and plan are the scheduler's tools, and you are a thread. Put what the scheduler should know into your answer.";

/**
 * The scheduler's tool definitions for a process whose files are laid out as `files`. `actions` is the awake
 * scheduler's wake; a thread gets the same declarations without one, and every call of its copies is refused.
 */
export function createSchedulerToolDefinitions(
	actions: SchedulerActions | undefined,
	files: FilesLayout,
): ToolDefinition<any, undefined>[] {
	// A thread is refused before its arguments are checked. Refused after the check, a call with a missing
	// argument was answered with the schema error, corrected and only then refused: two model calls for
	// nothing, on a quarter of the threads of the development set.
	const refuseThread = actions
		? undefined
		: (): never => {
				throw new Error(THREAD_REFUSAL);
			};
	const run = (act: (wake: SchedulerActions) => ActionResult) => {
		if (!actions) throw new Error(THREAD_REFUSAL);
		const result = act(actions);
		return { content: [{ type: "text" as const, text: result.text }], details: undefined, isError: !result.ok };
	};
	const send: ToolDefinition<typeof sendSchema | typeof sendSchemaTasks, undefined> = {
		name: "send",
		label: "send",
		description:
			"Scheduler only. Send questions to idle or new threads and steers to running threads: one entry each, all the questions of a wake in one call. They take effect when the scheduler's wake ends. A thread does not answer with it: a thread's answer is its last message.",
		promptSnippet: "Scheduler only: send questions or steers to threads",
		parameters: files === "task_containers" ? sendSchemaTasks : sendSchema,
		prepareArguments: refuseThread,
		execute: async (toolCallId, input: SendInput) => run((wake) => wake.send(toolCallId, input)),
	};
	const mark: ToolDefinition<typeof markSchema, undefined> = {
		name: "mark",
		label: "mark",
		description:
			"Scheduler only. Abandon a node, with the reason: an answer from this wake's events, or a node already in the log. The node stays in the log as abandoned and the thread that made it is closed; no other node is abandoned with it. An answer you accept needs no call: it is merged when your wake ends.",
		promptSnippet: "Scheduler only: abandon a node, with a reason",
		parameters: markSchema,
		prepareArguments: refuseThread,
		execute: async (toolCallId, input: MarkInput) => run((wake) => wake.mark(toolCallId, input)),
	};
	const plan: ToolDefinition<typeof planSchema, undefined> = {
		name: "plan",
		label: "plan",
		description:
			"Scheduler only. Replace the plan checklist: one entry per question, for work that is split into several questions. It is kept between wakes and every thread sees it with its question.",
		promptSnippet: "Scheduler only: write the plan checklist, as a whole",
		parameters: planSchema,
		prepareArguments: refuseThread,
		execute: async (toolCallId, input: PlanInput) => run((wake) => wake.plan(toolCallId, input)),
	};
	return [send, mark, plan];
}
