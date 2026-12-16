"""Split Terminal-Bench-Science, DeepSWE and SWE-Atlas QnA into development and evaluation sets
(experiment_plan.md, section 4).

The harness is tuned on the development sets only; nothing of an evaluation set is run before the freeze.

  * Terminal-Bench-Science 0.1 (70 tasks): development is 2 tasks of each of the 5 domains, drawn with a seed.
  * DeepSWE 1.1 (113 tasks): development is 13 tasks by language (4 TypeScript, 4 Go, 3 Python, 1 Rust,
    1 JavaScript), drawn with a seed from repositories that have one task, so no repository is on both sides.
  * SWE-Atlas Codebase QnA 1.1 (124 tasks, 11 repositories): development is three whole repositories drawn
    with a seed, evaluation the other eight; the lists are grouped by repository, so a run of lines is one
    repository's session. Each set also has the tasks of its curve over N (`qna_curve`).

A list holds the tasks' folder names: with `-p <folder>` Harbor selects tasks (`-i`) by those, not by the
names in task.toml.

The draws are seeded, so running the script again on the same tasks gives the same files.

Usage: python3 harbor/make_bench_splits.py <tbs tasks> <deepswe tasks> <qna tasks> harbor/splits
"""

from __future__ import annotations

import random
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

SEED = 20261120
TBS_DEV_PER_DOMAIN = 2
DEEPSWE_DEV = {"typescript": 4, "go": 4, "python": 3, "rust": 1, "javascript": 1}
QNA_DEV_REPOSITORY_COUNT = 3
# The curve over N splits its tasks into sessions of N = 6, 12 and 24: a multiple of 12 splits into every N that fits.
QNA_CURVE_UNIT = 12


def tasks_of(folder: Path) -> dict[str, dict]:
    """Every task of a dataset folder: its folder name and its parsed task.toml."""
    return {
        path.parent.name: tomllib.loads(path.read_text(encoding="utf8"))
        for path in sorted(folder.glob("*/task.toml"))
    }


def write(out_dir: Path, name: str, tasks: list[str]) -> None:
    (out_dir / f"{name}.txt").write_text("".join(f"{task}\n" for task in tasks))
    print(f"{name}: {len(tasks)}")


def split_tbs(folder: Path, out_dir: Path) -> None:
    by_domain: dict[str, list[str]] = defaultdict(list)
    for name, task in tasks_of(folder).items():
        # The tasks write a domain with hyphens or with spaces.
        by_domain[task["metadata"]["domain"].replace(" ", "-")].append(name)
    rng = random.Random(SEED)
    dev = [name for _, names in sorted(by_domain.items()) for name in rng.sample(names, TBS_DEV_PER_DOMAIN)]
    rest = sorted(name for names in by_domain.values() for name in names if name not in dev)
    write(out_dir, "terminal_bench_science_0_1_dev", sorted(dev))
    write(out_dir, "terminal_bench_science_0_1_eval", rest)


def split_deepswe(folder: Path, out_dir: Path) -> None:
    tasks = tasks_of(folder)
    by_repository: dict[str, list[str]] = defaultdict(list)
    for name, task in tasks.items():
        by_repository[task["metadata"]["repository_url"]].append(name)
    alone: dict[str, list[str]] = defaultdict(list)
    for names in by_repository.values():
        if len(names) == 1:
            alone[tasks[names[0]]["metadata"]["language"]].append(names[0])
    rng = random.Random(SEED + 1)
    dev = [name for language, count in DEEPSWE_DEV.items() for name in rng.sample(sorted(alone[language]), count)]
    write(out_dir, "deepswe_1_1_dev", sorted(dev))
    write(out_dir, "deepswe_1_1_eval", sorted(name for name in tasks if name not in dev))


def split_qna(folder: Path, out_dir: Path) -> None:
    by_repository: dict[str, list[str]] = defaultdict(list)
    for name, task in tasks_of(folder).items():
        by_repository[task["metadata"]["repository"]].append(name)
    rng = random.Random(SEED + 3)
    dev_repositories = sorted(rng.sample(sorted(by_repository), QNA_DEV_REPOSITORY_COUNT))
    dev = [name for repository in dev_repositories for name in sorted(by_repository[repository])]
    # Largest repository first, so the longest sessions come first in the list.
    others = sorted((r for r in by_repository if r not in dev_repositories), key=lambda r: (-len(by_repository[r]), r))
    write(out_dir, "swe_atlas_qna_1_1_dev", dev)
    write(out_dir, "swe_atlas_qna_1_1_eval", [name for repository in others for name in sorted(by_repository[repository])])
    for repository in (*dev_repositories, *others):
        print(f"  {repository}: {len(by_repository[repository])}")
    curve = random.Random(SEED + 4)
    write(out_dir, "swe_atlas_qna_1_1_dev_curve", qna_curve(by_repository, dev_repositories, curve))
    write(out_dir, "swe_atlas_qna_1_1_eval_curve", qna_curve(by_repository, others, curve))


def qna_curve(by_repository: dict[str, list[str]], repositories: list[str], rng: random.Random) -> list[str]:
    """The tasks of the curve over N (experiment_plan.md 4.4): of the set's repository with the most tasks (a tie is
    drawn), the largest multiple of QNA_CURVE_UNIT of its tasks, the rest drawn out, in the order drawn. A session
    of the curve is N consecutive lines."""
    most = max(len(by_repository[repository]) for repository in repositories)
    repository = rng.choice(sorted(r for r in repositories if len(by_repository[r]) == most))
    return rng.sample(sorted(by_repository[repository]), most // QNA_CURVE_UNIT * QNA_CURVE_UNIT)


if __name__ == "__main__":
    tbs, deepswe, qna, out = (Path(argument) for argument in sys.argv[1:5])
    out.mkdir(parents=True, exist_ok=True)
    split_tbs(tbs, out)
    split_deepswe(deepswe, out)
    split_qna(qna, out)
