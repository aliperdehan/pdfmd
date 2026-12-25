"""Trusted install settings, without downloads or changes to the system."""
from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402
from pdfmd_base import UsageError  # noqa: E402
import pdfmd_config as config  # noqa: E402
from pdfmd_config import limits  # noqa: E402


class Destinations(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.user = self.root / "user" / "config.yaml"
        self.system = self.root / "system" / "config.yaml"
        self.user.parent.mkdir()
        self.system.parent.mkdir()
        stack.enter_context(mock.patch.dict(os.environ, {
            "PDFMD_CONFIG": str(self.user), "PDFMD_DATA_DIR": "", "PDFMD_NO_SOFFICE": "1",
            "XDG_DATA_HOME": str(self.root), "LOCALAPPDATA": str(self.root)}))
        stack.enter_context(mock.patch.object(config, "install_config_path", return_value=self.system))
        pdfmd.load_config.cache_clear()
        stack.callback(pdfmd.load_config.cache_clear)
        stack.enter_context(limits.scope())

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *args],
                              cwd=self.root, capture_output=True, encoding="utf-8", timeout=30)

    def test_root_precedence_and_relative_paths(self):
        self.assertEqual(pdfmd.data_root(), self.root / "pdfmd")
        for path in (self.user, self.system):
            path.write_text("options:\n  data-dir: 'by config'\n", encoding="utf-8")
            pdfmd.load_config.cache_clear()
            self.assertEqual(pdfmd.data_root(), path.parent / "by config")
        os.environ["PDFMD_DATA_DIR"] = "$XDG_DATA_HOME/from_env"
        self.assertEqual(pdfmd.data_root(), self.root / "from_env")
        done = self.cli("--data-dir", "from flag", "--full-paths", "--install")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(str(self.root / "from flag" / "fonts"), done.stdout)
        self.assertFalse((self.root / "from flag").exists())
        os.environ["PDFMD_DATA_DIR"] = "~/example"
        self.assertEqual(pdfmd.data_root(), Path.home() / "example")

    def test_project_layers_cannot_redirect_installs(self):
        doc = self.root / "doc.md"
        meta = self.root / "meta.yaml"
        folder = self.root / ".pdfmd" / "config.yaml"
        folder.parent.mkdir()
        block = "pdfmd-options:\n  data-dir: other\n"
        doc.write_text("---\n" + block + "---\nBody", encoding="utf-8")
        meta.write_text(block, encoding="utf-8")
        folder.write_text("options:\n  data-dir: elsewhere\n", encoding="utf-8")
        with mock.patch("pdfmd_log.result_event") as event, contextlib.redirect_stderr(io.StringIO()):
            for _ in range(2):
                self.assertIsNone(pdfmd.first_pdfmd_option(doc, [meta], "data-dir"))
        self.assertCountEqual([call.args[4] for call in event.call_args_list
                               if call.args[2] == "install-dir-untrusted-source"], [doc, meta, folder])
        self.assertEqual(pdfmd.data_root(), self.root / "pdfmd")

    def test_dry_run_names_the_target_and_never_fetches(self):
        with mock.patch.object(pdfmd, "install_extra") as fetch, \
                mock.patch.object(sys, "argv", ["pdfmd", "--install", "typst", "--dry-run",
                                               "--full-paths", "--data-dir", str(self.root)]), \
                contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as result:
            pdfmd.run_main()
        self.assertEqual(result.exception.code, 0)
        fetch.assert_not_called()
        self.assertIn(str(self.root / "bin"), out.getvalue())
        self.assertFalse((self.root / "bin").exists())

    def test_destinations_stay_absolute_without_full_paths(self):
        for value in ("rel/path", (self.root / "absolute").as_posix(), "with spaces"):
            with self.subTest(value=value):
                expected = self.root / value / "fonts"
                for args in (("fonts:core", "--dry-run"), ("fonts",)):
                    done = self.cli("--install", *args, "--data-dir", value)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertIn(str(expected), done.stdout)
                self.assertFalse(expected.exists())

    def test_old_destination_note_keeps_the_absolute_spelling(self):
        from pdfmd_config.destinations import fallback
        old = Path.cwd() / "old fonts"
        with contextlib.redirect_stderr(io.StringIO()) as err:
            fallback(old)
        self.assertIn(str(old), err.getvalue())

    def test_ocr_plan_lists_the_files_the_installer_would_fetch(self):
        """v3.35.120: the named languages, then eng and osd; only a whole, recorded file is skipped."""
        from pdfmd_install.catalogue import table
        from pdfmd_unicode import tessdata

        sizes = {code: tessdata.LANGUAGES[code][1] for code in ("rus", "kaz", "eng", "osd")}
        folder = self.root / "ocr"
        folder.mkdir()
        for code, size in (("rus", sizes["rus"]), ("kaz", 5)):               # kaz: cut short
            with (folder / f"{code}.traineddata").open("wb") as file:
                file.truncate(size)
        (folder / tessdata.MANIFEST).write_text('{"languages": {"rus": {}, "kaz": {}}}', encoding="utf-8")
        before = sorted(folder.iterdir())
        with mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", {"ocr-data-dir": folder}), \
                mock.patch.object(tessdata, "_download", side_effect=AssertionError("network")):
            plan = table("ocr: Russian,kk,rus")
            rows = [line for line in plan.splitlines() if ".traineddata" in line]
            self.assertEqual(rows, [f"{code}.traineddata | {sizes[code]} | {folder} | {state}" for code, state in
                                    (("rus", "present (skip)"), ("kaz", "missing"), ("eng", "missing"), ("osd", "missing"))])
            self.assertIn(f"Total: {sum(sizes.values())} bytes    Missing: {sum(sizes.values()) - sizes['rus']} bytes", plan)
            self.assertEqual(table("ocr:eng").count("eng.traineddata"), 1)
            for bare in ("ocr", "ocr:"):
                self.assertNotIn("traineddata |", table(bare))
            with self.assertRaisesRegex(UsageError, "No Tesseract language called 'klingon'"):
                table("ocr:rus,klingon")
        self.assertEqual(sorted(folder.iterdir()), before)

    def test_font_plan_uses_catalogue_and_both_locations_without_writing(self):
        from pdfmd_install.catalogue import table
        from pdfmd_unicode import install

        old = pdfmd.fonts_directory()
        new = self.root / "new fonts"
        emoji = self.root / "pictures"
        packages = {
            "alpha": {"files": [{"name": "A.ttf", "size": 10}, {"name": "B.ttf", "size": 20}]},
            "emoji": {"files": [{"name": "E.ttf", "size": 30}]},
        }
        for folder, filename in ((new, "A.ttf"), (old, "B.ttf")):
            (folder / "alpha").mkdir(parents=True)
            (folder / "alpha" / filename).touch()
        with mock.patch.object(install, "PACKAGES", packages), mock.patch.object(install, "_download") as fetch, \
                mock.patch.dict(install.GROUPS, sample=("alpha", "emoji")), \
                mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", {"fonts-dir": new, "emoji-dir": emoji}):
            plan = table("fonts: Sample ,alpha")
            self.assertEqual(plan.count("A.ttf"), 1)
            self.assertIn(f"A.ttf | 10 | {new / 'alpha'} | present (skip)", plan)
            self.assertIn(f"B.ttf | 20 | {new / 'alpha'} | old default (skip) {old / 'alpha'}", plan)
            self.assertIn(f"E.ttf | 30 | {emoji / 'emoji'} | missing", plan)
            self.assertIn("Total: 60 bytes", plan)
            self.assertIn("Missing: 30 bytes", plan)
            self.assertFalse(emoji.exists())
            fetch.assert_not_called()

    def test_single_font_plan_does_not_guess_a_missing_size(self):
        from pdfmd_install.catalogue import table
        from pdfmd_unicode import install

        packages = {"alpha": {"files": [{"name": "A.ttf"}]}}
        with mock.patch.object(install, "PACKAGES", packages), mock.patch.object(install, "_download") as fetch:
            plan = table("fonts:alpha")
        self.assertIn(f"A.ttf | ? | {pdfmd.fonts_directory() / 'alpha'} | missing", plan)
        self.assertIn("Total: ?", plan)
        self.assertIn("Missing: ?", plan)
        fetch.assert_not_called()
        self.assertFalse(pdfmd.fonts_directory().exists())

    def test_bad_destination_stops_before_download(self):
        blocked = self.root / "occupied"
        blocked.touch()
        with mock.patch.dict(os.environ, PDFMD_DATA_DIR=str(blocked)), \
                mock.patch.object(pdfmd, "install_typst", return_value=True) as fetch, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertFalse(pdfmd.install_extra("typst"))
        fetch.assert_not_called()
        self.assertIn(str(blocked), err.getvalue())
        self.assertIn("data-dir", err.getvalue())

    def test_specific_paths_beat_the_flag_and_expand_from_each_config(self):
        self.user.write_text("options:\n  fonts-dir: faces\n", encoding="utf-8")
        self.system.write_text("options:\n  tools-dir: binaries\n", encoding="utf-8")
        with mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", {"data-dir": self.root / "elsewhere"}):
            self.assertEqual(pdfmd.tools_directory(), self.system.parent / "binaries")
            self.assertEqual(pdfmd.fonts_directory(), self.user.parent / "faces")
            os.environ["PDFMD_FONTS_DIR"] = "$XDG_DATA_HOME/other"
            self.assertEqual(pdfmd.fonts_directory(), self.root / "other")
        done = self.cli("--full-paths", "--fonts-dir", "mine", "--tools-dir", "here",
                        "--install", "core", "--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in ("mine", "here"):
            self.assertIn(str(self.root / name), done.stdout)
            self.assertFalse((self.root / name).exists())

    def test_check_whole_group_before_first_component(self):
        blocked = self.root / "blocked"
        blocked.touch()
        with mock.patch.dict(os.environ, PDFMD_FONTS_DIR=str(blocked), PDFMD_TOOLS_DIR=str(self.root / "new/bin")), \
                mock.patch("pdfmd.subprocess.run", return_value=mock.Mock(returncode=1, stderr="")) as pip, \
                contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(pdfmd.install_extra("core"))
        pip.assert_not_called()
        self.assertIn("fonts-dir", err.getvalue())
        self.assertIn(str(blocked), err.getvalue())
        self.assertTrue((self.root / "new/bin").is_dir())

    def test_windows_drive_spelling_is_preserved(self):
        value = r"D:\My tools\bin"
        with mock.patch.dict(os.environ, PDFMD_TOOLS_DIR=value):
            self.assertEqual(pdfmd.tools_directory(), Path.cwd() / value)

    def test_non_data_defaults_and_pinned_copies(self):
        from pdfmd_config.installed_styles import directory, pinned_style, save_style

        self.assertEqual(pdfmd.kits_install_directory(), self.user.parent / "kits")
        self.assertEqual(directory("template", "x").parent, pdfmd.config_root() / "templates/installed")
        self.assertEqual(directory("csl", "x").parent, pdfmd.cache_root() / "csl/installed")
        old_cache = pdfmd.cache_root()
        root = self.root / "moved"
        with mock.patch.dict(os.environ, PDFMD_DATA_DIR=str(root)):
            self.assertEqual(pdfmd.kits_install_directory(), root / "kits")
            for kind, name in (("template", "templates"), ("csl", "csl")):
                saved = save_style(kind, "x", "sample", "url", "1", "MIT", b"example")
                self.assertIn(root / name / "installed", saved.parents)
                self.assertEqual(pinned_style(kind, "x"), saved)
            self.assertEqual(pdfmd.cache_root(), old_cache)

    def test_each_install_folder_in_the_catalogue(self):
        flags = []
        for name in ("kits", "templates", "csl", "math", "ocr-data", "graphviz", "calibre", "typst", "diagram", "emoji"):
            flags.extend(["--" + name + "-dir", str(self.root / (name + " target"))])
        done = self.cli("--install", "--full-paths", *flags)
        self.assertEqual(done.returncode, 0, done.stderr)
        for path in flags[1::2]:
            self.assertIn(path, done.stdout)
            self.assertFalse(Path(path).exists())

    def test_specific_installers_use_the_overrides(self):
        from pdfmd_config.installed_styles import directory
        from pdfmd_install.destinations import targets

        with mock.patch.dict(os.environ, **{"PDFMD_" + name + "_DIR": str(self.root / name)
                                            for name in ("KITS", "TEMPLATES", "CSL", "OCR_DATA", "MATH", "GRAPHVIZ")}):
            self.assertEqual(pdfmd.kits_install_directory(), self.root / "KITS")
            self.assertEqual(pdfmd.tessdata_directory(), self.root / "OCR_DATA")
            for kind in ("csl", "template"):
                self.assertIn(self.root / ("CSL" if kind == "csl" else "TEMPLATES"), directory(kind, "x").parents)
            self.assertIn(("graphviz-dir", self.root / "GRAPHVIZ"), targets("diagram:dot"))
            for name in ("katex", "mathjax"):
                self.assertIn(("math-dir", self.root / "MATH" / name), targets("math:" + name))

    def test_no_folder_override_even_with_tool_permission(self):
        keys = ("fonts-dir", "tools-dir", "kits-dir", "templates-dir", "csl-dir",
                "math-dir", "ocr-data-dir", "graphviz-dir", "calibre-dir", "typst-dir", "diagram-dir", "emoji-dir",
                "python-dir", "pandoc-dir", "pikepdf-dir", "tui-dir", "translit-dir", "batchocr-dir")
        attempted = dict.fromkeys(keys, "elsewhere")
        with mock.patch("pdfmd_log.result_event") as event, contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", ("tool-paths",)):
            self.assertEqual(config.folder_options_safe(str(self.root / "config.yaml"), attempted), {})
        self.assertIn("install-dir-untrusted-source", [call.args[2] for call in event.call_args_list])

    def test_python_targets_are_versioned_and_selected_before_pip(self):
        version = f"{sys.version_info.major}.{sys.version_info.minor}"
        with mock.patch.dict(os.environ, PDFMD_DATA_DIR=str(self.root)), \
                mock.patch("pdfmd.subprocess.run", return_value=mock.Mock(returncode=0, stderr="")) as pip, \
                mock.patch.object(sys, "path", sys.path.copy()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pdfmd.own_python_folder(), self.root / "python" / version)
            for kind, key in (("tui", "tui-dir"), ("translit", "translit-dir")):
                with mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", {key: self.root / kind}):
                    self.assertTrue(pdfmd.install_extra(kind))
                    command = pip.call_args.args[0]
                    self.assertEqual(Path(command[command.index("--target") + 1]), self.root / kind / version)
                    self.assertIn(str(self.root / kind / version), sys.path)

    def test_python_kind_catalogue(self):
        flags = ("--pandoc-dir", "--pikepdf-dir", "--tui-dir", "--batchocr-dir", "--translit-dir", "--python-dir")
        done = self.cli("--install", "--full-paths", *(f"{flag}={flag[2:]}" for flag in flags))
        self.assertEqual(done.returncode, 0, done.stderr)
        for flag in flags:
            self.assertIn(str(self.root / flag[2:]), done.stdout)

    def test_python_lookup_and_child_process(self):
        from pdfmd_config.destinations import python_folder, use_python_folders

        with mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", {"batchocr-dir": self.root}), \
                mock.patch.object(pdfmd, "which", return_value=None), contextlib.ExitStack() as stack:
            os.environ.pop("PDFMD_BATCHOCR", None)
            folder = python_folder("batchocr")
            (folder / "batchocr").mkdir(parents=True)
            source = folder / "batchocr" / "__init__.py"
            source.touch()
            (folder / "batchocr" / "__main__.py").write_text("print('fixture')", encoding="utf-8")
            use_python_folders(stack)
            self.assertIn(str(folder), sys.path)
            with mock.patch("importlib.util.find_spec", return_value=mock.Mock(origin=str(source))):
                command = pdfmd.find_batchocr()
            # Exclude site-packages, as on a machine with only pdfmd's managed copy.
            done = subprocess.run([command[0], "-I", "-S", *command[1:]], cwd=self.root,
                                  capture_output=True, encoding="utf-8")
            self.assertEqual(done.stdout.strip(), "fixture", done.stderr)
        self.assertNotIn(str(folder), sys.path)

    def test_pandoc_selectors_are_never_abbreviated_destinations(self):
        tokens = ["--template", "name", "--csl=style.csl", "--data-dir", "data", "--defaults=d.yaml"]
        args, extra = pdfmd.build_parser().parse_known_args(["doc.md", *tokens])
        self.assertEqual(extra, tokens)
        self.assertIsNone(args.templates_dir)
        self.assertIsNone(args.csl_dir)
        self.assertEqual(args.data_dir, "data")

    def test_pinned_styles_prefer_new_then_old_and_note_once(self):
        from pdfmd_config.installed_styles import pinned_style, save_style

        with mock.patch.object(pdfmd, "cache_root", return_value=self.root / "cache"):
            old = save_style("csl", "house", "style.csl", "url", "1", "MIT", b"old")
            os.environ["PDFMD_DATA_DIR"] = str(self.root / "new")
            with contextlib.redirect_stderr(io.StringIO()), mock.patch("pdfmd_log.result_event") as event:
                self.assertEqual(pinned_style("csl", "house"), old)
                self.assertEqual(pinned_style("csl", "house"), old)
                self.assertEqual([c.args[2] for c in event.call_args_list], ["install-dir-fallback"])
                new = save_style("csl", "house", "style.csl", "url", "2", "MIT", b"new")
                self.assertEqual(pinned_style("csl", "house"), new)
                self.assertEqual(old.read_bytes(), b"old")

    def test_tool_search_and_note_only_for_an_old_hit(self):
        name = "example-tool.exe" if sys.platform == "win32" else "example-tool"
        old = pdfmd.tools_directory()
        new = self.root / "new"
        for folder in (old, new):
            folder.mkdir(parents=True)
            (folder / name).touch(mode=0o755)
        with mock.patch.dict(os.environ, PDFMD_TOOLS_DIR=str(new), PATH=""), \
                mock.patch("pdfmd_log.result_event") as event, contextlib.redirect_stderr(io.StringIO()):
            os.environ["PATH"] = os.pathsep.join(map(str, pdfmd.managed_tool_directories()))
            self.assertEqual(Path(pdfmd.which(name)), new / name)
            event.assert_not_called()
            (new / name).unlink()
            self.assertEqual(Path(pdfmd.which(name)), old / name)
            self.assertEqual(Path(pdfmd.which(name)), old / name)
            self.assertEqual([c.args[2] for c in event.call_args_list], ["install-dir-fallback"])

    def test_kit_math_and_ocr_fallback(self):
        kit = pdfmd.kits_install_directory() / "example" / ".kit"
        kit.parent.mkdir(parents=True)
        kit.write_text("name: example\n", encoding="utf-8")
        old = pdfmd.data_root() / "katex" / pdfmd.KATEX_VERSION
        old.mkdir(parents=True)
        for name in ("katex.min.js", "katex.min.css"):
            (old / name).touch()
        tess = pdfmd.tessdata_directory()
        os.environ["PDFMD_DATA_DIR"] = str(self.root / "new")
        os.environ.pop("TESSDATA_PREFIX", None)
        with contextlib.redirect_stderr(io.StringIO()), \
                mock.patch("pdfmd_unicode.tessdata.covers", side_effect=lambda folder, codes: folder == tess):
            self.assertEqual(pdfmd.find_kit("example", self.root, ["kpsewhich"]).path, kit)
            self.assertEqual(pdfmd.katex_folder(), old)
            self.assertEqual(pdfmd.tessdata_environment([])["TESSDATA_PREFIX"], str(tess))

    def test_specialised_program_and_emoji_folders(self):
        from pdfmd_install.destinations import targets

        paths = {key: self.root / key for key in ("typst-dir", "diagram-dir", "emoji-dir", "fonts-dir", "tools-dir")}
        with mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", paths), mock.patch.object(pdfmd, "which", return_value="node"):
            self.assertIn(("typst-dir", paths["typst-dir"]), targets("core"))
            self.assertIn(("tools-dir", paths["tools-dir"]), targets("cortex"))
            self.assertIn(("diagram-dir", paths["diagram-dir"]), targets("diagram:d2"))
            for folder in paths.values():
                folder.mkdir()
            self.assertIn(paths["typst-dir"], pdfmd.managed_tool_directories())
            self.assertIn(paths["diagram-dir"], pdfmd.managed_tool_directories())
            font = paths["emoji-dir"] / "emoji" / "NotoColorEmoji.ttf"
            font.parent.mkdir()
            font.touch()
            self.assertEqual(pdfmd.inkmd_emoji_font(), font)
            with mock.patch("pdfmd_unicode.install.install", return_value=[]) as install, \
                    mock.patch("pdfmd_unicode.install.uninstall") as remove, contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(pdfmd.install_extra("fonts:emoji,stix"))
                self.assertTrue(pdfmd.uninstall_fonts("emoji,stix"))
            for action in (install, remove):
                self.assertCountEqual([call.args for call in action.call_args_list],
                                      [(["emoji"], paths["emoji-dir"]), (["stix"], paths["fonts-dir"])])

    def test_every_install_kind_has_a_destination_or_is_a_group_or_system_install(self):
        from pdfmd_config.destinations import SETTINGS
        from pdfmd_install.catalogue import table
        from pdfmd_install.destinations import targets

        names = {"kit": "kits", "template": "templates", "eisvogel": "templates", "ocr": "ocr-data"}
        system = {"qpdf", "mutool", "mupdf", "ghostscript", "poppler"}
        self.assertTrue(system.issubset(pdfmd.INSTALL_KINDS))
        for kind in set(pdfmd.INSTALL_KINDS) - {"core", "full", "cortex"}:
            if kind in system:
                self.assertIn("installer chooses", table(kind))
                self.assertEqual(list(targets(kind)), [])
            else:
                self.assertIn(names.get(kind, kind) + "-dir", SETTINGS)
