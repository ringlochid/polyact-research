"""Exercise the private renderer with synthetic data only."""
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import make_stepper as renderer


class ReplayOutput(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "checkout"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "harbor").mkdir()
        (self.root / "harbor/stepper_template.html").write_text("/*DATA*/null")
        self.public = self.root / "docs/polyact_stepper.html"
        self.public.write_text("reviewed")

    def tearDown(self):
        self.assertEqual(self.public.read_text(), "reviewed")

    def run_cli(self, *args, valid=False):
        session = {"id": "sample", "steps": []}
        with (
            patch.object(renderer, "ROOT", self.root),
            patch.object(renderer, "RUNS", self.base),
            patch.object(renderer, "JOBS", self.base),
            patch.object(renderer, "session_dep", return_value=session) as load,
            patch.object(renderer, "session_pro", return_value=session),
            patch.object(sys, "argv", ["make_stepper.py", str(self.base), *map(str, args)]),
            contextlib.redirect_stderr(io.StringIO()),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            if valid:
                renderer.main()
            else:
                with self.assertRaises(SystemExit) as result:
                    renderer.main()
                self.assertEqual(result.exception.code, 2)
                load.assert_not_called()

    def test_requires_external_directory(self):
        self.run_cli()
        self.run_cli("--output-dir", self.root)
        self.run_cli("--output-dir", self.root / "docs")
        self.run_cli("--output-dir", self.root / "harbor/../docs/blog")
        self.assertFalse((self.root / "docs/blog").exists())

    def test_other_git_checkout(self):
        (self.base / "other/.git").mkdir(parents=True)
        self.run_cli("--output-dir", self.base / "other/site")

    def test_link_to_docs(self):
        link = self.base / "alias"
        try:
            link.symlink_to(self.public.parent, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.run_cli("--output-dir", link)

    def test_private_file_and_no_overwrite(self):
        private = self.base / "private"
        self.run_cli("--output-dir", private, valid=True)
        out = private / "private-replay.html"
        self.assertIn("sample", out.read_text())
        if os.name == "posix":
            self.assertEqual(out.stat().st_mode & 0o077, 0)
        self.run_cli("--output-dir", private)

    def test_hard_link_to_reviewed_file(self):
        alias = self.base / "private-replay.html"
        alias.hardlink_to(self.public)
        self.run_cli("--output-dir", self.base)


if __name__ == "__main__":
    unittest.main()
