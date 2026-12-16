"""Several tasks in one PolyAct process: the outer layer of a stitched session (experiment_plan.md, section 4).

Harbor starts one trial per task, each with its own container, and grades each trial with the task's own
tests. This agent turns the trials of one job into one session:

  * every trial's run() joins the session of its job and waits;
  * when all `session_size` trials have joined, the harness is started once, on the host, outside the
    containers. Its work tools take a `task` parameter and act in that task's container through `docker exec`;
  * the tasks are given in one message (delivery=together) or in one message per task, sent `gap_seconds`
    apart without waiting for answers (delivery=separate). With form S, delivery=steer sends the same messages
    to the single agent's thread: one that arrives while it works joins the node in progress;
  * `follow_ups_file` names a JSON file of further user messages, [{"afterSeconds": 90, "text": "..."}, ...],
    sent at their times after the tasks: a user who changes their mind while the work is going on. An entry
    with "thread" is said to that thread directly, as a steer into the node it is working on;
  * `constraints_file` names a text file of rules that hold for every answer of the session: it opens the
    session's first message, before the tasks, where a user states the rules of the whole session
    (experiment_plan.md 7; check_constraints.py checks the answers);
  * `messages_file` names a JSON file of user messages that takes the place of the tasks' own instructions:
    scenarios written by hand on the tasks' containers (tasks that depend on each other, which no benchmark
    task does). Such a session is for debugging only: the tasks' tests grade something else;
  * when the harness ends, every run() writes its container's diff to model.patch and returns; Harbor then
    grades each container. Only `graders_at_once` trials return at a time: twenty test suites started at the
    same moment overload an eight-core machine, and tests with time limits fail for it.

One job is one session, so `-n` must equal `session_size`, and the agent timeout is multiplied by the number
of tasks (plus one for the time the containers take to start):

    PYTHONPATH=harbor harbor run -p <tasks> -i <task 1> ... -i <task N> -e docker -n <N> \
        -a polyact_session:PolyActSession -m openai-codex/gpt-6-luna \
        --ak session_size=<N> --ak form=P --agent-timeout-multiplier <N + 1>

The session's files (process directory, output, the tasks and the messages as given) are under
<job dir>/session. Token counts of a trial are the session's divided by the number of tasks.

Host-side inputs: POLYACT_BUNDLE_DIR and POLYACT_AUTH_FILE as in polyact_agent.py; `node` and `docker` on PATH.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, override

from pydantic import Field, model_validator

from harbor.agents.base import BaseAgent
from harbor.agents.installed.base import AgentSafetyRefusalError
from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.options import AgentOptions
from harbor.environments.base import BaseEnvironment
from harbor.environments.docker.docker import _sanitize_docker_compose_project_name
from harbor.models.agent.context import AgentContext

from polyact_agent import (
    RECORD_BASE_COMMIT,
    _FIND_REPO,
    capture_patch,
    default_bundle_dir,
    program_arguments,
    read_usage_totals,
    repo_version,
)
from provider_block import only_blocks

_SESSION_DIRNAME = "session"

# A trial whose tests hang gives its place among the trials being graded up after this long.
GRADING_SLOT_MINUTES = 15

TOGETHER_HEADER = """Here are {count} tasks. They are independent of each other: do all of them.

Each task has a container of its own with its own checkout of the code repository, at a commit of its own. \
The tools read, bash, edit and write take the id of a task as `task` and act inside that task's container; a \
change made for one task does not exist in the others. Each task is checked separately, against the files in \
its own container."""

TASK_HEADER = "# Task {id}\n\nThe repository of task {id} is at `{cwd}` in the container of task {id}.\n\n{instruction}"

SEPARATE_HEADER = """This is task {id}. It has a container of its own with its own checkout of the code \
repository at `{cwd}`: the tools read, bash, edit and write act there when called with `task` set to "{id}". \
It is checked against the files in that container.

{instruction}"""


class SessionOptions(AgentOptions):
    reasoning_effort: Literal["minimal", "low", "medium", "high", "xhigh", "max"] | None = Field(
        default="medium", description="Reasoning effort, the same for every model call."
    )
    form: Literal["S", "P", "T", "F"] = Field(default="P", description="Form to run (experiment_plan.md).")
    session_size: int = Field(ge=1, description="Number of tasks in the session: the number of trials of the job.")
    delivery: Literal["together", "separate", "steer"] = Field(
        default="together",
        description="All tasks in one message; one message per task, each queued until the earlier ones are answered "
        "(separate); or one message per task said to the single agent's thread, so that it joins the node in progress "
        "(steer, form S only).",
    )
    gap_seconds: int = Field(
        default=20, ge=0, description="With one message per task: seconds between two messages."
    )
    minutes_per_task: int = Field(
        default=47, ge=1, description="The session may take this many minutes times the number of tasks."
    )
    turns_per_task: int = Field(
        default=50_000,
        ge=1,
        description="A node may take this many model calls times the number of tasks; only stops a runaway.",
    )
    window_tokens: int = Field(default=250_000, ge=1000, description="The context window every context is held to.")
    scheduler_model: str | None = Field(
        default=None, description="Another model of the same provider for the scheduler; the threads keep -m."
    )
    ended_thinking: Literal["remove", "keep"] = Field(
        default="remove", description="What happens to a node's thinking once the node has ended."
    )
    todo: Literal["off", "on"] = Field(default="off", description="Whether the agent and the threads have a checklist tool.")
    intermediate_replies: Literal["off", "on"] = Field(
        default="on", description="Whether the agent and the threads are asked for a short line now and then while they work."
    )
    table_changes: Literal["abandoned", "all"] = Field(
        default="all", description="Which changes of the state table a thread is shown while it works."
    )
    context: Literal["compact", "mask"] = Field(
        default="compact",
        description="Form S only: at the line, compact the conventional way, or first show the tool outputs older than "
        "the last 10 model calls as one-line placeholders (observation masking, form S-mask).",
    )
    subagent: Literal["off", "on"] = Field(
        default="off",
        description="Form S only: whether the single agent has the subagent tool of pi's example extension. A task it "
        "delegates is done in a context of its own with the same work tools (a control).",
    )
    task_programs: str = Field(
        default="",
        description="The programs the tasks provide for whoever works on them, by name and separated by commas. In "
        "forms P and T the scheduler can run these and nothing else. A session takes names only: a program's usage "
        "arguments (polyact_agent.py) are for a process with one task.",
    )
    constraints_file: str | None = Field(
        default=None,
        description="Text file of rules for every answer of the session, put at the start of its first message, before "
        "the tasks (side constraints, experiment_plan.md 7).",
    )
    follow_ups_file: str | None = Field(
        default=None,
        description="JSON file of user messages sent after the tasks: afterSeconds, text and optionally thread.",
    )
    messages_file: str | None = Field(
        default=None,
        description="JSON file of user messages used instead of the tasks' instructions; for debugging scenarios.",
    )
    join_minutes: int = Field(default=30, ge=1, description="How long a trial waits for the others to start.")
    graders_at_once: int = Field(
        default=4, ge=1, description="How many of the session's trials are graded at a time once it has ended."
    )

    @model_validator(mode="after")
    def _steer_is_for_the_single_agent(self) -> SessionOptions:
        # With a scheduler every message of the user is an event for it; only the single agent has a thread the
        # session can say its messages to.
        if self.delivery == "steer" and self.form != "S":
            raise ValueError("delivery=steer gives the single agent its messages: it needs form=S")
        if self.subagent == "on" and self.form != "S":
            raise ValueError("subagent=on gives the single agent a subagent tool: it needs form=S")
        return self


@dataclass
class _Member:
    trial: str
    instruction: str
    container: str
    cwd: str
    user: str | None
    id: str = ""


@dataclass
class _Session:
    """The trials of one job, and the one harness run they share."""

    size: int
    graders: int
    members: list[_Member] = field(default_factory=list)
    full: asyncio.Event = field(default_factory=asyncio.Event)
    run: asyncio.Task[int] | None = None
    grading: asyncio.Semaphore = field(init=False)
    # Kept so that the tasks giving the places back are not collected while they wait.
    graded: list[asyncio.Task[None]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.grading = asyncio.Semaphore(self.graders)


_SESSIONS: dict[Path, _Session] = {}


class PolyActSession(BaseAgent):
    capabilities = AgentCapabilities(reasoning_effort=True)

    options_model = SessionOptions
    options: SessionOptions

    @staticmethod
    @override
    def name() -> str:
        return "polyact-session"

    @override
    def version(self) -> str | None:
        return repo_version()

    @property
    def _session_dir(self) -> Path:
        # <job dir>/<trial>/agent is this trial's log directory.
        return self.logs_dir.parent.parent / _SESSION_DIRNAME

    @override
    async def setup(self, environment: BaseEnvironment) -> None:
        await environment.exec(command=RECORD_BASE_COMMIT, user="root")

    @override
    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        session = _SESSIONS.setdefault(
            self._session_dir, _Session(size=self.options.session_size, graders=self.options.graders_at_once)
        )
        member = await self._member(instruction, environment)
        session.members.append(member)
        if len(session.members) == session.size:
            session.full.set()
        try:
            try:
                await asyncio.wait_for(session.full.wait(), timeout=self.options.join_minutes * 60)
            except TimeoutError:
                raise RuntimeError(
                    f"Only {len(session.members)} of {session.size} trials joined the session"
                ) from None
            if session.run is None:
                session.run = asyncio.create_task(self._run_harness(session))
            # Shielded: one trial being cancelled must not end the run the others share.
            exit_code = await asyncio.shield(session.run)
            # 4 = stopped at a limit, 124/137 = killed by `timeout`: the work so far is still graded.
            if exit_code not in (0, 4, 124, 137):
                output = self._session_dir / "polyact.txt"
                # A blocked request is no failure of the infrastructure (9.1): when every failure the harness printed
                # is one, the session went on past them and is graded as it stands; `infra_failures.py --blocked`
                # names the tasks the blocks hit, which leave every form.
                if only_blocks(output.read_text(encoding="utf8", errors="replace")):
                    raise AgentSafetyRefusalError(f"The provider blocked requests, and nothing else failed; see {output}")
                raise RuntimeError(f"The harness exited with code {exit_code}; see {output}")
        finally:
            await capture_patch(environment, (self.environment_logs_dir / "model.patch").as_posix(), self.logger)
            (self.logs_dir / "session.json").write_text(
                json.dumps({"session": str(self._session_dir), "task": member.id, "size": session.size}) + "\n"
            )
            await self._wait_for_a_grader(session)

    async def _wait_for_a_grader(self, session: _Session) -> None:
        """Returns when this trial may be graded: Harbor grades a trial as soon as its run() has returned."""
        asked = time.monotonic()
        await session.grading.acquire()
        self.logger.info(f"waited {time.monotonic() - asked:.0f} s to be graded")
        session.graded.append(asyncio.create_task(self._release_when_graded(session)))

    async def _release_when_graded(self, session: _Session) -> None:
        # Harbor writes a trial's result when its tests have ended and its container is gone.
        result = self.logs_dir.parent / "result.json"
        deadline = time.monotonic() + GRADING_SLOT_MINUTES * 60
        while not result.exists() and time.monotonic() < deadline:
            await asyncio.sleep(2)
        session.grading.release()

    async def _member(self, instruction: str, environment: BaseEnvironment) -> _Member:
        container = f"{_sanitize_docker_compose_project_name(environment.session_id)}-main-1"
        found = await asyncio.create_subprocess_exec(
            "docker", "inspect", container, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        if await found.wait() != 0:
            raise RuntimeError(f"No container {container} for this trial")
        repo = await environment.exec(command=f'{_FIND_REPO}; echo "$repo"')
        user = environment.default_user
        return _Member(
            trial=self.logs_dir.parent.name,
            instruction=instruction,
            container=container,
            cwd=(repo.stdout or "").strip().splitlines()[-1],
            user=None if user is None else str(user),
        )

    async def _run_harness(self, session: _Session) -> int:
        if not self.model_name or "/" not in self.model_name:
            raise ValueError("Model name must be in the format provider/model_name")
        provider, model_id = self.model_name.split("/", 1)
        options = self.options
        directory = self._prepare(session)

        # The harness refreshes the login in place: it works on a copy, removed when the run ends.
        config = directory / "config"
        config.mkdir(mode=0o700, exist_ok=True)
        auth_file = Path(os.environ.get("POLYACT_AUTH_FILE", Path.home() / ".polyact" / "auth.json"))
        shutil.copyfile(auth_file, config / "auth.json")
        (config / "auth.json").chmod(0o600)

        minutes = options.minutes_per_task * session.size
        command = [
            # The harness stops by itself at --max-minutes; `timeout` is the backstop for a call that never returns.
            "timeout", "-k", "30", str(minutes * 60 + 120),
            "node", str(default_bundle_dir() / "cli.js"), "polyact",
            "--process-dir", str(directory / "process"),
            "--form", options.form,
            "--provider", provider, "--model", model_id,
            "--thinking", str(options.reasoning_effort),
            "--max-minutes", str(minutes),
            "--max-turns", str(options.turns_per_task * session.size),
            "--window", str(options.window_tokens),
            "--ended-thinking", options.ended_thinking,
            "--todo", options.todo,
            "--intermediate-replies", options.intermediate_replies,
            "--table-changes", options.table_changes,
            "--context", options.context,
            "--subagent", options.subagent,
            *program_arguments(options.task_programs),
            *(() if options.scheduler_model is None else ("--scheduler-model", options.scheduler_model)),
            "--tasks-file", str(directory / "tasks.json"),
            "--messages-file", str(directory / "messages.json"),
        ]  # fmt: skip
        try:
            with (directory / "polyact.txt").open("ab") as output:
                harness = await asyncio.create_subprocess_exec(
                    *command,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=output,
                    stderr=output,
                    cwd=directory,
                    env={**os.environ, "PI_CODING_AGENT_DIR": str(config)},
                )
                return await harness.wait()
        finally:
            shutil.rmtree(config, ignore_errors=True)

    def _prepare(self, session: _Session) -> Path:
        """Numbers the tasks and writes the session's tasks.json, trials.json and messages.json; returns the
        session's directory, absolute: the harness runs with it as its own."""
        options = self.options
        directory = self._session_dir.resolve()
        directory.mkdir(parents=True, exist_ok=True)

        # The order the trials happened to start in must not decide which task is t1.
        session.members.sort(key=lambda member: member.trial)
        for index, member in enumerate(session.members):
            member.id = f"t{index + 1}"
        tasks = [
            {"id": m.id, "container": m.container, "cwd": m.cwd, **({} if m.user is None else {"user": m.user})}
            for m in session.members
        ]
        (directory / "tasks.json").write_text(json.dumps(tasks, indent=2) + "\n")
        (directory / "trials.json").write_text(
            json.dumps({member.id: member.trial for member in session.members}, indent=2) + "\n"
        )
        if options.messages_file is not None:
            messages = json.loads(Path(options.messages_file).read_text())
        else:
            messages = self._messages(session.members)
        if options.constraints_file is not None:
            rules = Path(options.constraints_file).read_text().strip()
            messages[0]["text"] = f"{rules}\n\n{messages[0]['text']}"
        if options.follow_ups_file is not None:
            messages += json.loads(Path(options.follow_ups_file).read_text())
        (directory / "messages.json").write_text(json.dumps(messages, indent=2) + "\n")
        return directory

    def _messages(self, members: list[_Member]) -> list[dict[str, object]]:
        if self.options.delivery in ("separate", "steer"):
            # Said to the single agent's only thread, a message joins the node it is working on; when the thread
            # is idle it is simply the next message (harness_design.md 3.10).
            to_thread = {"thread": "main"} if self.options.delivery == "steer" else {}
            return [
                {
                    "afterSeconds": index * self.options.gap_seconds,
                    "text": SEPARATE_HEADER.format(id=m.id, cwd=m.cwd, instruction=m.instruction.strip()),
                    **to_thread,
                }
                for index, m in enumerate(members)
            ]
        parts = [TOGETHER_HEADER.format(count=len(members))]
        parts += [TASK_HEADER.format(id=m.id, cwd=m.cwd, instruction=m.instruction.strip()) for m in members]
        return [{"afterSeconds": 0, "text": "\n\n".join(parts) + "\n"}]

    @override
    def populate_context_post_run(self, context: AgentContext) -> None:
        totals = read_usage_totals(self._session_dir / "process" / "usage.jsonl", self.logger)
        if totals is None:
            return
        # A trial's share of the session; the session's own numbers are in the metadata.
        size = self.options.session_size
        context.n_input_tokens = (totals["input"] + totals["cacheRead"] + totals["cacheWrite"]) // size
        context.n_cache_tokens = totals["cacheRead"] // size
        context.n_output_tokens = totals["output"] // size
        context.metadata = {
            **(context.metadata or {}),
            "polyact": {
                "form": self.options.form,
                "session_size": size,
                "delivery": self.options.delivery,
                "session_model_calls": totals["calls"],
                "model_calls": totals["calls"] / size,
                "failed_model_calls": totals["failed_calls"],
                "uncached_input_tokens": totals["input"] // size,
                "cache_write_tokens": totals["cacheWrite"] // size,
                "reasoning_tokens": totals["reasoning"] // size,
                "peak_prompt_tokens": totals["peak_prompt"],
            },
        }
