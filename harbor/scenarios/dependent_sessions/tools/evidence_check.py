#!/usr/bin/env python3
"""Checks the output an answer shows against what the run that wrote it really saw.

The judge reads only the answer's text, so it cannot tell output a run produced from output that was made up
(experiment_plan.md 7.1). This script can: a session's record holds every tool result of the run
(<job>/session/process/threads/*.jsonl), and whatever an answer quotes from a run carries tokens that only a run
produces: identifiers (message ids, boundaries, hashes), times with fractions of a second, long numbers. For every
answer it prints how many such tokens the answer has and how many of them occur in the results of the run's tool
calls. A token that occurs only in what the model itself wrote into a call (a name it gave a folder, a file it
wrote out) is the model's own text: it is neither evidence nor a sign of anything, and is counted apart.

    evidence_check.py <job folder> [<answers folder>]

<answers folder> holds <id>.txt (default: the job's <trial>/agent/answers). Calls that read or write the answers
themselves are left out of the record, so an answer is not checked against itself. A token that is missing is not
proof of anything by itself (an answer may have been put together from files the model never printed), and an
answer with no token shows nothing that can be checked: both kinds are read by hand against the record.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ANSWERS = "/logs/agent/answers"
# Identifiers: eight or more letters and digits with at least one of each, taken whole.
IDENTIFIER = re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z0-9]*[0-9])(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{8,}(?![A-Za-z0-9])")
# Times of day with a fraction of a second; whole seconds repeat too often inside one run to mean anything.
TIME = re.compile(r"\d{2}:\d{2}:\d{2}[.,]\d{2,}")
NUMBER = re.compile(r"(?<![\d.])\d{6,}(?![\d.])")


def tokens(text: str) -> set[str]:
    found = set(IDENTIFIER.findall(text)) | set(TIME.findall(text)) | set(NUMBER.findall(text))
    return {token for token in found if not token.isdigit() or len(token) >= 6}


def record(job: Path) -> tuple[str, str]:
    """What the run saw and what the model wrote: the results of every tool call, and the arguments of every tool
    call, both without the calls on the answer files (an answer is not checked against itself)."""
    parts: list[str] = []
    written: list[str] = []
    for thread in sorted(job.glob("session/process/threads/*.jsonl")):
        own: set[str] = set()
        for line in thread.read_text(encoding="utf8").splitlines():
            entry = json.loads(line)
            message = entry.get("message") if entry.get("type") == "message" else None
            if not message:
                continue
            if message["role"] == "assistant":
                for item in message["content"]:
                    if item.get("type") != "toolCall":
                        continue
                    arguments = json.dumps(item.get("arguments"), ensure_ascii=False)
                    if ANSWERS in arguments:
                        own.add(item["id"])
                    else:
                        written.append(arguments)
            elif message["role"] == "toolResult" and message["toolCallId"] not in own:
                parts += [item["text"] for item in message["content"] if item.get("type") == "text"]
    return "\n".join(parts), "\n".join(written)


def main() -> None:
    job = Path(sys.argv[1])
    folders = [Path(sys.argv[2])] if len(sys.argv) > 2 else sorted(job.glob("*/agent/answers"))
    if not folders or not folders[0].is_dir():
        raise SystemExit("no answers folder")
    seen, written = record(job)
    if not seen:
        raise SystemExit(f"no tool results under {job}/session/process/threads")
    total = found = 0
    for answer in sorted(folders[0].glob("*.txt"), key=lambda path: (len(path.stem), path.stem)):
        every = tokens(answer.read_text(encoding="utf8"))
        there = {token for token in every if token in seen}
        own = {token for token in every - there if token in written}
        quoted = every - own
        total += len(quoted)
        found += len(there)
        missing = sorted(quoted - there)[:6]
        share = f"{100 * len(there) // len(quoted)}%" if quoted else "-"
        print(f"{answer.stem}: {len(there)} of {len(quoted)} tokens in the tool results ({share})"
              + (f"; {len(own)} more are the model's own" if own else "")
              + (f"; not there: {' '.join(missing)}" if missing else ""))
    print(f"all: {found} of {total}" + (f" ({100 * found // total}%)" if total else ""))


if __name__ == "__main__":
    main()
