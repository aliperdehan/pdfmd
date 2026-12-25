"""Documents in a parts folder that are not `.md` files are named in one warning; everything else there stays quiet."""
from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402,F401
from pdfmd_parts import leftovers  # noqa: E402

ID = "a part is a Markdown (.md) file"


class Case(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-leftovers-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.report = self.write("report.md", "---\ntitle: T\npdfmd-options: {parts: auto}\n---\n")
        self.intro = self.write("parts/10-intro.md", "# Intro\n\nText.\n")

    def write(self, name, text="x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def left(self):
        parts = pdfmd.collect_parts(self.root / "parts")
        found = leftovers.passed_over(self.root / "parts", parts, [self.report])
        return [path.relative_to(self.root / "parts").as_posix() for path in found]


class Selection(Case):
    def test_document_formats_are_named(self):
        names = ["20-a.docx", "21-b.TEX", "22-c.odt", "23-d.html", "24-e.rst", "25-f.org", "26-g.ipynb", "27-h.pdf",
                 "28-i.markdown", "30-sub/j.rtf"]
        for name in names:
            self.write(f"parts/{name}")
        self.assertEqual(self.left(), names)

    def test_other_files_are_quiet(self):
        for name in ("plot.png", "plot.svg", "data.csv", "refs.bib", "x.json", "x.yaml", "notes.txt", ".hidden.docx",
                     "_draft.docx", "~$open.docx", "backup/old.docx", "_old/b.tex", "Makefile"):
            self.write(f"parts/{name}")
        self.assertEqual(self.left(), [])

    def test_outputs_of_a_part_or_the_document_are_quiet(self):
        for name in ("10-intro.pdf", "10-intro.tex", "10-Intro.assembled.html", "report.pdf", "report.intro.docx"):
            self.write(f"parts/{name}")
        self.write("parts/10-introduction.docx")
        self.assertEqual(self.left(), ["10-introduction.docx"])

    def test_files_that_a_part_uses_are_quiet(self):
        for name in ("plot.pdf", "my table.html", "rows.tex", "tikz/tree.tex", "plot2.pdf", "tree.tex.docx"):
            self.write(f"parts/{name}")
        self.intro.write_text("# Intro\n\n![P](parts/plot.pdf)\n\n[t](my%20table.html)\n\n\\input{parts/rows}\n\n"
                              "See Tree.tex.\n", encoding="utf-8")
        self.assertEqual(self.left(), ["plot2.pdf", "tree.tex.docx"])

    def test_files_that_an_input_file_uses_are_quiet(self):
        for name in ("used.pdf", "deep.tex", "deeper.pdf", "local.pdf", "idle.pdf", "commented.pdf", "listed.pdf"):
            self.write(f"parts/figs/{name}")
        self.write("tables/a.tex", "\\includegraphics{../parts/figs/used.pdf}\n\\input{parts/figs/deep}\n% \\input{tables/off}\n"
                                   "\\input{tables/a}\n\\input{gone}\n\\input{b.tex}")
        self.write("parts/figs/deep.tex", "\\includegraphics{deeper.pdf}")
        self.write("tables/b.tex", "\\includepdf{../parts/figs/local}")
        self.write("tables/off.tex", "\\includegraphics{commented.pdf}")
        self.write("tables/code.tex", "\\includegraphics{listed.pdf}")
        self.intro.write_text("# Intro\n\n\\input{tables/a}\n\n```\n\\input{tables/code}\n```\n", encoding="utf-8")
        self.assertEqual(self.left(), ["figs/commented.pdf", "figs/idle.pdf", "figs/listed.pdf"])

    def test_an_input_file_outside_the_project_is_not_opened(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        secret = Path(outside.name).resolve() / "secret.tex"
        secret.write_text("\\includegraphics{one.pdf}", encoding="utf-8")
        for name in ("one.pdf", "two.pdf"):
            self.write(f"parts/{name}")
        self.write("inside.tex", "\\includegraphics{two.pdf}")
        names = [os.path.relpath(secret, self.root.resolve()).replace(os.sep, "/"), secret.as_posix()]
        try:
            (self.root / "link.tex").symlink_to(secret)
            (self.root / "near.tex").symlink_to(self.root / "inside.tex")
            names.append("link")
        except OSError:                                                         # Windows without the right to make links
            self.write("near.tex", "\\input{inside}")
        opened, read_text = [], Path.read_text

        def noted(path, *args, **kwargs):
            opened.append(path.resolve())
            return read_text(path, *args, **kwargs)

        for name in names:
            with self.subTest(name=name), mock.patch.object(Path, "read_text", noted):
                self.intro.write_text(f"# Intro\n\n\\input{{{name}}}\n\n\\input{{near}}\n", encoding="utf-8")
                self.assertEqual(self.left(), ["one.pdf"])
                self.assertNotIn(secret, opened)

    def test_a_vault_is_the_boundary_of_an_input_file(self):
        (self.root / ".obsidian").mkdir()
        self.write("inside.tex", "\\includegraphics{two.pdf}")
        self.root /= "paper"
        self.report = self.write("report.md", "---\npdfmd-options: {parts: auto}\n---\n")
        self.write("parts/01.md", "\\input{../inside}\n")
        self.write("parts/two.pdf")
        self.assertEqual(self.left(), [])

    def test_a_name_that_no_file_can_have_stops_nothing(self):
        self.write("parts/left.rst")
        for name in ("x" * 300, "a\0b", "d/" * 2000 + "x", "/" + "y" * 300):
            for error in (None, OSError(63, "File name too long"), ValueError("embedded null byte")):
                with self.subTest(name=name[:9], error=error), contextlib.ExitStack() as stack:
                    self.intro.write_text(f"# Intro\n\n\\input{{{name}}}\n", encoding="utf-8")
                    if error is not None:                                      # as `Path.is_file()` raises on some versions
                        from pdfmd_tex import references

                        is_file = Path.is_file
                        stack.enter_context(mock.patch.object(references.Path, "is_file", lambda path, *rest, **options: (
                            self.fail_with(error) if name[:9] in str(path) else is_file(path, *rest, **options))))
                    self.assertEqual(self.left(), ["left.rst"])

    def fail_with(self, error):
        raise error

    def test_files_that_an_embedded_note_uses_are_quiet(self):
        for name in ("plot.pdf", "rows.tex", "second.pdf", "fourth.pdf", "other.pdf", "table.html"):
            self.write(f"parts/figs/{name}")
        self.write("notes/One.md", "---\nx: 1\n---\n\n![](../parts/figs/plot.pdf)\n\n\\input{parts/figs/rows}\n\n![[Two]]\n\n"
                                   "::: {.csv file=\"table.html\"}\n:::\n")
        self.write("notes/Two.md", "![[Three]]\n\n![[second.pdf]]\n\n![[One]]\n\n![[Gone]]\n")
        self.write("notes/Three.md", "![[Four]]\n")
        self.write("notes/Four.md", "![](fourth.pdf)\n")
        self.write("parts/Extra.markdown", "Text.\n")
        text = "# Intro\n\n![[One]]\n\n![[Extra]]\n"
        self.intro.write_text(text, encoding="utf-8")
        everything = ["Extra.markdown", *(f"figs/{name}" for name in ("fourth.pdf", "other.pdf", "plot.pdf", "rows.tex", "second.pdf",
                                                                      "table.html"))]
        self.assertEqual(self.left(), everything)                              # not the Obsidian flavour: nothing is embedded
        options = "---\npdfmd-options: {flavour: obsidian%s}\n---\n\n"
        self.intro.write_text(options % "" + text, encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(self.left(), ["figs/fourth.pdf", "figs/other.pdf"])        # three notes deep, as in a build
            self.assertEqual(said.getvalue(), "")
            self.intro.write_text(options % ", embed-depth: 1" + text, encoding="utf-8")
            self.assertEqual(self.left(), ["figs/fourth.pdf", "figs/other.pdf", "figs/second.pdf"])
            self.intro.write_text(options % ", embed-depth: 0" + text, encoding="utf-8")
            self.assertEqual(self.left(), everything)

    def test_an_escaped_or_encoded_path_is_a_use(self):
        for name in ("my_fig.pdf", "my_fig 1.pdf", "a#b.pdf", "caf\u00e9.pdf", "un_used.pdf"):
            self.write(f"parts/figs/{name}")
        self.intro.write_text("![](figs/my\\_fig.pdf)\n\n![](figs/my\\_fig%201.pdf)\n\n![](figs/a%23b.pdf)\n\n"
                              "![](figs/caf%C3%A9.pdf)\n", encoding="utf-8")
        self.assertEqual(self.left(), ["figs/un_used.pdf"])


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Builds(Case):
    def run_pdfmd(self, *args, code=0):
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_CACHE_HOME": str(self.root / "cache"),
               "XDG_DATA_HOME": str(self.root / "data"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *args], cwd=self.root, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def test_a_build_warns_once_and_a_recorded_output_does_not_count(self):
        html = ("--to", "html", "--no-backup", "--no-stamp")
        self.assertNotIn(ID, self.run_pdfmd("report", *html))
        self.run_pdfmd("report", *html, "-o", "parts/copy.html", "--build-log", "on")
        self.assertNotIn(ID, self.run_pdfmd("report", *html))
        self.write("parts/20-results.docx")
        text = self.run_pdfmd("report", *html)
        self.assertEqual(text.count(ID), 1, text)
        self.assertIn("20-results.docx", text)
        self.assertNotIn("copy.html (", text)
        self.assertEqual(self.run_pdfmd("parts/10-intro.md", "--whole", *html).count(ID), 1)
        self.assertEqual(self.run_pdfmd("report", "--list-parts").count(ID), 1)
        self.assertNotIn(ID, self.run_pdfmd("report", *html, "--mute", "parts-skipped"))
        self.assertNotIn(ID, self.run_pdfmd("report#intro", *html))
        self.assertNotIn(ID, self.run_pdfmd("report", *html, "--no-auto", "parts"))

    def test_a_folder_without_markdown_names_what_is_there(self):
        self.intro.unlink()
        self.write("parts/20-results.docx")
        text = self.run_pdfmd("report", "--to", "html", code=1)
        self.assertIn("has no Markdown parts", text)
        self.assertIn("20-results.docx", text)


if __name__ == "__main__":
    unittest.main()
