"""The missing-glyph retry says what it did (v3.32.49)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402

LUALATEX_LOG = """[WARNING] Missing character: There is no ≥ (U+2265) in font "name:STIX Two Text:mode=node;script=latn;"!
[WARNING] Missing character: There is no ≥ (U+2265) in font "name:STIX Two Text:mode=node;script=latn;"!
[WARNING] Missing character: There is no ≥ (U+2265) in font "name:STIX Two Text:mode=node;script=latn;"!
[WARNING] Missing character: There is no ∓ (U+2213) in font "name:STIX Two Text:mode=node;script=latn;"!
"""


class Note(unittest.TestCase):
    def test_the_code_points_come_out_of_the_log_once_each_in_order(self):
        self.assertEqual(pdfmd.missing_glyph_codes(LUALATEX_LOG), [0x2213, 0x2265])
        self.assertEqual(pdfmd.missing_glyph_codes("Missing character: There is no ≥ (U+1F600) in font x!\n"), [0x1F600])
        self.assertEqual(pdfmd.missing_glyph_codes("all fine\n"), [])

    def test_characters_no_font_draws_are_left_out(self):
        pdfmd.UNICODE_UNCOVERED.add(0x2213)
        self.addCleanup(pdfmd.UNICODE_UNCOVERED.discard, 0x2213)
        self.assertEqual(pdfmd.missing_glyph_codes(LUALATEX_LOG), [0x2265])

    def test_the_line_names_the_font_the_code_points_and_the_new_font(self):
        line = pdfmd.retry_font_note(Path("d.md"), "STIX Two Text", "DejaVu Serif", [0x2265, 0xB1])
        self.assertTrue(line.startswith("WARN  "), line)
        self.assertIn("STIX Two Text lacks U+2265, U+00B1; rebuilt in DejaVu Serif (set mainfont: to keep your own)", line)

    def test_a_retry_with_no_code_point_to_name_says_so(self):
        line = pdfmd.retry_font_note(Path("d.md"), "STIX Two Text", "DejaVu Serif", [])
        self.assertIn("STIX Two Text lacked glyphs the build did not name", line)
        self.assertIn("rebuilt in DejaVu Serif", line)


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("lualatex") and shutil.which("fc-list")
                     and {"stix two text", "dejavu serif"} <= set(pdfmd.installed_font_families() or ()),
                     "needs Pandoc, LuaLaTeX, STIX Two Text and DejaVu Serif")
class InABuild(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-retry-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def build(self, *arguments: str) -> str:
        (self.directory / "d.md").write_text("---\ntitle: T\n---\n\nx \\geq 3 y (text-mode command)\n", encoding="utf-8")
        environment = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
        environment.pop("PDFMD_STRICT", None)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "-e", "lualatex", *arguments],
                              cwd=self.directory, env=environment, capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def test_the_whole_document_swap_is_announced(self):
        self.assertIn("WARN  d.md: STIX Two Text lacks U+2265; rebuilt in DejaVu Serif (set mainfont: to keep your own)",
                      self.build())

    def test_a_font_of_the_documents_own_is_not_retried_and_says_nothing(self):
        self.assertNotIn("rebuilt in", self.build("-f", "STIX Two Text"))


def pdf_fonts(pdf: Path) -> str:
    return subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def pdf_text(pdf: Path) -> str:
    return subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("fc-list") and shutil.which("pdffonts") and shutil.which("pdftotext")
                     and {"stix two text", "stix two math"} <= set(pdfmd.installed_font_families() or ()),
                     "needs Pandoc, Poppler, STIX Two Text and STIX Two Math")
class PerSymbolFallback(unittest.TestCase):
    """One glyph the text font lacks (U+2190, which a filter writes) is drawn from another font; the document's font stays
    (3.35.60: the arrow is on by default since 3.35.61; it used to rebuild the whole PDF in DejaVu Serif)."""

    CALC = "---\ntitle: T\n---\n\n::: calc\nx <- 2 * 3 = {ans}\n:::\n"

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-symbol-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        (self.directory / "arrow.lua").write_text('function Str(s) if s.text == "QQQ" then return pandoc.Str("\\u{2190}") end end\n',
                                                  encoding="utf-8")

    def build(self, engine: str, source: str, *arguments: str) -> tuple[str, str, str]:
        (self.directory / "d.md").write_text(source, encoding="utf-8")
        (self.directory / "d.pdf").unlink(missing_ok=True)
        environment = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
        environment.pop("PDFMD_STRICT", None)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "-e", engine, "--verbose", "--no-backup", *arguments],
                              cwd=self.directory, env=environment, capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout + done.stderr, pdf_fonts(self.directory / "d.pdf"), pdf_text(self.directory / "d.pdf")

    def check(self, engine: str, source: str, *arguments: str) -> str:
        log, fonts, text = self.build(engine, source, *arguments)
        self.assertNotIn("rebuilt in", log)
        self.assertIn("STIXTwoText", fonts, fonts)
        self.assertNotIn("DejaVu", fonts)
        self.assertIn("STIXTwoMath", fonts, fonts)                            # the arrow comes from the maths face
        self.assertIn("\u2190", text)
        return log

    def test_the_calculator_arrow_keeps_the_text_font_in_lualatex_and_xelatex(self):
        for engine in ("lualatex", "xelatex"):
            if not shutil.which(engine):
                continue
            with self.subTest(engine=engine):
                self.check(engine, self.CALC)

    def test_a_glyph_only_a_filter_writes_is_set_in_another_font_in_a_second_build(self):
        for engine in ("lualatex", "xelatex"):
            if not shutil.which(engine):
                continue
            with self.subTest(engine=engine):
                log = self.check(engine, "---\ntitle: T\n---\n\nA QQQ b.\n", "--lua-filter", "arrow.lua")
                self.assertIn("lacks U+2190, which the document's text does not hold (a filter may have printed it); "
                              "setting just those characters in STIX Two Math", log)

    def test_the_documents_own_math_font_draws_the_arrow_before_the_ranked_list(self):
        """STIX Two Text and DejaVu Math TeX Gyre, not the STIX pair (v3.35.62, D292): the arrow comes from the maths font the
        document names, where the ranked list would have taken STIX Two Math."""
        if not shutil.which("lualatex") or "dejavu math tex gyre" not in set(pdfmd.installed_font_families() or ()):
            self.skipTest("needs LuaLaTeX and DejaVu Math TeX Gyre")
        source = self.CALC.replace("title: T\n", "title: T\nmainfont: STIX Two Text\nmathfont: DejaVu Math TeX Gyre\n")
        log, fonts, text = self.build("lualatex", source)
        self.assertNotIn("rebuilt in", log)
        self.assertIn("STIXTwoText", fonts, fonts)
        self.assertIn("DejaVuMathTeXGyre", fonts, fonts)
        self.assertNotIn("STIXTwoMath", fonts, fonts)
        self.assertIn("\u2190", text)

    def test_with_the_per_character_fallback_off_the_old_rebuild_is_the_result(self):
        if not shutil.which("lualatex") or "dejavu serif" not in set(pdfmd.installed_font_families() or ()):
            self.skipTest("needs LuaLaTeX and DejaVu Serif")
        log, fonts, _text = self.build("lualatex", self.CALC.replace("title: T\n", "title: T\npdfmd-options:\n  fallback: off\n"))
        self.assertIn("STIX Two Text lacks U+2190; rebuilt in DejaVu Serif", log)
        self.assertIn("DejaVu", fonts)


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("lualatex") and shutil.which("fc-list")
                     and {"stix two text", "stix two math", "dejavu serif"} <= set(pdfmd.installed_font_families() or ()),
                     "needs Pandoc, LuaLaTeX, STIX Two Text, STIX Two Math and DejaVu Serif")
class EngineRuns(unittest.TestCase):
    """The second, per-symbol build runs only when a filter may have written the missing glyph (v3.35.63, D291 (a)): a
    TeX command in text mode (`\\geq`) cannot be wrapped in a font, so it used to cost one LaTeX run for nothing before the
    whole-document rebuild. The engine runs are counted through the build's own Pandoc runner."""

    RAW = "---\ntitle: T\n---\n\nx \\geq 3 y (text-mode command)\n"
    CALC = "---\ntitle: T\n---\n\n::: calc\nx <- 2 * 3 = {ans}\n:::\n"
    FILTERED = "---\ntitle: T\n---\n\nA QQQ b.\n"

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-runs-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.filter = self.directory / "arrow.lua"
        self.filter.write_text('function Str(s) if s.text == "QQQ" then return pandoc.Str("\\u{2190}") end end\n', encoding="utf-8")

    def build(self, source: str, *options: str) -> tuple[int, str]:
        import contextlib
        import io
        from unittest import mock
        module = pdfmd.load_package("pdfmd_build")
        real = module.pandoc_run
        engine_runs: list[list[str]] = []

        def counting(command, *arguments, **keywords):
            if "--pdf-engine=lualatex" in command:
                engine_runs.append(list(command))
            return real(command, *arguments, **keywords)
        document = self.directory / "d.md"
        document.write_text(source, encoding="utf-8")
        shown = io.StringIO()
        with mock.patch.object(module, "pandoc_run", counting), mock.patch.dict(pdfmd.BUILD), \
                contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
            result = pdfmd._convert_one_core(document, None, False, "", ["lualatex"], [], None, list(options), no_auto=None,
                                             verbose=True, cache_cli=False, skip_stamp=True)
        self.assertTrue(result[1], shown.getvalue())
        return len(engine_runs), shown.getvalue()

    def test_raw_tex_in_text_mode_with_no_filter_goes_straight_to_the_whole_document_rebuild(self):
        runs, log = self.build(self.RAW)
        self.assertEqual(runs, 2, log)                                      # the first run and the DejaVu Serif rebuild
        self.assertIn("rebuilt in DejaVu Serif", log)
        self.assertNotIn("setting just those characters", log)

    def test_the_calculator_arrow_is_planned_and_needs_one_run(self):
        runs, log = self.build(self.CALC)
        self.assertEqual(runs, 1, log)
        self.assertNotIn("rebuilt in", log)

    def test_a_filter_of_the_users_keeps_the_per_symbol_build(self):
        runs, log = self.build(self.FILTERED, "--lua-filter", str(self.filter))
        self.assertEqual(runs, 2, log)                                      # the first run and the build with the glyph set apart
        self.assertIn("setting just those characters in STIX Two Math", log)
        self.assertNotIn("rebuilt in", log)

    def test_the_glyphs_one_build_found_missing_do_not_reach_the_next_build(self):
        from unittest import mock
        pdfmd.UNICODE_EXTRA.add(0x2192)
        self.addCleanup(pdfmd.UNICODE_EXTRA.clear)
        self.build(self.RAW, "--lua-filter", str(self.filter))
        self.assertEqual(pdfmd.UNICODE_EXTRA, set())                       # the build that used it clears it when it is done
        pdfmd.UNICODE_EXTRA.add(0x2192)
        document = self.directory / "h.md"
        document.write_text(self.CALC, encoding="utf-8")
        import contextlib
        import io
        with mock.patch.dict(pdfmd.BUILD), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = pdfmd._convert_one_core(document, None, False, "", [], [], None, [], target_format="html", no_auto=None,
                                             cache_cli=False, skip_stamp=True)
        self.assertTrue(result[1], result)
        self.assertEqual(pdfmd.UNICODE_EXTRA, set())                       # a build that is not a PDF one starts without it

    def test_raw_tex_beside_a_filter_still_takes_the_second_build_before_the_rebuild(self):
        runs, log = self.build(self.RAW, "--lua-filter", str(self.filter))
        self.assertEqual(runs, 3, log)
        self.assertIn("which the document's text does not hold (a filter may have printed it)", log)
        self.assertIn("rebuilt in DejaVu Serif", log)


if __name__ == "__main__":
    unittest.main()
