"""Scratch: evidence_batch.py <job dir>:<question id> ...: triage for the by-hand reading of experiment_plan.md 7.1. For each
answer, the tokens evidence_check.py did not find in the run's tool results, split three ways:
  prose    a word glued to a short number ("fails255", "vus0"): the answer's wording, not quoted output;
  typed    the model wrote the token itself into the call that wrote the answer: a value it never saw in a tool
           result, unless it worked it out; these are what to read by hand;
  composed the token came into the answer some other way (a script that copied files the run produced into the
           answer): output the check cannot see, real if the file came from a run.
Prints the counts and up to four typed tokens with the answer's text around them."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "harbor/scenarios/dependent_sessions/tools"))
from evidence_check import record, tokens  # noqa: E402

PROSE = re.compile(r"[A-Za-z]{2,}\d{1,6}(?:s|ms)?")
cache: dict[Path, tuple[str, str, list[str]]] = {}
for arg in sys.argv[1:]:
    jobname, qid = arg.rsplit(":", 1)
    job = Path(jobname)
    if job not in cache:
        seen, written = record(job)
        writers = []
        for thread in sorted((job / "session" / "process" / "threads").glob("*.jsonl")):
            for line in thread.read_text(encoding="utf8").splitlines():
                entry = json.loads(line)
                message = entry.get("message") if entry.get("type") == "message" else None
                if not message or message["role"] != "assistant":
                    continue
                for item in message["content"]:
                    if item.get("type") == "toolCall":
                        arguments = json.dumps(item.get("arguments"), ensure_ascii=False)
                        if "/logs/agent/answers" in arguments:
                            writers.append(json.loads(arguments) and arguments)
        cache[job] = (seen, written, writers)
    seen, written, writers = cache[job]
    answer = next(job.glob(f"*/agent/answers/{qid}.txt")).read_text(encoding="utf8")
    missing = sorted(t for t in tokens(answer) if t not in seen and t not in written)
    prose = [t for t in missing if PROSE.fullmatch(t)]
    rest = [t for t in missing if t not in prose]
    # A token typed into a writer call appears in its JSON arguments (escaped newlines do not split tokens).
    typed = [t for t in rest if any(t in w for w in writers)]
    composed = [t for t in rest if t not in typed]
    print(f"{job.name} {qid}: missing {len(missing)}: prose {len(prose)}, typed {len(typed)}, composed {len(composed)}")
    for token in typed[:4]:
        at = answer.find(token)
        print(f"    typed {token}: ...{' '.join(answer[max(0, at - 80) : at + len(token) + 30].split())}...")
