"""Failed builds identify earlier outputs that they left unchanged."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
BAD_YAML = "---\ntitle: [\n---\n\nBody.\n"
GOOD = "# First\n\nBody.\n\n# Second\n\nMore body.\n"


class StaleOutputs(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-stale-")
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name).resolve()
        self.env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1", "PDFMD_NO_SOFFICE": "1"}

    def write(self, name, text=GOOD):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return path

    def earlier(self, name):
        output = self.write(name, "earlier output\n")
        os.utime(output, (1600000000, 1600000000))
        return output

    def command(self, command, *args):
        return subprocess.run([sys.executable, *command, "--path-style", "relative", *args], cwd=self.folder,
                              env=self.env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=120)

    def build(self, *args):
        return self.command([str(ROOT / "scripts" / "pdfmd")], *args)

    def notes(self, done):
        phrase = "is from an earlier build"
        self.assertNotIn(phrase, done.stdout)
        return [line for line in done.stderr.splitlines() if phrase in line]

    def assert_stale(self, done, output, before):
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "earlier output\n")
        self.assertEqual(output.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(output.stat().st_size, before.st_size)
        written = datetime.fromtimestamp(before.st_mtime).strftime("%Y-%m-%d %H:%M")
        self.assertEqual(self.notes(done), [
            f"NOTE  {output.name} is from an earlier build (written {written}) "
            "and is out of date: this build failed"
        ], done.stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc to reach the Office route")
    def test_office_timeout_uses_the_single_build_failure_path(self):
        self.write("report.docx", "synthetic office input")
        output = self.earlier("chosen.pdf")
        script = """
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_engines import tools

def synthetic_converter(command, **options):
    return tools.run_soffice([sys.executable, "-c", "import time; time.sleep(30)"], **options)

with patch.object(pdfmd, "resolve_soffice", return_value=sys.executable), \
        patch.object(pdfmd, "run_soffice", side_effect=synthetic_converter), \
        patch.object(tools, "soffice_limit", return_value=0.1):
    pdfmd.main()
"""
        before = output.stat()
        done = self.command(["-c", script, str(ROOT)], "report.docx", "-o", output.name, "-q")
        self.assertIn("and was stopped", done.stdout + done.stderr)
        self.assert_stale(done, output, before)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_writer_failure_success_missing_and_numbered_output(self):
        source = self.write("report.md", BAD_YAML)
        output = self.earlier("chosen.html")
        before = output.stat()
        self.assert_stale(self.build(source.name, "-o", output.name, "-q"), output, before)
        for args in (("-o", "missing.html"), ("-o", output.name, "--no-rewrite")):
            with self.subTest(args=args):
                done = self.build(source.name, *args)
                self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(self.notes(done), [])
        self.assertEqual(output.stat().st_mtime_ns, before.st_mtime_ns)
        self.write(source.name)
        done = self.build(source.name, "-o", output.name)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.notes(done), [])
        self.assertIn("More body", output.read_text(encoding="utf-8"))

        old = self.earlier(output.name).stat()
        done = self.build(source.name, "-o", output.name, "--strict", "--max-output-mb", "0.00001")
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("output budget", done.stdout + done.stderr)
        self.assertNotEqual(output.stat().st_mtime_ns, old.st_mtime_ns)
        self.assertEqual(self.notes(done), [])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_partial_build_checks_its_resolved_output(self):
        source = self.write("report.md")
        output = self.earlier("partial.html")
        before = output.stat()
        done = self.build(source.name, "--section", "Second", "-o", output.name,
                          "--include-in-header=missing-header.html")
        self.assert_stale(done, output, before)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("lualatex"), "needs Pandoc and LuaLaTeX")
    def test_failed_pdf_stage_names_the_previous_picture(self):
        source = self.write("report.md")
        for mode, formats, picture in (((), "png", "report.png"), (("-b",), "pdf,svg", "report.svg")):
            with self.subTest(mode=mode, formats=formats):
                output = self.earlier(picture)
                before = output.stat()
                done = self.build(*mode, source.name, "--to", formats, "-e", "lualatex",
                                  "--from", "not_a_pandoc_reader")
                self.assertIn("not_a_pandoc_reader", done.stdout + done.stderr)
                self.assert_stale(done, output, before)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_batch_only_names_the_failed_files_output(self):
        self.write("good.md")
        self.write("bad.md", BAD_YAML)
        for jobs in ("1", "2"):
            with self.subTest(jobs=jobs):
                good = self.earlier("good.html")
                bad = self.earlier("bad.html")
                before = bad.stat()
                done = self.build("-b", "-j", jobs, "good.md", "bad.md", "-t", "html")
                self.assertIn("More body", good.read_text(encoding="utf-8"), done.stdout + done.stderr)
                self.assert_stale(done, bad, before)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_both_report_routes_use_the_report_destination(self):
        self.write("01.md", BAD_YAML)
        self.write("02.md")
        output = self.earlier("book.html")
        before = output.stat()
        for mode in ("route", "patch"):
            with self.subTest(mode=mode):
                self.write("project.yaml", f"pdfmd-options: {{report-build: {mode}}}\n")
                done = self.build("-r", "01.md", "02.md", "-t", "html", "-y", "project.yaml")
                self.assert_stale(done, output, before)

    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_direct_typst_failure_keeps_the_pdf(self):
        source = self.write("report.typ", "#unknown-stale-output-test()\n")
        output = self.earlier("report.pdf")
        before = output.stat()
        self.assert_stale(self.build(source.name, "-e", "typst"), output, before)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("typst") and shutil.which("xelatex"),
                         "needs Pandoc, Typst and XeLaTeX")
    def test_all_engines_fail_before_the_note(self):
        source = self.write("report.md")
        output = self.earlier("report.pdf")
        before = output.stat()
        script = """
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
import pdfmd
import pdfmd_build

def failed_engine(command, engine, *args, **kwargs):
    print(f"Engine tried: {engine}", file=sys.stderr)
    return subprocess.CompletedProcess(command, 1, "", "synthetic engine failure")

with patch.object(pdfmd_build, "run_engine_command", side_effect=failed_engine):
    pdfmd.main()
"""
        done = self.command(["-c", script, str(ROOT)], source.name, "-e", "xelatex,typst",
                            "--engine-fallback", "on", "--no-cache", "--no-auto", "mainfont", "unicode", "texpackages")
        self.assertIn("Engine tried: xelatex", done.stderr)
        self.assertIn("Engine tried: typst", done.stderr)
        self.assert_stale(done, output, before)
