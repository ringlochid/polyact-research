// Append-only JSON Lines file: the only on-disk format PolyAct's store uses.

import { appendFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { dirname } from "node:path";

/** Append one record as a line, creating the file and its directory when missing. */
export function appendJsonl(path: string, record: object): void {
	mkdirSync(dirname(path), { recursive: true });
	appendFileSync(path, `${JSON.stringify(record)}\n`, "utf8");
}

/** Read every record of a JSON Lines file in order; a missing file reads as empty. */
export function readJsonl<T>(path: string): T[] {
	if (!existsSync(path)) return [];
	const records: T[] = [];
	for (const line of readFileSync(path, "utf8").split("\n")) {
		// A crash can leave a half-written last line; everything before it is intact.
		if (line.trim().length === 0) continue;
		try {
			records.push(JSON.parse(line) as T);
		} catch {
			break;
		}
	}
	return records;
}
