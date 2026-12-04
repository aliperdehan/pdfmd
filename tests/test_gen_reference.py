"""The generated reference is current and its known coverage gaps only shrink."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
from pdfmd_setup.inventory import Omitted  # noqa: E402
from pdfmd_setup.registry import Setting  # noqa: E402
from scripts import gen_reference as reference  # noqa: E402

BASELINE = Path(__file__).with_name("generated_gaps.txt")
BASELINE_COUNT = 98


class GeneratedReference(unittest.TestCase):
    def test_committed_pages_match_the_generator(self):
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "gen_reference.py"), "--check"],
            cwd=ROOT, env={**os.environ, "COLUMNS": "67", "LC_ALL": "C"}, capture_output=True,
            encoding="utf-8", timeout=30,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_no_new_coverage_gap(self):
        _, actual = reference.generate()
        allowed = {line for line in BASELINE.read_text(encoding="utf-8").splitlines()
                   if line and not line.startswith("#")}
        self.assertLessEqual(len(allowed), BASELINE_COUNT, "The coverage baseline may only shrink")
        self.assertFalse(actual - allowed, "New reference coverage gaps:\n" + "\n".join(sorted(actual - allowed)))

    def test_tiny_registry_uses_exact_mentions_and_reports_gaps(self):
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("-W", "--widget", "--widget-alias", default="on|off", help="Pick a widget")
        parser.add_argument("--picture", help=argparse.SUPPRESS)
        rows = [Setting("options.widget.mode", "Widget mode", "text", unset="auto")]
        flags = {"widget": "options.widget.mode", "picture": Omitted("run", "only for this run")}
        keys = {"widget.mode": "options.widget.mode", "widget.shape": Omitted("run")}
        topics = {"widgets": ("Choose widgets", ("--widget",))}
        sources = [
            ("README", "README.md", "Use --widget-alias or --picture-frame."),
            ("Design", "docs/design/widgets.md", "Set pdfmd-options.widget.mode."),
            ("Tests", "tests/test_widgets.py", '"widget.mode", "widget.shapes"'),
        ]
        pages, gaps = reference.render(parser, rows, flags, keys, {"run": "Local setting."}, topics,
                                       parser.format_help(), {"widget-warning": {"lib/widget.py"}}, sources)
        options = pages["options.md"]
        self.assertIn("`-W`, `--widget`, `--widget-alias`", options)
        self.assertIn(r"`'on\|off'`", options)
        self.assertIn("[README](../../README.md), [`--setup`](settings.md)", options)
        self.assertIn("`--picture` | Hidden | `None` | Local setting. only for this run | —", options)
        self.assertIn("[widgets.md](../../docs/design/widgets.md)", pages["settings.md"])
        self.assertIn("[test_widgets.py](../../tests/test_widgets.py)", pages["settings.md"])
        self.assertIn("Choose widgets", pages["help-topics.md"])
        self.assertIn("[lib/widget.py](../../lib/widget.py)", pages["diagnostics.md"])
        self.assertEqual(gaps, {"option-doc --picture", "key-test widget.shape"})
        self.assertIn("`key-test widget.shape`", pages["gaps.md"])

    def test_diagnostic_ids_are_literal_emit_arguments(self):
        source = """
fake("warning", "ignored", "text")
emit("warning", "first" if on else "second", "text")
log.emit(level="error", id="keyword", text="text")
emit("warning", None, "unnamed")
emit("warning", dynamic, "computed")
"""
        self.assertEqual(set(reference.literal_ids(source)), {"first", "second", "keyword"})

    def test_missing_changed_and_extra_pages_are_stale(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "unchanged.md").write_text("same\n", encoding="utf-8")
            (folder / "changed.md").write_text("old\n", encoding="utf-8")
            (folder / "extra.md").touch()
            expected = {"unchanged.md": "same\n", "changed.md": "new\n", "missing.md": "a page\n"}
            self.assertEqual(reference.stale_pages(folder, expected), {"changed.md", "missing.md", "extra.md"})


if __name__ == "__main__":
    unittest.main()
