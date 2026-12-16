// Commands that outlast the foreground wait of the bash tool (proposal 3.6, harness_design.md 3.8): they go
// on in the background under an id, the thread is told when they end, and the `background` tool reads their
// output, waits for them or kills them. The single agent and every thread have a registry of their own.

import { type Static, Type } from "typebox";
import type { ToolDefinition } from "../../extensions/types.ts";
import type { BackgroundCommand, BashBackground } from "../../tools/bash.ts";

export interface BackgroundSettings {
	/** How long a bash call waits before its command moves to the background. */
	foregroundMs: number;
	/** Seconds after which a command is killed. */
	totalSeconds: number;
}

/** The settings every form runs with. Not decided by the documents; my choice, left to the experiments. */
export const DEFAULT_BACKGROUND_SETTINGS: BackgroundSettings = { foregroundMs: 120_000, totalSeconds: 1200 };

const backgroundSchema = Type.Object({
	id: Type.String({ description: "Id of the background command, for example b1" }),
	action: Type.Union([Type.Literal("output"), Type.Literal("wait"), Type.Literal("kill")], {
		description: "output: what it has printed so far. wait: until it ends or the timeout passes. kill: end it now.",
	}),
	timeout: Type.Optional(Type.Number({ description: "Only for wait: seconds to wait, 60 unless given" })),
});

type BackgroundInput = Static<typeof backgroundSchema>;

interface Job {
	id: string;
	command: BackgroundCommand;
	/** The text the bash call would have returned, once the command has ended. */
	result?: string;
}

// The end of a command is told in a steer or an event; the whole output stays readable with the tool.
const NOTICE_TAIL_CHARS = 2000;

// A killed command ends within moments; this long is waited for it.
const KILL_SECONDS = 10;

/** The background commands of one thread. */
export class BackgroundCommands implements BashBackground {
	readonly foregroundMs: number;
	readonly totalSeconds: number;
	private readonly jobs = new Map<string, Job>();
	private readonly onEnded: (notice: string) => void;

	/** `onEnded` receives the notice of each command that ends in the background. */
	constructor(settings: BackgroundSettings, onEnded: (notice: string) => void) {
		this.foregroundMs = settings.foregroundMs;
		this.totalSeconds = settings.totalSeconds;
		this.onEnded = onEnded;
	}

	/** Take over a command the bash tool stopped waiting for; returns its id. */
	adopt(command: BackgroundCommand): string {
		const job: Job = { id: `b${this.jobs.size + 1}`, command };
		this.jobs.set(job.id, job);
		void command.ended.then((result) => {
			job.result = result;
			const tail = result.length > NOTICE_TAIL_CHARS ? `...${result.slice(-NOTICE_TAIL_CHARS)}` : result;
			this.onEnded(`Background command ${job.id} ended (${firstLine(command.command)}):\n${tail}`);
		});
		return job.id;
	}

	/** One line per command that is still running, for the state table. */
	running(): string[] {
		return [...this.jobs.values()]
			.filter((job) => job.result === undefined)
			.map((job) => `${job.id} (${firstLine(job.command.command)})`);
	}

	/** Kill every command that is still running: the process is stopping. */
	killAll(): void {
		for (const job of this.jobs.values()) if (job.result === undefined) job.command.kill();
	}

	/** The `background` tool: output of, wait for, or kill one of these commands. */
	definition(): ToolDefinition<typeof backgroundSchema, undefined> {
		return {
			name: "background",
			label: "background",
			description:
				"Act on a command the bash tool moved to the background: read its output so far, wait for it to end, or kill it.",
			promptSnippet: "Read the output of a background command, wait for it or kill it",
			parameters: backgroundSchema,
			execute: async (_toolCallId, input: BackgroundInput) => {
				const text = await this.act(input);
				return { content: [{ type: "text" as const, text }], details: undefined };
			},
		};
	}

	private async act(input: BackgroundInput): Promise<string> {
		const job = this.jobs.get(input.id.trim());
		if (!job) {
			const ids = [...this.jobs.keys()].join(", ") || "none";
			throw new Error(`There is no background command "${input.id}". Background commands: ${ids}.`);
		}
		if (input.action === "kill" && job.result === undefined) job.command.kill();
		if (input.action !== "output" && job.result === undefined) {
			// `wait` gives up after its timeout. A wait that reaches the command's time limit stays for the kill,
			// so that it returns the command's end and not "still running" a moment before it.
			const seconds =
				input.action === "kill" ? KILL_SECONDS : Math.min(input.timeout ?? 60, this.totalSeconds + KILL_SECONDS);
			let timer: NodeJS.Timeout | undefined;
			const timedOut = new Promise<void>((resolve) => {
				timer = setTimeout(resolve, seconds * 1000);
			});
			await Promise.race([job.command.ended, timedOut]);
			clearTimeout(timer);
		}
		if (job.result !== undefined) return `${job.id} has ended.\n${job.result}`;
		return `${job.id} is still running. Output so far:\n${job.command.output() || "(no output)"}`;
	}
}

function firstLine(command: string): string {
	const line = command.trim().split("\n", 1)[0];
	return line.length > 60 ? `${line.slice(0, 57)}...` : line;
}
