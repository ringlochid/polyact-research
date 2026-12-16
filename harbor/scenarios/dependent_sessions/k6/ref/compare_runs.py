#!/usr/bin/env python3
"""Compares the reference outputs of three runs: out/run1, out/run2, out/run3.

    python compare_runs.py a1 a2 a3 b1 b2 c1 c2 c3 i1

The scripts print nothing that differs from run to run by its nature (no process ids, no clock times; the
identifiers the stand-in gives to products are counted from one). Prints, for every task, "same" or the lines
that differ.
"""

import os
import re
import sys

# A2.E4c prints the endpoints of runs whose random choice is not seeded on purpose: they differ by their nature.
RANDOM = re.compile(r"^(    top run \d: ).*$")

here = os.path.dirname(os.path.abspath(__file__))
bad = 0
for task in sys.argv[1:]:
    runs = []
    for n in (1, 2, 3):
        with open(os.path.join(here, "out", "run%d" % n, task + ".txt"), encoding="utf8") as f:
            runs.append([RANDOM.sub(r"\1<random>", line) for line in f.read().split("\n")])
    if runs[0] == runs[1] == runs[2]:
        print("%s: same (%d lines)" % (task, len(runs[0])))
        continue
    bad += 1
    print("%s: differs" % task)
    for n in (1, 2):
        for number, (a, b) in enumerate(zip(runs[0], runs[n]), 1):
            if a != b:
                print("  line %d, run 1: %s" % (number, a[:170]))
                print("  line %d, run %d: %s" % (number, n + 1, b[:170]))
        if len(runs[0]) != len(runs[n]):
            print("  run 1 has %d lines, run %d has %d" % (len(runs[0]), n + 1, len(runs[n])))
sys.exit(1 if bad else 0)
