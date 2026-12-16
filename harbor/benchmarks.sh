#!/bin/bash
# Where each benchmark's tasks are on a machine and how its jobs are run; sourced by experiment.sh, which sets R
# (this folder) first.
#
#   benchmark <name> <dev|eval>
#
# sets TASKS (the folder Harbor selects tasks from), LIST (the task list of the development or the evaluation
# set), AT_ONCE (single tasks at a time; empty when it follows from what the tasks ask for, see below),
# JOBS_AT_ONCE (how many jobs of one part may run at the same time, started by the processor's load:
# experiment.sh) and MORE (the arguments every job of the benchmark needs for its grading).
#
# Single tasks graded by tests with time limits run as many at a time as their task.toml files allow: the n
# largest CPU asks of a job's tasks added up, and the n largest memory asks added up, fit into seven eighths of the
# machine (the rest is the harness's and Docker's). `at_once_declared` works it out for each job, so that a task
# under its time limit has what it asked for on any machine; experiment.sh puts tasks that ask for different numbers
# of CPUs into jobs of their own, so that small tasks are not held to a large one's count. Those benchmarks' jobs
# run one after the other.
#
# QnA is graded by a model, not by tests with time limits, and a session holds a container per task that mostly
# idles (by their asks one session would fill a machine), so QnA goes by the processor's load instead: three
# tasks at a time per eight cores, and its jobs side by side (JOBS_AT_ONCE 8 per eight cores), started while the
# processor is less than half busy. One QnA job alone keeps an eight-core machine about 10% busy.
#
#   tb       Terminal-Bench 4.1           by the tasks' asks (POLYACT_TB_AT_ONCE overrides)
#   tbs      Terminal-Bench-Science 0.1   by the tasks' asks (every task builds its image)
#   deepswe  DeepSWE 1.1                  by the tasks' asks
#   qna      SWE-Atlas Codebase QnA 1.1   by the load; graded by a model through the Codex subscription:
#                                         judge_forward.sh writes ~/.polyact/judge-verifier.env (the judge's
#                                         settings, the machine's forwarder and its token), and Harbor must not
#                                         stop to ask about them (-y)
#   pro      SWE-bench Pro V2             by the tasks' asks (POLYACT_SINGLES_AT_ONCE overrides); `eval` is the
#                                         list of the stitched sessions
#
# Every task runs under its own time limit, the agent timeout of its task.toml (docs/experiment_plan.md 4.5):
# `agent_limit` reads it, and the harness is told to stop a few minutes before Harbor would end it.
#
# The tasks of tbs, deepswe and qna are fetched into POLYACT_BENCH (default ~/bench), at the versions
# docs/experiment_plan.md names in section 4.1.
BENCH=${POLYACT_BENCH:-$HOME/bench}
JUDGE="--env-file $HOME/.polyact/judge-verifier.env -y"

# per_cores <n>: n for an eight-core machine, scaled to this machine's cores (QnA, which goes by the load).
per_cores() { echo $(($1 * $(nproc) / 8)); }

benchmark() {
	JOBS_AT_ONCE=1
	case "$1" in
	tb) TASKS=${POLYACT_TB:-$HOME/tb/4.1.0/terminal-bench}; LIST=$R/splits/terminal_bench_4_1_$2.txt; AT_ONCE=${POLYACT_TB_AT_ONCE:-}; MORE="" ;;
	tbs)
        if [ ! -f "$R/splits/terminal_bench_science_0_1_$2.txt" ]; then
            echo "Run python3 harbor/prepare_science.py with the Science task directory first." >&2
            exit 2
        fi
        TASKS=$BENCH/tbs/terminal-bench-science; LIST=$R/splits/terminal_bench_science_0_1_$2.txt; AT_ONCE=""; MORE="" ;;
	deepswe) TASKS=$BENCH/deepswe/deep-swe-1-1; LIST=$R/splits/deepswe_1_1_$2.txt; AT_ONCE=""; MORE="" ;;
	qna) TASKS=$BENCH/atlas-src/data/qa; LIST=$R/splits/swe_atlas_qna_1_1_$2.txt; AT_ONCE=$(per_cores 3); JOBS_AT_ONCE=$(per_cores 8); MORE="$JUDGE" ;;
	pro)
		TASKS=$HOME/SWE-bench_Pro-os/v2/tasks; AT_ONCE=${POLYACT_SINGLES_AT_ONCE:-}; MORE=""
		[ "$2" = eval ] && LIST=$R/splits/swebench_pro_v2_eval_stitch.txt || LIST=$R/splits/swebench_pro_v2_dev_single.txt
		;;
	*) echo "unknown benchmark: $1" >&2; exit 2 ;;
	esac
}

# asks <task folder>: the CPUs and the memory in MB its task.toml's [environment] table asks for (1 and 0 when it
# does not say).
asks() {
	awk '/^\[/ { table = $0 } table == "[environment]" && $1 == "cpus" { gsub(/[^0-9.]/, "", $3); c = $3 }
		table == "[environment]" && $1 == "memory_mb" { gsub(/[^0-9]/, "", $3); m = $3 }
		END { printf "%d %d\n", (c ? c : 1), (m ? m : 0) }' "$1/task.toml"
}

# at_once_declared <file of task names>: how many of those tasks (in TASKS) may run at once so that the n largest
# CPU asks among them added up, and the n largest memory asks added up, fit into seven eighths of this machine; at
# least one. Any n of the tasks running together ask for no more than that.
at_once_declared() {
	local CORES TOTAL
	CORES=$(($(nproc) * 7 / 8))
	TOTAL=$(($(awk '/^MemTotal:/ { print int($2 / 1024) }' /proc/meminfo) * 7 / 8))
	paste <(while read -r TASK; do asks "$TASKS/$TASK"; done < "$1" | cut -d' ' -f1 | sort -rn) \
		<(while read -r TASK; do asks "$TASKS/$TASK"; done < "$1" | cut -d' ' -f2 | sort -rn) |
		awk -v cores="$CORES" -v total="$TOTAL" '{ c += $1; m += $2; if (c <= cores && m <= total) n = NR } END { print (n > 0 ? n : 1) }'
}

# agent_limit <task folder>: the task's agent timeout in whole minutes, from the [agent] table of its task.toml.
agent_limit() {
	awk '/^\[/ { table = $0 } table == "[agent]" && $1 == "timeout_sec" { gsub(/[^0-9.]/, "", $3); printf "%d\n", $3 / 60; exit }' "$1/task.toml"
}

# limits <minutes>: for a task with that time limit, sets STOP, the minutes after which the harness stops (a few
# before Harbor would end the agent, so that it ends on its own and the patch is taken), and TURNS, the model
# calls one node may take: so many that the time limit always comes first, for every form and task. A cap of 500
# on short tasks gave the single agent 500 calls for a whole task and P 500 for every node of it; no node of the
# development runs took more than 96 (experiment_plan.md 5).
limits() {
	STOP=$(($1 - 3))
	TURNS=50000
	if [ "$1" -ge 180 ]; then
		STOP=$(($1 - 5))
	fi
}

# assigned <tier> <benchmark>: whether docs/experiment_plan.md section 5 gives the benchmark to the tier (a
# tier's S solves between 10% and 85% of the development tasks). `pro` is SWE-bench Pro's sessions, `pro-single`
# its single tasks, decided apart; `qna` is SWE-Atlas QnA's single tasks and `qna-sessions` its sessions, decided
# apart too (luna's S is above the line on the single tasks and below it in the sessions). The rows are set from
# S's rates in the development check (section 8.4). DeepSWE goes to no tier:
# its grading marks correct work wrong on at least 23 of its 113 tasks, most of them when the agent changed or
# added tests. Terminal-Bench 4.1 goes to no tier either (the plan's 4.2 says why): it ran on the development
# tasks; the part `single` now refuses it, and `s` still runs S alone on it.
assigned() {
	case "$1:$2" in
	sol:tbs | sol:qna | sol:qna-sessions) return 0 ;;
	# Terra: for the second version; the first does not run it.
	terra:tbs | terra:qna | terra:qna-sessions) return 0 ;;
	luna:qna | luna:pro | luna:pro-single) return 0 ;;
	esac
	return 1
}

# qna_repositories <forms> <deliveries>: calls `qna_session <k> <first> <last> <form> <delivery>` (defined by the
# caller) for each repository of LIST, whose tasks stand together in it, with every form and delivery. The
# repository of a task is read from its task.toml. Call `benchmark qna <set>` first.
qna_repositories() {
	local FIRST=1 LINE=0 K=0 PREVIOUS="" REPOSITORY TASK
	while read -r TASK; do
		LINE=$((LINE + 1))
		REPOSITORY=$(grep -m1 '^repository' "$TASKS/$TASK/task.toml")
		if [ -n "$PREVIOUS" ] && [ "$REPOSITORY" != "$PREVIOUS" ]; then
			K=$((K + 1))
			qna_repository "$K" "$FIRST" $((LINE - 1)) "$1" "$2"
			FIRST=$LINE
		fi
		PREVIOUS=$REPOSITORY
	done < "$LIST"
	qna_repository $((K + 1)) "$FIRST" "$LINE" "$1" "$2"
}

qna_repository() {
	local FORM DELIVERY
	for DELIVERY in $5; do
		for FORM in $4; do
			qna_session "$1" "$2" "$3" "$FORM" "$DELIVERY"
		done
	done
}
