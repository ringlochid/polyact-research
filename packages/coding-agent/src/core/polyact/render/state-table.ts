// The state table: one row per node (its level 4), one row per message of the user and one row per thread,
// computed every time it is shown (proposal 3.7). It records facts only; the data and the runtime are enough
// to compute it again.

import type { NodeSizes, SchedulerEvent } from "../store/data-file.ts";
import type { NodeStatus, ProcessView } from "../store/process-view.ts";
import type { FilesLayout } from "../workspace/workspaces.ts";
import { idRanges } from "./log-summary.ts";
import { formatTokens } from "./token-estimate.ts";

/** What only the running process knows about a thread. */
export interface ThreadRuntime {
	running: boolean;
	/** Minutes since the thread's last model call or tool result, while it runs. */
	quietMinutes?: number;
	model: string;
	windowTokens: number;
	/** Tokens at which its context is made smaller to fit the window: the window less the reserve for replies. */
	limitTokens: number;
	/** Tokens its context holds now. */
	contextTokens: number;
	/** The display level of each node in its context. */
	held: Array<{ node: string; level: 1 | 2 | 3 }>;
	/** The workspace it works in, with its branch when it has one. */
	workspace: string;
	/** The node in progress: sizes so far, how much it has said and done, and whether the user steered it. */
	current?: {
		node: string;
		sizes: Pick<NodeSizes, "level1" | "level2">;
		replies: number;
		calls: number;
		steered: boolean;
	};
}

export interface StateTableInput {
	view: ProcessView;
	threads: ReadonlyMap<string, ThreadRuntime>;
	/** Questions and steers the awake scheduler has sent but not committed. */
	pending: Array<{ node: string; thread: string; title: string }>;
	/** Messages of the user that no committed wake has had among its events yet, oldest first. */
	arriving: Array<{ id: string; text: string }>;
	/** Tokens of the log as shown, and the window it is measured against. */
	logTokens: number;
	windowTokens: number;
	files: FilesLayout;
	/** Commands still running in the background, each with the thread that started it and its id. */
	backgroundCommands: string[];
	/** Workspaces beside the shared one that no running thread is using. */
	freeWorkspaces: Array<{ name: string; lastNode: string; unmerged: boolean }>;
	/** The thread reading the table; its row is marked. */
	reader?: string;
}

const NODE_COLUMNS = ["id", "thread", "status", "level 1", "level 2", "level 3", "title"];

/** Render the table: the log's size, the nodes, the user's messages, the threads and the workspaces. */
export function renderStateTable(input: StateTableInput): string {
	const { view } = input;
	const lines = [logLine(input), "", "Nodes", row(NODE_COLUMNS)];
	const listed = new Set<string>();
	// The entries ahead of the summary the log is shown from are compacted: this row is all a context has of them.
	const shownFrom = view.summary?.at ?? 0;
	view.log.forEach((id, index) => {
		listed.add(id);
		lines.push(nodeRow(input, id, index < shownFrom ? ", compacted" : ""));
	});
	// Nodes not in the log yet: running or waiting for the scheduler's judgement.
	for (const node of view.nodes.values()) {
		if (node.kind === "thread" && !listed.has(node.id)) lines.push(nodeRow(input, node.id, ""));
	}
	for (const send of input.pending) lines.push(row([send.node, send.thread, "pending", "-", "-", "-", send.title]));

	// What the user asked for and what of it has been answered: the scheduler node that has the words, and the
	// one that answered. A message no wake has committed yet has no node.
	lines.push("", "User messages", row(["id", "node", "status", "first line"]));
	for (const message of view.userMessages) {
		const status = message.answeredIn === undefined ? "not answered" : `answered in ${message.answeredIn}`;
		lines.push(row([message.id, message.node, status, firstLine(message.text)]));
	}
	for (const message of input.arriving) lines.push(row([message.id, "-", "not answered", firstLine(message.text)]));

	lines.push(
		"",
		"Threads",
		row(["name", "status", "model / window", "size / limit", "nodes held (level)", "replies / calls", "workspace"]),
	);
	for (const thread of view.threads.values()) lines.push(threadRow(input, thread.id, thread.workspace));

	const free = input.freeWorkspaces.map(
		(workspace) =>
			`${workspace.name} (last used by ${workspace.lastNode}${workspace.unmerged ? ", has unmerged changes" : ""})`,
	);
	lines.push("", WORKSPACES_LINE[input.files](free.length > 0 ? free.join("; ") : "none"));
	if (input.backgroundCommands.length > 0) {
		lines.push(`Background commands still running: ${input.backgroundCommands.join("; ")}`);
	}
	return lines.join("\n");
}

/**
 * Which changes of the state table a thread at work is shown (proposal 3.7): only that a node was abandoned
 * and its thread closed, or every change of a thread node's status. A setting until measured.
 */
export type TableChanges = "abandoned" | "all";

/** What a thread was last shown of the state table. */
export interface TableSeen {
	/** How many records the data held then: with as many now, nothing has changed. */
	records: number;
	/** The status of every thread node. */
	nodes: Map<string, NodeStatus>;
	/** The threads that were closed. */
	closed: Set<string>;
	/** Which quarter of its limit the thread's own context had reached. */
	contextQuarter: number;
}

/** What a thread that is shown the table of `view` now, its context in `contextQuarter`, has seen of it. */
export function tableSeen(view: ProcessView, records: number, contextQuarter: number): TableSeen {
	const seen: TableSeen = { records, nodes: new Map(), closed: new Set(), contextQuarter };
	for (const node of view.nodes.values()) if (node.kind === "thread") seen.nodes.set(node.id, node.status);
	for (const thread of view.threads.values()) if (thread.closed) seen.closed.add(thread.id);
	return seen;
}

/**
 * The rows of thread nodes whose status changed since `seen`, and the threads closed since, for a thread at
 * work that was given the whole table before (proposal 3.7: changes arrive as appended lines). The rows have
 * the table's columns; a node has its sizes once it is answered, and an abandoned node's row carries the
 * reason. Undefined when nothing of what `changes` asks for has changed.
 */
export function renderTableChanges(
	view: ProcessView,
	seen: TableSeen,
	changes: TableChanges,
	reader: string,
): string | undefined {
	const lines = ["State table, changed while you work:", row(NODE_COLUMNS)];
	for (const node of view.nodes.values()) {
		if (node.kind !== "thread" || seen.nodes.get(node.id) === node.status) continue;
		if (changes === "abandoned" && node.status !== "abandoned") continue;
		const reason = node.abandoned?.reason ?? "";
		const status = reason.length > 0 ? `${node.status}: ${reason}` : node.status;
		const sizes = node.answer?.sizes;
		lines.push(
			row([
				node.id,
				node.thread,
				status,
				sizes ? formatTokens(sizes.level1) : "-",
				sizes ? formatTokens(sizes.level2) : "-",
				sizes ? formatTokens(sizes.level3) : "-",
				node.title,
			]),
		);
	}
	const closed = [...view.threads.values()].filter((thread) => thread.closed && !seen.closed.has(thread.id));
	if (closed.length > 0) {
		const names = closed.map((thread) => (thread.id === reader ? `${thread.id} (you)` : thread.id));
		lines.push(`Closed (given no further question): thread ${names.join(", ")}`);
	}
	return lines.length > 2 ? lines.join("\n") : undefined;
}

/** The line that tells a thread at work how large its own context has grown, as its row of the table would. */
export function renderOwnContext(contextTokens: number, limitTokens: number): string {
	const percent = Math.round((contextTokens / limitTokens) * 100);
	return `Your context now: ${formatTokens(contextTokens)} / ${formatTokens(limitTokens)} (${percent}%), the limit at which it is made smaller.`;
}

const WORKSPACES_LINE: Record<FilesLayout, (free: string) => string> = {
	worktrees: (free) => `Workspaces not in use: ${free}`,
	one_copy: () => "Workspaces: the files are not in a git repository, so every thread works on the one shared copy.",
	task_containers: () =>
		"Workspaces: none. Every task has its files in a container of its own, which the tools reach by their `task` parameter; threads that work on the same task share its files.",
};

// The first line: how much of the window the log takes, and where it starts once it has been summarised.
function logLine(input: StateTableInput): string {
	const { view } = input;
	const percent = Math.round((input.logTokens / input.windowTokens) * 100);
	const size = `${formatTokens(input.logTokens)} tokens, ${percent}% of the window`;
	if (!view.summary) return `Log: ${view.log.length} nodes, ${size}`;
	const replaced = idRanges(view.log.slice(0, view.summary.at));
	return `Log: starts with the summary ${view.summary.node}, which replaces ${replaced} (rows marked compacted; mount them to read them); ${view.log.length - view.summary.at} nodes, ${size}`;
}

function nodeRow(input: StateTableInput, id: string, compacted: string): string {
	const node = input.view.nodes.get(id);
	if (!node) throw new Error(`No node ${id}`);
	if (node.kind === "scheduler") {
		const { level1, level2, level3 } = node.sizes;
		return row([
			id,
			"scheduler",
			`merged${compacted}`,
			formatTokens(level1),
			formatTokens(level2),
			formatTokens(level3),
			eventsTitle(node.events),
		]);
	}
	const current = input.threads.get(node.thread)?.current;
	const sizes = node.answer?.sizes ?? (current?.node === id ? current.sizes : undefined);
	const steered = current?.node === id && current.steered ? " (has steer)" : "";
	return row([
		id,
		node.thread,
		node.status + compacted + steered,
		sizes ? formatTokens(sizes.level1) : "-",
		sizes ? formatTokens(sizes.level2) : "-",
		node.answer ? formatTokens(node.answer.sizes.level3) : "-",
		node.title,
	]);
}

// A title is one short line; several events share it.
const TITLE_CHARS = 100;

// A scheduler's node has no title of its own: the events that woke it say what it was about.
function eventsTitle(events: readonly SchedulerEvent[]): string {
	return short(events.map(eventTitle).join("; "));
}

function firstLine(text: string): string {
	return short(text.trim().split("\n", 1)[0]);
}

function short(title: string): string {
	return title.length > TITLE_CHARS ? `${title.slice(0, TITLE_CHARS - 3)}...` : title;
}

function eventTitle(event: SchedulerEvent): string {
	switch (event.type) {
		case "user":
			// The message's first line is in its own row, under "User messages".
			return `user message ${event.id}`;
		case "answer":
			return `answer ${event.node}`;
		case "failed":
			return `${event.node} failed`;
		case "command_done":
			return `command of thread ${event.thread} ended`;
		case "log_full":
			return `summary of the log up to ${event.nodes.at(-1)}`;
	}
}

function threadRow(input: StateTableInput, id: string, workspace: string): string {
	const runtime = input.threads.get(id);
	const name = id === input.reader ? `${id} (you)` : id;
	if (!runtime) return row([name, "not started", "-", "-", "-", "-", workspace]);
	const quiet = runtime.running && runtime.quietMinutes ? `, quiet for ${runtime.quietMinutes} min` : "";
	// Measured against the limit, not the window: at the limit the context is made smaller, and the reserve takes
	// a share of the window that grows as the window shrinks (16K of a 30K window).
	const percent = Math.round((runtime.contextTokens / runtime.limitTokens) * 100);
	// A closed thread ends the node it is in; after that it is given nothing.
	const closed = input.view.threads.get(id)?.closed !== undefined;
	const idle = closed ? "closed" : "idle";
	return row([
		name,
		runtime.running ? `running${quiet}${closed ? ", then closed" : ""}` : idle,
		`${runtime.model} / ${formatTokens(runtime.windowTokens)}`,
		`${formatTokens(runtime.contextTokens)} / ${formatTokens(runtime.limitTokens)} (${percent}%)`,
		runtime.held.map((held) => `${held.node}(${held.level})`).join(" ") || "-",
		runtime.current ? `${runtime.current.replies} / ${runtime.current.calls}` : "-",
		runtime.workspace,
	]);
}

function row(cells: string[]): string {
	return cells.join("  |  ");
}
