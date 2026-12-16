// What the `mount` tool returns (proposal 3.6): nodes of the process at the level a reader asks for. It
// remembers how far each reader has mounted a node, so that mounting a running node again returns only what
// was added since.

import { judgedNodeQa } from "../render/log.ts";
import { renderNodeProcess } from "../render/node-process.ts";
import { summarizeNode } from "../render/node-summary.ts";
import { schedulerNodeText, threadNodeText } from "../render/node-text.ts";
import { CHARS_PER_TOKEN } from "../render/token-estimate.ts";
import type { DataFile } from "../store/data-file.ts";
import type { ProcessDir } from "../store/process-dir.ts";
import { buildProcessView, type ProcessView } from "../store/process-view.ts";
import { ThreadFile, type ThreadItem } from "../store/thread-file.ts";
import type { MountInput } from "../tools/mount-tool.ts";

export interface MountsOptions {
	data: DataFile;
	dir: ProcessDir;
	/** The window one mount is measured against. */
	windowTokens: number;
	/** The items of a thread's file. */
	threadItems: (thread: string) => readonly ThreadItem[];
}

/** One node as a mount returns it, and how far its process was read when the level has one. */
interface Mounted {
	text: string;
	seen?: { key: string; upTo: number };
}

// One mount returns at most this share of the window (24K tokens of 60K); the rest is cut with a note.
const MOUNT_MAX_SHARE = 0.4;

/** The mounts of one process. */
export class Mounts {
	private readonly options: MountsOptions;
	/** For each reader, node and level: the last item a mount has returned. */
	private readonly seen = new Map<string, number>();

	constructor(options: MountsOptions) {
		this.options = options;
	}

	/**
	 * The text of the nodes `input` names, as `reader` (a thread, or a scheduler wake's batch) gets them.
	 * `room` is how many tokens the reader's context can still take: a mount never returns more, so that
	 * reading nodes cannot make a context outgrow its window (proposal 3.3.2).
	 */
	read(reader: string, input: MountInput, room: number): string {
		const view = buildProcessView(this.options.data.records);
		const mounted = input.nodes.map((raw) => {
			const id = /^\d+$/.test(raw.trim()) ? `#${raw.trim()}` : raw.trim();
			return this.node(reader, id, input.level, view);
		});
		const text = mounted.map((node) => node.text).join("\n\n");
		const maxTokens = Math.max(0, Math.min(this.options.windowTokens * MOUNT_MAX_SHARE, room));
		const maxChars = Math.floor(maxTokens * CHARS_PER_TOKEN);
		if (text.length <= maxChars) {
			for (const node of mounted) if (node.seen) this.seen.set(node.seen.key, node.seen.upTo);
			return text;
		}
		// A cut mount is not remembered: mounting less afterwards gives each node from its start again.
		return `${text.slice(0, maxChars)}\n[cut here: the mount was ${text.length} characters and ${maxChars} fit. One mount takes at most ${MOUNT_MAX_SHARE * 100}% of the window and no more than your context still has room for. Mount fewer nodes, a lower level, or read single outputs by their placeholder paths.]`;
	}

	private node(reader: string, id: string, level: 1 | 2 | 3, view: ProcessView): Mounted {
		const node = view.nodes.get(id);
		if (!node) {
			return {
				text: `[${id}] There is no such node (a question that was sent and not committed yet cannot be mounted).`,
			};
		}
		// The node a thread is working on is its own context. Mounting it would add a second copy, and after the
		// context was lowered to fit the window it would bring back what was lowered, to be lowered again at once.
		if (node.kind === "thread" && node.thread === reader && !node.answer) {
			return {
				text: `[${id}] This is the node you are working on: your context holds all of it, and mounting it adds nothing. Where one of its tool outputs is shown as a one-line placeholder, read the file the placeholder names to get that one output back.`,
			};
		}
		if (level === 3) {
			if (node.kind === "scheduler") return { text: schedulerNodeText(node) };
			if (node.answer) return { text: threadNodeText(judgedNodeQa(node)) };
			const summary = summarizeNode(this.options.threadItems(node.thread), { id, thread: node.thread });
			return {
				text: threadNodeText({
					id,
					thread: node.thread,
					question: node.question,
					parts: summary.parts,
					latestCall: summary.latestCall,
					note: { state: "running" },
				}),
			};
		}
		const file =
			node.kind === "scheduler"
				? this.schedulerFile(id)
				: { threadId: node.thread, items: this.options.threadItems(node.thread) };
		const key = `${reader}|${id}|${level}`;
		const after = this.seen.get(key);
		const process = renderNodeProcess(file.items, {
			node: id,
			threadId: file.threadId,
			outputs: this.options.dir.outputs,
			level,
			after,
		});
		const owner = node.kind === "scheduler" ? "scheduler" : `thread ${node.thread}`;
		const header = `[${id} · ${owner} · level ${level}${after === undefined ? "" : " · only what was added since your last mount"}]`;
		return {
			text: `${header}\n${process.text.length > 0 ? process.text : "(nothing new)"}`,
			seen: { key, upTo: process.upTo },
		};
	}

	// The process file of a committed scheduler node; its batch names the file.
	private schedulerFile(node: string): ThreadFile {
		const record = this.options.data.records.find((entry) => entry.type === "scheduler_node" && entry.node === node);
		// The view only has scheduler nodes that a scheduler_node record put there.
		if (record?.type !== "scheduler_node") throw new Error(`No scheduler node ${node}`);
		return new ThreadFile(record.batch, this.options.dir.scheduler(record.batch));
	}
}
