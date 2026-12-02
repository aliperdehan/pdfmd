"""Compile the checked-in kit manifests and the reference's engine-card example."""

from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_kits import load_kit  # noqa: E402
from pdfmd_kits.engine import find_program  # noqa: E402


class CompileEachKit(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.folder = Path(space.name).resolve()
        self.empty_path = self.folder / "empty-path"
        self.empty_path.mkdir()

    def validate(self, path):
        kit = load_kit(path)
        self.assertEqual(kit.warnings, (), path)
        if kit.kind == "engine":
            self.assertIsNotNone(kit.engine)
            with mock.patch.dict(os.environ, {"PATH": str(self.empty_path)}), mock.patch("subprocess.Popen") as start:
                self.assertIsNone(find_program(kit.engine))
            start.assert_not_called()
        return kit

    def test_all_shipped_kits_and_fixtures(self):
        for directory in ("lib", "tests"):
            for path in sorted((ROOT / directory).rglob("*.kit")):
                with self.subTest(kit=path.relative_to(ROOT)):
                    self.validate(path)

    def test_the_bundled_wordcraft_card_compiles(self):
        path = ROOT / "lib" / "pdfmd_kits" / "cards" / "wordcraft-cli" / ".kit"
        kit = self.validate(path)
        self.assertEqual((kit.kind, kit.name, kit.tier), ("engine", "wordcraft-cli", "bundled"))
        card = kit.engine
        self.assertEqual((card.takes, card.gives, card.after), (("docx",), ("pdf",), "soffice"))
        self.assertEqual([(rule.exit_status, rule.action) for rule in card.errors], [(3, "stop")])

    def test_the_pilot_resolves_an_exe_with_older_windows_which(self):
        path = ROOT / "lib" / "pdfmd_kits" / "cards" / "wordcraft-cli" / ".kit"
        card = load_kit(path).engine
        executable = self.folder / "wordcraft-cli.exe"
        with mock.patch("pdfmd_kits.engine.os") as platform, \
                mock.patch("pdfmd_kits.engine.engine_card_path", return_value=str(self.folder)), \
                mock.patch("pdfmd_kits.engine.shutil.which",
                           side_effect=lambda command: command if command == str(executable) else None):
            platform.name = "nt"
            platform.pathsep = os.pathsep
            self.assertEqual(find_program(card), str(executable))

    def test_the_reference_example_is_a_valid_engine_card(self):
        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        section = re.search(r"(?ms)^### Engine card authoring\n(?P<body>.*?)(?=^#{1,3} |\Z)", reference)
        self.assertIsNotNone(section)
        for phrase in ("-e example-convert", "converter card", "not installed", "rank", "after", "`--doctor`"):
            self.assertIn(phrase, section.group("body"))
        example = re.search(r"(?ms)^```yaml\n(.*?)^```$", section.group("body"))
        self.assertIsNotNone(example)
        path = self.folder / ".kit"
        path.write_text(example.group(1), encoding="utf-8")
        self.assertEqual(self.validate(path).kind, "engine")
