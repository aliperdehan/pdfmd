"""The opt-in command-line profile and settings that cannot select it."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "scripts" / "pdfmd"


class AgentProfile(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.config = self.root / "config.yaml"
        self.source = self.root / "article.md"
        self.source.write_text("# A document\n", encoding="utf-8")
        self.env = {**os.environ, "PDFMD_CONFIG": str(self.config), "PDFMD_NO_PROMPT": "1",
                    "PDFMD_NO_SOFFICE": "1", "PDFMD_PROFILE": ""}

    def call(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(CLI), *map(str, args)], cwd=self.root,
            env={**self.env, **(env or {})}, input="", capture_output=True,
            encoding="utf-8", errors="replace", timeout=30,
        )

    def assert_origin(self, done, origin):
        self.assertIn(f"Profile: agent ({origin})", done.stdout, done.stderr)

    def test_each_selection_layer(self):
        self.assert_origin(self.call("--profile", "agent", "--setup", "plain"), "--profile")
        self.assert_origin(self.call("--setup", "plain", env={"PDFMD_PROFILE": "agent"}), "PDFMD_PROFILE")
        self.config.write_text("profile: agent\n", encoding="utf-8")
        self.assert_origin(self.call("--setup", "plain"), "user config")

    def test_precedence_and_explicit_off(self):
        self.config.write_text("profile: unknown\n", encoding="utf-8")
        self.assert_origin(self.call("--setup", "plain", env={"PDFMD_PROFILE": "agent"}), "PDFMD_PROFILE")
        self.assert_origin(self.call("--profile=agent", "--setup", "plain", env={"PDFMD_PROFILE": "unknown"}),
                           "--profile")
        self.config.write_text("profile: agent\n", encoding="utf-8")
        self.assertNotIn("Profile: agent", self.call("--profile", "off", "--setup", "plain",
                                                    env={"PDFMD_PROFILE": "agent"}).stdout)

    def test_unknown_name_is_a_usage_error(self):
        cases = (("--profile", "wrong"), ())
        for args in cases:
            with self.subTest(args=args):
                done = self.call(*args, "--setup", "plain", env={"PDFMD_PROFILE": "wrong"} if not args else None)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("Known profiles: agent", done.stderr)
        self.config.write_text("profile: wrong\n", encoding="utf-8")
        self.assertEqual(self.call("--setup", "plain").returncode, 2)

    def test_doctor_names_the_source(self):
        self.assert_origin(self.call("--profile", "agent", "--doctor"), "--profile")

    def test_document_and_folder_cannot_select_profile(self):
        self.source.write_text("---\npdfmd-options: {profile: agent}\n---\nA document\n", encoding="utf-8")
        project = self.root / ".pdfmd"
        project.mkdir()
        (project / "config.yaml").write_text("profile: agent\noptions: {profile: agent}\n", encoding="utf-8")
        done = self.call(self.source, "--doctor")
        self.assertNotIn("Profile: agent", done.stdout)
        warnings = [line for line in done.stderr.splitlines() if "profile-ignored-in-document" in line]
        self.assertEqual(len(warnings), 2, done.stderr)
        self.assertTrue(any(self.source.name in line for line in warnings), warnings)
        self.assertTrue(any("config.yaml" in line for line in warnings), warnings)
