"""A project may request a tighter limit; permission comes from the user."""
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402


class LimitProject(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pdfmd-limits-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.source = self.project / "doc.md"
        self.config = self.root / "config.yaml"
        self.user = self.root / "user"
        self.env = {**os.environ, "PDFMD_CONFIG": str(self.config), "XDG_CONFIG_HOME": str(self.user),
                    "APPDATA": str(self.user), "PDFMD_NO_PROMPT": "1", "PDFMD_NO_SOFFICE": "1"}
        self.addCleanup(pdfmd.load_config.cache_clear)

    def put(self, options):
        self.source.write_text(f"---\npdfmd-options: {options}\n---\n\nText.\n", encoding="utf-8")

    def configure(self, options):
        self.config.write_text(f"options: {options}\n", encoding="utf-8")
        pdfmd.load_config.cache_clear()

    def command(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), *map(str, args)], cwd=self.project,
                              env=self.env, capture_output=True, text=True, encoding="utf-8")

    def trust(self, folder=None):
        done = self.command("--trust", folder or self.project)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def assert_policy(self, name, config, lower, higher, expected, read):
        """Check effective values with all three sources of user permission."""
        baseline, tightened, raised = expected
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.configure(config)
            self.put(higher)
            self.assertEqual(read(), baseline)
            self.assertIn(f"{name} cannot exceed the user limit", errors.getvalue())
            self.put(lower)
            self.assertEqual(read(), tightened)
            self.put(higher)
            self.configure(config[:-1] + f", allow-document-{name.replace('.', '-')}: true}}")
            self.assertEqual(read(), raised)
            self.configure(config)
            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", ((name,),), create=True):
                self.assertEqual(read(), raised)
            self.trust()
            self.assertEqual(read(), raised)

    def assert_clamped_build(self, name, *args):
        if shutil.which("pandoc") is None:
            self.skipTest("needs Pandoc")
        done = self.command(self.source, "-t", "html", "--no-stamp", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = done.stdout + done.stderr
        self.assertEqual(text.count(f"{name} cannot exceed the user limit"), 1, text)
        return text


class Mechanism(LimitProject):
    def test_permission_flag_accepts_named_limits_only(self):
        self.assertEqual(self.command("--allow-document-limits", "diagram-timeout,pandoc-memory", "--version").returncode, 0)
        bad = self.command("--allow-document-limits", "bogus", "--version")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("bogus", bad.stderr)

    def test_resolution_and_permissions(self):
        from pdfmd_config.limits import resolve, scope
        self.configure("{diagram-timeout: 8}")
        self.put("{diagram-timeout: 10}")
        with mock.patch.dict(os.environ, self.env), mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (), create=True):
            errors = io.StringIO()
            with scope(), contextlib.redirect_stderr(errors):
                for _ in range(2):
                    self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 8)
            message = errors.getvalue()
            self.assertEqual(message.count("WARN"), 1, message)
            for text in ("--allow-document-limits diagram-timeout", "allow-document-diagram-timeout", "--trust"):
                self.assertIn(text, message)
            self.put("{diagram-timeout: 4}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 4)
            self.put("{diagram-timeout: 10}")
            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("pandoc-memory",),)):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 8)
            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("diagram-timeout",),)):
                self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)
            self.configure("{diagram-timeout: 8, allow-document-diagram-timeout: true}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)

    def test_trust_is_per_source_and_resolved(self):
        from pdfmd_config.limits import resolve
        self.configure("{diagram-timeout: 8}")
        self.put("{}")
        outside = self.root / "outside.yaml"
        outside.write_text("pdfmd-options: {diagram-timeout: 10}\n", encoding="utf-8")
        self.trust()
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(resolve(self.source, [outside], "diagram-timeout", 120, float), 8)
            self.put("{diagram-timeout: 10}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_project_permission_is_ignored_and_mute_works(self):
        self.put("{allow-document-diagram-timeout: true}")
        folder = self.project / ".pdfmd"
        folder.mkdir()
        (folder / "config.yaml").write_text("options: {allow-document-pandoc-memory: true}\n", encoding="utf-8")
        done = self.command(self.source, "-t", "html", "--no-stamp", "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stderr.count("cannot grant permission"), 2, done.stderr)
        self.assertIn("document-limit-permission", done.stdout)
        muted = self.command(self.source, "-t", "html", "--no-stamp", "--mute", "document-limit-permission")
        self.assertEqual(muted.returncode, 0, muted.stdout + muted.stderr)
        self.assertNotIn("cannot grant permission", muted.stderr)


if __name__ == "__main__":
    unittest.main()
