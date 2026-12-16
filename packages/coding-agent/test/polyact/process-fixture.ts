// Shared setup of the tests that run a whole PolyAct process against a scripted model.

import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { contentText } from "@earendil-works/pi-ai";
import { type FauxContentBlock, fauxAssistantMessage, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { vi } from "vitest";
import { PolyActProcess, type ProcessOptions } from "../../src/core/polyact/scheduler/process.ts";
import { DataFile, type DataRecord } from "../../src/core/polyact/store/data-file.ts";
import { buildProcessView, type ProcessView } from "../../src/core/polyact/store/process-view.ts";
import { ThreadFile, type ThreadItem } from "../../src/core/polyact/store/thread-file.ts";
import { createTestProcess, type ScriptStep, scriptByCaller, type TestProcess } from "./helpers.ts";

export interface ProcessFixture {
	test: TestProcess;
	/** The shared copy of the files: an empty directory inside the test's temp folder. */
	cwd: string;
	/** What the scheduler has said to the user so far. */
	toUser: string[];
	/** Open the process; a second call opens the same process again, as a later run would. */
	open(overrides?: Partial<ProcessOptions>): PolyActProcess;
	/** Script the model by caller: "scheduler", or a thread's name. */
	script(scripts: Record<string, ScriptStep[]>): void;
	records(): readonly DataRecord[];
	view(): ProcessView;
	threadItems(id: string): readonly ThreadItem[];
	schedulerItems(batch: string): readonly ThreadItem[];
	cleanup(): void;
}

/** A process directory, a working directory and a faux model for one test. */
export function createProcessFixture(): ProcessFixture {
	const test = createTestProcess();
	const cwd = join(test.dir.root, "repo");
	mkdirSync(cwd);
	// Keeps the developer's own global AGENTS.md out of the prompt.
	vi.stubEnv("PI_CODING_AGENT_DIR", join(test.dir.root, "agent"));
	const toUser: string[] = [];
	const records = (): readonly DataRecord[] => new DataFile(test.dir.nodes).records;
	return {
		test,
		cwd,
		toUser,
		open: (overrides = {}) =>
			new PolyActProcess({
				form: "P",
				dir: test.dir,
				processId: "test-process",
				files: { kind: "directory", cwd, workspaceRoot: test.dir.workspaces },
				modelSetup: test.modelSetup,
				schedulerModelSetup: test.modelSetup,
				retry: { maxRetries: 0, baseDelayMs: 1, maxAgentDelayMs: 1 },
				threadLimits: { maxTurns: 20, maxDurationMs: 60_000 },
				schedulerLimits: { maxTurns: 20, maxDurationMs: 60_000 },
				endedThinking: "remove",
				todo: "off",
				intermediateReplies: "off",
				tableChanges: "abandoned",
				taskPrograms: [],
				taskProgramUsage: "",
				windowTokens: 100_000,
				background: { foregroundMs: 60_000, totalSeconds: 120 },
				onToUser: (text) => toUser.push(text),
				...overrides,
			}),
		script: (scripts) => scriptByCaller(test.faux, scripts),
		records,
		view: () => buildProcessView(records()),
		threadItems: (id) => new ThreadFile(id, test.dir.thread(id)).items,
		schedulerItems: (batch) => new ThreadFile(batch, test.dir.scheduler(batch)).items,
		cleanup: () => test.cleanup(),
	};
}

/** A promise and the function that resolves it, for holding a scripted model reply back. */
export function gate(): { opened: Promise<void>; open: () => void } {
	let open = (): void => {};
	const opened = new Promise<void>((resolve) => {
		open = resolve;
	});
	return { opened, open };
}

export function pause(ms: number): Promise<void> {
	return new Promise((resolve) => setTimeout(resolve, ms));
}

/** An assistant message that calls tools, with optional text ahead of the calls. */
export function toolUse(...content: FauxContentBlock[]) {
	return fauxAssistantMessage(content, { stopReason: "toolUse" });
}

/** A `send` call with one entry that opens a thread. */
export function sendNew(text: string, title: string, workspace?: string) {
	return fauxToolCall("send", {
		questions: [{ to: "new", text, title, ...(workspace === undefined ? {} : { workspace }) }],
	});
}

/** A `send` call with one entry for the thread `to`. */
export function sendTo(to: string, text: string, title: string) {
	return fauxToolCall("send", { questions: [{ to, text, title }] });
}

/** Texts of the tool results in a context's file, in order. */
export function toolResults(items: readonly ThreadItem[]): string[] {
	return items.flatMap((item) =>
		item.type === "message" && item.message.role === "toolResult" ? [contentText(item.message.content)] : [],
	);
}
