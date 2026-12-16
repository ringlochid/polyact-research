// Resolves the model, its stream function and the request settings every runner of a process shares
// (harness_design.md 3.4, "model settings").

import type { StreamFn, ThinkingLevel } from "@earendil-works/pi-agent-core";
import type { Api, Model } from "@earendil-works/pi-ai";
import { clampThinkingLevel } from "@earendil-works/pi-ai/compat";
import { DEFAULT_HTTP_IDLE_TIMEOUT_MS } from "../../http-dispatcher.ts";
import { ModelRuntime } from "../../model-runtime.ts";
import type { RequestSettings } from "./runner.ts";

export interface ModelSetupOptions {
	provider: string;
	modelId: string;
	reasoning: ThinkingLevel;
	/** Upper bound of one reply; lowered to the model's own limit when that is smaller. */
	maxOutputTokens: number;
	/** The cache key of the requests made with this setup: one for the threads of a process, one for its scheduler. */
	cacheKey: string;
}

/** What a runner needs to call the model. */
export interface ModelSetup {
	model: Model<Api>;
	streamFn: StreamFn;
	request: RequestSettings;
}

/** Look the model up in pi's catalog and fix the request settings; credentials come from the agent directory. */
export async function setUpModel(options: ModelSetupOptions): Promise<ModelSetup> {
	const runtime = await ModelRuntime.create();
	const model = runtime.getModel(options.provider, options.modelId);
	if (!model) throw new Error(`Unknown model ${options.provider}/${options.modelId}`);
	// An experiment's reasoning effort is a fixed setting; running at a different one silently would spoil the run.
	if (options.reasoning === "off" || clampThinkingLevel(model, options.reasoning) !== options.reasoning) {
		throw new Error(`Model ${model.id} does not support reasoning effort "${options.reasoning}"`);
	}
	return {
		model,
		streamFn: (requestModel, context, requestOptions) => runtime.streamSimple(requestModel, context, requestOptions),
		request: {
			reasoning: options.reasoning,
			maxTokens: Math.min(model.maxTokens, options.maxOutputTokens),
			sessionId: options.cacheKey,
			disableContinuation: true,
			// pi's own default. Without it a call the provider never answers would hold its node until the time limit.
			timeoutMs: DEFAULT_HTTP_IDLE_TIMEOUT_MS,
			...(model.api === "anthropic-messages" ? { onPayload: markSharedLog } : {}),
		},
	};
}

/** A block of an Anthropic request that can carry a cache marker. */
interface MarkableBlock {
	type: string;
	text?: string;
	cache_control?: unknown;
}

/** The parts of an Anthropic request that hold cache markers. */
interface AnthropicRequest {
	system?: MarkableBlock[];
	tools?: MarkableBlock[];
	messages: Array<{ role: string; content: string | MarkableBlock[] }>;
}

// The API allows four cache markers in one request.
const MAX_CACHE_MARKERS = 4;

/**
 * Put a cache marker at the end of the request's first user message (harness_design.md 3.2). Anthropic caches
 * only up to a marked block, and pi marks the system prompt, the last tool and the last message. The first user
 * message of a thread or a wake is the log, which the threads opened beside it and the next wake share: marked,
 * they read it from the cache instead of each writing it again. A request that has no marker of pi's (caching
 * off) or already holds four is left as it is.
 */
export function markSharedLog(payload: unknown): unknown {
	// The hook hands over the provider's own request type as `unknown`; this one is only set for anthropic-messages.
	const request = payload as AnthropicRequest;
	const blocks = [
		...(request.system ?? []),
		...(request.tools ?? []),
		...request.messages.flatMap((message) => (typeof message.content === "string" ? [] : message.content)),
	];
	const markers = blocks.filter((block) => block.cache_control !== undefined);
	if (markers.length === 0 || markers.length >= MAX_CACHE_MARKERS) return payload;
	const index = request.messages.findIndex((message) => message.role === "user");
	if (index === -1 || index === request.messages.length - 1) return payload;
	const first = request.messages[index];
	const cacheControl = markers[0].cache_control;
	if (typeof first.content === "string") {
		first.content = [{ type: "text", text: first.content, cache_control: cacheControl }];
		return payload;
	}
	const last = first.content.at(-1);
	if (last !== undefined && last.cache_control === undefined) last.cache_control = cacheControl;
	return payload;
}
