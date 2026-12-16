import json, os, sys
J = os.path.join(os.environ.get("POLYACT_RUNS", "../polyact-runs"), "jobs") + "/"
S = "e-luna-pro6-n5-3"
t = json.load(open(J + f"{S}-p-tog-r1/session/messages.json", encoding="utf8"))[0]["text"]
i = t.find("# Task t2"); j = t.find("# Task t3")
print(t[i:j])
for form in ("s", "ssub", "p"):
    job = J + f"{S}-{form}-tog-r1/"
    trial = json.load(open(job + "session/trials.json", encoding="utf8"))["t2"]
    print("=====", form, trial, os.listdir(job + trial))
    r = json.load(open(job + trial + "/result.json", encoding="utf8"))
    print(json.dumps(r.get("verifier_result"), ensure_ascii=False)[:600])
    for root, dirs, files in os.walk(job + trial):
        for f in files:
            p = os.path.join(root, f)
            print("  ", os.path.relpath(p, job + trial), os.path.getsize(p))
