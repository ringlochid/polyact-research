"""Wall-clock time of the seven sessions with dependencies, per structure: first model call to the end of the last,
from each job's usage record."""
import json
import os
J = os.path.join(os.environ.get("POLYACT_RUNS", "../polyact-runs"), "jobs") + "/"
tot = {}
for scene in ("kitty", "scapy", "calypso", "grafana", "sftpgo", "k6", "minio"):
    row = []
    for form in ("p", "s", "ssub"):
        u = [json.loads(l) for l in open(J + f"e-sol-dep-{scene}-{form}-r1/session/process/usage.jsonl", encoding="utf8") if l.strip()]
        t = (max(r["startedAt"] + (r.get("durationMs") or 0) for r in u) - min(r["startedAt"] for r in u)) / 1000
        tot[form] = tot.get(form, 0) + t
        row.append(round(t))
    print(scene, row)
print("totals", {k: round(v) for k, v in tot.items()}, "P/S", round(tot["p"] / tot["s"], 2), "P/S+sub", round(tot["p"] / tot["ssub"], 2))
