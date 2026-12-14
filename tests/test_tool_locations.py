"""Tools that a Windows installer leaves off PATH (Tesseract, LibreOffice, Graphviz, Mermaid, Poppler): found by the config's
`options.<tool>-path`, else PATH, else the usual install folders, and used all the same. A fake Program Files tree built in a
temporary folder stands for the installs, with `sys.platform` set to win32, so the tests run the same on every system."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pdfmd  # noqa: E402


@unittest.skipUnless(shutil.which("pandoc") and os.name != "nt", "needs Pandoc and POSIX launchers")
class DocumentPins(unittest.TestCase):
    def test_each_batch_worker_uses_its_own_pandoc_and_doctor_names_the_winner(self):
        pandoc = shutil.which("pandoc")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            launchers = []
            for name in ("ordinary", "alternate"):
                program = root / name
                program.write_text(f"#!{sys.executable}\n"
                                   "import pathlib, subprocess, sys\n"
                                   f"if '--version' not in sys.argv: pathlib.Path({name + '.used'!r}).touch()\n"
                                   f"sys.exit(subprocess.call([{pandoc!r}, *sys.argv[1:]]))\n", encoding="utf-8")
                program.chmod(0o755)
                launchers.append(program)
                (root / (name + ".md")).write_text(
                    f"---\npdfmd-options: {{pandoc-path: '{program.as_posix()}'}}\n---\n\nExample.\n", encoding="utf-8")
            cli = [sys.executable, str(ROOT / "scripts/pdfmd")]
            done = subprocess.run([*cli, "--doctor", "ordinary.md", "--pandoc-path", str(launchers[1])],
                                  cwd=root, capture_output=True, encoding="utf-8")
            self.assertIn(f"{launchers[1]})  -- set by --pandoc-path", done.stdout)
            for name in ("ordinary", "alternate"):
                self.assertFalse((root / (name + ".used")).exists())
            done = subprocess.run([*cli, "ordinary.md", "alternate.md", "--jobs", "2", "--to", "html",
                                   "--allow-document-limits", "tool-paths",
                                   "--no-stamp", "--no-backup"], cwd=root, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertTrue((root / "ordinary.used").exists())
            self.assertTrue((root / "alternate.used").exists())


    def test_only_user_permissions_allow_document_pandoc_paths(self):
        pandoc = shutil.which("pandoc")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            project = root / "project"
            project.mkdir()
            bin_dir = root / "bin"
            bin_dir.mkdir()
            marker = project / "used"
            program = bin_dir / "custom-pandoc"
            program.write_text(f"#!{sys.executable}\n"
                               "from pathlib import Path\n"
                               "import subprocess, sys\n"
                               f"with Path({str(marker)!r}).open('a', encoding='utf-8') as log:\n"
                               "    if '--dump-args' in sys.argv:\n"
                               "        log.write('suffix probe\\n')\n"
                               "    if '-o' in sys.argv and any(arg.endswith('input.md') for arg in sys.argv):\n"
                               "        log.write('writer\\n')\n"
                               f"sys.exit(subprocess.call([{pandoc!r}, *sys.argv[1:]]))\n", encoding="utf-8")
            program.chmod(0o755)
            config = root / "config.yaml"
            env = {**os.environ, "PDFMD_CONFIG": str(config), "XDG_CONFIG_HOME": str(root / "config"),
                   "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]}
            source = project / "input.md"
            for name in ("settings", "settings.yaml"):
                (project / name).write_text("standalone: false\n", encoding="utf-8")

            def build(value, *flags):
                marker.unlink(missing_ok=True)
                options = pdfmd.yaml.safe_dump({"pdfmd-options": {"pandoc-path": value} if value is not None else {}})
                source.write_text(f"---\n{options}---\n\nExample.\n", encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), source, "-t", "html",
                                       "--defaults=settings", "--no-stamp", "--no-backup", *flags], cwd=project, env=env,
                                      capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                if marker.exists():
                    self.assertEqual(set(marker.read_text(encoding="utf-8").splitlines()), {"suffix probe", "writer"})
                return done.stderr

            denied = build(str(program))
            self.assertFalse(marker.exists())
            for advice in ("--allow-document-limits tool-paths", "allow-document-tool-paths", "--trust"):
                self.assertIn(advice, denied)
            build(program.name)
            self.assertTrue(marker.exists())
            build(str(program), "--allow-document-limits", "tool-paths")
            self.assertTrue(marker.exists())
            build("pandoc", "--pandoc-path", str(program))
            self.assertTrue(marker.exists())
            config.write_text(pdfmd.yaml.safe_dump({"options": {"pandoc-path": str(program)}}), encoding="utf-8")
            build(None)
            self.assertTrue(marker.exists())
            config.write_text("options: {allow-document-tool-paths: true}\n", encoding="utf-8")
            build(str(program))
            self.assertTrue(marker.exists())
            config.unlink()
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--trust", project],
                                  cwd=project, env=env, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            build(str(program))
            self.assertTrue(marker.exists())

    def test_pandoc_runs_the_renamed_typst_pin(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "input.md").write_text("Ordinary source.\n", encoding="utf-8")
            pin = root / "typst alternate"
            pin.write_text(f"#!{sys.executable}\n"
                           "import pathlib, sys\n"
                           "if '--version' in sys.argv:\n"
                           "    print('typst 0.13.0')\n"
                           "else:\n"
                           "    pathlib.Path('pinned.used').touch()\n"
                           "    pathlib.Path(sys.argv[-1]).write_bytes(b'%PDF-1.7')\n", encoding="utf-8")
            pin.chmod(0o755)
            cli = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "input.md", "-e", "typst",
                   "--typst-path", str(pin), "--no-stamp", "--no-backup", "--no-shrink"]
            done = subprocess.run(cli, cwd=root, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertTrue((root / "pinned.used").is_file())
            self.assertEqual((root / "input.pdf").read_bytes(), b"%PDF-1.7")

    def test_non_executable_pandoc_pins_fall_back_to_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "input.md").write_text("Ordinary source.\n", encoding="utf-8")
            invalid = root / "pandoc"
            invalid.write_text("This file is not executable.\n", encoding="utf-8")
            invalid.chmod(0o644)
            cli = [sys.executable, str(ROOT / "scripts/pdfmd"), "input.md", "--to", "html", "--no-stamp", "--no-backup"]
            for pin in (invalid, root):
                with self.subTest(pin=pin):
                    done = subprocess.run([*cli, "--pandoc-path", str(pin)], cwd=root, capture_output=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn("holds no pandoc; looking on PATH", done.stderr)
                    self.assertIn("Ordinary source.", (root / "input.html").read_text(encoding="utf-8"))

    def test_an_unpinned_batch_document_uses_the_original_path(self):
        pandoc = shutil.which("pandoc")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            alternate = root / "alternate bin" / "pandoc"
            alternate.parent.mkdir()
            marker = root / "unpinned.used"
            alternate.write_text(f"#!{sys.executable}\n"
                                 "import pathlib, subprocess, sys\n"
                                 "if any(pathlib.Path(arg).name.startswith('unpinned.') for arg in sys.argv[1:]):\n"
                                 f"    pathlib.Path({str(marker)!r}).touch()\n"
                                 f"sys.exit(subprocess.call([{pandoc!r}, *sys.argv[1:]]))\n", encoding="utf-8")
            alternate.chmod(0o755)
            for name in ("first", "second", "unpinned"):
                header = f"---\npdfmd-options: {{pandoc-path: '{alternate.as_posix()}'}}\n---\n\n" if name != "unpinned" else ""
                (root / (name + ".md")).write_text(header + "Example.\n", encoding="utf-8")
            cli = [sys.executable, str(ROOT / "scripts/pdfmd"), "first.md", "second.md", "unpinned.md", "--no-stamp", "--no-backup"]
            for jobs, writer in (("1", "html"), ("2", "html"), ("2", "html,plain")):
                with self.subTest(jobs=jobs, writer=writer):
                    marker.unlink(missing_ok=True)
                    done = subprocess.run([*cli, "--jobs", jobs, "--to", writer, "--allow-document-limits", "tool-paths"],
                                          cwd=root, capture_output=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertFalse(marker.exists(), done.stdout + done.stderr)

class ToolLocations(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config: dict = {}
        environment = {"ProgramFiles": str(self.root / "pf"), "ProgramW6432": str(self.root / "pf64"),
                       "ProgramFiles(x86)": str(self.root / "pf86"), "LOCALAPPDATA": str(self.root / "local"),
                       "APPDATA": str(self.root / "roaming"), "PDFMD_NO_APP_PATHS": "1", "PATH": str(self.root / "bin")}
        for patcher in (mock.patch.dict(os.environ, environment), mock.patch.object(pdfmd.sys, "platform", "win32"),
                        mock.patch.object(shutil, "which", lambda name, *, path=None: self.on_path.get(name)),
                        mock.patch.object(pdfmd, "config_options", lambda *args: self.config),
                        mock.patch.dict(pdfmd.TOOLS_FOUND, clear=True), mock.patch.object(pdfmd, "TOOL_WARNED", set())):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.on_path: dict[str, str] = {}

    def make(self, *parts: str) -> Path:
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return path

    def test_folder_and_metadata_path_options_yield_to_usable_names(self):
        from pdfmd_config import option_sources

        doc = self.make("project", "doc.md")
        meta = self.make("project", "metadata.yaml")
        folder = self.make("project", ".pdfmd", "config.yaml")
        doc.write_text("---\npdfmd-options: {pdf-engine: ['./custom', typst], "
                       "reader: 'readers/custom.lua+smart'}\n---\n", encoding="utf-8")
        meta.write_text("pdfmd-options: {pandoc-path: '../bin/pandoc', flavour: markdown}\n", encoding="utf-8")
        folder.write_text("options: {soffice-path: './bin', "
                          "flavour-overrides: {reader: './reader.lua', comments: true}}\n", encoding="utf-8")
        with redirect_stderr(io.StringIO()) as errors:
            layers = [options for _, options in option_sources(doc, [meta])]
        self.assertEqual(layers[0], {"pdf-engine": ["typst"]})
        self.assertEqual(layers[1], {"flavour": "markdown"})
        self.assertEqual(layers[2], {"flavour-overrides": {"comments": True}})
        for key in ("pdf-engine", "pandoc-path", "soffice-path"):
            self.assertIn(f"{key} can name a tool only by name", errors.getvalue())
        for key in ("reader", "flavour-overrides.reader"):
            self.assertIn(f"{key} needs permission to select a Lua reader", errors.getvalue())

    def test_each_tool_is_found_in_its_install_folder(self):
        wanted = {"tesseract": self.make("pf", "Tesseract-OCR", "tesseract.exe"),
                  "soffice": self.make("pf86", "LibreOffice", "program", "soffice.exe"),
                  "dot": self.make("local", "Programs", "Graphviz", "bin", "dot.exe"),
                  "poppler": self.make("pf64", "poppler-24.08.0", "Library", "bin", "pdftotext.exe"),
                  "mmdc": self.make("roaming", "npm", "mmdc.cmd")}
        for name, file in wanted.items():
            self.assertEqual(pdfmd.locate_tool(name), (str(file), "probe"), name)
        with mock.patch("pdfmd_engines.tools.soffice_limit", return_value=300):
            self.assertEqual(pdfmd.resolve_soffice(), str(wanted["soffice"]))

    def test_pandoc_typst_and_chrome_are_found_in_their_install_folders(self):
        wanted = {"pandoc": self.make("local", "Pandoc", "pandoc.exe"),
                  "typst": self.make("local", "Microsoft", "WinGet", "Packages", "Typst.Typst_x", "typst-x86_64-pc-windows-msvc",
                                     "typst.exe"),
                  "chrome": self.make("pf86", "Google", "Chrome", "Application", "chrome.exe")}
        for name, file in wanted.items():
            self.assertEqual(pdfmd.locate_tool(name), (str(file), "probe"), name)
        self.make("local", "Microsoft", "WinGet", "Links", "typst.exe")
        self.assertEqual(pdfmd.locate_tool("typst")[1], "probe")

    def test_hidden_tools_removes_pandoc_from_the_standard_install_folders(self):
        """A test that empties PATH to mean "no Pandoc" must also name the install folders: a CI runner puts Pandoc in
        %ProgramFiles%\\Pandoc, which is where pdfmd looks when PATH has none."""
        from env_support import hidden_tools
        pandoc = self.make("pf", "Pandoc", "pandoc.exe")
        empty = self.root / "nothing-installed"
        empty.mkdir()
        with mock.patch.dict(os.environ, {"PATH": ""}):
            self.assertEqual(pdfmd.locate_tool("pandoc"), (str(pandoc), "probe"))
            with mock.patch.dict(os.environ, hidden_tools(empty)):
                self.assertEqual(pdfmd.locate_tool("pandoc"), (None, ""))

    def test_a_named_chrome_is_the_browser_the_engines_use(self):
        chrome = self.make("mine", "chrome.exe")
        self.config = {"chrome-path": str(chrome.parent)}
        pdfmd.use_found_tools()
        self.assertEqual(os.environ["PDFMD_BROWSER"], str(chrome))
        self.assertNotIn(str(chrome.parent), os.environ["PATH"].split(os.pathsep))      # a browser's folder is not for PATH

    def test_layered_tool_paths_and_scopes(self):
        from pdfmd_engines.tools import tool_paths, pinned_program
        folder = self.make("folder", "pandoc.exe")
        metadata = self.make("metadata", "pandoc.exe")
        document = self.make("document", "pandoc.exe")
        cli = self.make("cli", "pandoc-alternate.exe")
        source = self.make("source.md")
        layers = [("document", {}), ("metadata.yaml", {}), ("folder settings", {"pandoc-path": str(folder.parent)})]
        original_path = os.environ["PATH"]
        with mock.patch.object(pdfmd, "option_sources", return_value=layers):
            for path, author, layer in ((folder, "folder settings", None), (metadata, "metadata.yaml", 1),
                                        (document, "document", 0), (cli, "--pandoc-path", None)):
                if layer is not None:
                    layers[layer][1]["pandoc-path"] = str(path)
                command_line = {"pandoc-path": str(cli)} if path == cli else {}
                with self.subTest(author=author), mock.patch.object(pdfmd, "TOOL_PATHS_CLI", command_line):
                    with tool_paths(source, []):
                        self.assertEqual(pinned_program("pandoc"), str(path))
                        self.assertIn(author, pdfmd.tool_note("pandoc"))
                        self.assertEqual(os.environ["PATH"].split(os.pathsep)[0], str(path.parent))
                    self.assertIsNone(pinned_program("pandoc"))
                    self.assertEqual(os.environ["PATH"], original_path)

    def test_windows_passes_over_an_extensionless_path_candidate(self):
        bad = self.make("bin", "pandoc")
        self.on_path["pandoc"] = str(bad)
        shown = io.StringIO()
        with redirect_stderr(shown):
            self.assertIsNone(pdfmd.which("pandoc"))
            valid = self.make("next", "pandoc.exe")
            os.environ["PATH"] += os.pathsep + str(valid.parent)
            self.assertEqual(pdfmd.which("pandoc"), str(valid))
            neighbour = self.make("bin", "pandoc.exe")
            self.assertEqual(pdfmd.which("pandoc"), str(neighbour))
        self.assertEqual(shown.getvalue().count(str(bad)), 1)
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(pdfmd.which("pandoc"), str(bad))

    def test_a_tool_on_path_is_used_before_a_folder(self):
        self.make("pf", "Graphviz", "bin", "dot.exe")
        self.on_path["dot"] = "elsewhere/dot.exe"
        self.assertEqual(pdfmd.locate_tool("dot"), ("elsewhere/dot.exe", "path"))

    def test_the_config_comes_before_path_and_takes_a_file_or_a_folder(self):
        file = self.make("mine", "bin", "dot.exe")
        self.on_path["dot"] = "elsewhere/dot.exe"
        self.config = {"dot-path": str(file)}
        self.assertEqual(pdfmd.locate_tool("dot"), (str(file), "key"))
        self.config = {"dot-path": str(file.parent)}
        self.assertEqual(pdfmd.locate_tool("dot"), (str(file), "key"))

    def test_poppler_is_named_by_its_folder_only(self):
        file = self.make("mine", "poppler", "pdftotext.exe")
        self.config = {"poppler-path": str(file.parent)}
        self.assertEqual(pdfmd.locate_tool("poppler"), (str(file), "key"))
        self.config = {"poppler-path": str(file)}
        with redirect_stderr(io.StringIO()):
            self.assertEqual(pdfmd.locate_tool("poppler"), (None, ""))

    def test_crop_uses_configured_tools_and_windows_ghostscript_names(self):
        from pdfmd_crop import tools
        gs = self.make("pf", "gs", "gs10.06.0", "bin", "gswin64c.exe")
        self.assertEqual(tools.find("ghostscript"), str(gs))
        gs = self.make("custom", "renamed-gs.exe")
        mupdf = self.make("custom", "mutool.exe")
        cairo = self.make("my-poppler", "pdftocairo.exe")
        self.config = {"ghostscript-path": str(gs), "mutool-path": str(mupdf.parent), "poppler-path": str(cairo.parent)}
        pdfmd.use_found_tools()
        self.assertEqual(tools.find("ghostscript"), str(gs))
        self.assertEqual(tools.find("mutool"), str(mupdf))
        self.assertEqual(tools.find("pdftocairo"), str(cairo))

        from pdfmd_engines.tools import tool_paths

        local_cairo = self.make("folder", "pdftocairo.exe")
        local_gs = self.make("folder", "custom-gs.exe")
        document = self.make("doc.md")
        options = [("document", {"ghostscript-path": str(local_gs), "poppler-path": str(local_cairo.parent)})]
        with mock.patch.object(pdfmd, "option_sources", return_value=options), tool_paths(document, []):
            self.assertEqual(tools.find("ghostscript"), str(local_gs))
            self.assertEqual(tools.find("pdftocairo"), str(local_cairo))
        self.assertEqual(tools.find("pdftocairo"), str(cairo))

    def test_a_stale_path_is_said_once_and_passed_over(self):
        self.config = {"tesseract-path": str(self.root / "gone")}
        self.on_path["tesseract"] = "elsewhere/tesseract.exe"
        shown = io.StringIO()
        with redirect_stderr(shown):
            self.assertEqual(pdfmd.locate_tool("tesseract"), ("elsewhere/tesseract.exe", "path"))
            pdfmd.locate_tool("tesseract")
        self.assertEqual(shown.getvalue().count("WARN  config: options.tesseract-path"), 1, shown.getvalue())
        self.assertIn("--tesseract-path", shown.getvalue())

    def test_nothing_is_probed_off_windows(self):
        self.make("pf", "Tesseract-OCR", "tesseract.exe")
        with mock.patch.object(pdfmd.sys, "platform", "linux"):
            self.assertEqual(pdfmd.locate_tool("tesseract"), (None, ""))

    def test_the_registry_probe_can_be_switched_off(self):
        with mock.patch.dict(os.environ, {"PDFMD_NO_APP_PATHS": "1"}):
            self.assertIsNone(pdfmd.app_path_file("soffice"))

    def test_a_found_folder_goes_on_path_behind_a_probe_and_in_front_of_a_key(self):
        probed = self.make("pf", "Tesseract-OCR", "tesseract.exe")
        named = self.make("mine", "dot.exe")
        soffice = self.make("pf", "LibreOffice", "program", "soffice.exe")
        self.config = {"dot-path": str(named.parent)}
        pdfmd.use_found_tools()
        entries = os.environ["PATH"].split(os.pathsep)
        self.assertEqual(entries[0], str(named.parent))
        self.assertEqual(entries[-1], str(probed.parent))
        self.assertNotIn(str(soffice.parent), entries)         # LibreOffice's folder has a python.exe and DLLs of its own
        self.assertEqual(pdfmd.TOOLS_FOUND["soffice"], (str(soffice), "probe"))

    def test_the_doctor_says_where_a_tool_was_found(self):
        probed = self.make("pf", "Tesseract-OCR", "tesseract.exe")
        self.config = {"dot-path": str(self.make("mine", "dot.exe").parent)}
        pdfmd.use_found_tools()          # the folders are on PATH now: the notes still say how they were found
        self.assertEqual(pdfmd.tool_note("tesseract"),
                         f"found at {probed.parent}, not on PATH (pdfmd uses it anyway)")
        self.assertEqual(pdfmd.tool_note("dot"), "set by options.dot-path")
        self.assertEqual(pdfmd.tool_note("d2"), "")


if __name__ == "__main__":
    unittest.main()
