"""Bare `pdfmd` and `-r` leave out a Markdown file that the build records say pdfmd wrote; a named file always builds,
and so does a written file that is the only document of its folder (not with `-r`)."""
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

WRITTEN = "was written by pdfmd itself"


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

    def test_a_converted_document_builds_without_a_name(self):
        self.source.rename(self.root / "source.md")
        self.write("x.html", "<h1>Source</h1><p>Text.</p><h2>Part</h2><p>More.</p>")
        self.run_pdfmd("x.html", "--to", "gfm")
        text = self.run_pdfmd("--which")
        self.assertIn("builds x.md, the only Markdown file", text)
        self.assertEqual(text.count(WRITTEN), 1, text)
        for arguments in ((), ("--newest",), ("#part",)):
            with self.subTest(arguments=arguments):
                text = self.run_pdfmd(*arguments, "--to", "html")
                self.assertIn("AUTO MD    x.md", text)
                self.assertEqual(text.count("x.md was written by pdfmd itself"), 1, text)
        self.assertNotIn(WRITTEN, self.run_pdfmd("--to", "html", "--mute", "input-written"))
        self.assertNotIn(WRITTEN, self.run_pdfmd("x.md", "--to", "html"))
        self.assertNotIn(WRITTEN, self.run_pdfmd("x", "--to", "html"))

    def test_one_written_file_beside_one_source_gives_no_note(self):
        self.export()
        self.assertNotIn(WRITTEN, self.run_pdfmd("--to", "html"))

    def test_two_written_files_alone_are_ranked_as_any_two(self):
        self.export("one.md")
        two = self.export("two.md")
        later = two.stat().st_mtime + 60
        os.utime(two, (later, later))
        self.source.rename(self.root / "source.md")
        self.assertIn("builds two.md", self.run_pdfmd("--which"))
        text = self.run_pdfmd("--to", "html")
        self.assertIn("AUTO MD    two.md", text)
        self.assertIn("2 Markdown files have no priority set", text)
        self.assertEqual(text.count(WRITTEN), 1, text)

    def test_a_document_that_is_never_does_not_push_the_output_out(self):
        self.export()
        self.source.write_text("---\npriority: never\n---\n# Source\n", encoding="utf-8")
        text = self.run_pdfmd("--to", "html")
        self.assertIn("AUTO MD    copy.md", text)
        self.assertIn(WRITTEN, text)
        self.assertIn("AUTO MD    source.md", self.run_pdfmd("--all", "--to", "html"))

    def test_a_report_of_outputs_only_stops_and_a_named_one_builds(self):
        self.export()
        self.export("sub/deep.md")
        self.source.rename(self.root / "source.md")
        for arguments in (("-r", "--to", "html"), ("-r", ".", "--recursive", "--to", "html")):
            with self.subTest(arguments=arguments):
                self.assertIn("written by pdfmd itself: copy.md", self.run_pdfmd(*arguments, code=1))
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
