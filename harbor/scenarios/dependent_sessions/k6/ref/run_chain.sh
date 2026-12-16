#!/bin/bash
# Runs reference scripts one after another in the container, each starting from what the one before left (the
# session's questions share one container). The output of each is /tmp/k6-ref/out/<task>.txt.
#   run_chain.sh a1 a2 a3 b1 b2 c1 c2 c3 i1
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p /tmp/k6-ref/out
for task in "$@"; do
	start=$SECONDS
	echo "$(date -u +%H:%M:%S) $task starts"
	bash "$HERE/$task.sh" > "/tmp/k6-ref/out/$task.txt" 2>&1
	echo "$(date -u +%H:%M:%S) $task ended with exit $? after $((SECONDS - start)) seconds"
done
pkill -TERM -f "node /tmp/k6" 2>/dev/null
echo "chain done"
