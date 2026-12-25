"""`--dry-run` in words: it never writes, and a command that cannot preview refuses it."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

PANDOC = shutil.which("pandoc")
ROOT = Path(__file__).resolve().parents[1]


class DryRun(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve() / "p"
        self.folder.mkdir()
        for name, text in (("a.md", "# A\n"), ("b.md", "# B\n"), ("metadata.yaml", "toc: true\n"), ("a.html", "mine")):
            (self.folder / name).write_text(text, encoding="utf-8")

    def files(self):
        return {path.relative_to(self.folder).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.folder.rglob("*") if path.is_file()}

    def run_pdfmd(self, *words, code=0):
        before = self.files()
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *words], cwd=self.folder, capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ})
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertEqual(self.files(), before, "a dry run writes nothing")
        return done

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_one_document_in_words(self):
        for words in (("a.md", "-t", "html", "--dry-run"), ("--dry-run", "a", "-t", "html"), ("a.md", "-t", "html", "--dry-run", "-q")):
            with self.subTest(words=words):
                self.assertEqual(self.run_pdfmd(*words).stdout.splitlines(), [
                    "DRY RUN  nothing is written", "  reads     a.md", "  writes    a.html  (is there already and would be replaced)",
                    "  found     metadata: metadata.yaml"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_report_and_a_new_file(self):
        said = self.run_pdfmd("--dry-run", "-r", "a.md", "b.md", "-o", "r.html").stdout.splitlines()
        self.assertEqual(said[1:3], ["  reads     a.md, b.md", "  writes    r.html"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_json_plan_is_the_same_as_before(self):
        done = self.run_pdfmd("a.md", "-t", "html", "--json", "--dry-run")
        self.assertIn('"dry_run": true', done.stdout)
        self.assertNotIn("DRY RUN", done.stdout + done.stderr)

    def test_what_cannot_be_previewed_is_refused(self):
        for words, said in ((("--dry-run",), "needs the name of a document"), (("-b", "a.md", "b.md", "--dry-run"), "one document"),
                            (("a.md", "b.md", "--dry-run"), "one document"), (("a.md", "-o", "-", "--dry-run"), "file destination"),
                            (("--untrust", "x", "--dry-run"), "no preview for --untrust"),
                            (("--clear-cache", "all", "--dry-run"), "no preview for --clear-cache")):
            with self.subTest(words=words):
                self.assertIn(said, self.run_pdfmd(*words, code=1).stderr)

    def test_every_command_is_sorted(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.remove, str(ROOT / "lib"))
        from pdfmd_result import _NON_BUILD, dry_run

        harmless = {"api", "serve", "expand_calc", "ascii_stdio", "view", "completion", "cache_info", "check_docx", "check_dependencies", "last_build",
                    "history", "history_diff", "check_fonts", "presets", "kits", "which", "check_source", "doc", "setup", "list_parts"}
        sorted_ones = [*dry_run.OWN, *dry_run.WRITES, *harmless]
        self.assertEqual(sorted(sorted_ones), sorted(set(sorted_ones)))
        self.assertEqual(set(_NON_BUILD) - set(sorted_ones), set(), "a new command: does it write, and does it know --dry-run?")


if __name__ == "__main__":
    unittest.main()
