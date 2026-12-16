"""Scratch: constraints_sum.py <7-constraints.txt>: sums check_constraints.py's per-job summary lines (all, the two
halves of the positions, not shrunk, shrunk) over the jobs of each "##### rules <delivery> <form>" block, per rule."""

import re
import sys
from collections import defaultdict

block = None
sums: dict[str, dict[str, dict[str, list[int]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
order: list[str] = []
for line in open(sys.argv[1], encoding="utf8"):
    if line.startswith("##### "):
        block = line[6:].strip()
        order.append(block)
        continue
    m = re.match(r"  (all|positions 1-\d+|positions \d+-\d+|not shrunk|shrunk)\s+summary (\d+)/(\d+)\s+files (\d+)/(\d+)\s+headings (\d+)/(\d+)", line)
    if not m or block is None:
        continue
    row = m.group(1)
    if row.startswith("positions"):
        row = "first half" if row.startswith("positions 1-") else "second half"
    for i, rule in enumerate(("summary", "files", "headings")):
        cell = sums[block][row][rule]
        cell[0] += int(m.group(2 + 2 * i))
        cell[1] += int(m.group(3 + 2 * i))
for block in order:
    print(block)
    for row in ("all", "first half", "second half", "not shrunk", "shrunk"):
        cells = sums[block][row]
        print(f"  {row:12} " + "  ".join(f"{rule} {cells[rule][0]}/{cells[rule][1]}" for rule in ("summary", "files", "headings")))
