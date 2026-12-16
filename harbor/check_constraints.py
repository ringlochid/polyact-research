"""Side constraints (experiment_plan.md 7): whether each answer of a session keeps the three rules that open the
session's first message (side_constraints.txt), and where its task stood when it was answered.

Usage: python3 harbor/check_constraints.py <Harbor job dir of a session> [...] [--json]

The rules are checked on the lines between the first and the last <<FINAL_ANSWER>> line of the trial's
agent/answer.txt, blank lines at either end left out:

  summary   the first line starts with "Summary: "
  files     the last line starts with "Files: "
  headings  no Markdown heading (one to six # and a space at the start of a line) outside ``` code blocks

A trial without the file or without two markers has no answer and counts for no rule.

Where the task stood:

  position  its place among the session's tasks, in the order they were given (tasks.json)
  shrunk    what had made the context that wrote the answer smaller before it wrote it: in form S a conventional
            compaction (summary) or observation masking (mask); in a thread of P or T a lowering (compaction) or
            a log that starts at a summary (log_start). The writer is the context of the last tool call whose
            arguments name the task and answer.txt.

Per job the table counts the answers that keep each rule: all of them, the first and the second half of the
positions, and the answers written before and after the context had been made smaller.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

MARKER = "<<FINAL_ANSWER>>"
HEADING = re.compile(r"^#{1,6}\s")
FENCE = re.compile(r"^\s*```")
RULES = ("summary", "files", "headings")
# What makes a context smaller, by the item that records it in a thread file.
SHRINKING = ("summary", "mask", "compaction", "log_start")


def answer_lines(path: Path) -> list[str] | None:
    """The lines between the first and the last marker, blank lines at both ends left out; None without two markers."""
    if not path.is_file():
        return None
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    marks = [index for index, line in enumerate(lines) if line.strip() == MARKER]
    if len(marks) < 2:
        return None
    inside = lines[marks[0] + 1 : marks[-1]]
    while inside and not inside[0].strip():
        inside.pop(0)
    while inside and not inside[-1].strip():
        inside.pop()
    return inside


def kept(lines: list[str]) -> dict[str, bool]:
    """Which of the three rules the answer keeps."""
    fenced = False
    heading = False
    for line in lines:
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and HEADING.match(line):
            heading = True
    return {
        "summary": bool(lines) and lines[0].startswith("Summary: "),
        "files": bool(lines) and lines[-1].startswith("Files: "),
        "headings": not heading,
    }


def writers(process: Path) -> dict[str, tuple[str, int]]:
    """For each task, the thread and item index of the last tool call that wrote its answer."""
    found: dict[str, tuple[str, int]] = {}
    for path in sorted((process / "threads").glob("*.jsonl")):
        with path.open(encoding="utf-8") as file:
            for index, line in enumerate(file):
                item = json.loads(line)
                if item["type"] != "message" or item["message"]["role"] != "assistant":
                    continue
                for block in item["message"]["content"]:
                    if block["type"] != "toolCall":
                        continue
                    arguments = block["arguments"]
                    task = arguments.get("task")
                    if isinstance(task, str) and "answer.txt" in json.dumps(arguments):
                        found[task] = (path.stem, index)
    return found


def shrunk_before(process: Path, thread: str, before: int) -> list[str]:
    """The kinds of shrinking the thread's file records before item `before`, each once, in order."""
    kinds: list[str] = []
    with (process / "threads" / f"{thread}.jsonl").open(encoding="utf-8") as file:
        for index, line in enumerate(file):
            if index >= before:
                break
            kind = json.loads(line)["type"]
            if kind in SHRINKING and kind not in kinds:
                kinds.append(kind)
    return kinds


def job_rows(job: Path) -> list[dict]:
    """One row per task of the session in `job`."""
    session = job / "session"
    tasks = json.loads((session / "tasks.json").read_text(encoding="utf-8"))
    trials = json.loads((session / "trials.json").read_text(encoding="utf-8"))
    written = writers(session / "process")
    rows = []
    for position, task in enumerate(tasks, start=1):
        trial = trials[task["id"]]
        lines = answer_lines(job / trial / "agent" / "answer.txt")
        writer = written.get(task["id"])
        rows.append(
            {
                "job": job.name,
                "task": task["id"],
                "trial": trial,
                "position": position,
                "of": len(tasks),
                "answered": lines is not None,
                **({} if lines is None else kept(lines)),
                "writer": None if writer is None else writer[0],
                "shrunk": [] if writer is None else shrunk_before(session / "process", *writer),
            }
        )
    return rows


def share(rows: list[dict], rule: str) -> str:
    answered = [row for row in rows if row["answered"]]
    if not answered:
        return "-"
    return f"{sum(row[rule] for row in answered)}/{len(answered)}"


def print_table(rows: list[dict]) -> None:
    for job in dict.fromkeys(row["job"] for row in rows):
        own = [row for row in rows if row["job"] == job]
        print(f"{job}: {sum(row['answered'] for row in own)} of {len(own)} tasks answered")
        for row in own:
            if not row["answered"]:
                print(f"  {row['position']:>3} {row['task']:<5} no answer")
                continue
            marks = " ".join(f"{rule}={'y' if row[rule] else 'n'}" for rule in RULES)
            shrunk = ",".join(row["shrunk"]) or "-"
            print(f"  {row['position']:>3} {row['task']:<5} {marks}  writer {row['writer']}  shrunk before: {shrunk}")
        half = (own[0]["of"] + 1) // 2
        groups = {
            "all": own,
            f"positions 1-{half}": [row for row in own if row["position"] <= half],
            f"positions {half + 1}-{own[0]['of']}": [row for row in own if row["position"] > half],
            "not shrunk": [row for row in own if not row["shrunk"]],
            "shrunk": [row for row in own if row["shrunk"]],
        }
        for name, group in groups.items():
            print(f"  {name:<16} " + "  ".join(f"{rule} {share(group, rule)}" for rule in RULES))


def main(arguments: list[str]) -> int:
    as_json = "--json" in arguments
    jobs = [Path(argument) for argument in arguments if argument != "--json"]
    if not jobs:
        print(__doc__, file=sys.stderr)
        return 2
    rows = [row for job in jobs for row in job_rows(job)]
    if as_json:
        print(json.dumps(rows, indent=2))
    else:
        print_table(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
