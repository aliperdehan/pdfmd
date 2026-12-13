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
