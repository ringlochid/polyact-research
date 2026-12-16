import { appendFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { appendJsonl, readJsonl } from "../../src/core/polyact/store/jsonl-file.ts";

describe("JSON Lines file", () => {
	let root: string;

	beforeEach(() => {
		root = mkdtempSync(join(tmpdir(), "polyact-jsonl-"));
	});

	afterEach(() => {
		rmSync(root, { recursive: true, force: true });
	});

	it("reads a missing file as empty", () => {
		expect(readJsonl(join(root, "missing.jsonl"))).toEqual([]);
	});

	it("appends records in order, creating the directory", () => {
		const path = join(root, "nested", "file.jsonl");
		appendJsonl(path, { n: 1, text: "line\nbreak" });
		appendJsonl(path, { n: 2 });
		expect(readJsonl(path)).toEqual([{ n: 1, text: "line\nbreak" }, { n: 2 }]);
	});

	it("stops at a half-written last line", () => {
		const path = join(root, "file.jsonl");
		appendJsonl(path, { n: 1 });
		appendFileSync(path, '{"n": 2, "te', "utf8");
		expect(readJsonl(path)).toEqual([{ n: 1 }]);
	});
});
