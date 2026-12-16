"""How the scheduler split and directed each task of a P job, beside what the task came to and, when a job of
the single agent is given, what S made of the same task.

One row per process of a job of single tasks: the result (the reward, and the finer measure where a verifier
gives one), the threads the scheduler opened, how many worked at once, its questions and how many of them went
to a thread that already existed, the nodes it abandoned, its wakes, the largest request of a thread, the
wall time and the cost at list prices. Rows are sorted by the number of threads, so the tasks that were split
stand together. The sums at the end are split by "one thread" and "several threads": whether splitting came
with better results on these tasks is read there, never from a rule that the scheduler should split. A third
sum is over the tasks that got four or more questions: where the scheduler kept sending, and what it cost.

Usage: python3 harbor/split_table.py <P job dir> [<S job dir>]
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from infra_failures import failure, read_result, task_name
from job_table import call_usd, read_jsonl
from process_numbers import process_numbers

# The finer measure beside the reward, by the name each benchmark's verifier gives it.
FINE_MEASURES = ("partial", "rubrics_agg_score")


def trial_rows(job: Path) -> dict[str, dict]:
    """For each task of the job that has a result that counts: its result, wall seconds, cost and process numbers."""
    rows: dict[str, dict] = {}
    for trial in sorted(path.parent for path in job.glob("*/config.json")):
        if failure(trial) is not None:
            continue
        rewards = ((read_result(trial) or {}).get("verifier_result") or {}).get("rewards") or {}
        reward = float(rewards.get("reward") or 0)
        usage = read_jsonl(trial / "agent" / "process" / "usage.jsonl")
        usd = sum(call_usd(row) for row in usage)
        starts = [row["startedAt"] for row in usage]
        ends = [row["startedAt"] + (row.get("durationMs") or 0) for row in usage]
        rows[task_name(trial)] = {
            "reward": reward,
            "fine": float(next((rewards[key] for key in FINE_MEASURES if rewards.get(key) is not None), reward)),
            "wall": (max(ends) - min(starts)) / 1000 if usage else 0.0,
            "usd": usd,
            "largest": max((row["prompt"] for row in usage if row["who"] != "scheduler"), default=0),
            # A number that is zero for a process is absent from its counts.
            "numbers": Counter(process_numbers(trial / "agent" / "process")),
        }
    return rows


def main() -> None:
    p_rows = trial_rows(Path(sys.argv[1]))
    s_rows = trial_rows(Path(sys.argv[2])) if len(sys.argv) > 2 else {}
    print(f"P: {sys.argv[1]}" + (f"   S: {sys.argv[2]}" if s_rows else ""))
    header = "task                                      threads  at once  questions (to an old thread)  abandoned  wakes  largest  wall s    USD   reward  fine"
    print(header + ("  |  S: wall s    USD  largest  reward  fine" if s_rows else ""))
    for task, row in sorted(p_rows.items(), key=lambda item: (item[1]["numbers"]["threads"], item[0])):
        n = row["numbers"]
        line = (
            f"{task[:40]:<40}  {n['threads']:>7}  {n['max_parallel_threads']:>7}  {n['questions']:>9} ({n['questions_to_existing_thread']:>2})"
            f"{'':<15}{n['abandons']:>9}  {n['wakes_committed']:>5}  {row['largest'] / 1000:>6.0f}K  {row['wall']:>6.0f}  {row['usd']:>5.2f}"
            f"   {row['reward']:>5.2f}  {row['fine']:>4.2f}"
        )
        s = s_rows.get(task)
        if s:
            line += f"  |  {s['wall']:>9.0f}  {s['usd']:>5.2f}  {s['largest'] / 1000:>6.0f}K   {s['reward']:>5.2f}  {s['fine']:>4.2f}"
        print(line)
    for label, chosen in (
        ("one thread", [t for t, r in p_rows.items() if r["numbers"]["threads"] <= 1]),
        ("several threads", [t for t, r in p_rows.items() if r["numbers"]["threads"] > 1]),
        # A scheduler that keeps sending after answers that report no success: what that came to.
        ("four or more questions", [t for t, r in p_rows.items() if r["numbers"]["questions"] >= 4]),
    ):
        both = [t for t in chosen if t in s_rows] if s_rows else chosen
        if not both:
            print(f"{label}: no task")
            continue
        total = lambda rows, key: sum(rows[t][key] for t in both)  # noqa: E731
        line = f"{label}: {len(both)} tasks   P reward {total(p_rows, 'reward'):.2f}, fine {total(p_rows, 'fine'):.2f}, wall {total(p_rows, 'wall'):.0f} s, USD {total(p_rows, 'usd'):.2f}"
        if s_rows:
            line += f"   S reward {total(s_rows, 'reward'):.2f}, fine {total(s_rows, 'fine'):.2f}, wall {total(s_rows, 'wall'):.0f} s, USD {total(s_rows, 'usd'):.2f}"
        print(line)


if __name__ == "__main__":
    main()
