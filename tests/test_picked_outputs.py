"""Bare `pdfmd` and `-r` leave out a Markdown file that the build records say pdfmd wrote; a named file always builds."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class PickedOutputs(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-picked-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        self.source = self.write("source.md", "# Source\n\nFrom the source.\n\n## Part\n\nText.\n")

    def write(self, name, text):
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_pdfmd(self, *args, code=0):
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_CACHE_HOME": str(self.root / "cache"),
               "XDG_DATA_HOME": str(self.root / "data"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1", "PDFMD_BUILD_LOG": "on"}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *args], cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def export(self, name="copy.md", *extra):
        self.run_pdfmd("source.md", "--to", "gfm", "-o", name, "--no-stamp", "--no-backup", *extra)
        path = self.work / name
        later = self.source.stat().st_mtime + 60
        os.utime(path, (later, later))
        return path

    def test_a_bare_run_builds_the_source(self):
        for extra in ((), ("--cache-location", "document")):
            with self.subTest(extra=extra):
                self.export("copy.md", *extra)
                self.assertIn("builds source.md", self.run_pdfmd("--which"))
                text = self.run_pdfmd("--to", "html")
                self.assertIn("AUTO MD    source.md", text)
                self.assertNotIn("WARN", text)
                self.assertIn("AUTO MD    source.md", self.run_pdfmd("--newest", "--to", "html"))
                self.assertIn("AUTO MD    source.md", self.run_pdfmd("#part", "--to", "html"))

    def test_an_output_changed_by_hand_is_a_source_again(self):
        copy = self.export()
        copy.write_text(copy.read_text(encoding="utf-8") + "\nMine.\n", encoding="utf-8")
        later = self.source.stat().st_mtime + 60
        os.utime(copy, (later, later))
        self.assertIn("AUTO MD    copy.md", self.run_pdfmd("--to", "html"))

    def test_no_auto_priority_still_lists_every_file(self):
        self.export()
        self.assertIn("Multiple Markdown files found: copy.md, source.md",
                      self.run_pdfmd("--no-auto", "priority", "--to", "html", code=1))

    def test_a_folder_with_outputs_only_stops_and_a_named_one_builds(self):
        self.export()
        self.export("sub/deep.md")
        self.source.rename(self.root / "source.md")
        for arguments in (("--to", "html"), ("-r", "--to", "html"), ("-r", ".", "--recursive", "--to", "html")):
            with self.subTest(arguments=arguments):
                text = self.run_pdfmd(*arguments, code=1)
                self.assertIn("written by pdfmd itself: copy.md", text)
        self.assertIn("would stop", self.run_pdfmd("--which", code=1))
        self.run_pdfmd("copy.md", "--to", "html")
        self.run_pdfmd("copy", "--to", "html")
        self.run_pdfmd("-r", "copy.md", "--to", "html", "-o", "book.html")
        self.assertIn("From the source.", (self.work / "book.html").read_text(encoding="utf-8"))

    def test_a_report_leaves_it_out_and_says_so(self):
        self.write("second.md", "# Second\n\nMore.\n")
        self.export()
        text = self.run_pdfmd("-r", "--to", "html", "-o", "book.html")
        self.assertIn("NOTE  skipped built outputs: copy.md", text)
        self.assertEqual((self.work / "book.html").read_text(encoding="utf-8").count("From the source."), 1)
        self.run_pdfmd("-r", "source.md", "copy.md", "--to", "html", "-o", "both.html")
        self.assertEqual((self.work / "both.html").read_text(encoding="utf-8").count("From the source."), 2)

    def test_a_report_does_not_take_its_own_last_output(self):
        self.write("second.md", "# Second\n\nMore.\n")
        for _ in range(2):
            self.run_pdfmd("-r", "--to", "gfm", "-o", "book.md", "--no-backup")
        self.assertEqual((self.work / "book.md").read_text(encoding="utf-8").count("From the source."), 1)


if __name__ == "__main__":
    unittest.main()
