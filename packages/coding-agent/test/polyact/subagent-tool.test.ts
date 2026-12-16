import { contentText } from "@earendil-works/pi-ai";
import { describe, expect, it } from "vitest";
import {
	createSubagentToolDefinition,
	type RunSubagent,
	type SubagentResult,
	WORKER_AGENT,
} from "../../src/core/polyact/tools/subagent-tool.ts";
import { wrapToolDefinitions } from "../../src/core/tools/tool-definition-wrapper.ts";

describe("subagent", () => {
	/** The tasks the tool handed on, in the order they were started. */
	let started: string[];

	function tool(run: (task: string) => SubagentResult | Promise<SubagentResult>) {
		started = [];
		const runner: RunSubagent = async (agent, task) => {
			expect(agent).toBe(WORKER_AGENT);
			started.push(task);
			return run(task);
		};
		return wrapToolDefinitions([createSubagentToolDefinition(runner)])[0];
	}

	const done = (task: string): SubagentResult => ({ status: "completed", output: `did ${task}` });

	it("names its modes and the agent a task can go to, and says what a task has to hold", () => {
		const { description } = tool(done);
		expect(description).toContain(
			"Each subagent starts with a fresh context: the task should contain a highly detailed",
		);
		expect(description).toContain("The subagent is not aware of the user's intent.");
		expect(description).toContain("single (agent + task), parallel (tasks array), chain");
		expect(description).toContain(
			"Agents: worker (General-purpose subagent with full capabilities, isolated context).",
		);
	});

	it("answers a single task with the subagent's last message", async () => {
		const result = await tool(done).execute("call-1", { agent: "worker", task: "A" });
		expect(contentText(result.content)).toBe("did A");
		expect(started).toEqual(["A"]);
	});

	it("fails the call when the single subagent did not complete", async () => {
		const failing = tool(() => ({ status: "failed", reason: "turn_limit", output: "" }));
		await expect(failing.execute("call-1", { agent: "worker", task: "A" })).rejects.toThrow(
			"Agent failed: Error: turn_limit",
		);
	});

	it("names the agents when it is asked for one it does not have", async () => {
		await expect(tool(done).execute("call-1", { agent: "scout", task: "A" })).rejects.toThrow(
			'Unknown agent: "scout". Available agents: "worker".',
		);
		expect(started).toEqual([]);
	});

	it("takes exactly one mode", async () => {
		const both = { agent: "worker", task: "A", tasks: [{ agent: "worker", task: "B" }] };
		await expect(tool(done).execute("call-1", both)).rejects.toThrow("Provide exactly one mode.");
		await expect(tool(done).execute("call-2", {})).rejects.toThrow("Provide exactly one mode.");
	});

	it("runs the parallel tasks of a call all at once and answers with every result, the failed ones too", async () => {
		let running = 0;
		let most = 0;
		const parallel = tool(async (task) => {
			running += 1;
			most = Math.max(most, running);
			await new Promise((resolve) => setTimeout(resolve, 5));
			running -= 1;
			return task === "T3" ? { status: "failed", reason: "boom", output: "half done" } : done(task);
		});
		const tasks = Array.from({ length: 6 }, (_, index) => ({ agent: "worker", task: `T${index + 1}` }));

		const text = contentText((await parallel.execute("call-1", { tasks })).content);

		expect(most).toBe(6);
		expect(text.startsWith("Parallel: 5/6 succeeded\n\n### [worker] completed\n\ndid T1\n\n---\n\n")).toBe(true);
		expect(text).toContain("### [worker] failed\n\nError: boom\n\nAssistant output: half done");
	});

	it("refuses more than 32 parallel tasks", async () => {
		const tasks = Array.from({ length: 33 }, (_, index) => ({ agent: "worker", task: `T${index + 1}` }));
		await expect(tool(done).execute("call-1", { tasks })).rejects.toThrow("Too many parallel tasks (33). Max is 32.");
		expect(started).toEqual([]);
		// A session of ten tasks goes out in one call.
		await tool(done).execute("call-2", { tasks: tasks.slice(0, 10) });
		expect(started).toHaveLength(10);
	});

	it("hands each step of a chain the output of the step before it", async () => {
		const chain = [
			{ agent: "worker", task: "find it" },
			{ agent: "worker", task: "fix: {previous}" },
		];
		const result = await tool(done).execute("call-1", { chain });
		expect(started).toEqual(["find it", "fix: did find it"]);
		expect(contentText(result.content)).toBe("did fix: did find it");
	});

	it("stops a chain at the step that did not complete", async () => {
		const chain = [
			{ agent: "worker", task: "one" },
			{ agent: "worker", task: "two" },
			{ agent: "worker", task: "three" },
		];
		const stopping = tool((task) =>
			task === "two" ? { status: "aborted", reason: "aborted", output: "" } : done(task),
		);
		await expect(stopping.execute("call-1", { chain })).rejects.toThrow("Chain stopped at step 2 (worker)");
		expect(started).toEqual(["one", "two"]);
	});
});
