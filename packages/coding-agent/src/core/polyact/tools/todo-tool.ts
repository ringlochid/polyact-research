// todo: the checklist an agent keeps for the steps of its own work (proposal, section 4: a convention of
// Codex, OpenCode and Claude Code that pi lacks). The single agent and every thread have the same one. It is
// the agent's own record and nothing else: the call stays in its context, nobody else is shown it, and no
// code reads it. The scheduler's `plan` is another thing: that one is kept between wakes and shown to all.
//
// A process has it only when asked for. On the development set it cost model calls and bought nothing: a
// single agent working through twenty tasks sent one by one called it 48 times and read 47% more input,
// with as many tasks solved; threads paid about a tenth more. It weighs on the single agent, which is the
// control of the experiments, more than on threads, so the default leaves it out.

import { type Static, Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";

const todoSchema = Type.Object({
	items: Type.Array(
		Type.Object({
			text: Type.String({ description: "One step, in a few words" }),
			status: Type.Union([Type.Literal("pending"), Type.Literal("in_progress"), Type.Literal("done")]),
		}),
		{ description: "The whole checklist; it replaces the previous one" },
	),
});

type TodoInput = Static<typeof todoSchema>;

/** Whether the single agent and the threads of a process have the `todo` tool. Fixed for its life. */
export type Todo = "off" | "on";

// The wording is tuned on the development set. Asked to use it "for work of several steps", the model wrote
// the same three items (inspect, implement, test) on every single task and updated them in three replies
// of their own: three more model calls and 44% more input per task, with nothing to show for it.
/** The `todo` tool: it answers with the counts, so that the model sees what it has left. */
export function createTodoToolDefinition(): ToolDefinition<typeof todoSchema, undefined> {
	return {
		name: "todo",
		label: "todo",
		description:
			"Keep your own checklist for long work: its parts, each pending, in_progress or done. Pass the whole list every time. It is worth it when the work has many separate parts (several tasks given at once, a change in many places) and you could lose track of them; skip it when the work is one change and its check. Call it in the same reply as your other tool calls, never in a reply of its own. Nobody else sees it.",
		promptSnippet: "Keep a checklist of the steps of your own work",
		parameters: todoSchema,
		execute: async (_toolCallId, input: TodoInput) => {
			const left = input.items.filter((item) => item.status !== "done");
			const next = left.find((item) => item.status === "in_progress") ?? left[0];
			const text =
				left.length === 0
					? `Checklist recorded: all ${input.items.length} steps are done.`
					: `Checklist recorded: ${input.items.length - left.length} of ${input.items.length} steps done. Next: ${next.text}`;
			return { content: [{ type: "text" as const, text }], details: undefined };
		},
	};
}
