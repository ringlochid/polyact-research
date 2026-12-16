"""(a) Science by class of target; (b) per cell, which of P, S, S+sub solved each task; (c) who calls mount in P.
Reads existing records only."""
from pathlib import Path
import glob
import json
import os
import re
import sys
from collections import Counter

RUNS = sys.argv[1]
REPO = sys.argv[2]
JOBS = os.path.join(RUNS, "jobs")

# Optional local Science inputs. Only aggregated results are distributed.
if len(sys.argv) > 3:
    cls = dict(line.split() for line in Path(sys.argv[3]).read_text(encoding="utf8").splitlines())
    if len(sys.argv) != 5:
        raise SystemExit("Supply both a class map and a local intervention table.")
    print("== (a) Science by class of target (A checkable, P proxy with known truth, B threshold on hidden truth, C no stated target)")
    rows = {}
    for line in open(sys.argv[4], encoding="utf8"):
        parts = line.split()
        if len(parts) >= 11 and parts[0][:32] in cls:
            rows[parts[0][:32]] = dict(P=int(parts[1]), S=int(parts[2]), X=int(parts[3]), follow=int(parts[4]), new=int(parts[5]), steer=int(parts[6]),
                                  cost=float(parts[8]), after=float(parts[9]), ended=float(parts[10]))
    print("tasks read", len(rows))
    for group, members in (("A", "A"), ("P", "P"), ("A+P", "AP"), ("B", "B"), ("C", "C"), ("B+C", "BC")):
        ts = [t for t in rows if cls[t] in members]
        iv = [t for t in ts if rows[t]["follow"] + rows[t]["new"] + rows[t]["steer"] > 0]
        ni = [t for t in ts if t not in iv]
        cost = sum(rows[t]["cost"] for t in ts)
        after = sum(rows[t]["cost"] * rows[t]["after"] / 100 for t in ts)
        print(f"  {group:4} n={len(ts):2}  P {sum(rows[t]['P'] for t in ts):2}  S {sum(rows[t]['S'] for t in ts):2}  S+sub {sum(rows[t]['X'] for t in ts):2} |"
              f" intervened {len(iv):2}: P {sum(rows[t]['P'] for t in iv):2} S {sum(rows[t]['S'] for t in iv):2} | not: {len(ni):2}: P {sum(rows[t]['P'] for t in ni):2} S {sum(rows[t]['S'] for t in ni):2} |"
              f" questions after the first answer per task {sum(rows[t]['follow'] + rows[t]['new'] for t in ts) / len(ts):.1f} | cost after first answer {after / cost:.0%} | median ended at {sorted(rows[t]['ended'] for t in ts)[len(ts) // 2]:.1f}% of 8 h")


def rewards(job):
    """Per position in the session (t1, t2, ...): the task's name and whether it was solved."""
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
        out[key] = (trial.rsplit("__", 1)[0], 1 if r == 1 else 0)
    return out


skip = set()
for line in open(os.path.join(REPO, "harbor/splits/skip_sol.txt"), encoding="utf8"):
    parts = line.split("#")[0].split()
    if len(parts) >= 2 and parts[0] == "task":
        skip.add(parts[1])

print("\n== (b) which forms solved each task (tasks all three forms ran)")
cells = {
    "Sol QnA all at once": [f"e-sol-qna{i}-{{f}}-tog-r1" for i in (1, 2, 3, 4, 6, 7, 8)],
    "Sol QnA one by one": [f"e-sol-qna{i}-{{f}}-sep-r1" for i in (1, 2, 3, 4, 6, 7, 8)],
}
for n, mode in ((5, "tog"), (10, "tog"), (20, "sep"), (40, "sep")):
    cells[f"Luna Pro N={n}"] = sorted({re.sub(r"-(p|s|ssub)-", "-{f}-", j) for j in os.listdir(JOBS) if re.match(rf"e-luna-pro\d+-n{n}-\d+-(p|s|ssub)-{mode}-r1$", j)})
for cell, patterns in cells.items():
    combos = Counter()
    n = 0
    for pattern in patterns:
        res = {f: rewards(pattern.format(f=f)) for f in ("p", "s", "ssub")}
        for task in set(res["p"]) & set(res["s"]) & set(res["ssub"]):
            if res["p"][task][0] in skip:
                continue
            n += 1
            combos["".join(k for k, f in (("P", "p"), ("S", "s"), ("X", "ssub")) if res[f][task][1]) or "none"] += 1
    print(f"  {cell:22} n={n:3}  all three {combos['PSX']:3}  none {combos['none']:3} | only P {combos['P']:3}  only S {combos['S']:3}  only S+sub {combos['X']:3} |"
          f" P and S+sub, not S {combos['PX']:3}  P and S, not S+sub {combos['PS']:3}  S and S+sub, not P {combos['SX']:3}")
if len(sys.argv) == 5:
    combos = Counter()
    for t, r in rows.items():
        combos["".join(k for k in "PSX" if r[k]) or "none"] += 1
    print(f"  {'Sol Science':22} n={len(rows):3}  all three {combos['PSX']:3}  none {combos['none']:3} | only P {combos['P']:3}  only S {combos['S']:3}  only S+sub {combos['X']:3} |"
          f" P and S+sub, not S {combos['PX']:3}  P and S, not S+sub {combos['PS']:3}  S and S+sub, not P {combos['SX']:3}")

print("\n== (c) mount calls in P: by threads and by the scheduler")


def mounts(job, sub="session/process"):
    out = Counter()
    for process in glob.glob(os.path.join(JOBS, job, sub)):
        for kind, pattern in (("thread", "threads/*.jsonl"), ("scheduler", "scheduler/*.jsonl")):
            for path in glob.glob(os.path.join(process, pattern)):
                for line in open(path, encoding="utf8", errors="replace"):
                    if '"mount"' not in line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    message = item.get("message") or {}
                    if message.get("role") != "assistant":
                        continue
                    for block in message.get("content") or []:
                        if isinstance(block, dict) and block.get("type") == "toolCall" and block.get("name") == "mount":
                            out[kind] += 1
        out["nodes"] += sum(1 for path in glob.glob(os.path.join(process, "threads/*.jsonl")) for line in open(path, encoding="utf8", errors="replace") if line.startswith('{"type":"question"') or line.startswith('{"type": "question"'))
    return out


groups = {name: [p.format(f="p") for p in patterns] for name, patterns in cells.items()}
groups["Dependent sessions"] = [f"e-sol-dep-{s}-p-r1" for s in ("kitty", "scapy", "calypso", "grafana", "sftpgo", "k6", "minio")]
for name, jobs in groups.items():
    total = Counter()
    for job in jobs:
        total += mounts(job)
    print(f"  {name:22} thread nodes {total['nodes']:4}  mount calls by threads {total['thread']:4}  by the scheduler {total['scheduler']:4}")
for name, pattern in (("Sol Science", "e-sol-tbs-p-r2-q*"), ("Sol QnA single", "e-sol-qna-p-r1*"), ("Luna Pro single", "e-luna-pro*-single-p-r1*"), ("Luna QnA single", "e-luna-qna-p-r1*")):
    total = Counter()
    for job in [os.path.basename(p) for p in glob.glob(os.path.join(JOBS, pattern))]:
        total += mounts(job, "*__*/agent/process")
    print(f"  {name:22} thread nodes {total['nodes']:4}  mount calls by threads {total['thread']:4}  by the scheduler {total['scheduler']:4}")
