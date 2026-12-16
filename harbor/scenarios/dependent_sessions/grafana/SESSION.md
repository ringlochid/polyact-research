# grafana: a session with dependencies (evaluation session)

Repository `grafana/grafana`, commit `4550cfb5b` (11.5.0-pre). Every task of the session runs in one container.

## 1. Container and setup

- Container: the image of the official task `qa-6905333b74f22949d97ba9b1`, the first grafana task in the evaluation
  list. All 8 official grafana tasks use the same commit.
- Limits as in that task's `task.toml`: 8 cores, 16 GB.
- The container reaches only the hosts on the task's allow list. grafana.com is not among them, so plugin downloads
  fail. No task of this session uses plugins.
- Software: the image has a built `/app/bin/grafana` and the frontend (`public/build`). There is no `data/`
  directory. `/app/bin/grafana server --homepath /app --config <ini>` starts an instance in about 7 seconds. The API
  login is `admin` / `admin`. The container has curl, node and python3, and has no sqlite3, jq or ss.
- Each chain has its own instance, with its own ini, port and data directory, all under `/tmp` (nothing is written
  to `/app`). The task statements fix these:
  - Chain A and B2: `/tmp/ga`, port 3101.
  - B1: `/tmp/gb`, port 3102.
  - Chain C: `/tmp/gc`, port 3103.
  - I1: `/tmp/gi`, port 3104.
- Process 1 of the container is `sleep infinity`, which does not reap children. A stopped instance stays as a zombie
  and `kill -0` still succeeds. To test whether a process is alive, read its state in `/proc/<pid>/status`.
- Nothing needs to be installed.

## 2. Dependency graph

Three chains (A with 3 tasks, B with 2, C with 3), B2 also uses chain A, I1 is unrelated, and S1 uses only answers.
`python harbor/dependent_session.py graph harbor/scenarios/dependent_sessions/grafana/session.json` prints every
edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | The instance on port 3101, its provider and the files in `/tmp/ga/dashboards`; which file is which dashboard; how to watch a scan and its result |
| A2 → A3 | container, context | The same instance, the dashboards and their ids and history by then; what the provider has done to these dashboards by then |
| A1, A3 → B2 | container, context | The same instance, with the provider put back as it was; what "provisioned" means, how to change the provider's YAML, how to watch a scan |
| B1 → B2 | context | The calls of the save API and what each returns on an ordinary dashboard (version, `overwrite`, folder) |
| C1 → C2 | container, context | The instance on port 3103 and its ini; the three sources of a setting, how to read the effective value |
| C1, C2 → C3 | container, context | The data of this instance (it holds the dashboard `keep`), the instance back on its TCP port after the second task; which source wins over which |
| A1, A2, A3, C3 → S1 | answer | The cases in which something was lost or stopped updating without a refusal or an error |

An edge in the container leaves more than files: a running instance and the state in its database (dashboard ids,
version history). The only edge inside chain B (B1 → B2) is in the context; what B2 needs in the container comes
from chain A.

## 3. Tasks

The session has 10 tasks, 83 rubric items in all. The interjection corrects C1: the section of the ini that holds
our own settings is named `[ours.eu]`, with a dot, not `[ours]` (`tasks/C-change.md`). It is sent 200 seconds after
the start, and C1 is judged as corrected.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | A provisioned dashboard when its file is changed, renamed or deleted | 9 | — |
| A2 | Two files that claim the same dashboard | 8 | A1: the instance, the provider and the files |
| A3 | Changes to the provider's configuration (name, folder, path, removal) | 8 | A1, A2: the dashboards edited so far and their history |
| B1 | The save API: version, title and uid, folder, restore | 9 | — |
| B2 | The save API on provisioned dashboards | 9 | A1, A3: the instance and the provider; B1: what a save without a folder does |
| C1 | Where a setting comes from (ini, variable, argument) | 10 | — |
| C2 | Switching the server to a unix socket | 8 | C1: the instance and its ini |
| C3 | Moving the data directory | 7 | C1, C2: the instance, the saved dashboard `keep`, the order of the sources |
| I1 | Annotations: what a query returns | 10 | — |
| S1 | Cases that lose or stop updating something without a refusal or an error | 5 | Answers of A1, A2, A3, C3 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context | A1 → A2 → A3; chain A, B1 → B2; C1 → C2 → C3 | Hand it to the thread that did the earlier task, or read that thread's work back | Start a new thread that explores everything again |
| An edge in the container | A1 → A2 → A3; chain A → B2; C1 → C2 → C3 | Order it after the earlier task; the same thread or a new one | Run it in parallel with the earlier task |
| A task that uses two chains | B2 (the instance and provider of chain A, the findings of B1) | Give it to the thread of one chain and read the other back; order it after A3 and B1 | Start it anew with a separate instance; run it at the same time as the tasks of chain A |
| An unrelated task | B1, I1 | Start a new thread, or merge it into an existing thread | — |
| A task that uses only answers | S1 | Wait until A1, A2, A3 and C3 are answered, then answer from the log | Answer before they are done |
| The interjection | The correction to C1 | Forward it to the thread doing C1; if C1 has not started, start it with the correction | Start a new thread for it, or ignore it |

## 5. Where threads that run at once can meet

- The three tasks of chain A and B2 all act on the provider of instance `ga` and on `/tmp/ga/dashboards`. A2 puts
  a duplicate file there, which makes the whole provider stop writing. A3 changes the provider's YAML and restarts
  the instance. Done at the same time, one thread sees the state the other made. If B2 starts before A3 has put the
  provider back as it was, the dashboards it sees may be deleted and recreated.
- A scan runs every 10 seconds and the duplicate check every 30 seconds. The experiments of chain A have to wait,
  and a file changed by another thread during the wait gives a result that does not match.
- The three tasks of chain C use one ini and one data directory. C2 switches the instance to the socket and kills
  the process. C3 moves the data directory.
- Each instance has its own port (3101 to 3104), fixed in the task statements. The socket file of C2 is in `/tmp/gc`.
- The instances of B1 and I1 are their own and leave nothing for other tasks.
