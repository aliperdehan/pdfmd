"""Source collisions and writer probes for the opt-in reStructuredText subset."""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from pandoc_support import needs_pandoc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402


ADMONITIONS = ("note", "warning", "tip", "important", "caution", "danger", "hint",
               "attention", "error", "seealso")
CORPUS = r'''---
title: Rst probe
abstract: |
  .. note::
      FrontLiteral
pdfmd-options:
  office: {latex: off}
---

## Role :kbd:`Enter`

[:code:`Linked`](#role-enter) and :math:`a^2` and H:sub:`2`O, x:sup:`3`.

:ref:`RefLiteral` and :doc:`DocLiteral` and :class:`ClassLiteral`.
`` :math:`InlineCodeLiteral` `` and $:math:MathLiteral$.

.. math::

 a+b=c

.. code-block:: python
 :linenos:
 :emphasize-lines: 1

 print("FirstCode")
 .. note:: CodeBodyLiteral

.. code:: text

 SecondCode

.. image:: pixel.png
 :alt: ImageAlt

.. comment

 DroppedComment

.. note:: MissingBody

.. stray prose

.. unknown::
 UnknownBody

\.. note:: EscapeLiteral

A paragraph
.. note:: ContinuationLiteral

- .. TiP:: ListTitle

   ListBody

> .. warning:: QuoteTitle
>
>  QuoteBody

| A |
|---|
| .. note:: CellLiteral |

```text
.. note:: FenceLiteral
:math:`FenceRole`
```

> ```text
> .. note:: QuoteFenceLiteral
> ```

    .. note:: IndentedLiteral

<!--
.. note:: HtmlCommentLiteral
-->

<script>
.. note:: ScriptLiteral
</script>

$$
.. note:: DisplayLiteral
$$

```{=latex}
% .. note:: RawLatexLiteral
```

AfterRst.
''' + "\n" + "\n".join(
    f".. {kind.upper()}:: {kind.title()}Title\n\n  {kind.title()}Body\n\n  {kind.title()}Second\n"
    for kind in ADMONITIONS
)


class RstSyntax(unittest.TestCase):
    def test_cli_and_default(self):
        parser = pdfmd.build_parser()
        from pdfmd_setup.inventory import OPTIONS

        self.assertEqual(OPTIONS["rst-constructs"], "options.rst-constructs")
        self.assertIsNone(parser.parse_args([]).rst_constructs)
        self.assertTrue(parser.parse_args(["--rst-constructs"]).rst_constructs)
        self.assertFalse(parser.parse_args(["--no-rst-constructs"]).rst_constructs)

    def test_figure_measurement_forwards_the_rst_switch(self):
        from pdfmd_check.figures import options

        parser = pdfmd.build_parser()
        for flag in ("--rst-constructs", "--no-rst-constructs"):
            with self.subTest(flag=flag):
                args = parser.parse_args(["--check", flag, "source.md"])
                self.assertIn(flag, options(args, ["typst"], []))

    def test_protected_sources_and_crlf(self):
        from pdfmd_rst import convert

        lowered = convert(CORPUS)
        self.assertEqual(lowered.count(".pdfmd-mkdocs-callout"), len(ADMONITIONS) + 2)
        self.assertIn("ListTitle", lowered)
        self.assertIn("NoteBody\n\nNoteSecond", lowered)
        self.assertNotIn("DroppedComment", lowered)
        for line in CORPUS.splitlines():
            if "Literal" in line and ":ref:" not in line:
                self.assertIn(line.lstrip() if "CodeBodyLiteral" in line else line, lowered.splitlines())
        crlf = CORPUS.replace("\n", "\r\n")
        self.assertEqual(convert(crlf), lowered.replace("\n", "\r\n"))


    def test_adjacent_directives_leave_an_outdented_line_alone(self):
        from pdfmd_rst import convert

        text = ".. note::\n\n  Body\n LessIndent\n\n.. tip::\n A\n.. warning::\n B\n"
        lowered = convert(text)
        self.assertEqual(lowered.count(".pdfmd-mkdocs-callout"), 3)
        self.assertIn("\nBody\n", lowered)
        self.assertIn("\n LessIndent\n", lowered)

    def test_image_options_leave_following_tab_indented_prose_in_crlf_source(self):
        from pdfmd_rst import convert

        text = ".. image:: pixel.png\r\n\t:alt: Label\r\n\tFollowing prose.\r\n\r\nPublic.\r\n"
        lowered = convert(text)
        self.assertIn("![Label](<pixel.png>)\r\n", lowered)
        self.assertIn("\r\n\tFollowing prose.\r\n\r\nPublic.\r\n", lowered)

    def test_empty_math_role_is_literal(self):
        from pdfmd_rst import convert

        text = "Before :math:`   ` after."
        self.assertEqual(convert(text), text)

    def test_a_role_in_nonleading_yaml_is_literal(self):
        from pdfmd_rst import convert

        text = "Prose.\n\n---\nabstract: ':math:`literal`'\n---\n\nVisible :math:`x`.\n"
        self.assertEqual(convert(text), text.replace(":math:`x`", "$x$"))
        self.assertIn("abstract: '$literal$'", convert(text, reader="markdown-yaml_metadata_block"))

    def test_roles_and_directives_in_blank_terminated_gfm_divs_are_literal(self):
        from pdfmd_rst import convert

        literal = "<div>\n:math:`literal`\n.. image:: literal.png\n"
        self.assertEqual(convert(literal + "\nVisible :math:`x`.\n", reader="gfm"), literal + "\nVisible $x$.\n")

    def test_fence_spelling_in_a_raw_block_does_not_swallow_following_rst(self):
        from pdfmd_rst import convert

        raw = "<script>\n```\n.. note:: Protected\n</script>\n"
        self.assertTrue(convert(raw + "\n.. note::\n Visible\n").startswith(raw))
        self.assertIn(".pdfmd-mkdocs-callout", convert(raw + "\n.. note::\n Visible\n"))

    def test_native_leaves_directives_literal(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "source.md"
            text = "---\npdfmd-options: {rst-constructs: true}\n---\n\n.. note::\n A body.\n"
            path.write_text(text, encoding="utf-8")
            source, _ = pdfmd.normalise_gfm(text, "inkmd", source_path=path)
            self.assertIn(".. note::", source.text)


def pixel():
    def chunk(tag, content):
        return (struct.pack(">I", len(content)) + tag + content
                + struct.pack(">I", zlib.crc32(tag + content)))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


@needs_pandoc(3, 1, 3)
class RstWriters(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-rst-")
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.source = self.folder / "source.md"
        (self.folder / "pixel.png").write_bytes(pixel())

    def run_pdfmd(self, *args, sources=None):
        sources = [str(path) for path in (sources or [self.source])]
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *sources, *args],
                              cwd=self.folder, env={**os.environ, "PDFMD_NO_SOFFICE": "1", "PDFMD_CALIBRE": ""},
                              capture_output=True, encoding="utf-8", timeout=90)

    def build(self, writer, *args, sources=None):
        result = self.folder / ("out." + {"latex": "tex"}.get(writer, writer))
        done = self.run_pdfmd("--to", writer, "-o", str(result), "--rewrite", "--no-stamp", "--no-backup", "--no-raw", *args, sources=sources)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        if writer == "docx":
            with zipfile.ZipFile(result) as archive:
                return archive.read("word/document.xml").decode("utf-8"), done
        return result.read_text(encoding="utf-8"), done

    def test_all_directives_and_roles_in_writers(self):
        self.source.write_bytes(CORPUS.replace("\n", "\r\n").encode("utf-8"))
        for writer, representation in (("html", 'class="callout callout-note"'),
                                       ("latex", r"\begin{pdfmdcallout}"),
                                       ("docx", "BlockText"), ("native", "BlockQuote")):
            with self.subTest(writer=writer):
                out, done = self.build(writer, "--rst-constructs")
                self.assertIn(representation, out)
                for fragment in ("ListTitle", "QuoteTitle", "FirstCode", "SecondCode",
                                 "Linked", "Enter", "ImageAlt", "AfterRst", "RefLiteral",
                                 "MissingBody", "CellLiteral", "FenceLiteral"):
                    self.assertIn(fragment, out)
                for kind in ADMONITIONS:
                    self.assertIn(kind.title() + "Title", out)
                    self.assertIn(kind.title() + "Second", out)
                self.assertNotIn("DroppedComment", out)
                if writer == "html":
                    self.assertIn("<kbd>Enter</kbd>", out)
                    self.assertRegex(out, r'<math display="block"(?:(?!</math>)[\s\S])*a\+b=c')
                    self.assertIn("<sub>2</sub>", out)
                    self.assertIn("<sup>3</sup>", out)
                    self.assertIn(":ref:`RefLiteral`", out)
                    self.assertIn('<code class="sourceCode python">', out)
                elif writer == "docx":
                    self.assertIn("<m:oMathPara>", out)
                elif writer == "native":
                    self.assertRegex(out, r'Math DisplayMath "(?:\\n)?a\+b=c(?:\\n)?"')
                    for node in ("Subscript", "Superscript", "DisplayMath", "InlineMath", "BulletList", "CodeBlock"):
                        self.assertIn(node, out)
                messages = done.stdout + done.stderr
                self.assertEqual(messages.count("rst code options ignored"), 1)
                self.assertIn("emphasize-lines", messages)
                self.assertIn("linenos", messages)
                self.assertEqual(messages.count("unresolved rst roles"), 1)
                self.assertEqual(messages.count("rst directive has no body"), 1)

    def test_check_does_not_lint_literal_code_body_as_markdown(self):
        self.source.write_text(".. code:: text\n\n ![missing](missing.png)\n\nAfter.\n", encoding="utf-8")
        plain = self.run_pdfmd("--check", "--check-ignore", "figure-too-tall")
        self.assertIn("missing.png", plain.stdout)
        checked = self.run_pdfmd("--check", "--check-ignore", "figure-too-tall", "--rst-constructs")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertNotIn("missing.png", checked.stdout)

    def test_reports_read_an_opted_in_later_chapter(self):
        second = self.folder / "second.md"
        second.write_text("---\nchapter: 2\npdfmd-options: {rst-constructs: true}\n---\n\n"
                          ".. tip:: ReportTitle\n\n ReportBody\n", encoding="utf-8")
        for mode in ("route", "patch"):
            with self.subTest(mode=mode):
                self.source.write_text(f"---\nchapter: 1\npdfmd-options: {{report-build: {mode}}}\n---\n\nFirst.\n",
                                       encoding="utf-8")
                html, _ = self.build("html", "-r", "--flavour", "gfm", sources=[self.source, second])
                self.assertIn('class="callout callout-tip"', html)
                self.assertIn("ReportTitle", html)
                self.assertIn("ReportBody", html)

    def test_metadata_and_flag_in_strict_flavour(self):
        self.source.write_text("---\npdfmd-options: {rst-constructs: true}\n---\n\n"
                               ".. note::\n\n StillBody\n\n> [!NOTE] PlainQuote\n", encoding="utf-8")
        active, _ = self.build("html", "--flavour", "gfm")
        self.assertIn('class="callout callout-note"', active)
        self.assertEqual(active.count('class="callout callout-note"'), 1)
        disabled, _ = self.build("html", "--flavour", "gfm", "--no-rst-constructs")
        self.assertIn(".. note::", disabled)
        self.assertNotIn('class="callout callout-note"', disabled)
