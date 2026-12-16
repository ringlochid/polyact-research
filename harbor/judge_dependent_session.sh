#!/bin/bash
# Grades the answers of a session with dependencies with the QnA grader of the session's task: the official
# evaluate_answer.py, judge prompts and judge settings, with each question's own rubrics.
#
#   judge_dependent_session.sh <session file> <answers folder> <out folder> [question id]
#
# <answers folder> holds <id>.txt for the questions that were answered (a job's <trial>/agent/answers). For every
# question the grader runs in a container of the task's image, as Harbor runs it, and leaves its report in
# <out>/<id>/verifier. The judge is reached through the forwarder (judge_forward.sh start), with the settings
# Harbor gives a QnA task's grader (~/.polyact/judge-verifier.env; the task.toml's default effort).
#
# With a question id only that question is graded again; the summary still covers all of them.
#
# Environment: POLYACT_BENCH (default ~/bench).
set -u
SESSION=$1; ANSWERS=$2; OUT=$3; ONLY=${4:-}
R=$(cd "$(dirname "$0")" && pwd)
. "$R/benchmarks.sh"
benchmark qna dev
ENV_FILE=$HOME/.polyact/judge-verifier.env
[ -f "$ENV_FILE" ] || { echo "no $ENV_FILE: run judge_forward.sh start" >&2; exit 2; }
TASK=$(python3 "$R/dependent_session.py" task "$SESSION") || exit 2
IMAGE=$(awk -F'"' '/^docker_image/ { print $2 }' "$TASKS/$TASK/task.toml")
[ -n "$IMAGE" ] || { echo "no docker_image in $TASKS/$TASK/task.toml" >&2; exit 2; }
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
python3 "$R/dependent_session.py" tests "$SESSION" "$TASKS/$TASK/tests" "$OUT" || exit 2
# What the task.toml's [verifier.env] gives the grader when the env file does not set it.
EFFORT=()
grep -q '^JUDGE_REASONING_EFFORT=' "$ENV_FILE" || EFFORT=(-e JUDGE_REASONING_EFFORT=high)
for TESTS in "$OUT"/*/tests; do
	ID=$(basename "$(dirname "$TESTS")")
	[ -z "$ONLY" ] || [ "$ID" = "$ONLY" ] || continue
	mkdir -p "$OUT/$ID/agent" "$OUT/$ID/verifier"
	# An earlier grading's report must not stand for this one.
	find "$OUT/$ID/verifier" -mindepth 1 -delete
	[ -f "$ANSWERS/$ID.txt" ] && cp "$ANSWERS/$ID.txt" "$OUT/$ID/agent/answer.txt"
	docker run --rm --env-file "$ENV_FILE" "${EFFORT[@]}" \
		-v "$TESTS:/tests" -v "$OUT/$ID/agent:/logs/agent" -v "$OUT/$ID/verifier:/logs/verifier" \
		"$IMAGE" bash /tests/test.sh > "$OUT/$ID/grader.out" 2>&1
	echo "$ID: grader exit $?"
done
python3 "$R/dependent_session.py" summary "$SESSION" "$OUT"
