#!/bin/bash
# Runs every question that needs earlier ones alone, three ways, to show what it takes from the earlier work and
# from where (dependent_session.py alone). On the machine, in the deployed tree:
#
#   alone_runs.sh <tag> <session file> <answers folder> [question ids...]
#
# <answers folder> holds the answers of a run of the whole session; the snapshots dep-snap:q<n> (the session's
# container as it was when question n had been answered) must exist for the mode `snapshot`. Jobs are named
# alone-<tag>-<mode>-<id>; they are started 5 seconds apart and run at the same time.
set -u
TAG=$1; SESSION=$2; ANSWERS=$3; shift 3
R=$(cd "$(dirname "$0")/../../.." && pwd)
. "$R/benchmarks.sh"
benchmark qna dev
TASK=$(python3 "$R/dependent_session.py" task "$SESSION")
OUT=~/runs/alone/$TAG
for MODE in questions log snapshot; do
	python3 "$R/dependent_session.py" alone "$SESSION" "$ANSWERS" "$OUT/$MODE" $MODE > /dev/null
done
IDS=${*:-$(ls "$OUT/log")}
for ID in $IDS; do
	N=${ID#q}; BEFORE=$((N - 1))
	SNAP=~/bench-snap/q$BEFORE
	if [ ! -d "$SNAP/$TASK" ]; then
		mkdir -p "$SNAP" && cp -r "$TASKS/$TASK" "$SNAP/" && sed -i "s|^docker_image = .*|docker_image = \"dep-snap:q$BEFORE\"|" "$SNAP/$TASK/task.toml"
	fi
	for MODE in questions log snapshot; do
		JOB=alone-$TAG-$MODE-$ID
		if [ $MODE = snapshot ]; then export POLYACT_DEP_TASKS=$SNAP; else unset POLYACT_DEP_TASKS; fi
		setsid nohup bash "$R/run_dependent_session.sh" "$JOB" "$OUT/$MODE/$ID/session.json" S > ~/runs/$JOB.out 2>&1 < /dev/null &
		echo "started $JOB"
		sleep 5
	done
done
