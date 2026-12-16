// events.jsonl: everything that wakes the scheduler, written before it is queued (harness_design.md 3.6).
// An event stays queued until a wake that handled it has committed.

import type { SchedulerEvent } from "./data-file.ts";
import { appendJsonl, readJsonl } from "./jsonl-file.ts";

/** An event with its number, in arrival order. */
export interface NumberedEvent {
	id: number;
	event: SchedulerEvent;
}

type EventRecord =
	| { type: "event"; id: number; at: number; event: SchedulerEvent }
	/** The scheduler node `by` committed with these events as its question. */
	| { type: "handled"; ids: number[]; by: string };

/** The scheduler's queue, kept in memory and on disk. */
export class EventLog {
	readonly path: string;
	private readonly events: NumberedEvent[] = [];
	private readonly handled = new Set<number>();

	constructor(path: string) {
		this.path = path;
		for (const record of readJsonl<EventRecord>(path)) {
			if (record.type === "event") this.events.push({ id: record.id, event: record.event });
			else for (const id of record.ids) this.handled.add(id);
		}
	}

	/** Write an event and queue it. */
	add(event: SchedulerEvent): NumberedEvent {
		const numbered = { id: this.events.length + 1, event };
		appendJsonl(this.path, { type: "event", id: numbered.id, at: Date.now(), event } satisfies EventRecord);
		this.events.push(numbered);
		return numbered;
	}

	/** The id of the next message of the user: u1, u2, ... in the order they arrive. */
	nextUserId(): string {
		return `u${this.events.filter((numbered) => numbered.event.type === "user").length + 1}`;
	}

	/** The events no committed wake has handled yet, oldest first. */
	pending(): NumberedEvent[] {
		return this.events.filter((numbered) => !this.handled.has(numbered.id));
	}

	/** Record that the scheduler node `by` handled these events. */
	markHandled(events: readonly NumberedEvent[], by: string): void {
		const ids = events.map((numbered) => numbered.id);
		appendJsonl(this.path, { type: "handled", ids, by } satisfies EventRecord);
		for (const id of ids) this.handled.add(id);
	}
}
