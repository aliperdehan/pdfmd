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

    def test_the_reference_example_is_a_valid_engine_card(self):
        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        section = re.search(r"(?ms)^### Engine card authoring\n(?P<body>.*?)(?=^#{1,3} |\Z)", reference)
        self.assertIsNotNone(section)
        example = re.search(r"(?ms)^```yaml\n(.*?)^```$", section.group("body"))
        self.assertIsNotNone(example)
        path = self.folder / ".kit"
        path.write_text(example.group(1), encoding="utf-8")
        self.assertEqual(self.validate(path).kind, "engine")
