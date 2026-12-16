"""Draw the SWE-bench Pro V2 tasks of the stitched sessions of the evaluation (experiment_plan.md, sections 4.3, 4.4).

Forty tasks from each of six repositories. The repositories are drawn with a seed from those that have at least
forty tasks in the evaluation set and are not the development set's stitching repositories (read from its list),
without regard to language: drawn by language, two of each, TypeScript would make a third of the sessions against
about a sixth of the public set, and the two TypeScript repositories with forty tasks would be named, not drawn
(experiment_plan.md 4.3). The list is grouped by repository, forty lines each, in the order drawn: a session of N
tasks is N consecutive lines inside one repository's block, so the same 240 tasks make the sessions of every N (5,
10, 20, 40) and, run as single tasks, the point N = 1.

The draw is seeded, so running the script again on the same lists gives the same file.

Usage: python3 harbor/make_stitch_eval.py harbor/splits
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

from make_splits import repo_of

SEED = 20261121
REPOSITORIES = 6
PER_REPOSITORY = 40
# The main language of each repository of the dataset, only to report the draw; its task files do not name it.
# The base images agree: Python images for the Python ones, Go images for the Go ones, Node (or Ubuntu with Node)
# for the rest.
LANGUAGE = {
    "ansible__ansible": "Python",
    "internetarchive__openlibrary": "Python",
    "qutebrowser__qutebrowser": "Python",
    "flipt-io__flipt": "Go",
    "future-architect__vuls": "Go",
    "gravitational__teleport": "Go",
    "navidrome__navidrome": "Go",
    "element-hq__element-web": "TypeScript",
    "protonmail__webclients": "TypeScript",
    "tutao__tutanota": "TypeScript",
    "NodeBB__NodeBB": "JavaScript",
}


def main(splits: Path) -> None:
    evaluation = (splits / "swebench_pro_v2_eval.txt").read_text(encoding="utf8").split()
    development = {repo_of(task) for task in (splits / "swebench_pro_v2_dev_stitch.txt").read_text(encoding="utf8").split()}
    by_repository: dict[str, list[str]] = {}
    for task in evaluation:
        by_repository.setdefault(repo_of(task), []).append(task)
    candidates = sorted(
        repository
        for repository, tasks in by_repository.items()
        if repository not in development and len(tasks) >= PER_REPOSITORY
    )
    if len(candidates) < REPOSITORIES:
        raise SystemExit(f"{len(candidates)} repositories with {PER_REPOSITORY} tasks ({', '.join(candidates)}), {REPOSITORIES} needed")
    print(f"candidates: {', '.join(f'{r} ({len(by_repository[r])})' for r in candidates)}")
    rng = random.Random(SEED)
    chosen: list[str] = []
    for repository in rng.sample(candidates, REPOSITORIES):
        tasks = sorted(by_repository[repository])
        chosen += rng.sample(tasks, PER_REPOSITORY)
        print(f"{repository} ({LANGUAGE.get(repository, 'unknown')}): {PER_REPOSITORY} of {len(tasks)}")
    (splits / "swebench_pro_v2_eval_stitch.txt").write_text("".join(f"{task}\n" for task in chosen), encoding="utf8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
