#!/usr/bin/env python3
"""Compares the reference outputs of the three clean runs (out/run1, run2, run3), task by task, after taking out
what differs from run to run by nature: clock times, the day's date, counts of seconds, how many entries were in
the queue at one moment, and which of the waiting letters happened to be with the worker when it was stopped (how
many of them is compared).

    python compare_runs.py            prints "same" or the differing lines for every task
"""
import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
TASKS = ["c1", "c2", "c3", "a1", "a2", "a3", "b1", "b2", "i1"]


def normal(line: str) -> str:
    line = re.sub(r"\b\d\d:\d\d:\d\d\b", "TIME", line)
    line = re.sub(r"\b20\d\d-\d\d-\d\d\b", "DATE", line)
    line = re.sub(r"after about \d+ s", "after about N s", line)
    line = re.sub(r"waiting in the queue: \d+", "waiting in the queue: N", line)
    # how far the OCR had got when the worker was killed
    line = re.sub(r"holds: \d+ files, \d+ KB: work files", "holds: N files, N KB: work files", line)
    line = re.sub(r"\(\d+ of the 40 pages", "(N of the 40 pages", line)
    if "Adding " in line:
        # which of the waiting letters were with the worker when it was stopped differs from run to run
        line = re.sub(r"/([kt])[1-4]\.txt", r"/#.txt", line)
    return line.rstrip()


def read(run: int, task: str):
    path = os.path.join(here, "out", "run%d" % run, task + ".txt")
    with open(path, encoding="utf8") as f:
        return [normal(line) for line in f.read().split("\n")]


different = 0
for task in TASKS:
    runs = [read(n, task) for n in (1, 2, 3)]
    if runs[0] == runs[1] == runs[2]:
        print("%s: same in the three runs (%d lines)" % (task, len(runs[0])))
        continue
    different += 1
    print("%s: differs" % task)
    for n in (2, 3):
        a, b = runs[0], runs[n - 1]
        only_a = [line for line in a if line not in b]
        only_b = [line for line in b if line not in a]
        for line in only_a[:12]:
            print("   run1 only: %s" % line[:170])
        for line in only_b[:12]:
            print("   run%d only: %s" % (n, line[:170]))
sys.exit(1 if different else 0)
