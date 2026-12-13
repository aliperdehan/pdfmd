"""Parts mode and `doc#section` build with every engine, the soffice route (Pandoc -> .docx -> LibreOffice) too."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
SOFFICE = shutil.which("soffice") or ("/Applications/LibreOffice.app/Contents/MacOS/soffice"
                                      if Path("/Applications/LibreOffice.app/Contents/MacOS/soffice").exists() else None)


@unittest.skipUnless(shutil.which("pandoc") and SOFFICE and shutil.which("pdftotext"),
                     "needs Pandoc, LibreOffice and pdftotext")
@unittest.skipIf(os.environ.get("CODEX_SANDBOX"), "LibreOffice crashes under the Codex sandbox")
class SofficeParts(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name).resolve()
        parts = self.root / "parts"
        parts.mkdir()
        (self.root / "report.md").write_text("---\ntitle: Report\npdfmd-options:\n  parts: auto\n---\n\nLead.\n",
                                             encoding="utf-8")
        (parts / "10-introduction.md").write_text("# Introduction\n\nIntro words.\n", encoding="utf-8")
        (parts / "20-methods.md").write_text("# Methods\n\nMethod words.\n\n## Sampling\n\nSampling words.\n",
                                             encoding="utf-8")

    def build(self, request, output):
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), request, "-e", "soffice", "-o", output],
                              cwd=self.root, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return subprocess.run(["pdftotext", str(self.root / output), "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout

    def test_the_whole_split_document(self):
        text = self.build("report", "full.pdf")
        for word in ("Intro words.", "Method words.", "Sampling words."):
            self.assertIn(word, text)

    def test_one_part_and_one_heading_inside_a_part(self):
        text = self.build("report#methods", "part.pdf")
        self.assertIn("Method words.", text)
        self.assertNotIn("Intro words.", text)
        text = self.build("report#sampling", "heading.pdf")
        self.assertIn("Sampling words.", text)
        self.assertNotIn("Method words.", text)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class BridgeDocument(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def docx(self, source, options, parts=()):
        import pdfmd

        with mock.patch.object(pdfmd, "pandoc_working_directory", return_value=self.root), \
                mock.patch.object(pdfmd, "CITEPROC_DISABLED", False):
            captured = {}

            def inspect_docx(intermediate, output, verbose):
                with ZipFile(intermediate) as archive:
                    captured["document"] = archive.read("word/document.xml").decode("utf-8")
                return subprocess.CompletedProcess([], 0, "", "")

            result = pdfmd.convert_via_soffice_bridge(
                source, self.root / "out.pdf", "markdown", [], [], options, [],
                ROOT / "lib" / "pdfmd_lua" / "csv_table.lua", None, False, part_files=parts, converter=inspect_docx)
        self.assertEqual(result.returncode, 0, result.stderr)
        return captured["document"]

    def test_explicit_citeproc_runs_before_the_fullcite_filter_and_toc_is_forwarded(self):
        source = self.root / "report.md"
        source.write_text("---\nreferences:\n- {id: book, type: book, title: The Full Title}\n---\n"
                          "\n# Report\n\nBefore [@book]{.fullcite} after.\n", encoding="utf-8")
        for options in (["--toc"], ["--toc", "--citeproc"]):
            with self.subTest(options=options):
                xml = self.docx(source, options)
                self.assertIn("TOC ", xml)
                self.assertLess(xml.index("Before"), xml.index("The Full Title"))
                self.assertLess(xml.index("The Full Title"), xml.index("after."))
                self.assertEqual(xml.count("The Full Title"), 1)

    def test_places_full_references_from_parts(self):
        source = self.root / "report.md"
        source.write_text("---\nreferences:\n- {id: book, type: book, title: The Part Title}\n---\n"
                          "\nScaffold.\n", encoding="utf-8")
        part = self.root / "10-first.md"
        part.write_text("In the part [@book]{.fullcite} followed by text.\n", encoding="utf-8")
        xml = self.docx(source, [], [part])
        self.assertEqual(xml.count("The Part Title"), 1)
        self.assertLess(xml.index("In the part"), xml.index("The Part Title"))
        self.assertLess(xml.index("The Part Title"), xml.index("followed by text."))

    def test_early_cell_filter_reads_a_tagged_table_in_the_second_part(self):
        import pdfmd

        source = self.root / "report.md"
        first = self.root / "10-first.md"
        second = self.root / "20-second.md"
        source.write_text("Scaffold.\n", encoding="utf-8")
        first.write_text("First part.\n", encoding="utf-8")
        table = "| A | B |\n|---|---|\n| <c> Centred | Value |\n"
        for text in (table, pdfmd.cell_tags_text(table, source, [], "second", reader="markdown")):
            with self.subTest(text=text):
                second.write_text(text, encoding="utf-8")
                xml = self.docx(source, [], [first, second])
                self.assertRegex(xml, r'(?s)<w:jc w:val="center"\s*/>.*?Centred')

    def test_a_partial_bridge_build_excludes_the_only_tagged_table(self):
        (self.root / "report.md").write_text(
            "---\ntitle: Report\npdfmd-options: {parts: auto, office: {latex: off}}\n---\n\nScaffold.\n",
            encoding="utf-8")
        parts = self.root / "parts"
        parts.mkdir()
        (parts / "10-introduction.md").write_text("# Introduction\n\nEarlier prose.\n", encoding="utf-8")
        (parts / "20-methods.md").write_text(
            "# Methods\n\n## Overview\n\nSelected prose.\n\n## Results\n\n"
            "| A | B |\n|---|---|\n| <c> Tagged result | Value |\n", encoding="utf-8")
        script = """
import sys
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, sys.argv.pop(1))
import pdfmd
import pdfmd_bridge

def capture_docx(intermediate, output, verbose):
    with ZipFile(intermediate) as archive:
        output.with_suffix(".xml").write_bytes(archive.read("word/document.xml"))
    output.write_bytes(b"%PDF-1.4 stand-in")
    return True, ""

with patch.object(pdfmd, "resolve_soffice", return_value=sys.executable), patch.object(
        pdfmd_bridge, "run_soffice_convert", side_effect=capture_docx):
    pdfmd.main()
"""
        for request, stem in (("report", "full"), ("report#overview", "partial")):
            with self.subTest(request=request):
                done = subprocess.run(
                    [sys.executable, "-c", script, str(ROOT), request, "-e", "soffice", "-o", f"{stem}.pdf",
                     "--no-shrink", "--no-backup", "--no-stamp", "--no-stamp-pdf-metadata"],
                    cwd=self.root, env={**os.environ, "PDFMD_CONFIG": "off"},
                    capture_output=True, encoding="utf-8", timeout=40)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                xml = (self.root / f"{stem}.xml").read_text(encoding="utf-8")
                self.assertIn("Selected prose.", xml)
                if stem == "full":
                    self.assertIn("Earlier prose.", xml)
                    self.assertRegex(xml, r'(?s)<w:jc w:val="center"\s*/>.*?Tagged result')
                else:
                    self.assertNotIn("Earlier prose.", xml)
                    self.assertNotIn("Tagged result", xml)
                    self.assertNotIn("<w:tbl>", xml)


@unittest.skipUnless(shutil.which("pdftotext"), "needs pdftotext")
class NativeParts(unittest.TestCase):
    """The built-in renderer (no Pandoc on the PATH) joins the parts and cuts the section itself."""

    def build(self, request, output):
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), request, "-o", output],
                              cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PATH": "/nonexistent", "PDFMD_CONFIG": ""})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return subprocess.run(["pdftotext", str(self.root / output), "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout

    setUp = SofficeParts.setUp

    def test_the_whole_split_document_a_part_and_a_heading(self):
        self.addCleanup(self._directory.cleanup)
        text = self.build("report", "full.pdf")
        for word in ("Lead.", "Intro words.", "Method words.", "Sampling words."):
            self.assertIn(word, text)
        text = self.build("report#methods", "part.pdf")
        self.assertIn("Method words.", text)
        self.assertNotIn("Intro words.", text)
        text = self.build("report#sampling", "heading.pdf")
        self.assertIn("Sampling words.", text)
        self.assertNotIn("Method words.", text)
        self.assertEqual([item.name for item in self.root.iterdir() if item.name.startswith(".")], [])


if __name__ == "__main__":
    unittest.main()
