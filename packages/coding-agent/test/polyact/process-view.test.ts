import { describe, expect, it } from "vitest";
import { renderLogSegment } from "../../src/core/polyact/render/log.ts";
import { renderStateTable } from "../../src/core/polyact/render/state-table.ts";
import type { DataRecord } from "../../src/core/polyact/store/data-file.ts";
import {
	buildProcessView,
	nextNodeNumber,
	nextSchedulerNumber,
	nextThreadId,
} from "../../src/core/polyact/store/process-view.ts";

const sizes = { level1: 4000, level2: 900, level3: 120 };
const wakeSizes = { level1: 300, level2: 200, level3: 50 };

function answer(node: string, thread: string, text: string): DataRecord {
	return {
		type: "answer",
		node,
		thread,
		outcome: { status: "answered", answer: text },
		parts: [],
		sizes,
		items: [1, 5],
	};
}

// The requests-to-httpx example of proposal 3.11, up to the fourth wake.
const wake1: DataRecord[] = [
	{
		type: "send",
		batch: "b1",
		node: "#1",
		thread: "A",
		delivery: "question",
		text: "Find every way requests is used.",
		title: "Survey the usages",
		opens: { workspace: "main" },
	},
	{
		type: "scheduler_node",
		batch: "b1",
		node: "S1",
		events: [{ type: "user", id: "u1", text: "Move the repository from requests to httpx." }],
		parts: [
			{ kind: "reply", mark: "intent", text: "Survey first, then split the work." },
			{ kind: "action", text: "sent #1 to new thread A: Survey the usages" },
			{ kind: "reply", mark: "answer", text: "Waiting for the survey." },
		],
		sizes: wakeSizes,
	},
	{ type: "commit", batch: "b1" },
];
const wake2: DataRecord[] = [
	answer("#1", "A", "Three kinds of usage: api/, jobs/, tests/."),
	{
		type: "send",
		batch: "b2",
		node: "#2",
		thread: "A",
		delivery: "question",
		text: "Migrate api/.",
		title: "Migrate api/",
	},
	{
		type: "send",
		batch: "b2",
		node: "#3",
		thread: "B",
		delivery: "question",
		text: "Migrate jobs/.",
		title: "Migrate jobs/",
		opens: { workspace: "mig/jobs" },
	},
	{
		type: "scheduler_node",
		batch: "b2",
		node: "S2",
		events: [{ type: "answer", node: "#1", thread: "A" }],
		parts: [{ kind: "reply", mark: "answer", text: "Two threads work in parallel." }],
		sizes: wakeSizes,
	},
	{ type: "commit", batch: "b2" },
];
const wake3: DataRecord[] = [
	answer("#3", "B", "Not finished: retry.py is stuck."),
	answer("#2", "A", "api/ is migrated."),
	{ type: "mark", batch: "b3", node: "#3", reason: "retry.py unresolved; C redoes it" },
	{
		type: "scheduler_node",
		batch: "b3",
		node: "S3",
		events: [
			{ type: "answer", node: "#2", thread: "A" },
			{ type: "answer", node: "#3", thread: "B" },
		],
		parts: [{ kind: "reply", mark: "judgement", text: "#3 is abandoned." }],
		sizes: wakeSizes,
	},
	{ type: "commit", batch: "b3" },
];

describe("process view", () => {
	describe("commit batches", () => {
		it("changes nothing until the batch is committed", () => {
			const view = buildProcessView(wake1.slice(0, 2));
			expect(view.log).toEqual([]);
			expect(view.nodes.size).toBe(0);
			expect(view.threads.size).toBe(0);
			expect(view.uncommitted.get("b1")).toHaveLength(2);
			expect(renderLogSegment(view)).toBe("");
		});

		it("skips a batch that never committed", () => {
			const failed: DataRecord[] = [
				{ type: "send", batch: "bx", node: "#9", thread: "Z", delivery: "question", text: "x", title: "x" },
			];
			const view = buildProcessView([...wake1, ...failed, ...wake2]);
			expect(view.nodes.has("#9")).toBe(false);
			expect(view.log).toEqual(["S1", "#1", "S2"]);
		});

		it("logs the judged answers first and the scheduler's node after them", () => {
			const view = buildProcessView([...wake1, ...wake2, ...wake3]);
			expect(view.log).toEqual(["S1", "#1", "S2", "#2", "#3", "S3"]);
		});
	});

	describe("node status", () => {
		it("moves from running to uncommitted to merged", () => {
			expect(buildProcessView(wake1).nodes.get("#1")).toMatchObject({ status: "running" });
			expect(buildProcessView([...wake1, wake2[0]]).nodes.get("#1")).toMatchObject({ status: "uncommitted" });
			expect(buildProcessView([...wake1, ...wake2]).nodes.get("#1")).toMatchObject({
				status: "merged",
				verdict: { by: "S2", how: "merged" },
			});
		});

		it("records an abandoned answer with its reason", () => {
			const view = buildProcessView([...wake1, ...wake2, ...wake3]);
			expect(view.nodes.get("#3")).toMatchObject({
				status: "abandoned",
				verdict: { by: "S3", how: "abandoned", reason: "retry.py unresolved; C redoes it" },
			});
			expect(view.nodes.get("#2")).toMatchObject({ status: "merged" });
		});

		it("closes the thread of an abandoned answer", () => {
			const view = buildProcessView([...wake1, ...wake2, ...wake3]);
			const abandoned = view.nodes.get("#3");
			if (abandoned?.kind !== "thread") throw new Error("#3 is a thread's node");
			expect(view.threads.get(abandoned.thread)).toMatchObject({ closed: { by: "S3", node: "#3" } });
			expect(view.threads.get("A")?.closed).toBeUndefined();
		});

		it("abandons a merged node by itself and closes its thread", () => {
			const wake4: DataRecord[] = [
				{ type: "mark", batch: "b4", node: "#1", reason: "the survey missed tests/" },
				{
					type: "scheduler_node",
					batch: "b4",
					node: "S4",
					events: [{ type: "user", id: "u2", text: "The survey was wrong." }],
					parts: [{ kind: "action", text: "abandoned #1 and closed thread A: the survey missed tests/" }],
					sizes: wakeSizes,
				},
				{ type: "commit", batch: "b4" },
			];
			const view = buildProcessView([...wake1, ...wake2, ...wake3, ...wake4]);
			expect(view.nodes.get("#1")).toMatchObject({ status: "abandoned", abandoned: { by: "S4" } });
			// The thread's later node stays as it was judged: nothing is abandoned with #1.
			expect(view.nodes.get("#2")).toMatchObject({ status: "merged" });
			expect(view.threads.get("A")).toMatchObject({ closed: { by: "S4", node: "#1" } });
		});
	});

	describe("ids", () => {
		it("never reuses a number or a name, not even one a failed wake took", () => {
			const failed: DataRecord[] = [
				{
					type: "send",
					batch: "bx",
					node: "#4",
					thread: "C",
					delivery: "question",
					text: "x",
					title: "x",
					opens: { workspace: "w" },
				},
			];
			const records = [...wake1, ...wake2, ...failed];
			expect(nextNodeNumber(records)).toBe(5);
			expect(nextThreadId(records)).toBe("D");
			expect(nextSchedulerNumber(records)).toBe(3);
		});

		it("names the 27th thread AA", () => {
			const opens = Array.from(
				{ length: 26 },
				(_, index): DataRecord => ({
					type: "send",
					batch: "b",
					node: `#${index + 1}`,
					thread: "x",
					delivery: "question",
					text: "",
					title: "",
					opens: { workspace: "w" },
				}),
			);
			expect(nextThreadId(opens)).toBe("AA");
		});
	});
});

describe("the user's messages", () => {
	type Wake = Extract<DataRecord, { type: "scheduler_node" }>;
	const wake = (number: number, events: Wake["events"], parts: Wake["parts"]): DataRecord[] => [
		{ type: "scheduler_node", batch: `b${number}`, node: `S${number}`, events, parts, sizes: wakeSizes },
		{ type: "commit", batch: `b${number}` },
	];
	const answered = (records: DataRecord[]): Array<[string, string | undefined]> =>
		buildProcessView(records).userMessages.map((message) => [message.id, message.answeredIn]);

	it("lists each message with the scheduler node that has its words", () => {
		expect(buildProcessView([...wake1, ...wake2]).userMessages).toEqual([
			{ id: "u1", node: "S1", text: "Move the repository from requests to httpx." },
		]);
	});

	it("counts a message as answered by the wake whose reply to the user names it", () => {
		const wake4 = wake(
			4,
			[
				{ type: "user", id: "u2", text: "And the docs?" },
				{ type: "user", id: "u3", text: "Which Python?" },
			],
			[
				// An id nobody has names nothing.
				{ kind: "reply", mark: "to_user", text: "The migration is done, see #2.", answers: ["u1", "u9"] },
				{ kind: "reply", mark: "to_user", text: "Python 3.12.", answers: ["u3"] },
			],
		);
		expect(answered([...wake1, ...wake2, ...wake3, ...wake4])).toEqual([
			["u1", "S4"],
			["u2", undefined],
			["u3", "S4"],
		]);
	});

	it("takes a wake that sent nothing and ended with an unnamed reply to the user as the answer to what woke it", () => {
		const direct = wake(
			2,
			[{ type: "user", id: "u2", text: "How far is it?" }],
			[{ kind: "reply", mark: "to_user", text: "The survey is running." }],
		);
		expect(answered([...wake1, ...direct])).toEqual([
			["u1", undefined],
			["u2", "S2"],
		]);
	});

	it("takes such a wake that leaves no node under way as the answer to every message still open", () => {
		const result = wake(
			2,
			[{ type: "answer", node: "#1", thread: "A" }],
			[{ kind: "reply", mark: "to_user", text: "Done, see #1." }],
		);
		expect(answered([...wake1, wake2[0], ...result])).toEqual([["u1", "S2"]]);
		const second = wake(
			2,
			[{ type: "user", id: "u2", text: "And the docs?" }],
			[{ kind: "reply", mark: "answer", text: "Noted." }],
		);
		const unnamed = wake(
			3,
			[{ type: "answer", node: "#1", thread: "A" }],
			[{ kind: "reply", mark: "to_user", text: "Done, see #1." }],
		);
		// The process comes to rest with this reply: nothing else will answer u1 and u2.
		expect(answered([...wake1, ...second, wake2[0], ...unnamed])).toEqual([
			["u1", "S3"],
			["u2", "S3"],
		]);
	});

	it("takes an unnamed reply about one piece of work as no answer while another is under way", () => {
		// #2 is judged and reported; #3 is still running.
		const partial = wake(
			3,
			[{ type: "answer", node: "#2", thread: "A" }],
			[{ kind: "reply", mark: "to_user", text: "api/ is migrated, see #2." }],
		);
		expect(answered([...wake1, ...wake2, answer("#2", "A", "api/ is migrated."), ...partial])).toEqual([
			["u1", undefined],
		]);
		// An answer that arrived during the wake waits for its verdict: the process is not at rest either.
		const late = [answer("#3", "B", "jobs/ is migrated.")];
		expect(answered([...wake1, ...wake2, answer("#2", "A", "api/ is migrated."), ...late, ...partial])).toEqual([
			["u1", undefined],
		]);
	});

	it("does not take a note to the user as the answer while the wake sends the work out", () => {
		const started: DataRecord[] = [
			wake1[0],
			...wake(
				1,
				[{ type: "user", id: "u1", text: "Move the repository." }],
				[{ kind: "reply", mark: "to_user", text: "Starting on it." }],
			),
		];
		expect(answered(started)).toEqual([["u1", undefined]]);
	});

	it("does not take a reply to the user in the middle of a wake that ends with a note for the threads", () => {
		const noted = wake(
			2,
			[{ type: "user", id: "u2", text: "How far is it?" }],
			[
				{ kind: "reply", mark: "to_user", text: "One moment." },
				{ kind: "reply", mark: "answer", text: "Waiting for #1." },
			],
		);
		expect(answered([...wake1, ...noted])).toEqual([
			["u1", undefined],
			["u2", undefined],
		]);
	});
});

describe("log rendering", () => {
	const records = [...wake1, ...wake2, ...wake3];

	it("shows every committed node at level 3, with the mark of an abandoned one", () => {
		const text = renderLogSegment(buildProcessView(records));
		expect(text).toBe(
			[
				"[S1 · scheduler]\nThe user wrote (u1): Move the repository from requests to httpx.\n[intent] Survey first, then split the work.\n- sent #1 to new thread A: Survey the usages\n[answer] Waiting for the survey.",
				"[#1 · thread A]\nQuestion #1: Find every way requests is used.\nAnswer #1: Three kinds of usage: api/, jobs/, tests/.",
				"[S2 · scheduler]\nThread A answered #1.\n[answer] Two threads work in parallel.",
				"[#2 · thread A]\nQuestion #2: Migrate api/.\nAnswer #2: api/ is migrated.",
				"[#3 · thread B · abandoned: retry.py unresolved; C redoes it]\nQuestion #3: Migrate jobs/.\nAnswer #3: Not finished: retry.py is stuck.",
				"[S3 · scheduler]\nThread A answered #2.\nThread B answered #3.\n[judgement] #3 is abandoned.",
			].join("\n\n"),
		);
	});

	it("shows a reply to the user with the messages it named", () => {
		const reply: DataRecord[] = [
			{
				type: "scheduler_node",
				batch: "b4",
				node: "S4",
				events: [],
				parts: [{ kind: "reply", mark: "to_user", text: "Done, see #2.", answers: ["u1"] }],
				sizes: wakeSizes,
			},
			{ type: "commit", batch: "b4" },
		];
		const text = renderLogSegment(buildProcessView([...records, ...reply]), { after: 6 });
		expect(text).toBe("[S4 · scheduler]\n[to user u1] Done, see #2.");
	});

	it("only appends: an earlier log is a prefix of a later one, also after a node of the log is abandoned", () => {
		const abandon: DataRecord[] = [
			{ type: "mark", batch: "b4", node: "#1", reason: "wrong" },
			{ type: "scheduler_node", batch: "b4", node: "S4", events: [], parts: [], sizes: wakeSizes },
			{ type: "commit", batch: "b4" },
		];
		const before = renderLogSegment(buildProcessView(records));
		const after = renderLogSegment(buildProcessView([...records, ...abandon]));
		expect(after.startsWith(before)).toBe(true);
	});

	it("gives a continuing reader only what was appended, without its own nodes", () => {
		const view = buildProcessView(records);
		const segment = renderLogSegment(view, { after: 3, exceptThread: "A" });
		expect(segment.startsWith("[#3 · thread B · abandoned")).toBe(true);
		expect(segment).not.toContain("Question #2");
		expect(segment).toContain("[S3 · scheduler]");
	});
});

describe("a summary of the log", () => {
	// The wake after the third is asked for a summary of the log and answers with it; a fifth wake follows.
	const summary: DataRecord[] = [
		{
			type: "scheduler_node",
			batch: "b4",
			node: "S4",
			events: [
				{
					type: "log_full",
					tokens: 90_000,
					windowTokens: 250_000,
					nodes: ["S1", "#1", "S2", "#2", "#3", "S3"],
					said: [
						{ id: "u1", node: "S1", text: "Move the repository from requests to httpx.", cut: false },
						{ node: "#2", thread: "A", text: "Keep the timeouts as they a", cut: true },
					],
				},
			],
			parts: [{ kind: "reply", mark: "answer", text: "Goal: httpx everywhere. Done: api/ (#2). Open: jobs/." }],
			sizes: wakeSizes,
		},
		{ type: "commit", batch: "b4" },
	];
	const wake5: DataRecord[] = [
		{
			type: "scheduler_node",
			batch: "b5",
			node: "S5",
			events: [{ type: "user", id: "u2", text: "Go on with jobs/." }],
			parts: [{ kind: "reply", mark: "answer", text: "Nothing to send yet." }],
			sizes: wakeSizes,
		},
		{ type: "commit", batch: "b5" },
	];
	const records = [...wake1, ...wake2, ...wake3, ...summary, ...wake5];

	it("moves the start of the shown log to the summary node and keeps every node in the data", () => {
		const view = buildProcessView(records);
		expect(view.log).toEqual(["S1", "#1", "S2", "#2", "#3", "S3", "S4", "S5"]);
		expect(view.summary).toEqual({ node: "S4", at: 6 });
		expect(view.nodes.get("#1")).toMatchObject({ status: "merged" });
	});

	it("shows the log from the summary node on, with what the user said last word for word", () => {
		expect(renderLogSegment(buildProcessView(records))).toBe(
			[
				[
					"[S4 · scheduler]",
					"The log had grown to 90.0K tokens, 36% of the window. This node's answer is a summary that stands for #1 to #3, S1 to S3 from here on; those nodes are rows marked compacted in the state table, and mount reads them.",
					"The user's last messages, word for word, oldest first:",
					"[u1, S1] Move the repository from requests to httpx.",
					"[#2, said to thread A] Keep the timeouts as they a [cut here; mount #2 for the whole message]",
					"[answer] Goal: httpx everywhere. Done: api/ (#2). Open: jobs/.",
				].join("\n"),
				"[S5 · scheduler]\nThe user wrote (u2): Go on with jobs/.\n[answer] Nothing to send yet.",
			].join("\n\n"),
		);
	});

	it("gives a reader that had seen less than the summary no more than the log shows", () => {
		const view = buildProcessView(records);
		const segment = renderLogSegment(view, { after: 3 });
		expect(segment.startsWith("[S4 · scheduler]")).toBe(true);
		expect(renderLogSegment(view, { after: 7 })).toBe(
			"[S5 · scheduler]\nThe user wrote (u2): Go on with jobs/.\n[answer] Nothing to send yet.",
		);
	});

	it("names the summary in the table's first line and marks the rows it stands for", () => {
		const table = renderStateTable({
			view: buildProcessView(records),
			threads: new Map(),
			pending: [],
			arriving: [],
			logTokens: 3100,
			windowTokens: 250_000,
			files: "worktrees",
			backgroundCommands: [],
			freeWorkspaces: [],
		});
		const lines = table.split("\n");
		expect(lines[0]).toBe(
			"Log: starts with the summary S4, which replaces #1 to #3, S1 to S3 (rows marked compacted; mount them to read them); 2 nodes, 3.1K tokens, 1% of the window",
		);
		expect(lines.slice(4, 12)).toEqual([
			"S1  |  scheduler  |  merged, compacted  |  300  |  200  |  50  |  user message u1",
			"#1  |  A  |  merged, compacted  |  4.0K  |  900  |  120  |  Survey the usages",
			"S2  |  scheduler  |  merged, compacted  |  300  |  200  |  50  |  answer #1",
			"#2  |  A  |  merged, compacted  |  4.0K  |  900  |  120  |  Migrate api/",
			"#3  |  B  |  abandoned, compacted  |  4.0K  |  900  |  120  |  Migrate jobs/",
			"S3  |  scheduler  |  merged, compacted  |  300  |  200  |  50  |  answer #2; answer #3",
			"S4  |  scheduler  |  merged  |  300  |  200  |  50  |  summary of the log up to S3",
			"S5  |  scheduler  |  merged  |  300  |  200  |  50  |  user message u2",
		]);
		// The user's messages keep their rows when the nodes that have them are compacted.
		expect(lines.slice(13, 17)).toEqual([
			"User messages",
			"id  |  node  |  status  |  first line",
			"u1  |  S1  |  not answered  |  Move the repository from requests to httpx.",
			"u2  |  S5  |  not answered  |  Go on with jobs/.",
		]);
	});
});

describe("state table", () => {
	it("lists every node with its status and sizes, and every thread", () => {
		const view = buildProcessView([...wake1, ...wake2, wake3[0]]);
		const table = renderStateTable({
			view,
			threads: new Map([
				[
					"A",
					{
						running: true,
						model: "gpt-5.6-luna",
						windowTokens: 250_000,
						limitTokens: 233_616,
						contextTokens: 50_000,
						held: [
							{ node: "#1", level: 1 },
							{ node: "#2", level: 1 },
						],
						workspace: "main",
						current: {
							node: "#2",
							sizes: { level1: 31_000, level2: 6400 },
							replies: 2,
							calls: 58,
							steered: true,
						},
					},
				],
			]),
			pending: [{ node: "#4", thread: "C", title: "Redo jobs/retry.py" }],
			arriving: [{ id: "u2", text: "  Use 30 seconds for every timeout.\nEverywhere." }],
			logTokens: 9600,
			windowTokens: 250_000,
			files: "worktrees",
			backgroundCommands: [],
			freeWorkspaces: [],
			reader: "A",
		});
		expect(table.split("\n")).toEqual([
			"Log: 3 nodes, 9.6K tokens, 4% of the window",
			"",
			"Nodes",
			"id  |  thread  |  status  |  level 1  |  level 2  |  level 3  |  title",
			"S1  |  scheduler  |  merged  |  300  |  200  |  50  |  user message u1",
			"#1  |  A  |  merged  |  4.0K  |  900  |  120  |  Survey the usages",
			"S2  |  scheduler  |  merged  |  300  |  200  |  50  |  answer #1",
			"#2  |  A  |  running (has steer)  |  31.0K  |  6.4K  |  -  |  Migrate api/",
			"#3  |  B  |  uncommitted  |  4.0K  |  900  |  120  |  Migrate jobs/",
			"#4  |  C  |  pending  |  -  |  -  |  -  |  Redo jobs/retry.py",
			"",
			"User messages",
			"id  |  node  |  status  |  first line",
			"u1  |  S1  |  not answered  |  Move the repository from requests to httpx.",
			"u2  |  -  |  not answered  |  Use 30 seconds for every timeout.",
			"",
			"Threads",
			"name  |  status  |  model / window  |  size / limit  |  nodes held (level)  |  replies / calls  |  workspace",
			"A (you)  |  running  |  gpt-5.6-luna / 250.0K  |  50.0K / 233.6K (21%)  |  #1(1) #2(1)  |  2 / 58  |  main",
			"B  |  not started  |  -  |  -  |  -  |  -  |  mig/jobs",
			"",
			"Workspaces not in use: none",
		]);
	});
});
