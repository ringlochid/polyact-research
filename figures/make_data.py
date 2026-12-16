"""Extract the numbers the figures plot from the evaluation's analysis outputs into small CSV files under data/.

Run from the repository root: python figures/make_data.py
The figure scripts read only data/*.csv, so the figures can be rebuilt without the run records; this script needs
them for the timeline and the windows (POLYACT_RUNS, default ../polyact-runs, with the jobs in its jobs/ folder).

Sources: analysis/evaluation/ for everything except Science, which is in
analysis/terminal_bench_science/."""
import argparse
import csv
import os
import re
from pathlib import Path

RUNS = Path(os.environ.get("POLYACT_RUNS", "../polyact-runs"))
ANALYSIS = Path(__file__).parent.parent / "analysis"
EVAL = ANALYSIS / "evaluation"
SCIENCE = ANALYSIS / "terminal_bench_science"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--public-only", action="store_true", help="Build the four tables for figures 3 and 4.")
parser.add_argument("--out", type=Path, default=Path(__file__).parent / "data")
args = parser.parse_args()
OUT = args.out
OUT.mkdir(parents=True, exist_ok=True)

RATES = re.compile(r"^\s+P ([\d.]+), S ([\d.]+)\s*$")
DIFF = re.compile(r"^\s+P minus S\s+(\d+) tasks(?: in (\d+) sessions)?\s+([+-][\d.]+)\s+\(([+-][\d.]+) to ([+-][\d.]+)\)\s+(.+)$")


def blocks(path: Path) -> dict[str, dict]:
    """Per '##### title' block: the two rates and the first paired difference with its interval."""
    out: dict[str, dict] = {}
    title = None
    for line in path.read_text(encoding="utf8").splitlines():
        if line.startswith("##### "):
            title = line[6:].strip()
            out[title] = {}
            continue
        if title is None:
            continue
        block = out[title]
        m = RATES.match(line)
        if m and "p" not in block:
            block["p"], block["s"] = float(m.group(1)), float(m.group(2))
        m = DIFF.match(line)
        if m and "diff" not in block:
            block.update(n=int(m.group(1)), sessions=int(m.group(2) or 0), diff=float(m.group(3)), lo=float(m.group(4)),
                         hi=float(m.group(5)), word=m.group(6).strip())
    return out


def write(name: str, header: list[str], rows: list[list]) -> None:
    with open(OUT / name, "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


single = blocks(EVAL / "1-standard-a.txt")
single2 = blocks(SCIENCE / "1-standard-a.txt")
sessions = blocks(EVAL / "2-sessions-a.txt")
variants = blocks(EVAL / "5-variants.txt")

# ---- Figure 3: P minus S, every cell of the main body
main = [
    ("Single tasks", "QnA, Sol", single["Sol QnA single"]),
    ("Single tasks", "QnA, Luna", single["Luna QnA single"]),
    ("Single tasks", "SWE-bench Pro, Luna", single["Luna Pro single"]),
    ("Single tasks", "Terminal-Bench-Science, Sol", single2["Sol Science"]),
    ("Single tasks", "All four pooled", single2["Pooled"]),
    ("Sessions, tasks together", "QnA, Sol", sessions["Sol QnA sessions tog: P - S"]),
    ("Sessions, tasks together", "SWE-bench Pro, Luna, N = 5", sessions["Luna Pro sessions N=5: P - S"]),
    ("Sessions, tasks together", "SWE-bench Pro, Luna, N = 10", sessions["Luna Pro sessions N=10: P - S"]),
    ("Sessions, tasks one by one", "QnA, Sol", sessions["Sol QnA sessions sep: P - S"]),
    ("Sessions, tasks one by one", "SWE-bench Pro, Luna, N = 20", sessions["Luna Pro sessions N=20: P - S"]),
    ("Sessions, tasks one by one", "SWE-bench Pro, Luna, N = 40", sessions["Luna Pro sessions N=40: P - S"]),
]
write("main_diffs.csv", ["group", "cell", "tasks", "sessions", "diff", "lo", "hi", "word"],
      [[g, c, b["n"], b["sessions"], b["diff"], b["lo"], b["hi"], b["word"]] for g, c, b in main])

# ---- Figure 4 (a), (b): solved rate by the number of tasks in a session (Luna, SWE-bench Pro, the same 240 tasks)
rows = [["P", "single", 1, single["Luna Pro single"]["p"]], ["S", "single", 1, single["Luna Pro single"]["s"]]]
for n, delivery in ((5, "one message"), (10, "one message"), (20, "one by one"), (40, "one by one")):
    b = sessions[f"Luna Pro sessions N={n}: P - S"]
    x = variants[f"S+sub, Luna Pro N={n}: P - S+sub"]
    assert abs(b["p"] - x["p"]) < 1e-9
    rows += [["P", delivery, n, b["p"]], ["S", delivery, n, b["s"]], ["S+sub", delivery, n, x["s"]]]
write("pro_by_n.csv", ["form", "delivery", "n", "solved"], rows)

# ---- Figure 4 (c): the same QnA sessions (tasks in one message) under the 60k and the 272k window
w60 = variants["272k beside 60k, the same sessions at 60k: P - S"]
w272 = variants["272k, Sol QnA at once: P - S"]
write("window.csv", ["form", "window", "solved", "tasks"],
      [["P", "60k", w60["p"], w60["n"]], ["S", "60k", w60["s"], w60["n"]], ["P", "272k", w272["p"], w272["n"]], ["S", "272k", w272["s"], w272["n"]]])

# ---- Figure 4 (d) to (f): the three opening instructions, answer by answer
ROW = re.compile(r"^\s+(\d+) (t\d+)\s+summary=(\w) files=(\w) headings=(\w)\s+writer (\S+)\s+shrunk before: (.+)$")
rows = []
section = job = None
for line in (EVAL / "7-constraints.txt").read_text(encoding="utf8").splitlines():
    if line.startswith("##### "):
        section = line[6:].strip()  # e.g. "rules sep s"
        continue
    m = re.match(r"^(e-\S+): (\d+) of (\d+) tasks answered", line)
    if m:
        job, total = m.group(1), int(m.group(3))
        continue
    m = ROW.match(line)
    if m and section:
        _, delivery, form = section.split()
        rows.append([form.upper(), "one message" if delivery == "tog" else "one by one", job, int(m.group(1)), total,
                     int(m.group(3) == "y"), int(m.group(4) == "y"), int(m.group(5) == "y"), int(m.group(7).strip() != "-")])
write("constraints.csv", ["form", "delivery", "job", "position", "session_tasks", "summary", "files", "headings", "shrunk_before"], rows)


if args.public_only:
    raise SystemExit(0)

# ---- Figure 5: one session with dependencies (sftpgo), the three forms on one time axis
import json  # noqa: E402

JOBS = RUNS / "jobs"
SCENE = "sftpgo"
QID = re.compile(r"\bq(\d{1,2})\b")
CORRECTION = re.compile(r"user correction", re.I)  # a question that hands on the user's second message


def read(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def qids(text: str) -> str:
    seen = []
    for n in QID.findall(text):
        if n not in seen:
            seen.append(n)
    return " ".join(f"q{n}" for n in seen)


def reductions(items: list[dict], t0: float) -> list[float]:
    """Seconds at which a context was made smaller: a compaction summary (S, sub-contexts) or a tier (P's threads)."""
    out, last = [], t0
    for item in items:
        if item["type"] == "message" and item["message"].get("timestamp"):
            last = item["message"]["timestamp"]
        elif item["type"] in ("summary", "compaction"):
            out.append((last - t0) / 1000)
    return out


timeline = []  # form, lane, kind, start, end, label
solved = []
for form in ("p", "ssub", "s"):
    process = JOBS / f"e-sol-dep-{SCENE}-{form}-r1" / "session" / "process"
    usage = read(process / "usage.jsonl")
    t0 = min(r["startedAt"] for r in usage)
    spans: dict[tuple[str, str], list[float]] = {}
    for r in usage:
        key = (r["who"], r["node"])
        a, b = (r["startedAt"] - t0) / 1000, (r["startedAt"] + (r.get("durationMs") or 0) - t0) / 1000
        span = spans.setdefault(key, [a, b])
        span[0], span[1] = min(span[0], a), max(span[1], b)
    name = {"p": "P", "ssub": "S+sub", "s": "S"}[form]
    if form == "p":
        titles = {r["node"]: r.get("title", "") for r in read(process / "nodes.jsonl") if r.get("type") == "send" and r.get("delivery") == "question"}
        corrects = {r["node"] for r in read(process / "nodes.jsonl") if r.get("type") == "send" and CORRECTION.search(r.get("text", ""))}
        for (who, node), (a, b) in spans.items():
            if who == "scheduler":
                timeline.append([name, "scheduler", "wake", a, b, node])
            else:
                label = qids(titles.get(node, "").split(":")[0]) or qids(titles.get(node, ""))
                label += "*" if node in corrects else ""  # the star marks work on the correction
                timeline.append([name, who, "node", a, b, label])
        for path in sorted((process / "threads").glob("*.jsonl")):
            for t in reductions(read(path), t0):
                timeline.append([name, path.stem, "reduction", t, t, ""])
    else:
        for path in sorted((process / "threads").glob("*.jsonl")):
            items = read(path)
            who = path.stem
            mine = [v for (w, _), v in spans.items() if w == who]
            if not mine:
                continue
            a, b = min(v[0] for v in mine), max(v[1] for v in mine)
            label = ""
            if who != "main":
                task = next((x.get("text", "") for x in items if x["type"] == "question"), "")
                head = re.split(r"(?<=[a-z0-9])[.:] ", task.replace("Task:", "", 1).strip(), maxsplit=1)[0]
                label = qids(head) + ("*" if CORRECTION.search(task) else "")
            timeline.append([name, who, "node", a, b, label])
            for t in reductions(items, t0):
                timeline.append([name, who, "reduction", t, t, ""])
            if who == "main" and form == "s":
                last, wrote = t0, {}
                for item in items:
                    if item["type"] == "message" and item["message"].get("timestamp"):
                        last = item["message"]["timestamp"]
                    if item["type"] == "message" and item["message"].get("role") == "assistant":
                        for block in item["message"].get("content", []):
                            if block.get("type") == "toolCall" and "/logs/agent/answers" in json.dumps(block.get("arguments")):
                                for n in re.findall(r"answers/q(\d+)", json.dumps(block.get("arguments"))):
                                    wrote.setdefault(f"q{n}", (last - t0) / 1000)
                for q, t in wrote.items():
                    timeline.append([name, who, "answer", t, t, q])
    for line in (RUNS / "dep-judge" / "e1" / f"e-sol-dep-{SCENE}-{form}-r1.txt").read_text(encoding="utf8").splitlines():
        m = re.match(r"(q\d+): reward ([\d.]+)", line)
        if m:
            solved.append([name, m.group(1), int(float(m.group(2)) == 1.0)])
write("timeline.csv", ["form", "lane", "kind", "start", "end", "label"], [[r[0], r[1], r[2], f"{r[3]:.1f}", f"{r[4]:.1f}", r[5]] for r in timeline])
write("timeline_solved.csv", ["form", "question", "solved"], solved)
