"""List the trials of Harbor jobs that failed for a reason of the infrastructure, as task names ready for a
task list file. These are the trials to run again (experiment_plan.md, 8.3): a container that did not start,
a harness that ended with an error (model calls that kept failing, a scheduler that failed three wakes in a
row), a trial without a result. A task the model got wrong, a time limit and a refusal are results and stay.

With --blocked, the requests the provider's filter blocked instead, and what 9.1 does with each: a single task's
trial is run once more in its form, unless every form's job given holds a block on that task, which then leaves
every form (the tier's skip list); a task a block hit in a session leaves every form; a session whose block ended
the only context it had for all its tasks (a single agent given them at once) is run once more in its form. Give
all the jobs of a part together, so that "every form" is every form.

Usage: python3 harbor/infra_failures.py <Harbor job dir> [...] [--why]
       python3 harbor/infra_failures.py --blocked <Harbor job dir> [...]
  --why       one line per trial with the reason, instead of the bare task names
  --blocked   one line per block: job, task, what to do
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from provider_block import blocked_nodes, only_blocks, trial_blocked

# What `blocked` returns for a single task's trial: run once more, or left out when every form was blocked.
SINGLE = "single"

# Exceptions that are the outcome of the trial itself: the agent or the tests ran out of time, or the provider
# blocked a request. What 9.1 does with a block, `--blocked` lists; it is not run again as a failure.
NOT_INFRASTRUCTURE = {"AgentTimeoutError", "VerifierTimeoutError", "AgentSafetyRefusalError"}


def task_name(trial: Path) -> str:
    """The trial's task as the task lists name it. Not the folder's name: Harbor cuts the task to 32 characters there."""
    return Path(json.loads((trial / "config.json").read_text(encoding="utf8"))["task"]["path"]).name


def read_result(trial: Path) -> dict | None:
    """The trial's result.json, or None when there is none that can be read."""
    try:
        return json.loads((trial / "result.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        # A file that ends in the middle: the machine's disk was full when Harbor wrote it.
        return None


def failure(trial: Path) -> str | None:
    """Why the trial has to be run again, or None when it has a result that counts."""
    result = read_result(trial)
    if result is None:
        return "no result that can be read (the job was killed, is still running, or the disk was full)"
    exception = result.get("exception_info") or {}
    kind = exception.get("exception_type")
    output = trial.parent / "session" / "polyact.txt"
    # A session that went on past its blocks carried a RuntimeError before polyact_session.py told the two apart
    # (the development set's pass 3); its output decides, as it does there now.
    if kind == "RuntimeError" and output.is_file() and only_blocks(output.read_text(encoding="utf8", errors="replace")):
        return None
    if kind and kind not in NOT_INFRASTRUCTURE:
        message = (exception.get("exception_message") or "").strip().splitlines()
        return f"{kind}: {message[-1][-160:] if message else ''}"
    if kind is None and ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward") is None:
        return "no reward and no exception"
    return None


def session_key(job: Path) -> str | None:
    """The name a skip list gives the job's session: the job's without the form and what follows the delivery. None
    for stock pi, whose settings name no form."""
    kwargs = json.loads((job / "config.json").read_text(encoding="utf8"))["agents"][0]["kwargs"]
    if "form" not in kwargs:
        return None
    delivery = {"together": "tog", "separate": "sep"}.get(kwargs.get("delivery", "together"), kwargs.get("delivery"))
    return re.sub(rf"-{kwargs['form'].lower()}-{delivery}.*$", f"-{delivery}", job.name)


def read_skip(path: Path | None) -> tuple[set[str], set[str]]:
    """The tasks and the sessions a skip list leaves out."""
    tasks: set[str] = set()
    sessions: set[str] = set()
    if path is None:
        return tasks, sessions
    for line in path.read_text(encoding="utf8").splitlines():
        fields = line.split("#")[0].split()
        if len(fields) >= 2 and fields[0] == "task":
            tasks.add(fields[1])
        elif len(fields) >= 2 and fields[0] == "session":
            sessions.add(fields[1])
    return tasks, sessions


def blocked(job: Path) -> list[tuple[str, str]]:
    """The job's blocks: the task and what 9.1 does with it; SINGLE for a single task's trial (main decides)."""
    trials = sorted(path for path in job.iterdir() if path.is_dir() and (path / "config.json").is_file())
    session = job / "session"
    if not session.is_dir():
        return [(task_name(t), SINGLE) for t in trials if trial_blocked(t)]
    if not (session / "process").is_dir():
        if only_blocks((session / "polyact.txt").read_text(encoding="utf8", errors="replace")):
            return [("-", "blocked (stock pi): find the task in session/pi-events.jsonl")]
        return []
    # A task's id in the session (t1, t2, ...) names its container, which is named after the trial's folder.
    containers = {entry["id"]: entry["container"] for entry in json.loads((session / "tasks.json").read_text(encoding="utf8"))}
    by_id = {
        task_id: next((task_name(t) for t in trials if container.startswith(t.name.lower() + "__")), task_id)
        for task_id, container in containers.items()
    }
    delivery = json.loads((job / "config.json").read_text(encoding="utf8"))["agents"][0]["kwargs"].get("delivery", "together")
    lines = []
    for thread, node, task_ids in blocked_nodes(session / "process"):
        if task_ids:
            lines.append((by_id.get(task_ids[0], task_ids[0]), f"blocked in {thread} {node}: leave out of every form (skip list)"))
        else:
            lines.append(("-", f"blocked in {thread} {node} before a tool call: read its question for the task"))
        # A single agent given every task at once has one context for all of them: its block ended them all.
        if thread == "main" and delivery == "together":
            lines.append(("-", "the block ended the only context: run this form's session once more"))
    return lines


def print_blocked(jobs: list[Path]) -> None:
    """Every block of the jobs. A single task blocked in every single-task job given that holds it (every form) is
    left out of every form; blocked in some, it runs once more in those forms."""
    found = [(job, task, what) for job in jobs for task, what in blocked(job)]
    holding = Counter(
        task_name(trial)
        for job in jobs
        if not (job / "session").is_dir()
        for trial in job.iterdir()
        if trial.is_dir() and (trial / "config.json").is_file()
    )
    single_blocks = Counter(task for _, task, what in found if what == SINGLE)
    for job, task, what in found:
        if what == SINGLE:
            every = single_blocks[task] == holding[task]
            what = "blocked in every form given: leave out of every form (skip list)" if every else "blocked: run once more in this form"
        print(f"{job.name}  {task}  {what}")


def main() -> None:
    jobs = [Path(arg) for arg in sys.argv[1:] if not arg.startswith("--")]
    if not jobs:
        raise SystemExit(__doc__)
    if "--blocked" in sys.argv:
        print_blocked(jobs)
        return
    for job in jobs:
        for trial in sorted(path for path in job.iterdir() if path.is_dir() and "__" in path.name):
            why = failure(trial)
            if why is None:
                continue
            # A job that Harbor refused before a task started leaves trial folders without a config.json.
            task = task_name(trial) if (trial / "config.json").is_file() else f"(no config.json: {trial.name})"
            print(f"{job.name}  {task}  {why}" if "--why" in sys.argv else task)


if __name__ == "__main__":
    main()
