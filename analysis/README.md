# Analysis

[Research overview](../README.md) · [中文说明](../README.zh-CN.md) · [Data](https://huggingface.co/datasets/ringlochid/polyact-run-metrics)

## Offline check

Run `python3 analysis/check_results.py` from the root with Python 3.10+ and its standard library.
It compares all 11 main table rows against saved paired reports, including the cost and wall-time ratios,
95% intervals and available subagent comparisons. It counts the 210 verdicts in
[evaluation/dependent.csv](evaluation/dependent.csv), checks the opening instructions in four sets of
67 answers and regenerates the four figure 3 and 4 CSVs in a temporary folder. The 67 answers include
one excluded from solve-rate comparisons. No API access, Docker or external dataset is needed.

This checks consistency between saved reports, tables and figures. It does not rerun models, graders or
the original bootstrap. The [companion data](https://huggingface.co/datasets/ringlochid/polyact-run-metrics)
provides metrics and call order for selected runs. Science results are aggregated by condition.
We omit raw conversations, tool outputs, grading explanations and Science task identifiers.

## Verify against a dataset download

Keep the [benchmark canary](CANARY.txt) with results and exclude benchmark data from training
corpora. Download **all six files from one revision** of
[polyact-run-metrics](https://huggingface.co/datasets/ringlochid/polyact-run-metrics) to `../polyact-run-metrics/`.
Use the original files, including the raw dataset card, without changing line endings.

- `index.csv`, `science.csv` and `calls.csv.gz` contain the results and usage data.
- `README.md` and `CANARY.txt` are also covered by the manifest.
- `SHA256SUMS` lists the five files above.

From the repository root, run the following commands. Expect five successful checksum checks.

```bash
(cd ../polyact-run-metrics && sha256sum -c SHA256SUMS)
python3 analysis/check_dataset.py ../polyact-run-metrics
```

This second check reads `index.csv`, `science.csv` and `calls.csv.gz`. It compares ten sets
of task IDs across arms, totals the Science aggregates and recalculates PolyAct/Single cost and time for all ten conditions with call records
plus the following two comparisons
using unrounded totals. For the seven sessions with dependencies, P/S is 1.30× in cost and 0.67× in
elapsed time. Across the 18 one-by-one SWE-bench Pro sessions per arm, P/(S+sub) is 2.01× and 0.28×.
For these two comparisons the whole session counts once. For sessions with exclusions, first
divide the process cost and elapsed time by the original task count and keep only the shares for
scored tasks. See the dataset card for the QnA example.

## Files

The outputs of the analysis scripts on our evaluation runs, and the small scripts written for single analyses.
The reusable scripts are in `harbor/` (`v1_report.py`, `paired.py`, `job_table.py`, `process_numbers.py`).

| Folder | What it holds |
|---|---|
| `evaluation/` | `run_eval.sh` makes the call for every reported comparison; the numbered `.txt` files are its outputs on our runs. The other scripts in the folder each answer one question (dependencies between tasks, rubric items lost, what the agent with a subagent tool handed over, the scheduler's interventions) |
| `terminal_bench_science/` | Condition-level reports for Terminal-Bench-Science |
| `paper/` | Scripts for numbers that appear only in the report: the on-task share, the tasks reached after a change of thread, wall-clock time of the sessions with dependencies, and the example session of the first figure |

## Reading the outputs

- `1-standard-a.txt`: single tasks, PolyAct against the single agent: tasks solved by each, the difference and its
  interval. `a-*.txt` contain paired task differences where available.
- `2-sessions-a.txt`: the same for sessions, by delivery and session size.
- `3-costs.txt`, `6-variant-costs.txt`: cost and wall-clock time of one structure over another.
- `4-standard-b.txt`: each task's result in a session minus its result as a single task.
- `5-variants.txt`: PolyAct against the agent with a subagent tool and against the masking variant, the 272k
  window, and the sessions with opening instructions.
- `7-constraints.txt`: which answers follow the three opening instructions.
- `8-mechanisms.txt`: how often compaction, the tiers and the log summary acted.
- `10-job-table.txt`: one line per non-Science job with tasks solved, model calls, tokens, cost, wall-clock time.
- `dep-*.txt`: the sessions with dependencies: where the scheduler placed each dependent task, and the rubric items
  each structure lost.

In these files P is PolyAct, S the single agent, S+sub the single agent with a subagent tool and S-mask the
masking variant; "cannot tell" is the report's "inconclusive". The words after an interval follow the rules in
`docs/experiment_plan.md`, section 9.

## Reproducing with local run records

[PI_PIN](../PI_PIN) identifies the pi revision used to build the research harness. For the stock pi development
control, clone the upstream repository separately, check out that exact commit and build in the
upstream checkout. Set `STOCK_PI_DIR` to its `packages/coding-agent` directory. The P, S and S+sub
conditions all run on the modified harness in this repository.

The following commands require **full records from your own runs**. Keep outputs private. Some
scripts print source text, task content and local paths. The public data files cannot substitute for
those records. Use Bash and a Python 3.11+ environment with `python` on PATH. Run from the repository
root, with paths free of whitespace. Give each analysis a clean output directory.

```bash
export POLYACT_RUNS=/path/to/local-records
export POLYACT_JOBS="$POLYACT_RUNS/jobs"
export POLYACT_OUT="$(mktemp -d)"
bash analysis/evaluation/run_eval.sh
```

- The job tree contains one directory per job, for example `jobs/e-sol-qna1-p-tog-r1/`. The script
  matches the published job names. A partial job set can leave comparisons missing. Check stderr
  and each output file for errors and task counts before comparing results.
- Science uses the second pass for Single and PolyAct (`r2-q1` through `r2-q4`) and the
  first pass for +Subagent (`r1-c*`). The archived cost and comparison reports label
  the four quarters `r1-q*`. Those are aliases for the second pass. The analysis
  scripts use the original `r2-q*` job directories. Prepare the local Science split
  and exclusion list before analysing Science records.
- For dependency judgements, use `dep-judge/e1/<job>/q1/verifier/evaluation_results.json` through
  `q10` and `dep-judge/e1/<job>.txt` for each session. Run `python analysis/evaluation/dep_sum.py`
  to reproduce the totals. The 21 sessions have 10 questions each. In the public CSV, one row
  represents a single question in a session, and `solved` requires every rubric item to pass.
- The scripts in `paper/` read `POLYACT_RUNS` or take a records path as a positional argument. Content
  attribution and the selection of the example in Figure 1 need the original text.
- To rebuild the timeline as well as the public tables, run `python figures/make_data.py --out "$POLYACT_OUT/figures"`
  with the original SFTPGo session records. The drawing scripts use the CSVs in
  [figures/data](../figures/data/).

## Running new experiments

Preview 21 commands in Bash from the repository root. This needs no model or Docker access.

```bash
POLYACT_DRY=1 POLYACT_CONTROLS=ssub bash harbor/experiment.sh dep:1
```

For live runs, use a dedicated disposable Ubuntu 24.04 VM. Budget for model access, judge calls,
network traffic, storage and compute. Inspect [setup_machine.sh](../harbor/setup_machine.sh) first.
It installs system packages, changes Docker settings and configures a shutdown timer by default.
It also installs SWE-bench Pro and Terminal-Bench. It does **not** fetch every external benchmark.

**Use a dedicated login for live runs.** The quickstart stores a pi login under
`~/.pi/agent` by default. Harbor reads `POLYACT_AUTH_FILE` (default
`~/.polyact/auth.json`). The single-task adapter copies the **entire file**
into the task container, where code running as the agent can read it. The session
adapter makes a temporary host-side copy. Use a disposable machine and an isolated
auth file containing only the required login. Never supply a personal multi-provider
file or include credentials in published records. Only run tasks you trust with this
access. No login is needed for the two offline checks or the dependency preview.

1. Obtain the benchmark versions listed in [the experiment plan](../docs/experiment_plan.md) under
   their respective terms. See [benchmarks.sh](../harbor/benchmarks.sh) for the expected paths.
   SWE-Atlas QnA 1.1 needs a directory per task containing `task.toml` under
   `$HOME/bench/atlas-src/data/qa/`. Even QnA dry runs read these files.
2. For Terminal-Bench-Science 0.1, run
   `python3 harbor/prepare_science.py "$HOME/bench/tbs/terminal-bench-science"` in a disposable
   checkout. This reconstructs the split using the recorded seed, verifies the split hashes
   and restores a local exclusion. Keep that checkout private. The preflight expects a clean
   checkout, so record local preparation changes locally before checking the machine.
3. Build the CLI as described in [Installation](../docs/research-guide.md#installation). Review
   [preflight.py](../harbor/preflight.py) and [judge_forward.sh](../harbor/judge_forward.sh)
   for the required model access, local judge setup, disk and time checks. Keep credentials
   off shared workstations. The harness and benchmark commands can execute untrusted code.
4. After preflight passes, use `POLYACT_DRY=1` to check each part of
   [experiment.sh](../harbor/experiment.sh) before starting live runs. Include
   `POLYACT_CONTROLS=ssub` where applicable. The live runner may prune Docker build caches
   when disk space runs low. Record the exact model, effort, machine, seed and revision.
   A new run can differ from the published single sample.
