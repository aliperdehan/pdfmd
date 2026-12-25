"""Issue 15: a TeX that is installed but not on PATH (Windows: C:\\texlive\\2026\\bin\\windows) is found all the same."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402
from pdfmd_engines import tools as engine_tools  # noqa: E402


def install(root: Path, year: str, arch: str, program: str = "lualatex.exe") -> Path:
    folder = root / year / "bin" / arch
    folder.mkdir(parents=True)
    (folder / program).write_text("", encoding="utf-8")
    return folder


class Finding(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="pdfmd-texbin-"))
        self.addCleanup(__import__("shutil").rmtree, self.root, True)

    def test_the_newest_year_wins(self):
        install(self.root, "2024", "windows")
        newest = install(self.root, "2026", "windows")
        install(self.root, "2025", "windows")
        self.assertEqual(pdfmd.find_tex_directory([str(self.root / "*" / "bin" / "*")]), newest)

    def test_a_folder_without_an_engine_is_not_taken(self):
        install(self.root, "2026", "windows", program="tlmgr.exe")
        self.assertIsNone(pdfmd.find_tex_directory([str(self.root / "*" / "bin" / "*")]))

    def test_a_named_folder_is_found_as_it_is(self):
        folder = install(self.root, "2026", "x86_64-linux", program="xelatex")
        self.assertEqual(pdfmd.find_tex_directory([str(folder)]), folder)

    def test_nothing_there_is_none(self):
        self.assertIsNone(pdfmd.find_tex_directory([str(self.root / "nope" / "*")]))

    def test_the_windows_places_include_texlive_and_miktex(self):
        patterns = " ".join(pdfmd.tex_install_patterns("windows", {"SystemDrive": "C:", "ProgramFiles": "C:\\Program Files",
                                                                   "LOCALAPPDATA": "C:\\Users\\a\\AppData\\Local"}))
        self.assertIn("texlive", patterns)
        self.assertIn("MiKTeX", patterns)


class Using(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="pdfmd-texbin-"))
        self.addCleanup(__import__("shutil").rmtree, self.root, True)
        self.folder = install(self.root, "2026", "windows")
        self.env = mock.patch.dict(os.environ, {"PATH": "/nowhere", "PDFMD_TEX_BIN": str(self.folder)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(setattr, pdfmd, "TEX_FOUND_AT", pdfmd.TEX_FOUND_AT)

    def test_with_no_tex_on_path_the_folder_goes_behind_it(self):
        pdfmd.TEX_FOUND_AT = None
        with mock.patch.object(pdfmd.shutil, "which", return_value=None):
            pdfmd.use_tex_install()
        self.assertEqual(pdfmd.TEX_FOUND_AT, self.folder)
        self.assertEqual(os.environ["PATH"], os.pathsep.join(["/nowhere", str(self.folder)]))

    def test_with_a_tex_on_path_nothing_is_changed(self):
        pdfmd.TEX_FOUND_AT = None
        os.environ.pop("PDFMD_TEX_BIN")
        with mock.patch.object(pdfmd.shutil, "which", return_value="/usr/bin/lualatex.exe" if sys.platform == "win32" else "/usr/bin/lualatex"):   # a bare name is an unusable PATH entry on Windows
            pdfmd.use_tex_install()
        self.assertIsNone(pdfmd.TEX_FOUND_AT)
        self.assertEqual(os.environ["PATH"], "/nowhere")


class NamedFolder(unittest.TestCase):
    """v3.35.118: the folder PDFMD_TEX_BIN names wins over a TeX on PATH, and one without an engine is reported."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="pdfmd-texbin-")).resolve()
        self.addCleanup(__import__("shutil").rmtree, self.root, True)
        suffix = ".exe" if os.name == "nt" else ""
        self.tools = self.folder("tools", "pandoc" + suffix)
        self.system = self.folder("system", "lualatex" + suffix)
        self.named = self.folder("texlive/2026/bin/arch", "lualatex" + suffix, "pandoc" + suffix)
        for patch in (mock.patch.dict(os.environ, {"PATH": os.pathsep.join(map(str, (self.tools, self.system)))}),
                      mock.patch.object(engine_tools, "TEX_AHEAD_OF", None),
                      mock.patch.object(engine_tools, "TEX_BIN_FAULT", None), mock.patch.object(pdfmd, "TOOL_WARNED", set())):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("PDFMD_TEX_BIN", None)
        self.addCleanup(setattr, pdfmd, "TEX_FOUND_AT", pdfmd.TEX_FOUND_AT)
        pdfmd.TEX_FOUND_AT = None

    def folder(self, name, *programs):
        folder = self.root / name
        folder.mkdir(parents=True)
        for program in programs:
            (folder / program).write_text("#!/bin/sh\n", encoding="utf-8")
            (folder / program).chmod(0o755)
        return folder

    def use(self, value):
        os.environ["PDFMD_TEX_BIN"] = str(value)
        errors = io.StringIO()
        with redirect_stderr(errors), mock.patch.object(engine_tools, "tex_install_patterns", return_value=[]):
            pdfmd.use_tex_install()
            pdfmd.use_tex_install()                  # an --install in the same run looks again
            for program in ("typst", "pandoc", "dot"):
                pdfmd.which(program)
            self.assertEqual(errors.getvalue(), "")  # said only when a TeX engine is looked for (a build to HTML needs none)
            for program in engine_tools.TEX_ENGINE_NAMES:
                pdfmd.which(program)
        return errors.getvalue()

    def test_it_wins_over_the_tex_on_path_and_no_other_program_moves(self):
        self.assertEqual(self.use(self.named), "")
        self.assertEqual(os.environ["PATH"], os.pathsep.join(map(str, (self.tools, self.named, self.system))))
        self.assertEqual(Path(pdfmd.which("lualatex")).parent, self.named)
        self.assertEqual(Path(pdfmd.which("pandoc")).parent, self.tools)
        self.assertEqual(pdfmd.TEX_FOUND_AT, self.named)
        self.assertEqual(engine_tools.TEX_AHEAD_OF, self.system)
        self.assertNotIn(str(self.named), [folder for folder, _ in engine_tools.tool_folders_off_path()])

    def test_a_pattern_and_a_folder_with_brackets_are_both_found(self):
        self.use(self.root / "texlive" / "*" / "bin" / "*")
        self.assertEqual(pdfmd.TEX_FOUND_AT, self.named)
        odd = self.folder("tex [new]", self.system.joinpath(next(self.system.iterdir())).name)
        self.use(odd)
        self.assertEqual(pdfmd.TEX_FOUND_AT, odd)

    def test_the_home_folder_can_be_written_as_a_tilde(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root)}):
            self.use("~/texlive/2026/bin/arch")
        self.assertEqual(pdfmd.TEX_FOUND_AT, self.named)

    def test_the_folder_already_used_changes_nothing(self):
        before = os.environ["PATH"]
        self.assertEqual(self.use(self.system), "")
        self.assertEqual(os.environ["PATH"], before)
        self.assertIsNone(pdfmd.TEX_FOUND_AT)

    def test_a_folder_without_an_engine_is_said_once_and_path_is_kept(self):
        before = os.environ["PATH"]
        for value, why in ((self.tools, "holds none of lualatex"), (self.root / "nowhere", "is not a folder")):
            pdfmd.TOOL_WARNED.clear()
            shown = self.use(value)
            self.assertEqual(shown.count("WARN  PDFMD_TEX_BIN: "), 1, shown)
            self.assertIn(why, shown)
            self.assertEqual(os.environ["PATH"], before)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_build_without_tex_says_nothing_and_a_pdf_says_it_once(self):
        """Also with `-o -`, where a second pdfmd does the build."""
        pandoc = str(Path(shutil.which("pandoc")).parent)
        (self.root / "a.md").write_text("# A\n", encoding="utf-8")
        env = {**os.environ, "PATH": os.pathsep.join((pandoc, os.defpath)), "PDFMD_TEX_BIN": str(self.tools), "PDFMD_NO_PROMPT": "1"}
        for arguments, count in ((("-t", "html", "-o", "-"), 0), (("-t", "html", "-o", "a.html"), 0),
                                 (("--dry-run", "--json"), 1), (("-e", "xelatex", "-o", "-"), 1)):
            with self.subTest(arguments=arguments):
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "a.md", *arguments], cwd=self.root, env=env,
                                      stdin=subprocess.DEVNULL, capture_output=True)
                self.assertEqual((done.stdout + done.stderr).count(b"WARN  PDFMD_TEX_BIN: "), count, done.stderr)

    def test_an_empty_value_is_no_value(self):
        self.assertEqual(self.use("  "), "")
        self.assertIsNone(pdfmd.TEX_FOUND_AT)

    def test_doctor_says_which_tex_was_put_first(self):
        self.use(self.named)
        shown = io.StringIO()
        with redirect_stdout(shown):
            pdfmd.doctor_report()
        self.assertIn(f"TeX named by PDFMD_TEX_BIN: {self.named}; pdfmd uses it before the one on PATH ({self.system})", shown.getvalue())


if __name__ == "__main__":
    unittest.main()
