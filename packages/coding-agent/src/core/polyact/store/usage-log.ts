// usage.jsonl: one row per model call. Every cost and context-size number is computed from it.

import type { Api, AssistantMessage, Model, Usage } from "@earendil-works/pi-ai";
import { appendJsonl, readJsonl } from "./jsonl-file.ts";

/** One model call. */
export interface UsageRow {
	/** The thread's id, or "scheduler" for a call of a scheduler wake. */
	who: string;
	node: string;
	provider: string;
	model: string;
	input: number;
	output: number;
	cacheRead: number;
	cacheWrite: number;
	reasoning?: number;
	/** Tokens the request carried: input + cacheRead + cacheWrite. */
	prompt: number;
	stopReason: AssistantMessage["stopReason"];
	startedAt: number;
	durationMs?: number;
	/** True for the call that wrote the summary of a conventional compaction. */
	summary?: true;
}

/** Totals over a set of usage rows. */
export interface UsageTotals {
	calls: number;
	input: number;
	output: number;
	cacheRead: number;
	cacheWrite: number;
	/** The largest request any single call carried. */
	peakPrompt: number;
}

/** Tokens a request carried, from the usage the provider returned for it. */
export function promptTokens(message: AssistantMessage): number {
	return message.usage.input + message.usage.cacheRead + message.usage.cacheWrite;
}

/** Append the usage of one model call. */
export function recordUsage(path: string, who: string, node: string, message: AssistantMessage): void {
	const row: UsageRow = {
		who,
		node,
		provider: message.provider,
		model: message.model,
		input: message.usage.input,
		output: message.usage.output,
		cacheRead: message.usage.cacheRead,
		cacheWrite: message.usage.cacheWrite,
		...(message.usage.reasoning === undefined ? {} : { reasoning: message.usage.reasoning }),
		prompt: promptTokens(message),
		stopReason: message.stopReason,
		startedAt: message.timestamp,
		...(message.durationMs === undefined ? {} : { durationMs: message.durationMs }),
	};
	appendJsonl(path, row);
}

/** Append the usage of a model call made outside a node's loop: the summary of a conventional compaction. */
export function recordSummaryUsage(path: string, who: string, node: string, model: Model<Api>, usage: Usage): void {
	const row: UsageRow = {
		who,
		node,
		provider: model.provider,
		model: model.id,
		input: usage.input,
		output: usage.output,
		cacheRead: usage.cacheRead,
		cacheWrite: usage.cacheWrite,
		prompt: usage.input + usage.cacheRead + usage.cacheWrite,
		stopReason: "stop",
		startedAt: Date.now(),
		summary: true,
	};
	appendJsonl(path, row);
}

/** Read every usage row of a process. */
export function readUsage(path: string): UsageRow[] {
	return readJsonl<UsageRow>(path);
}

/** Sum usage rows; `who` limits the sum to one thread or scheduler wake. */
export function totalUsage(rows: readonly UsageRow[], who?: string): UsageTotals {
	const totals: UsageTotals = { calls: 0, input: 0, output: 0, cacheRead: 0, cacheWrite: 0, peakPrompt: 0 };
	for (const row of rows) {
		if (who !== undefined && row.who !== who) continue;
		totals.calls += 1;
		totals.input += row.input;
		totals.output += row.output;
		totals.cacheRead += row.cacheRead;
		totals.cacheWrite += row.cacheWrite;
		totals.peakPrompt = Math.max(totals.peakPrompt, row.prompt);
	}
	return totals;
}
