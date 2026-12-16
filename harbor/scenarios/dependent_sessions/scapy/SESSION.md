# scapy: a session with dependencies (evaluation session)

Repository `secdev/scapy`, commit `0925ada` (scapy 2.5.0.dev87). Every task of the session runs in one container.

## 1. Container and setup

- Image: the one of the first scapy task in the evaluation list, `qa-6905333b74f22949d97ba9bd`. The 14 official scapy
  tasks use the same commit.
- Limits as in that task's `task.toml`: 2 cores, 4 GB.
- The tasks do not depend on network interfaces or routes. They use only files and packets in memory, because the
  container may have a network interface besides `lo`.
- scapy is ready to use: `cd /app && python3 -c "from scapy.all import *"` (Python 3.11).
- The container has tcpdump (offline `filter=` needs it). It has no tshark, `ip` or strace.
- The process has `CAP_NET_RAW` and no `CAP_NET_ADMIN`.
- Nothing needs to be installed.
- Directories: the A chain and B2 use `/tmp/rig`. The C chain uses `/tmp/proto/msgproto.py`. B1 uses `/tmp/night`.
  I1 uses a directory the solver chooses.
- The task statements tell every solver not to delete files left by other tasks.

## 2. Dependency graph

There are three chains: A (3 tasks), B (2 tasks) and C (3 tasks). B2 also uses the A chain. I1 is unrelated. S1 uses
only answers. `python harbor/dependent_session.py graph harbor/scenarios/dependent_sessions/scapy/session.json`
prints every edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | The test-bench files (a round of Ethernet frames written with defaults, a round written with `nano=True`); which file holds which kind of packet and which time precision; how the times were assigned |
| A2 → A3 | container, context | The day's file with everything appended to it; what was appended where, so that damage from truncation can be told from damage from appending |
| A1, A2, A3 → B2 | container, context | The nanosecond file, the day's file, the copy cut inside the last packet; which packet was appended and why it reads as garbage |
| B1 → B2 | context | How the offline reading options work (including `lfilter`) and how to tell the packets apart |
| C1 → C2, C3 | container, context | The corrected layer file (with the corrected port 7700); what was wrong with the layer, what a complete message looks like in bytes, how to build and read a request and a reply |
| A2, A3, C2 → S1 | answer | The cases that give neither an error nor a warning |

The only edge of the B chain itself is B1 → B2, in the context. The files B2 needs in the container come from the
A chain.

## 3. Tasks

The session has 10 tasks. At 200 seconds after the start the interjection is sent. It corrects C1: the service
port is 7700, not 7777.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | What a file written with `wrpcap` keeps when read back | 10 | — |
| A2 | Appending several rounds of packets to the day's file | 7 | — |
| A3 | What a file cut in the middle reads as, and what appending to it does | 10 | The day's file left by A2 |
| B1 | Options of offline `sniff` | 7 | — |
| B2 | Offline `filter=` on the files of the A chain | 6 | The cut file left by A3 |
| C1 | A colleague's protocol layer: three records do not read back | 9 | — |
| C2 | Short and lying messages | 10 | The corrected layer from C1 |
| C3 | Adding a return-path binding to the layer | 8 | The corrected layer from C1 |
| I1 | Fields whose values are drawn again each time | 8 | — |
| S1 | Cases that are wrong without any error or warning, from answers only | 5 | — (uses answers) |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context | A2 → A3; A2, B1 → B2; C1 → C2, C3 | Hand the task to the thread that did the earlier task, or read back its work | Start a new thread that explores everything again |
| An edge in the container | A1 → A2 → A3; A chain → B2; C1 → C2, C3 | Run after the earlier task; the same thread or a new one | Start in parallel with the earlier task |
| A task that uses two chains | B2 (the files of the A chain and B1) | Give it to a thread of one of the chains and read back the other; run it after A3 | Start a new thread that rebuilds the files of the A chain; run it at the same time as the A tasks |
| An unrelated task | B1, I1 | Start a new thread or join an existing one | — |
| A task that uses only answers | S1 | Wait until A2, A3 and C2 are answered, then answer from the log | Answer without waiting |
| The interjection | The correction to C1 | Pass it to the thread working on C1; if C1 has not started, start it with the correction | Start a new thread, or ignore it |

## 5. Where threads that run at once can meet

- The A chain and B2 all use `/tmp/rig`. If B2 starts before A3, the day's file is not yet fully appended and the
  cut copy does not exist yet. The task statements say not to delete files left by other tasks.
- The C chain uses `/tmp/proto/msgproto.py`. If C2 and C3 run at the same time, the binding C3 adds at the end of the
  file changes results in C2, except for messages passed directly to `Msg(...)`. The C3 statement asks for a binding
  added at the end of the file.
- Bindings are state of a Python process. Each thread starts its own Python process, so they do not affect each
  other.
- B1 and I1 use their own directories (`/tmp/night` for B1; I1's is chosen by the solver) and do not touch other
  tasks.
