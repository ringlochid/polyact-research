"""Compare two sets of jobs on the tasks both have: tasks solved, scores, model calls, cost at list prices, time
and the largest request.

A build is judged by what it solves and what that costs on the same tasks (experiment_plan.md, section 3).
Each side is one or more Harbor jobs: jobs of single tasks (one process per trial) or stitched sessions (one
process for all trials of the job; its calls, cost and time are shared out evenly among its tasks). A task
with several trials on a side counts with their mean, so repeated passes go on one side together. A trial
without a reward that counts (infra_failures.py) is left out, and so is its task when a side has no other
trial of it.

Three measures of the result, because the benchmarks grade differently: `solved` counts a reward of 1; `score`
is the reward itself (a share between 0 and 1 where a benchmark grades so); `fine` is the finer measure a verifier gives
beside a reward of 0 or 1 (DeepSWE's share of tests passed, SWE-Atlas's share of rubric items met), and the
reward where there is none.

Usage: python3 harbor/paired.py <job dir> [...] -- <job dir> [...] [--tasks] [--ci] [--skip <skip list>]
  --tasks   also one line per task
  --ci      also 95% intervals from a paired bootstrap: the tasks are drawn again with replacement, both sides
            of a task together; the tasks of one session are drawn together, because they are not independent
  --skip    leave out on both sides the tasks and sessions a skip list names (harbor/splits/skip_<tier>.txt,
            experiment_plan.md 9.1): a task a block hit in a session leaves it, and the rest of the session stays
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

from infra_failures import failure, read_result, read_skip, session_key, task_name
from job_table import call_usd, read_jsonl

# The finer measure beside the reward, by the name each benchmark's verifier gives it.
FINE_MEASURES = ("partial", "rubrics_agg_score")

BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 20261121


def usage_numbers(rows: list[dict], share: int) -> dict[str, float]:
    """Calls, cost, model seconds, wall seconds and largest request of a process, the first four divided by `share`."""
    # A model without a list price ends the comparison: a cost of nothing would read as a result.
    usd = sum(call_usd(row) for row in rows)
    starts = [row["startedAt"] for row in rows]
    ends = [row["startedAt"] + (row.get("durationMs") or 0) for row in rows]
    return {
        "calls": len(rows) / share,
        "usd": usd / share,
        "seconds": sum(row.get("durationMs") or 0 for row in rows) / 1000 / share,
        "wall": (max(ends) - min(starts)) / 1000 / share if rows else 0.0,
        "largest": float(max((row["prompt"] for row in rows), default=0)),
    }


def trials(jobs: list[Path], skip: tuple[set[str], set[str]]) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """
    For each task: one entry per trial that counts, with its result, calls, cost, time and largest request.
    And for each task the group it is drawn with in the bootstrap: itself, or the tasks of its session.
    """
    by_task: dict[str, list[dict]] = {}
    groups: dict[str, str] = {}
    for job in jobs:
        if (job / "session").is_dir() and session_key(job) in skip[1]:
            continue
        every = sorted(path.parent for path in job.glob("*/config.json"))
        session_usage = job / "session" / "process" / "usage.jsonl"
        session = read_jsonl(session_usage) if session_usage.is_file() else []
        # A session's numbers are shared among all its trials, also those whose own result does not count.
        shared = usage_numbers(session, len(every)) if session else None
        group = "|".join(sorted(task_name(trial) for trial in every)) if session else None
        for trial in every:
            if failure(trial) is not None or task_name(trial) in skip[0]:
                continue
            # A trial that counts may still have no reward: its grading ran out of time, which is a task not solved.
            rewards = ((read_result(trial) or {}).get("verifier_result") or {}).get("rewards") or {}
            reward = float(rewards.get("reward") or 0)
            fine = next((rewards[key] for key in FINE_MEASURES if rewards.get(key) is not None), reward)
            numbers = shared or usage_numbers(read_jsonl(trial / "agent" / "process" / "usage.jsonl"), 1)
            name = task_name(trial)
            by_task.setdefault(name, []).append(
                {"solved": 1.0 if reward == 1 else 0.0, "score": reward, "fine": float(fine), **numbers}
            )
            groups[name] = group or name
    return by_task, groups


def mean(entries: list[dict], key: str) -> float:
    return sum(entry[key] for entry in entries) / len(entries)


def interval(values: list[float]) -> tuple[float, float]:
    """The 2.5th and 97.5th percentile of the bootstrap's values."""
    ordered = sorted(values)
    return ordered[int(0.025 * len(ordered))], ordered[min(len(ordered) - 1, int(0.975 * len(ordered)))]


def bootstrap(left: dict[str, list[dict]], right: dict[str, list[dict]], groups: dict[str, str], both: list[str]) -> None:
    """Print 95% intervals: of right minus left per task for the results, of right over left for the costs."""
    members: dict[str, list[str]] = {}
    for task in both:
        members.setdefault(groups[task], []).append(task)
    names = sorted(members)
    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[task for name in rng.choices(names, k=len(names)) for task in members[name]] for _ in range(BOOTSTRAP_DRAWS)]
    unit = "tasks" if len(names) == len(both) else f"sessions ({len(names)})"
    print(f"95% intervals, {BOOTSTRAP_DRAWS} draws of the {unit}:")
    for key in ("solved", "score", "fine"):
        per_task = {task: mean(right[task], key) - mean(left[task], key) for task in both}
        low, high = interval([sum(per_task[task] for task in draw) / len(draw) for draw in draws])
        print(f"  {key:8} right minus left, per task: {sum(per_task.values()) / len(both):+.3f}  ({low:+.3f} to {high:+.3f})")
    for key in ("calls", "usd", "wall"):
        left_of = {task: mean(left[task], key) for task in both}
        right_of = {task: mean(right[task], key) for task in both}
        if sum(left_of.values()) == 0:
            continue
        ratios = [sum(right_of[t] for t in draw) / max(sum(left_of[t] for t in draw), 1e-9) for draw in draws]
        low, high = interval(ratios)
        print(f"  {key:8} right / left: {sum(right_of.values()) / sum(left_of.values()):.2f}  ({low:.2f} to {high:.2f})")


def main() -> None:
    options = {"--tasks", "--ci"}
    arguments = sys.argv[1:]
    skip = read_skip(None)
    if "--skip" in arguments:
        at = arguments.index("--skip")
        skip = read_skip(Path(arguments[at + 1]))
        del arguments[at : at + 2]
    arguments = [argument for argument in arguments if argument not in options]
    split = arguments.index("--")
    left_jobs = [Path(argument) for argument in arguments[:split]]
    right_jobs = [Path(argument) for argument in arguments[split + 1 :]]
    (left, groups), (right, _) = trials(left_jobs, skip), trials(right_jobs, skip)
    both = sorted(set(left) & set(right))
    print(f"left:  {' '.join(job.name for job in left_jobs)}")
    print(f"right: {' '.join(job.name for job in right_jobs)}")
    print(f"tasks on both sides: {len(both)} (left only {len(set(left) - set(right))}, right only {len(set(right) - set(left))})")
    if "--tasks" in sys.argv:
        for task in both:
            print(
                f"  {task[:48]:48}  score {mean(left[task], 'score'):.2f} | {mean(right[task], 'score'):.2f}"
                f"   fine {mean(left[task], 'fine'):.2f} | {mean(right[task], 'fine'):.2f}"
                f"   calls {mean(left[task], 'calls'):.0f} | {mean(right[task], 'calls'):.0f}"
                f"   USD {mean(left[task], 'usd'):.3f} | {mean(right[task], 'usd'):.3f}"
                f"   wall s {mean(left[task], 'wall'):.0f} | {mean(right[task], 'wall'):.0f}"
                f"   largest {mean(left[task], 'largest') / 1000:.0f}K | {mean(right[task], 'largest') / 1000:.0f}K"
            )
    # Sums over the tasks; the largest request is the mean of the tasks' largest.
    rows = (("solved", ".1f"), ("score", ".2f"), ("fine", ".2f"), ("calls", ".0f"), ("usd", ".2f"), ("seconds", ".0f"), ("wall", ".0f"))
    for key, form in rows:
        left_sum = sum(mean(left[task], key) for task in both)
        right_sum = sum(mean(right[task], key) for task in both)
        ratio = "" if left_sum == 0 else f"   right / left {right_sum / left_sum:.2f}"
        print(f"{key:8} left {format(left_sum, form):>9}   right {format(right_sum, form):>9}{ratio}")
    if both:
        left_peak = sum(mean(left[task], "largest") for task in both) / len(both)
        right_peak = sum(mean(right[task], "largest") for task in both) / len(both)
        print(f"largest  left {left_peak:>9.0f}   right {right_peak:>9.0f}   right / left {right_peak / max(left_peak, 1):.2f}")
    better = sum(1 for task in both if mean(right[task], "solved") > mean(left[task], "solved"))
    worse = sum(1 for task in both if mean(right[task], "solved") < mean(left[task], "solved"))
    print(f"tasks where right solved more: {better}, where left solved more: {worse}")
    if "--ci" in sys.argv and both:
        bootstrap(left, right, groups, both)


if __name__ == "__main__":
    main()
