// How a node was done, as text for a reader that mounts it at level 1 or 2 (proposal 3.3, 3.6).
// Thinking is never part of it: a node's thinking is for the thread that does the node, while it does it.

import { contentText } from "@earendil-works/pi-ai";
import type { ThreadItem } from "../store/thread-file.ts";
import { keptAtLevelTwo, outputFilePath, outputPlaceholderText, rememberDescriptions } from "./thread-context.ts";

export interface NodeProcessOptions {
	/** The node, and the thread (or scheduler wake) whose file `items` is. */
	node: string;
	threadId: string;
	/** The process's directory of full tool outputs, where the files that placeholders name are. */
	outputs: string;
	/** 1 shows tool outputs in full, 2 as placeholders. */
	level: 1 | 2;
	/** Only items after this index are shown: what the reader has not mounted before. */
	after?: number;
}

/** The text of a node's process, and the index of the last item it covers. */
export interface NodeProcess {
	text: string;
	upTo: number;
}

/**
 * Render the items of one node in order: question, replies, tool calls, tool outputs, steers. A node in
 * progress is shown as far as it has come, with calls that have not returned marked as running.
 */
export function renderNodeProcess(items: readonly ThreadItem[], options: NodeProcessOptions): NodeProcess {
	const { node, threadId, level } = options;
	const returned = new Set<string>();
	const described = new Map<string, string>();
	let ended = false;
	let upTo = options.after ?? -1;
	for (const item of items) {
		if (!("node" in item) || item.node !== node) continue;
		if (item.type === "end") ended = true;
		if (item.type !== "message") continue;
		if (item.message.role === "toolResult") returned.add(item.message.toolCallId);
		else if (level === 2) rememberDescriptions(item.message, described);
	}

	const lines: string[] = [];
	items.forEach((item, index) => {
		if (!("node" in item) || item.node !== node || index <= (options.after ?? -1)) return;
		upTo = index;
		switch (item.type) {
			case "question":
				lines.push(`Question ${node}: ${item.text}`);
				break;
			case "steer":
				lines.push(`Steer from the ${item.source}: ${item.text}`);
				break;
			case "message": {
				if (item.message.role === "toolResult") {
					const result = item.message.isError ? "failed" : "succeeded";
					const full = `Output of ${item.message.toolName} (${result}):\n${contentText(item.message.content)}`;
					if (level === 1) {
						lines.push(full);
						break;
					}
					const placeholder = outputPlaceholderText(
						item.message,
						node,
						threadId,
						outputFilePath(options.outputs, threadId, index),
						described.get(item.message.toolCallId),
					);
					lines.push(keptAtLevelTwo(item.message, placeholder) ? full : placeholder);
					break;
				}
				const text = contentText(item.message.content);
				if (text.trim().length > 0) lines.push(`Reply: ${text}`);
				for (const block of item.message.content) {
					if (block.type !== "toolCall") continue;
					const running = !ended && !returned.has(block.id) ? " (running)" : "";
					lines.push(`Call ${block.name} ${JSON.stringify(block.arguments)}${running}`);
				}
				break;
			}
			case "end":
				lines.push(
					item.outcome.status === "answered"
						? `${node} ended with the last reply as its answer.`
						: endLine(node, item.outcome),
				);
				break;
			case "failure":
			case "level":
				break;
		}
	});
	if (!ended && lines.length > 0) lines.push(`${node} is still running.`);
	return { text: lines.join("\n"), upTo };
}

function endLine(
	node: string,
	outcome: Exclude<Extract<ThreadItem, { type: "end" }>["outcome"], { status: "answered" }>,
): string {
	return outcome.status === "failed"
		? `${node} ended without an answer: failed (${outcome.error}).`
		: `${node} ended without an answer: stopped (${outcome.reason.replace("_", " ")}).`;
}
