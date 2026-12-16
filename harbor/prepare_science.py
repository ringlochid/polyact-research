"""Rebuild Science split files locally from the original v0.1 task directory."""
import hashlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from make_bench_splits import split_tbs

SPLITS = Path(__file__).resolve().parent / "splits"
EXPECTED = {'terminal_bench_science_0_1_dev.txt': '820b257c00076cb96b574aabdaa7f92386fd27f1cf6bd4747744f54a690231b4', 'terminal_bench_science_0_1_eval.txt': '127cca1f9f6d2cfa4752ff6278351472dbd2612e504740baaa7435db63c666a3'}
EXCLUSION = "5cb8a40a767198bf22aecb75b67b7f3aa2f804300c04192bef5be0a65e181beb"
MARKER = "# Science exclusions are restored locally by prepare_science.py."


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 harbor/prepare_science.py <v0.1-task-folder>")
    with TemporaryDirectory() as tmp:
        split_tbs(Path(sys.argv[1]), Path(tmp))
        texts = {name: (Path(tmp) / name).read_text() for name in EXPECTED}
    if any(digest(texts[name]) != expected for name, expected in EXPECTED.items()):
        raise SystemExit("Unexpected Science task split. Check the benchmark version.")
    excluded, = [t for text in texts.values() for t in text.splitlines() if digest(t) == EXCLUSION]
    skip = SPLITS / "skip_sol.txt"
    old = skip.read_text(encoding="utf8")
    entry = f"task {excluded} known"
    if MARKER not in old and entry not in old.splitlines():
        raise SystemExit("Unexpected skip list.")
    for name, text in texts.items():
        path = SPLITS / name
        if path.exists() and path.read_text() != text:
            raise SystemExit(f"Different split already exists at {path}")
    for name, text in texts.items():
        (SPLITS / name).write_text(text, encoding="utf8", newline="\n")
    skip.write_text(old.replace(MARKER, entry), encoding="utf8", newline="\n")
    print("Prepared Science splits in this checkout. Keep local changes private.")


if __name__ == "__main__":
    main()
