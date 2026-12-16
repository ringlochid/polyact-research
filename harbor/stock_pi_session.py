"""Stock pi on a stitched session: the external control "stock pi" (and "stock pi + subagent") on sessions,
experiment_plan.md section 2. Development tasks only.

The trials of a job become one session as polyact_session.py makes them: the same tasks.json, trials.json and
messages.json, the same message texts (PolyActSession._prepare). In place of the PolyAct harness, the pinned and
unmodified pi (STOCK_PI_DIR, as in stock_pi_agent.py) runs on the host in RPC mode, in an empty folder, with an
agent directory of its own:

  * auth.json, a copy of the subscription login, removed when the run ends;
  * models.json and settings.json holding the model to `window_tokens` and compaction to the window less
    16,384, as stock_pi_agent.py does on a single task;
  * extensions/stock_pi_tools.ts: read, bash, edit and write with a `task` parameter, acting in the tasks'
    containers through `docker exec` as form S's tools do. pi's code, prompt, loop and compaction are its own;
  * with `subagent=on`, pi's subagent example extension and its `worker` agent without a model line.

The messages go at their times as RPC prompts: the first starts pi; a later one is queued until pi is done
(followUp, as the single agent queues a message), or joins the turn in progress when it is said to a thread
(steer, as the single agent takes a steer). The run ends when every message has been sent and pi will not
continue by itself.

    PYTHONPATH=harbor harbor run -p <tasks> -i <task 1> ... -i <task N> -e docker -n <N> \
        -a stock_pi_session:StockPiSession -m openai-codex/gpt-6-luna \
        --ak session_size=<N> --ak window_tokens=60000 --agent-timeout-multiplier <N + 1>

The session's files are under <job dir>/session: pi's events (pi-events.jsonl, without the streaming deltas), its
session file (pi-sessions/), its error output (polyact.txt) and exit code (exit.txt). Token counts of a trial are
the session's divided by the number of tasks, the subagents' included.

Host-side inputs: POLYACT_AUTH_FILE as in polyact_agent.py; STOCK_PI_DIR; `node` and `docker` on PATH.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any, Literal, override

from pydantic import Field

from harbor.agents.options import AgentOptions
from harbor.models.agent.context import AgentContext

from polyact_session import PolyActSession, _Session
from provider_block import PROVIDER_BLOCK
from stock_pi_agent import models_json, read_session_usage, settings_json, stock_pi_dir, subagent_files

# How long pi may take to answer a request for its state, and to exit once its input is closed.
_STATE_SECONDS = 60
_EXIT_SECONDS = 60


class StockPiSessionOptions(AgentOptions):
    reasoning_effort: Literal["minimal", "low", "medium", "high", "xhigh"] | None = Field(
        default="medium", description="Reasoning effort, the same for every model call."
    )
    session_size: int = Field(ge=1, description="Number of tasks in the session: the number of trials of the job.")
    delivery: Literal["together", "separate"] = Field(
        default="together",
        description="All tasks in one message, or one message per task sent `gap_seconds` apart and queued until the "
        "earlier ones are answered.",
    )
    gap_seconds: int = Field(default=20, ge=0, description="With one message per task: seconds between two messages.")
    minutes_per_task: int = Field(default=47, ge=1, description="The session may take this many minutes times the number of tasks.")
    window_tokens: int = Field(default=60_000, ge=20_000, description="The context window the model is held to.")
    subagent: Literal["off", "on"] = Field(
        default="off", description="Whether pi has its subagent example extension, with the `worker` agent."
    )
    constraints_file: str | None = Field(
        default=None, description="Text file put at the start of the session's first message, before the tasks."
    )
    follow_ups_file: str | None = Field(
        default=None,
        description="JSON file of user messages sent after the tasks: afterSeconds, text and optionally thread (a steer).",
    )
    messages_file: str | None = Field(
        default=None, description="JSON file of user messages used instead of the tasks' instructions."
    )
    join_minutes: int = Field(default=30, ge=1, description="How long a trial waits for the others to start.")
    graders_at_once: int = Field(
        default=4, ge=1, description="How many of the session's trials are graded at a time once it has ended."
    )


class StockPiSession(PolyActSession):
    options_model = StockPiSessionOptions
    options: StockPiSessionOptions

    @staticmethod
    @override
    def name() -> str:
        return "stock-pi-session"

    @override
    def version(self) -> str | None:
        return f"stock pi at {stock_pi_dir()}"

    @override
    async def _run_harness(self, session: _Session) -> int:
        if not self.model_name or "/" not in self.model_name:
            raise ValueError("Model name must be in the format provider/model_name")
        provider, model_id = self.model_name.split("/", 1)
        options = self.options
        directory = self._prepare(session)
        messages = json.loads((directory / "messages.json").read_text())

        config = directory / "config"
        config.mkdir(mode=0o700, exist_ok=True)
        auth_file = Path(os.environ.get("POLYACT_AUTH_FILE", Path.home() / ".polyact" / "auth.json"))
        shutil.copyfile(auth_file, config / "auth.json")
        (config / "auth.json").chmod(0o600)
        files = {
            "models.json": models_json(provider, model_id, options.window_tokens),
            "settings.json": settings_json(),
            "extensions/stock_pi_tools.ts": (Path(__file__).resolve().parent / "stock_pi_tools.ts").read_text(encoding="utf8"),
        }
        if options.subagent == "on":
            files.update(subagent_files())
        for relative, content in files.items():
            (config / relative).parent.mkdir(parents=True, exist_ok=True)
            (config / relative).write_text(content, encoding="utf8")
        work = directory / "work"
        work.mkdir(exist_ok=True)

        minutes = options.minutes_per_task * session.size
        command = [
            "timeout", "-k", "30", str(minutes * 60),
            "node", str(stock_pi_dir() / "dist" / "bundle" / "cli.js"), "--mode", "rpc",
            "--session-dir", str(directory / "pi-sessions"),
            "--provider", provider, "--model", model_id, "--thinking", str(options.reasoning_effort),
        ]  # fmt: skip
        environment = {
            **os.environ,
            "PI_CODING_AGENT_DIR": str(config),
            "POLYACT_STOCK_TASKS": str(directory / "tasks.json"),
        }
        try:
            with (directory / "polyact.txt").open("ab") as errors:
                pi = await asyncio.create_subprocess_exec(
                    *command,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=errors,
                    cwd=work,
                    env=environment,
                    # One event is one line, and a tool's full output can be in it.
                    limit=1 << 26,
                )
                exit_code = await self._drive(pi, messages, directory / "pi-events.jsonl")
        finally:
            shutil.rmtree(config, ignore_errors=True)
        (directory / "exit.txt").write_text(f"{exit_code}\n")
        said = (directory / "pi-events.jsonl").read_text(encoding="utf8", errors="replace")
        if PROVIDER_BLOCK in said:
            # pi reports a refused request as an error of the call and stops; PolyActSession.run reads this file.
            with (directory / "polyact.txt").open("a", encoding="utf8") as errors:
                errors.write(f"\nA request was refused: {PROVIDER_BLOCK}\n")
            return 3
        return exit_code

    async def _drive(self, pi: asyncio.subprocess.Process, messages: list[dict[str, Any]], events_path: Path) -> int:
        """Sends the messages at their times and returns pi's exit code once it is done with all of them."""
        assert pi.stdin is not None and pi.stdout is not None
        stdin, stdout = pi.stdin, pi.stdout
        settled = asyncio.Event()
        answers: dict[str, asyncio.Future[dict[str, Any]]] = {}

        async def read() -> None:
            with events_path.open("ab") as events:
                async for line in stdout:
                    if b'"type":"message_update"' not in line:
                        events.write(line)
                        events.flush()
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    kind = event.get("type")
                    if kind == "agent_settled":
                        settled.set()
                    elif kind == "response" and event.get("id") in answers:
                        answers.pop(event["id"]).set_result(event)

        async def send(request: dict[str, Any]) -> None:
            stdin.write((json.dumps(request) + "\n").encode("utf8"))
            await stdin.drain()

        reader = asyncio.create_task(read())
        exited = asyncio.create_task(pi.wait())
        try:
            start = asyncio.get_running_loop().time()
            for message in sorted(messages, key=lambda m: m.get("afterSeconds", 0)):
                delay = start + float(message.get("afterSeconds", 0)) - asyncio.get_running_loop().time()
                if delay > 0:
                    await asyncio.wait([exited], timeout=delay)
                if exited.done():
                    break
                settled.clear()
                behaviour = "steer" if message.get("thread") else "followUp"
                await send({"type": "prompt", "message": message["text"], "streamingBehavior": behaviour})
            # Done when pi will not continue by itself and nothing waits in its queue.
            asked = 0
            while not exited.done():
                waiting = asyncio.create_task(settled.wait())
                await asyncio.wait([waiting, exited], return_when=asyncio.FIRST_COMPLETED)
                waiting.cancel()
                if exited.done():
                    break
                asked += 1
                request = f"state-{asked}"
                answers[request] = asyncio.get_running_loop().create_future()
                await send({"id": request, "type": "get_state"})
                state = (await asyncio.wait_for(answers[request], timeout=_STATE_SECONDS)).get("data") or {}
                if not state.get("isStreaming") and not state.get("pendingMessageCount"):
                    break
                settled.clear()
            if not exited.done():
                stdin.close()
                await asyncio.wait([exited], timeout=_EXIT_SECONDS)
            if not exited.done():
                pi.kill()
            return await exited
        finally:
            if not exited.done():
                pi.kill()
            await reader

    @override
    def populate_context_post_run(self, context: AgentContext) -> None:
        totals = read_session_usage(sorted((self._session_dir / "pi-sessions").glob("*.jsonl")))
        if not totals["calls"]:
            return
        size = self.options.session_size
        context.n_input_tokens = (totals["input"] + totals["cacheRead"] + totals["cacheWrite"]) // size
        context.n_cache_tokens = totals["cacheRead"] // size
        context.n_output_tokens = totals["output"] // size
        context.metadata = {
            **(context.metadata or {}),
            "stock_pi": {
                "session_size": size,
                "delivery": self.options.delivery,
                "subagent": self.options.subagent,
                "session_model_calls": totals["calls"],
                "compactions": totals["compactions"],
                "peak_prompt_tokens": totals["peak_prompt"],
                "subagents": totals["subagents"],
                "subagent_model_calls": totals["subagent_calls"],
                "uncached_input_tokens": totals["input"] // size,
                "cache_write_tokens": totals["cacheWrite"] // size,
            },
        }
