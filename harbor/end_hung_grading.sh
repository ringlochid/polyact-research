#!/bin/bash
# Watch a machine for a grading run that hangs, and end it. A qutebrowser task of SWE-bench Pro did
# this: when the change is wrong, the official test run never exits, and the job waits until the task's
# fifty-minute limit. A test that has run longer than the limit below is ended; the task then counts as not
# solved, which is what the limit would have made of it.
#
#   end_hung_grading.sh [seconds a test may run; default 420]     runs until it is killed
#
# Start it once per machine, detached: setsid nohup bash end_hung_grading.sh < /dev/null >> ~/runs/hung.log 2>&1 &
LIMIT=${1:-420}
while true; do
	for container in $(docker ps --format "{{.Names}}" | grep "qutebrowser.*env-main-1"); do
		seconds=$(docker exec "$container" sh -c 'ps -eo etimes,args 2>/dev/null | grep "pytest -v --tb=short" | grep -v grep | head -1' 2>/dev/null | awk '{print $1}')
		if [ -n "$seconds" ] && [ "$seconds" -gt "$LIMIT" ]; then
			docker exec "$container" sh -c 'kill $(ps -eo pid,args | grep "pytest -v --tb=short" | grep -v grep | awk "{print \$1}")'
			echo "$(date -u +%FT%TZ) ended a test that ran $seconds s in $container"
		fi
	done
	sleep 30
done
