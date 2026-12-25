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
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
PANDOC = shutil.which("pandoc")
FIELDS = {"api", "status", "paths", "outputs", "engine", "fallbacks", "found", "defaults",
          "warnings", "degraded", "error", "notice", "timings", "record", "notes", "stale_outputs",
          "exit_code", "routes", "engine_candidates", "auto", "cache_hits", "attachments"}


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
        self.assertEqual(record["exit_code"], code)
        self.assertEqual(record["status"], status)
        self.assertEqual(bool(record["degraded"]), status == "degraded")
        self.assertGreaterEqual(record["timings"]["total_s"], 0)
        return record

    def test_api_wraps_the_complete_build_record(self):
        def build(**body):
            return self.run_pdfmd("--api", "POST", "/api/build", json.dumps(body), add_json=False)

        done = build(file="chapter.md", engine="inkmd")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        reply = json.loads(done.stdout)
        self.assertEqual(set(reply), {"ok", "result"})
        self.assertIs(reply["ok"], True)
        receipt = reply["result"]
        self.assertEqual(set(receipt), FIELDS)
        self.assertEqual(receipt["engine"], {"requested": "inkmd", "used": "inkmd"})
        self.assertEqual(receipt["outputs"][0]["path"], str(self.folder / "chapter.pdf"))
        self.assertTrue((self.folder / "chapter.pdf").is_file())

        for body in ({"file": "../outside.md"}, {"file": ".git/config"}, {"file": "absent.md"},
                     {"file": "chapter.md", "engine": ["inkmd"]}, {"file": "chapter.md", "args": ["--open"]}):
            with self.subTest(body=body):
                done = build(**body)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                reply = json.loads(done.stdout)
                self.assertIs(reply["ok"], False)
                self.assertTrue(reply["error"]["message"])

        done = build(file="chapter.md", format="pdf:inkmd", output="sub/named.pdf")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.folder / "sub/named.pdf").is_file())
        for more, said in (({}, "already"), ({"replace": True}, None)):
            reply = json.loads(build(file="chapter.md", format="pdf:inkmd", output="sub/named.pdf", **more).stdout)
            self.assertEqual(reply["ok"], said is None, reply)
            self.assertIn(said or "", (reply.get("error") or {}).get("message", ""))

        self.write("bad.md", "---\npdfmd-options: {json-paths: nowhere}\n---\nHello\n")
        done = build(file="bad.md", engine="inkmd")
        reply = json.loads(done.stdout)
        self.assertEqual(done.returncode, 1, reply)
        self.assertIs(reply["ok"], False)
        self.assertEqual(reply["result"]["exit_code"], 2)
        self.assertEqual(reply["error"], reply["result"]["error"])

    def test_preview_resolves_native_engine_without_building_or_logging(self):
        self.write("chapter.md", "---\npdf-engine: inkmd\npdfmd-options: {json-paths: typed}\n---\nHello\n")
        self.write("metadata.yaml", "title: Discovery\n")
        before = {p: p.read_bytes() for p in self.folder.iterdir()}
        done = self.run_pdfmd("--dry-run", "./chapter.md", "-o", "./out.pdf", "--log", "run.log",
                              "--build-log", "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        plan = json.loads(done.stdout)
        self.assertEqual(plan["inputs"], ["./chapter.md"])
        self.assertEqual(plan["engine"], {"requested": "inkmd", "used": None, "chosen": "inkmd"})
        self.assertEqual(plan["outputs"], [{"path": "./out.pdf", "format": "pdf", "bytes": None}])
        self.assertIn({"kind": "metadata", "path": "metadata.yaml"}, plan["found"])
        self.assertIsNone(plan["record"])
        self.assertTrue(plan["dry_run"])
        self.assertEqual({p: p.read_bytes() for p in self.folder.iterdir()}, before)

    def ids(self, record, key="degraded"):
        return [entry["id"] for entry in record[key]]

    def test_an_image_the_built_in_renderer_cannot_read_degrades(self):
        self.write("chapter.md", "# T\n\n![P](missing.png)\n\n![P](missing.png)\n")
        done = self.run_pdfmd("chapter.md", "-e", "inkmd")
        record = self.record(done, status="degraded")
        self.assertEqual(record["degraded"], [{"id": "asset-skipped", "message":
                                               "inkmd left out an image it could not read: missing.png"}])
        self.assertNotIn("missing.png", done.stderr)              # the printed text is as before
        self.write("chapter.md", "# T\n\nText.\n")
        self.record(self.run_pdfmd("chapter.md", "-e", "inkmd"))

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_pandocs_missing_image_and_unread_maths_degrade(self):
        self.write("chapter.md", "# T\n\n![P](missing.png)\n\nBad $\\badmacro{x}$, good $x^2$.\n")
        for arguments, expected in ((("--to", "epub"), ["asset-skipped", "math-not-converted"]),
                                    (("--to", "html", "--self-contained"), ["asset-skipped", "math-not-converted"]),
                                    (("--to", "html"), ["math-not-converted"])):
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd("chapter.md", *arguments, "--exit-degraded")
                record = self.record(done, status="degraded")     # exit 0: --exit-degraded is about engines and fonts
                self.assertEqual(sorted(self.ids(record)), expected)
                self.assertEqual(sorted(self.ids(record, "warnings")), expected)
                self.assertIn("[WARNING] Could not convert TeX math", done.stderr)
        self.write("chapter.md", "# T\n\nGood $x^2$.\n")
        self.record(self.run_pdfmd("chapter.md", "--to", "epub"))

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_mute_takes_the_names_of_relayed_warnings(self):
        self.write("chapter.md", "# T\n\n![P](missing.png)\n\nBad $\\badmacro{x}$.\n")
        one = self.run_pdfmd("chapter.md", "--to", "epub", "--mute", "math-not-converted", add_json=False)
        self.assertEqual(one.returncode, 0, one.stderr)
        said = one.stdout + one.stderr
        self.assertIn("Could not fetch resource missing.png", said)
        self.assertNotIn("badmacro", said)                        # its indented lines go with it
        strict = ("chapter.md", "--to", "epub", "--strict", "--mute")
        self.assertEqual(self.run_pdfmd(*strict, "math-not-converted", add_json=False).returncode, 1)
        self.assertEqual(self.run_pdfmd(*strict, "math-not-converted,asset-skipped", add_json=False).returncode, 0)
        done = self.run_pdfmd("chapter.md", "--to", "epub", "--mute", "math-not-converted,asset-skipped")
        self.assertEqual(sorted(self.ids(self.record(done, status="degraded"))), ["asset-skipped", "math-not-converted"])

    def test_formulas_printed_as_text_are_a_loss_unless_another_tool_set_them(self):
        script = """
import sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + '/lib')
import pdfmd
from pdfmd_base import RESULT_LISTENER
from pdfmd_log.relayed import note_math
RESULT_LISTENER.set(lambda *event: print(*event))
note_math('weasyprint-math-text', 'WARN  weasyprint: 1 formula is printed as text (simple ones in Unicode)')
note_math('weasyprint-mathjax-failed', 'WARN  weasyprint: MathJax could not run (x); KaTeX typesets the formulas')
note_math('weasyprint-mathjax-failed', 'WARN  weasyprint: MathJax could not run (x); the formulas are printed as text')
note_math('calc-line', 'WARN  calc: printed as text')
"""
        done = self.run_pdfmd(script=script, add_json=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [
            "degrade math-not-converted weasyprint: 1 formula is printed as text (simple ones in Unicode)",
            "degrade math-not-converted weasyprint: MathJax could not run (x); the formulas are printed as text"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_preview_discovery_defaults_report_and_picture_folder(self):
        self.write("metadata.yaml", "title: Discovery\n")
        self.write("preamble.tex", "% preview\n")
        self.write("chapter.lua", "error('must never run')\n")
        self.write("second.md", "Second.\n")
        for extra in ([], ["--no-auto", "margin"]):
            done = self.run_pdfmd("--dry-run", "chapter.md", "-t", "latex", *extra)
            self.assertEqual(done.returncode, 0, done.stderr)
            plan = json.loads(done.stdout)
            self.assertEqual(plan["outputs"][0]["path"], str(self.folder / "chapter.tex"))
            self.assertTrue({"metadata", "preamble", "filter"} <= {v["kind"] for v in plan["found"]}, plan)
            self.assertEqual(any(v["name"] == "margin" for v in plan["defaults"]), not extra)
            self.assertFalse((self.folder / "chapter.tex").exists())
        report = self.run_pdfmd("--dry-run", "-r", "chapter.md", "second.md", "-o", "book.html")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual({Path(p).name for p in json.loads(report.stdout)["inputs"]}, {"chapter.md", "second.md"})
        self.assertFalse((self.folder / "book.html").exists())
        images = self.run_pdfmd("--dry-run", "chapter.md", "-e", "inkmd", "-t", "pdf,png", "-o", "pictures")
        self.assertEqual(images.returncode, 0, images.stderr)
        self.assertEqual({entry["format"] for entry in json.loads(images.stdout)["outputs"]}, {"pdf", "png"})
        self.assertFalse((self.folder / "pictures").exists())

    def test_preview_cannot_dispatch_a_writing_command(self):
        for args in (("chapter.md", "--fix-tables", "chapter.md"), ("-",), ("input.pdf",), ("--doctor", "--deep")):
            with self.subTest(args=args):
                self.record(self.run_pdfmd("--dry-run", *args), 2, "failed")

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
    result_event('diagnostic', 'warning', 'a-warning', 'WARN  named', 'chapter.md', 3)
    result_event('diagnostic', 'warning', 'left,right', 'WARN  ambiguous', None, None)
    if sys.argv[1] == 'failed':
        result_event('diagnostic', 'error', '  BAD Route  ', 'ERROR  rejected', None, None)
        raise SystemExit(1)
    result_event('degrade', '  A-Warning  ', 'degraded')
    result_event('degrade', 'a-warning', 'degraded')
    result_event('degrade', 'left,right', 'unknown reason')

run(build, [])
"""
        degraded = self.record(self.run_pdfmd("degraded", script=script, add_json=False), status="degraded")
        failed = self.record(self.run_pdfmd("failed", script=script, add_json=False), 1, "failed")
        with self.subTest(field="degraded"):
            self.assertEqual([entry["id"] for entry in degraded["degraded"]], ["a-warning", "unknown"])
        for record in (degraded, failed):
            self.assertEqual([entry["id"] for entry in record["warnings"]], ["a-warning", None])
            self.assertEqual(record["warnings"][0], {"id": "a-warning", "message": "named",
                                                     "source": str(self.folder / "chapter.md"), "line": 3})
        self.assertEqual(failed["error"]["id"], "bad route")

    def test_unhashable_direct_diagnostic_ids_use_fallbacks(self):
        script = """
import json
import sys
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_base import result_event
from pdfmd_result import run

def build():
    level, value = sys.argv[1:]
    ident = json.loads(value)
    if level == 'degrade':
        result_event('degrade', ident, 'degraded')
    else:
        result_event('diagnostic', level, ident, 'ERROR or warning', None, None)
        if level == 'error':
            raise SystemExit(1)

run(build, [])
"""
        for value in (["single"], {"single": 1}):
            for level, code, status, field, fallback in (
                ("warning", 0, "ok", "warnings", None),
                ("degrade", 0, "degraded", "degraded", "unknown"),
                ("error", 1, "failed", "error", "build-failed"),
            ):
                with self.subTest(value=value, level=level):
                    done = self.run_pdfmd(level, json.dumps(value), script=script, add_json=False)
                    entries = self.record(done, code, status)[field]
                    entry = entries if level == "error" else entries[0]
                    self.assertEqual(entry["id"], fallback)
                    self.assertEqual(entry["message"], "degraded" if level == "degrade" else "ERROR or warning")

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
    def test_invalid_document_options_are_usage_errors(self):
        self.write("excerpts.json", json.dumps({"pdfmd-excerpts": 1, "next-id": 2, "sources": {},
                                               "excerpts": [{"id": 1, "kind": "remark", "note": "A note", "parts": []}]}))
        self.write("table.csv", "a,b\n1,2\n")
        self.write("bad-constant.csv", "constant\n")
        self.write("bad-digits.csv", "constant,3,many\n")
        (self.folder / "empty-parts").mkdir()
        body = ("# Chapter\n\n::: calc\nx = 1\n:::\n\n[@x:1] [p. 5]\n\n"
                "| a | b |\n|---|---|\n| 1 | 2 |\n\n::: {.csv file=table.csv}\n:::\n\n"
                "[@key]{.fullcite}\n\n::: smiles\nCC\n:::\n\n# Another chapter\n\nText.\n")
        cases = [
            ({key: "sideways"}, ("-t", "html"), key)
            for key in ("metadata-parents", "no-auto", "auto", "table-colons", "table-repair", "table-captions",
                        "table-caption-colon-words", "cell-align", "table-tag-brackets", "table-align", "table-ascii",
                        "column-estimate", "pandoc-memory", "pagecite", "excerpt-repeat", "excerpt-page-terms", "md-macro")
        ]
        cases += [
            ({"metadata-append": {"bad": True}}, ("-t", "html"), "must be a key name"),
            ({"metadata-append": "header-includes"}, ("-t", "html"), "cannot name `header-includes`"),
            ({"auto": {"metadata": "sideways"}}, ("-t", "html"), "auto.metadata"),
            ({"auto": {"sideways": "off"}}, ("-t", "html"), "unknown pdfmd-options.auto kind"),
            ({"auto": {"parts": "explicit-only"}}, ("-t", "html"), "parts has no file"),
            ({"no-auto": ["explicit:parts"]}, ("-t", "html"), "explicit-only is for"),
            ({"pagecite-terms": [1]}, ("-t", "html"), "pagecite-terms"),
            ({"excerpt-prefix": "bad prefix"}, ("-t", "html"), "excerpt-prefix"),
            ({"parts": "missing-parts"}, ("-t", "html"), "is not a folder"),
            ({"parts": "empty-parts"}, ("-t", "html"), "has no Markdown parts"),
            ({"kit": "missing-kit"}, ("-t", "html"), "no kit called"),
            ({"kit": {"bad": True}}, ("-t", "html"), "cannot read the settings of kit"),
            ({"kit": "missing-kit", "kit-stack": "sideways"}, ("-t", "html"), "kit-stack: sideways"),
            ({"csl": {"oops": "bad"}}, ("-t", "html"), "allowed keys are file and spacing"),
            ({"csl": {"file": 42}}, ("-t", "html"), "csl.file"),
            ({"csl": ["bad"]}, ("-t", "html"), "must be a CSL file path or a mapping"),
            ({"csl": {"spacing": "sideways"}}, ("-t", "html"), "csl.spacing"),
            ({"typst-line-spacing": "sideways"}, ("-t", "typst"), "typst-line-spacing"),
            ({"template": "nonexistent.latex"}, ("-t", "latex"), "template 'nonexistent.latex' does not exist"),
            ({"template": {"bad": 1}}, ("-t", "latex"), "template must be a template path"),
            ({"backup": {"format": "sideways"}}, ("-t", "html"), "needs {name} or {stem}"),
            ({"backup": {"format": "{name}"}}, ("-t", "html"), "needs at least one strftime code"),
            ({"backup": {"format": "{name}{bad}%Y"}}, ("-t", "html"), "only {name}, {stem} and"),
            ({"backup": {"keep": "sideways"}}, ("-t", "html"), "backup.keep"),
            ({"stamp": {"mode": "sideways"}}, ("-t", "html"), "unknown --stamp mode"),
            ({"stamp": {"store": "sideways"}}, ("-t", "html"), "unknown --stamp-store"),
            ({"stamp": {"scope": "sideways"}}, ("-t", "html"), "unknown --stamp scope"),
            ({"odt": {"engine": "sideways"}}, ("-t", "odt"), "odt.engine"),
            ({"office": {"profile": "none.lua"}}, ("-t", "docx", "--allow-document-limits", "tool-paths"),
             "office.profile"),
            ({"office": {"reference-doc": "none.docx"}}, ("-t", "docx"), "office.reference-doc"),
            ({"gfm": {"math": "sideways"}}, ("-t", "gfm"), "gfm math"),
            ({"ascii": {"missing": "sideways"}}, ("-t", "ascii"), "ascii missing"),
            ({"default-output": [42]}, (), "default-output takes format names"),
            ({"default-output": "ascii"}, (), "default-output cannot be 'ascii'"),
            ({"default-output": "assembled"}, (), "use --stop-at markdown"),
            ({"report-titles": "sideways"}, ("-r", "-t", "html"), "report-titles"),
            ({"calc": {"typeset": True, "typeset-upright": "V_el"}}, ("-t", "latex"), "is not a piece of a name"),
            ({"calc": {"typeset": True, "typeset-upright": "V", "typeset-italic": "V"}}, ("-t", "latex"), "both list V"),
            ({"calc": {"constants": "bad-constant.csv"}}, ("-t", "latex"), "a constant needs a name and a value"),
            ({"calc": {"constants": "bad-digits.csv"}}, ("-t", "latex"), "the digits of constant must be like"),
            ({"slide-notes": "sideways"}, ("-t", "beamer"), "slide-notes"),
            ({"fullcite-list": "sideways"}, ("-t", "html"), "fullcite-list"),
            ({"paragraph-spacing": "sideways"}, ("-t", "latex"), "paragraph-spacing"),
            ({"bibliography-indent": "sideways"}, ("-t", "latex"), "bibliography-indent"),
            ({"keep-source": "sideways"}, ("-t", "gfm"), "keep-source"),
            ({"table-keep": "sideways"}, ("-t", "latex"), "table-keep"),
            ({"preamble": "missing.tex"}, ("-t", "latex"), "preamble names 'missing.tex'"),
            ({"lua-filter": "missing.lua"}, ("-t", "html"), "lua-filter names 'missing.lua'"),
            ({"fallback": "sideways"}, ("-t", "latex"), "fallback 'sideways'"),
            ({"missing": "sideways"}, ("-t", "latex"), "missing 'sideways'"),
            ({"smiles": {"engine": "sideways"}}, ("-t", "latex"), "smiles: engine"),
            ({"seed-labels": "sideways"}, ("-t", "latex", "--section", "chapter"), "seed-labels"),
            ({"seed-calc": "sideways", "seed-labels": "off"}, ("-t", "latex", "--section", "another-chapter"), "seed-calc"),
        ]
        cases += [({"calc": {key: "sideways"}}, ("-t", "latex"), f"calc.{key}")
                  for key in ("enabled", "round", "subs", "typeset", "noindent", "space", "align", "constants", "digits")]
        cases += [({"csv": {key: "sideways"}}, ("-t", "latex"), f"csv.{key}")
                  for key in ("rows", "header", "delimiter", "cut", "note", "enabled")]
        for options, flags, phrase in cases:
            with self.subTest(options=options):
                self.write("chapter.md", f"---\npdfmd-options: {json.dumps(options)}\n---\n\n{body}")
                done = self.run_pdfmd("chapter.md", *flags)
                error = self.record(done, 2, "failed")["error"]
                self.assertEqual(error["id"], "usage-error")
                self.assertIn(phrase, error["message"])
                self.assertIn(error["message"], done.stderr)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_invalid_metadata_appends_and_build_routes_are_usage_errors(self):
        for front, flags, phrase in (
            ("nested+: {one: two}", ("-t", "html"), "holds a mapping"),
            ("header-includes+: hi", ("-t", "html"), "`header-includes+` is not supported"),
            ("", ("-t", "odt", "-o", "chapter.md"), "is the source itself"),
            ("", ("-p", "-e", "native"), "cannot make Beamer slides"),
            ("", ("-p", "-e", "weasyprint"), "cannot render Beamer slides"),
            ("", ("-p", "-e", "native,weasyprint"), "none of it can run"),
            ("pdfmd-options: {presentation: true}", ("-e", "native"), "presentation: true"),
            ("", ("--assemble-only", "-r", "-o", "chapter.md"), "one of the files being assembled"),
        ):
            with self.subTest(front=front, flags=flags):
                self.write("chapter.md", f"---\n{front or 'title: Chapter'}\n---\n\n# Chapter\n\nText.\n")
                done = self.run_pdfmd("chapter.md", *flags)
                error = self.record(done, 2, "failed")["error"]
                self.assertEqual(error["id"], "usage-error")
                self.assertIn(phrase, error["message"])
                self.assertIn(error["message"], done.stderr)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_invalid_selection_and_external_tool_settings_are_usage_errors(self):
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
with patch.object(pdfmd, 'fetch_csl', return_value=(None, 'offline')), \\
     patch.object(pdfmd, 'pandoc_user_data_dir', return_value=None), \\
     patch.object(pdfmd, 'engine_executable', return_value=sys.executable):
    pdfmd.main()
"""
        for front, flags, phrase in (
            ("csl: https://example.invalid/usage-result.csl\npdfmd-options: {csl-fallback: sideways}",
             ("-t", "html"), "unknown csl-fallback value"),
            ("pdfmd-options: {cache: {location: sideways}}", ("--cache", "-e", "lualatex"), "cache location"),
            ("title: [", ("--assemble-only", "--embed-metadata"), "cannot merge into it"),
            ("title: Chapter", ("-p", "-e", "html"), "cannot render Beamer slides"),
        ):
            with self.subTest(front=front, flags=flags):
                self.write("chapter.md", f"---\n{front}\n---\n\n# Chapter\n\n[@key]\n")
                done = self.run_pdfmd("chapter.md", *flags, script=script)
                error = self.record(done, 2, "failed")["error"]
                self.assertEqual(error["id"], "usage-error")
                self.assertIn(phrase, error["message"])
                self.assertIn(error["message"], done.stderr)

        second = self.write("second.md", "# Second\n")
        for path in (self.write("chapter.md", "# Chapter\n"), second):
            os.utime(path, (1_600_000_000, 1_600_000_000))
        done = self.run_pdfmd("--newest", "-t", "html")
        self.assertEqual(self.record(done, 2, "failed")["error"]["id"], "usage-error")
        (self.folder / ".pdfmd").mkdir()
        self.write(".pdfmd/ranking.yaml", "by: [sideways]\n")
        done = self.run_pdfmd("--newest", "-t", "html")
        error = self.record(done, 2, "failed")["error"]
        self.assertEqual(error["id"], "usage-error")
        self.assertIn("unknown `by` criterion", error["message"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_ebook_reader_rejects_an_invalid_pandoc_heap_limit(self):
        self.write("book.epub", "")
        self.env["PDFMD_PANDOC_MEMORY"] = "sideways"
        done = self.run_pdfmd("book.epub", "-t", "html")
        error = self.record(done, 2, "failed")["error"]
        self.assertEqual(error["id"], "usage-error")
        self.assertIn("pandoc-memory must be a positive size", error["message"])
        self.assertIn(error["message"], done.stderr)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_invalid_kits_are_usage_errors(self):
        (self.folder / "kits" / "fixture").mkdir(parents=True)
        self.env["PDFMD_CONFIG"] = str(self.write("config.yaml", "kits: [kits]\n"))
        for kind, phrase in (("code", "this kind is not supported"), ("unknown", "unknown kind")):
            self.write("kits/fixture/.kit", f"kit-format: 2\nname: fixture\nkind: {kind}\n")
            for args in (("-t", "latex", "--kit", "fixture"), ("-e", "fixture")):
                with self.subTest(kind=kind, args=args):
                    done = self.run_pdfmd("chapter.md", *args)
                    error = self.record(done, 2, "failed")["error"]
                    self.assertEqual(error["id"], "usage-error")
                    self.assertIn(phrase, error["message"])
                    self.assertIn(error["message"], done.stderr)

        self.write("kits/fixture/.kit", "kit-format: 1\nname: fixture\npackage: fixture\n"
                   "modes:\n  first: {options: [first]}\n  second: {options: [second]}\n")
        self.write("header.tex", "\\usepackage[second]{fixture}\n")
        done = self.run_pdfmd("chapter.md", "-t", "latex", "--kit", "fixture:first", "-H", "header.tex")
        error = self.record(done, 2, "failed")["error"]
        self.assertEqual(error["id"], "usage-error")
        self.assertIn("belongs to another mode", error["message"])

        self.write("kits/fixture/.kit", "kit-format: 2\nname: fixture\nkind: engine\n"
                   "engine: {program: python, command: ['{in}', '{out}'], takes: [docx], gives: [pdf], rank: 1}\n")
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
with patch('pdfmd_kits.engine.find_program', return_value=sys.executable):
    pdfmd.main()
"""
        done = self.run_pdfmd("chapter.md", "-p", "-e", "fixture", script=script)
        error = self.record(done, 2, "failed")["error"]
        self.assertEqual(error["id"], "usage-error")
        self.assertIn("fixture, which cannot render Beamer slides", error["message"])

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
        ]
        for arguments in cases:
            with self.subTest(arguments=arguments):
                done = self.run_pdfmd(*arguments, script=script)
                result = self.record(done, 2, "failed")
                message = "--json describes one build"
                self.assertIn(message, result["error"]["message"])
                self.assertIn(message, done.stderr)
                self.assertEqual(result["outputs"], [])

    def test_template_and_csl_values_are_not_inputs(self):
        """Since 3.35.36 `--template` and `--csl` are registered options that take their value (before, argparse
        could read them as shortened destination flags): `chapter.md` after them is the file, not a second input,
        so the one-build guard has nothing to refuse and the single PDF input is dispatched."""
        (self.folder / "notes").mkdir()
        self.write("one.pdf", "")
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
with patch('pdfmd_batch.prepare_inputs', side_effect=AssertionError('reached batch dispatch')), \\
     patch.object(pdfmd, 'route_pdf_input', side_effect=AssertionError('reached PDF dispatch')):
    pdfmd.main()
"""
        for option in ("--template", "--csl", "--defaults", "--lua-filter"):
            with self.subTest(option=option):
                done = self.run_pdfmd(option, "chapter.md", "one.pdf", script=script)
                self.assertNotIn("--json describes one build", done.stdout + done.stderr)
                self.assertIn("reached PDF dispatch", done.stdout + done.stderr)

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
    def test_rst_notes_and_build_facts(self):
        self.write("chapter.md", ".. code:: text\n :linenos:\n\n Example.\n\n"
                                ":ref:`Missing`.\n\n.. note:: No body\n")
        done = self.run_pdfmd("chapter.md", "-o", "out.html", "--rst-constructs",
                              "--mute", "rst-code-options", "-qqq")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual({note["id"] for note in result["notes"] if note["id"]},
                         {"rst-empty-directive", "rst-code-options", "rst-unresolved-roles"})
        self.assertTrue(all(set(note) == {"id", "text"} for note in result["notes"]))
        self.assertNotIn("rst code options ignored", done.stderr)
        self.assertEqual(result["outputs"][0]["bytes"], (self.folder / "out.html").stat().st_size)
        self.assertEqual(result["exit_code"], 0)
        self.assertGreater(result["timings"]["build_s"], 0)
        self.assertIsInstance(result["timings"]["steps"], list)
        self.assertEqual(result["routes"], ["pandoc"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_single_report_and_discoveries(self):
        self.write("metadata.yaml", "title: Discovered\n")
        result = self.record(self.run_pdfmd("chapter.md", "-t", "latex", "--summary", "--verbose", "--build-log", "on",
                                           "--no-auto", "mainfont", "unicode"))
        target = self.folder / "chapter.tex"
        self.assertEqual(result["outputs"], [{"path": str(target), "format": "latex", "bytes": target.stat().st_size}])
        self.assertIn("YAML", result["auto"])
        self.assertIn({"kind": "metadata", "path": str(self.folder / "metadata.yaml")}, result["found"])
        self.assertTrue(any(item["name"] == "margin" for item in result["defaults"]), result)
        self.assertTrue(Path(result["record"]).is_file())
        self.write("second.md", "# Second\n\nAnother chapter.\n")
        for mode in ("route", "patch"):
            with self.subTest(mode=mode):
                self.write("metadata.yaml", f"pdfmd-options: {{report-build: {mode}}}\n")
                report = self.record(self.run_pdfmd("-r", "chapter.md", "second.md", "-o", "report.html"))
                target = self.folder / "report.html"
                self.assertEqual(report["outputs"],
                                 [{"path": str(target), "format": "html", "bytes": target.stat().st_size}])
                self.assertIn(f"report-{mode}", report["routes"])

    def test_the_summary_is_one_sentence_of_the_message(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.remove, str(ROOT / "lib"))
        from pdfmd_result.summary import summary

        folder = self.folder
        cases = {
            "Error producing PDF.\n! Undefined control sequence.\nl.149 Here is a formula: \\(\\undefinedmacro": "Undefined control sequence: \\undefinedmacro",
            "Error producing PDF.\n! Undefined control sequence.\n<argument> \\foo": "Undefined control sequence.",
            "Error producing PDF.\n! LaTeX Error: File `nosuch.sty' not found.\n\nl.12 \\usepackage": "LaTeX Error: File `nosuch.sty' not found.",
            "Error producing PDF.\n! Missing $ inserted.\n<inserted text>": "Missing $ inserted.",
            f'Error parsing YAML metadata at "{folder / "a.md"}" (line 1, column 1):\n{folder / "a.md"}:2:8: unterminated flow sequence\n  |':
                'Error parsing YAML metadata at "a.md" (line 1, column 1): a.md:2:8: unterminated flow sequence',
            "ERROR  Unknown option --nope.\nTry pandoc --help for more information.": "Unknown option --nope.",
            "one line": "one line", "ends with a colon:": "ends with a colon:", " \n": None, "": None,
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(summary(message, [folder]), expected)
        self.assertIsNone(summary(None))
        self.assertEqual(summary("cannot read /a.md", [Path(folder.anchor)]), "cannot read /a.md")

    def test_the_summary_says_that_the_output_is_locked(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.remove, str(ROOT / "lib"))
        from pdfmd_result.summary import summary

        old = self.folder / "a b.docx"
        said = "a b.docx cannot be replaced: it is open in another program or write-protected. Close it there and try again."
        for message in (f"pandoc: Uncaught exception ...:\n\n{old}: withBinaryFile: permission denied (Permission denied)\n\nHasCallStack backtrace:",
                        f"{old}: withBinaryFile: resource busy (file is locked)", f"[Errno 13] Permission denied: {str(old)!r}",
                        f"[WinError 5] Zugriff verweigert: 'x.tmp' -> {str(old)!r}", f"[WinError 32] ...: {str(old)!r}"):
            with self.subTest(message=message):
                self.assertEqual(summary(message, [self.folder], [old]), said)
        for message in (f"{self.folder / 'in' / 'a b.docx'}: permission denied", f"{old}.png: permission denied", f"{old}: does not exist"):
            with self.subTest(message=message):
                self.assertNotIn("cannot be replaced", summary(message, [self.folder], [old]))
        self.assertNotIn("cannot be replaced", summary(f"{old}: permission denied", [self.folder]), "an input, not an output")

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_write_protected_output_is_named_in_the_record(self):
        self.write("chapter.md", "Text.\n")
        old = self.write("target.docx", "mine")
        old.chmod(0o444)
        self.addCleanup(old.chmod, 0o644)
        if os.access(old, os.W_OK):
            self.skipTest("this user may write into any file")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.docx"), 1, "degraded")
        self.assertTrue(result["error"]["summary"].startswith("target.docx cannot be replaced: "), result["error"])
        self.assertEqual(old.read_text(encoding="utf-8"), "mine")

    def test_a_failure_carries_its_summary(self):
        error = self.record(self.run_pdfmd("nosuch.md"), 2, "failed")["error"]
        self.assertEqual(set(error), {"id", "message", "fix", "summary"})
        self.assertNotIn(str(self.folder), error["summary"])
        self.assertNotIn("\n", error["summary"])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_failed_and_stale_output(self):
        self.write("chapter.md", "---\ntitle: [\n---\n\nBody.\n")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.html"), 1, "failed")
        self.assertTrue(result["error"]["message"])
        self.assertEqual(result["outputs"], [])
        old = self.write("target.html", "earlier file")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.html"), 1, "degraded")
        self.assertEqual([item["id"] for item in result["degraded"]], ["stale-output"])
        self.assertEqual(result["stale_outputs"], [str(old)])
        self.assertEqual(result["outputs"][0]["bytes"], len(b"earlier file"))
        self.assertEqual(old.read_text(encoding="utf-8"), "earlier file")

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_asset_and_output_budget_warning_ids(self):
        self.write("image.png", "data")
        self.write("chapter.md", "![Caption](image.png)\n")
        result = self.record(self.run_pdfmd("chapter.md", "-o", "target.html", "--max-asset-mb", "0.000001",
                                            "--max-output-mb", "0.000001", "-qqq"))
        self.assertTrue(any(item["id"] == "asset-large" and item["source"] == str(self.folder / "chapter.md")
                            for item in result["warnings"]), result)
        self.assertTrue(any(item["id"] == "output-large" and "--max-output-mb" in item["message"]
                            for item in result["warnings"]), result)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_mute_suppresses_an_oversized_html_warning_and_keeps_the_output(self):
        self.write("chapter.md", "Visible body.\n")
        done = self.run_pdfmd("chapter.md", "-o", "target.html", "--max-output-mb", "0.000001",
                              "--mute", "output-large")
        result = self.record(done)
        self.assertEqual([item["id"] for item in result["warnings"]].count("output-large"), 1)
        self.assertNotIn("--max-output-mb", done.stderr)
        self.assertIn("Visible body.", (self.folder / "target.html").read_text(encoding="utf-8"))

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

    def test_a_folder_with_two_names_is_still_the_current_one(self):
        """v3.35.124: the terminal stood in Windows' short RUNNER~1, the file had the long name: ..\\..\\runneradmin\\..., not doc.md."""
        with mock.patch.object(sys, "path", [str(ROOT), str(ROOT / "lib"), *sys.path]):
            from pdfmd_result import Result as Record
        real, link = self.folder / "real", self.folder / "link"
        (real / "parts").mkdir(parents=True)
        try:
            link.symlink_to(real, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"no links here: {error}")
        for here, there in ((link, real), (real, link)):
            record = Record()
            record.mode, record.cwd = "typed", here
            self.assertEqual(Path(record.path(there / "doc.md")).as_posix(), "doc.md")
            self.assertEqual(Path(record.path(there / "parts" / "b.md")).as_posix(), "parts/b.md")
            self.assertEqual(Path(record.path(self.folder / "other.md")).as_posix(), "../other.md")      # really outside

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

    def test_cached_csl_is_reported_without_fetching_it(self):
        script = """
import hashlib
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_cite import remote_csl
from pdfmd_result import run

def build():
    url = "https://example.invalid/test.csl"
    folder = pdfmd.cache_root() / "csl"
    folder.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12] + "-test.csl"
    (folder / name).write_text("<style/>", encoding="utf-8")
    with patch.object(pdfmd, "fetch_csl", side_effect=AssertionError("unexpected fetch")):
        remote_csl(url, Path("chapter.md"), [])

run(build, sys.argv[1:])
"""
        result = self.record(self.run_pdfmd(script=script))
        self.assertEqual(result["cache_hits"], {"csl": 1})

    def test_native_pdf_reports_attached_source(self):
        try:
            import pypdf
        except ImportError:
            self.skipTest("needs pypdf")
        result = self.record(self.run_pdfmd("chapter.md", "-e", "inkmd", "-o", "out.pdf",
                                           "--attach-source", "--json-paths=typed", "--no-backup"))
        self.assertEqual(result["routes"], ["native"])
        with (self.folder / "out.pdf").open("rb") as stream:
            files = pypdf.PdfReader(stream).attachments
            lines = len(files["pdfmd-source.md"][0].decode("utf-8").splitlines())
            self.assertEqual(result["attachments"],
                             [{"path": "out.pdf", "count": len(files), "source_lines": lines,
                               "extra_files": 0, "extra_bytes": 0}])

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
        def build(script):
            return self.record(self.run_pdfmd("chapter.md", "-e", "lualatex,typst", "--engine-fallback", "on",
                                              "--no-cache", "--no-shrink", "--no-backup", "--no-stamp-pdf-metadata",
                                              "--no-auto", "mainfont", "unicode", "texpackages", script=script),
                               status="degraded")

        result = build(script)
        self.assertEqual(result["engine_candidates"], ["lualatex", "typst"])
        self.assertEqual(result["engine"], {"requested": "lualatex,typst", "used": "typst"})
        self.assertEqual(result["fallbacks"], [{"from": "lualatex", "to": "typst", "why": "engine-failed"}])
        self.assertEqual(result["notice"], {"id": "engine-fallback", "source": None, "line": None,
                                            "summary": "Built with typst, because lualatex failed: stand-in engine failed"})
        # a formula that LaTeX does not know and Typst prints as it stands: the PDF is there, and so is the place
        source = self.write("chapter.md", "# Chapter\n\nHello.\n\nThis formula $\\nosuch{x}$ is wrong.\n")
        message = "Error producing PDF.\\n! Undefined control sequence.\\nl.97 This formula \\\\(\\\\nosuch"
        self.assertEqual(script.count("stand-in engine failed"), 1)
        self.assertEqual(build(script.replace("stand-in engine failed", message))["notice"],
                         {"id": "engine-fallback", "source": str(source), "line": 5,
                          "summary": "Built with typst, because lualatex failed: Undefined control sequence: \\nosuch"})
