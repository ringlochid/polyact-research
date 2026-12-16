# k6: a session with dependencies (evaluation session)

Repository `grafana/k6`, commit `ddc3b0b1d` (v0.55.0). Every task of the session runs in one container.

## 1. Container and setup

- Container: the image of the first k6 task in the evaluation list, `qa-6905333b74f22949d97baa1f`.
- Limits, as in that task's `task.toml`: 4 cores, 4096 MB. The container has no network access.
- Software: the image has no built binary. `cd /app && go build -o /tmp/k6-bin/k6 .` builds it offline in about
  35 seconds. The task statements give this command. The container has Go, node, python3, curl and gzip.
- The solver writes the load target itself, a small local HTTP server. The reference script is `ref/target.js`,
  with `/ok`, `/status/<code>`, `/slow/<ms>` and `/flaky/<n>`.
- Every `k6 run` is given `K6_NO_USAGE_REPORT=true`. The task statements say so.
- Every `k6 run` opens a REST API on `localhost:6565` unless `--address` is given. So the task statements fix a
  directory and a port range for each group of tasks:
  - A chain and B2: `/tmp/k6a`, target on 8301, API on 6581 to 6589.
  - B1: `/tmp/k6b`, target on 8302, API on 6591 to 6599.
  - C chain: `/tmp/k6c`, API on 6601 to 6609. The default address 6565 also belongs to this chain.
  - I1: `/tmp/k6i`, API on 6611 to 6619.
- Nothing needs to be installed.

## 2. Dependency graph

Three chains: A (3 tasks), B (2 tasks) and C (3 tasks). B2 also uses the A chain. I1 is unrelated. S1 uses only
answers. `python harbor/dependent_session.py graph harbor/scenarios/dependent_sessions/k6/session.json` prints
every edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | The target on port 8301 and the scripts in `/tmp/k6a`; how to make the target answer badly, and what a crossed threshold looks like in the summary and the exit status |
| A1, A2 → A3 | container, context | The same target and scripts; how a run in which every request fails is made and read |
| A1, A3 → B2 | container, context | The target and scripts of the first three tasks; how each kind of early end is made (crossed threshold, `abortOnFail`, `test.abort`) |
| B1 → B2 | context | What each output holds and how it is read back |
| C1 → C2, C3 | container, context | The script in `/tmp/k6c` that only sleeps and counts; how a run is watched and stopped, and what its status looks like |
| C2 → C3 | context | What each command answers for a running test, used to tell whose test answers |
| A1, A2, B1 → S1 | answer | The cases that end with exit status 0 although the run was bad |

The edges in the container are the weak kind: what is left is files and a small server, which are cheap to rebuild.
The B1 → B2 edge exists only in the context.

## 3. Tasks

Ten tasks. The interjection corrects C1 (`tasks/C-change.md`): the machine of the dashboard has no usable HTTP
client, only the `k6` binary, so C1 is answered for what the k6 commands can do. It is sent 200 seconds after the
start. C1 is judged as corrected.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | What exit codes say about a run | 7 | — |
| A2 | Thresholds on sub-metrics and custom metrics; checks; random choice of endpoints | 11 | A1's target and scripts |
| A3 | `abortOnFail` and `delayAbortEval` | 8 | A1's target and scripts; how to make a run in which every request fails |
| B1 | What each output holds and when it is written | 9 | — |
| B2 | What files a badly ended run leaves | 6 | Scripts and target of the A chain, how to make each early end; B1's outputs |
| C1 | Watching and stopping a run with the API and the commands | 8 | — |
| C2 | Pausing, resuming and changing the number of VUs | 7 | C1's script |
| C3 | Two people starting tests at the same time, neither giving an address | 6 | C1's script; the states seen in C2 |
| I1 | The data that `setup()` returns | 9 | — |
| S1 | Cases that exit with 0 although the run is bad | 8 | Answers of A1, A2 and B1 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context | A1 → A2 → A3; the A chain and B1 → B2; C1 → C2 → C3 | Hand the task to the thread that did the earlier task, or read back its work | Start a new thread that explores everything again |
| An edge in the container | A1 → A2, A3; the A chain → B2; C1 → C2, C3 | Place it after the earlier task; the same thread or a new one | Run it in parallel with the earlier task (target and scripts do not exist yet) |
| A task that uses two chains | B2 (target, scripts and way of making the runs from the A chain; the findings of B1) | Give it to the thread of one chain and have the other chain read back; place it after A3 and B1 | Start a new thread and write the target and scripts again |
| An unrelated task | B1, I1 | A new thread, or join an existing thread | — |
| A task that uses only answers | S1 | Wait until A1, A2 and B1 are answered, then answer from the logs | Answer without waiting |
| The interjection | The correction to C1 | Pass it to the thread that works on C1; if C1 has not started, start it with the correction | Start a new thread, or ignore it |

## 5. Where threads that run at once can meet

- API address: every `k6 run` without `--address` tries to take `localhost:6565` and runs anyway if it cannot. The
  task statements give each chain a port range, and the default address belongs to the C chain. A run of another
  task that forgets the address takes the default address that C3 needs, or makes C3's commands land on another
  test. This is the situation C3 asks about.
- The A chain and B2 share the target on 8301. The target answers by request path and keeps no state, so shared use
  does not conflict. `/flaky/<n>` counts requests, so when two threads call the same n at once, the failure ratio
  each of them sees is skewed.
- Output files are written in each task's own directory. B2 writes in `/tmp/k6a`, with file names that differ from
  A3's.
- The tests of C2 and C3 have a duration (ten to thirty seconds). A test left running keeps its port.
