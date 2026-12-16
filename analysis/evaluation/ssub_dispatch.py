"""Scratch: ssub_dispatch.py: S+sub's dispatches (experiment_plan.md 3.3: how long the first dispatched task is next to
the question it hands on, how many subcontexts could not tell what to do, wasted calls). Per part: processes; the
first `subagent` call's tasks, their median length in characters, next to the median length of the questions they
stand for (a session's per-question text, or a single task's instruction); subcontexts in all; subcontexts whose
answer reads like they could not tell what was asked (a pattern, to be read: CONFUSED); the model calls of those
subcontexts. Run from the repository root."""

import json
import re
import statistics
import os
from pathlib import Path

J = Path(os.environ.get("POLYACT_RUNS", "../polyact-runs")) / "jobs"
CONFUSED = re.compile(
    r"(no|not given|without) (the )?(actual |specific |original )?(question|task|prompt|request|instructions?)\b"
    r"|unclear (what|which)|(do not|don't|cannot|can't) (know|tell|determine) (what|which)"
    r"|(question|task|request) (text )?(was|is) (not|missing|empty)|which question|need (the|more) (question|context|details)",
    re.I,
)
PARTS = {
    "Sol QnA at once": "e-sol-qna[0-9]-ssub-tog-r1",
    "Sol QnA one by one": "e-sol-qna[0-9]-ssub-sep-r1",
    "Pro N=5": "e-luna-pro[1-6]-n5-*-ssub-tog-r1",
    "Pro N=10": "e-luna-pro[1-6]-n10-*-ssub-tog-r1",
    "Science": "e-sol-tbs-ssub-r1-c*",
    "Dependent sessions": "e-sol-dep-*-ssub-r1",
}


def read(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def processes(pattern: str) -> list[tuple[Path, list[int]]]:
    """Each process with the lengths of the questions it was given."""
    out = []
    for job in sorted(J.glob(pattern)):
        session = job / "session" / "process"
        if session.is_dir():
            messages = json.loads((job / "session" / "messages.json").read_text(encoding="utf8"))
            n = max(1, len(json.loads((job / "session" / "tasks.json").read_text(encoding="utf8"))))
            if "-dep-" in job.name:
                # One container, ten questions in the first message.
                n = 10
            text = sum(len(m.get("text", "")) for m in messages)
            out.append((session, [text // n]))
        else:
            for proc in sorted(job.glob("*/agent/process")):
                main = proc / "threads" / "main.jsonl"
                if not main.is_file():
                    continue
                first = next((i for i in read(main) if i.get("type") == "message" and i["message"].get("role") == "user"), None)
                content = (first or {}).get("message", {}).get("content", [])
                length = len(content) if isinstance(content, str) else sum(len(b.get("text", "")) for b in content if isinstance(b, dict))
                if not length:
                    question = next((i for i in read(main) if i.get("type") == "question"), {})
                    length = len(str(question.get("text", "")))
                out.append((proc, [length]))
    return out


for label, pattern in PARTS.items():
    procs = processes(pattern)
    first_lengths, question_lengths = [], []
    subs = confused = confused_calls = dispatched = 0
    for proc, qlens in procs:
        question_lengths += qlens
        main = proc / "threads" / "main.jsonl"
        first_seen = False
        for item in read(main) if main.is_file() else []:
            if item.get("type") != "message" or item["message"].get("role") != "assistant":
                continue
            for block in item["message"].get("content", []):
                if block.get("type") == "toolCall" and block.get("name") == "subagent":
                    args = block.get("arguments") or {}
                    tasks = args.get("tasks") or args.get("chain") or [args]
                    if not first_seen:
                        first_lengths += [len(t.get("task", "")) for t in tasks if isinstance(t, dict)]
                        first_seen = True
        if first_seen:
            dispatched += 1
        for sub in (proc / "threads").glob("sub*.jsonl"):
            subs += 1
            items = read(sub)
            answer = " ".join(str(i["outcome"].get("answer", "")) for i in items if i.get("type") == "end")
            if CONFUSED.search(answer):
                confused += 1
                confused_calls += sum(1 for i in items if i.get("type") == "message" and i["message"].get("role") == "assistant")
    med = lambda xs: int(statistics.median(xs)) if xs else 0
    print(f"{label:20} processes {len(procs):3}, dispatched {dispatched:3}; first dispatch: {len(first_lengths)} tasks, median "
          f"{med(first_lengths)} chars, question median {med(question_lengths)} chars; subcontexts {subs}, read like not knowing "
          f"what was asked {confused} ({confused_calls} calls)")
