// Renders a thread's items into the messages sent to the model (harness_design.md 3.2).
// Deterministic: the same items give the same messages, so a thread that only appends keeps its cache.

import { join } from "node:path";
import type { AgentMessage } from "@earendil-works/pi-agent-core";
import {
	type AssistantMessage,
	contentText,
	type ToolCall,
	type ToolResultMessage,
	type UserMessage,
} from "@earendil-works/pi-ai";
import type { SteerSource, ThreadItem } from "../store/thread-file.ts";

/**
 * What happens to a node's thinking once the node has ended. "remove" is the design (proposal 3.9): the
 * context gets smaller, and the thread's next question pays for its cache again from the first thinking block
 * on. "keep" leaves the thread's context untouched, as stock pi does; measured against "remove".
 */
export type EndedThinking = "remove" | "keep";

/**
 * Render every item of a thread, in order, as the context of its next model call. Each of the thread's own
 * nodes is shown at its current level: 1 in full, 2 with tool outputs as placeholders, 3 as its question
 * and answer. `threadId` names the thread in the placeholders, and `outputs` is the process's directory of
 * full tool outputs, where the files they name are. Once the thread's log has started again at a
 * summary, that log follows the system message and what was delivered before it is left out. A question is
 * one message together with the plan and the state table delivered ahead of it. Tool outputs before the latest
 * mask item's index are placeholders too (form S with observation masking).
 */
export function renderThreadContext(
	items: readonly ThreadItem[],
	threadId: string,
	endedThinking: EndedThinking,
	outputs: string,
): AgentMessage[] {
	const ended = new Set<string>();
	const levels = new Map<string, { item: Extract<ThreadItem, { type: "level" }>; index: number }>();
	let compactedAt = -1;
	let logStartAt = -1;
	let logStart: Extract<ThreadItem, { type: "log_start" }> | undefined;
	let summary: Extract<ThreadItem, { type: "summary" }> | undefined;
	let maskedBefore = 0;
	items.forEach((item, index) => {
		if (item.type === "summary") summary = item;
		if (item.type === "mask") maskedBefore = Math.max(maskedBefore, item.before);
		if (item.type === "end") ended.add(item.node);
		// A node only moves down, so the last level item is its current level.
		else if (item.type === "level") levels.set(item.node, { item, index });
		else if (item.type === "compaction") compactedAt = index;
		else if (item.type === "log_start") {
			logStart = item;
			logStartAt = index;
		}
	});

	const messages: AgentMessage[] = [];
	const described = new Map<string, string>();
	// The plan and the state table delivered ahead of a question, held back to open the question's message.
	// Only the log is a message of its own: a context that does not continue
	// an earlier request reads from the provider's cache only what stood before that request's last message.
	// With the table and the question as two messages, no scheduler wake and no new thread ever read the log
	// they share from the cache; with one message after the log, they do.
	let ahead: string[] = [];
	const flushAhead = (): void => {
		if (ahead.length > 0) messages.push(userText(ahead.join("\n\n")));
		ahead = [];
	};
	const question = (text: string): void => {
		messages.push(userText([...ahead, text].join("\n\n")));
		ahead = [];
	};
	items.forEach((item, index) => {
		const held = item.type === "delivered" && (item.kind === "plan" || item.kind === "table");
		if (!held && item.type !== "question") flushAhead();
		if (summary) {
			// After a conventional compaction the summary stands for everything before the first kept item.
			if (index < summary.firstKept && item.type !== "system") return;
			if (index === summary.firstKept) {
				messages.push({
					role: "compactionSummary",
					summary: summary.summary,
					tokensBefore: summary.tokensBefore,
					timestamp: 0,
				});
			}
		}
		const level = "node" in item ? levels.get(item.node) : undefined;
		if (level?.item.level === 3) {
			// The whole node is one text, placed where its question was.
			if (item.type === "question") question(level.item.text);
			return;
		}
		// Level 2 covers what the node had produced when it was lowered; a running node's later work is in full.
		const lowered = level !== undefined && index < level.index;
		switch (item.type) {
			case "system":
				messages.push(item.message);
				// The log the thread starts from again stands where its first log segment stood, so that the
				// context begins like that of a thread opened now.
				if (logStart) messages.push(userText(logStart.text));
				break;
			case "delivered":
				// A new start of the log replaces everything delivered before it. A compaction replaces every
				// plan and state table before it by the one it carries.
				if (index <= logStartAt || (item.kind !== "log" && index <= compactedAt)) break;
				if (held) ahead.push(item.text);
				else messages.push(userText(item.text));
				break;
			case "compaction":
				if (index === compactedAt && index > logStartAt) messages.push(userText(item.table));
				break;
			case "question":
				question(item.text);
				break;
			case "steer":
				messages.push(userText(steerText(item.source, item.text)));
				break;
			case "message": {
				const masked = index < maskedBefore;
				if (item.message.role === "toolResult") {
					messages.push(
						lowered || masked
							? outputPlaceholder(
									item.message,
									item.node,
									threadId,
									outputFilePath(outputs, threadId, index),
									described.get(item.message.toolCallId),
								)
							: item.message,
					);
					break;
				}
				if (lowered || masked) rememberDescriptions(item.message, described);
				// Thinking lives only in the node in progress (proposal 3.9) unless the setting keeps it, and never
				// in what was lowered to level 2: lowering rewrites that part of the context anyway.
				const dropped = lowered || (endedThinking === "remove" && ended.has(item.node));
				const message = dropped ? withoutThinking(item.message) : item.message;
				if (message.content.length > 0) messages.push(message);
				break;
			}
			case "failure":
			case "end":
			case "level":
			case "summary":
			case "log_start":
			case "mask":
				break;
		}
	});
	flushAhead();
	return messages;
}

/** The text a steer is shown as, naming who sent it. */
export function steerText(source: SteerSource, text: string): string {
	switch (source) {
		case "user":
			return `[steer from the user]\n${text}`;
		case "scheduler":
			return `[steer from the scheduler]\n${text}`;
		case "harness":
			return `[harness]\n${text}`;
	}
}

/**
 * The file that keeps the full text of the tool output at `index` of a thread's file; `outputs` is the process's
 * directory of them. A placeholder names this path whole, so that it can be given to `read` as it stands: named
 * relative to the process directory, one read in eight took the path as it stood and looked for it in a task's
 * container (the development sessions with several containers: 31 of 252 reads).
 */
export function outputFilePath(outputs: string, threadId: string, index: number): string {
	return join(outputs, `${threadId}-${index}.txt`);
}

// A description is a few words; a longer one is cut so that a placeholder stays one short line.
const DESCRIPTION_CHARS = 120;

/**
 * What a tool call says it does, when the model gave the call a description (the command tool takes one,
 * optional). One line, cut to a short length. The arguments are the model's own text, so their shape is checked.
 */
export function callDescription(call: ToolCall): string | undefined {
	const description = call.arguments.description;
	if (typeof description !== "string") return undefined;
	const line = description.replace(/\s+/g, " ").trim();
	return line.length > 0 ? line.slice(0, DESCRIPTION_CHARS) : undefined;
}

/** Record, by call id, the description of every tool call of `message` that has one. */
export function rememberDescriptions(message: AssistantMessage, described: Map<string, string>): void {
	for (const block of message.content) {
		if (block.type !== "toolCall") continue;
		const description = callDescription(block);
		if (description !== undefined) described.set(block.id, description);
	}
}

/**
 * The line that stands for a tool output at level 2: what the call was for when it said so, how large the
 * output was, whether it succeeded, and where to read it (proposal 3.3): `file`, the output's own file
 * (`outputFilePath`). The call itself stays, in the assistant message before.
 */
export function outputPlaceholderText(
	message: ToolResultMessage,
	node: string,
	threadId: string,
	file: string,
	description?: string,
): string {
	const chars = contentText(message.content).length;
	const result = message.isError ? "failed" : "succeeded";
	const what = description === undefined ? "" : ` (${description})`;
	return `[output of ${message.toolName}${what} omitted: ${chars} characters, ${result}; node ${node} of thread ${threadId}; full text in ${file}]`;
}

// A placeholder saves only what the output is longer than it, and costs the reader a read when the output
// mattered. An output of at most this many times its placeholder stays as it is at level 2: over the recorded
// runs of the development set that shows 30 to 45% of the outputs (counts, exit codes, one-line results) and
// leaves level 2 no longer than with every output replaced (harness_design.md 3.2).
const SHOWN_AS_IS = 3;

/** Whether level 2 keeps this output as it is, given the placeholder that would stand for it. */
export function keptAtLevelTwo(message: ToolResultMessage, placeholder: string): boolean {
	if (message.content.some((block) => block.type !== "text")) return false;
	return contentText(message.content).length <= SHOWN_AS_IS * placeholder.length;
}

/** A tool output as level 2 and observation masking show it: its placeholder, or itself when that is short. */
export function outputPlaceholder(
	message: ToolResultMessage,
	node: string,
	threadId: string,
	file: string,
	description?: string,
): ToolResultMessage {
	const text = outputPlaceholderText(message, node, threadId, file, description);
	if (keptAtLevelTwo(message, text)) return message;
	return { ...message, content: [{ type: "text", text }] };
}

function withoutThinking(message: AssistantMessage): AssistantMessage {
	if (!message.content.some((block) => block.type === "thinking")) return message;
	return { ...message, content: message.content.filter((block) => block.type !== "thinking") };
}

// Timestamps are not sent to the model; a constant keeps the rendering free of clock reads.
function userText(text: string): UserMessage {
	return { role: "user", content: [{ type: "text", text }], timestamp: 0 };
}
