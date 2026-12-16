#!/bin/bash
# Runs reference scripts one after another in the container, each starting from what the ones before left (the
# session's questions share one container). The output of each is /tmp/lab/evidence/<task>.txt.
#   run_chain.sh c1 c2 c3 a1 a2 a3 b1 b2 i1
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
for task in "$@"; do
	start=$SECONDS
	echo "$(date -u +%H:%M:%S) $task starts"
	bash "$HERE/$task.sh" > "/tmp/lab-$task.out" 2>&1
	echo "$(date -u +%H:%M:%S) $task ended with exit $? after $((SECONDS - start)) seconds"
done
echo "chain done"
