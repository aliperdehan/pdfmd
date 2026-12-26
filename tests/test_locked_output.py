"""An output that cannot be written over (open in another program on Windows, write-protected anywhere) stops the build at
once, names the file, and is never taken for a fault of the engine."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import isolation_support  # noqa: E402,F401
import pdfmd  # noqa: E402
import pdfmd_base  # noqa: E402
import pdfmd_chain  # noqa: E402
from pdfmd_build import run_engine_command  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SAID = "{} cannot be replaced: it is open in another program or write-protected. Close it there and try again."


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve()

    def protected(self, name):
        path = self.folder / name
        path.write_text("mine", encoding="utf-8")
        path.chmod(0o444)
        self.addCleanup(lambda: path.exists() and path.chmod(0o644))
        if os.access(path, os.W_OK):
            self.skipTest("this user may write into any file")
        return path


class Question(Folder):
    def test_only_a_file_that_refuses_writing_is_locked(self):
        free = self.folder / "free.pdf"
        free.write_text("mine", encoding="utf-8")
        os.utime(free, (1_700_000_000,) * 2)
        self.assertIsNone(pdfmd_base.locked_output(free))
        self.assertEqual((free.read_text(encoding="utf-8"), free.stat().st_mtime), ("mine", 1_700_000_000), "the question changes nothing")
        self.assertIsNone(pdfmd_base.locked_output(self.folder / "new.pdf"))
        self.assertIsNone(pdfmd_base.locked_output(self.folder))
        old, other = self.protected("old.pdf"), self.folder / "other.md"
        self.assertEqual(pdfmd_base.locked_output(old), SAID.format("old.pdf"))
        self.assertEqual(pdfmd_base.locked_output(old, [other, free]), SAID.format("old.pdf"))
        self.assertIsNone(pdfmd_base.locked_output(old, [other, old]), "a source is refused elsewhere, in words of its own")

    def test_windows_is_asked_again_for_a_moment(self):
        path = self.folder / "a.pdf"
        path.write_text("mine", encoding="utf-8")
        real, asked = os.open, []

        def busy(times):
            def refuse(*args, **kwargs):
                asked.append(args)
                if len(asked) <= times:
                    raise PermissionError(13, "held")
                return real(*args, **kwargs)
            return refuse

        with mock.patch.object(pdfmd_base, "_keeps_open_files", return_value=True):
            with mock.patch.object(pdfmd_base.os, "open", busy(2)):
                self.assertIsNone(pdfmd_base.locked_output(path), "a virus scanner that lets go")
            self.assertEqual(len(asked), 3)
            asked.clear()
            with mock.patch.object(pdfmd_base.os, "open", busy(10**6)), mock.patch.dict(os.environ, {"PDFMD_REPLACE_WAIT": "0.2"}):
                self.assertEqual(pdfmd_base.locked_output(path), SAID.format("a.pdf"))
            self.assertGreater(len(asked), 1)


class WhileTheBuildRan(Folder):
    """The file was free when the build began."""

    def test_no_other_engine_is_tried(self):
        old = self.protected("a.pdf")
        result = subprocess.CompletedProcess(["pandoc"], 1, "", f"{old}: withBinaryFile: permission denied")
        for mode in ("on", "missing", "off"):
            plan = pdfmd_chain.Plan(mode, mode, "default", old)
            with self.subTest(mode=mode), mock.patch.dict(pdfmd.BUILD, {"chain": plan}):
                self.assertTrue(pdfmd_chain.engine_failed("a.md", "typst", result, ["edge"], False))
                self.assertEqual(plan.stopped, SAID.format("a.pdf"))

    def test_the_copy_of_a_browsers_pdf_is_no_crash(self):
        old = self.protected("a.pdf")
        page = self.folder / "page.html"
        page.write_text("<p>x</p>", encoding="utf-8")

        def run(error, output):
            done = SimpleNamespace(args=["pandoc"], returncode=0, stdout="", stderr="")
            with mock.patch.object(pdfmd, "calibre_html_command") as command, \
                    mock.patch("pdfmd_buildinfo.build.recorded_pandoc_tex", return_value=done), \
                    mock.patch.object(pdfmd, "run_browser_print", side_effect=error):
                command.return_value.__enter__.return_value = ([], page)
                return run_engine_command([], "edge", output, None, dict, False)

        result = run(PermissionError(13, "Permission denied", str(old)), old)
        self.assertEqual((result.returncode, result.stderr), (1, SAID.format("a.pdf")))
        with self.assertRaises(PermissionError, msg="another file is another matter"):
            run(PermissionError(13, "Permission denied", "x"), self.folder / "new.pdf")


class Builds(Folder):
    def build(self, *words, path=None):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--json", *words], cwd=self.folder, capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, **({"PATH": path} if path is not None else {})})
        self.assertNotIn("Traceback", done.stderr)
        return done, json.loads(done.stdout.strip().splitlines()[-1])

    def refused(self, name, *words, **keywords):
        old = self.protected(name)
        done, record = self.build(*words, **keywords)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(record["error"]["summary"], SAID.format(name), record["error"])
        self.assertEqual(old.read_text(encoding="utf-8"), "mine")
        return done, record

    def write(self, name, text="# A\n\nText.\n"):
        (self.folder / name).write_text(text, encoding="utf-8")

    def test_without_pandoc(self):
        self.write("a.md")
        self.refused("a.pdf", "a.md", path="")

    @unittest.skipUnless(pdfmd.which("pandoc"), "needs Pandoc")
    def test_every_engine_is_spared(self):
        self.write("a.md")
        done, record = self.refused("a.pdf", "a.md")
        self.assertNotIn("counts as unusable", done.stderr)
        self.assertEqual(record["fallbacks"], [])

    @unittest.skipUnless(pdfmd.which("pandoc"), "needs Pandoc")
    def test_a_report_in_both_modes(self):
        for mode in ("route", "patch"):
            with self.subTest(mode=mode):
                self.write("a.md", f"---\npdfmd-options: {{report-build: {mode}}}\n---\n\n# A\n")
                self.write("b.md")
                self.refused(f"{mode}.html", "-r", "a.md", "b.md", "-t", "html", "-o", f"{mode}.html")

    @unittest.skipUnless(pdfmd.which("pandoc"), "needs Pandoc")
    def test_a_source_that_is_write_protected_is_called_a_source(self):
        """Closing it and trying again would be the wrong advice."""
        self.write("b.md")
        old = self.protected("a.md")
        for words in (("a.md", "-o", "a.md"), ("-r", "a.md", "b.md", "-o", "a.md"), ("-r", "b.md", "a.md", "-o", "a.md")):
            with self.subTest(words=words):
                done, _ = self.build(*words, "-t", "gfm")
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("a.md is the source itself", done.stderr)
                self.assertNotIn("cannot be replaced", done.stderr)
                self.assertEqual(old.read_text(encoding="utf-8"), "mine")

    @unittest.skipUnless(pdfmd.which("pandoc"), "needs Pandoc")
    def test_the_other_documents_of_a_batch_are_built(self):
        self.write("a.md")
        self.write("b.md")
        old = self.protected("a.html")
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "-b", "a.md", "b.md", "-t", "html"], cwd=self.folder,
                              capture_output=True, text=True, encoding="utf-8", env={**os.environ})
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn(SAID.format("a.html"), done.stdout + done.stderr)
        self.assertEqual((old.read_text(encoding="utf-8"), (self.folder / "b.html").is_file()), ("mine", True))


if __name__ == "__main__":
    unittest.main()
