"""Bare `pdfmd` and `-r` leave out a Markdown file that pdfmd made from another document of the
same choice (by the build records). A named file always builds, and an output whose source is elsewhere is a document like any other."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent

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

    def proposed(self):
        """The document that Colophon and the studio propose for the folder, and the ones they offer when there is a tie."""
        answer = json.loads(self.run_pdfmd("--api", "GET", "/api/project"))
        return answer["main"], answer["mainCandidates"]

    def test_the_studio_proposes_what_a_bare_run_builds(self):
        for extra in ((), ("--cache-location", "document")):
            with self.subTest(extra=extra):
                copy = self.export("copy.md", *extra)
                self.assertEqual(self.proposed(), ("source.md", []))
        copy.write_text(copy.read_text(encoding="utf-8") + "\nMine.\n", encoding="utf-8")
        os.utime(copy, (self.source.stat().st_mtime + 60,) * 2)
        self.assertEqual(self.proposed(), ("copy.md", []), "changed by hand: a source again")

    def test_the_studio_does_not_offer_a_copy_in_a_tie(self):
        self.export()
        self.write("other.md", "Other.\n")
        self.write(".pdfmd/ranking.yaml", "by: [priority]\n")
        self.assertEqual(self.proposed(), (None, ["other.md", "source.md"]))

    def test_the_studio_proposes_a_copy_whose_source_is_not_a_choice(self):
        self.source.write_text("---\npriority: never\n---\n\n# Source\n", encoding="utf-8")
        self.export()
        self.assertEqual(self.proposed(), ("copy.md", []))
        self.assertIn("builds copy.md", self.run_pdfmd("--which"))
        self.source.rename(self.root / "source.md")
        self.write("aaa.md", "Older.\n")
        os.utime(self.work / "aaa.md", (1, 1))
        self.assertEqual(self.proposed(), ("copy.md", []), "its source is elsewhere")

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

    def convert(self, name, output, text="Converted."):
        """An HTML file outside the folders under test, converted into one of them."""
        page = self.root / name
        page.write_text(f"<h1>{page.stem}</h1><p>{text}</p>", encoding="utf-8")
        self.run_pdfmd(str(page), "--to", "gfm", "-o", output)
        return self.work / output

    def test_a_report_keeps_chapters_converted_from_elsewhere(self):
        (self.work / "book").mkdir()
        self.convert("one.html", "book/ch1.md", "First chapter.")
        for case in ("converted only", "beside a written one"):
            with self.subTest(case=case):
                text = self.run_pdfmd("-r", "book", "--to", "html", "-o", "r.html")
                self.assertNotIn("skipped", text)
                self.assertIn("First chapter.", (self.work / "r.html").read_text(encoding="utf-8"))
            self.write("book/ch2.md", "# Two\n\nBy hand.\n")
        self.assertIn("By hand.", (self.work / "r.html").read_text(encoding="utf-8"))

    def test_a_copy_goes_only_with_its_source_in_the_report(self):
        self.export()
        self.write("second.md", "# Second\n\nMore.\n")
        text = self.run_pdfmd("-r", ".", "-i", "source.md", "--to", "html", "-o", "book.html")
        self.assertNotIn("skipped built outputs", text)
        self.assertIn("From the source.", (self.work / "book.html").read_text(encoding="utf-8"))

    def test_a_bare_run_picks_a_converted_document_beside_a_readme(self):
        self.source.rename(self.work / "README.md")
        paper = self.convert("Paper.html", "paper.md")
        later = (self.work / "README.md").stat().st_mtime + 60
        os.utime(paper, (later, later))
        text = self.run_pdfmd("--to", "html")
        self.assertIn("AUTO MD    paper.md", text)
        self.assertIn("2 Markdown files have no priority set", text)
        self.assertEqual(text.count("paper.md was written by pdfmd itself"), 1, text)
        self.assertIn("builds paper.md", self.run_pdfmd("--which"))
        self.assertNotIn("does nothing", self.run_pdfmd("--newest", "--to", "html"))

    def test_newest_is_not_called_useless_when_one_file_is_left(self):
        self.export()
        text = self.run_pdfmd("--newest", "--to", "html")
        self.assertIn("AUTO MD    source.md", text)
        self.assertNotIn("--newest", text)

    def test_a_record_without_source_lines_names_its_document(self):
        self.export()
        for path in (self.root / "cache").rglob("*.log"):
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            self.assertTrue(any(line.startswith("source:") for line in lines))
            path.write_text("".join(line for line in lines if not line.startswith("source:")), encoding="utf-8")
        self.assertIn("AUTO MD    source.md", self.run_pdfmd("--to", "html"))

    def test_the_output_of_a_report_goes_with_any_of_its_inputs(self):
        self.write("second.md", "# Second\n\nMore.\n")
        self.run_pdfmd("-r", "--to", "gfm", "-o", "book.md")
        self.source.rename(self.root / "source.md")
        text = self.run_pdfmd("-r", "--to", "html", "-o", "book.html")
        self.assertIn("NOTE  skipped built outputs: book.md", text)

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
