"""Scratch: dep_lost_items.py dump|key: the rubric items the evaluation's sessions with dependencies lost, for classifying them
blind to the form (experiment_plan.md 7.1). `dump` prints every lost item as one block, in an order shuffled with a
fixed seed, with a neutral id, the scene, the question, the item and the judge's justification, and no form; `key`
prints the id -> job map, to be read only after the classes are written."""

import json
import random
import sys
import os
from pathlib import Path

E1 = Path(os.environ.get("POLYACT_RUNS", "../polyact-runs")) / "dep-judge/e1"
items = []
for job in sorted(E1.glob("e-sol-dep-*-r1")):
    if not job.is_dir():
        continue
    scene = job.name.split("-")[3]
    for q in sorted(job.glob("q*/verifier/evaluation_results.json")):
        qid = q.parent.parent.name
        for item in json.loads(q.read_text(encoding="utf8"))["rubrics"]["rubric_scores"]:
            if item.get("reward") != 1:
                items.append((job.name, scene, qid, item["title"], " ".join(str(item.get("justification")).split())))
random.Random(20261204).shuffle(items)
if sys.argv[1] == "dump":
    for n, (_, scene, qid, title, why) in enumerate(items, 1):
        print(f"L{n:03d} {scene} {qid} | {title[:230]}\n     judge: {why[:330]}")
else:
    for n, (job, *_rest) in enumerate(items, 1):
        print(f"L{n:03d} {job}")
