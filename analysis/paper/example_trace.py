"""Print, for one Pro session, what the example figure needs: the user's message around one task, and a compact trace
of each form (tool calls by task container, texts, the scheduler's questions and the threads' answers).
Usage: python example_trace.py <polyact-runs> <session> <task id, e.g. t2> <part: msg|s|ssub|p>"""
import json
import os
import sys

RUNS, SESSION, TASK, PART = sys.argv[1:5]
JOBS = os.path.join(RUNS, "jobs")


def read(path):
    out = []
    for line in open(path, encoding="utf8", errors="replace"):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def short(text, n=300):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n] + " ..."


def trace(path, limit=10 ** 9):
    t0 = None
    for item in read(path)[:limit]:
        kind = item.get("type")
        if kind == "message":
            m = item["message"]
            ts = m.get("timestamp")
            if ts and t0 is None:
                t0 = ts
            at = f"{(ts - t0) / 1000:6.0f}s" if ts and t0 else "       "
            role = m.get("role")
            content = m.get("content")
            if isinstance(content, str):
                print(at, role, "TEXT", short(content, 500))
                continue
            for block in content or []:
                if block.get("type") == "text" and role != "toolResult":
                    print(at, role, "TEXT", short(block.get("text", ""), 500))
                elif block.get("type") == "toolCall":
                    print(at, role, "CALL", block.get("name"), short(json.dumps(block.get("arguments"), ensure_ascii=False), 260))
        else:
            print("      ", "ITEM", kind, short(json.dumps({k: v for k, v in item.items() if k != "type"}, ensure_ascii=False), 400))


job = lambda form: os.path.join(JOBS, f"{SESSION}-{form}-tog-r1", "session")
if PART == "msg":
    for form in ("s", "ssub", "p"):
        text = json.load(open(os.path.join(job(form), "messages.json"), encoding="utf8"))[0]["text"]
        print(f"== {form}: {len(text)} chars")
        print(text[:1500])
        i = text.find(TASK)
        print("... first mention of", TASK, "at", i)
    text = json.load(open(os.path.join(job("p"), "messages.json"), encoding="utf8"))[0]["text"]
    import re
    for m in re.finditer(r"(?m)^.*\b" + TASK + r"\b.*$", text):
        print("LINE", m.start(), repr(m.group(0)[:200]))
elif PART in ("s", "ssub"):
    trace(os.path.join(job(PART), "process", "threads", "main.jsonl"))
elif PART == "p":
    proc = os.path.join(job("p"), "process")
    print(os.listdir(proc), os.listdir(os.path.join(proc, "threads")))
    for r in read(os.path.join(proc, "nodes.jsonl")):
        print("NODE", short(json.dumps(r, ensure_ascii=False), 900))
