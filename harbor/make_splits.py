"""Split SWE-bench Pro V2 into the development and evaluation sets (experiment_plan.md, section 4.3).

Development set, 100 tasks:
  * 30 tasks from each of two repositories, for the stitched sessions used while developing; the two
    repositories are drawn from those that have at least 30 tasks;
  * 40 single tasks drawn from the other repositories, taken round-robin so every repository is present,
    and never more than half of a repository, so that the smallest one stays in the evaluation set too.
Evaluation set: the remaining 542 tasks. The two stitching repositories of the development set are not used for
the stitched sessions of the evaluation (make_stitch_eval.py reads them from the development list).

The draws are seeded, so running the script again on the same task list gives the same files.

Usage: python3 harbor/make_splits.py <SWE-bench_Pro-os>/v2/tasks harbor/splits
"""

from __future__ import annotations

import random
import re
import sys
from collections import defaultdict
from pathlib import Path

SEED = 20261119
DEV_STITCH_REPOS = 2
DEV_STITCH_PER_REPO = 30
DEV_SINGLE = 40


def repo_of(task: str) -> str:
    match = re.match(r"instance_(.+?)-[0-9a-f]{40}", task)
    if not match:
        raise ValueError(f"Unexpected task name: {task}")
    return match.group(1)


def main(tasks_dir: Path, out_dir: Path) -> None:
    tasks = sorted(path.name for path in tasks_dir.iterdir() if path.is_dir())
    by_repo: dict[str, list[str]] = defaultdict(list)
    for task in tasks:
        by_repo[repo_of(task)].append(task)
    rng = random.Random(SEED)

    large = sorted(repo for repo, names in by_repo.items() if len(names) >= DEV_STITCH_PER_REPO)
    stitch_repos = sorted(rng.sample(large, DEV_STITCH_REPOS))
    dev_stitch: list[str] = []
    for repo in stitch_repos:
        dev_stitch += sorted(rng.sample(by_repo[repo], DEV_STITCH_PER_REPO))

    pools = {
        repo: rng.sample(names, len(names) // 2)
        for repo, names in sorted(by_repo.items())
        if repo not in stitch_repos
    }
    dev_single: list[str] = []
    while len(dev_single) < DEV_SINGLE:
        for pool in pools.values():
            if pool and len(dev_single) < DEV_SINGLE:
                dev_single.append(pool.pop())

    dev = set(dev_stitch) | set(dev_single)
    evaluation = [task for task in tasks if task not in dev]

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, tasks_of_list in (("dev_stitch", dev_stitch), ("dev_single", dev_single), ("eval", evaluation)):
        (out_dir / f"swebench_pro_v2_{name}.txt").write_text("\n".join(tasks_of_list) + "\n", newline="\n")
    print(f"tasks {len(tasks)}, dev stitch {len(dev_stitch)} from {', '.join(stitch_repos)}, dev single {len(dev_single)}, eval {len(evaluation)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
