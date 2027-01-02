"""Word (.docx), OpenDocument (.odt) and Rich Text (.rtf) inputs into every non-PDF format."""

from __future__ import annotations

import base64
import gzip
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pdfmd  # noqa: E402,F401  (puts lib/ on the path)
from env_support import hidden_tools  # noqa: E402
from pandoc_support import PANDOC_VERSION  # noqa: E402

PANDOC = shutil.which("pandoc")
OLDEST = PANDOC_VERSION <= (3, 1, 3)
not_with_the_oldest_pandoc = unittest.skipIf(OLDEST, "a known open fault with Pandoc 3.1.3: TODO.md, \"a Word file built with an old Pandoc\"")
SOFFICE = shutil.which("soffice") or next((path for path in ("/Applications/LibreOffice.app/Contents/MacOS/soffice",) if os.path.exists(path)), None)

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cfc0f01f0005000201a5f645400000000049454e44ae426082"
)

ALL_TARGETS = (
    "html", "epub", "docx", "odt", "rtf", "markdown", "gfm",
    "txt", "org", "rst", "jira", "docbook", "latex", "typst",
)

TARGET_EXTENSIONS = {
    "html": ".html",
    "epub": ".epub",
    "docx": ".docx",
    "odt": ".odt",
    "rtf": ".rtf",
    "markdown": ".md",
    "gfm": ".md",
    "txt": ".txt",
    "org": ".org",
    "rst": ".rst",
    "jira": ".jira",
    "docbook": ".xml",
    "latex": ".tex",
    "typst": ".typ",
}


def _docx_paragraph(text: str, style: str | None = None) -> str:
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{escaped}</w:t></w:r></w:p>'


def _replace_zip_entries(source: Path, dest: Path, updates: dict[str, bytes]) -> None:
    seen = set()
    with zipfile.ZipFile(source, "r") as zin, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = updates.get(info.filename, zin.read(info.filename))
            seen.add(info.filename)
            zout.writestr(info, data)
        for name, data in updates.items():
            if name not in seen:
                zout.writestr(name, data)


def _read_target_text(path: Path, target: str) -> str:
    if target == "docx":
        with zipfile.ZipFile(path) as archive:
            return archive.read("word/document.xml").decode("utf-8", errors="replace")
    if target == "odt":
        with zipfile.ZipFile(path) as archive:
            return archive.read("content.xml").decode("utf-8", errors="replace")
    if target == "epub":
        with zipfile.ZipFile(path) as archive:
            parts = [archive.read(name).decode("utf-8", errors="replace")
                     for name in archive.namelist() if name.endswith((".xhtml", ".html", ".opf"))]
            return "\n".join(parts)
    return path.read_text(encoding="utf-8", errors="replace")


def _assert_heading_in_target(test: unittest.TestCase, path: Path, target: str, heading: str) -> None:
    text = _read_target_text(path, target)
    if target == "html":
        test.assertRegex(text, rf"<h1\b[^>]*>.*{re.escape(heading)}.*</h1>")
    elif target == "epub":
        test.assertRegex(text, rf"<h1\b[^>]*>.*{re.escape(heading)}.*</h1>")
    elif target == "docx":
        test.assertRegex(text, rf'(?s)Heading1.*?{re.escape(heading)}')
    elif target == "odt":
        test.assertRegex(text, rf'(?s)<text:h\b[^>]*>.*?{re.escape(heading)}.*?</text:h>')
    elif target == "rtf":
        test.assertRegex(text, rf"\\outlinelevel0[^\n}}]*{re.escape(heading)}")
    elif target in ("markdown", "gfm"):
        test.assertRegex(text, rf"(?m)^#\s+{re.escape(heading)}\b")
    elif target == "txt":
        test.assertRegex(text, rf"(?m)^{re.escape(heading)}\r?\n=+$")
    elif target == "org":
        test.assertRegex(text, rf"(?m)^\*\s+{re.escape(heading)}\b")
    elif target == "rst":
        test.assertRegex(text, rf"(?m)^{re.escape(heading)}\r?\n=+$")
    elif target == "jira":
        test.assertRegex(text, rf"(?m)^h1\.\s+.*{re.escape(heading)}")
    elif target == "docbook":
        test.assertRegex(text, rf"<title>{re.escape(heading)}</title>")
    elif target == "latex":
        test.assertRegex(text, rf"\\section\{{{re.escape(heading)}\}}")
    elif target == "typst":
        test.assertRegex(text, rf"(?m)^=\s+{re.escape(heading)}\b")
    else:
        test.assertIn(heading, text)


class WithoutPandoc(unittest.TestCase):
    """Tests that run even when Pandoc is not installed."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="pdfmd-office-nopandoc-")
        self.addCleanup(self._dir.cleanup)
        self.folder = Path(self._dir.name).resolve()

    def run_pdfmd(self, *args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        env = {**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1",
               "PDFMD_NO_SOFFICE": "1", **(env_extra or {})}
        return subprocess.run(
            [sys.executable, str(ROOT / "pdfmd.py"), *args, "--no-stamp", "--no-backup"],
            cwd=self.folder, env=env, capture_output=True, text=True,
            encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60,
        )

    def test_missing_pandoc_gives_usual_message(self):
        for name in ("report.docx", "report.odt", "report.rtf"):
            (self.folder / name).write_bytes(b"placeholder")
            with self.subTest(name=name):
                done = self.run_pdfmd(name, "--to", "html", env_extra={**hidden_tools(self.folder / "empty-bin"), "PATH": str(self.folder / "empty-bin")})
                self.assertNotEqual(done.returncode, 0)
                combined = done.stdout + done.stderr
                self.assertIn("pandoc", combined.lower())
                self.assertNotIn("Traceback", combined)

    def test_unsupported_office_formats_keep_updated_refusal(self):
        for suffix in (".xlsx", ".xls", ".pptx", ".ppt"):
            path = self.folder / f"slides{suffix}"
            path.write_bytes(b"placeholder")
            with self.subTest(suffix=suffix):
                done = self.run_pdfmd(path.name, "--to", "html")
                self.assertNotEqual(done.returncode, 0)
                combined = done.stdout + done.stderr
                self.assertIn("only direct PDF conversion", combined)
                self.assertIn(".docx", combined)
                self.assertIn(".odt", combined)
                self.assertIn(".rtf", combined)
                self.assertNotIn("Traceback", combined)

    def test_same_format_refused_with_one_sentence(self):
        for suffix, target in ((".docx", "docx"), (".odt", "odt"), (".rtf", "rtf")):
            path = self.folder / f"report{suffix}"
            path.write_bytes(b"placeholder")
            for args in (("-o", f"copy{suffix}"), ("--to", target)):
                with self.subTest(suffix=suffix, args=args):
                    done = self.run_pdfmd(path.name, *args)
                    self.assertNotEqual(done.returncode, 0)
                    combined = (done.stderr or done.stdout).strip()
                    self.assertNotIn("Traceback", combined)
                    self.assertFalse((self.folder / f"copy{suffix}").exists())
                    self.assertIn(target, combined.lower())
                    lines = [line for line in combined.splitlines() if line.strip() and not line.startswith("NOTE  ")]
                    self.assertEqual(len(lines), 1, combined)

    def test_pdf_target_stays_on_direct_soffice_route(self):
        (self.folder / "report.docx").write_bytes(b"PK\x03\x04placeholder")
        done = self.run_pdfmd("report.docx", env_extra={**hidden_tools(self.folder / "empty-bin"), "PATH": str(self.folder / "empty-bin")})
        self.assertNotEqual(done.returncode, 0)
        combined = done.stdout + done.stderr
        self.assertIn("soffice", combined.lower())
        self.assertNotIn("Traceback", combined)

    def test_word_comment_count_handles_empty_populated_and_corrupt_archives(self):
        from pdfmd_routing.office import word_comment_count

        empty = self.folder / "empty.docx"
        with zipfile.ZipFile(empty, "w") as archive:
            archive.writestr(
                "word/comments.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>',
            )
        self.assertEqual(word_comment_count(empty), 0)

        populated = self.folder / "noted.docx"
        with zipfile.ZipFile(populated, "w") as archive:
            archive.writestr(
                "word/comments.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:comment w:id="0" w:author="A"><w:p><w:r><w:t>One</w:t></w:r></w:p></w:comment>'
                '<w:comment w:id="1" w:author="B"><w:p><w:r><w:t>Two</w:t></w:r></w:p></w:comment>'
                '</w:comments>',
            )
        self.assertEqual(word_comment_count(populated), 2)

        corrupt = self.folder / "corrupt.docx"
        corrupt.write_bytes(b"not a zip")
        self.assertEqual(word_comment_count(corrupt), 0)
        self.assertEqual(word_comment_count(self.folder / "plain.odt"), 0)

    def test_import_validation_refuses_missing_unsupported_symlink_and_nonempty(self):
        from pdfmd_base import UsageError
        from pdfmd_routing.office import _count_review_spans, _import_root, import_office_project

        with self.assertRaises(UsageError):
            import_office_project(self.folder / "missing.docx")

        sheet = self.folder / "data.xlsx"
        sheet.write_bytes(b"PK\x03\x04")
        with self.assertRaises(UsageError):
            import_office_project(sheet)

        src = self.folder / "paper.docx"
        src.write_bytes(b"PK\x03\x04")

        existing_file = self.folder / "taken"
        existing_file.write_text("hi", encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            _import_root(src, existing_file)
        self.assertIn("file", str(ctx.exception))

        nonempty = self.folder / "nonempty"
        nonempty.mkdir()
        (nonempty / "keep.md").write_text("keep", encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            _import_root(src, nonempty)
        self.assertIn("not empty", str(ctx.exception))

        empty_dir = self.folder / "empty_ok"
        empty_dir.mkdir()
        self.assertEqual(_import_root(src, empty_dir), empty_dir)

        try:
            link = self.folder / "link_dest"
            link.symlink_to(empty_dir)
        except OSError:
            link = None
        if link is not None:
            with self.assertRaises(SystemExit) as ctx:
                _import_root(src, link)
            self.assertIn("symbolic link", str(ctx.exception))

        ast = self.folder / "tree.json"
        ast.write_text(json.dumps({
            "blocks": [{
                "t": "Para",
                "c": [
                    {"t": "Span", "c": [["", ["insertion"], [["author", "Ada"]]], [{"t": "Str", "c": "new"}]]},
                    {"t": "Span", "c": [["", ["deletion"], [["author", "Ada"]]], [{"t": "Str", "c": "old"}]]},
                    {"t": "Span", "c": [["0", ["comment-start"], [["author", "Ada"]]], [{"t": "Str", "c": "note"}]]},
                    {"t": "Span", "c": [["0", ["comment-end"], []], []]},
                ],
            }]
        }), encoding="utf-8")
        self.assertEqual(_count_review_spans(ast), (1, 2))


@unittest.skipUnless(PANDOC, "needs Pandoc")
class OfficeInputConversions(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="pdfmd-test-office-")
        self.addCleanup(self._dir.cleanup)
        self.folder = Path(self._dir.name).resolve()
        self.env = {**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1", "PDFMD_NO_SOFFICE": "1"}

    def make_office(self, name: str, markdown: str, *, with_image: bool = False) -> Path:
        if with_image:
            (self.folder / "dot.png").write_bytes(PNG)
        src = self.folder / "_src.md"
        src.write_text(markdown, encoding="utf-8")
        out = self.folder / name
        subprocess.run([PANDOC, str(src), "-s", "-o", str(out)], cwd=self.folder, check=True, capture_output=True)
        src.unlink()
        return out

    def run_pdfmd(self, *args: str, cwd: Path | None = None, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        env = {**self.env, **(env_extra or {})}
        return subprocess.run(
            [sys.executable, str(ROOT / "pdfmd.py"), *args, "--no-stamp", "--no-backup"],
            cwd=cwd or self.folder, env=env, capture_output=True, text=True,
            encoding="utf-8", stdin=subprocess.DEVNULL, timeout=90,
        )

    def test_all_fourteen_targets_keep_single_top_heading(self):
        heading = "Single Top Heading"
        markdown = f"# {heading}\n\nA body paragraph with *emphasis*.\n"
        docx = self.make_office("report.docx", markdown)
        odt = self.make_office("notes.odt", markdown)
        rtf = self.make_office("letter.rtf", markdown)

        # Every target from .docx (except docx itself), plus docx from .odt and .rtf, plus odt/rtf from .docx
        cases = [(docx, target) for target in ALL_TARGETS if target != "docx"]
        cases += [(odt, "docx"), (odt, "html"), (odt, "markdown"), (odt, "latex"), (odt, "typst")]
        cases += [(rtf, "docx"), (rtf, "odt"), (rtf, "html"), (rtf, "markdown"), (rtf, "txt")]

        for source, target in cases:
            with self.subTest(source=source.name, target=target):
                out_dir = self.folder / f"out_{source.stem}_{target}"
                out_dir.mkdir()
                copy = out_dir / source.name
                shutil.copyfile(source, copy)
                done = self.run_pdfmd(copy.name, "--to", target, cwd=out_dir)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                expected = out_dir / (copy.stem + TARGET_EXTENSIONS[target])
                self.assertTrue(expected.is_file(), f"missing {expected}: {done.stdout}\n{done.stderr}")
                self.assertIn(f"OK    {copy.name} > {expected.name}", done.stdout)
                self.assertNotIn("pdfmd-office-in-", done.stdout + done.stderr)
                _assert_heading_in_target(self, expected, target, heading)

    @not_with_the_oldest_pandoc
    def test_title_paragraph_metadata_for_docx_and_bold_left_alone_for_odt_and_rtf(self):
        markdown = "---\ntitle: Document Title\nsubtitle: Sub Line\nauthor: A. Writer\ndate: 2026-12-30\n---\n\n# Section One\n\nBody.\n"
        docx = self.make_office("titled.docx", markdown)
        odt = self.make_office("titled.odt", markdown)
        rtf = self.make_office("titled.rtf", markdown)

        done_docx = self.run_pdfmd(docx.name, "--to", "html", "-s", "-o", "titled_docx.html")
        self.assertEqual(done_docx.returncode, 0, done_docx.stdout + done_docx.stderr)
        html_docx = (self.folder / "titled_docx.html").read_text(encoding="utf-8")
        self.assertIn("<title>Document Title</title>", html_docx)
        self.assertIn("Section One", html_docx)

        for src, name in ((odt, "titled_odt.md"), (rtf, "titled_rtf.md")):
            with self.subTest(src=src.name):
                done = self.run_pdfmd(src.name, "-o", name)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                text = (self.folder / name).read_text(encoding="utf-8")
                self.assertIn("**Document Title**", text)
                self.assertIn("# Section One", text)

    def test_pictures_embedded_or_copied_beside_without_overwriting(self):
        markdown = "# Pictures\n\n![dot](dot.png)\n\nAfter.\n"
        docx = self.make_office("pic.docx", markdown, with_image=True)
        odt = self.make_office("pic.odt", markdown, with_image=True)
        rtf = self.make_office("pic.rtf", markdown, with_image=True)

        # Embedded in self-contained HTML, EPUB, ODT, DOCX, RTF
        done = self.run_pdfmd(docx.name, "--to", "html", "--self-contained", "-o", "embedded.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("data:image/png;base64,", (self.folder / "embedded.html").read_text(encoding="utf-8"))
        self.assertFalse((self.folder / "media").exists())

        done = self.run_pdfmd(docx.name, "--to", "epub", "-o", "embedded.epub")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with zipfile.ZipFile(self.folder / "embedded.epub") as archive:
            self.assertTrue(any(name.endswith(".png") for name in archive.namelist()), archive.namelist())

        done = self.run_pdfmd(odt.name, "--to", "docx", "-o", "from_odt.docx")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with zipfile.ZipFile(self.folder / "from_odt.docx") as archive:
            self.assertTrue(any(name.startswith("word/media/") for name in archive.namelist()), archive.namelist())

        done = self.run_pdfmd(rtf.name, "--to", "html", "--self-contained", "-o", "rtf_pic.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("data:image/png;base64,", (self.folder / "rtf_pic.html").read_text(encoding="utf-8"))

        # Copied beside output for markdown, plain html, typst — never overwriting existing files!
        md_dir = self.folder / "md_out"
        md_dir.mkdir()
        done = self.run_pdfmd(str(docx), "-o", str(md_dir / "pic.md"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        md_text = (md_dir / "pic.md").read_text(encoding="utf-8")
        match = re.search(r"\((media/[^)]+)\)", md_text)
        self.assertIsNotNone(match, md_text)
        copied = md_dir / match.group(1)
        self.assertTrue(copied.is_file(), (match.group(1), list(md_dir.rglob("*"))))
        self.assertEqual(copied.read_bytes(), PNG)

        # Must never overwrite an existing file in media/
        copied.write_bytes(b"KEEP-EXISTING")
        done = self.run_pdfmd(str(docx), "-o", str(md_dir / "pic2.md"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(copied.read_bytes(), b"KEEP-EXISTING")

        # Typst keeps relative media/ path, no scratch path
        typ_dir = self.folder / "typ_out"
        typ_dir.mkdir()
        done = self.run_pdfmd(str(docx), "-o", str(typ_dir / "pic.typ"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        typ_text = (typ_dir / "pic.typ").read_text(encoding="utf-8")
        self.assertIn("media/", typ_text)
        self.assertNotIn("pdfmd-office-in-", typ_text)

    def test_text_stays_text_hostile_docx_odt_and_rtf(self):
        # Set up files in the folder that hostile content tries to read or execute
        (self.folder / "secret.md").write_text("TOP_SECRET_INCLUDE_PAYLOAD\n", encoding="utf-8")
        (self.folder / "secret.csv").write_text("a,b\n10,20\n", encoding="utf-8")
        (self.folder / "secret.txt").write_text("SECRET_LINK_TARGET\n", encoding="utf-8")
        secret_png = self.folder / "secret.png"
        secret_png.write_bytes(PNG)

        # Enable aggressive pdfmd options in user config to prove text STILL stays text!
        cfg = self.folder / "user-config.yaml"
        cfg.write_text(
            "options:\n"
            "  flavour: obsidian\n"
            "  markup: all\n"
            "  pagebreak: all\n"
            "  linebreak: all\n"
            "  raw: all\n"
            "  rst-constructs: true\n"
            "  dialect-detect: deep\n"
            "  comment-blocks: true\n",
            encoding="utf-8",
        )
        hostile_env = {"PDFMD_CONFIG": str(cfg)}

        # Build hostile DOCX by editing the zip directly
        base_docx = self.make_office("base.docx", "# Heading\n\nPLACEHOLDER\n", with_image=True)
        hostile_lines = [
            "---",
            "pdfmd-options: {kit: nonexistent-evil-kit}",
            "header-includes: \\usepackage{evilpackage}",
            "---",
            "+++",
            "title = \"toml-evil\"",
            "+++",
            "![[secret.md]]",
            "[[secret]]",
            "\\input{secret.txt}",
            "\\include{secret}",
            "\\includegraphics{secret.png}",
            "\\md{**macro-expanded**}",
            "\\ce{H2O}",
            "::: {.csv file=\"secret.csv\"}",
            ":::",
            "::: calc",
            "z = 40 + 2 {ans}",
            ":::",
            "::: {.calc-each data=\"secret.csv\"}",
            "y = {a} + {b} {ans}",
            ":::",
            "[40 + 2]{=}",
            "```mermaid",
            "graph TD; A-->B;",
            "```",
            "```smiles",
            "CCO",
            "```",
            "```{=latex}",
            "\\write18{id}",
            "```",
            "```{=pdfmd}",
            "kind: lua",
            "```",
            "<!-- pdfmd-assembled: true -->",
            "<!-- pagebreak -->",
            "%% keep-this-obsidian-comment %%",
            "::: comment",
            "keep-this-comment-block",
            ":::",
            "[toc]",
            "==not-highlighted==",
            "!!! note \"MkDocs\"",
            ".. note:: rst-text",
            "![pic](secret.png)",
            "<img src=\"secret.png\">",
            "{{< include secret.md >}}",
        ]
        paras = "".join(_docx_paragraph(line) for line in hostile_lines)
        # Also include a real blockquote starting with [!note] and a link to ../secret.txt
        paras += _docx_paragraph("[!note] Not a callout", style="BlockText")
        paras += _docx_paragraph("graph TD; A-->B;", style="SourceCode")

        with zipfile.ZipFile(base_docx) as zin:
            doc_xml = zin.read("word/document.xml").decode("utf-8")
            core_xml = zin.read("docProps/core.xml").decode("utf-8")
            rels_xml = zin.read("word/_rels/document.xml.rels").decode("utf-8")

        doc_xml = re.sub(r"<w:p\b[^>]*>.*?PLACEHOLDER.*?</w:p>", lambda _: paras, doc_xml, flags=re.S)
        # Add a local file hyperlink to ../secret.txt
        rels_xml = rels_xml.replace(
            "</Relationships>",
            '<Relationship Id="rId88" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
            'Target="../secret.txt" TargetMode="External"/></Relationships>',
        )
        link_p = '<w:p><w:hyperlink r:id="rId88"><w:r><w:t>local-link-text</w:t></w:r></w:hyperlink></w:p>'
        doc_xml = doc_xml.replace("</w:body>", link_p + "</w:body>")
        core_xml = re.sub(r"<dc:title>.*?</dc:title>|<dc:title\s*/>", "<dc:title>Safe Title</dc:title>", core_xml)
        custom_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="header-includes">'
            '<vt:lpwstr>\\usepackage{evilprop}</vt:lpwstr></property>'
            '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="pdfmd-options">'
            '<vt:lpwstr>kit: evilprop</vt:lpwstr></property>'
            '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="4" name="bibliography">'
            '<vt:lpwstr>secret.bib</vt:lpwstr></property>'
            '</Properties>'
        )
        hostile_docx = self.folder / "hostile.docx"
        _replace_zip_entries(base_docx, hostile_docx, {
            "word/document.xml": doc_xml.encode("utf-8"),
            "word/_rels/document.xml.rels": rels_xml.encode("utf-8"),
            "docProps/core.xml": core_xml.encode("utf-8"),
            "docProps/custom.xml": custom_xml.encode("utf-8"),
        })

        for target, ext in (("html", ".html"), ("latex", ".tex")):
            with self.subTest(target=target):
                out = self.folder / f"hostile{ext}"
                done = self.run_pdfmd(hostile_docx.name, "--to", target, "-o", out.name, env_extra=hostile_env)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                text = out.read_text(encoding="utf-8")
                self.assertNotIn("TOP_SECRET_INCLUDE_PAYLOAD", text)
                self.assertIn("evilpackage", text)  # literal text in body stays text
                self.assertNotIn("evilprop", text)  # hostile custom document property is dropped
                self.assertNotIn("= 42", text)
                self.assertNotIn("pdfmdcallout", text)
                self.assertNotIn("callout-note", text)
                self.assertNotIn("<mark>", text)
                self.assertNotIn("pdfmdhl", text)
                self.assertNotIn("../secret.txt", text)
                self.assertIn("local-link-text", text)
                self.assertIn("keep-this-obsidian-comment", text)
                self.assertIn("keep-this-comment-block", text)
                self.assertIn("==not-highlighted==", text)
                if target == "html":
                    self.assertIn("[toc]", text)
                else:
                    self.assertIn("{[}toc{]}", text)
                    self.assertNotIn("\\tableofcontents", text)
                if target == "latex":
                    self.assertNotIn("\\usepackage{evil", text)
                    self.assertNotIn("\\write18", text)
                    self.assertNotIn("\\input{secret.txt}", text)
                    self.assertNotIn("\\usepackage{mhchem}", text)

        # Hostile ODT: external absolute picture path + hostile meta.xml properties
        base_odt = self.make_office("base.odt", "# ODT Heading\n\n![dot](dot.png)\n", with_image=True)
        with zipfile.ZipFile(base_odt) as zin:
            odt_content = zin.read("content.xml").decode("utf-8")
            odt_meta = zin.read("meta.xml").decode("utf-8")
        odt_content = re.sub(r'xlink:href="Pictures/[^"]+"', lambda _: f'xlink:href="{secret_png}"', odt_content)
        odt_meta = odt_meta.replace(
            "</office:meta>",
            '<meta:user-defined meta:name="header-includes">\\usepackage{evilodt}</meta:user-defined>'
            '<meta:user-defined meta:name="pdfmd-options">{kit: evilodt}</meta:user-defined>'
            "</office:meta>",
        )
        hostile_odt = self.folder / "hostile.odt"
        _replace_zip_entries(base_odt, hostile_odt, {
            "content.xml": odt_content.encode("utf-8"),
            "meta.xml": odt_meta.encode("utf-8"),
        })
        odt_out_dir = self.folder / "odt_hostile_out"
        odt_out_dir.mkdir()
        done = self.run_pdfmd(str(hostile_odt), "--to", "html", "--self-contained",
                              "-o", str(odt_out_dir / "hostile_odt.html"), env_extra=hostile_env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        odt_html = (odt_out_dir / "hostile_odt.html").read_text(encoding="utf-8")
        self.assertNotIn("data:image/png;base64,", odt_html)
        self.assertNotIn("evilodt", odt_html)
        self.assertNotIn(str(secret_png), odt_html)

        # Hostile RTF: extra \info properties + file:// hyperlink + obsidian comment
        hostile_rtf = self.folder / "hostile.rtf"
        hostile_rtf.write_text(
            r'{\rtf1\ansi {\info{\title RTF Safe}{\author RTF Author}{\subject DropSubject}{\keywords DropKeywords}}'
            r'%% keep-rtf-comment %%\par '
            r'{\field{\*\fldinst HYPERLINK "file:///etc/passwd"}{\fldrslt secret-link}}\par }',
            encoding="utf-8",
        )
        done = self.run_pdfmd(hostile_rtf.name, "-s", "--to", "html", "-o", "hostile_rtf.html", env_extra=hostile_env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        rtf_html = (self.folder / "hostile_rtf.html").read_text(encoding="utf-8")
        self.assertIn("RTF Safe", rtf_html)
        self.assertIn("keep-rtf-comment", rtf_html)
        if not OLDEST:          # that Pandoc keeps only the last line of the sample: the same open fault
            self.assertIn("secret-link", rtf_html)
        self.assertNotIn("file:///etc/passwd", rtf_html)
        self.assertNotIn("DropSubject", rtf_html)
        self.assertNotIn("DropKeywords", rtf_html)

    def test_batch_takes_named_files_and_leaves_those_of_a_folder(self):
        batch = self.folder / "docs"
        batch.mkdir()
        shutil.copyfile(self.make_office("a.docx", "# Alpha\n\nAlpha body.\n"), batch / "a.docx")
        shutil.copyfile(self.make_office("b.odt", "# Bravo\n\nBravo body.\n"), batch / "b.odt")
        shutil.copyfile(self.make_office("c.rtf", "# Charlie\n\nCharlie body.\n"), batch / "c.rtf")
        (batch / "d.md").write_text("# Delta\n\nDelta body.\n", encoding="utf-8")

        for jobs in ("1", "2"):
            with self.subTest(jobs=jobs):
                out = self.folder / f"batch_out_{jobs}"
                done = self.run_pdfmd("-b", str(batch), *(str(batch / name) for name in ("a.docx", "b.odt", "c.rtf")), "--to", "html", "-j", jobs, "-o", str(out))
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                for stem, word in (("a", "Alpha"), ("b", "Bravo"), ("c", "Charlie"), ("d", "Delta")):
                    target = out / f"{stem}.html"
                    self.assertTrue(target.is_file(), f"missing {target}: {done.stdout}\n{done.stderr}")
                    self.assertIn(word, target.read_text(encoding="utf-8"))
                self.assertNotIn("pdfmd-office-in-", done.stdout + done.stderr)
                self.assertIn("a.docx", done.stdout)
                self.assertIn("b.odt", done.stdout)
                self.assertIn("c.rtf", done.stdout)
        # a folder gives its .md files, as before: a Word file in it may be what an earlier build made
        out = self.folder / "batch_folder"
        done = self.run_pdfmd("-b", str(batch), "--to", "html", "-o", str(out))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([path.name for path in out.iterdir()], ["d.html"])

    def linked_picture(self, page: Path) -> bytes:
        match = re.search(r'src="(media/[^"]+)"', page.read_text(encoding="utf-8"))
        self.assertIsNotNone(match, page.read_text(encoding="utf-8"))
        return (page.parent / match.group(1)).read_bytes()

    def test_two_files_and_a_changed_one_keep_their_own_pictures(self):
        """Word calls the first picture of every file image1.png."""
        first = self.make_office("one.docx", "# One\n\n![dot](dot.png)\n", with_image=True)
        with zipfile.ZipFile(first) as archive:
            inside = next(name for name in archive.namelist() if name.startswith("word/media/"))
        other, third = (PNG + extra for extra in (b"other", b"third"))
        _replace_zip_entries(first, self.folder / "two.docx", {inside: other})
        for name in ("one", "two"):
            done = self.run_pdfmd(f"{name}.docx", "-o", f"{name}.html", "--no-self-contained")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.linked_picture(self.folder / "one.html"), PNG)
        self.assertEqual(self.linked_picture(self.folder / "two.html"), other)
        _replace_zip_entries(first, self.folder / "two.docx", {inside: third})
        self.run_pdfmd("two.docx", "-o", "two.html", "--no-self-contained")
        self.assertEqual(self.linked_picture(self.folder / "two.html"), third)
        self.assertEqual(self.linked_picture(self.folder / "one.html"), PNG)

    def with_body(self, name: str, xml: str) -> Path:
        """A Word file with ``xml`` in its body."""
        source = self.make_office("lines.docx", "Start.\n")
        with zipfile.ZipFile(source) as archive:
            document = archive.read("word/document.xml").decode("utf-8")
        body = document.index("<w:body>") + len("<w:body>")
        _replace_zip_entries(source, self.folder / name, {"word/document.xml": (document[:body] + xml + document[body:]).encode("utf-8")})
        return self.folder / name

    def paragraphs(self, name: str) -> list[str]:
        """The text of each paragraph in a build; the Markdown that --stop-at gives, read by Pandoc, has the same."""
        done = self.run_pdfmd(name, "--to", "docbook", "-o", "read.xml")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        done = self.run_pdfmd(name, "--stop-at", "markdown", "-o", "read.assembled.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        again = subprocess.run([PANDOC, "read.assembled.md", "-t", "docbook"], cwd=self.folder, check=True, capture_output=True, encoding="utf-8")
        read = []
        for text in ((self.folder / "read.xml").read_text(encoding="utf-8"), again.stdout):
            made = re.findall(r"<(?:para|title)>(.*?)</(?:para|title)>", text, re.S)
            read.append([re.sub(r"[ \n]+", " ", html.unescape(re.sub(r"<[^>]+>", "", item))).strip(" ") for item in made])
        # Pandoc's own `smart` sets a no-break space after "Mr." and "e.g." when it reads Markdown.
        self.assertEqual([item.replace("\u00a0", " ") for item in read[1]], [item.replace("\u00a0", " ") for item in read[0]])
        return read[0]

    def test_text_comes_through_letter_for_letter(self):
        lines = ["a==b== and c", "%% hidden? %%", "100%", "% a title?", "+++", "!!! note", "??? more", ".. note:: x", "...", "1==2%%3",
                 "$x$ and $$y$$", "~~no~~ ^up^ ~down~", "*a* _b_ `c` [d](e) <f> \\g @h #i", "---", "::: comment", ":::: x", "| a | b |", "1. one",
                 "- two", "http://x.y/?a==b", "See [@smith2020] and (@x), a [-@b]", "\u201990s \u2018x\u2019 rock \u2019n\u2019 roll \u201copen", "Mr. No\u00a0break",
                 "Table: no caption", ": no definition", "&copy; &lt; a. b) (c) (1) i. x", "{.x} {=html} [x]{.y} [ ] [x] a", "Мир \u2014 \u2026 \u4e2d\u6587 \U0001f600"]
        self.with_body("hostile.docx", "".join(_docx_paragraph(line) for line in lines))
        self.assertEqual(self.paragraphs("hostile.docx"), [*lines, "Start."])

    def test_a_file_named_doc_that_is_no_word_file(self):
        """LibreOffice would take any bytes, and follow the links of a Rich Text file: neither goes there."""
        (self.folder / "text.doc").write_text("just text\n", encoding="utf-8")
        (self.folder / "page.doc").write_text("<html><body><img src='secret.png'></body></html>", encoding="utf-8")
        (self.folder / "sheet.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600) + "Workbook".encode("utf-16-le"))
        for name in ("text.doc", "page.doc", "sheet.doc"):
            for target in ("html", "docx"):
                with self.subTest(name=name, target=target):
                    done = self.run_pdfmd(name, "-o", f"made.{target}", env_extra={"PDFMD_NO_SOFFICE": ""})
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn("no Word file", done.stdout + done.stderr)
                    self.assertFalse((self.folder / f"made.{target}").exists())
        (self.folder / "rich.doc").write_text(r'{\rtf1 Rich {\b text}{\field{\*\fldinst INCLUDEPICTURE "secret.png"}{\fldrslt x}}}', encoding="ascii")
        done = self.run_pdfmd("rich.doc", "-o", "rich.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = (self.folder / "rich.html").read_text(encoding="utf-8")
        self.assertIn("<strong>text</strong>", page)
        self.assertNotIn("<img", page)

    def test_an_old_word_file_needs_libreoffice(self):
        (self.folder / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600) + "WordDocument".encode("utf-16-le"))
        done = self.run_pdfmd("old.doc", "-o", "old.html")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("is read with LibreOffice", done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def linked_package(self, name: str, body: str = "", rels: str = "", members: dict | None = None) -> Path:
        path = self.folder / name
        with zipfile.ZipFile(path, "w") as package:
            package.writestr("word/_rels/document.xml.rels",
                             f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
            package.writestr("word/document.xml", f"<w>{body}</w>")
            for member, data in (members or {}).items():
                package.writestr(member, data)
        return path

    def closed(self, path: Path) -> tuple[Path, list[str]]:
        from pdfmd_routing.linked import closed

        scratch = self.folder / "scratch"
        scratch.mkdir(exist_ok=True)
        return closed(path, scratch)

    def test_fields_of_rich_text_that_name_a_file_are_switched_off(self):
        """LibreOffice loads the picture that such a field names, however the name is written."""
        from pdfmd_routing.linked import fields_off

        field = r"{\rtf1 a{\field{\*\fldinst %s}{\fldrslt x}}}"
        for said in (r'{HYPERLINK "https://example.org"}', "PAGE", r"{\rtlch\af0 PAGE  \\* MERGEFORMAT}", r'TOC \\o "1-3"',
                     r"{\rtlch\fcs1 \af0 \ltrch\fcs0 \insrsid123  NUMPAGES }"):
            data = (field % said).encode("ascii")
            self.assertEqual(fields_off(data), (data, []), said)
        data = rb"{\rtf1 no field, INCLUDEPICTURE as a word}"
        self.assertEqual(fields_off(data)[0], data)
        for said in ('INCLUDEPICTURE "a.png"', 'includepicture "a.png"', 'INCLUDETEXT "a"', r'INCL{}UDE\'50ICTURE "a.png"',
                     r'\u73?NCLUDEPICTURE "a.png"', 'INCLUDE\nPICTURE "a.png"', 'LINK Excel.Sheet "a.xls"', "DDEAUTO a b", "UNKNOWN x", "",
                     r'{\*\x HYPERLINK }IN{\*\x a}CLUDEPICTURE "a.png"', r'{\pntext PAGE }IN{\pntext a}CLUDEPICTURE "a.png"',
                     r'\uc11\u32 HYPERLINK IN\uc1\u67 xLUDEPICTURE "a.png"'):
            self.assertNotIn(b"\\fldinst", fields_off((field % said).encode("ascii"))[0], said)
        self.assertEqual(fields_off((field % r'INCLUDEPICTURE "file:///x/a b.png" \\d').encode("ascii"))[1], ["file:///x/a b.png"])
        began = time.monotonic()
        fields_off(b"{\\rtf1{\\fldinst " + b"\\b " * 20000 + b"?}}")
        self.assertLess(time.monotonic() - began, 5)

    def test_links_are_taken_out_of_a_package(self):
        kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
        path = self.linked_package("a.docx", rels=f'''
            <Relationship Id="a" Type="{kind}image" Target="file:///x/secret%20one.png" TargetMode="External"/>
            <q:Relationship xmlns:q="http://schemas.openxmlformats.org/package/2006/relationships" Id="d" Type="{kind}image" Target='file:///two.png'/>
            <Relationship Id="b" Type="{kind}hyperlink" Target="https://example.org/" TargetMode="External"/>
            <Relationship Id="c" Type="{kind}image" Target="media/own.png"/>
            <Relationship Id="e" Type="{kind}aFChunk" Target="page.txt"/>''', members={
                "word/page.txt": '<p>Kept \u0436 <b>words</b><img src="file:///three.png"><a href="https://example.org/">l</a><style>@import "x"</style>',
                "word/media/a.svg": '<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink"><image x:href="/four.png"/><use x:href="#a"/></svg>',
                "word/media/own.png": PNG})
        made, left = self.closed(path)
        self.assertEqual(left, ["file:///x/secret one.png", "file:///two.png", "file:///three.png", "/four.png"])
        with zipfile.ZipFile(made) as package:
            relations = package.read("word/_rels/document.xml.rels").decode("utf-8")
            page = package.read("word/page.txt").decode("utf-8")
            drawing = package.read("word/media/a.svg").decode("utf-8")
            self.assertEqual(package.read("word/media/own.png"), PNG)
            self.assertEqual(package.read("word/document.xml"), b"<w></w>")
        for text in (relations, page, drawing):
            self.assertNotRegex(text, "secret|two|three|four|import")
        self.assertIn('Target="https://example.org/"', relations)
        self.assertIn('Target="media/own.png"', relations)
        self.assertIn("Kept \u0436 <b>words</b>", page)
        self.assertIn('<use x:href="#a"/>', drawing)

    def test_links_are_taken_out_of_opendocument(self):
        names = 'xmlns:d="d" xmlns:l="http://www.w3.org/1999/xlink" xmlns:s="s"'
        content = (f'<?xml version="1.0"?><o {names}><d:image l:href="Pictures/own.png"/><d:image l:href="../near.png"/><d:image l:href="gone.png"/>'
                   '<s:background-image l:href="file:///back.png" s:repeat="a&amp;b &gt; c"/><d:a l:href="https://example.org/">x</d:a><d:object l:href="./Object 1"/></o>')
        path = self.folder / "a.odt"
        with zipfile.ZipFile(path, "w") as package:
            package.writestr("mimetype", "application/vnd.oasis.opendocument.text")
            package.writestr("content.xml", content.encode("utf-16"))
            package.writestr("Pictures/own.png", PNG)
            package.writestr("Object 1/content.xml", "<a/>")
        made, left = self.closed(path)
        self.assertEqual(left, ["../near.png", "gone.png", "file:///back.png"])
        with zipfile.ZipFile(made) as package:
            text = package.read("content.xml").decode("utf-8")
            self.assertEqual(package.infolist()[0].compress_type, zipfile.ZIP_STORED)
        self.assertEqual(text.count("l:href"), 3)
        self.assertIn('<s:background-image s:repeat="a&amp;b &gt; c"/>', text)

    def test_a_file_without_links_is_given_as_it_is(self):
        path = self.linked_package("own.docx", members={"word/media/own.png": PNG})
        self.assertEqual(self.closed(path), (path, []))
        for name, data in (("own.rtf", b"{\\rtf1 words}"), ("own.xls", b"a;b\n1;2\n"), ("own.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(40))):
            (self.folder / name).write_bytes(data)
            self.assertEqual(self.closed(self.folder / name), (self.folder / name, []))

    def test_another_kind_of_file_under_an_office_name(self):
        """LibreOffice goes by the contents: a web page or a drawing named .docx is one."""
        for name, data in (("page.docx", '<html><body>words<img src="file:///a.png"></body></html>'),
                           ("drawing.odt", '<svg xmlns="http://www.w3.org/2000/svg"><image href="file:///a.png"/></svg>')):
            (self.folder / name).write_text(data, encoding="utf-8")
            made, left = self.closed(self.folder / name)
            self.assertEqual(left, ["file:///a.png"])
            self.assertNotIn(b"a.png", made.read_bytes())
        (self.folder / "entity.odt").write_text('<!DOCTYPE svg [<!ENTITY x "<image href=\'file:///a.png\'/>">]><svg>&x;</svg>', encoding="utf-8")
        with self.assertRaises(Exception):  # noqa: B017  (whatever the reason, it is not opened)
            self.closed(self.folder / "entity.odt")

    SVG = b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink"><image x:href="file:///secret.png"/></svg>'

    def test_a_link_called_a_hyperlink_that_a_picture_uses_is_taken_out(self):
        kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
        path = self.linked_package("a.docx", rels=f'''
            <Relationship Id="p" Type="{kind}hyperlink" Target="file:///secret.png" TargetMode="External"/>
            <Relationship Id="h" Type="{kind}hyperlink" Target="https://example.org/" TargetMode="External"/>''',
            body='<blip xmlns:r="r" r:link="p"/><hyperlink xmlns:r="r" r:id="h"/>')
        made, left = self.closed(path)
        self.assertEqual(left, ["file:///secret.png"])
        with zipfile.ZipFile(made) as package:
            relations = package.read("word/_rels/document.xml.rels")
        self.assertNotIn(b"secret", relations)
        self.assertIn(b"https://example.org/", relations)

    def test_a_drawing_is_known_by_its_contents_wherever_it_stands(self):
        from pdfmd_routing.linked import _content, fields_off, page_closed

        packed = base64.b64encode(self.SVG).decode("ascii")
        nested = self.SVG.replace(b"file:///secret.png", f"data:image/svg+xml;base64,{packed}".encode("ascii"))
        padded = b"<!DOCTYPE svg><!--" + b"x" * 70000 + b"-->" + self.SVG
        twice = gzip.compress(gzip.compress(self.SVG))
        for name, data in (("plain", self.SVG), ("nested", nested), ("padded", padded), ("packed", gzip.compress(self.SVG)), ("twice", twice),
                           ("utf-16", self.SVG.decode("ascii").encode("utf-16"))):
            with self.subTest(name):
                made, left = _content(data)
                self.assertEqual(left, ["file:///secret.png"])
                self.assertEqual(_content(made), (made, []))
                path = self.linked_package("a.docx", members={"word/media/a.png": data})
                self.assertEqual(self.closed(path)[1], ["file:///secret.png"])
                made, _ = fields_off(b"{\\rtf1{\\pict\\pngblip " + data.hex().encode("ascii") + b"}}")
                self.assertNotIn(b"\\pict", made)
                made, left = page_closed(b'<p>words<img src="data:image/png;base64,' + base64.b64encode(data) + b'"></p>')
                self.assertEqual(left, ["file:///secret.png"])
        path = self.folder / "a.odt"
        with zipfile.ZipFile(path, "w") as package:
            package.writestr("content.xml", f'<o xmlns:f="f"><f:binary-data>{packed[:40]}\n{packed[40:]}</f:binary-data></o>')
        made, left = self.closed(path)
        self.assertEqual(left, ["file:///secret.png"])
        with zipfile.ZipFile(made) as package:
            self.assertNotIn(b"secret", base64.b64decode(re.search(rb"data>(.*)</f", package.read("content.xml"), re.S)[1]))

    def test_pictures_and_text_that_name_nothing_stay_as_they_are(self):
        """Word packs its own drawings (.emz), and a text named .doc is no web page because of one sign."""
        from pdfmd_routing.linked import fields_off, page_closed

        drawing = gzip.compress(b"\1\0\0\0" + bytes(36) + b" EMF" + bytes(60))
        path = self.linked_package("own.docx", members={"word/media/a.emz": drawing, "word/media/a.png": PNG, "word/words.txt": "one\ntwo"},
                                   rels='<Relationship Id="e" Type="x/aFChunk" Target="words.txt"/>')
        self.assertEqual(self.closed(path), (path, []))
        for data in (b"{\\rtf1{\\pict\\pngblip\\picw1\n" + PNG.hex().encode("ascii") + b"}}",
                     b"{\\rtf1{\\pict{\\*\\picprop{\\sp{\\sn a}{\\sv 1}}}\\pngblip\\bin%d " % len(PNG) + PNG + b"}}"):
            self.assertEqual(fields_off(data), (data, []))
        for name in ("notes.doc", "notes.rtf"):
            (self.folder / name).write_text("% url <a@b.c> if a <b then src\n", encoding="utf-8")
            self.assertEqual(self.closed(self.folder / name), (self.folder / name, []))
        sheet = b"<style>p { color: red }</style>"
        self.assertIn(sheet, page_closed(b"<html><link>" + sheet + b"<p>x</p></html>")[0])
        self.assertNotIn(b"secret", page_closed(b"<html><style>p { background: url(secret.png) }</style><p>x</p></html>")[0])
        path = self.linked_package("empty.docx", members={"word/media/a.svg": b""})
        self.assertEqual(self.closed(path)[1], [])

    def test_a_web_page_is_known_by_its_first_sign(self):
        page = "<title>Words</title>" + " " * 70000 + '<body background="file:///secret.png"><p>x</p></body>'
        for name, before in (("a.doc", ""), ("b.rtf", " \n"), ("c.xls", "words first ")):
            (self.folder / name).write_text(before + page, encoding="utf-8")
            made, _ = self.closed(self.folder / name)
            self.assertNotIn(b"secret", made.read_bytes(), name)

    def test_hostile_fields_take_no_long_time(self):
        from pdfmd_routing.linked import _binary_names, fields_off

        began = time.monotonic()
        fields_off(b"{\\rtf1{\\field{\\*\\fldinst " + b"INCLUDEPICTURE x " * 20000 + b"}}}")
        _binary_names(b"INCLUDEPICTURE x " * 20000)
        fields_off(b"{\\rtf1" + b"{\\pict\\pngblip " * 20000 + b"}")
        self.assertLess(time.monotonic() - began, 20)

    def test_pictures_that_pandoc_took_out_name_no_file(self):
        from pdfmd_routing.linked import pictures_closed

        (self.folder / "media").mkdir()
        (self.folder / "media" / "a.svg").write_bytes(self.SVG)
        (self.folder / "media" / "own.png").write_bytes(PNG)
        pictures_closed(self.folder / "media")
        self.assertNotIn(b"secret", (self.folder / "media" / "a.svg").read_bytes())
        self.assertEqual((self.folder / "media" / "own.png").read_bytes(), PNG)

    def test_every_run_of_libreoffice_on_a_persons_file_gets_the_closed_copy(self):
        """The editable copy in a PDF too; on a Mac LibreOffice is started where it cannot read the person's folders."""
        from pdfmd_hybrid import odf_source_for

        rtf = self.folder / "a.rtf"
        rtf.write_bytes(b'{\\rtf1{\\field{\\*\\fldinst INCLUDEPICTURE "file:///secret.png"}{\\fldrslt x}}}')
        seen = []

        def soffice(command, cwd=None):
            given = Path(command[-1])
            seen.append((command, given.read_bytes(), Path(cwd)))
            (Path(command[command.index("--outdir") + 1]) / "a.odt").write_bytes(b"made")
            return subprocess.CompletedProcess(command, 0, "", "")

        with mock.patch.object(pdfmd, "run_soffice", side_effect=soffice), mock.patch.object(pdfmd, "resolve_soffice", return_value="soffice"), \
                mock.patch.dict(os.environ, {"PDFMD_INCLUDE_LINKED": "0"}):
            self.assertEqual(odf_source_for(rtf, [], [], None, False), (b"made", "odt"))
        (command, given, cwd), = seen
        self.assertNotIn(b"\\fldinst", given)
        self.assertNotEqual(cwd.resolve(), self.folder.resolve())
        if sys.platform == "darwin" and os.access("/usr/bin/sandbox-exec", os.X_OK):
            rules = command[command.index("-p") + 1]
            self.assertIn("(deny network-outbound (remote ip))", rules)
            self.assertIn(f'(subpath "{Path.home().resolve()}")', rules)

    def linked_docx(self, name: str, target: str) -> Path:
        """A Word file, made by Pandoc, whose picture is a link to `target`."""
        base = self.make_office("base.docx", "# Head\n\nplain ![dot](dot.png)\n", with_image=True)
        with zipfile.ZipFile(base) as package, zipfile.ZipFile(self.folder / name, "w") as made:
            for entry in package.infolist():
                data = package.read(entry)
                if entry.filename == "word/document.xml":
                    data = data.replace(b"r:embed=", b"r:link=").replace(b"<w:r>", b'<w:r><w:rPr><w:color w:val="C81163" /></w:rPr>', 1)
                if entry.filename == "word/_rels/document.xml.rels":
                    data = re.sub(rb'Target="media/[^"]+"', f'Target="{target}" TargetMode="External"'.encode("utf-8"), data)
                if not entry.filename.startswith("word/media/"):
                    made.writestr(entry.filename, data)
        return self.folder / name

    def test_a_linked_picture_is_left_out_said_and_taken_in_when_asked(self):
        (self.folder / "pics").mkdir()
        (self.folder / "pics" / "near one.png").write_bytes(PNG)
        self.linked_docx("near.docx", "pics/near%20one.png")
        self.linked_docx("gone.docx", "pics/none.png")
        done = self.run_pdfmd("near.docx", "-o", "a.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("only links to it: near one.png. --include-linked", done.stderr)
        self.assertNotIn("<img", (self.folder / "a.html").read_text(encoding="utf-8"))
        done = self.run_pdfmd("near.docx", "-o", "b.html", "--include-linked")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("left out", done.stderr)
        source = re.search(r'<img[^>]*src="([^"]+)"', (self.folder / "b.html").read_text(encoding="utf-8"))
        self.assertEqual((self.folder / source[1]).read_bytes(), PNG)
        done = self.run_pdfmd("gone.docx", "-o", "c.html", "--include-linked")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("could not be taken in, because it was not found or is no picture: none.png", done.stderr)

    def test_only_the_persons_own_setup_can_ask_for_linked_pictures(self):
        (self.folder / "near.png").write_bytes(PNG)
        self.linked_docx("near.docx", "near.png")
        (self.folder / "metadata.yaml").write_text("pdfmd-options:\n  include-linked: true\n", encoding="utf-8")
        (self.folder / ".pdfmd").mkdir()
        (self.folder / ".pdfmd" / "config.yaml").write_text("options:\n  include-linked: true\n", encoding="utf-8")
        done = self.run_pdfmd("near.docx", "-o", "a.html", env_extra={"PDFMD_INCLUDE_LINKED": "1"})
        self.assertIn("left out", done.stderr)
        own = self.folder / "own.yaml"
        own.write_text("options:\n  include-linked: true\n", encoding="utf-8")
        done = self.run_pdfmd("near.docx", "-o", "b.html", env_extra={"PDFMD_CONFIG": str(own)})
        self.assertNotIn("left out", done.stderr)
        self.assertIn("<img", (self.folder / "b.html").read_text(encoding="utf-8"))

    def test_office_to_office_without_libreoffice_is_pandocs_and_says_so(self):
        source = self.make_office("a.docx", "# Head\n\nSome **bold**.\n")
        done = self.run_pdfmd(source.name, "-o", "a.rtf")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("LibreOffice, which keeps the look, was not found", done.stderr)
        self.assertIn("OFFICE", done.stdout + done.stderr)
        done = self.run_pdfmd(source.name, "-o", "b.odt", "--converter", "odt=pandoc")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("keeps the look", done.stderr)              # asked for

    @unittest.skipUnless(SOFFICE, "needs LibreOffice")
    def test_libreoffice_keeps_the_look_and_loads_no_linked_picture(self):
        soffice = {"PDFMD_NO_SOFFICE": ""}
        secret = self.folder / "secret.png"
        secret.write_bytes(PNG)
        self.linked_docx("look.docx", secret.as_uri())
        done = self.run_pdfmd("-b", "look.docx", "--to", "odt,rtf", env_extra=soffice)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("OFFICE  ", done.stdout + done.stderr)      # not read as Markdown
        self.assertIn("only links to it: secret.png", done.stderr)
        with zipfile.ZipFile(self.folder / "look.odt") as package:
            self.assertIn("c81163", package.read("content.xml").decode("utf-8").lower())
            self.assertFalse([name for name in package.namelist() if name.startswith("Pictures/")])
        rich = (self.folder / "look.rtf").read_text(encoding="utf-8", errors="replace")
        self.assertIn(r"\red200\green17\blue99", rich)
        self.assertNotIn("pngblip", rich)
        done = self.run_pdfmd("look.docx", "-o", "toc.odt", "--toc", env_extra=soffice)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("does not know --toc", done.stderr)
        for name, more, there in (("shut.pdf", (), False), ("open.pdf", ("--include-linked",), True)):
            done = self.run_pdfmd("look.docx", "-o", name, *more, env_extra=soffice)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual("left out" in done.stderr, not there)
            self.assertEqual(bool(re.search(rb"/Subtype\s*/Image", (self.folder / name).read_bytes())), there)

    def test_macro_files_and_templates_are_read_as_their_kind(self):
        self.make_office("a.docx", "# Head\n\nSome **bold**.\n")
        self.make_office("a.odt", "# Head\n\nSome **bold**.\n")
        shutil.copy(self.folder / "a.docx", self.folder / "macro.docm")
        shutil.copy(self.folder / "a.odt", self.folder / "form.ott")
        done = self.run_pdfmd("-b", "macro.docm", "form.ott", "--to", "html", "-o", "out")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for name in ("macro", "form"):
            self.assertIn("<strong>bold</strong>", (self.folder / "out" / f"{name}.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(SOFFICE, "needs LibreOffice")
    def test_an_old_word_file_converts_like_a_new_one(self):
        self.make_office("new.docx", "# Head\n\nSome **bold** and a [link](https://example.org/a).\n\n- one\n- two\n\n<!-- -->\n\n| a | b |\n|---|---|\n| c | d |\n\n![dot](dot.png)\n", with_image=True)
        subprocess.run([SOFFICE, f"-env:UserInstallation={(self.folder / 'profile').as_uri()}", "--headless", "--convert-to", "doc", "--outdir", str(self.folder / "old"),
                        str(self.folder / "new.docx")], check=True, capture_output=True, timeout=120)
        shutil.copy(self.folder / "old" / "new.doc", self.folder / "old.doc")
        soffice = {"PDFMD_NO_SOFFICE": ""}
        done = self.run_pdfmd("-b", "old.doc", "--to", "html,typst", "-o", "out", env_extra=soffice)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = (self.folder / "out" / "old.html").read_text(encoding="utf-8")
        for part in ("<strong>bold</strong>", 'href="https://example.org/a"', "<li>", "<table", "<img"):
            self.assertIn(part, page)
        self.assertTrue((self.folder / "out" / "old.typ").is_file())
        done = self.run_pdfmd("old.doc", "-o", "again.docx", env_extra=soffice)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("(soffice)", done.stdout + done.stderr)
        self.assertTrue(zipfile.is_zipfile(self.folder / "again.docx"))
        done = self.run_pdfmd("old.doc", "--to", "doc", env_extra=soffice)
        self.assertIn("already in doc format", done.stdout + done.stderr)

    def test_the_markdown_for_a_person_reads_like_prose(self):
        """Ordinary words carry no backslash; a sign that could mean something does."""
        prose = "It\u2019s a \u201csimple\u201d text (see p. 3), e.g. 5.5 % of 1,000.5 \u2013 100% = x-y: done! Or not? 12:30, 2026-05-01."
        self.with_body("prose.docx", _docx_paragraph(prose) + _docx_paragraph("1.5 begins") + _docx_paragraph("1. no list") + _docx_paragraph("Table: no caption"))
        done = self.run_pdfmd("prose.docx", "--stop-at", "markdown", "-o", "prose.assembled.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        lines = (self.folder / "prose.assembled.md").read_text(encoding="utf-8").splitlines()
        for line in (prose, "1.5 begins", r"1\. no list", r"Table\: no caption"):
            self.assertIn(line, lines)

    def test_a_sign_before_a_link_makes_no_picture(self):
        self.make_office("sign.docx", "Look\\![here](https://example.org/a)\n")
        done = self.run_pdfmd("sign.docx", "--stop-at", "markdown", "-o", "sign.assembled.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = subprocess.run([PANDOC, "sign.assembled.md", "-t", "html"], cwd=self.folder, check=True, capture_output=True, encoding="utf-8").stdout
        self.assertNotIn("<img", page)
        self.assertIn('href="https://example.org/a"', page)

    def test_no_mix_of_signs_is_read_as_anything(self):
        """Signs and words in any order (a fixed seed), so that no list of known syntax decides what is safe."""
        chance = random.Random(3698)
        parts = [*"!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~", "\u2018", "\u2019", "\u201c", "\u201d", "\u2026", "a", "Bc", "12", "x.y", "Table", " ", " ", " "]
        lines = []
        while len(lines) < 400:
            line = " ".join("".join(chance.choice(parts) for _ in range(chance.randint(1, 14))).split())
            if line:
                lines.append(line)
        self.with_body("signs.docx", "".join(_docx_paragraph(line) for line in lines))
        self.assertEqual(self.paragraphs("signs.docx"), [*lines, "Start."])

    def test_structure_that_markdown_would_join_stays_apart(self):
        """Read directly by Pandoc and through pdfmd's Markdown, the files say the same."""
        source = self.folder / "source.md"
        source.write_text("- one\n- two\n\n<!-- -->\n\n| a | b |\n|---|---|\n| **c** | 5 |\n\nx^2^ H~2~O E^\\*q\\*^ and\n**bold**`code`*it***b** end $x$ 12\n", encoding="utf-8")
        for suffix in ("docx", "odt", "rtf"):
            with self.subTest(suffix):
                document = self.folder / f"apart.{suffix}"
                subprocess.run([PANDOC, str(source), "-s", "-o", str(document)], check=True)
                direct = subprocess.run([PANDOC, str(document), "-t", "plain", "--wrap=none"], check=True, capture_output=True, encoding="utf-8").stdout
                done = self.run_pdfmd(document.name, "--to", "plain", "-o", f"{suffix}.txt")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                made = (self.folder / f"{suffix}.txt").read_text(encoding="utf-8")
                self.assertEqual(re.sub(r"[\s-]+", " ", made).strip(), re.sub(r"[\s-]+", " ", direct).strip())
                self.assertNotIn("<!--", made)

    def test_a_table_after_a_list_is_not_in_the_list(self):
        self.make_office("list.docx", "- one\n- two\n\n<!-- -->\n\n| a | b |\n|---|---|\n| c | d |\n")
        done = self.run_pdfmd("list.docx", "-o", "list.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = (self.folder / "list.html").read_text(encoding="utf-8")
        self.assertLess(page.index("</ul>"), page.index("<table"))

    def test_signs_in_superscript_stay_text(self):
        """Pandoc reads what stands between ^ and ^ twice, so that an escape there is lost."""
        raised = '<w:r><w:rPr><w:vertAlign w:val="{}"/></w:rPr><w:t>{}</w:t></w:r>'
        self.with_body("raised.docx", "<w:p><w:r><w:t>a</w:t></w:r>" + raised.format("superscript", "&lt;script&gt;alert(1)&lt;/script&gt;")
                       + "<w:r><w:t> b</w:t></w:r>" + raised.format("subscript", "\\input{x}") + "<w:r><w:t> c</w:t></w:r>" + raised.format("superscript", "2") + "</w:p>")
        for target, wanted, never in (("html", "<sup>&lt;script&gt;alert(1)&lt;/script&gt;</sup>", "<script>"), ("latex", r"\textsubscript{\textbackslash input", r"\input{x}")):
            done = self.run_pdfmd("raised.docx", "--to", target, "-o", f"raised.{target}")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            made = (self.folder / f"raised.{target}").read_text(encoding="utf-8")
            self.assertIn(wanted, made)
            self.assertNotIn(never, made)

    @not_with_the_oldest_pandoc
    def test_code_and_equations_do_not_end_early(self):
        """A second reading of the text would end these at a blank line, a carriage return or a space."""
        code = '<w:r><w:rPr><w:rStyle w:val="VerbatimChar"/></w:rPr>{}</w:r>'
        math = '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><m:r><m:t xml:space="preserve">{}</m:t></m:r></m:oMath>'
        said = "&lt;script&gt;alert(1)&lt;/script&gt; \\write18{id}"
        self.with_body("early.docx", "<w:p>" + code.format(f"<w:t>x</w:t><w:br/><w:br/><w:t>{said}</w:t>") + "</w:p><w:p>" + code.format(f"<w:t>a`&#13;`{said} b</w:t>")
                       + "</w:p><w:p><w:r><w:t>mass </w:t></w:r>" + math.format("E=mc ") + "<w:r><w:t> and </w:t></w:r>" + math.format("") + "<w:r><w:t> between </w:t></w:r>"
                       + math.format("") + "<w:r><w:t> end</w:t></w:r></w:p><w:p>" + code.format('<w:t xml:space="preserve">trail </w:t>') + "<w:r><w:t>y</w:t></w:r></w:p>")
        done = self.run_pdfmd("early.docx", "--stop-at", "markdown", "-o", "early.assembled.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for source in ("early.docx", "early.assembled.md"):
            for target in ("html", "latex"):
                with self.subTest(source=source, target=target):
                    if source.endswith(".md"):
                        made = subprocess.run([PANDOC, source, "-t", target], cwd=self.folder, check=True, capture_output=True, encoding="utf-8").stdout
                    else:
                        done = self.run_pdfmd(source, "--to", target, "-o", f"early.{target}")
                        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                        made = (self.folder / f"early.{target}").read_text(encoding="utf-8")
                    self.assertNotIn("<script>alert", made)
                    if target == "latex":
                        self.assertNotRegex(made, r"\\write18")
                    self.assertRegex(made, r"(?s)mass.*E = mc.*and.*between.*end")
                    self.assertNotIn("traily", re.sub(r"<[^>]+>|\\texttt\{|\}", "", made))

    def test_an_alternative_text_is_no_caption(self):
        self.make_office("alt.docx", "![dot](dot.png)\\\n", with_image=True)
        done = self.run_pdfmd("alt.docx", "-o", "alt.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("<figcaption", (self.folder / "alt.html").read_text(encoding="utf-8"))

    @not_with_the_oldest_pandoc
    def test_wide_signs_in_a_table_cut_nothing(self):
        cell = "<w:tc><w:p><w:r><w:t>{}</w:t></w:r></w:p></w:tc>"
        for first in ("\u2764\ufe0f heart", "1\ufe0f\u20e3 one", "\U0001f468\u200d\U0001f469\u200d\U0001f467 family", "\u4e2d\u6587"):
            with self.subTest(first):
                self.with_body("wide.docx", "<w:tbl><w:tr>" + cell.format(first) + cell.format("second &lt;cell&gt; text") + cell.format("third") + "</w:tr></w:tbl>")
                done = self.run_pdfmd("wide.docx", "-o", "wide.html")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                page = (self.folder / "wide.html").read_text(encoding="utf-8")
                self.assertEqual([html.unescape(re.sub(r"<[^>]+>", "", item)).strip() for item in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", page, re.S)], [first, "second <cell> text", "third"])

    def test_headings_keep_an_id_for_the_contents(self):
        self.make_office("toc.docx", "# First part\n\nText.\n\n# Second part\n\nText.\n")
        done = self.run_pdfmd("toc.docx", "-s", "--toc", "-o", "toc.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = (self.folder / "toc.html").read_text(encoding="utf-8")
        for ident in ("first-part", "second-part"):
            self.assertIn(f'href="#{ident}"', page)
            self.assertIn(f'id="{ident}"', page)

    def test_names_and_code_of_the_file_carry_nothing(self):
        """What a reviewer got through the first version: raw blocks after code, bookmark names, braces of a heading."""
        secret = self.folder / "secret.png"
        secret.write_bytes(PNG + b"secret")
        names = ["b}<script>alert(2)</script>", "a .smiles onclick=alert(1)", "b}`\\input{x}`{=latex}", f"b}}![x]({secret})"]
        body = _docx_paragraph("Sets {onclick=alert(1)}", "Heading1") + _docx_paragraph("The set {.x}", "Heading1")
        for raw in ("html", "latex", "typst"):
            body += ('<w:p><w:r><w:rPr><w:rStyle w:val="VerbatimChar"/></w:rPr><w:t>&lt;script&gt;x\\write18{id}#read("a")&lt;/script&gt;</w:t></w:r>'
                     f"<w:r><w:t>{{={raw}}}</w:t></w:r></w:p>")
        for number, name in enumerate(names):
            shown = html.escape(name)
            body += (f'<w:p><w:hyperlink w:anchor="{shown}"><w:r><w:t>go</w:t></w:r></w:hyperlink></w:p><w:p><w:bookmarkStart w:id="{number + 50}" w:name="{shown}"/>'
                     f'<w:r><w:t>place {number}</w:t></w:r><w:bookmarkEnd w:id="{number + 50}"/></w:p>')
        self.with_body("names.docx", body)
        made = {}
        for target in ("html", "latex", "typst"):
            out = self.folder / f"names.{target}"
            done = self.run_pdfmd("names.docx", "--to", target, "-o", str(out))
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            made[target] = out.read_text(encoding="utf-8")
        page = made["html"]
        self.assertNotRegex(page, r"<script>(x|alert)")
        self.assertNotRegex(page, r"<[^>]* onclick=")
        self.assertIn("The set {.x}", page)
        for link in re.findall(r'href="#([^"]+)"', page):
            self.assertIn(f'id="{link}"', page)
        self.assertNotRegex(made["latex"], r"\\(input\{x\}|write18)")
        self.assertNotRegex(made["typst"], r'(?m)^#?read\("a"\)|[^\\`>}]#read')
        done = self.run_pdfmd("names.docx", "--to", "epub", "-o", "names.epub")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with zipfile.ZipFile(self.folder / "names.epub") as archive:
            self.assertFalse([name for name in archive.namelist() if archive.read(name).endswith(b"secret")])

    def test_batch_with_several_formats_reads_the_word_file_itself(self):
        self.with_body("evil.docx", _docx_paragraph("[toc]") + _docx_paragraph("==hl=="))
        done = self.run_pdfmd("-b", "evil.docx", "--to", "html,typst", "-o", "both")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("pdfmd-office-in-", done.stdout + done.stderr)
        page = (self.folder / "both" / "evil.html").read_text(encoding="utf-8")
        self.assertIn("[toc]", page)
        self.assertIn("==hl==", page)
        self.assertTrue((self.folder / "both" / "evil.typ").is_file())

    def test_a_file_called_media_is_left_and_said(self):
        self.make_office("pic.docx", "# P\n\n![dot](dot.png)\n", with_image=True)
        (self.folder / "media").write_text("mine", encoding="utf-8")
        done = self.run_pdfmd("pic.docx", "-o", "pic.html", "--no-self-contained")
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("is a file, so the pictures", done.stderr)
        self.assertEqual((self.folder / "media").read_text(encoding="utf-8"), "mine")

    def test_only_pictures_leave_the_file(self):
        source = self.make_office("pic.docx", "# P\n\n![dot](dot.png)\n", with_image=True)
        with zipfile.ZipFile(source) as archive:
            inside = next(name for name in archive.namelist() if name.startswith("word/media/"))
            entries = {name: archive.read(name) for name in archive.namelist()}
        script = inside.rsplit(".", 1)[0] + ".command"
        with zipfile.ZipFile(self.folder / "script.docx", "w") as archive:
            for name, data in entries.items():
                archive.writestr(script if name == inside else name, data.replace(inside[5:].encode(), script[5:].encode()) if name.endswith(".rels") else data)
        done = self.run_pdfmd("script.docx", "-o", "out/script.html", "--no-self-contained")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse([path for path in self.folder.rglob("*.command")])

    def test_a_style_sheet_of_the_folder_is_found(self):
        self.make_office("plain.docx", "# P\n\nText.\n")
        (self.folder / "metadata.yaml").write_text("css: my.css\n", encoding="utf-8")
        (self.folder / "my.css").write_text("p { color: red }\n", encoding="utf-8")
        done = self.run_pdfmd("plain.docx", "-s", "-o", "plain.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("was not found", done.stderr)
        self.assertIn("my.css", (self.folder / "plain.html").read_text(encoding="utf-8"))

    def test_json_and_dry_run_name_the_word_file_not_scratch(self):
        docx = self.make_office("report.docx", "# Report Heading\n\nHello.\n")

        # --dry-run (plain)
        dry = self.run_pdfmd(docx.name, "--to", "html", "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("report.docx", dry.stdout)
        self.assertIn("report.html", dry.stdout)
        self.assertNotIn("pdfmd-office-in-", dry.stdout + dry.stderr)
        self.assertFalse((self.folder / "report.html").exists())

        # --dry-run --json
        dry_json = self.run_pdfmd(docx.name, "--to", "html", "--dry-run", "--json")
        self.assertEqual(dry_json.returncode, 0, dry_json.stdout + dry_json.stderr)
        plan = json.loads(dry_json.stdout)
        self.assertTrue(plan["dry_run"])
        self.assertEqual(len(plan["inputs"]), 1)
        self.assertTrue(plan["inputs"][0].endswith("report.docx"), plan["inputs"])
        self.assertNotIn("pdfmd-office-in-", dry_json.stdout)
        self.assertFalse((self.folder / "report.html").exists())

        # Real --json build: build record names report.docx, not scratch
        built = self.run_pdfmd(docx.name, "--to", "html", "--json", "--build-log", "on")
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        record = json.loads(built.stdout)
        self.assertEqual(record["status"], "ok")
        self.assertTrue(record["outputs"][0]["path"].endswith("report.html"))
        self.assertNotIn("pdfmd-office-in-", built.stdout)
        self.assertIsNotNone(record["record"])
        log_text = Path(record["record"]).read_text(encoding="utf-8")
        self.assertRegex(log_text, r"(?m)^document:\s+.*report\.docx$")
        self.assertNotIn("pdfmd-office-in-", log_text.splitlines()[0] + "\n" +
                         "\n".join(line for line in log_text.splitlines() if line.startswith("document:")))

    def test_project_metadata_reference_doc_and_user_config_apply(self):
        project = self.folder / "project"
        project.mkdir()
        docx = self.make_office("brief.docx", "# Brief\n\nBody.\n")
        shutil.copyfile(docx, project / "brief.docx")

        # Project metadata.yaml applies
        (project / "metadata.yaml").write_text(
            "lang: fr\nauthor: Project Author\npdfmd-options:\n  html:\n    standalone: true\n",
            encoding="utf-8",
        )
        done = self.run_pdfmd("brief.docx", "--to", "html", cwd=project)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (project / "brief.html").read_text(encoding="utf-8")
        self.assertIn('lang="fr"', html)
        self.assertIn("Project Author", html)

        # Project reference.docx applies when converting ODT -> DOCX
        ref_project = self.folder / "ref_project"
        ref_project.mkdir()
        odt = self.make_office("memo.odt", "# Memo\n\nBody.\n")
        shutil.copyfile(odt, ref_project / "memo.odt")
        ref_bytes = subprocess.run([PANDOC, "--print-default-data-file=reference.docx"],
                                   capture_output=True, check=True).stdout
        (ref_project / "reference.docx").write_bytes(ref_bytes)
        done = self.run_pdfmd("memo.odt", "--to", "docx", "--verbose", cwd=ref_project)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("reference.docx", done.stdout + done.stderr)

        # User config applies
        cfg_dir = self.folder / "cfg_project"
        cfg_dir.mkdir()
        shutil.copyfile(docx, cfg_dir / "brief.docx")
        cfg = self.folder / "my-config.yaml"
        cfg.write_text("options:\n  html:\n    standalone: true\n", encoding="utf-8")
        done = self.run_pdfmd("brief.docx", "--to", "html", cwd=cfg_dir,
                              env_extra={"PDFMD_CONFIG": str(cfg)})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("<!DOCTYPE html>", (cfg_dir / "brief.html").read_text(encoding="utf-8"))

    def test_damaged_and_password_protected_files_give_one_sentence_no_traceback(self):
        (self.folder / "broken.docx").write_bytes(b"not a zip archive")
        (self.folder / "locked.docx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512)
        (self.folder / "broken.odt").write_bytes(b"not an odt")
        (self.folder / "broken.rtf").write_bytes(b"\x00\x01\x02not rtf\xff\xfe")

        # Password-protected ODT has encryption-data in META-INF/manifest.xml
        base_odt = self.make_office("plain.odt", "# Plain\n\nBody.\n")
        locked_odt = self.folder / "locked.odt"
        _replace_zip_entries(base_odt, locked_odt, {
            "META-INF/manifest.xml": (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
                b'<manifest:file-entry manifest:full-path="content.xml">'
                b'<manifest:encryption-data manifest:checksum-type="SHA256"/>'
                b'</manifest:file-entry></manifest:manifest>'
            ),
            "content.xml": b"\x00\xffencrypted",
        })

        for name in ("broken.docx", "locked.docx", "broken.odt", "locked.odt", "broken.rtf"):
            with self.subTest(name=name):
                done = self.run_pdfmd(name, "--to", "html")
                self.assertNotEqual(done.returncode, 0)
                combined = (done.stderr or done.stdout).strip()
                self.assertNotIn("Traceback", combined)
                self.assertIn(name, combined)
                lines = [line for line in combined.splitlines() if line.strip() and not line.startswith("NOTE  ")]
                self.assertEqual(len(lines), 1, combined)

    def test_reusable_first_half_function_extracts_markdown_and_pictures(self):
        from pdfmd_routing.office import office_to_markdown

        docx = self.make_office("importme.docx", "# Imported Heading\n\n![dot](dot.png)\n\nHello.\n", with_image=True)
        dest = self.folder / "imported"
        md_path = office_to_markdown(docx, dest)
        self.assertEqual(md_path, dest / "importme.md")
        self.assertTrue(md_path.is_file())
        text = md_path.read_text(encoding="utf-8")
        self.assertIn("# Imported Heading", text)
        self.assertIn("Hello", text)
        media = list((dest / "media").rglob("*.png"))
        self.assertEqual(len(media), 1)
        self.assertEqual(media[0].read_bytes(), PNG)

    def test_word_comments_emit_named_note_and_mute(self):
        plain = self.make_office("plain.docx", "# Heading\n\nBody.\n")
        clean = self.run_pdfmd(plain.name, "--to", "html", "--json")
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        clean_record = json.loads(clean.stdout)
        self.assertFalse(any(item.get("id") == "office-comments-left-out"
                             for item in [*clean_record.get("notes", ()), *clean_record.get("warnings", ())]))

        for count, expected in ((1, "1 Word comment left out"), (2, "2 Word comments left out")):
            with self.subTest(count=count):
                items = "".join(
                    f'<w:comment w:id="{i}" w:author="Reviewer"><w:p><w:r><w:t>Note {i}</w:t></w:r></w:p></w:comment>'
                    for i in range(count)
                )
                comments_xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    f'{items}</w:comments>'
                ).encode("utf-8")
                noted = self.folder / f"commented-{count}.docx"
                _replace_zip_entries(plain, noted, {"word/comments.xml": comments_xml})
                done = self.run_pdfmd(noted.name, "--to", "html")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(expected, done.stderr)

                as_json = self.run_pdfmd(noted.name, "--to", "html", "--json")
                self.assertEqual(as_json.returncode, 0, as_json.stdout + as_json.stderr)
                record = json.loads(as_json.stdout)
                all_diags = [*record.get("notes", ()), *record.get("warnings", ()), *record.get("diagnostics", ())]
                self.assertTrue(any(item.get("id") == "office-comments-left-out" for item in all_diags), record)

        muted = self.run_pdfmd("commented-1.docx", "--to", "html", "--mute", "office-comments-left-out")
        self.assertEqual(muted.returncode, 0, muted.stdout + muted.stderr)
        self.assertNotIn("Word comment left out", muted.stderr)

    def test_import_docx_creates_project_with_comments_tracked_changes_media_and_reference(self):
        base = self.make_office("paper.docx", "# Draft Title\n\nHello world.\n\n![dot](dot.png)\n", with_image=True)
        with zipfile.ZipFile(base, "r") as zin:
            doc_xml = zin.read("word/document.xml").decode("utf-8")
            rels_xml = zin.read("word/_rels/document.xml.rels").decode("utf-8")
            ct_xml = zin.read("[Content_Types].xml").decode("utf-8")
        self.assertIn("Hello world.", doc_xml)
        doc_xml = doc_xml.replace(
            '<w:r><w:t xml:space="preserve">Hello world.</w:t></w:r>',
            '<w:r><w:t xml:space="preserve">Hello </w:t></w:r>'
            '<w:ins w:id="1" w:author="Ada" w:date="2026-11-18T10:00:00Z"><w:r><w:t xml:space="preserve">new </w:t></w:r></w:ins>'
            '<w:del w:id="2" w:author="Ada" w:date="2026-11-18T10:00:00Z"><w:r><w:delText xml:space="preserve">old </w:delText></w:r></w:del>'
            '<w:commentRangeStart w:id="0"/><w:r><w:t>world</w:t></w:r><w:commentRangeEnd w:id="0"/>'
            '<w:r><w:commentReference w:id="0"/></w:r><w:r><w:t>.</w:t></w:r>',
        )
        comments_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:comment w:id="0" w:author="Ada" w:date="2026-11-18T10:00:00Z">'
            '<w:p><w:r><w:t>Check wording.</w:t></w:r></w:p></w:comment></w:comments>'
        )
        if "comments.xml" not in rels_xml:
            rels_xml = rels_xml.replace(
                "</Relationships>",
                '<Relationship Id="rIdCom99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/></Relationships>',
            )
        if "comments.xml" not in ct_xml:
            ct_xml = ct_xml.replace(
                "</Types>",
                '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/></Types>',
            )
        reviewed = self.folder / "reviewed.docx"
        _replace_zip_entries(base, reviewed, {
            "word/document.xml": doc_xml.encode("utf-8"),
            "word/comments.xml": comments_xml.encode("utf-8"),
            "word/_rels/document.xml.rels": rels_xml.encode("utf-8"),
            "[Content_Types].xml": ct_xml.encode("utf-8"),
        })

        # 1. Default destination beside source: reviewed/
        done = self.run_pdfmd("--import", reviewed.name)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("IMPORT    reviewed.docx -> reviewed/", done.stdout)
        self.assertIn("1 comment", done.stdout)
        self.assertIn("2 tracked changes", done.stdout)

        proj = self.folder / "reviewed"
        md_file = proj / "reviewed.md"
        meta_file = proj / "metadata.yaml"
        ref_file = proj / "reference.docx"
        self.assertTrue(md_file.is_file())
        self.assertTrue(meta_file.is_file())
        self.assertTrue(ref_file.is_file())
        self.assertEqual(ref_file.read_bytes(), reviewed.read_bytes())

        md_text = md_file.read_text(encoding="utf-8")
        self.assertIn("# Draft Title", md_text)
        self.assertIn(".insertion", md_text)
        self.assertIn(".deletion", md_text)
        self.assertIn(".comment-start", md_text)
        self.assertIn(".comment-end", md_text)
        self.assertIn("Check wording.", md_text)
        self.assertIn('author="Ada"', md_text)
        media = list((proj / "media").rglob("*.png"))
        self.assertEqual(len(media), 1)
        self.assertEqual(media[0].read_bytes(), PNG)

        meta_text = meta_file.read_text(encoding="utf-8")
        self.assertIn("pdf-engine: soffice", meta_text)

        # 2. Rebuilding inside the imported project picks up reference.docx automatically
        rebuilt = self.run_pdfmd("reviewed.md", "--to", "docx", "-o", "out.docx", "--verbose", cwd=proj)
        self.assertEqual(rebuilt.returncode, 0, rebuilt.stdout + rebuilt.stderr)
        self.assertTrue((proj / "out.docx").is_file())
        self.assertIn("reference.docx", rebuilt.stdout + rebuilt.stderr)

        # 3. Importing again into the same non-empty folder is refused
        again = self.run_pdfmd("--import", reviewed.name)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("not empty", again.stderr)

        # 4. Explicit -o DIR works
        custom = self.folder / "custom_proj"
        done_o = self.run_pdfmd("--import", reviewed.name, "-o", str(custom))
        self.assertEqual(done_o.returncode, 0, done_o.stdout + done_o.stderr)
        self.assertTrue((custom / "reviewed.md").is_file())
        self.assertTrue((custom / "reference.docx").is_file())

        # 5. Macro-enabled .docm never copies macros as reference.docx
        docm = self.folder / "macro.docm"
        shutil.copyfile(reviewed, docm)
        done_docm = self.run_pdfmd("--import", docm.name)
        self.assertEqual(done_docm.returncode, 0, done_docm.stdout + done_docm.stderr)
        self.assertTrue((self.folder / "macro" / "macro.md").is_file())
        self.assertFalse((self.folder / "macro" / "reference.docx").exists())

        # 6. .odt keeps reference.odt; .rtf omits reference.*
        odt = self.make_office("notes.odt", "# Notes\n\nBody.\n")
        done_odt = self.run_pdfmd("--import", odt.name)
        self.assertEqual(done_odt.returncode, 0, done_odt.stdout + done_odt.stderr)
        self.assertTrue((self.folder / "notes" / "reference.odt").is_file())

        rtf = self.make_office("memo.rtf", "# Memo\n\nBody.\n")
        done_rtf = self.run_pdfmd("--import", rtf.name)
        self.assertEqual(done_rtf.returncode, 0, done_rtf.stdout + done_rtf.stderr)
        self.assertTrue((self.folder / "memo" / "memo.md").is_file())
        self.assertFalse((self.folder / "memo" / "reference.docx").exists())
        self.assertFalse((self.folder / "memo" / "reference.odt").exists())

        # 7. Ordinary conversion (without --import) still omits comments and emits office-comments-left-out
        plain = self.run_pdfmd(reviewed.name, "--to", "markdown", "-o", "plain.md")
        self.assertEqual(plain.returncode, 0, plain.stdout + plain.stderr)
        self.assertIn("1 Word comment left out", plain.stderr)
        plain_text = (self.folder / "plain.md").read_text(encoding="utf-8")
        self.assertNotIn(".comment-start", plain_text)
        self.assertNotIn(".deletion", plain_text)


if __name__ == "__main__":
    unittest.main()
