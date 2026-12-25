"""An image named without its extension (`![Cap](pic)`, `pic.png` beside the document) is shown by every writer that shows pictures."""
from __future__ import annotations

import json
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
from test_cache_missing_images import PNG  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
import pdfmd  # noqa: E402,F401
from pdfmd_images.extension import filter_args  # noqa: E402


class Gate(unittest.TestCase):
    def test_a_document_without_an_image_gets_no_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.md"
            for text, wanted in (("Text (pic) and [a link](pic).\n", 0), ("![Cap](pic)\n", 2), ("![Cap][p]\n\n[p]: pic\n", 2),
                                 ("\\includegraphics{pic}\n", 2), ("![[pic]]\n", 2)):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(len(filter_args(path)), wanted, text)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Extension(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-extension-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        self.picture("pic.png")

    def picture(self, name):
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(PNG)

    def run_pdfmd(self, *arguments):
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_CACHE_HOME": str(self.root / "cache"),
               "XDG_DATA_HOME": str(self.root / "data"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *arguments], cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def build(self, text, target, *options):
        (self.work / "doc.md").write_text(text, encoding="utf-8")
        said = self.run_pdfmd("doc.md", "--to", target, "-o", f"out.{target}", "--no-stamp", "--no-backup", *options)
        return self.work / f"out.{target}", said

    def html(self, text, *options):
        return self.build(text, "html", *options)[0].read_text(encoding="utf-8")

    def test_every_writer_that_shows_pictures(self):
        self.assertIn('src="pic.png"', self.html("![Cap](pic)\n"))
        self.assertIn('image("pic.png"', self.build("![Cap](pic)\n", "typst")[0].read_text(encoding="utf-8"))
        self.assertIn("](pic.png)", self.build("![Cap](pic)\n", "gfm")[0].read_text(encoding="utf-8"))
        for target in ("docx", "epub"):
            path, said = self.build("![Cap](pic)\n", target)
            self.assertNotIn("Could not fetch", said)
            with zipfile.ZipFile(path) as package:
                self.assertTrue([name for name in package.namelist() if name.endswith(".png")], target)

    def test_a_source_that_latex_reads_or_a_markdown_copy_keeps_the_name(self):
        self.assertIn("{pic}", self.build("![Cap](pic)\n", "latex")[0].read_text(encoding="utf-8"))
        self.assertIn("(pic)", self.build("![Cap](pic)\n", "markdown")[0].read_text(encoding="utf-8"))

    def test_the_pdf_has_the_picture(self):
        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")
        for engine in ("pdflatex", "typst"):
            with self.subTest(engine=engine):
                if not shutil.which(engine):
                    self.skipTest(f"needs {engine}")
                (self.work / "doc.md").write_text("![Cap](pic)\n\n| a | b |\n|---|---|\n| ![Cell](pic) | b |\n", encoding="utf-8")
                said = self.run_pdfmd("doc.md", "-e", engine, "-o", "out.pdf", "--no-stamp", "--no-backup")
                self.assertNotIn("Could not fetch", said)
                self.assertTrue(pdfmd.pypdf.PdfReader(str(self.work / "out.pdf")).pages[0].images)

    def test_natural_variants(self):
        for name in ("figs/my pic.PNG", "fig.v2.png", "ref.jpeg"):
            self.picture(name)
        page = self.html("![a](figs/my%20pic)\n\n![b](fig.v2) and ![c][r]\n\n| t |\n|---|\n| ![d](./pic){width=2cm} |\n\n[r]: ref\n")
        for name in ("figs/my%20pic.PNG", "fig.v2.png", "ref.jpeg", "./pic.png"):
            self.assertIn(f'src="{name}"', page)

    def test_the_document_beside_a_metadata_folder(self):
        (self.work / "metadata").mkdir()
        (self.work / "metadata" / "metadata.yaml").write_text("lang: en\n", encoding="utf-8")
        self.assertNotIn("Could not fetch", self.build("![Cap](pic)\n", "docx")[1])

    def test_what_stays_as_written(self):
        self.picture("two.png")
        self.picture("two.jpg")
        self.picture("plain")
        self.picture("plain.png")
        (self.work / "notes.txt").write_text("x", encoding="utf-8")
        names = ("two", "plain", "gone", "notes", "gone.png", "https://example.org/pic", "pic#part", "pic?x=1", "pic.pdf")
        page = self.html("".join(f"![x]({name})\n\n" for name in names))
        for name in names:
            self.assertIn(f'src="{name}"', page)

    def test_the_live_view_shows_it_and_looks_only_inside_the_project(self):
        self.picture("../outside.png")
        (self.work / "doc.md").write_text("![Cap](pic)\n\n![Out](../outside)\n", encoding="utf-8")
        said = self.run_pdfmd("--api", "POST", "/api/render", json.dumps({"path": "doc.md", "text": (self.work / "doc.md").read_text(encoding="utf-8")}))
        self.assertIn("path=pic.png", said)
        self.assertNotIn("outside.png", said)


if __name__ == "__main__":
    unittest.main()
