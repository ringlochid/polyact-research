"""Requests the provider's filter blocked (experiment_plan.md 9.1): how OpenAI words one, how a harness's output
tells a run that went on past its blocks from one that failed, and which nodes and tasks a block hit."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

# How OpenAI's filter words a request it blocks; Harbor's own agents recognise a refusal by the same words.
PROVIDER_BLOCK = "flagged for possible cybersecurity risk"

# The lines a harness prints for a failure: PolyAct for a node or wake ("[main n2 failed: ...", "[N #14 failed:
# ..."), and stock_pi_session.py when pi's events hold a block.
FAILURE_LINE = re.compile(r"^(?:\[[^\]\n]*? failed: |A request was refused: ).*$", re.MULTILINE)


def only_blocks(output: str) -> bool:
    """Whether the harness printed at least one failure and every one is a blocked request: the run went on past
    them, so its answers count, and the tasks the blocks hit are left out of every form (9.1)."""
    failures = FAILURE_LINE.findall(output)
    return bool(failures) and all(PROVIDER_BLOCK in line for line in failures)


def blocked_nodes(process: Path) -> list[tuple[str, str, list[str]]]:
    """The process's nodes that failed on a blocked request: thread, node, and the task ids its tool calls named,
    the most used first (none when it was blocked before its first tool call)."""
    found = []
    for path in sorted((process / "threads").glob("*.jsonl")):
        items = []
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                # The last line of a process that was killed while it wrote.
                continue
        for item in items:
            outcome = item.get("outcome") or {}
            if item.get("type") != "end" or outcome.get("status") != "failed" or PROVIDER_BLOCK not in outcome.get("error", ""):
                continue
            tasks: Counter[str] = Counter()
            for message in items:
                if message.get("type") == "message" and message.get("node") == item["node"]:
                    for part in message["message"].get("content") or []:
                        if isinstance(part, dict) and part.get("type") == "toolCall" and (part.get("arguments") or {}).get("task"):
                            tasks[str(part["arguments"]["task"])] += 1
            found.append((path.stem, item["node"], [task for task, _ in tasks.most_common()]))
    return found


def trial_blocked(trial: Path) -> bool:
    """Whether a request of the trial's own process was blocked, whether or not the process went on (a single task)."""
    files = [trial / "exception.txt", *(path for path in (trial / "agent").rglob("*") if path.suffix in (".txt", ".jsonl"))]
    return any(path.is_file() and PROVIDER_BLOCK in path.read_text(encoding="utf8", errors="replace") for path in files)
