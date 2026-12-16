#!/usr/bin/env python3
"""Reads the output of a reference script on standard input and prints it with the things that differ from run to
run by their nature replaced: version ids (UUIDs) become <id-1>, <id-2>, ... in the order in which they first
appear, so that the same id keeps the same name; clock times and transfer speeds are dropped."""
import re
import sys

names = {}


def name(match):
    key = match.group(0)
    if key not in names:
        names[key] = "<id-%d>" % (len(names) + 1)
    return names[key]


for line in sys.stdin:
    line = line.rstrip("\n")
    if re.match(r"^\s*(Total: .* Transferred|`.*` -> `.*`$)", line) or "Speed:" in line:
        continue
    line = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", name, line)
    line = re.sub(r"\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(\.\d+)?( UTC|Z)?\]?", "[time]", line)
    line = re.sub(r"\w{3}, \d\d \w{3} \d{4} \d\d:\d\d:\d\d GMT", "[time]", line)
    print(line)
