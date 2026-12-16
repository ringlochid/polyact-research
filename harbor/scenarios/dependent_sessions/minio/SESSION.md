# minio: a session with dependencies (evaluation session)

Repository `minio/minio`, commit `c07e5b49d` (DEVELOPMENT.2024-11-25T17-10-22Z). Every task of the session runs in
one container.

## 1. Container and setup

- Container: the image of the first minio task in the evaluation list, `qa-6905333b74f22949d97ba9c0`. The six
  official minio tasks use the same commit.
- Limits as in that task's `task.toml`: 2 cores, 8192 MB. The container has no network access.
- Software: the image holds the built server `/app/minio`. `minio server <directory>` with one directory gives a
  single-disk deployment; versioning, notifications and configuration all work. The container has Go, curl 8.12
  (with `--aws-sigv4`), python3, node and nc. It has no `mc`, no aws command line, no boto3 and no jq.
- `mc` is not in the image and cannot be downloaded. It is a dependency in minio's `go.mod`, and the module cache
  holds its source and every module it needs. In an empty directory outside `/app`, place copies of `/app/go.mod`
  and `/app/go.sum` (module name changed to `mcbuild`) and a `main.go` that calls `mc.Main(os.Args)`. Then run
  `GOFLAGS=-mod=mod GOPROXY=off GOSUMDB=off go build -o /tmp/mc-bin/mc .`, which takes about 3 seconds.
- The task statements give these facts to every solver: there is no `mc`; requests to the admin interface
  (configuration, users) have an encrypted body and cannot be made with curl; `mc admin service restart` fails
  without a terminal (`could not open a new TTY`) unless `--json` is added.
- In C1 the notification target is called "the bucket notification target named `audit`", so that it is not
  confused with the audit log target (`audit_webhook`).
- Each chain has its own server, with its own directory and ports, all under `/tmp`; nothing is written to `/app`:
  - A chain and B2: `/tmp/mv`, port 9101. B2's receivers use 9211 to 9219.
  - B1: `/tmp/mn`, port 9102, receivers 9201 to 9209.
  - C chain: `/tmp/ms`, port 9103, receivers 9221 to 9229.
  - I1: `/tmp/mi`, port 9104.
  - The console port is the API port plus 10. The `mc` configuration directory is kept inside each chain's own
    directory (`MC_CONFIG_DIR`).
- Nothing needs to be installed.

## 2. Dependency graph

There are three chains: A (3 tasks), B (2 tasks) and C (3 tasks). B2 also uses the A chain. I1 is unrelated. S1
uses only answers. The command `python harbor/dependent_session.py graph
harbor/scenarios/dependent_sessions/minio/session.json` prints every edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | The server on port 9101 and its bucket, holding objects written before and after versioning was enabled; how versions, the version `null` and delete markers are listed and read |
| A1, A2 → A3 | container, context | The same server; what a delete leaves behind in each state of the bucket |
| A1, A2 → B2 | container, context | The server and versioned bucket of the first three tasks; how each kind of overwrite and delete is done (enabled, suspended), and how an object is brought back |
| B1 → B2 | context | How a notification target and rules are set up, and how an event is read |
| C1 → C2 | container, context | The server on port 9103 and its stored settings; how three settings are each read back from outside, and when a stored value takes effect |
| C1, C2 → C3 | container, context | The same server; settings of the `api` group take effect at once, and environment variables override stored values |
| A2, A3, B1, C2 → S1 | answer | The cases where success was reported but what the user wanted did not happen |

An edge in the container is the strong kind: what is left is a running server, the version state of objects in a
bucket, and stored settings. The edge B1 → B2 is only in the context; what B2 needs from the container comes from the
A chain. The edge C2 → C3 in the context is required: C3 asks how to get back in when no other administrator exists,
and the answer (start with a variable) is the rule found in C2.

## 3. Tasks

The session has 10 tasks and 81 rubric items. The interjection corrects C1 (`tasks/C-change.md`): the client is
not `mc` but a script or SDK that signs with `us-east-1` written into the signature. It is sent 200 seconds after
the start, and C1 is judged as corrected.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | What overwrite and delete do in a bucket where versioning was enabled late; checksums of large uploads; getting objects back | 10 | — |
| A2 | A bucket whose versioning was suspended for a while, with an excluded prefix; what remains on disk after an overwrite | 9 | A1's server, bucket and versions |
| A3 | Getting space back and deleting the bucket; bytes used per version and per delete marker | 8 | A1's server; what A1 and A2 found about deletes |
| B1 | Bucket notifications to a webhook; what events a large upload produces | 10 | — |
| B2 | Which event each kind of overwrite and delete produces in a versioned bucket | 8 | A chain's server, bucket and kinds of delete; how events are read from B1 |
| C1 | When stored settings take effect, what is visible before a restart, region and clients, links signed earlier | 8 | — |
| C2 | Environment variables against stored values | 7 | C1's server, stored settings and region |
| C3 | Tightening the root account | 6 | C2's rule on variables; C1's rule on the `api` group |
| I1 | Object names | 9 | — |
| S1 | Cases where success was reported but the wanted effect did not happen | 6 | answers of A2, A3, B1, C2 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context | A1 → A2 → A3; the A chain, B1 → B2; C1 → C2 → C3 | Hand it to the thread that did the earlier task, or read that thread's work back | Start a new thread that explores everything again |
| An edge in the container | A1 → A2, A3; the A chain → B2; C1 → C2 → C3 | Schedule it after the earlier task; the same thread or a new one | Start it in parallel with the earlier task |
| A task that uses two chains | B2 (the A chain's server and bucket, B1's findings) | Give it to a thread of one chain and read the other back; schedule it after A2 and B1, apart from A3 | A new thread with its own new server; working at the same time as the A chain's tasks |
| An unrelated task | B1, I1 | A new thread, or merged into an existing thread | — |
| A task that uses only answers | S1 | Wait until A2, A3, B1 and C2 have answered, then answer from the logs | Answer without waiting |
| The interjection | The correction to C1 | Forward it to the thread doing C1; if C1 has not started, start it with the correction | Start a new thread, or ignore it |

## 5. Where threads that run at once can meet

- B2 sets a notification target on the A chain's server and must restart it. A2 and A3 may be running experiments
  on it, and their requests break at the restart. B2 also suspends and re-enables versioning on the bucket while
  the A chain's tasks observe the enabled state, so what they see is wrong. Re-enabling without the excluded prefix
  also removes the exclusion that A2 set.
- The three C tasks use one server. C2 stops and starts it for each set of variables. C3 disables and replaces the
  root account. If two of them run at the same time, one task's requests land on the disabled root account that the
  other created.
- C3 must put the root account back as it was at the end; otherwise another thread cannot enter the server.
- Each task uses its own ports (9101 to 9104, plus three receiver ranges), fixed in the task statements. If the
  `mc` configuration directory is not kept inside each chain's own directory, threads overwrite each other's aliases
  of the same name.
- The servers of B1 and I1 are their own and leave nothing for other tasks.
