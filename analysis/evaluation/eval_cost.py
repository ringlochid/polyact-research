"""Scratch: eval_cost.py <10-job-table.txt>: the evaluation's list-price USD by part and form (jobs summed, rerun jobs
included), per task, with the solved counts as the job table gives them (before the skip list), and the total."""

import re
import sys
from collections import defaultdict

PARTS = [
    (r"^e-sol-qna-(p|s|smask)-r1", "Sol QnA single"),
    (r"^e-luna-qna-(p|s)-r1", "Luna QnA single"),
    (r"^e-luna-pro\d-single-(p|s)-r1", "Luna Pro single"),
    (r"^e-sol-tbs-(p|s|ssub)-r1", "Science"),
    (r"^e-sol-qna\d-s-(tog|sep)-smask-r1", "S-mask {d}"),
    (r"^e-sol-qna\d-(p|s)-(tog|sep)-rules-r1", "Side constraints {d}"),
    (r"^e-sol-qna\d-(p|s)-tog-w272", "272k at once"),
    (r"^e-sol-qna\d-(p|s|ssub)-(tog|sep)-r1", "Sol QnA sessions {d}"),
    (r"^e-sol-qnacurve-n(\d+)-\d-(p|s)-tog-r1", "Sol QnA curve N={n}"),
    (r"^e-luna-pro\d-n(\d+)-\d-(p|s|ssub)-(tog|sep)-r1", "Luna Pro sessions N={n}"),
    (r"^e-sol-dep-\w+-(p|s|ssub)-r1", "Dependent sessions"),
]
rows: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0, 0, 0.0])
total = 0.0
for line in open(sys.argv[1], encoding="utf8"):
    m = re.match(r"job: (\S+)\s+solved: (\d+)/(\d+).*?USD/task: ([\d.]+|-)", line)
    if not m or m.group(4) == "-":
        continue
    job, solved, tasks, usd = m.group(1), int(m.group(2)), int(m.group(3)), float(m.group(4))
    total += usd * tasks
    for pattern, label in PARTS:
        hit = re.match(pattern, job)
        if not hit:
            continue
        groups = hit.groups()
        if "{n}" in label:
            label, form = label.replace("{n}", groups[0]), groups[1]
        elif "{d}" in label:
            label = label.replace("{d}", groups[-1])
            form = "s-mask" if "S-mask" in label else groups[0]
        else:
            form = groups[0]
        row = rows[(label, form)]
        row[0] += solved
        row[1] += tasks
        row[2] += usd * tasks
        break
for (label, form), (solved, tasks, usd) in sorted(rows.items()):
    print(f"{label:28} {form:6} tasks {tasks:4}  solved {solved:4}  USD {usd:8.2f}  USD/task {usd / tasks:.4f}")
print(f"total at list prices (PolyAct's usage records; the QnA judge not included): USD {total:.2f}")
