import { fauxAssistantMessage, fauxText, fauxToolCall } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createProcessFixture, type ProcessFixture, sendNew, toolResults, toolUse } from "./process-fixture.ts";

describe("background commands", () => {
	let fx: ProcessFixture;

	beforeEach(() => {
		fx = createProcessFixture();
	});

	afterEach(() => {
		fx.cleanup();
	});

	const bash = (command: string) => fauxToolCall("bash", { command });
	const background = (id: string, action: string, timeout?: number) =>
		fauxToolCall("background", { id, action, ...(timeout === undefined ? {} : { timeout }) });
	const oneThread = (title: string) => [
		toolUse(fauxText("[intent] One thread."), sendNew("Run the slow command.", title)),
		fauxAssistantMessage("[answer] Sent #1."),
	];

	it("moves a command that outlasts the foreground wait to the background and lets the thread wait for it", async () => {
		fx.script({
			scheduler: [...oneThread("slow command"), fauxAssistantMessage("[to user] Done.")],
			A: [
				toolUse(bash("echo started; sleep 4; echo finished")),
				toolUse(background("b1", "output"), background("b9", "output")),
				toolUse(background("b1", "wait", 30)),
				fauxAssistantMessage("The command finished."),
			],
		});
		// The foreground wait leaves a busy machine time to start the shell and print the first line.
		const process = fx.open({ background: { foregroundMs: 1500, totalSeconds: 60 } });
		process.submit("Run it");
		await process.runUntilIdle();

		const [moved, soFar, unknown, waited] = toolResults(fx.threadItems("A"));
		expect(moved).toContain("started");
		expect(moved).toContain(
			"Still running after 2 seconds. The command continues in the background as b1; you are told when it ends.",
		);
		expect(soFar).toContain("b1 is still running. Output so far:\nstarted");
		expect(unknown).toBe('There is no background command "b9". Background commands: b1.');
		expect(waited).toContain("b1 has ended.\nstarted\nfinished");
		// The end was also told to the thread, which was still in its node.
		const notices = fx.threadItems("A").flatMap((item) => (item.type === "steer" ? [item.text] : []));
		expect(notices).toHaveLength(1);
		expect(notices[0]).toContain("Background command b1 ended (echo started; sleep 4; echo finished):");
	});

	it("tells the scheduler when the command ends after the thread has answered", async () => {
		fx.script({
			scheduler: [
				...oneThread("slow command"),
				fauxAssistantMessage("[answer] #1 left a command running."),
				fauxAssistantMessage("[to user] The command finished."),
			],
			A: [toolUse(bash("sleep 2; echo finished")), fauxAssistantMessage("Started it; it is still running.")],
		});
		const process = fx.open({ background: { foregroundMs: 300, totalSeconds: 60 } });
		process.submit("Run it");
		expect(await process.runUntilIdle()).toEqual({ status: "idle" });

		const stateTable = fx.schedulerItems("S2").find((item) => item.type === "delivered" && item.kind === "table");
		expect(stateTable).toMatchObject({
			text: expect.stringContaining("Background commands still running: A b1 (sleep 2; echo finished)"),
		});
		const question = fx.schedulerItems("S3").find((item) => item.type === "question");
		expect(question).toMatchObject({
			text: expect.stringContaining(
				"A background command of thread A ended:\nBackground command b1 ended (sleep 2; echo finished):\nfinished",
			),
		});
	});

	it("kills a command at the total time limit", async () => {
		fx.script({
			scheduler: [...oneThread("endless command"), fauxAssistantMessage("[to user] It was killed.")],
			A: [
				toolUse(bash("sleep 60")),
				// A wait gives the kill 10 seconds past the limit. On a busy Windows machine killing the shell can take
				// longer; a second wait returns at once when the command has ended by then.
				toolUse(background("b1", "wait", 30)),
				toolUse(background("b1", "wait", 30)),
				fauxAssistantMessage("The command was killed at the limit."),
			],
		});
		const process = fx.open({ background: { foregroundMs: 300, totalSeconds: 2 } });
		process.submit("Run it");
		await process.runUntilIdle();

		expect(toolResults(fx.threadItems("A")).at(-1)).toContain("b1 has ended.\nCommand timed out after 2 seconds");
	});
});
