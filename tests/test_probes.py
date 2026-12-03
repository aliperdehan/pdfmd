"""Version and capability probes (`pandoc --version`, `kpsewhich`, `typst --version` ...) have a timeout and a probe that does not
answer counts as "not available"; a command that builds something never has one."""

from __future__ import annotations

import ast
import contextlib
import io
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from textwrap import dedent
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from source_support import python_sources, shown  # noqa: E402

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402

SLEEPS = [sys.executable, "-c", "import time; time.sleep(60)"]
PROBE_WORDS = {"--version", "--help", "-var-value", "--list-extensions", "--print-default-data-file"}


def calls_of_subprocess_run(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run" \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess":
            yield node


def words_of(node: ast.AST) -> set[str]:
    found: set[str] = set()
    for part in ast.walk(node):
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            found.add(part.value.split("=")[0])
        elif isinstance(part, ast.JoinedStr):
            first = part.values[0] if part.values else None
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                found.add(first.value.split("=")[0])
    return found


class Helper(unittest.TestCase):
    def test_the_timeout_is_ten_seconds_and_named(self):
        self.assertEqual(pdfmd.PROBE_TIMEOUT, 10)

    def test_an_answer_is_returned(self):
        done = pdfmd.run_probe([sys.executable, "--version"])
        self.assertEqual(done.returncode, 0)
        self.assertIn("Python", done.stdout + done.stderr)

    def test_a_program_that_is_not_there_is_none(self):
        self.assertIsNone(pdfmd.run_probe(["pdfmd-no-such-program-anywhere", "--version"]))

    def test_the_answer_is_read_as_utf8_whatever_the_console_code_page(self):
        # v3.32.52: a path with Cyrillic in it, then a byte that is not UTF-8 (replaced, never an exception)
        writes = [sys.executable, "-c", r"import sys; sys.stdout.buffer.write(b'C:\\\xd0\x9f\xd1\x83\xd1\x82\xff\n')"]
        self.assertEqual(pdfmd.run_probe(writes).stdout, "C:\\Пут\ufffd\n")
        self.assertEqual(pdfmd.run_probe(writes, encoding="latin-1").stdout[:4], "C:\\Ð")    # a caller's own encoding wins

    def test_a_probe_that_does_not_answer_is_none_after_the_timeout_with_a_verbose_line(self):
        with mock.patch.object(pdfmd, "PROBE_TIMEOUT", 1), mock.patch.object(pdfmd, "VERBOSE_OUTPUT", True):
            started = time.monotonic()
            with contextlib.redirect_stdout(io.StringIO()) as seen:
                self.assertIsNone(pdfmd.run_probe(SLEEPS))
            self.assertLess(time.monotonic() - started, 20)
        self.assertIn("AUTO PROBE", seen.getvalue())
        self.assertIn("no answer in 1 s; counted as not available", seen.getvalue())

    def test_without_verbose_it_is_silent(self):
        with mock.patch.object(pdfmd, "PROBE_TIMEOUT", 1), mock.patch.object(pdfmd, "VERBOSE_OUTPUT", False):
            with contextlib.redirect_stdout(io.StringIO()) as seen:
                self.assertIsNone(pdfmd.run_probe(SLEEPS))
        self.assertEqual(seen.getvalue(), "")

    def test_pandoc_version_and_data_directory_share_one_probe(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "Pandoc Data"
            command = ["pandoc", "--version"]
            data_line = f"User data directory: {data}\n"
            answers = [
                (f"pandoc 3.13\n{data_line}", (3, 13), data),
                (f"pandoc 3.1.3\n{data_line}", (3, 1, 3), data),
                ("pandoc 3.13\n", (3, 13), None),
                (f"unknown version\n{data_line}", (0,), data),
                ("", (0,), None),
                (None, (0,), None),
            ]
            for output, expected_version, expected_dir in answers:
                result = subprocess.CompletedProcess(command, 0, output, "") if output is not None else None
                for directory_first in (False, True):
                    with self.subTest(output=output, directory_first=directory_first), \
                            mock.patch.object(pdfmd, "_PANDOC_INFO", None), \
                            mock.patch.object(pdfmd, "run_probe", return_value=result) as probe:
                        if directory_first:
                            self.assertEqual(pdfmd.pandoc_user_data_dir(), expected_dir)
                        self.assertEqual(pdfmd.pandoc_version(), expected_version)
                        self.assertEqual(pdfmd.pandoc_user_data_dir(), expected_dir)
                        probe.assert_called_once_with(command)

    @unittest.skipIf(os.name == "nt", "uses POSIX launchers")
    def test_pandoc_probe_follows_a_document_path_change_without_a_pandoc_pin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, version in (("outer", "3.13"), ("inner", "3.1.3")):
                folder = root / name
                folder.mkdir()
                launcher = folder / "pandoc"
                launcher.write_text(f"#!{sys.executable}\nprint('pandoc {version}')\n"
                                    f"print({('User data directory: ' + str(folder))!r})\n", encoding="utf-8")
                launcher.chmod(0o755)
            dot = root / "inner" / "dot"
            dot.write_text(f"#!{sys.executable}\n", encoding="utf-8")
            dot.chmod(0o755)
            (root / ".pdfmd").mkdir()
            (root / ".pdfmd" / "config.yaml").write_text("options: {dot-path: ./inner}\n", encoding="utf-8")
            (root / "doc.md").write_text("Example.\n", encoding="utf-8")
            code = dedent("""
                import sys
                sys.path.insert(0, sys.argv.pop(1))
                import pdfmd

                def report(**kwargs):
                    print(pdfmd.pandoc_version(), pdfmd.pandoc_user_data_dir().name)
                    return True

                pdfmd.doctor_report = report
                report()
                try:
                    pdfmd.main()
                finally:
                    report()
            """)
            result = subprocess.run([sys.executable, "-c", code, str(ROOT), "--doctor", "doc.md",
                                     "--allow-document-limits", "tool-paths"], cwd=root,
                                    env={**os.environ, "PATH": str(root / "outer")}, capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["(3, 13) outer", "(3, 1, 3) inner", "(3, 13) outer"])

    def test_pandoc_probe_is_scoped_to_the_active_tool_pin(self):
        from pdfmd_engines.tools import pinned_program, tool_paths

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "alternate-pandoc.exe"
            executable.touch()
            executable.chmod(0o755)
            default_data, pinned_data = root / "default", root / "pinned"
            command = ["pandoc", "--version"]

            def answer(args):
                version, data = ("3.1.3", pinned_data) if pinned_program("pandoc") else ("3.13", default_data)
                return subprocess.CompletedProcess(args, 0, f"pandoc {version}\nUser data directory: {data}\n", "")

            with mock.patch.object(pdfmd, "_PANDOC_INFO", None), \
                    mock.patch.object(pdfmd, "run_probe", side_effect=answer) as probe:
                self.assertEqual(pdfmd.pandoc_version(), (3, 13))
                self.assertEqual(pdfmd.pandoc_user_data_dir(), default_data)
                with mock.patch.object(pdfmd, "TOOL_PATHS_CLI", {"pandoc-path": str(executable)}), tool_paths():
                    self.assertEqual(pdfmd.pandoc_user_data_dir(), pinned_data)
                    self.assertEqual(pdfmd.pandoc_version(), (3, 1, 3))
                self.assertEqual(pdfmd.pandoc_version(), (3, 13))
                self.assertEqual(pdfmd.pandoc_user_data_dir(), default_data)
                self.assertEqual(probe.call_args_list, [mock.call(command), mock.call(command)])

    @unittest.skipIf(os.name == "nt" or " " in sys.executable, "uses POSIX Python launchers")
    def test_typst_version_follows_the_executable_when_a_document_prepends_path(self):
        from pdfmd_engines.tools import tool_paths

        pdfmd.engine_version_line.cache_clear()
        self.addCleanup(pdfmd.engine_version_line.cache_clear)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outer, inner = root / "outer", root / "inner"
            for folder, version in ((outer, "0.11.1"), (inner, "0.13.0")):
                folder.mkdir()
                launcher = folder / "typst"
                launcher.write_text(f"#!{sys.executable}\nprint('typst {version}')\n", encoding="utf-8")
                launcher.chmod(0o755)
            pandoc = inner / "pandoc"
            pandoc.write_text(f"#!{sys.executable}\n", encoding="utf-8")
            pandoc.chmod(0o755)
            document = root / "doc.md"
            front = pdfmd.yaml.safe_dump({"pdfmd-options": {"pandoc-path": str(pandoc)}})
            document.write_text(f"---\n{front}---\nText.\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"PATH": str(outer)}), \
                    mock.patch.object(pdfmd, "run_probe", wraps=pdfmd.run_probe) as probe, \
                    mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("tool-paths",),)):
                self.assertEqual(pdfmd.typst_version(), (0, 11, 1))
                with tool_paths(document):
                    self.assertEqual(pdfmd.typst_version(), (0, 13, 0))
                self.assertEqual(pdfmd.typst_version(), (0, 11, 1))
                self.assertEqual(probe.call_args_list, [
                    mock.call([str(outer / "typst"), "--version"]),
                    mock.call([str(inner / "typst"), "--version"]),
                ])


class SofficeVersion(unittest.TestCase):
    """soffice.exe, LibreOffice's window launcher on Windows, does not answer --version and leaves soffice.bin running after the
    timeout; soffice.com, the console launcher beside it, answers at once. The probe asks the second where it is there."""

    def asked(self, executable: str) -> list:
        seen: list = []
        pdfmd.engine_version_line.cache_clear()
        self.addCleanup(pdfmd.engine_version_line.cache_clear)
        with mock.patch.object(pdfmd, "engine_executable", lambda name: executable), \
                mock.patch("pdfmd_engines.tools.soffice_limit", return_value=300), \
                mock.patch.object(pdfmd, "run_probe", lambda command, **options: seen.append(command)):
            pdfmd.engine_version_line("soffice")
        return seen[0]

    def test_disabled_libreoffice_is_never_probed(self):
        pdfmd.engine_version_line.cache_clear()
        self.addCleanup(pdfmd.engine_version_line.cache_clear)
        with mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": "1"}), \
                mock.patch.object(pdfmd, "run_probe") as probe:
            line = pdfmd.engine_version_line("soffice")
        probe.assert_not_called()
        self.assertEqual(line, "")

    def test_a_zero_soffice_timeout_skips_even_a_previously_cached_probe(self):
        self.addCleanup(pdfmd.engine_version_line.cache_clear)
        pdfmd.engine_version_line.cache_clear()
        answer = subprocess.CompletedProcess(["soffice", "--version"], 0, "LibreOffice stand-in\n", "")
        with mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": ""}), \
                mock.patch.object(pdfmd, "engine_executable", return_value="soffice"), \
                mock.patch.object(pdfmd, "run_probe", return_value=answer) as probe:
            with mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", 1):
                self.assertEqual(pdfmd.engine_version_line("soffice"), "LibreOffice stand-in")
            with mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", 0):
                self.assertEqual(pdfmd.engine_version_line("soffice"), "")
        probe.assert_called_once_with(["soffice", "--version"])

    def test_the_console_launcher_answers_where_it_stands_beside_the_window_one(self):
        with tempfile.TemporaryDirectory() as folder:
            window, console = Path(folder) / "soffice.exe", Path(folder) / "soffice.com"
            window.write_bytes(b"")
            console.write_bytes(b"")
            expected = str(console) if os.name == "nt" else str(window)
            self.assertEqual(self.asked(str(window)), [expected, "--version"])

    def test_without_the_console_launcher_the_program_found_is_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            window = Path(folder) / "soffice.exe"
            window.write_bytes(b"")
            self.assertEqual(self.asked(str(window)), [str(window), "--version"])

    def test_a_soffice_not_found_is_asked_by_name(self):
        self.assertEqual(self.asked(""), ["soffice", "--version"])


class SofficeSwitchedOffByTheEnvironment(unittest.TestCase):
    """`PDFMD_NO_SOFFICE=1` is `soffice-timeout: 0` for the whole process, whatever the config says."""

    def test_the_variable_turns_libreoffice_off(self):
        from pdfmd_engines import tools
        with mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": "1"}):
            self.assertEqual(tools.soffice_limit(), 0)
            self.assertIsNone(tools.resolve_soffice())
            run = tools.run_soffice(["soffice", "--version"])
        self.assertEqual(run.returncode, 1)
        self.assertIn("turned off", run.stderr)

    def test_an_empty_variable_changes_nothing(self):
        from pdfmd_engines import tools
        with mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": ""}):
            self.assertNotEqual(tools.soffice_limit(), 0)


@unittest.skipIf(sys.platform == "win32", "a script named pandoc on PATH")
class HungProgram(unittest.TestCase):
    """A `pandoc` and a `kpsewhich` that never answer: pdfmd goes on as if they were not there."""

    def setUp(self):
        self.bin = Path(tempfile.mkdtemp(prefix="pdfmd-hung-"))
        for name in ("pandoc", "kpsewhich"):
            script = self.bin / name
            script.write_text("#!/bin/sh\nsleep 60\n", encoding="utf-8")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)
        self.patches = [mock.patch.dict(os.environ, {"PATH": str(self.bin) + os.pathsep + os.environ["PATH"]}),
                        mock.patch.object(pdfmd, "PROBE_TIMEOUT", 1)]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(__import__("shutil").rmtree, self.bin, True)

    def test_the_pandoc_version_is_unknown(self):
        with mock.patch.object(pdfmd, "_PANDOC_INFO", None):
            self.assertEqual(pdfmd.pandoc_version(), (0,))

    def test_what_pandoc_lists_is_empty(self):
        with mock.patch.dict(pdfmd._PANDOC_EXTENSIONS, clear=True):
            self.assertEqual(pdfmd.pandoc_extensions("markdown"), frozenset())

    def test_kpsewhich_finds_nothing(self):
        self.assertIsNone(pdfmd.kpsewhich_path("article.cls"))
        self.assertEqual(pdfmd.kpsewhich_locate(["article.cls"]), {})
        pdfmd.engine_version_line.cache_clear()
        self.assertEqual(pdfmd.engine_version_line(str(self.bin / "pandoc")), "")


class FontList(unittest.TestCase):
    def test_a_font_list_is_read_as_utf8_and_an_empty_answer_is_an_empty_set(self):
        pdfmd.installed_font_families.cache_clear()
        self.addCleanup(pdfmd.installed_font_families.cache_clear)
        answer = mock.Mock(stdout="Caf\u00e9 Serif,Caf\u00e9\nDejaVu Sans\n".encode("utf-8"))
        with mock.patch.object(pdfmd.shutil, "which", lambda name: "fc-list"), mock.patch.object(pdfmd.subprocess, "run", return_value=answer):
            self.assertEqual(pdfmd.installed_font_families(), frozenset({"caf\u00e9 serif", "caf\u00e9", "dejavu sans"}))
        pdfmd.installed_font_families.cache_clear()
        with mock.patch.object(pdfmd.shutil, "which", lambda name: "fc-list"), \
                mock.patch.object(pdfmd.subprocess, "run", return_value=mock.Mock(stdout=None)):
            self.assertEqual(pdfmd.installed_font_families(), frozenset())


class Source(unittest.TestCase):
    """Read from the code, so a probe added later without a timeout is found."""

    def test_every_version_or_capability_probe_has_a_timeout(self):
        missing = []
        for path in python_sources():
            for node in calls_of_subprocess_run(path):
                if not node.args or not isinstance(node.args[0], (ast.List, ast.Tuple)):
                    continue
                if words_of(node.args[0]) & PROBE_WORDS and not any(keyword.arg == "timeout" for keyword in node.keywords):
                    missing.append(f"{shown(path)}:{node.lineno}")
        self.assertEqual(missing, [], "a probe without timeout= (use pdfmd.run_probe)")

    def test_no_build_command_has_one(self):
        # the functions that run Pandoc or a LaTeX engine to make the document
        wanted = {"run_tex_engine", "run_engine_command", "run_pandoc", "convert_one", "run_latex_pass"}
        checked = 0
        for path in python_sources():
            for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(function, ast.FunctionDef) and function.name in wanted:
                    checked += 1
                    for node in ast.walk(function):
                        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run" \
                                and any(keyword.arg == "timeout" for keyword in node.keywords):
                            self.fail(f"{shown(path)}: {function.name}:{node.lineno}: a build command must not have a timeout")
        self.assertGreaterEqual(checked, 2)


class SubprocessDecoding(unittest.TestCase):
    def test_no_text_mode_call_leaves_the_decoding_to_the_console_code_page(self):
        """issue 13: `text=True` decodes with the ANSI code page on Windows; fc-list, Pandoc and TeX write UTF-8, and a byte
        the page cannot decode ended the reader thread and made `.stdout` None. Every call names its encoding."""
        import ast
        bad = []
        for path in python_sources():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("run", "Popen", "check_output"):
                    names = {keyword.arg for keyword in node.keywords}
                    if ("text" in names or "universal_newlines" in names) and "encoding" not in names:
                        bad.append(f"{shown(path)}:{node.lineno}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
