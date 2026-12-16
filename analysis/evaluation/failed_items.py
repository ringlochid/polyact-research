"""Scratch: failed_items.py <trial dir>...: a QnA trial's rubric items the judge did not pass, with its justification."""

import json
import sys
from pathlib import Path

for arg in sys.argv[1:]:
    trial = Path(arg)
    rubrics = json.loads((trial / "verifier" / "evaluation_results.json").read_text(encoding="utf8"))["rubrics"]
    print(f"{trial.parent.name}/{trial.name}: {rubrics['num_passed']}/{rubrics['num_rubrics']}")
    for item in rubrics["rubric_scores"]:
        if item.get("reward") != 1:
            print(f"   FAIL {item['title'][:200]}")
            print(f"     judge: {' '.join(str(item.get('justification')).split())[:400]}")
