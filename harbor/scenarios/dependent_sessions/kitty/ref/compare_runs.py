#!/usr/bin/env python3
"""Compares the reference outputs of three runs: out/run1, out/run2, out/run3.

    python compare_runs.py a1 a2 a3 b1 b2 c1 c2 c3 i1

Before comparing, what differs from run to run by its nature is taken out of every line: process ids, kitty's
times since its start, durations in milliseconds, the date and time in listings, the socket's number in
/proc/net/unix, the request counts in the X library's last message, the size of a JSON reply (it holds pids).
Prints, for every task, "same" or the lines that differ.
"""

import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
RULES = [
    (r"^\[\d+\.\d+\] ", "[t] "),
    (r"(\s)\[\d+\.\d+\] ", r"\1[t] "),
    (r"\|\[\d+\.\d+\] ", "|[t] "),
    (r"\bpid \d+", "pid N"),
    (r"\(pid \d+\)", "(pid N)"),
    (r"kitty \d+\b", "kitty N"),
    (r"KITTY_PID=\d+", "KITTY_PID=N"),
    (r"kitty's pid is \d+", "kitty's pid is N"),
    (r"^\s*\d+ (Ssl|Tsl|S|Sl|Ss) ", "N STAT "),
    (r"running with this path: \d+ ", "running with this path: N "),
    (r"process list: \d+ \(child of \d+\)", "process list: N (child of N)"),
    (r"after \d+ ms", "after N ms"),
    (r"[A-Z][a-z]{2} +\d+ \d{2}:\d{2}", "<date>"),
    (r"00010000 0001 01 \d+ ", "00010000 0001 01 N "),
    (r"after \d+ requests \(\d+ known processed\)", "after N requests (N known processed)"),
    (r"\d+ bytes of JSON", "N bytes of JSON"),
    (r"line \d+: +\d+ Killed", "line N: N Killed"),
    (r"total \d+", "total N"),
]


def plain(path):
    with open(path, encoding="utf8") as f:
        text = f.read()
    lines = []
    for line in text.split("\n"):
        for pattern, to in RULES:
            line = re.sub(pattern, to, line)
        lines.append(line)
    return lines


bad = 0
for task in sys.argv[1:]:
    runs = [plain(os.path.join(here, "out", "run%d" % n, task + ".txt")) for n in (1, 2, 3)]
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
