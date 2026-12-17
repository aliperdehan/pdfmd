"""Source collisions and writer probes for the opt-in reStructuredText subset."""

from __future__ import annotations

import base64
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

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

    def test_image_alt_accepts_deeper_continuations_in_a_nested_quote(self):
        from pdfmd_rst import convert

        text = ("> > .. image:: pixel.png\r\n> >   :alt: First line\r\n"
                "> >     second line.\r\n> >   Following prose.\r\n")
        for mode in ("pandoc", "check"):
            with self.subTest(mode=mode):
                lowered = convert(text, mode)
                self.assertIn("> > ![First line second line.](<pixel.png>)\r\n", lowered)
                self.assertIn("> >   Following prose.\r\n", lowered)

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

    def test_many_literal_blocks_do_not_recount_source_prefixes(self):
        from pdfmd_check.lint import mask_source

        class Source(str):
            def count(self, substring, *bounds):
                if substring == "\n" and bounds:
                    raise AssertionError("recounted a source prefix")
                return super().count(substring, *bounds)

        text = Source(("$$\nx\n$$\n\n<script>\nliteral\n</script>\n\n" * 256)
                      + "Visible :math:`x`.\n")
        result = mask_source(text)
        self.assertEqual(len(result), len(text))
        self.assertNotIn("literal", result)
        self.assertIn("Visible :math:", result)

    def test_image_paths_use_resource_roots_and_check_rejects_outside_targets(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            project = root / "project"
            project.mkdir()
            resource = root / "resources"
            resource.mkdir()
            document = project / "source.md"
            document.write_text("---\npdfmd-options: {rst-constructs: true}\n---\n", encoding="utf-8")
            metadata = resource / "shared.yaml"
            metadata.write_text("title: Shared", encoding="utf-8")
            (resource / "a b.png").touch()
            (root / "outside.png").touch()
            for mode in ("pandoc", "check"):
                with self.subTest(mode=mode):
                    local = pdfmd.rst_source(".. image:: a b.png\n", document, [metadata], mode)
                    self.assertIn("![", local)
                    for target in ("../outside.png", "%2E%2E/outside.png", (root / "outside.png").as_posix(),
                                   "file:///outside.png"):
                        text = f".. image:: {target}\n"
                        self.assertEqual(pdfmd.rst_source(text, document, [metadata], mode), text)
            from pdfmd_check.figures import figure_problems
            from pdfmd_check.lint import Analysis, Source

            outside = pdfmd.rst_source(".. image:: ../outside.png\n", document, mode="check")
            analysis = Analysis(Source(document.name, document.parent, outside))
            args = pdfmd.build_parser().parse_args(["--check", "--rst-constructs", str(document)])
            with patch("pdfmd_check.figures.subprocess.run") as child:
                self.assertEqual(figure_problems([analysis], document, [], args, []), [])
                child.assert_not_called()

            url = ".. image:: https://example.invalid/image.png\n"
            self.assertIn("![", pdfmd.rst_source(url, document))
            self.assertEqual(pdfmd.rst_source(url, document, mode="check"), url)
            with patch.dict(os.environ, {"PDFMD_FIGURE_REPORT": str(root / "figures.json")}):
                self.assertEqual(pdfmd.rst_source(url, document), url)

    def test_image_path_check_uses_the_first_existing_resource(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            project = root / "project"
            notes = project / "notes"
            notes.mkdir(parents=True)
            assets = project / "images"
            assets.mkdir()
            document = notes / "source.md"
            document.write_text("---\npdfmd-options: {rst-constructs: true}\n---\n", encoding="utf-8")
            metadata = project / "shared.yaml"
            metadata.write_text("title: Shared\n", encoding="utf-8")
            (assets / "logo.png").write_bytes(pixel())
            (root / "outside.png").write_bytes(pixel())
            for mode in ("pandoc", "check"):
                for target in ("../images/logo.png", "images/logo.png", "../images/missing.png"):
                    with self.subTest(mode=mode, target=target):
                        self.assertIn("![", pdfmd.rst_source(f".. image:: {target}\n", document, [metadata], mode))
                for target in ("../../outside.png", "../im%5Cages/logo.png", "../images/l%00ogo.png",
                               "//example.invalid/image.png"):
                    text = f".. image:: {target}\n"
                    self.assertEqual(pdfmd.rst_source(text, document, [metadata], mode), text)

    def test_native_leaves_directives_literal(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "source.md"
            text = "---\npdfmd-options: {rst-constructs: true}\n---\n\n.. note::\n A body.\n"
            path.write_text(text, encoding="utf-8")
            source, _ = pdfmd.normalise_gfm(text, "inkmd", source_path=path)
            self.assertIn(".. note::", source.text)

    def test_image_precheck_does_not_read_outside_defaults_or_ask_pandoc_for_a_missing_name(self):
        from pdfmd_config.limits import scope
        from pdfmd_rst import convert, image_resources

        import contextlib
        import io

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            project = root / "project"
            project.mkdir()
            document = project / "doc.md"
            outside = root / "outside.yaml"
            outside.write_text("resource-path: ['.']\n", encoding="utf-8")
            alias = project / "alias.yaml"
            try:
                alias.symlink_to(outside)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"symlinks unavailable: {error}")
            (project / "local.png").write_bytes(pixel())
            text = ".. image:: local.png\n"
            document.write_text(text, encoding="utf-8")
            for name in (alias.name, "missing.yaml"):
                with self.subTest(name=name), scope(), image_resources(document, (), ["--defaults", name], None), \
                        patch("pdfmd_config.pandoc_defaults.pandoc_run", side_effect=FileNotFoundError) as run, \
                        contextlib.redirect_stderr(io.StringIO()) as errors:
                    convert(text, path=document, document=document)
                    run.assert_not_called()
                    if name == alias.name:
                        self.assertEqual(errors.getvalue().count("rst-defaults-outside"), 1)
                        self.assertIn("--resource-path=DIR", errors.getvalue())


    def test_absolute_image_outside_verified_roots_is_not_probed(self):
        import contextlib
        import io

        from pdfmd_config.limits import scope
        from pdfmd_rst import convert, image_resources

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            project = root / "project"
            project.mkdir()
            document = project / "doc.md"
            defaults = project / "settings.yaml"
            defaults.write_text("resource-path: ['.']\n", encoding="utf-8")
            outside = root / "outside.png"
            outside.write_bytes(pixel())
            alias = project / "logo.png"
            try:
                alias.symlink_to(outside)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"symlinks unavailable: {error}")
            text = f".. image:: {alias.as_posix()}\n"
            document.write_text(text, encoding="utf-8")
            is_file = Path.is_file
            probes = []

            def watch(path):
                if path in (alias, outside):
                    probes.append(path)
                return is_file(path)

            with scope(), image_resources(document, (), ["--defaults", str(defaults)], None), \
                    patch.object(pdfmd, "READ_CAP_CLI", {"rst-defaults-max-bytes": 1}), \
                    patch.object(Path, "is_file", watch), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(convert(text, path=document, document=document), text)
            self.assertIn("optional read exceeds", errors.getvalue())
            self.assertIn("rst image target refused", errors.getvalue())
            self.assertEqual(probes, [])


def pixel(colour=b"\xff\x00\x00"):
    def chunk(tag, content):
        return (struct.pack(">I", len(content)) + tag + content
                + struct.pack(">I", zlib.crc32(tag + content)))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00" + colour)) + chunk(b"IEND", b""))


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

    def test_continued_alt_text_agrees_with_pandocs_rst_reader(self):
        import shutil

        source = ".. image:: pixel.png\n   :alt: First line\n      second line.\n\nFollowing.\n"
        rst = subprocess.run([shutil.which("pandoc"), "-f", "rst", "-t", "native"], input=source,
                             capture_output=True, encoding="utf-8", check=True, timeout=30)
        self.assertIn(r'Str "First line\nsecond line."', rst.stdout)
        self.source.write_text(source, encoding="utf-8")
        html, _ = self.build("html", "--rst-constructs")
        self.assertIn('alt="First line second line."', html)
        self.assertIn("<p>Following.</p>", html)

    def test_empty_image_alt_accepts_a_tab_continuation_before_the_next_option(self):
        self.source.write_bytes(b".. image:: pixel.png\r\n\t:alt:\r\n\t\tImage label.\r\n"
                                b"\t:width: 12px\r\n\r\nFollowing.\r\n")
        html, _ = self.build("html", "--from", "markdown", "--rst-constructs")
        self.assertIn('alt="Image label."', html)
        self.assertNotIn(":width:", html)
        self.assertIn("<p>Following.</p>", html)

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
                    self.assertRegex(out, r'<math\b[^>]*\bdisplay="block"(?:(?!</math>)[\s\S])*a\+b=c')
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

    def test_a_math_role_in_a_pipe_table_cell_is_real_maths(self):
        # docs/reference.md (reStructuredText constructs in Markdown): roles convert inside pipe-table cells too,
        # a backslash keeps one literal, and a bar inside a role is written `\|` as in any pipe-table cell.
        self.source.write_text("| Name | Value |\n|------|-------|\n| sq | :math:`x^2` |\n"
                               "| esc | \\:math:`y` |\n| bar | :math:`a\\|b` |\n", encoding="utf-8")
        html, _ = self.build("html", "--rst-constructs")
        cells = re.findall(r"<td[^>]*>(.*?)</td>", html, re.S)
        self.assertEqual(len(cells), 6, html)
        self.assertIn("<math", cells[1])
        self.assertIn(":math:", cells[3])
        self.assertNotIn("<math", cells[3])
        self.assertIn("<math", cells[5])
        plain, _ = self.build("html", "--no-rst-constructs")
        self.assertNotIn("<math", plain)

    def test_check_does_not_lint_literal_code_body_as_markdown(self):
        self.source.write_text(".. code:: text\n\n ![missing](missing.png)\n\nAfter.\n", encoding="utf-8")
        plain = self.run_pdfmd("--check", "--check-ignore", "figure-too-tall")
        self.assertIn("missing.png", plain.stdout)
        checked = self.run_pdfmd("--check", "--check-ignore", "figure-too-tall", "--rst-constructs")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertNotIn("missing.png", checked.stdout)

    def test_embedded_image_uses_the_document_root_before_metadata_root(self):
        notes = self.folder / "notes"
        notes.mkdir()
        source = notes / "d.md"
        metadata = self.folder / "linked.yaml"
        metadata.write_text("title: Shared\n", encoding="utf-8")
        images = self.folder / "images"
        images.mkdir()
        logo = pixel()
        (images / "logo.png").write_bytes(logo)
        (images / "only.png").write_bytes(logo)
        (notes / "images").mkdir()
        (notes / "images" / "both.png").write_bytes(logo)
        (images / "both.png").write_bytes(pixel(b"\x00\x00\xff"))
        source.write_text(".. image:: ../images/logo.png\n\n.. image:: images/only.png\n\n.. image:: images/both.png\n",
                          encoding="utf-8")
        html, _ = self.build("html", "--rst-constructs", "--from", "markdown", "--metadata-file", str(metadata),
                             "--standalone", "--embed-resources", sources=[source])
        self.assertEqual(html.count("data:image/png;base64," + base64.b64encode(logo).decode("ascii")), 3)

    def test_explicit_resource_roots_match_pandocs_image_lookup(self):
        notes = self.folder / "notes"
        notes.mkdir()
        source = notes / "d.md"
        source.write_text(".. image:: only.png\n\n.. image:: both.png\n\n"
                          ".. image:: escape.png\n\n.. image:: missing.png\n", encoding="utf-8")
        metadata = self.folder / "metadata" / "linked.yaml"
        metadata.parent.mkdir()
        metadata.write_text("title: Shared\n", encoding="utf-8")
        older = self.folder / "older"
        explicit = self.folder / "explicit"
        outside = self.folder / "outside"
        for folder in (older, explicit, outside):
            folder.mkdir()
        red, green, blue = pixel(b"\xff\0\0"), pixel(b"\0\xff\0"), pixel(b"\0\0\xff")
        (explicit / "only.png").write_bytes(green)
        (explicit / "both.png").write_bytes(green)
        (older / "both.png").write_bytes(red)
        (notes / "both.png").write_bytes(red)
        (outside / "escape.png").write_bytes(blue)
        try:
            (explicit / "escape.png").symlink_to(outside / "escape.png")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        html, done = self.build("html", "--rst-constructs", "--from", "markdown",
                                "--metadata-file", str(metadata), "--resource-path", str(older),
                                f"--resource-path={explicit}", "--standalone", "--embed-resources",
                                sources=[source])
        self.assertEqual(html.count("data:image/png;base64," + base64.b64encode(green).decode("ascii")), 2)
        self.assertNotIn(base64.b64encode(blue).decode("ascii"), html)
        self.assertIn(".. image:: escape.png", html)
        self.assertIn("rst image target refused", done.stderr)
        self.assertIn('src="missing.png"', html)

    def test_defaults_resource_roots_follow_writer_order_in_nested_quotes(self):
        notes = self.folder / "notes"
        resources = notes / "defaults"
        resources.mkdir(parents=True)
        assets = resources / "assets"
        assets.mkdir()
        outside = self.folder / "outside"
        outside.mkdir()
        nested = resources / "images.yaml"
        nested.write_text("resource-path: ['${.}/assets']\n", encoding="utf-8")
        base = notes / "base.yaml"
        base.write_text("defaults: [defaults/images.yaml]\n", encoding="utf-8")
        (outside / "logo.png").write_bytes(pixel(b"\0\0\xff"))
        (notes / "logo.png").write_bytes(pixel(b"\xff\0\0"))
        try:
            (assets / "logo.png").symlink_to(outside / "logo.png")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        source = notes / "d.md"
        source.write_bytes(b"> > .. image:: logo.png\r\n> >    :alt: Nested logo\r\n")
        common = ("--rst-constructs", "--from", "markdown", "--standalone", "--embed-resources")
        explicit = f"--resource-path={notes}"
        html, done = self.build("html", *common, explicit, "--defaults", str(base), "--json", sources=[source])
        self.assertIn(".. image:: logo.png", html)
        self.assertNotIn("data:image/png", html)
        refusals = [line for line in done.stderr.splitlines() if "rst image target refused" in line]
        self.assertEqual(len(refusals), 1, done.stderr)
        self.assertIn("NOTE", refusals[0])
        self.assertIn("--resource-path=DIR", refusals[0])
        self.assertEqual(done.stdout.count('"rst-image-outside-resources"'), 1)
        html, done = self.build("html", *common, "--defaults", str(base), explicit, sources=[source])
        red = base64.b64encode((notes / "logo.png").read_bytes()).decode("ascii")
        self.assertIn("data:image/png;base64," + red, html)
        self.assertNotIn("rst image target refused", done.stderr)
        (assets / "logo.png").unlink()
        (assets / "logo.png").write_bytes(pixel(b"\0\xff\0"))
        html, _ = self.build("html", *common, "--defaults", str(base), sources=[source])
        green = base64.b64encode((assets / "logo.png").read_bytes()).decode("ascii")
        self.assertIn("data:image/png;base64," + green, html)

    def test_nested_defaults_expand_userdata_before_the_parent_changes_data_dir(self):
        project = self.folder / "project"
        source = project / "doc.md"
        original = project / "original"
        parent_data = project / "parent-data"
        for folder in (original, parent_data):
            (folder / "images").mkdir(parents=True)
        (original / "images" / "logo.png").write_bytes(pixel())
        (parent_data / "images" / "logo.png").write_bytes(pixel(b"\0\xff\0"))
        outside = self.folder / "outside"
        outside.mkdir()
        (outside / "logo.png").write_bytes(pixel(b"\0\0\xff"))
        (parent_data / "images" / "later.png").write_bytes(pixel(b"\0\xff\0"))
        try:
            (original / "images" / "later.png").symlink_to(outside / "logo.png")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        (project / "child.yaml").write_text("resource-path: ['${USERDATA}/images']\n", encoding="utf-8")
        (project / "parent.yaml").write_text(
            "data-dir: parent-data\ndefaults: [child.yaml]\n", encoding="utf-8")
        (project / "later.yaml").write_text("resource-path: ['${USERDATA}/images']\n", encoding="utf-8")
        source.write_text(".. image:: logo.png\n\n.. image:: later.png\n", encoding="utf-8")
        common = ("--rst-constructs", "--no-auto", "metadata", "--standalone", "--embed-resources",
                  "--data-dir=original", "--defaults=parent.yaml")
        html, done = self.build("html", *common, sources=[source])
        self.assertIn(base64.b64encode(pixel()).decode("ascii"), html)
        self.assertIn(".. image:: later.png", html)
        self.assertIn("rst image target refused", done.stderr)
        html, done = self.build("html", *common, "--defaults=later.yaml", sources=[source])
        self.assertEqual(html.count(base64.b64encode(pixel(b"\0\xff\0")).decode("ascii")), 2)
        self.assertNotIn("rst image target refused", done.stderr)

    def test_image_defaults_reads_stop_at_either_cap(self):
        child = b"resource-path: ['.']\n# a longer nested defaults file\n"
        (self.folder / "child.yaml").write_bytes(child)
        (self.folder / "parent.yaml").write_text("defaults: child.yaml\n", encoding="utf-8")
        common = ("--rst-constructs", "--no-auto", "metadata", "--defaults=parent.yaml")
        for unit, count in (("files", 1), ("bytes", len(child) - 1)):
            key = "rst-defaults-max-" + unit
            with self.subTest(unit=unit):
                self.source.write_text(
                    f"---\npdfmd-options: {{{key}: {count}}}\n---\n\n.. image:: pixel.png\n", encoding="utf-8")
                html, done = self.build("html", *common, "--json")
                self.assertIn(".. image:: pixel.png", html)
                self.assertEqual(done.stderr.count(f"exceeds {key} ({count}, set by source.md)"), 1)
                self.assertIn(f"--read-cap {key}=COUNT", done.stderr)
                self.assertEqual(done.stdout.count('"auxiliary-read-limit"'), 1)
        html, _ = self.build("html", *common, f"--resource-path={self.folder}")
        self.assertIn('<img src="pixel.png"', html)
        html, _ = self.build("html", *common, "--read-cap", "rst-defaults-max-files=2",
                             "--read-cap", f"rst-defaults-max-bytes={len(child)}")
        self.assertIn('<img src="pixel.png"', html)

    def test_image_defaults_use_the_eight_mib_default_byte_cap(self):
        import contextlib
        import io

        from pdfmd_config.limits import scope
        from pdfmd_rst import convert, image_resources

        assets = self.folder / "assets"
        assets.mkdir()
        (assets / "logo.png").write_bytes(pixel())
        source = ".. image:: logo.png\n"
        self.source.write_text(source, encoding="utf-8")
        defaults = self.folder / "settings" / "large.yaml"
        defaults.parent.mkdir()
        options = ["--defaults", str(defaults)]
        header = b"resource-path: ['${.}/../assets']\n"
        for size in (2 * 1024 * 1024, 8 * 1024 * 1024 + 1):
            with self.subTest(size=size), scope(), contextlib.redirect_stderr(io.StringIO()) as errors:
                defaults.write_bytes(header + b" " * (size - len(header)))
                with image_resources(self.source, (), options, None):
                    lowered = convert(source, path=self.source, document=self.source)
                if size <= 8 * 1024 * 1024:
                    self.assertIn("![](<logo.png>)", lowered)
                    self.assertNotIn("optional read exceeds", errors.getvalue())
                else:
                    self.assertEqual(lowered, source)
                    self.assertEqual(errors.getvalue().count("optional read exceeds"), 1)
                    self.assertIn("rst-defaults-max-bytes (8388608,", errors.getvalue())

    def test_absolute_image_uses_known_roots_when_defaults_are_skipped(self):
        defaults = self.folder / "settings" / "options.yaml"
        defaults.parent.mkdir()
        defaults.write_text("resource-path: ['.']\n", encoding="utf-8")
        target = (self.folder / "pixel.png").as_posix()
        self.source.write_text(f".. image:: {target}\n   :alt: Absolute logo\n\n.. image:: pixel.png\n",
                               encoding="utf-8")
        html, done = self.build("html", "--rst-constructs", "--defaults", str(defaults),
                                "--read-cap", "rst-defaults-max-bytes=1", "--json")
        self.assertIn('alt="Absolute logo"', html)
        self.assertIn(".. image:: pixel.png", html)
        self.assertEqual(done.stdout.count('"auxiliary-read-limit"'), 1)

    def test_agent_defaults_ceiling_still_applies_with_the_eight_mib_rst_cap(self):
        assets = self.folder / "assets"
        assets.mkdir()
        (assets / "logo.png").write_bytes(pixel())
        self.source.write_text(".. image:: logo.png\n   :alt: Agent logo\n", encoding="utf-8")
        (self.folder / "parent.yaml").write_text("defaults: child.yaml\n", encoding="utf-8")
        header = b"resource-path: [assets]\n"
        (self.folder / "child.yaml").write_bytes(header + b" " * (2 * 1024 * 1024 - len(header)))
        common = ("--profile", "agent", "--rst-constructs", "--defaults=parent.yaml",
                  "--read-cap", "rst-defaults-max-bytes=8388608")
        output = self.folder / "out.html"
        refused = self.run_pdfmd("--to", "html", "-o", str(output), *common, "--json")
        self.assertEqual(refused.returncode, 2, refused.stdout + refused.stderr)
        self.assertIn("child.yaml: defaults file exceeds 1024 KiB", refused.stderr)
        self.assertIn("--agent-defaults-max-kib", refused.stderr)
        self.assertFalse(output.exists())
        html, _ = self.build("html", *common, "--agent-defaults-max-kib", "2048")
        self.assertIn('alt="Agent logo"', html)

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

    def test_explicit_reader_extension_disable_wins_over_project_rst_setting(self):
        text = "Role :math:`z^2`.\n\n.. math::\n\n DisplayZ.\n\n.. note::\n\n Note body.\n"
        for layer in ("document", "folder"):
            with self.subTest(layer=layer):
                if layer == "folder":
                    folder = self.folder / ".pdfmd"
                    folder.mkdir()
                    (folder / "config.yaml").write_text("options: {rst-constructs: true}\n", encoding="utf-8")
                prefix = "---\npdfmd-options: {rst-constructs: true}\n---\n\n" if layer == "document" else ""
                self.source.write_text(prefix + text, encoding="utf-8")
                html, _ = self.build("html", "--from", "markdown+tex_math_dollars-tex_math_dollars")
                self.assertIn(':math:<code>z^2</code>', html)
                self.assertIn(".. math::", html)
                self.assertIn('class="callout callout-note"', html)
                active, _ = self.build("html", "--from", "markdown-tex_math_dollars+tex_math_dollars")
                self.assertRegex(active, r'<math\b[^>]*\bdisplay="inline"')

    def test_metadata_and_flag_in_strict_flavour(self):
        self.source.write_text("---\npdfmd-options: {rst-constructs: true}\n---\n\n"
                               ".. note::\n\n StillBody\n\n> [!NOTE] PlainQuote\n", encoding="utf-8")
        active, _ = self.build("html", "--flavour", "gfm")
        self.assertIn('class="callout callout-note"', active)
        self.assertEqual(active.count('class="callout callout-note"'), 1)
        disabled, _ = self.build("html", "--flavour", "gfm", "--no-rst-constructs")
        self.assertIn(".. note::", disabled)
        self.assertNotIn('class="callout callout-note"', disabled)
