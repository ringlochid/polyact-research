"""Of the task content in a worker request, the share that belongs to the user's task being worked on.

A task is one of the user's tasks (one user message in a session whose tasks arrive one by one), not a question the
scheduler writes. Left out of both sides: the system prompt and tool definitions, the plan, and (in the main column)
the state table. Counted as the current task: the user's message for it, every question and all work on it that is in
the context (this thread's earlier nodes on the same task, other threads' answers on it in the log, the scheduler's
entries about it), and what a compaction leaves of it. Counted as other tasks: the same things for any other task.

Token amounts: the request size is the provider's count (input + cacheRead). Parts are estimated from characters at 4
per token and scaled so that at the first call of a node they add up to the request; S after a compaction inside a
task is estimated at 4 (summaries) and 3 (messages) characters per token. Reads existing records only."""
import glob
import json
import os
import re
import statistics
import sys
from collections import Counter

JOBS = sys.argv[1]
PROSE, DENSE = 4.0, 3.0


def read(path):
    out = []
    with open(path, encoding="utf8", errors="replace") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def chars(item):
    t = item["type"]
    if t in ("question", "steer", "delivered"):
        return len(item.get("text", ""))
    if t != "message":
        return 0
    content = item["message"].get("content")
    if isinstance(content, str):
        return len(content)
    n = 0
    for block in content or []:
        kind = block.get("type")
        if kind == "text":
            n += len(block.get("text", ""))
        elif kind == "toolCall":
            n += len(json.dumps(block.get("arguments"))) + len(block.get("name", ""))
    return n


def prompt_of(item):
    usage = item["message"].get("usage") or {}
    return (usage.get("input") or 0) + (usage.get("cacheRead") or 0)


def is_call(item):
    return item["type"] == "message" and item["message"].get("role") == "assistant" and prompt_of(item) > 0


# ---------------------------------------------------------------- S and S+sub's main context: one task per node
def single_context(items, fixed):
    rows = []
    node = None
    q_chars = 0
    pending = False
    other = 0.0
    prev_first_kept = 1
    h_other = h_cur = 0.0
    for idx, item in enumerate(items):
        t = item["type"]
        if t == "question":
            node, q_chars, pending = item.get("node"), len(item.get("text", "")), True
            h_other, h_cur = h_other + h_cur, 0.0
        elif t == "summary" and node is not None:
            text = item["summary"]
            first_kept = item.get("firstKept", idx)
            marker = text.find("**Turn Context (split turn):**")
            history = text[:marker] if marker >= 0 else text
            raw = [items[j] for j in range(prev_first_kept, min(first_kept, idx)) if items[j]["type"] in ("message", "question")]
            raw_other = sum(chars(x) for x in raw if x.get("node") != node)
            raw_cur = sum(chars(x) for x in raw if x.get("node") == node)
            h_other += raw_other
            if marker < 0:
                h_cur += raw_cur
            frac = h_other / (h_other + h_cur) if h_other + h_cur else 0.0
            if marker >= 0:
                h_cur += raw_cur
            kept_other = sum(chars(items[j]) for j in range(first_kept, idx) if items[j]["type"] in ("message", "question") and items[j].get("node") != node)
            other = len(history) * frac / PROSE + kept_other / DENSE
            prev_first_kept = first_kept
            pending = False
        elif is_call(item) and item.get("node") == node:
            prompt = prompt_of(item)
            first = pending
            if pending:
                other = max(0.0, prompt - fixed - q_chars / PROSE)
                pending = False
            room = max(0.0, prompt - fixed)
            o = min(other, room)
            rows.append({"cur": room - o, "other": o, "table": 0.0, "plan": 0.0, "fixed": min(fixed, prompt), "first": first, "prompt": prompt})
    return rows


def fixed_single(items):
    q = next((x for x in items if x["type"] == "question"), None)
    call = next((x for x in items if is_call(x)), None)
    if not q or not call:
        return 0.0
    return max(0.0, prompt_of(call) - len(q.get("text", "")) / PROSE)


# ---------------------------------------------------------------- P: threads, tasks by the user's message
TASK = re.compile(r"\b[tu](\d+)\b")
ENTRY = re.compile(r"(?m)^\[(S\d+|#\d+) [^\]\n]{0,120}\]\s*$")


def node_tasks(process):
    """Node id -> the user's task its question names (the first one named)."""
    out = {}
    for r in read(os.path.join(process, "nodes.jsonl")):
        if r.get("type") == "send" and r.get("delivery") == "question":
            m = TASK.search(r.get("text", "") + " " + r.get("title", ""))
            if m:
                out[r["node"]] = m.group(1)
    return out


def log_by_task(text, tasks):
    """Characters of the delivered log by the user's task each entry is about (None: not attributable)."""
    out = Counter()
    marks = list(ENTRY.finditer(text))
    for i, m in enumerate(marks):
        body = text[m.start(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        head = m.group(1)
        if head.startswith("#"):
            task = tasks.get(head)
        else:
            wrote = re.search(r"The user wrote \(u(\d+)\)", body)
            if wrote:
                task = wrote.group(1)
            else:
                named = [t for t in TASK.findall(body)] + [tasks[n] for n in re.findall(r"#\d+", body) if n in tasks]
                task = Counter(named).most_common(1)[0][0] if named else None
        out[task] += len(body)
    if marks:
        out[None] += marks[0].start()
    else:
        out[None] += len(text)
    return out


def thread_context(items, fixed, tasks):
    rows = []
    node = None
    task = None
    pending = False
    log_text = ""
    plan_chars = table_chars = 0
    earlier = []  # [task, tokens as they stand, tokens at question-and-answer level]
    other = plan = table = 0.0
    scale = 1.0
    q_chars = 0
    first_prompt = last_prompt = 0
    for item in items:
        t = item["type"]
        if t == "delivered":
            kind = item.get("kind")
            n = len(item.get("text", ""))
            if kind == "log":
                log_text += "\n" + item.get("text", "")
            elif kind == "plan":
                plan_chars += n
                if not pending and node is not None:
                    plan += n / PROSE
            else:
                table_chars += n
                if not pending and node is not None:
                    table += n / PROSE
        elif t == "question":
            node = item.get("node")
            task = tasks.get(node) or (TASK.search(item.get("text", "")) or [None, None])[1]
            q_chars = len(item.get("text", ""))
            pending = True
        elif t == "compaction" and node is not None and not pending:
            by = log_by_task(log_text, tasks)
            other = scale * sum(v for k, v in by.items() if k != task) / PROSE + sum(e[2] for e in earlier if e[0] != task)
            for e in earlier:
                e[1] = e[2]
        elif t == "end":
            answer = (item.get("outcome") or {}).get("answer") or ""
            earlier.append([task, max(0.0, last_prompt - first_prompt) + q_chars / PROSE, (q_chars + len(answer)) / PROSE])
        elif is_call(item) and item.get("node") == node:
            prompt = prompt_of(item)
            first = pending
            if pending:
                by = log_by_task(log_text, tasks)
                log_own = sum(v for k, v in by.items() if k == task and k is not None) / PROSE
                log_other = sum(v for k, v in by.items() if k != task or k is None) / PROSE
                e_same = sum(e[1] for e in earlier if e[0] == task and task is not None)
                e_other = sum(e[1] for e in earlier if not (e[0] == task and task is not None))
                est = log_own + log_other + e_same + e_other + (plan_chars + table_chars + q_chars) / PROSE
                scale = max(0.0, prompt - fixed) / est if est else 1.0
                other = scale * (log_other + e_other)
                plan = scale * plan_chars / PROSE
                table = scale * table_chars / PROSE
                first_prompt = prompt
                pending = False
            last_prompt = prompt
            room = max(0.0, prompt - fixed)
            p_, t_ = min(plan, room), 0.0
            t_ = min(table, room - p_)
            o = min(other, room - p_ - t_)
            rows.append({"cur": room - p_ - t_ - o, "other": o, "table": t_, "plan": p_, "fixed": min(fixed, prompt), "first": first, "prompt": prompt})
    return rows


def fixed_thread(threads):
    estimates = []
    for items in threads:
        delivered = 0
        q = 0
        for item in items:
            if item["type"] == "delivered":
                delivered += len(item.get("text", ""))
            elif item["type"] == "question":
                q = len(item.get("text", ""))
            elif is_call(item):
                estimates.append(prompt_of(item) - (delivered + q) / PROSE)
                break
    return max(0.0, statistics.median(estimates)) if estimates else 0.0


def job_rows(job):
    process = os.path.join(JOBS, job, "session", "process")
    threads = {os.path.basename(p)[:-6]: read(p) for p in glob.glob(os.path.join(process, "threads", "*.jsonl"))}
    form = "ssub" if "-ssub-" in job else ("p" if "-p-" in job else "s")
    rows = []
    info = Counter()
    if form == "p":
        fixed = fixed_thread(list(threads.values()))
        tasks = node_tasks(process)
        for items in threads.values():
            rows += thread_context(items, fixed, tasks)
            seen = []
            for item in items:
                if item["type"] == "question":
                    t = tasks.get(item.get("node"))
                    if seen:
                        info["later node, same task" if t in seen else "later node, another task"] += 1
                    seen.append(t)
    else:
        rows += single_context(threads["main"], fixed_single(threads["main"]))
        for name, items in threads.items():
            if name != "main":
                f = fixed_single(items)
                rows += [{"cur": max(0.0, prompt_of(x) - f), "other": 0.0, "table": 0.0, "plan": 0.0, "fixed": min(f, prompt_of(x)), "first": False, "prompt": prompt_of(x)}
                         for x in items if is_call(x)]
    return form, rows, info


def cell_of(job):
    m = re.match(r"e-(sol-qna|luna-pro)\d+(?:-(n\d+)-\d+)?-", job)
    return m.group(1) + (" " + m.group(2) if m.group(2) else "")


cells = {}
reuse = {}
for job in sorted(os.listdir(JOBS)):
    if not re.match(r"e-(sol-qna\d+|luna-pro\d+-n(20|40)-\d+)-(p|s|ssub)-sep-r1$", job):
        continue
    form, rows, info = job_rows(job)
    key = (cell_of(job), form)
    cells.setdefault(key, []).extend(rows)
    reuse.setdefault(key, Counter()).update(info)

print("cell           form  calls | current / (current + other tasks) | same, state table counted as other | median call | at a task's first call: current, other (median tokens) | left out: fixed, plan, table (share of request)")
for (cell, form), rows in sorted(cells.items()):
    cur = sum(r["cur"] for r in rows)
    other = sum(r["other"] for r in rows)
    table = sum(r["table"] for r in rows)
    plan = sum(r["plan"] for r in rows)
    fixed = sum(r["fixed"] for r in rows)
    prompt = sum(r["prompt"] for r in rows)
    per_call = [r["cur"] / (r["cur"] + r["other"]) for r in rows if r["cur"] + r["other"] > 0]
    firsts = [r for r in rows if r["first"]]
    print(f"{cell:13}  {form:4}  {len(rows):5} | {cur / (cur + other):6.1%} | {cur / (cur + other + table):6.1%} | {statistics.median(per_call):6.1%} |"
          f" {statistics.median(r['cur'] for r in firsts):7.0f} {statistics.median(r['other'] for r in firsts):7.0f} (n={len(firsts)}) |"
          f" {fixed / prompt:5.1%} {plan / prompt:5.1%} {table / prompt:5.1%}   {dict(reuse[(cell, form)])}")
