"""Scan the Pro N=5 sessions (all tasks in one message) for a worked example: per session, which positions each form
solved, how often S's context was compacted, and what S+sub's main agent handed to its subagents. Reads records only.
Usage: python pick_example.py <polyact-runs> [session-id for detail]"""
import json
import os
import re
import sys

RUNS = sys.argv[1]
JOBS = os.path.join(RUNS, "jobs")
CONFUSED = re.compile(
    r"(no|not given|without) (the )?(actual |specific |original )?(question|task|prompt|request|instructions?)\b"
    r"|unclear (what|which)|(do not|don't|cannot|can't) (know|tell|determine) (what|which)"
    r"|(question|task|request) (text )?(was|is) (not|missing|empty)|which question|need (the|more) (question|context|details)",
    re.I,
)


def read(path):
    out = []
    try:
        for line in open(path, encoding="utf8", errors="replace"):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    except OSError:
        pass
    return out


def rewards(job):
    out = {}
    try:
        trials = json.load(open(os.path.join(JOBS, job, "session", "trials.json"), encoding="utf8"))
    except OSError:
        return out
    for key, trial in trials.items():
        try:
            result = json.load(open(os.path.join(JOBS, job, trial, "result.json"), encoding="utf8"))
        except (OSError, json.JSONDecodeError):
            continue
        r = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        out[key] = 1 if r == 1 else 0
    return out


def dispatches(job):
    """Every task text S+sub's main agent wrote, and every subcontext's final answer."""
    threads = os.path.join(JOBS, job, "session", "process", "threads")
    tasks = []
    for item in read(os.path.join(threads, "main.jsonl")):
        if item.get("type") != "message" or item["message"].get("role") != "assistant":
            continue
        for block in item["message"].get("content", []):
            if block.get("type") == "toolCall" and block.get("name") == "subagent":
                args = block.get("arguments") or {}
                for t in args.get("tasks") or args.get("chain") or [args]:
                    if isinstance(t, dict):
                        tasks.append(t.get("task", ""))
    subs = []
    if os.path.isdir(threads):
        for name in sorted(os.listdir(threads)):
            if name.startswith("sub"):
                items = read(os.path.join(threads, name))
                question = next((i.get("text", "") for i in items if i.get("type") == "question"), "")
                answer = " ".join(str(i["outcome"].get("answer", "")) for i in items if i.get("type") == "end")
                calls = sum(1 for i in items if i.get("type") == "message" and i["message"].get("role") == "assistant")
                subs.append((name, question, answer, calls))
    return tasks, subs


def compactions(job):
    items = read(os.path.join(JOBS, job, "session", "process", "threads", "main.jsonl"))
    return sum(1 for i in items if i.get("type") in ("summary", "compaction"))


sessions = sorted({re.sub(r"-(p|s|ssub)-tog-r1$", "", j) for j in os.listdir(JOBS) if re.match(r"e-luna-pro\d+-n5-\d+-(p|s|ssub)-tog-r1$", j)})
detail = sys.argv[2] if len(sys.argv) > 2 else None
for s in sessions:
    if detail and s != detail:
        continue
    r = {f: rewards(f"{s}-{f}-tog-r1") for f in ("p", "s", "ssub")}
    keys = sorted(set(r["p"]) & set(r["s"]) & set(r["ssub"]), key=lambda k: int(k[1:]))
    row = {f: "".join(str(r[f][k]) for k in keys) for f in r}
    only_p = [k for k in keys if r["p"][k] and not r["s"][k] and not r["ssub"][k]]
    tasks, subs = dispatches(f"{s}-ssub-tog-r1")
    confused = [x for x in subs if CONFUSED.search(x[2])]
    print(f"{s:22} P {row['p']} S {row['s']} X {row['ssub']}  only P {','.join(only_p) or '-':12} S compactions {compactions(s + '-s-tog-r1')}"
          f"  X task texts {len(tasks)} (chars {sorted(len(t) for t in tasks)[:8]}) subs {len(subs)} confused {len(confused)}")
    if detail:
        for t in tasks:
            print("  TASK TEXT:", repr(t[:600]))
        for name, q, a, calls in subs:
            print(f"  {name} calls {calls} confused {bool(CONFUSED.search(a))}\n    Q: {q[:400]!r}\n    A: {a[:700]!r}")
