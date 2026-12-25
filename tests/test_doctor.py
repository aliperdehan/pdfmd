"""`pdfmd --doctor`: the one-page report, on a machine with everything missing and on this one."""

from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent


def doctor(path: str, home: str, *extra: str, kits=()) -> subprocess.CompletedProcess:
    # The tools under test may all be absent; fontconfig still avoids a slow scan of macOS font collections.
    if sys.platform == "darwin" and (fontconfig := shutil.which("fc-list")) and not shutil.which("fc-list", path=path):
        fonts = Path(home) / "font-tools"
        fonts.mkdir(exist_ok=True)
        if not (fonts / "fc-list").is_file():
            (fonts / "fc-list").symlink_to(fontconfig)
        path = os.pathsep.join((path, str(fonts)))
    config = Path(home) / "config.yaml"
    config.write_text(f"options: {{soffice-timeout: 0}}\nkits: {json.dumps(list(kits))}\n", encoding="utf-8")
    environment = {**os.environ, "PATH": path, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": str(config),
                   "XDG_CONFIG_HOME": home, "XDG_CACHE_HOME": home, "XDG_DATA_HOME": home,
                   "LOCALAPPDATA": home, "APPDATA": home, "PDFMD_NO_APP_PATHS": "1", "PDFMD_CALIBRE": "",
                   "ProgramFiles": home, "ProgramW6432": home, "ProgramFiles(x86)": home}      # no tool turns up in a Windows install folder
    return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--doctor", *extra], env=environment,
                          capture_output=True, text=True, encoding="utf-8")


class DoctorTests(unittest.TestCase):
    def test_json_names_missing_tools_and_preserves_the_exit_status(self):
        with tempfile.TemporaryDirectory() as directory:
            empty = Path(directory) / "empty"
            empty.mkdir()
            result = doctor(str(empty), directory, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(set(data), {"format", "version", "pdfmd", "checks", "tools", "missing"})
        needs = {row["need"]: row for row in data["missing"]}
        self.assertTrue(all(set(row) == {"need", "why", "cmd"} for row in data["missing"]))
        self.assertEqual(needs["pandoc"]["cmd"], "pdfmd --install pandoc")
        self.assertIn("built-in renderer", needs["pandoc"]["why"])
        self.assertIn("tesseract", needs)
        self.assertEqual((data["format"], data["version"]), ("pdfmd-doctor", 1))
        checks = {check["id"]: check for check in data["checks"]}
        self.assertEqual(len(checks), len(data["checks"]))
        self.assertEqual(checks["pandoc"], {"id": "pandoc", "status": "warn", "message": "pandoc"})
        self.assertTrue(all(check["status"] in {"ok", "warn", "fail", "info"} for check in checks.values()))
        tools = {tool["name"]: tool for tool in data["tools"]}
        self.assertEqual(tools["pandoc"], {"name": "pandoc", "found": False, "path": None, "version": None, "source": None})
        for name in ("ghostscript", "mutool", "pdftocairo", "pdftoppm", "sips", "pypdfium2", "Pillow"):
            self.assertIn(name, tools)
        self.assertIn("pdf-ink-chain", checks)
        self.assertEqual(checks["engine-card:wordcraft-cli"]["status"], "warn")
        self.assertIn("wordcraft-cli is not installed", checks["engine-card:wordcraft-cli"]["message"])

    def test_text_and_json_explain_the_named_chain_and_missing_converter(self):
        with tempfile.TemporaryDirectory() as directory:
            config_card = Path(directory) / "configured"
            config_card.mkdir()
            (config_card / ".kit").write_text(
                "kit-format: 2\nkind: engine\nname: to-odt\n"
                "engine:\n  program: docx-to-odt\n  command: [convert, '{in}', '{out}']\n"
                "  takes: docx\n  gives: odt\n  rank: 20\n", encoding="utf-8")
            args = ("-e", "inkmd")
            text = doctor(directory, directory, *args, kits=[str(config_card)])
            structured = doctor(directory, directory, *args, "--json", kits=[str(config_card)])
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertEqual(structured.returncode, 0, structured.stderr)
        checks = {row["id"]: row["message"] for row in json.loads(structured.stdout)["checks"]}
        for name, expected in (
            ("pdf-engine-position:inkmd", "1. inkmd (named by you in -e / pdf-engine)"),
            ("engine-card:to-odt", "to-odt: converter card (docx to odt), docx-to-odt is not installed"),
        ):
            self.assertIn(expected, text.stdout)
            self.assertIn(expected, checks[name])

    def test_with_nothing_on_path_it_names_what_to_install(self):
        with tempfile.TemporaryDirectory() as directory:
            empty = Path(directory) / "empty"
            empty.mkdir()
            result = doctor(str(empty), directory)
            text = result.stdout
            self.assertIn("SVG converter chain: rsvg-convert -> inkscape -> cairosvg -> svglib -> soffice -> typst -> resvg", text)
            self.assertIn("SVG images and diagrams to PDF/PNG:", text)
            self.assertIn("pdfmd --install diagram:resvg", text)
            self.assertIn("MISS  pandoc", text)
            self.assertIn("wordcraft-cli is not installed", text)
            self.assertIn("pdfmd --install pandoc", text)
            self.assertIn("MISS  tesseract", text)
            self.assertIn("thing(s) to fix", text)
            self.assertEqual(result.returncode, 0, result.stderr)   # a PDF can still be made

    def test_shallow_report_names_the_test_compile_command(self):
        with tempfile.TemporaryDirectory() as directory:
            text = doctor(os.environ.get("PATH", ""), directory).stdout
            self.assertIn("--doctor --deep", text)
            self.assertIn("test-compile", text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_document_tool_discovery_respects_metadata_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "docs"
            root.mkdir()
            source = root / "note.md"
            source.write_text("Example.\n", encoding="utf-8")
            metadata = root / "metadata.yaml"
            pandoc = Path(shutil.which("pandoc")).resolve()
            metadata.write_text(f"pdfmd-options: {{pandoc-path: {json.dumps(pandoc.as_posix())}}}\n", encoding="utf-8")

            def pandoc_check(*extra):
                result = doctor(os.environ.get("PATH", ""), directory, "--json", str(source),
                                "--allow-document-limits", "tool-paths", *extra)
                self.assertEqual(result.returncode, 0, result.stderr)
                checks = json.loads(result.stdout)["checks"]
                return next(check["message"] for check in checks if check["id"] == "pandoc")

            pin = "set by metadata.yaml (pandoc-path)"
            self.assertIn(pin, pandoc_check())
            self.assertNotIn(pin, pandoc_check("--no-auto", "metadata"))
            self.assertIn(pin, pandoc_check("--no-auto", "metadata", "-y", str(metadata)))
            source.write_text("---\npdfmd-options: {auto: {metadata: explicit-only}}\n---\n\nExample.\n", encoding="utf-8")
            self.assertNotIn(pin, pandoc_check())

    def test_the_sections_are_there(self):
        with tempfile.TemporaryDirectory() as directory:
            text = doctor(os.environ.get("PATH", ""), directory).stdout
            for heading in ("Markdown to PDF:", "Fonts and scripts:", "Reading PDFs (PDF to Markdown):",
                            "Settings and cache:"):
                self.assertIn(heading, text)

    def test_deep_builds_a_page_with_the_built_in_renderer_when_nothing_else_is_there(self):
        with tempfile.TemporaryDirectory() as directory:
            empty = Path(directory) / "empty"
            empty.mkdir()
            result = doctor(str(empty), directory, "--deep")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Smoke test", result.stdout)
            self.assertRegex(result.stdout, r"(?m)^OK    (inkmd|md2pdf): built a PDF in ")

    def test_the_deep_page_has_a_struck_out_word(self):
        # ~~x~~ needs soul.sty on xelatex/pdflatex (lua-ul on lualatex): without it a missing package would pass the check
        sys.path.insert(0, str(ROOT))
        import pdfmd
        self.assertIn("~~", pdfmd.DEEP_SAMPLE)

    def test_deep_alone_is_refused(self):
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--deep"], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--deep goes with --doctor", done.stdout + done.stderr)

    def test_deep_says_why_an_engine_failed_and_stops_one_that_hangs(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd
        failing = subprocess.CompletedProcess([], 1, "", "WARN  sample.md: typst failed (error: unknown font); no more engines to try.\n")
        with mock.patch.object(pdfmd.subprocess, "run", return_value=failing):
            self.assertEqual(pdfmd.deep_checks(["typst"]), [("typst", False, "error: unknown font")])
        with mock.patch.object(pdfmd.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(pdfmd.deep_checks(["typst"], timeout=1), [("typst", False, "no answer after 1 s")])

    def test_deep_builds_an_ebook_for_an_entry_with_a_format(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd

        def run(command, **kwargs):
            self.assertEqual(command[command.index("-e") + 1], "calibre")
            self.assertEqual(command[command.index("-o") + 1], "calibre.azw3")
            (Path(kwargs["cwd"]) / "calibre.azw3").write_bytes(b"BOOKMOBI")
            return subprocess.CompletedProcess(command, 0, "", "")
        with mock.patch.object(pdfmd.subprocess, "run", side_effect=run):
            (result,) = pdfmd.deep_checks(["calibre:azw3"])
        self.assertEqual(result[:2], ("calibre:azw3", True))


class DoctorFix(unittest.TestCase):
    def test_only_literal_offered_installs_run_once_without_input(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd
        from pdfmd_doctor import fixes

        def item(need, command):
            return {"need": need, "why": "pdfmd --install batchocr", "cmd": command}

        offered = [item("font:main", "pdfmd --install fonts:core"), item("font:mono", "pdfmd --install fonts:core")]
        refused = [item("pandoc", "pdfmd --install pandoc && echo surprise"),
                   item("pypdf", "pip install pypdf"), item("pandoc", "pdfmd --install kit:example"),
                   item("other", "pdfmd --install pandoc"), item("poppler", "brew install poppler")]
        with mock.patch.object(fixes.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertTrue(fixes.apply(offered))
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], [sys.executable, str(Path(pdfmd.__file__).resolve()),
                                                     "--install", "fonts:core"])
            self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs["env"]["PDFMD_NO_PROMPT"], "1")
            self.assertEqual(run.call_args.kwargs["env"]["PIP_NO_INPUT"], "1")
            self.assertFalse(run.call_args.kwargs.get("shell"))
            run.reset_mock()
            self.assertFalse(fixes.apply(refused))
            run.assert_not_called()
            run.return_value.returncode = 1
            self.assertFalse(fixes.apply(offered))

    def test_fix_requires_doctor(self):
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--fix", "--json"],
                                  cwd=folder, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(done.returncode, 2)
            self.assertIn("--doctor", json.loads(done.stdout)["error"]["message"])

    def test_cli_fix_is_explicit_and_keeps_the_json_report(self):
        script = """
import sys
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_doctor import fixes
def record(rows):
    print("called doctor repairs", file=sys.stderr)
    return False
fixes.apply = record
pdfmd.main()
"""
        with tempfile.TemporaryDirectory() as folder:
            for args, code in (([], 0), (["--fix"], 1), (["--fix", "--dry-run"], 2)):
                with self.subTest(args=args):
                    done = subprocess.run([sys.executable, "-c", script, str(ROOT), "--doctor", "--json", *args],
                                          cwd=folder, capture_output=True, encoding="utf-8", timeout=60)
                    self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                    self.assertEqual("called doctor repairs" in done.stderr, code == 1)
                    if code != 2:
                        self.assertIn("missing", json.loads(done.stdout))

    def test_doctor_passes_the_same_list_as_the_report(self):
        import io
        from contextlib import redirect_stdout
        sys.path.insert(0, str(ROOT))
        import pdfmd
        from pdfmd_doctor import fixes

        output = io.StringIO()
        with mock.patch.object(fixes, "apply", return_value=False) as apply, redirect_stdout(output):
            self.assertFalse(pdfmd.doctor_report(as_json=True, fix=True))
        apply.assert_called_once_with(json.loads(output.getvalue())["missing"])


class MathInWeasyprint(unittest.TestCase):
    def report(self, jax, katex):
        import contextlib
        import io
        sys.path.insert(0, str(ROOT))
        import pdfmd
        real = pdfmd.which
        shown = io.StringIO()
        with mock.patch.object(pdfmd, "which", lambda name: "/x/weasyprint" if name == "weasyprint" else real(name)), \
                mock.patch.object(pdfmd, "mathjax_runtime", return_value=("node", Path("mathjax-4")) if jax else None), \
                mock.patch.object(pdfmd, "mathjax_fonts", return_value=("stix2",)), \
                mock.patch.object(pdfmd, "katex_runtime", return_value=("node", Path("katex-0")) if katex else None), \
                contextlib.redirect_stdout(shown):
            pdfmd.doctor_report()
        return next(row for row in shown.getvalue().splitlines() if "math in WeasyPrint's PDFs" in row)

    def test_mathjax_alone_names_the_command_that_adds_katex(self):
        """v3.35.118: the hint stood behind a check that cannot fail while MathJax is there."""
        said = self.report(True, False)
        self.assertTrue(said.startswith("OK    "), said)
        self.assertIn("(pdfmd --install math:katex adds KaTeX for those)", said)
        self.assertNotIn("--install", self.report(True, True))
        self.assertIn("pdfmd --install math:mathjax", self.report(False, True))
        self.assertTrue(self.report(False, False).startswith("MISS  "))


class ReaderThroughCore(unittest.TestCase):
    def test_a_patch_of_pdfmd_find_batchocr_reaches_the_doctor(self):
        """v3.33.49: pdfmd_doctor imported find_batchocr from pdfmd_routing itself, so a patch of pdfmd.find_batchocr missed it."""
        sys.path.insert(0, str(ROOT))
        import io
        from contextlib import redirect_stderr, redirect_stdout
        import pdfmd
        shown = io.StringIO()
        with tempfile.TemporaryDirectory() as home, \
                mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": home, "XDG_CACHE_HOME": home, "XDG_DATA_HOME": home,
                                             "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}), \
                mock.patch.object(pdfmd, "find_batchocr", lambda: "/nowhere/batchocr"), \
                mock.patch.object(pdfmd, "batchocr_version", lambda reader: (9, 9, 9) if reader == "/nowhere/batchocr" else None), \
                redirect_stdout(shown), redirect_stderr(io.StringIO()):
            pdfmd.doctor_report()
        self.assertIn("batchocr 9.9.9", shown.getvalue())


class ForeignCommands(unittest.TestCase):
    """v3.30.41: `--doctor` names a command of pdfmd's (`mdpdf`, `md2pdf` ...) that another program answers on the PATH."""

    def distribution(self, root: Path, names=("pdfmd", "mdpdf", "md2pdf")):
        from types import SimpleNamespace
        files = [PurePosixPath("bin") / name for name in names] + [PurePosixPath("pdfmd.py")]
        return SimpleNamespace(entry_points=[SimpleNamespace(name=name, group="console_scripts") for name in names],
                               files=files, locate_file=lambda file: root / file)

    def found(self, root: Path, on_path: dict[str, Path]):
        sys.path.insert(0, str(ROOT))
        import pdfmd
        with mock.patch.object(importlib.metadata, "distribution", lambda name: self.distribution(root)), \
                mock.patch.object(pdfmd, "which", lambda name: str(on_path[name]) if name in on_path else None):
            return pdfmd.foreign_commands()

    def test_a_name_answered_by_another_program_is_named(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bin").mkdir()
            elsewhere = root / "other"
            elsewhere.mkdir()
            for name in ("pdfmd", "mdpdf", "md2pdf"):
                (root / "bin" / name).write_text("#!/bin/sh\n", encoding="utf-8")
            (elsewhere / "md2pdf").write_text("#!/bin/sh\n", encoding="utf-8")
            result = self.found(root, {"pdfmd": root / "bin" / "pdfmd", "mdpdf": root / "bin" / "mdpdf",
                                       "md2pdf": elsewhere / "md2pdf"})
        self.assertEqual(result, [("md2pdf", str(elsewhere / "md2pdf"))])

    def test_names_that_are_ours_or_not_on_the_path_say_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bin").mkdir()
            (root / "bin" / "pdfmd").write_text("#!/bin/sh\n", encoding="utf-8")
            self.assertEqual(self.found(root, {"pdfmd": root / "bin" / "pdfmd"}), [])

    def test_a_checkout_without_the_package_says_nothing(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd

        def missing(name):
            raise importlib.metadata.PackageNotFoundError(name)

        with mock.patch.object(importlib.metadata, "distribution", missing):
            self.assertEqual(pdfmd.foreign_commands(), [])


if __name__ == "__main__":
    unittest.main()
