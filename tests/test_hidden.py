"""Plain hidden content is read by filters, then removed from each output."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402


class Hidden(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pdfmd-hidden-")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.source = self.folder / "doc.md"

    def build(self, writer, text, *flags):
        self.source.write_bytes(text.encode("utf-8"))
        output = self.folder / ("out." + writer)
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), str(self.source),
                               "--to", writer, "--no-backup", "--no-stamp", "-o", str(output), *flags],
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"},
                              capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        if output.read_bytes().startswith(b"%PDF"):
            import pypdf
            text = "\n".join(page.extract_text() for page in pypdf.PdfReader(output).pages)
        elif writer in ("docx", "odt", "epub"):
            with zipfile.ZipFile(output) as archive:
                text = "\n".join(archive.read(name).decode("utf-8", errors="replace") for name in archive.namelist()
                                 if name.endswith((".xml", ".xhtml", ".html")))
        else:
            text = output.read_text(encoding="utf-8")
        return text, done

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_every_writer_drops_blocks_and_spans_after_calc_reads_them(self):
        document = ("---\ntitle: Hidden test\n---\n\nVisible.\n\n::: hide\nSecretblock\n\n"
                    "`x = 40`{=}\n\n::: calc\n`y = 2`{=}\n:::\n\n:::\n\n"
                    "Outside `x+y`{=}. [Secretspan]{.hide}\n\n::: hide\nSecretalias\n:::\n")
        for writer in ("html", "latex", "typst", "docx", "odt", "epub", "gfm", "txt", "ansi"):
            with self.subTest(writer=writer):
                text, done = self.build(writer, document)
                self.assertNotIn("Secret", text)
                self.assertIn("42", text)
                self.assertNotIn("undefined", done.stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_hidden_material_does_not_feed_html_contents_citations_or_folded_titles(self):
        (self.folder / "refs.bib").write_text(
            "@book{open, title={Publicreference}, author={Open, A}, year={2026}}\n"
            "@book{closed, title={Privatereference}, author={Closed, A}, year={2026}}\n",
            encoding="utf-8")
        body = ("---\ntitle: T\nbibliography: refs.bib\n---\n\n[TOC]\n\n"
                "# Publicheading\n\nPublic [@open].\n\n"
                "::: hide\n\n## Privateheading\n\n[@closed]\n\n:::\n\n"
                "> [!note]- Publictitle [Privatetitle]{.hide}\n> Publicbody.\n")
        for shown in (False, True):
            with self.subTest(shown=shown):
                flags = ("--show-hidden",) if shown else ()
                html, _ = self.build("html", body, "--flavour", "obsidian", *flags)
                self.assertIn('href="#publicheading"', html)
                self.assertIn("Publicreference", html)
                self.assertIn("<summary><strong>Publictitle", html)
                self.assertIn("Publicbody", html)
                for text in ("Privateheading", "Privatereference", "Privatetitle"):
                    with self.subTest(text=text):
                        self.assertEqual(text in html, shown)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_visible_heading_ids_and_contents_omit_hidden_spans(self):
        body = ("[TOC]\n\n## Public\n\n## Public [Secret]{.hide}\n\n"
                "## Public [Secret]{.hide}\n\n[Jump](#public-secret).\n\n"
                "## Named [Secret]{.hide} {#stable}\n")
        for reader in ("markdown", "markdown+gfm_auto_identifiers"):
            for shown in (False, True):
                with self.subTest(reader=reader, shown=shown):
                    flags = ("--show-hidden",) if shown else ()
                    html, _ = self.build("html", body, "--from", reader, *flags)
                    expected = ("public-secret", "public-secret-1") if shown else ("public-1", "public-2")
                    for identifier in (*expected, "stable"):
                        self.assertIn(f'id="{identifier}"', html)
                        self.assertIn(f'href="#{identifier}"', html)
                    self.assertIn(f'href="#{expected[0]}">Jump', html)
                    self.assertEqual("secret" in html.lower(), shown)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_authored_ids_survive_hidden_heading_text_in_each_writer(self):
        body = ("---\ntitle: Authored IDs\n---\n\n"
                "## Public [Secret]{.hide} {#public-secret-99}\n\n"
                "## Generated [Secret]{.hide}\n\n"
                "Setext [Secret]{.hide} {.keep #setext-secret}\n"
                "---------------------------------------------\n\n"
                "> ## Quoted [Secret]{.hide} {#quoted-secret}\n\n"
                "- ## Listed [Secret]{.hide} {#listed-secret .listed}\n\n"
                "> Quoted setext [Secret]{.hide} {#quoted-setext-secret}\n"
                "> ---------------------------------------------------\n\n"
                "- List setext [Secret]{.hide} {#list-setext-secret}\n"
                "  -----------------------------------------------\n\n"
                "[Explicit](#public-secret-99) and [Automatic](#generated-secret).\n")
        body = body.replace("\n", "\r\n")
        expected = ("public-secret-99", "generated", "setext-secret", "quoted-secret", "listed-secret",
                    "quoted-setext-secret", "list-setext-secret")
        for writer, template in (("html", 'id="{id}"'), ("latex", r"\label{{{id}}}"), ("docx", None)):
            with self.subTest(writer=writer):
                out, _ = self.build(writer, body, "--from", "markdown")
                if writer == "docx":
                    bookmarks = set(re.findall(r'<w:bookmarkStart [^>]*w:name="([^"]+)"', out))
                    anchors = set(re.findall(r'<w:hyperlink [^>]*w:anchor="([^"]+)"', out))
                    for identifier in expected:
                        # Newer Pandoc makes Word-safe names, hashing IDs with hyphens.
                        encoded = ("_" + hashlib.sha1(identifier.encode("utf-8")).hexdigest()[1:]
                                   if "-" in identifier else "_" + identifier)
                        matches = {identifier, encoded} & bookmarks
                        self.assertTrue(matches, (identifier, bookmarks))
                        if identifier in expected[:2]:
                            self.assertTrue(matches & anchors, (identifier, anchors))
                else:
                    for identifier in expected:
                        self.assertIn(template.format(id=identifier), out)
                self.assertNotIn("generated-secret", out)
                self.assertNotIn("pdfmd-authored-heading-id", out)
                if writer == "html":
                    self.assertIn('href="#public-secret-99">Explicit', out)
                    self.assertIn('href="#generated">Automatic', out)
                    self.assertIn('class="keep" id="setext-secret"', out)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_gfm_authored_heading_and_automatic_heading_with_the_same_id(self):
        body = ("## Same [Secret]{.hide}\n\n"
                "## Same [Secret]{.hide} {#same-secret}\n\n"
                "## Generated [Secret]{.hide} {.plain pdfmd-authored-heading-id=1}\n\n"
                "[Jump](#same-secret).\n\n"
                "## [Link](#same-secret){#link-inline}\n\n"
                "## [Span]{#span-inline}\n")
        html, _ = self.build("html", body, "--from", "gfm+attributes+bracketed_spans")
        self.assertIn('id="same"', html)
        self.assertIn('id="same-secret"', html)
        self.assertIn('href="#same-secret">Jump', html)
        self.assertIn('id="generated"', html)
        self.assertIn('id="link-inline"', html)
        self.assertIn('id="span-inline"', html)
        self.assertNotIn("pdfmd-authored-heading-id", html)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_document_cannot_mark_its_generated_heading_as_authored(self):
        body = ("---\ntitle: Example\n---\n\n"
                "## Public [Secret]{.hide} {.plain pdfmd-authored-heading-id=1}\n\n"
                "[Jump](#public-secret).\n")
        output, _ = self.build("html", body, "--from", "gfm+attributes+bracketed_spans")
        self.assertIn('id="public"', output)
        self.assertIn('href="#public">Jump', output)
        self.assertNotIn("public-secret", output)
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--api", "POST", "/api/render",
                               json.dumps({"text": body})], cwd=self.folder, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        preview = json.loads(done.stdout)["html"]
        self.assertIn('id="public"', preview)
        self.assertIn('href="#public"', preview)
        self.assertNotIn("public-secret", preview)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_preview_preserves_authored_heading_ids_and_jumps(self):
        from pdfmd_serve import core as preview
        from pdfmd_serve.commands import serve_core

        self.source.write_text("Saved text.\n", encoding="utf-8")
        body = ("## Public [Secret]{.hide} {#public-secret}\n\n"
                "## Generated [Private]{.hide} {.plain pdfmd-authored-heading-id=1}\n\n"
                "[Authored jump](#public-secret) and [Generated jump](#generated-private).\n")
        for reader in ("commonmark_x+sourcepos+tex_math_dollars", "markdown"):
            with self.subTest(reader=reader), mock.patch.object(preview, "LIVE_READER", reader), \
                    mock.patch("os.chdir"):
                status, result = serve_core(self.folder).handle(
                    "POST", "/api/render", {"path": "doc.md", "text": body})
                self.assertEqual(status, 200, result)
                html = result["html"]
                self.assertIn('id="public-secret"', html)
                self.assertRegex(html, r'href="#public-secret"[^>]*>Authored jump')
                self.assertIn('id="generated"', html)
                self.assertRegex(html, r'href="#generated"[^>]*>Generated jump')
                self.assertNotIn("pdfmd-authored-heading-id", html)
                self.assertNotIn("Secret", html)
                self.assertNotIn("Private", html)
                if "+sourcepos" in reader:
                    self.assertIn('data-pos="doc.md@1:1-2:1"', html)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_preview_keeps_a_setext_id_after_a_hidden_span(self):
        from pdfmd_serve import core as preview
        from pdfmd_serve.commands import serve_core

        self.source.write_text("Saved text.\n", encoding="utf-8")
        text = ("Visible [Secret]{.hide} {#authored-id}\n"
                "-------------------------------------\n\n[Jump](#authored-id).\n")
        for reader in ("commonmark_x+sourcepos+tex_math_dollars", "markdown"):
            with self.subTest(reader=reader), mock.patch.object(preview, "LIVE_READER", reader), \
                    mock.patch("os.chdir"):
                status, result = serve_core(self.folder).handle(
                    "POST", "/api/render", {"path": "doc.md", "text": text})
                self.assertEqual(status, 200, result)
                html = result["html"]
                self.assertIn('id="authored-id"', html)
                self.assertRegex(html, r'href="#authored-id"[^>]*>Jump')
                self.assertNotIn("Secret", html)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_literal_heading_in_a_raw_gfm_div_receives_no_marker(self):
        output, _ = self.build("html", "<div>\n## Plain {#plain}\n\nAfter.\n", "--from", "gfm+attributes")
        self.assertIn("## Plain {#plain}", output)
        self.assertNotIn("pdfmd-authored-heading-id", output)

    def test_heading_id_marker_preserves_literal_source(self):
        from pdfmd_filters.hidden import heading_id_scope, mark_heading_ids

        literal = ("---\nabstract: |\n  ## Metadata {#metadata}\n---\n\n"
                   "```text\n## Fence {#fence}\n```\n\n"
                   "> ```text\n> ## Quoted fence {#quoted-fence}\n> ```\n\n"
                   "<!--\n## Comment {#comment}\n-->\n\n"
                   "<pre>\n## HTML {#html}\n</pre>\n\n"
                   "    ## Indented code {#indent}\n\n"
                   "## Escaped \\{#escape}\n\n"
                   "Continued prose\n## Still prose {#prose}\n\n")
        text = (literal + "## Heading {#heading}\n").replace("\n", "\r\n")
        with heading_id_scope(), mock.patch("secrets.token_hex", return_value="fixture-marker"):
            marked = mark_heading_ids(text)
            self.assertEqual(marked, text.replace("{#heading}", "{#heading pdfmd-authored-heading-id=fixture-marker}"))
            self.assertEqual(mark_heading_ids(text, "markdown-header_attributes"), text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_leading_authored_heading_is_kept_even_when_hidden_text_is_shown(self):
        body = "# First [Secret]{.hide} {#first-secret}\n\nBody.\n"
        for shown in ((), ("--show-hidden",)):
            with self.subTest(shown=bool(shown)):
                html, _ = self.build("html", body, *shown)
                self.assertIn('<h1 id="first-secret">', html)
                self.assertNotIn("pdfmd-authored-heading-id", html)
                self.assertEqual("Secret" in html, bool(shown))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_show_hidden_from_flag_and_metadata_keeps_calc_hide_silent(self):
        body = ("::: {.hide}\nAnswerkey\n:::\n\n[Spankey]{.hide}\n\n"
                "::: {.calc .hide}\nx = 42\n:::\n\nValue `x`{=}.\n")
        for front, flags in (("", ("--show-hidden",)), ("pdfmd-options: {show-hidden: true}\n", ())):
            with self.subTest(front=front):
                text, _ = self.build("html", "---\ntitle: T\n" + front + "---\n\n" + body, *flags)
                self.assertIn("Answerkey", text)
                self.assertIn("Spankey", text)
                self.assertIn("42", text)
                self.assertNotIn("x = 42", text)
                self.assertNotIn('class="hide"', text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_referenced_hidden_labels_warn_once(self):
        text, done = self.build("html", "---\ntitle: T\n---\n\n::: {.hide #answer}\nSecret\n:::\n\n"
                               "[See](#answer) and [again](#answer).\n")
        self.assertNotIn("Secret", text)
        self.assertEqual((done.stdout + done.stderr).count("WARN  hidden:"), 1, done.stdout + done.stderr)
        self.assertIn("answer", done.stdout + done.stderr)
        _, shown = self.build("html", self.source.read_text(encoding="utf-8"), "--show-hidden")
        self.assertNotIn("WARN  hidden:", shown.stdout + shown.stderr)

    def test_native_normalisation_drops_nested_hidden_content_but_keeps_code_examples(self):
        body = ("Visible\n\n::: hide\nSecret\n\n::: note\nNestedsecret\n:::\n:::\n\n"
                "A [Secretspan]{.hide}.\n\n```markdown\n::: hide\nExample\n:::\n```\n")
        self.source.write_text(body, encoding="utf-8")
        source, _ = pdfmd.normalise_gfm(body, "inkmd", source_path=self.source)
        self.assertNotIn("Secret", source.text)
        self.assertNotIn("Nestedsecret", source.text)
        self.assertIn("Example", source.text)
        self.assertIn("Visible", source.text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_no_front_matter_lists_parts_and_filter_reading(self):
        # The document's own filter sees hidden text; code examples stay literal.
        (self.folder / "doc.lua").write_text(
            'return {{Pandoc = function(doc) local text = pandoc.utils.stringify(doc); '
            'if text:find("Secret", 1, true) then doc.blocks:insert(pandoc.Para({pandoc.Str("Readfirst")})) end; '
            'return doc end}}', encoding="utf-8")
        text, _ = self.build("html", "::: hide\nSecret\n:::\n\n- Item\n\n  ::: hide\n  Secretnested\n  :::\n\n"
                             "```markdown\n::: hide\nExample\n:::\n```\n")
        self.assertNotIn("Secret", text)
        self.assertIn("Readfirst", text)
        self.assertIn("Example", text)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("typst"), "needs Pandoc and Typst")
    def test_typst_pdf_and_reference_link(self):
        import pypdf
        self.source.write_text("---\ntitle: T\n---\n\n::: {.hide #answer}\nSecret\n:::\n\n[See](#answer). Visible\n", encoding="utf-8")
        output = self.folder / "out.pdf"
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), str(self.source), "-e", "typst",
                               "--no-backup", "--no-stamp", "-o", str(output)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = "\n".join(page.extract_text() for page in pypdf.PdfReader(output).pages)
        self.assertNotIn("Secret", text)
        self.assertIn("Visible", text)
        self.assertEqual((done.stdout + done.stderr).count("WARN  hidden:"), 1, done.stdout + done.stderr)

    def test_unclosed_quoted_hide_stops_at_its_quote_boundary(self):
        from pdfmd_filters.hidden import strip_hidden

        for text, expected in (
            ("> ::: hide :::\n> Secret\nLazy secret\n\nPublic\n", "\nPublic\n"),
            ("> ::: hide\n> Secret\n    Still secret\nMore secret\n\nPublic\n", "\nPublic\n"),
            ("> ::: hide\n> Secret\n>\nPublic\n", "Public\n"),
            ("> ::: hide\n> Secret\n>     [aside]{.hide}\nLazy secret\n\nPublic\n", "\nPublic\n"),
            ("> ::: hide\n> Secret\nPublic\n", ""),
            ('> ::: hide\n> Secret\n# Public\n', '# Public\n'),
            ('> ::: hide\n> Secret\n~~~\nPublic\n~~~\n', '~~~\nPublic\n~~~\n'),
            ('> ::: hide\n> Secret\n* * *\nPublic\n', '* * *\nPublic\n'),
            ('> ::: hide\n> Secret\n- Public\n', '- Public\n'),
            ('> ::: hide\n> Secret\n1. Public\n', '1. Public\n'),
            ('> ::: hide\n> Secret\n20. Still lazy\n', ''),
            ('> > ::: hide\n> > Secret\n> ## Outer\n', '> ## Outer\n'),
            ("> > ::: {.hide} :::\n> > Secret\n>\n> Outer\n\nPublic\n",
             ">\n> Outer\n\nPublic\n"),
            ("> ::: hide :::\n> Secret\n\n::: note\nPublic\n:::\n",
             "\n::: note\nPublic\n:::\n"),
        ):
            for newline in ("\n", "\r\n"):
                with self.subTest(text=text, newline=newline):
                    self.assertEqual(strip_hidden(text.replace("\n", newline)), expected.replace("\n", newline))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_quoted_paragraph_continuations_are_not_indented_code(self):
        from pdfmd_filters.hidden import strip_hidden

        for prefix, newline in ((">", "\n"), ("> >", "\r\n")):
            with self.subTest(prefix=prefix, newline=newline):
                prose = (f"{prefix} Paragraph\n{prefix}     [aside]{{.hide}}\n"
                         f"{prefix}\n{prefix}     [literal]{{.hide}}\n").replace("\n", newline)
                native = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=prose,
                                        capture_output=True, encoding="utf-8", check=True).stdout
                self.assertIn('Span ( "" , [ "hide" ] , [] ) [ Str "aside" ]', native)
                self.assertIn('CodeBlock ( "" , [] , [] ) "[literal]{.hide}"', native)
                self.assertEqual(strip_hidden(prose), prose.replace("[aside]{.hide}", ""))

    def test_hidden_source_preserves_raw_crlf_front_matter(self):
        from pdfmd_filters.hidden import strip_hidden

        front = "---\r\ntitle: '[public]{.hide}'\r\n...\r\n\r\n"
        self.assertEqual(strip_hidden(front + "Body [secret]{.hide}.\r\n"), front + "Body .\r\n")

    def test_quoted_hide_ignores_a_closer_in_fenced_code(self):
        from pdfmd_filters.hidden import strip_hidden

        for fence in ("~~~", "```"):
            with self.subTest(fence=fence):
                text = (f"> ::: hide\n>\n> {fence}markdown\n> :::\n> {fence}\n"
                        ">\n> Hidden prose.\n> :::\n\nPublic prose.\n")
                self.assertEqual(strip_hidden(text), "\nPublic prose.\n")

    def test_quoted_indented_code_keeps_literal_hide_spans_and_div_markers(self):
        from pdfmd_filters.hidden import reveal_hidden, strip_hidden

        for prefix in (">", "> >", "  >"):
            with self.subTest(prefix=prefix):
                literal = f"{prefix}     [PUBLIC]{{.hide}}\n"
                text = (literal + "\n" + f"{prefix} ::: hide\n{prefix}\n{prefix}     :::\n"
                        f"{prefix}\n{prefix} HIDDEN\n{prefix} :::\n\nPublic prose.\n")
                self.assertEqual(strip_hidden(text), literal + "\n\nPublic prose.\n")
                self.assertEqual(reveal_hidden(text), text)

    def test_a_quoted_heading_does_not_start_a_lazy_paragraph(self):
        from pdfmd_filters.hidden import strip_hidden

        text = "> ::: hide\n> ## Hidden heading\nPublic prose.\n"
        self.assertEqual(strip_hidden(text), "Public prose.\n")

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_quoted_setext_underline_keeps_the_lazy_continuation_in_the_hide(self):
        from pdfmd_filters.hidden import strip_hidden

        for newline in ("\n", "\r\n"):
            for depth in (1, 2, 3):
                for mark in ("===", "---"):
                    with self.subTest(newline=newline, depth=depth, mark=mark):
                        quote = "> " * depth
                        body = newline.join((quote + "::: hide", quote + "Secret",
                                             "> " * (depth - 1) + mark, "Outer",
                                             quote + ":::", "", "Public", ""))
                        native = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=body,
                                                capture_output=True, encoding="utf-8", check=True).stdout
                        self.assertRegex(native, r'(?s)Div\s+\( "" , \[ "hide" \] , \[\] \)\s+'
                                                 r'\[ Header .*?, Para \[ Str "Outer" \]')
                        self.assertEqual(strip_hidden(body), newline + "Public" + newline)

    def test_source_ranges_preserve_calc_hide_code_and_other_attributes(self):
        from pdfmd_filters.hidden import strip_hidden
        text = ("::: {.calc .hide}\nx = 2\n:::\n\n::: hide\nAnswer\n:::\n\n"
                "[outer [inner]{.strong} secret]{.hide} [kept]{.strong}\n\n"
                "`[example]{.hide}`\n\n    ::: hide\n    Codeexample\n    :::\n")
        stripped = strip_hidden(text)
        self.assertNotIn("Answer", stripped)
        self.assertNotIn("secret", stripped)
        for kept in ("x = 2", "[kept]{.strong}", "`[example]{.hide}`", "Codeexample"):
            self.assertIn(kept, stripped)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_reference_link_and_latex_reference_forms(self):
        for ref in ("[See][a]\n\n[a]: #answer", r"\ref{answer}", r"\cref{answer}"):
            with self.subTest(ref=ref):
                _, done = self.build("html", "---\ntitle: T\n---\n\n::: {.hide #answer}\nSecret\n:::\n\n" + ref)
                self.assertEqual((done.stdout + done.stderr).count("WARN  hidden:"), 1, done.stdout + done.stderr)

    @unittest.skipUnless(shutil.which("quarto"), "needs Quarto")
    def test_quarto_drops_plain_hidden_content_after_execution(self):
        self.source = self.folder / "analysis.qmd"
        for writer in ("html", "typst"):
            with self.subTest(writer=writer):
                text, _ = self.build(writer, "---\ntitle: T\n---\n\n::: hide\nSecret\n\n`x = 42`{=}\n:::\n\n"
                                     "Visible `x`{=}. [Secretspan]{.hide}\n")
                self.assertNotIn("Secret", text)
                self.assertIn("42", text)
                self.assertIn("Visible", text)

    def test_native_show_hidden_prints_ordinary_span_text(self):
        body = "---\npdfmd-options: {show-hidden: true}\n---\n\n[Answer]{.hide}\n"
        self.source.write_text(body, encoding="utf-8")
        for path in (None, self.source):
            source, _ = pdfmd.normalise_gfm(body, "inkmd", source_path=path)
            self.assertEqual(source.text.strip(), "Answer")


    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_plain_hidden_is_ordinary_in_every_writer_and_calc_alias_stays_silent(self):
        document = ("---\ntitle: T\n---\n\n::: {.hidden #ordinary}\nOrdinaryblock\n:::\n\n"
                    "[Ordinaryspan]{.hidden} [see](#ordinary).\n\n::: hidden\nOrdinaryshort\n:::\n\n"
                    "::: {.calc .hidden}\nx = 42\n:::\n\nValue `x`{=}.\n")
        for writer in ("html", "latex", "typst", "docx", "odt", "epub", "gfm", "txt", "ansi"):
            with self.subTest(writer=writer):
                text, done = self.build(writer, document)
                for kept in ("Ordinaryblock", "Ordinaryspan", "Ordinaryshort", "42"):
                    self.assertIn(kept, text)
                self.assertNotIn("x = 42", text)
                self.assertNotIn("WARN  hidden:", done.stdout + done.stderr)
        for flags in ((), ("--show-hidden",)):
            text, _ = self.build("html", document, *flags)
            self.assertIn('class="hidden"', text)
            self.assertIn('id="ordinary"', text)

    def test_hidden_survives_native_and_source_stripping(self):
        from pdfmd_filters.hidden import strip_hidden, reveal_hidden
        body = "::: {.hidden}\nOrdinaryblock\n:::\n\n[Ordinaryspan]{.hidden}\n"
        self.assertEqual(strip_hidden(body), body)
        self.assertEqual(reveal_hidden(body), body)
        for shown in (False, True):
            self.source.write_text("---\npdfmd-options: {show-hidden: " + str(shown).lower() + "}\n---\n" + body, encoding="utf-8")
            for path in (None, self.source):
                source, _ = pdfmd.normalise_gfm(self.source.read_text(encoding="utf-8"), "inkmd", source_path=path)
                self.assertIn("Ordinaryblock", source.text)
                self.assertIn("Ordinaryspan", source.text)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("pdflatex"), "needs Pandoc and pdfLaTeX")
    def test_quarto_math_macro_shape_survives_html_latex_and_pdf(self):
        body = "---\ntitle: T\n---\n\n::: {.hidden}\n$$ \\def\\RR{{\\bf R}} $$\n:::\n\nUse $\\RR$.\n"
        for writer in ("html", "latex"):
            with self.subTest(writer=writer):
                text, _ = self.build(writer, body, "--from", "markdown-latex_macros", "--mathjax")
                self.assertIn(r"\def\RR", text)
                self.assertIn(r"\RR", text)
        # A display scopes TeX's \def locally even before pdfmd 3.33.290. Use its global form for a later formula.
        text, _ = self.build("pdf", body.replace(r"\def", r"\gdef"), "-e", "pdflatex",
                             "--engine-fallback", "missing", "--no-cache")
        self.assertIn("Use", text)
        self.assertIn("R", text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_hidden_eager_and_global_tex_definitions_do_not_reach_latex(self):
        text = ("::: hide\n\n```{=latex}\n"
                "\\edef\\sample{\\number\\year}\n\\xdef\\other{sentinel}\n"
                "\\gdef\\third{sentinel}\n```\n\n:::\n\nVisible text.\n")
        latex, _ = self.build("latex", text, "--from", "markdown-latex_macros")
        self.assertIn("Visible text.", latex)
        for name in (r"\sample", r"\other", r"\third", "sentinel"):
            self.assertNotIn(name, latex)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_hidden_tex_definitions_remain_available_without_drawing_their_block(self):
        body = (r"""---
title: T
pdfmd-options: {office: {latex: off}}
---

:::: hide
Secret prose.

::: note
$$ \def\answer#1{#1+24680} $$

$$ \def\unused{0} + \text{Secret maths} $$
:::

\newcommand{\other}{13579}
::::

Use $\answer{2} + \other$.
""")
        for writer in ("html", "typst", "docx", "odt"):
            with self.subTest(writer=writer):
                text, _ = self.build(writer, body, *(("-e", "pandoc") if writer == "odt" else ()))
                self.assertIn("24680", text)
                self.assertIn("13579", text)
                self.assertNotIn("Secret", text)
        tex, _ = self.build("latex", body, "--from", "markdown-latex_macros")
        self.assertIn(r"\def\answer#1{#1+24680}", tex)
        self.assertIn(r"\newcommand{\other}{13579}", tex)
        self.assertNotIn("Secret", tex)
        if shutil.which("pdflatex"):
            pdf, _ = self.build("pdf", body, "--from", "markdown-latex_macros", "-e", "pdflatex",
                                "--engine-fallback", "missing", "--no-cache")
            for kept in ("24680", "13579"):
                self.assertIn(kept, pdf)
            self.assertNotIn("Secret", pdf)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_inert_comment_blocks_are_opt_in_and_precede_filters(self):
        text = ("""---
title: T
pdfmd-options: {comment-blocks: true}
---

:::: comment
OuterSecret

::: note
NestedSecret

```text
:::
```

:::

`n = 99`{=}
<!-- HtmlSecret -->
AfterFenceSecret
::::

Visible `n`{=}.

```markdown
::: comment
ExampleMarker
:::
```
""")
        self.folder.joinpath("doc.lua").write_text(
            'return {{Pandoc = function(doc) if pandoc.utils.stringify(doc):find("OuterSecret", 1, true) '
            'then doc.blocks:insert(pandoc.Para({pandoc.Str("FilterSawComment")})) end; return doc end}}',
            encoding="utf-8")
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                source = text if enabled else text.replace("comment-blocks: true", "comment-blocks: false")
                html, done = self.build("html", source, "--show-hidden", "--show-comments")
                for word in ("OuterSecret", "NestedSecret", "AfterFenceSecret", "HtmlSecret", "FilterSawComment", "99"):
                    self.assertEqual(word in html, not enabled, (word, done.stderr))
                self.assertIn("Visible", html)
                self.assertIn("ExampleMarker", html)

    def test_inert_comment_block_collisions_and_crlf(self):
        from pdfmd_filters.hidden import mask_comment_blocks

        text = """---
abstract: |
  ::: comment
  FrontExample
  :::
---

`::: comment`

<!--
::: comment
HtmlExample
:::
-->

$$
::: comment
MathExample
:::
$$

    ::: comment
    IndentedExample
    :::

::: COMMENT
CapitalExample
:::

\\::: comment
EscapedExample
:::

> :::   comment  :::
> PrivateQuote
> ::: note
> ~~~
> :::
> ~~~
> :::
> :::

::: comment
PrivateEOF
"""
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                original = text.replace("\n", newline)
                masked = mask_comment_blocks(original)
                self.assertEqual(masked.count(newline), original.count(newline))
                self.assertEqual(len(masked), len(original))
                start = original.index("> :::   comment")
                self.assertEqual(masked[:start], original[:start])
                self.assertNotIn("Private", masked)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc for calculator checks")
    def test_inert_comment_blocks_are_ignored_by_check_and_native(self):
        body = ("---\ntitle: T\npdfmd-options: {comment-blocks: true}\n---\n\n"
                "::: comment\nPrivateHeading\n\n`missing_in_comment`{=}\n\n`n = 99`{=}\n:::\n\n"
                "Visible `n`{=}.\n")
        self.source.write_text(body, encoding="utf-8")
        check = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), str(self.source), "--check"],
                               capture_output=True, encoding="utf-8", timeout=30)
        self.assertNotIn("missing_in_comment", check.stdout + check.stderr)
        self.assertIn("calc-undefined", check.stdout + check.stderr)
        for path in (None, self.source):
            native, _ = pdfmd.normalise_gfm(body, "inkmd", source_path=path)
            self.assertIn("Visible", native.text)
            self.assertNotIn("PrivateHeading", native.text)
