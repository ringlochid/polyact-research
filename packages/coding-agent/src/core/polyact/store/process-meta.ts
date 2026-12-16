// process.json: what a process is, fixed when it is created (harness_design.md 3.1).

import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import type { TableChanges } from "../render/state-table.ts";
import type { EndedThinking } from "../render/thread-context.ts";

/** The form a process runs in (experiment_plan.md, forms). */
export type ProcessForm = "S" | "P" | "T" | "F";

/** The settings a process keeps for its whole life. */
export interface ProcessSettings {
	form: ProcessForm;
	provider: string;
	model: string;
	/** The scheduler's model when it is another one than `model`. */
	schedulerModel?: string;
	reasoning: string;
	/** Whether a thread keeps the thinking of its ended nodes. */
	endedThinking: EndedThinking;
	/** Present when the single agent and the threads have the `todo` checklist. */
	todo?: "on";
	/** Present when the single agent and the threads are asked for intermediate replies. */
	intermediateReplies?: "on";
	/** Which changes of the state table a thread at work is shown; forms with a scheduler only. */
	tableChanges?: TableChanges;
	/**
	 * Present when the task provides programs of its own: as `--task-programs` gave them, separated by commas, each a
	 * name or name:arguments (the arguments it was run with once to print its usage for every context).
	 */
	taskPrograms?: string;
	/** Present when the single agent masks older tool outputs before it compacts (form S-mask). */
	context?: "mask";
	/** Present when the single agent has the `subagent` tool. */
	subagent?: "on";
}

/** A process's identity and settings. */
export interface ProcessMeta extends ProcessSettings {
	/** Also the cache key of every model request of the process. */
	id: string;
	createdAt: number;
}

/** Read the process at `path`, creating it with `settings` when it is new. A later question must use the same settings. */
export function openProcessMeta(path: string, settings: ProcessSettings): ProcessMeta {
	if (!existsSync(path)) {
		const meta: ProcessMeta = { id: randomUUID(), createdAt: Date.now(), ...settings };
		mkdirSync(dirname(path), { recursive: true });
		writeFileSync(path, `${JSON.stringify(meta, null, "\t")}\n`, "utf8");
		return meta;
	}
	const meta = JSON.parse(readFileSync(path, "utf8")) as ProcessMeta;
	for (const key of [
		"form",
		"provider",
		"model",
		"schedulerModel",
		"reasoning",
		"endedThinking",
		"todo",
		"intermediateReplies",
		"tableChanges",
		"taskPrograms",
		"context",
		"subagent",
	] as const) {
		if (meta[key] !== settings[key]) {
			throw new Error(`This process was created with ${key} "${meta[key]}", not "${settings[key]}"`);
		}
	}
	return meta;
}
