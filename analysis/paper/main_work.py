"""What the main context of the subagent form did itself in the sftpgo session: its tool calls by kind, and every
call that writes or edits an answer file, with the minute of the session."""
import collections
import json
import re

import os
J = os.path.join(os.environ.get("POLYACT_RUNS", "../polyact-runs"), "jobs") + "/e-sol-dep-sftpgo-ssub-r1/session/process/"
items = [json.loads(l) for l in open(J + "threads/main.jsonl", encoding="utf8", errors="replace") if l.strip()]
t0 = next(i["message"]["timestamp"] for i in items if i.get("type") == "message" and i["message"].get("timestamp"))
names = collections.Counter()
last = t0
rows = []
for i in items:
    if i.get("type") != "message":
        continue
    m = i["message"]
    last = m.get("timestamp") or last
    if m.get("role") != "assistant":
        continue
    for b in m.get("content", []):
        if b.get("type") != "toolCall":
            continue
        names[b["name"]] += 1
        args = json.dumps(b.get("arguments"), ensure_ascii=False)
        minute = (last - t0) / 60000
        if b["name"] == "subagent":
            a = b.get("arguments") or {}
            tasks = a.get("tasks") or a.get("chain") or [a]
            rows.append((minute, "subagent", f"{len(tasks)} task(s)"))
        else:
            qs = sorted(set(re.findall(r"answers/(q\d+)", args)), key=lambda q: int(q[1:]))
            kind = b["name"]
            cmd = " ".join(str((b.get("arguments") or {}).get("command") or (b.get("arguments") or {}).get("path") or "").split())[:150]
            rows.append((minute, kind, (",".join(qs) + " | " if qs else "") + cmd))
print("main context tool calls:", dict(names))
for minute, kind, what in rows:
    print(f"{minute:5.1f} min  {kind:9} {what}")
