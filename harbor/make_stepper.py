"""Build a private replay from raw records. Never publish this output.

Every text and number on the page is read from the run records (../polyact-runs/jobs/<job>/session/process): the
contexts are rebuilt from the thread and scheduler files, in which the harness stores what it delivered in order;
sizes are the provider's prompt tokens where a request exists and 4 characters per token otherwise, as the harness
estimates them. Only the labels and the titles and descriptions of the steps are written here, each in English and
in Chinese (T); the page shows one language at a time. The baselines are named as the page names them: Single is the
single agent. +Subagent is the single agent with a subagent tool.

Usage: python harbor/make_stepper.py RUNS --output-dir PRIVATE_DIRECTORY
"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT.parent / "polyact-runs"
JOBS = RUNS / "jobs"
CLIP = 5000  # characters kept of one text shown on the page
HEADER = re.compile(r"(?m)^(?=\[(?:S\d+|#\d+) · )")
NOW = re.compile(r"Your context now: ([\d.]+)K / ([\d.]+)K")


def read(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def tok(text: str) -> int:
    return (len(text) + 3) // 4


def clock(seconds: float) -> str:
    return f"{round(seconds) // 60}:{round(seconds) % 60:02d}"


class T:
    """A text of the page in both languages."""

    def __init__(self, en: str, zh: str | None = None) -> None:
        self.en, self.zh = en, en if zh is None else zh

    def __add__(self, other: "T | str") -> "T":
        o = other if isinstance(other, T) else T(str(other))
        return T(self.en + o.en, self.zh + o.zh)

    def __radd__(self, other: str) -> "T":
        return T(str(other)) + self


def count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


class Texts:
    """The texts the page can show, stored once each."""

    def __init__(self) -> None:
        self.by_key: dict[str, str] = {}

    def add(self, text: str, clip: int = CLIP) -> str:
        if len(text) > clip:  # the page writes the marks between ⟦ and ⟧ in its language
            head, tail = clip * 3 // 4, clip // 4
            text = f"{text[:head]}\n\n⟦omit:{len(text) - head - tail:,}⟧\n\n{text[-tail:]}"
        key = hashlib.sha1(text.encode("utf8")).hexdigest()[:10]
        self.by_key[key] = text
        return key


TEXTS = Texts()


def seg(kind: str, label: "T | str", text: str, n: int | None = None, node: str = "", clip: int = CLIP) -> dict:
    return {"k": kind, "l": label, "n": tok(text) if n is None else n, "t": TEXTS.add(text, clip), "node": node, "new": False}


def said(text: str) -> "T | str":
    """A note for the label of a piece of the log that carries a user's message word for word."""
    users = list(dict.fromkeys(re.findall(r"The user wrote \((u\d+)\)", text)))
    return T(f" · with {', '.join(users)} verbatim", f" · 含 {'、'.join(users)} 的原话") if users else ""


def system_text(item: dict) -> str:
    message = item["message"]
    sections = message.get("sections") or {}
    return "\n\n".join(str(v) for v in sections.values()) or str(message.get("content", ""))


def brief(value, n: int) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= n else text[:n] + " …"


def message_lines(message: dict) -> tuple[list[str], int, int]:
    """One message as lines of a transcript, its size in characters, and the tool calls in it."""
    lines, chars, calls = [], 0, 0
    role, content = message.get("role"), message.get("content")
    if isinstance(content, str):
        return [content], len(content), 0
    for block in content or []:
        if block.get("type") == "text":
            text = block.get("text", "")
            chars += len(text)
            lines.append(("← " + (message.get("toolName") or "") + ": " + brief(text, 500)) if role == "toolResult" else text.strip())
        elif block.get("type") == "toolCall":
            args = block.get("arguments") or {}
            chars += len(json.dumps(args, ensure_ascii=False))
            calls += 1
            what = args.get("command") or args.get("path") or args
            lines.append(f"→ {block.get('name')}: {brief(what, 400)}")
    return lines, chars, calls


class Work:
    """The messages of one node, gathered into one segment."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.short: list[str] = []  # the same node at level 2: replies and calls, one line for each output
        self.chars = self.calls = self.results = self.said = self.args = 0

    def add(self, message: dict) -> None:
        lines, chars, calls = message_lines(message)
        self.lines += lines
        self.short += [f"← {message.get('toolName') or ''}: ⟦placeholder⟧"] if message.get("role") == "toolResult" else lines
        self.chars += chars
        self.calls += calls
        self.results += message.get("role") == "toolResult"
        if message.get("role") == "assistant":
            for b in message.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "text":
                    self.said += len(b.get("text", ""))
                elif isinstance(b, dict) and b.get("type") == "toolCall":
                    self.args += len(json.dumps(b.get("arguments") or {}, ensure_ascii=False))

    def seg(self, label: T, node: str = "", label2: T | None = None) -> dict | None:
        if not self.lines:
            return None
        calls = T(f": {count(self.calls, 'tool call')}", f"：{self.calls} 次工具调用")
        out = seg("work", label + calls, "\n".join(self.lines), (self.chars + 3) // 4, node)
        out["l2"] = (label2 or label) + calls  # its label once it is reduced to level 2
        out["level2"] = (self.said + self.args) // 4 + 25 * self.results  # what level 2 keeps: replies, calls, one line per output
        out["t2"] = TEXTS.add("\n".join(self.short))
        return out


class Process:
    """One recorded process: its files, the time of its first request, and what its requests reported."""

    def __init__(self, job: str) -> None:
        self.dir = JOBS / job / "session"
        self.p = self.dir / "process"
        self.usage = read(self.p / "usage.jsonl")
        self.t0 = min(r["startedAt"] for r in self.usage)
        self.end = max((r["startedAt"] + (r.get("durationMs") or 0) - self.t0) / 1000 for r in self.usage)
        self.messages = json.loads((self.dir / "messages.json").read_text(encoding="utf8"))
        self.records = read(self.p / "nodes.jsonl") if (self.p / "nodes.jsonl").exists() else []
        self.files = {path.stem: read(path) for path in sorted((self.p / "threads").glob("*.jsonl"))}
        self.wakes = {path.stem: read(path) for path in (self.p / "scheduler").glob("*.jsonl")} if (self.p / "scheduler").exists() else {}
        self.chunks: dict[str, str] = {}
        for items in list(self.files.values()) + list(self.wakes.values()):
            for item in items:
                if item["type"] == "delivered" and item.get("kind") == "log":
                    for chunk in HEADER.split(item["text"]):
                        m = re.match(r"\[(S\d+|#\d+) · ", chunk)
                        if m:
                            self.chunks.setdefault(m.group(1), chunk.strip())

    def rows(self, who: str, node: str | None = None) -> list[dict]:
        return [r for r in self.usage if r["who"] == who and (node is None or r["node"] == node)]

    def span(self, who: str, node: str | None = None) -> tuple[float, float]:
        rows = self.rows(who, node)
        return (min(r["startedAt"] for r in rows) - self.t0) / 1000, max(r["startedAt"] + (r.get("durationMs") or 0) for r in rows) / 1000 - self.t0 / 1000

    def at(self, item: dict) -> float | None:
        stamp = (item.get("message") or {}).get("timestamp")
        return None if stamp is None else (stamp - self.t0) / 1000

    # ---- PolyAct

    def titles(self) -> dict[str, str]:
        return {r["node"]: r.get("title", "") for r in self.records if r["type"] == "send" and r.get("delivery") == "question"}

    def thread_of(self) -> dict[str, str]:
        return {r["node"]: r["thread"] for r in self.records if r["type"] == "send" and r.get("delivery") == "question"}

    def sizes(self, node: str) -> dict:
        for r in self.records:
            if r["type"] in ("answer", "scheduler_node") and r["node"] == node:
                return r.get("sizes") or {}
        return {}

    def parts(self, wake: str) -> list[dict]:
        return next(r for r in self.records if r["type"] == "scheduler_node" and r["node"] == wake).get("parts", [])

    def log(self, upto: str) -> dict:
        """The log after the commit of one wake: the answers it judged, then the wake itself, wake after wake."""
        segs, titles, threads = [], self.titles(), self.thread_of()
        for r in self.records:
            if r["type"] != "scheduler_node":
                continue
            ids = [e["node"] for e in r.get("events", []) if e.get("type") == "answer"] + [r["node"]]
            for node in ids:
                if node.startswith("S"):
                    one = seg("sch", node + said(self.chunks.get(node, "")), self.chunks.get(node, ""), self.sizes(node).get("level3"), node)
                else:
                    one = seg("log", f"{node} · {threads.get(node, '')} · {titles.get(node, '')}", self.chunks.get(node, ""), self.sizes(node).get("level3"), node)
                one["new"] = r["node"] == upto
                segs.append(one)
            if r["node"] == upto:
                break
        return {"type": "log", "who": T("Log", "日志"), "sub": T(f"after {upto} commits · every node at level 3", f"{upto} 提交之后 · 每个节点第 3 级"), "segs": segs, "total": sum(s["n"] or 0 for s in segs)}

    def scheduler(self, wake: str, done: bool) -> dict:
        """The scheduler's context in one wake: as it woke, or with what it did in the wake."""
        segs = []
        for item in self.wakes[wake]:
            kind = item["type"]
            if kind == "system":
                segs.append(seg("sys", T("System prompt", "系统提示"), system_text(item)))
            elif kind == "delivered" and item.get("kind") == "log":
                nodes = len([c for c in HEADER.split(item["text"]) if c.strip()])
                segs.append(seg("log", T(f"Log: {count(nodes, 'node')}", f"日志：{nodes} 个节点") + said(item["text"]), item["text"]))
            elif kind == "delivered":
                segs.append(seg("tbl", T("Busy nodes · plan · state table", "在忙的节点 · 计划 · 状态表"), item["text"]))
            elif kind == "question":
                segs.append(seg("ev", T("The event that woke it", "叫醒它的事件"), item["text"]))
            elif kind == "message" and done and item["message"].get("role") == "toolResult" and item["message"].get("toolName") == "mount":
                text = "".join(b.get("text", "") for b in item["message"].get("content") or [])
                m = re.match(r"\[(#\d+|S\d+) · [^\]]*level (\d)", text)
                one = seg("mount", T(f"mount {m.group(1)} · level {m.group(2)}", f"mount {m.group(1)} · 第 {m.group(2)} 级") if m else "mount", text)
                one["new"] = True
                segs.append(one)
        if done:
            lines = [(f"[⟦mark:{p.get('mark')}⟧] " if p.get("kind") == "reply" else "· ") + p.get("text", "") for p in self.parts(wake)]
            one = seg("sch", T(f"What {wake} said and did in this wake", f"{wake} 这次唤醒说的和做的"), "\n\n".join(lines), self.sizes(wake).get("level1"))
            one["new"] = True
            segs.append(one)
        else:
            segs[-1]["new"] = True
        rows = self.rows("scheduler", wake)
        return {"type": "ctx", "form": "P", "who": f"scheduler {wake}", "sub": T("this wake", "这次唤醒") if done else T("its context as it wakes", "醒来时的上下文"), "segs": segs,
                "total": max(r["prompt"] for r in rows) if done else rows[0]["prompt"], "limit": None}

    def thread(self, thread: str, node: str, phase: str, cut: int = 0) -> dict:
        """A thread's context: as it starts a node, as it ends it, or just before or after the cut-th reduction."""
        items = self.files[thread]
        segs: list[dict] = []
        work = Work()
        changes = 0
        current = ""
        fresh_from = 0
        total = limit = None
        seen_cuts = 0
        stop = False

        def flush() -> None:
            nonlocal work, changes
            one = work.seg(T(f"{current}'s own work · level 1", f"{current} 自己的过程 · 第 1 级"), current,
                           T(f"{current}'s own work · level 2, each tool output replaced by one line", f"{current} 自己的过程 · 第 2 级，工具输出换成一行占位"))
            if one:
                segs.append(one)
            if changes:
                segs.append(seg("tbl", T(f"State-table changes ×{changes}", f"状态表的变化 ×{changes}"), "⟦changes⟧", 30 * changes, current))
            work, changes = Work(), 0

        for index, item in enumerate(items):
            kind = item["type"]
            if kind == "system":
                segs.append(seg("sys", T("System prompt", "系统提示"), system_text(item)))
            elif kind == "delivered" and item.get("kind") == "log":
                flush()
                ids = [m.group(1) for c in HEADER.split(item["text"]) for m in [re.match(r"\[(S\d+|#\d+) · ", c)] if m]
                label = T(f"Log: {ids[0]} to {ids[-1]}, {len(ids)} nodes", f"日志：{ids[0]} 到 {ids[-1]}，{len(ids)} 个节点") if len(ids) > 1 else T(f"Log: {ids[0]}", f"日志：{ids[0]}")
                label += said(item["text"])
                segs.append(seg("log", label, item["text"]))
            elif kind == "delivered" and item.get("kind") == "plan":
                segs.append(seg("tbl", T("Plan", "计划"), item["text"]))
            elif kind == "delivered" and item.get("kind") == "table":
                segs.append(seg("tbl", T("State table", "状态表"), item["text"]))
            elif kind == "delivered" and item.get("kind") == "table_change":
                changes += 1
                m = NOW.search(item["text"])
                if m:
                    total, limit = int(float(m.group(1)) * 1000), int(float(m.group(2)) * 1000)
            elif kind == "question":
                flush()
                current = item["node"]
                if current == node:
                    fresh_from = next((i for i in range(len(segs) - 1, -1, -1) if segs[i]["k"] == "ans"), -1) + 1
                segs.append(seg("ask", T(f"Question {current}", f"问题 {current}"), item["text"], node=current))
                if current == node and phase == "start":
                    break
            elif kind == "message":
                work.add(item["message"])
            elif kind == "steer":
                flush()
                source = {"scheduler": T("the scheduler", "scheduler"), "user": T("the user", "用户"), "harness": T("the harness", "harness")}[item.get("source", "scheduler")]
                segs.append(seg("steer", T("steer · from ", "steer · 来自 ") + source, item["text"], node=current))
            elif kind == "level":
                if phase == "before" and seen_cuts + 1 == cut:
                    break
                flush()
                target = item["node"]
                if item.get("level") == 3 and item.get("text"):
                    keep = [s for s in segs if s["node"] != target]
                    where = next(i for i, s in enumerate(segs) if s["node"] == target)
                    one = seg("log", T(f"{target} reduced to level 3", f"{target} 降到第 3 级"), item["text"], node=target)
                    one["new"] = True
                    segs = keep[:where] + [one] + keep[where:]
                else:
                    for s in segs:
                        if s["node"] == target and s["k"] == "work":
                            ended = any(x["type"] == "end" and x["node"] == target for x in items[:index])
                            size = self.sizes(target).get("level2") if ended else s.get("level2", s["n"])
                            s.update(k="lvl2", l=s["l2"], n=size, new=True, t=s["t2"])
            elif kind == "compaction":
                seen_cuts += 1
                one = seg("tbl", T(f"Reduction notice · tier {item.get('tier')}", f"降级通知 · 第 {item.get('tier')} 档"), item.get("table", ""), node=current)
                one["new"] = True
                segs.append(one)
                if phase == "after" and seen_cuts == cut:
                    stop = True
            elif kind == "end":
                flush()
                segs.append(seg("ans", T(f"Answer {item['node']}", f"回答 {item['node']}"), (item.get("outcome") or {}).get("answer", ""), node=item["node"]))
                if item["node"] == node and phase == "end":
                    break
            if stop:
                break
        flush()
        estimate = False
        if phase in ("before", "after"):
            measured = total if phase == "before" and total and limit and total >= limit else None
            total, estimate = measured or sum(s["n"] or 0 for s in segs), measured is None
        if phase in ("start", "end"):
            rows = self.rows(thread, node)
            total = rows[0]["prompt"] if phase == "start" else rows[-1]["prompt"]
            for one in segs:
                one["new"] = False
            for i in range(fresh_from, len(segs)):
                segs[i]["new"] = fresh_from > 1
        sub = {"start": T(f"starting {node}", f"开始做 {node}"), "end": T(f"after answering {node}", f"答完 {node}"),
               "before": T("before the reduction", "降级之前"), "after": T("after the reduction", "降级之后")}[phase]
        if phase == "start" and fresh_from <= 1:
            sub = T(f"new, starting {node}", f"新开，做 {node}")
        return {"type": "ctx", "form": "P", "who": f"thread {thread}", "sub": sub, "segs": segs, "total": total, "limit": limit, "est": estimate}

    def lanes(self, t: float) -> list[dict]:
        """What the scheduler and every thread are doing at one time."""
        ends = {wake: self.span("scheduler", wake)[1] for wake in self.wakes}
        sent = {r["node"]: (r["thread"], ends[r["batch"]]) for r in self.records if r["type"] == "send" and r.get("delivery") == "question"}
        answered = {e["event"]["node"]: (e["at"] - self.t0) / 1000 for e in read(self.p / "events.jsonl") if e["type"] == "event" and e["event"].get("type") == "answer"}
        judged = {e["node"]: ends[r["node"]] for r in self.records if r["type"] == "scheduler_node" for e in r.get("events", []) if e.get("type") == "answer"}
        titles = self.titles()
        awake = [w for w in self.wakes if self.span("scheduler", w)[0] - 0.5 <= t < ends[w]]
        out = [{"name": "scheduler", "cls": "sch" if awake else "idle", "txt": T(f"awake: {awake[0]}", f"醒着：{awake[0]}") if awake else T("not running", "没在运行")}]
        for thread in sorted(self.files):
            mine = [(n, s) for n, (th, s) in sent.items() if th == thread and s <= t + 0.5]
            if not mine:
                out.append({"name": f"thread {thread}", "cls": "off", "txt": T("not started", "未开")})
                continue
            node = max(mine, key=lambda x: x[1])[0]
            if t < answered.get(node, 1e9):
                out.append({"name": f"thread {thread}", "cls": "run", "txt": T(f"on {node} · {titles.get(node, '')}", f"做 {node} · {titles.get(node, '')}")})
            elif t < judged.get(node, 1e9):
                out.append({"name": f"thread {thread}", "cls": "wait", "txt": T(f"answered {node}, awaiting judgement", f"答 {node}，等判断")})
            else:
                out.append({"name": f"thread {thread}", "cls": "idle", "txt": T(f"idle · {count(len(mine), 'node')} done", f"空闲 · 做过 {len(mine)} 个节点")})
        return out

    # ---- the single agent (Single on the page), with or without a subagent tool

    def single(self, form: str, name: str, label: "T | str", sub: "T | str", t: float | None = None, own_words: bool = True, first: bool = False) -> dict:
        """One context of a single-agent process at a time: what is left of it after its compactions."""
        items = self.files[name]
        cutoff = len(items) - 1
        if t is not None:
            cutoff = 0
            for index, item in enumerate(items):
                at = self.at(item)
                if at is not None and at > t:
                    break
                cutoff = index
        if first:
            cutoff = next(i for i, item in enumerate(items) if item["type"] == "message") - 1
        summaries = [(i, item) for i, item in enumerate(items[: cutoff + 1]) if item["type"] == "summary"]
        first = int(summaries[-1][1].get("firstKept", 0)) if summaries else 0
        segs = [seg("sys", T("System prompt", "系统提示"), system_text(items[0]))]
        if summaries:
            one = seg("sum", T(f"Summary · written by compaction {len(summaries)}", f"摘要 · 第 {len(summaries)} 次压缩写的"), summaries[-1][1]["summary"])
            segs.append(one)
        work = Work()
        for index, item in enumerate(items[: cutoff + 1]):
            if index < first or index == 0:
                continue
            if item["type"] == "question":
                label_q = T("The user's message · verbatim", "用户的消息 · 原话") if own_words else T("Task text written by the main agent", "主 agent 写的任务文本")
                segs.append(seg("user" if own_words else "ask", label_q, item["text"], clip=30000 if own_words else CLIP))
            elif item["type"] == "steer":
                segs.append(seg("user", T("The user's correction · verbatim", "用户的更正 · 原话"), item["text"]))
            elif item["type"] == "message":
                work.add(item["message"])
        one = work.seg(T("Kept after the summary, and new work", "摘要之后留下的和新做的") if summaries else T("Its own work", "自己的过程"))
        if one:
            segs.append(one)
        rows, used, total = self.rows(name), 0, None
        for index, item in enumerate(items):
            if item["type"] == "summary" or (item["type"] == "message" and item["message"].get("role") == "assistant"):
                if index > cutoff or used >= len(rows):
                    total = rows[min(used, len(rows) - 1)]["prompt"] if item["type"] != "summary" else total
                    if total is not None:
                        break
                used += 1
        if total is None:
            total = rows[min(used, len(rows)) - 1]["prompt"]
        gone = bool(summaries) and first > 1
        note = (T("The user's words are no longer in the context; only the summary's paraphrase of them is.", "用户的原话已经不在上下文里，只有摘要里的转述") if own_words
                else T("The task text is no longer in the context; only the summary's paraphrase of it is.", "任务文本已经不在上下文里，只有摘要里的转述")) if gone else ""
        return {"type": "ctx", "form": form, "who": label, "sub": sub, "segs": segs, "total": total, "limit": None, "summaries": len(summaries), "note": note}

    def cuts(self, name: str) -> list[float]:
        out, last = [], 0.0
        for item in self.files[name]:
            last = self.at(item) or last
            if item["type"] in ("summary", "compaction"):
                out.append(round(last, 1))
        return out

    def calls(self, name: str, t: float | None = None) -> int:
        return sum(b.get("type") == "toolCall" for item in self.files[name] if item["type"] == "message" and (t is None or (self.at(item) or 0) <= t)
                   for b in (item["message"].get("content") or []) if isinstance(b, dict))


def timeline(p: Process, sub: Process, s: Process, labels) -> dict:
    """The three processes on one time axis, for the strip at the top of the page."""
    rows = {"P": [], "SUB": [], "S": []}
    for wake in p.wakes:
        a, b = p.span("scheduler", wake)
        rows["P"].append({"lane": "scheduler", "kind": "wake", "a": round(a, 1), "b": round(b, 1), "label": wake})
    titles = p.titles()
    for thread in sorted(p.files):
        for node in sorted({r["node"] for r in p.rows(thread)}, key=lambda n: int(n[1:])):
            a, b = p.span(thread, node)
            rows["P"].append({"lane": thread, "kind": "node", "a": round(a, 1), "b": round(b, 1), "label": labels(titles.get(node, ""))})
        for at in p.cuts(thread):
            rows["P"].append({"lane": thread, "kind": "cut", "a": at, "b": at, "label": ""})
    for form, proc in (("SUB", sub), ("S", s)):
        for name in sorted(proc.files, key=lambda n: (n != "main", int(re.sub(r"\D", "", n) or 0))):
            if not proc.rows(name):
                continue
            a, b = proc.span(name)
            task = next((x.get("text", "") for x in proc.files[name] if x["type"] == "question"), "")
            rows[form].append({"lane": name, "kind": "node", "a": round(a, 1), "b": round(b, 1), "label": "" if name == "main" else labels(task[:160])})
            for at in proc.cuts(name):
                rows[form].append({"lane": name, "kind": "cut", "a": at, "b": at, "label": ""})
    return {"rows": rows, "end": {"P": round(p.end), "SUB": round(sub.end), "S": round(s.end)}}


def fact(form: str, big: "T | str", small: "T | str") -> dict:
    return {"form": form, "big": big, "small": small}


def step(t: float, title: T, desc: T, blocks: list, kind: str = "p", lanes=None, facts=None) -> dict:
    return {"t": round(t), "time": clock(t), "kind": kind, "title": title, "desc": desc, "blocks": blocks, "lanes": lanes or [], "facts": facts or []}


def k(n: int | None) -> str:
    return "?" if n is None else (str(n) if n < 1000 else f"{n / 1000:.1f}K")


# ---------------------------------------------------------------- SWE-bench Pro, five tasks in one message

SINGLE_LABEL = "Single"
FIRST = T("first request", "第一次请求")
MAIN = T("main agent", "主 agent")


def session_pro() -> dict:
    p, sub, s = Process("e-luna-pro6-n5-3-p-tog-r1"), Process("e-luna-pro6-n5-3-ssub-tog-r1"), Process("e-luna-pro6-n5-3-s-tog-r1")
    tasks = ["t1", "t2", "t3", "t4", "t5"]
    solved = {}
    for form, proc, job in (("P", p, "p"), ("SUB", sub, "ssub"), ("S", s, "s")):
        trials = json.loads((proc.dir / "trials.json").read_text(encoding="utf8"))
        solved[form] = [int(json.loads((JOBS / f"e-luna-pro6-n5-3-{job}-tog-r1" / trials[t] / "result.json").read_text(encoding="utf8"))["verifier_result"]["rewards"]["reward"] == 1.0) for t in tasks]
    t2sub = next(name for name, items in sub.files.items() if name != "main" and re.search(r"\bt2\b", next(x["text"] for x in items if x["type"] == "question")))
    sub_task = next(x["text"] for x in sub.files[t2sub] if x["type"] == "question")
    user = p.messages[0]["text"]
    b_start = p.thread("B", "#2", "start")
    sub_start = sub.single("SUB", t2sub, T("subagent (on t2)", "subagent（做 t2）"), FIRST, own_words=False, first=True)
    s_start = s.single("S", "main", SINGLE_LABEL, FIRST, first=True)
    b_end = p.thread("B", "#2", "end")
    d_before, d_after = p.thread("D", "#6", "before", 1), p.thread("D", "#6", "after", 1)
    cut_at = max(p.cuts("D")[0], p.span("D", "#6")[0])
    d_now = dict(d_after, sub=T("on #6, after the reduction", "正在做 #6，降级之后"))
    mounts = [(w, b.get("arguments")) for w, items in p.wakes.items() for item in items if item["type"] == "message" for b in (item["message"].get("content") or []) if isinstance(b, dict) and b.get("type") == "toolCall" and b.get("name") == "mount"]
    s_end = s.single("S", "main", SINGLE_LABEL, T(f"at the end · {clock(s.end)}", f"收工时 · {clock(s.end)}"))
    sub_end = sub.single("SUB", "main", MAIN, T(f"at the end · {clock(sub.end)}", f"收工时 · {clock(sub.end)}"))
    calls = lambda proc: T(f"whole session; {len(proc.usage)} model calls", f"全程；{len(proc.usage)} 次模型调用")
    right = T("solved", "做对")
    steps = [
        step(0, T("One user message gives 5 tasks; the scheduler wakes for the first time", "用户一条消息给了 5 道题，scheduler 第一次醒来"),
             T(f"u1 is one message of {len(user):,} characters: five SWE-bench Pro tasks on one repository, each with its own container. Every time the scheduler wakes it starts a new context: the system prompt, the log, the state table and, last, the event that woke it. The log so far holds only the opening of the scheduler's own node, which is u1 verbatim. The scheduler reads no code and runs no commands.",
               f"u1 是一条 {len(user):,} 个字符的消息：同一个仓库的五道 SWE-bench Pro 题，每题有自己的容器。scheduler 每次醒来都是新开的上下文：系统提示、日志、状态表，最后是叫醒它的事件。日志里这时只有它自己这个节点的开头，就是 u1 的原话。它自己不读代码、不跑命令。"),
             [p.scheduler("S1", False)], lanes=p.lanes(0)),
        step(15, T("S1 commits: one thread for each of the five tasks", "S1 提交：五道题各开一个 thread"),
             T(f"S1 took {len(p.rows('scheduler', 'S1'))} model calls: it wrote its intent and a plan of five items and sent five questions, each to a new thread. After the commit S1 is in the log, with u1 verbatim in that node. Thread B's context starts from this log, followed by the plan, the state table and its question, #2.",
               f"S1 用了 {len(p.rows('scheduler', 'S1'))} 次模型调用：写下打算和五条计划，派出五个问题，各开一个 thread。提交之后 S1 进日志，u1 的原话就在这个节点里。thread B 的上下文从这份日志开始，后面是计划、状态表和问它的 #2。"),
             [p.scheduler("S1", True), p.log("S1"), b_start], lanes=p.lanes(16)),
        step(21, T("Compare: what a new context starts from", "对比：一个新开的上下文从什么开始"),
             T(f"One task, t2: what each structure has in context at its first request. Thread B reads u1 verbatim in the log (all five task statements) and the one sentence the scheduler asked it. The subagent has only the {len(sub_task)} characters the main agent wrote for it. Single has u1 verbatim in its context and does all five tasks in that one context.",
               f"同一道题 t2，三种结构第一次请求时上下文里有什么。thread B 读到的是日志里 u1 的原话（五道题的题面都在）加 scheduler 问它的一句；subagent 只有主 agent 写给它的 {len(sub_task)} 个字符；Single 的上下文里是 u1 的原话，五道题之后都在这一个上下文里做。"),
             [{"type": "cmp", "cols": [b_start, sub_start, s_start]}], kind="cmp",
             facts=[fact("P", k(b_start["total"]), T("tokens in thread B's first request", "thread B 第一次请求的 token")),
                    fact("SUB", T(f"{len(sub_task)} chars", f"{len(sub_task)} 字符"), T("task text the subagent received", "subagent 拿到的任务文本")),
                    fact("S", k(s_start["total"]), T("tokens in Single's first request", "Single 第一次请求的 token"))]),
        step(p.span("scheduler", "S2")[1], T("C answers #3 first; S2 mounts before it judges", "C 先答完 #3；S2 先 mount 再判断"),
             T("An answer that arrives does not go straight into the log. When S2 wakes, #3 is still uncommitted. S2 first mounts #3 at level 2 (replies and tool calls, with each tool output replaced by one line) to see what was actually changed, and then accepts it. At the commit #3 and S2 enter the log together, in a fixed order: #3 first, then S2.",
               "回答到了并不直接进日志。S2 醒来时 #3 还是“未提交”，它先用 mount 读 #3 的第 2 级（回复和工具调用，工具输出换成一行占位），看了实际改了什么再接受。提交时 #3 和 S2 一起进日志，顺序固定：先 #3，后 S2。"),
             [p.scheduler("S2", True), p.log("S2")], lanes=p.lanes(p.span("scheduler", "S2")[0] + 1)),
        step(p.span("scheduler", "S4")[1], T("B answers #2: its work stays in its own context; only the question and the answer enter the log", "B 答完 #2：过程留在自己的上下文里，进日志的只有问和答"),
             T(f"Thread B took {len(p.rows('B', '#2'))} model calls on #2. Its work, {k(p.sizes('#2').get('level1'))} tokens at level 1, is all in its own context. What enters the log is level 3: the question, the interim replies and the answer, {k(p.sizes('#2').get('level3'))} tokens. This is what other threads read from then on; to see the work, they mount it.",
               f"thread B 做 #2 用了 {len(p.rows('B', '#2'))} 次模型调用，过程按第 1 级算 {k(p.sizes('#2').get('level1'))} token，都在它自己的上下文里。进日志的是第 3 级：问题、中间回复和回答，{k(p.sizes('#2').get('level3'))} token。别的 thread 之后读到的是这一份，要看过程就 mount。"),
             [b_end, p.log("S4")], lanes=p.lanes(p.span("scheduler", "S4")[1] + 0.2)),
        step(p.span("scheduler", "S6")[1], T("D's answer says tests still fail; S6 asks the same thread a follow-up question", "D 的回答里写着还有测试没过；S6 追问同一个 thread"),
             T("In its answer to #4, thread D reported that some tests still failed. S6 did not simply accept it: it mounted #4 and then sent #6 for D to go on fixing. D's context still holds all of its work on #4, followed by the new part of the log and question #6.",
               "thread D 答 #4 时自己报告还有测试失败。S6 没有接受了事：它 mount 了 #4，再发 #6 让 D 接着修。D 的上下文里 #4 的全部过程还在，后面接上新进日志的那一段和问题 #6。"),
             [p.scheduler("S6", True), p.thread("D", "#6", "start")], lanes=p.lanes(p.span("scheduler", "S6")[1] + 0.5)),
        step(cut_at, T("Thread D reaches the limit: code reduces it in tiers, and no model writes a summary", "thread D 到了上限：代码分层降级，不叫模型写摘要"),
             T(f"With question #6 and the new part of the log appended, D's context crossed the {k(d_before['limit'])} threshold (the window is 60k). The harness reduces it by code, tier 1: of the earlier nodes the thread worked on, the latest three go to level 2 (replies and tool calls stay, each tool output becomes one line) and older ones to level 3. Here #4 is the only earlier node, and it goes from {k(p.sizes('#4').get('level1'))} to {k(p.sizes('#4').get('level2'))}. There is no model call and no summary; the original can be mounted.",
               f"问题 #6 和新的一段日志接上去以后，D 的上下文过了 {k(d_before['limit'])} 的线（窗口 60k）。harness 用代码降级，第 1 档：做过的旧节点里最近三个降到第 2 级（回复和工具调用留着，工具输出各换成一行占位），更早的降到第 3 级。这里只有 #4 一个旧节点，它从 {k(p.sizes('#4').get('level1'))} 变成 {k(p.sizes('#4').get('level2'))}。没有模型调用，也没有摘要；要看原样可以 mount。"),
             [d_before, d_after], lanes=p.lanes(cut_at)),
        step(sub.end, T("Compare: by now the other two structures have finished", "对比：这时另外两种结构已经收工"),
             T(f"Single ended at {clock(s.end)}: {s.calls('main')} tool calls in one context, moving back and forth among the five tasks. +Subagent ended at {clock(sub.end)}. By now PolyAct has judged four tasks and is still following up on t4.",
               f"Single 在 {clock(s.end)} 结束：{s.calls('main')} 次工具调用在一个上下文里，五道题交替着做。+Subagent在 {clock(sub.end)} 结束。PolyAct 这时四道题已经判完，还在追 t4。"),
             [{"type": "cmp", "cols": [d_now, sub_end, s_end]}], kind="cmp",
             facts=[fact("P", clock(p.end), calls(p)), fact("SUB", clock(sub.end), calls(sub)), fact("S", clock(s.end), calls(s))]),
        step(p.end, T("S8 replies to the user", "S8 回复用户"),
             T(f"D then did #7 and answered that the four remaining failures come from the test's own count of warnings. S8 accepted that and replied to the user with the results of the five tasks; t4 was not solved in the end. Over the session the scheduler woke {len(p.wakes)} times and mounted {len(mounts)} times; its own context was at most {k(max(r['prompt'] for r in p.rows('scheduler')))} tokens.",
               f"D 又做了 #7，回答说剩下的四个失败来自测试自己对警告的计数。S8 接受了，把五道题的结果回复给用户；t4 最后没有判对。全程 scheduler 醒了 {len(p.wakes)} 次，mount 了 {len(mounts)} 次；它自己的上下文最大 {k(max(r['prompt'] for r in p.rows('scheduler')))} token。"),
             [p.scheduler("S8", True), p.log("S8")], lanes=p.lanes(p.end - 1)),
        step(p.end, T("Compare: grading", "对比：判分"),
             T("Each task is graded by SWE-bench Pro's own tests. None of the three structures solved t4: PolyAct asked two follow-up questions about it and spent most of the session there. Only PolyAct solved t2. This session was chosen, not drawn; the numbers over all sessions are in Table 1 of the paper.",
               "每道题按 SWE-bench Pro 自己的测试判。t4 三种结构都没做对：PolyAct 为它追问了两次，全程的大半时间花在这里。t2 只有 PolyAct 做对。这一场是挑出来的，不是抽出来的；全部会话的数在论文表 1。"),
             [{"type": "results"}], kind="cmp",
             facts=[fact("P", f"{sum(solved['P'])} / 5", right), fact("SUB", f"{sum(solved['SUB'])} / 5", right), fact("S", f"{sum(solved['S'])} / 5", right)]),
    ]
    return {"id": "pro", "name": T("Five independent tasks", "五道独立的题"),
            "sub": T("SWE-bench Pro · 5 tasks in one message · GPT-6 Luna · 60k window", "SWE-bench Pro · 一条消息给 5 题 · GPT-6 Luna · 窗口 60k"),
            "users": [{"id": "u1", "at": 0, "t": TEXTS.add(user, 30000)}],
            "timeline": timeline(p, sub, s, lambda text: " ".join(dict.fromkeys(re.findall(r"\bt\d\b", text)))), "results": {"tasks": tasks, **solved}, "steps": steps,
            "note": T("the three jobs of e-luna-pro6-n5-3", "e-luna-pro6-n5-3 的三个 job")}


# ---------------------------------------------------------------- ten tasks with dependencies


def session_dep() -> dict:
    p, sub, s = Process("e-sol-dep-sftpgo-p-r1"), Process("e-sol-dep-sftpgo-ssub-r1"), Process("e-sol-dep-sftpgo-s-r1")
    tasks = [f"q{i}" for i in range(1, 11)]
    solved = {}
    for form, name in (("P", "p"), ("SUB", "ssub"), ("S", "s")):
        text = (RUNS / "dep-judge" / "e1" / f"e-sol-dep-sftpgo-{name}-r1.txt").read_text(encoding="utf8")
        reward = {m.group(1): float(m.group(2)) for m in re.finditer(r"(?m)^(q\d+): reward ([\d.]+)", text)}
        solved[form] = [int(reward[q] == 1.0) for q in tasks]
    user, fix = p.messages[0]["text"], p.messages[1]["text"]
    fix_at = p.messages[1]["afterSeconds"]
    a_start = p.thread("A", "#1", "start")
    sub1 = next(x["text"] for x in sub.files["sub1"] if x["type"] == "question")
    sub_start = sub.single("SUB", "sub1", T("subagent 1 (on q1, q2, q3, q5)", "subagent 1（做 q1、q2、q3、q5）"), FIRST, own_words=False, first=True)
    s_start = s.single("S", "main", SINGLE_LABEL, FIRST, first=True)
    c_fix = p.thread("C", "#5", "start")
    fix_p = p.span("scheduler", "S3")[1]
    steer_sub = next(sub.at(item) for i, item in enumerate(sub.files["main"]) if item["type"] == "message" and i > next(j for j, x in enumerate(sub.files["main"]) if x["type"] == "steer"))
    fix_sub = min((name for name, items in sub.files.items() if name != "main" and sub.span(name)[0] >= steer_sub and re.search(r"correction", next(x["text"] for x in items if x["type"] == "question"), re.I)), key=lambda name: sub.span(name)[0])
    fix_sub_at = sub.span(fix_sub)[0]
    steer_s = next(s.at(item) for i, item in enumerate(s.files["main"]) if item["type"] == "message" and i > next(j for j, x in enumerate(s.files["main"]) if x["type"] == "steer"))
    g_cut = p.cuts("G")[0]
    g_before, g_after = p.thread("G", "#11", "before", 1), p.thread("G", "#11", "after", 1)
    s_cuts = s.cuts("main")
    wrote = next(s.at(item) for item in s.files["main"] if item["type"] == "message" and "/logs/agent/answers/q1.txt" in json.dumps(item["message"].get("content")) and any(isinstance(b, dict) and b.get("name") == "write" for b in item["message"].get("content") or []))
    s_full = s.single("S", "main", SINGLE_LABEL, T(f"as it starts writing the answer files · {clock(wrote)}", f"开始写答案文件时 · {clock(wrote)}"), t=wrote)
    sub_cuts = sum(len(sub.cuts(name)) for name in sub.files)
    packed = next(name for name in sorted(sub.files) if sub.cuts(name))
    sub_late = sub.single("SUB", packed, T(f"subagent ({packed})", f"subagent（{packed}）"), T(f"after a compaction · {clock(sub.cuts(packed)[0])}", f"压缩之后 · {clock(sub.cuts(packed)[0])}"), t=sub.cuts(packed)[0], own_words=False)
    sub_fix = sub.single("SUB", fix_sub, T("new subagent (fixing q6)", "新的 subagent（改 q6）"), FIRST, own_words=False, first=True)
    s_fix = s.single("S", "main", SINGLE_LABEL, T("as it reads the correction", "读到更正时"), t=steer_s)
    secs = lambda n: T(f"{round(n)} s", f"{round(n)} 秒")
    before_write = len([c for c in s_cuts if c <= wrote])
    right = lambda proc: T(f"solved · whole session {clock(proc.end)}", f"做对 · 全程 {clock(proc.end)}")
    steps = [
        step(0, T("One user message gives 10 tasks, and later tasks need the results of earlier ones", "用户一条消息给了 10 道题，后面的题要用前面的结果"),
             T(f"u1 has {len(user):,} characters: ten tasks to be done in one container, in several chains. For example q2, q3 and q5 continue on the instance that q1 sets up, q7 and q8 continue on q6's database, and q10 may use only what the first nine tasks found. As the scheduler wakes, its context holds the system prompt, the log and the event that woke it; the log so far holds only the opening of the scheduler's own node, which is u1 verbatim.",
               f"u1 有 {len(user):,} 个字符：十道题在同一个容器里做，分成几条链，比如 q2、q3、q5 接着 q1 搭起来的那个实例做，q7、q8 接着 q6 的数据库做，q10 只许用前九题的发现。scheduler 醒来时上下文里是系统提示、日志和叫醒它的事件；日志里这时只有它自己这个节点的开头，就是 u1 的原话。"),
             [p.scheduler("S1", False)], lanes=p.lanes(0)),
        step(p.span("scheduler", "S1")[1], T("S1 commits: the chains in order, one thread for each of four chains", "S1 提交：按链排先后，四条链各开一个 thread"),
             T("S1 did not send all ten tasks at once. The intent it wrote: instances that do not touch each other run in parallel, and tasks on the same instance run in order, so that later tasks can use the users, backups and databases that earlier ones leave behind. The plan has five items. It first sends four questions (q1, q4, q6, q9), and each question names the directory and port its thread is to use.",
               "S1 没有把十道题一次全派出去。它写的打算是：互不相干的实例并行，同一个实例上的题按顺序做，好让后面的题用上前面留下的用户、备份和数据库。计划五条，先派四个问题（q1、q4、q6、q9），每个问题里写明这个 thread 用哪个目录和端口。"),
             [p.scheduler("S1", True), p.log("S1"), a_start], lanes=p.lanes(p.span("scheduler", "S1")[1] + 0.5)),
        step(p.span("scheduler", "S1")[1] + 5, T("Compare: what a new context starts from", "对比：一个新开的上下文从什么开始"),
             T(f"Thread A starts from the log, which holds u1 verbatim, so it can read all ten task statements. Subagent 1 gets the {len(sub1)} characters the main agent wrote. They include the sentence “Full user instructions apply (read conversation user questions)”, but the user's message is not in the subagent's context. Single does all ten tasks in one context.",
               f"thread A 从日志开始，u1 的原话在里面，十道题的题面它都读得到。subagent 1 拿到的是主 agent 写的 {len(sub1)} 个字符，里面有一句 “Full user instructions apply (read conversation user questions)”，可是它的上下文里没有用户的消息。Single 把十道题放在一个上下文里做。"),
             [{"type": "cmp", "cols": [a_start, sub_start, s_start]}], kind="cmp",
             facts=[fact("P", k(a_start["total"]), T("tokens in thread A's first request", "thread A 第一次请求的 token")),
                    fact("SUB", T(f"{len(sub1)} chars", f"{len(sub1)} 字符"), T("task text subagent 1 received", "subagent 1 拿到的任务文本")),
                    fact("S", k(s_start["total"]), T("tokens in Single's first request", "Single 第一次请求的 token"))]),
        step(fix_at, T(f"{clock(fix_at)} The user corrects q6: the scheduler wakes at once, and no thread has to stop", f"{clock(fix_at)} 用户更正 q6：scheduler 马上醒来，thread 不用停"),
             T("u2 says that the permissions in the row for the old database in q6 were wrong. All four threads are working at this moment, and thread C is on q6. The scheduler does no work itself, so it can take a new message at any time: S2 wakes and writes its intent, that q6's experiment is to be redone with the corrected permissions before q7 goes ahead. u2 enters the log verbatim with S2.",
               "u2 说 q6 里旧数据库那一行的权限写错了。这时四个 thread 都在干活，thread C 正在做 q6。scheduler 不干活，所以随时能接新消息：S2 醒来，写下打算：q6 的实验要按更正的权限重做，做完再往下做 q7。u2 的原话随 S2 进日志。"),
             [p.scheduler("S2", True), p.log("S2")], lanes=p.lanes(fix_at + 1)),
        step(fix_p, T("C hands in #3, done under the old condition; S3 judges it and has the same thread redo it", "C 交了按旧条件做的 #3；S3 判断后让同一个 thread 改"),
             T(f"C handed in #3 three seconds after the correction arrived, still under the old condition. S3's judgement: the migration behaviour was tested, but with the wrong permissions, and that has to be fixed before q7. It sends #5 to the same thread C. C's context still holds all of its work on q6 at level 1, followed by the part of the log that carries u2 verbatim. {round(fix_p - fix_at)} seconds after the correction arrived, the fix is under way.",
               f"C 在更正到达 3 秒后交了 #3，用的还是旧条件。S3 判断：迁移的行为测到了，但权限用错了，要改完才能做 q7。它把 #5 发给同一个 thread C：C 的上下文里 q6 的全部过程还是第 1 级，后面接上带着 u2 原话的那段日志。更正到达后 {round(fix_p - fix_at)} 秒，改的工作开始。"),
             [p.scheduler("S3", True), c_fix], lanes=p.lanes(fix_p + 0.5)),
        step(fix_sub_at, T("Compare: one correction, and when and by whom each structure takes it up", "对比：同一条更正，三种结构各在什么时候、由谁接住"),
             T(f"PolyAct: after {round(fix_p - fix_at)} seconds, the thread that did q6 goes on to fix it with its own work in context. Single: the correction goes straight into its only context, and it reads it {round(steer_s - fix_at)} seconds later. +Subagent: the main agent is waiting for three subagents to return, reads the correction only after {round(steer_sub - fix_at)} seconds, and then paraphrases it for a new subagent, which never worked on q6.",
               f"PolyAct：{round(fix_p - fix_at)} 秒后，做过 q6 的那个 thread 带着自己的过程接着改。Single：更正直接进它唯一的上下文，{round(steer_s - fix_at)} 秒后它就读到了。+Subagent：主 agent 正等着三个 subagent 交回，{round(steer_sub - fix_at)} 秒后才读到更正，再把它转述给一个新的 subagent，这个 subagent 没有做过 q6。"),
             [{"type": "cmp", "cols": [c_fix, sub_fix, s_fix]}], kind="cmp",
             facts=[fact("P", secs(fix_p - fix_at), T("after the correction arrived, the fix starts", "更正到达后，改的工作开始")),
                    fact("SUB", secs(fix_sub_at - fix_at), T("after the correction arrived, the new subagent starts", "更正到达后，新的 subagent 开始")),
                    fact("S", secs(steer_s - fix_at), T("after the correction arrived, the agent reads it", "更正到达后，agent 读到"))]),
        step(p.span("scheduler", "S4")[1], T("S4: q2 stays in thread A, which did q1; A's finding is steered to the other three", "S4：q2 留在做过 q1 的 thread A；顺手把 A 的发现 steer 给另外三个"),
             T("q2 continues on q1's instance and users, so S4 sends it to thread A, whose own work on q1 is still in its context. A's answer mentions a new log file in the repository directory, and S4 steers B, C and D, which are still working, not to write there. A steer is one message inserted into a running thread; it does not interrupt what the thread is doing.",
               "q2 要接着 q1 的实例和用户做，S4 把它发给 thread A：A 自己做 q1 的过程还在上下文里。A 的回答里提到仓库目录下多了一个日志文件，S4 用 steer 提醒还在干活的 B、C、D 别往那里写。steer 是插进正在跑的 thread 的一句话，不打断它手上的事。"),
             [p.scheduler("S4", True), p.thread("A", "#6", "start")], lanes=p.lanes(p.span("scheduler", "S4")[1] + 0.5)),
        step(p.span("scheduler", "S8")[1], T("q3 moves to a new thread E: the log and the container carry the dependency", "q3 换到新 thread E：依赖靠日志和容器带过去"),
             T(f"q3 also continues on q1 and q2, but thread A's context is already at {k(p.rows('A', '#6')[-1]['prompt'])}, not far from the limit. S8 states this reason and gives q3 to a new thread E, naming in the question the instance, the users and the backup file to use. E did neither of the earlier tasks: it reads the answers of #1 and #6 in the log, and everything in the container is still there. This is a dependency across a change of thread.",
               f"q3 也要接着 q1、q2 做，但 thread A 的上下文已经到 {k(p.rows('A', '#6')[-1]['prompt'])}，离上限不远。S8 写明了原因，把 q3 交给新开的 E，问题里点出要用的实例、用户和备份文件。E 没做过前两题：它从日志里读到 #1、#6 的回答，容器里的东西都还在。这是换 thread 的一种依赖。"),
             [p.scheduler("S8", True), p.thread("E", "#8", "start")], lanes=p.lanes(p.span("scheduler", "S8")[1] + 0.5)),
        step(p.span("scheduler", "S10")[1], T("q8 goes to a new thread F; q5 stays in E", "q8 开新 thread F，q5 留在 E"),
             T("The last links of two chains. q8 continues on the database of q6 and q7 and goes to a new thread F, so that it does not hold up the chain that is testing sessions. q5 continues on q3 and stays in E: E's context holds its work on q3 at level 1, with the newly logged answers after it.",
               "两条链的最后一段。q8 接着 q6、q7 的数据库做，交给新开的 F，这样不占着正在测会话的那条链。q5 接着 q3 做，留在 E：E 的上下文里 q3 的过程是第 1 级，新进日志的回答接在后面。"),
             [p.log("S10"), p.thread("E", "#10", "start")], lanes=p.lanes(p.span("scheduler", "S10")[1] + 0.5)),
        step(g_cut, T("q10 may use only what the first nine tasks found; thread G fills up and is reduced to level 2", "q10 只许用前九题的发现；thread G 读满了，降到第 2 级"),
             T(f"S12 gives q10 to a new thread G and tells it to read only the stored answers of the first nine tasks. While reading, G reaches {k(g_before['total'])}, over the {k(g_before['limit'])} threshold. It has no earlier node to reduce, so the harness goes to tier 2: the node G is working on is reduced to level 2, with each tool output replaced by one line; the outputs themselves are in files and can be read again. After the reduction the context is about {k(g_after['total'])}, with no model call.",
               f"S12 把 q10 交给新开的 G，要它只读前九题存下的答案。G 读着读着到了 {k(g_before['total'])}，过了 {k(g_before['limit'])} 的线。它没有旧节点可降，harness 走第 2 档：把它正在做的这个节点降到第 2 级，工具输出各换成一行占位，输出本身在文件里，要用可以再读。降完约 {k(g_after['total'])}，没有模型调用。"),
             [g_before, g_after], lanes=p.lanes(g_cut)),
        step(wrote, T("Compare: what is left once a context is full", "对比：上下文满了以后还剩什么"),
             T(f"Single compacted {len(s_cuts)} times in this session, first at {clock(s_cuts[0])}. It started to write the answer files only at {clock(wrote)}, after {count(before_write, 'compaction')}: its context holds a summary written by the model and the latest stretch of work, and u1 itself is gone. In the session of +Subagent the main agent never compacted; the subagents' contexts compacted {sub_cuts} times in all, and the middle column shows one of them. PolyAct's reduction is done by code, and questions and answers stay as they were.",
               f"Single 这场压缩了 {len(s_cuts)} 次，第一次在 {clock(s_cuts[0])}。它到 {clock(wrote)} 才开始写答案文件，这时已经压缩过 {before_write} 次：上下文里是模型写的摘要和最近的一段工作，u1 的原话不在了。+Subagent的那一场，主 agent 没有压缩过，subagent 的上下文一共压缩了 {sub_cuts} 次，中间一栏是其中一个。PolyAct 的降级是代码做的，问和答原样留着。"),
             [{"type": "cmp", "cols": [g_after, sub_late, s_full]}], kind="cmp",
             facts=[fact("P", T("1", "1 次"), T("tiered reduction, in thread G; no summary", "分层降级，thread G；没有摘要")),
                    fact("SUB", T(f"{sub_cuts}", f"{sub_cuts} 次"), T("compactions, all in subagents' contexts", "压缩，都在 subagent 的上下文里")),
                    fact("S", T(f"{len(s_cuts)}", f"{len(s_cuts)} 次"), T("compactions, in one context", "压缩，一个上下文"))]),
        step(p.end, T("S13 replies to the user", "S13 回复用户"),
             T(f"q10 is answered, and S13 replies to the user with the results of the ten tasks. Over the session the scheduler woke {len(p.wakes)} times and opened {len(p.files)} threads; its own context was at most {k(max(r['prompt'] for r in p.rows('scheduler')))} tokens. The log ends with {len(p.log('S13')['segs'])} nodes, {k(p.log('S13')['total'])} tokens in all at level 3.",
               f"q10 答完，S13 把十道题的结果回复给用户。全程 scheduler 醒了 {len(p.wakes)} 次，开了 {len(p.files)} 个 thread，它自己的上下文最大 {k(max(r['prompt'] for r in p.rows('scheduler')))} token。日志最后有 {len(p.log('S13')['segs'])} 个节点，按第 3 级共 {k(p.log('S13')['total'])} token。"),
             [p.scheduler("S13", True), p.log("S13")], lanes=p.lanes(p.end - 1)),
        step(p.end, T("Compare: grading", "对比：判分"),
             T("Each task is graded by the QnA judge against its rubric items, and counts as solved only if every item passes. None of the three structures solved q5. Of the seven sessions with dependencies, this is the one in which PolyAct and Single differ most; it was chosen. The numbers for all seven are in Table 2 of the paper.",
               "每道题由 QnA 的评委照评分项判，全部通过才算对。q5 三种结构都没做对。这一场是七场有依赖关系的会话里 PolyAct 和 Single 差得最多的一场，是挑出来的；七场的数在论文表 2。"),
             [{"type": "results"}], kind="cmp",
             facts=[fact("P", f"{sum(solved['P'])} / 10", right(p)), fact("SUB", f"{sum(solved['SUB'])} / 10", right(sub)), fact("S", f"{sum(solved['S'])} / 10", right(s))]),
    ]
    return {"id": "dep", "name": T("Ten tasks with dependencies", "十道有依赖的题"),
            "sub": T(f"A session with dependencies that we wrote (sftpgo) · 10 tasks in one message, one corrected by the user at {clock(fix_at)} · GPT-6.1 Sol · 60k window",
                     f"我们写的有依赖的会话（sftpgo）· 一条消息给 10 题，{clock(fix_at)} 用户更正一题 · GPT-6.1 Sol · 窗口 60k"),
            "users": [{"id": "u1", "at": 0, "t": TEXTS.add(user, 30000)}, {"id": "u2", "at": fix_at, "t": TEXTS.add(fix)}],
            "timeline": timeline(p, sub, s, lambda text: " ".join(dict.fromkeys(re.findall(r"\bq\d{1,2}\b", text.split(":")[0] if ":" in text[:12] else text)))),
            "results": {"tasks": tasks, **solved}, "steps": steps,
            "note": T("the three jobs of e-sol-dep-sftpgo, graded in dep-judge/e1", "e-sol-dep-sftpgo 的三个 job，判分在 dep-judge/e1")}


def private_directory(path: Path) -> Path:
    directory = path.expanduser().resolve()
    if directory.is_relative_to(ROOT):
        raise ValueError("Choose a private output directory outside this checkout.")
    if any((parent / ".git").exists() for parent in (directory, *directory.parents)):
        raise ValueError("Keep private replays outside Git repositories.")
    return directory


def main() -> None:
    global RUNS, JOBS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, help="Directory of private records")
    parser.add_argument("--output-dir", required=True, type=Path,
                        help="Private directory outside the checkout. Never deploy its contents.")
    args = parser.parse_args()
    try:
        directory = private_directory(args.output_dir)
        directory.mkdir(mode=0o700, exist_ok=True)
        directory = private_directory(directory)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    out = directory / "private-replay.html"
    if out.exists() or out.is_symlink():
        parser.error("Private replay already exists. Choose a fresh directory.")
    RUNS = args.runs.resolve()
    JOBS = RUNS / "jobs"
    data = {"sessions": [session_dep(), session_pro()], "texts": TEXTS.by_key}  # the page opens on the first session
    template = (ROOT / "harbor" / "stepper_template.html").read_text(encoding="utf8")
    used = set()

    def trim(value) -> None:
        """Drop what only this script needed, and note which texts the page still points to."""
        if isinstance(value, dict):
            for key in ("t2", "l2", "level2", "node", "summaries"):
                value.pop(key, None)
            if isinstance(value.get("t"), str):
                used.add(value["t"])
            for item in value.values():
                trim(item)
        elif isinstance(value, list):
            for item in value:
                trim(item)

    def both(value: T):
        """A text as the page reads it: one string when the two languages agree."""
        return value.en if value.en == value.zh else {"en": value.en, "zh": value.zh}

    trim(data["sessions"])
    data["texts"] = {key: text for key, text in TEXTS.by_key.items() if key in used}
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=both).replace("</", "<\\/")
    with open(out, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
        stream.write(template.replace("/*DATA*/null", payload).encode("utf8"))
    print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB; {len(data['texts'])} texts)")
    for session in data["sessions"]:
        print(session["id"], [(st["time"], st["kind"], st["title"].en[:32]) for st in session["steps"]])


if __name__ == "__main__":
    main()
