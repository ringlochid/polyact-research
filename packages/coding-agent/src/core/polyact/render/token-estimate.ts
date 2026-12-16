// The one estimate of size used wherever no provider has counted: four characters to a token. A provider
// only counts what was actually sent, so the sizes of levels never sent, of the log and of what reached a
// context since its last model call are all estimated this way.

/** Characters taken for one token. */
export const CHARS_PER_TOKEN = 4;

/** Tokens of `chars` characters, estimated. */
export function tokensOfChars(chars: number): number {
	return Math.ceil(chars / CHARS_PER_TOKEN);
}

/** Tokens of a text, estimated. */
export function estimateTokens(text: string): number {
	return tokensOfChars(text.length);
}

/** A token count as the model is shown it: exact below a thousand, in thousands with one decimal above. */
export function formatTokens(tokens: number): string {
	return tokens < 1000 ? String(tokens) : `${(tokens / 1000).toFixed(1)}K`;
}
