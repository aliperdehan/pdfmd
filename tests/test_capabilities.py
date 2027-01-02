"""Per-format and per-engine option capability table, `/api/formats` exposure, and `option-ignored-by-writer` NOTE."""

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
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

PANDOC = shutil.which("pandoc")


class CapabilityTable(unittest.TestCase):
    """Unit checks that need no Pandoc."""

    def test_every_shipped_format_has_a_known_capability_entry(self):
        from pdfmd_routing.capabilities import OPTION_ORDER, format_options, supported_options
        from pdfmd_serve.core import export_formats

        known = set(OPTION_ORDER)
        for row in export_formats():
            words = row["pdfmd"]
            opts = format_options(words)
            self.assertIsInstance(opts, tuple)
            self.assertTrue(set(opts) <= known, (row["id"], opts))
            if words[0] == "-t":
                target = words[1]
                engine = words[words.index("-e") + 1] if "-e" in words else None
                self.assertIsNotNone(supported_options(target, engine), (row["id"], target, engine))

    def test_specific_writer_and_engine_capabilities_match_implementation(self):
        from pdfmd_routing.capabilities import supported_options

        # LaTeX PDF honours everything except self-contained
        latex = set(supported_options("pdf", "lualatex"))
        self.assertIn("paper", latex)
        self.assertIn("page-numbers", latex)
        self.assertIn("paragraph-spacing", latex)
        self.assertIn("header", latex)
        self.assertNotIn("self-contained", latex)

        # HTML honours self-contained, css, font, toc, number-sections; not paper/header/footer/page-numbers
        html = set(supported_options("html"))
        self.assertEqual(html, {"font", "fontsize", "toc", "number-sections", "css", "self-contained"})

        # DOCX honours paper, margins, font, fontsize, toc, number-sections, css; not header/footer/self-contained/page-numbers
        docx = set(supported_options("docx"))
        self.assertEqual(docx, {"paper", "margins", "font", "fontsize", "toc", "number-sections", "css"})

        # Built-in inkmd honours paper/margins/font/fontsize/header/footer; not toc/css/number-sections/self-contained
        inkmd = set(supported_options("pdf", "inkmd"))
        self.assertEqual(inkmd, {"paper", "margins", "font", "fontsize", "header", "footer"})

        # Plain text and JSON
        self.assertEqual(supported_options("txt"), ("toc",))
        self.assertEqual(supported_options("json"), ())
        # Unknown custom Lua writer returns None (never emits false positives)
        self.assertIsNone(supported_options("custom_writer.lua"))

    def test_ignored_cli_options_filters_explicit_flags_cleanly(self):
        from pdfmd_routing.capabilities import ignored_cli_options

        # For HTML, --paper and --header are ignored; --self-contained and --css are honoured
        ignored = ignored_cli_options(
            "html", None,
            paper_cli="a4", header_cli=True, self_contained=True, css_cli=["a.css"],
            variables=["papersize=a4", "mainfont=Georgia"], pandoc_options=["--toc"],
        )
        self.assertEqual(ignored, [("paper", "--paper"), ("header", "--header")])

        # For PDF with lualatex, --self-contained is ignored; --paper, --header, --no-page-numbers are honoured
        ignored_pdf = ignored_cli_options(
            "pdf", "lualatex",
            paper_cli="a4", header_cli=True, self_contained=True, page_numbers_cli=False,
            paragraph_spacing_cli=True,
        )
        self.assertEqual(ignored_pdf, [("self-contained", "--self-contained")])

        # For PDF with inkmd, --toc and --css are ignored
        ignored_ink = ignored_cli_options(
            "pdf", "inkmd",
            paper_cli="a4", css_cli=["a.css"], pandoc_options=["--toc", "--number-sections"],
        )
        self.assertEqual(ignored_ink, [("toc", "--toc"), ("number-sections", "--number-sections"), ("css", "--css")])

        # Unknown writer produces nothing
        self.assertEqual(ignored_cli_options("my_custom.lua", None, paper_cli="a4", header_cli=True), [])

    def test_serve_formats_api_exposes_options_per_format_and_program(self):
        from pdfmd_serve.core import Core

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc.md").write_text("# Hi\n", encoding="utf-8")
            studio = Core(root)
            self.addCleanup(studio.close)
            status, payload = studio.formats({}, {})
            self.assertEqual(status, 200)
            by_id = {row["id"]: row for row in payload["formats"]}
            self.assertIn("self-contained", by_id["html"]["options"])
            self.assertNotIn("paper", by_id["html"]["options"])
            self.assertIn("paper", by_id["docx"]["options"])
            self.assertNotIn("header", by_id["docx"]["options"])
            self.assertEqual(by_id["md"]["options"], [])
            # Programs carry per-engine capabilities without mutating shared entries across formats
            pdf_programs = {p["name"]: p["options"] for p in by_id["pdf"]["programs"]}
            self.assertIn("page-numbers", pdf_programs["lualatex"])
            self.assertNotIn("page-numbers", pdf_programs["weasyprint"])
            self.assertNotIn("toc", pdf_programs["inkmd"])
            docx_programs = {p["name"]: p["options"] for p in by_id["docx"]["programs"]}
            html_programs = {p["name"]: p["options"] for p in by_id["html"]["programs"]}
            self.assertIn("paper", docx_programs["pandoc"])
            self.assertNotIn("paper", html_programs["pandoc"])
            self.assertIn("self-contained", html_programs["pandoc"])

    def test_native_inkmd_cli_emits_note_and_respects_mute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "note.md").write_text("# Title\n\nHello.\n", encoding="utf-8")
            env = {**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1"}
            done = subprocess.run(
                [sys.executable, str(ROOT / "pdfmd.py"), "note.md", "-e", "inkmd", "--self-contained", "-o", "out.pdf"],
                cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("--self-contained has no effect for pdf (inkmd) output", done.stderr)

            muted = subprocess.run(
                [sys.executable, str(ROOT / "pdfmd.py"), "note.md", "-e", "inkmd", "--self-contained",
                 "--mute", "option-ignored-by-writer", "-o", "out2.pdf"],
                cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(muted.returncode, 0, muted.stdout + muted.stderr)
            self.assertNotIn("has no effect for", muted.stderr)


@unittest.skipUnless(PANDOC, "needs Pandoc")
class CapabilityCliNotes(unittest.TestCase):
    def test_html_and_docx_emit_note_only_for_ignored_cli_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc.md").write_text("---\npapersize: a4\n---\n\n# Hi\n\nBody.\n", encoding="utf-8")
            env = {**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1"}

            # Front-matter papersize alone emits no CLI note for HTML
            clean = subprocess.run(
                [sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "html", "-o", "clean.html"],
                cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            self.assertNotIn("has no effect for", clean.stderr)

            # Explicit CLI --paper and --header emit one NOTE for HTML and appear in --json
            noted = subprocess.run(
                [sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "html",
                 "--paper", "letter", "--header", "A,B,C", "--json", "-o", "noted.html"],
                cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(noted.returncode, 0, noted.stdout + noted.stderr)
            self.assertIn("--paper, --header have no effect for html output", noted.stderr)
            record = json.loads(noted.stdout)
            all_diags = [*record.get("notes", ()), *record.get("warnings", ()), *record.get("diagnostics", ())]
            self.assertTrue(any(item.get("id") == "option-ignored-by-writer" for item in all_diags), record)

            # For DOCX, --paper is honoured (no note), --self-contained is ignored (one note)
            docx_ok = subprocess.run(
                [sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "docx",
                 "--paper", "letter", "-o", "ok.docx"],
                cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(docx_ok.returncode, 0, docx_ok.stdout + docx_ok.stderr)
            self.assertNotIn("has no effect for", docx_ok.stderr)

            docx_note = subprocess.run(
                [sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "docx",
                 "--self-contained", "-o", "sc.docx"],
                cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(docx_note.returncode, 0, docx_note.stdout + docx_note.stderr)
            self.assertIn("--self-contained has no effect for docx output", docx_note.stderr)


if __name__ == "__main__":
    unittest.main()
