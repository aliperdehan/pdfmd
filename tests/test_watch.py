"""Watch snapshots notice input changes without reacting to build outputs."""
import os
import shutil
import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pdfmd
from pdfmd_watch import watch_signature


class WatchPin(unittest.TestCase):
    def test_selector_does_not_rewrite_an_option_value(self):
        chosen = Path("chosen.md")
        for argv, expected in (
            (["--input=#intro", "-o", "#intro"], ["--input=chosen.md#intro", "-o", "#intro"]),
            (["-o", "#intro", "--input", "#intro"], ["-o", "#intro", "--input", "chosen.md#intro"]),
            (["-o", "#intro", "#intro"], ["-o", "#intro", "chosen.md#intro"]),
            (["-o", "#intro", "--", "#intro"], ["-o", "#intro", "--", "chosen.md#intro"]),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(pdfmd.pinned_watch_argv(argv, [Path("#intro")], chosen), expected)


class WatchSignature(unittest.TestCase):
    def test_degraded_success_keeps_watching_and_rebuilds_on_a_change(self):
        from pdfmd_watch import run_watch

        source = Path("chosen.md")
        with patch("pdfmd_watch.subprocess.run", return_value=subprocess.CompletedProcess([], 3)) as build, \
                patch("pdfmd_watch.watch_output", return_value=source.with_suffix(".pdf")), \
                patch("pdfmd_watch.watch_signature", side_effect=[(), ("changed",), KeyboardInterrupt()]):
            run_watch(source, ["--watch", "--exit-degraded"], None, None, None, None)
        self.assertEqual(build.call_count, 2)
        self.assertIn("--exit-degraded", build.call_args.args[0])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_named_part_uses_scaffold_chatter_for_watch_progress(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, True)
        root = Path(directory)
        scaffold = root / "book.md"
        scaffold.write_text("---\npdfmd-options: {parts: auto, chatter: off}\n---\n\nOpening.\n",
                            encoding="utf-8")
        parts = root / "parts"
        parts.mkdir()
        part = parts / "01-intro.md"
        part.write_text("# Intro\n\nPart body.\n", encoding="utf-8")
        output = root / "result.html"
        launcher = Path(pdfmd.__file__).parent / "scripts" / "pdfmd"
        for level in ("off", "normal"):
            with self.subTest(level=level), (root / "watch.txt").open("w+", encoding="utf-8") as log:
                command = [sys.executable, "-u", str(launcher), "--watch", str(part), "--to", "html",
                           "-o", output.name, "--no-stamp", "--no-backup"]
                if level == "normal":
                    command.append("--chatter=normal")
                process = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=log,
                                           stderr=subprocess.STDOUT)
                try:
                    deadline = time.monotonic() + 15
                    while process.poll() is None and not output.is_file() and time.monotonic() < deadline:
                        time.sleep(0.1)
                finally:
                    if process.poll() is None:
                        process.terminate()
                    process.wait(timeout=10)
                log.seek(0)
                text = log.read()
                self.assertTrue(output.is_file(), text)
                output.unlink()
                self.assertEqual("WATCH  " in text, level == "normal", text)

    def test_deleting_older_metadata_changes_signature(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = root / "metadata.yaml"
            metadata.write_text("title: Test", encoding="utf-8")
            source = root / "report.md"
            source.write_text("Source", encoding="utf-8")
            os.utime(metadata, (1, 1))
            before = watch_signature(source)
            metadata.unlink()
            self.assertNotEqual(watch_signature(source), before)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_watch_rebuilds_after_metadata_deletion_and_ignores_output_changes(self):
        # cleaned up leniently: on Windows, terminate() ends pdfmd but not a Pandoc child still running in the folder, which
        # keeps it busy for a moment (CI, windows-latex)
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, True)
        root = Path(directory)
        (root / "report.md").write_text("Watch body.\n", encoding="utf-8")
        metadata = root / "metadata.yaml"
        metadata.write_text("title: Test\n", encoding="utf-8")
        os.utime(metadata, (1, 1))
        output = root / "result.html"
        env = {**os.environ, "TMPDIR": directory, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
               "XDG_CONFIG_HOME": str(root / "config"), "XDG_CACHE_HOME": str(root / "cache"),
               "XDG_DATA_HOME": str(root / "data")}
        process = subprocess.Popen([sys.executable, str(Path(pdfmd.__file__).parent / "scripts/pdfmd"),
                                    "--watch", "report.md", "--to", "html", "-o", "result.html",
                                    "--no-stamp", "--no-backup"], cwd=root, env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 15
            while not output.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertTrue(output.exists())
            time.sleep(2)
            output.write_text("external output change", encoding="utf-8")
            time.sleep(2)
            self.assertEqual(output.read_text(encoding="utf-8"), "external output change")
            metadata.unlink()
            deadline = time.monotonic() + 15
            while output.read_text(encoding="utf-8") == "external output change" and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertIn("Watch body", output.read_text(encoding="utf-8"))
        finally:
            process.terminate()
            process.wait(timeout=10)

    def test_add_change_and_delete_inputs_but_ignore_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "report.md"
            source.write_text("Source", encoding="utf-8")
            output = root / "report.pdf"
            output.write_text("Output", encoding="utf-8")
            baseline = watch_signature(source, {output})
            output.write_text("Changed output", encoding="utf-8")
            self.assertEqual(watch_signature(source, {output}), baseline)
            metadata = root / "metadata.yaml"
            metadata.write_text("title: First", encoding="utf-8")
            added = watch_signature(source, {output})
            self.assertNotEqual(added, baseline)
            metadata.write_text("title: Longer title", encoding="utf-8")
            self.assertNotEqual(watch_signature(source, {output}), added)
            metadata.unlink()
            self.assertEqual(watch_signature(source, {output}), baseline)
            parts = root / "parts"
            parts.mkdir()
            part = parts / "one.md"
            part.write_text("Part", encoding="utf-8")
            self.assertNotEqual(watch_signature(source, {output}), baseline)
            part.unlink()
            self.assertEqual(watch_signature(source, {output}), baseline)
