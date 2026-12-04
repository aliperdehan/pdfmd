"""The generated reference is current and its known coverage gaps only shrink."""
from __future__ import annotations

import argparse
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
from pdfmd_setup.inventory import Omitted  # noqa: E402
from pdfmd_setup.registry import Setting  # noqa: E402
from scripts import gen_reference as reference  # noqa: E402

BASELINE = Path(__file__).with_name("generated_gaps.txt")
BASELINE_COUNT = 98


def git_listing(*paths):
    process = mock.MagicMock()
    process.stdout = io.BytesIO(b"".join(path.encode("utf-8") + b"\0" for path in paths))
    process.wait.return_value = 0
    process.__enter__.return_value = process
    return process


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
            ("Design", "docs/design/limits(draft.md", "Set pdfmd-options.widget.mode."),
            ("Tests", "tests/test_widgets.py", '"widget.mode", "widget.shapes"'),
        ]
        pages, gaps = reference.render(parser, rows, flags, keys, {"run": "Local setting."}, topics,
                                       parser.format_help(), {"widget-warning": {"lib/widget.py"}}, sources)
        options = pages["options.md"]
        self.assertIn("`-W`, `--widget`, `--widget-alias`", options)
        self.assertIn(r"`'on\|off'`", options)
        self.assertIn("[README](../../README.md), [`--setup`](settings.md)", options)
        self.assertIn("`--picture` | Hidden | `None` | Local setting. only for this run | —", options)
        self.assertIn("[limits(draft.md](../../docs/design/limits%28draft.md)", pages["settings.md"])
        self.assertIn("[test_widgets.py](../../tests/test_widgets.py)", pages["settings.md"])
        self.assertIn("Choose widgets", pages["help-topics.md"])
        self.assertIn("[lib/widget.py](../../lib/widget.py)", pages["diagnostics.md"])
        self.assertEqual(gaps, {"option-doc --picture", "key-test widget.shape"})
        self.assertIn("`key-test widget.shape`", pages["gaps.md"])

    def test_a_name_wrapped_at_a_hyphen_is_joined(self):
        # Python before 3.13 wraps help text at a hyphen; the pages must not depend on which Python wrote them.
        wrapped = "  --x  Checks use excerpt-quote-min-\n       words (3) and a - b."
        self.assertEqual(reference.join_hyphen_wraps(wrapped),
                         "  --x  Checks use excerpt-quote-min-words (3) and a - b.")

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
            (folder / "unchanged.md").write_bytes(b"same\n")       # bytes: write_text would make CRLF on Windows
            (folder / "changed.md").write_bytes(b"old\n")
            (folder / "extra.md").touch()
            expected = {"unchanged.md": "same\n", "changed.md": "new\n", "missing.md": "a page\n"}
            self.assertEqual(reference.stale_pages(folder, expected), {"changed.md", "missing.md", "extra.md"})

    def test_check_detects_newline_only_byte_differences(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "page.md").write_bytes(b"same\r\n")
            self.assertEqual(reference.stale_pages(folder, {"page.md": "same\n"}), {"page.md"})

    def test_write_refuses_a_linked_page_or_output_folder(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            outside = root / "outside"
            outside.mkdir()
            original = outside / "page.md"
            original.write_bytes(b"original\n")
            for link in ("page", "directory"):
                with self.subTest(link=link):
                    folder = root / link
                    try:
                        if link == "page":
                            folder.mkdir()
                            (folder / "page.md").symlink_to(original)
                        else:
                            folder.symlink_to(outside, target_is_directory=True)
                    except OSError as error:
                        self.skipTest(f"symlinks unavailable: {error}")
                    with mock.patch.object(reference, "generate", return_value=({"page.md": "new\n"}, set())), \
                            mock.patch.object(reference, "OUTPUT", folder), mock.patch.object(sys, "argv", ["reference", "--write"]):
                        self.assertEqual(reference.main(), 1)
                    self.assertEqual(original.read_bytes(), b"original\n")

    @unittest.skipUnless(shutil.which("git"), "needs Git")
    def test_tracked_file_limit_is_adjustable_and_gives_a_one_line_hint(self):
        command = [sys.executable, str(ROOT / "scripts" / "gen_reference.py"), "--check", "--max-tracked-files"]
        done = subprocess.run([*command, "1"], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertIn("Raise it with --max-tracked-files N", done.stderr)
        done = subprocess.run([*command, "50000"], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_tracked_file_limit_includes_non_reference_files_and_stops_git(self):
        for limit, exceeds in ((1, True), (2, False), (3, False)):
            with self.subTest(limit=limit):
                process = git_listing("README.md", "unrelated.bin")
                with mock.patch.object(reference.subprocess, "Popen", return_value=process):
                    if exceeds:
                        with self.assertRaisesRegex(ValueError, "tracked file listing exceeds 1"):
                            reference.tracked_paths(ROOT, limit)
                        process.kill.assert_called_once()
                    else:
                        self.assertEqual(reference.tracked_paths(ROOT, limit), ["README.md", "unrelated.bin"])
                        process.kill.assert_not_called()

    def test_tracked_source_resolving_outside_the_checkout_is_refused(self):
        with tempfile.TemporaryDirectory() as scratch:
            parent = Path(scratch)
            root = parent / "checkout"
            root.mkdir()
            outside = parent / "outside.md"
            outside.write_text("Unrelated source.\n", encoding="utf-8")
            try:
                (root / "README.md").symlink_to(outside)
            except OSError as error:
                self.skipTest(f"symlinks unavailable: {error}")
            with mock.patch.object(reference.subprocess, "Popen", return_value=git_listing("README.md")), \
                    self.assertRaisesRegex(ValueError, "source resolves outside the checkout"):
                list(reference.tracked_sources(root))

    def test_invalid_diagnostic_source_gets_a_reference_error(self):
        error = SyntaxError("invalid fixture")
        with mock.patch.object(reference, "generate", side_effect=error), \
                mock.patch.object(sys, "argv", ["reference", "--check"]), mock.patch("sys.stderr") as stderr:
            self.assertEqual(reference.main(), 1)
        self.assertIn("Generated reference: invalid fixture", "".join(call.args[0] for call in stderr.write.call_args_list))

    def test_git_ignores_git_overrides_and_tracked_reads_are_bounded(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            path = "docs/design/limits(draft.md"
            source = root / path
            source.parent.mkdir(parents=True)
            source.write_text("fixture", encoding="utf-8")
            with mock.patch.dict(os.environ, {"GIT_INDEX_FILE": "unexpected", "GIT_CONFIG_COUNT": "4"}), \
                    mock.patch.object(reference.subprocess, "Popen", side_effect=lambda *a, **kw: git_listing(path)) as git:
                self.assertEqual(list(reference.tracked_sources(root)), [("Design", path, "fixture")])
                self.assertFalse([key for key in git.call_args.kwargs["env"] if key.startswith("GIT_")])
                source.write_text("test input exceeds a probe cap", encoding="utf-8")
                with mock.patch.object(reference, "MAX_SOURCE_BYTES", 8, create=True), \
                        self.assertRaisesRegex(ValueError, "exceeds"):
                    list(reference.tracked_sources(root))


if __name__ == "__main__":
    unittest.main()
