"""`diagram-timeout` (v3.32.1): a diagram tool that takes too long is stopped with what it started; 0 draws nothing, a negative
number removes the limit; a document's `pdfmd-options` can name its own. The runner (pdfmd_lua/limited_run.py) is tested here on
its own, the filter around it in test_diagrams.py."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pdfmd  # noqa: E402
from test_document_limits import LimitProject  # noqa: E402

RUNNER = ROOT / "lib" / "pdfmd_lua" / "limited_run.py"


def run(seconds: float, *program: str, data: bytes = b"") -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(RUNNER), str(seconds), *program], input=data, capture_output=True, timeout=60)


class Setting(unittest.TestCase):
    def test_the_value_as_seconds(self):
        self.assertEqual(pdfmd.DIAGRAM_TIMEOUT, 120)
        self.assertEqual(pdfmd.diagram_timeout_from(None), 120)
        self.assertEqual(pdfmd.diagram_timeout_from("words"), 120)
        self.assertEqual(pdfmd.diagram_timeout_from("45"), 45)
        self.assertEqual(pdfmd.diagram_timeout_from(0), 0)
        self.assertLess(pdfmd.diagram_timeout_from(-1), 0)

    def test_a_document_names_its_own_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            document = Path(folder) / "d.md"
            document.write_text("---\npdfmd-options:\n  diagram-timeout: 7\n---\n\nText.\n", encoding="utf-8")
            self.assertEqual(pdfmd.diagram_timeout_for(document, []), 7)
            other = Path(folder) / "e.md"
            other.write_text("Text.\n", encoding="utf-8")
            with mock.patch.object(pdfmd, "config_options", lambda *a, **k: {"diagram-timeout": 11}):
                self.assertEqual(pdfmd.diagram_timeout_for(other, []), 11)
            with mock.patch.object(pdfmd, "config_options", lambda *a, **k: {}):
                self.assertEqual(pdfmd.diagram_timeout_for(other, []), 120)


class Limits(LimitProject):
    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_raw_diagram_metadata_is_ignored(self):
        self.configure("{diagram-timeout: 0}")
        raw = ("pdfmd-diagram-timeout: 3600\npdfmd-diagram-python: unused\n"
               "pdfmd-diagram-runner: unused\npdfmd-diagram-off: false\n")
        for layer in ("document", "metadata"):
            with self.subTest(layer=layer):
                metadata = self.project / "options.yaml"
                if layer == "document":
                    self.source.write_text("---\n" + raw + "---\n\n" + Metadata.DOCUMENT.split("\n\n")[1],
                                           encoding="utf-8")
                    args = ()
                else:
                    metadata.write_text(raw, encoding="utf-8")
                    self.source.write_text(Metadata.DOCUMENT.split("\n\n")[1], encoding="utf-8")
                    args = ("--metadata-file", metadata)
                done = self.command(self.source, "-t", "html", "--json", "--no-stamp", *args)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("internal-key-ignored", done.stdout)
                for key in ("timeout", "python", "runner", "off"):
                    self.assertIn("pdfmd-diagram-" + key, done.stderr)
                self.assertIn("setting `diagram-timeout` is 0", done.stderr)

    def test_the_project_can_turn_off_diagrams_but_needs_permission_for_unlimited(self):
        self.assert_policy("diagram-timeout", "{diagram-timeout: 40}", "{diagram-timeout: 0}",
                           "{diagram-timeout: -1}", (40, 0, -1),
                           lambda: pdfmd.diagram_timeout_for(self.source, []))

    def test_build_clamps_a_diagram_timeout(self):
        self.configure("{diagram-timeout: 40}")
        self.source.write_text(Metadata.DOCUMENT.replace("{value}", "80").replace("digraph { a -> b }", ""), encoding="utf-8")
        self.assert_clamped_build("diagram-timeout")


class Metadata(unittest.TestCase):
    """What the filter is told: the limit and the runner, or nothing when the runner cannot be used."""

    def map_for(self, text: str) -> dict:
        import json
        with tempfile.TemporaryDirectory() as folder:
            document = Path(folder) / "d.md"
            document.write_text(text, encoding="utf-8")
            arguments = pdfmd.raw_filter_args(document, None, [])
            variable = next(arg for arg in arguments if arg.startswith("pdfmd-diagram-config="))
            return json.loads(variable.split("=", 1)[1])

    DOCUMENT = "---\npdfmd-options:\n  diagram-timeout: {value}\n---\n\n```dot\ndigraph { a -> b }\n```\n"

    def test_the_filter_is_told_which_svg_converters_are_installed(self):
        # Every converter lookup is pinned: LibreOffice is found outside PATH and two converters are Python modules,
        # so a machine that has any of them must not change the answer.
        with mock.patch.object(pdfmd, "which", lambda name: "/tools/" + name if name in ("dot", "inkscape") else None), \
                mock.patch.object(pdfmd, "resolve_soffice", lambda: None), \
                mock.patch("pdfmd_images.svg._python_module", lambda name: False):
            config = self.map_for(self.DOCUMENT.replace("{value}", "7"))
        self.assertEqual(config["pdfmd-diagram-tools"], ["dot", "inkscape"])

    def test_the_limit_and_the_runner_are_passed(self):
        config = self.map_for(self.DOCUMENT.replace("{value}", str(7)))
        self.assertEqual(config["pdfmd-diagram-timeout"], 7)
        self.assertTrue(Path(config["pdfmd-diagram-runner"]).is_file())
        self.assertTrue(config["pdfmd-diagram-python"])

    def test_zero_turns_the_diagrams_off_and_a_negative_number_passes_no_limit(self):
        self.assertTrue(self.map_for(self.DOCUMENT.replace("{value}", str(0)))["pdfmd-diagram-off"])
        with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("diagram-timeout",),), create=True):
            config = self.map_for(self.DOCUMENT.replace("{value}", str(-1)))
        self.assertNotIn("pdfmd-diagram-timeout", config)
        self.assertNotIn("pdfmd-diagram-runner", config)

    def test_without_an_interpreter_the_tools_run_unlimited_and_pdfmd_says_so(self):
        import io
        from contextlib import redirect_stderr
        error = io.StringIO()
        with mock.patch.object(pdfmd.sys, "executable", ""), redirect_stderr(error):
            config = self.map_for(self.DOCUMENT.replace("{value}", str(7)))
        self.assertNotIn("pdfmd-diagram-timeout", config)
        self.assertIn("diagram-timeout is not applied", error.getvalue())


class Runner(unittest.TestCase):
    def test_the_output_comes_back_byte_for_byte(self):
        payload = bytes(range(256)) + b"\r\n\x00\xff\r\n"
        done = run(30, sys.executable, "-c",
                   "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())", data=payload)
        self.assertEqual((done.returncode, done.stdout), (0, payload))

    def test_the_exit_code_and_the_error_output_pass_through(self):
        done = run(30, sys.executable, "-c", "import sys; print('why', file=sys.stderr); sys.exit(3)")
        self.assertEqual(done.returncode, 3)
        self.assertIn(b"why", done.stderr)

    def test_a_run_over_the_limit_is_stopped_with_its_child(self):
        with tempfile.TemporaryDirectory() as folder:
            pid_file = Path(folder) / "child.pid"
            script = ("import subprocess, sys, time\n"
                      "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                      f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
                      "time.sleep(60)\n")
            started = time.monotonic()
            done = run(2, sys.executable, "-c", script)
            self.assertLess(time.monotonic() - started, 30)
            self.assertEqual(done.returncode, 124)
            self.assertEqual(done.stdout, b"PDFMD-DIAGRAM-TIMEOUT")
            self.assertIn(b"diagram-timeout", done.stderr)
            self.assertIn(b"2 s", done.stderr)
            if os.name != "nt":
                pid = int(pid_file.read_text(encoding="utf-8"))
                time.sleep(0.5)
                with self.assertRaises(OSError):                    # the child died with its parent
                    os.kill(pid, 0)

    def test_a_missing_program_is_127(self):
        done = run(5, "no-such-diagram-tool-anywhere")
        self.assertEqual(done.returncode, 127)


if __name__ == "__main__":
    unittest.main()
