// mount: read nodes at a chosen level (proposal 3.5, 3.6). The scheduler and the threads use the same tool;
// what it returns is put together by the process, which knows the reader.

import { type Static, Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";

const mountSchema = Type.Object({
	nodes: Type.Array(Type.String(), { description: "Node ids, for example #3 or S2" }),
	level: Type.Union([Type.Literal(1), Type.Literal(2), Type.Literal(3)], {
		description:
			"3: question and answer. 2: every step, tool outputs as one-line placeholders. 1: every step with the tool outputs in full. The state table lists each node's size at each level.",
	}),
});

export type MountInput = Static<typeof mountSchema>;

/** The `mount` tool of one reader. `mount` returns the text of the nodes as that reader may see them. */
export function createMountToolDefinition(
	mount: (input: MountInput) => string,
): ToolDefinition<typeof mountSchema, undefined> {
	return {
		name: "mount",
		label: "mount",
		description:
			"Read nodes of this process: an answer that is not in the log yet, or how a node was done. Mounting a running node again returns what was added since.",
		promptSnippet: "Read nodes of this process at level 3 (question and answer), 2 (steps) or 1 (steps with outputs)",
		parameters: mountSchema,
		execute: async (_toolCallId, input: MountInput) => ({
			content: [{ type: "text" as const, text: mount(input) }],
			details: undefined,
		}),
	};
}
