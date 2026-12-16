import { describe, expect, it } from "vitest";
import {
	type HeldNode,
	type PlannedLevel,
	planCompaction,
} from "../../src/core/polyact/scheduler/thread-compaction.ts";

function node(id: string, level: 1 | 2 | 3, running = false): HeldNode {
	return { id, level, running };
}

// Every node is 10,000 tokens at level 1, 2,000 at level 2 and 500 at level 3; the context holds 50,000 tokens.
const SIZES = { 1: 10_000, 2: 2000, 3: 500 };
const USED = 50_000;

describe("thread compaction plan", () => {
	const nodes = [node("#1", 1), node("#2", 1), node("#3", 1), node("#4", 1), node("#5", 1, true)];
	const asked: Array<1 | 2> = [];
	const sizeAfter = (tier: 1 | 2, changes: readonly PlannedLevel[]): number => {
		asked.push(tier);
		return changes.reduce((after, change) => after - (SIZES[1] - SIZES[change.level]), USED);
	};

	it("takes tier 1 when that is enough: old nodes to level 3, the last three to level 2", () => {
		const plan = planCompaction(nodes, USED, 30_000, sizeAfter);
		expect(plan).toEqual({
			tier: 1,
			changes: [
				{ node: "#1", level: 3 },
				{ node: "#2", level: 2 },
				{ node: "#3", level: 2 },
				{ node: "#4", level: 2 },
			],
			// 50,000 - 9,500 - 3 x 8,000
			after: 16_500,
			enough: true,
		});
	});

	it("takes tier 2 when tier 1 is not enough: the running node to level 2, the rest to level 3", () => {
		const plan = planCompaction(nodes, USED, 10_000, sizeAfter);
		expect(plan.tier).toBe(2);
		expect(plan.changes).toEqual([
			{ node: "#1", level: 3 },
			{ node: "#2", level: 3 },
			{ node: "#3", level: 3 },
			{ node: "#4", level: 3 },
			{ node: "#5", level: 2 },
		]);
		// 50,000 - 4 x 9,500 - 8,000
		expect(plan.after).toBe(4000);
		expect(plan.enough).toBe(true);
	});

	it("says so when even tier 2 is not enough", () => {
		expect(planCompaction(nodes, USED, 3000, sizeAfter)).toMatchObject({ tier: 2, enough: false });
	});

	it("never raises a node that is already lower, and does not size a tier that changes nothing", () => {
		asked.length = 0;
		const lowered = [node("#1", 3), node("#2", 2), node("#3", 1, true)];
		const plan = planCompaction(lowered, USED, 30_000, sizeAfter);
		expect(plan.changes).toEqual([
			{ node: "#2", level: 3 },
			{ node: "#3", level: 2 },
		]);
		expect(asked).toEqual([2]);
	});
});
