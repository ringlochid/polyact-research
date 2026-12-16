"""Scratch: dep_edges.py: the dependency decisions of the evaluation's sessions with dependencies (experiment_plan.md 7.1,
"How results are read"), one line per edge of each scene's graph (session.json `edges`: disk = in the container, context = only in
the context of whoever did the earlier question, answer = in the earlier answer), for P and for S.

P, from the scheduler's records: the node that first took each question (a question message naming it; its thread,
whether it opened a new thread, its first and last model call); for an edge, whether the later question started
after the earlier one was answered (waited), went to the same thread, and, on another thread, whether that node
mounted the earlier one's node. Verdict by the plan's table: context edge reasonable when the same thread or a
mount, else "new, no read-back"; disk edge reasonable when it waited, else "parallel"; answer edge reasonable when
it waited. The change message (200 s): which thread the scheduler sent it to, against the thread of the question it
changes.

S, from its one context: the order in which it wrote the answers (the first call that writes answers/qN.txt), so
whether the later question's answer came after the earlier one's, and how many conventional compactions came in
between (the earlier work may be gone from the context). Run from the repository root."""

import json
import re
import os
from pathlib import Path

JOBS = Path(os.environ.get("POLYACT_RUNS", "../polyact-runs")) / "jobs"
SCENES = ["kitty", "scapy", "calypso", "grafana", "sftpgo", "k6", "minio"]
QID = re.compile(r"\bq(\d{1,2})\b")


def read(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def p_nodes(process: Path) -> tuple[dict, dict, list]:
    """Per question the first node that took it; per node its thread, new or not, start, end, mounts."""
    records = read(process / "nodes.jsonl")
    times: dict[str, list[float]] = {}
    for row in read(process / "usage.jsonl"):
        if row.get("who") == "scheduler":
            continue
        key = row["node"]
        start, end = row["startedAt"], row["startedAt"] + (row.get("durationMs") or 0)
        span = times.setdefault(key, [start, end])
        span[0], span[1] = min(span[0], start), max(span[1], end)
    origin = min((r["startedAt"] for r in read(process / "usage.jsonl")), default=0)
    mounts: dict[str, set[str]] = {}
    # The node that writes a question's answer is the one that did it: a call whose arguments name the answers
    # folder, and the question ids it names (a script that writes several answers names several).
    writer: dict[str, tuple[float, str]] = {}
    for thread in (process / "threads").glob("*.jsonl"):
        node = None
        for item in read(thread):
            if item.get("type") == "question":
                node = item.get("node")
            elif item.get("type") == "message" and node:
                message = item["message"]
                if message.get("role") == "assistant":
                    for block in message.get("content", []):
                        if block.get("type") == "toolCall" and block.get("name") == "mount":
                            mounts.setdefault(node, set()).update(re.findall(r"#\d+", json.dumps(block.get("arguments"))))
                        if block.get("type") == "toolCall" and block.get("name") in ("write", "bash", "edit"):
                            arguments = json.dumps(block.get("arguments"))
                            if "/logs/agent/answers" in arguments and block.get("name") != "read":
                                for n in re.findall(r"(?<![A-Za-z0-9])q(\d{1,2})(?![0-9])", arguments):
                                    when = times.get(node, [0, 0])[0]
                                    if f"q{n}" not in writer or when < writer[f"q{n}"][0]:
                                        writer[f"q{n}"] = (when, node)
    nodes: dict[str, dict] = {}
    first: dict[str, str] = {}
    steers = []
    for r in records:
        if r["type"] != "send":
            continue
        span = times.get(r["node"], [origin, origin])
        if r["delivery"] == "steer":
            steers.append((round((span[0] - origin) / 1000), r["thread"], r["node"], r.get("text", "")))
            continue
        qs = sorted({f"q{n}" for n in QID.findall(r.get("text", "") + " " + r.get("title", ""))}, key=lambda q: int(q[1:]))
        nodes[r["node"]] = {
            "thread": r["thread"],
            "new": "opens" in r,
            "start": (span[0] - origin) / 1000,
            "end": (span[1] - origin) / 1000,
            "qs": qs,
            "mounts": mounts.get(r["node"], set()),
        }
        for q in qs:
            first.setdefault(q, r["node"])
    # The writer of the answer, where there is one, over the first send that names the question.
    for q, (_, node) in writer.items():
        if node in nodes:
            first[q] = node
    return first, nodes, steers


def s_order(process: Path) -> tuple[dict, list]:
    """S: per question the index of the first call that names it (its files, its output, its answer: q3.out, /tmp/q3,
    answers/q3.txt), as the start of its work, and the call indexes of compactions. A call naming many questions
    (a script writing all answers) is not a start."""
    calls = 0
    written: dict[str, int] = {}
    compactions = []
    for thread in (process / "threads").glob("main*.jsonl"):
        for item in read(thread):
            if item.get("type") == "summary":
                compactions.append(calls)
            if item.get("type") == "message" and item["message"].get("role") == "assistant":
                for block in item["message"].get("content", []):
                    if block.get("type") != "toolCall":
                        continue
                    calls += 1
                    named = set(re.findall(r"(?<![A-Za-z0-9])q(\d{1,2})(?![0-9])", json.dumps(block.get("arguments"))))
                    if 0 < len(named) <= 2:
                        for n in named:
                            written.setdefault(f"q{n}", calls)
    return written, compactions


totals: dict[str, dict[str, int]] = {}
for scene in SCENES:
    session = json.loads(Path(f"harbor/scenarios/dependent_sessions/{scene}/session.json").read_text(encoding="utf8"))
    change = next((m for m in session["messages"] if "change" in m), None)
    first, nodes, steers = p_nodes(JOBS / f"e-sol-dep-{scene}-p-r1" / "session" / "process")
    written, compactions = s_order(JOBS / f"e-sol-dep-{scene}-s-r1" / "session" / "process")
    print(f"== {scene}")
    for edge in session["edges"]:
        a, b, kind = edge["from"], edge["to"], edge["kind"]
        na, nb = first.get(a), first.get(b)
        if not na or not nb:
            print(f"  {a}->{b} {kind:7} P: question not found in the sends")
            continue
        A, B = nodes[na], nodes[nb]
        same = na == nb or A["thread"] == B["thread"]
        waited = na == nb or B["start"] >= A["end"] - 1
        mounted = na in B["mounts"]
        if kind == "context":
            verdict = "ok" if same or mounted else "new, no read-back"
        elif kind == "disk":
            verdict = "ok" if waited else "parallel"
        else:
            verdict = "ok" if waited else "did not wait"
        where = "same node" if na == nb else ("same thread" if same else ("new thread" if B["new"] else "other thread"))
        sa, sb = written.get(a), written.get(b)
        s_ok = "after" if sa and sb and sb >= sa else ("before" if sa and sb else "not found")
        between = sum(1 for c in compactions if sa and sb and sa < c <= sb)
        print(f"  {a}->{b} {kind:7} P: {where:11} {'waited' if waited else 'parallel':8} {'mount' if mounted else '':5} {verdict:18} | S: {s_ok}, compactions between {between}")
        for form, v in (("p", verdict), ("s", s_ok)):
            totals.setdefault(f"{form} {kind}", {}).setdefault(v, 0)
            totals[f"{form} {kind}"][v] += 1
    if change:
        target = first.get(change["of"])
        sent = [s for s in steers if s[0] >= change["arrives"]["afterSeconds"] - 5]
        thread_of = nodes[target]["thread"] if target else "?"
        print(f"  change of {change['of']} (thread {thread_of}): steers after 200 s to {[s[1] for s in sent][:4]}")
print("totals:")
for key in sorted(totals):
    print(f"  {key:10} {totals[key]}")
