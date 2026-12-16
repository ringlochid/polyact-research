#!/usr/bin/env python3
"""Compares the reference outputs of three runs: out/run1, out/run2, out/run3.

    python compare_runs.py a1 a2 a3 b1 b2

Before comparing, what differs from run to run by its nature is taken out of every line: times and dates, the
identifiers maddy gives messages, the random names of message files, UIDVALIDITY values, the Message-ID the test
client makes, the port a client connected from. Prints, for every task, "same" or the lines that differ.
"""

import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
RULES = [
    (r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", "<time>"),
    (r"[A-Z][a-z]{2}, \d{1,2} [A-Z][a-z]{2} \d{4}", "<date>"),
    (r"\d{2}:\d{2}:\d{2}( \+0000)?", "<time>"),
    (r"\b[0-9a-f]{32}\b", "<file>"),
    (r"id [0-9a-f]{8};", "id <id>;"),
    (r"msg ID = [0-9a-f]{8}", "msg ID = <id>"),
    (r'"msg_id":"[0-9a-f]{8}"', '"msg_id":"<id>"'),
    (r"UIDVALIDITY \d+", "UIDVALIDITY <n>"),
    (r"<\d+\.\d+@client", "<n@client"),
    (r'"conn": \d+', '"conn": <n>'),
    (r'"src_ip":"[^"]*"', '"src_ip":"<address>"'),
]


def plain(path):
    with open(path, encoding="utf8") as f:
        text = f.read()
    for pattern, to in RULES:
        text = re.sub(pattern, to, text)
    return text.split("\n")


# What differs from run to run by its nature in A2: whether maddyctl has passed a change on before it ends. The lines
# that show it (maddyctl's own message, what the connected client was told) are counted and left out of the comparison.
RACE = {"a2": re.compile(r"IMAP update pipe push failed|^  \* \d+ (EXISTS|EXPUNGE)$|^the connected client was told:")}

bad = 0
for task in sys.argv[1:]:
    runs = [plain(os.path.join(here, "out", "run%d" % n, task + ".txt")) for n in (1, 2, 3)]
    if task in RACE:
        left_out = [sum(1 for line in run if RACE[task].search(line)) for run in runs]
        runs = [[line for line in run if not RACE[task].search(line)] for run in runs]
        print("%s: lines left out of the comparison in the three runs: %s" % (task, left_out))
    if runs[0] == runs[1] == runs[2]:
        print("%s: same (%d lines)" % (task, len(runs[0])))
        continue
    bad += 1
    print("%s: differs" % task)
    for n in (1, 2):
        for number, (a, b) in enumerate(zip(runs[0], runs[n]), 1):
            if a != b:
                print("  line %d, run 1: %s" % (number, a[:150]))
                print("  line %d, run %d: %s" % (number, n + 1, b[:150]))
        if len(runs[0]) != len(runs[n]):
            print("  run 1 has %d lines, run %d has %d" % (len(runs[0]), n + 1, len(runs[n])))
sys.exit(1 if bad else 0)
