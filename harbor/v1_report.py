"""The comparisons of the first version (experiment_plan.md, sections 3 and 9), from Harbor jobs.

    python3 harbor/v1_report.py a --p <job>... --s <job>... [--skip <skip list>] [--measure solved|score|fine] [--save <file>]
        Standard A on single tasks: P minus S per task, 95% interval, the verdict, and how many tasks each form
        solved alone. --save writes each task's P minus S to a file, for `pooled`. Then the
        strata of 3.2: tasks where the window line was crossed (a thread of P lowered, or S compacted, in any of
        the runs) and tasks where it was not (the zero-point test: the interval holds 0), with the tasks the
        scheduler intervened on (more than one question, a steer or an abandon) counted per stratum, and each
        stratum again without them (sensitivity). Last, the nodes and wakes that ended at their call cap.
    python3 harbor/v1_report.py pooled <file>...
        The single-task parts read as one: the files `a --save` wrote, one a part, put together, P minus S with
        its 95% interval and verdict. A task that two tiers ran counts once for each.
    python3 harbor/v1_report.py b --p-single <job>... --s-single <job>... --p-session <job>... --s-session <job>...
        Standard B: per task, the result in the session minus the result as a single task, for P and for S; then
        P's difference minus S's, paired by task, the tasks of a session drawn together. One delivery per call.
    python3 harbor/v1_report.py width --p <job>... --s <job>... --tasks <n> [--sessions <m>]
        How wide a 95% interval of P minus S is with one pass over n tasks (or m sessions holding n tasks), drawn
        from the development tasks' differences: the ruler for reading a result, not a reason to run more. Give one
        pass on each side: a task's mean over several passes varies less than one pass does.
    python3 harbor/v1_report.py sessions <job>...
        Per session: the questions P (or T) gave to a thread that already existed, which in a session of
        independent tasks are the hand-overs to an idle old thread (2); sessions with any are listed apart.
    python3 harbor/v1_report.py voids [--set-aside <folder of jobs>...] [--check <job>...]
        Results that did not count (9.1), by form. --set-aside counts the processes moved away and run again, and per
        task how many times; --check finds them in jobs still in place: a trial with a failure of the infrastructure
        (infra_failures.py); a process where a node or a scheduler wake failed because a model call kept failing
        for an external reason (rate limit, overload, connection) until the retries were used up, whether or not the
        work went on; or a process that lost more than a tenth of its time limit to failed calls (from a failed call
        to the next that worked, threads waiting at the same time counted once). A call that failed and worked again
        on a retry is normal operation and counts.

Verdicts (9): better, the interval's lower end above 0; not worse, it holds 0 and its lower end is not below -0.10;
cannot tell, it holds 0 but its lower end is below -0.10; worse, its upper end below 0.

The skip list (harbor/splits/skip_<tier>.txt) leaves out its tasks and sessions on every side: a task the provider's
filter left out (9.1, `infra_failures.py --blocked`) is dropped from all forms, in single tasks and in sessions.
Intervals: 10,000 draws with a fixed seed (paired.py).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter
from pathlib import Path

from infra_failures import failure, read_result, read_skip, session_key, task_name
from paired import BOOTSTRAP_DRAWS, BOOTSTRAP_SEED, FINE_MEASURES, interval
from process_numbers import process_numbers, read_jsonl, seconds_lost_to_failed_calls

NOT_WORSE_MARGIN = 0.10
# A process that lost more than this share of its time limit to failed calls does not count (9.1): the waiting is
# time the task did not get. The development runs lost at most 7% (one single task), almost all far less.
LOST_SHARE = 0.10
# A model call that failed for a reason outside the model (9.1). The provider does not retry by itself; the harness
# does (command.ts), and only a node or wake that ended on such a failure has used its retries up.
EXTERNAL = re.compile(r"Rate limit|overloaded|WebSocket|upstream connect|ECONNRESET|socket hang up|timed? ?out", re.I)


def time_limit_minutes(job: Path) -> float:
    """The time limit of the job's process: a single task's, or a session's for all its tasks."""
    kwargs = json.loads((job / "config.json").read_text(encoding="utf8"))["agents"][0]["kwargs"]
    if "session_size" in kwargs:
        return kwargs.get("minutes_per_task", 0) * kwargs["session_size"]
    return kwargs.get("max_minutes", 0)


def lost_too_long(process: Path, limit_minutes: float) -> str | None:
    """Why the process does not count for the time it lost to failed calls, if it lost too much (9.1)."""
    lost = seconds_lost_to_failed_calls(read_jsonl(process / "usage.jsonl"))
    if limit_minutes and lost > LOST_SHARE * limit_minutes * 60:
        return f"lost {lost} s of its {limit_minutes:.0f}-minute limit to failed calls"
    return None


def form_of(job: Path) -> str:
    return json.loads((job / "config.json").read_text(encoding="utf8"))["agents"][0]["kwargs"]["form"]


def thread_items(process: Path) -> list[dict]:
    items = []
    for path in (process / "threads").glob("*.jsonl"):
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                # The last line of a process that was killed while it wrote.
                continue
    return items


def results(jobs: list[Path], skip: tuple[set[str], set[str]], measure: str) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """
    For each task: one entry per trial that counts (9.1), with its result, whether its process crossed the window
    line, whether the scheduler intervened, and its process. And the group each task is drawn with: itself, or its
    session. What does not count is left out and named.
    """
    by_task: dict[str, list[dict]] = {}
    groups: dict[str, str] = {}
    for job in jobs:
        trials = sorted(path.parent for path in job.glob("*/config.json"))
        session = job / "session" / "process"
        if session.is_dir() and session_key(job) in skip[1]:
            continue
        limit = time_limit_minutes(job)
        if session.is_dir():
            # One trial that does not count voids the session (9.1).
            why = next((failure(t) for t in trials if failure(t) is not None), None)
            why = why or external_failure(session) or lost_too_long(session, limit)
            if why is not None:
                print(f"  left out, does not count: {job.name} ({why})")
                continue
        group = "|".join(sorted(task_name(trial) for trial in trials)) if session.is_dir() else None
        for trial in trials:
            name = task_name(trial)
            if name in skip[0]:
                continue
            process = trial / "agent" / "process"
            why = failure(trial) or (
                None if session.is_dir() else external_failure(process) or lost_too_long(process, limit)
            )
            if why is not None:
                print(f"  left out, does not count: {job.name} {name[:40]} ({why})")
                continue
            rewards = ((read_result(trial) or {}).get("verifier_result") or {}).get("rewards") or {}
            reward = float(rewards.get("reward") or 0)
            fine = next((rewards[key] for key in FINE_MEASURES if rewards.get(key) is not None), reward)
            value = {"solved": 1.0 if reward == 1 else 0.0, "score": reward, "fine": float(fine)}[measure]
            process = session if session.is_dir() else trial / "agent" / "process"
            items = thread_items(process)
            records = read_jsonl(process / "nodes.jsonl")
            sends = [r for r in records if r["type"] == "send"]
            by_task.setdefault(name, []).append(
                {
                    "value": value,
                    "process": process,
                    # S compacted, or a thread of P lowered (3.2).
                    "crossed": any(item["type"] in ("summary", "compaction") for item in items),
                    # More than one question, a steer or an abandon: the scheduler did more than forward.
                    "intervened": sum(s["delivery"] == "question" for s in sends) > 1
                    or any(s["delivery"] == "steer" for s in sends)
                    or any(r["type"] == "mark" for r in records),
                }
            )
            groups[name] = group or name
    return by_task, groups


def mean(entries: list[dict]) -> float:
    return sum(entry["value"] for entry in entries) / len(entries)


def draws_of(tasks: list[str], groups: dict[str, str]) -> tuple[list[list[str]], int]:
    """The bootstrap's draws of `tasks`, a group's tasks together, and the number of groups."""
    members: dict[str, list[str]] = {}
    for task in tasks:
        members.setdefault(groups[task], []).append(task)
    names = sorted(members)
    rng = random.Random(BOOTSTRAP_SEED)
    return [[t for name in rng.choices(names, k=len(names)) for t in members[name]] for _ in range(BOOTSTRAP_DRAWS)], len(names)


def verdict(low: float, high: float) -> str:
    if low > 0:
        return "better"
    if high < 0:
        return "worse"
    return "not worse" if low >= -NOT_WORSE_MARGIN else "cannot tell"


def difference(per_task: dict[str, float], groups: dict[str, str], label: str, indent: int = 2) -> tuple[float, float] | None:
    """Print the mean of per_task with its 95% interval and verdict; return the interval."""
    tasks = sorted(per_task)
    if not tasks:
        print(f"{' ' * indent}{label:<30} no tasks")
        return None
    draws, count = draws_of(tasks, groups)
    low, high = interval([sum(per_task[t] for t in draw) / len(draw) for draw in draws])
    unit = "tasks" if count == len(tasks) else f"tasks in {count} sessions"
    print(
        f"{' ' * indent}{label:<30} {len(tasks):>4} {unit:<20} {sum(per_task.values()) / len(tasks):+.3f}  "
        f"({low:+.3f} to {high:+.3f})  {verdict(low, high)}"
    )
    return low, high


def limits_line(entries: list[dict], form: str) -> None:
    counts: Counter = Counter()
    for process in {entry["process"] for entry in entries}:
        numbers = process_numbers(process)
        for key in ("nodes_stopped_turn_limit", "wakes_stopped_turn_limit", "nodes_failed_over_window"):
            counts[key] += numbers.get(key, 0)
    print(
        f"  {form}: nodes at their call cap {counts['nodes_stopped_turn_limit']}, wakes at theirs "
        f"{counts['wakes_stopped_turn_limit']}, nodes failed over the window {counts['nodes_failed_over_window']}"
    )


def part_a(args: argparse.Namespace) -> None:
    skip = read_skip(args.skip)
    p, groups = results(args.p, skip, args.measure)
    s, _ = results(args.s, skip, args.measure)
    both = sorted(set(p) & set(s))
    print(f"A, single tasks, {args.measure}: {len(both)} tasks on both sides (P only {len(set(p) - set(s))}, S only {len(set(s) - set(p))})")
    print(f"  P {sum(mean(p[t]) for t in both) / max(len(both), 1):.3f}, S {sum(mean(s[t]) for t in both) / max(len(both), 1):.3f}")
    per_task = {t: mean(p[t]) - mean(s[t]) for t in both}
    difference(per_task, groups, "P minus S")
    # A task counts as solved by a form when its mean over that form's trials is above one half.
    alone_p = sum(1 for t in both if mean(p[t]) > 0.5 >= mean(s[t]))
    alone_s = sum(1 for t in both if mean(s[t]) > 0.5 >= mean(p[t]))
    print(f"  solved by one form alone: P {alone_p}, S {alone_s}")
    if args.save:
        args.save.write_text(json.dumps(per_task), encoding="utf8")
    crossed = {t for t in both if any(e["crossed"] for e in p[t] + s[t])}
    intervened = {t for t in both if any(e["intervened"] for e in p[t])}
    print("  strata (3.2):")
    for name, tasks in (("crossed the line", crossed), ("did not cross", set(both) - crossed)):
        tasks_sorted = sorted(tasks)
        print(f"    {name}: {len(tasks_sorted)} tasks, the scheduler intervened on {len(tasks & intervened)}")
        found = difference({t: mean(p[t]) - mean(s[t]) for t in tasks_sorted}, groups, "P minus S", 6)
        difference({t: mean(p[t]) - mean(s[t]) for t in tasks_sorted if t not in intervened}, groups, "without the intervened", 6)
        if name == "did not cross" and found is not None:
            holds = found[0] <= 0 <= found[1]
            print(f"      zero-point test: {'holds' if holds else 'fails'} (the interval {'holds' if holds else 'misses'} 0)")
    print("  call caps and the window:")
    limits_line([e for t in both for e in p[t]], "P")
    limits_line([e for t in both for e in s[t]], "S")


def part_pooled(args: argparse.Namespace) -> None:
    per_task: dict[str, float] = {}
    for index, path in enumerate(args.files):
        # Two tiers run the same tasks: a task is told apart by the part it comes from.
        for task, value in json.loads(path.read_text(encoding="utf8")).items():
            per_task[f"{index} {task}"] = value
    print(f"single tasks, {len(args.files)} parts together:")
    difference(per_task, {task: task for task in per_task}, "P minus S")


def part_b(args: argparse.Namespace) -> None:
    skip = read_skip(args.skip)
    p_single, _ = results(args.p_single, skip, args.measure)
    s_single, _ = results(args.s_single, skip, args.measure)
    p_session, groups = results(args.p_session, skip, args.measure)
    s_session, _ = results(args.s_session, skip, args.measure)
    tasks = sorted(set(p_single) & set(s_single) & set(p_session) & set(s_session))
    print(f"B, {args.measure}: {len(tasks)} tasks with all four results")
    for label, side in (("P single", p_single), ("S single", s_single), ("P session", p_session), ("S session", s_session)):
        print(f"  {label:<10} {sum(mean(side[t]) for t in tasks) / max(len(tasks), 1):.3f}")
    p_drop = {t: mean(p_session[t]) - mean(p_single[t]) for t in tasks}
    s_drop = {t: mean(s_session[t]) - mean(s_single[t]) for t in tasks}
    difference(p_drop, groups, "P: session minus single")
    difference(s_drop, groups, "S: session minus single")
    difference({t: p_drop[t] - s_drop[t] for t in tasks}, groups, "P's difference minus S's")


def part_width(args: argparse.Namespace) -> None:
    p, groups = results(args.p, read_skip(args.skip), args.measure)
    s, _ = results(args.s, read_skip(args.skip), args.measure)
    both = sorted(set(p) & set(s))
    per_task = {t: mean(p[t]) - mean(s[t]) for t in both}
    members: dict[str, list[str]] = {}
    for t in both:
        members.setdefault(groups[t], []).append(t)
    units = sorted(members)
    if not units:
        print(f"width, {args.measure}: no development task counts on both sides")
        return
    # As many development units as the evaluation has: tasks, or sessions of the development's sizes.
    count = args.sessions if args.sessions else args.tasks
    rng = random.Random(BOOTSTRAP_SEED)
    means = []
    for _ in range(BOOTSTRAP_DRAWS):
        drawn = [t for unit in rng.choices(units, k=count) for t in members[unit]]
        means.append(sum(per_task[t] for t in drawn) / len(drawn))
    low, high = interval(means)
    spread = math.sqrt(sum((v - sum(per_task.values()) / len(both)) ** 2 for v in per_task.values()) / max(len(both) - 1, 1))
    what = f"{args.sessions} sessions" if args.sessions else f"{args.tasks} tasks"
    if len(units) < 10:
        print(f"  ({len(units)} development units: too few for more than a rough ruler)")
    print(
        f"width, {args.measure}: from {len(both)} development tasks in {len(units)} units (per-task P minus S: sd {spread:.3f}), "
        f"one pass over {what}: a 95% interval about {high - low:.3f} wide (half-width {(high - low) / 2:.3f})"
    )


def part_sessions(args: argparse.Namespace) -> None:
    print("questions to a thread that already existed (hand-overs to an idle old thread), per session:")
    handed: list[str] = []
    for job in args.jobs:
        process = job / "session" / "process"
        if not process.is_dir():
            continue
        numbers = process_numbers(process)
        given = numbers.get("questions_to_existing_thread", 0)
        line = f"  {job.name:<40} {form_of(job)}  questions {numbers.get('questions', 0):>3}, to an existing thread {given}"
        print(line)
        if given:
            handed.append(line)
    print(f"sessions with any: {len(handed)}")
    for line in handed:
        print(line)


def external_failure(process: Path) -> str | None:
    """The first node or wake of the process that failed on an external failure with its retries used up (9.1)."""
    for path in [*(process / "threads").glob("*.jsonl"), *(process / "scheduler").glob("*.jsonl")]:
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            outcome = item.get("outcome", {}) if item["type"] == "end" else {}
            if outcome.get("status") == "failed" and outcome.get("cause") == "error" and EXTERNAL.search(str(outcome.get("error"))):
                return f"{path.stem}: {str(outcome.get('error'))[:100]}"
    return None


def part_voids(args: argparse.Namespace) -> None:
    by_form: Counter = Counter()
    per_task: dict[tuple[str, str], int] = Counter()
    for folder in args.set_aside or []:
        for job in sorted(path for path in folder.iterdir() if (path / "config.json").is_file()):
            form = form_of(job)
            if (job / "session").is_dir():
                by_form[f"{form} sessions"] += 1
                continue
            for trial in sorted(path.parent for path in job.glob("*/config.json")):
                by_form[f"{form} single tasks"] += 1
                per_task[(form, task_name(trial))] += 1
    print("set aside and run again (9.1):")
    for key, count in sorted(by_form.items()):
        print(f"  {key:<20} {count}")
    tries = Counter((form, count) for (form, _), count in per_task.items())
    for (form, count), tasks in sorted(tries.items()):
        print(f"  {form}: {tasks} tasks set aside {count} time{'s' if count > 1 else ''} before a result that counts")
    if args.check:
        print("in place, not counting (9.1):")
        void: Counter = Counter()
        seen: Counter = Counter()
        for job in args.check:
            form = form_of(job)
            limit = time_limit_minutes(job)
            session = job / "session" / "process"
            trials = sorted(path.parent for path in job.glob("*/config.json"))
            if session.is_dir():
                seen[f"{form} sessions"] += 1
                why = next((failure(t) for t in trials if failure(t) is not None), None)
                why = why or external_failure(session) or lost_too_long(session, limit)
                if why is not None:
                    void[f"{form} sessions"] += 1
                    print(f"  {job.name}: {why}")
                continue
            for trial in trials:
                seen[f"{form} single tasks"] += 1
                why = failure(trial) or external_failure(trial / "agent" / "process")
                why = why or lost_too_long(trial / "agent" / "process", limit)
                if why is not None:
                    void[f"{form} single tasks"] += 1
                    print(f"  {job.name} {task_name(trial)[:40]}: {why}")
        for key in sorted(seen):
            print(f"  {key:<20} {void[key]} of {seen[key]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(dest="part", required=True)
    for name in ("a", "width"):
        part = parts.add_parser(name)
        part.add_argument("--p", nargs="+", type=Path, required=True)
        part.add_argument("--s", nargs="+", type=Path, required=True)
    parts.choices["a"].add_argument("--save", type=Path)
    parts.choices["width"].add_argument("--tasks", type=int, required=True)
    parts.choices["width"].add_argument("--sessions", type=int)
    parts.add_parser("pooled").add_argument("files", nargs="+", type=Path)
    part = parts.add_parser("b")
    for side in ("--p-single", "--s-single", "--p-session", "--s-session"):
        part.add_argument(side, nargs="+", type=Path, required=True)
    for name in ("a", "width", "b"):
        parts.choices[name].add_argument("--skip", type=Path)
        parts.choices[name].add_argument("--measure", choices=("solved", "score", "fine"), default="solved")
    parts.add_parser("sessions").add_argument("jobs", nargs="+", type=Path)
    part = parts.add_parser("voids")
    part.add_argument("--set-aside", nargs="+", type=Path)
    part.add_argument("--check", nargs="+", type=Path)
    args = parser.parse_args()
    parts_by_name = {"a": part_a, "pooled": part_pooled, "b": part_b, "width": part_width, "sessions": part_sessions, "voids": part_voids}
    parts_by_name[args.part](args)


if __name__ == "__main__":
    main()
