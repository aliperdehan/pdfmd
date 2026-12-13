"""Finishing touches on the built PDF, taken from mdpdf (v3.22.9): bookmarks from headings,
a running header and footer, linked files attached, PDF properties -- and the `mdpdf` command's
own keys. The end-to-end tests build with the built-in renderer (nothing on PATH but Python)."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

try:
    import pypdf
except ImportError:                                  # pragma: no cover
    pypdf = None

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# never read or write the real user's config and state while testing
import os as _os, tempfile as _tempfile  # noqa: E402
_os.environ["PDFMD_CONFIG"] = ""
_os.environ["XDG_CONFIG_HOME"] = _tempfile.mkdtemp(prefix="pdfmd-test-config-")
_os.environ["APPDATA"] = _os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402


class Templates(unittest.TestCase):
    def test_three_fields(self):
        self.assertEqual(pdfmd.parse_hf_template("a,b,c"), ("a", "b", "c"))
        self.assertEqual(pdfmd.parse_hf_template(",,{page}"), ("", "", "{page}"))

    def test_escaped_comma_stays_in_its_field(self):
        self.assertEqual(pdfmd.parse_hf_template(r"Smith\, J.,,{page}"), ("Smith, J.", "", "{page}"))

    def test_wrong_number_of_fields_is_an_error(self):
        for bad in ("a,b", "a,b,c,d", ""):
            with self.assertRaises(ValueError):
                pdfmd.parse_hf_template(bad)

    def test_fields_are_filled_and_unknown_braces_left_alone(self):
        values = {name: name.upper() for name in pdfmd.HF_FIELDS}
        self.assertEqual(pdfmd.fill_hf_field("{page}/{pages} {heading} {x}", values), "PAGE/PAGES HEADING {x}")

    def test_text_helvetica_cannot_draw(self):
        self.assertEqual(pdfmd.hf_text("Ünï"), "Ünï")
        self.assertEqual(pdfmd.hf_text("Привет"), "??????")
        self.assertEqual(pdfmd.hf_text("Žluťoučký"), "Žlutoucký")     # accents it can undo (Ž and ý it can draw)
        self.assertEqual(pdfmd.hf_text("Łódź"), "?ódz")              # a stroke letter it cannot


class Headings(unittest.TestCase):
    def test_atx_setext_and_what_is_skipped(self):
        text = ("---\ntitle: T\n---\n\n# One {#one .unnumbered}\n\n```\n# not a heading\n```\n\n"
                "<!--\n# commented\n-->\n\nTwo *words*\n---\n\n### [Linked](x.md) `code`\n\n- item\n---\n")
        self.assertEqual(pdfmd.markdown_headings([text]),
                         [(1, "One"), (2, "Two words"), (3, "Linked code")])

    def test_several_files_in_order(self):
        self.assertEqual(pdfmd.markdown_headings(["# A\n", "# B\n"]), [(1, "A"), (1, "B")])

    def test_found_on_the_page_that_has_them(self):
        pages = ["intro text", "1 Alpha heading\nbody", "more body", "2.1 Beta  heading"]
        found = pdfmd.locate_headings([(1, "Alpha heading"), (2, "Beta heading")], pages)
        self.assertEqual(found, [(1, 1, "Alpha heading"), (3, 2, "Beta heading")])

    def test_ligatures_and_case_do_not_matter(self):
        self.assertEqual(pdfmd.locate_headings([(1, "Office")], ["x", "OFFICE"]), [(1, 1, "Office")])
        self.assertEqual(pdfmd.locate_headings([(1, "Office")], ["x", "oﬃce"]), [(1, 1, "Office")])

    def test_a_contents_page_does_not_swallow_the_headings(self):
        titles = ["Alpha part", "Beta part", "Gamma part", "Delta part"]
        pages = ["Contents\n" + "\n".join(titles), "Alpha part text", "Beta part text",
                 "Gamma part text", "Delta part text"]
        found = pdfmd.locate_headings([(1, title) for title in titles], pages)
        self.assertEqual([page for page, _, _ in found], [1, 2, 3, 4])

    def test_a_heading_missing_from_the_pdf_is_skipped(self):
        self.assertEqual(pdfmd.locate_headings([(1, "Gone"), (1, "Here")], ["Here it is"]), [(0, 1, "Here")])


class MdpdfKeys(unittest.TestCase):
    def translate(self, *arguments):
        return pdfmd.mdpdf_translate(list(arguments))

    def test_every_key_maps_and_the_defaults_of_mdpdf_are_on(self):
        self.assertEqual(
            self.translate("-o", "out.pdf", "-h", "{page},,", "--footer", ",,{date}", "-t", "T", "-s", "S",
                           "-a", "A", "-k", "K,L", "-p", "A4", "doc.md"),
            ["--bookmarks", "--attach-links", "--out", "out.pdf", "--header", "{page},,", "--footer",
             ",,{date}", "--pdf-title", "T", "--pdf-subject", "S", "--pdf-author", "A", "--pdf-keywords",
             "K,L", "--paper", "a4", "doc.md"])

    def test_attached_and_equals_forms(self):
        self.assertEqual(self.translate("-oout.pdf", "--title=My doc", "--paper=Letter")[2:],
                         ["--out", "out.pdf", "--pdf-title", "My doc", "--paper", "letter"])

    def test_other_options_pass_through_in_place(self):
        self.assertEqual(self.translate("-e", "lualatex", "-v", "doc.md")[2:], ["-e", "lualatex", "-v", "doc.md"])

    def test_wildcards_are_expanded_and_several_inputs_make_one_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a.md").write_text("# A\n", encoding="utf-8")
            (Path(folder) / "b.md").write_text("# B\n", encoding="utf-8")
            result = self.translate(str(Path(folder) / "*.md"))
        self.assertEqual(result[2:4], [str(Path(folder) / "a.md"), str(Path(folder) / "b.md")])
        self.assertIn("--report", result)

    def test_one_input_is_not_a_report(self):
        self.assertNotIn("--report", self.translate("doc.md"))

    def test_a_second_positional_ending_in_pdf_is_the_output(self):
        # v3.30.39: `mdpdf in.md out.pdf`, as the Go mdpdf and md2static take it
        self.assertEqual(self.translate("doc.md", "made.pdf")[2:], ["doc.md", "--out", "made.pdf"])
        self.assertEqual(self.translate("a.md", "b.md", "All.PDF")[2:], ["a.md", "b.md", "--out", "All.PDF"])
        with tempfile.TemporaryDirectory() as folder:
            names = [str(Path(folder) / "a.md"), str(Path(folder) / "b.md")]
            for name in names:
                Path(name).write_text("# T\n", encoding="utf-8")
            result = self.translate(*names, "All.pdf")
        self.assertEqual(result[2:], [*names, "All.pdf"][:2] + ["--out", "All.pdf", "--report"])

    def test_it_is_left_alone_when_it_could_be_something_else(self):
        self.assertEqual(self.translate("-o", "x.pdf", "doc.md", "y.pdf").count("--out"), 1)     # an output already named
        self.assertNotIn("--out", self.translate("doc.md", "--cover", "cover.pdf"))              # an option's value
        self.assertNotIn("--out", self.translate("only.pdf"))                                    # nothing before it
        self.assertNotIn("--out", self.translate("a.pdf", "b.pdf"))                              # PDFs are not inputs to name

    def test_options_may_follow_it(self):
        self.assertEqual(self.translate("doc.md", "made.pdf", "-p", "A4", "-e", "inkmd")[2:],
                         ["doc.md", "--out", "made.pdf", "--paper", "a4", "-e", "inkmd"])
        self.assertEqual(self.translate("doc.md", "made.pdf", "-o", "x.pdf").count("--out"), 1)

    def test_the_npm_mdpdfs_keys(self):
        # v3.30.41: the npm mdpdf (Puppeteer) has its own keys under the same command name
        with mock.patch.dict(os.environ, {"MDPDF_STYLES": ""}):
            result = self.translate("--style", "s.css", "--format", "Letter", "--orientation", "landscape",
                                    "--border", "20mm", "--border-top=10px", "doc.md")
        self.assertEqual(result[:2], ["-e", "html"])                  # only an HTML engine reads a style sheet
        self.assertIn("--css", result)
        self.assertEqual(result[result.index("--paper") + 1], "letter")
        self.assertEqual([result[i + 1] for i, token in enumerate(result) if token == "-V"],
                         ["geometry:landscape", "geometry:margin=20mm", "geometry:top=7.5pt"])

    def test_mdpdf_styles_is_used_when_no_style_is_given(self):
        with mock.patch.dict(os.environ, {"MDPDF_STYLES": "env.css"}):
            self.assertIn("env.css", self.translate("doc.md"))
            self.assertNotIn("env.css", self.translate("--style", "own.css", "doc.md"))

    def test_a_header_that_is_an_html_file_is_the_npm_one_and_a_template_is_the_pypi_one(self):
        with contextlib.redirect_stderr(io.StringIO()) as noted:
            result = self.translate("--header", "head.hbs", "--h-height", "22", "--footer", ",,{page}", "--no-emoji", "doc.md")
        self.assertNotIn("--header", result)
        self.assertEqual(result[result.index("--footer") + 1], ",,{page}")
        for said in ("--header head.hbs", "--h-height 22", "--no-emoji"):
            self.assertIn(said, noted.getvalue())

    def test_the_entry_point_exists(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('mdpdf = "pdfmd:mdpdf_main"', text)


class Md2pdfKeys(unittest.TestCase):
    """v3.30.40: the `md2pdf` command answers jmaupetit's md2pdf, md-to-pdf and kxxoling's md2pdf."""

    def translate(self, *arguments):
        with contextlib.redirect_stderr(io.StringIO()) as noted:
            result = pdfmd.md2pdf_translate(list(arguments))
        self.noted = noted.getvalue()
        return result

    def test_a_file_alone_is_pdfmd(self):
        self.assertEqual(self.translate("x.md"), ["x.md"])
        self.assertEqual(self.noted, "")

    def test_jmaupetits_keys(self):
        self.assertEqual(self.translate("-i", "a.md", "-o", "b.pdf", "-c", "s.css", "-W", "2"),
                         ["-e", "html", "a.md", "--out", "b.pdf", "--css", "s.css", "-j", "2"])
        self.assertEqual(self.translate("--input=a.md", "--output=b.pdf")[:2], ["a.md", "--out"])

    def test_extensions_are_dropped_with_a_note_but_an_engine_after_e_is_an_engine(self):
        self.assertEqual(self.translate("-e", "pymdownx.emoji", "-C", "{}", "-i", "a.md"), ["a.md"])
        self.assertIn("-e pymdownx.emoji", self.noted)
        self.assertIn("-C {}", self.noted)
        self.assertEqual(self.translate("-e", "typst", "x.md"), ["-e", "typst", "x.md"])
        self.assertEqual(self.noted, "")

    def test_md_to_pdfs_keys(self):
        self.assertEqual(self.translate("x.md", "--stylesheet", "a.css", "--pdf-options", "{}", "--as-html", "-w"),
                         ["x.md", "--css", "a.css", "--to", "html", "-w"])      # HTML output reads the sheet itself
        self.assertIn("--pdf-options {}", self.noted)
        self.assertEqual(self.translate("x.md", "--css", "body { color: red }"), ["x.md"])        # a string of styles, not a file
        self.assertIn("--css body { color: red }", self.noted)

    def test_md_to_pdf_passes_body_classes_to_the_writer(self):
        self.assertEqual(self.translate("x.md", "--body-class=first second", "--body-class", "third", "--as-html"),
                         ["x.md", "--body-class", "first second", "--body-class", "third", "--to", "html"])
        self.assertEqual(self.noted, "")

    def test_a_theme_is_a_style_sheet_only_when_it_is_a_css_file(self):
        self.assertEqual(self.translate("x.md", "--theme=mine.css"), ["-e", "html", "x.md", "--css", "mine.css"])
        self.assertEqual(self.translate("x.md", "--theme", "github"), ["x.md"])
        self.assertIn("--theme github", self.noted)

    def test_a_named_engine_is_not_replaced_by_html(self):
        self.assertEqual(self.translate("x.md", "-c", "s.css", "-e", "weasyprint"), ["x.md", "--css", "s.css", "-e", "weasyprint"])

    def test_the_entry_point_exists(self):
        self.assertIn('md2pdf = "pdfmd:md2pdf_main"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class DocumentTitle(unittest.TestCase):
    def test_document_title_in_each_writer(self):
        engines = [name for name in ("typst", "xelatex") if shutil.which(name)]
        writers = ["html", "docx", "odt"]
        if engines and pypdf is not None:
            writers.append("pdf")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for writer in writers:
                for source_title in ("", "---\ntitle: Source title\n---\n\n"):
                    with self.subTest(writer=writer, source_title=bool(source_title)):
                        (root / "doc.md").write_text(source_title + "Body.\n", encoding="utf-8")
                        options = ["-e", engines[0]] if writer == "pdf" else []
                        out = root / f"out.{writer}"
                        done = subprocess.run(
                            [sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "-o", str(out),
                             "--document-title", "Explicit title", "--no-stamp", "--rewrite", *options],
                            cwd=root, capture_output=True, text=True, encoding="utf-8")
                        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                        if writer == "html":
                            self.assertIn("<title>Explicit title</title>", out.read_text(encoding="utf-8"))
                        elif writer == "pdf":
                            self.assertEqual(pypdf.PdfReader(out).metadata.title, "Explicit title")
                        else:
                            member = "docProps/core.xml" if writer == "docx" else "meta.xml"
                            with zipfile.ZipFile(out) as archive:
                                title = ElementTree.fromstring(archive.read(member)).find(
                                    ".//{http://purl.org/dc/elements/1.1/}title")
                            self.assertIsNotNone(title)
                            self.assertEqual(title.text, "Explicit title")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class BodyClass(unittest.TestCase):
    def test_body_class_in_both_html_routes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "doc.md").write_text("---\ntitle: Test\n---\n\nBody.\n", encoding="utf-8")
            for option in ("--standalone", "--self-contained"):
                with self.subTest(option=option):
                    out = root / "out.html"
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "--as-html", "-o", str(out),
                         "--body-class", 'one a"b', "--body-class=three", "--rewrite", option],
                        cwd=root, capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn('<body class="one a&quot;b three">', out.read_text(encoding="utf-8"))

    def test_body_class_ignored_for_other_writers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "doc.md").write_text("Body.\n", encoding="utf-8")
            done = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "-o", "out.docx", "--body-class", "test",
                 "--no-stamp"], cwd=root, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(done.stderr.count("pdfmd has no use for --body-class test; left out"), 1)
            self.assertTrue((root / "out.docx").is_file())


class PlainCompatibility(unittest.TestCase):
    def test_mixed_named_and_positional_inputs_keep_their_order(self):
        parser = pdfmd.build_parser()
        for arguments, expected, extra in (
            (["a.md", "--input", "b.md", "c.md", "--to", "html"], ["a.md", "b.md", "c.md"], []),
            (["a.md", "--input=b.md", "--to=html", "c.md", "--input=d.md"], ["a.md", "b.md", "c.md", "d.md"], []),
            (["a.md", "--input=b.md", "c.md", "--lua-filter", "f.lua"], ["a.md", "b.md", "c.md"], ["--lua-filter", "f.lua"]),
            (["same.md", "--input=b.md", "--lua-filter", "same.md", "--to=html", "c.md"],
             ["same.md", "b.md", "c.md"], ["--lua-filter", "same.md"]),
            (["a.md", "--input=b.md", "--", "--input=c.md", "d.md"], ["a.md", "b.md", "--input=c.md", "d.md"], []),
        ):
            with self.subTest(arguments=arguments):
                args, extras = parser.parse_known_args(["-b", *arguments])
                self.assertEqual(args.path, list(map(Path, expected)))
                self.assertEqual(extras, extra)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_mixed_inputs_all_reach_the_batch_planner(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("a", "b", "c"):
                (root / (name + ".md")).write_text(f"Text from {name}.\n", encoding="utf-8")
            done = subprocess.run(
                [sys.executable, str(ROOT / "scripts/pdfmd"), "-b", "-j", "1", "a.md", "--input", "b.md", "c.md",
                 "--to", "html", "--no-backup", "--no-stamp"],
                cwd=root, env={**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1"},
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            for name in ("a", "b", "c"):
                self.assertIn(f"Text from {name}.", (root / (name + ".html")).read_text(encoding="utf-8"))

    def test_aliases_share_pdfmd_settings_without_persona_defaults(self):
        parser = pdfmd.build_parser()
        args, extra = parser.parse_known_args([
            "--input=one.md", "two.md", "--input", "three.md", "--format=Letter", "--orientation", "LANDSCAPE",
            "--border=20mm", "--border-top", "10px", "--border-right=1in", "--workers=2", "--document-title", "Example",
        ])
        self.assertEqual(extra, [])
        self.assertEqual(args.path, [Path("one.md"), Path("two.md"), Path("three.md")])
        self.assertEqual(args.paper, "letter,landscape")
        self.assertEqual(args.variable, ["geometry:margin=20mm", "geometry:top=7.5pt", "geometry:right=1in"])
        self.assertEqual((args.jobs, args.document_title), (2, "Example"))
        self.assertFalse(args.bookmarks or args.attach_links or args.report)

    def test_stylesheets_keep_order_and_an_explicit_engine(self):
        parser = pdfmd.build_parser()
        args = parser.parse_args(["one.md", "--css", "a.css", "--style=b.css", "--stylesheet", "c.css"])
        self.assertEqual(args.css, ["a.css", "b.css", "c.css"])
        self.assertEqual(args.engine, "html")
        args = parser.parse_args(["one.md", "--css-file", "a.css", "-e", "typst", "--as-html"])
        self.assertEqual((args.css, args.engine, args.to), (["a.css"], "typst", "html"))

    def test_collisions_and_literal_paths_keep_their_plain_meanings(self):
        parser = pdfmd.build_parser()
        args, extra = parser.parse_known_args([
            "one.md", "--title=downstream", "-e", "typst", "--css", "style.css", "--header", ",,{page}",
        ])
        self.assertEqual(extra, ["--title=downstream"])
        self.assertEqual((args.engine, args.css, args.header), ("typst", ["style.css"], ",,{page}"))
        args = parser.parse_args(["--", "--as-html", "--input=one.md"])
        self.assertEqual(args.path, [Path("--as-html"), Path("--input=one.md")])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_registered_aliases_do_not_shadow_pandoc_options(self):
        from pdfmd_args import PERSONA_ALIASES

        parser = pdfmd.build_parser()
        group = next(group for group in parser._action_groups if group.title == PERSONA_ALIASES)
        aliases = {name for action in group._group_actions for name in action.option_strings}
        self.assertTrue(aliases)
        self.assertTrue(all(name.startswith("--") for name in aliases))
        help_text = subprocess.check_output(["pandoc", "--help"], text=True, encoding="utf-8")
        pandoc_flags = set(re.findall(r"(?<!\w)--[a-z][a-z0-9-]*", help_text))
        self.assertEqual(aliases & pandoc_flags, set())

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_plain_cli_builds_html_with_the_style_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "input.md").write_text("---\ntitle: Example\n---\n\nText.\n", encoding="utf-8")
            (root / "layout.css").write_text("body { color: navy }\n", encoding="utf-8")
            done = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--input", "input.md", "--as-html",
                 "--stylesheet", "layout.css", "--standalone", "-o", "sample.html", "--no-backup", "--no-stamp"],
                cwd=root, env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"},
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertRegex((root / "sample.html").read_text(encoding="utf-8"), r'href="[^"]*layout\.css"')


class InkmdKeys(unittest.TestCase):
    def test_keys_are_renamed_in_place_and_the_engine_is_added(self):
        self.assertEqual(pdfmd.inkmd_translate(["doc.md", "-o", "x.pdf", "--page-size", "A4", "--family", "times"]),
                         ["-e", "inkmd", "doc.md", "--out", "x.pdf", "--paper", "a4", "--family", "times"])
        self.assertEqual(pdfmd.inkmd_translate(["--output=x.pdf", "--no-html"]),
                         ["-e", "inkmd", "--out", "x.pdf", "--no-html"])

    def test_a_named_engine_is_kept(self):
        for engine in (["-e", "lualatex"], ["--engine", "typst"], ["-elualatex"], ["--engine=typst"]):
            self.assertEqual(pdfmd.inkmd_translate([*engine, "doc.md"])[:len(engine)], engine)
            self.assertNotIn("inkmd", pdfmd.inkmd_translate([*engine, "doc.md"])[:2])

    def test_the_entry_point_exists(self):
        self.assertIn('inkmd = "pdfmd:inkmd_main"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def run_inkmd(self, folder, *arguments, stdin=None):
        empty = Path(folder) / "empty-bin"
        empty.mkdir(exist_ok=True)
        code = ("import sys; sys.path.insert(0, %r); import pdfmd; sys.argv[0] = 'inkmd'; pdfmd.inkmd_main()"
                % str(ROOT))
        return subprocess.run([sys.executable, "-c", code, *arguments], cwd=folder, input=stdin,
                              env={**os.environ, "PATH": str(empty), "PDFMD_CALIBRE": "", "PDFMD_NO_PROMPT": "1"}, capture_output=True)

    @unittest.skipIf(pypdf is None, "pypdf not installed")
    def test_standard_input_to_standard_output(self):
        with tempfile.TemporaryDirectory() as folder:
            done = self.run_inkmd(folder, "--page-size", "letter", stdin=b"# Hi\n\nText.\n")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(done.stdout.startswith(b"%PDF-"))
            (Path(folder) / "piped.pdf").write_bytes(done.stdout)
            reader = pypdf.PdfReader(Path(folder) / "piped.pdf")
            self.assertEqual(round(float(reader.pages[0].mediabox.width)), 612)
            self.assertEqual([path.name for path in Path(folder).iterdir() if path.name.startswith(".inkmd")], [])

    @unittest.skipIf(pypdf is None, "pypdf not installed")
    def test_a_file_with_output_not_a_terminal_goes_to_standard_output_and_o_writes_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "doc.md").write_text("# Doc\n\nText.\n", encoding="utf-8")
            piped = self.run_inkmd(folder, "doc.md")
            self.assertTrue(piped.stdout.startswith(b"%PDF-"), piped.stderr)
            self.assertFalse((Path(folder) / "doc.pdf").exists())
            self.assertEqual((Path(folder) / "doc.md").read_text(encoding="utf-8"), "# Doc\n\nText.\n")
            filed = self.run_inkmd(folder, "doc.md", "-o", "made.pdf", "--family", "times")
            self.assertEqual(filed.returncode, 0, filed.stderr)
            self.assertTrue((Path(folder) / "made.pdf").read_bytes().startswith(b"%PDF-"))

    def test_equals_form_out_writes_pdf_to_stdout(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "doc.md").write_text("# Doc\n", encoding="utf-8")
            done = self.run_inkmd(folder, "doc.md", "--out=-")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(done.stdout.startswith(b"%PDF-"))

    def test_a_failed_build_fails_the_command_and_prints_no_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            done = self.run_inkmd(folder, "missing.md")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(done.stdout, b"")


class BatchmdKeys(unittest.TestCase):
    def translate(self, *arguments):
        return pdfmd.batchmd_translate(list(arguments))

    def test_batch_mode_is_added_and_the_current_folder_is_the_default(self):
        self.assertEqual(self.translate(), ["--batch", "."])
        self.assertEqual(self.translate("-e", "inkmd"), ["--batch", "-e", "inkmd", "."])

    def test_a_named_folder_is_kept(self):
        self.assertEqual(self.translate("notes"), ["--batch", "notes"])
        self.assertEqual(self.translate("-e", "lualatex", "notes"), ["--batch", "-e", "lualatex", "notes"])

    def test_a_value_is_not_mistaken_for_a_folder(self):
        self.assertEqual(self.translate("-e", "lualatex"), ["--batch", "-e", "lualatex", "."])
        self.assertEqual(self.translate("--header", "a,b"), ["--batch", "--header", "a,b", "."])

    def test_help_and_version_pass_through_unchanged(self):
        self.assertEqual(self.translate("--help"), ["--batch", "--help"])
        self.assertEqual(self.translate("-h"), ["--batch", "-h"])
        self.assertEqual(self.translate("--version"), ["--batch", "--version"])

    def test_the_entry_point_exists(self):
        self.assertIn('batchmd = "pdfmd:batchmd_main"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    @unittest.skipIf(pypdf is None, "pypdf not installed")
    def test_the_batchmd_command_line_builds_every_file_in_the_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.md").write_text("# A\n\nFirst.\n", encoding="utf-8")
            (root / "b.md").write_text("# B\n\nSecond.\n", encoding="utf-8")
            empty = root / "empty-bin"
            empty.mkdir()
            code = ("import sys; sys.path.insert(0, %r); import pdfmd; sys.argv[0] = 'batchmd'; pdfmd.batchmd_main()"
                    % str(ROOT))
            done = subprocess.run([sys.executable, "-c", code, "-e", "inkmd"], cwd=root,
                                  env={**os.environ, "PATH": str(empty), "PDFMD_CALIBRE": "", "PDFMD_NO_PROMPT": "1"},
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            for name in ("a.pdf", "b.pdf"):
                self.assertTrue((root / name).read_bytes().startswith(b"%PDF-"), name)


@unittest.skipIf(pypdf is None, "pypdf not installed")
class FinishedPdf(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)
        filler = "\n\n".join(f"Filler paragraph {number} " + "word " * 80 for number in range(12))
        (self.root / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (self.root / "doc.md").write_text(
            f"---\ntitle: Demo\n---\n\n# Alpha\n\n{filler}\n\nSee [the data](data.csv) and [web](https://example.com).\n\n"
            "## Sub one\n\nMore.\n\n# Beta\n\nSecond.\n\n<!-- pagebreak -->\n\n# Gamma\n\nEnd.\n", encoding="utf-8")

    def run_pdfmd(self, *arguments):
        empty = self.root / "empty-bin"
        empty.mkdir(exist_ok=True)
        environment = {**os.environ, "PATH": str(empty), "PDFMD_CALIBRE": "", "PDFMD_NO_PROMPT": "1"}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], cwd=self.root,
                              env=environment, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return pypdf.PdfReader(self.root / "doc.pdf"), done

    @staticmethod
    def titles(reader):
        return [item.title if not isinstance(item, list) else [sub.title for sub in item]
                for item in reader.outline]

    def test_nothing_changes_unless_asked(self):
        reader, done = self.run_pdfmd("doc.md", "-e", "inkmd")
        self.assertEqual(reader.outline, [])
        self.assertEqual(list(reader.attachments), [])
        self.assertNotIn("PDF   ", done.stdout)

    def test_bookmarks_follow_the_headings(self):
        reader, _ = self.run_pdfmd("doc.md", "-e", "inkmd", "--bookmarks")
        self.assertEqual(self.titles(reader), ["Alpha", ["Sub one"], "Beta", "Gamma"])
        pages = [reader.get_destination_page_number(item) for item in reader.outline if not isinstance(item, list)]
        self.assertEqual(pages, sorted(pages))
        self.assertGreater(pages[-1], pages[0])

    def test_header_and_footer_on_every_page(self):
        reader, _ = self.run_pdfmd("doc.md", "-e", "inkmd", "--header", "{title},,{date}",
                                   "--footer", "Page {page} of {pages},{header},")
        count = len(reader.pages)
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            self.assertIn("Demo", text)
            self.assertIn(f"Page {number} of {count}", text)

    def test_linked_file_is_attached_and_marked(self):
        reader, _ = self.run_pdfmd("doc.md", "-e", "inkmd", "--attach-links")
        self.assertEqual([data.replace(b"\r\n", b"\n") for data in reader.attachments["linked/data.csv"]],
                         [b"a,b\n1,2\n"])
        kinds = [annotation.get_object()["/Subtype"] for page in reader.pages for annotation in page.get("/Annots", [])]
        self.assertIn("/FileAttachment", kinds)
        self.assertIn("/Link", kinds)                       # the web link is still a link

    def test_properties_and_paper(self):
        reader, _ = self.run_pdfmd("doc.md", "-e", "inkmd", "--pdf-author", "A. Writer", "--pdf-subject", "S",
                                   "--pdf-keywords", "k1, k2", "--paper", "letter")
        self.assertEqual(reader.metadata["/Author"], "A. Writer")
        self.assertEqual(reader.metadata["/Subject"], "S")
        self.assertEqual(reader.metadata["/Keywords"], "k1, k2")
        self.assertEqual(reader.metadata["/Title"], "Demo")      # the document's own is kept
        self.assertEqual(round(float(reader.pages[0].mediabox.width)), 612)

    def test_all_together_with_the_source_attached(self):
        reader, _ = self.run_pdfmd("doc.md", "-e", "inkmd", "--bookmarks", "--attach-links", "--attach-source",
                                   "--pdf-author", "A")
        # the linked file is also a file the text reads: stored with the source (v3.28.15), beside the --attach-links copy;
        # a CSV is a block of the source's own text since v3.28.39, so only the paperclip copy is a file of its own
        self.assertEqual({"linked/data.csv", "pdfmd-manifest.json", "pdfmd-source.md"}, set(reader.attachments))
        self.assertIn("path: data.csv", reader.attachments["pdfmd-source.md"][0].decode("utf-8"))
        self.assertEqual(len(self.titles(reader)), 4)
        self.assertEqual(reader.metadata["/Author"], "A")

    def test_bad_template_is_reported_and_the_pdf_is_still_built(self):
        empty = self.root / "empty-bin"
        empty.mkdir()
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "-e", "inkmd", "--header", "a,b"],
                              cwd=self.root, env={**os.environ, "PATH": str(empty), "PDFMD_CALIBRE": "", "PDFMD_NO_PROMPT": "1"},
                              capture_output=True, text=True, encoding="utf-8")
        self.assertIn("needs three comma-separated fields", done.stderr)
        self.assertTrue((self.root / "doc.pdf").is_file())

    def test_the_mdpdf_command_line(self):
        empty = self.root / "empty-bin"
        empty.mkdir()
        done = subprocess.run(
            [sys.executable, "-c", "import sys; sys.path.insert(0, %r); import pdfmd; sys.argv[0] = 'mdpdf'; pdfmd.mdpdf_main()"
             % str(ROOT), "-o", "made.pdf", "-f", ",,{page}", "-a", "N. Lorrain", "-p", "A4", "-e", "inkmd", "doc.md"],
            cwd=self.root, env={**os.environ, "PATH": str(empty), "PDFMD_CALIBRE": "", "PDFMD_NO_PROMPT": "1"},
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        reader = pypdf.PdfReader(self.root / "made.pdf")
        self.assertEqual(reader.metadata["/Author"], "N. Lorrain")
        self.assertIn("linked/data.csv", reader.attachments)
        self.assertEqual(len(self.titles(reader)), 4)
        self.assertIn("1", reader.pages[0].extract_text().splitlines()[-1])


@unittest.skipIf(pypdf is None, "pypdf not installed")
class AttachingKeepsTheDocument(unittest.TestCase):
    def test_properties_bookmarks_and_earlier_files_survive_an_attach(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.pdf"
            writer = pypdf.PdfWriter()
            writer.add_blank_page(width=200, height=200)
            writer.add_outline_item("Top", 0)
            writer.add_metadata({"/Title": "Kept"})
            writer.add_attachment("first.txt", b"one")
            with path.open("wb") as handle:
                writer.write(handle)
            pdfmd.write_pdf_attachments(path, {"second.txt": b"two"})
            reader = pypdf.PdfReader(path)
            self.assertEqual(reader.metadata["/Title"], "Kept")
            self.assertEqual([item.title for item in reader.outline], ["Top"])
            self.assertEqual(set(reader.attachments), {"first.txt", "second.txt"})


if __name__ == "__main__":
    unittest.main()
