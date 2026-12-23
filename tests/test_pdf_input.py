"""A PDF given to pdfmd is read, not built (v3.22.7): direction from the files, a pdfmd
source restored, everything else handed to batchocr with the flags pdfmd does not know.
batchocr is a stand-in script that records how it was called."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

try:
    import pypdf
except ImportError:                                  # pragma: no cover
    pypdf = None

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# never read or write the real user's config and state while testing
import os as _os, tempfile as _tempfile  # noqa: E402
_os.environ["PDFMD_CONFIG"] = ""
_os.environ["XDG_CONFIG_HOME"] = _tempfile.mkdtemp(prefix="pdfmd-test-config-")
_os.environ["APPDATA"] = _os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402

FAKE = '''
import json, sys
if "--version" in sys.argv:
    print("batchocr %s")
    raise SystemExit(0)
open(%r, "w").write(json.dumps(sys.argv[1:]))
raise SystemExit(%d)
'''


class PdfInput(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)
        (self.root / "a.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
        self.record = self.root / "call.json"

    def fake(self, version="1.2.4", code=0) -> str:
        script = self.root / "fake_batchocr.py"
        script.write_text(FAKE % (version, str(self.record), code), encoding="utf-8")
        return f"{sys.executable} {script}"

    def run_pdfmd(self, *args: str, batchocr: str | None = None, check=False):
        env = dict(os.environ)
        env.pop("PDFMD_BATCHOCR", None)
        if batchocr:
            env["PDFMD_BATCHOCR"] = batchocr
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=self.root, env=env,
                              capture_output=True, text=True, encoding="utf-8")

    def call(self) -> list[str]:
        return json.loads(self.record.read_text(encoding="utf-8"))

    def test_a_pdf_is_read_as_markdown_by_default(self):
        done = self.run_pdfmd("a.pdf", batchocr=self.fake())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.call(), ["a.pdf", "--to", "md"])

    def test_unknown_flags_go_to_batchocr_unchanged_and_abbreviations_do_not_swallow_them(self):
        self.run_pdfmd("a.pdf", "--output", "out/b.md", "--ocr", "off", "--lang", "eng", "-c", "--page-breaks",
                       "-q", "--no-color", "--keep-headers", batchocr=self.fake())
        call = self.call()
        self.assertEqual(call[:5], ["a.pdf", "--to", "md", "-o", str(Path("out/b.md"))])
        for flag in ("--ocr", "off", "--lang", "eng", "-c", "--page-breaks", "-q", "--no-color", "--keep-headers"):
            self.assertIn(flag, call)

    def test_verbosity_is_counted_for_batchocr(self):
        self.run_pdfmd("a.pdf", "-vv", batchocr=self.fake())
        self.assertEqual(self.call().count("-v"), 2)

    def test_quiet_flags_forward_one_quiet_option_to_batchocr(self):
        for flag in ("-q", "-qq", "-qqq"):
            with self.subTest(flag=flag):
                done = self.run_pdfmd("a.pdf", flag, batchocr=self.fake())
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.call(), ["a.pdf", "--to", "md", "-q"])

    def test_explicit_chatter_does_not_change_quiet_forwarding(self):
        done = self.run_pdfmd("a.pdf", "-q", "--chatter=normal", batchocr=self.fake())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("ROUTE  a.pdf -> batchocr", done.stderr)
        self.assertEqual(self.call(), ["a.pdf", "--to", "md", "-q"])

    def test_direction_from_the_output_and_to(self):
        self.run_pdfmd("a.pdf", "-o", "t.txt", batchocr=self.fake())
        self.assertEqual(self.call()[1:3], ["--to", "txt"])
        self.run_pdfmd("a.pdf", "-t", "gfm", batchocr=self.fake())
        self.assertEqual(self.call()[1:3], ["--to", "md"])

    def test_o_dash_is_the_markdown_on_standard_output(self):
        # v3.30.39: M1ck4's pdfmd pipes with `-o -`; for a PDF that is batchocr's --stdout, not the terminal view
        done = self.run_pdfmd("a.pdf", "-o", "-", batchocr=self.fake())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.call(), ["a.pdf", "--to", "md", "--stdout"])
        self.run_pdfmd("a.pdf", "-o", "-", "--stdout", batchocr=self.fake())
        self.assertEqual(self.call().count("--stdout"), 1)

    def test_an_output_folder_gets_the_name_of_the_pdf(self):
        self.run_pdfmd("a.pdf", "-o", "notes", batchocr=self.fake())
        self.assertEqual(self.call()[3:], ["-o", str(Path("notes/a.md"))])

    def test_contradictions_are_refused_before_anything_runs(self):
        for args in (["a.pdf", "-o", "a.pdf"], ["a.pdf", "--to", "html"], ["a.pdf", "-o", "x.txt", "--to", "md"],
                     ["a.pdf", "-o", "x.docx"], ["a.pdf", "--to", "pdf"]):
            done = self.run_pdfmd(*args, batchocr=self.fake())
            self.assertEqual(done.returncode, 1, args)
            self.assertFalse(self.record.exists(), args)

    def test_pdf_beside_markdown_is_skipped_without_reading_it(self):
        (self.root / "b.md").write_text("x\n", encoding="utf-8")
        done = self.run_pdfmd("a.pdf", "b.md", "-e", "inkmd", batchocr=self.fake())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("NOTE  skipped non-input paths: a.pdf; to name the output, use -o NAME.pdf", done.stdout)
        self.assertTrue((self.root / "b.pdf").is_file())
        self.assertFalse(self.record.exists())

    def test_the_exit_status_is_batchocrs(self):
        self.assertEqual(self.run_pdfmd("a.pdf", batchocr=self.fake(code=1)).returncode, 1)

    def test_missing_or_old_batchocr_says_how_to_install(self):
        old = self.run_pdfmd("a.pdf", batchocr=self.fake(version="1.0.0"))
        self.assertEqual(old.returncode, 1)
        self.assertIn("too old", old.stderr)
        self.assertIn("pdfmd --install batchocr", old.stderr)
        self.assertFalse(self.record.exists())

    @unittest.skipIf(pypdf is None, "pypdf not installed")
    def pinned(self, name: str) -> Path:
        program = self.root / name
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        program.chmod(0o755)
        return program

    def test_the_pinned_tesseract_file_reaches_a_batchocr_that_takes_it(self):
        # review R4 #8: batchocr looks for a program called `tesseract`, so a pin named tesseract-5 was ignored (v3.34.190)
        pin = self.pinned("tesseract-5")
        done = self.run_pdfmd("a.pdf", "--tesseract-path", str(pin), batchocr=self.fake(version="1.3.8"))
        self.assertEqual(done.returncode, 0, done.stderr)
        call = self.call()
        self.assertIn("--tesseract-path", call)
        self.assertEqual(Path(call[call.index("--tesseract-path") + 1]).resolve(), pin.resolve())
        self.assertNotIn("NOTE  Tesseract is pinned", done.stderr)

    def test_an_old_batchocr_is_told_about_a_renamed_pin_instead_of_ignoring_it_silently(self):
        pin = self.pinned("tesseract-5")
        done = self.run_pdfmd("a.pdf", "--tesseract-path", str(pin), batchocr=self.fake(version="1.2.6"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("--tesseract-path", self.call())
        self.assertIn("tesseract-5", done.stderr)
        self.assertIn("--install batchocr", done.stderr)

    def test_a_pin_called_tesseract_needs_no_note_for_an_old_batchocr(self):
        folder = self.root / "ocr"
        folder.mkdir()
        program = folder / "tesseract"
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        program.chmod(0o755)
        done = self.run_pdfmd("a.pdf", "--tesseract-path", str(program), batchocr=self.fake(version="1.2.6"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("--tesseract-path", self.call())
        self.assertNotIn("NOTE  Tesseract is pinned", done.stderr)

    def test_a_pdf_with_its_source_is_restored_not_read(self):
        (self.root / "r.md").write_text("---\ntitle: T\n---\n\nHello.\n", encoding="utf-8")
        pdf = self.root / "r.pdf"
        writer = pypdf.PdfWriter()
        writer.add_blank_page(width=100, height=100)
        with pdf.open("wb") as handle:
            writer.write(handle)
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.attach_source_after_success(self.root / "r.md", pdf, [], [], [], None, False)
        fake = self.fake()
        done = self.run_pdfmd("r.pdf", batchocr=fake)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / "r.restored" / "r.md").is_file())
        self.assertFalse(self.record.exists())
        self.run_pdfmd("r.pdf", "--extract", "-o", "r.out.md", batchocr=fake)
        self.assertEqual(self.call()[:3], ["r.pdf", "--to", "md"])


class Install(unittest.TestCase):
    def test_batchocr_is_an_install_kind_and_the_spec_can_be_overridden(self):
        self.assertIn("batchocr", pdfmd.INSTALL_KINDS)
        self.assertIn(pdfmd.BATCHOCR_TAG, pdfmd.batchocr_spec())
        self.assertIn("[md]", pdfmd.batchocr_spec())

    def test_the_installed_batchocr_reads_text_files(self):
        # `--install batchocr` fetches BATCHOCR_TAG: a tag older than the version that reads .txt as Markdown left
        # `--text-to-markdown` failing after a fresh install (v3.33.330)
        tag = tuple(int(part) for part in pdfmd.BATCHOCR_TAG.lstrip("v").split("."))
        from pdfmd_routing import BATCHOCR_TEXT_MIN
        self.assertGreaterEqual(tag, BATCHOCR_TEXT_MIN)

    def test_the_installed_batchocr_takes_the_exact_tesseract_file_pdfmd_forwards(self):
        tag = tuple(int(part) for part in pdfmd.BATCHOCR_TAG.lstrip("v").split("."))
        from pdfmd_routing import BATCHOCR_TESSERACT_PATH_MIN
        self.assertGreaterEqual(tag, BATCHOCR_TESSERACT_PATH_MIN)

    def test_the_installed_batchocr_reads_cyrillic(self):
        # before 1.3.11 a Russian Windows decoded Tesseract, Poppler and Pandoc output as cp1251 (v3.35.93); before
        # 1.3.14 a Russian PDF's own text was replaced by OCR in English, on every system (v3.35.94)
        tag = tuple(int(part) for part in pdfmd.BATCHOCR_TAG.lstrip("v").split("."))
        self.assertGreaterEqual(tag, (1, 3, 14))


if __name__ == "__main__":
    unittest.main()
