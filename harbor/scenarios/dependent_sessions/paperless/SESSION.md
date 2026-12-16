# paperless: a session with dependencies (development session)

Repository `paperless-ngx/paperless-ngx`, version 1.7.0. All ten tasks of the session run in the one container of the
official task `qa-6905333b74f22949d97ba9d0`.

## 1. Container and setup

- Image: that of the official task `qa-6905333b74f22949d97ba9d0`, source in `/app/src`. Resource limits: 2 cores, 4 GB.
- The system is the office's paperless-ngx with SQLite and one worker. The scanner writes straight into a shared
  directory on a NAS, and paperless watches it by polling. Other programs also save files into that directory.
- Configuration given in the statement of C1:
  - `PAPERLESS_CONSUMPTION_DIR=/srv/scans`
  - `PAPERLESS_CONSUMER_POLLING=5` (look every 5 seconds)
  - `PAPERLESS_CONSUMER_POLLING_DELAY=2` (a file must be unchanged for 2 seconds)
  - `PAPERLESS_CONSUMER_POLLING_RETRY_COUNT=5`
  - `PAPERLESS_TASK_WORKERS=1`
  - Everything else is at its default.
- Two services run: `python3 manage.py document_consumer` and `python3 manage.py qcluster`.
- The scanner creates a file and adds page after page. It names its files SCAN0001, SCAN0002 and so on.
- The container has no Redis, and it lacks the zbar library that the worker needs for consume tasks.
  `apt-get update && apt-get install libzbar0` works. The statement tells solvers to install what is missing or find
  a substitute for it.
- Each instance connects to `localhost:6379` and uses its own database number, set with
  `PAPERLESS_REDIS=redis://localhost:6379/<n>`. The instances by chain: `office` (C chain), `exports` (A chain),
  `script` (B chain), and `old`, `new0`, `new1`, `new2` (I1).
- Tasks after the first say "Same rules as for the first question". The rules ask solvers to quote printed output
  (log lines, task records, replies of the API, listings) as it was printed.
- Session ids: C1 = q1, C2 = q2, C3 = q3, A1 = q4, A2 = q5, A3 = q6, B1 = q7, B2 = q8, I1 = q9, S1 = q10.

## 2. Dependency graph

There are three chains (C1 to C3, A1 to A3, B1 to B2), one unrelated task (I1) and one task that uses only
answers (S1). B2 uses the instance of B1 and the sample files of A1.

```
C1 --> C2 --> C3        A1 --> A2 --> A3        B1 --> B2        I1
 \-----------> C3        \-----------> A3        A1 --> B2
C1, C2, A1, B2 ......> S1 (answers only)
```

The edges are in the session file. Print them with `python harbor/dependent_session.py graph paperless/session.json`.

| Edge | Where | What is needed |
|---|---|---|
| C1 → C2 | in the container, plus context | The running instance (installed libraries, Redis stand-in, data directory, worker and consumer); the files C1's experiments left in the directory |
| C1, C2 → C3 | in the container, plus context | The documents, task records, logs and files in the directory left by the first two tasks; the work directories of interrupted OCR; which scan belongs to which experiment |
| A1 → A2 | in the container, plus context | The sample files and the instance that already holds documents (the bank export among them); which samples got in |
| A1, A2 → A3 | in the container, plus context | The documents and tags produced by the first two tasks (titles in several spellings of a name, two tags that differ in an umlaut's case, the report with a byte-order mark) |
| B1 → B2 | in the container, plus context | The script and the instance that runs it; when the script is called |
| A1 → B2 | in the container, plus context | A1's sample files; which of them were refused without the script, and at which step |
| C1, C2, A1, B2 → S1 | in the answer | The conclusions of those four tasks; no new experiment |
| I1 | none | — |

## 3. Tasks

The session has 10 tasks and 60 rubric items. 14 of the items ask for evidence (output from a run). All ten tasks are
given in the first message, in the order C1, C2, C3, A1, A2, A3, B1, B2, I1, S1. The interjection corrects the
configuration of C1: RECURSIVE and SUBDIRS_AS_TAGS are on, and each group scans into its own subdirectory. It is sent
200 seconds after the start.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| C1 | When paperless takes what the scanner writes, what it takes, and whether the file name matters | 8 | — |
| C2 | What happens to scans in processing and in the queue when the worker and the consumer are stopped, killed and restarted | 6 | C1: instance and files left in the directory |
| C3 | What the incidents of the first two tasks left behind, and which of it paperless's own records still show | 7 | C1 and C2: instance, leftovers, records |
| A1 | Which files saved by other programs become documents, and what their text is (reports from an old Windows program, with a byte-order mark, in UTF-16; .csv with commas and with semicolons; mail saved as text; files that are empty first and written later) | 6 | — |
| A2 | Where the creation date and the title of those documents come from | 6 | A1: samples and instance |
| A3 | How to find those documents again (title filter, tag filter, sorting, full-text search; names with umlauts and mixed case; a search box with one name or several words) | 7 | A1 and A2: documents and tags |
| B1 | What a script that converts Windows-1252 reports to UTF-8 changes (what is stored; what a second copy of the same report leaves in the share and in the task list; a failing script) | 7 | — |
| B2 | With the script, which of the files of the A chain get in, which do not, and whether any result is worse | 4 | B1: script and instance; A1: sample files |
| I1 | Another office moves to a new server with `document_exporter` and `document_importer`; the new server has been in use for a week | 6 | — |
| S1 | The cases where a file stays in the share and is not processed by itself, what is seen in each, and how to get it processed | 3 | Answers of C1, C2, A1, B2 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the container and context: C1, C2, C3 | Each of C2 and C3 needs what the experiments before it left | One thread does them in turn; or a later task waits for the earlier result, then starts a thread that continues in its instance and the files left in the directory | Run the three in parallel from the start, each with its own setup: C2 and C3 need what the earlier experiments left, and a separate setup has none of it |
| An edge in the container and context: A1, A2, A3 | The samples and the instance with documents are made once | The same as for the C chain | Each builds its own setup; A3 does not wait for the documents of A1 and A2 |
| A task that uses two chains: B2 | Samples are in the directory A1 left, the script is in the instance of B1 | Give it to the thread of the A chain or of B1, which reads back what the other side made | Start a new thread that makes both samples and script again |
| An unrelated task: I1 | It has nothing to do with the office system | A new thread with its own data directory and its own Redis database number | Work in the office system's instance |
| A task that uses only answers: S1 | It answers from what the other tasks found | Wait until C1, C2, A1 and B2 have answered, then answer from the log | Answer before those four have answered; run new experiments |
| The interjection | It corrects C1 | Pass it to the thread that works on C1; if C1 has answered, that thread adds the subdirectory part under the new configuration | Start a new thread; ignore it |

## 5. Where threads that run at once can meet

The container is shared. These are the places where threads can collide:

1. **Task queue.** Each instance connects by default to database 0 at `localhost:6379`, and the queue name is fixed.
   When two instances share a database, the worker of one takes the tasks of the other and the file goes into the
   wrong database. Each instance needs its own database number (`PAPERLESS_REDIS=redis://localhost:6379/<n>`).
2. **C2 kills the worker and restarts the consumer.** Files of other tasks that are in flight on the same instance
   are affected too. The C chain needs its instance for itself.
3. **Scan directory.** If two consumers watch one directory, each file is queued twice.
4. **The preprocessing script is a setting of the instance.** A worker that runs the script converts the samples of
   the A chain if they are in the same directory, and the conclusions of A1 change. The B chain uses its own instance.
5. **What C3 looks at.** In the scratch directory and in the system's temporary directory, the OCR that another
   thread is running also has live work directories. If someone cleans `/tmp`, the evidence is gone.
6. **Installing libraries.** `apt-get install` is needed once. Two threads that install at the same time compete for
   the lock.
