import { fauxAssistantMessage, fauxText } from "@earendil-works/pi-ai/compat";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { readUsage } from "../../src/core/polyact/store/usage-log.ts";
import { userTexts } from "./helpers.ts";
import { createProcessFixture, type ProcessFixture, sendNew, sendTo, toolResults, toolUse } from "./process-fixture.ts";

describe("PolyAct process: the forms that fix the scheduler's behaviour", () => {
	let fx: ProcessFixture;

	beforeEach(() => {
		fx = createProcessFixture();
	});

	afterEach(() => {
		fx.cleanup();
	});

	const twoQuestions = () => [
		toolUse(fauxText("[intent] Step one."), sendNew("Step one.", "step one")),
		fauxAssistantMessage("[answer] Sent #1."),
		toolUse(
			fauxText("[intent] Step two, same thread."),
			sendTo("A", "Step two.", "step two"),
			sendNew("Step two.", "step two"),
		),
		fauxAssistantMessage("[answer] Sent #2."),
		fauxAssistantMessage("[to user] Both steps are done."),
	];

	describe("T", () => {
		it("starts a new thread from its question alone", async () => {
			let context: string[] = [];
			fx.script({
				scheduler: twoQuestions(),
				A: [fauxAssistantMessage("One done.")],
				B: [
					(seen) => {
						context = userTexts(seen);
						return fauxAssistantMessage("Two done.");
					},
				],
			});
			const process = fx.open({ form: "T" });
			process.submit("Two steps");
			await process.runUntilIdle();

			expect(toolResults(fx.schedulerItems("S2"))[0]).toContain(
				"In this process every question goes to a new thread",
			);
			expect(fx.view().nodes.get("#2")).toMatchObject({ thread: "B", status: "merged" });
			// One message: where the thread works, then the question.
			expect(context).toHaveLength(1);
			expect(context[0].startsWith("You are thread B. Your working directory is")).toBe(true);
			expect(context[0]).not.toContain("Threads\n");
			expect(context[0].endsWith("Question #2 from the scheduler follows.\n\nStep two.")).toBe(true);
			// The scheduler still sees the whole log.
			expect(fx.schedulerItems("S3").some((item) => item.type === "delivered" && item.kind === "log")).toBe(true);
		});
	});

	describe("F", () => {
		it("forwards the user's message to one thread and its answer to the user, without a scheduler model", async () => {
			fx.script({ A: [fauxAssistantMessage("One done."), fauxAssistantMessage("Two done.")] });
			const first = fx.open({ form: "F" });
			first.submit("Step one");
			expect(await first.runUntilIdle()).toEqual({ status: "idle" });
			const second = fx.open({ form: "F" });
			second.submit("Step two");
			expect(await second.runUntilIdle()).toEqual({ status: "idle" });

			expect(fx.toUser).toEqual(["One done.", "Two done."]);
			expect(fx.view().log).toEqual(["S1", "#1", "S2", "S3", "#2", "S4"]);
			expect(fx.view().nodes.get("#2")).toMatchObject({ thread: "A", question: "Step two" });
			expect(readUsage(fx.test.dir.usage).map((row) => row.who)).toEqual(["A", "A"]);
			expect(fx.view().nodes.get("S2")).toMatchObject({
				parts: [{ kind: "reply", mark: "to_user", text: "The answer is #1.", answers: ["u1"] }],
			});
			expect(fx.view().userMessages).toEqual([
				{ id: "u1", node: "S1", text: "Step one", answeredIn: "S2" },
				{ id: "u2", node: "S3", text: "Step two", answeredIn: "S4" },
			]);
		});

		it("holds a message that arrives while the thread is at work and gives it as the next question", async () => {
			fx.script({ A: [fauxAssistantMessage("One done."), fauxAssistantMessage("Two done.")] });
			const process = fx.open({ form: "F" });
			process.submit("Step one");
			process.submit("Step two");
			expect(await process.runUntilIdle()).toEqual({ status: "idle" });

			expect(fx.toUser).toEqual(["One done.", "Two done."]);
			expect(fx.view().nodes.get("#1")).toMatchObject({ thread: "A", question: "Step one" });
			expect(fx.view().nodes.get("#2")).toMatchObject({ thread: "A", question: "Step two" });
			const steers = fx.threadItems("A").filter((item) => item.type === "steer");
			expect(steers).toEqual([]);
		});
	});
});
