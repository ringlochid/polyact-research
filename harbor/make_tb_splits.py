"""Split Terminal-Bench 4.1 into the development and evaluation sets (experiment_plan.md 4.3).

  * Tasks that need a GPU go into a list of their own: the machine the experiments run on has none.
  * Development set, 15 tasks: drawn round-robin over the categories, so every category is present.
  * Evaluation set: the rest.

The draw is seeded, so running the script again on the same tasks gives the same files.

Usage: python3 harbor/make_tb_splits.py <terminal-bench tasks dir> harbor/splits
"""

from __future__ import annotations

import random
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

SEED = 20261119
DEV = 15


def main(tasks_dir: Path, out_dir: Path) -> None:
    by_category: dict[str, list[str]] = defaultdict(list)
    needs_gpu: list[str] = []
    for path in sorted(tasks_dir.iterdir()):
        if not (path / "task.toml").is_file():
            continue
        task = tomllib.loads((path / "task.toml").read_text())
        if (task.get("environment", {}).get("gpus") or 0) > 0:
            needs_gpu.append(path.name)
        else:
            by_category[task.get("metadata", {}).get("category", "")].append(path.name)

    rng = random.Random(SEED)
    pools = {category: rng.sample(names, len(names)) for category, names in sorted(by_category.items())}
    dev: list[str] = []
    while len(dev) < DEV:
        for pool in pools.values():
            if pool and len(dev) < DEV:
                dev.append(pool.pop())
    evaluation = sorted(name for pool in pools.values() for name in pool)

    out_dir.mkdir(parents=True, exist_ok=True)
    lists = (("dev", sorted(dev)), ("eval", evaluation), ("gpu", needs_gpu))
    for name, tasks in lists:
        (out_dir / f"terminal_bench_4_1_{name}.txt").write_text("".join(f"{task}\n" for task in tasks))
        print(f"{name}: {len(tasks)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
