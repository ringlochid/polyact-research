# PolyAct: the design of the harness

How the code is organised, how each part is built, and which parts of the base harness are used. What the system
is and why is in [proposal.md](proposal.md); how it is measured is in [experiment_plan.md](experiment_plan.md).
The source refers to the sections of this document by number.

Four premises:

1. PolyAct is a harness of its own. It is not an extension of the base and does not go through the base's
   extension system.
2. There is one path. The single agent (S) is one use of that path; the base's own session path is not kept.
3. What is uncertain gets an interface; what cannot be used as it is, is rewritten.
4. The reserved interfaces (3.8) must all be present. Where the base lacks one, the base is changed.

## 1. The base

The base is [pi](https://github.com/earendil-works/pi) at a pinned commit (`PI_PIN`), copied whole and modified
in place. pi's model catalogue, which pi fetches at build time, is stored in the repository so that a build needs
no network.

| Layer | Package | What it does | Here |
|---|---|---|---|
| 1 Model interface | `packages/ai` | One interface over the providers: messages, streaming, caching, usage, reasoning effort | Three changes, all in the OpenAI interface (section 2) |
| 2 Loop | `packages/agent` | Calls the model, runs the tools, calls the model again until it calls no tool | The loop function is used unchanged; the `Agent` class is not used |
| 3 Session | core of `packages/coding-agent` | Session files, system prompt, working tools, compaction, retries | Modified in place |
| 4 Interface | interface part of `packages/coding-agent` | Terminal interface and command line | The command line is changed; the terminal interface is not used |

The `Agent` class keeps the whole message history itself, which would duplicate the node store, so the loop
function is called directly. The loop function already offers what is needed: a callback that replaces the whole
context before each model call, a pull for steers after each batch of tools, a callback at the end of a turn that
can stop or ask for another reply, a check that can refuse a tool call, an entry that continues from the current
context, and one hook on the request body for cache marks.

```
packages/
├── ai/                    layer 1, three changes (section 2)
├── agent/                 layer 2, unchanged
└── coding-agent/src/core/
    ├── tools/             working tools: small changes; the command tool moves long commands to the background
    └── polyact/
        ├── command.ts     command-line entry
        ├── application.ts the interface the application layer sees (3.11)
        ├── runtime/       runner, thread, single agent, compaction, system message, model settings
        ├── store/         data file, views computed from it, thread files, events, usage records
        ├── render/        rendering: a thread's context, the log, the scheduler's context, the state table, mount
        ├── tools/         send, mark, plan, mount, todo, task_program, background commands, working tools
        ├── scheduler/     process (event queue and loop), one wake, prompt, marks, the two tiers
        └── workspace/     workspaces, execution environments
harbor/                    the connection to the benchmarks, and scripts (3.10)
```

## 2. Where each part comes from

| Part | Source | Note |
|---|---|---|
| Model interface | pi, three changes | On the subscription endpoint the system prompt is sent in a message and not in the instructions field (3.2); a 429 without a reset time is retried as rate limiting (3.4); a reply with a refusal part ends with the stop reason "refusal", which the runner records as a failed node (3.4) |
| Loop function | pi, unchanged | |
| Model configuration, login, output truncation, project instruction files | pi, unchanged | |
| Tools that read, write, edit and search | pi, small changes | Logic unchanged |
| Command tool | pi, changed | Moves a long command to the background; a limit on total duration (3.8) |
| Where tools execute | pi, changed | Each tool already has a replaceable part for "where files are and where commands run"; it is used to reach containers (3.7) |
| System prompt | pi, changed | Adds the description of the two identities; one prompt for all (3.3) |
| Compaction | pi, changed | Used by S and F only. Where it cuts and how it writes the summary are unchanged; its input is the message list built here |
| Runner | new | Replaces the `Agent` class: calls the loop, holds the steer queue, runs one loop at a time, retries, finishes a node. S, a thread and the scheduler are three uses of it (3.4) |
| Node store and commit, rendering, state table | new | proposal 3.1, 3.3, 3.4, 3.7 |
| Scheduler, event queue, `send`, `mark`, `mount`, `task_program`, plan | new | proposal 3.4, 3.5 |
| The two tiers of reduction | new | proposal 3.3.2 |
| Workspaces, execution environments | new | 3.7 |
| Connection to the benchmarks, sessions of several tasks | new | 3.10 |

Not used: pi's session files and session tree, the `Agent` class, the extension system, skills, the terminal
interface.

## 3. Design

### 3.1 What is stored

One directory per process:

```
<process>/
├── process.json             what this process is: id, form, models, settings. Written once, checked on every open
├── system.json              the system message shared by the whole process (prompt and tool definitions)
├── task-programs.txt        what the task's own programs printed about their use (3.6); absent unless a program is given with usage arguments
├── nodes.jsonl              the data: questions, answers, marks, changes of status. Append-only, committed in batches
├── events.jsonl             events, written here before they enter the queue
├── threads/<thread>.jsonl   every item this thread received or produced, in order of arrival
├── scheduler/<node>.jsonl   the record of each wake of the scheduler
├── plan.json                the plan
├── usage.jsonl              one line per model call: who, which node, input, output, cache read, cache write, duration
└── outputs/                 the full output of every tool call, one file each; a level-2 placeholder names its path
```

- **`nodes.jsonl` is the data, and the log is rendered from it.** The state table is computed from it too. It is
  also the scheduler's outbox: `send` and `mark` append a record when called, and the wake appends its own node
  and a "commit" line when it ends. A batch without a commit line is skipped on reading.
- **`threads/<thread>.jsonl` is both the process file and the record of how the thread's context grew.** Each
  item is one of: a delivered piece of the log, a restart of the log from a summary node, a plan and state table,
  a question, one of the thread's own messages, a steer, a change of the state table, a failed model call (kept
  as a record only), the end of a node. Append-only.
- Each delivered piece of the log records the position in the log up to which it reaches, so no cursor is stored.
- A node record holds the range of its items in the thread file, the sizes of its three levels and the workspace
  commit at its end.
- Thinking is stored unchanged in the thread file and is not given to anyone who mounts the node.
- The state table is not stored. A user message is an event that code numbers (`u1`, `u2`, ...) on arrival.

### 3.2 Rendering: from what is stored to the context sent

Before every model call the loop asks the runner for the whole context. The runner turns the items of the thread
file into messages in order, each node at its current level:

| The item belongs to | Shown as |
|---|---|
| A delivered piece of the log | Level 3, with the header line of each node |
| A node the thread has finished | Level 1 without thinking; level 2 or 3 after a reduction |
| The node in progress | Level 1 with thinking |
| Plan, state table, changes of the state table, steers | Unchanged |

- **Rendering is deterministic:** the same items at the same levels give the same bytes. As a thread works, new
  items are added at the end and nothing before them changes.
- **Earlier bytes change in three cases only:** thinking is removed when the answer appears; a reduction at the
  limit (3.5); the log restarts from a summary when the next question arrives.
- Whether thinking is removed after an answer is a setting (`--ended-thinking remove|keep`, default `remove`),
  fixed for the process and the same for S and threads.
- **Level 3 includes every interim reply.**
- **At level 2 a short tool output stays as it is:** an output no longer than three times its own placeholder is
  shown unchanged. `mount` and a thread's own reduction use the same rule.

The order of each context; one pair of brackets is one message:

```
thread:     [tools + system prompt] [log] [plan + state table + question k] [its own work ...] [answer k]
            the next question follows: [what entered the log meanwhile] [plan + state table + question k+1] ...
scheduler:  [tools + system prompt] [log] [nodes in progress + plan + state table + its own size + the events]
S:          [tools + system prompt] [the user's message] [all of its own work]
```

Where the log has a summary, "log" starts at the latest summary node.

Five choices follow from how provider caches work:

- **One message follows the log.** A new context can read only what preceded the last message of an earlier
  request, so the plan and the state table are joined to the question in one message.
- **A wake caused only by user messages appends the opening of its own node to the log message.** Otherwise the
  user's words would be in the last message, and the next wake could not read them from the cache.
- **The system prompt is sent in a message,** not in the instructions field of the request, which some models do
  not read from the cache.
- **Two cache keys per process:** one shared by the threads, one for the scheduler. A lone first thread uses the
  scheduler's key.
- **On providers that cache only up to marked positions, one mark is added at the end of the first user
  message,** which is the log.

Server-side conversation state is off: every request carries the whole context.

### 3.3 One system prompt, one set of tool definitions

The scheduler and every thread start with the same bytes. So there is one system prompt that describes both
identities, and which one applies is said by the end of the context: a thread's ends with a question addressed to
it, the scheduler's with events. There is also one set of tool definitions, and a call that is not allowed is
refused before it runs.

| Tool | Scheduler | Thread | S |
|---|---|---|---|
| Read, write, edit, search, run commands, act on background commands | refused | yes | yes |
| Read files in the directory of the process files | yes | yes | — |
| `mount` | yes | yes | — |
| `plan` | yes | read-only | — |
| `todo`, a thread's own list within one question | refused | yes | yes |
| `send`, `mark` | yes | refused | — |
| `task_program`, only in a process that names such programs (3.6) | yes | refused | — |
| `subagent`, only in S+sub | — | — | yes |

- A thread's call to a scheduler tool is refused before its arguments are checked.
- S does not carry the definitions of the scheduler's tools. Its working tools and the part of the prompt about
  them are the thread's.
- Everything sent to a model is in English. The scheduler's marks are `[judgement]`, `[intent]`, `[to user]`,
  `[answer]`; node statuses are `pending / running / uncommitted / merged / abandoned`; thread statuses are
  `idle / running / closed`.
- **`todo`** is a setting (`--todo on|off`, default off). Off, it is absent from the tools and the prompt. It did
  not raise the number of tasks solved and made the single agent's long sessions use more input.
- **`subagent`** is the tool of the variant S+sub (`--subagent on|off`, default off, S only). It follows pi's
  example extension (`examples/extensions/subagent`): the name, the three modes (single, parallel, chain), the
  wording of the result and the `worker` prompt are taken over. The four differences are listed at the top of
  `tools/subagent-tool.ts`: a subagent is a new context in the process, with S's working tools and no `subagent`
  tool of its own; `worker` is the only agent; up to 32 run at once; and the description adds the paragraph of
  opencode's `task` tool on what a sub-context needs to be told.
- **Interim replies** are a setting (`--intermediate-replies on|off`, default on), the same sentence for S and
  threads: one line before starting, one on an important finding or a change of direction. Without it the
  scheduler sees only tool calls in a busy thread.
- **A thread gives the scheduler its answer and nothing else.** A separate status line before the answer was
  tried and withdrawn: it had no measurable effect on whether the scheduler went on, and a thread that does not
  know it is wrong still reports "done".
- The command tool takes an optional `description`, at most 120 characters, used in level-2 placeholders and in
  the display of nodes in progress.

### 3.4 The runner

The runner is the object around the loop function.

| | Where its context comes from | At the limit |
|---|---|---|
| S | Its own thread file (it is the only thread) | Compaction (3.5) |
| Thread | Its own thread file | Two tiers, then a reminder to write its answer (3.5) |
| Scheduler | Built anew for each wake | No reduction: the wake fails and the process ends with "context window exceeded" |

Shared behaviour:

- **One loop at a time.**
- **The steer queue,** pulled after each batch of tools: steers from the scheduler or the user, reminders of the
  harness, changes of the state table, the end of a background command.
- **Reading the data.** When a question arrives, what entered the log since the thread last read it is written
  into the thread file first. A steer arrives alone: a context should hold one copy of the log, and after a
  summary "what is new" would be a whole second copy.
- **Before ending, look at the scheduler.** If the data holds an uncommitted record addressed to this thread, the
  thread waits for the commit (proposal 3.4).
- **Of the threads opened in one wake, the first goes first.** Requests sent at the same moment cannot read each
  other's cache, so the others wait for its first reply, at most 20 seconds.
- **Changes of the state table are pulled by the runner** when a turn ends and another model call follows, so a
  node that was about to end does not run another turn. Which changes are sent is a setting (`--table-changes
  all|abandoned`, default `all`). A thread is also told its own size each time it passes another quarter of its
  limit.
- **A reply without a tool call.** It ends the loop unless the user of the runner says that it settles nothing,
  in which case the model is called again with the context unchanged. Only the scheduler's wake uses this (3.6).
  A reply without text is asked for again, once per node.
- **The answer** is the last assistant message when the loop ends. The runner writes it to the thread file,
  removes the node's thinking and emits an "answer" event.
- **Retries** use pi's backoff (2, 4, 8, 16, 32 seconds, then 60), each wait drawn at random between half and all
  of it. Ten failures in a row exhaust it. A subscription 429 with a reset time is an exhausted quota and is not
  retried; one without is a burst limit and is.
- **The size of a context** is the count the provider reported for the last call plus an estimate, at 4
  characters per token, of what was added since. After a change that rewrites earlier content, the rendered
  context is estimated by characters and scaled by the ratio between the provider's count and the same estimate.
- **Model settings.** Reasoning effort is passed explicitly, the maximum output is 16,384 tokens, sampling
  parameters are not passed. The scheduler and the threads may use different models.

How a node ends:

| End | When |
|---|---|
| Answer | The loop ends normally |
| Stopped | The limit on calls or time is reached; the process runs out of time; an interruption |
| Failed: provider error | Retries are exhausted, or the error cannot be retried |
| Failed: refusal | The provider marks a refusal or blocks the call. Not retried |
| Failed: context window exceeded | Everything that can be reduced has been, and the context is still larger than the window; the request is not sent |

A thread is a class that holds its file, its runner, its background commands, the node in progress and its
position in the log. It offers the process: start a node, deliver a steer, whether it is working, reduce at the
limit, stop, and a handle for the application layer (3.11).

### 3.5 A thread at its limit

Done before rendering (proposal 3.3.2):

1. Compute the present size.
2. Below the threshold, do nothing. The threshold is the same as for S's compaction: the window minus 16,384.
3. At the threshold, render the context under each tier and estimate it as in 3.4. A tier is enough if it brings
   the context below 80% of the threshold. Sizes of nodes are not subtracted, because a reduction also removes
   thinking and earlier copies of the plan and state table.
4. If neither tier is enough, tier 2 is applied and a reminder is added: the window is nearly full, write the
   current state as the answer.
5. After the reminder the node is not reduced again.
6. The thread is told what happened: after tier 1, that its earlier nodes are shorter and can be mounted; after
   tier 2, that earlier tool outputs are now one line each and which file holds each. A thread cannot mount the
   node it is working on.

**The log passes one third of the window: code wakes the scheduler to summarise it.**

| Step | How |
|---|---|
| Trigger | After each commit the rendered log is measured. Above one third of the window, with at least one node after the latest summary, a "log full" event is queued. F does not do this |
| The event holds | The size of the log, the window, the ids of the nodes replaced, and the user's latest messages verbatim (newest first, up to one fifth of the window; a message that does not fit keeps its beginning) |
| Order | If this event is in the queue it is taken alone |
| The wake | Built as usual. `send`, `mark` and `plan` are refused; `mount` and reading process files work. Its last reply is the summary |
| Commit | As for any wake. The views note that the log starts at this node |
| Existing threads | With their next question an item "the log restarts from the summary node" is written; earlier pieces of the log are no longer rendered, and the thread's own nodes stay |

- The shared system prompt says nothing about summaries: how to write one is in that wake's question.
- **The scheduler's context holds no time.** Elapsed and remaining time exist only in runs with a limit; putting
  them into the scheduler's context would give it a fact that the single agent does not have. Where a task ships
  a program that reports time, S and threads run it on the command line and the scheduler runs it through
  `task_program` (3.6).
- Two safeguards: the scheduler's state table ends with its own size; what `mount` returns is at most 40% of the
  window and at most what the reader has left below its threshold.

**S and F compact at the limit,** as pi does:

| Step | How |
|---|---|
| Trigger | Above the window minus 16,384 |
| Kept verbatim | About 20,000 tokens from the newest message backwards, counted as the provider counts: pi's estimate is scaled by the ratio between the provider's count and pi's estimate of the same context. Unscaled, what is kept can still exceed the threshold, and every call is followed by another compaction |
| Where it cuts | Only before a user or assistant message; a tool call and its output are not separated |
| The rest | Summarised by the same model in pi's fixed format |
| Later compactions | The previous summary and the new messages are given together and the summary is updated |

16,384 and 20,000 are pi's defaults. They set the lower bound of the window: below 60k too little room is left
after a compaction.

**S-mask masks old tool outputs first** (`--context mask`, S only):

| Step | How |
|---|---|
| Trigger | The same threshold |
| Masked | Tool outputs older than the latest 10 model calls, replaced by the placeholder of tier 2 (short outputs stay). User messages, assistant messages and thinking are untouched |
| Told | A harness message worded as the tier-2 notice, with the directory of the files |
| Not enough | If nothing new can be masked or the context is still above the threshold, compaction follows |

### 3.6 One wake of the scheduler

Each wake creates a runner and builds its context.

| Stage | What happens |
|---|---|
| Awake | `send` and `mark` append a record at once and return "accepted"; `send` assigns the node id. The records are uncommitted: they are in nobody's log and are not delivered; the state table shows the question as `pending` |
| A `send` call | Carries a list of items: recipient, content, title, and a workspace where the layout has them. Items are independent: one that cannot be sent says why, and the others go |
| `mark` | Abandoning a node closes its thread from the commit on. It is refused if this wake has already sent that thread a question |
| Marked replies | Each reply starts with a mark. Unmarked text counts as intent in mid-wake and as the answer at the end. `[to user]` is shown at once; an answered thread node it names is appended verbatim for the user |
| A question before any intent | The first `send` of a wake that has written no text is refused, once, so the intent precedes the decision |
| Only a judgement or an intent | A reply holding only `[judgement]` or `[intent]`, in a wake that has sent nothing, settles nothing: the model is called again with the context unchanged, at most twice per wake |
| About to rest with the user unanswered | If the wake sent nothing, wrote no `[to user]`, the process would become idle and user messages are unanswered, one reminder states these facts. It decides nothing for the model |
| Which user messages a reply answers | The `[to user]` mark may name them. If it names none, and the wake sent nothing and ends with `[to user]`: all unanswered messages if no node is running or awaiting judgement, otherwise the messages that woke it |
| End | The wake's node and a commit line are appended; answers not abandoned are recorded as merged. The batch enters the log in a fixed order: the answers judged, then the scheduler's node. The threads addressed are told to read |

Every question is delivered with the part of the log its thread has not seen, the plan and the state table.

**What the system prompt says about judging and dispatching.** It states what the scheduler can see and do and
what follows from each choice. It gives guidance with reasons, never a rule that draws the conclusion, and names
the condition under which a piece of guidance holds. The wording holds for any task and does not assume code,
files or tests. Code checks none of it.

| Subject | The prompt says | Why |
|---|---|---|
| Judging an answer | Judge against what the user asked, in one or two sentences marked as judgement; how the answer was reached can be mounted | Having a thread go over finished work again usually costs about half of the first time; the prompt states this cost and leaves the decision to the scheduler |
| Point, do not restate | A question says where the request is and which part the thread does, and adds nothing the user did not say | Restating distorts and smuggles in requirements |
| Follow-up questions | Name what in the answer or the node raised the doubt | A check without a reason only costs money |
| The plan | For work split into several questions, one item per question | Steps inside a question are the thread's |
| Consequences of dispatching | A thread is not interrupted before it answers; threads opened together do not see each other's findings; a reused thread carries all it has done, a new one starts from the log; when answers bring the request no closer, tell the user | The scheduler cannot see these elsewhere, and they decide the size, recipient and order of questions |
| To a thread | The question comes from the scheduler and not the user; do what a user asking directly would want; the answer is the last plain reply, written from what is already known | There is no answer tool |
| Steers | Send nothing to a working thread unless it changes its progress or direction | Asking how far it is only interrupts it |

**Programs that a task ships.** Some tasks place a program in the environment and name it in the statement, for
example a timer for the task's budget. S and threads run it on the command line; the scheduler runs no commands.
The setting `--task-programs` names such programs, each as a name or as `name:arguments`, the arguments being
those that make it print its usage. With it, P and T have the tool `task_program`:

| | |
|---|---|
| Argument | One command: the program's name and its arguments; in a process with several tasks, also the task |
| Allowed | The first word is a named program, and every argument consists of letters, digits and `_ . , : = @ % + / -`. Quotes, pipes, variables and second commands are refused |
| Where it runs | Where a thread's shell is: the shared directory, or the container of the task. At most 60 seconds; at most 4,000 characters of output are returned |

- It is not a time hint: the harness neither knows nor states the time.
- The description of the tool gives no example command, because the scheduler copied the example.
- **The usage goes into every form's system prompt.** A program given with usage arguments is run once when the
  process is created, and what it printed is stored in `task-programs.txt` and shown in a `task_programs` section
  of the system prompt of S, P and T alike. The system prompt is never reduced or compacted, and every form gets
  what the statement tells every solver to look up.
- Without this setting the prompt and the tools are byte-identical to a process that has none. No evaluation job
  uses it.

When a wake fails:

| Where | What happens |
|---|---|
| Error or abort in mid-wake | The batch has no commit line and counts as never sent; threads waiting on it are released; the events stay in the queue and the scheduler wakes again. Three failures in a row end the process as failed |
| The context exceeds the window | The same, without waking again: the same events build the same context |
| It had already spoken to the user | The next wake's events note that the user was already told |
| Committed, but a thread has not read it | On restart each thread reads on from its own position. Nothing is lost or repeated |

**`send` checks the state first.** The context records each thread's state and node as the wake began. If the
recipient's state differs when `send` is called, the record is not written and the tool reports failure
(proposal 3.4).

**The event queue.** One loop takes from it:

```
wait until the scheduler is idle
queue empty  -> the process is idle if no thread runs; otherwise wait for the next event
"log full"   -> take it alone; this wake only summarises
otherwise    -> take everything, create a scheduler, these events are its question
```

Events are written to disk before they are queued. Their sources: a user message, a thread's answer, a thread
that cannot go on, the end of a background command, the log being full. What a user says to one thread goes to
that thread's steer queue instead.

### 3.7 Execution environments and workspaces

| Interface | Answers | Implementation |
|---|---|---|
| Execution environment | Where files are read and written and where commands run | The local machine; a named container |
| Workspace | Which copy of the files a thread uses | A git worktree, one branch per workspace |

- **Single tasks:** the harness is installed in the task's container and the environment is local. Each command
  first sets its own `oom_score_adj` to the maximum, so that the kernel ends the command and not the harness when
  memory runs out.
- **Sessions of several tasks:** each task has its own container, the harness runs outside, and every file
  access or command is one `docker exec`. The working tools take a required argument naming the task, the same
  for S and threads.
- The directory of the process files has its own path, reachable by the read tool in every environment.
- **Workspaces:** the shared copy is `main`, others are `w1`, `w2`, .... A thread's workspace is fixed when it is
  opened. A thread merges its changes back with git. A merged workspace that nobody uses is removed at the next
  wake.
- A new workspace is a worktree of the shared copy's last commit, plus the files git ignores (installed
  dependencies, build products), so that it builds and tests at once.
- Sessions of several tasks have no workspaces: the tasks are isolated already.
- Outside a git repository there is no isolation, and the state table says so.

### 3.8 Long commands and reserved interfaces

| Moment | What happens |
|---|---|
| The command ends within the foreground wait | The tool returns its output |
| The wait is exceeded | The command moves to the background; the tool returns an id and the output so far |
| A background command ends | Its thread is notified; if the thread has already answered, it is an event for the scheduler |
| The total duration is exceeded | The command is ended and reported as failed |

The tool `background` looks at a command's output, waits for it, or ends it. Running background commands are
listed under the state table, and a process with one running is not idle. The waits are the same for S and
threads.

Three rules keep later additions from needing a redesign: everything that ends has a stable id (nodes, threads,
background commands); every end is an event delivered the same way; "suspended, waiting for what" is a tagged
union on a thread's activity. Timed events, interrupts, `wait` and per-thread windows can be added on them.

### 3.9 Prepared and not built

Keeping caches warm during long waits, and separate tool definitions for the scheduler and the threads.

### 3.10 The command line and the connection to the benchmarks

- **Command line:** one command runs one process. Text for the user goes to standard output and the record of
  the run to standard error. It ends when no thread runs, no background command runs and the queue is empty.
  Exit codes: 0 done, 2 bad arguments, 3 failed, 4 stopped at a limit or interrupted. Running the same process
  directory again continues it.
- **Settings are command-line arguments** written into `process.json`: form, models, reasoning effort, maximum
  output, window, calls per node, time limit, and the switches named above.
- **The form is an argument:** P fixes nothing. In T, code refuses a question for an idle thread, and a new
  thread starts with only the description of its identity and the question. In F the wake calls no model: code
  forwards the events to the only thread and returns its answer as the reply. S has no scheduler and one runner.
  S+sub is S with `--subagent on`.
- **Messages to S** are queued: the next becomes a question when the previous is answered. A message addressed
  to a thread enters the node in progress as a steer.
- **Single tasks:** the bundle and runtime built on the host are copied into the task's container with the
  login, and the command is run; token counts are read from `usage.jsonl`.
- **Sessions:** the evaluation framework starts one container per task and grades each with the benchmark's own
  tests. An outer layer joins a group of tasks into one session: once all containers are up it starts the harness
  once on the host and writes the tasks as one message, or as one message each at a fixed interval. Afterwards
  each task's changes are collected and graded.
- **Process numbers** are all computed from `nodes.jsonl`, `events.jsonl` and `usage.jsonl`; nothing is counted
  at run time.
- **Scripts that read results** are in `harbor/`: a cost table with one line per run, paired differences with
  intervals, process numbers, the timeline of a process, runs to repeat, and what to do with each call the
  provider blocked (experiment_plan 9.1).

### 3.11 The interface for the application layer

| | What | Can do |
|---|---|---|
| Process | One process of any form | Submit a user message; list the threads; run until idle; stop; close |
| Thread handle | One thread of the process | Its name, whether it is working, speak to it as the user |

The two entries differ by design. What is said to the process is an event for whoever decides. What is said to a
thread is a steer into its node in progress and does not wake the scheduler; if the thread is not working the
call returns "not accepted". The application layer cannot open or close a thread or send it a question past the
scheduler. All state is in the process directory.

## 4. Parameters and their values

| Parameter | Value | Reason |
|---|---|---|
| Threshold for reduction and compaction | Window minus 16,384 | pi's default; the same for S and threads |
| Verbatim text kept by compaction | About 20,000 tokens | pi's default |
| A tier is enough | Below 80% of the threshold | Just below the threshold, another reduction follows within a few calls |
| Earlier nodes kept at level 2 in tier 1 | 3 | |
| Log summary | One third of the window | The more the log takes, the less room a thread has to work |
| User messages carried into a summary | One fifth of the window | The largest share at which the log after a summary stays below 80% of the summary threshold |
| Maximum output of one call | 16,384 tokens, thinking included | What the threshold leaves below the window |
| Model calls per node | 50,000, for every form and task | A guard against runaway loops only; the time limit is the limit that acts |
| Returned by one `mount` | At most 40% of the window, and at most what the reader has left | One `mount` must not push a context past the window |
| Retries on provider errors | 10 in a row, each wait between half and all of pi's backoff | Rate limits and overloads passed within about two minutes; the random share keeps threads from retrying together |
| Wait for the first reply of the first new thread | At most 20 seconds | Requests sent together cannot read each other's cache |
| Foreground wait and total duration of a command | 120 seconds, 20 minutes | The same for S and threads |
| Length of a call's description | 120 characters | |
| A task's program run by the scheduler | At most 60 seconds; at most 4,000 characters returned | |
