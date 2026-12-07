"""The command line that pdfmd exports for child processes and permission hints (3.34.502)."""
import os
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

import pdfmd  # noqa: E402


class CommandLineExport(unittest.TestCase):
    def setUp(self):
        self.run = pdfmd.load_package("pdfmd_run")

    def test_the_value_lasts_for_one_command_only(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("PDFMD_COMMAND_LINE", None)
            with ExitStack() as tools:
                self.run.export_command_line(tools, ["first.md", "--json"])
                self.assertEqual(os.environ["PDFMD_COMMAND_LINE"], "first.md --json")
            self.assertNotIn("PDFMD_COMMAND_LINE", os.environ)           # a later run in this process starts clean
            with ExitStack() as tools:
                self.run.export_command_line(tools, ["second.md"])
                self.assertEqual(os.environ["PDFMD_COMMAND_LINE"], "second.md")

    def test_a_parents_value_is_kept_and_left_alone(self):
        with mock.patch.dict(os.environ, {"PDFMD_COMMAND_LINE": "parent.md -j 2"}):
            with ExitStack() as tools:
                self.run.export_command_line(tools, ["worker.md"])
                self.assertEqual(os.environ["PDFMD_COMMAND_LINE"], "parent.md -j 2")
            self.assertEqual(os.environ["PDFMD_COMMAND_LINE"], "parent.md -j 2")

    def test_a_hint_names_this_runs_command_not_an_earlier_ones(self):
        limits = pdfmd.load_package("pdfmd_config.limits")
        with mock.patch.dict(os.environ):
            os.environ.pop("PDFMD_COMMAND_LINE", None)
            with ExitStack() as tools:
                self.run.export_command_line(tools, ["old.md", "--doctor"])
            with ExitStack() as tools:
                self.run.export_command_line(tools, ["new.md", "-o", "out.docx"])
                advice = limits.permission_advice(Path("new.md"), Path("p.yaml"), "tool-paths",
                                                  once_only=True, preserve_command=True)
        self.assertIn("new.md -o out.docx", advice)
        self.assertNotIn("old.md", advice)

    def test_in_process_runs_restore_inherited_and_added_variables(self):
        variables = ("PDFMD_STRICT", "PDFMD_SHRINK", "PDFMD_ALLOW_DISABLED", "PATH", "XDG_CACHE_HOME")
        seen = []

        def discover_tools():
            seen.append(tuple(os.environ.get(key) for key in variables))
            os.environ["PATH"] = "managed-tools"

        def redirect_cache():
            os.environ["XDG_CACHE_HOME"] = "temporary-cache"

        def report():
            seen.append(tuple(os.environ.get(key) for key in variables))
            if len(seen) == 2:
                raise KeyboardInterrupt
            return True

        with mock.patch.dict(os.environ, {"PDFMD_STRICT": "0"}):
            os.environ.pop("PDFMD_SHRINK", None)
            os.environ.pop("PDFMD_ALLOW_DISABLED", None)
            original = tuple(os.environ.get(key) for key in variables)
            with ExitStack() as patches:
                patches.enter_context(mock.patch.object(pdfmd, "use_managed_tools", discover_tools))
                patches.enter_context(mock.patch.object(pdfmd, "provide_writable_places", redirect_cache))
                patches.enter_context(mock.patch.object(pdfmd, "translit_report", report))
                for flags, status in ((["--strict", "--shrink", "--disabled"], 130), ([], 0)):
                    with mock.patch.object(sys, "argv", ["pdfmd", "--translit", "list", *flags]):
                        with self.assertRaises(SystemExit) as ended:
                            pdfmd.main()
                    self.assertEqual(ended.exception.code, status)
            self.assertEqual(tuple(os.environ.get(key) for key in variables), original)

        self.assertEqual(seen, [
            (*original[:2], "1", *original[3:]),
            ("1", "true", "1", "managed-tools", "temporary-cache"),
            original,
            (*original[:3], "managed-tools", "temporary-cache"),
        ])


if __name__ == "__main__":
    unittest.main()
