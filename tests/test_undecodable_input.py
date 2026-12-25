"""An input that is not UTF-8 text ends in one plain message, never in a traceback (v3.35.123)."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402,F401  (binds the core that the package reads)
from pdfmd_run import undecodable  # noqa: E402

LATIN = "# Café\n\nText.\n".encode("latin-1")


def container(*names: str, mimetype: str | None = None) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        if mimetype:
            archive.writestr("mimetype", mimetype)
        for name in names:
            archive.writestr(name, "\N{SNOWMAN}" * 50)
    return data.getvalue() + b"\xff\xfe"                       # never UTF-8 by chance


class Undecodable(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)

    def write(self, name: str, data: bytes) -> str:
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        return name

    def run_pdfmd(self, *arguments: str, code: int = 1) -> str:
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], cwd=self.folder, capture_output=True,
                              encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"})
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stdout + done.stderr)
        self.stdout = done.stdout
        return done.stderr

    def said(self, name: str, data: bytes) -> str:
        path = self.folder / self.write(name, data)
        try:
            path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as error:
            return undecodable.message(error)
        self.fail("the file is UTF-8")

    def test_a_word_file_with_the_wrong_name(self):
        self.write("x.md", container("word/document.xml"))
        for arguments in ((), ("--from", "docx"), ("--check",), ("--doctor",)):
            with self.subTest(arguments=arguments):
                said = self.run_pdfmd("x.md", *arguments)
                self.assertIn("x.md is a Word file, not text.", said)
                self.assertIn("rename it to x.docx", said)

    def test_text_in_another_encoding_whatever_the_format(self):
        for name in ("a.md", "a b.txt", "a.html"):
            with self.subTest(name=name):
                said = self.run_pdfmd(self.write(name, b"Fine.\n\n" + LATIN), "--to", "html", "-o", "out.html")
                self.assertEqual(said.count(f"{name} is not UTF-8 text (line 3, byte 0xe9)"), 1, said)

    def test_the_file_is_named_when_it_is_not_the_first(self):
        self.write("ok.md", b"# Fine\n")
        self.write("bad.md", LATIN)
        self.write("other/meta.yaml", b"title: Caf\xe9\n")
        for arguments, name in ((("ok.md", "bad.md", "-b", "--to", "html"), "bad.md"),
                                (("ok.md", "bad.md", "-r", "-o", "all.html"), "bad.md"),
                                (("ok.md", "-y", "other/meta.yaml", "--to", "html"), "meta.yaml")):
            with self.subTest(arguments=arguments):
                self.assertIn(f"{name} is not UTF-8 text (line 1", self.run_pdfmd(*arguments))

    def test_the_record_has_an_id(self):
        for arguments in ((self.write("a.md", LATIN),), (self.write("a.txt", LATIN), "--to", "html"), ("a.md", "--check")):
            with self.subTest(arguments=arguments):
                said = self.run_pdfmd(*arguments, "--json", code=1)             # the exit status without --json
                self.assertEqual(said.count("is not UTF-8 text"), 1, said)
                record = json.loads(self.stdout)
                self.assertEqual((record["status"], record["exit_code"]), ("failed", 1))
                self.assertEqual((record["error"]["id"], record["error"]["fix"]), ("input-not-text", None))   # fix: a command only
                self.assertIn(f"{arguments[0]} is not UTF-8 text", record["error"]["message"])

    def test_each_kind_of_file(self):
        for data, what in ((container("ppt/presentation.xml"), "a PowerPoint file, not text. pdfmd goes by the extension: rename it to x.pptx"),
                           (container("xl/workbook.xml"), "an Excel file"),
                           (container("content.xml", mimetype="application/vnd.oasis.opendocument.text"), "to x.odt"),
                           (container("META-INF/container.xml", mimetype="application/epub+zip"), "to x.epub and run that."),
                           (container("a.txt"), "a ZIP archive"), (b"PK\x03\x04\xff\xfe", "a ZIP archive"),
                           (b"%PDF-1.7\n\xe2\xe3", "to x.pdf and run that."),
                           (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest", "an older Office file"),
                           ("# A".encode("utf-16"), "UTF-16 text")):
            with self.subTest(what=what):
                self.assertIn(what, self.said("x.md", data))

    def test_an_error_that_is_no_file_keeps_its_traceback(self):
        try:
            b"\xff".decode("utf-8")
        except UnicodeDecodeError as error:
            self.assertIsNone(undecodable.message(error))

    def test_utf_8_with_and_without_a_mark_still_builds(self):
        for name, data in (("a.md", "# Café 中\n".encode()), ("b.md", "\ufeff# Café\n".encode())):
            self.run_pdfmd(self.write(name, data), "-e", "inkmd", code=0)


if __name__ == "__main__":
    unittest.main()
