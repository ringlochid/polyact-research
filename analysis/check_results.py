"""Check the public tables against saved paired reports, without model calls."""
import csv
import subprocess
import sys
from tempfile import TemporaryDirectory
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE / "evaluation"
SCI = HERE / "terminal_bench_science"


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: found {actual!r}, expected {expected!r}")


def blocks(*paths):
    for path in paths:
        for section in path.read_text(encoding="utf8").split("##### ")[1:]:
            title, body = section.split("\n", 1)
            yield title.split(":")[0], body


def check_comparisons(readme):
    costs = dict(blocks(EVAL / "3-costs.txt", SCI / "3-costs.txt", EVAL / "6-variant-costs.txt"))
    pooled = costs["S+sub Luna Pro one by one"]
    for key, expected in (("usd", "2.01"), ("wall", "0.28")):
        check(re.search(rf"{key} +left .*right / left ([\d.]+)", pooled)[1], expected, key)
    variants = dict(blocks(EVAL / "5-variants.txt", SCI / "5-ssub.txt"))
    labels = [
        ("Sol QnA sessions tog", "S+sub, Sol QnA sessions tog"),
        ("Luna Pro sessions N=5", "S+sub, Luna Pro N=5"),
        ("Luna Pro sessions N=10", "S+sub, Luna Pro N=10"),
        ("272k", None),
        ("Sol QnA sessions sep", "S+sub, Sol QnA sessions sep"),
        ("Luna Pro sessions N=20", "S+sub, Luna Pro N=20"),
        ("Luna Pro sessions N=40", "S+sub, Luna Pro N=40"),
        ("Sol QnA single", None),
        ("Luna QnA single", None),
        ("Luna Pro single", None),
        ("Science", "S+sub, Science"),
    ]
    rows = [line.split("|")[1:-1] for line in readme.splitlines()
            if line.startswith(("| SWE-", "| Terminal-Bench-Science"))]
    check(len(rows), len(labels), "number of comparisons")
    for (label, sub), cells in zip(labels, rows):
        _, model, n, p, s, x, ci, usd, wall = [c.replace("**", "").strip() for c in cells]
        check(model, "Luna" if label.startswith("Luna") else "Sol", label)
        body = costs[label]
        check(n, re.search(r"tasks on both sides: (\d+)", body)[1], label)
        left, right = re.search(r"solved +left +([\d.]+) +right +([\d.]+)", body).groups()
        check((int(p), int(s)), (float(right), float(left)), label)
        if sub:
            rates = re.search(r"  P ([\d.]+), S ([\d.]+)", variants[sub]).groups()
            check([int(p), int(x)], [round(int(n) * float(r)) for r in rates], label)
        else:
            check(x, "", label)
        for key, value in (("usd", usd), ("wall", wall)):
            check(value, re.search(rf"{key} +left .*right / left ([\d.]+)", body)[1] + "×", label)
        interval = re.search(r"solved +right minus left, per task: ([-+.\d]+) +\(([-+.\d]+) to ([-+.\d]+)\)", body)
        check([float(v) for v in re.findall(r"[-+.\d]+", ci.replace("−", "-"))],
              [round(100 * float(v), 1) for v in interval.groups()], label)
        print(f"{label:26}  P {p:>3}  S {s:>3}  S+sub {x or '-':>3}  n={n:>3}  {usd}  {wall}")


def check_dependent(readme):
    totals = Counter()
    counts = Counter()
    keys = set()
    with (EVAL / "dependent.csv").open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            scene, form = row["scene"], row["form"]
            keys.add((scene, form, int(row["question"])))
            solved, passed, items = map(int, (row["solved"], row["passed"], row["items"]))
            check(solved, int(passed == items), scene)
            counts[scene, form] += solved
            for name, value in (("items", items), ("passed", passed), ("solved", solved)):
                totals[form, name] += value
    check(len(keys), 210, "distinct outcomes")
    forms = ["p", "s", "ssub"]
    for scene in ("kitty", "scapy", "wp-calypso", "grafana", "sftpgo", "k6", "minio"):
        row = next(line for line in readme.splitlines() if line.startswith("| " + scene + " "))
        check(list(map(int, re.findall(r"\d+", row.split("|", 2)[2]))),
              [counts[scene.removeprefix("wp-"), form] for form in forms], scene)
    for key, target in [("solved", [49, 22, 38]), ("passed", [549, 492, 528]), ("items", [574]*3)]:
        check([totals[f, key] for f in forms], target, key)
    print("Dependent sessions: 49, 22, 38 of 70 tasks. Rubric items: 549, 492, 528 of 574.")


def check_instructions():
    groups = dict(blocks(EVAL / "7-constraints.txt"))
    for form in ("p", "s"):
        for delivery in ("tog", "sep"):
            label = f"rules {delivery} {form}"
            answers = re.findall(r"summary=(.) files=(.) headings=(.)", groups[label])
            check(len(answers), 67, label)
            expected = [35, 29, 54] if label == "rules sep s" else [67] * 3
            check([column.count("y") for column in zip(*answers)], expected, label)
    print("Opening instructions: all four sets of 67 answers checked.")


if __name__ == "__main__":
    text = (HERE.parent / "README.md").read_text(encoding="utf8")
    check_comparisons(text)
    check_dependent(text)
    check_instructions()
    figures = HERE.parent / "figures"
    with TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-B", str(figures / "make_data.py"),
                        "--public-only", "--out", tmp], check=True)
        for name in ("constraints", "main_diffs", "pro_by_n", "window"):
            file = name + ".csv"
            if (Path(tmp) / file).read_text() != (figures / "data" / file).read_text():
                raise ValueError(f"Figure data mismatch in {file}")
    print("Figures 3 and 4: four CSV files regenerated and matched.")
