"""Collision probes and real writer builds for the opt-in MkDocs preset."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from pandoc_support import needs_pandoc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402
from pdfmd_flavours.mkdocs import admonitions  # noqa: E402


CORPUS = r'''---
title: Admonitions
abstract: |
  !!! note
      LiteralFront
---

!!!  NOTE   "Custom title"
    OuterBody

    ???+ tip
        InnerBody

    - InsideList

??? warning "Closed title"
    ClosedBody

!!! note ""
    UntitledBody

`!!! note` and $!!!$.

<!--
!!! note
    LiteralHtml
-->

$$
!!! note
    LiteralMath
$$

```text
!!! note
    LiteralFence
```

    !!! note
        LiteralIndent

\!!! note
    LiteralEscaped

!!! note unquoted
    LiteralMalformed

??? note "missing body"

AfterAdmonitions.
'''


class AdmonitionSyntax(unittest.TestCase):
    def test_a_list_code_block_keeps_admonition_spelling(self):
        text = '- Item\n\n      !!! note "literal example"\n          Code line\n'
        for mode in ("check", "native", "pandoc"):
            with self.subTest(mode=mode):
                self.assertEqual(admonitions(text, mode), text)

    def test_protected_examples_and_malformed_markers_stay_literal(self):
        expected = admonitions(CORPUS)
        self.assertEqual(expected.count("pdfmd-mkdocs-callout"), 4)
        for marker in ("LiteralFront", "LiteralHtml", "LiteralMath", "LiteralFence",
                       "LiteralIndent", "LiteralEscaped", "LiteralMalformed"):
            with self.subTest(marker=marker):
                raw = next(line for line in CORPUS.splitlines() if marker in line)
                self.assertIn(raw, expected.splitlines())
        self.assertIn('??? note "missing body"', expected)
        self.assertIn("`!!! note` and $!!!$.", expected)
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                self.assertEqual(admonitions(CORPUS.replace("\n", newline)), expected.replace("\n", newline))

    def test_tab_indentation_and_quoted_title(self):
        text = '!!!\tNOTE\t"A \\"quoted\\" title"\n\tTabBody\n\n???+ tip ""\n    EmptyTitleBody\n'
        self.assertIn('title="A%20%22quoted%22%20title"', admonitions(text))
        self.assertIn('title="" fold="open"', admonitions(text))
        self.assertIn("> **A \"quoted\" title**\n>\n> TabBody", admonitions(text, "native"))
        self.assertEqual(admonitions(text, "check").count("\n"), text.count("\n"))

    def test_native_uses_plain_callouts_and_respects_the_preset(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.md"
            for flavour in ("mkdocs", "pdfmd", "obsidian", "gfm", "commonmark", "pandoc"):
                with self.subTest(flavour=flavour):
                    text = f"---\nflavour: {flavour}\n---\n\n!!! note\n    NativeBody\n"
                    path.write_text(text, encoding="utf-8")
                    native, _ = pdfmd.normalise_gfm(text, "inkmd", source_path=path)
                    self.assertIn("NativeBody", native.text)
                    self.assertEqual("!!! note" in native.text, flavour != "mkdocs")


@needs_pandoc(3, 1, 3)
class MkdocsWriters(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-mkdocs-")
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.source = self.folder / "source.md"

    def run_pdfmd(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(self.source), *args],
                              cwd=self.folder, env={**os.environ, "PDFMD_NO_SOFFICE": "1", "PDFMD_CALIBRE": ""},
                              capture_output=True, encoding="utf-8", timeout=90)

    def build(self, writer, source, *args, flavour="mkdocs"):
        self.source.write_text(source, encoding="utf-8")
        suffix = {"latex": "tex", "typst": "typ"}.get(writer, writer)
        result = self.folder / ("out." + suffix)
        done = self.run_pdfmd("--flavour", flavour, "--to", writer, "-o", str(result), "--rewrite",
                              "--no-stamp", "--no-backup", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        if writer in ("docx", "odt"):
            with zipfile.ZipFile(result) as archive:
                name = "word/document.xml" if writer == "docx" else "content.xml"
                return archive.read(name).decode("utf-8")
        if writer == "pdf":
            from pypdf import PdfReader
            return "\n".join(page.extract_text() or "" for page in PdfReader(result).pages)
        return result.read_text(encoding="utf-8")

    def test_html_folds_titles_and_nesting(self):
        html = self.build("html", CORPUS)
        self.assertIn("<strong>Custom title</strong>", html)
        self.assertIn('<details class="callout callout-tip" open>', html)
        self.assertIn('<details class="callout callout-warning">', html)
        self.assertIn("<strong>Tip</strong>", html)
        self.assertIn("<strong>Closed title</strong>", html)
        self.assertIn('<div class="callout callout-note">\n<p>UntitledBody</p>', html)
        self.assertIn("<li>InsideList</li>", html)
        self.assertLess(html.index("OuterBody"), html.index("InnerBody"))
        self.assertIn("LiteralFence", html)
        for flavour in ("gfm", "obsidian", "pdfmd", "commonmark", "pandoc"):
            with self.subTest(flavour=flavour):
                literal = self.build("html", "!!! note\n    PlainBody\n", flavour=flavour)
                self.assertIn("!!! note", literal)
        literal = self.build("html", "---\npdfmd-options: {markup: false}\n---\n\n!!! note\n    PlainBody\n")
        self.assertIn("!!! note", literal)

    def test_mkdocs_div_needs_the_preset_and_titles_are_plain_text(self):
        div = '::: {.pdfmd-mkdocs-callout kind=note title="%3Cem%3ETitle%3C%2Fem%3E"}\nBody.\n:::\n'
        self.assertNotIn("callout-note", self.build("html", div, flavour="pdfmd"))
        html = self.build("html", '!!! note "<em>Title</em>"\n    Body.\n')
        self.assertIn("&lt;em&gt;Title&lt;/em&gt;", html)
        self.assertNotIn("<em>Title</em>", html)

    def test_latex_typst_word_and_opendocument(self):
        source = ('---\npdfmd-options: {office: {latex: off}}\n---\n\n'
                  '???+ note "FoldTitle"\n    FoldBody\n\n!!! tip ""\n    NoTitleBody\n')
        for writer in ("latex", "typst", "docx", "odt"):
            with self.subTest(writer=writer):
                text = self.build(writer, source, *(("-e", "pandoc") if writer == "odt" else ()))
                for word in ("FoldTitle", "FoldBody", "NoTitleBody"):
                    self.assertIn(word, text)
                self.assertNotIn("!!! tip", text)
                self.assertNotIn("???+", text)

    def test_pdf_engines(self):
        if importlib.util.find_spec("pypdf") is None:
            self.skipTest("needs pypdf to read the PDF")
        engines = [engine for engine in ("pdflatex", "typst") if shutil.which(engine)]
        if not engines:
            self.skipTest("needs pdfLaTeX or Typst")
        for engine in engines:
            with self.subTest(engine=engine):
                pdf = self.build("pdf", '??? warning "FoldTitle"\n    FoldBody\n', "-e", engine,
                                 "--engine-fallback", "missing", "--no-cache")
                self.assertIn("FoldTitle", "".join(pdf.split()))
                self.assertIn("FoldBody", pdf)

    def test_check_reads_the_indented_body(self):
        self.source.write_text('!!! note\n\n    ![Missing](missing-file.png)\n', encoding="utf-8")
        plain = self.run_pdfmd("--flavour", "gfm", "--check")
        mkdocs = self.run_pdfmd("--flavour", "mkdocs", "--check")
        self.assertNotIn("missing-file.png", plain.stdout)
        self.assertIn("source.md:3: error: image not found: missing-file.png", mkdocs.stdout)
