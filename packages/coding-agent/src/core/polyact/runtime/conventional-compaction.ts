// Conventional compaction, for the forms without display levels (S and F): when the context comes close to
// the window, everything but its latest part is replaced by a summary the model writes (harness_design.md 3.5).
// The rules and both summary prompts are pi's (core/compaction/compaction.ts) and are called, not copied;
// what differs is the storage: a thread file instead of a pi session, so the cut is found here.

import type { AgentMessage } from "@earendil-works/pi-agent-core";
import {
	type CompactionPreparation,
	compact,
	DEFAULT_COMPACTION_SETTINGS,
	estimateTokens,
	shouldCompact,
} from "../../compaction/compaction.ts";
import { createFileOps, extractFileOpsFromMessage } from "../../compaction/utils.ts";
import {
	outputFilePath,
	outputPlaceholder,
	rememberDescriptions,
	renderThreadContext,
} from "../render/thread-context.ts";
import { estimateTokens as estimateTextTokens } from "../render/token-estimate.ts";
import type { ThreadFile, ThreadItem } from "../store/thread-file.ts";
import { recordSummaryUsage } from "../store/usage-log.ts";
import type { ModelSetup } from "./model-setup.ts";

export interface ConventionalCompactionOptions {
	thread: ThreadFile;
	/** The process's directory of full tool outputs, where the files that placeholders name are. */
	outputs: string;
	/** Tokens the thread's context holds now. */
	contextTokens: number;
	windowTokens: number;
	modelSetup: ModelSetup;
	/** Where the summary call is counted, and under which names. */
	usagePath: string;
	who: string;
	node: string;
	signal?: AbortSignal;
	/** With observation masking: why the context is compacted instead (the summary item records it). */
	masking?: "not_enough" | "nothing_new";
}

/** One item of the thread as the context shows it: the message it renders to, if any. */
interface Shown {
	index: number;
	message: AgentMessage | undefined;
}

/**
 * Compact the thread when its context has reached pi's line (the window less 16,384 tokens). Returns the
 * tokens the context holds afterwards, estimated, or undefined when nothing was done: the line is not
 * reached, there is nothing to summarize, or the summary call failed (the next request then fails for size).
 */
export async function compactConventionally(options: ConventionalCompactionOptions): Promise<number | undefined> {
	const { thread, modelSetup } = options;
	if (!shouldCompact(options.contextTokens, options.windowTokens, DEFAULT_COMPACTION_SETTINGS)) return undefined;
	const preparation = prepare(thread, options.outputs, options.contextTokens);
	if (!preparation) return undefined;
	try {
		const result = await compact(
			preparation.forPi,
			modelSetup.model,
			undefined,
			undefined,
			undefined,
			options.signal,
			modelSetup.request.reasoning,
			modelSetup.streamFn,
		);
		if (result.usage)
			recordSummaryUsage(options.usagePath, options.who, options.node, modelSetup.model, result.usage);
		thread.append({
			type: "summary",
			summary: result.summary,
			firstKept: preparation.firstKept,
			tokensBefore: options.contextTokens,
			...(options.masking === undefined ? {} : { masking: options.masking }),
		});
		return preparation.keptTokens + estimateTextTokens(result.summary);
	} catch {
		return undefined;
	}
}

// pi's cut: walk back from the newest message until about 20,000 tokens are kept; cut in front of a user or
// assistant message, never in front of a tool result. A cut inside a turn gives that turn's first half a
// summary of its own.
//
// pi counts what it keeps with its estimate (characters / 4, and only the readable part of a thinking block),
// while the line is crossed by the size the API counted. The two can differ by half: the encrypted reasoning that
// is sent back with every earlier assistant message has almost no readable text, and dense tool output (numbers,
// coordinates) has fewer characters per token. A Terminal-Bench task at a 60,000-token window: pi's estimate of the
// kept part was 20,000 tokens, the API counted 46,000 for the context after the compaction, still over the line,
// so the single agent compacted again after every model call. So the estimate is scaled by the API's count of the
// context now over pi's estimate of the same context (never below 1): what is kept is then about 20,000 tokens as
// the API counts them, as pi means it to be. The cut and the summary are otherwise pi's.
function prepare(
	thread: ThreadFile,
	outputs: string,
	tokensBefore: number,
): { forPi: CompactionPreparation; firstKept: number; keptTokens: number } | undefined {
	const items = thread.items;
	const earlier = lastSummary(items);
	const shown: Shown[] = [];
	// Observation masking (form S with `--context mask`) shows older tool outputs as placeholders. The cut, what
	// is kept and the summary are taken from what the context shows: counted in full, the masked outputs would
	// move the cut too far forward and make what is kept look larger than it is.
	const maskedBefore = Math.max(0, ...items.map((item) => (item.type === "mask" ? item.before : 0)));
	const described = new Map<string, string>();
	items.forEach((item, index) => {
		if (item.type === "system" || index < (earlier?.firstKept ?? 0)) return;
		// One item alone has no ended node, so the thinking setting makes no difference here.
		let message = renderThreadContext([item], thread.threadId, "keep", outputs)[0];
		if (item.type === "message" && index < maskedBefore) {
			if (item.message.role === "assistant") rememberDescriptions(item.message, described);
			else {
				const description = described.get(item.message.toolCallId);
				const file = outputFilePath(outputs, thread.threadId, index);
				message = outputPlaceholder(item.message, item.node, thread.threadId, file, description);
			}
		}
		shown.push({ index, message });
	});
	const estimatedNow = renderThreadContext(items, thread.threadId, "keep", outputs).reduce(
		(sum, message) => sum + estimateTokens(message),
		0,
	);
	const scale = estimatedNow > 0 ? Math.max(1, tokensBefore / estimatedNow) : 1;

	let kept = 0;
	let reached = -1;
	for (let position = shown.length - 1; position >= 0; position -= 1) {
		const message = shown[position].message;
		if (!message) continue;
		kept += estimateTokens(message) * scale;
		if (kept >= DEFAULT_COMPACTION_SETTINGS.keepRecentTokens) {
			reached = position;
			break;
		}
	}
	// Everything shown fits into what is kept anyway: a summary would replace nothing.
	if (reached === -1) return undefined;
	let cut = reached;
	while (cut < shown.length && !canCutBefore(shown[cut].message)) cut += 1;
	// The tool results at the end exceed what is kept by themselves: pi keeps them with the assistant message
	// that called for them. Without this the context could not be compacted at all in that case, and the single
	// agent's node failed for the window where pi would have gone on.
	if (cut >= shown.length) {
		cut = reached;
		while (cut >= 0 && !canCutBefore(shown[cut].message)) cut -= 1;
		if (cut < 0) return undefined;
	}

	let turnStart = cut;
	while (turnStart >= 0 && shown[turnStart].message?.role !== "user") turnStart -= 1;
	const isSplitTurn = shown[cut].message?.role !== "user" && turnStart >= 0;
	const historyEnd = isSplitTurn ? turnStart : cut;
	const messagesOf = (from: number, to: number): AgentMessage[] =>
		shown.slice(from, to).flatMap((entry) => (entry.message ? [entry.message] : []));
	const messagesToSummarize = messagesOf(0, historyEnd);
	const turnPrefixMessages = isSplitTurn ? messagesOf(turnStart, cut) : [];
	if (messagesToSummarize.length === 0 && turnPrefixMessages.length === 0) return undefined;

	const fileOps = createFileOps();
	for (const message of [...messagesToSummarize, ...turnPrefixMessages]) extractFileOpsFromMessage(message, fileOps);
	const keptTokens = Math.ceil(
		messagesOf(cut, shown.length).reduce((sum, message) => sum + estimateTokens(message), 0) * scale,
	);
	return {
		forPi: {
			// pi names the first kept session entry; a thread file has indexes instead, kept in `firstKept`.
			firstKeptEntryId: String(shown[cut].index),
			messagesToSummarize,
			turnPrefixMessages,
			isSplitTurn,
			tokensBefore,
			...(earlier === undefined ? {} : { previousSummary: earlier.summary }),
			fileOps,
			settings: DEFAULT_COMPACTION_SETTINGS,
		},
		firstKept: shown[cut].index,
		keptTokens,
	};
}

function lastSummary(items: readonly ThreadItem[]): Extract<ThreadItem, { type: "summary" }> | undefined {
	let last: Extract<ThreadItem, { type: "summary" }> | undefined;
	for (const item of items) if (item.type === "summary") last = item;
	return last;
}

function canCutBefore(message: AgentMessage | undefined): boolean {
	return message?.role === "user" || message?.role === "assistant";
}
