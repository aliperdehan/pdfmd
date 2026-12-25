"""v3.31.5: the record of a build. The pure part (pdfmd_buildinfo.record: scrubbing, clipping, naming, pruning) and the
build itself (what is written, when, where, and how a failure points at it)."""

from __future__ import annotations

import os
import re
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)
from env_support import can_symlink  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pdfmd  # noqa: E402,F401
from test_document_limits import LimitProject  # noqa: E402
from pdfmd_buildinfo import build, record  # noqa: E402
from pdfmd_cache.manage import recorded_path  # noqa: E402


def record_path(entry: str, field: str) -> Path | None:
    for line in entry.splitlines():
        name, _, value = line.partition(":")
        if name == field:
            path = recorded_path(value.strip(), home_scrubbed=True)
            return path.resolve() if path is not None else None
    return None


TYPST_COMMAND = re.compile(r"(?m)^CMD  .*\btypst(?:\.exe)?['\"]? compile", re.IGNORECASE)


class Pure(unittest.TestCase):
    def test_windows_command_extension(self):
        self.assertRegex('CMD  "D:/Typesetting/typst.ExE" compile doc.typ', TYPST_COMMAND)

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)

    def test_the_home_folder_becomes_a_tilde(self):
        self.assertEqual(record.scrub_home("CMD pandoc /home/ann/a.md -o /home/ann/a.pdf", "/home/ann"), "CMD pandoc ~/a.md -o ~/a.pdf")
        self.assertEqual(record.scrub_home("C:/Users/ann/a.md", "C:\\Users\\ann"), "~/a.md")
        self.assertEqual(record.scrub_home("nothing", ""), "nothing")

    def test_a_home_relative_record_path_identifies_the_file(self):
        source = self.path / "source.md"
        source.touch()
        saved = record.write(self.path, f"document:  {source}\n", True, 5, 1000, home=str(self.path))
        entry = saved.read_text(encoding="utf-8")
        self.assertIn("document:  ~", entry)
        with mock.patch.object(Path, "home", return_value=self.path):
            self.assertEqual(record_path(entry, "document"), source.resolve())

    def test_output_verification_uses_consistent_file_metadata(self):
        output = self.path / "built.html"
        output.write_text("Original.", encoding="utf-8")
        path_stat = Path.stat

        def stat(path, *args, **kwargs):
            info = path_stat(path, *args, **kwargs)
            if path != output:
                return info
            # The path lookup and open handle can expose different metadata on Windows.
            return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino,
                                   st_size=info.st_size, st_mtime_ns=info.st_mtime_ns,
                                   st_ctime_ns=info.st_ctime_ns + 1)

        with mock.patch.object(Path, "stat", stat):
            fingerprint = record.output_fingerprint(output)
            self.assertIsNotNone(fingerprint)
            record.write(self.path / "source", f"pdfmd build record\nwritten:   {record.output_key(output)} {fingerprint}\n",
                         True, 5, 1000)
            self.assertEqual(record.matching_outputs([output], {self.path}), {output})
            output.write_text("Modified.", encoding="utf-8")
            self.assertEqual(record.matching_outputs([output], {self.path}), set())

    def test_a_long_record_keeps_its_start_and_more_of_its_end(self):
        text = "START\n" + "middle\n" * 5000 + "THE ERROR\n"
        clipped = record.clip(text, 3000)
        self.assertTrue(clipped.startswith("START"))
        self.assertTrue(clipped.rstrip().endswith("THE ERROR"))
        self.assertIn("bytes cut out of the middle", clipped)
        self.assertLessEqual(len(clipped.encode("utf-8")), 3000)
        self.assertLessEqual(len(record.clip("é漢" * 1024, 1024).encode("utf-8")), 1024)
        self.assertEqual(record.clip("short", 3000), "short")

    def test_names_sort_by_time_and_never_collide(self):
        when = datetime(2026, 10, 29, 14, 5, 33)
        first = record.write(self.path, "one", True, 9, 10_000, when, "")
        second = record.write(self.path, "two", True, 9, 10_000, when, "")
        self.assertEqual(first.name, "20261029-140533-ok.log")
        self.assertEqual(second.name, "20261029-140533-2-ok.log")
        self.assertEqual(record.records(self.path), [second, first])
        self.assertEqual(sorted(p.name for p in self.path.iterdir()), sorted([first.name, second.name]))      # no .tmp left

    def test_record_size_limit_applies_to_the_bytes_written_with_windows_defaults(self):
        original_open = Path.open

        def windows_open(path, *args, **kwargs):
            if args and args[0] == "x":
                kwargs.setdefault("newline", "\r\n")
            return original_open(path, *args, **kwargs)

        with mock.patch.object(Path, "open", windows_open):
            result = record.write(self.path, "line\n" * 1024, True, 1, 1024, home="")
        self.assertLessEqual(result.stat().st_size, 1024)
        self.assertNotIn(b"\r\n", result.read_bytes())

    def test_simultaneous_writers_keep_both_records(self):
        when = datetime(2026, 10, 29, 14, 5, 33)
        both_named = Barrier(2)
        calls = iter(range(2))
        file_name = record.file_name

        def race(*args):
            name = file_name(*args)
            if next(calls, None) is not None:
                both_named.wait(timeout=5)
            return name

        def write(text):
            return record.write(self.path, text, True, 5, 1000, when, "")

        with mock.patch.object(record, "file_name", side_effect=race), ThreadPoolExecutor(2) as pool:
            paths = list(pool.map(write, ("first", "second")))
        self.assertEqual([path.read_text(encoding="utf-8") for path in paths], ["first", "second"])

    def test_pruning_keeps_the_newest_and_the_newest_failure(self):
        for second, ok in enumerate([False, True, True, True, True, True]):
            record.write(self.path, f"build {second}", ok, 3, 10_000, datetime(2026, 10, 29, 14, 0, second), "")
        names = [p.name for p in record.records(self.path)]
        self.assertEqual(names, ["20261029-140005-ok.log", "20261029-140004-ok.log", "20261029-140003-ok.log",
                                 "20261029-140000-failed.log"])
        self.assertEqual(record.newest(self.path).name, "20261029-140005-ok.log")
        self.assertEqual(record.newest(self.path, failed=True).name, "20261029-140000-failed.log")

    @unittest.skipIf(os.name == "nt" and sys.version_info < (3, 10),
                     "Path.resolve does not follow a dangling Windows symlink before Python 3.10")
    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_cache_marker_is_checked_again_before_writing(self):
        from pdfmd_buildinfo.build import BuildRecorder

        folder = self.path / "cache" / "pdfmd" / "builds" / "doc"
        folder.mkdir(parents=True)
        tag = folder.parent.parent / "CACHEDIR.TAG"
        outside = self.path / "outside-tag"
        destination = record.cache_destination

        def redirect(path):
            checked = destination(path)
            tag.symlink_to(outside)
            return checked

        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    outside.write_text("existing marker", encoding="utf-8")
                with mock.patch.object(BuildRecorder, "build_folder", return_value=folder), \
                        mock.patch.object(record, "cache_destination", side_effect=redirect), \
                        contextlib.redirect_stderr(io.StringIO()) as errors:
                    entry = BuildRecorder(self.path / "doc.md", [], "on", 1, 1).finish()
                tag.unlink()
                if existing:
                    self.assertEqual(outside.read_text(encoding="utf-8"), "existing marker")
                else:
                    self.assertFalse(outside.exists(), "cache marker was written through the replacement link")
                self.assertIsNone(entry)
                self.assertIn("build log refused", errors.getvalue())

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_prune_checks_each_record_after_the_directory_is_listed(self):
        from pdfmd_buildinfo.build import BuildRecorder

        folder = self.path / "cache" / "pdfmd" / "builds" / "doc"
        outside = self.path / "outside"
        folder.mkdir(parents=True)
        outside.mkdir()
        name = "20260101-080000-ok.log"
        (folder / name).write_text("old record", encoding="utf-8")
        extra = outside / name
        extra.write_text("unrelated file", encoding="utf-8")
        records = record.records

        def redirect(path):
            listed = records(path)
            folder.rename(folder.with_name("held"))
            folder.symlink_to(outside, target_is_directory=True)
            return listed

        with mock.patch.object(BuildRecorder, "build_folder", return_value=folder), \
                mock.patch.object(record, "records", side_effect=redirect), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            entry = BuildRecorder(self.path / "doc.md", [], "on", 1, 1).finish()
        self.assertTrue(extra.is_file(), "prune removed a file outside the cache")
        self.assertIsNone(entry)
        self.assertIn("build log refused", errors.getvalue())

    def test_the_newest_of_several_folders(self):
        other = self.path / "other"
        record.write(self.path, "a", True, 5, 1000, datetime(2026, 10, 29, 14, 0, 0), "")
        record.write(other, "b", True, 5, 1000, datetime(2026, 10, 29, 15, 0, 0), "")
        self.assertEqual(record.newest_of([self.path, other]).parent, other)
        self.assertIsNone(record.newest_of([self.path, other], failed=True))
        self.assertIsNone(record.newest_of([self.path / "none"]))


class VerbosePrint(unittest.TestCase):
    def test_shown_goes_to_the_console_and_hidden_to_the_record_only(self):
        import contextlib
        import io
        lines: list[str] = []
        saved = pdfmd.BUILD["record"]
        pdfmd.BUILD["record"] = lines
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                pdfmd.vprint(True, "seen", 1)
                pdfmd.vprint(False, "hidden", 2)
                pdfmd.vprint(False, "a", "b", sep="-")
            self.assertEqual(out.getvalue(), "seen 1\n")
            self.assertEqual(lines, ["hidden 2", "a-b"])
        finally:
            pdfmd.BUILD["record"] = saved

    def test_no_record_running_nothing_happens(self):
        saved = pdfmd.BUILD["record"]
        pdfmd.BUILD["record"] = None
        try:
            pdfmd.vprint(False, "nowhere")
        finally:
            pdfmd.BUILD["record"] = saved


class TexDetails(unittest.TestCase):
    def test_reads_package_declarations_and_the_year_of_the_engine_that_ran(self):
        from pdfmd_buildinfo.build import record_tex
        lines = []
        with mock.patch.dict(pdfmd.BUILD, record=lines):
            record_tex("  This is pdfTeX, Version 1 (TeX Live 2026)\n"
                       "Package: amsmath 2025/07/09 v2.17z AMS math features\n"
                       "File: example.sty 2002/01/01 v1.0 Example\n"
                       "File: logo.png Graphic file\n"
                       "Package: amsmath 2025/07/09 v2.17z AMS math features\n")
        self.assertEqual(lines, ["TeX Live year: 2026", "LaTeX package: amsmath 2025/07/09 v2.17z",
                                 "LaTeX package: example 2002/01/01 v1.0"])

    def test_the_recorder_distinguishes_output_directory_options_from_names(self):
        from pdfmd_buildinfo.build import recorded_pandoc_tex

        for options, capture in ((["outdir.md", "--pdf-engine-opt=-jobname=output-directory"], True),
                                 (["--pdf-engine-opt", "-output-directory=chosen"], False),
                                 (["--pdf-engine-opt=--outdir", "--pdf-engine-opt=chosen"], False),
                                 (["-ddefaults.yaml"], False)):
            with self.subTest(options=options), mock.patch.dict(pdfmd.BUILD, record=[]):
                command = ["pandoc", *options]
                runner = mock.Mock(return_value=subprocess.CompletedProcess(command, 0, "", ""))
                recorded_pandoc_tex(runner, command, Path("out.pdf"), "pdflatex")
                prepared, _ = runner.call_args.args
                if capture:
                    self.assertEqual(prepared[:-1], command)
                    self.assertTrue(prepared[-1].startswith("--pdf-engine-opt=-output-directory="))
                else:
                    self.assertEqual(prepared, command)

    def test_tectonic_gets_no_second_output_directory(self):
        """Pandoc names one itself, and Tectonic 0.17 stops at a second `--outdir`."""
        from pdfmd_buildinfo.build import recorded_pandoc_tex

        with mock.patch.dict(pdfmd.BUILD, record=[]):
            command = ["pandoc", "d.md", "--pdf-engine=tectonic"]
            runner = mock.Mock(return_value=subprocess.CompletedProcess(command, 0, "This is Tectonic, TeX Live 2026", ""))
            recorded_pandoc_tex(runner, command, Path("out.pdf"), "tectonic")
            runner.assert_called_once_with(command, Path("out.pdf"))
            self.assertIn("TeX Live year: 2026", "\n".join(pdfmd.BUILD["record"]))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Builds(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.cache = self.path / "cache"
        self.env = {key: value for key, value in os.environ.items() if key != "PDFMD_BUILD_LOG"}
        self.env["XDG_CACHE_HOME"] = self.env["LOCALAPPDATA"] = str(self.cache)        # the cache folder: XDG, on Windows LOCALAPPDATA
        self.env["PDFMD_NO_PROMPT"] = "1"

    def run_pdfmd(self, *arguments, front="", good=True):
        (self.path / "d.md").write_text(f"---\ntitle: T\n{front}---\n\nText.\n", encoding="utf-8")
        extra = [] if good else ["--template", "missing.html"]
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", "html", "--no-stamp", *extra, *arguments],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.path, env=self.env)

    def records(self, base=None):
        return sorted((base or self.cache).rglob("*.log"))

    def test_a_good_build_leaves_a_record_with_what_it_ran(self):
        done = self.run_pdfmd()
        found = self.records()
        self.assertEqual(len(found), 1, done.stderr)
        self.assertTrue(found[0].name.endswith("-ok.log"))
        text = found[0].read_text(encoding="utf-8")
        for expected in ("pdfmd build record", "result:    ok", "command:   pdfmd d.md --to html", "CMD  pandoc d.md",
                         "what pdfmd printed, and what it ran", "TIME  d.md"):
            self.assertIn(expected, text)
        self.assertEqual(record.matching_outputs([self.path / "d.html"], {self.cache / "pdfmd" / "builds"}),
                         {self.path / "d.html"})
        (self.path / "d.html").write_text("<p>Edited</p>", encoding="utf-8")
        self.assertEqual(record.matching_outputs([self.path / "d.html"], {self.cache / "pdfmd" / "builds"}), set())
        self.assertNotIn("full record", done.stdout)               # nothing to point at when the build went well

    def test_report_routes_record_the_final_output(self):
        (self.path / "b.md").write_text("---\nchapter: 2\n---\n\nSecond.\n", encoding="utf-8")
        for mode in ("route", "patch"):
            with self.subTest(mode=mode):
                (self.path / "a.md").write_text(
                    f"---\nchapter: 1\npdfmd-options: {{report-build: {mode}}}\n---\n\nFirst.\n", encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "-r", "a.md", "b.md",
                                       "--to", "html", "-o", mode + ".html", "--no-backup", "--no-stamp"],
                                      cwd=self.path, env=self.env, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                found = [p.read_text(encoding="utf-8") for p in self.records()]
                self.assertTrue(any("result:    ok" in entry and record_path(entry, "output") == (self.path / (mode + ".html")).resolve()
                                    and "CMD  pandoc" in entry for entry in found), found)
                output = self.path / (mode + ".html")
                self.assertEqual(record.matching_outputs([output], {self.cache / "pdfmd" / "builds"}), {output})

    @unittest.skipUnless(shutil.which("pdflatex"), "needs pdfLaTeX")
    def test_pandoc_and_direct_tex_record_the_loaded_package(self):
        (self.path / "sample-record.sty").write_text(
            "\\ProvidesPackage{sample-record}[2024/04/05 v1.2 Synthetic package]\n", encoding="utf-8")
        for name in ("a.md", "outdir.md"):
            (self.path / name).write_text(
                "---\nheader-includes: '\\usepackage{sample-record}'\n---\n\nExample.\n", encoding="utf-8")
        (self.path / "b.tex").write_text(
            "\\documentclass{article}\n\\usepackage{sample-record}\n"
            "\\begin{document}Example.\\end{document}\n", encoding="utf-8")
        for name in ("a.md", "outdir.md", "b.tex"):
            with self.subTest(name=name):
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), name, "-e", "pdflatex",
                                       "--no-backup", "--no-stamp"], cwd=self.path, env=self.env,
                                      capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                found = [p.read_text(encoding="utf-8") for p in self.records()]
                self.assertTrue(any(record_path(entry, "document") == (self.path / name).resolve()
                                    and "LaTeX package: sample-record 2024/04/05 v1.2" in entry
                                    for entry in found), found)
        self.assertFalse(list(self.path.glob("*.log")))

    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_direct_typst_has_a_record(self):
        (self.path / "a.typ").write_text("Example.\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "a.typ", "--no-backup", "--no-stamp"],
                              cwd=self.path, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(len(self.records()), 1)
        text = self.records()[0].read_text(encoding="utf-8")
        self.assertIn("result:    ok", text)
        self.assertRegex(text, TYPST_COMMAND)
        self.assertEqual(record_path(text, "output"), (self.path / "a.pdf").resolve())

    def test_the_record_holds_every_line_that_only_verbose_prints(self):
        (self.path / "metadata.yaml").write_text("author: A\n", encoding="utf-8")      # a file pdfmd finds by itself: an AUTO line of our own
        quiet = self.run_pdfmd()
        self.assertNotIn("AUTO ", quiet.stdout)                       # the console is as it was without -v
        record_text = self.records()[0].read_text(encoding="utf-8")
        loud = self.run_pdfmd("--verbose", "--build-log", "off")
        auto = [line for line in loud.stdout.splitlines() if line.startswith("AUTO ")]
        self.assertTrue(any(line.startswith("AUTO YAML") and "metadata.yaml" in line for line in auto), loud.stdout)
        for line in auto:
            self.assertIn(line.split("  ")[0] + "  ", record_text, line)

    def test_verbose_names_the_record(self):
        self.assertRegex(self.run_pdfmd("--verbose").stdout, r"(?m)^RECORD  \S+-ok\.log$")

    def test_a_failed_build_points_at_its_record_and_the_record_says_why(self):
        done = self.run_pdfmd(good=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertRegex(done.stdout, r"(?m)^      full record: \S+-failed\.log$")
        failed = [p for p in self.records() if p.name.endswith("-failed.log")]
        self.assertEqual(len(failed), 1)
        text = failed[0].read_text(encoding="utf-8")
        self.assertIn("result:    FAILED", text)
        self.assertNotIn("\nwritten:", text)
        self.assertIn("Could not find data file", text)

    def test_a_good_build_after_a_failure_does_not_erase_it(self):
        self.run_pdfmd(good=False)
        self.run_pdfmd()
        self.run_pdfmd()
        shown = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--last-build", "--failed", "d.md"],
                               capture_output=True, text=True, encoding="utf-8", cwd=self.path, env=self.env)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("result:    FAILED", shown.stdout)
        latest = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--last-build", "d.md"],
                                capture_output=True, text=True, encoding="utf-8", cwd=self.path, env=self.env)
        self.assertIn("result:    ok", latest.stdout)

    def test_off_and_failed_only(self):
        self.run_pdfmd("--build-log", "off")
        self.run_pdfmd(front="pdfmd-options:\n  build-log: off\n")
        self.assertEqual(self.records(), [])
        self.run_pdfmd("--build-log", "failed")
        self.assertEqual(self.records(), [])
        self.run_pdfmd("--build-log", "failed", good=False)
        self.assertEqual([p.name.endswith("-failed.log") for p in self.records()], [True])

    def test_the_command_line_beats_the_document(self):
        self.run_pdfmd("--build-log", "on", front="pdfmd-options:\n  build-log: off\n")
        self.assertEqual(len(self.records()), 1)

    def test_only_the_newest_records_stay(self):
        for _ in range(4):
            self.run_pdfmd(front="pdfmd-options:\n  build-log-keep: 2\n")
        self.assertEqual(len(self.records()), 2)

    def test_the_record_can_sit_beside_the_document(self):
        self.run_pdfmd(front="pdfmd-options:\n  cache:\n    location: document\n")
        self.assertEqual(self.records(self.cache), [])
        beside = self.records(self.path / ".cache")
        self.assertEqual(len(beside), 1)
        shown = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--last-build", "d.md"],
                               capture_output=True, text=True, encoding="utf-8", cwd=self.path, env=self.env)
        self.assertIn("pdfmd build record", shown.stdout)

    def test_document_local_records_keep_same_stem_sources_separate(self):
        for name in ("shared.md", "shared.markdown"):
            (self.path / name).write_text(
                "---\npdfmd-options: {build-log-keep: 1}\n---\n\nText.\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), name, "--to", "html",
                                   "-o", name + ".html", "--cache-location", "document", "--no-stamp", "--no-backup"],
                                  capture_output=True, encoding="utf-8", cwd=self.path, env=self.env)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for name in ("shared.md", "shared.markdown"):
            with self.subTest(name=name):
                shown = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--last-build", name],
                                       capture_output=True, encoding="utf-8", cwd=self.path, env=self.env)
                self.assertEqual(shown.returncode, 0, shown.stderr)
                self.assertEqual(record_path(shown.stdout, "document"), (self.path / name).resolve())
        self.assertEqual(len(self.records(self.path / ".cache")), 2)

    def test_legacy_local_records_are_looked_up_by_document(self):
        folder = self.path / ".cache" / "pdfmd" / "builds" / "shared"
        for index, name in enumerate(("shared.md", "shared.markdown"), 1):
            (self.path / name).write_text("Text.\n", encoding="utf-8")
            record.write(folder, f"pdfmd build record\ndocument:  {self.path / name}\n\n",
                         ok=False, keep=2, limit=1000, when=datetime(2026, 1, index))
        shown = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--last-build", "shared.md", "--failed"],
                               capture_output=True, encoding="utf-8", cwd=self.path, env=self.env)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(record_path(shown.stdout, "document"), (self.path / "shared.md").resolve())

    def test_no_record_is_said_and_fails(self):
        (self.path / "d.md").write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        shown = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--last-build", "d.md"],
                               capture_output=True, text=True, encoding="utf-8", cwd=self.path, env=self.env)
        self.assertEqual(shown.returncode, 1)
        self.assertIn("no record of a build", shown.stderr)
        again = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--failed", "d.md"],
                               capture_output=True, text=True, encoding="utf-8", cwd=self.path, env=self.env)
        self.assertIn("--failed goes with --last-build", again.stderr)

    def test_a_cache_that_cannot_be_written_does_not_fail_the_build(self):
        (self.path / "blocked").write_text("a file where the cache folder should be", encoding="utf-8")
        self.env["XDG_CACHE_HOME"] = self.env["LOCALAPPDATA"] = str(self.path / "blocked")
        done = self.run_pdfmd()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.path / "d.html").is_file())


class KeepLimit(LimitProject):
    def test_user_ceiling_for_build_records(self):
        self.assert_policy("build-log-keep", "{build-log-keep: 2}", "{build-log-keep: 1}",
                           "{build-log-keep: 20}", (2, 1, 20),
                           lambda: build.resolve_build_log(self.source, [])[1])

    def test_build_enforces_the_limit(self):
        self.configure("{build-log-keep: 2}")
        self.put("{build-log-keep: 20}")
        with mock.patch.dict(os.environ, self.env):
            folder = build.build_record_folders(self.source, [])[0]
            for minute in range(4):
                record.write(folder, "older", True, 20, 2048, datetime(2020, 1, 1, 0, minute))
        self.assert_clamped_build("build-log-keep", "--build-log", "on")
        self.assertEqual(len(record.records(folder)), 2)


class SizeLimit(LimitProject):
    def test_sub_kib_cap_is_invalid(self):
        self.configure("{build-log-max-size: 2}")
        self.put("{build-log-max-size: 0.5}")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(build.resolve_build_log(self.source, [])[2], 2)
        self.assertIn("build-log-max-size", errors.getvalue())
        self.assertIn("at least 1", errors.getvalue())

    def test_user_ceiling_for_build_records(self):
        self.assert_policy("build-log-max-size", "{build-log-max-size: 2}", "{build-log-max-size: 1}",
                           "{build-log-max-size: 20}", (2, 1, 20),
                           lambda: build.resolve_build_log(self.source, [])[2])

    def test_build_enforces_the_limit(self):
        self.configure("{build-log-max-size: 2}")
        self.put("{build-log-max-size: 20}")
        # The logged command alone exceeds the limit, even with short CI paths.
        title = "record-padding-" * 200
        self.assert_clamped_build("build-log-max-size", "--verbose", "--build-log", "on", f"--metadata=title:{title}")
        done = self.command(self.source, "--last-build")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("bytes cut out of the middle (build-log-max-size)", done.stdout)


if __name__ == "__main__":
    unittest.main()
