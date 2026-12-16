"""Scratch: single_lists.py <label>=<P jobs comma-separated>=<S jobs comma-separated>=<skip list> ...: for a part of single
tasks, the tasks P got wrong and S right (experiment_plan.md 9, to be read and classified), the tasks S got wrong and P
right, and the tasks where P's scheduler sent 4 or more questions (listed apart, with their calls and cost), from
the results that count. Run from the repository root."""

import sys
from pathlib import Path

sys.path.insert(0, "harbor")
from infra_failures import read_skip  # noqa: E402
from job_table import call_usd  # noqa: E402
from process_numbers import process_numbers, read_jsonl  # noqa: E402
from v1_report import mean, results  # noqa: E402

for arg in sys.argv[1:]:
    label, p_jobs, s_jobs, skip = arg.split("=")
    p, _ = results([Path(j) for j in p_jobs.split(",") if j], read_skip(Path(skip)), "solved")
    s, _ = results([Path(j) for j in s_jobs.split(",") if j], read_skip(Path(skip)), "solved")
    both = sorted(set(p) & set(s))
    p_wrong = [t for t in both if mean(p[t]) < mean(s[t])]
    s_wrong = [t for t in both if mean(s[t]) < mean(p[t])]
    print(f"{label}: P wrong and S right {len(p_wrong)}: {' '.join(p_wrong)}")
    print(f"{label}: S wrong and P right {len(s_wrong)}")
    many = []
    for t in both:
        for entry in p[t]:
            n = process_numbers(entry["process"])
            if n.get("questions", 0) >= 4:
                usage = read_jsonl(entry["process"] / "usage.jsonl")
                usd = sum(call_usd(row) or 0 for row in usage)
                many.append(f"{t[-24:]} q{n['questions']} calls {len(usage)} USD {usd:.2f} P {int(mean(p[t]))} S {int(mean(s[t]))}")
    print(f"{label}: P sent 4 or more questions on {len(many)} tasks")
    for line in many:
        print(f"    {line}")
