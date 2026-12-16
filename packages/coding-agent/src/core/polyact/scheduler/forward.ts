// Form F: the scheduler fixed to forwarding (experiment_plan.md, section 2). No model is called for it: the
// user's message goes to the one thread as it is, and the thread's answer goes to the user as it is. What is
// left of PolyAct is the wrapping (shared prompt, log, state table), which is what F is there to check.
// A message that arrives while the thread is at work is not among a wake's events: the process holds it back
// until the node has ended, so that it becomes the next question, as it does for the single agent.

import { schedulerNodeSizes } from "../render/node-summary.ts";
import type { DataRecord, SchedulerEvent, SchedulerPart, SendRecord } from "../store/data-file.ts";
import { nextNodeNumber, nextThreadId, type ProcessView, SHARED_WORKSPACE } from "../store/process-view.ts";

export interface ForwardInput {
	/** The scheduler node, and the batch its records are committed under. */
	node: string;
	batch: string;
	events: readonly SchedulerEvent[];
	records: readonly DataRecord[];
	view: ProcessView;
}

/** A forwarding wake: the records to append (the commit last), and what to show the user. */
export interface Forwarded {
	records: DataRecord[];
	toUser: string[];
}

/** Turn the events of one wake into what a forwarding scheduler does with them. */
export function forwardEvents(input: ForwardInput): Forwarded {
	const { node, batch, events, view } = input;
	const sends: SendRecord[] = [];
	const parts: SchedulerPart[] = [];
	const toUser: string[] = [];
	let thread = view.threads.keys().next().value;
	// The one thread takes the user's messages one at a time, so what it ends is the oldest one still open.
	const open = view.userMessages.find((message) => message.answeredIn === undefined);
	const answers = open === undefined ? {} : { answers: [open.id] };

	for (const event of events) {
		switch (event.type) {
			case "user": {
				const title = event.text.trim().split("\n", 1)[0].slice(0, 80);
				const question = `#${nextNodeNumber(input.records)}`;
				const opens = thread === undefined;
				thread ??= nextThreadId(input.records);
				sends.push({
					type: "send",
					batch,
					node: question,
					thread,
					delivery: "question",
					text: event.text,
					title,
					...(opens ? { opens: { workspace: SHARED_WORKSPACE } } : {}),
				});
				parts.push({ kind: "action", text: `sent ${question} to thread ${thread}: ${title}` });
				break;
			}
			case "answer": {
				const answered = view.nodes.get(event.node);
				const outcome = answered?.kind === "thread" ? answered.answer?.outcome : undefined;
				if (outcome?.status === "answered") toUser.push(outcome.answer);
				parts.push({ kind: "reply", mark: "to_user", text: `The answer is ${event.node}.`, ...answers });
				break;
			}
			case "failed": {
				const text = `Thread ${event.thread} could not continue ${event.node}: ${event.error}`;
				toUser.push(text);
				parts.push({ kind: "reply", mark: "to_user", text, ...answers });
				break;
			}
			case "command_done":
				// A forwarding scheduler has nobody to pass these to; they stay in its node for the record.
				break;
			case "log_full":
				// Never queued in this form: no model is there to write a summary of the log.
				break;
		}
	}
	const own = { id: node, events: [...events], parts };
	return {
		records: [
			...sends,
			// No model was called, so the wake has no file and the node nothing at levels 1 and 2.
			{ type: "scheduler_node", batch, node, events: own.events, parts, sizes: schedulerNodeSizes([], own) },
			{ type: "commit", batch },
		],
		toUser,
	};
}
