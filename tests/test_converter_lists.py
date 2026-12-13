"""Per-output engine lists exercised through the checkout with Python converters."""
from __future__ import annotations

import contextlib
import functools
import io
import json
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


class ConverterLists(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name).resolve()
        self.source = self.folder / "source.md"
        self.config = self.folder / "config.yaml"
        self.source.write_text("Hello, converters.\n", encoding="utf-8")
        self.script = self.folder / "converter.py"
        self.script.write_text(
            "import pathlib, sys, zipfile\n"
            "source, output = map(pathlib.Path, sys.argv[1:3])\n"
            "assert zipfile.is_zipfile(source), source\n"
            "if len(sys.argv) == 5:\n"
            "    print('converter detail', file=sys.stderr)\n"
            "    output.write_text('partial', encoding='utf-8')\n"
            "    sys.exit(int(sys.argv[4]))\n"
            "output.write_text(sys.argv[3], encoding='utf-8')\n",
            encoding="utf-8",
        )
        patch = mock.patch.dict("os.environ", {"PDFMD_CONFIG": str(self.config), "PDFMD_CALIBRE": ""})
        pdfmd.load_config.cache_clear()
        self.addCleanup(pdfmd.load_config.cache_clear)
        patch.start()
        self.addCleanup(patch.stop)

    def write_card(self, name, *, rank=3, program="stand-in", **fields):
        folder = self.folder / "kits" / name
        folder.mkdir(parents=True)
        (folder / ".kit").write_text(pdfmd.yaml.safe_dump({
            "kit-format": 2, "kind": "engine", "name": name, "install": {"hint": "Install the stand-in tool."},
            "engine": {"program": program, "rank": rank, "takes": ["docx"], "gives": ["html", "docx"],
                       "command": [str(self.script), "{in}", "{out}", name], **fields},
        }), encoding="utf-8")
        self.config.touch()

    def run_pdfmd(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["pdfmd", *map(str, args)]), \
                mock.patch("pdfmd_kits.engine.find_program",
                           side_effect=lambda card: sys.executable if card.program == "stand-in" else None), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                pdfmd.main()
            except SystemExit as error:
                return error.code, stdout.getvalue(), stderr.getvalue()
        return 0, stdout.getvalue(), stderr.getvalue()

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_cli_front_matter_and_config_choose_lists_per_output(self):
        self.write_card("config-writer")
        self.write_card("document-writer")
        self.config.write_text("options: {converters: {html: config-writer, docx: config-writer}}\n", encoding="utf-8")
        self.source.write_text("---\npdfmd-options: {converters: {html: [document-writer, pandoc]}}\n---\nHello.\n",
                               encoding="utf-8")
        for suffix, options, expected in (
            ("html", [], "document-writer"), ("docx", [], "config-writer"),
            ("html", ["--converter", "HTML= CONFIG-WRITER , pandoc"], "config-writer"),
        ):
            with self.subTest(suffix=suffix, options=options):
                output = self.folder / ("output." + suffix)
                status, stdout, stderr = self.run_pdfmd(self.source, "-o", output, *options)
                self.assertEqual(status, 0, stdout + stderr)
                self.assertIn(f"({expected})", stdout)
                self.assertEqual(output.read_text(encoding="utf-8"), expected)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_existing_bridges_can_be_named_for_their_output(self):
        def run(source, output, verbose, *args):
            return subprocess.run([sys.executable, str(self.script), str(source), str(output), source.suffix],
                                  capture_output=True, text=True, encoding="utf-8")

        for target, name, suffix in (("azw3", "calibre", ".epub"), ("rtf", "soffice", ".docx")):
            with self.subTest(target=target), \
                    mock.patch.object(pdfmd, "resolve_calibre", return_value=sys.executable), \
                    mock.patch.object(pdfmd, "resolve_soffice", return_value=sys.executable), \
                    mock.patch.object(pdfmd, "run_calibre_convert", side_effect=run), \
                    mock.patch.object(pdfmd, "run_soffice_convert",
                                      side_effect=lambda *args: (run(*args).returncode == 0, "")):
                output = self.folder / ("output." + target)
                status, stdout, stderr = self.run_pdfmd(self.source, "-o", output, "--converter", f"{target}={name}")
                self.assertEqual(status, 0, stdout + stderr)
                self.assertEqual(output.read_text(encoding="utf-8"), suffix)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_missing_and_retryable_converters_advance_with_a_note(self):
        self.write_card("absent", program="missing-stand-in")
        self.write_card("try-again", retryable=[7],
                        command=[str(self.script), "{in}", "{out}", "try-again", "7"])
        self.write_card("next")
        output = self.folder / "output.html"
        status, stdout, stderr = self.run_pdfmd(self.source, "-o", output, "--converter", "html=absent,try-again,next")
        self.assertEqual(status, 0, stdout + stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "next")
        self.assertIn("NOTE  html: passing over absent", stderr)
        self.assertIn("NOTE  html: passing over try-again", stderr)
        self.assertIn("converter detail", stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_real_failure_stops_and_leaves_previous_output(self):
        self.write_card("bad", command=[str(self.script), "{in}", "{out}", "bad", "7"])
        self.write_card("next")
        output = self.folder / "output.html"
        output.write_text("previous", encoding="utf-8")
        status, stdout, stderr = self.run_pdfmd(self.source, "-o", output, "--converter", "html=bad,next", "--rewrite")
        self.assertNotEqual(status, 0, stdout + stderr)
        self.assertIn("converter detail", stdout + stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "previous")
        self.assertNotIn("passing over bad", stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_named_missing_converter_errors_with_its_install_hint(self):
        self.write_card("absent", program="missing-stand-in")
        output = self.folder / "output.html"
        status, stdout, stderr = self.run_pdfmd(self.source, "-o", output, "--converter", "html=absent")
        self.assertNotEqual(status, 0, stdout + stderr)
        self.assertIn("ERROR", stdout + stderr)
        self.assertIn("Install the stand-in tool.", stderr)
        self.assertFalse(output.exists())

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_reserved_pdf_words_cannot_be_loaded_as_converter_cards(self):
        for name in ("typst.exe", "lualatex"):
            with self.subTest(name=name), mock.patch("pdfmd_kits.engine.run_card") as convert:
                self.write_card(name)
                status, stdout, stderr = self.run_pdfmd(self.source, "-t", "html", "--converter", f"html={name}")
                self.assertEqual(status, 1, stdout + stderr)
                self.assertIn("converter is not registered", stderr)
                convert.assert_not_called()
    def test_doc_kits_includes_retryable_card_schema(self):
        status, stdout, stderr = self.run_pdfmd("--doc", "kits")
        self.assertEqual(status, 0, stdout + stderr)
        self.assertIn("### Engine card authoring", stdout)
        self.assertIn("`retryable`", stdout)

    def test_reference_documents_default_odt_failure_and_list_length(self):
        status, stdout, stderr = self.run_pdfmd("--doc", "reference")
        self.assertEqual(status, 0, stderr)
        reference = " ".join(stdout.split())
        self.assertIn("A failed DOCX build or LibreOffice conversion stops the build.", reference)
        self.assertIn("Converter lists have no entry count cap.", reference)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_default_odt_stops_after_a_writer_or_conversion_failure(self):
        output = self.folder / "output.odt"
        build = pdfmd._convert_one_core
        for failure in ("docx", "soffice"):
            targets = []

            @functools.wraps(build)
            def writer(*args, **kwargs):
                targets.append(kwargs["target_format"])
                if failure == "docx":
                    return self.source, False, "DOCX fixture failed"
                return build(*args, **kwargs)

            with self.subTest(failure=failure), mock.patch.object(pdfmd, "_convert_one_core", writer), \
                    mock.patch.object(pdfmd, "resolve_soffice", return_value=sys.executable), \
                    mock.patch.object(pdfmd, "run_soffice_convert", return_value=(False, "soffice fixture failed")) as run:
                output.write_bytes(b"previous output")
                status, stdout, stderr = self.run_pdfmd(self.source, "-o", output)
                self.assertEqual(status, 1, stdout + stderr)
                self.assertEqual(targets, ["docx"])
                self.assertEqual(run.call_count, int(failure == "soffice"))
                self.assertEqual(output.read_bytes(), b"previous output")

    def test_plain_doctor_starts_only_the_unnamed_cards_version_probe(self):
        marker = self.folder / "probe.log"
        probe = self.folder / "probe.py"
        probe.write_text("from pathlib import Path\nimport sys\n"
                         "with Path(sys.argv[1]).open('a', encoding='utf-8') as log:\n"
                         "    log.write(sys.argv[2] + '\\n')\n"
                         "print('stand-in 1.2')\n", encoding="utf-8")
        self.write_card("unnamed", program={"name": "stand-in",
                        "version-probe": [str(probe), str(marker), "probe"], "version-regex": r"stand-in (\d+\.\d+)"},
                        command=[str(probe), str(marker), "convert", "{in}", "{out}"])
        status, stdout, stderr = self.run_pdfmd("--doctor")
        self.assertEqual(status, 0, stdout + stderr)
        self.assertIn("stand-in 1.2", stdout)
        self.assertEqual(marker.read_text(encoding="utf-8"), "probe\n")

    def test_doctor_and_kits_show_order_and_do_not_start_a_converter(self):
        self.write_card("later", rank=8)
        self.write_card("early", rank=2)
        self.config.write_text("options: {converters: {docx: [later, pandoc]}}\n", encoding="utf-8")
        for option in ("--doctor", "--kits"):
            with self.subTest(option=option), mock.patch("pdfmd_kits.engine.run_card") as run:
                status, stdout, stderr = self.run_pdfmd(option)
                self.assertEqual(status, 0, stdout + stderr)
                self.assertIn("Converters for docx: later, pandoc, early (opt-in)", stdout)
                self.assertIn("Converters for html: pandoc, early (opt-in), later (opt-in)", stdout)
                run.assert_not_called()

    def test_new_card_is_listed_last_and_doctor_announces_it_once(self):
        self.write_card("existing", rank=9, gives=["html", "pdf"])
        self.write_card("new-card", rank=-1, gives=["html", "pdf"])
        self.config.write_text("options: {converters: {html: [pandoc, existing]}, pdf-engine: [inkmd, existing]}\n",
                               encoding="utf-8")
        state = self.folder / "state"
        with mock.patch.object(pdfmd, "config_root", return_value=state), \
                mock.patch("pdfmd_kits.engine.run_card") as convert:
            status, stdout, stderr = self.run_pdfmd("--kits")
            self.assertEqual(status, 0, stdout + stderr)
            self.assertIn("Converters for html: pandoc, existing, new-card (opt-in)", stdout)
            self.assertIn("Converters for pdf: inkmd, existing, new-card (opt-in)", stdout)
            self.assertFalse(state.exists())
            status, stdout, stderr = self.run_pdfmd("--doctor", "--json")
            self.assertEqual(status, 0, stdout + stderr)
            checks = {check["id"]: check["message"] for check in json.loads(stdout)["checks"]}
            self.assertIn("New engine card new-card", checks["engine-card-new:new-card"])
            self.assertNotIn("engine-card-new:existing", checks)
            self.assertIn("new-card (opt-in", checks["pdf-engine-opt-in:new-card"])
            self.assertEqual([path.name for path in state.iterdir()], ["notice-engine-card-new-card"])
            status, stdout, stderr = self.run_pdfmd("--doctor")
            self.assertEqual(status, 0, stdout + stderr)
            self.assertNotIn("New engine card", stdout + stderr)
            self.assertIn("Converters for html: pandoc, existing, new-card (opt-in)", stdout)
            convert.assert_not_called()
