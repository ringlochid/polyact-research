// The plan checklist as every context is shown it (proposal 3.8). The scheduler writes it; threads read it.

import type { PlanItem } from "../store/data-file.ts";
import type { ProcessView } from "../store/process-view.ts";

const BOXES: Record<PlanItem["status"], string> = { pending: "[ ]", in_progress: "[>]", done: "[x]" };

/** The plan as text: one line per entry, with the scheduler node that last wrote it. */
export function renderPlan(plan: ProcessView["plan"]): string {
	if (!plan || plan.items.length === 0) return "Plan: none";
	const lines = plan.items.map((item) => `${BOXES[item.status]} ${item.text}`);
	return [`Plan (as of ${plan.by}; [>] in progress, [x] done):`, ...lines].join("\n");
}
