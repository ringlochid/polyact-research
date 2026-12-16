# Running the PolyAct research harness

[Research overview](../README.md) · [Experiment guide](../analysis/README.md)

## Installation

Use Bash, Git, npm and **Node.js 22.19+** with native TypeScript support. The build was tested on
Linux x64 using Node 22.19.0. If `node -p 'process.features.typescript'` prints `false` or
`undefined`, use an official Node distribution with type stripping enabled.

```bash
git clone https://github.com/ringlochid/polyact-research.git
cd polyact-research
npm ci --ignore-scripts
npm run build:offline
POLYACT_ROOT="$PWD"
POLYACT_CLI="$POLYACT_ROOT/packages/coding-agent/dist/bundle/cli.js"
polyact() { node "$POLYACT_CLI" polyact "$@"; }
polyact --help
```

The install fetches dependencies. The build uses committed model data. The shell function lasts for
this terminal session and takes precedence over the Rust CLI command of the same name.

## Running a process

### 1. Credentials

For OpenAI API access, configure `OPENAI_API_KEY` in your local environment and pass
`--provider openai` as shown below.

For ChatGPT access, start pi with `bash pi-test.sh`, run `/login openai-codex` inside pi,
complete sign-in and exit. Use `--provider openai-codex` in place of `--provider openai`.

The login is saved in pi's agent directory (`~/.pi/agent`, or the folder named by `PI_CODING_AGENT_DIR`).
`openai-codex` is the default provider, so with it the commands below need no `--provider`.

For Harbor benchmarks, read the [dedicated login instructions](../analysis/README.md#running-new-experiments) first.

### 2. One message

**The research harness executes commands and edits files without asking for approval.** Run it in
an isolated environment with a disposable checkout and no unrelated credentials. Model calls may
incur charges. Substitute a model available to your account and a fresh process path for each run.

```bash
cd /path/to/disposable-checkout
polyact --process-dir ~/polyact-runs/first --provider openai --model gpt-6-luna --window 60000 \
  "Find out why the login test is flaky, fix it, and run the test suite."
```

The reply is printed on standard output. Standard error shows the work as it happens, one line per step:

```text
[scheduler call] send {...}          the scheduler sends a question to a thread
[A call] bash {...}                  thread A runs a command
[A done] bash
[A says] ...                         thread A writes a line or its answer
[scheduler says] ...                 the scheduler judges the answer
[usage] calls ..., input ..., cache read ..., cache write ..., output ..., largest request ...
```

The command returns when nothing is left to do. Exit code 0 means done, 2 bad arguments, 3 a node failed, 4
stopped at a limit.

### 3. Further messages

A process lives in its `--process-dir`. Run the command again with the same directory, the same settings and a new
message to continue it; the scheduler wakes with the log of everything so far.

```bash
polyact --process-dir ~/polyact-runs/first --provider openai --model gpt-6-luna --window 60000 \
  "The fix is fine. Now add a regression test for it."
```

To send several messages at set times while the process works, without waiting for answers, pass a file:

```bash
polyact --process-dir ~/polyact-runs/batch --provider openai --model gpt-6-luna --window 60000 --messages-file messages.json
```

```json
[
  {
    "afterSeconds": 0,
    "text": "Port the three parsers in src/legacy/ to the new tokenizer. They are independent."
  },
  {
    "afterSeconds": 200,
    "text": "For the CSV parser, keep the old error messages word for word."
  }
]
```

A message that arrives while threads are busy wakes the scheduler, which can steer the thread concerned.

To run the same task with the single agent the experiments compare against, add `--form S` and use another process
directory. `--form S --subagent on` gives that agent a subagent tool.

### 4. The record of a process

Everything a process did is in its directory, as plain files:

| File                     | What it holds                                                                                              |
| ------------------------ | ---------------------------------------------------------------------------------------------------------- |
| `nodes.jsonl`            | Every node: its question, its answer, whether it was merged or abandoned and why, and the thread it ran in |
| `threads/<name>.jsonl`   | One file per thread: every message, tool call and tool output, in order                                    |
| `scheduler/<node>.jsonl` | One file per wake of the scheduler                                                                         |
| `outputs/`               | Every tool output in full; the one-line placeholders that stand for long outputs name these files          |
| `plan.json`              | The scheduler's plan                                                                                       |
| `usage.jsonl`            | One row per model call: tokens, start time, duration                                                       |

```bash
python3 "$POLYACT_ROOT/harbor/process_numbers.py" ~/polyact-runs/first
```

counts what happened: model calls and tokens of the scheduler and of the threads, and the calls of each tool.

## How it works

<p align="center">
  <img src="../assets/overview.png" width="82%"
       alt="A user message wakes the scheduler, which sends a question to a thread; the thread's answer wakes the scheduler, which merges it into the log or abandons it">
</p>

1. **Wake.** A user message, a thread's answer or failure, or the end of a background command wakes the
   scheduler. Each wake builds a new context from the log, the plan and a state table, and discards it at the end,
   so what the scheduler reads never accumulates.
2. **Dispatch.** The scheduler sends a question to an idle thread or a new one, or steers a busy thread. It cannot
   write files, run commands or read the workspace. A whole task or a part, in parallel or in sequence, and when to
   stop are left to the model; the system prompt states what each choice costs and prescribes none.
3. **Work.** A thread is an isolated context running the usual loop with the usual tools. Its context is the system
   prompt, the log, the plan and state table, its question and its own work in full. Its answer is the final reply of its loop, so the model
   needs no new action to make a checkpoint.
4. **Judge.** An answer enters the log only after the scheduler has judged it. An answer it marks as abandoned
   stays in the log with the mark and the reason, so later threads see what was tried and why it was dropped.
5. **Start from the log.** The log is the append-only sequence of judged nodes (question, intermediate replies,
   answer) with the user's messages verbatim. A context that needs more than an answer can `mount` another
   context's node to read how it was done.
6. **Reduce by code.** When a thread nears the window, code lowers the level of its older nodes, then of the node
   in progress, and only then asks the thread to write its state as an answer. A model writes a summary in one
   place only: when the log itself passes one third of the window.

A node, one question with the work on it and its answer, is stored unchanged and rendered at one of four levels:

| Level | What a context sees of the node                                                                         |
| ----- | ------------------------------------------------------------------------------------------------------- |
| 1     | Everything                                                                                              |
| 2     | Messages and tool calls, with each long tool output replaced by one line that names the file holding it |
| 3     | The question, the intermediate replies and the answer                                                   |
| 4     | One line in the state table                                                                             |

In this implementation the scheduler's wake, its marks and the tiered reduction are in
[scheduler/](../packages/coding-agent/src/core/polyact/scheduler/), the rendering of contexts, the log and the state
table in [render/](../packages/coding-agent/src/core/polyact/render/), the node store in
[store/](../packages/coding-agent/src/core/polyact/store/), the runner that calls the loop in
[runtime/](../packages/coding-agent/src/core/polyact/runtime/), and the tools in
[tools/](../packages/coding-agent/src/core/polyact/tools/). The system prompt as the model receives it is
[docs/system_prompt.txt](../docs/system_prompt.txt).

### Built on pi

PolyAct is implemented on [pi](https://github.com/earendil-works/pi), an open coding-agent harness, at the commit
named in [PI_PIN](../PI_PIN). All three structures run on this base, so the differences reported here are not
differences between harnesses.

| Part                                                                                                           | Source                                                                         |
| -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| The loop, model settings, login, truncation of tool output                                                     | pi, unchanged                                                                  |
| Model interface                                                                                                | pi, with three small changes for one provider's endpoint                       |
| File tools                                                                                                     | pi; they act in a task's container through pi's replaceable execution back end |
| Command tool                                                                                                   | pi, changed: a command that runs long is moved to the background               |
| System prompt                                                                                                  | pi's, extended with what the scheduler and the threads are                     |
| Compaction                                                                                                     | pi's, used by the single agent only                                            |
| Runner, nodes and log, rendering, state table, scheduler and its tools, tiered reduction, container workspaces | New                                                                            |
| Session files and session tree, extensions, skills, the terminal interface                                     | pi's, not used                                                                 |

PolyAct's own code is 44 source files with 28 test files; outside its directory, six of pi's source files differ.

## Experiment files

`harbor/experiment.sh` runs the experiment by parts; the comment at its top lists them. `POLYACT_SET=dev` runs a
part on the development tasks instead of the evaluation tasks.

| What                                                                       | Where                                                                                                |
| -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| Which model runs which benchmark, and the benchmarks' versions             | `harbor/benchmarks.sh`, `harbor/setup_machine.sh`                                                    |
| Development and evaluation task lists, drawn from fixed seeds              | `harbor/splits/`, `harbor/make_splits.py`, `harbor/make_bench_splits.py`, `harbor/make_tb_splits.py` |
| The agents that connect the harness to Harbor                              | `harbor/polyact_agent.py`, `harbor/polyact_session.py`                                               |
| The unmodified base harness, a control on the development tasks            | `harbor/stock_pi_agent.py`, `harbor/stock_pi_session.py`                                             |
| The sessions with dependencies: tasks, rubrics, reference answers          | `harbor/scenarios/dependent_sessions/`                                                               |
| The question-answering judge                                               | `harbor/judge_forward.sh`, `harbor/judge_dependent_session.sh`                                       |
| Solved counts, paired differences and intervals, cost and time             | `harbor/v1_report.py`, `harbor/paired.py`, `harbor/job_table.py`                                     |
| The call for every reported comparison, and its output on our runs         | `analysis/evaluation/run_eval.sh`, [analysis/](../analysis/README.md)                                   |
| The figures                                                                | `figures/`                                                                                           |
| What is compared and how a difference is read, fixed before the evaluation | [docs/experiment_plan.md](../docs/experiment_plan.md), sections 3 and 9                                 |

The reported runs called the models through pi's `openai-codex` provider, which uses the Codex login of a ChatGPT
subscription; costs are computed at API list prices.

## Directory structure

```text
.
├── packages/
│   ├── coding-agent/
│   │   ├── src/core/polyact/    # PolyAct
│   │   │   ├── command.ts       # The `polyact` command
│   │   │   ├── scheduler/       # A wake, marks, the log summary, the tiered reduction
│   │   │   ├── render/          # Contexts of threads and scheduler, the log, the state table
│   │   │   ├── store/           # Nodes, events, usage and thread files of a process
│   │   │   ├── runtime/         # The runner around pi's loop, the single agent, model setup
│   │   │   ├── tools/           # send, mark, plan, mount, the working tools, the subagent tool
│   │   │   └── workspace/       # Workspaces and execution in containers
│   │   └── test/polyact/        # PolyAct's tests
│   └── ai/, agent/, tui/, ...   # pi's packages
├── harbor/                      # The experiment
│   ├── experiment.sh            # The runs, by parts
│   ├── benchmarks.sh            # Which model runs which benchmark
│   ├── polyact_agent.py         # Single tasks on Harbor
│   ├── polyact_session.py       # Sessions on Harbor
│   ├── splits/                  # Development and evaluation task lists
│   ├── scenarios/               # The sessions with dependencies
│   └── v1_report.py, paired.py  # Differences, intervals, cost and time
├── analysis/                    # Outputs of the analysis on our runs
├── figures/                     # Scripts and data behind the figures
├── docs/                        # Design, harness design, experiment plan, system prompt, two recorded sessions
├── assets/                      # Wordmark and the images of this page
├── PI_PIN                       # The commit of pi this is built on
└── LICENSE                      # Apache-2.0 for PolyAct contributions. See THIRD_PARTY.md.
```

Run output and credentials are ignored by Git.

---

## CLI reference

```bash
polyact --help
```

| Option                           | Meaning                                                                                                                       |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `<message>`                      | The user's message, as the last argument                                                                                      |
| `--process-dir DIR`              | Required. Where the process's files live; an existing process is continued                                                    |
| `--form P\|S`                    | `P` scheduler and threads, the default; `S` the single agent                                                                  |
| `--provider ID`                  | The model's provider, by pi's name; default `openai-codex`                                                                    |
| `--model ID`                     | Default `gpt-6-luna`                                                                                                          |
| `--scheduler-model ID`           | Another model of the same provider for the scheduler; default the same model                                                  |
| `--thinking LEVEL`               | Reasoning effort; default `medium`                                                                                            |
| `--window TOKENS`                | The context window every context is held to; default `250000`, the experiments use `60000`                                    |
| `--max-output TOKENS`            | Upper bound of one reply; default `16384`                                                                                     |
| `--max-minutes N`                | Minutes allowed for the messages together; default `120`                                                                      |
| `--max-turns N`                  | Model calls allowed for one node; default `50000`                                                                             |
| `--cwd DIR`                      | Where the tools work; default the current directory                                                                           |
| `--workspace-root DIR`           | Where workspaces beside the shared copy are checked out; default `<process-dir>/workspaces`                                   |
| `--tasks-file PATH`              | Several tasks, each in a container of its own, instead of `--cwd`: a JSON list of `{"id", "container", "cwd", "user"?}`       |
| `--question-file PATH`           | Read the message from a file                                                                                                  |
| `--messages-file PATH`           | Several messages: a JSON list of `{"afterSeconds", "text", "thread"?}`; with `thread` a message goes straight to that thread  |
| `--subagent on\|off`             | Form `S` only: whether the single agent has a subagent tool; default `off`                                                    |
| `--context compact\|mask`        | Form `S` only: compact at the threshold, or first mask the tool outputs older than the last 10 model calls; default `compact` |
| `--todo on\|off`                 | Whether the single agent and the threads have a checklist tool of their own; default `off`                                    |
| `--intermediate-replies on\|off` | Whether they are asked to write a short line now and then while they work; default `on`                                       |
| `--table-changes all\|abandoned` | Which changes of the state table a thread is shown while it works; default `all`                                              |
| `--ended-thinking remove\|keep`  | What happens to a node's thinking once the node has ended; default `remove`                                                   |
| `--task-programs LIST`           | Programs the task provides for whoever works on it; the scheduler, which runs no command, can run these                       |

A later message to a process must use the same form, provider, model and reasoning effort as the first; the
command refuses a process whose settings differ. Two further forms, `F` and `T`, fix the scheduler to one
behaviour and are controls that the reported experiments do not use.

The experiments ran two OpenAI models. pi's other providers go through the same interface but were not tested with
PolyAct.

---

## Development

Run from the repository root.

```bash
npm run check   # lint, format and type check
bash test.sh       # the tests that need no API keys
(cd packages/coding-agent && node ../../node_modules/vitest/dist/cli.js --run test/polyact)   # PolyAct's tests
```
