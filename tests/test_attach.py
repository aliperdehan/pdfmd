"""Comments stripped from the Markdown that leaves the author's hands, and the
source attached to a PDF (v3.22.0 on): pure functions tested directly, the
rest through the real CLI."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

try:
    import pypdf
except ImportError:                                  # pragma: no cover
    pypdf = None

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

# never read or write the real user's config and state while testing
import os as _os, tempfile as _tempfile  # noqa: E402
_os.environ["PDFMD_CONFIG"] = ""
_os.environ["XDG_CONFIG_HOME"] = _tempfile.mkdtemp(prefix="pdfmd-test-config-")
_os.environ["APPDATA"] = _os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
from pdfmd_yaml_support import yaml  # noqa: E402
from env_support import can_symlink  # noqa: E402
from pandoc_support import tex_tree_env  # noqa: E402

strip = pdfmd.strip_markdown_comments


def stored_files(attached) -> set[str]:
    """The `files/...` a source keeps: attachments, and (v3.28.39) the text files it holds as blocks of its own text."""
    names = {name for name in attached if name.startswith("files/")}
    manifest = json.loads(attached["pdfmd-manifest.json"].decode("utf-8")) if "pdfmd-manifest.json" in attached else {}
    return names | {"files/" + item["path"] for item in manifest.get("extras") or [] if item.get("inline")}


class StripComments(unittest.TestCase):
    def test_escaped_openers_and_pdfmd_markers_stay(self):
        for count in (1, 2, 3):
            with self.subTest(count=count):
                slashes = "\\" * count
                source = slashes + "<!-- PUBLIC -->\n<!-- private -->\n<!-- pdfmd-assembled: true -->\n"
                expected = slashes + ("<!-- PUBLIC -->" if count % 2 else "") + "\n<!-- pdfmd-assembled: true -->\n"
                self.assertEqual(strip(source), expected)

    def test_inline_and_standalone(self):
        text = "A <!-- one --> b.\n\n<!-- alone -->\n\nC.\n"
        self.assertEqual(strip(text), "A b.\n\nC.\n")

    def test_standalone_between_lines_takes_its_line_only(self):
        self.assertEqual(strip("a\n<!-- x -->\nb\n"), "a\nb\n")

    def test_no_doubled_blank_line_is_left(self):
        self.assertEqual(strip("p\n\n<!-- x -->\n\nq\n"), "p\n\nq\n")

    def test_punctuation_closes_up(self):
        self.assertEqual(strip("Hello <!-- c -->. Bye <!-- d -->, ok (<!-- e -->)\n"), "Hello. Bye, ok ()\n")

    def test_trailing_and_glued(self):
        self.assertEqual(strip("text <!-- t -->\na<!--x-->b\n"), "text\nab\n")

    def test_multiline(self):
        self.assertEqual(strip("a\n\n<!-- one\ntwo\nthree -->\nb\n"), "a\n\nb\n")
        self.assertEqual(strip("lead <!-- one\ntwo --> tail\n"), "lead tail\n")

    def test_code_is_text(self):
        fenced = "```md\n<!-- in a fence -->\n```\n"
        self.assertEqual(strip(fenced), fenced)
        tilde = "~~~\n<!-- x -->\n~~~\n"
        self.assertEqual(strip(tilde), tilde)
        span = "a `<!-- not one -->` b <!-- one -->\n"
        self.assertEqual(strip(span), "a `<!-- not one -->` b\n")
        indented = "para\n\n    <!-- code -->\n\nnext\n"
        self.assertEqual(strip(indented), indented)

    def test_fence_inside_a_comment_does_not_open_one(self):
        self.assertEqual(strip("<!--\n```\n-->\n\n<!-- b -->\ntext\n"), "text\n")

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is not installed")
    def test_nested_quoted_crlf_fences_keep_comments_literal(self):
        for fence in ("~~~", "```"):
            with self.subTest(fence=fence):
                front = "---\r\ntitle: 'Literal <!-- title -->'\r\n---\r\n\r\n"
                quote = f"> > {fence}\r\n> > <!-- example -->\r\n> > >>\r\n> > {fence}\r\n"
                text = front + quote + "\r\n<!-- private -->\r\nPublic.\r\n"
                native = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=text,
                                        capture_output=True, encoding="utf-8", check=True).stdout
                self.assertIn('CodeBlock ( "" , [] , [] ) "<!-- example -->', native)
                self.assertEqual(strip(text), front + quote + "\r\nPublic.\r\n")

    def test_front_matter_is_untouched(self):
        text = "---\ntitle: X <!-- y -->\n---\n\nBody <!-- z -->\n"
        self.assertEqual(strip(text), "---\ntitle: X <!-- y -->\n---\n\nBody\n")

    def test_pdfmd_markers_and_page_breaks_stay(self):
        text = "a\n\n<!-- pagebreak -->\n\nb\n\n<!-- pdfmd-assembled: true -->\n"
        self.assertEqual(strip(text), text)

    def test_build_notes_block_goes(self):
        text = "Text.\n\n<!--\n======\nBUILD NOTES\n  Compiled 2026 by pdfmd v3.0\n======\n-->\n"
        self.assertEqual(strip(text), "Text.\n\n")

    def test_unterminated_comment_is_kept_as_written(self):
        self.assertEqual(strip("a\n<!-- never closed\nb\n"), "a\n<!-- never closed\nb\n")

    def test_idempotent(self):
        text = "x <!-- a --> y\n\n<!-- b -->\n\n```\n<!-- c -->\n```\n"
        self.assertEqual(strip(strip(text)), strip(text))


@unittest.skipUnless(shutil.which("pandoc"), "Pandoc is not installed")
class AssembledStrip(unittest.TestCase):
    def run_pdfmd(self, *args: str, cwd: Path) -> str:
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=cwd,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def test_assemble_only_strips_on_request(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "doc.md").write_text(
                "---\ntitle: T\n---\n\nHello <!-- private -->.\n\n```\n<!-- code -->\n```\n",
                encoding="utf-8")
            self.run_pdfmd("doc.md", "--assemble-only", cwd=directory)
            self.assertIn("private", (directory / "doc.assembled.md").read_text(encoding="utf-8"))
            (directory / "doc.assembled.md").unlink()
            self.run_pdfmd("doc.md", "--assemble-only", "--strip-comments", cwd=directory)
            stripped = (directory / "doc.assembled.md").read_text(encoding="utf-8")
            self.assertNotIn("private", stripped)
            self.assertIn("<!-- code -->", stripped)

    def test_option_in_the_document_and_the_command_line_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "doc.md").write_text(
                "---\ntitle: T\npdfmd-options:\n  strip-comments: true\n---\n\nHello <!-- private -->.\n",
                encoding="utf-8")
            self.run_pdfmd("doc.md", "--assemble-only", cwd=directory)
            self.assertNotIn("private", (directory / "doc.assembled.md").read_text(encoding="utf-8"))
            (directory / "doc.assembled.md").unlink()
            self.run_pdfmd("doc.md", "--assemble-only", "--keep-comments", cwd=directory)
            self.assertIn("private", (directory / "doc.assembled.md").read_text(encoding="utf-8"))


def blank_pdf(path: Path) -> Path:
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


@unittest.skipIf(pypdf is None, "pypdf not installed")
class AttachAndRestore(unittest.TestCase):
    """attach_source_after_success + restore_from_pdf on a blank PDF (no engine
    needed: the attachment step only looks at the finished PDF)."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)

    def attach(self, document: Path, parts=(), metadata=(), preamble=()):
        pdf = blank_pdf(document.with_suffix(".pdf"))
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, list(parts), list(metadata), list(preamble),
                                              None, False)
        return pdf

    def restore(self, pdf: Path, name="out") -> Path:
        target = self.root / name
        with contextlib.redirect_stdout(io.StringIO()):
            status = pdfmd.restore_from_pdf(pdf, target)
        self.assertEqual(status, 0)
        return target

    def test_a_style_travels_only_when_asked_and_the_document_cites(self):
        # v3.28.36: the global metadata sets `csl:` for every document, and 86 KB of apa.csl went into each source
        (self.root / "style.csl").write_text('<?xml version="1.0"?>\n<style xmlns="http://purl.org/net/xbiblio/csl"/>\n',
                                             encoding="utf-8")
        (self.root / "refs.bib").write_text("@book{smith, title={T}, author={Smith, A}, year=2020}\n", encoding="utf-8")
        plain = self.root / "plain.md"
        plain.write_text("---\ntitle: T\ncsl: style.csl\n---\n\nNo citations here.\n", encoding="utf-8")
        citing = self.root / "citing.md"
        citing.write_text("---\ntitle: T\ncsl: style.csl\nbibliography: refs.bib\n---\n\nSee [@smith].\n",
                          encoding="utf-8")

        def source(document: Path) -> tuple[str, dict]:
            attachments = pdfmd.read_pdf_attachments(self.attach(document))
            return (attachments[pdfmd.ATTACH_SOURCE].decode("utf-8"),
                    json.loads(attachments[pdfmd.ATTACH_MANIFEST].decode("utf-8")))
        text, manifest = source(citing)
        self.assertNotIn("type: csl", text)                       # off by default
        self.assertIn("csl: style.csl", text)                     # the key stays: the document's own choice
        self.assertEqual(manifest["csl_left"], ["style.csl"])     # and the manifest says what a build needs
        try:
            pdfmd.CSL_ATTACH_CLI = True
            self.assertIn("type: csl", source(citing)[0])
            self.assertNotIn("type: csl", source(plain)[0])       # nothing cites: nothing to carry
        finally:
            pdfmd.CSL_ATTACH_CLI = None
        self.attach(citing)                                       # as it is by default again
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            pdfmd.restore_from_pdf(self.root / "citing.pdf", self.root / "back")
        self.assertIn("NOTE  the citation style style.csl is not in the source", shown.getvalue())

    def test_the_comments_note_names_only_what_the_source_holds(self):
        """v3.33.48: every kind of the policy was named, a CSL and a preamble the document did not have too."""
        (self.root / "style.csl").write_text('<?xml version="1.0"?>\n<style xmlns="http://purl.org/net/xbiblio/csl"/>\n',
                                             encoding="utf-8")
        (self.root / "refs.bib").write_text("@book{smith, title={T}, author={Smith, A}, year=2020}\n", encoding="utf-8")
        citing = self.root / "citing.md"
        citing.write_text("---\ntitle: T\ncsl: style.csl\nbibliography: refs.bib\n---\n\nSee [@smith].\n", encoding="utf-8")
        (self.root / "preamble.tex").write_text("\\usepackage{xcolor} % colour\n", encoding="utf-8")

        def notes(**keywords) -> tuple[str, str]:
            pdf = blank_pdf(citing.with_suffix(".pdf"))
            attached, listed = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(attached):
                pdfmd.attach_source_after_success(citing, pdf, [], [], keywords.get("preamble", []), None, False)
            with contextlib.redirect_stdout(listed), contextlib.redirect_stderr(io.StringIO()):
                pdfmd.restore_from_pdf(pdf, self.root / "l", list_only=True)
            kind = "(?:bibliography|csl|markdown|metadata|preamble)"
            said = rf"comments (?:kept|stripped from {kind}(?:, {kind})*)"
            return re.search(said, attached.getvalue()).group(0), re.search(said, listed.getvalue()).group(0)

        pdfmd.STRIP_COMMENTS_CLI = True
        try:
            self.assertEqual(notes(), ("comments stripped from bibliography, markdown, metadata",) * 2)   # no CSL: it is left out
            pdfmd.CSL_ATTACH_CLI = True
            self.assertEqual(notes(preamble=[self.root / "preamble.tex"]),
                             ("comments stripped from bibliography, csl, markdown, metadata, preamble",) * 2)
        finally:
            pdfmd.STRIP_COMMENTS_CLI = pdfmd.CSL_ATTACH_CLI = None

    def test_single_file_round_trip_with_metadata_and_preamble(self):
        (self.root / "metadata").mkdir()
        (self.root / "metadata" / "metadata.yaml").write_text("author: A. Author\n", encoding="utf-8")
        (self.root / "metadata" / "preamble.tex").write_text("\\usepackage{xcolor}\n", encoding="utf-8")
        document = self.root / "report.md"
        document.write_text("---\ntitle: T\n---\n\nHello <!-- private -->.\n\n## Two\n\nBody.\n",
                            encoding="utf-8")
        pdf = self.attach(document, metadata=[self.root / "metadata" / "metadata.yaml"],
                          preamble=[self.root / "metadata" / "preamble.tex"])
        out = self.restore(pdf)
        restored = (out / "report.md").read_text(encoding="utf-8")
        self.assertNotIn("private", restored)
        self.assertNotIn("pdfmd-assembled", restored)
        self.assertNotIn("embedded", restored)
        self.assertIn("Hello.", restored)
        self.assertEqual((out / "metadata" / "metadata.yaml").read_text(encoding="utf-8"), "author: A. Author\n")
        self.assertEqual((out / "metadata" / "preamble.tex").read_text(encoding="utf-8").strip(),
                         "\\usepackage{xcolor}")

    def test_comments_kept_when_the_document_says_so(self):
        document = self.root / "keep.md"
        document.write_text("---\ntitle: T\npdfmd-options:\n  strip-comments: false\n---\n\nA <!-- note -->.\n",
                            encoding="utf-8")
        out = self.restore(self.attach(document))
        self.assertIn("<!-- note -->", (out / "keep.md").read_text(encoding="utf-8"))

    def test_with_comments_kept_the_yaml_files_come_back_byte_for_byte(self):
        (self.root / "metadata").mkdir()
        metadata = "# Shared house settings.\nfontsize: 12pt   # body\npdfmd-options:\n  # parts, then the rest\n  parts: auto\n  strip-comments: false\n"
        (self.root / "metadata" / "metadata.yaml").write_text(metadata, encoding="utf-8")
        document = self.root / "report.md"
        front = '---\ntitle: "Quoted: title"   # kept\nauthor: "A. Author"\n---\n'
        document.write_text(front + "\nBody.\n", encoding="utf-8")
        out = self.restore(self.attach(document, metadata=[self.root / "metadata" / "metadata.yaml"]))
        self.assertEqual((out / "metadata" / "metadata.yaml").read_text(encoding="utf-8"), metadata)
        self.assertEqual((out / "report.md").read_text(encoding="utf-8"), front + "\nBody.\n")

    def test_stripping_the_yaml_comments_gives_the_rewritten_file_as_before(self):
        (self.root / "metadata").mkdir()
        (self.root / "metadata" / "metadata.yaml").write_text("# gone\nfontsize: 12pt\n", encoding="utf-8")
        document = self.root / "report.md"
        document.write_text("---\ntitle: T\n---\n\nBody.\n", encoding="utf-8")
        out = self.restore(self.attach(document, metadata=[self.root / "metadata" / "metadata.yaml"]))
        self.assertEqual((out / "metadata" / "metadata.yaml").read_text(encoding="utf-8"), "fontsize: 12pt\n")

    def test_the_data_of_csv_blocks_is_stored_without_a_bundle(self):
        (self.root / "tables").mkdir()
        (self.root / "tables" / "t.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        document = self.root / "report.md"
        document.write_text('---\ntitle: T\n---\n\n::: {.csv file="tables/t.csv"}\n:::\n', encoding="utf-8")
        out = self.restore(self.attach(document))
        self.assertEqual((out / "tables" / "t.csv").read_text(encoding="utf-8"), "a,b\n1,2\n")

    def test_parts_come_back_with_their_boundaries_and_front_matter(self):
        (self.root / "parts").mkdir()
        scaffold = self.root / "report.md"
        scaffold.write_text("---\ntitle: T\npdfmd-options:\n  parts: auto\n---\n", encoding="utf-8")
        first = self.root / "parts" / "10-a.md"
        first.write_text("---\nchapter: 1\n---\n\n# A\n\nOne <!-- x --> two.\n\nThree.\n", encoding="utf-8")
        second = self.root / "parts" / "20-b.md"
        second.write_text("# B\n\nOnly body.\n", encoding="utf-8")
        out = self.restore(self.attach(scaffold, parts=[first, second]))
        self.assertEqual((out / "parts" / "20-b.md").read_text(encoding="utf-8"), "# B\n\nOnly body.\n")
        self.assertEqual((out / "parts" / "10-a.md").read_text(encoding="utf-8"),
                         "---\nchapter: 1\n---\n\n# A\n\nOne two.\n\nThree.\n")
        self.assertIn("parts: auto", (out / "report.md").read_text(encoding="utf-8"))

    def test_images_are_recorded_not_stored(self):
        (self.root / "images").mkdir()
        (self.root / "images" / "f.png").write_bytes(b"\x89PNG fake")
        document = self.root / "d.md"
        document.write_text("![fig](images/f.png)\n", encoding="utf-8")
        pdf = self.attach(document)
        manifest = json.loads(pdfmd.read_pdf_attachments(pdf)[pdfmd.ATTACH_MANIFEST])
        self.assertEqual([image["path"] for image in manifest["images"]], ["images/f.png"])
        self.assertEqual(set(pdfmd.read_pdf_attachments(pdf)), {pdfmd.ATTACH_MANIFEST, pdfmd.ATTACH_SOURCE})

    def bundle(self, document: Path, mode: str, **kwargs) -> Path:
        previous = pdfmd.BUNDLE_CLI
        pdfmd.BUNDLE_CLI = mode
        try:
            return self.attach(document, **kwargs)
        finally:
            pdfmd.BUNDLE_CLI = previous

    def test_bundle_stores_what_the_text_points_at_and_restore_puts_it_back(self):
        for name, content in (("images/f.png", b"\x89PNG fake"), ("data/t.csv", b"a,b\n1,2\n"),
                              ("ir/x.csv", b"x\n"), ("unrelated.bin", b"nope")):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(content)
        document = self.root / "d.md"
        document.write_text(
            "---\ntitle: T\n---\n\n![fig](images/f.png)\n\n::: {.csv file=\"data/t.csv\"}\n:::\n\n"
            "\\irpanel{ir/x.csv}\n\nA missing one: nothing/there.csv, a URL https://x.org/a.png\n"
            "<!-- ir/unrelated.bin is only in a comment: unrelated.bin -->\n", encoding="utf-8")
        pdf = self.bundle(document, "referenced")
        attachments = pdfmd.read_pdf_attachments(pdf)
        self.assertEqual(sorted(stored_files(attachments)),
                         ["files/data/t.csv", "files/images/f.png", "files/ir/x.csv"])
        self.assertIn("files/images/f.png", attachments)                      # a picture stays a file; the text files are in the text
        self.assertNotIn("files/data/t.csv", attachments)
        out = self.restore(pdf)
        self.assertEqual((out / "images" / "f.png").read_bytes(), b"\x89PNG fake")
        self.assertEqual((out / "data" / "t.csv").read_bytes(), b"a,b\n1,2\n")
        self.assertFalse((out / "unrelated.bin").exists())
        self.assertTrue((out / "d.md").exists())

    def test_bundle_all_takes_the_folder_but_not_output_or_housekeeping(self):
        for name in ("notes/a.txt", "photos/p.jpg", ".hidden/x", ".backups/old.md", "build.aux", "d.pdf.bak"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(b"x")
        (self.root / "notes" / "n.md").write_text("Note <!-- private -->.\n", encoding="utf-8")
        document = self.root / "d.md"
        document.write_text("Text.\n", encoding="utf-8")
        pdf = self.bundle(document, "all")
        stored = sorted(name[len(pdfmd.EXTRA_PREFIX):] for name in pdfmd.read_pdf_attachments(pdf)
                        if name.startswith(pdfmd.EXTRA_PREFIX))
        self.assertEqual(stored, ["d.pdf.bak", "notes/a.txt", "notes/n.md", "photos/p.jpg"])
        out = self.restore(pdf)
        self.assertEqual((out / "notes" / "n.md").read_text(encoding="utf-8"), "Note <!-- private -->.\n")

    def test_bundle_off_and_the_size_limit(self):
        (self.root / "f.png").write_bytes(b"x" * 2048)
        document = self.root / "d.md"
        document.write_text("![f](f.png)\n", encoding="utf-8")
        self.assertNotIn("files/f.png", pdfmd.read_pdf_attachments(self.bundle(document, "off")))
        document.write_text("---\npdfmd-options:\n  bundle: true\n  bundle-max-mb: 0.001\n---\n\n![f](f.png)\n",
                            encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as warned:
            pdf = self.attach(document)
        self.assertIn("over the", warned.getvalue())
        self.assertNotIn("files/f.png", pdfmd.read_pdf_attachments(pdf))

    def test_an_edited_extra_is_reported(self):
        (self.root / "f.png").write_bytes(b"original")
        document = self.root / "d.md"
        document.write_text("![f](f.png)\n", encoding="utf-8")
        pdf = self.bundle(document, "referenced")
        attachments = pdfmd.read_pdf_attachments(pdf)
        attachments["files/f.png"] = b"edited"
        tampered = blank_pdf(self.root / "t.pdf")
        pdfmd.write_pdf_attachments(tampered, attachments)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = pdfmd.restore_from_pdf(tampered, self.root / "t-out")
        self.assertEqual(status, 1)

    def test_never_overwrites(self):
        document = self.root / "d.md"
        document.write_text("Text.\n", encoding="utf-8")
        pdf = self.attach(document)
        out = self.restore(pdf)
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stdout(io.StringIO()):
            pdfmd.restore_from_pdf(pdf, out)
        self.assertIn("nothing was written", str(caught.exception))

    def test_a_pdf_without_a_source_says_so(self):
        pdf = blank_pdf(self.root / "plain.pdf")
        with self.assertRaises(SystemExit) as caught:
            pdfmd.restore_from_pdf(pdf, self.root / "x")
        self.assertIn("carries no pdfmd source", str(caught.exception))

    def test_edited_source_is_reported(self):
        document = self.root / "d.md"
        document.write_text("Text.\n", encoding="utf-8")
        pdf = self.attach(document)
        attachments = pdfmd.read_pdf_attachments(pdf)
        tampered = blank_pdf(self.root / "t.pdf")
        pdfmd.write_pdf_attachments(tampered, {
            pdfmd.ATTACH_MANIFEST: attachments[pdfmd.ATTACH_MANIFEST],
            pdfmd.ATTACH_SOURCE: attachments[pdfmd.ATTACH_SOURCE] + b"\nextra\n"})
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = pdfmd.restore_from_pdf(tampered, self.root / "t-out")
        self.assertEqual(status, 1)

    def test_paths_leaving_the_folder_are_never_written(self):
        self.assertIsNone(pdfmd.restore_target_name("../evil.md"))
        self.assertIsNone(pdfmd.restore_target_name("/abs/evil.md"))
        self.assertIsNone(pdfmd.restore_target_name("a/../../evil.md"))
        self.assertIsNone(pdfmd.restore_target_name("C:/evil.md"))
        self.assertEqual(str(pdfmd.restore_target_name("metadata/a.yaml")), "metadata/a.yaml")
        document = self.root / "d.md"
        document.write_text("Text.\n", encoding="utf-8")
        pdf = self.attach(document)
        attachments = pdfmd.read_pdf_attachments(pdf)
        manifest = json.loads(attachments[pdfmd.ATTACH_MANIFEST])
        manifest["name"] = "../../escape.md"
        hostile = blank_pdf(self.root / "hostile.pdf")
        pdfmd.write_pdf_attachments(hostile, {
            pdfmd.ATTACH_MANIFEST: json.dumps(manifest).encode(),
            pdfmd.ATTACH_SOURCE: attachments[pdfmd.ATTACH_SOURCE]})
        out = self.root / "h-out"
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.restore_from_pdf(hostile, out)
        self.assertFalse((self.root.parent / "escape.md").exists())
        self.assertTrue((out / "document.md").exists())

    def test_cli_restore_list_and_flag(self):
        document = self.root / "d.md"
        document.write_text("Text <!-- n -->.\n", encoding="utf-8")
        pdf = self.attach(document)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--restore", str(pdf), "--list"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("SOURCE    d.md", done.stdout)
        self.assertFalse((self.root / "d.restored").exists())
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--restore", str(pdf)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.root / "d.restored" / "d.md").read_text(encoding="utf-8"), "Text.\n")


@unittest.skipIf(pypdf is None, "pypdf not installed")
class GlobalMetadataRestore(unittest.TestCase):
    """v3.28.13: a report in parts whose folder has a metadata.yaml, built on a machine with a global metadata file
    (pdfmd --setup). The global file beat the folder's own in the attached source, the restore wrote it into
    report.unpacked/ (whose YAML is all a build reads) and put back a rewritten metadata.yaml without `parts`: the
    restored report built its title page only."""

    LOCAL = ("# The house settings.\nsubtitle: Folder Subtitle   # the folder's own\nlang: en-GB\n"
             "pdfmd-options:\n  parts: auto\n  strip-comments: false\n")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        config = self.root / "home" / "pdfmd"          # the global file's own folder is called pdfmd, as for real
        config.mkdir(parents=True)
        (config / "config.yaml").write_text("options: {}\n", encoding="utf-8")
        self.global_file = config / "metadata.yaml"
        self.global_file.write_text("# global\nsubtitle: Global Subtitle\ncolorlinks: true\n", encoding="utf-8")
        old = os.environ.get("PDFMD_CONFIG")
        os.environ["PDFMD_CONFIG"] = str(config / "config.yaml")
        pdfmd.load_config.cache_clear()

        def back():
            os.environ["PDFMD_CONFIG"] = old if old is not None else ""
            pdfmd.load_config.cache_clear()
        self.addCleanup(back)
        self.project = self.root / "project"
        (self.project / "metadata").mkdir(parents=True)
        (self.project / "parts").mkdir()
        self.local = self.project / "metadata" / "metadata.yaml"
        self.local.write_text(self.LOCAL, encoding="utf-8")
        self.scaffold = self.project / "report.md"
        self.scaffold.write_text("---\ntitle: T\n---\n", encoding="utf-8")
        self.part = self.project / "parts" / "10-a.md"
        self.part.write_text("# A\n\nThe text of the part.\n", encoding="utf-8")

    def attach(self) -> Path:
        pdf = blank_pdf(self.project / "report.pdf")
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(self.scaffold, pdf, [self.part], [self.local, self.global_file],
                                              [], None, False)
        return pdf

    def restore(self, pdf: Path, out: Path) -> str:
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(pdfmd.restore_from_pdf(pdf, out), 0)
        return shown.getvalue()

    def test_the_folders_metadata_wins_in_the_source_and_comes_back_as_written(self):
        attachments = pdfmd.read_pdf_attachments(self.attach())
        manifest = json.loads(attachments[pdfmd.ATTACH_MANIFEST])
        source = attachments[pdfmd.ATTACH_SOURCE].decode("utf-8")
        self.assertIn("subtitle: Folder Subtitle", source)
        self.assertNotIn("Global Subtitle", source)
        self.assertIn("colorlinks: true", source)                       # what the folder does not say still counts
        [global_entry] = [entry for entry in manifest["layout"] if entry.get("global")]
        self.assertEqual(global_entry["path"], "../pdfmd/metadata.yaml")   # not where it is: that told the home folder
        self.assertEqual(list(manifest["metadata_texts"]), ["metadata/metadata.yaml"])   # not the global file's text
        out = self.root / "out"
        shown = self.restore(self.attach(), out)
        self.assertFalse((out / "report.unpacked").exists())
        self.assertEqual((out / "metadata" / "metadata.yaml").read_text(encoding="utf-8"), self.LOCAL)
        self.assertNotIn("parts", (out / "report.md").read_text(encoding="utf-8"))   # metadata.yaml says it
        self.assertEqual((out / "parts" / "10-a.md").read_text(encoding="utf-8"), "# A\n\nThe text of the part.\n")
        self.assertIn("NOTE  colorlinks: from pdfmd's global metadata", shown)

    def test_a_pdf_made_before_the_fix_restores_a_folder_that_builds(self):
        # what v3.28.11 attached: the global file unmarked, its text stored, its value credited with the folder's key
        pdf = self.attach()
        attachments = pdfmd.read_pdf_attachments(pdf)
        manifest = json.loads(attachments[pdfmd.ATTACH_MANIFEST])
        source = attachments[pdfmd.ATTACH_SOURCE].decode("utf-8")
        global_path = pdfmd.layout_path(self.project, self.global_file)        # ../home/pdfmd/metadata.yaml
        for entry in manifest["layout"]:
            if entry.pop("global", False):
                entry["path"] = global_path
        manifest["metadata_texts"][global_path] = self.global_file.read_text(encoding="utf-8")
        front = re.match(r"^---\n(.*?)\n---\n", source, re.DOTALL)
        data = yaml.safe_load(front.group(1))
        origin = data["pdfmd-options"]["origin"]
        global_label = origin.pop("global")
        origin["files"]["metadata.yaml"].remove("subtitle")
        origin["files"][global_label].insert(0, "subtitle")
        data["subtitle"] = "Global Subtitle"
        source = "---\n" + yaml.safe_dump(data, sort_keys=False, allow_unicode=True) + "---\n" + source[front.end():]
        manifest["sha256"] = pdfmd.sha256_text(source)
        old = blank_pdf(self.root / "old.pdf")
        pdfmd.write_pdf_attachments(old, {pdfmd.ATTACH_MANIFEST: json.dumps(manifest).encode(),
                                          pdfmd.ATTACH_SOURCE: source.encode("utf-8")})
        out = self.root / "old-out"
        shown = self.restore(old, out)
        self.assertFalse((out / "report.unpacked").exists())
        self.assertEqual((out / "metadata" / "metadata.yaml").read_text(encoding="utf-8"), self.LOCAL)
        self.assertNotIn("parts", (out / "report.md").read_text(encoding="utf-8"))
        self.assertIn("subtitle", shown.split("global metadata")[0])
        if shutil.which("pandoc") is None:
            return
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "report.md", "-t", "html", "-o", "r.html",
                               "--standalone", "--no-stamp", "--no-backup"], cwd=out, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": str(self.global_file.with_name("config.yaml"))})
        self.assertEqual(done.returncode, 0, done.stderr)
        html = (out / "r.html").read_text(encoding="utf-8")
        self.assertIn("The text of the part.", html)
        self.assertIn("Folder Subtitle", html)

    def test_unpack_leaves_the_global_metadata_to_the_machine(self):
        attachments = pdfmd.read_pdf_attachments(self.attach())
        assembled = self.project / "report.assembled.md"
        assembled.write_bytes(attachments[pdfmd.ATTACH_SOURCE])
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            pdfmd.unpack_assembled(assembled, None)
        folder = self.project / "report.assembled.unpacked"
        self.assertEqual(sorted(item.name for item in folder.glob("*.yaml")), ["metadata.yaml"])
        self.assertIn("GLOBAL    colorlinks", shown.getvalue())

    def test_a_metadata_file_from_outside_does_not_hide_the_folders_own(self):
        shared = self.root / "shared" / "extra.yaml"
        shared.parent.mkdir()
        shared.write_text("keywords: [a]\n", encoding="utf-8")
        pdf = blank_pdf(self.project / "report.pdf")
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(self.scaffold, pdf, [self.part], [self.local, shared], [], None, False)
        out = self.root / "outside-out"
        warned = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(warned):
            pdfmd.restore_from_pdf(pdf, out)
        self.assertFalse((out / "report.unpacked").exists())
        self.assertEqual((out / "outside" / "extra.yaml").read_text(encoding="utf-8"), "keywords: [a]\n")
        self.assertIn("-y metadata/metadata.yaml -y outside/extra.yaml", warned.getvalue())


if __name__ == "__main__":
    unittest.main()


class CommentKinds(unittest.TestCase):
    """Comments in a LaTeX preamble, a BibTeX file and a CSL style (v3.22.4)."""

    def test_tex_full_line_comments_go_with_their_line(self):
        text = "% a\n\\usepackage{x}\n% b\n\n% c\n\n\\input{y}\n"
        self.assertEqual(pdfmd.strip_tex_comments(text), "\\usepackage{x}\n\n\\input{y}\n")

    def test_tex_trailing_comment_keeps_a_bare_percent(self):
        # the % swallows the line break: removing it would put a space into the output
        self.assertEqual(pdfmd.strip_tex_comments("\\newcommand{\\a}{%\n  b} % why\n"),
                         "\\newcommand{\\a}{%\n  b} %\n")

    def test_tex_escaped_percent_verb_url_and_verbatim_are_text(self):
        text = ("50\\% of it\n\\verb|a % b| then % c\n\\url{http://x/%20y} % z\n"
                "\\begin{verbatim}\n% keep\n\\end{verbatim}\n% gone\n")
        self.assertEqual(pdfmd.strip_tex_comments(text),
                         "50\\% of it\n\\verb|a % b| then %\n\\url{http://x/%20y} %\n"
                         "\\begin{verbatim}\n% keep\n\\end{verbatim}\n")

    def test_tex_magic_comments_stay(self):
        text = "% !TEX program = lualatex\n% note\nx\n"
        self.assertEqual(pdfmd.strip_tex_comments(text), "% !TEX program = lualatex\nx\n")

    def test_tex_is_idempotent(self):
        once = pdfmd.strip_tex_comments("a % b\n% c\n\\x{%\n}\n")
        self.assertEqual(pdfmd.strip_tex_comments(once), once)

    def test_csl_comments(self):
        self.assertEqual(pdfmd.strip_xml_comments("<a>\n  <!-- x\n y -->\n <b/> <!-- z --></a>"), "<a>\n <b/> </a>")

    BIB = ("% header\n@string{j = \"J. Chem.\"}\n\n% section\n@article{a1,\n  title = {Foo @ bar % not a comment},\n"
           "  journal = j,\n  crossref = {c1},\n}\n@book{c1, title={Whole}}\n@book{dead, title={Dead}}\n"
           "@comment{ignore}\n% tail\n")

    def test_bibliography_keeps_the_cited_entries_and_what_they_cross_reference(self):
        text, kept, total = pdfmd.filter_bibliography(self.BIB, {"a1"}, True)
        self.assertEqual((kept, total), (2, 3))
        self.assertIn("@string{j", text)
        self.assertIn("@book{c1", text)
        self.assertNotIn("dead", text)
        self.assertIn("% not a comment", text)             # inside an entry it is text
        self.assertNotIn("header", text)
        self.assertNotIn("@comment", text)

    def test_bibliography_unpruned_unstripped_is_byte_identical(self):
        self.assertEqual(pdfmd.filter_bibliography(self.BIB, None, False)[0], self.BIB)

    def test_bibliography_can_keep_its_comments_and_still_prune(self):
        text = pdfmd.filter_bibliography(self.BIB, {"a1"}, False)[0]
        self.assertIn("% section", text)
        self.assertNotIn("dead", text)

    def test_cited_keys(self):
        self.assertEqual(pdfmd.used_citation_keys(["see [@Harris2010, p. 5; -@b_2:x], a@b.com, \\parencite[x]{k3,k4}"]),
                         {"harris2010", "b_2:x", "k3", "k4"})
        self.assertIsNone(pdfmd.used_citation_keys(["nocite: '@*'"]))

    def test_policy(self):
        policy = pdfmd.parse_comment_policy
        self.assertEqual(policy(None, True).kinds(), {"markdown", "preamble", "bibliography", "csl", "metadata", "excerpts"})
        self.assertFalse(policy(True, True).strips("hidden"))
        self.assertTrue(policy({"hidden": True}, True).strips("hidden"))
        self.assertEqual(policy("tex, bib", True).kinds(), {"preamble", "bibliography"})
        self.assertEqual(policy({"bibliography": False, "markdown": False}, True).kinds(),
                         {"csl", "metadata", "preamble", "excerpts"})
        self.assertEqual(policy({"preamble": True}, False).kinds(), {"preamble"})
        self.assertEqual(policy(False, True).kinds(), frozenset())


@unittest.skipIf(pypdf is None, "pypdf not installed")
class AttachedKinds(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)
        (self.root / "refs.bib").write_text(
            "% notes\n@article{used1, title={One}}\n@article{dead1, title={Two}}\n", encoding="utf-8")
        (self.root / "preamble.tex").write_text("% style\n\\usepackage{x} % why\n", encoding="utf-8")
        self.document = self.root / "r.md"

    def attach(self, front: str, **flags) -> dict:
        self.document.write_text(f"---\ntitle: T\nbibliography: refs.bib\n{front}---\n\nSee [@used1]. <!-- n -->\n",
                                 encoding="utf-8")
        pdf = blank_pdf(self.root / "r.pdf")
        saved = {name: getattr(pdfmd, name) for name in flags}
        try:
            for name, value in flags.items():
                setattr(pdfmd, name, value)
            with contextlib.redirect_stdout(io.StringIO()):
                pdfmd.attach_source_after_success(self.document, pdf, [], [], [self.root / "preamble.tex"], None, False)
        finally:
            for name, value in saved.items():
                setattr(pdfmd, name, value)
        return {name: b"".join(items) if len(items) > 1 else items[0]
                for name, items in pypdf.PdfReader(pdf).attachments.items()}

    def test_default_prunes_the_bibliography_and_strips_every_kind(self):
        attached = self.attach("")
        source = attached["pdfmd-source.md"].decode()
        self.assertIn("used1", source)
        self.assertNotIn("dead1", source)
        self.assertNotIn("notes", source)
        self.assertNotIn("why", source)
        self.assertNotIn("<!-- n -->", source)
        manifest = json.loads(attached["pdfmd-manifest.json"])
        self.assertEqual(manifest["bibliography"], ["refs.bib: 1 of 2 entries"])
        self.assertIn("preamble", manifest["comments_stripped"])

    def test_the_whole_bibliography_and_chosen_comments_on_request(self):
        attached = self.attach("pdfmd-options:\n  attach-bibliography: all\n  strip-comments:\n"
                               "    bibliography: false\n    markdown: false\n")
        source = attached["pdfmd-source.md"].decode()
        self.assertIn("dead1", source)
        self.assertIn("% notes", source)
        self.assertIn("<!-- n -->", source)
        self.assertNotIn("why", source)                    # the preamble still loses its comments

    def test_command_line_kinds(self):
        attached = self.attach("", KEEP_KINDS_CLI=frozenset({"preamble"}), BIB_ATTACH_CLI="all")
        source = attached["pdfmd-source.md"].decode()
        self.assertIn("why", source)
        self.assertIn("dead1", source)

    def test_attachments_are_deflated(self):
        (self.root / "big.bib").write_text("@article{used1, title={%s}}\n" % ("word " * 4000), encoding="utf-8")
        self.document.write_text("---\nbibliography: big.bib\n---\n\n[@used1]\n", encoding="utf-8")
        pdf = blank_pdf(self.root / "r.pdf")
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(self.document, pdf, [], [], [], None, False)
        self.assertLess(pdf.stat().st_size, 8000)
        attached = pypdf.PdfReader(pdf).attachments
        self.assertGreater(len(attached["pdfmd-source.md"][0]), 20000)


@unittest.skipIf(pypdf is None, "pypdf not installed")
class BundleReach(unittest.TestCase):
    """What a bundle follows: files named by files it stores, chapters of a report, and the
    user's own TeX tree (v3.22.5)."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)
        self.saved = pdfmd.BUNDLE_CLI
        self.addCleanup(setattr, pdfmd, "BUNDLE_CLI", self.saved)

    def attach(self, document: Path, parts=(), preamble=(), report=False, base=None, **flags) -> dict:
        pdf = blank_pdf(document.with_suffix(".pdf"))
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, list(parts), [], list(preamble), None, False,
                                              report=report, base=base)
        return {name: b"".join(items) if len(items) > 1 else items[0]
                for name, items in pypdf.PdfReader(pdf).attachments.items()}

    def test_a_stored_tex_file_is_read_for_the_files_it_inputs(self):
        (self.root / "tex").mkdir()
        (self.root / "tex" / "fig.tex").write_text("\\input{tex/raw}\n", encoding="utf-8")
        (self.root / "tex" / "raw.tex").write_text("\\addplot table {data/x.csv};\n", encoding="utf-8")
        (self.root / "data").mkdir()
        (self.root / "data" / "x.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n```{=latex}\n\\input{tex/fig}\n```\n", encoding="utf-8")
        pdfmd.BUNDLE_CLI = "referenced"
        attached = self.attach(document)
        self.assertEqual(stored_files(attached), {"files/tex/fig.tex", "files/tex/raw.tex", "files/data/x.csv"})

    def test_referenced_bundle_omits_extensionless_graphics_outside_its_document_folder(self):
        project = self.root / "project"
        document = project / "chapter" / "doc.md"
        document.parent.mkdir(parents=True)
        (project / "shared").mkdir()
        outside = project / "shared" / "figure.svg"
        outside.write_text("<svg/>\n", encoding="utf-8")
        inside = document.parent / "local.svg"
        inside.write_text("<svg/>\n", encoding="utf-8")
        names = ["../shared/figure", outside.with_suffix("").as_posix()]
        if os.name == "nt":
            names.append(str(outside.with_suffix("")))
        for name in names:
            with self.subTest(name=name):
                document.write_text(f"\\includegraphics{{{name}}}\n\n\\includegraphics{{local}}\n", encoding="utf-8")
                kept, skipped = pdfmd.bundle_files(document, [], [], "referenced", set(), document.with_suffix(".pdf"),
                                                  [], reach=project)
                self.assertEqual([item.name for item in kept], [inside.name])
                self.assertEqual([Path(item).resolve() for item in skipped], [outside.resolve()])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_bundle_recognises_graphic_command_variants_without_following_code(self):
        project = self.root / "project"
        document = project / "chapter" / "doc.md"
        document.parent.mkdir(parents=True)
        for name in ("star.svg", "space.svg"):
            (project / name).write_text("<svg/>\n", encoding="utf-8")
        for name in ("local.svg", "literal.svg"):
            (document.parent / name).write_text("<svg/>\n", encoding="utf-8")
        for newline in ("\n", "\r\n"):
            for quote in ("", "> > "):
                with self.subTest(newline=newline, quote=quote):
                    text = newline.join(quote + line for line in (
                        r"\includegraphics*{../star.svg}", "", r"\includegraphics {../space.svg}", "",
                        r"Example: `\includegraphics{literal.svg}`",
                        r"`\includegraphics* [width=3cm] {local}`{=latex}", "",
                    ))
                    native = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=text,
                                            capture_output=True, encoding="utf-8", check=True).stdout
                    self.assertEqual(native.count("RawInline"), 3, native)
                    self.assertIn('Code ( "" , [] , [] )', native)
                    document.write_bytes(text.encode("utf-8"))
                    kept, skipped = pdfmd.bundle_files(document, [], [], "referenced", set(),
                                                      document.with_suffix(".pdf"), [], reach=project)
                    self.assertEqual([item.name for item in kept], ["local.svg"])
                    self.assertEqual({Path(item).name for item in skipped}, {"star.svg", "space.svg"})
                    self.assertEqual(pdfmd.referenced_images(text, document.parent),
                                     [project / "star.svg", project / "space.svg", document.parent / "local.svg"])

    def test_picture_manifest_hashes_in_chunks_with_an_aggregate_budget(self):
        document = self.root / "picture.md"
        document.write_text("![first](first.svg) ![second](second.svg)\n", encoding="utf-8")
        data = b"<svg>" + b" " * 140_000 + b"</svg>"
        first, second = self.root / "first.svg", self.root / "second.svg"
        first.write_bytes(data)
        second.write_bytes(data)
        read_bytes = Path.read_bytes

        def checked_read(path):
            self.assertNotIn(path, (first, second), "manifest read the whole SVG")
            return read_bytes(path)

        with patch.object(Path, "read_bytes", checked_read), \
                patch.object(pdfmd, "bundle_limit_bytes", return_value=len(data) + 1), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            _, _, manifest = pdfmd.source_attachments(document, document.with_suffix(".md"), [], [], [], None)
        self.assertEqual(manifest["images"], [
            {"path": "first.svg", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()},
        ])
        self.assertIn("bundle-max-mb", errors.getvalue())

    @unittest.skipUnless(can_symlink() and os.name != "nt",
                         "needs symbolic links, and Windows folds `alias/..` lexically before it follows the link")
    def test_parent_step_after_a_graphic_directory_link_uses_the_resolved_target(self):
        project = self.root / "project"
        document = project / "chapter" / "doc.md"
        document.parent.mkdir(parents=True)
        nested = project / "shared" / "nested"
        nested.mkdir(parents=True)
        (document.parent / "alias").symlink_to(nested, target_is_directory=True)
        outside = nested.parent / "figure.svg"
        outside.write_text("<svg id='outside'/>\n", encoding="utf-8")
        (document.parent / "figure.svg").write_text("<svg id='other'/>\n", encoding="utf-8")
        document.write_text(r"\includegraphics{alias/../figure}" + "\n", encoding="utf-8")
        kept, skipped = pdfmd.bundle_files(document, [], [], "referenced", set(), document.with_suffix(".pdf"),
                                          [], reach=project)
        self.assertEqual(kept, [])
        self.assertEqual([Path(item).resolve() for item in skipped], [outside.resolve()])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_bundle_and_csv_collection_skip_a_link_outside_the_project(self):
        project = self.root / "project"
        project.mkdir()
        external = self.root / "external.csv"
        external.write_text("name,count\nOutside,1\n", encoding="utf-8")
        (project / "linked.csv").symlink_to(external)
        document = project / "source.md"
        document.write_text('Text.\n\n::: {.csv file="linked.csv"}\n:::\n', encoding="utf-8")
        for mode in ("all", "referenced"):
            with self.subTest(mode=mode), contextlib.redirect_stderr(io.StringIO()) as errors:
                pdfmd.BUNDLE_CLI = mode
                attached = self.attach(document)
                self.assertNotIn("files/linked.csv", stored_files(attached))
                self.assertEqual(errors.getvalue().count("linked.csv resolves outside"), 1)

    def check_outside_image(self, through_symlink):
        project = self.root / "project"
        chapter = project / "chapters"
        chapter.mkdir(parents=True)
        outside = self.root / "outside.png"
        outside.write_bytes(b"outside fixture")
        (project / "inside.png").write_bytes(b"inside fixture")
        target = "../../outside.png"
        if through_symlink:
            (chapter / "alias.png").symlink_to(outside)
            target = "alias.png"
        document = chapter / "doc.md"
        document.write_text(f"![inside](../inside.png)\n\n![outside]({target}) ![again]({target})\n", encoding="utf-8")
        read_bytes = Path.read_bytes
        outside_reads = []

        def checked_read(path):
            if path.resolve() == outside.resolve():
                outside_reads.append(path.name)
            return read_bytes(path)

        for mode in ("off", "referenced", "sources", "all"):
            with self.subTest(mode=mode):
                pdfmd.BUNDLE_CLI = mode
                pdf = blank_pdf(document.with_suffix(".pdf"))
                shown = io.StringIO()
                with patch.object(Path, "read_bytes", checked_read), contextlib.redirect_stdout(shown):
                    pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False, base=project)
                self.assertEqual(outside_reads, [], "attachment read an outside image")
                attachments = pdfmd.read_pdf_attachments(pdf)
                manifest = json.loads(attachments[pdfmd.ATTACH_MANIFEST])
                self.assertEqual([image["path"] for image in manifest["images"]], ["inside.png"])
                self.assertEqual(shown.getvalue().count("NOTE  not stored, outside the document's folder"), 1)

    def test_attachment_skips_an_image_outside_the_root(self):
        self.check_outside_image(through_symlink=False)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_attachment_skips_a_link_to_an_image_outside_the_root(self):
        self.check_outside_image(through_symlink=True)

    def scheme_report(self) -> Path:
        """A report whose LaTeX input draws a picture and whose macro reads a CSV."""
        for name, content in (("schemes/ester.tex", "\\includegraphics{schemes/ester-pic}\\n"),
                              ("schemes/ester-pic.png", "PNG"), ("ir/a.csv", "x,y\n1,2\n"),
                              ("tlc/p.jpg", "JPG"), ("unrelated.bin", "nope")):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(content, encoding="utf-8")
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n![tlc](tlc/p.jpg)\n\n```{=latex}\n\\input{schemes/ester}\n"
                            "\\irpanel{ir/a.csv}\n```\n", encoding="utf-8")
        return document

    def test_an_attached_pdf_stores_the_inputs_and_data_but_never_images(self):
        attached = self.attach(self.scheme_report())
        self.assertEqual(stored_files(attached), {"files/schemes/ester.tex", "files/ir/a.csv"})
        manifest = json.loads(attached["pdfmd-manifest.json"])
        self.assertEqual(manifest["bundle"], "sources")
        # the picture only the stored .tex draws is recorded like the text's own, so a restore can take it out of the PDF
        self.assertEqual(sorted(image["path"] for image in manifest["images"]),
                         ["schemes/ester-pic.png", "tlc/p.jpg"])

    def test_bundle_false_keeps_the_source_alone_and_referenced_adds_the_images(self):
        document = self.scheme_report()
        pdfmd.BUNDLE_CLI = "off"
        self.assertEqual({name for name in self.attach(document) if name.startswith("files/")}, set())
        pdfmd.BUNDLE_CLI = None
        document.write_text(document.read_text(encoding="utf-8").replace("title: T", "title: T\npdfmd-options:\n  bundle: false"),
                            encoding="utf-8")
        self.assertEqual({name for name in self.attach(document) if name.startswith("files/")}, set())
        pdfmd.BUNDLE_CLI = "referenced"
        self.assertIn("files/tlc/p.jpg", self.attach(document))

    def test_restore_counts_the_files_by_folder_and_verbose_lists_each(self):
        document = self.scheme_report()
        self.attach(document)
        pdf = document.with_suffix(".pdf")
        compact = io.StringIO()
        with contextlib.redirect_stdout(compact):
            pdfmd.restore_from_pdf(pdf, self.root / "c")
        text = compact.getvalue()
        self.assertRegex(text, r"RESTORED  3 files into .*\(r\.md, ir/ 1, schemes/ 1\)")
        self.assertNotIn("RESTORED  schemes/ester.tex", text)
        self.assertNotIn("FILE      ", text)
        listed = io.StringIO()
        pdfmd.VERBOSE_OUTPUT = True
        try:
            with contextlib.redirect_stdout(listed):
                pdfmd.restore_from_pdf(pdf, self.root / "v")
        finally:
            pdfmd.VERBOSE_OUTPUT = False
        self.assertIn("RESTORED  schemes/ester.tex", listed.getvalue())
        self.assertIn("FILE      ir/a.csv", listed.getvalue())
        shown = io.StringIO()                                # --list is a listing: every file, nothing written
        with contextlib.redirect_stdout(shown):
            pdfmd.restore_from_pdf(pdf, self.root / "l", list_only=True)
        self.assertIn("FILE      schemes/ester.tex", shown.getvalue())
        self.assertFalse((self.root / "l").exists())

    def test_a_markdown_output_keeps_the_files_its_text_reads_as_a_pdf_does(self):
        document = self.scheme_report()                                    # v3.33.64: was none for a Markdown output
        self.assertEqual(pdfmd.attached_bundle_mode(document, [], False), "sources")
        self.assertEqual(pdfmd.attached_bundle_mode(document, [], True), "sources")

    def test_a_picture_that_comes_back_under_a_new_name_is_renamed_in_the_stored_tex(self):
        text = "\\includegraphics[width=3cm]{schemes/a.svg} \\includegraphics{b.gif} \\includegraphics{other.png}\n"
        renamed = {"schemes/a.svg": "schemes/a.pdf", "b.gif": "b.png"}
        out = pdfmd.rewrite_tex_image_paths(text, renamed, "")
        self.assertEqual(out, "\\includegraphics[width=3cm]{schemes/a.pdf} \\includegraphics{b.png} \\includegraphics{other.png}\n")
        # a path written relative to the .tex file's own folder
        self.assertEqual(pdfmd.rewrite_tex_image_paths("\\includegraphics{a.svg}", renamed, "schemes"),
                         "\\includegraphics{a.pdf}")

    def test_report_chapters_keep_their_front_matter_and_places(self):
        (self.root / "ch").mkdir()
        first, second = self.root / "ch" / "one.md", self.root / "ch" / "two.md"
        first.write_text("---\ntitle: Book\nchapter: 1\n---\n\n# One <!-- n -->\n\nText.\n", encoding="utf-8")
        second.write_text("---\nchapter: 2\n---\n\n# Two\n\nMore.\n", encoding="utf-8")
        attached = self.attach(first, parts=[second], report=True, base=self.root)
        manifest = json.loads(attached["pdfmd-manifest.json"])
        self.assertEqual(manifest["mode"], "report")
        self.assertEqual([chunk["path"] for chunk in manifest["chunks"]], ["ch/one.md", "ch/two.md"])
        out = self.root / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.restore_from_pdf(self.root / "ch" / "one.pdf", out)
        self.assertIn("chapter: 1", (out / "ch" / "one.md").read_text(encoding="utf-8"))
        self.assertNotIn("<!--", (out / "ch" / "one.md").read_text(encoding="utf-8"))
        self.assertEqual((out / "ch" / "two.md").read_text(encoding="utf-8"),
                         "---\nchapter: 2\n---\n\n# Two\n\nMore.\n")

    @unittest.skipIf(not pdfmd.which("kpsewhich"), "kpsewhich not installed")
    def test_the_users_own_tex_tree_is_recorded_and_stored_on_request(self):
        tree = self.root / "texmf"
        (tree / "tex" / "latex" / "mystyle").mkdir(parents=True)
        (tree / "tex" / "latex" / "mystyle" / "mystyle.sty").write_text(
            "\\ProvidesPackage{mystyle}[2026/01/01 v1.2 My style]\n\\input{mylib}\n", encoding="utf-8")
        (tree / "tex" / "latex" / "mystyle" / "mylib.tex").write_text("\\def\\x{1}\n", encoding="utf-8")
        work = self.root / "work"
        work.mkdir()
        (work / "preamble.tex").write_text("\\usepackage{mystyle}\n\\input{mylib}\n", encoding="utf-8")
        document = work / "r.md"
        document.write_text("---\ntitle: T\n---\n\nHi.\n", encoding="utf-8")
        old = {name: pdfmd.os.environ.get(name) for name in ("TEXMFHOME", "TEXINPUTS")}
        pdfmd.os.environ.update(tex_tree_env(tree))
        pdfmd.find_in_tex_tree.cache_clear()
        pdfmd.tex_distribution_roots.cache_clear()
        try:
            pdfmd.BUNDLE_CLI = "referenced"
            plain = self.attach(document, preamble=[work / "preamble.tex"])
            manifest = json.loads(plain["pdfmd-manifest.json"])
            needs = {item["name"]: item for item in manifest["requirements"]["tex"]}
            self.assertEqual(needs["mystyle.sty"]["version"], "2026/01/01 v1.2 My style")
            self.assertFalse(needs["mystyle.sty"]["stored"])
            self.assertTrue(needs["mylib.tex"]["stored"])             # an \input is data: stored with a bundle
            self.assertIn("files/mylib.tex", stored_files(plain))
            self.assertNotIn("files/mystyle.sty", plain)
            saved = pdfmd.BUNDLE_PACKAGES_CLI
            pdfmd.BUNDLE_PACKAGES_CLI = True
            try:
                full = self.attach(document, preamble=[work / "preamble.tex"])
            finally:
                pdfmd.BUNDLE_PACKAGES_CLI = saved
            self.assertIn("files/mystyle.sty", full)
        finally:
            for name, value in old.items():
                if value is None:
                    pdfmd.os.environ.pop(name, None)
                else:
                    pdfmd.os.environ[name] = value
            pdfmd.find_in_tex_tree.cache_clear()
            pdfmd.tex_distribution_roots.cache_clear()


def png_rows(data: bytes) -> tuple[tuple[int, int, int, int], bytes]:
    """(width, height, depth, colour type) and the unfiltered scanlines of a PNG made by encode_png."""
    import struct
    import zlib
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    position, header, idat = 8, None, b""
    while position < len(data):
        length = struct.unpack(">I", data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        body = data[position + 8:position + 8 + length]
        assert zlib.crc32(kind + body) & 0xFFFFFFFF == struct.unpack(">I", data[position + 8 + length:position + 12 + length])[0]
        if kind == b"IHDR":
            header = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
        position += 12 + length
    raw = zlib.decompress(idat)
    stride = len(raw) // header[1]
    return header, b"".join(raw[line * stride + 1:(line + 1) * stride] for line in range(header[1]))


MINI_JPEG = b"\xff\xd8\xff\xc0\x00\x0b\x08\x00\x02\x00\x03\x01\x01\x11\x00\xff\xd9"      # a 3x2 SOF0 header, enough to size


@unittest.skipIf(pypdf is None, "pypdf not installed")
class PicturesFromThePdf(unittest.TestCase):
    """The pictures a plain attach does not store come out of the PDF itself (v3.22.6)."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)

    def pdf_with(self, name: str, pictures: list) -> Path:
        from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject,
                                   NumberObject)
        writer = pypdf.PdfWriter()
        page = writer.add_blank_page(width=200, height=200)
        xobjects = DictionaryObject()
        for index, picture in enumerate(pictures):
            stream = DecodedStreamObject()
            stream.set_data(picture["data"])
            stream[NameObject("/Type")] = NameObject("/XObject")
            if picture["kind"] == "form":
                stream[NameObject("/Subtype")] = NameObject("/Form")
                stream[NameObject("/BBox")] = ArrayObject(FloatObject(value) for value in picture["bbox"])
            else:
                stream[NameObject("/Subtype")] = NameObject("/Image")
                stream[NameObject("/Width")] = NumberObject(picture["width"])
                stream[NameObject("/Height")] = NumberObject(picture["height"])
                stream[NameObject("/BitsPerComponent")] = NumberObject(8)
                stream[NameObject("/ColorSpace")] = NameObject(picture.get("space", "/DeviceRGB"))
                if picture.get("filter"):
                    stream[NameObject("/Filter")] = NameObject(picture["filter"])
            xobjects[NameObject(f"/Im{index}")] = writer._add_object(stream)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): xobjects})
        path = self.root / name
        with path.open("wb") as handle:
            writer.write(handle)
        return path

    def test_png_encoder_writes_what_it_was_given(self):
        rows = bytes(range(12))                           # 2x2 RGB
        header, back = png_rows(pdfmd.encode_png(2, 2, 8, 2, rows))
        self.assertEqual(header, (2, 2, 8, 2))
        self.assertEqual(back, rows)

    def test_picture_sizes(self):
        (self.root / "a.png").write_bytes(pdfmd.encode_png(3, 2, 8, 2, bytes(18)))
        (self.root / "b.jpg").write_bytes(MINI_JPEG)
        (self.root / "c.svg").write_text('<svg width="100mm" height="2in" viewBox="0 0 1 1"></svg>', encoding="utf-8")
        (self.root / "d.svg").write_text('<svg viewBox="0 0 40 20"></svg>', encoding="utf-8")
        size = pdfmd.file_picture_size
        self.assertEqual(size(self.root / "a.png"), ("raster", 3, 2))
        self.assertEqual(size(self.root / "b.jpg"), ("raster", 3, 2))
        kind, width, height = size(self.root / "c.svg")
        self.assertEqual(kind, "vector")
        self.assertAlmostEqual(width, 283.46, places=1)
        self.assertAlmostEqual(height, 144.0, places=1)
        self.assertEqual(size(self.root / "d.svg"), ("vector", 30.0, 15.0))
        self.assertIsNone(size(self.root / "missing.png"))

    def test_attach_then_restore_gives_pictures_back_without_a_bundle(self):
        import zlib
        (self.root / "fig").mkdir()
        pixels = bytes((7 * index) % 256 for index in range(4 * 3 * 3))        # 4x3 RGB
        (self.root / "fig" / "p.png").write_bytes(pdfmd.encode_png(4, 3, 8, 2, pixels))
        (self.root / "fig" / "j.jpg").write_bytes(MINI_JPEG)
        (self.root / "fig" / "v.svg").write_text('<svg width="100" height="60"></svg>', encoding="utf-8")
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n![a](fig/p.png) ![b](fig/j.jpg) ![c](fig/v.svg)\n", encoding="utf-8")
        pdf = self.pdf_with("r.pdf", [
            {"kind": "image", "width": 4, "height": 3, "data": zlib.compress(pixels), "filter": "/FlateDecode"},
            {"kind": "image", "width": 3, "height": 2, "data": MINI_JPEG, "filter": "/DCTDecode"},
            {"kind": "form", "bbox": [0, 0, 75, 45], "data": b"0 0 1 rg 0 0 75 45 re f"}])
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
        manifest = json.loads(pypdf.PdfReader(pdf).attachments["pdfmd-manifest.json"][0])
        self.assertTrue(all(image.get("pdf") for image in manifest["images"]), manifest["images"])
        out = self.root / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pdfmd.restore_from_pdf(pdf, out), 0)
        self.assertEqual(png_rows((out / "fig" / "p.png").read_bytes()), ((4, 3, 8, 2), pixels))
        self.assertEqual((out / "fig" / "j.jpg").read_bytes(), MINI_JPEG)                  # byte for byte
        figure = pypdf.PdfReader(out / "fig" / "v.pdf")
        self.assertEqual((float(figure.pages[0].mediabox.width), float(figure.pages[0].mediabox.height)), (75.0, 45.0))
        self.assertFalse((out / "fig" / "v.svg").exists())
        self.assertIn("![c](fig/v.pdf)", (out / "r.md").read_text(encoding="utf-8"))      # the Markdown follows

    def test_a_picture_named_without_its_extension_is_found(self):
        from pdfmd_attach import referenced_images
        for name in ("pic.PNG", "ref.jpg", "plain", "plain.png", "two.pdf", "two.png", "notes.txt", "in.png", "sub.png"):
            (self.root / name).write_bytes(b"x")
        (self.root / "in").mkdir()
        (self.root / "sub").mkdir()
        text = ("![a](pic) ![b][r] ![c](plain) ![d](two) ![e](notes) ![f](in) ![g](gone) ![j](sub/) ![h](gone.png) ![i](./pic)\n\n"
                "[r]: ref\n")
        found = [path.name for path in referenced_images(text, self.root)]
        self.assertEqual(found, ["pic.PNG", "ref.jpg", "plain", "two.pdf", "two.png", "in.png"])
        refused = referenced_images("![b][r]\n\n[r]: ref\n", self.root, allow_reference=lambda path: path.suffix == "")
        self.assertEqual(refused, [], "each picture found is asked for, not only the name")

    def test_a_picture_named_without_its_extension_comes_back(self):
        import zlib
        pixels = bytes((7 * index) % 256 for index in range(4 * 3 * 3))        # 4x3 RGB
        (self.root / "p.png").write_bytes(pdfmd.encode_png(4, 3, 8, 2, pixels))
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n![a](p)\n", encoding="utf-8")
        pdf = self.pdf_with("r.pdf", [{"kind": "image", "width": 4, "height": 3, "data": zlib.compress(pixels), "filter": "/FlateDecode"}])
        out = self.root / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
            self.assertEqual(pdfmd.restore_from_pdf(pdf, out), 0)
        self.assertEqual(png_rows((out / "p.png").read_bytes()), ((4, 3, 8, 2), pixels))
        self.assertIn("![a](p)", (out / "r.md").read_text(encoding="utf-8"))

    def test_reference_style_picture_is_recorded_and_its_definition_is_restored(self):
        logo = self.root / "logo.svg"
        logo.write_text('<svg width="100" height="60"></svg>', encoding="utf-8")
        document = self.root / "r.md"
        text = ("---\r\npdfmd-options: {bundle: false}\r\n---\r\n\r\n"
                "> > ![Logo][label]\r\n\r\n[label]: <logo.svg> \"An image\"\r\n\r\n"
                "`![Example][unused]`\r\n\r\n[unused]: unused.svg\r\n")
        document.write_bytes(text.encode("utf-8"))
        (self.root / "unused.svg").write_bytes(logo.read_bytes())
        pdf = self.pdf_with("r.pdf", [{"kind": "form", "bbox": [0, 0, 75, 45], "data": b"0 0 1 rg 0 0 75 45 re f"}])
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
        manifest = json.loads(pdfmd.read_pdf_attachments(pdf)[pdfmd.ATTACH_MANIFEST])
        self.assertEqual([picture["path"] for picture in manifest["images"]], ["logo.svg"])
        out = self.root / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pdfmd.restore_from_pdf(pdf, out), 0)
        self.assertTrue((out / "logo.pdf").is_file())
        restored = (out / "r.md").read_text(encoding="utf-8")
        self.assertIn('[label]: <logo.pdf> "An image"', restored)
        self.assertIn("[unused]: unused.svg", restored)

    def test_restore_rewrites_a_part_relative_image_definition(self):
        document = self.root / "report.md"
        document.write_text("---\npdfmd-options: {parts: auto, bundle: false}\n---\n", encoding="utf-8")
        part = self.root / "parts" / "chapter.md"
        part.parent.mkdir()
        part.write_bytes(
            b'# Chapter\r\n\r\n> > ![Logo][mark]\r\n\r\n[mark]: <logo.svg> "The logo"\r\n')
        part.with_name("logo.svg").write_text('<svg width="100" height="60"></svg>', encoding="utf-8")
        pdf = self.pdf_with("report.pdf", [
            {"kind": "form", "bbox": [0, 0, 75, 45], "data": b"0 0 1 rg 0 0 75 45 re f"}])
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [part], [], [], None, False)
        manifest = json.loads(pdfmd.read_pdf_attachments(pdf)[pdfmd.ATTACH_MANIFEST])
        self.assertEqual([picture["path"] for picture in manifest["images"]], ["parts/logo.svg"])
        from pdfmd_restore import extract_pdf_images

        def extract_with_root_logo(*args):
            pictures, renamed, failed = extract_pdf_images(*args)
            self.assertEqual(renamed["parts/logo.svg"], "parts/logo.pdf")
            pictures["root-logo.pdf"] = pictures["parts/logo.pdf"]
            return pictures, {"logo.svg": "root-logo.pdf", **renamed}, failed

        for collision in (False, True):
            with self.subTest(collision=collision):
                out = self.root / f"out-{collision}"
                extract = extract_with_root_logo if collision else extract_pdf_images
                with contextlib.redirect_stdout(io.StringIO()), \
                        patch("pdfmd_restore.extract_pdf_images", side_effect=extract):
                    self.assertEqual(pdfmd.restore_from_pdf(pdf, out), 0)
                self.assertTrue((out / "parts" / "logo.pdf").is_file())
                self.assertEqual((out / "root-logo.pdf").is_file(), collision)
                self.assertIn('[mark]: <logo.pdf> "The logo"',
                              (out / "parts" / "chapter.md").read_text(encoding="utf-8"))

    def test_restore_recovers_an_image_and_redirects_the_private_record(self):
        pixels = bytes(range(12))
        image = self.root / "pic.png"
        image.write_bytes(pdfmd.encode_png(2, 2, 8, 2, pixels))
        document = self.root / "draft.md"
        document.write_text("![sample](pic.png)\n", encoding="utf-8")
        settings = self.root / ".pdfmd"
        settings.mkdir()
        (settings / "config.yaml").write_text(
            "options: {excerpts: ../notes.json, attach-source: private}\n", encoding="utf-8")
        record = b'{"pdfmd-excerpts": 1, "excerpts": [], "next-id": 1, "sources": {}}\n'
        (self.root / "notes.json").write_bytes(record)
        pdf = self.pdf_with("draft.pdf", [{"kind": "image", "width": 2, "height": 2, "data": pixels}])
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
        attachments = pdfmd.read_pdf_attachments(pdf)
        manifest = json.loads(attachments[pdfmd.ATTACH_MANIFEST])
        self.assertEqual(manifest["private_excerpts"]["redirect"], "folder")
        self.assertTrue(manifest["images"][0].get("pdf"))
        for existing in (False, True):
            with self.subTest(existing=existing):
                out = self.root / ("existing" if existing else "restored")
                config_path = out / ".pdfmd/config.yaml"
                old_config = b"# existing shared settings\noptions: {excerpts: ../older.json}\n"
                if existing:
                    config_path.parent.mkdir(parents=True)
                    config_path.write_bytes(old_config)
                    (out / "older.json").write_bytes(b"older record")
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--restore", str(pdf), "-o", str(out)],
                                      cwd=self.root, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual((out / "excerpts.json").read_bytes(), record)
                self.assertEqual(png_rows((out / "pic.png").read_bytes()), ((2, 2, 8, 2), pixels))
                if existing:
                    self.assertEqual(config_path.read_bytes(), old_config)
                    self.assertEqual((out / "older.json").read_bytes(), b"older record")
                    front = pdfmd.front_matter_dict((out / "draft.md").read_text(encoding="utf-8"))
                    self.assertEqual(front.get("pdfmd-options", {}).get("excerpts"), "excerpts.json")
                else:
                    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
                    self.assertEqual(config["options"]["excerpts"], "../excerpts.json")

    def test_extraction_reserves_original_stored_and_new_names(self):
        import pdfmd_pdfimages
        pdf = self.pdf_with("forms.pdf", [
            {"kind": "form", "bbox": [0, 0, width, 10], "data": f"0 0 {width} 10 re f".encode()}
            for width in (10, 20, 30)])
        pictures = pdfmd_pdfimages.pdf_pictures(pypdf.PdfReader(pdf))
        records = [{"path": name, "pdf": {key: picture[key] for key in ("kind", "sha256", "width", "height")}}
                   for name, picture in zip(("figure.svg", "figure.pdf", "figure.eps"), pictures)]
        records.append({"path": "figure-1.pdf"})
        for ordered in (records, list(reversed(records))):
            out, renamed, failed = pdfmd.extract_pdf_images(pdf, ordered, {"figure-2.pdf"})
            self.assertEqual(failed, [])
            self.assertEqual(len(out), 3)
            self.assertEqual(set(renamed), {"figure.svg", "figure.eps"})
            self.assertEqual(set(out), {"figure.pdf", "figure-3.pdf", "figure-4.pdf"})
            for original, width in (("figure.svg", 10), ("figure.pdf", 20), ("figure.eps", 30)):
                reader = pypdf.PdfReader(io.BytesIO(out[renamed.get(original, original)]))
                self.assertEqual(float(reader.pages[0].mediabox.width), width)

    def test_restore_pipeline_keeps_colliding_vector_images_and_references(self):
        (self.root / "figure.svg").write_text('<svg width="100" height="60"></svg>', encoding="utf-8")
        blank_pdf(self.root / "figure.pdf")
        blank_pdf(self.root / "figure-1.pdf")
        document = self.root / "r.md"
        document.write_text("# Figures\n\n![one](figure.svg) ![two](figure.pdf) ![reserved](figure-1.pdf)\n", encoding="utf-8")
        pdf = self.pdf_with("r.pdf", [
            {"kind": "form", "bbox": [0, 0, 75, 45], "data": b"0 0 75 45 re f"},
            {"kind": "form", "bbox": [0, 0, 200, 200], "data": b"0 0 200 200 re f"}])
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
        out = self.root / "out"
        env = dict(os.environ, PDFMD_CONFIG="", PDFMD_NO_PROMPT="1")
        for key in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
            env[key] = str(self.root / key)
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--restore", str(pdf), "-o", str(out)],
                              cwd=self.root, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (out / "r.md").read_text(encoding="utf-8")
        self.assertIn("![one](figure-2.pdf)", text)
        self.assertIn("![two](figure.pdf)", text)
        self.assertEqual(float(pypdf.PdfReader(out / "figure-2.pdf").pages[0].mediabox.width), 75)
        self.assertEqual(float(pypdf.PdfReader(out / "figure.pdf").pages[0].mediabox.width), 200)

    def test_a_bundle_stores_the_files_and_extracts_nothing(self):
        (self.root / "p.png").write_bytes(pdfmd.encode_png(1, 1, 8, 2, b"\x01\x02\x03"))
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n![a](p.png)\n", encoding="utf-8")
        import zlib
        pdf = self.pdf_with("r.pdf", [{"kind": "image", "width": 1, "height": 1, "data": zlib.compress(b"\x01\x02\x03"),
                                        "filter": "/FlateDecode"}])
        saved = pdfmd.BUNDLE_CLI
        pdfmd.BUNDLE_CLI = "referenced"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
        finally:
            pdfmd.BUNDLE_CLI = saved
        manifest = json.loads(pypdf.PdfReader(pdf).attachments["pdfmd-manifest.json"][0])
        self.assertNotIn("pdf", manifest["images"][0])
        self.assertIn("files/p.png", pypdf.PdfReader(pdf).attachments)

    def test_a_picture_that_is_not_in_the_pdf_is_only_recorded(self):
        (self.root / "gone.png").write_bytes(pdfmd.encode_png(5, 5, 8, 2, bytes(75)))
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n![a](gone.png)\n", encoding="utf-8")
        pdf = blank_pdf(self.root / "r.pdf")
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [], None, False)
        out = self.root / "out"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            pdfmd.restore_from_pdf(pdf, out)
        self.assertIn("1 not in the PDF", buffer.getvalue())
        self.assertIn("gone.png", buffer.getvalue())
        self.assertFalse((out / "gone.png").exists())
        listed = io.StringIO()                              # --verbose: one line a picture, as before
        pdfmd.VERBOSE_OUTPUT = True
        try:
            with contextlib.redirect_stdout(listed):
                pdfmd.restore_from_pdf(pdf, self.root / "out2")
        finally:
            pdfmd.VERBOSE_OUTPUT = False
        self.assertIn("recorded, not in the PDF", listed.getvalue())

    def test_rewrite_image_paths(self):
        text = "![a](x/v.svg) ![b](<x/v.svg> \"t\") <img src=\"x/v.svg\"> [link](x/v.svg) ![c](x/other.svg)\n"
        self.assertEqual(pdfmd.rewrite_image_paths(text, {"x/v.svg": "x/v.pdf"}),
                         "![a](x/v.pdf) ![b](<x/v.pdf> \"t\") <img src=\"x/v.pdf\"> [link](x/v.svg) ![c](x/other.svg)\n")


@unittest.skipIf(pypdf is None, "pypdf not installed")
class RawLatexPictures(unittest.TestCase):
    """Pictures included by raw LaTeX (a raw block, or the preamble) are recorded and restored too."""
    setUp = PicturesFromThePdf.setUp
    pdf_with = PicturesFromThePdf.pdf_with

    def test_includegraphics_in_a_raw_block_and_the_preamble(self):
        import zlib
        (self.root / "fig").mkdir()
        pixels = bytes((5 * index) % 256 for index in range(2 * 2 * 3))
        (self.root / "fig" / "p.png").write_bytes(pdfmd.encode_png(2, 2, 8, 2, pixels))
        (self.root / "logo.png").write_bytes(pdfmd.encode_png(3, 1, 8, 2, bytes(9)))
        (self.root / "preamble.tex").write_text("% logo\n\\newcommand{\\logo}{\\includegraphics{logo}}\n", encoding="utf-8")
        document = self.root / "r.md"
        document.write_text("---\ntitle: T\n---\n\n```{=latex}\n\\includegraphics[width=2cm]{fig/p}\n```\n",
                            encoding="utf-8")
        pdf = self.pdf_with("r.pdf", [
            {"kind": "image", "width": 2, "height": 2, "data": zlib.compress(pixels), "filter": "/FlateDecode"},
            {"kind": "image", "width": 3, "height": 1, "data": zlib.compress(bytes(9)), "filter": "/FlateDecode"}])
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(document, pdf, [], [], [self.root / "preamble.tex"], None, False)
        manifest = json.loads(pypdf.PdfReader(pdf).attachments["pdfmd-manifest.json"][0])
        self.assertEqual({image["path"] for image in manifest["images"]}, {"fig/p.png", "logo.png"})
        out = self.root / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.restore_from_pdf(pdf, out)
        self.assertEqual(png_rows((out / "fig" / "p.png").read_bytes()), ((2, 2, 8, 2), pixels))
        self.assertTrue((out / "logo.png").is_file())


@unittest.skipUnless(pypdf, "needs pypdf")
class HiddenSource(unittest.TestCase):
    BODY = ("::: hide\nSecretblock\n\n`x = 42`{=}\n:::\n\n[Secretspan]{.hide}\n\n"
            "::: {.calc .hide}\ny = 3\n:::\n\nValue `x`{=}.\n")

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pdfmd-hidden-source-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.document = self.root / "doc.md"
        self.saved = {name: getattr(pdfmd, name) for name in
                      ("SHOW_HIDDEN_CLI", "STRIP_COMMENTS_CLI", "STRIP_KINDS_CLI", "KEEP_KINDS_CLI", "BUNDLE_CLI")}
        self.addCleanup(self.restore_flags)
        pdfmd.SHOW_HIDDEN_CLI = pdfmd.STRIP_COMMENTS_CLI = None
        pdfmd.STRIP_KINDS_CLI = pdfmd.KEEP_KINDS_CLI = frozenset()

    def restore_flags(self):
        for name, value in self.saved.items():
            setattr(pdfmd, name, value)

    def attach(self, options="", body=None):
        self.document.write_text("---\ntitle: T\n" + options + "---\n\n" + (self.BODY if body is None else body), encoding="utf-8")
        pdf = blank_pdf(self.root / "out.pdf")
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            pdfmd.attach_source_after_success(self.document, pdf, [], [], [], None, False)
        data = pdfmd.read_pdf_attachments(pdf)
        return data[pdfmd.ATTACH_SOURCE].decode(), json.loads(data[pdfmd.ATTACH_MANIFEST]), said.getvalue()

    def test_hidden_content_in_an_attachment_warns_once_and_names_the_stripper(self):
        text, _, said = self.attach()
        self.assertIn("Secretblock", text)
        self.assertEqual(said.count("WARN  hidden:"), 1, said)
        self.assertIn("attached source", said)
        self.assertIn("--strip-comments-in hidden", said)

    def test_named_hidden_is_stripped_and_manifest_and_restore_agree(self):
        for value in ("[markdown, hidden]", "{hidden: true}"):
            with self.subTest(value=value):
                text, manifest, said = self.attach("pdfmd-options:\n  strip-comments: " + value + "\n")
                self.assertNotIn("Secret", text)
                self.assertIn("y = 3", text)
                self.assertIn("hidden", manifest["comments_stripped"])
                self.assertNotIn("WARN  hidden:", said)
                out = self.root / ("restored-list" if value.startswith("[") else "restored-map")
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--restore", str(self.root / "out.pdf"),
                                       "-o", str(out)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("Secret", (out / "doc.md").read_text(encoding="utf-8"))

    def test_named_hidden_strips_divs_with_trailing_opening_fences(self):
        pdfmd.STRIP_KINDS_CLI = pdfmd.comment_kind_set("hidden")
        body = ("::: hide :::\n\nSecretones\n\n:::\n\n"
                ":::: {.hide}::\n\n::: note :::\n\nSecrettwos\n\n:::\n\n::::\n\n"
                "::: {.calc .hide} :::\n\nz = 3\n\n:::\n\n"
                "::: hide:::\n\nDifferentclass\n\n:::\n\nVisible.\n")
        text, manifest, _ = self.attach(body=body)
        self.assertNotIn("Secret", text)
        for kept in ("z = 3", "Differentclass", "Visible."):
            self.assertIn(kept, text)
        self.assertIn("hidden", manifest["comments_stripped"])

    def test_true_keeps_hidden_and_show_hidden_suppresses_the_warning(self):
        text, manifest, said = self.attach("pdfmd-options: {strip-comments: true}\n")
        self.assertIn("Secret", text)
        self.assertNotIn("hidden", manifest["comments_stripped"])
        self.assertEqual(said.count("WARN  hidden:"), 1)
        _, _, said = self.attach("pdfmd-options: {show-hidden: true}\n")
        self.assertNotIn("WARN  hidden:", said)
        pdfmd.SHOW_HIDDEN_CLI = True
        _, _, said = self.attach()
        self.assertNotIn("WARN  hidden:", said)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_stripped_definitions_used_outside_produce_one_note(self):
        _, _, said = self.attach("pdfmd-options: {strip-comments: [hidden]}\n")
        self.assertEqual(said.count("NOTE  hidden:"), 1, said)
        self.assertIn("x", said)
        self.assertIn("restored source will not define", said)
        _, _, unused = self.attach("pdfmd-options: {strip-comments: [hidden]}\n", self.BODY.replace("Value `x`{=}", "Value"))
        self.assertNotIn("NOTE  hidden:", unused)

    def test_cli_strip_and_keep_override_the_document(self):
        pdfmd.STRIP_KINDS_CLI = pdfmd.comment_kind_set("hidden")
        text, _, _ = self.attach("pdfmd-options: {strip-comments: true}\n")
        self.assertNotIn("Secret", text)
        pdfmd.STRIP_KINDS_CLI = frozenset()
        pdfmd.KEEP_KINDS_CLI = pdfmd.comment_kind_set("hidden")
        text, _, _ = self.attach("pdfmd-options: {strip-comments: [hidden]}\n")
        self.assertIn("Secret", text)

    def test_silent_calc_alone_never_warns(self):
        _, _, said = self.attach(body="::: {.calc .hide}\nx = 42\n:::\n\nValue `x`{=}.\n")
        self.assertNotIn("WARN  hidden:", said)

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is not installed")
    def test_hidden_kind_through_assembly_cli_metadata_and_config(self):
        for setting in ("cli", "metadata", "config"):
            with self.subTest(setting=setting):
                case = self.root / setting
                case.mkdir()
                document = case / "doc.md"
                document.write_text("---\ntitle: T\n---\n\n" + self.BODY, encoding="utf-8")
                output = case / "assembled.md"
                extra, environment = [], {**os.environ}
                if setting == "cli":
                    extra = ["--strip-comments-in", "hidden"]
                elif setting == "metadata":
                    meta = case / "chosen.yaml"
                    meta.write_text("pdfmd-options: {strip-comments: [hidden]}\n", encoding="utf-8")
                    extra = ["--metadata-file", str(meta)]
                else:
                    config = self.root / "settings" / "config.yaml"
                    config.parent.mkdir()
                    config.write_text("options: {strip-comments: [hidden]}\n", encoding="utf-8")
                    environment["PDFMD_CONFIG"] = str(config)
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), str(document),
                                       "--assemble-only", "--no-backup", "-o", str(output), *extra],
                                      capture_output=True, text=True, encoding="utf-8", env=environment)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("Secret", output.read_text(encoding="utf-8"))
                self.assertIn("y = 3", output.read_text(encoding="utf-8"))

    def test_bundled_markdown_also_loses_hidden_content(self):
        pdfmd.BUNDLE_CLI = "all"
        (self.root / "extra.md").write_text("::: hide\nSecretbundle\n:::\n\nKeptbundle\n", encoding="utf-8")
        text, manifest, _ = self.attach("pdfmd-options: {strip-comments: [hidden]}\n")
        self.assertNotIn("Secret", text)
        self.assertTrue(any(item["path"] == "extra.md" for item in manifest.get("extras", [])))
        data = pdfmd.read_pdf_attachments(self.root / "out.pdf")
        self.assertFalse(any(b"Secretbundle" in value for value in data.values()))


    def test_plain_hidden_never_warns_or_strips_and_hide_is_a_kind_alias(self):
        body = "::: {.hidden}\n$$ \\def\\RR{{\\bf R}} $$\n:::\n\n[Ordinary]{.hidden}\n"
        for kind in ("hidden", "hide"):
            with self.subTest(kind=kind):
                text, _, said = self.attach(body=body)
                self.assertIn(body, text)
                self.assertNotIn("WARN  hidden:", said)
                text, manifest, said = self.attach("pdfmd-options: {strip-comments: [" + kind + "]}\n", body + self.BODY)
                self.assertIn(body, text)
                self.assertNotIn("Secret", text)
                self.assertIn("hidden", manifest["comments_stripped"])
                self.assertNotIn("WARN  hidden:", said)
        self.assertEqual(pdfmd.comment_kind_set("hide"), pdfmd.comment_kind_set("hidden"))
