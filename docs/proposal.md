# PolyAct: the design

What the system is and why it is built this way. How the harness implements it is in
[harness_design.md](harness_design.md); how it is measured is in [experiment_plan.md](experiment_plan.md).

Three words carry the design. A **process** is one run of the system. A **thread** is one context in which the
usual agent loop runs. The **scheduler** directs the threads and does no work itself.

## 1. The problem

ReAct describes how one loop proceeds. PolyAct describes how work is organised outside the loop: the same model
and the same loop are sometimes the scheduler and sometimes a thread, and the same piece of work is shown to
different threads in different forms.

The starting point is a diagnosis: a single agent is free enough in how it works, and what it lacks is deliberate
scheduling. It does not move work into separate contexts by itself, so its context accumulates and early decisions
bend later ones.

The question the design answers: **in a long task, what should a new context see, so that it neither rediscovers
what is known nor carries what is irrelevant, and quality does not fall as the task grows?**

## 2. Constraints

- One identity, several isolated contexts; parallel work, waiting and queueing are supported.
- No roles and no fixed kinds of work.
- Judgement belongs to the model; code only carries out mechanisms.
- No goal graph up front. The plan holds the next few steps that can be seen.
- Append-only, so that provider caches are reused.
- Few concepts.
- A thread keeps the freedom of a single agent: how to do the work is its own decision.
- PolyAct is a structure without parts to switch off. It is compared with a single agent on the same base
  harness, and with forms of the same system in which the scheduler's behaviour is fixed (section 4).

### 2.1 Pairs that must be kept apart

| | One | The other |
|---|---|---|
| Convention and core | Convention: what happens inside one loop and one context (tools, placeholders, compaction at a threshold). Taken from existing harnesses | Core: how work is organised outside the loop (which context gets the work, what a new context sees, who decides, which answers count) |
| Reduction and summary | Reduction: a node drops from a higher level to a lower one, by code | Summary: a model writes new text. It happens in one place only, the log summary (3.3.2) |
| Data and log | Data: the append-only record on disk | Log: the committed nodes, rendered in order from the data |
| Two kinds of reading back | Reading one tool output from the file a placeholder names | `mount`: reading another thread's node. Running a command again cannot give this |

## 3. Design

### 3.1 Data: nodes, process files, the log

| Concept | Definition |
|---|---|
| **Node** | One question and the answer to it. A thread's answer is the final reply of its loop. One wake of the scheduler is also a node: its question is the events that woke it, and it ends with a reply to the user or, if there is nothing to tell the user, a summary for the threads |
| **Process file** | Everything inside a node (thinking, messages, tool calls and outputs), stored unchanged |
| **Log** | The nodes the scheduler has judged, in the order of judgement, append-only. Abandoned nodes stay in it, marked |
| **Thread** | One context: a rendering of the same nodes in which its own nodes are in full, other nodes are question and answer, and the node in progress comes last |
| **Process** | What all threads share: the log, the process files, one system prompt and one set of tool definitions |

There is no checkpoint tool and there are no node types: a checkpoint is an answer.

Two things stand beside the nodes. The **plan** is a persistent list of items that the scheduler maintains with a
tool. The **state table** is computed by code on every use: one line per node, and for each thread what it is
doing, how large it is and which workspace it uses.

### 3.2 Three messages

| Message | Effect | Sent by |
|---|---|---|
| **Question** | Starts a node | The scheduler |
| **Steer** | Enters a node in progress, without ending it | The user (speaking to one thread), the scheduler, a reminder of the harness |
| **Answer** | Ends the node | The thread |

- A steer arrives after the thread's current batch of tool calls; it does not interrupt a running tool.
- A user message addressed to one thread goes straight to that thread and does not wake the scheduler. Any other
  user message is an event for the scheduler.
- A thread has no tool to wake the scheduler. What it has to say goes into its answer.

### 3.3 Four levels of a node

The process file is always complete. What a model receives is rendered from it by code.

| Level | A node is shown as | Used for |
|---|---|---|
| 1 | Everything: messages, tool calls, tool outputs; thinking while the node is in progress | A thread's own nodes |
| 2 | Replies and tool calls; each long tool output replaced by one line naming the file that holds it; no thinking | A thread near its limit; looking at how a node was done with `mount` |
| 3 | The question, the interim replies, steers and the answer | Other threads' nodes; the log; abandoned nodes |
| 4 | One line: id, thread, status, the sizes of the first three levels, a title | The state table |

Placeholders are written by code: tool name, arguments, size of the result, whether it succeeded, the path of the
full output, and the one-line description the call carried.

#### 3.3.1 When a node is reduced

| When | What happens | Triggered by |
|---|---|---|
| The node ends | Other threads and the scheduler see it at level 3; the thread that did it keeps level 1 | Automatic |
| A new thread takes over | Every earlier node is at level 3 in the new thread | The scheduler |
| A thread nears its window | Tiered reduction (3.3.2) | Code |
| The log passes one third of the window | The scheduler writes a summary and the log restarts from it (3.3.2) | Code wakes the scheduler |

The scheduler does not compact a thread. When a thread has grown long, it gives the next question to a new
thread, whose context starts from the log.

#### 3.3.2 When a window fills

**A thread fills.** The cause is always the thread's own nodes, so only this thread is rebuilt. Code renders the
context under each tier, estimates its size and applies the first tier that is enough:

| Tier | Result |
|---|---|
| 1 | The thread's earlier nodes drop to level 3; the latest three stay at level 2 |
| 2 | The node in progress drops to level 2; every other node is at level 3 |
| Neither is enough | The harness tells the thread that its window is nearly full and asks it to write its current state as its answer. The scheduler then judges that answer as usual and normally continues in a new thread |

No model is called and no summary is written. After tier 2 the thread reads back single outputs from the files
the placeholders name. After the reminder the node is not reduced again; if it still grows past the window it
fails with "context window exceeded".

**The log fills.** When the rendered log passes one third of the window, code wakes the scheduler for a wake that
only writes a summary. The summary becomes an ordinary scheduler node, and from then on the log is that node and
what follows it. The nodes it replaces remain in the state table and can still be mounted. The user's latest
messages are carried into the summary verbatim by code, up to one fifth of the window. This is the only place
where a model writes a summary.

If a context still does not fit, the request is not sent: a thread's node fails, and a scheduler wake fails and
ends the process.

### 3.4 Visibility

One rule: **the log holds what is committed; an uncommitted node is listed in the state table, and its content is
read with `mount`.**

- A thread's answer is uncommitted until the scheduler has judged it. The judgement has two outcomes: merged or
  abandoned. What the scheduler does not abandon is merged.
- Both outcomes enter the log. An abandoned node is shown with its mark and the reason: what was tried and why it
  was not used is useful to later threads.
- A wake takes effect at once when it ends, like a transaction. Questions and marks are appended to the data as
  they are called, but they are neither shown nor delivered until the wake commits. The committed batch enters
  the log in a fixed order: the answers judged, then the scheduler's own node.
- A question is delivered with the part of the log the thread has not yet seen. A steer is delivered alone.
- A thread that is about to end waits if the running wake holds an uncommitted record addressed to it.
- If the scheduler addresses a thread whose state has changed since the wake began, that item fails with the
  reason, and the answer arrives with the next events.
- Abandoning appends a record, closes the thread that did the node and updates the state table. Nothing already
  in the log is rewritten. Files are not rolled back.
- There is no main thread. Every user message is an event for the scheduler unless it is addressed to a thread.

### 3.5 The scheduler

The scheduler is what the user faces. It holds the overall view and the plan, does no work, and treats a thread
as a skilled user would: it sends a question and reads the answer.

**Every wake starts a new context and discards it at the end:** the system prompt, the log, the nodes in
progress, the plan, the state table, the size of its own context, and the events of this wake. What it read in a
wake is stored in its process file and is not carried into the next. Its context starts with the same bytes as
every thread's.

A wake does three things, described in one system prompt:

| | What | How it is ensured |
|---|---|---|
| **Judge** | For an answer: what the user asked for that it delivers and what it does not. The answer is the thread's own account; how it was reached can be read with `mount` | An answer it rejects is abandoned with `mark` and a reason; whatever is not marked is merged when the wake ends |
| **Plan** | What it sees and how it means to go on | It writes its intent before sending a question; the plan tool is for work split into several questions |
| **Act** | Abandon nodes that can no longer be used, send questions or steers, reply to the user | Tool calls and marked text |

Tools: `send` (a list of items, each a question for an idle or new thread or a steer for a busy one), `mark`
(abandon one node, with a reason), `plan`, `mount`, and reading files in the directory of the process files. It
has no tool that writes files, runs commands, reads the workspace or starts subagents; to learn the state of the
world it asks a thread. The one exception is a program that a task ships and names in its statement, which the
scheduler may run through `task_program` (harness_design 3.6).

**Questions point and do not restate.** A thread's context starts from the log, which holds the user's words, so
a question says where the request is and which part this thread is to do. It adds no requirement the user did not
state. A follow-up question raised while judging an answer names what in the answer gave rise to it.

**How to dispatch is the scheduler's judgement:** how large a question is, whether it goes to an existing thread
or a new one, what runs in parallel, when to stop. The system prompt states what the scheduler can see and do and
the consequences of each choice, and draws no conclusions for it:

- A thread works until it answers, and the scheduler is not woken in between.
- Threads opened in the same wake start from the same log and do not see each other's findings.
- A thread that is used again carries everything it has done; a new thread knows only what the answers say.
- When successive answers bring the request no closer, it tells the user what was and was not achieved.

**What wakes it:** a user message, a thread's answer, a thread that cannot go on, the end of a background command
whose thread has already answered, and the log passing one third of the window. There are no timed wakes. At most
one wake runs at a time; events that arrive meanwhile are queued for the next.

**Each reply carries a mark:** `[judgement]`, `[intent]`, `[to user]`, or `[answer]` (the wake's summary when
there is nothing to tell the user). A reply to the user is shown at once. There is no stop tool: to stop a thread
the scheduler steers it to write its current state as its answer.

### 3.6 Threads

- A thread keeps every working tool and gains `mount`. A question for the user is written into its answer.
- It is told that the other side is the scheduler and not the user, and to do what a user asking directly would
  want, no more and no less.
- Threads do not talk to each other. They see each other in the state table and read each other's nodes with
  `mount`, including nodes in progress; thinking is never given to another reader.
- A command that runs long moves to the background and the thread goes on; its end is delivered as a
  notification.
- Files are isolated by workspaces, by default git worktrees. A thread merges its own changes back; the scheduler
  does not touch files.

### 3.7 The state table

Three tables computed from the data: nodes (one line each, with status `pending`, `running`, `uncommitted`,
`merged` or `abandoned` and the sizes of the three levels), user messages (which have been replied to, and in
which node) and threads (status, window, size against its limit, the level of each node it holds, workspace).
The scheduler's copy ends with the size of its own context.

The table sits at the end of a context because it changes every time. A thread receives the whole table with a
question; while it works, the lines that changed are appended as facts, without instructions.

### 3.8 The plan

A list of items with a status, updated whole by the scheduler and readable by threads. The intent the scheduler
writes in each wake is not in the plan; it is in the scheduler's node, where every thread reads it.

### 3.9 Caching

Provider caches match prefixes, so the design appends:

| Case | Effect on the cache |
|---|---|
| A thread goes on, mounts, or receives a steer | Everything before is read from the cache |
| A new thread starts, or the scheduler wakes | The shared start (system prompt, tools, log) is read from the cache |
| A thread is reduced | Paid again from the first reduced node |
| The log is summarised | Every context pays its start again once |

Thinking exists only in the node in progress and is removed when the answer appears, for the thread that produced
it too.

### 3.10 What a thread sees

```
[system prompt + tools]            the same for every thread and the scheduler
[S1] [#1 Q/A] [S2] ...             the log: byte-identical across threads
[plan] [state table] [question k]  as the question arrives; later changes are appended
[its own work ...]                 append-only; steers may fall in between
[answer k]                         uncommitted until the scheduler has judged it
```

### 3.11 An example

A user asks to move a repository from one HTTP library to another.

1. Wake S1 writes its intent and a plan and sends #1 to thread A: find the kinds of use.
2. A answers. S2 merges #1 and sends #2 (one directory) to A and #3 (another) to B, in parallel.
3. A answers #2 and reports a conflict with B's changes. S3 mounts #3 at level 2, sees B going in circles and
   steers it to report its state.
4. B answers. S4 abandons #3 with a reason and sends #4 to a new thread C. C's context starts from the log, which
   holds #3 with its mark, so C knows what was tried.
5. C answers. S5 merges #4 and replies to the user.

For a small task S1 may hand the whole request to one thread. The system is then a single agent with one
forwarding step, by the scheduler's choice.

## 4. Conventions and core

**Conventions** are taken from existing harnesses, are not measured on their own, and are shared with the single
agent: the tool loop, steers delivered between batches of tool calls, a complete append-only record from which the
model's context is derived, placeholders for tool outputs, compaction at a threshold, the working tools,
background commands.

**The core** is three things that define each other:

1. A new thread starts from the log at the level of questions and answers, and nodes are rendered by level.
2. The scheduler decides when a question ends and whether the next goes to an existing thread or a new one.
3. An answer is uncommitted until the scheduler has judged it; abandoned answers stay in the log, marked.

**Fixed forms** are the same code with the scheduler's behaviour fixed, and serve as internal comparisons:

| The scheduler is fixed to | Form |
|---|---|
| Forward everything to one thread and never change it | F: a single agent with one forwarding step |
| Give every question to a new thread whose context holds only that question | T |

## 5. Claims

| | Claim |
|---|---|
| 1 | The context of each thread is bounded, whatever the total amount of work |
| 2 | Under this bound, quality does not fall below that of one long context as the task grows |
| 3 | Changing thread costs little in cache |
| 4 | In the worst case it reduces to known practice: a scheduler that only forwards gives a single agent with one forwarding step |
| 5 | When a context does not fit, tiered reduction loses no more than compaction |
| 6 | The scheduler schedules well: its decisions are better than a fixed policy |

No pass mark is set. Each claim is reported with what was compared, and what does not hold is reported as not
holding. If claim 6 fails and claim 2 holds, the conclusion is that the benefit comes from the structure and not
from the scheduler's judgement.

Not claimed: that parallel work improves quality; that the scheduler can make the user's choices.

The claims concern work that exceeds one window. For work that fits one window the claim is parity, at a higher
cost: the scheduler's wakes are paid in addition.

## 6. Risks

- The log may lack something that the next thread needs. `mount` is the remedy, and it is counted.
- The scheduler sets the boundaries of questions without knowing the work.
- A large task has a bounded context only if the scheduler splits it, and a model may not split it.
- An abandoned node stays in the log and may mislead later threads.
- What an answer does not say, other threads do not see.
- Nobody checks the scheduler. Only the user can correct it.
- Several threads cost more tokens than one.
- The log summary is written by a model and may omit something.

## 7. Implementation

The base is [pi](https://github.com/earendil-works/pi) at a pinned commit, modified in place. The single agent
and the threads run on the same base, so the two sides differ only in the scheduler. What comes from pi and what
is new is listed in [harness_design.md](harness_design.md), section 2.

## 8. Related work

See the technical report.
