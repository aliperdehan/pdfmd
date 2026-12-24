"""v3.30.34: `pdfmd -` builds the Markdown on standard input like a file (`stdin.pdf`, `stdin.<ext>`, or `-o`)."""

from __future__ import annotations

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent


def run(directory: str, text: str, *arguments: str, bare: bool = True) -> subprocess.CompletedProcess:
    path = Path(directory) / "empty-bin"
    path.mkdir(exist_ok=True)
    environment = {**os.environ, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": directory, "APPDATA": directory}
    if bare:                                       # nothing but Python: the built-in renderer (no Pandoc, no TeX)
        environment.update(PATH=str(path), PDFMD_CALIBRE="")
    return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "-", *arguments], cwd=directory, env=environment,
                          input=text, capture_output=True, text=True, encoding="utf-8")


class Stdin(unittest.TestCase):
    def test_a_pipe_builds_stdin_pdf_and_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as directory:
            done = run(directory, "# Hi\n\nSome text.\n", "-e", "inkmd")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("stdin.md > stdin.pdf", done.stdout)
            self.assertTrue((Path(directory) / "stdin.pdf").read_bytes().startswith(b"%PDF-"))
            self.assertEqual(sorted(item.name for item in Path(directory).iterdir() if item.name.startswith(".")), [])

    def test_a_pipe_without_the_dash_is_not_read_and_the_error_names_the_dash(self):
        # decided 2026-10-27: plain `pdfmd` never reads standard input (a script's inherited pipe looks the same)
        with tempfile.TemporaryDirectory() as directory:
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py")], cwd=directory, input="# Hi\n", capture_output=True,
                                  text=True, encoding="utf-8", env={**os.environ, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": directory, "APPDATA": directory})
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("No Markdown files found", done.stderr)
            self.assertIn("`pdfmd -`", done.stderr)
            self.assertEqual(sorted(item.name for item in Path(directory).iterdir()), [])

    def test_o_names_the_result(self):
        with tempfile.TemporaryDirectory() as directory:
            done = run(directory, "# Hi\n", "-e", "inkmd", "-o", "named.pdf")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertTrue((Path(directory) / "named.pdf").is_file())
            self.assertFalse((Path(directory) / "stdin.pdf").exists())

    @unittest.skipUnless(shutil.which("gs") and importlib.util.find_spec("pypdf"),
                         "needs Ghostscript and pypdf")
    def test_default_output_list_uses_the_stdin_basename(self):
        source = "---\npdfmd-options: {default-output: [pdf, png]}\n---\n\nA page.\n"
        for flags, pdf, png in (((), "stdin.pdf", True),
                                (("-o", "named.pdf"), "named.pdf", False),
                                (("--to", "pdf"), "stdin.pdf", False)):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as directory:
                done = run(directory, source, "-e", "inkmd", "--no-stamp", *flags, bare=False)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertTrue((Path(directory) / pdf).is_file())
                self.assertEqual((Path(directory) / "stdin.png").is_file(), png)
                self.assertEqual(list(Path(directory).glob(".pdfmd-stdin-*")), [])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_unwritable_current_directory_keeps_scratch_source_until_build_finishes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cwd = root / "unwritable"
            cwd.mkdir(mode=0o555)
            if os.access(cwd, os.W_OK):
                self.skipTest("current user can write to the directory")
            environment = {**os.environ, "TMPDIR": directory, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                           "XDG_CONFIG_HOME": directory, "XDG_CACHE_HOME": directory, "XDG_DATA_HOME": directory}
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "-", "--to", "html", "-o",
                                   str(root / "out.html")], cwd=cwd, input="Scratch source\n", capture_output=True,
                                  text=True, encoding="utf-8", env=environment)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Scratch source", (root / "out.html").read_text(encoding="utf-8"))
            self.assertEqual(list(root.glob("pdfmd-stdin-*")), [])
            cwd.chmod(0o755)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    @unittest.skipUnless(shutil.which("gs") and importlib.util.find_spec("pypdf"),
                         "needs Ghostscript and pypdf")
    def test_mixed_writers_each_read_the_same_stdin(self):
        for formats, flags in (("html,png", ("-o", "out")), (" PNG , html , pdf ", ())):
            with self.subTest(formats=formats), tempfile.TemporaryDirectory() as directory:
                done = run(directory, "The same input.\n", "--to", formats, "-e", "inkmd", "--no-backup",
                           "--image-dpi", "72", *flags, bare=False)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                output = Path(directory) / ("out" if flags else "")
                self.assertIn("The same input.", (output / "stdin.html").read_text(encoding="utf-8"))
                self.assertTrue((output / "stdin.png").read_bytes().startswith(b"\x89PNG"))
                self.assertEqual((output / "stdin.pdf").is_file(), not flags)
                self.assertEqual(list(Path(directory).glob(".pdfmd-stdin-*")), [])

    def test_empty_input_is_refused_with_a_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            done = run(directory, "  \n", "-e", "inkmd")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("standard input was empty", done.stdout + done.stderr)
            self.assertFalse((Path(directory) / "stdin.pdf").exists())

    def test_input_that_is_not_text_is_refused_by_name(self):
        def archive(*names, mimetype=None):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as made:
                if mimetype:
                    made.writestr("mimetype", mimetype)
                for name in names:
                    made.writestr(name, "x")
            return data.getvalue()

        odt = "application/vnd.oasis.opendocument.text"
        cases = ((b"%PDF-1.7\n%\xbf\xf7\n", "a PDF", "pdfmd paper.pdf"), (b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n", "a PDF", "pdfmd paper.pdf"),
                 (archive("[Content_Types].xml", "word/document.xml"), "a Word file", "pdfmd paper.docx"),
                 (archive("[Content_Types].xml", "xl/workbook.xml"), "an Excel file", "pdfmd table.xlsx"),
                 (archive("ppt/presentation.xml"), "a PowerPoint file", "pdfmd slides.pptx"),
                 (archive("content.xml", mimetype=odt), "an OpenDocument text", "pdfmd paper.odt"),
                 (archive("a.xhtml", mimetype="application/epub+zip"), "an EPUB", "pdfmd book.epub"),
                 (archive("a.txt"), "a zip archive", "name the file"), (b"PK\x03\x04cut", "a zip archive", "name the file"),
                 (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest", "an old Office file", "pdfmd paper.doc"),
                 ("# Hi".encode("utf-16"), "UTF-16", "as UTF-8"), (b"# Caf\xe9\n", "byte 0xe9 at position 5", "as UTF-8"))
        with tempfile.TemporaryDirectory() as directory:
            environment = {**os.environ, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": directory, "APPDATA": directory}
            for data, kind, advice in cases:
                for options in ((), ("--view",)) if kind in ("a PDF", "UTF-16") else ((),):
                    with self.subTest(kind=kind, options=options):
                        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "-", *options], cwd=directory,
                                              env=environment, input=data, capture_output=True)
                        said = done.stderr.decode("utf-8")
                        self.assertEqual(done.returncode, 1, said)
                        self.assertIn("Standard input must be", said)
                        self.assertIn(kind, said)
                        self.assertIn(advice, said)
                        self.assertNotIn("codec", said)
                        self.assertNotIn("Traceback", said)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_text_with_a_mark_or_odd_characters_still_builds(self):
        with tempfile.TemporaryDirectory() as directory:
            for text in ("\ufeff# Caf\u00e9 \U0001f600\n", "% PDF notes\n\nText.\n", "PK and %PDF- in a line.\n",
                         "%PDF-1.4 is a header\n\nThe word obj, and 1 0 obj in a line.\n"):
                with self.subTest(text=text):
                    done = run(directory, text, "-e", "inkmd")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_failed_build_still_removes_the_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            done = run(directory, "# Hi\n", "-e", "no-such-engine")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(sorted(item.name for item in Path(directory).iterdir() if item.name.startswith(".pdfmd-stdin")), [])

    def test_the_markdown_of_a_folder_is_not_built_instead(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "other.md").write_text("# Other\n", encoding="utf-8")
            done = run(directory, "# From the pipe\n", "-e", "inkmd")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertTrue((Path(directory) / "stdin.pdf").is_file())
            self.assertFalse((Path(directory) / "other.pdf").exists())

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_to_html_writes_stdin_html_and_a_relative_picture_resolves(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "pic.png").write_bytes(bytes.fromhex(
                "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8ffff3f0005fe02fea7d6c0c40000000049454e44ae426082"))
            done = run(directory, "# Hi\n\n![p](pic.png)\n", "--to", "html", bare=False)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            html = (Path(directory) / "stdin.html").read_text(encoding="utf-8")
            self.assertIn("pic.png", html)
            self.assertNotIn("Could not fetch", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
