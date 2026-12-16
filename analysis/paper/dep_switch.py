"""For each later question of a 'context' edge in the evaluation's sessions with dependencies: how P handled the
edge (same node / same thread / another thread, from dep-edges.txt) and what the question scored in P, S and S+sub
(from dep-judge/e1/<job>.txt). Reads only existing records."""
import json
import re
import sys
from pathlib import Path

RUNS = Path(sys.argv[1])
SCEN = Path(sys.argv[2])
SCENES = ["kitty", "scapy", "calypso", "grafana", "sftpgo", "k6", "minio"]

edges = {}
scene = None
for line in (Path(__file__).resolve().parents[1] / "evaluation/dep-edges.txt").read_text(encoding="utf8").splitlines():
    m = re.match(r"== (\w+)", line)
    if m:
        scene = m.group(1)
        continue
    m = re.match(r"\s+(q\d+)->(q\d+)\s+(\w+)\s+P: (same node|same thread|other thread|new thread)\s+(\w+)", line)
    if m and scene:
        edges.setdefault(scene, []).append((m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)))


def judged(job):
    out = {}
    q = None
    path = RUNS / "dep-judge/e1" / f"{job}.txt"
    for line in path.read_text(encoding="utf8").splitlines():
        m = re.match(r"(q\d+): reward ([\d.]+) rubrics ([\d.]+)", line)
        if m:
            q = m.group(1)
            out[q] = {"right": float(m.group(2)) == 1.0, "frac": float(m.group(3)), "lost": []}
        elif "not passed:" in line and q:
            out[q]["lost"].append(line.split("not passed:", 1)[1].strip())
    return out


tot = {}
for s in SCENES:
    session = json.loads((SCEN / s / "session.json").read_text(encoding="utf8"))
    nrub = {}
    for msg in session["messages"]:
        for q in msg.get("questions", []):
            r = json.loads((SCEN / s / q["rubrics"]).read_text(encoding="utf8"))
            items = r if isinstance(r, list) else r.get("rubrics", r.get("items", []))
            nrub[q["id"]] = len(items)
    res = {f: judged(f"e-sol-dep-{s}-{f}-r1") for f in ("p", "s", "ssub")}
    # how each question's incoming context edges were handled by P
    handled = {}
    for a, b, kind, where, timing in edges[s]:
        if kind != "context":
            continue
        handled.setdefault(b, []).append((a, where))
    for q in sorted(nrub, key=lambda x: int(x[1:])):
        inc = handled.get(q)
        if not inc:
            cls = "no context edge"
        elif any(w in ("other thread", "new thread") for _, w in inc):
            cls = "switched"
        elif all(w == "same node" for _, w in inc):
            cls = "same node"
        else:
            cls = "same thread"
        row = tot.setdefault(cls, {"n": 0, "items": 0, **{f: 0 for f in res}, **{f + "_items": 0.0 for f in res}})
        row["n"] += 1
        row["items"] += nrub[q]
        for f in res:
            row[f] += res[f][q]["right"]
            row[f + "_items"] += round(res[f][q]["frac"] * nrub[q])
        if cls == "switched":
            print(f"{s} {q} ({nrub[q]} items) from {inc}: P {'right' if res['p'][q]['right'] else 'wrong'}"
                  f" S {'right' if res['s'][q]['right'] else 'wrong'} S+sub {'right' if res['ssub'][q]['right'] else 'wrong'}")
            for f in res:
                for lost in res[f][q]["lost"]:
                    print(f"      {f} lost: {lost[:230]}")
print()
for cls, row in tot.items():
    print(cls, row)
