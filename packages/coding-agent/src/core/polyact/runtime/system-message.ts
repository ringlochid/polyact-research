// The leading system message of a thread: the prompt and the tool declarations (harness_design.md 3.3).
// It is built once, stored as the first item of the thread file, and never rebuilt.

import { type SystemMessage, toToolDeclaration } from "@earendil-works/pi-ai";
import type { ToolDefinition } from "../../extensions/types.ts";
import { buildSystemPromptSections } from "../../system-prompt.ts";

export interface SystemMessageOptions {
	/** The directory the tools work in; undefined when every tool call names its place itself. */
	cwd: string | undefined;
	/** The tools the model may call, in declaration order. */
	definitions: ToolDefinition<any, any>[];
	/** Project instruction files (AGENTS.md and the like), outermost first. */
	contextFiles: Array<{ path: string; content: string }>;
	/**
	 * Extra sections by tag name. When given, the message is shared by contexts that work in different
	 * directories, so it leaves the working directory out; each context is told its own at its end.
	 */
	sharedSections?: Record<string, string>;
	/** Extra sections by tag name of a message that one context has to itself. */
	ownSections?: Record<string, string>;
}

/** Build the leading system message from pi's prompt sections and the tools' declarations. */
export function buildSystemMessage(options: SystemMessageOptions): SystemMessage {
	const toolSnippets: Record<string, string> = {};
	const toolGuidelines: Record<string, string[]> = {};
	for (const definition of options.definitions) {
		if (definition.promptSnippet) toolSnippets[definition.name] = definition.promptSnippet;
		if (definition.promptGuidelines) toolGuidelines[definition.name] = definition.promptGuidelines;
	}
	// `docs` points at pi's own documentation, which has nothing to do with the task.
	const {
		docs: _docs,
		cwd,
		...shared
	} = buildSystemPromptSections({
		cwd: options.cwd ?? "",
		selectedTools: options.definitions.map((definition) => definition.name),
		toolSnippets,
		toolGuidelines,
		contextFiles: options.contextFiles,
		sections: options.sharedSections ?? options.ownSections,
	});
	const sections = options.sharedSections || options.cwd === undefined ? shared : { ...shared, cwd };
	return {
		role: "system",
		content: "",
		sections,
		toolsAdded: options.definitions.map(toToolDeclaration),
		timestamp: Date.now(),
	};
}
