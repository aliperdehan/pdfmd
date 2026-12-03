"""Trust for Lua files and folders, through the checks and the command line."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
from pandoc_support import needs_pandoc  # noqa: E402


class Rules(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-lua-")).resolve()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        config = self.directory / "config"
        patcher = mock.patch.object(pdfmd, "config_root", lambda: config)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.work = self.directory / "work"
        self.work.mkdir()
        self.filter = self.work / "doc.lua"
        self.filter.write_text("return {}\n", encoding="utf-8")
        self.document = self.work / "doc.md"

    def check(self, strict=False):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            kept = pdfmd.check_lua_filters(self.document, [self.filter], strict)
        return kept, out.getvalue()

    def test_new_then_quiet_then_edited_then_quiet(self):
        kept, said = self.check()
        self.assertEqual(kept, [self.filter])
        self.assertIn("is new here", said)
        self.assertEqual(self.check(), ([self.filter], ""))
        self.filter.write_text("return {} -- edited\n", encoding="utf-8")
        kept, said = self.check()
        self.assertEqual(kept, [self.filter])
        self.assertIn("has changed since it last ran here", said)
        self.assertEqual(self.check(), ([self.filter], ""))

    def test_strict_skips_a_new_or_edited_filter_but_not_a_known_one(self):
        kept, said = self.check(strict=True)
        self.assertEqual(kept, [])
        self.assertIn("was not run (--strict)", said)
        self.check()                                           # run once: known now
        self.assertEqual(self.check(strict=True), ([self.filter], ""))
        self.filter.write_text("return {} -- edited\n", encoding="utf-8")
        self.assertEqual(self.check(strict=True)[0], [])

    def test_a_trusted_folder_is_never_noted_or_skipped_even_when_edited(self):
        with redirect_stdout(StringIO()):
            self.assertTrue(pdfmd.trust_lua([self.work]))
        self.assertEqual(self.check(strict=True), ([self.filter], ""))
        self.filter.write_text("return {} -- edited a lot\n", encoding="utf-8")
        self.assertEqual(self.check(strict=True), ([self.filter], ""))

    def test_a_trusted_file_is_trusted_as_it_is(self):
        with redirect_stdout(StringIO()):
            pdfmd.trust_lua([self.filter])
        self.assertEqual(self.check(strict=True), ([self.filter], ""))
        self.filter.write_text("return {} -- edited\n", encoding="utf-8")
        self.assertIn("changed", self.check()[1])

    def test_a_path_that_is_not_there_is_reported(self):
        err = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(err):
            self.assertFalse(pdfmd.trust_lua([self.work / "nope"]))
        self.assertIn("no such file or folder", err.getvalue())


class LuaCLI(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-lua-cli-")).resolve()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.config = self.directory / "config" / "pdfmd"
        self.env = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": str(self.config.parent),
                    "APPDATA": str(self.config.parent)}
        self.env.pop("PDFMD_STRICT", None)
        (self.directory / "doc.md").write_text("---\ntitle: T\n---\n\nHi\n", encoding="utf-8")
        (self.directory / "doc.lua").write_text("function Para(p) return p end\n", encoding="utf-8")

    def run_pdfmd(self, *arguments):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=self.env)

    def report_folders(self):
        done = self.run_pdfmd("--show-config", "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout)["trusted_folders"]


class FolderCommands(LuaCLI):
    def test_trust_resolves_and_deduplicates_and_reports_both_sources(self):
        folder = self.directory / "work with spaces"
        folder.mkdir()
        for argument in (folder.name, str(folder / ".." / folder.name)):
            done = self.run_pdfmd("--trust", argument)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(len(done.stdout.splitlines()), 1, done.stdout)
            self.assertIn("Trusted folder", done.stdout)
        current = self.config / "trusted-folders.txt"
        self.assertEqual(current.read_text(encoding="utf-8"), f"{folder}\n")
        legacy = self.config / "trusted-lua-folders.txt"
        other = self.directory / "other"
        other.mkdir()
        retained = f"# keep this comment\r\n{other}\r\n".encode("utf-8")
        original = retained + f"{folder}\r\n{folder}\r\n".encode("utf-8")
        legacy.write_bytes(original)
        self.assertCountEqual(self.report_folders(), [
            {"folder": str(folder), "file": str(current)},
            {"folder": str(folder), "file": str(legacy)},
            {"folder": str(other), "file": str(legacy)},
        ])
        text = self.run_pdfmd("--show-config")
        self.assertEqual(text.returncode, 0, text.stdout + text.stderr)
        for file in (current, legacy):
            self.assertTrue(any(str(folder) in line and file.name in line for line in text.stdout.splitlines()), text.stdout)
        self.assertEqual(legacy.read_bytes(), original)
        folder.rmdir()
        done = self.run_pdfmd("--untrust", folder.name)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Removed trust", done.stdout)
        self.assertEqual(legacy.read_bytes(), retained)
        self.assertEqual(self.report_folders(), [{"folder": str(other), "file": str(legacy)}])
        repeat = self.run_pdfmd("--untrust", folder.name)
        self.assertEqual(repeat.returncode, 0, repeat.stdout + repeat.stderr)
        self.assertIn("was not listed", repeat.stdout)

    def test_untrust_absolutises_a_missing_relative_folder_before_resolving(self):
        self.config.mkdir(parents=True)
        missing = self.directory / "removed folder"
        listing = self.config / "trusted-folders.txt"
        listing.write_text(f"{missing}\n", encoding="utf-8")
        resolve = type(missing).resolve

        def legacy_resolve(path, *args, **kwargs):
            if path == Path(missing.name):
                return path  # Windows Python 3.9 can return a missing relative name as given.
            return resolve(path, *args, **kwargs)

        trust = pdfmd.load_package("pdfmd_config.trust")
        said = StringIO()
        # Python 3.10's pathlib saves its own reference to os.getcwd.
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.directory)
        with mock.patch.object(pdfmd, "config_root", return_value=self.config), \
                mock.patch.object(type(missing), "resolve", legacy_resolve), redirect_stdout(said):
            self.assertEqual(trust.folder_command(None, missing.name, remove=True), 0)
        self.assertIn("Removed trust", said.getvalue())
        self.assertEqual(listing.read_text(encoding="utf-8"), "")

    def test_trust_rejects_missing_and_non_folder_arguments(self):
        for arguments in ((), ("absent",), ("doc.md",), ("",)):
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd("--trust", *arguments)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("--trust", done.stderr)
        self.assertFalse((self.config / "trusted-folders.txt").exists())

    @unittest.skipIf(os.name == "nt", "Windows folder names cannot contain a line feed")
    def test_trust_rejects_a_folder_name_that_would_span_multiple_lines(self):
        folder = self.directory / "work\nother"
        folder.mkdir()
        done = self.run_pdfmd("--trust", folder.name)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertFalse((self.config / "trusted-folders.txt").exists())


@needs_pandoc(3, 1, 3)
class CommandLine(LuaCLI):
    def test_the_filter_always_runs_and_the_edit_is_noted_once(self):
        # the filter turns every paragraph into a shout, so we see whether it ran
        (self.directory / "doc.lua").write_text("function Para(p) return pandoc.Para{pandoc.Str('RAN')} end\n",
                                                encoding="utf-8")
        first = self.run_pdfmd("doc.md", "-t", "html")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("is new here", first.stdout)
        self.assertIn("RAN", (self.directory / "doc.html").read_text(encoding="utf-8"))
        self.assertNotIn("NOTE  doc.md: the Lua filter", self.run_pdfmd("doc.md", "-t", "html").stdout)
        (self.directory / "doc.lua").write_text("function Para(p) return pandoc.Para{pandoc.Str('RAN2')} end\n",
                                                encoding="utf-8")
        edited = self.run_pdfmd("doc.md", "-t", "html")
        self.assertIn("has changed since it last ran here", edited.stdout)
        self.assertIn("RAN2", (self.directory / "doc.html").read_text(encoding="utf-8"))

    def test_trust_lua_stops_the_notes_and_strict_then_runs_it(self):
        self.assertEqual(self.run_pdfmd("doc.md", "-t", "html", "--strict").returncode, 1)     # new: skipped, WARN
        trusted = self.run_pdfmd("--trust-lua", ".")
        self.assertEqual(trusted.returncode, 0, trusted.stdout + trusted.stderr)
        self.assertEqual((self.config / "trusted-folders.txt").read_text(encoding="utf-8"), f"{self.directory}\n")
        self.assertFalse((self.config / "trusted-lua-folders.txt").exists())
        done = self.run_pdfmd("doc.md", "-t", "html", "--strict")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("Lua filter", done.stdout + done.stderr)

    def test_strict_checks_both_user_lists_and_untrust_removes_the_folder(self):
        self.config.mkdir(parents=True)
        legacy = self.config / "trusted-lua-folders.txt"
        legacy.write_text(f"{self.directory}\n", encoding="utf-8")
        (self.directory / "doc.lua").write_text("function Para(p) return pandoc.Para{pandoc.Str('RAN')} end\n",
                                                encoding="utf-8")
        for command in (None, "--untrust", "--trust", "--untrust"):
            with self.subTest(command=command):
                if command:
                    changed = self.run_pdfmd(command, ".")
                    self.assertEqual(changed.returncode, 0, changed.stdout + changed.stderr)
                result = self.run_pdfmd("doc.md", "-t", "html", "--strict")
                if command == "--untrust":
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("was not run (--strict)", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("RAN", (self.directory / "doc.html").read_text(encoding="utf-8"))

    def test_document_and_folder_options_cannot_confer_folder_trust(self):
        folder_config = self.directory / ".pdfmd"
        folder_config.mkdir()
        for name in ("trusted-folders.txt", "trusted-lua-folders.txt"):
            (folder_config / name).write_text(f"{self.directory}\n", encoding="utf-8")
        options = ("  trust: .\n  trust-lua: .\n  strict: false\n"
                   "  trusted-folders: [.]\n  trusted-lua-folders: [.]\n")
        config = folder_config / "config.yaml"
        document = self.directory / "doc.md"
        for name, frontmatter, folder_options in (("document", "pdfmd-options:\n" + options, ""),
                                                  ("folder", "", "options:\n" + options)):
            with self.subTest(name=name):
                document.write_text(f"---\ntitle: T\n{frontmatter}---\n\nHi\n", encoding="utf-8")
                config.write_text("inherit: false\n" + folder_options, encoding="utf-8")
                done = self.run_pdfmd("doc.md", "-t", "html", "--strict")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("was not run (--strict)", done.stderr)
                self.assertEqual(self.report_folders(), [])


if __name__ == "__main__":
    unittest.main()
