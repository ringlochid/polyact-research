#!/bin/bash
# One Harbor job of single tasks: lines <first>..<last> of a task list, <concurrency> at a time.
#
#   run_job.sh <job-name> <agent import path> <task list file> <first> <last> <concurrency> [extra harbor args]
#   e.g. run_job.sh p-dev20 polyact_agent:PolyAct splits/swebench_pro_v2_dev_single.txt 1 20 4 "--ak form=P"
#
# Environment: POLYACT_MODEL (default openai-codex/gpt-6-luna), POLYACT_EFFORT (the reasoning effort, default
# medium), POLYACT_TASKS (default the SWE-bench Pro V2 tasks), POLYACT_RUNS (default ~/runs). The job's log is <runs>/<job-name>.log; its last line is "exit <code>".
set -u
JOB=$1; AGENT=$2; LIST=$3; FIRST=$4; LAST=$5; N=$6; EXTRA=${7:-}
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
# The harness runs inside the task's container and calls the model from there.
PYTHONPATH="$HERE" ~/harbor-venv/bin/harbor run -p "$TASKS" $ARGS -e docker -n "$N" \
  -a "$AGENT" -m "$MODEL" --ak reasoning_effort=${POLYACT_EFFORT:-medium} $EXTRA --allow-agent-host chatgpt.com \
  --job-name "$JOB" >> "$RUNS/$JOB.log" 2>&1
echo "exit $?" >> "$RUNS/$JOB.log"
