"""Which tasks each job solved, side by side: one row per task, one column per job. For reading two forms, two
models or two builds on the same tasks as pairs (experiment_plan.md, section 3: standard A takes the
difference task by task), and for finding the tasks one of them fails every time.

Usage: python3 harbor/task_matrix.py <Harbor job dir> [...] [--differ]
  --differ   only the tasks the jobs do not agree on

A cell is solved/attempts of that task in that job, with a mark behind it when an attempt did not end with
a result of the model's work: t the agent or the tests ran out of time (a result, it counts as not solved),
x an attempt to run again (infra_failures.py; it is not counted), - the job did not have the task.
Under the table: each job's total, and for every two jobs the tasks only the one or only the other solved.
"""

from __future__ import annotations

import json
import re
import sys
from itertools import combinations
from pathlib import Path

from infra_failures import NOT_INFRASTRUCTURE, failure, task_name


def short(task: str) -> str:
    """A task name that fits a column: a SWE-bench Pro name is a repository and two long commit numbers."""
    name = task.split("__")[-1]
    cut = re.match(r"(.+?-[0-9a-f]{8})[0-9a-f]{20,}", name)
    return cut.group(1) if cut else name


def job_cells(job: Path) -> dict[str, dict[str, int]]:
    """Per task of the job: attempts with a result, how many of them solved it, timed out, are to run again."""
    cells: dict[str, dict[str, int]] = {}
    for trial in sorted(path for path in job.iterdir() if path.is_dir() and "__" in path.name):
        cell = cells.setdefault(task_name(trial), {"attempts": 0, "solved": 0, "timed_out": 0, "again": 0})
        if failure(trial) is not None:
            cell["again"] += 1
            continue
        result = json.loads((trial / "result.json").read_text(encoding="utf8"))
        reward = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        cell["attempts"] += 1
        cell["solved"] += 1 if reward is not None and reward >= 1 else 0
        cell["timed_out"] += 1 if (result.get("exception_info") or {}).get("exception_type") in NOT_INFRASTRUCTURE else 0
    return cells


def show(cell: dict[str, int] | None) -> str:
    if cell is None:
        return "-"
    return f"{cell['solved']}/{cell['attempts']}" + ("t" if cell["timed_out"] else "") + ("x" if cell["again"] else "")


def main() -> None:
    jobs = [Path(arg) for arg in sys.argv[1:] if not arg.startswith("--")]
    if not jobs:
        raise SystemExit(__doc__)
    columns = [job_cells(job) for job in jobs]
    tasks = sorted({task for column in columns for task in column})
    width = max(len(job.name) for job in jobs)
    for index, job in enumerate(jobs):
        print(f"{chr(ord('a') + index)}  {job.name}")
    print()
    print(f"{'task':<32}" + "".join(f"{chr(ord('a') + index):>7}" for index in range(len(jobs))))
    for task in tasks:
        row = [show(column.get(task)) for column in columns]
        if "--differ" in sys.argv and len(set(row)) == 1:
            continue
        print(f"{short(task):<32}" + "".join(f"{cell:>7}" for cell in row))
    print()
    for job, column in zip(jobs, columns):
        solved = sum(cell["solved"] for cell in column.values())
        attempts = sum(cell["attempts"] for cell in column.values())
        again = sum(cell["again"] for cell in column.values())
        print(f"{job.name:<{width}}  {solved}/{attempts}" + (f", {again} to run again" if again else ""))
    for (first, a), (second, b) in combinations(zip(jobs, columns), 2):
        # A task counts as solved by a job when every attempt with a result solved it; pairs need both to have one.
        both = [task for task in tasks if a.get(task, {}).get("attempts") and b.get(task, {}).get("attempts")]
        won_a = {task for task in both if a[task]["solved"] == a[task]["attempts"]}
        won_b = {task for task in both if b[task]["solved"] == b[task]["attempts"]}
        only_a = ", ".join(short(task) for task in sorted(won_a - won_b))
        only_b = ", ".join(short(task) for task in sorted(won_b - won_a))
        print(f"\n{first.name} and {second.name}: {len(both)} tasks in both, {len(won_a & won_b)} solved by both")
        print(f"  only {first.name}: {len(won_a - won_b)}  {only_a}")
        print(f"  only {second.name}: {len(won_b - won_a)}  {only_b}")


if __name__ == "__main__":
    main()
