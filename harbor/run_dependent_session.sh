#!/bin/bash
# One session with dependencies (experiment_plan.md 7.1): the questions of a session file, all in the container
# of one QnA task, as one PolyAct process (polyact_session.py with one trial and the session's messages).
#
#   run_dependent_session.sh <job-name> <session file> <form>
#
# <form> is P, S, S+sub (S with the subagent tool and the line of subagent_line.txt before the questions), or one
# of the external controls on development sessions: stock (the pinned, unmodified pi, stock_pi_session.py) and
# stock+sub (stock pi with its subagent example and the same line). The controls get the single agent's messages.
#
# The settings are the QnA sessions' (experiment.sh): the 60k window, the task's own time limit for every
# question (so the session may take that limit times its questions), medium reasoning effort. The task's own
# grader finds no answer where it looks and scores 0; the session's answers are in
# <runs>/jobs/<job>/<trial>/agent/answers and are graded by judge_dependent_session.sh.
#
# Environment: POLYACT_MODEL (default openai-codex/gpt-6.1-sol), POLYACT_EFFORT (default medium), POLYACT_RUNS
# (default ~/runs), POLYACT_BENCH (default ~/bench). The job's log is <runs>/<job-name>.log; its last line is
# "exit <code>".
set -u
JOB=$1; SESSION=$2; FORM=$3
case "$FORM" in
  P|S) AGENT=polyact_session:PolyActSession; AS=$FORM; SETTINGS="--ak form=$FORM" ;;
  S+sub) AGENT=polyact_session:PolyActSession; AS=S; SETTINGS="--ak form=S --ak subagent=on" ;;
  stock) AGENT=stock_pi_session:StockPiSession; AS=S; SETTINGS="" ;;
  stock+sub) AGENT=stock_pi_session:StockPiSession; AS=S; SETTINGS="--ak subagent=on" ;;
  *) echo "unknown form $FORM" >&2; exit 2 ;;
esac
RUNS=${POLYACT_RUNS:-~/runs}
MODEL=${POLYACT_MODEL:-openai-codex/gpt-6.1-sol}
R=$(cd "$(dirname "$0")" && pwd)
. "$R/benchmarks.sh"
benchmark qna dev
# POLYACT_DEP_TASKS: another folder with the session's task, for a copy of the task whose image is a snapshot of a
# container (dependent_session.py alone, mode snapshot).
TASKS=${POLYACT_DEP_TASKS:-$TASKS}
TASK=$(python3 "$R/dependent_session.py" task "$SESSION") || exit 2
QUESTIONS=$(python3 "$R/dependent_session.py" count "$SESSION") || exit 2
[ -d "$TASKS/$TASK" ] || { echo "no task $TASK in $TASKS" >&2; exit 2; }
limits "$(agent_limit "$TASKS/$TASK")"
mkdir -p "$RUNS/lists"
MESSAGES=$RUNS/lists/$JOB-messages.json
python3 "$R/dependent_session.py" messages "$SESSION" "$AS" "$MESSAGES" || exit 2
case "$FORM" in *sub) SETTINGS="$SETTINGS --ak constraints_file=$R/subagent_line.txt" ;; esac
# The limit on one node's model calls is PolyAct's; stock pi has none.
case "$FORM" in P|S|S+sub) SETTINGS="$SETTINGS --ak turns_per_task=$TURNS" ;; esac
cd "$RUNS" || exit 2
echo "tasks: 1 (questions: $QUESTIONS)" > "$RUNS/$JOB.log"
echo "build: $(git -C "$R" rev-parse --short HEAD) $(git -C "$R" tag --points-at HEAD | xargs)" >> "$RUNS/$JOB.log"
echo "machine: $(lscpu | sed -n "s/^Model name: *//p"), $(nproc) cores, $(free -g | awk "/Mem:/ {print \$2}") GB" >> "$RUNS/$JOB.log"
# The session has one trial, so polyact_session.py's time per task is the whole session's: the question's limit
# times the number of questions. Harbor's own limit on the agent is the task's times the multiplier.
PYTHONPATH="$R" ~/harbor-venv/bin/harbor run -p "$TASKS" -i "$TASK" -e docker -n 1 \
  -a "$AGENT" -m "$MODEL" --ak reasoning_effort=${POLYACT_EFFORT:-medium} --ak session_size=1 \
  $SETTINGS --ak window_tokens=60000 --ak minutes_per_task=$((STOP * QUESTIONS)) \
  --ak messages_file="$MESSAGES" $MORE --agent-timeout-multiplier $((QUESTIONS + 1)) \
  --job-name "$JOB" >> "$RUNS/$JOB.log" 2>&1
echo "exit $?" >> "$RUNS/$JOB.log"
