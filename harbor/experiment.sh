#!/bin/bash
# The runs of the experiment (docs/experiment_plan.md, sections 7 and 8), and the same runs on the development
# tasks before the harness is frozen (section 8.4). Run on a machine that setup_machine.sh prepared, from the
# checkout of the build under test, after preflight.py:
#
#   experiment.sh <part>...                    the evaluation tasks; jobs are named e-...
#   POLYACT_SET=dev experiment.sh <part>...    the development tasks; jobs are named d-...
#
# A part is one word with its arguments joined by colons. Its jobs run one after the other; a job whose log
# has ended is skipped, so a part that was interrupted can be started again. The forms of one comparison are
# jobs of the same part: they must run on the same machine, because the machines' processors differ and tests
# with time limits feel it. One machine runs one part at a time.
#
# Load. The jobs of a QnA part run side by side (JOBS_AT_ONCE in benchmarks.sh), so that the machine is 70% to 90%
# busy: one QnA job alone keeps it about 10% busy, and how much more a job adds depends on the services its
# repository's containers run. A job starts when fewer than JOBS_AT_ONCE of the part's jobs run, at least SETTLE
# seconds (POLYACT_SETTLE, default 180) after the part's last start, whose containers start first, and only if the
# processor was less than START_BELOW percent busy (POLYACT_START_BELOW, default 50) over the minute before; the
# part ends when all of its jobs have. Each start is written to experiment-load.log with the load it saw.
#
#   s:<tier>:<benchmark>:<pass>        S alone on the single tasks of tb, tbs, deepswe, qna or pro, for a
#                                      benchmark the plan has not assigned (except SWE-bench Pro for sol and
#                                      terra). The development check (section 8.4) does not need it: there S runs
#                                      with P, and a tier's benchmarks follow from S's rate in those runs
#                                      (section 5). Its jobs have the names of the S jobs of `single` and `pro`,
#                                      which then skip them
#   single:<tier>:<benchmark>:<pass>[:half1|half2|q1|q2|q3|q4]
#                                      S and P on the single tasks of tbs or qna (tb and deepswe go to no tier: see
#                                      `assigned` in benchmarks.sh). half1 runs the odd
#                                      lines of the task list, half2 the even ones (the lists are alphabetical);
#                                      the job names end in -half1 or -half2. q1 to q4 run every fourth line from
#                                      the first, second, third and fourth: four machines; names end in -q1 to -q4
#   qna:<tier>:<pass>[:<first>-<last>] one session for each QnA repository, given at once and one by one: S and P
#                                      (sol; the plan gives QnA's sessions to luna no more, only its single tasks).
#                                      With a range, only those repositories, counted in the order of the task
#                                      list (the evaluation list starts with the largest)
#   qna-curve:<tier>:<pass>            the curve over N (experiment_plan.md 4.4): the tasks of the QnA set's curve
#                                      list (make_bench_splits.py) as sessions of N = 6, 12 and 24 consecutive
#                                      lines, every N that splits them, given at once: S and P. N = 1 is their
#                                      single tasks in `single`, and the repository's whole session in `qna` one
#                                      more point
#   qna-window:<tier>                  the product's window (experiment_plan.md 7): the QnA sessions given at once,
#                                      S and P, at 272k instead of 60k; jobs named ...-w272
#   qna-smask:<tier>:<pass>[:<first>-<last>]
#                                      S-mask (experiment_plan.md 2, 7): S that first masks the tool outputs older
#                                      than its last 10 model calls, on the QnA single tasks and the sessions given
#                                      at once and one by one. With a range, only those repositories' sessions and
#                                      no single tasks (the check on the development tasks)
#   qna-constraints:<tier>:<pass>[:<first>-<last>]
#                                      side constraints (experiment_plan.md 7): the QnA sessions, at once and one by
#                                      one, S and P, with side_constraints.txt opening the first message;
#                                      check_constraints.py reads the answers. With a range, only those repositories
#   pro:<repository>:<pass>            SWE-bench Pro, luna: the repository's tasks as single tasks (S and P; only
#                                      when the plan gives them, `pro-single`) and as sessions: N = 5 and 10 at once,
#                                      20 and 40 one by one (at once N stops at 10: at 60k the message of twenty
#                                      tasks alone is past the log's line). The evaluation list has six repositories
#                                      of forty tasks; the development list two of thirty, ten at once and all
#                                      thirty one by one, and its forty single tasks go with repository 1
#   dep:<pass>                         sessions with dependencies (experiment_plan.md 7.1), sol: the development
#                                      set's three (maddy, paperless, simplelogin) or the evaluation's seven
#                                      (kitty, scapy, calypso, grafana, sftpgo, k6, minio), one job each form;
#                                      graded afterwards by judge_dependent_session.sh
#   free                               remove every task image no container uses, and the build cache
#
# Forms (experiment_plan.md 2, 7). The parts run P and S. Other forms run as well when POLYACT_CONTROLS names them,
# in the same part as P and S, so on the same machine:
#   ssub       the variant S+sub (S with the subagent tool, subagent_line.txt before the tasks): on the sessions of
#              `qna` and `pro`, Science's single tasks (`single:sol:tbs`) and `dep`. Part of the first version
#   stock      the external control stock pi, development tasks only: on single tasks (`single`, `pro`), on the
#              sessions of `qna` and `pro`, and on `dep`
#   stocksub   stock pi with its subagent example, development tasks only: where ssub runs
#   F, T       postponed (experiment_plan.md 11): F on single tasks of deepswe, qna and pro; T on sessions given
#              at once (pass 1)
#   steer      S with the messages steered (passes 1 and 2)
# S-mask, the product's window and the side constraints are parts of their own. The first version runs with
# POLYACT_CONTROLS=ssub; its development check (section 8.4) with POLYACT_CONTROLS="ssub stock stocksub".
#
# Windows (experiment_plan.md 6): every job gets its benchmark's window (`window_of`), 60k for all of them;
# `qna-window` alone sets another.
#
# Skip lists: harbor/splits/skip_<tier>.txt names the single tasks and sessions a tier does not run (the
# trufflehog for sol and luna; tasks and sessions the provider refused, experiment_plan.md 9.1). A
# repository whose tasks are all listed has no sessions either. A dry run prints the sessions it skips.
#
# <tier> is sol (GPT-6.1 Sol, strong), terra (GPT-6.1 Terra, mid-strong) or luna (GPT-6 Luna, mid); the models
# can be set with POLYACT_SOL, POLYACT_TERRA and POLYACT_LUNA. A part refuses a benchmark the plan has not assigned
# to its tier (`assigned` in benchmarks.sh), except `s`. Every task runs under its own time limit from its
# task.toml (benchmarks.sh); single tasks with different limits run as jobs of their own, named ...-m<minutes>.
#
# POLYACT_DRY=1 prints each job's command instead of running it (to check a part's jobs before a run).
#
# Disk. A SWE-bench Pro task image is about 3.5 GB, so a repository's forty take about 140 GB and the six
# repositories do not fit a machine together: run one repository's parts, fetch the results, then `free`
# before the next (the images are pulled again when a task needs them). DeepSWE's hundred images take about
# 180 GB. Terminal-Bench-Science builds an image for every task and leaves about 8.5 GB of build cache each:
# while a part runs, the cache is removed whenever less than LOW_DISK_GB is free.
#
# Afterwards: infra_failures.py for the trials to run again (as a job of their own, with run_job.sh and the
# list it prints), paired.py --ci for every comparison, split_table.py and process_numbers.py for the process.
set -u
R=$(cd "$(dirname "$0")" && pwd)
RUNS=${POLYACT_RUNS:-$HOME/runs}
SOL=${POLYACT_SOL:-openai-codex/gpt-6.1-sol}
TERRA=${POLYACT_TERRA:-openai-codex/gpt-6.1-terra}
LUNA=${POLYACT_LUNA:-openai-codex/gpt-6-luna}
DRY=${POLYACT_DRY:-}
SET=${POLYACT_SET:-eval}
case "$SET" in
eval) PREFIX=e ;;
dev) PREFIX=d ;;
*) echo "POLYACT_SET is eval or dev" >&2; exit 2 ;;
esac
. "$R/benchmarks.sh"

if [ -z "$DRY" ]; then
	(while true; do
		echo "$(date -u +%FT%TZ) load $(cut -d' ' -f1-3 /proc/loadavg) idle $(vmstat 5 2 | tail -1 | awk '{print $15}')% containers $(docker ps -q | wc -l) free $(df -h --output=avail / | tail -1 | tr -d ' ')"
		sleep 55
	done) >> "$RUNS/experiment-load.log" &
	SAMPLER=$!
	# The build cache only makes building an image again faster; the builder keeps what a running build uses.
	LOW_DISK_GB=60
	(while true; do
		sleep 300
		[ "$(df -BG --output=avail / | tail -1 | tr -dc '0-9')" -lt "$LOW_DISK_GB" ] && docker builder prune -af
	done) > /dev/null 2>&1 &
	DISK_GUARD=$!
	# Each loop's `sleep` is its child: ended with it, or it would outlive this script by minutes.
	trap 'pkill -P $SAMPLER; pkill -P $DISK_GUARD; kill $SAMPLER $DISK_GUARD 2>/dev/null' EXIT
	# QnA's graders call the judge through the subscription (judge_forward.sh). The forwarder keeps running
	# after this script, for trials run again by hand with run_job.sh.
	bash "$R/judge_forward.sh" start || exit 2
fi

model() {
	case "$1" in
	sol) echo "$SOL" ;;
	terra) echo "$TERRA" ;;
	luna) echo "$LUNA" ;;
	*) echo "unknown tier: $1 (sol, terra or luna)" >&2; exit 2 ;;
	esac
}
# need <tier> <benchmark>: stop unless the plan gives the benchmark to the tier.
need() {
	model "$1" > /dev/null
	assigned "$1" "$2" || { echo "the plan does not give $2 to $1 (benchmarks.sh, assigned)" >&2; exit 2; }
}
SETTLE=${POLYACT_SETTLE:-180}
START_BELOW=${POLYACT_START_BELOW:-50}
JOBS_AT_ONCE=1
# The part's jobs that run in the background, and when the last of them started.
PIDS=()
LAST_START=-100000

# busy: the percent of the processor in use over the next minute, from /proc/stat.
busy() {
	local before after
	before=$(awk '/^cpu / {print $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9, $5 + $6}' /proc/stat)
	sleep 60
	after=$(awk '/^cpu / {print $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9, $5 + $6}' /proc/stat)
	echo "$before $after" | awk '{total = $3 - $1; idle = $4 - $2; print (total > 0 ? int(100 * (total - idle) / total) : 0)}'
}

# prune: drop the jobs that have ended from PIDS.
prune() {
	local PID ALIVE=()
	for PID in "${PIDS[@]}"; do kill -0 "$PID" 2> /dev/null && ALIVE+=("$PID"); done
	PIDS=("${ALIVE[@]}")
}

# run <script> <job> <arguments>: one job, or its command when POLYACT_DRY is set. With JOBS_AT_ONCE above 1 the
# job runs in the background once the load lets it start (see Load above).
run() {
	local AS=${POLYACT_SESSION_AGENT:-}
	if [ -n "$DRY" ]; then
		echo "POLYACT_MODEL=$POLYACT_MODEL POLYACT_TASKS=$POLYACT_TASKS${AS:+ POLYACT_SESSION_AGENT=$AS} $*"
		return
	fi
	if [ "$JOBS_AT_ONCE" -le 1 ]; then
		POLYACT_MODEL="$POLYACT_MODEL" POLYACT_TASKS="$POLYACT_TASKS" POLYACT_SESSION_AGENT="$AS" bash "$@"
		return
	fi
	local LOAD="-"
	while :; do
		prune
		if [ "${#PIDS[@]}" -lt "$JOBS_AT_ONCE" ] && [ $((SECONDS - LAST_START)) -ge "$SETTLE" ]; then
			[ "${#PIDS[@]}" -eq 0 ] && break
			LOAD=$(busy)
			[ "$LOAD" -lt "$START_BELOW" ] && break
		else
			sleep 20
		fi
	done
	POLYACT_MODEL="$POLYACT_MODEL" POLYACT_TASKS="$POLYACT_TASKS" POLYACT_SESSION_AGENT="$AS" bash "$@" &
	echo "$(date -u +%FT%TZ) start $2 beside ${#PIDS[@]} other jobs, processor $LOAD% busy" >> "$RUNS/experiment-load.log"
	PIDS+=("$!")
	LAST_START=$SECONDS
}
ended() { grep -q '^exit' "$RUNS/$1.log" 2> /dev/null; }
lower() { echo "$1" | tr 'A-Z' 'a-z'; }

# The parts run P and S. POLYACT_CONTROLS names the other forms to run as well, space-separated (see Forms above).
CONTROLS=${POLYACT_CONTROLS:-}
wants() { case " $CONTROLS " in *" $1 "*) return 0 ;; esac; return 1; }
if [ "$SET" = eval ] && { wants stock || wants stocksub; }; then
	echo "stock and stocksub are external controls of the development tasks only (experiment_plan.md 2)" >&2
	exit 2
fi

# form_name <form>: the form as it stands in job names.
form_name() {
	case "$1" in
	S+sub) echo ssub ;;
	stock+sub) echo stocksub ;;
	*) lower "$1" ;;
	esac
}

# more_forms <where>: the forms POLYACT_CONTROLS adds beside P and S (experiment_plan.md 2, 7, 8.4). S+sub (ssub) on
# sessions, sessions with dependencies and Science's single tasks; on the development tasks stock pi (stock) on
# single tasks, sessions and sessions with dependencies, and stock pi + subagent (stocksub) where S+sub runs.
# <where> is single (QnA's and SWE-bench Pro's single tasks), tbs, sessions or dep.
more_forms() {
	local FORMS=""
	case "$1" in tbs | sessions | dep) wants ssub && FORMS="$FORMS S+sub" ;; esac
	if [ "$SET" = dev ]; then
		wants stock && FORMS="$FORMS stock"
		case "$1" in tbs | sessions | dep) wants stocksub && FORMS="$FORMS stock+sub" ;; esac
	fi
	echo $FORMS
}

# The agent and the arguments of a form: AGENT (empty: the PolyAct agent of the run script) and FORM_ARGS.
# S+sub is form S with the subagent tool and the line that allows subagents before the tasks; stock pi has no
# form, and no limits of its own (OWN_LIMITS empty): Harbor's agent timeout holds it.
form_settings() {
	local LINE="--ak constraints_file=$R/subagent_line.txt"
	AGENT="" FORM_ARGS="--ak form=$1" OWN_LIMITS=yes
	case "$1" in
	S+sub) FORM_ARGS="--ak form=S --ak subagent=on $LINE" ;;
	stock) AGENT=stock FORM_ARGS="" OWN_LIMITS="" ;;
	stock+sub) AGENT=stock FORM_ARGS="--ak subagent=on $LINE" OWN_LIMITS="" ;;
	esac
}

# window_of <benchmark>: the context window of the benchmark's jobs (experiment_plan.md 6): 60k for every
# benchmark, single tasks and sessions alike. 272k, the window GPT-6.1 Sol has at the API's standard price tier,
# is a variant (`qna-window`).
window_of() {
	echo 60000
}

# The window as an argument, unless the extra arguments already set one (the window parts of the earlier plan).
window_arg() {
	case "$2" in
	*window_tokens=*) ;;
	*) echo "--ak window_tokens=$1" ;;
	esac
}

# skipped_tasks <tier>: the single tasks the tier's skip list leaves out (harbor/splits/skip_<tier>.txt).
skipped_tasks() {
	[ -f "$R/splits/skip_$1.txt" ] || return 0
	awk '$1 == "task" { print $2 }' "$R/splits/skip_$1.txt"
}

# skipped_session <tier> <session> <first> <last>: whether the skip list leaves the session out, by its name or
# because every task of LIST's lines first to last is left out.
skipped_session() {
	if [ -f "$R/splits/skip_$1.txt" ] && awk -v s="$2" '$1 == "session" && $2 == s { found = 1 } END { exit !found }' "$R/splits/skip_$1.txt"; then
		return 0
	fi
	[ -z "$(sed -n "$3,$4p" "$LIST" | grep -v -x -F -f <(skipped_tasks "$1"))" ]
}

# picked: the lines of LIST that `singles` runs, FIRST to LAST and every STEP-th of them, only the line numbers
# in ONLY when the part sets it (comma-separated), without the ones the tier's skip list leaves out (the locals
# FIRST, LAST, STEP and TIER of `singles`).
picked() {
	awk -v f="$FIRST" -v l="$LAST" -v s="$STEP" -v only="$ONLY" '
		BEGIN { n = split(only, wanted, ","); for (i = 1; i <= n; i++) keep[wanted[i]] = 1 }
		NR >= f && NR <= l && (NR - f) % s == 0 && (only == "" || NR in keep)' "$LIST" |
		grep -v -x -F -f <(skipped_tasks "$TIER")
}

# rounds <file of task names>: how many rounds the tasks take at `at_once_declared` of them at a time.
rounds() {
	local TASKS_IN AT
	TASKS_IN=$(grep -c . "$1")
	AT=$(at_once_declared "$1")
	echo $(((TASKS_IN + AT - 1) / AT))
}

# singles <job> <tier> <benchmark> <form> [first line] [last line] [extra] [step]: lines of the benchmark's task
# list as single tasks, all of it when the two lines are empty; with a step, every step-th line from the first.
# Tasks with different time limits run as jobs of their own, because the harness is told one limit a job (names
# end in -m<minutes>). Where a job runs as many tasks at once as their asks allow (benchmarks.sh), tasks that ask
# for different numbers of CPUs run as jobs of their own too (names end in -c<cpus>) when that takes fewer rounds
# than one job: a job of small tasks then runs more of them at once than one that also holds a large one.
singles() {
	local JOB=$1 TIER=$2 BENCHMARK=$3 FORM=$4 EXTRA=${7:-} LIMIT NAME GROUP BUDGET MISSING ALL SIZES SIZE POOL PARTS
	benchmark "$BENCHMARK" "$SET"
	local FIRST=${5:-1} LAST=${6:-$(grep -c . "$LIST")} STEP=${8:-1}
	MISSING=$(picked | while read -r TASK; do [ -n "$(agent_limit "$TASKS/$TASK")" ] || echo "$TASK"; done)
	[ -z "$MISSING" ] || { echo "$JOB: no agent timeout in the task.toml of: $MISSING" >&2; exit 2; }
	ALL=$(picked | while read -r TASK; do agent_limit "$TASKS/$TASK"; done | sort -un)
	mkdir -p "$RUNS/lists"
	for LIMIT in $ALL; do
		POOL=$RUNS/lists/$JOB-pool-$LIMIT.txt
		picked | while read -r TASK; do
			if [ "$(agent_limit "$TASKS/$TASK")" = "$LIMIT" ]; then echo "$TASK"; fi
		done > "$POOL"
		SIZES=-
		if [ -z "$AT_ONCE" ]; then
			SIZES=$(while read -r TASK; do asks "$TASKS/$TASK" | cut -d' ' -f1; done < "$POOL" | sort -un)
			if [ "$(echo "$SIZES" | wc -l)" -gt 1 ]; then
				PARTS=0
				for SIZE in $SIZES; do
					while read -r TASK; do
						if [ "$(asks "$TASKS/$TASK" | cut -d' ' -f1)" = "$SIZE" ]; then echo "$TASK"; fi
					done < "$POOL" > "$POOL.$SIZE"
					PARTS=$((PARTS + $(rounds "$POOL.$SIZE")))
				done
				[ "$PARTS" -lt "$(rounds "$POOL")" ] || SIZES=-
			fi
		fi
		for SIZE in $SIZES; do
			NAME=$JOB
			[ "$(echo "$ALL" | wc -l)" -gt 1 ] && NAME=$NAME-m$LIMIT
			[ "$(echo "$SIZES" | wc -l)" -gt 1 ] && NAME=$NAME-c$SIZE
			ended "$NAME" && continue
			GROUP=$RUNS/lists/$NAME.txt
			while read -r TASK; do
				if [ "$SIZE" = - ] || [ "$(asks "$TASKS/$TASK" | cut -d' ' -f1)" = "$SIZE" ]; then echo "$TASK"; fi
			done < "$POOL" > "$GROUP"
			limits "$LIMIT"
			BUDGET=""
			form_settings "$FORM"
			local IMPORT=polyact_agent:PolyAct OWN=""
			[ "$AGENT" = stock ] && IMPORT=stock_pi_agent:StockPi
			[ -n "$OWN_LIMITS" ] && OWN="--ak max_minutes=$STOP --ak max_turns=$TURNS"
			# By the load (QnA) or by what this job's tasks ask for (benchmarks.sh).
			POLYACT_MODEL=$(model "$TIER") POLYACT_TASKS=$TASKS run "$R/run_job.sh" "$NAME" "$IMPORT" "$GROUP" 1 "$(grep -c . "$GROUP")" "${AT_ONCE:-$(at_once_declared "$GROUP")}" \
				"$FORM_ARGS $(window_arg "$(window_of "$BENCHMARK")" "$EXTRA") $MORE $OWN $BUDGET $EXTRA"
		done
	done
}

# session_limits: SESSION_MORE, the arguments of the sessions made of LIST's tasks: each task's own time limit
# and node cap, as a single task has them, and what the benchmark's grading wants.
session_limits() {
	limits "$(agent_limit "$TASKS/$(head -1 "$LIST")")"
	SESSION_MORE="--ak minutes_per_task=$STOP --ak turns_per_task=$TURNS $MORE"
	# Stock pi has no limit on a node's calls: the session's time only.
	STOCK_SESSION_MORE="--ak minutes_per_task=$STOP $MORE"
}

# gap <tier> <benchmark>: seconds between two messages of a session given one by one (experiment_plan.md 4.4): 30
# on every tier and benchmark that has sessions.
gap() {
	case "$1:$2" in
	sol:qna | terra:qna | luna:qna | luna:pro) echo 30 ;;
	*)
		echo "no gap for $1:$2" >&2
		exit 2
		;;
	esac
}

# session <job> <tier> <first> <last> <form> <delivery: tog, sep or steer> [extra]: lines of LIST as one session.
# One by one, the messages are GAP seconds apart; the window is WINDOW (both set by the caller). A session the
# tier's skip list leaves out is not run: its name there is the job's without the form and without what follows
# the delivery (pass, window, variant), so that a session left out is left out of every variant too.
session() {
	ended "$1" && return
	local NAME
	NAME=$(echo "$1" | sed -E "s/-$(form_name "$5")-$6.*$/-$6/")
	if skipped_session "$2" "$NAME" "$3" "$4"; then
		[ -n "$DRY" ] && echo "skip $1: skip_$2.txt"
		return 0
	fi
	local DELIVERY=""
	case "$6" in
	sep) DELIVERY="--ak delivery=separate --ak gap_seconds=$GAP" ;;
	steer) DELIVERY="--ak delivery=steer --ak gap_seconds=$GAP" ;;
	esac
	# A single task the tier's skip list leaves out is left out of its session too (experiment_plan.md 9.1): with
	# it the provider refuses the whole session. The session then runs the lines that remain, from a list of its own.
	local LINES=$LIST FROM=$3 TO=$4
	if sed -n "$3,$4p" "$LIST" | grep -q -x -F -f <(skipped_tasks "$2"); then
		mkdir -p "$RUNS/lists"
		LINES=$RUNS/lists/$1.txt
		sed -n "$3,$4p" "$LIST" | grep -v -x -F -f <(skipped_tasks "$2") > "$LINES"
		FROM=1
		TO=$(grep -c . "$LINES")
	fi
	form_settings "$5"
	local IMPORT="" OWN=$SESSION_MORE
	if [ "$AGENT" = stock ]; then
		IMPORT=stock_pi_session:StockPiSession
		OWN=$STOCK_SESSION_MORE
	fi
	POLYACT_SESSION_AGENT=$IMPORT POLYACT_MODEL=$(model "$2") POLYACT_TASKS=$TASKS run "$R/run_session.sh" "$1" "$LINES" "$FROM" "$TO" \
		"$FORM_ARGS $DELIVERY $(window_arg "$WINDOW" "${7:-}") $OWN ${7:-}"
}

# qna_sessions <tier> <name suffix> <forms> <deliveries> [extra]: one session for each repository of the QnA list.
qna_sessions() {
	benchmark qna "$SET"
	session_limits
	GAP=$(gap "$1" qna)
	WINDOW=$(window_of qna)
	QNA_TIER=$1
	QNA_SUFFIX=$2
	QNA_EXTRA=${5:-}
	qna_repositories "$3" "$4"
}

# qna_range <field>: the repositories a part runs sessions of, <first>-<last> in the order of the task list; all
# of them without the field.
qna_range() {
	case "$1" in
	"") ;;
	[1-9]-[1-9]) QNA_FROM=${1%-*} QNA_TO=${1#*-} ;;
	*) echo "$PART: the repositories are <first>-<last>, e.g. 1-4" >&2; exit 2 ;;
	esac
}

# Called by qna_repositories for one repository's lines, with a form and a delivery; repositories outside
# QNA_FROM to QNA_TO (set by the part) are skipped.
qna_session() {
	[ "$1" -ge "$QNA_FROM" ] && [ "$1" -le "$QNA_TO" ] || return 0
	session "$PREFIX-$QNA_TIER-qna$1-$(form_name "$4")-$5$QNA_SUFFIX" "$QNA_TIER" "$2" "$3" "$4" "$5" "$QNA_EXTRA"
}

# pro_sessions <repository> <N> <name suffix> <forms> <deliveries> [extra]: the repository's tasks as sessions
# of N consecutive lines, luna.
pro_sessions() {
	benchmark pro "$SET"
	local SIZE=40 K FORM DELIVERY
	if [ "$SET" = dev ]; then
		LIST=$R/splits/swebench_pro_v2_dev_stitch.txt
		SIZE=30
	fi
	session_limits
	GAP=$(gap luna pro)
	WINDOW=$(window_of pro)
	local START=$((($1 - 1) * SIZE))
	for K in $(seq 1 $((SIZE / $2))); do
		for DELIVERY in $5; do
			for FORM in $4; do
				session "$PREFIX-luna-pro$1-n$2-$K-$(form_name "$FORM")-$DELIVERY$3" luna $((START + (K - 1) * $2 + 1)) $((START + K * $2)) "$FORM" "$DELIVERY" "${6:-}"
			done
		done
	done
}

# pro_part <repository> <pass>: the sessions of one pass (experiment_plan.md 4.4, 8.1). Given at once only up to
# N = 10: at 60k the message of twenty tasks alone is past the log's line in 8 of the evaluation's 12 sessions,
# and a session's first message has to fit under that line. The evaluation set: 5 and 10 at once,
# 20 and 40 one by one; the development set: 10 at once, 30 one by one. The controls only when POLYACT_CONTROLS
# names them.
pro_part() {
	local TOG="5 10" SEP="20 40" SIZE
	if [ "$SET" = dev ]; then
		TOG=10
		SEP=30
	fi
	for SIZE in $TOG; do pro_sessions "$1" "$SIZE" "-r$2" "S P $(more_forms sessions)" "tog"; done
	for SIZE in $SEP; do pro_sessions "$1" "$SIZE" "-r$2" "S P $(more_forms sessions)" "sep"; done
	if wants T; then pro_sessions "$1" 10 "-r$2" "T" "tog"; fi
	if wants steer; then for SIZE in $SEP; do pro_sessions "$1" "$SIZE" "-r$2" "S" "steer"; done; fi
}

for PART in "$@"; do
	IFS=: read -r WHAT A B C D <<< "$PART"
	QNA_FROM=1
	QNA_TO=99
	ONLY=""
	case "$WHAT" in
	s)
		model "$A" > /dev/null
		case "$A:$B" in
		sol:pro | terra:pro) echo "$PART: SWE-bench Pro is not run with $A (experiment_plan.md 4.2)" >&2; exit 2 ;;
		*:pro)
			# The names of the S jobs of `pro`: the development set's forty single tasks go with repository 1.
			if [ "$SET" = dev ]; then
				singles "$PREFIX-$A-pro-single-s-r$C" "$A" pro S
			else
				echo "$PART: on the evaluation set Pro's single tasks run by repository, with pro:..." >&2
				exit 2
			fi
			;;
		*) singles "$PREFIX-$A-$B-s-r$C" "$A" "$B" S ;;
		esac
		;;
	single)
		# SWE-bench Pro's images do not all fit a machine: its single tasks go by repository (`pro`).
		case "$B" in pro) echo "$PART: use $B:..." >&2; exit 2 ;; esac
		need "$A" "$B"
		case "$D" in
		"") HALF="" START=1 STEP=1 ;;
		half1) HALF=-half1 START=1 STEP=2 ;;
		half2) HALF=-half2 START=2 STEP=2 ;;
		q1 | q2 | q3 | q4) HALF=-$D START=${D#q} STEP=4 ;;
		*) echo "$PART: the last field is half1, half2 or q1 to q4" >&2; exit 2 ;;
		esac
		singles "$PREFIX-$A-$B-s-r$C$HALF" "$A" "$B" S "$START" "" "" "$STEP"
		singles "$PREFIX-$A-$B-p-r$C$HALF" "$A" "$B" P "$START" "" "" "$STEP"
		if wants F; then
			case "$B" in deepswe | qna) singles "$PREFIX-$A-$B-f-r$C$HALF" "$A" "$B" F "$START" "" "" "$STEP" ;; esac
		fi
		WHERE=single
		[ "$B" = tbs ] && WHERE=tbs
		for FORM in $(more_forms "$WHERE"); do
			singles "$PREFIX-$A-$B-$(form_name "$FORM")-r$C$HALF" "$A" "$B" "$FORM" "$START" "" "" "$STEP"
		done
		;;
	qna)
		need "$A" qna-sessions
		qna_range "$C"
		qna_sessions "$A" "-r$B" "S P $(more_forms sessions)" "tog sep"
		if [ "$B" -le 2 ] && wants steer; then qna_sessions "$A" "-r$B" "S" "steer"; fi
		if [ "$B" = 1 ] && wants T; then qna_sessions "$A" "-r$B" "T" "tog"; fi
		;;
	qna-curve)
		need "$A" qna-sessions
		benchmark qna "$SET"
		LIST=$R/splits/swe_atlas_qna_1_1_${SET}_curve.txt
		session_limits
		GAP=$(gap "$A" qna)
		WINDOW=$(window_of qna)
		COUNT=$(grep -c . "$LIST")
		# Every N that splits the curve's tasks, up to all of them in one session: the same tasks at every N. N = 1
		# is their single tasks in `single`; the repository's whole session in `qna` is one more point.
		for N in 6 12 24; do
			[ "$N" -le "$COUNT" ] && [ $((COUNT % N)) -eq 0 ] || continue
			for K in $(seq 1 $((COUNT / N))); do
				for FORM in S P; do
					session "$PREFIX-$A-qnacurve-n$N-$K-$(form_name "$FORM")-tog-r$B" "$A" $(((K - 1) * N + 1)) $((K * N)) "$FORM" tog
				done
			done
		done
		;;
	qna-window)
		need "$A" qna-sessions
		W=272000
		# The sessions given at once only: at 272k a QnA single task hardly comes near the line (experiment_plan.md 7).
		qna_sessions "$A" "-w$((W / 1000))" "S P" "tog" "--ak window_tokens=$W"
		;;
	qna-smask)
		need "$A" qna
		need "$A" qna-sessions
		qna_range "$C"
		[ -n "$C" ] || singles "$PREFIX-$A-qna-smask-r$B" "$A" qna S "" "" "--ak context=mask"
		qna_sessions "$A" "-smask-r$B" "S" "tog sep" "--ak context=mask"
		;;
	qna-constraints)
		need "$A" qna-sessions
		qna_range "$C"
		qna_sessions "$A" "-rules-r$B" "S P" "tog sep" "--ak constraints_file=$R/side_constraints.txt"
		;;
	pro)
		need luna pro
		if ! assigned luna pro-single; then
			: # the plan does not give Pro's single tasks to luna: sessions only
		elif [ "$SET" = eval ]; then
			for FORM in S P F; do
				if [ "$FORM" = F ] && ! wants F; then continue; fi
				singles "$PREFIX-luna-pro$A-single-$(form_name "$FORM")-r$B" luna pro "$FORM" $(((A - 1) * 40 + 1)) $((A * 40))
			done
		elif [ "$A" = 1 ]; then
			for FORM in S P F $(more_forms single); do
				if [ "$FORM" = F ] && ! wants F; then continue; fi
				singles "$PREFIX-luna-pro-single-$(form_name "$FORM")-r$B" luna pro "$FORM"
			done
		fi
		pro_part "$A" "$B"
		;;
	dep)
		# Sessions with dependencies (experiment_plan.md 7.1): Sol, one container a session, the messages of the
		# session file. The development set has three, the evaluation one for each evaluation repository but
		# trufflehog (4.3).
		need sol qna-sessions
		benchmark qna "$SET"
		SCENES="maddy paperless simplelogin"
		[ "$SET" = eval ] && SCENES="kitty scapy calypso grafana sftpgo k6 minio"
		for SCENE in $SCENES; do
			for FORM in P S $(more_forms dep); do
				JOB=$PREFIX-sol-dep-$SCENE-$(form_name "$FORM")-r$A
				ended "$JOB" && continue
				POLYACT_MODEL=$(model sol) POLYACT_TASKS=$TASKS run "$R/run_dependent_session.sh" "$JOB" "$R/scenarios/dependent_sessions/$SCENE/session.json" "$FORM"
			done
		done
		;;
	free)
		[ -n "$DRY" ] && continue
		docker image prune -af > /dev/null 2>&1
		docker builder prune -af > /dev/null 2>&1
		echo "free: $(df -h --output=avail / | tail -1 | tr -d ' ') on the disk now"
		;;
	*)
		echo "unknown part: $PART" >&2
		exit 2
		;;
	esac
	[ -n "$DRY" ] && continue
	# The part's jobs that run side by side; `wait` without them would wait for the sampler too.
	[ "${#PIDS[@]}" -gt 0 ] && wait "${PIDS[@]}"
	PIDS=()
	docker container prune -f > /dev/null 2>&1
	pgrep -f "run_(job|session)\.sh" > /dev/null || docker network prune -f > /dev/null 2>&1
	date -u > "$RUNS/experiment-$SET-$(echo "$PART" | tr ':' '-').done"
done
