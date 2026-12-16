import json
import os
J = os.path.join(os.environ.get("POLYACT_RUNS", "../polyact-runs"), "jobs") + "/e-luna-pro6-n5-3-p-tog-r1/session/process/"
items = [json.loads(l) for l in open(J + "threads/B.jsonl", encoding="utf8", errors="replace") if l.strip()]
for i in items:
    if i.get("type") == "message":
        m = i["message"]
        for b in m.get("content", []) if isinstance(m.get("content"), list) else []:
            if b.get("type") == "toolCall":
                a = b.get("arguments") or {}
                print("CALL", b.get("name"), " ".join(str(a.get("command") or a.get("path") or "").split())[:420])
            elif b.get("type") == "text" and m.get("role") == "assistant":
                print("TEXT", " ".join(b["text"].split())[:500])
            elif b.get("type") == "text" and m.get("role") == "toolResult":
                print("   ->", " ".join(b["text"].split())[:260])
    elif i.get("type") == "end":
        print("END", json.dumps(i, ensure_ascii=False)[:900])
