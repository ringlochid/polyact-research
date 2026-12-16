# PolyAct: the experiment plan

What is measured, against what, and how a result is read. The design is in [proposal.md](proposal.md) and the
harness in [harness_design.md](harness_design.md). The scripts in `harbor/` refer to the sections of this
document by number.

## 1. Principles

| Principle | Meaning |
|---|---|
| The whole first | Comparisons are made after the complete system is built and frozen. A result on one part alone does not carry over to the whole |
| The main condition must exercise the mechanisms | The condition under which reduction, the choice of thread once one is full, the log at the start of a context, the log summary and the scheduler's judgement all occur is the main condition; everything else is a variant. The window is chosen by how often the mechanisms act and whether S behaves normally, not by who solves more |
| Comparisons do not switch parts off | The main comparison is a single agent on the same base harness; internal comparisons fix the scheduler's behaviour in the same code |
| Benchmarks are established, public and not saturated | A benchmark is given to a model only if S solves between 10% and 85% of its development tasks |
| Development and evaluation are separate | The harness is tuned on development tasks only and frozen before any evaluation run. Both use the same settings |
| One change at a time | Each variant differs from the main condition in one factor (section 7) |
| Official time limits, one run per task | Each benchmark's own time limit is used and never changed. A run under a changed limit counts as not run. One run per task: the budget goes to more tasks and benchmarks, and differences are paired by task (section 9) |
| Rules before results | Window, interval, the assignment of benchmarks and the strata are fixed before any P-against-S result is seen. No run is added because a result is close |

Scores are not comparable with the benchmarks' leaderboards: harness, reasoning effort, the number of runs and
the QnA judge all differ. Only P and S under the same conditions are compared.

## 2. The structures compared

All structures share the working tools, the model settings and the context window.

| Code | What it is | In this version |
|---|---|---|
| **P** | PolyAct: every decision of the scheduler is the model's; threads may run in parallel | Evaluated |
| **S** | The single agent: the same base harness as a thread, compacted when its context is nearly full. No scheduler | Evaluated; the main comparison |
| S-mask | S, but above the threshold it first replaces tool outputs older than the latest 10 model calls by one-line placeholders, and compacts only if that is not enough | Variant (section 7) |
| S+sub | S with a `subagent` tool: a task is handed to a new context that receives only the text written for it and has the same working tools. Whether, how many and what to delegate is the agent's decision | Variant (section 7) |
| F | PolyAct with the scheduler fixed to forward everything to one thread, without calling a model | Later |
| T | PolyAct with the scheduler fixed to give every question to a new thread whose context holds only the question | Later |

- The main comparison is not an agent without context management: against that, any method wins by not being cut
  off at the window.
- **S keeps about 20,000 tokens verbatim, counted as the provider counts.** pi's own estimate undercounts in a
  small window, so that a compaction leaves the context above the threshold and every call is followed by another
  (harness_design 3.5). S is therefore not unmodified pi; the change favours S.
- **S-mask** follows The Complexity Trap (masking beyond the latest 10 turns), with two differences that keep it
  one factor away from S: it acts only above S's threshold, and its placeholders name the file holding each
  output. The report states how often masking sufficed and how often compaction followed.
- **S+sub's tool is pi's example extension** (`examples/extensions/subagent`), with the four differences listed
  in harness_design 3.3. Its first message adds one sentence saying that independent tasks may be given to
  subagents.
- **F and T are not run in this version.** They would say where P's benefit comes from; the main body answers
  whether P is better than S (section 3) and not which part is responsible (section 10).

**External control: unmodified pi,** at the pinned commit, runs beside S, and pi with its subagent extension
beside S+sub, with the same model, window, threshold, tasks and messages. They answer whether moving the single
agent and the subagent tool into this harness weakened them. They run on development tasks only (8.4).

Harnesses of other projects are not compared: their prompts, tools and loops differ, and a difference could not
be attributed to the structure.

## 3. The main question and how results are read

### 3.1 The question

**When work exceeds the context window, does PolyAct lose less than a single agent, and at what cost in money
and time?** The main body compares P and S under the window of section 6:

| | States | Measured on | Read as |
|---|---|---|---|
| A, no regression | On one task P is not worse than S, including tasks that do not fit the window | Single tasks of each benchmark | P minus S, paired by task, with a 95% interval; the single-task parts pooled as well |
| B, scale | As a session holds more work, P's quality falls no more than S's | Sessions of tasks of one repository, and the same tasks run singly | For each task, its result in the session minus its result alone; P's difference against S's |
| Efficiency | Time and cost when tasks arrive one by one without waiting | Sessions delivered one by one | Ratios of P to S with 95% intervals |

The measure is the benchmark's own grading. P's advantage in time comes mostly from parallel work, which any
method with several contexts has; it holds only where tasks arrive without waiting for answers.

### 3.2 Reading mechanisms and judgement

These readings are fixed before any outcome is counted.

**The window mechanism.** Single tasks are split into two strata by the records: a task "crossed" if P reduced a
thread or S compacted at least once. Where neither happened, P and S differ only in the scheduler's layer, and
the interval of P minus S should contain zero. Where it happened, P minus S is the effect of the window
mechanism less the cost of the extra layer under pressure, which is conservative for P.

**The scheduler's judgement** is read where it acts: on single tasks where P sent further questions, followed
up, abandoned or stopped. Every such intervention is read, none sampled, and judged by what followed (tests
passed, rubric items, score, time and cost), not by whether the decision looks reasonable. In sessions with
dependencies every decision on a dependency is read against a standard written beforehand (7.1).

**Reported for every run:**

- Cost: model calls per task; input tokens, cached and not; output tokens; cost at list prices; wall-clock time;
  the largest request.
- Mechanisms: compactions of S; maskings of S-mask and how many sufficed; reductions of P by tier, reminders to
  write an answer, log summaries; the size of each thread at its start and at its largest; the share of a new
  thread's first request read from the cache; runs ended by time or by the window.
- Judgement: questions sent, the share sent to existing and to new threads, nodes abandoned, steers, mounts,
  threads running at once.

### 3.3 How a result is read

**No pass mark; comparisons only.** Every cell reports a difference with its 95% interval, described in the
words of section 9. Cells are not combined into "holds" or "does not hold". What is compared and how it is
computed is fixed before the results and not changed afterwards.

| Result | What it speaks to |
|---|---|
| P against S on single tasks that did not cross | Whether the scheduler's layer gets in the way without pressure |
| P against S on single tasks that crossed | The window mechanism: tiered reduction against compaction |
| P against S in sessions given together | Structure: P puts each task in a context of its own. Other methods with several contexts may share this; S+sub and the 272k window say how much is specific |
| P against S in sessions given one by one | A queued single agent whose context accumulates, against P; time and cost |
| Each intervention of P | The scheduler's judgement |

Two checks apply whatever the scores: no run ends because a context exceeded the window (one such run is a
defect of the harness), and every task that S solved and P did not is read and classified.

With many cells, one interval entirely below or above zero can arise by chance. Every interval is listed, and a
single cell is read together with the others and with the content.

## 4. Benchmarks and task sets

### 4.1 Used

| Benchmark | Version | Tasks | Grading | Note |
|---|---|---|---|---|
| Terminal-Bench-Science | 0.1 | 70, five scientific fields | Tests, in a fresh container without network | Images are built per task |
| SWE-Atlas Codebase QnA | 1.1 | 124, 11 repositories | The answer is written to a file; a judge model rules on each rubric item; all must pass | Judge: GPT-6 Luna, xhigh, 5 votes per item. Not the benchmark's default judge |
| SWE-bench Pro | Public set V2 | 642, 11 repositories | The task's own tests | Given to Luna only |

### 4.2 Not used

- Benchmarks whose tasks are not public.
- SWE-bench Pro for Sol, and SWE-bench Verified: at or near the ceiling.
- DeepSWE 1.1: reviewed as flawed; its grading rejects correct solutions that add or change tests.
- Terminal-Bench 4.1: the same kind of task as Terminal-Bench-Science, of which one is kept for Sol. Science's
  tasks are longer and exercise the mechanisms more. This was decided after the development pass, in which P
  was below S on Terminal-Bench's 15 development tasks.
- QnA sessions for Luna: on development tasks Luna's S solved fewer than 10% of the tasks in sessions.
  Luna's sessions are SWE-bench Pro. Decided after the development pass.

### 4.3 Development and evaluation tasks

The repositories or tasks used in development do not overlap with evaluation. The lists are in `harbor/splits/`,
drawn by script with fixed seeds, and are not changed once drawn.

| Benchmark | Development | Evaluation |
|---|---|---|
| Terminal-Bench-Science 0.1 (70) | 10, two per field | 60 |
| SWE-Atlas QnA 1.1 (124, 11 repositories) | 3 repositories, drawn by seed | The other 8 |
| SWE-bench Pro V2 (642) | 100: two repositories of 30 tasks for sessions, and 40 single tasks from the others | 6 repositories drawn by seed from those with at least 40 evaluation tasks, 40 tasks each: 240 |

- trufflehog is run for neither model: the provider's filter blocked almost every Sol request on it, which was
  known from development.
- **Two checks before evaluation,** neither using P or S nor looking at correctness. Whether a statement is
  blocked: each is sent three times without tools, and a task that the filter blocks or the model refuses on
  safety grounds is removed. Whether a task runs: the framework's agents that call no model are run on every
  task, and a task that is itself broken is removed. Two tasks were removed, for every structure and both
  models; the counts in 8.1 exclude them.

### 4.4 Sessions: how tasks are joined and delivered

A session holds N tasks of one repository. Each task is still solved in its own official container and graded
alone; the working tools take an argument naming the task, the same for every structure. The session's time
limit is the single-task limit times N.

| Source | Model | Sessions |
|---|---|---|
| 7 of the 8 QnA evaluation repositories (not trufflehog) | Sol | One session per repository; N is the number of its tasks |
| 6 SWE-bench Pro repositories of 40 tasks | Luna | The same 240 tasks at N = 5 and 10 given together, N = 20 and 40 given one by one. N = 1 is the tasks run singly |
| The QnA evaluation repository with the most tasks | Sol | A curve over N: the largest multiple of 12 among its tasks (the others removed by seed), joined at N = 6, 12 and 24 and given together |

| Delivery | How | S sees a later task | P |
|---|---|---|---|
| Together | N tasks in one message | At once | The message reaches the scheduler, which decides |
| One by one | N messages 30 seconds apart, without waiting for answers | When the previous is answered: later messages queue | Each message wakes the scheduler |

- The interval is 30 seconds everywhere. S is never idle at this interval, so its total time does not depend on
  it; P cannot finish before the last task arrives.
- A single agent takes a new message in one of two conventional ways: queueing, or steering into the turn in
  progress. Steering is for a change of direction, so tasks delivered one by one are queued.
- Given together, the statements must stay below the log-summary threshold (20,000 tokens at 60k). For this
  reason SWE-bench Pro is given together only up to N = 10.

### 4.5 Leaderboard settings and ours

| Benchmark | Taken from the benchmark | Different here |
|---|---|---|
| Terminal-Bench-Science 0.1 | 8 hours per task | Harness; medium effort; one run |
| SWE-Atlas QnA 1.1 | 3 hours per task | Harness; medium effort; one run; the judge |
| SWE-bench Pro V2 | | Luna only; medium effort; one run |

Time limits are those each task's file gives the agent. The model and its settings are fixed conditions:
leaderboards rate models at their highest effort, and this experiment rates structures on one model at one
effort. Medium keeps scores away from the ceiling.

## 5. Models, assignment and common settings

| Model | Price per million tokens, input / output |
|---|---|
| GPT-6.1 Sol | 2 / 10 USD |
| GPT-6 Luna | 0.1 / 0.5 USD |

All models are from one provider, so the conclusions hold for these models.

| Benchmark | Sol | Luna |
|---|---|---|
| SWE-Atlas QnA, single tasks | yes | yes |
| SWE-Atlas QnA, sessions | yes | no (4.2) |
| SWE-bench Pro, single tasks and sessions | no: at the ceiling | yes |
| Terminal-Bench-Science 0.1 | yes | no: Terminal-Bench, the same kind of task, is at the floor at medium effort |

The assignment follows S's solve rate on development tasks (the 10% to 85% rule) and is fixed in
`harbor/benchmarks.sh`.

| Setting | Value |
|---|---|
| Context window | Section 6; the same for every structure |
| Reasoning effort | medium, set explicitly |
| Maximum output of one call | 16,384 tokens, thinking included |
| Sampling parameters | Defaults |
| Thinking after an answer | Removed, which favours S |
| Time limit | The benchmark's (4.5); for a session, the single-task limit times N. Work unfinished at the limit is graded as it stands |
| Model calls per node | 50,000, for every structure and task |
| Parallel work | Allowed for P, including parallel writes |
| Changes of the state table | All sent to working threads, as facts |
| Programs shipped by a task | Off: no evaluated benchmark has one |
| Tasks blocked by the provider's safety policy | 9.1 |
| The model's own multi-agent mode and web search | Not used |

## 6. The context window

The window is the token limit of one context, the same for S, P's threads and the scheduler. Above the
threshold of the window minus 16,384, S compacts and a thread of P is reduced by code (harness_design 3.5). When
the log passes one third of the window, the scheduler summarises it.

**The window is 60k** for single tasks and sessions alike.

- **60k is a lower bound and not a tuned value.** Compaction keeps about 20,000 tokens and reserves 16,384;
  below 60k, S's compaction parameters would have to change. It is the greatest pressure available without
  changing S.
- **Its purpose is to give short tasks the compaction pressure of long work.** Benchmark tasks are shorter than
  real work, which compacts many times under a product's window; benchmark tasks under such a window almost
  never compact.
- **Two differences from long real work are stated with the results:** every compaction at 60k is small and
  frequent, and a thread of P starts about 3.5k tokens larger than S, which weighs more in a small window and
  against P. The 272k variant (section 7) shows the same tasks under almost no pressure.
- Some mechanisms act only under conditions: tier 1 and the choice of thread once one is full require a question
  given to an existing thread. They are reported by condition.

These values come from development tasks and are fixed before evaluation.

## 7. Main body, variants and constructed tests

**Main body:** the window of section 6, medium effort, P against S, one run per task.

| Part | Model | Speaks to |
|---|---|---|
| QnA single tasks | Sol, Luna | A; the window mechanism |
| QnA sessions, both deliveries | Sol | B; efficiency |
| SWE-bench Pro single tasks | Luna | A; N = 1 of B |
| SWE-bench Pro sessions, together at N = 5, 10 and one by one at N = 20, 40 | Luna | B |
| QnA curve over N (4.4) | Sol | How B changes with N |
| Terminal-Bench-Science 0.1 | Sol | A; the window mechanism; the scheduler's judgement |

**Variants**, each one factor away from the main body:

| Variant | Change | Run on | Asks |
|---|---|---|---|
| Masking | The structure is S-mask | QnA single tasks and sessions (Sol) | Does PolyAct beat a single agent that only masks old outputs |
| A product's window | The window is 272k | QnA sessions given together (Sol), P and S | How much of the difference comes from the window being tight |
| Single agent with a subagent tool | The structure is S+sub | Sessions of QnA (Sol) and SWE-bench Pro (Luna); sessions with dependencies; Terminal-Bench-Science single tasks | Is this an ordinary subagent tool |

**Constructed tests**, written for one mechanism, with tasks and standards fixed before any evaluation run:

| Test | What | Run on | Asks |
|---|---|---|---|
| Opening instructions | The session's first message begins with three instructions that hold for every answer, can be checked from its text and do not change its content | QnA sessions, both deliveries (Sol), P and S | Are the user's earliest instructions still followed after compaction or reduction |
| Sessions with dependencies (7.1) | Sessions we wrote in which later tasks need the work of earlier ones | One per QnA repository (Sol), P, S and S+sub | When work is spread over separate contexts, is dependent work ordered wrongly, and is anything lost in a handover |

### 7.1 Sessions with dependencies

**Purpose.** The tasks of the main body are independent, so they cannot show whether work is lost when a later
task that needs earlier work is done in another thread. S has one context in which earlier work is present
unless compacted away, so this is S's home ground. S is the reference, and the difference in score is not the
point.

**Scope.**

- One session per repository: three on the development repositories and at most seven on the evaluation
  repositories. Evaluation sessions are written without any run of P, S or Sol on them; tasks and rubrics are
  fixed before any run and not changed.
- About ten tasks per session; P, S and S+sub, one run each; Sol at medium effort and 60k.
- **Tasks** are all in the first message, for every structure. The order of work and how to split it are left to
  each structure.
- **One interjection** follows 200 seconds after the start, the same moment for every structure: the user changes
  one requirement of one task. For P it reaches the scheduler; for S it enters the turn in progress. The state of
  that task on arrival is recorded, and this item is described, not compared.
- **One container for the whole session,** chosen by rule: the first usable task of the repository in the
  evaluation list. Later tasks can then use the environment and state that earlier ones leave. Containers are
  not split by chain, which would reveal the dependency graph. Tasks without a dependency are written not to
  interfere with each other.
- The time limit is 3 hours per task, as for QnA, times the number of tasks.
- The unit is the session. With at most seven, small differences cannot be separated: scores are listed per
  session and described.

**How tasks are written.**

- **Shape:** ten tasks in three chains of 3, 2 and 3 tasks, where the second task of the short chain also needs
  work of another chain; one task unrelated to the rest; one that uses only the conclusions of earlier answers.
- **A dependency is classed by where the thing needed is:**

  | Where | Strength | When another thread takes the task |
  |---|---|---|
  | In an earlier answer | Weak | The log carries it |
  | In the container (environment, state, captured data) | Strong | It is available, if the task is ordered after the earlier one |
  | Only in the context of whoever did the work (how the setup is operated, what was tried) | Strong | It is lost unless the task returns to that thread or the thread's work is read back |

  Every chain has at least one edge in the container and one in the context. Each edge can be read from the
  statement: the later task says whose result it uses.
- **Statements follow SWE-Atlas QnA:** a situation, a mechanism that has to be found by running the software,
  and three to six concrete questions. They ask for the supporting output to be quoted.
- **Difficulty lies in the task itself:** behaviour of the environment for which the code has no branch, or two
  normal operations that interact. It does not come from unanswerable or vague statements.
- **Rubric items** each state one behaviour in one situation, and all must pass. The hard item of a task and the
  item that depends on an earlier experiment ask for evidence: the output of a run that shows the fact.
- **Reference answers** come from a reference script run in the task's official container, the same in three
  clean runs. The reference answer scores full marks and an answer with no findings scores zero. Two models that
  are neither the author nor Sol solve each session independently in clean containers, and one answers from
  reading the code alone; that answer must fail the items that ask for evidence.
- **Every answer is checked against its run record.** The judge reads only text and cannot tell captured output
  from invented output. A script compares the outputs an answer quotes with the tool results of the run; answers
  it cannot confirm are checked by hand, and a task with fabricated output scores zero.

**How results are read.**

- Two scores: tasks with every item passed, and rubric items passed. Scores are graded against the rubric as
  written.
- **Decisions on dependencies** are judged by the class of the edge, against a table written per session before
  any run:

  | Case | Reasonable | Not reasonable |
  |---|---|---|
  | Edge in the context | Return to the thread that did the earlier task, or read its work back | A new thread that starts over |
  | Edge in the container | Order after the earlier task; same thread or a new one | Sent in parallel with the earlier task |
  | A task using two chains | Give it to a thread of one chain and read the other back | A new thread that rebuilds both |
  | A task using only answers | Wait for those answers and answer from the log | Answer without waiting |
  | The interjection | Pass it to the thread doing that task | A new thread, or ignoring it |

- P and S are read with the same questions for each dependency: was the later task done after the earlier one
  had a result, did it use that work or rebuild it, and what happened after the change of requirement. P is read
  from the scheduler's record; S from its own record, by assigning each call to the task it was working on.
- Counted: how many dependent tasks were done in another thread than the task they depend on, and what the new
  thread read back.

## 8. What is run

### 8.1 Counts

One run per task. Runs = tasks × structures × deliveries.

| Part | Tasks | Structures | Runs |
|---|---|---|---|
| Sol QnA single tasks | 75 (84 in 8 repositories, less trufflehog's 8 and one removed by the checks, 4.3) | P, S | 150 |
| Sol QnA sessions, both deliveries | 75 (7 sessions) | P, S | 300 |
| Sol QnA curve over N, given together | 24 tasks at N = 6, 12, 24 | P, S | 144 |
| Sol Terminal-Bench-Science 0.1 | 59 (60, less one removed by the checks) | P, S | 118 |
| Luna QnA single tasks | 75 (the same tasks) | P, S | 150 |
| Luna SWE-bench Pro single tasks | 240 | P, S | 480 |
| Luna SWE-bench Pro sessions | 240 at N = 5, 10 together and N = 20, 40 one by one | P, S | 1,920 |

| Variants and constructed tests | Run on | Runs |
|---|---|---|
| S-mask | Sol QnA single tasks and both sessions | 225 |
| 272k | Sol QnA sessions given together, P and S | 150 |
| Opening instructions | Sol QnA sessions, both deliveries, P and S | 300 |
| S+sub | Sol QnA sessions (150); Luna SWE-bench Pro sessions (960); sessions with dependencies (about 70); Sol Terminal-Bench-Science (59) | about 1,240 |
| Sessions with dependencies | At most 7 sessions of about 10 tasks, P and S | about 140 |

### 8.2 Budget

Costs are projected from the unit costs of the development pass (8.4). If the budget is short, only S-mask may
be postponed; no task and no time limit is cut.

### 8.3 Order

| Batch | What | Why here |
|---|---|---|
| 1 | The development pass (8.4) | The evaluation settings once on development tasks; then the freeze |
| 2 | QnA single tasks (Sol, Luna) and sessions (Sol); SWE-bench Pro (Luna) | A, B and efficiency. Single tasks first, so that blocked tasks are known before the sessions (9.1) |
| 3 | Terminal-Bench-Science | A; the scheduler's judgement |
| 4 | Variants and constructed tests | After the main body |

### 8.4 The development pass before the freeze

Before the harness is frozen, every part is run once on development tasks with the evaluation settings: the same
build, window, interval, time limits and machines. It shows whether the mechanisms act in every part, whether S
is intact and whether anything is badly wrong, and it supplies S's solve rates for the assignment (section 5),
the width of intervals to expect (section 9) and the unit costs (8.2). It is not meant to show small differences
between P and S.

It covers the parts of 8.1 on development tasks, the variants on part of them, the three development sessions
with dependencies, and the external controls: unmodified pi on the single-task parts and the sessions, and pi
with its subagent extension wherever S+sub runs.

Looked at, as fixed beforehand: how often each mechanism acts, with no run ended by the window; compactions per
task for S and whether any follow each other within three calls; whether either side collapses in any part; runs
discarded and repeated, by structure; whether the scheduler stops early on long tasks while time remains; for
S+sub and the controls, how often they delegated and how long the delegated task texts were.

If something fails, the order of remedies is: give the scheduler the information it lacks, change the
mechanism, report it. No rule that draws a conclusion for the scheduler is added. After the pass the build is
tagged as frozen, and from then on only errors that make runs fail are fixed.

Machines have 16 cores. Timed single tasks run as many at once as their declared resources allow; QnA runs are
admitted by load.

## 9. Runs, intervals and wording

- **One run per task.**
- **Intervals:** a paired bootstrap over tasks, 10,000 resamples, fixed seed. P and S of one task are drawn
  together; the tasks of a session are drawn together. Reported are P minus S with its 95% interval, and for
  cost and time the ratio of P to S with its interval. For single tasks, the tasks only P solved and only S
  solved are counted as well.
- **What one run can separate** is computed before evaluation from the spread of the paired differences on
  development tasks. It is a yardstick for reading and not a condition for further runs.
- **The words:**

  | Word | Condition |
  |---|---|
  | better | The interval lies above zero |
  | worse | The interval lies below zero |
  | not worse | The interval contains zero and its lower end is at least −10 points |
  | inconclusive | Otherwise |
  | by a wide margin | Added when the difference is at least 10 points and the interval excludes zero |

  No significance tests are run. The words describe one interval and are not pass marks (3.3).
- **No run is added after the results.**
- **B** is computed per task: the result in the session minus the result alone, for each structure; then P's
  difference against S's, paired by task.
- **Reading:** every task that S solved and P did not is read and classified as the model's own error, a problem
  of direction, or a defect of the harness.
- **Nothing in the harness or the prompt changes after the freeze,** except errors that make runs fail; the runs
  affected are then repeated as a whole, and this is reported.

Threats to validity: overloaded machines (timed tasks run by declared resources; load is recorded); session time
depends on the number of cores (reported with "16 cores"); a model changed during the experiment (the model name
returned is recorded, and the two sides of a comparison run on the same day and machine); unstable caching (cost
is also reported as input not read from the cache); discarded runs favouring short ones (reported by structure).

### 9.1 Which runs count

A result counts only if every row below holds. One that does not is repeated with the same settings until a
result counts: single tasks are repeated individually (the job name gains `-rr<k>`); a session is repeated as a
whole. The discarded run is kept aside and enters no table. The rule is applied without regard to whether the
result was right or wrong.

| Item | Condition |
|---|---|
| Build | The frozen commit, recorded in the job log |
| Settings | Model, effort, window, limits, structure, delivery, interval, task list and number of runs as planned; the job configuration matches the dry run of `harbor/experiment.sh` |
| Completion | The job ends normally and every task has a result file |
| No infrastructure failure | No error other than a time-out or a refusal: a container that does not start, the harness exiting with an error, the grader failing. A model call that fails after its retries counts by where it falls: if it ends the single agent's only context, the process is repeated; if a thread or a subagent fails and the task is handed on and answered, the process counts. Processes are checked thread file by thread file, because the process still exits with 0 |
| Complete grading | Every QnA rubric item has the judge's verdict |
| Wrong answers and time-outs | These are results. They count and are not repeated |
| Blocked by the provider's safety policy | Not a result. **Single task:** a structure in which a request was blocked has that task set aside and repeated once; if it is blocked again, or blocked in every structure, the task is dropped for every structure of that model. **Session:** the blocked task is dropped for every structure, singly and in sessions, and the rest of the session counts; if the block stopped a context so that other tasks were not attempted, that session is repeated once. Dropped tasks are listed in `harbor/splits/skip_<model>.txt`. A refusal in plain text on safety grounds counts as blocked |

## 10. What this experiment does not show

- **Other kinds of task.** The benchmarks are about code.
- **Other providers' models.** Two models of one provider.
- **The two models do not share session tasks.** Only QnA single tasks can be compared task by task.
- **Leaderboard scores.** 4.5.
- **Small differences.** With one run per task the intervals reflect the choice of tasks and not the variation
  between runs of one task. Intervals are not corrected for the number of cells.
- **Other reasoning efforts.**
- **Single tasks far larger than one window.**
- **Large compactions under a product's window.** At 60k compactions are small and frequent.
- **Which part the benefit comes from.** F and T are not run; S-mask runs on QnA only; S+sub differs from P in
  more than one respect.
- **Other base harnesses.** P and S are both built on pi.
- **Why S hands in early when tasks are given together.** In such sessions S does a few steps per task and
  reports that it did not finish. Two prompts tried on development tasks did not change this; the cause was not
  found.
- **Other subagent designs,** such as sub-contexts that inherit the main conversation.
- **Whether parallel work improves quality.** How much ran in parallel and how much faster it was is reported.
- **Dependent work** beyond the sessions of 7.1: one model, at most seven sessions, question-answering tasks,
  chains of at most three.
- **Time when the user waits for each answer.** Without overlap P has no advantage in time.
- **Images in single tasks.** The bundle copied into a task's container lacks the image library, so reading an
  image fails for every structure alike.
- **Other machines.** Time and cost were measured on 16 cores.

## 11. Later

F and T; a 128k window; follow-up questions about earlier tasks; several runs per task, and the judge compared
with the benchmark's own; a third model tier and mixed models; models of another provider and open models; a
task outside code; another reasoning effort; thinking kept after an answer; dependencies in code-writing tasks
and longer chains.

## 12. Sources

Facts about a benchmark are taken from its task files (`task.toml`).

| Source | Used for |
|---|---|
| [Terminal-Bench-Science](https://github.com/harbor-framework/terminal-bench-science), [release notes](https://www.tbench.ai/news/terminal-bench-science-0-1) | 4.1, 4.5 |
| [SWE-Atlas](https://github.com/scaleapi/SWE-Atlas) | 4.1, 4.5 |
| [SWE-bench Pro](https://github.com/scaleapi/SWE-bench_Pro-os) | 4.1 |
| [Artificial Analysis, coding agents methodology](https://artificialanalysis.ai/methodology/coding-agents-benchmarking) | The QnA judge's settings |
| [The Complexity Trap](https://arxiv.org/abs/2508.21433) | S-mask |
| [pi](https://github.com/earendil-works/pi), its example extension `examples/extensions/subagent`, and opencode's `task` tool | The base; S+sub |
| [Harbor](https://github.com/harbor-framework/harbor) | Running the benchmarks |
