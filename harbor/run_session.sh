#!/bin/bash
# One stitched session: lines <first>..<last> of a task list become one PolyAct process (polyact_session.py).
#
#   run_session.sh <job-name> <task list file> <first> <last> [extra harbor args, e.g. "--ak form=S"]
#
# Environment: POLYACT_MODEL (default openai-codex/gpt-6-luna), POLYACT_EFFORT (the reasoning effort, default
# medium), POLYACT_TASKS (default the SWE-bench Pro V2 tasks), POLYACT_RUNS (default ~/runs), POLYACT_SESSION_AGENT
# (default polyact_session:PolyActSession; stock_pi_session:StockPiSession for the external control). The job's
# log is <runs>/<job-name>.log; its last line is "exit <code>".
set -u
JOB=$1; LIST=$2; FIRST=$3; LAST=$4; EXTRA=${5:-}
RUNS=${POLYACT_RUNS:-~/runs}
TASKS=${POLYACT_TASKS:-~/SWE-bench_Pro-os/v2/tasks}
MODEL=${POLYACT_MODEL:-openai-codex/gpt-6-luna}
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$RUNS" || exit 2
# Without -i filters Harbor runs every task of the dataset, so an empty selection must never start a job.
[ -f "$LIST" ] || { echo "no task list: $LIST" >&2; exit 2; }
COUNT=$(sed -n "${FIRST},${LAST}p" "$LIST" | grep -c .)
[ "$COUNT" -gt 0 ] || { echo "no tasks selected from $LIST" >&2; exit 2; }
ARGS=$(sed -n "${FIRST},${LAST}p" "$LIST" | sed 's/^/-i /' | tr '\n' ' ')
echo "tasks: $COUNT" > "$RUNS/$JOB.log"
# Which harness produced the job: results of different builds must not end up in one table.
echo "build: $(git -C "$HERE" rev-parse --short HEAD) $(git -C "$HERE" tag --points-at HEAD | xargs)" >> "$RUNS/$JOB.log"
# The processor the job ran on: a task's forms run on one machine (experiment_plan.md 9.1), and a stopped machine
# may come back on a host of another family.
echo "machine: $(lscpu | sed -n "s/^Model name: *//p"), $(nproc) cores, $(free -g | awk "/Mem:/ {print \$2}") GB" >> "$RUNS/$JOB.log"
# The agent's time is the single task's times the number of tasks, plus one share for the containers to start.
# The tests keep the task's own time limit: a test run that hangs on the agent's change would otherwise hold
# the job for hours. The session has its trials graded four at a time (--ak graders_at_once), not all at once.
#
# Harbor asks Docker whether the kernel can filter a container's network by running a container, and gives that
# thirty seconds. On a busy machine it has taken longer; Harbor then
# refuses every task of the job before one has started ("cannot change network policy after start"). Nothing
# has run by then, so the job is started again, twice at most.
for ATTEMPT in 1 2 3; do
  PYTHONPATH="$HERE" ~/harbor-venv/bin/harbor run -p "$TASKS" $ARGS -e docker -n "$COUNT" \
    -a "${POLYACT_SESSION_AGENT:-polyact_session:PolyActSession}" -m "$MODEL" --ak reasoning_effort=${POLYACT_EFFORT:-medium} --ak session_size="$COUNT" $EXTRA \
    --agent-timeout-multiplier $((COUNT + 1)) \
    --job-name "$JOB" >> "$RUNS/$JOB.log" 2>&1
  CODE=$?
  [ "$CODE" -ne 0 ] && [ "$ATTEMPT" -lt 3 ] || break
  tail -n 400 "$RUNS/$JOB.log" | grep -q "cannot change network policy after start" || break
  ls "$RUNS/jobs/$JOB"/*/result.json > /dev/null 2>&1 && break
  echo "attempt $ATTEMPT was refused before a task started; starting the job again" >> "$RUNS/$JOB.log"
  rm -rf "$RUNS/jobs/$JOB"
  sleep 60
done
echo "exit $CODE" >> "$RUNS/$JOB.log"
