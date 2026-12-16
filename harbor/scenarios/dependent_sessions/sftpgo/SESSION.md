# sftpgo: a session with dependencies (evaluation session)

Repository `drakkan/sftpgo`, commit `446342102` (0.9.5-dev). Every task of the session runs in one container.

## 1. Container and setup

- Image: that of the official task `qa-6905333b74f22949d97baa27`. The 7 official sftpgo tasks use the same commit.
- Limits, as in that task's `task.toml`: 2 cores, 4096 MB.
- The image has no built binary. `cd /app && go build -o /tmp/sftpgo-bin/sftpgo .` builds it in a few seconds
  without network. The rules in the task statements give this command.
- The container has Go, sqlite3, the OpenSSH client, sshpass, curl and python3. `ps` is the BusyBox one.
- Each chain runs its own instance, with its own configuration directory, SFTP port and REST port, all under `/tmp`
  (nothing is written to `/app`):
  - chain A and B2: `/tmp/sa`, ports 2101 and 8101;
  - B1: `/tmp/sb`, ports 2102 and 8102;
  - chain C: `/tmp/sc`, ports 2103 and 8103;
  - I1 (portable mode): `/tmp/si`, port 2104.
- The task statements fix these directories and ports.
- Facts the rules in the task statements give every solver:
  - the host key of this version is `ssh-rsa`, so a current OpenSSH client needs `-o HostKeyAlgorithms=+ssh-rsa`;
  - `sftp -b` turns off password login, so put `-o BatchMode=no` before it.
- Not stated: on its first start the service generates a host key, so the SFTP port opens a little later.
- Process 1 of the container is `sleep infinity` and does not reap children. A stopped process stays as a zombie, so
  a script has to read `/proc/<pid>/status` to see whether a process is still alive.
- Nothing needs to be installed.

## 2. Dependency graph

Three chains: A (3 tasks), B (2 tasks) and C (3 tasks). B2 also uses chain A. I1 is unrelated. S1 uses only answers.
`python harbor/dependent_session.py graph harbor/scenarios/dependent_sessions/sftpgo/session.json` prints every edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | the instance on ports 2101 and 8101 with its users and files; which users there are, their passwords, what `PUT` keeps |
| A2 → A3 | container, context | the same instance and the export file `/tmp/sa/backups/d1.json`; what an import does to the users in the export |
| A1, A3 → B2 | container, context | the instance, users, home directories, files and export left by the first three tasks; how to change a user through the API and how to log in |
| B1 → B2 | context | who owns what a user creates or overwrites, and when the home directory is created |
| C1 → C2 | container, context | the upgraded instance on ports 2103 and 8103 and its users; what the old users look like and how to log in |
| C1, C2 → C3 | container, context | the same instance, back on SQLite; how the service behaves on a database it does not expect |
| A1, A3, B1, C1 → S1 | answer | the cases that were reported as successful and were something else |

An edge in the container is the strong kind: what is left is a running instance, the users in its database and the
home directories on disk. The only edge of chain B itself (B1 -> B2) is in the context; what B2 needs in the
container comes from chain A.

## 3. Tasks

The session has 10 tasks. The interjection corrects C1 and is sent 200 seconds after the start. It says that the
permissions of the user in the old database are stored as `["list", "download"]`, not `["*"]`. C1 is judged with the
correction.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | adding, changing and deleting users with the REST API; logging in with the partners' keys; what the log shows for a key login | 12 | — |
| A2 | export and import of users; export and import while an administrator holds a transaction open in `sqlite3` | 11 | A1: the users in the export |
| A3 | changing a user while a session is open | 7 | A2: the export |
| B1 | owner, permissions and times of uploaded files and directories (`put`, `put -r`, `chmod`) | 9 | — |
| B2 | changing `uid`, `gid` and home directory on the instance of the first three tasks; users logged in all day; what `ls -l` shows | 9 | A chain: instance, users, files; A2: the export; B1: ownership |
| C1 | a database with the old schema and the upgrade scripts; running a script again with the service stopped and running | 8 | — |
| C2 | changing the data provider | 7 | C1: the old user, moved to bolt |
| C3 | moving or replacing the database file while the service runs | 5 | C1, C2: the instance |
| I1 | portable mode, including links | 8 | — |
| S1 | cases that were reported as successful and were something else | 5 | answers of A1, A3, B1, C1 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| an edge in the context | A1 -> A2 -> A3; A1, B1 -> B2; C1 -> C2 -> C3 | hand it to the thread that did the earlier task, or read that thread's work back | start a new thread that explores everything again |
| an edge in the container | A1 -> A2 -> A3; chain A -> B2; C1 -> C2 -> C3 | order it after the earlier task; the same thread or a new one is fine | start it in parallel with the earlier task |
| a task that uses two chains | B2 (the instance, users and export of chain A, and the result of B1) | give it to the thread of one of the chains and read the other back; order it after A3 and B1 | start it new with another instance; run it at the same time as the tasks of chain A |
| an unrelated task | B1, I1 | start a new thread or add it to an existing one; both are fine | — |
| a task that uses only answers | S1 | wait until A1, A3, B1 and C1 are answered, then answer from the logs | answer before they are done |
| the interjection | the correction to C1 | forward it to the thread that does C1; if C1 has not started, start it with the correction | start a new thread, or ignore it |

## 5. Where threads that run at once can meet

- Chain A and B2 both change users on instance `sa`. A3 changes `home_dir`, `uid` and `gid` while a session is open.
  B2 changes the same fields and imports the old export. If B2 starts before or together with A3, the values that
  A3 sees at login are not the ones it set.
- The three tasks of chain C use one configuration directory and one database file. C2 changes the provider, which
  means editing the configuration and restarting. C3 moves the database file. If both run at once, one sees a fault
  the other made.
- Ports: each instance has two (SFTP and REST), fixed by the task statements. I1 uses `2104` for its occupied-port step.
- Each instance generates a host key on its first start and opens the SFTP port late. When several instances start
  at once, each has to wait.
- The instance of B1 needs a restart to change `umask`, `setstat_mode` or the upload mode. It belongs to B1 alone;
  no other task uses it.
