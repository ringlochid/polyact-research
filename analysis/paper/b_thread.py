import json, sys, collections
import os
J = os.path.join(os.environ.get("POLYACT_RUNS", "../polyact-runs"), "jobs") + "/"
def read(p):
    out = []
    for line in open(p, encoding="utf8", errors="replace"):
        try: out.append(json.loads(line))
        except json.JSONDecodeError: pass
    return out
items = read(J + "e-luna-pro6-n5-3-p-tog-r1/session/process/threads/B.jsonl")
print("B items", collections.Counter(i.get("type") for i in items))
for i in items[:6]:
    s = json.dumps(i, ensure_ascii=False)
    print(i.get("type"), len(s), s[:700].replace("\\n", " "))
    if "pr_description" in s:
        print("   holds the user's message: Task t2 at", s.find("# Task t2"), "Task t5 at", s.find("# Task t5"))
calls = [b for i in items if i.get("type") == "message" and i["message"].get("role") == "assistant" for b in i["message"].get("content", []) if b.get("type") == "toolCall"]
print("B tool calls", len(calls), collections.Counter((b.get("arguments") or {}).get("task") for b in calls))
ts = [i["message"]["timestamp"] for i in items if i.get("type") == "message" and i["message"].get("timestamp")]
print("B seconds", (max(ts) - min(ts)) / 1000)
for form in ("s", "ssub", "p"):
    u = read(J + f"e-luna-pro6-n5-3-{form}-tog-r1/session/process/usage.jsonl")
    t0 = min(r["startedAt"] for r in u); t1 = max(r["startedAt"] + (r.get("durationMs") or 0) for r in u)
    print(form, "requests", len(u), "seconds", round((t1 - t0) / 1000), "who", collections.Counter(r["who"] for r in u), "max input", max((r.get("usage") or r).get("input", 0) if isinstance(r.get("usage"), dict) else 0 for r in u))
    print("   keys", list(u[0].keys()))
for form in ("s", "ssub"):
    items = read(J + f"e-luna-pro6-n5-3-{form}-tog-r1/session/process/threads/main.jsonl")
    calls = [b for i in items if i.get("type") == "message" and i["message"].get("role") == "assistant" for b in i["message"].get("content", []) if b.get("type") == "toolCall"]
    print(form, "main tool calls", len(calls), collections.Counter((b.get("arguments") or {}).get("task") for b in calls))
