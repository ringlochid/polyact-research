"""Scratch: mech.py <label>=<job>[,<job>...] ...: the mechanism and judgement numbers of experiment_plan.md 3.2 per
label (a part and form), summed over its processes (a single task's trial, or a session): processes; conventional
compactions (S, S+sub, S-mask) and the processes that had any; S-mask's masks; P's thread nodes that reached the
line, lowerings of tier 1 and 2, wrap-up reminders, where questions went after a thread was full, log summaries;
questions, those to an existing thread, abandons, scheduler steers, mounts, the most threads at once; S+sub's
subagent calls and subcontexts; nodes failed over the window or at the call cap; failed nodes that were not a
provider block; reads of an image that failed (experiment_plan.md 10). Run from the repository root."""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, "harbor")
from process_numbers import find_processes, process_numbers  # noqa: E402
from provider_block import PROVIDER_BLOCK  # noqa: E402

IMAGE_FAIL = "could not be resized below the inline image size limit"


def image_failures(process: Path) -> int:
    count = 0
    for path in (process / "threads").glob("*.jsonl"):
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            if IMAGE_FAIL in line and '"toolResult"' in line:
                count += line.count(IMAGE_FAIL)
    return count


def failed_not_block(process: Path) -> int:
    count = 0
    for path in (process / "threads").glob("*.jsonl"):
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("type") == "end" and item["outcome"].get("status") == "failed" and PROVIDER_BLOCK not in str(item["outcome"].get("error", "")):
                count += 1
    return count


for arg in sys.argv[1:]:
    label, jobs = arg.split("=", 1)
    processes = [p for job in jobs.split(",") if job for p in find_processes(Path(job))]
    total: Counter = Counter()
    with_any: Counter = Counter()
    most_parallel = peak = 0
    for process in processes:
        n = process_numbers(process)
        n["image_read_failures"] = image_failures(process)
        n["failed_not_block"] = failed_not_block(process)
        n["subcontexts"] = max(0, n.get("threads", 0) - 1) if n.get("calls_thread_subagent") else 0
        for key, value in n.items():
            total[key] += value
            with_any[key] += 1 if value else 0
        most_parallel = max(most_parallel, n.get("max_parallel_threads", 0))
        peak = max(peak, n.get("peak_prompt_thread_max", 0))
    t, w = total, with_any
    print(
        f"{label}: processes {len(processes)}"
        f" | compactions {t['conventional_compactions']} in {w['conventional_compactions']}"
        f" | masks {t['masks_tried']} enough {t['masks_enough']} fallbacks {t['mask_fallbacks']} (nothing new {t['mask_fallbacks_nothing_new']})"
        f" | nodes at line {t['nodes_reaching_limit']} in {w['nodes_reaching_limit']}, tier1 {t['thread_compactions_tier1']} tier2 {t['thread_compactions_tier2']},"
        f" wrap-up {t['wrap_up_reminders']}, after full same/new {t['after_full_to_same_thread']}/{t['after_full_to_new_thread']},"
        f" log summaries {t['events_log_full']} in {w['events_log_full']}"
        f" | questions {t['questions']} to existing {t['questions_to_existing_thread']} abandons {t['abandons']}"
        f" steers {t['steers_from_scheduler']} mounts {t['mounts']} threads {t['threads']} most at once {most_parallel}"
        f" | subagent calls {t['calls_thread_subagent']} subcontexts {t['subcontexts']} in {w['calls_thread_subagent']}"
        f" | over window {t['nodes_failed_over_window']} wakes over window {t['wakes_failed_over_window']} call cap {t['nodes_stopped_turn_limit']}"
        f" | failed not block {t['failed_not_block']} in {w['failed_not_block']}, blocked nodes {t['nodes_blocked_by_provider']}"
        f" | image read failures {t['image_read_failures']} in {w['image_read_failures']}"
        f" | calls {t['model_calls_threads'] + t['model_calls_scheduler']} (scheduler {t['model_calls_scheduler']})"
        f" largest request {peak}"
    )
