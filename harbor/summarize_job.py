"""Summarise a Harbor job: one line per trial and the totals.

Reads each trial's result.json (reward, token counts, timings, exception). For PolyAct trials it also reads
the process's usage.jsonl for the number of model calls and the largest request.

Usage: python3 harbor/summarize_job.py <jobs>/<job-name> [--json]
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime
from pathlib import Path


def seconds(span: dict | None) -> float | None:
    if not span or not span.get("started_at") or not span.get("finished_at"):
        return None
    start = datetime.fromisoformat(span["started_at"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(span["finished_at"].replace("Z", "+00:00"))
    return (end - start).total_seconds()


def usage_rows(trial_dir: Path) -> list[dict]:
    path = trial_dir / "agent" / "process" / "usage.jsonl"
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            break
    return rows


def summarize_trial(trial_dir: Path) -> dict | None:
    result_path = trial_dir / "result.json"
    if not result_path.is_file():
        return None
    result = json.loads(result_path.read_text(encoding="utf8"))
    agent = result.get("agent_result") or {}
    polyact = (agent.get("metadata") or {}).get("polyact") or {}
    rewards = (result.get("verifier_result") or {}).get("rewards") or {}
    exception = result.get("exception_info") or {}
    patch = trial_dir / "agent" / "model.patch"
    rows = usage_rows(trial_dir)
    return {
        "task": result.get("task_name", trial_dir.name).split("/")[-1],
        "reward": rewards.get("reward"),
        "exception": exception.get("exception_type"),
        "input_tokens": agent.get("n_input_tokens"),
        "cache_tokens": agent.get("n_cache_tokens"),
        "output_tokens": agent.get("n_output_tokens"),
        "model_calls": polyact.get("model_calls", len(rows) or None),
        "failed_calls": polyact.get("failed_model_calls"),
        "peak_prompt": polyact.get("peak_prompt_tokens"),
        "agent_seconds": seconds(result.get("agent_execution")),
        "patch_bytes": patch.stat().st_size if patch.is_file() else None,
    }


def main(job_dir: Path, as_json: bool) -> None:
    trials = [summary for path in sorted(job_dir.iterdir()) if path.is_dir() and (summary := summarize_trial(path))]
    if as_json:
        print(json.dumps(trials, indent=1))
        return

    def show(value: object) -> str:
        return "-" if value is None else f"{value:.0f}" if isinstance(value, float) else str(value)

    columns = ["reward", "model_calls", "input_tokens", "cache_tokens", "output_tokens", "peak_prompt", "agent_seconds", "patch_bytes", "exception"]
    print("task".ljust(46), *[column.rjust(13) for column in columns])
    for trial in trials:
        print(trial["task"][9:55].ljust(46), *[show(trial[column]).rjust(13) for column in columns])

    graded = [trial for trial in trials if trial["reward"] is not None]
    print(f"\ntrials {len(trials)}, graded {len(graded)}, resolved {sum(1 for trial in graded if trial['reward'] == 1)}")
    for column in ("model_calls", "input_tokens", "cache_tokens", "output_tokens", "peak_prompt", "agent_seconds"):
        values = [trial[column] for trial in trials if trial[column] is not None]
        if values:
            print(
                f"{column}: mean {statistics.mean(values):.0f}, median {statistics.median(values):.0f}, "
                f"max {max(values):.0f}, sum {sum(values):.0f}"
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--json" in sys.argv[2:])
