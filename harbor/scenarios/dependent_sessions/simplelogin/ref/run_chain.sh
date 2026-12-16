#!/bin/bash
# Runs the reference scripts given (a1 a2 a3 b1 b2 c1 c2 c3 i1), in that order, in this container. Each one's
# output goes to /tmp/lab/evidence/<name>.txt; times.txt has how long each took.
mkdir -p /tmp/lab/evidence
for name in "$@"; do
	start=$(date +%s)
	bash /tmp/src/ref/$name.sh > /tmp/lab/evidence/$name.txt 2>&1
	echo "$name $(( $(date +%s) - start )) s" >> /tmp/lab/evidence/times.txt
done
