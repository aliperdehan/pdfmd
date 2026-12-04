"""Parts syntax is detected across all inputs while the scaffold supplies settings."""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
PANDOC = shutil.which("pandoc")
PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg==")


@unittest.skipUnless(PANDOC, "needs Pandoc")
class PartsFilters(unittest.TestCase):
    def test_table_repair_preserves_selected_section_boundaries(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "parts").mkdir()
            (folder / "report.md").write_text(
                "---\ntitle: Report\npdfmd-options: {parts: auto}\n---\n", encoding="utf-8")
            part = (folder / "parts" / "10-results.md")
            part.write_text(
                "---\ntitle: Part\n---\n\n# Results\n\n"
                "| First | Table |\n| a | b |\n\n| Second | Table |\n| c | d |\n\n"
                "## Sampling\n\nSelected prose survives the repair.\n\n"
                "| In | Section |\n| e | f |\n\n"
                "## Analysis\n\nLater prose stays out.\n", encoding="utf-8")
            for writer, extension in (("html", "html"), ("latex", "tex")):
                with self.subTest(writer=writer):
                    output = folder / f"out.{extension}"
                    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"),
                                           "report##sampling", "--from", "markdown", "--table-repair", "header",
                                           "--to", writer, "-o", str(output), "--no-stamp", "--no-backup",
                                           "--no-auto", "crossref"], cwd=folder, capture_output=True,
                                          encoding="utf-8", timeout=60)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    result = output.read_text(encoding="utf-8")
                    self.assertIn("Selected prose survives the repair.", result)
                    if writer == "html":
                        self.assertIn('<h2 id="sampling">Sampling</h2>', result)
                        self.assertIn("<td>e</td>", result)
                        self.assertNotIn("<td>d</td>", result)
                    else:
                        self.assertIn(r"\subsection{Sampling}", result)
                        self.assertIn(r"e & f", result)
                        self.assertNotIn(r"c & d", result)
                    self.assertNotIn("Later prose stays out.", result)

    def test_ascii_repair_preserves_selected_section_boundaries(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "parts").mkdir()
            (folder / "report.md").write_text(
                "---\ntitle: Report\npdfmd-options: {parts: auto}\n---\n", encoding="utf-8")
            ascii_table = ("+----------------+\n| Name | Origin |\n+----------------+\n"
                           "| Model | Africa |\n|       | continuation |\n+----------------+\n")
            psql_table = " Name | Origin\n------+-------\n Model | Africa\n"
            for table, heading, selector, title in (
                (ascii_table + "\n", "## Sampling", "report##sampling", "Sampling"),
                (psql_table, "## A | B", "report##a-b", "A"),
            ):
                part = f"# Results\n\n{table}{heading}\n\nSelected prose.\n\n"
                part += "| In | Section |\n| e | f |\n\n## Analysis\n\nLater prose.\n"
                (folder / "parts" / "10-results.md").write_text(part, encoding="utf-8")
                for writer, extension in (("html", "html"), ("latex", "tex")):
                    with self.subTest(writer=writer, selector=selector):
                        output = folder / f"out.{extension}"
                        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"),
                                               selector, "--from", "markdown", "--table-repair", "header",
                                               "--to", writer, "-o", str(output), "--no-stamp", "--no-backup",
                                               "--no-auto", "crossref"], cwd=folder, capture_output=True,
                                              encoding="utf-8", timeout=60)
                        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                        self.assertIn("table-ascii" if table == ascii_table + "\n" else "table-separator",
                                      done.stdout + done.stderr)
                        result = output.read_text(encoding="utf-8")
                        for expected in (title, "Selected prose.", "<td>e</td>" if writer == "html" else "e & f"):
                            self.assertIn(expected, result)
                        if selector == "report##a-b":
                            heading_start = '<h2 id="a-b">A | B</h2>' if writer == "html" else r"\subsection{A"
                            self.assertIn(heading_start, result)
                        self.assertNotIn("Analysis", result)
                        self.assertNotIn("Later prose.", result)
                        self.assertNotIn("continuation", result)
                        self.assertNotIn("Africa", result)

    def test_parts_apply_enabled_embeds_and_non_obsidian_wikilinks(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / ".pdfmd").mkdir()
            (folder / "parts").mkdir()
            config = folder / ".pdfmd" / "config.yaml"
            (folder / "report.md").write_text("Introduction.\n", encoding="utf-8")
            (folder / "parts" / "10-note.md").write_text("See [[Note|Alias]].\n\n![[Photo.PNG|an image]]\n", encoding="utf-8")
            (folder / "Photo.PNG").write_bytes(PIXEL)

            def build(writer, enabled):
                state = "true" if enabled else "false"
                config.write_text("options:\n  parts: auto\n  flavour: pandoc\n  office: {latex: off}\n"
                                  f"  flavour-overrides: {{embeds: {state}, wikilinks: {state}}}\n", encoding="utf-8")
                output = folder / f"output.{writer}"
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "report.md",
                                       "--to", writer, "-o", str(output), "--no-stamp", "--no-backup"],
                                      cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                return output

            html = build("html", True).read_text(encoding="utf-8")
            self.assertIn("See Alias.", html)
            self.assertIn('src="Photo.PNG"', html)
            self.assertNotIn('href=', html)
            with zipfile.ZipFile(build("docx", True)) as archive:
                self.assertTrue(any(archive.read(name) == PIXEL for name in archive.namelist() if name.startswith("word/media/")))
            disabled = build("html", False).read_text(encoding="utf-8")
            # Pandoc 3.1.3 drops the exclamation mark before brackets that are not an image.
            plain = subprocess.run([PANDOC, "-f", "markdown", "-t", "html"],
                                   input="See [[Note|Alias]].\n\n![[Photo.PNG|an image]]\n",
                                   cwd=folder, capture_output=True, encoding="utf-8", timeout=60, check=True)
            self.assertEqual(disabled, "<p>Introduction.</p>\n" + plain.stdout)
            self.assertNotIn("<img", disabled)
            self.assertNotIn("<a ", disabled)

    def build_with_disabled_part_syntax(self, writer, *, existing_note=False):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        folder = Path(scratch.name)
        (folder / "parts").mkdir()
        (folder / ".pdfmd").mkdir()
        # Each part resolves its own flavour. The project config supplies the same overrides to both files.
        (folder / ".pdfmd" / "config.yaml").write_text(
            "options:\n  parts: auto\n  flavour: pandoc\n  office: {latex: off}\n"
            "  flavour-overrides: {embeds: false, wikilinks: false}\n", encoding="utf-8")
        (folder / "report.md").write_text("Introduction.\n", encoding="utf-8")
        (folder / "parts" / "10-note.md").write_text(
            "See [[Note|Alias]] and [[Missing Note]].\n\n![[Photo.PNG|an image]]\n",
            encoding="utf-8")
        (folder / "Photo.PNG").write_bytes(PIXEL)
        if existing_note:
            (folder / "Note.md").write_bytes(b"Existing note contents.\r\n")
        before = {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}
        output = folder / f"output.{writer}"
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), "report.md",
             "--to", writer, "-o", output.name, "--no-stamp", "--no-backup"],
            cwd=folder, capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual({path for path in folder.rglob("*") if path.is_file()}, {*before, output})
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        return output

    def test_disabled_wikilinks_in_parts_preserve_an_existing_note(self):
        html = self.build_with_disabled_part_syntax("html", existing_note=True).read_text(encoding="utf-8")
        self.assertIn("See [[Note|Alias]] and [[Missing Note]].", html)
        self.assertIn("[[Photo.PNG|an image]]", html)
        self.assertNotIn("Existing note contents.", html)
        self.assertNotIn("<a ", html)
        self.assertNotIn("<img", html)

    def test_disabled_wikilinks_and_embeds_in_docx_parts_remain_literal(self):
        output = self.build_with_disabled_part_syntax("docx")
        with zipfile.ZipFile(output) as archive:
            document = ElementTree.fromstring(archive.read("word/document.xml"))
            self.assertFalse(any(name.startswith("word/media/") for name in archive.namelist()))
        word = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        text = "".join(node.text or "" for node in document.findall(".//w:t", word))
        self.assertIn("See [[Note|Alias]] and [[Missing Note]].", text)
        self.assertIn("[[Photo.PNG|an image]]", text)
        self.assertIsNone(document.find(".//w:hyperlink", word))
        self.assertIsNone(document.find(".//w:drawing", word))

    def test_parts_receive_caption_and_linebreak_filters_with_scaffold_settings(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as scratch:
                folder = Path(scratch)
                (folder / "parts").mkdir()
                (folder / "report.md").write_text(
                    "---\ntitle: Report\npdfmd-options:\n  parts: auto\n"
                    f"  table-captions: {'on' if enabled else 'off'}\n"
                    f"  linebreak: {'true' if enabled else 'false'}\n---\n\nLead.\n", encoding="utf-8")
                (folder / "parts" / "10-results.md").write_text(
                    "# Results\n\n**Table 1: Measurements**\n\n"
                    "| a | b |\n|---|---|\n| one<br>two | value |\n", encoding="utf-8")
                env = {**os.environ, "XDG_CONFIG_HOME": str(folder / "config"),
                       "XDG_CACHE_HOME": str(folder / "cache"), "XDG_DATA_HOME": str(folder / "data"),
                       "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "report.md",
                                       "--to", "latex", "-o", "out.tex", "--no-stamp", "--no-backup",
                                       "--no-auto", "crossref", "--verbose"], cwd=folder, env=env,
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                tex = (folder / "out.tex").read_text(encoding="utf-8")
                for rendered, command in ((r"\caption{Measurements}", "table_caption.lua"),
                                           (r"\strut one}\hbox{\strut two}", "linebreak.lua")):
                    with self.subTest(filter=command):
                        if enabled:
                            self.assertIn(rendered, tex)
                            self.assertIn(command, done.stderr)
                        else:
                            self.assertNotIn(rendered, tex)
                            self.assertNotIn(command, done.stderr)
