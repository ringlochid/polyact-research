"""One row per Harbor job, with what a results table needs: solved tasks, model calls, tokens split into cache
read and uncached input, output, time, and the cost at list prices (experiment_plan.md, section 3, "cost").

Every number comes from the trials' result.json and from usage.jsonl (one row per model call): a single-task
job has one process per trial, a stitched session has one process for the whole job. Per-task numbers are the
job's totals divided by its number of tasks.

Usage: python3 harbor/job_table.py <Harbor job dir> [...] [--markdown]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from infra_failures import read_result
from summarize_job import seconds

# List prices in USD per million tokens (pi's catalog; for provider openai-codex the tier below 272K input). A
# subscription is not billed this way; the column makes runs of different cache shares comparable.
PRICES = {
    "gpt-5.6-luna": {"input": 0.2, "cache_read": 0.02, "output": 1.2},
    "gpt-5.6-terra": {"input": 2.0, "cache_read": 0.2, "output": 12.0},
    "gpt-5.6-sol": {"input": 4.0, "cache_read": 0.4, "output": 20.0},
    "gpt-6-luna": {"input": 0.1, "cache_read": 0.01, "output": 0.5},
    "gpt-6-sol": {"input": 2.0, "cache_read": 0.2, "output": 10.0},
    "gpt-6-astra": {"input": 10.0, "cache_read": 1.0, "output": 50.0},
    "gpt-6.1-terra": {"input": 1.0, "cache_read": 0.05, "output": 5.0},
    "gpt-6.1-sol": {"input": 2.0, "cache_read": 0.1, "output": 10.0},
    "gpt-6.2-sol": {"input": 2.0, "cache_read": 0.1, "output": 10.0},
    "gpt-6.2-astra": {"input": 8.0, "cache_read": 0.4, "output": 40.0},
    # Anthropic bills what a request writes to the cache above plain input.
    "claude-haiku-5-5": {"input": 0.1, "cache_read": 0.01, "cache_write": 0.125, "output": 0.5},
    "claude-sonnet-5-5": {"input": 2.0, "cache_read": 0.1, "cache_write": 2.5, "output": 10.0},
    "claude-opus-5-5": {"input": 4.0, "cache_read": 0.2, "cache_write": 5.0, "output": 20.0},
}


def call_usd(row: dict) -> float | None:
    """What one model call of a usage log costs at list prices; None for a model without a price here."""
    price = PRICES.get(row["model"])
    if price is None:
        return None
    written = row.get("cacheWrite", 0)
    uncached = row["prompt"] - row["cacheRead"] - written
    return (
        uncached * price["input"]
        + row["cacheRead"] * price["cache_read"]
        + written * price.get("cache_write", price["input"])
        + row["output"] * price["output"]
    ) / 1e6

COLUMNS = [
    ("job", "job"),
    ("solved", "solved"),
    ("calls", "calls/task"),
    ("prompt", "input/task"),
    ("cache_read", "cache read/task"),
    ("uncached", "uncached/task"),
    ("cache_share", "cache share"),
    ("output", "output/task"),
    ("usd", "USD/task"),
    ("wall", "wall s"),
    ("model_seconds", "model s/task"),
    ("task_seconds", "s from a task given to its last tool call (mean / max)"),
    ("peak", "largest request"),
    ("later_node_cache", "cache share, first call of a later node"),
]


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            break  # a run that was killed may leave a half-written last line
    return rows


def later_node_cache(rows: list[dict]) -> tuple[int, int]:
    """Cache read and prompt tokens of the first call of every node after a thread's first (scheduler excluded)."""
    seen: dict[str, set[str]] = {}
    read = prompt = 0
    for row in rows:
        if row["who"] == "scheduler" or row.get("summary"):
            continue
        nodes = seen.setdefault(row["who"], set())
        if row["node"] not in nodes:
            if nodes:
                read += row["cacheRead"]
                prompt += row["prompt"]
            nodes.add(row["node"])
    return read, prompt


def task_seconds(session: Path, started_at: int) -> str:
    """For a stitched session: how long each task took from the message that gave it to the last tool call
    that named it. With one message per task a later task is given later, so this is the time a user waits
    for one task, whatever else the session is doing."""
    tasks = [task["id"] for task in json.loads((session / "tasks.json").read_text(encoding="utf8"))]
    messages = json.loads((session / "messages.json").read_text(encoding="utf8"))
    given = {}
    for index, task in enumerate(tasks):
        # One message per task starts with the task's name; otherwise the first message gave them all.
        own = index < len(messages) and messages[index]["text"].startswith(f"This is task {task}.")
        given[task] = messages[index]["afterSeconds"] if own else 0
    last: dict[str, float] = {}
    for path in (session / "process" / "threads").glob("*.jsonl"):
        for item in read_jsonl(path):
            message = item.get("message") or {}
            if item["type"] != "message" or message.get("role") != "assistant":
                continue
            ended = (message["timestamp"] + (message.get("durationMs") or 0) - started_at) / 1000
            for block in message["content"]:
                task = block.get("arguments", {}).get("task") if block["type"] == "toolCall" else None
                if task in given:
                    last[task] = max(last.get(task, 0), ended)
    waits = [last[task] - given[task] for task in tasks if task in last]
    if not waits:
        return "-"
    untouched = len(tasks) - len(waits)
    return f"{sum(waits) / len(waits):.0f} / {max(waits):.0f}" + (f" ({untouched} never touched)" if untouched else "")


def job_row(job: Path) -> dict:
    results = [result for path in sorted(job.glob("*/result.json")) if (result := read_result(path.parent)) is not None]
    rewards = [((result.get("verifier_result") or {}).get("rewards") or {}).get("reward") for result in results]
    solved = f"{sum(1 for reward in rewards if reward == 1)}/{len(results)}"
    session = job / "session" / "process" / "usage.jsonl"
    processes = [session] if session.is_file() else sorted(job.glob("*/agent/process/usage.jsonl"))
    rows = [row for path in processes for row in read_jsonl(path)]
    # The means are per task that ran. A trial whose container never started has no model calls; counting it
    # would make every task of the job look cheaper (seen: six of fifteen, the means were 40% too low).
    tasks = len(results) if session.is_file() else len(processes)
    if not rows or tasks == 0:
        return {"job": job.name, "solved": solved}
    if tasks < len(results):
        solved += f" ({len(results) - tasks} did not run)"

    prompt = sum(row["prompt"] for row in rows)
    cache_read = sum(row["cacheRead"] for row in rows)
    output = sum(row["output"] for row in rows)
    # Priced call by call: a process may mix two models.
    costs = [call_usd(row) for row in rows]
    usd = None if None in costs else sum(costs)
    if session.is_file():
        # One process for all tasks: from its first model call to the end of its last.
        wall = (max(row["startedAt"] + (row.get("durationMs") or 0) for row in rows) - min(row["startedAt"] for row in rows)) / 1000
        wall_text = f"{wall:.0f} (session)"
        per_task = task_seconds(job / "session", min(row["startedAt"] for row in rows))
    else:
        per_task = "-"
        spans = [span for result in results if (span := seconds(result.get("agent_execution"))) is not None]
        wall_text = f"{sum(spans) / len(spans):.0f} (per task)" if spans else "-"
    later_read, later_prompt = later_node_cache(rows)
    return {
        "job": job.name,
        "solved": solved,
        "calls": f"{len(rows) / tasks:.0f}",
        "prompt": f"{prompt / tasks:,.0f}",
        "cache_read": f"{cache_read / tasks:,.0f}",
        "uncached": f"{(prompt - cache_read) / tasks:,.0f}",
        "cache_share": f"{cache_read / prompt:.0%}",
        "output": f"{output / tasks:,.0f}",
        "usd": "-" if usd is None else f"{usd / tasks:.3f}",
        "wall": wall_text,
        "model_seconds": f"{sum(row.get('durationMs') or 0 for row in rows) / 1000 / tasks:.0f}",
        "task_seconds": per_task,
        "peak": f"{max(row['prompt'] for row in rows):,}",
        "later_node_cache": "-" if later_prompt == 0 else f"{later_read / later_prompt:.0%}",
    }


def main() -> None:
    jobs = [Path(arg) for arg in sys.argv[1:] if not arg.startswith("--")]
    if not jobs:
        raise SystemExit(__doc__)
    rows = [job_row(job) for job in jobs]
    if "--markdown" in sys.argv:
        print("| " + " | ".join(title for _, title in COLUMNS) + " |")
        print("|" + "---|" * len(COLUMNS))
        for row in rows:
            print("| " + " | ".join(row.get(key, "-") for key, _ in COLUMNS) + " |")
        return
    for row in rows:
        print("  ".join(f"{title}: {row.get(key, '-')}" for key, title in COLUMNS))


if __name__ == "__main__":
    main()
