"""Counts how many different request bodies the stand-in endpoint got among the requests it answered a given way.

    python hook_bodies.py <dir of the receiver> <answer, for example 204>
"""
import os
import sys

base, answer = sys.argv[1], sys.argv[2]
numbers = []
with open(os.path.join(base, "hook.log")) as f:
    for line in f:
        words = line.split()
        if len(words) > 5 and words[1] == "request" and words[3].startswith("(") and words[5] == answer:
            numbers.append(int(words[2]))
bodies = set()
for n in numbers:
    with open(os.path.join(base, "events", "%04d.bin" % n), "rb") as f:
        bodies.add(f.read())
print("%d (of %d requests)" % (len(bodies), len(numbers)))
