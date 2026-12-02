"""The single-object CLI build result (D191)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
PANDOC = shutil.which("pandoc")
FIELDS = {"api", "status", "paths", "outputs", "engine", "fallbacks", "found", "defaults",
          "warnings", "degraded", "error", "timings", "record"}


class Result(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pdfmd-result-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.write("chapter.md", "# Chapter\n\nHello.\n")
        self.env = {**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1", "PDFMD_NO_SOFFICE": "1"}

    def write(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_pdfmd(self, *args, script=None, add_json=True):
        command = [str(ROOT / "scripts" / "pdfmd")] if script is None else ["-c", script, str(ROOT)]
        flag = ["--json"] if add_json else []
        return subprocess.run([sys.executable, *command, *flag, *args], cwd=self.folder, env=self.env,
                              capture_output=True, stdin=subprocess.DEVNULL, encoding="utf-8", timeout=90)

    def record(self, done, code=0, status="ok"):
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        record = json.loads(done.stdout)
        self.assertEqual(set(record), FIELDS)
        self.assertEqual(record["api"], 1)
        self.assertEqual(record["status"], status)
        self.assertEqual(bool(record["degraded"]), status == "degraded")
        self.assertGreaterEqual(record["timings"]["total_s"], 0)
        return record

    def test_usage_and_batch(self):
        cases = [
            (("chapter.md", "--json=true"), "ignored explicit argument"),
            (("--json=false", "chapter.md"), "ignored explicit argument"),
            (("chapter.md", "--json", "--font"), "expected one argument"),
            (("--font", "--json", "chapter.md"), "expected one argument"),
            (("--show-config", "--json", "--font"), "expected one argument"),
            (("--json", "-qqqq"), "at most three times"),
            (("--json", "-b"), "batch"),
            (("--json", "--dry-run"), "--dry-run"),
            (("chapter.md", "-o", "-", "--json"), "file destination"),
        ]
        for arguments, phrase in cases:
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd(*arguments, add_json=False)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertTrue(done.stdout, done.stderr.splitlines()[-1])
                result = self.record(done, 2, "failed")
                error = result["error"]
                self.assertEqual(error["id"], "usage-error")
                self.assertIn(phrase, error["message"])
                self.assertIn(error["message"], done.stderr)
                self.assertEqual(error["fix"], "pdfmd --help")
                self.assertEqual(result["outputs"], [])

    def test_usage_record_requires_a_pdfmd_json_option(self):
        for arguments in (("--font",), ("--font", "--", "--json=true")):
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd(*arguments, add_json=False)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertEqual(done.stdout, "")
                self.assertIn("expected one argument", done.stderr)

    def test_excerpts_spellings_keep_their_own_json_output(self):
        added = self.run_pdfmd("--excerpts", "add", "--remark", "A note", "--json", add_json=False)
        self.assertEqual(added.returncode, 0, added.stderr)
        ident = json.loads(added.stdout)["id"]
        for option in ("--exce", "--excer", "--excerp", "--excerpt", "--excerpts"):
            with self.subTest(option=option):
                done = self.run_pdfmd(option, "list", "--json", add_json=False)
                self.assertEqual(done.returncode, 0, done.stderr)
                records = json.loads(done.stdout)
                self.assertIsInstance(records, list)
                self.assertEqual([entry["id"] for entry in records], [ident])

                done = self.run_pdfmd(option, "show", "--json", add_json=False)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertEqual(set(json.loads(done.stdout)), {"error"})

                outer = self.record(self.run_pdfmd(option, "list", "--json"), 2, "failed")
                self.assertEqual(outer["error"]["id"], "usage-error")
                self.assertIn("Put --json after the --excerpts action", outer["error"]["message"])

    def test_record_ids_use_the_mute_parser(self):
        script = """
import sys
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_base import result_event
from pdfmd_result import run

def build():
    result_event('diagnostic', 'warning', '  A-WARNING  ', 'WARN  named', None, None)
    result_event('diagnostic', 'warning', 'left,right', 'WARN  ambiguous', None, None)
    if sys.argv[1] == 'failed':
        result_event('diagnostic', 'error', '  BAD Route  ', 'ERROR  rejected', None, None)
        raise SystemExit(1)
    result_event('degrade', '  A-Warning  ', 'degraded')
    result_event('degrade', 'left,right', 'unknown reason')

run(build, [])
"""
        degraded = self.record(self.run_pdfmd("degraded", script=script, add_json=False), status="degraded")
        failed = self.record(self.run_pdfmd("failed", script=script, add_json=False), 1, "failed")
        for record in (degraded, failed):
            self.assertEqual([entry["id"] for entry in record["warnings"]], ["a-warning", None])
        self.assertEqual([entry["id"] for entry in degraded["degraded"]], ["a-warning", "unknown"])
        self.assertEqual(failed["error"]["id"], "bad route")

    def test_usage_errors_after_parsing_and_at_early_exits(self):
        (self.folder / "empty").mkdir()
        self.write("scan.pdf", "")
        aliases = ("-V", "colourlinks=true", "-V", "colorlinks=true")
        cases = [
            (("--show-config", *aliases, "--font"), "expected one argument"),
            (("--show-config", "--doctor"), "either --show-config or --doctor"),
            (("--show-config", "--deep"), "--deep goes with --doctor"),
            (("--show-config", "missing.md"), "missing.md"),
            (("--doctor", "missing.md"), "missing.md"),
            (("--doctor", "chapter.md", "empty"), "accepts one document"),
            (("--doctor", "--completion", "bash"), "--completion"),
            (("--help", "debug"), "--help"),
            (("--version",), "--version"),
            (("--excerpts", "list"), "--excerpts"),
            (("--bopen=invalid",), "is not a selector"),
            (("--bopen=",), "empty"),
            (("--report", "empty"), "No Markdown files found"),
            (("--report", "chapter.md", "missing.md"), "missing.md"),
            (("missing.md",), "missing.md"),
            (("-",), "standard input was empty"),
            (("chapter.md", "--no-auto", "made-up"), "Unknown --no-auto kind"),
            (("chapter.md", "--merge", "--no-embed-metadata"), "contradicts"),
            (("chapter.md", "--report", "--presentation"), "cannot be combined"),
            (("chapter.md", "--paragraph-spacing=invalid"), "--paragraph-spacing"),
            (("chapter.md", "--preset=missing"), "unknown preset"),
            (("chapter.md", "--to="), "needs at least one output format"),
            (("chapter.md", "--log", "chapter.md"), "is the build input or output"),
            (("chapter.md", "--line-numbers=²"), "--line-numbers STEP"),
            (("scan.pdf", "--to", "invalid"), "reads a PDF as Markdown"),
            (("scan.pdf", "--stdout"), "needs a file destination"),
            (("scan.pdf", "--crop", "--crop-page=0"), "--crop-page"),
            (("missing.pdf", "--crop"), "no such file"),
        ]
        digits = getattr(sys, "get_int_max_str_digits", lambda: 0)()
        if digits:
            cases.append((("--bopen=f" + "9" * (digits + 1),), "is not a selector"))
        for arguments, message in cases:
            with self.subTest(option=arguments[0].partition("=")[0]):
                done = self.run_pdfmd(*arguments)
                record = self.record(done, 2, "failed")
                error = record["error"]
                self.assertEqual(error["id"], "usage-error")
                self.assertIn(message, error["message"])
                self.assertIn(error["message"], done.stderr)
                self.assertEqual(error["fix"], "pdfmd --help")
                self.assertEqual(record["outputs"], [])
                self.assertIsNone(record["record"])
        done = self.run_pdfmd("chapter.md", "--jso", "--font", add_json=False)
        self.assertEqual(self.record(done, 2, "failed")["error"]["id"], "usage-error")
        plain = self.run_pdfmd("missing.md", add_json=False)
        self.assertEqual(plain.returncode, 1, plain.stdout + plain.stderr)
        self.assertIn("missing.md", plain.stderr)
        self.env["PDFMD_CONFIG"] = str(self.write("config.yaml", "disabled: [crop]\n"))
        for as_json in (False, True):
            done = self.run_pdfmd("chapter.md", "--crop", "--bopen=invalid", add_json=as_json)
            self.assertIn("features are switched off", done.stderr)
            if as_json:
                self.assertEqual(self.record(done, 2, "failed")["error"]["id"], "usage-error")
            else:
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_successful_config_report_keeps_preparse_chatter_off_stdout(self):
        done = self.run_pdfmd("--show-config", "-V", "colourlinks=true", "-V", "colorlinks=true")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["format"], "pdfmd-config")
        self.assertIn("colourlinks ignored", done.stderr)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_pandoc_usage_errors(self):
        for options, message in (
            (("--to", "made-up"), "Unknown output format"),
            (("--from", "made-up", "--to", "html"), "Unknown input format"),
            (("--made-up-option", "--to", "html"), "Unknown option"),
        ):
            with self.subTest(options=options):
                done = self.run_pdfmd("chapter.md", *options)
                record = self.record(done, 2, "failed")
                self.assertEqual(record["error"]["id"], "usage-error")
                self.assertIn(message, record["error"]["message"])
                self.assertIn(record["error"]["message"], done.stderr)

    def test_one_build_guard_uses_normalised_inputs(self):
        (self.folder / "notes").mkdir()
        self.write("one.pdf", "")
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
with patch('pdfmd_batch.prepare_inputs', side_effect=AssertionError('reached batch dispatch')), \
     patch.object(pdfmd, 'route_pdf_input', side_effect=AssertionError('reached PDF dispatch')):
    pdfmd.main()
"""
        cases = [
            ("--bopen", "notes", "chapter.md"),
            ("--bopen=notes", "--input", "chapter.md"),
            ("chapter.md", "--input", "second.md"),
            ("--input", "chapter.md", "--input", "second.md"),
            ("--template", "chapter.md", "one.pdf"),
            ("--csl", "chapter.md", "one.pdf"),
            ("--defaults", "chapter.md", "one.pdf"),
        ]
        for arguments in cases:
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd(*arguments, script=script)
                result = self.record(done, 2, "failed")
                message = "--json describes one build"
                self.assertIn(message, result["error"]["message"])
                self.assertIn(message, done.stderr)
                self.assertEqual(result["outputs"], [])

    def test_report_does_not_dispatch_standalone_pdf_operations(self):
        self.write("first.pdf", "%PDF-1.4\n")
        self.write("second.PDF", "%PDF-1.4\n")
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
with patch.object(pdfmd, 'picture_command', side_effect=AssertionError('reached PDF export')), \
     patch.object(pdfmd, 'route_pdf_input', side_effect=AssertionError('reached PDF reader')):
    pdfmd.main()
"""
        cases = [
            ("first.pdf", "second.PDF", "--crop"),
            ("first.pdf", "second.PDF", "-o", "images.png"),
            ("--input", "first.pdf", "--input", "second.PDF", "--to", "png,jpg"),
            ("first.pdf", "second.PDF"),
            ("chapter.md", "first.pdf", "--crop"),
            ("first.pdf", "--crop"),
        ]
        for arguments in cases:
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd("--report", *arguments, script=script)
                result = self.record(done, 2, "failed")
                self.assertEqual(result["error"]["id"], "usage-error")
                self.assertIn("--report", result["error"]["message"])
                self.assertIn("PDF inputs", result["error"]["message"])
                self.assertEqual(result["outputs"], [])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_single_report_and_discoveries(self):
        self.write("metadata.yaml", "title: Discovered\n")
        result = self.record(self.run_pdfmd("chapter.md", "-t", "latex", "--summary", "--verbose", "--build-log", "on"))
        self.assertEqual(result["outputs"], [{"path": str(self.folder / "chapter.tex"), "format": "latex"}])
        self.assertIn({"kind": "metadata", "path": str(self.folder / "metadata.yaml")}, result["found"])
        self.assertTrue(any(item["name"] == "margin" for item in result["defaults"]), result)
        self.assertTrue(Path(result["record"]).is_file())
        self.write("second.md", "# Second\n\nAnother chapter.\n")
        for mode in ("route", "patch"):
            with self.subTest(mode=mode):
                self.write("metadata.yaml", f"pdfmd-options: {{report-build: {mode}}}\n")
                report = self.record(self.run_pdfmd("-r", "chapter.md", "second.md", "-o", "report.html"))
                self.assertEqual(report["outputs"], [{"path": str(self.folder / "report.html"), "format": "html"}])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_failed_and_stale_output(self):
        self.write("chapter.md", "---\ntitle: [\n---\n\nBody.\n")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.html"), 1, "failed")
        self.assertTrue(result["error"]["message"])
        self.assertEqual(result["outputs"], [])
        old = self.write("target.html", "earlier file")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.html"), 1, "degraded")
        self.assertEqual([item["id"] for item in result["degraded"]], ["stale-output"])
        self.assertEqual(old.read_text(encoding="utf-8"), "earlier file")

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_warning_id_and_unnamed_warning(self):
        self.write("image.png", "data")
        self.write("chapter.md", "![Caption](image.png)\n")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.html", "--max-asset-mb", "0.000001",
                                            "--max-output-mb", "0.000001", "-qqq"))
        self.assertTrue(any(item["id"] == "asset-large" and item["source"] == str(self.folder / "chapter.md")
                            for item in result["warnings"]), result)
        self.assertTrue(any(item["id"] is None and "output budget" in item["message"]
                            for item in result["warnings"]), result)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_path_forms_and_precedence(self):
        self.write("metadata.yaml", "pdfmd-options: {json-paths: typed}\n")
        self.write("image.png", "data")
        self.write("chapter.md", "![Caption](image.png)\n")
        output = self.folder / "out.html"
        options = ("--full-paths", "--max-asset-mb", "0.000001")
        typed = self.record(self.run_pdfmd("chapter.md", "-o", "./out.html", "--build-log", "off", *options))
        self.assertEqual((typed["paths"], typed["outputs"][0]["path"], typed["record"]), ("typed", "./out.html", None))
        absolute = self.record(self.run_pdfmd("chapter.md", "-o", "out.html", "--json-paths", "absolute"))
        self.assertEqual((absolute["paths"], absolute["outputs"][0]["path"]), ("absolute", str(output)))
        script = """
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
with patch.object(Path, 'home', return_value=Path.cwd()):
    pdfmd.main()
"""
        home = self.record(self.run_pdfmd("chapter.md", "-o", "out.html", "--json-paths=home", *options, script=script))
        self.assertEqual((home["paths"], home["outputs"][0]["path"]), ("home", "~/out.html"))
        for result, source in ((typed, "chapter.md"), (home, "~/chapter.md")):
            with self.subTest(mode=result["paths"]):
                warning = next(item for item in result["warnings"] if item["id"] == "asset-large")
                self.assertEqual(warning["source"], source)
                self.assertIn(str(self.folder / "chapter.md"), warning["message"])

    def test_standalone_ocr_and_text_read_use_config_and_cli_path_forms(self):
        self.write("scan.pdf", "")
        self.write("notes.txt", "Words\n")
        self.write("metadata.yaml", "pdfmd-options: {json-paths: home}\n")
        (self.folder / ".pdfmd").mkdir()
        self.write(".pdfmd/config.yaml", "options: {json-paths: home}\n")
        self.env["PDFMD_CONFIG"] = str(self.write("user.yaml", "options: {json-paths: typed}\n"))
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
writer = "import sys; from pathlib import Path; Path(sys.argv[sys.argv.index('-o')+1]).write_text('Words', encoding='utf-8')"
with patch("pdfmd_routing.find_batchocr", return_value=[sys.executable, "-c", writer]), \\
     patch.object(pdfmd, "batchocr_version", return_value=None), patch.object(pdfmd, "pypdf", None):
    pdfmd.main()
"""
        for input_args in (("scan.pdf",), ("notes.txt", "--text-to-markdown=auto")):
            with self.subTest(input=input_args[0]):
                args = (*input_args, "-o", "./out.md")
                typed = self.record(self.run_pdfmd(*args, script=script))
                self.assertEqual((typed["paths"], typed["outputs"][0]["path"]), ("typed", "./out.md"))
                absolute = self.record(self.run_pdfmd(*args, "--json-paths=absolute", script=script))
                self.assertEqual((absolute["paths"], absolute["outputs"][0]["path"]),
                                 ("absolute", str(self.folder / "out.md")))

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_engine_fallback(self):
        script = """
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
import pdfmd_build

def render(command, engine, output, *args, **kwargs):
    subprocess.run([sys.executable, '-c', 'print(12345)'], check=True)
    if engine == 'lualatex':
        return subprocess.CompletedProcess(command, 1, '', 'stand-in engine failed')
    Path(output).write_bytes(b'%PDF-1.4 stand-in')
    return subprocess.CompletedProcess(command, 0, '', '')

with patch.object(pdfmd, 'engine_executable', return_value=sys.executable), \\
     patch.object(pdfmd_build.pdfmd_install, 'typst_too_old', return_value=None), \\
     patch.object(pdfmd_build, 'run_engine_command', side_effect=render):
    pdfmd.main()
"""
        result = self.record(self.run_pdfmd("chapter.md", "-e", "lualatex,typst", "--engine-fallback", "on",
                                           "--no-cache", "--no-shrink", "--no-backup", "--no-stamp-pdf-metadata",
                                           "--no-auto", "mainfont", "unicode", "texpackages", script=script),
                             status="degraded")
        self.assertEqual(result["engine"], {"requested": "lualatex,typst", "used": "typst"})
        self.assertEqual(result["fallbacks"], [{"from": "lualatex", "to": "typst", "why": "engine-failed"}])
