// What a node amounts to, read from the items of its file: the pieces level 3 is built from, how much it said
// and did, and how large it is at each level (proposal 3.3, 3.7).

import { contentText } from "@earendil-works/pi-ai";
import type { NodePart, NodeSizes } from "../store/data-file.ts";
import type { SchedulerNode } from "../store/process-view.ts";
import type { NodeOutcome, ThreadItem } from "../store/thread-file.ts";
import { schedulerNodeText, threadNodeText } from "./node-text.ts";
import { callDescription } from "./thread-context.ts";
import { estimateTokens, tokensOfChars } from "./token-estimate.ts";

export interface NodeSummary {
	question: string;
	/** Intermediate replies and steers in order. The reply that became the answer is not among them. */
	parts: NodePart[];
	/** Assistant messages with text, and tool calls, so far. */
	replies: number;
	calls: number;
	/** The latest tool call that says what it does: its tool and its description. */
	latestCall?: string;
	/** Whether the user steered the node directly. */
	userSteered: boolean;
	/** First and last index of the node's items in the thread file. */
	items: [number, number];
	sizes: NodeSizes;
}

// A level-2 placeholder is one short line whatever the output was.
const PLACEHOLDER_CHARS = 160;

/**
 * Summarise the node `node` of a thread. `outcome` is absent while the node runs. `level1Tokens` is the
 * node's size as the provider counted it, when known; levels 2 and 3 are never sent before they are needed,
 * so their sizes are estimated from their text.
 */
export function summarizeNode(
	items: readonly ThreadItem[],
	node: { id: string; thread: string },
	outcome?: NodeOutcome,
	level1Tokens?: number,
): NodeSummary {
	let question = "";
	const parts: NodePart[] = [];
	let replyCount = 0;
	let calls = 0;
	let latestCall: string | undefined;
	let userSteered = false;
	let first = -1;
	let last = -1;
	let level1Chars = 0;
	let level2Chars = 0;

	items.forEach((item, index) => {
		if (!("node" in item) || item.node !== node.id) return;
		if (first === -1) first = index;
		last = index;
		switch (item.type) {
			case "question":
				question = item.text;
				level1Chars += item.text.length;
				level2Chars += item.text.length;
				break;
			case "steer":
				// A reminder from the harness is not part of what the node was asked or said.
				if (item.source !== "harness") parts.push({ kind: "steer", source: item.source, text: item.text });
				if (item.source === "user") userSteered = true;
				level1Chars += item.text.length;
				level2Chars += item.text.length;
				break;
			case "message": {
				if (item.message.role === "toolResult") {
					level1Chars += contentText(item.message.content).length;
					level2Chars += PLACEHOLDER_CHARS;
					break;
				}
				const text = contentText(item.message.content);
				if (text.trim().length > 0) {
					parts.push({ kind: "reply", text });
					replyCount += 1;
				}
				let callChars = 0;
				for (const block of item.message.content) {
					if (block.type !== "toolCall") continue;
					calls += 1;
					const description = callDescription(block);
					if (description !== undefined) latestCall = `${block.name}: ${description}`;
					callChars += block.name.length + JSON.stringify(block.arguments).length;
				}
				level1Chars += text.length + callChars;
				level2Chars += text.length + callChars;
				break;
			}
			case "failure":
			case "end":
			case "level":
				break;
		}
	});

	const finalReply = parts.at(-1);
	if (outcome?.status === "answered" && finalReply?.kind === "reply" && finalReply.text === outcome.answer)
		parts.pop();
	const level3Text = threadNodeText({ id: node.id, thread: node.thread, question, parts, outcome });
	return {
		question,
		parts,
		replies: replyCount,
		calls,
		latestCall,
		userSteered,
		items: [first, last],
		sizes: {
			level1: level1Tokens ?? tokensOfChars(level1Chars),
			level2: tokensOfChars(level2Chars),
			level3: estimateTokens(level3Text),
		},
	};
}

/**
 * The sizes of a scheduler's node. Levels 1 and 2 are its wake as a mount shows it, counted from `items`, the
 * wake's file, as for a thread's node; level 3 is the node's text in the log. A wake that called no model
 * (form F) has no items, and nothing at levels 1 and 2.
 */
export function schedulerNodeSizes(
	items: readonly ThreadItem[],
	node: Pick<SchedulerNode, "id" | "events" | "parts">,
): NodeSizes {
	const wake = summarizeNode(items, { id: node.id, thread: "scheduler" }).sizes;
	return { level1: wake.level1, level2: wake.level2, level3: estimateTokens(schedulerNodeText(node)) };
}
