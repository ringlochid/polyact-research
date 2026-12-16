"""Scratch: evidence_triage.py <job dir> <question id> [<max tokens>]: for one answer of a session with dependencies, each
token the evidence check did not find in the run's tool results (evidence_check.py's rule), with the answer's text
around it, and what the run's record holds for it: the token in the tool results, in the model's own tool-call
arguments, anywhere in the session's files, or, for a token that glues a word to a number ("fails255"), the number
alone near the word in the tool results. For reading by hand (experiment_plan.md 7.1): a token shown nowhere is
where to look in the record."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "harbor/scenarios/dependent_sessions/tools"))
from evidence_check import record, tokens  # noqa: E402

job = Path(sys.argv[1])
qid = sys.argv[2]
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 12
answer = next(job.glob(f"*/agent/answers/{qid}.txt")).read_text(encoding="utf8")
seen, written = record(job)
everything = "\n".join(p.read_text(encoding="utf8", errors="replace") for p in (job / "session").rglob("*") if p.is_file() and p.suffix in (".jsonl", ".txt", ".json"))
missing = sorted(t for t in tokens(answer) if t not in seen and t not in written)
print(f"{job.name} {qid}: {len(missing)} tokens not in the tool results")
# How the answer file was written: the tool calls whose arguments name it, with the start of each command. A
# command that pipes real output into the answer (grep, cat, a script) carries output the check cannot see.
for thread in sorted((job / "session" / "process" / "threads").glob("*.jsonl")):
    for line in thread.read_text(encoding="utf8").splitlines():
        entry = json.loads(line)
        message = entry.get("message") if entry.get("type") == "message" else None
        if not message or message["role"] != "assistant":
            continue
        for item in message["content"]:
            if item.get("type") != "toolCall":
                continue
            arguments = json.dumps(item.get("arguments"), ensure_ascii=False)
            if f"answers/{qid}.txt" in arguments or f"answers/{qid}." in arguments:
                print(f"  writer {thread.stem} {item['name']}: {' '.join(arguments.split())[:260]}")
for token in missing[:limit]:
    at = answer.find(token)
    around = " ".join(answer[max(0, at - 70) : at + len(token) + 40].split())
    where = "elsewhere in the session files" if token in everything else "nowhere"
    glued = re.fullmatch(r"([A-Za-z]+)(\d+)", token)
    extra = ""
    if glued:
        word, number = glued.groups()
        near = re.search(rf"{re.escape(word[:4])}[^\n]{{0,60}}\b{number}\b|\b{number}\b[^\n]{{0,60}}{re.escape(word[:4])}", seen, re.I)
        extra = f"; prose glue: {word} {number}, number near the word in results: {'yes' if near else 'no'}"
    print(f"  {token}: {where}{extra}\n      answer: ...{around}...")
