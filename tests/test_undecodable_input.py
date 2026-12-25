"""An input that is not UTF-8 text ends in one plain message, never in a traceback (v3.35.123)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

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
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return name

    def run_pdfmd(self, *arguments: str, code: int = 1, environment=None, folder: str = ".") -> str:
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], cwd=self.folder / folder, capture_output=True,
                              encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1", **(environment or {})})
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

    def built(self) -> list[str]:
        """The HTML files of the folder, which are then removed."""
        found = sorted(self.folder.glob("*.html"))
        for file in found:
            file.unlink()
        return [file.name for file in found]

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_batch_builds_the_other_files(self):
        for name in ("a.md", "c.md"):
            self.write(name, b"# Fine\n")
        self.write("bad.md", LATIN)
        self.write("bad.rst", LATIN)
        for names in (("bad.md", "a.md", "c.md"), ("a.md", "bad.md", "c.md"), ("a.md", "c.md", "bad.md"), ("a.md", "bad.rst", "c.md")):
            for jobs in ("1", "3"):
                with self.subTest(names=names, jobs=jobs):
                    said = self.run_pdfmd("-b", *names, "--to", "html", "-j", jobs)
                    bad = next(name for name in names if name.startswith("bad"))
                    self.assertEqual(said.count(f"{bad} is not UTF-8 text (line 1"), 1, said)
                    self.assertEqual(self.stdout.count("FAIL  "), 1, self.stdout)
                    self.assertIn(f"FAIL  {bad}", self.stdout)
                    self.assertEqual(self.built(), ["a.html", "c.html"])
        order = [line.split()[1] for line in self.stdout.splitlines() if line.startswith(("OK ", "FAIL"))]
        self.assertEqual(order, ["a.md", "bad.rst", "c.md"])
        said = self.run_pdfmd("-b", "bad.md", "bad.rst", "--to", "html")
        self.assertEqual((said.count("is not UTF-8 text"), self.built()), (2, []))
        self.run_pdfmd("-b", "a.md", "c.md", "--to", "html", code=0)
        self.assertEqual(self.built(), ["a.html", "c.html"])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_file_that_only_one_document_reads_fails_that_one(self):
        self.write("pre.md", b"---\npdfmd-options: {preamble: p.tex}\n---\n\nText.\n")
        self.write("p.tex", b"% caf\xe9\n")
        self.write("c.md", b"Text.\n")
        for jobs in ("1", "2"):                                     # with two, the error comes up in the worker process
            with self.subTest(jobs=jobs):
                said = self.run_pdfmd("-b", "pre.md", "c.md", "--to", "latex", "-j", jobs)
                self.assertEqual(said.count("p.tex is not UTF-8 text (line 1, byte 0xe9)"), 1, said)
                self.assertIn("FAIL  pre.md", self.stdout)
                self.assertTrue((self.folder / "c.tex").is_file())
                (self.folder / "c.tex").unlink()

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_report_leaves_the_file_out_and_fails(self):
        self.write("a.md", b"---\nchapter: 1\n---\n\nAlpha.\n")
        self.write("c.md", b"---\nchapter: 3\n---\n\nGamma.\n")
        for name in ("0.md", "b.md", "z.md"):
            with self.subTest(name=name):
                said = self.run_pdfmd("-r", "a.md", self.write(name, LATIN), "c.md", "--to", "html", "-o", "all.html")
                self.assertEqual(said.count(f"{name} is not UTF-8 text (line 1"), 1, said)
                self.assertIn(f"FAIL  {name}  (not in the report)", self.stdout)
                text = (self.folder / "all.html").read_text(encoding="utf-8")
                self.assertIn("Alpha", text)
                self.assertIn("Gamma", text)
                self.assertEqual(self.built(), ["all.html"])
        said = self.run_pdfmd("-r", "a.md", "b.md", "--to", "html", "-o", "all.html", "--json")
        record = json.loads(self.stdout)
        self.assertEqual((record["status"], record["exit_code"], record["error"]["id"]), ("failed", 1, "input-not-text"))
        self.assertEqual([Path(item["path"]).name for item in record["outputs"]], ["all.html"])
        self.assertEqual(self.built(), ["all.html"])
        self.run_pdfmd("-r", "b.md", "z.md", "--to", "html", "-o", "all.html")
        self.assertEqual(self.built(), [])
        said = self.run_pdfmd("-r", "a.md", "b.md", "-i", "b.md", "--to", "html", "-o", "all.html", code=0)      # left out by name
        self.assertNotIn("UTF-8", said)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_no_output_of_a_batch_replaces_the_unread_file(self):
        for arguments in (("--to", "gfm", "-j", "3"), ("--to", "gfm", "-j", "1"), ("--to", "markdown", "-j", "1"), ("--to", "markdown,html")):
            with self.subTest(arguments=arguments):
                self.write("a.rst", b"Alpha\n=====\n")
                self.write("a.md", LATIN)
                self.write("z.txt", b"# Zed\n")
                self.run_pdfmd("-b", "a.rst", "a.md", "z.txt", *arguments)
                self.assertEqual((self.folder / "a.md").read_bytes(), LATIN)
                self.assertIn("Alpha", (self.folder / "a (1).md").read_text(encoding="utf-8"))
                (self.folder / "a (1).md").unlink()

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_batch_keeps_an_unread_file_left_out_by_name(self):
        self.write("a.rst", b"Alpha\n=====\n")
        self.write("z.txt", b"# Zed\n")
        for arguments in (("--to", "gfm"), ("--to", "gfm", "-j", "2"), ("--to", "markdown,html"), ("--to", "gfm", "-o", ".")):
            for name in ("a.md", "a", "A.MD"):
                with self.subTest(arguments=arguments, name=name):
                    self.write("a.md", LATIN)
                    self.run_pdfmd("-b", "a.rst", "z.txt", "-i", name, *arguments, code=0)
                    self.assertEqual((self.folder / "a.md").read_bytes(), LATIN)
                    self.assertIn("Alpha", (self.folder / "a (1).md").read_text(encoding="utf-8"))
                    (self.folder / "a (1).md").unlink()
        self.write("a.md", b"An earlier output\n")                               # readable, or no text at all: replaced as before
        self.write("a.docx", b"PK\xff\xfe")
        self.run_pdfmd("-b", "a.rst", "z.txt", "-i", "a.md", "--to", "gfm", code=0)
        self.run_pdfmd("-b", "a.rst", "z.txt", "-i", "a", "--to", "docx", code=0)
        self.assertIn("Alpha", (self.folder / "a.md").read_text(encoding="utf-8"))
        self.assertGreater((self.folder / "a.docx").stat().st_size, 100)
        self.assertEqual([path.name for path in self.folder.glob("* (1).*")], [])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_no_output_of_a_report_replaces_the_unread_file(self):
        self.write("a.md", LATIN)
        self.write("z.md", b"# Zed\n")
        os.link(self.folder / "a.md", self.folder / "same.txt")
        self.write("patch/a.md", LATIN)
        self.write("patch/z.md", b"---\npdfmd-options: {report-build: patch}\n---\n\n# Zed\n")
        assembled, itself = "is one of the files being assembled", "is the source itself"
        for arguments, output, reason in ((("z.md", "a.md", "--stop-at", "markdown"), "a.md", assembled),
                                          (("z.md", "a.md", "--to", "gfm"), "a.md", itself),
                                          (("z.md", "a.md", "--to", "gfm"), "same.txt", itself),
                                          ((".", "--to", "markdown"), "a.md", itself),
                                          (("patch", "--to", "gfm"), "patch/a.md", itself)):
            with self.subTest(arguments=arguments, output=output):
                said = self.run_pdfmd("-r", *arguments, "-o", output)
                self.assertIn(reason, said)
                self.assertNotIn("earlier build", said)
                self.assertEqual((self.folder / output).read_bytes(), LATIN)
        self.assertIn("build input", self.run_pdfmd("-r", "z.md", "a.md", "--to", "gfm", "-o", "all.txt", "--log", "a.md"))
        self.assertEqual((self.folder / "a.md").read_bytes(), LATIN)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_an_unread_file_left_out_by_name_is_not_replaced(self):
        self.write("z.md", b"# Zed\n")
        for target in (("--to", "gfm"), ("--stop-at", "markdown"), ("--to", "gfm", "--strict")):
            for paths in (("z.md", "a.md"), (".",)):
                with self.subTest(target=target, paths=paths):
                    self.write("a.md", LATIN)
                    said = self.run_pdfmd("-r", *paths, "-i", "a.md", *target, "-o", "a.md")
                    self.assertIn("a.md is ", said)
                    self.assertNotIn("UTF-8", said)
                    self.assertEqual((self.folder / "a.md").read_bytes(), LATIN)
        self.write("a.md", b"# An old joined document\n")                       # readable: its next version may replace it
        self.run_pdfmd("-r", "z.md", "a.md", "-i", "a.md", "--to", "gfm", "-o", "a.md", code=0)
        self.assertIn("Zed", (self.folder / "a.md").read_text(encoding="utf-8"))
        self.write("b.md", LATIN)
        self.run_pdfmd("-r", "z.md", "b.md", "-i", "b.md", "--strict", "--to", "html", "-o", "all.html", code=0)
        self.assertEqual(self.built(), ["all.html"])

    def link(self, name: str, target: str) -> str:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.symlink_to(target)
        except OSError:                                                         # Windows without the right to make links
            self.skipTest("no symbolic links here")
        return name

    def unusable(self, name: str, reason: str, *paths: str) -> None:
        """The report of ``paths`` lacks ``name``: written with a failure, and under --strict not written."""
        output = self.folder / "all.html"
        if output.exists():
            output.unlink()
        said = self.run_pdfmd("-r", *paths, "--to", "html", "-o", "all.html")
        name = str(Path(name))                                                  # as the system writes it
        self.assertEqual(said.count(f"{name}: {reason}"), 1, said)
        self.assertIn(f"FAIL  {name}  (not in the report)", self.stdout)
        self.assertIn("Zed", output.read_text(encoding="utf-8"))
        output.write_bytes(b"an earlier build")
        said = self.run_pdfmd("-r", *paths, "--to", "html", "-o", "all.html", "--strict")
        self.assertIn(f"--strict stopped it, because it would lack {name}; nothing was written", said)
        self.assertEqual(output.read_bytes(), b"an earlier build")

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_named_path_that_is_no_chapter_is_said(self):
        self.write("z.md", b"Zed.\n")
        self.write("c.rst", b"C\n")
        (self.folder / "bad.md").mkdir()
        for name, reason in (("nothere.md", "no such file"), ("nothere", "no such file"), ("c.rst", "a chapter of a report is a Markdown"),
                             ("bad.md", "a folder with no Markdown (.md) file in it")):
            with self.subTest(name=name):
                self.unusable(name, reason, "z.md", name)
        self.run_pdfmd("-r", "z.md", "nothere.md", "c.rst", "-i", "nothere.md", "-i", "c.rst", "--strict", "--to", "html", "-o", "all.html", code=0)
        self.assertIn("nothere.md: no such file", self.run_pdfmd("-r", "nothere.md", "--to", "html", "-o", "none.html"))
        self.assertFalse((self.folder / "none.html").exists())
        self.write("bad.md/in.md", b"Inside.\n")                               # a folder like any other
        self.run_pdfmd("-r", "z.md", "bad.md", "--strict", "--to", "html", "-o", "all.html", code=0)
        self.assertIn("Inside", (self.folder / "all.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_earlier_output_among_the_paths_is_replaced(self):
        self.write("a.md", b"Alpha.\n")
        self.write("c.rst", b"C\n")
        (self.folder / "out").mkdir()
        for output, arguments in (("book.html", ("--to", "html")), ("./book.html", ("--to", "html", "--json")), ("book.docx", ("--to", "docx")),
                                  ("out/book.html", ("--to", "html", "-o", "out")), ("book.html", ("--to", "html,docx"))):
            path = self.folder / output
            for strict in ((), ("--strict",)):
                with self.subTest(output=output, arguments=arguments, strict=strict):
                    path.write_bytes(b"an earlier build")
                    said = self.run_pdfmd("-r", "a.md", output, *arguments, *strict, code=0)
                    self.assertNotEqual(path.read_bytes(), b"an earlier build")
                    self.assertNotIn("a chapter of a report", said + self.stdout)
        path = self.folder / "book.html"
        path.write_bytes(b"an earlier build")
        self.run_pdfmd("-r", "a.md", "book.html", "--to", "html", "--dry-run", "--json", code=0)
        self.assertEqual(path.read_bytes(), b"an earlier build")
        said = self.run_pdfmd("-r", "a.md", "book.html", "c.rst", "--to", "html")                  # another file is still named
        self.assertIn("c.rst: a chapter of a report", said)
        self.assertNotIn("book.html:", said)
        self.assertIn("Alpha", path.read_text(encoding="utf-8"))
        for named in ("c.rst", "book.html"):                                                       # the author named the output
            with self.subTest(named=named):
                before = (self.folder / named).read_bytes()
                self.assertIn("is the source itself", self.run_pdfmd("-r", "a.md", named, "--to", "html", "-o", named))
                self.assertEqual((self.folder / named).read_bytes(), before)
        self.write("book.md", LATIN)                                                               # cannot be read: never replaced
        self.assertIn("is the source itself", self.run_pdfmd("-r", "a.md", "book.md", "--to", "gfm"))
        self.assertEqual((self.folder / "book.md").read_bytes(), LATIN)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_no_output_goes_through_a_link_to_a_named_file(self):
        html = ("--to", "html")
        patch = "---\npdfmd-options: {report-build: patch}\n---\n\n"
        for case, (link, arguments, front) in enumerate((
                ("book.html", html, ""), ("book.html", (*html, "--strict"), ""), ("book.html", ("book.html", *html), ""),
                ("book.html", ("--to", "docx,html"), ""), ("book.md", ("--to", "gfm"), ""), ("book.md", ("book.md", "--to", "gfm"), ""),
                ("book.html", (*html, "-o", "out"), ""), ("book.html", html, patch), ("book.assembled.md", ("--stop-at", "markdown"), ""),
                ("book.html", ("-i", "c.rst", *html), ""),
                *([("book.png", ("--to", "png"), ""), ("book/001.png", ("--to", "png"), "")] if shutil.which("lualatex") else []))):
            for hard in (False, True):
                with self.subTest(link=link, arguments=arguments, patch=bool(front), hard=hard):
                    folder = f"{case}{hard}"
                    self.write(f"{folder}/a.md", front.encode() + b"Alpha.\n")
                    kept = self.folder / self.write(f"{folder}/c.rst", b"KEEP")
                    self.link(f"{folder}/out", ".")
                    path = self.folder / folder / link
                    path.parent.mkdir(exist_ok=True)
                    if hard:
                        os.link(kept, path)
                    else:
                        path.symlink_to(os.path.relpath(kept, path.parent))
                    said = self.run_pdfmd("-r", "a.md", "c.rst", *arguments, folder=folder)
                    self.assertRegex(said, "is the source itself|is one of the files being assembled")
                    self.assertEqual(kept.read_bytes(), b"KEEP")

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_log_and_the_numbered_copies_are_the_run_s_own(self):
        self.write("a.md", b"Alpha.\n")
        logged = ("--to", "html", "--log", "build.log")
        for listed in (("build.log",), ("book.html", "./build.log"), ("build.log",)):                     # the first time it is not there yet
            self.run_pdfmd("-r", "a.md", *listed, *logged, "--strict", code=0)
        self.assertEqual((self.folder / "build.log").read_text(encoding="utf-8").count("\npdfmd "), 2)
        self.assertIn("build.log: a chapter", self.run_pdfmd("-r", "a.md", "build.log", "--to", "html"))   # not of this run
        self.write("notes.txt", b"pdfmd is a tool\n")                                                     # the author's own file
        self.assertIn("is the build input or output", self.run_pdfmd("-r", "a.md", "notes.txt", "--to", "html", "--log", "notes.txt"))
        self.assertEqual((self.folder / "notes.txt").read_bytes(), b"pdfmd is a tool\n")
        self.write("n/a.md", b"---\npdfmd-options: {rewrite: false}\n---\n\nAlpha.\n")
        for _ in range(3):
            names = sorted(path.name for path in (self.folder / "n").iterdir())
            self.run_pdfmd("-r", *names, "--to", "html", "--strict", code=0, folder="n")
        self.assertEqual(len(list((self.folder / "n").glob("book*.html"))), 3)
        for name in ("book (x).html", "book (01).html", "other (1).html", "book (1).htm", "book.html (1)"):
            with self.subTest(name=name):
                self.write(f"n/{name}", b"x")
                self.assertIn(f"{name}: a chapter", self.run_pdfmd("-r", "a.md", name, "--to", "html", folder="n"))
        self.assertIn("book (1).html: a chapter", self.run_pdfmd("-r", "a.md", "book (1).html", "--to", "html", "--rewrite", folder="n"))
        self.write("n/a.md", b"---\npdfmd-options: {rewrite: false, rewrite-name: \"{stem}.v{n}+{date}{ext}\"}\n---\n\nAlpha.\n")
        self.write("n/book.v7+20261225.html", b"x")
        self.run_pdfmd("-r", "a.md", "book.v7+20261225.html", "--to", "html", "--strict", code=0, folder="n")
        self.assertIn("book (1).html: a chapter", self.run_pdfmd("-r", "a.md", "book (1).html", "--to", "html", folder="n"))

    def test_the_targets_handed_to_a_writer(self):
        from pdfmd_crop.targets import WRITER_TARGETS, writer_targets

        with mock.patch.dict(os.environ, {WRITER_TARGETS: "docx,,zzz, /etc,a/b,../x,html5,gfm+raw,azw3,\N{SNOWMAN}"}):
            self.assertEqual(writer_targets(), ["docx", "html5", "gfm+raw", "azw3"])
            self.assertNotIn(WRITER_TARGETS, os.environ)                                                   # not for the programs it starts
            self.assertEqual(writer_targets(), [])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_foreign_value_for_the_writer_s_targets(self):
        self.write("a.md", b"Alpha.\n")
        for value in ("a/b", "zzz, /etc", ",,"):
            with self.subTest(value=value):
                self.run_pdfmd("-r", "a.md", "--to", "html", code=0, environment={"PDFMD_WRITER_TARGETS": value})
        for name in ("book.html", "book.jira"):                                                            # jira: an extension pdfmd guesses
            self.write(name, b"old")
        self.run_pdfmd("-r", "a.md", "book.html", "book.jira", "--to", "html,jira", "--strict", code=0)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_folder_takes_the_ending_in_any_case(self):
        words = {"a.md": "Alpha", "B.MD": "Bravo", "c.Md": "Charlie", "sub/D.MD": "Delta", "e.markdown": "Echo"}
        for name, word in words.items():
            self.write(f"in/{name}", f"{word}.\n".encode())
        output = self.folder / "all.html"
        for options, wanted in (((), ["Alpha", "Bravo", "Charlie"]), (("--recursive",), ["Alpha", "Bravo", "Charlie", "Delta"])):
            with self.subTest(options=options):
                self.run_pdfmd("-r", "in", *options, "--strict", "--to", "html", "-o", "all.html", code=0)
                text = output.read_text(encoding="utf-8")
                self.assertEqual(sorted((word for word in words.values() if word in text), key=text.index), wanted)
        self.run_pdfmd("-r", "in", "in/a.md", "in/B.MD", "--strict", "--to", "html", "-o", "all.html", code=0)      # each once
        self.assertEqual(output.read_text(encoding="utf-8").count("Bravo"), 1)
        self.write("bad/x.MD", LATIN)
        self.assertIn("x.MD", self.run_pdfmd("-r", "in/a.md", "bad", "--strict", "--to", "html", "-o", "none.html"))
        self.write("upper/F.MD", b"---\ntitle: F\n---\n\nFoxtrot.\n")
        self.run_pdfmd("-r", "upper", "--strict", "--to", "html", "-o", "f.html", code=0)
        self.assertIn("Foxtrot", (self.folder / "f.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_record_of_a_report_with_a_missing_chapter(self):
        self.write("z.md", b"Zed.\n")
        self.write("c.rst", b"C\n")
        self.run_pdfmd("-r", "z.md", "nothere.md", "--to", "html", "-o", "all.html", "--json", code=2)     # a usage error there
        self.assertEqual((json.loads(self.stdout)["exit_code"], self.built()), (2, []))
        for strict in ((), ("--strict",)):
            with self.subTest(strict=strict):
                self.run_pdfmd("-r", "z.md", "c.rst", "--to", "html", "-o", "all.html", "--json", *strict)
                record = json.loads(self.stdout)
                self.assertEqual((record["status"], record["exit_code"], record["error"]["id"]), ("failed", 1, "report-file-unusable"))
                self.assertEqual(self.built(), [] if strict else ["all.html"])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_path_written_in_two_ways_is_named_once(self):
        self.write("z.md", b"Zed.\n")
        self.write("c.rst", b"C\n")
        self.write("sub/one.txt", b"1\n")
        self.link("dead.md", "gone.md")
        for name, reason in (("dead.md", "a link to a file"), ("nothere.md", "no such file"), ("c.rst", "a chapter of a report is")):
            with self.subTest(name=name):
                said = self.run_pdfmd("-r", "z.md", f"sub/../{name}", name, f"./{name}", "--to", "html", "-o", "all.html")
                self.assertEqual((said.count(reason), self.stdout.count("(not in the report)")), (1, 1), said + self.stdout)
        said = self.run_pdfmd("-r", "z.md", "sub/../sub", "sub", "--to", "html", "-o", "all.html", code=0)
        self.assertEqual(said.count("no Markdown (.md) file in this folder"), 1, said)
        self.link("other.md", "gone.md")                                                                 # two links to one place are two
        self.run_pdfmd("-r", "z.md", "dead.md", "other.md", "--to", "html", "-o", "all.html")
        self.assertEqual(self.stdout.count("(not in the report)"), 2)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_lock_of_emacs_is_no_chapter(self):
        self.write("in/z.md", b"Zed.\n")
        self.write("in/sub/y.md", b"Why.\n")
        for name, target in (("in/.#z.md", "someone@host.123"), ("in/sub/.#y.md", "y.md")):               # dead, and one that leads somewhere
            self.link(name, target)
        for options in ((), ("--recursive",)):
            with self.subTest(options=options):
                said = self.run_pdfmd("-r", "in", *options, "--strict", "--to", "html", "-o", "all.html", code=0)
                self.assertNotIn(".#", said + self.stdout)
        self.unusable("in/.#z.md", "a link to a file that does not exist", "in/z.md", "in/.#z.md")       # named: like any other
        self.write("in/.#real.md", b"Real.\n")                                                          # no link: a file like any other
        self.run_pdfmd("-r", "in", "--to", "html", "-o", "all.html", code=0)
        self.assertIn("Real", (self.folder / "all.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_links_that_lead_nowhere(self):
        self.write("in/z.md", b"Zed.\n")
        for name, target, reason in (("in/dead.md", "gone.md", "a link to a file that does not exist"), ("in/loop.md", "loop.md", "")):
            self.link(name, target)
            for paths in (("in/z.md", name), ("in",)):
                with self.subTest(name=name, paths=paths):
                    self.unusable(name, reason, *paths)
            (self.folder / name).unlink()

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "permissions do not stop this user")
    def test_a_file_without_permission(self):
        self.write("in/z.md", b"Zed.\n")
        closed = self.folder / self.write("in/closed.md", b"Closed.\n")
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o600)
        for paths in (("in/z.md", "in/closed.md"), ("in",)):
            with self.subTest(paths=paths):
                self.unusable("in/closed.md", "Permission denied", *paths)
        self.run_pdfmd("-r", "in", "-i", "closed.md", "--strict", "--to", "html", "-o", "all.html", code=0)
        self.assertIn("is the source itself", self.run_pdfmd("-r", "in", "-i", "closed.md", "--to", "gfm", "-o", "in/closed.md"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_folder_that_gives_no_chapter_is_said(self):
        self.write("a.md", b"Alpha.\n")
        self.write("pictures/one.txt", b"1\n")
        self.write("deep/in/x.md", b"Ex.\n")
        output = self.folder / "all.html"
        for paths, options, warned in ((("a.md", "pictures"), (), True), (("a.md", "pictures", "./pictures"), (), True), (("a.md", "deep"), (), True),
                                       (("a.md", "deep"), ("--recursive",), False), (("a.md", "pictures"), ("-i", "pictures"), False),
                                       (("a.md", "pictures"), ("--mute", "report-folder-empty"), False)):
            with self.subTest(paths=paths, options=options):
                said = self.run_pdfmd("-r", *paths, *options, "--to", "html", "-o", "all.html", code=0)
                self.assertEqual(said.count("no Markdown (.md) file in this folder"), warned, said)
                output.write_bytes(b"an earlier build")
                self.run_pdfmd("-r", *paths, *options, "--to", "html", "-o", "all.html", "--strict", code=int(warned))
                self.assertEqual(output.read_bytes() == b"an earlier build", warned)
        self.assertIn("No Markdown files found", self.run_pdfmd("-r", "pictures", "--to", "html"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_folder_of_the_output_is_no_missing_chapter(self):
        self.write("a.md", b"Alpha.\n")
        for name in ("out", "figures", "book"):
            (self.folder / name).mkdir()
        for paths, arguments, warned in ((("a.md", "out"), ("--to", "html", "-o", "out"), 0), (("a.md", "./out"), ("--to", "html", "-o", "out/all.html"), 0),
                                         (("a.md", "out"), ("--to", "docx,html", "-o", "out"), 0), (("a.md", "out", "figures"), ("--to", "html", "-o", "out"), 1),
                                         (("a.md", "book"), ("--to", "png", "--json", "--dry-run"), 0), (("a.md", "book"), ("--to", "html"), 1),
                                         (("a.md", "out"), ("--to", "html", "-o", "all.html"), 1)):
            for strict in ((), ("--strict",)):
                with self.subTest(paths=paths, arguments=arguments, strict=strict):
                    said = self.run_pdfmd("-r", *paths, *arguments, *strict, code=warned if strict else 0)
                    self.assertEqual(said.count("no Markdown (.md) file in this folder"), warned, said)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "permissions do not stop this user")
    def test_a_folder_without_permission(self):
        self.write("z.md", b"Zed.\n")
        closed = (self.folder / self.write("closed/in.md", b"In.\n")).parent
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        self.unusable("closed", "Permission denied", "z.md", "closed")
        self.assertIn("closed: Permission denied", self.run_pdfmd("-r", "closed", "--to", "html", "-o", "none.html"))
        self.run_pdfmd("-r", "z.md", "closed", "-i", "closed", "--strict", "--to", "html", "-o", "all.html", code=0)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "permissions do not stop this user")
    def test_a_closed_folder_further_down_is_said(self):
        self.write("in/z.md", b"Zed.\n")
        self.write("in/open/y.md", b"Why.\n")
        self.write("only/readme.txt", b"No chapter.\n")
        for name in ("in/open/shut", "only/shut"):
            shut = (self.folder / self.write(f"{name}/in.md", b"In.\n")).parent
            shut.chmod(0)
            self.addCleanup(shut.chmod, 0o700)
        output = self.folder / "all.html"
        for paths, options, warned in ((("in",), ("--recursive",), 1), (("in", "./in"), ("--recursive",), 1), (("in", "in/open"), ("--recursive",), 1),
                                       (("in",), (), 0), (("in/z.md", "in/open"), (), 0), (("in",), ("--recursive", "-i", "shut"), 0),
                                       (("in",), ("--recursive", "--mute", "report-folder-closed"), 0)):
            with self.subTest(paths=paths, options=options):
                said = self.run_pdfmd("-r", *paths, *options, "--to", "html", "-o", "all.html", code=0)
                self.assertEqual(said.count("in/open/shut: this folder cannot be opened"), warned, said)
                self.assertIn("Zed", output.read_text(encoding="utf-8"))
                output.write_bytes(b"an earlier build")
                said = self.run_pdfmd("-r", *paths, *options, "--to", "html", "-o", "all.html", "--strict", code=warned)
                self.assertEqual(output.read_bytes() == b"an earlier build", bool(warned), said)
        said = self.run_pdfmd("-r", "only", "--recursive", "--to", "html")
        self.assertIn("only/shut: this folder cannot be opened", said)
        self.assertIn("No Markdown files found", said)
        self.run_pdfmd("-r", "in", "--recursive", "--to", "html", "--json", "-o", "all.html", code=0)
        self.assertEqual([warning["id"] for warning in json.loads(self.stdout)["warnings"] if "shut" in warning["message"]], ["report-folder-closed"])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_folder_named_like_a_chapter_is_passed_over(self):
        self.write("in/z.md", b"Zed.\n")
        self.write("in/x.md/y.md", b"Why.\n")
        said = self.run_pdfmd("-r", "in", "--strict", "--to", "html", "-o", "all.html", code=0)
        self.assertNotIn("x.md", said + self.stdout)
        self.run_pdfmd("-r", "in", "--recursive", "--strict", "--to", "html", "-o", "all.html", code=0)
        self.assertIn("Why", (self.folder / "all.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_report_still_knows_what_the_unread_file_is(self):
        self.write("a.md", b"# Alpha\n")
        self.write("z.md", b"# Zed\n")
        self.run_pdfmd("a.md", "--to", "gfm", "-o", "b.md", code=0)
        self.write("a.md", LATIN)
        self.run_pdfmd("-r", ".", "--to", "html", "-o", "all.html")                 # b.md is an output of a.md, no chapter
        self.assertNotIn("Alpha", (self.folder / "all.html").read_text(encoding="utf-8"))
        self.run_pdfmd("-r", "z.md", "a.md", "-i", "a.md", "--to", "html", "-o", "all.html", code=0)
        self.assertIn("SKIP  a.md", self.stdout)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_strict_report_is_not_written_without_the_file(self):
        front = "---\nchapter: 1\npdfmd-options: {%s}\n---\n\nAlpha.\n"
        self.write("b.md", LATIN)
        self.write("c.md", b"---\nchapter: 3\n---\n\nGamma.\n")
        self.write("settings/config.yaml", b"options:\n  strict: true\n")
        config = {"PDFMD_CONFIG": str(self.folder / "settings" / "config.yaml")}
        self.write("settings/strict.yaml", b"pdfmd-options:\n  strict: true\n")
        for options, arguments, environment, output in (
                ("toc: false", ("--strict", "--to", "html"), {}, "all.html"),
                ("report-build: patch", ("--strict", "--to", "html"), {}, "all.html"),
                ("toc: false", ("--strict", "--stop-at", "markdown"), {}, "all.md"),
                ("toc: false", ("--strict", "--to", "pdf"), {}, "all.pdf"),
                ("toc: false", ("--strict", "--exit-degraded", "--to", "html"), {}, "all.html"),
                ("strict: true", ("--to", "html"), {}, "all.html"),
                ("toc: false", ("--to", "html", "-y", "settings/strict.yaml"), {}, "all.html"),
                ("toc: false", ("--to", "html"), config, "all.html")):
            for before in (None, b"an earlier build"):
                with self.subTest(options=options, arguments=arguments, environment=bool(environment), before=before):
                    self.write("a.md", (front % options).encode())
                    path = self.folder / output
                    if path.exists():
                        path.unlink()
                    if before is not None:
                        path.write_bytes(before)
                    said = self.run_pdfmd("-r", "a.md", "b.md", "c.md", *arguments, "-o", output, environment=environment)
                    self.assertIn("b.md is not UTF-8 text (line 1", said)
                    self.assertIn(f"{output}: --strict stopped it, because it would lack b.md; nothing was written", said)
                    self.assertNotIn("OK  ", self.stdout)
                    self.assertEqual(path.read_bytes() if path.exists() else None, before)
        self.built()
        self.write("a.md", (front % "strict: true").encode())                   # what does not stop
        self.run_pdfmd("-r", "a.md", "b.md", "c.md", "--no-strict", "--to", "html", "-o", "all.html")
        self.assertEqual(self.built(), ["all.html"])
        self.run_pdfmd("-r", "a.md", "b.md", "c.md", "-i", "b.md", "--to", "html", "-o", "all.html", code=0)
        self.assertEqual(self.built(), ["all.html"])
        self.run_pdfmd("-b", "a.md", "b.md", "c.md", "--strict", "--to", "html")
        self.assertEqual(self.built(), ["a.html", "c.html"])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_record_of_a_strict_report(self):
        self.write("a.md", b"---\nchapter: 1\n---\n\nAlpha.\n")
        self.write("b.md", LATIN)
        for strict in (("--strict",), ("--strict", "--exit-degraded"), ("--strict", "--dry-run"), (), ("--exit-degraded",)):
            with self.subTest(strict=strict):
                self.run_pdfmd("-r", "a.md", "b.md", "--to", "html", "-o", "all.html", "--json", *strict)
                record = json.loads(self.stdout)
                self.assertEqual((record["status"], record["exit_code"], record["error"]["id"]), ("failed", 1, "input-not-text"))
                self.assertEqual([Path(item["path"]).name for item in record["outputs"]], [] if "--strict" in strict else ["all.html"])
                self.assertEqual(self.built(), [] if "--strict" in strict else ["all.html"])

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
