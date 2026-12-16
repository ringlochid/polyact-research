"""Print what the scheduler of each process of a job did, in order: what it sent to which thread and when,
which nodes ran beside each other, how each node ended, what the scheduler judged and abandoned, and
what it told the user. For reading how a task was split and how a wrong split was repaired; the counts of the
same things are in process_numbers.py.

A stitched session is one process; a job of single tasks has one process per trial, printed with the task's
reward. Times are seconds from the process's first model call; a node runs from its first model call to the
end of its last.

Usage: python3 harbor/process_timeline.py <Harbor job dir> [...] [--brief]
  --brief   only the nodes, without the scheduler's replies
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from infra_failures import task_name

TEXT_WIDTH = 150


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]


def one_line(text: object, width: int = TEXT_WIDTH) -> str:
    return " ".join(str(text).split())[:width]


def node_spans(calls: list[dict], start: int) -> dict[str, tuple[float, float]]:
    """When each thread node ran: from its first model call to the end of its last."""
    spans: dict[str, tuple[float, float]] = {}
    for call in calls:
        if call["who"] == "scheduler":
            continue
        began = (call["startedAt"] - start) / 1000
        ended = began + (call.get("durationMs") or 0) / 1000
        first, last = spans.get(call["node"], (began, ended))
        spans[call["node"]] = (min(first, began), max(last, ended))
    return spans


def timeline(process: Path, title: str, brief: bool) -> None:
    calls = read_jsonl(process / "usage.jsonl")
    start = min(call["startedAt"] for call in calls)
    spans = node_spans(calls, start)
    records = read_jsonl(process / "nodes.jsonl")
    sends = [record for record in records if record["type"] == "send"]
    threads = {send["thread"] for send in sends}
    beside = max(
        (sum(1 for other, (b, e) in spans.items() if other != node and b <= began < e) + 1 for node, (began, _) in spans.items()),
        default=0,
    )
    marks = [record for record in records if record["type"] == "mark" and record.get("verdict", "abandon") == "abandon"]
    print(
        f"{title}  threads: {len(threads)}  questions: {sum(1 for send in sends if send['delivery'] == 'question')}"
        f"  steers: {sum(1 for send in sends if send['delivery'] == 'steer')}  most at once: {beside}"
        f"  abandoned: {len(marks)}  model calls: {len(calls)}"
    )
    for record in records:
        kind = record["type"]
        if kind == "send":
            began, ended = spans.get(record["node"], (float("nan"), float("nan")))
            others = sorted(other for other, (b, e) in spans.items() if other != record["node"] and b <= began < e)
            when = f"{began:5.0f} to {ended:5.0f} s" if record["delivery"] == "question" else "      steer      "
            print(
                f"  {record['batch']:>4} sends {record['node']:>4} to {record['thread']:<2} {when}"
                f"  beside: {', '.join(others) or '-':<8}  {one_line(record['text'])}"
            )
        elif kind == "answer":
            outcome = record["outcome"]
            how = outcome["status"] + (f" ({outcome.get('reason') or outcome.get('error')})" if outcome["status"] != "answered" else "")
            print(f"       {record['node']:>4} of {record['thread']:<2} {how}: {one_line(outcome.get('answer', ''))}")
        elif kind == "mark":
            print(f"  {record['batch']:>4} marks {record['node']} {record.get('verdict', 'abandon')}: {one_line(record.get('reason', ''))}")
        elif kind == "scheduler_node" and not brief:
            events = ", ".join(event["type"] + (f" {event['node']}" if "node" in event else "") for event in record["events"])
            print(f"  {record['node']:>4} woke for: {events}")
            for part in record["parts"]:
                if part["kind"] == "reply":
                    print(f"         [{part['mark']}] {one_line(part['text'])}")


def main() -> None:
    jobs = [Path(arg) for arg in sys.argv[1:] if not arg.startswith("--")]
    if not jobs:
        raise SystemExit(__doc__)
    brief = "--brief" in sys.argv
    for job in jobs:
        session = job / "session" / "process"
        if session.is_dir():
            timeline(session, f"job: {job.name}", brief)
            continue
        for trial in sorted(path for path in job.iterdir() if (path / "agent" / "process" / "nodes.jsonl").is_file()):
            result = trial / "result.json"
            reward = "-"
            if result.is_file():
                reward = ((json.loads(result.read_text(encoding="utf8")).get("verifier_result") or {}).get("rewards") or {}).get("reward", "-")
            timeline(trial / "agent" / "process", f"job: {job.name}  task: {task_name(trial)}  reward: {reward}", brief)


if __name__ == "__main__":
    main()
