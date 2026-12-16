#!/usr/bin/env python3
"""Compares the reference outputs of three runs: out/run1, out/run2, out/run3.

    python compare_runs.py a1 a2 a3 b1 b2 c1 c2 c3 i1

The scripts print nothing that differs from run to run by its nature (no process ids, no clock times; the
identifiers the stand-in gives to products are counted from one), except the fingerprint of the key that a1.sh
makes anew in every run (E9): fingerprints other than the partner's fixed one are replaced before comparing.
Prints, for every task, "same" or the lines that differ.
"""

import os
import re
import sys

PARTNER = "SHA256:JGeek0cx+JAPhXL9sEnnKwEiP3vhSQBWuPaAM34XNM4"


def norm(line):
    return re.sub(r"SHA256:[A-Za-z0-9+/]{43}", lambda m: m.group(0) if m.group(0) == PARTNER else "SHA256:<made anew>", line)

here = os.path.dirname(os.path.abspath(__file__))
bad = 0
for task in sys.argv[1:]:
    runs = []
    for n in (1, 2, 3):
        with open(os.path.join(here, "out", "run%d" % n, task + ".txt"), encoding="utf8") as f:
            runs.append([norm(x) for x in f.read().split("\n")])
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
