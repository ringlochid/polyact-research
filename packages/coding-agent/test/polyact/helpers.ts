// Shared setup of the PolyAct tests: a temporary process directory, a faux model and one tool.

import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { AgentTool } from "@earendil-works/pi-agent-core";
import {
	type AssistantMessage,
	contentText,
	type SystemMessage,
	type TranscriptContext,
	toToolDeclaration,
} from "@earendil-works/pi-ai";
import { type FauxProviderRegistration, registerFauxProvider, streamSimple } from "@earendil-works/pi-ai/compat";
import { Type } from "typebox";
import type { ModelSetup } from "../../src/core/polyact/runtime/model-setup.ts";
import { type ProcessDir, processDir } from "../../src/core/polyact/store/process-dir.ts";

export interface TestProcess {
	dir: ProcessDir;
	faux: FauxProviderRegistration;
	modelSetup: ModelSetup;
	/** Remove the directory and unregister the faux provider. */
	cleanup(): void;
}

/** A process directory under the temp folder and a faux model that answers from a script. */
export function createTestProcess(): TestProcess {
	const root = mkdtempSync(join(tmpdir(), "polyact-test-"));
	const faux = registerFauxProvider({ models: [{ id: "faux-1", reasoning: true }] });
	return {
		dir: processDir(root),
		faux,
		modelSetup: {
			model: faux.getModel(),
			streamFn: streamSimple,
			request: {
				reasoning: "medium",
				maxTokens: 1000,
				sessionId: "test-process",
				disableContinuation: true,
				timeoutMs: 60_000,
			},
		},
		cleanup() {
			faux.unregister();
			rmSync(root, { recursive: true, force: true });
		},
	};
}

/** A tool that returns its `text` argument. */
export const echoTool: AgentTool<any> = {
	name: "echo",
	label: "echo",
	description: "Return the given text",
	parameters: Type.Object({ text: Type.String() }),
	execute: async (_toolCallId, params: { text: string }) => ({
		content: [{ type: "text", text: params.text }],
		details: undefined,
	}),
};

/** A leading system message that declares `tools`. */
export function testSystemMessage(tools: AgentTool<any>[]): SystemMessage {
	return { role: "system", content: "You are a test agent.", toolsAdded: tools.map(toToolDeclaration), timestamp: 0 };
}

/** The texts of a context's user messages, in order. */
export function userTexts(context: TranscriptContext): string[] {
	return context.messages.filter((message) => message.role === "user").map((message) => contentText(message.content));
}

/** One scripted model reply: fixed, or computed from the context of the call. */
export type ScriptStep =
	| AssistantMessage
	| ((context: TranscriptContext) => AssistantMessage | Promise<AssistantMessage>);

/**
 * Script a process's model by caller: "scheduler" for a wake, a thread's name for a thread. Scheduler and
 * threads call the same model at the same time, so one list of replies in call order would not do.
 */
export function scriptByCaller(faux: FauxProviderRegistration, scripts: Record<string, ScriptStep[]>): void {
	const route = (context: TranscriptContext): AssistantMessage | Promise<AssistantMessage> => {
		const caller = callerOf(context);
		const step = scripts[caller]?.shift();
		if (!step) throw new Error(`No scripted reply left for ${caller}`);
		return typeof step === "function" ? step(context) : step;
	};
	faux.setResponses(Array.from({ length: 200 }, () => route));
}

// The end of a context says whose it is, as for the model (harness_design.md 3.3).
function callerOf(context: TranscriptContext): string {
	for (const text of userTexts(context).reverse()) {
		// The table and the question are one message: whichever of the two marks comes last in it decides.
		const events = text.lastIndexOf("Events for the scheduler");
		const thread = [...text.matchAll(/You are thread (\w+)\./g)].at(-1);
		if (events >= 0 && events > (thread?.index ?? -1)) return "scheduler";
		if (thread) return thread[1];
	}
	throw new Error("A context of neither the scheduler nor a thread");
}
