// The QnA judge's model calls, sent through the Codex subscription instead of the API key.
//
// SWE-Atlas QnA grades an answer with a model judge: tests/judge_client.py in every task posts OpenAI chat
// completions to JUDGE_BASE_URL with JUDGE_API_KEY as its bearer token. This server, started on the machine,
// answers those posts. It sends the same system prompt and user message to the same model through pi's
// openai-codex provider, with the subscription's login in PI_CODING_AGENT_DIR, at the reasoning effort the
// judge asks for, and replies in the chat-completions format. When the subscription does not answer after a
// few tries (its allowance used up, a refused login), the request goes unchanged to the API with the key from
// --api-env, so a grading is not lost; every call is logged with the route it took.
//
//   node --import ./packages/coding-agent/src/experimental/source-resolver.ts harbor/judge_forward.ts \
//     --listen <address>:<port> --token-file <file> [--api-env <file>] [--log <file>] [--fallback on|off]
//
// --token-file holds the token the judge must present (the JUDGE_API_KEY the verifier is given). --api-env is a
// file of KEY=VALUE lines with OPENAI_API_KEY, the API route; without it, or with --fallback off, a call the
// subscription cannot answer is answered with an error, which the judge retries. GET /health answers without
// calling a model. Nothing secret is printed or logged.

import { appendFileSync, readFileSync } from "node:fs";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { parseArgs } from "node:util";
import type { Api, AssistantMessage, Context, Model, ModelThinkingLevel } from "@earendil-works/pi-ai";
import { clampThinkingLevel } from "@earendil-works/pi-ai/compat";
import { DEFAULT_HTTP_IDLE_TIMEOUT_MS } from "../packages/coding-agent/src/core/http-dispatcher.ts";
import { ModelRuntime } from "../packages/coding-agent/src/core/model-runtime.ts";

/** A reasoning effort the judge can ask for. */
type Effort = Exclude<ModelThinkingLevel, "off">;

const PROVIDER = "openai-codex";
const API_URL = "https://api.openai.com/v1/chat/completions";
// The judge caps a reply at 64,000 tokens; it sends the cap itself, this is for a request without one.
const DEFAULT_MAX_TOKENS = 64_000;
// Waits before the second and third try on the subscription. A rate limit of a few seconds passes within them;
// an allowance that is used up does not, and the call then goes to the API.
const RETRY_WAITS_MS = [5_000, 20_000];
const EFFORTS: readonly string[] = ["minimal", "low", "medium", "high", "xhigh"];

/** The parts of a chat-completions request the judge sends. */
interface ChatRequest {
	model?: string;
	messages?: Array<{ role?: string; content?: string | Array<{ type?: string; text?: string }> }>;
	reasoning_effort?: string;
	max_completion_tokens?: number;
	max_tokens?: number;
}

/** One line of the call log. */
interface CallRecord {
	time: string;
	route: "subscription" | "api" | "failed";
	model: string;
	effort: string;
	status: number;
	ms: number;
	tries: number;
	input?: number;
	cacheRead?: number;
	output?: number;
	reasoning?: number;
	error?: string;
}

const { values } = parseArgs({
	options: {
		listen: { type: "string", default: "127.0.0.1:18190" },
		"token-file": { type: "string" },
		"api-env": { type: "string" },
		log: { type: "string" },
		fallback: { type: "string", default: "on" },
	},
});
if (!values["token-file"]) throw new Error("--token-file is required");
if (values.fallback !== "on" && values.fallback !== "off") throw new Error('--fallback is "on" or "off"');
const token = readFileSync(values["token-file"], "utf8").trim();
if (token.length < 16) throw new Error("the token in --token-file is shorter than 16 characters");
const apiKey = values["api-env"] && values.fallback === "on" ? readEnvValue(values["api-env"], "OPENAI_API_KEY") : "";
const logPath = values.log;
const [host, portText] = splitListen(values.listen);

const runtime = await ModelRuntime.create();

const server = createServer((request, response) => {
	handle(request, response).catch((error: unknown) => {
		reply(response, 500, { error: { message: `forwarder error: ${String(error).slice(0, 300)}` } });
	});
});
// The judge waits up to 600 seconds for one reply; the server must not close a request before that.
server.requestTimeout = 0;
server.listen(Number(portText), host, () => {
	console.error(`judge_forward listening on ${host}:${portText}, API fallback ${apiKey ? "on" : "off"}`);
});

async function handle(request: IncomingMessage, response: ServerResponse): Promise<void> {
	if (request.method === "GET" && request.url === "/health") {
		reply(response, 200, { ok: true, fallback: apiKey.length > 0 });
		return;
	}
	if (request.method !== "POST" || !request.url?.endsWith("/chat/completions")) {
		reply(response, 404, { error: { message: "only POST .../chat/completions and GET /health are served" } });
		return;
	}
	if (request.headers.authorization !== `Bearer ${token}`) {
		reply(response, 401, { error: { message: "wrong or missing bearer token" } });
		return;
	}
	const raw = await readBody(request);
	// The judge is the only caller and posts JSON; anything else is answered with the error it asked for.
	let body: ChatRequest;
	try {
		body = JSON.parse(raw) as ChatRequest;
	} catch {
		reply(response, 400, { error: { message: "the request body is not JSON" } });
		return;
	}
	const started = Date.now();
	const modelId = (body.model ?? "").replace(/^openai\//, "");
	const effort = body.reasoning_effort ?? "medium";
	const record: CallRecord = { time: new Date().toISOString(), route: "failed", model: modelId, effort, status: 0, ms: 0, tries: 0 };
	try {
		const model = runtime.getModel(PROVIDER, modelId);
		if (!model) {
			finish(response, record, started, 400, { error: { message: `no model ${modelId} on the subscription` } });
			return;
		}
		if (!EFFORTS.includes(effort) || clampThinkingLevel(model, effort as Effort) !== effort) {
			// Worded so that the judge drops the setting only if it is told the value is not supported; that never
			// happens silently here, the call fails instead and the run shows it.
			finish(response, record, started, 400, { error: { message: `reasoning effort ${effort} is not available for ${modelId}` } });
			return;
		}
		const context = toContext(body);
		const maxTokens = Math.min(model.maxTokens, body.max_completion_tokens ?? body.max_tokens ?? DEFAULT_MAX_TOKENS);
		let lastError = "";
		for (let attempt = 0; attempt <= RETRY_WAITS_MS.length; attempt++) {
			if (attempt > 0) await sleep(RETRY_WAITS_MS[attempt - 1]);
			record.tries = attempt + 1;
			const message = await callSubscription(model, context, effort as Effort, maxTokens);
			if (message.stopReason === "stop" || message.stopReason === "length") {
				record.route = "subscription";
				record.input = message.usage.input;
				record.cacheRead = message.usage.cacheRead;
				record.output = message.usage.output;
				record.reasoning = message.usage.reasoning;
				finish(response, record, started, 200, toCompletion(message, modelId));
				return;
			}
			lastError = message.errorMessage ?? message.stopReason;
		}
		record.error = lastError.slice(0, 300);
		if (!apiKey) {
			finish(response, record, started, 502, { error: { message: `subscription call failed: ${record.error}` } });
			return;
		}
		const api = await fetch(API_URL, {
			method: "POST",
			headers: { "content-type": "application/json", authorization: `Bearer ${apiKey}` },
			body: raw,
		});
		const text = await api.text();
		record.route = api.ok ? "api" : "failed";
		if (api.ok) {
			const usage = (JSON.parse(text) as { usage?: { prompt_tokens?: number; completion_tokens?: number } }).usage;
			record.input = usage?.prompt_tokens;
			record.output = usage?.completion_tokens;
		}
		record.status = api.status;
		record.ms = Date.now() - started;
		log(record);
		response.writeHead(api.status, { "content-type": "application/json", "x-judge-route": record.route });
		response.end(text);
	} catch (error) {
		record.error = String(error).slice(0, 300);
		finish(response, record, started, 502, { error: { message: `forwarder error: ${record.error}` } });
	}
}

function callSubscription(model: Model<Api>, context: Context, effort: Effort, maxTokens: number): Promise<AssistantMessage> {
	return runtime.completeSimple(model, context, {
		reasoning: effort,
		maxTokens,
		// The judge's calls share their system prompt; one cache key lets later calls read it from the cache.
		sessionId: "qna-judge",
		disableContinuation: true,
		timeoutMs: DEFAULT_HTTP_IDLE_TIMEOUT_MS,
	});
}

/** The judge sends a system message and a user message; any other turns are kept in order. */
function toContext(body: ChatRequest): Context {
	const system: string[] = [];
	const context: Context = { messages: [] };
	for (const message of body.messages ?? []) {
		const content = message.content;
		const text = typeof content === "string" ? content : (content ?? []).map((part) => part.text ?? "").join("");
		if (message.role === "system" || message.role === "developer") system.push(text);
		else context.messages.push({ role: "user", content: text, timestamp: Date.now() });
	}
	if (system.length > 0) context.systemPrompt = system.join("\n\n");
	return context;
}

function toCompletion(message: AssistantMessage, modelId: string): object {
	const text = message.content.map((block) => (block.type === "text" ? block.text : "")).join("");
	const usage = message.usage;
	return {
		id: `chatcmpl-${message.responseId ?? Date.now().toString(36)}`,
		object: "chat.completion",
		created: Math.floor(message.timestamp / 1000),
		model: message.responseModel ?? modelId,
		choices: [{ index: 0, message: { role: "assistant", content: text }, finish_reason: message.stopReason }],
		usage: {
			prompt_tokens: usage.input + usage.cacheRead + usage.cacheWrite,
			completion_tokens: usage.output,
			total_tokens: usage.totalTokens,
			prompt_tokens_details: { cached_tokens: usage.cacheRead },
			completion_tokens_details: { reasoning_tokens: usage.reasoning ?? 0 },
		},
	};
}

function finish(response: ServerResponse, record: CallRecord, started: number, status: number, payload: object): void {
	record.status = status;
	record.ms = Date.now() - started;
	log(record);
	response.setHeader("x-judge-route", record.route);
	reply(response, status, payload);
}

function reply(response: ServerResponse, status: number, payload: object): void {
	if (response.headersSent) return;
	response.writeHead(status, { "content-type": "application/json" });
	response.end(JSON.stringify(payload));
}

function log(record: CallRecord): void {
	if (logPath) appendFileSync(logPath, `${JSON.stringify(record)}\n`);
}

function readBody(request: IncomingMessage): Promise<string> {
	return new Promise((resolve, reject) => {
		const chunks: Buffer[] = [];
		request.on("data", (chunk: Buffer) => chunks.push(chunk));
		request.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
		request.on("error", reject);
	});
}

/** The value of one KEY=VALUE line of an env file; quotes around the value are removed. */
function readEnvValue(path: string, name: string): string {
	for (const line of readFileSync(path, "utf8").split("\n")) {
		const match = /^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/.exec(line);
		if (match && match[1] === name) return match[2].replace(/^["']|["']$/g, "");
	}
	return "";
}

function splitListen(listen: string): [string, string] {
	const at = listen.lastIndexOf(":");
	if (at <= 0) throw new Error(`--listen is <address>:<port>, got "${listen}"`);
	return [listen.slice(0, at), listen.slice(at + 1)];
}

function sleep(ms: number): Promise<void> {
	return new Promise((resolve) => setTimeout(resolve, ms));
}
