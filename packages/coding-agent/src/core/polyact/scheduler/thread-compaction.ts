// What to lower when a thread's context is about to outgrow its window (proposal 3.3.2, case one). The context
// each tier leaves is estimated before anything is lowered, so the tier that fits is computed, not tried.

/** One of a thread's own nodes as its context holds it now. */
export interface HeldNode {
	id: string;
	level: 1 | 2 | 3;
	running: boolean;
}

/** A node to move down, and the level it moves to. */
export interface PlannedLevel {
	node: string;
	level: 2 | 3;
}

/** The levels to apply, and what the context then holds. */
export interface CompactionPlan {
	/** 1: old nodes to level 3, the last few at level 2. 2: the running node to level 2, everything else to level 3. */
	tier: 1 | 2;
	changes: PlannedLevel[];
	/** Tokens the context holds after the changes, estimated. */
	after: number;
	/** False when even tier 2 leaves the context above the target: the thread has to wrap up itself. */
	enough: boolean;
}

// How many of the latest old nodes keep their steps at tier 1. A setting left to the experiments.
const KEPT_AT_LEVEL_2 = 3;

/**
 * Plan the compaction of a thread that holds `used` tokens. `sizeAfter` gives what the context holds after a
 * tier's changes, everything the lowering does included. Tier 1 is taken when it brings the context down to
 * `target`; otherwise tier 2. A tier that changes nothing leaves the context at `used`.
 */
export function planCompaction(
	nodes: readonly HeldNode[],
	used: number,
	target: number,
	sizeAfter: (tier: 1 | 2, changes: readonly PlannedLevel[]) => number,
): CompactionPlan {
	const old = nodes.filter((node) => !node.running);
	const kept = new Set(old.slice(-KEPT_AT_LEVEL_2).map((node) => node.id));
	const tier1 = lowered(old.map((node) => ({ node, level: kept.has(node.id) ? 2 : 3 })));
	const after1 = tier1.length > 0 ? sizeAfter(1, tier1) : used;
	if (after1 <= target) return { tier: 1, changes: tier1, after: after1, enough: true };
	const tier2 = lowered(nodes.map((node) => ({ node, level: node.running ? 2 : 3 })));
	const after2 = tier2.length > 0 ? sizeAfter(2, tier2) : used;
	return { tier: 2, changes: tier2, after: after2, enough: after2 <= target };
}

// A node only moves down.
function lowered(wanted: Array<{ node: HeldNode; level: 2 | 3 }>): PlannedLevel[] {
	return wanted.filter(({ node, level }) => level > node.level).map(({ node, level }) => ({ node: node.id, level }));
}
