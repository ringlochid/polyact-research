#!/usr/bin/env python3
"""Compares the outputs of the reference scripts over the runs in out/: prints, for each script, whether the runs
agree once the application's start-up lines are left out, and the lines that differ if they do not.

    python compare_runs.py [run1 run2 run3]
"""
import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
runs = sys.argv[1:] or ["run1", "run2", "run3"]
NOISE = re.compile(r"^>>>|^MAX_NB|^WARNING: Use a temp|^Upload files|init logging|load words file")


def lines(run, name):
    with open(os.path.join(here, "out", run, name), encoding="utf8") as f:
        return [line.rstrip() for line in f if not NOISE.search(line)]


for name in sorted(os.listdir(os.path.join(here, "out", runs[0]))):
    if name == "times.txt":
        continue
    texts = [lines(run, name) for run in runs]
    if all(text == texts[0] for text in texts):
        print("%s: the %d runs agree (%d lines)" % (name, len(runs), len(texts[0])))
        continue
    print("%s: DIFFERENT" % name)
    for i, line in enumerate(texts[0]):
        others = [text[i] if i < len(text) else "<missing>" for text in texts[1:]]
        if any(other != line for other in others):
            print("   %s: %s" % (runs[0], line[:160]))
            for run, other in zip(runs[1:], others):
                if other != line:
                    print("   %s: %s" % (run, other[:160]))
