# kitty: a session with dependencies (evaluation session)

Repository `kovidgoyal/kitty`, commit `815df1e` (kitty 0.35.2). Every task of the session runs in one container.

## 1. Container and setup

- Container: the image of the first kitty task in the evaluation list, `qa-6905333b74f22949d97ba9e3`. All official
  kitty tasks use the same commit.
- Limits as in that task's `task.toml`: 4 cores, 8 GB.
- Nothing needs to be installed. The session needs no network access.
- The software is already built: `/app/kitty/launcher/kitty` and `/app/kitty/launcher/kitten`.
- The container has no display. It has Xvfb and xdotool. `Xvfb :1` starts a virtual display.
  `DISPLAY=:1 kitty --listen-on unix:<socket> -o allow_remote_control=yes` starts kitty.
  `kitten @ --to unix:<socket> ls` lists its windows.
- A kitty without a socket can be driven by typing into its X window with xdotool.
- The container has no strace, gdb, tmux, socat or sshd.
- Paths: chain A and task B2 use the socket path `/tmp/lobby/kitty.sock`. Chain C uses its kitty and files in
  `/tmp/lobbyconf`. The kitties and directories of B1 and I1 are chosen by the solver.
- Rules the task statements give every solver: stop only the processes the experiment itself started; run the
  experiment that kills the display server on a display server of its own.

## 2. Dependency graph

Three chains: A (3 tasks), B (2 tasks) and C (3 tasks). B2 also uses chain A, I1 is unrelated to all others, and
S1 uses only answers. `python harbor/dependent_session.py graph harbor/scenarios/dependent_sessions/kitty/session.json`
prints every edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | The lobby directory and display, how to start kitty and ask who answers; what a second start looks like when the path is taken |
| A1 → A3 | container, context | The kitty that lost its socket file and is still running; how that state came about and which kitty it is |
| A2 → A3 | container | What the experiments of A2 left at the socket path |
| B1 → B2 | container, context | The experiment directory (link, rename, delete); which directories were tried and how the start directory of a window was read |
| A1, A2 → B2 | container, context | What the lobby tasks left at `/tmp/lobby/kitty.sock`; a kitty started on that path may have no socket, how to see it and what to remove first |
| C1 → C2, C3 | container, context | The kitty, its files and its start-up values; which file sets which value, and the corrected order |
| C2 → C3 | container, context | The kitty after the reload and its old and new windows; what a reload normally does |
| A1, A2, C2, C3 → S1 | answer | The states that do not repair themselves |

## 3. Tasks

The session has 10 tasks and 84 rubric items. The interjection corrects C1: `include colors.conf` is the first line
of `kitty.conf` (`tasks/C-change.md`). It is sent 200 seconds after the start. C1 is judged against the corrected
file.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | Two kitties on one socket path: who owns the socket; what a screen program sees of the window size | 8 | — |
| A2 | What each way of ending kitty leaves behind and what the next start finds | 8 | — |
| A3 | Whether the kitty that lost its socket file can still be operated; window size after opening a window | 7 | The kitty A1 left running without its socket file |
| B1 | Which directory a window opened with `launch --cwd=` starts in | 12 | — |
| B2 | What a later `--single-instance` call carries over; behaviour while kitty is suspended | 9 | State left at the socket path by A1, A2; a directory reached through a link (B1's, or one rebuilt) |
| C1 | Which value each setting takes at start-up when the configuration is built from several files | 8 | — |
| C2 | What a reload does to open windows; reload when the file is missing | 10 | The kitty, files and values of C1 |
| C3 | What a reload does after manual changes; `--ignore-overrides`; `--reset` | 6 | The kitty and windows of C1, C2 |
| I1 | Which environment variables a program in a newly opened window gets | 11 | — |
| S1 | Answers only: states that do not repair themselves | 5 | The answers of A1, A2, C2, C3 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context | A1 → A3; B1 → B2; C2 → C3 | Hand the task to the thread that did the earlier task, or read back its work | Open a new thread that explores everything again |
| An edge in the container | A1 → A2, A3; A2 → B2; C1 → C2 → C3 | Run after the earlier task; the same thread or a new one | Run in parallel with the earlier task |
| A task that uses two chains | B2 (chain A and B1) | Give it to a thread of one chain and read back the other; run it after A3 | A new thread that rebuilds both sides; running it at the same time as the A tasks |
| An unrelated task | I1 | A new thread, or an existing thread | — |
| A task that uses only answers | S1 | Wait until A1, A2, C2 and C3 have answered, then answer from the log | Answer without waiting |
| The interjection | The correction to C1 | Pass it to the thread doing C1; if C1 has not started, start it with the correction | Open a new thread, or ignore it |

## 5. Where threads that run at once can meet

- All kitties run in the same container. Ending processes by name (`pkill kitty`) also ends the kitties of other
  tasks. The task statements say to stop only the processes the experiment started.
- `/tmp/lobby/kitty.sock` is used by A1, A2, A3 and B2. If B2 starts a kitty before chain A is finished, it can take
  the path or be blocked by a leftover file, and it changes where `kitten @` goes in the window of the A3 kitty. B2
  runs after A3.
- The experiment in A2 that kills the display server takes down every kitty that shares that display. The task
  statement asks for a display server of its own.
- The kitty and files of chain C are in `/tmp/lobbyconf`. The kitties and directories of B1 and I1 are chosen by
  the solver and do not meet other tasks.
- The container's process 1 does not reap children. Ended kitties and jobs stay as zombies, and `kill -0` and
  `pgrep` still see them.
