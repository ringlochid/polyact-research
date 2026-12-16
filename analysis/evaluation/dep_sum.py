"""Scratch: dep_sum.py: the evaluation's sessions with dependencies (../polyact-runs/dep-judge/e1): per scene and form,
questions right (all items passed) and rubric items passed of all, from each question's
verifier/evaluation_results.json; the evidence check's share of quoted tokens found in the tool results; and per
form the totals. Run from the repository root."""

import json
import re
import os
from pathlib import Path

E1 = Path(os.environ.get("POLYACT_RUNS", "../polyact-runs")) / "dep-judge/e1"
SCENES = ["kitty", "scapy", "calypso", "grafana", "sftpgo", "k6", "minio"]
FORMS = ["p", "s", "ssub"]
total = {f: [0, 0, 0, 0] for f in FORMS}
print(f"{'scene':8} " + "  ".join(f"{f:>26}" for f in FORMS))
for scene in SCENES:
    cells = []
    for form in FORMS:
        job = E1 / f"e-sol-dep-{scene}-{form}-r1"
        right = passed = items = questions = 0
        for q in sorted(job.glob("q*/verifier/evaluation_results.json")):
            r = json.loads(q.read_text(encoding="utf8"))["rubrics"]
            questions += 1
            right += 1 if r["pass"] else 0
            passed += r["num_passed"]
            items += r["num_rubrics"]
        if questions != 10:
            raise SystemExit(f"Expected ten verdicts in {job}, found {questions}")
        evidence = E1 / "evidence" / f"e-sol-dep-{scene}-{form}-r1.txt"
        found = re.search(r"all: (\d+) of (\d+)", evidence.read_text(encoding="utf8")) if evidence.is_file() else None
        share = f"{found.group(1)}/{found.group(2)}" if found else "-"
        t = total[form]
        t[0] += right
        t[1] += questions
        t[2] += passed
        t[3] += items
        cells.append(f"{right:>2}/{questions} items {passed:>3}/{items:<3} ev {share:>7}")
    print(f"{scene:8} " + "  ".join(f"{c:>26}" for c in cells))
print("total    " + "  ".join(f"{t[0]:>2}/{t[1]} items {t[2]:>3}/{t[3]:<3}{'':11}" for t in total.values()))
