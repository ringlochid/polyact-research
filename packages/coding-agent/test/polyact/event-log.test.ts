import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { EventLog } from "../../src/core/polyact/store/event-log.ts";
import { createTestProcess, type TestProcess } from "./helpers.ts";

describe("event log", () => {
	let test: TestProcess;

	beforeEach(() => {
		test = createTestProcess();
	});

	afterEach(() => {
		test.cleanup();
	});

	it("keeps an event queued until a wake has handled it, across restarts", () => {
		const log = new EventLog(test.dir.events);
		const first = log.add({ type: "user", id: log.nextUserId(), text: "one" });
		log.add({ type: "answer", node: "#1", thread: "A" });
		log.markHandled([first], "S1");

		expect(log.pending().map((numbered) => numbered.id)).toEqual([2]);
		const reopened = new EventLog(test.dir.events);
		expect(reopened.pending()).toEqual([{ id: 2, event: { type: "answer", node: "#1", thread: "A" } }]);
		expect(reopened.add({ type: "user", id: reopened.nextUserId(), text: "two" }).id).toBe(3);
	});

	it("numbers the user's messages in the order they arrive, whatever else is queued between them", () => {
		const log = new EventLog(test.dir.events);
		expect(log.nextUserId()).toBe("u1");
		log.add({ type: "user", id: log.nextUserId(), text: "one" });
		log.add({ type: "answer", node: "#1", thread: "A" });
		expect(log.nextUserId()).toBe("u2");
		expect(new EventLog(test.dir.events).nextUserId()).toBe("u2");
	});
});
