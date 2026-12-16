"""Stock pi as a Harbor agent: the external control that form S is checked against (experiment_plan.md, section 2).

It is Harbor's built-in pi agent with these changes:
  * install(): the same Node as the PolyAct agent and a CLI bundle built from the pinned, unmodified pi
    (STOCK_PI_DIR, default ~/pi-stock/packages/coding-agent; its dist/bundle), instead of `npm install` from
    the registry, so both agents come from the same pi commit;
  * configure(): uploads the Codex subscription login to pi's default config directory, and pi's own settings
    for the experiment's window: the model's context window `window_tokens` (models.json, modelOverrides) and
    compaction reserving 16,384 tokens, so that pi compacts at the window less 16,384 as form S does;
  * `subagent=on` installs pi's subagent example extension (examples/extensions/subagent, unchanged) with its
    `worker` agent only, the agent's `model:` line left out so that a subagent runs on the job's model and
    thinking level (control "stock pi + subagent"); the other three example agents name models of their own;
  * `constraints_file` names a text file put before the task's instruction (the line that allows subagents);
  * token counts add what the subagents used, which pi records in the `subagent` tool's results and Harbor's
    reading of the session file does not count.
Everything else (the command, reading the session file) is Harbor's.

Run it with:
    PYTHONPATH=harbor harbor run -p <tasks> -a stock_pi_agent:StockPi -m openai-codex/gpt-6-luna \
        --ak reasoning_effort=medium --ak window_tokens=60000 --allow-agent-host chatgpt.com
"""

from __future__ import annotations

import json
import os
import re
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Literal, override

from pydantic import Field

from harbor.agents.installed.pi import Pi, PiOptions
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from polyact_agent import REMOTE_CLI, REMOTE_NODE, capture_patch, install_bundle, upload_login

# What the compaction line leaves free below the window, as for form S (harness_design.md 3.5); pi's default.
COMPACTION_ROOM = 16_384
# How many tokens pi keeps unsummarized when it compacts; pi's default, as for form S.
KEEP_RECENT = 20_000


def stock_pi_dir() -> Path:
    """The pinned, unmodified pi's coding-agent package on this machine."""
    return Path(os.environ.get("STOCK_PI_DIR", Path.home() / "pi-stock/packages/coding-agent"))


def models_json(provider: str, model_id: str, window_tokens: int) -> str:
    """pi's models.json holding the job's model to the experiment's window and output limit."""
    override = {"contextWindow": window_tokens, "maxTokens": COMPACTION_ROOM}
    return json.dumps({"providers": {provider: {"modelOverrides": {model_id: override}}}}, indent=2) + "\n"


def settings_json() -> str:
    """pi's settings.json: compaction on, at the window less COMPACTION_ROOM."""
    compaction = {"enabled": True, "reserveTokens": COMPACTION_ROOM, "keepRecentTokens": KEEP_RECENT}
    return json.dumps({"compaction": compaction}, indent=2) + "\n"


def subagent_files() -> dict[str, str]:
    """pi's subagent example as files of an agent directory: the extension, and its `worker` without a model."""
    example = stock_pi_dir() / "examples" / "extensions" / "subagent"
    worker = (example / "agents" / "worker.md").read_text(encoding="utf8")
    # The example names a model of another provider; without the line a subagent runs on the dispatching
    # agent's model and thinking level (index.ts, runSingleAgent).
    worker, removed = re.subn(r"(?m)^model:.*\n", "", worker, count=1)
    if removed != 1:
        raise ValueError(f"No model line in {example / 'agents' / 'worker.md'}")
    return {
        "extensions/subagent/index.ts": (example / "index.ts").read_text(encoding="utf8"),
        "extensions/subagent/agents.ts": (example / "agents.ts").read_text(encoding="utf8"),
        "agents/worker.md": worker,
    }


def with_constraints(instruction: str, constraints_file: str | None) -> str:
    """The instruction with the text of `constraints_file` before it, as a session puts it before the tasks."""
    if constraints_file is None:
        return instruction
    return f"{Path(constraints_file).read_text(encoding='utf8').strip()}\n\n{instruction}"


def _usage_row(usage: dict[str, Any]) -> dict[str, int]:
    return {key: int(usage.get(key) or 0) for key in ("input", "output", "cacheRead", "cacheWrite")}


def read_session_usage(session_files: list[Path]) -> dict[str, int]:
    """Every model call a pi session file records: the agent's own calls and compaction summaries, and the
    subagents' calls, which the `subagent` tool's results carry (details.results[].usage, with turns)."""
    totals = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "calls": 0, "subagent_calls": 0}
    totals.update({"subagents": 0, "peak_prompt": 0, "compactions": 0})
    for path in session_files:
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            usage: Any = None
            if event.get("type") == "compaction":
                totals["compactions"] += 1
                usage = event.get("usage")
            message = event.get("message") if event.get("type") == "message" else None
            if isinstance(message, dict) and message.get("role") == "assistant":
                usage = message.get("usage")
                if isinstance(usage, dict):
                    totals["calls"] += 1
                    row = _usage_row(usage)
                    totals["peak_prompt"] = max(totals["peak_prompt"], row["input"] + row["cacheRead"] + row["cacheWrite"])
            if isinstance(usage, dict):
                for key, value in _usage_row(usage).items():
                    totals[key] += value
            if isinstance(message, dict) and message.get("role") == "toolResult" and message.get("toolName") == "subagent":
                for result in (message.get("details") or {}).get("results") or []:
                    child = result.get("usage") or {}
                    totals["subagents"] += 1
                    totals["subagent_calls"] += int(child.get("turns") or 0)
                    for key, value in _usage_row(child).items():
                        totals[key] += value
    return totals


class StockPiOptions(PiOptions):
    window_tokens: int = Field(default=60_000, ge=20_000, description="The context window the model is held to.")
    subagent: Literal["off", "on"] = Field(
        default="off", description="Whether pi has its subagent example extension, with the `worker` agent."
    )
    constraints_file: str | None = Field(
        default=None, description="Text file put before the task's instruction (the line that allows subagents)."
    )


class StockPi(Pi):
    options_model = StockPiOptions
    options: StockPiOptions

    @staticmethod
    @override
    def name() -> str:
        return "stock-pi"

    @override
    def get_version_command(self) -> str | None:
        return "pi --version"

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        bundle_dir = Path(os.environ.get("STOCK_PI_BUNDLE_DIR", stock_pi_dir() / "dist/bundle"))
        await install_bundle(self, environment, bundle_dir)
        # Harbor's command line sources nvm and then calls `pi`; give it both.
        await self.exec_as_root(
            environment,
            command=(
                f"printf '#!/bin/sh\\nexec {REMOTE_NODE} {REMOTE_CLI} \"$@\"\\n' > /usr/local/bin/pi && "
                "chmod 755 /usr/local/bin/pi"
            ),
        )
        await self.exec_as_agent(environment, command="mkdir -p ~/.nvm && : > ~/.nvm/nvm.sh && pi --version")
        if self.options.subagent == "on":
            # pi loads an extension with jiti, which the bundle leaves to node_modules: without it the subagent
            # extension fails to load ("Cannot find module 'jiti'"). It goes where the bundle looks for it.
            jiti = Path(os.environ.get("STOCK_PI_JITI_DIR", stock_pi_dir().parent.parent / "node_modules" / "jiti"))
            with tempfile.TemporaryDirectory(prefix="stock-pi-jiti-") as temp_dir:
                tarball = Path(temp_dir) / "jiti.tar.gz"
                with tarfile.open(tarball, "w:gz") as tar:
                    tar.add(jiti, arcname="jiti")
                await environment.upload_file(tarball, "/tmp/stock-pi-jiti.tar.gz")
            modules = REMOTE_CLI.parent.parent / "node_modules"
            await self.exec_as_root(
                environment,
                command=f"mkdir -p {modules} && tar xzf /tmp/stock-pi-jiti.tar.gz -C {modules} && rm /tmp/stock-pi-jiti.tar.gz",
            )

    @override
    async def configure(self, environment: BaseEnvironment) -> None:
        if not self.model_name or "/" not in self.model_name:
            raise ValueError("Model name must be in the format provider/model_name")
        provider, model_id = self.model_name.split("/", 1)
        home = await self.exec_as_agent(environment, command='printf %s "$HOME"')
        agent_dir = PurePosixPath((home.stdout or "/root").strip()) / ".pi" / "agent"
        await upload_login(self, environment, agent_dir)
        files = {"models.json": models_json(provider, model_id, self.options.window_tokens), "settings.json": settings_json()}
        if self.options.subagent == "on":
            files.update(subagent_files())
        for relative, content in files.items():
            remote = agent_dir / relative
            await self.exec_as_agent(environment, command=f"mkdir -p '{remote.parent.as_posix()}'")
            await self._upload_config_text(environment, content=content, remote_path=remote.as_posix(), filename=remote.name)

    @override
    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        try:
            await super().run(with_constraints(instruction, self.options.constraints_file), environment, context)
        finally:
            await capture_patch(environment, (self.environment_logs_dir / "model.patch").as_posix(), self.logger)

    @override
    def populate_context_post_run(self, context: AgentContext) -> None:
        super().populate_context_post_run(context)
        totals = read_session_usage(sorted((self.logs_dir / self._SESSIONS_DIRECTORY).glob("*.jsonl")))
        context.metadata = {
            **(context.metadata or {}),
            "stock_pi": {
                "model_calls": totals["calls"],
                "compactions": totals["compactions"],
                "peak_prompt_tokens": totals["peak_prompt"],
                "subagents": totals["subagents"],
                "subagent_model_calls": totals["subagent_calls"],
            },
        }
        if totals["subagents"] == 0:
            return
        # Harbor counted the agent's own calls; the subagents' are added from the same file.
        context.n_input_tokens = totals["input"] + totals["cacheRead"] + totals["cacheWrite"]
        context.n_cache_tokens = totals["cacheRead"]
        context.n_output_tokens = totals["output"]
