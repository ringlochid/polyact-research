# SPDX-License-Identifier: Apache-2.0
# Modified by PolyAct contributors from Harbor 0.26.0. See the changes listed below.
"""PolyAct as a Harbor agent, adapted from Harbor's built-in pi agent (harbor/agents/installed/pi.py).

What differs from the built-in agent:
  * install(): uploads Node and our bundled CLI from the host instead of `npm install` from the registry,
    so the sandbox runs exactly the code of this repository.
  * configure(): uploads the Codex subscription login (auth.json) into the sandbox.
  * run(): runs `pi polyact` with the process directory under the agent log directory, inside an in-sandbox
    `timeout`; on a SWE-bench Pro task it then writes the repository's diff to model.patch (as SWE-bench
    Pro's locked agents do) and leaves the agent's changes uncommitted, which is what that benchmark grades.
  * populate_context_post_run(): token counts come from the process's usage.jsonl, one row per model call,
    instead of pi's session file.

Run it with:
    PYTHONPATH=harbor harbor run -p <tasks> -a polyact_agent:PolyAct -m openai-codex/gpt-6-luna \
        --ak reasoning_effort=medium --allow-agent-host chatgpt.com

Host-side inputs (environment variables, with defaults):
    POLYACT_BUNDLE_DIR   built CLI bundle       default: <repo>/packages/coding-agent/dist/bundle
    POLYACT_AUTH_FILE    Codex login            default: ~/.polyact/auth.json
    POLYACT_NODE_DIR     Node tarballs          default: ~/polyact-node (node-linux-x64.tar.gz, node-linux-x64-musl.tar.gz)
"""

from __future__ import annotations

import json
import logging
import os
import shlex
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Literal, override

from pydantic import Field, model_validator

from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.installed.base import BaseInstalledAgent, with_prompt_template
from harbor.agents.options import InstalledAgentOptions
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

_REPO_ROOT = Path(__file__).resolve().parent.parent
_REMOTE_HOME = PurePosixPath("/opt/polyact")
REMOTE_NODE = _REMOTE_HOME / "bin" / "node"
REMOTE_CLI = _REMOTE_HOME / "bundle" / "cli.js"
_REMOTE_CONFIG_DIR = PurePosixPath("/tmp/polyact-agent")
_PROCESS_DIRNAME = "process"
_OUTPUT_FILENAME = "polyact.txt"

# The task's repository: /app, or /testbed in a few SWE-bench Pro tasks; elsewhere the current directory.
_FIND_REPO = (
    "repo=$(git -C /app rev-parse --show-toplevel 2>/dev/null"
    " || git -C /testbed rev-parse --show-toplevel 2>/dev/null || pwd)"
)

# The commit the repository was at before the agent ran, recorded when the agent is installed.
_BASE_COMMIT_FILE = "/tmp/polyact-base-commit"
RECORD_BASE_COMMIT = f'{_FIND_REPO}; git -C "$repo" rev-parse HEAD > {_BASE_COMMIT_FILE} 2>/dev/null; true'

# The capture of SWE-bench Pro's locked agents, so a run can be re-graded on a pristine image; taken against
# the recorded commit, because an agent that commits its work would otherwise leave an empty diff.
#
# Then HEAD goes back to the recorded commit, with the working tree as the agent left it. SWE-bench Pro's test
# script puts the test files back with `git checkout HEAD` and applies the tests' patch on top, so it grades
# changes that are not committed. A process whose thread worked in a workspace of its own and merged it has
# moved HEAD: its own version of a test file then stays, and the tests' patch does not apply.
_CAPTURE_PATCH = (
    f"{_FIND_REPO}; "
    f"base=$(cat {_BASE_COMMIT_FILE} 2>/dev/null); "
    'cd "$repo" && git add -A 2>/dev/null; git diff --cached ${{base:-HEAD}} > {patch} 2>/dev/null; '
    '[ -n "$base" ] && git reset -q --soft "$base" 2>/dev/null; '
    "git reset -q 2>/dev/null; wc -c < {patch}; true"
)


def default_bundle_dir() -> Path:
    """Where this checkout's built CLI is, unless POLYACT_BUNDLE_DIR says otherwise."""
    return Path(os.environ.get("POLYACT_BUNDLE_DIR", _REPO_ROOT / "packages/coding-agent/dist/bundle"))


async def install_bundle(agent: BaseInstalledAgent, environment: BaseEnvironment, bundle_dir: Path) -> None:
    """Put Node and the built CLI of `bundle_dir` under /opt/polyact in the sandbox."""
    await agent.ensure_system_dependencies(environment, ("bash", "git"))
    node_dir = Path(os.environ.get("POLYACT_NODE_DIR", Path.home() / "polyact-node"))
    if not (bundle_dir / "cli.js").is_file():
        raise FileNotFoundError(f"No built CLI in {bundle_dir}; run `npm run build:offline` first")

    libc = await environment.exec(command="ls /lib/ld-musl-* >/dev/null 2>&1 && echo musl || echo glibc", user="root")
    node_tarball = node_dir / ("node-linux-x64-musl.tar.gz" if "musl" in (libc.stdout or "") else "node-linux-x64.tar.gz")
    if not node_tarball.is_file():
        raise FileNotFoundError(f"Missing Node tarball {node_tarball}")

    with tempfile.TemporaryDirectory(prefix="polyact-bundle-") as temp_dir:
        bundle_tarball = Path(temp_dir) / "bundle.tar.gz"
        with tarfile.open(bundle_tarball, "w:gz") as tar:
            tar.add(bundle_dir, arcname="bundle")
        await environment.upload_file(bundle_tarball, "/tmp/polyact-bundle.tar.gz")
    await environment.upload_file(node_tarball, "/tmp/polyact-node.tar.gz")

    home = shlex.quote(_REMOTE_HOME.as_posix())
    await agent.exec_as_root(
        environment,
        command=(
            f"set -e; rm -rf {home} && mkdir -p {home} && "
            f"tar xzf /tmp/polyact-node.tar.gz -C {home} --strip-components=1 && "
            f"tar xzf /tmp/polyact-bundle.tar.gz -C {home} && "
            "rm -f /tmp/polyact-node.tar.gz /tmp/polyact-bundle.tar.gz && "
            f"echo {shlex.quote(repo_version())} > {home}/VERSION && "
            f"{REMOTE_NODE} {REMOTE_CLI} --version"
        ),
    )
    await environment.exec(command=RECORD_BASE_COMMIT, user="root")


async def capture_patch(environment: BaseEnvironment, patch: str, logger: logging.Logger) -> None:
    """After the agent, on a SWE-bench Pro task: write the repository's diff to `patch` and leave it uncommitted."""
    # Only SWE-bench Pro's tasks are named instance_<repository>-<commit>. Another benchmark's task may be
    # about the repository's commits or its index, so its repository is not touched.
    if not environment.environment_name.startswith("instance_"):
        return
    try:
        result = await environment.exec(command=_CAPTURE_PATCH.format(patch=patch), user="root", timeout_sec=300)
        logger.info(f"model.patch bytes: {(result.stdout or '').strip()}")
    except Exception as exc:
        logger.warning(f"patch capture failed: {exc}")


async def upload_login(agent: BaseInstalledAgent, environment: BaseEnvironment, config_dir: PurePosixPath) -> None:
    """Copy the Codex subscription login into `config_dir` in the sandbox, readable by the agent user only."""
    auth_file = Path(os.environ.get("POLYACT_AUTH_FILE", Path.home() / ".polyact" / "auth.json"))
    quoted = shlex.quote(config_dir.as_posix())
    await agent.exec_as_agent(environment, command=f"mkdir -p {quoted} && chmod 700 {quoted}")
    await agent._upload_config_text(
        environment,
        content=auth_file.read_text(),
        remote_path=(config_dir / "auth.json").as_posix(),
        filename="auth.json",
    )


def read_usage_totals(usage_path: Path, logger: logging.Logger) -> dict[str, int] | None:
    """Sums over a process's usage.jsonl, one row per model call; None when the process left no such file."""
    try:
        lines = usage_path.read_text().splitlines()
    except OSError as exc:
        logger.debug(f"No usage log at {usage_path}: {exc}")
        return None
    totals = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "reasoning": 0}
    counts = {"calls": 0, "failed_calls": 0, "peak_prompt": 0}
    for line in lines:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            break
        counts["calls"] += 1
        if row.get("stopReason") in ("error", "aborted"):
            counts["failed_calls"] += 1
        for key in totals:
            totals[key] += int(row.get(key) or 0)
        counts["peak_prompt"] = max(counts["peak_prompt"], int(row.get("prompt") or 0))
    return {**totals, **counts}


def repo_version() -> str:
    """The commit this checkout is at, as the agent's version."""
    head = _REPO_ROOT / ".git" / "HEAD"
    try:
        ref = head.read_text().strip()
        if ref.startswith("ref: "):
            return (_REPO_ROOT / ".git" / ref[5:]).read_text().strip()[:12]
        return ref[:12]
    except OSError:
        return "unknown"


def program_arguments(task_programs: str) -> list[str]:
    """The task's own programs as command-line arguments. Every form takes them: what a program prints about
    itself is told to every form alike, and the forms with a scheduler that judges also get the tool to run it."""
    return ["--task-programs", task_programs.strip()] if task_programs.strip() else []


class PolyActOptions(InstalledAgentOptions):
    reasoning_effort: Literal["minimal", "low", "medium", "high", "xhigh", "max"] | None = Field(
        default="medium", description="Reasoning effort, the same for every model call."
    )
    form: Literal["S", "P", "T", "F"] = Field(default="S", description="Form to run (experiment_plan.md).")
    max_minutes: int = Field(
        default=47, ge=1, description="Minutes the question may take; keep it below the task's agent timeout."
    )
    max_turns: int = Field(
        default=50_000, ge=1, description="Model calls one node may take; only stops a runaway: the time limit counts."
    )
    window_tokens: int = Field(default=250_000, ge=1000, description="The context window every context is held to.")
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
        "delegates is done in a context of its own with the same work tools (the variant S+sub).",
    )
    constraints_file: str | None = Field(
        default=None,
        description="Text file put before the task's instruction, where a session puts it before the tasks (the line "
        "that allows subagents, for S+sub).",
    )
    task_programs: str = Field(
        default="",
        description="The programs the task provides for whoever works on it, separated by commas: each a name "
        "(task-timer) or name:arguments (task-timer:--help), where the arguments make it print its usage. "
        "In forms P and T the scheduler can run these programs and nothing else. A program given with usage "
        "arguments is run with them once at the start, and what it prints is in every form's system prompt.",
    )

    @model_validator(mode="after")
    def _subagent_is_for_the_single_agent(self) -> PolyActOptions:
        if self.subagent == "on" and self.form != "S":
            raise ValueError("subagent=on gives the single agent a subagent tool: it needs form=S")
        return self


class PolyAct(BaseInstalledAgent):
    capabilities = AgentCapabilities(reasoning_effort=True)

    options_model = PolyActOptions
    options: PolyActOptions

    @staticmethod
    @override
    def name() -> str:
        return "polyact"

    @override
    def get_version_command(self) -> str | None:
        return f"cd {_REMOTE_HOME} && cat VERSION"

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        await install_bundle(self, environment, default_bundle_dir())

    @override
    async def configure(self, environment: BaseEnvironment) -> None:
        await upload_login(self, environment, _REMOTE_CONFIG_DIR)

    @override
    @with_prompt_template
    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        if not self.model_name or "/" not in self.model_name:
            raise ValueError("Model name must be in the format provider/model_name")
        provider, model_id = self.model_name.split("/", 1)

        question_path = (_REMOTE_CONFIG_DIR / "question.md").as_posix()
        if self.options.constraints_file is not None:
            rules = Path(self.options.constraints_file).read_text(encoding="utf8").strip()
            instruction = f"{rules}\n\n{instruction}"
        await self._upload_config_text(
            environment, content=instruction, remote_path=question_path, filename="question.md"
        )
        process_dir = self.environment_logs_dir / _PROCESS_DIRNAME
        output_path = self.environment_logs_dir / _OUTPUT_FILENAME
        patch_path = shlex.quote((self.environment_logs_dir / "model.patch").as_posix())
        # The runner stops by itself at max_minutes; `timeout` is the backstop for a call that never returns.
        budget_sec = self.options.max_minutes * 60 + 120
        command = (
            f"{_FIND_REPO}; cd \"$repo\"; began=$(date +%s); "
            f"PI_CODING_AGENT_DIR={shlex.quote(_REMOTE_CONFIG_DIR.as_posix())} "
            f"timeout -k 30 {budget_sec} {REMOTE_NODE} {REMOTE_CLI} polyact "
            f"--process-dir {shlex.quote(process_dir.as_posix())} "
            f"--form {self.options.form} "
            f"--provider {shlex.quote(provider)} --model {shlex.quote(model_id)} "
            f"--thinking {self.options.reasoning_effort} "
            f"--max-minutes {self.options.max_minutes} --max-turns {self.options.max_turns} "
            f"--window {self.options.window_tokens} --ended-thinking {self.options.ended_thinking} "
            f"--todo {self.options.todo} --intermediate-replies {self.options.intermediate_replies} "
            f"--table-changes {self.options.table_changes} --context {self.options.context} "
            f"--subagent {self.options.subagent} "
            f"{shlex.join(program_arguments(self.options.task_programs))} "
            # Worktrees are whole checkouts: they stay out of the logs directory, which is copied to the host.
            f"--workspace-root {shlex.quote((_REMOTE_CONFIG_DIR / 'workspaces').as_posix())} "
            f'--cwd "$repo" --question-file {shlex.quote(question_path)} '
            f"> {shlex.quote(output_path.as_posix())} 2>&1 </dev/null; rc=$?; "
            f"tail -c 2000 {shlex.quote(output_path.as_posix())}; "
            # A harness killed before its time was up did not end at a limit: the kernel ended it when the
            # container ran out of memory. That is a failed trial to run again, not a result.
            f'[ "$rc" = 137 ] && [ $(($(date +%s) - began)) -lt {budget_sec} ] && exit 137; '
            # 4 = stopped at a limit, 124/137 = killed by `timeout`: the work so far is still graded.
            'case "$rc" in 0|4|124|137) exit 0;; *) exit "$rc";; esac'
        )
        try:
            await self.exec_as_agent(environment, command=command)
        finally:
            await capture_patch(environment, patch_path, self.logger)

    @override
    def populate_context_post_run(self, context: AgentContext) -> None:
        totals = read_usage_totals(self.logs_dir / _PROCESS_DIRNAME / "usage.jsonl", self.logger)
        if totals is None:
            return
        context.n_input_tokens = totals["input"] + totals["cacheRead"] + totals["cacheWrite"]
        context.n_cache_tokens = totals["cacheRead"]
        context.n_output_tokens = totals["output"]
        context.metadata = {
            **(context.metadata or {}),
            "polyact": {
                "form": self.options.form,
                "model_calls": totals["calls"],
                "failed_model_calls": totals["failed_calls"],
                "uncached_input_tokens": totals["input"],
                "cache_write_tokens": totals["cacheWrite"],
                "reasoning_tokens": totals["reasoning"],
                "peak_prompt_tokens": totals["peak_prompt"],
            },
        }
