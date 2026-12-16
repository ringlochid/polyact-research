import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fauxAssistantMessage, fauxText, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { ThreadItem } from "../../src/core/polyact/store/thread-file.ts";
import { readUsage } from "../../src/core/polyact/store/usage-log.ts";
import type { ScriptStep } from "./helpers.ts";
import {
	createProcessFixture,
	gate,
	type ProcessFixture,
	sendNew,
	sendTo,
	toolResults,
	toolUse,
} from "./process-fixture.ts";

describe("PolyAct process: the other mechanisms", () => {
	let fx: ProcessFixture;

	beforeEach(() => {
		fx = createProcessFixture();
	});

	afterEach(() => {
		fx.cleanup();
	});

	const mount = (nodes: string[], level: 1 | 2 | 3) => fauxToolCall("mount", { nodes, level });
	const write = (path: string, content: string) => fauxToolCall("write", { path, content });

	function delivered(items: readonly ThreadItem[], kind: string): string[] {
		return items.flatMap((item) => (item.type === "delivered" && item.kind === kind ? [item.text] : []));
	}

	describe("the plan", () => {
		it("is written with the wake's commit, kept for the next wake and delivered with a question", async () => {
			const plan = fauxToolCall("plan", {
				items: [
					{ text: "Survey the usages", status: "in_progress" },
					{ text: "Migrate api/", status: "pending" },
				],
			});
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] Two steps; survey first."), plan, sendNew("Survey the usages.", "survey")),
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Surveyed."),
				],
				A: [fauxAssistantMessage("Three usages.")],
			});
			const process = fx.open();
			process.submit("Migrate");
			await process.runUntilIdle();

			const text = "Plan (as of S1; [>] in progress, [x] done):\n[>] Survey the usages\n[ ] Migrate api/";
			expect(delivered(fx.threadItems("A"), "plan")).toEqual([text]);
			expect(delivered(fx.schedulerItems("S1"), "table")[0]).toContain("Plan: none");
			expect(delivered(fx.schedulerItems("S2"), "table")[0]).toContain(text);
			expect(JSON.parse(readFileSync(fx.test.dir.plan, "utf8"))).toMatchObject({ by: "S1", items: [{}, {}] });
			expect(fx.view().nodes.get("S1")).toMatchObject({
				parts: [{ mark: "intent" }, { text: "wrote the plan (2 entries)" }, { kind: "action" }, { mark: "answer" }],
			});
		});
	});

	describe("mount", () => {
		it("gives a thread another thread's node at the level it asks for", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] Write first."), sendNew("Write notes.txt.", "write notes")),
					fauxAssistantMessage("[answer] Sent #1."),
					toolUse(fauxText("[intent] Have it checked."), sendNew("Check #1.", "check notes")),
					fauxAssistantMessage("[answer] Sent #2."),
					fauxAssistantMessage("[to user] Checked."),
				],
				A: [toolUse(fauxText("Writing."), write("notes.txt", "hello")), fauxAssistantMessage("Wrote notes.txt.")],
				B: [toolUse(mount(["#1"], 2)), toolUse(mount(["1", "S1", "#9"], 3)), fauxAssistantMessage("Looks right.")],
			});
			const process = fx.open();
			process.submit("Write and check");
			await process.runUntilIdle();

			const [steps, answers] = toolResults(fx.threadItems("B"));
			const lines = steps.split("\n");
			expect(lines[0]).toBe("[#1 · thread A · level 2]");
			expect(lines[1]).toBe("Question #1: Write notes.txt.");
			expect(lines[2]).toBe("Reply: Writing.");
			expect(lines[3]).toBe('Call write {"path":"notes.txt","content":"hello"}');
			// The write's short result is shown as it is: a placeholder would be longer than it.
			expect(lines[4]).toBe("Output of write (succeeded):");
			expect(lines[5]).toMatch(/notes\.txt/);
			expect(lines.slice(6)).toEqual(["Reply: Wrote notes.txt.", "#1 ended with the last reply as its answer."]);
			expect(answers).toContain(
				"[#1 · thread A]\nQuestion #1: Write notes.txt.\nReply: Writing.\nAnswer #1: Wrote notes.txt.",
			);
			expect(answers).toContain("[S1 · scheduler]\nThe user wrote (u1): Write and check");
			expect(answers).toContain("[#9] There is no such node");
		});

		it("shows the scheduler a running node as far as it has come, and only the additions the second time", async () => {
			const mounted = gate();
			const process = fx.open();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write notes.txt.", "write notes")),
					fauxAssistantMessage("[answer] Sent #1."),
					toolUse(fauxText("[intent] See what A is doing."), mount(["#1"], 1)),
					toolUse(mount(["#1"], 1)),
					() => {
						mounted.open();
						return fauxAssistantMessage("[answer] A is doing fine.");
					},
					fauxAssistantMessage("[to user] Written."),
				],
				A: [
					toolUse(write("notes.txt", "hello")),
					async () => {
						process.submit("How is it going?");
						await mounted.opened;
						return fauxAssistantMessage("Wrote notes.txt.");
					},
				],
			});
			process.submit("Write notes");
			await process.runUntilIdle();

			const [first, second] = toolResults(fx.schedulerItems("S2"));
			expect(first).toContain("[#1 · thread A · level 1]\nQuestion #1: Write notes.txt.");
			expect(first).toContain("Output of write (succeeded):\n");
			expect(first.endsWith("#1 is still running.")).toBe(true);
			expect(second).toBe("[#1 · thread A · level 1 · only what was added since your last mount]\n(nothing new)");
		});
	});

	describe("the scheduler's read", () => {
		it("reaches the files of the process and nothing else", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] Look."), fauxToolCall("read", { path: "system.json" })),
					toolUse(fauxToolCall("read", { path: join(fx.test.dir.root, "..", "elsewhere.txt") })),
					toolUse(fauxToolCall("read", { path: "../elsewhere.txt" })),
					fauxAssistantMessage("[to user] Looked."),
				],
			});
			const process = fx.open();
			process.submit("Look");
			await process.runUntilIdle();

			const results = toolResults(fx.schedulerItems("S1"));
			expect(results[0]).toContain('"role":"system"');
			expect(results[1]).toContain("The scheduler reads only the files of this process");
			expect(results[2]).toContain("The scheduler reads only the files of this process");
		});
	});

	describe("a thread at the window's limit", () => {
		const contexts: string[][] = [];
		const capture = (reply: ReturnType<typeof fauxAssistantMessage>): ScriptStep => {
			return (context) => {
				contexts.push(context.messages.map((message) => JSON.stringify(message.content)));
				return reply;
			};
		};

		beforeEach(() => {
			contexts.length = 0;
		});

		it("lowers its earlier node when the context reaches the limit, and says nothing when that is enough", async () => {
			// 400 lines of 100 characters: about 10,000 tokens of output in the thread's first node.
			writeFileSync(join(fx.cwd, "big.txt"), `${"x".repeat(99)}\n`.repeat(400), "utf8");
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Read big.txt.", "read big.txt")),
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Read."),
					toolUse(fauxText("[intent] The same thread."), sendTo("A", "Say how long it is.", "length of big.txt")),
					fauxAssistantMessage("[answer] Sent #2."),
					fauxAssistantMessage("[to user] 400 lines."),
				],
				A: [
					toolUse(fauxToolCall("read", { path: "big.txt" })),
					fauxAssistantMessage("Read it."),
					capture(fauxAssistantMessage("400 lines.")),
				],
			});
			const first = fx.open();
			first.submit("Read big.txt");
			await first.runUntilIdle();
			first.close();

			// The second run's window puts the thread's context, as its last call counted it, just over the limit.
			const last = readUsage(fx.test.dir.usage)
				.filter((row) => row.who === "A")
				.at(-1);
			if (!last) throw new Error("Thread A made no call");
			const process = fx.open({ windowTokens: last.prompt + last.output + 16_384 - 100 });
			process.submit("How long is it?");
			await process.runUntilIdle();

			const items = fx.threadItems("A");
			expect(items.filter((item) => item.type === "compaction")).toMatchObject([{ tier: 1 }]);
			expect(items.filter((item) => item.type === "level")).toMatchObject([{ node: "#1", level: 2 }]);
			expect(items.some((item) => item.type === "steer" && item.source === "harness")).toBe(false);
			expect(contexts[0].some((text) => text.includes("output of read omitted"))).toBe(true);
			expect(
				contexts[0].some((text) =>
					text.includes(
						"Your context was compacted to fit the window: your earlier nodes are shown shorter now. Mount one of them to see more of it.",
					),
				),
			).toBe(true);
		});

		it("tells the thread to wrap up, once, when lowering is not enough, and lowers nothing after that", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] One thread."), sendNew("Write two files.", "write two files")),
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Unfinished."),
				],
				A: [
					toolUse(write("a.txt", "a")),
					capture(toolUse(write("b.txt", "b"))),
					capture(fauxAssistantMessage("Unfinished: a.txt and b.txt are written, c.txt is not.")),
				],
			});
			// A window one token above pi's reserve: each of the three requests finds the thread over the limit.
			const process = fx.open({ windowTokens: 16_385 });
			process.submit("Write files");
			await process.runUntilIdle();

			// Lowered at the first request, with the reminder; the thread goes on for two more requests, and
			// neither is lowered again: what it wrote since stays in full.
			const items = fx.threadItems("A");
			expect(items.filter((item) => item.type === "compaction")).toMatchObject([{ tier: 2 }]);
			expect(items.filter((item) => item.type === "steer" && item.source === "harness")).toHaveLength(1);
			expect(contexts[0].some((text) => text.includes("Your context window is almost full"))).toBe(true);
			// The running node was lowered, so the thread is pointed to the files of single outputs, not to mount.
			expect(
				contexts[0].some((text) =>
					text.includes(
						"the tool outputs you have had so far in this node are one-line placeholders now, and your earlier nodes are down to question and answer. A placeholder names the file with the full output. Read that file to get one output back",
					),
				),
			).toBe(true);
			expect(contexts[0].some((text) => text.includes("Mount one of them"))).toBe(false);
			expect(contexts[1].some((text) => text.includes("output of write omitted"))).toBe(false);
			expect(fx.view().nodes.get("#1")).toMatchObject({ status: "merged" });
		});
	});

	describe("workspaces", () => {
		function git(dir: string, ...args: string[]): string {
			return execFileSync("git", args, { cwd: dir, encoding: "utf8" }).trim();
		}

		function initRepository(): void {
			git(fx.cwd, "init", "-q");
			writeFileSync(join(fx.cwd, "README.md"), "readme\n", "utf8");
			git(fx.cwd, "add", ".");
			git(fx.cwd, "-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "init");
		}

		it("gives a thread a worktree of its own and lists it while it has unmerged changes", async () => {
			initRepository();
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] In a copy of its own."), sendNew("Write a.txt.", "write a.txt", "new")),
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Written in w1, not merged."),
				],
				A: [toolUse(write("a.txt", "a")), fauxAssistantMessage("Wrote a.txt.")],
			});
			const process = fx.open();
			process.submit("Write a.txt");
			await process.runUntilIdle();

			const system = fx.threadItems("A")[0];
			if (system.type !== "system") throw new Error("The first item must be the system message");
			const send = system.message.toolsAdded?.find((tool) => tool.name === "send");
			expect(JSON.stringify(send?.parameters)).toContain('"workspace"');
			const worktree = join(fx.test.dir.workspaces, "w1");
			expect(existsSync(join(worktree, "a.txt"))).toBe(true);
			expect(existsSync(join(fx.cwd, "a.txt"))).toBe(false);
			expect(git(worktree, "rev-parse", "--abbrev-ref", "HEAD")).toBe("polyact-test-pro/w1");
			expect(toolResults(fx.schedulerItems("S1"))[0]).toBe(
				"Question #1 goes to the new thread A in the new workspace w1, a copy of the files at the shared copy's last commit when this wake ends.",
			);
			const table = delivered(fx.schedulerItems("S2"), "table")[0];
			expect(table).toContain("|  w1 (branch polyact-test-pro/w1)");
			expect(table).toContain("Workspaces not in use: w1 (last used by #1, has unmerged changes)");
			expect(fx.view().nodes.get("#1")).toMatchObject({
				answer: { workspaceCommit: git(fx.cwd, "rev-parse", "HEAD") },
			});
		});

		it("copies what git ignores into a new workspace and leaves uncommitted work in the shared copy", async () => {
			writeFileSync(join(fx.cwd, ".gitignore"), "deps/\n*.out\n", "utf8");
			initRepository();
			mkdirSync(join(fx.cwd, "deps", "lib"), { recursive: true });
			writeFileSync(join(fx.cwd, "deps", "lib", "index.js"), "installed\n", "utf8");
			writeFileSync(join(fx.cwd, "build.out"), "built\n", "utf8");
			writeFileSync(join(fx.cwd, "notes.txt"), "work in progress\n", "utf8");
			const look = "cat deps/lib/index.js build.out README.md; test -e notes.txt || echo no-notes";
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] In a copy of its own."), sendNew("Run the build.", "build", "new")),
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Done."),
				],
				A: [toolUse(fauxToolCall("bash", { command: look })), fauxAssistantMessage("Built.")],
			});
			const process = fx.open();
			process.submit("Run the build");
			await process.runUntilIdle();

			// Read inside the thread's node: an unchanged workspace is removed at the next wake.
			const seen = toolResults(fx.threadItems("A"))[0];
			expect(seen).toContain("installed");
			expect(seen).toContain("built");
			expect(seen).toContain("readme");
			expect(seen).toContain("no-notes");
		});

		it("removes a workspace once its changes are in the shared copy", async () => {
			initRepository();
			const commit = 'git add -A && git -c user.name=t -c user.email=t@example.com commit -q -m "add a.txt"';
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] In a copy of its own."), sendNew("Write a.txt.", "write a.txt", "new")),
					fauxAssistantMessage("[answer] Sent #1."),
					toolUse(fauxText("[intent] Merge it."), sendNew("Merge w1 into main.", "merge w1")),
					fauxAssistantMessage("[answer] Sent #2."),
					fauxAssistantMessage("[to user] Merged."),
				],
				A: [
					toolUse(write("a.txt", "a")),
					toolUse(fauxToolCall("bash", { command: commit })),
					fauxAssistantMessage("Wrote and committed a.txt."),
				],
				B: [
					toolUse(fauxToolCall("bash", { command: "git merge -q --ff-only polyact-test-pro/w1" })),
					fauxAssistantMessage("Merged."),
				],
			});
			const process = fx.open();
			process.submit("Write a.txt and merge it");
			await process.runUntilIdle();

			expect(existsSync(join(fx.cwd, "a.txt"))).toBe(true);
			expect(existsSync(join(fx.test.dir.workspaces, "w1"))).toBe(false);
			expect(delivered(fx.schedulerItems("S3"), "table")[0]).toContain("Workspaces not in use: none");
		});

		it("has only the shared copy without a git repository", async () => {
			fx.script({
				scheduler: [
					toolUse(fauxText("[intent] A copy of its own."), sendNew("Write a.txt.", "write a.txt", "new")),
					toolUse(sendNew("Write a.txt.", "write a.txt")),
					fauxAssistantMessage("[answer] Sent #1."),
					fauxAssistantMessage("[to user] Written."),
				],
				A: [toolUse(write("a.txt", "a")), fauxAssistantMessage("Wrote a.txt.")],
			});
			const process = fx.open();
			process.submit("Write a.txt");
			await process.runUntilIdle();

			expect(toolResults(fx.schedulerItems("S1"))[0]).toContain("The files are not in a git repository");
			expect(existsSync(join(fx.cwd, "a.txt"))).toBe(true);
			expect(delivered(fx.schedulerItems("S1"), "table")[0]).toContain(
				"Workspaces: the files are not in a git repository, so every thread works on the one shared copy.",
			);
		});
	});
});
