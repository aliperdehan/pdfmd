"""v3.28.42: `-e typst,calibre,lualatex` is an ordered list of what to try; `pandoc` is every engine Pandoc drives; a front
matter or config `pdf-engine:` takes the same list (a comma string or a YAML list)."""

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

import pdfmd  # noqa: E402


def setUpModule():
    """The default chain must not depend on which engine cards' programs happen to be installed."""
    patcher = mock.patch.object(pdfmd, "registered_cards", lambda: {})
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


class Chain(unittest.TestCase):
    def select(self, requested, installed=("pandoc", "lualatex", "xelatex", "typst", "weasyprint"), calibre="/opt/bin/ebook-convert",
               presentation=False, browsers=None):
        browsers = browsers or {}
        with mock.patch.object(pdfmd, "which", lambda name: f"/opt/bin/{name}" if name in installed else None), \
                mock.patch.object(pdfmd, "resolve_calibre", lambda: calibre), \
                mock.patch.object(pdfmd, "resolve_soffice", lambda: None), \
                mock.patch("pdfmd_direct.find_browser", lambda name, which=None: browsers.get(name)), \
                mock.patch("pdfmd_kits.engine.find_program", return_value=None):
            return pdfmd.select_engines(requested, presentation)

    def test_the_order_written_is_the_order_tried(self):
        self.assertEqual(self.select("typst,calibre,lualatex"), ["typst", "calibre", "lualatex"])
        self.assertEqual(self.select("lualatex, typst"), ["lualatex", "typst"])

    def test_a_family_and_the_word_pandoc_expand_in_place_and_nothing_is_tried_twice(self):
        self.assertEqual(self.select("typst,tex,lualatex"), ["typst", "lualatex", "xelatex"])
        self.assertEqual(self.select("calibre,pandoc"), ["calibre", "lualatex", "xelatex", "typst", "weasyprint"])
        self.assertEqual(self.select("pandoc"), ["lualatex", "xelatex", "typst", "weasyprint"])         # never Calibre

    def test_the_name_windows_shows_works_too(self):
        # `-e lualatex.exe` (v3.30.32): a trailing .exe is the same engine, alone or in a list; a path is left as it is
        self.assertEqual(self.select("lualatex.exe"), ["lualatex"])
        self.assertEqual(self.select("lualatex.EXE"), ["lualatex"])
        self.assertEqual(self.select("typst.exe,lualatex.EXE"), ["typst", "lualatex"])
        with self.assertRaises(SystemExit) as caught:
            self.select("/opt/bin/nothing.exe")
        self.assertIn("/opt/bin/nothing.exe", str(caught.exception))

    def test_named_means_named(self):
        # an engine that is installed but not in the list is not tried
        chain = self.select("typst,lualatex")
        self.assertNotIn("weasyprint", chain)
        self.assertNotIn("xelatex", chain)

    def test_a_word_that_cannot_run_is_passed_over_with_a_note_unless_nothing_can(self):
        shown = io.StringIO()
        with contextlib.redirect_stderr(shown):
            self.assertEqual(self.select("calibre,lualatex", calibre=None), ["lualatex"])
        self.assertEqual(
            shown.getvalue(),
            "NOTE  --engine: calibre: --engine requested Calibre, but its ebook-convert was not found (on PATH, in "
            "calibre.app or in Calibre2 under Program Files). Install Calibre: `pdfmd --install calibre`, "
            "`brew install --cask calibre`, `winget install calibre.calibre`, your package manager, or calibre-ebook.com.; "
            "the next in the list is tried\n",
        )
        with self.assertRaises(SystemExit) as raised:
            self.select("calibre,prince", calibre=None)
        self.assertIn("none of it can run", str(raised.exception))

    def test_slides_keep_only_the_engines_beamer_can_use(self):
        self.assertEqual(self.select("typst,lualatex", presentation=True), ["lualatex"])

    def test_one_engine_and_no_request_are_what_they_were(self):
        self.assertEqual(self.select("typst"), ["typst"])
        self.assertEqual(self.select(None, calibre=None), ["lualatex", "xelatex", "typst", "weasyprint"])
        self.assertEqual(self.select(None), ["lualatex", "xelatex", "typst", "weasyprint", "calibre"])      # v3.29.1: a last resort
        self.assertEqual(self.select("html"), ["weasyprint"])


class PandocsSpelling(unittest.TestCase):
    """v3.35.197: `--pdf-engine` was only passed on to Pandoc, so a `.tex` file and a build with the cache were made by LuaLaTeX without a word."""

    def parsed(self, *words):
        return pdfmd.build_parser().parse_known_args([*words, "a.md"])

    def test_it_is_the_engine_option_and_nothing_of_it_goes_to_pandoc(self):
        for words in (["--pdf-engine", "xelatex"], ["--pdf-engine=xelatex"], ["-e", "xelatex"], ["-e", "typst", "--pdf-engine", "xelatex"], ["--pdf-engine=typst", "-e", "xelatex"]):
            with self.subTest(words):
                named, extras = self.parsed(*words)
                self.assertEqual((named.engine, extras), ("xelatex", []))

    def test_its_options_still_go_to_pandoc(self):
        for words in (["--pdf-engine-opt=-shell-escape"], ["--pdf-engine-opt", "-shell-escape"]):
            with self.subTest(words):
                named, extras = self.parsed("--pdf-engine=xelatex", *words)
                self.assertEqual((named.engine, extras), ("xelatex", words))

    def test_a_program_named_by_a_path_is_found_from_another_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder).resolve() / "bin" / "xelatex"
            program.parent.mkdir()
            program.write_text("", encoding="utf-8")
            before = Path.cwd()
            os.chdir(folder)
            try:
                for option in ("-e", "--pdf-engine"):
                    self.assertEqual(Path(self.parsed(option, os.path.join("bin", "xelatex"))[0].engine).resolve(), program)
                self.assertEqual(self.parsed("-e", "bin/none")[0].engine, "bin/none")
                self.assertEqual(self.parsed("-e", "xelatex")[0].engine, "xelatex")
            finally:
                os.chdir(before)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("lualatex") and shutil.which("xelatex"), "needs Pandoc, LuaLaTeX and XeLaTeX")
    def test_a_tex_file_and_a_cached_build_use_it(self):
        with tempfile.TemporaryDirectory() as folder:
            tex, md = Path(folder) / "t.tex", Path(folder) / "m.md"
            tex.write_text("\\documentclass{article}\\begin{document}Hello\\end{document}\n", encoding="utf-8")
            md.write_text("Hello.\n", encoding="utf-8")
            for source, more in ((tex, []), (md, ["--cache"])):
                with self.subTest(source.name):
                    done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), str(source), "--pdf-engine", "xelatex", *more], capture_output=True, text=True, encoding="utf-8", errors="replace")
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertIn("(xelatex)", done.stdout + done.stderr)
                    self.assertNotIn(b"LuaTeX", source.with_suffix(".pdf").read_bytes())


class OldTypst(unittest.TestCase):
    """v3.33.62: a Typst older than 0.12 counts as a missing engine, with a line that says why."""

    def select(self, requested, version=(0, 11, 1), **kwargs):
        with mock.patch.object(pdfmd, "typst_version", return_value=version):
            return Chain.select(self, requested, **kwargs)

    def test_named_alone_it_stops_with_one_line(self):
        for word in ("typst", "6"):
            with self.subTest(word), self.assertRaises(SystemExit) as raised:
                self.select(word)
            said = str(raised.exception)
            self.assertTrue(said.startswith("Typst 0.11.1 is older than 0.12, which pdfmd needs: update it ("), said)
            self.assertIn("`pdfmd --install typst`", said)
            self.assertNotIn("\n", said)

    def test_in_a_list_the_next_is_tried_with_a_note(self):
        shown = io.StringIO()
        with contextlib.redirect_stderr(shown):
            self.assertEqual(self.select("typst,lualatex"), ["lualatex"])
        self.assertIn("NOTE  --engine: typst: Typst 0.11.1 is older than 0.12", shown.getvalue())
        self.assertIn("the next in the list is tried", shown.getvalue())

    def test_a_current_one_or_none_that_says_a_version_is_used(self):
        for version in ((0, 12), (0, 12, 0), (0, 15, 1), (0,)):
            with self.subTest(version):
                self.assertEqual(self.select("typst", version=version), ["typst"])

    def test_the_automatic_chain_keeps_it_for_the_build_to_pass_over(self):
        with mock.patch.object(pdfmd, "typst_version", side_effect=AssertionError("not asked")):
            self.assertEqual(Chain.select(self, None, calibre=None), ["lualatex", "xelatex", "typst", "weasyprint"])

    def test_pdfmds_own_typst_is_replaced_by_its_installer(self):
        own = str(pdfmd.tools_directory() / "typst")
        with mock.patch.object(pdfmd, "typst_version", return_value=(0, 11)), mock.patch.object(pdfmd, "which", lambda name: own):
            self.assertEqual(pdfmd.pdfmd_install.typst_too_old(),
                             "Typst 0.11 is older than 0.12, which pdfmd needs: `pdfmd --install typst` puts a current one in its place")


@unittest.skipUnless(sys.platform != "win32" and pdfmd.which("pandoc"), "needs Pandoc and a shell script as a program")
class OldTypstThroughPdfmd(unittest.TestCase):
    def test_an_automatic_old_typst_is_skipped_without_announcing_a_try(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "d.md"
            source.write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
            shown = io.StringIO()
            with mock.patch.object(pdfmd, "typst_version", return_value=(0, 11, 1)), \
                    mock.patch.object(pdfmd, "convert_via_soffice_bridge",
                                      return_value=subprocess.CompletedProcess(["soffice"], 1, "", "cannot run")), \
                    mock.patch.dict(pdfmd.BUILD), contextlib.redirect_stderr(shown):
                result = pdfmd._convert_one_core(source, None, False, "", ["soffice", "typst"], [], None, [],
                                                no_auto=["font"], cache_cli=False, skip_stamp=True)
            self.assertFalse(result[1])
            self.assertIn("SKIP  ", shown.getvalue())
            self.assertIn("Typst 0.11.1 is older than 0.12", shown.getvalue())
            self.assertNotIn("trying typst", shown.getvalue())

    def test_a_typst_that_says_0_11_stops_the_build_before_it_runs(self):
        import os
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "bin").mkdir()
            fake = base / "bin" / "typst"
            fake.write_text('#!/bin/sh\nif [ "$1" = "--version" ]; then echo "typst 0.11.1 (5011510d)"; exit 0; fi\n'
                            'echo "typst ran" >&2; exit 1\n', encoding="utf-8")
            fake.chmod(0o755)
            (base / "d.md").write_text("---\ntitle: T\nindent: true\n---\n\nText.\n", encoding="utf-8")
            env = {**os.environ, "PATH": f"{base / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}", "PDFMD_NO_PROMPT": "1"}
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "-e", "typst", "--no-stamp"], cwd=base,
                                  capture_output=True, text=True, encoding="utf-8", env=env, stdin=subprocess.DEVNULL)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("Typst 0.11.1 is older than 0.12, which pdfmd needs: update it (", done.stderr)
            self.assertNotIn("typst ran", done.stderr)
            self.assertFalse((base / "d.pdf").exists())


class Automatic(unittest.TestCase):
    """v3.29.1: with no -e, the browsers and Calibre are last resorts, ahead of LibreOffice."""

    def chain(self, installed, calibre="/opt/bin/ebook-convert", browsers=None, soffice=None):
        with mock.patch.object(pdfmd, "which", lambda name: f"/opt/bin/{name}" if name in installed else None), \
                mock.patch.object(pdfmd, "resolve_calibre", lambda: calibre), \
                mock.patch.object(pdfmd, "resolve_soffice", lambda: soffice), \
                mock.patch("pdfmd_direct.find_browser", lambda name, which=None: (browsers or {}).get(name)), \
                mock.patch("pdfmd_kits.engine.find_program", return_value=None):
            return pdfmd.select_engines(None, False)

    def test_they_come_after_the_numbered_engines_and_before_libreoffice(self):
        installed = ("pandoc", "lualatex", "typst", "weasyprint")
        self.assertEqual(self.chain(installed, browsers={"edge": "/e", "brave": "/b"}),
                         ["lualatex", "typst", "weasyprint", "edge", "brave", "calibre"])
        self.assertEqual(self.chain(installed, browsers={"chrome": "/c"}, soffice="/opt/bin/soffice"),
                         ["lualatex", "typst", "weasyprint", "chrome", "calibre", "soffice"])

    def test_nothing_changes_where_they_are_not_installed(self):
        installed = ("pandoc", "lualatex", "typst")
        self.assertEqual(self.chain(installed, calibre=None), ["lualatex", "typst"])

    def test_slides_never_use_them_and_pandoc_means_the_numbered_ones_only(self):
        installed = ("pandoc", "lualatex", "typst", "weasyprint")
        with mock.patch.object(pdfmd, "which", lambda name: f"/opt/bin/{name}" if name in installed else None), \
                mock.patch.object(pdfmd, "resolve_calibre", lambda: "/c"), \
                mock.patch.object(pdfmd, "resolve_soffice", lambda: None), \
                mock.patch("pdfmd_direct.find_browser", lambda name, which=None: "/b"):
            self.assertEqual(pdfmd.select_engines(None, True), ["lualatex"])
            self.assertEqual(pdfmd.select_engines("pandoc", False), ["lualatex", "typst", "weasyprint"])


class Settings(unittest.TestCase):
    def engine(self, front: str, config: dict | None = None) -> str | None:
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / "d.md"
            md.write_text(f"---\n{front}---\n\nText.\n", encoding="utf-8")
            with mock.patch.object(pdfmd, "config_options", lambda *a: config or {}):
                return pdfmd.frontmatter_engine(md)

    def test_a_list_or_a_comma_string_in_pdfmd_options(self):
        self.assertEqual(self.engine("pdfmd-options:\n  pdf-engine: [typst, lualatex]\n"), "typst,lualatex")
        self.assertEqual(self.engine("pdfmd-options:\n  engine: typst, lualatex\n"), "typst, lualatex")
        self.assertEqual(self.engine("pdfmd-options:\n  pdf-engine: lualatex\n"), "lualatex")

    def test_the_older_top_level_key_and_the_config_take_a_list_too(self):
        self.assertEqual(self.engine("pdf-engine: [typst, lualatex]\n"), "typst, lualatex")
        self.assertEqual(self.engine("title: T\n", {"pdf-engine": ["typst", "lualatex"]}), "typst,lualatex")

    def test_global_metadata_engine_is_below_folder_and_install_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            directory = root / "project"
            directory.mkdir()
            doc = directory / "d.md"
            doc.write_text("Text.\n", encoding="utf-8")
            global_file = root / "global.yaml"
            global_file.write_text("pdf-engine: typst\n", encoding="utf-8")
            local_file = root / "local.yaml"
            local_file.write_text("engine: xelatex\n", encoding="utf-8")
            project = directory / ".pdfmd"
            project.mkdir()
            (project / "config.yaml").write_text("options: {engine: lualatex}\n", encoding="utf-8")
            cfg = pdfmd.load_package("pdfmd_config")
            with mock.patch.object(pdfmd, "is_global_metadata", side_effect=lambda path: path == global_file), \
                    mock.patch.object(cfg, "global_option_layers", return_value=[
                        ("per-install", root / "install.yaml", {"pdf-engine": "pdflatex"}),
                        ("user", root / "user.yaml", {"pdf-engine": "weasyprint"}),
                    ]) as installed, mock.patch.object(pdfmd, "config_options",
                                                       return_value={"pdf-engine": "weasyprint"}):
                self.assertEqual(pdfmd.frontmatter_engine(doc, [global_file]), "lualatex")
                self.assertEqual(pdfmd.frontmatter_engine(doc, [local_file, global_file]), "xelatex")
                other = root / "d.md"
                other.write_text("Text.\n", encoding="utf-8")
                self.assertEqual(pdfmd.frontmatter_engine(other, [global_file]), "pdflatex")
                installed.return_value = []
                self.assertEqual(pdfmd.frontmatter_engine(other, [global_file]), "typst")


if __name__ == "__main__":
    unittest.main()
