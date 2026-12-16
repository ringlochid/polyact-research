"""Scratch: tbs_interventions.py: every intervention of P's scheduler on the evaluation's Science tasks
(experiment_plan.md 3.2), from the scheduler's records. Per task: the questions after the first answer, split into
those to a thread that already worked on the task (a follow-up: continue, fix, verify its own work) and those that
open a new thread (a second opinion, a parallel part, a fresh continuation); steers; abandons; the share of the
process's model time and list-price cost after the first answer came back; when the process ended against the
8-hour limit; P's result next to S's and S+sub's. Then the sums by kind, and the processes that ended with more than
three quarters of the time left without solving (early stops to read, plan 8.4 item 7). Run from the repository root."""

import json
import sys
import os
from pathlib import Path

sys.path.insert(0, "harbor")
from infra_failures import failure, read_result, task_name  # noqa: E402
from job_table import call_usd  # noqa: E402

J = Path(os.environ.get("POLYACT_RUNS", "../polyact-runs")) / "jobs"
LIMIT_S = 8 * 3600


def read(path: Path) -> list[dict]:
    out = []
    if path.is_file():
        for line in path.read_text(encoding="utf8", errors="replace").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def rewards(pattern: str) -> dict[str, float]:
    out = {}
    for job in sorted(J.glob(pattern)):
        for trial in job.glob("*/config.json"):
            trial = trial.parent
            if failure(trial) is not None:
                continue
            r = ((read_result(trial) or {}).get("verifier_result") or {}).get("rewards") or {}
            out[task_name(trial)] = float(r.get("reward") or 0)
    return out


s_reward = rewards("e-sol-tbs-s-r2-q*")
x_reward = rewards("e-sol-tbs-ssub-r1-c*")
rows = []
for job in sorted(J.glob("e-sol-tbs-p-r2-q*")):
    for trial in sorted(p.parent for p in job.glob("*/config.json")):
        if failure(trial) is not None:
            continue
        name = task_name(trial)
        reward = float((((read_result(trial) or {}).get("verifier_result") or {}).get("rewards") or {}).get("reward") or 0)
        process = trial / "agent" / "process"
        usage = read(process / "usage.jsonl")
        records = read(process / "nodes.jsonl")
        if not usage:
            continue
        t0 = min(r["startedAt"] for r in usage)
        t_end = max(r["startedAt"] + (r.get("durationMs") or 0) for r in usage)
        first_answer = None
        node_end: dict[str, float] = {}
        for r in usage:
            if r["who"] != "scheduler":
                node_end[r["node"]] = max(node_end.get(r["node"], 0), r["startedAt"] + (r.get("durationMs") or 0))
        answered = [r["node"] for r in records if r["type"] == "answer"]
        if answered:
            first_answer = min(node_end.get(n, t_end) for n in answered)
        threads_seen: set[str] = set()
        follow = fresh = steers = 0
        first_node_start: dict[str, float] = {}
        for r in usage:
            if r["who"] != "scheduler":
                first_node_start[r["node"]] = min(first_node_start.get(r["node"], r["startedAt"]), r["startedAt"])
        for r in records:
            if r["type"] != "send":
                continue
            after = first_answer is not None and first_node_start.get(r["node"], 0) >= first_answer - 1
            if r["delivery"] == "steer":
                steers += 1
            elif after:
                if "opens" in r:
                    fresh += 1
                else:
                    follow += 1
            threads_seen.add(r["thread"])
        abandons = sum(1 for r in records if r["type"] == "mark" and r.get("verdict", "abandon") == "abandon")
        cost = sum(call_usd(r) or 0 for r in usage)
        cost_after = sum(call_usd(r) or 0 for r in usage if first_answer and r["startedAt"] >= first_answer)
        model_s = sum((r.get("durationMs") or 0) for r in usage) / 1000
        model_after = sum((r.get("durationMs") or 0) for r in usage if first_answer and r["startedAt"] >= first_answer) / 1000
        rows.append({
            "task": name, "reward": reward, "s": s_reward.get(name), "x": x_reward.get(name),
            "follow": follow, "fresh": fresh, "steers": steers, "abandons": abandons,
            "cost": cost, "cost_after": cost_after, "model_s": model_s, "model_after": model_after,
            "end_share": (t_end - t0) / 1000 / LIMIT_S,
        })
print(f"{'task':34} P  S  X  follow new steer aband  cost$  after%  ended at % of 8 h")
for r in sorted(rows, key=lambda r: r["task"]):
    after = 100 * r["cost_after"] / r["cost"] if r["cost"] else 0
    print(f"{r['task'][:34]:34} {int(r['reward'])}  {'-' if r['s'] is None else int(r['s'])}  {'-' if r['x'] is None else int(r['x'])}"
          f"  {r['follow']:6} {r['fresh']:3} {r['steers']:5} {r['abandons']:5}  {r['cost']:5.2f}  {after:5.0f}  {100 * r['end_share']:5.1f}")
any_iv = [r for r in rows if r["follow"] or r["fresh"] or r["steers"] or r["abandons"]]
none_iv = [r for r in rows if r not in any_iv]


def solved(rs, key):
    vals = [r[key] for r in rs if r[key] is not None]
    return f"{int(sum(vals))}/{len(vals)}"


print(f"\nprocesses {len(rows)}; with an intervention after the first answer, a steer or an abandon: {len(any_iv)} "
      f"(P solved {solved(any_iv, 'reward')}, S on the same tasks {solved(any_iv, 's')}); without: {len(none_iv)} "
      f"(P {solved(none_iv, 'reward')}, S {solved(none_iv, 's')})")
for key, label in (("follow", "follow-ups to a thread that already worked"), ("fresh", "new threads after the first answer"), ("steers", "steers"), ("abandons", "abandons")):
    with_k = [r for r in rows if r[key]]
    print(f"  {label}: {sum(r[key] for r in rows)} in {len(with_k)} tasks; P solved {solved(with_k, 'reward')}, S {solved(with_k, 's')}")
tot_cost = sum(r["cost"] for r in rows)
print(f"  cost after the first answer: {sum(r['cost_after'] for r in rows):.2f} of {tot_cost:.2f} USD; model time after: "
      f"{sum(r['model_after'] for r in rows) / 3600:.1f} of {sum(r['model_s'] for r in rows) / 3600:.1f} h")
early = [r for r in rows if r["end_share"] < 0.25 and not r["reward"]]
print(f"ended unsolved with more than three quarters of the 8 h left: {len(early)}: "
      + ", ".join(f"{r['task']} ({100 * r['end_share']:.0f}%, S {r['s']})" for r in early))
