// The `polyact` command: hands the user's messages to a process and prints what comes back.
// Running it again on the same process directory continues that process.

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { parseArgs } from "node:util";
import type { AgentEvent, ThinkingLevel } from "@earendil-works/pi-agent-core";
import { cleanupSessionResources } from "@earendil-works/pi-ai";
import { isValidThinkingLevel } from "../../cli/args.ts";
import { DEFAULT_COMPACTION_SETTINGS } from "../compaction/compaction.ts";
import { createLocalBashOperations } from "../tools/bash.ts";
import { openProcess, type Process, type ProcessEnd } from "./application.ts";
import { setUpModel } from "./runtime/model-setup.ts";
import type { RetrySettings } from "./runtime/runner.ts";
import { processDir } from "./store/process-dir.ts";
import { openProcessMeta, type ProcessForm } from "./store/process-meta.ts";
import type { StopReason } from "./store/thread-file.ts";
import { readUsage, totalUsage } from "./store/usage-log.ts";
import { DEFAULT_BACKGROUND_SETTINGS } from "./tools/background-commands.ts";
import { PROGRAM_NAME, refusedProgram, taskProgramUsage } from "./tools/task-program-tool.ts";
import { type ContainerTask, containerEnvironment } from "./workspace/execution-environment.ts";

const USAGE = `Usage: pi polyact --process-dir <dir> [options] <message>

  --process-dir <dir>    Where the process's files live. An existing process is continued.
  --form <form>          P (scheduler and threads), S (single agent), or a scheduler fixed to one behaviour:
                         T (every question to a new thread that starts from its question alone),
                         F (forwards to one thread). Default: P
  --provider <id>        Default: openai-codex
  --model <id>           Default: gpt-6-luna
  --scheduler-model <id> Another model of the same provider for the scheduler. Default: the same model
  --thinking <level>     Default: medium
  --max-output <tokens>  Default: 16384, the room pi's line leaves below the window
  --cwd <dir>            Where the tools work. Default: the current directory
  --workspace-root <dir> Where workspaces beside the shared copy are checked out. Default: <process-dir>/workspaces
  --tasks-file <path>    Work on several tasks, each in a container of its own, instead of --cwd. A JSON list of
                         {"id", "container", "cwd", "user"?}; every call of a work tool then names its task.
  --window <tokens>      The context window every context is held to. Default: 250000
  --max-turns <n>        Model calls allowed for one node. Default: 50000
  --max-minutes <n>      Minutes allowed for the messages together. Default: 120
  --ended-thinking <v>   remove or keep: what happens to a node's thinking once the node has ended. Default: remove
  --todo <v>             on or off: whether the single agent and the threads have a checklist tool of their
                         own. Default: off
  --intermediate-replies <v>  on or off: whether the single agent and the threads are asked to write a
                         short line now and then while they work. Default: on
  --table-changes <v>    all or abandoned: which changes of the state table a thread is shown while it
                         works. Default: all
  --task-programs <programs>  The programs the task provides for whoever works on it, separated by commas: each
                         a name (task-timer), or name:arguments (task-timer:--help) where the arguments
                         make the program print its usage. In forms P and T the scheduler, which runs no command,
                         can run these programs and nothing else. A program given with usage arguments is run
                         with them once, when the process is created, and what it prints stands in the system
                         prompt of every context, in every form alike (not with --tasks-file). Default: none
  --context <v>          compact or mask, form S only: at pi's line the single agent compacts the conventional
                         way, or first shows the tool outputs older than its last 10 model calls as one-line
                         placeholders (observation masking). Default: compact
  --subagent <v>         on or off, form S only: whether the single agent has the subagent tool of pi's example
                         extension. A task it delegates is done in a context of its own with the same work tools.
                         Default: off
  --question-file <path> Read the message from a file instead of the arguments
  --messages-file <path> Several messages instead of one: a JSON list of {"afterSeconds", "text", "thread"?}, each
                         sent that many seconds after the start without waiting for the answers to the earlier ones.
                         With "thread" the message goes straight to that thread, as a steer into the node it is
                         working on; when the thread is not at work it goes to the process like any other`;

// pi's `settings.retry` backoff, but ten tries in a row instead of three: the waits are 2, 4, 8, 16, 32 and then
// 60 seconds, each drawn between half and all of that (the runner), about three to six minutes before a node gives
// up. In the development runs every rate limit, overload and dropped connection that passed did so within about
// two minutes; the ten that used up six tries were threads of one session retrying in step, in the first minutes
// after eight machines started at once. A node that gives up voids its process (experiment_plan.md 9.1).
const RETRY: RetrySettings = { maxRetries: 10, baseDelayMs: 2000, maxAgentDelayMs: 60000 };

// A wake judges, plans and sends; one that needs more calls than this is stuck.
const SCHEDULER_MAX_TURNS = 60;

// One answer is at most the room pi's line leaves (harness_design.md 3.5): a context is made smaller before it
// reaches the window less this reserve, so a request and its answer together stay inside the window, at 60K and at
// 272K alike. The longest answer of the development runs and the 60K pilot was 9,105 tokens, thinking included.
const MAX_OUTPUT = DEFAULT_COMPACTION_SETTINGS.reserveTokens;

// The time limit is the one that counts. This one only stops a node that runs away, and is the same for every
// form: a lower cap per node would give the single agent one node's calls for a whole task and every thread of P as
// many. The most a node took in the development runs was 96 calls, the most a single task 289.
const MAX_TURNS = 50_000;

/** A message of the user and when it is sent, counted from the start of the run. */
interface TimedMessage {
	afterSeconds: number;
	text: string;
	/** The thread the user says it to; the process itself when absent. */
	thread?: string;
}

// Node itself exits with 1 on an uncaught error, so no outcome of ours uses that code.
const EXIT = { done: 0, badArguments: 2, failed: 3, stopped: 4 };

/** Run `pi polyact ...` and return the exit code: 0 done, 2 bad arguments, 3 failed, 4 stopped at a limit or aborted. */
export async function runPolyactCommand(args: string[]): Promise<number> {
	const { values, positionals } = parseArgs({
		args,
		allowPositionals: true,
		options: {
			"process-dir": { type: "string" },
			form: { type: "string", default: "P" },
			provider: { type: "string", default: "openai-codex" },
			model: { type: "string", default: "gpt-6-luna" },
			thinking: { type: "string", default: "medium" },
			"max-output": { type: "string", default: String(MAX_OUTPUT) },
			cwd: { type: "string", default: process.cwd() },
			"workspace-root": { type: "string" },
			"tasks-file": { type: "string" },
			// The experiments measure every form against the same window (experiment_plan.md, section 5).
			window: { type: "string", default: "250000" },
			"max-turns": { type: "string", default: String(MAX_TURNS) },
			"max-minutes": { type: "string", default: "120" },
			"scheduler-model": { type: "string" },
			"ended-thinking": { type: "string", default: "remove" },
			todo: { type: "string", default: "off" },
			"intermediate-replies": { type: "string", default: "on" },
			"table-changes": { type: "string", default: "all" },
			"task-programs": { type: "string", default: "" },
			context: { type: "string", default: "compact" },
			subagent: { type: "string", default: "off" },
			"question-file": { type: "string" },
			"messages-file": { type: "string" },
			help: { type: "boolean", default: false },
		},
	});
	const messages = values["messages-file"]
		? readMessages(values["messages-file"])
		: [
				{
					afterSeconds: 0,
					text: values["question-file"] ? readFileSync(values["question-file"], "utf8") : positionals.join(" "),
				},
			];
	if (values.help || !values["process-dir"] || messages.some((message) => message.text.trim().length === 0)) {
		console.error(USAGE);
		return values.help ? EXIT.done : EXIT.badArguments;
	}
	const form = values.form;
	if (!isForm(form)) throw new Error(`Unknown form "${form}"`);
	if (!isValidThinkingLevel(values.thinking)) throw new Error(`Unknown thinking level "${values.thinking}"`);
	const reasoning: ThinkingLevel = values.thinking;
	const schedulerModel = values["scheduler-model"];
	if (schedulerModel !== undefined && (form === "S" || form === "F")) {
		throw new Error(`Form ${form} has no scheduler that calls a model: --scheduler-model does not apply`);
	}
	const endedThinking = values["ended-thinking"];
	if (endedThinking !== "remove" && endedThinking !== "keep") {
		throw new Error(`Unknown --ended-thinking "${endedThinking}"`);
	}
	const todo = values.todo;
	if (todo !== "on" && todo !== "off") throw new Error(`Unknown --todo "${todo}"`);
	const intermediateReplies = values["intermediate-replies"];
	if (intermediateReplies !== "on" && intermediateReplies !== "off") {
		throw new Error(`Unknown --intermediate-replies "${intermediateReplies}"`);
	}
	const tableChanges = values["table-changes"];
	if (tableChanges !== "abandoned" && tableChanges !== "all") {
		throw new Error(`Unknown --table-changes "${tableChanges}"`);
	}
	// Only a scheduler that judges answers needs a tool to run the task's programs: forms P and T. The single agent
	// and the thread of F work like pi's agent; of the task's programs they are told what every form is told, their
	// usage, and run them with bash.
	const judges = form === "P" || form === "T";
	// An entry is a program's name, or name:arguments where the arguments make the program print its usage.
	const programEntries = values["task-programs"].split(",").flatMap((entry) => (entry.trim() ? [entry.trim()] : []));
	const programs = programEntries.map((entry) => {
		const [name, ...usage] = entry.split(":");
		return { name, usage: usage.join(":").trim() };
	});
	const taskPrograms = programs.map((program) => program.name);
	const badProgram = taskPrograms.find((name) => !PROGRAM_NAME.test(name));
	if (badProgram !== undefined) throw new Error(`--task-programs takes program names, not "${badProgram}"`);
	const usageCommands = programs.flatMap((program) => (program.usage ? [`${program.name} ${program.usage}`] : []));
	const badUsage = usageCommands.find((command) => refusedProgram(taskPrograms, command) !== undefined);
	if (badUsage !== undefined) throw new Error(`--task-programs: usage arguments are plain words, not "${badUsage}"`);
	// Each task of such a process has an environment of its own, and the usage is one text for the whole process.
	if (usageCommands.length > 0 && values["tasks-file"]) {
		throw new Error("--task-programs: a program's usage arguments do not work with --tasks-file");
	}
	const singleContext = values.context;
	if (singleContext !== "compact" && singleContext !== "mask") throw new Error(`Unknown --context "${singleContext}"`);
	if (singleContext === "mask" && form !== "S") throw new Error(`--context mask is for form S, not ${form}`);
	const subagent = values.subagent;
	if (subagent !== "on" && subagent !== "off") throw new Error(`Unknown --subagent "${subagent}"`);
	if (subagent === "on" && form !== "S") throw new Error(`--subagent on is for form S, not ${form}`);

	const dir = processDir(resolve(values["process-dir"]));
	const cwd = resolve(values.cwd);
	// Asked before the process is created: a program that does not take its usage arguments leaves nothing behind.
	const taskProgramUsageText =
		usageCommands.length > 0
			? await taskProgramUsage(dir.programUsage, usageCommands, createLocalBashOperations(), cwd)
			: "";
	const meta = openProcessMeta(dir.meta, {
		form,
		provider: values.provider,
		model: values.model,
		...(schedulerModel === undefined ? {} : { schedulerModel }),
		reasoning,
		endedThinking,
		...(todo === "on" ? { todo } : {}),
		...(intermediateReplies === "on" ? { intermediateReplies } : {}),
		...(form === "S" ? {} : { tableChanges }),
		...(programEntries.length > 0 ? { taskPrograms: programEntries.join(",") } : {}),
		...(singleContext === "mask" ? { context: singleContext } : {}),
		...(subagent === "on" ? { subagent } : {}),
	});
	const modelSetup = await setUpModel({
		provider: meta.provider,
		modelId: meta.model,
		reasoning,
		maxOutputTokens: positiveInteger("--max-output", values["max-output"]),
		cacheKey: meta.id,
	});
	// The scheduler's requests have a cache key of their own. Under one key with the threads, a wake read the log
	// only as far as some early wake had left it, however long the log had grown: with several threads at work the
	// key is busy, and what a wake left in the cache was gone when the next wake came. Under two keys less input
	// misses the cache when tasks are given one by one, and no more for the threads; a key for every thread is
	// worse than one key for all.
	// A thread that was opened alone as the process's first joins the scheduler on its key (process.ts).
	const schedulerCacheKey = `${meta.id}-scheduler`;
	const schedulerModelSetup = await setUpModel({
		provider: meta.provider,
		modelId: schedulerModel ?? meta.model,
		reasoning,
		maxOutputTokens: positiveInteger("--max-output", values["max-output"]),
		cacheKey: schedulerCacheKey,
	});
	const limits = {
		maxTurns: positiveInteger("--max-turns", values["max-turns"]),
		maxDurationMs: positiveInteger("--max-minutes", values["max-minutes"]) * 60_000,
	};
	// In form S a message of the user is a node, so how its nodes ended is how the run ended.
	let nodeFailed = false;
	let nodeStopped = false;
	const polyact = openProcess({
		form,
		dir,
		processId: meta.id,
		files: values["tasks-file"]
			? { kind: "tasks", tasks: readTasks(values["tasks-file"]).map(containerEnvironment) }
			: { kind: "directory", cwd, workspaceRoot: resolve(values["workspace-root"] ?? dir.workspaces) },
		modelSetup,
		schedulerModelSetup,
		retry: RETRY,
		threadLimits: limits,
		schedulerLimits: { maxTurns: SCHEDULER_MAX_TURNS, maxDurationMs: limits.maxDurationMs },
		// The setting, or a model's own window when that is smaller.
		windowTokens: Math.min(
			modelSetup.model.contextWindow,
			schedulerModelSetup.model.contextWindow,
			positiveInteger("--window", values.window),
		),
		endedThinking,
		background: DEFAULT_BACKGROUND_SETTINGS,
		todo,
		intermediateReplies,
		tableChanges,
		// The tool is the scheduler's: a form without one that judges has the programs' usage and nothing else.
		taskPrograms: judges ? taskPrograms : [],
		taskProgramUsage: taskProgramUsageText,
		singleContext,
		subagent,
		onToUser: (text) => console.log(text),
		onProgress: (who, event) => printProgress(who, event),
		onNodeEnded: (thread, node, outcome) => {
			if (outcome.status === "answered") return;
			const how = outcome.status === "failed" ? `failed: ${outcome.error}` : `stopped: ${outcome.reason}`;
			console.error(`[${thread} ${node} ${how}]`);
			if (form !== "S") return;
			if (outcome.status === "failed") nodeFailed = true;
			else nodeStopped = true;
		},
	});

	const callsBefore = readUsage(dir.usage).length;
	// A message for a thread that is not at work goes to the process instead. A scheduler is told whom it was for;
	// the single agent has nobody to pass it on to, so it gets the words alone, as its next message.
	const unclaimed: Unclaimed =
		form === "S"
			? (message) => message.text
			: (message) => `The user wrote this to thread ${message.thread}, which was not at work then:\n${message.text}`;
	const end = await runMessages(polyact, messages, limits.maxDurationMs, unclaimed);
	// Closes the provider connections kept open for the two cache keys; each would hold the exit back for five
	// minutes after the last model call.
	cleanupSessionResources(meta.id);
	cleanupSessionResources(schedulerCacheKey);

	const usage = totalUsage(readUsage(dir.usage).slice(callsBefore));
	console.error(
		`[usage] calls ${usage.calls}, input ${usage.input}, cache read ${usage.cacheRead}, cache write ${usage.cacheWrite}, output ${usage.output}, largest request ${usage.peakPrompt}`,
	);
	switch (end.status) {
		case "idle":
			return nodeFailed ? EXIT.failed : nodeStopped ? EXIT.stopped : EXIT.done;
		case "stopped":
			console.error(`[stopped] ${end.reason}`);
			return nodeFailed ? EXIT.failed : EXIT.stopped;
		case "failed":
			console.error(`[failed] ${end.error}`);
			return EXIT.failed;
	}
}

/**
 * Hand the messages to the process, each when it is due and whatever the process is doing then, and work
 * until nothing is left. The time limit covers the messages together: everything they lead to.
 */
async function runMessages(
	polyact: Process,
	messages: TimedMessage[],
	maxDurationMs: number,
	unclaimed: Unclaimed,
): Promise<ProcessEnd> {
	const stop = (reason: StopReason): void => polyact.stop(reason);
	const interrupt = (): void => stop("aborted");
	process.once("SIGINT", interrupt);
	const timer = setTimeout(() => stop("time_limit"), maxDurationMs);
	let sent = 0;
	const arrivals = messages.map((message) => {
		let cancel = (): void => {};
		const arrived = new Promise<void>((resolve) => {
			const due = setTimeout(() => {
				hand(polyact, message, unclaimed);
				sent += 1;
				resolve();
			}, message.afterSeconds * 1000);
			cancel = () => clearTimeout(due);
		});
		return { arrived, cancel };
	});
	let end: ProcessEnd;
	for (;;) {
		end = await polyact.runUntilIdle();
		// Idle before the next message is due: the process goes on when it arrives.
		if (end.status !== "idle" || sent === messages.length) break;
		await arrivals[sent].arrived;
	}
	for (const arrival of arrivals) arrival.cancel();
	clearTimeout(timer);
	process.off("SIGINT", interrupt);
	polyact.close();
	return end;
}

// A message said to a thread is a steer into the node it is working on (proposal 3.2). A thread that is not
// at work has no node the message could join, so the message goes to the process, in the words `unclaimed` gives.
function hand(polyact: Process, message: TimedMessage, unclaimed: Unclaimed): void {
	if (message.thread === undefined) {
		polyact.submit(message.text);
		return;
	}
	const thread = polyact.threads().find((candidate) => candidate.id === message.thread);
	if (thread?.steer(message.text)) return;
	polyact.submit(unclaimed(message));
}

/** The words a message addressed to a thread that is not at work reaches the process with. */
type Unclaimed = (message: TimedMessage) => string;

function isForm(value: string): value is ProcessForm {
	return ["S", "P", "T", "F"].includes(value);
}

// Both files are written by whoever starts the command; they are checked here, where they enter.
function readMessages(path: string): TimedMessage[] {
	const entries: unknown = JSON.parse(readFileSync(path, "utf8"));
	if (!Array.isArray(entries) || entries.length === 0) throw new Error(`${path}: expected a list of messages`);
	const messages = entries.map((entry: Partial<TimedMessage>, index) => {
		if (typeof entry.text !== "string" || typeof entry.afterSeconds !== "number" || entry.afterSeconds < 0) {
			throw new Error(`${path}: message ${index + 1} needs "afterSeconds" and "text"`);
		}
		const thread = typeof entry.thread === "string" ? { thread: entry.thread } : {};
		return { afterSeconds: entry.afterSeconds, text: entry.text, ...thread };
	});
	return messages.sort((a, b) => a.afterSeconds - b.afterSeconds);
}

function readTasks(path: string): ContainerTask[] {
	const entries: unknown = JSON.parse(readFileSync(path, "utf8"));
	if (!Array.isArray(entries) || entries.length === 0) throw new Error(`${path}: expected a list of tasks`);
	return entries.map((entry: Partial<ContainerTask>, index) => {
		const { id, container, cwd, user } = entry;
		if (typeof id !== "string" || typeof container !== "string" || typeof cwd !== "string") {
			throw new Error(`${path}: task ${index + 1} needs "id", "container" and "cwd"`);
		}
		return { id, container, cwd, ...(typeof user === "string" ? { user } : {}) };
	});
}

function positiveInteger(flag: string, value: string): number {
	const parsed = Number(value);
	if (!Number.isInteger(parsed) || parsed <= 0) throw new Error(`${flag} must be a positive integer, got "${value}"`);
	return parsed;
}

// Progress goes to stderr so that stdout carries only what is said to the user. `who` names the context.
function printProgress(who: string, event: AgentEvent): void {
	if (event.type === "message_end" && event.message.role === "assistant") {
		for (const block of event.message.content) {
			if (block.type === "text" && block.text.trim().length > 0) console.error(`[${who} says] ${block.text}`);
			if (block.type === "toolCall") console.error(`[${who} call] ${block.name} ${JSON.stringify(block.arguments)}`);
		}
	} else if (event.type === "tool_execution_end") {
		console.error(`[${who} ${event.isError ? "error" : "done"}] ${event.toolName}`);
	}
}
