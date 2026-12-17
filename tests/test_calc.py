"""The inline calculator (v3.30.4): `2026 - 2006`{=} becomes 20 through pdfmd_lua/calc.lua's own parser; the detection that
adds the filter, the `calc: off` switch, and a real PDF built through the whole pipeline (a part included)."""

from __future__ import annotations

import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402

PANDOC = shutil.which("pandoc")


def pypdf_available() -> bool:
    try:
        import pypdf  # noqa: F401
    except ImportError:
        return False
    return True


CALC_LUA = ROOT / "lib" / "pdfmd_lua" / "calc.lua"

# expression -> the text it becomes (R's print: 7 significant digits, 20 and not 20.0)
VALUES = (
    ("2026 - 2006", "20"), ("2 * 20 / 10", "4"), ("0.1 + 0.2", "0.3"), ("1/3", "0.3333333"), ("-2^2", "-4"), ("2^3^2", "512"),
    ("2^-1", "0.5"), ("(1 + 2) * 3", "9"), ("--3", "3"), ("6.022e23 * 2", "1.2044e+24"), ("1e-3", "0.001"), (".5 + .5", "1"),
    ("7 % 3", "1"), ("-7 % 3", "2"), ("-7 %% 3", "2"), ("7 %/% 2", "3"), ("7 // 2", "3"), ("-7 // 2", "-4"), ("2 ** 10", "1024"),
    ("10^15", "1e+15"), ("999999999999999", "999999999999999"), ("3 * 1000000000000000000", "3e+18"),
    ("0.5 / 4 * 100%", "12.5"), ("sqrt(0.13%^2 + 2.48%^2)", "2.483405"), ("(230.7 - 243.05) / 243.05 * 100 %", "-5.081259"), ("7 %(2+1)", "1"),
    ("|3 - 5| / 2", "1"), ("|0.019593 - 0.020204| / 0.000346", "1.765896"), ("|1 - 3| - |2 - 5|", "-1"), ("2 \u00d7 3 \u2212 1", "5"),
    ("6 \u00f7 4", "1.5"), ("2 \u00b7 3", "6"),
    ("sin(pi)", "0"), ("cos(pi/2)", "0"), ("sin(pi/6)", "0.5"), ("sin(30*deg)", "0.5"), ("sind(30)", "0.5"), ("cosd(60)", "0.5"),
    ("tand(45)", "1"), ("tan(pi/4)", "1"), ("cot(pi/4)", "1"), ("sec(0)", "1"), ("csc(pi/2)", "1"),
    ("asin(1)", "1.570796"), ("acos(0)", "1.570796"), ("atan(1) * 4", "3.141593"), ("atan(1, 1)", "0.7853982"), ("atan(-1, -1)", "-2.356194"),
    ("asind(0.5)", "30"), ("acosd(0.5)", "60"), ("atand(1)", "45"), ("atand(1, -1)", "135"), ("asin(0.5) / deg", "30"),
    ("acot(1)", "0.7853982"), ("sinh(0)", "0"), ("cosh(0)", "1"), ("tanh(1)", "0.7615942"), ("asinh(0)", "0"), ("acosh(1)", "0"), ("atanh(0)", "0"),
    ("exp(1)", "2.718282"), ("ln(exp(2))", "2"), ("log(100, 10)", "2"), ("log(8, 2)", "3"), ("log10(1000)", "3"), ("log2(8)", "3"),
    ("sqrt(2)", "1.414214"), ("cbrt(27)", "3"), ("cbrt(-8)", "-2"), ("abs(-3.5)", "3.5"), ("sign(-9)", "-1"), ("hypot(3, 4)", "5"),
    ("floor(-2.5)", "-3"), ("ceil(2.1)", "3"), ("trunc(-2.7)", "-2"), ("round(2.5)", "2"), ("round(3.5)", "4"), ("round(-2.5)", "-2"), ("round(-0.4)", "0"), ("round(2.675, 2)", "2.67"),
    ("round(0.125, 2)", "0.12"), ("round(0.15, 1)", "0.1"), ("round(2.6)", "3"),
    ("round(1234.5678, 1)", "1234.6"), ("min(4, 2, 8)", "2"), ("max(4, 2, 8)", "8"), ("factorial(10)", "3628800"), ("0 * -1", "0"),
)

FAILS = (
    ("1/0", "division by zero"), ("5 // 0", "division by zero"), ("5 % 0", "division by zero"), ("foo(2)", "'foo' is not a function"),
    ("x + 1", "'x' is not defined"), ("3 +", "ends too soon"), ("(1 + 2", "expected ')'"), ("1 2", "unexpected"), ("|1 - 2", "expected '|'"), ("2 $ 3", "is not arithmetic"),
    ("asin(2)", "not defined there"), ("asind(2)", "not defined there"), ("sqrt(-1)", "not defined there"), ("ln(0)", "not defined there"), ("acosh(0.5)", "not defined there"),
    ("(-8)^(1/3)", "not a number"), ("10^400", "infinite"), ("sin(1, 2)", "takes 1 argument"), ("min()", "needs a number"),
    ("round(2.5, 1.5)", "whole number"), ("factorial(2.5)", "whole number"), ("factorial(171)", "whole number"), ("cot(0)", "not defined"),
)


class CalcEach(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-each-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.doc = self.directory / "doc.md"
        self.csv = self.directory / "water data.csv"
        self.csv.write_text('run,bottle,volume read,comment\n1,A,.17,"warm, ""clear"""\n'
                            '2,A,1,\n3,A,.9,scout\n4,B,-.123,other\n', encoding="utf-8")
        self.source = ('::: {.calc-each data="water data.csv" where="bottle=A" skip="scout" map="v=volume read"}\n'
                       'ppm{run} = {v} * 2 = {ans:2dp} ppm\n'
                       'Read {comment}.\n:::\n\nTotal `ppm1 + ppm2`{=}.\n')

    def run_doc(self, source, *args):
        self.doc.write_text(source, encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *args, self.doc.name],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")

    def test_expand_before_pandoc(self):
        done = self.run_doc(self.source, "--expand-calc")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, '::: calc\nppm1 = 0.170 * 2 = {ans:2dp} ppm\nRead warm, "clear".\n:::\n\n'
                         '::: calc\nppm2 = 1.000 * 2 = {ans:2dp} ppm\nRead .\n:::\n\nTotal `ppm1 + ppm2`{=}.\n')
        self.assertIn("line 3, column 6", done.stderr)
        self.assertEqual(self.doc.read_text(encoding="utf-8"), self.source)

    def test_masks_and_switch(self):
        example = "```markdown\n" + self.source + "```\n"
        self.assertEqual(self.run_doc(example, "--expand-calc").stdout, example)
        self.assertEqual(self.run_doc(self.source, "--expand-calc", "--no-calc").stdout, self.source)
        self.assertEqual(self.run_doc(self.source.replace(
            'map="v=volume read"', '').replace('{v}', '{volume read}'), "--expand-calc").stdout.count("0.170"), 1)

    def test_no_placeholders_no_matches_and_misses(self):
        source = self.source.splitlines()[0] + "\nRepeat.\n:::\n"
        done = self.run_doc(source, "--expand-calc")
        self.assertEqual(done.stdout.count("Repeat."), 2)
        self.assertIn("no placeholders", done.stderr)
        done = self.run_doc(source.replace("bottle=A", "bottle=C"), "--expand-calc")
        self.assertIn("matched 0 rows", done.stderr)
        self.assertNotIn("Repeat.", done.stdout)
        done = self.run_doc(self.source.replace("{v}", "{wrong}"), "--expand-calc")
        self.assertNotEqual(done.returncode, 0)
        for word in ("line 2, column 12", "{wrong}", "run, bottle, volume read, comment"):
            self.assertIn(word, done.stderr)
        for bad in ('where="bottle"', 'what="bottle=A"', 'map="v"'):
            done = self.run_doc(source.replace('where="bottle=A"', bad), "--expand-calc")
            self.assertIn("line 1, column", done.stderr)
            self.assertEqual(done.stdout.count("Repeat."), 1)

    def test_bad_csv_and_outside_paths(self):
        for csv in ('x,x\n1,2\n', 'x,y\n1\n', 'x,y\n1,"open\n'):
            self.csv.write_text(csv, encoding="utf-8")
            done = self.run_doc(self.source, "--expand-calc")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("line 1, column", done.stderr)
        done = self.run_doc(self.source.replace("water data.csv", "../water.csv"), "--expand-calc")
        self.assertIn("document folder", done.stderr)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_list_with_spans_and_no_front_matter(self):
        source = ('- Run\n\n  ::: {.calc-each data="water data.csv" where="bottle=A" skip="scout"}\n'
                  '  `ppm{run} = {volume read} * 2`{=}Read `ppm{run}`{=}\n  :::\n')
        done = self.run_doc(source, "-t", "html")
        self.assertEqual(done.returncode, 0, done.stderr)
        body = (self.directory / "doc.html").read_text(encoding="utf-8")
        self.assertIn("Read 0.34", body)
        self.assertNotIn(":::", body)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_writers_and_line_map(self):
        for writer in ("html", "docx", "latex", "typst"):
            output = self.directory / ("out." + writer)
            done = self.run_doc(self.source, "-t", writer, "-o", output.name)
            self.assertEqual(done.returncode, 0, done.stderr)
            if writer == "docx":
                import zipfile
                with zipfile.ZipFile(output) as archive:
                    body = archive.read("word/document.xml").decode("utf-8")
            else:
                body = output.read_text(encoding="utf-8")
            for value in ("0.34", "2.00", "2.34"):
                self.assertIn(value, body)
        bad = self.source.replace("* 2", "* missing")
        done = self.run_doc(bad, "--check")
        self.assertRegex(done.stdout + done.stderr, r"doc\.md:2.*missing")
        done = self.run_doc(bad, "-t", "html", "--json")
        self.assertIn("calc-each", done.stdout)
        self.assertIn("line 2, column", done.stdout)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_seed_from_skipped_part(self):
        parts = self.directory / "parts"
        parts.mkdir()
        (parts / "10-read.md").write_text(self.source, encoding="utf-8")
        (parts / "20-total.md").write_text("Total `ppm1 + ppm2`{=}.\n", encoding="utf-8")
        self.doc.write_text("---\npdfmd-options: {parts: auto}\n---\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md#20", "-t", "html", "-o", "out.html"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Total 2.34", (self.directory / "out.html").read_text(encoding="utf-8"))


class Detection(unittest.TestCase):
    def test_what_adds_the_filter(self):
        for text in ("so `1/2`{=} is half", "`1/2`{=}.", "``1/2``{=}", "a `2+2`{=}, b", "`1/3`{=4sf}", "`1/3`{=2dp}", "::: calc", "::: {.calc}",
                     "::::: {#c1 .calc}", "  ::: calc"):
            with self.subTest(text=text):
                self.assertTrue(pdfmd.CALC_SPAN_RE.search(text))

    def test_what_does_not(self):
        for text in ("`1/2` is half", "`1/2`{.calc}", "{=} alone", "`{r} 1+1`", "{ans} in prose", "::: calculation", "::: {.csv}", "`x`{=html}"):
            with self.subTest(text=text):
                self.assertFalse(pdfmd.CALC_SPAN_RE.search(text))

    def test_the_filter_goes_in_for_a_document_with_one_and_a_part_is_enough(self):
        with tempfile.TemporaryDirectory() as directory:
            plain = Path(directory) / "plain.md"
            plain.write_text("`2+2` stays.\n", encoding="utf-8")
            marked = Path(directory) / "marked.md"
            marked.write_text("It is `2+2`{=}.\n", encoding="utf-8")
            self.assertEqual(pdfmd.calc_filter_args(plain, []), [])
            self.assertEqual(pdfmd.calc_filter_args([plain, marked], []), ["-M", "pdfmd-calc-round=even", "-M", "pdfmd-calc-noindent=lines",
                                                                                    "-M", "pdfmd-calc-space=0.75em", "--lua-filter", str(CALC_LUA)])

    def test_calc_off_in_the_options_or_a_metadata_file_leaves_the_span_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            for header in ("pdfmd-options:\n  calc: off\n", "pdfmd-options:\n  calc: false\n"):
                with self.subTest(header=header):
                    off = Path(directory) / "off.md"
                    off.write_text(f"---\n{header}---\n\nIt is `2+2`{{=}}.\n", encoding="utf-8")
                    self.assertEqual(pdfmd.calc_filter_args(off, []), [])
            for header in ("pdfmd-options:\n  calc:\n    enabled: false\n", "pdfmd-options:\n  calc:\n    enabled: off\n"):
                with self.subTest(header=header):
                    mapped = Path(directory) / "mapped.md"
                    mapped.write_text(f"---\n{header}---\n\nIt is `2+2`{{=}}.\n", encoding="utf-8")
                    self.assertEqual(pdfmd.calc_filter_args(mapped, []), [])
            digits = Path(directory) / "digits.md"
            digits.write_text("---\npdfmd-options:\n  calc:\n    digits: 4sf\n---\n\nIt is `2+2`{=}.\n", encoding="utf-8")
            self.assertEqual(pdfmd.calc_filter_args(digits, []), ["-M", "pdfmd-calc-round=even", "-M", "pdfmd-calc-digits=4sf",
                                                                   "-M", "pdfmd-calc-noindent=lines", "-M", "pdfmd-calc-space=0.75em",
                                                                   "--lua-filter", str(CALC_LUA)])
            on = Path(directory) / "on.md"
            on.write_text("---\npdfmd-options:\n  calc: on\n---\n\nIt is `2+2`{=}.\n", encoding="utf-8")
            self.assertIn("--lua-filter", pdfmd.calc_filter_args(on, []))
            meta = Path(directory) / "metadata.yaml"
            meta.write_text("pdfmd-options:\n  calc: off\n", encoding="utf-8")
            plain = Path(directory) / "plain.md"
            plain.write_text("It is `2+2`{=}.\n", encoding="utf-8")
            self.assertEqual(pdfmd.calc_filter_args(plain, [meta]), [])


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Filter(unittest.TestCase):
    def convert(self, text: str, writer: str = "plain") -> subprocess.CompletedProcess:
        return subprocess.run([PANDOC, "-f", "markdown", "-t", writer, "--wrap=none", "--lua-filter", str(CALC_LUA)], input=text,
                              capture_output=True, text=True, encoding="utf-8")

    def test_document_metadata_cannot_choose_internal_output_paths(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-calc-output-") as folder:
            base = Path(folder)
            for key in ("dump", "halves", "check"):
                with self.subTest(key=key):
                    victim = base / (key + ".txt")
                    victim.write_text("keep me\n", encoding="utf-8")
                    document = base / "document.md"
                    document.write_text(
                        f"---\npdfmd-calc-{key}: {victim.as_posix()}\n---\n\n"
                        "pdfmd-calc-mark-in\n\n`x = 2+2`{=}\n\npdfmd-calc-mark-out\n",
                        encoding="utf-8")
                    env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                           **{name: str(base / name) for name in
                              ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")}}
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "pdfmd"), str(document),
                         "--to", "html", "--no-backup", "-o", str(base / "out.html")],
                        cwd=base, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual(victim.read_text(encoding="utf-8"), "keep me\n")

    def test_the_values(self):
        for expression, expected in VALUES:
            with self.subTest(expression=expression):
                done = self.convert(f"It is `{expression}`{{=}}.\n")
                self.assertEqual(done.stdout.strip(), f"It is {expected}.", done.stderr)
                self.assertEqual(done.stderr, "")

    def test_round_away_from_zero_when_asked(self):
        for expression, expected in (("round(2.5)", "3"), ("round(-2.5)", "-3"), ("round(2.675, 2)", "2.68"), ("round(0.125, 2)", "0.13"),
                                     ("round(3.5)", "4"), ("round(2.4)", "2")):
            with self.subTest(expression=expression):
                done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "-M", "pdfmd-calc-round=away", "--lua-filter", str(CALC_LUA)],
                                      input=f"`{expression}`{{=}}\n", capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.stdout.strip(), expected, done.stderr)

    def test_what_fails_keeps_the_code_and_warns_once(self):
        for expression, reason in FAILS:
            with self.subTest(expression=expression):
                done = self.convert(f"It is `{expression}`{{=}}.\n")
                self.assertEqual(done.stdout.strip(), f"It is {expression}.")
                self.assertEqual(done.stderr.count("WARN  calc:"), 1, done.stderr)
                self.assertIn(reason, done.stderr)
                self.assertIn(expression, done.stderr)

    def test_the_text_around_the_span_is_kept(self):
        self.assertEqual(self.convert("`1/2`{=}, `1/4`{=}; (`2+2`{=}) and `3+3`{=}s\n").stdout.strip(), "0.5, 0.25; (4) and 6s")
        self.assertEqual(self.convert("**bold `1+1`{=}** and *`2+2`{=}*\n").stdout.strip(), "bold 2 and 4")
        self.assertIn("Heading 2", self.convert("# Heading `1+1`{=}\n").stdout)
        self.assertIn("item 4", self.convert("- item `2*2`{=}\n").stdout)

    def test_code_without_the_marker_and_code_blocks_are_not_touched(self):
        out = self.convert("It is `2+2` and `3+3` {=} here.\n\n```\n`1+1`{=}\n```\n\n    `4+4`{=}\n").stdout
        self.assertIn("2+2", out)
        self.assertIn("3+3", out)
        self.assertIn("`1+1`{=}", out)
        self.assertIn("`4+4`{=}", out)
        self.assertNotIn("WARN  calc", self.convert("`2+2` only\n").stderr)

    def test_a_failed_span_loses_its_marker_and_nothing_else(self):
        out = self.convert("Good `1+1`{=} bad `1/0`{=}, fine `2+2`{=}.\n")
        self.assertEqual(out.stdout.strip(), "Good 2 bad 1/0, fine 4.")

    def test_the_other_writers(self):
        self.assertIn("<p>It is 20.</p>", self.convert("It is `2026 - 2006`{=}.\n", "html").stdout)
        self.assertIn("It is 20.", self.convert("It is `2026 - 2006`{=}.\n", "latex").stdout)
        self.assertIn("It is 20.", self.convert("It is `2026 - 2006`{=}.\n", "typst").stdout)



# (document text, what a plain-text build says, words in the warnings): the {ans} placeholder, stored names, formats
STATEMENTS = (
    ("`2-4`{=}", "-2"),
    ("`2 - 4 = {ans}`{=}", "2 - 4 = -2"),
    ("`2-4={ans}`{=}", "2-4=-2"),
    ("`V = 20.60 - 0.00 = {ans} mL`{=}", "V = 20.60 - 0.00 = 20.6 mL"),
    ("`V = 20.60 - 0.00 = {ans:2dp} mL`{=}", "V = 20.60 - 0.00 = 20.60 mL"),
    ("`A = 4 - 2`{=}Value `A`{=}.", "Value 2."),
    ("`A = 4 - 2 = {ans}`{=}", "A = 4 - 2 = 2"),
    ("`A = B = 4 - 2`{=}`A + B`{=}", "4"),
    ("`RSD = R_C = 3 / 4 * 100% = {ans}%`{=} `R_C`{=}", "RSD = R_C = 3 / 4 * 100% = 75% 75"),
    ("Use `B`{=}. `B = 6 / 4`{=}", "Use 1.5."),                                  # a name may be used before it is given
    ("`A = 1`{=} `A`{=} `A = 2`{=} `A`{=}", "1 2"),                              # the nearest definition above
    ("`A = 1/3 = {ans:4sf}`{=}, `A`{=} and `A + 1`{=}", "A = 1/3 = 0.3333, 0.3333 and 1.333333"),   # a name keeps its format
    ("`A = 1/3`{=3sf}`A`{=} and `1/3`{=2dp}", "0.333 and 0.33"),
    ("`a = 2 + 2 = {ans} and b = 3 + 3 = {ans:2dp}`{=}", "a = 2 + 2 = 4 and b = 3 + 3 = 6.00"),
    ("`Run 1: V = 5 - 1 = {ans:2dp} mL`{=} then `V`{=}", "Run 1: V = 5 - 1 = 4.00 mL then 4.00"),
    ("{ans} stays in `code` and prose", "{ans} stays in code and prose"),
)

FORMATS = (
    ("0.0203862", "4sf", "0.02039"), ("20.6", "4sf", "20.60"), ("0.0000265", "3sf", "0.0000265"), ("1.6e-19", "4sf", "1.600e-19"),
    ("6.022e23", "4sf", "6.022e+23"), ("9.9996", "4sf", "10.00"), ("-0.0004999", "2sf", "-0.00050"), ("0", "3sf", "0.00"),
    ("1049", "3sf", "1049"), ("1049.6", "3sf", "1050"), ("12345.678", "3sf", "12346"), ("2.5", "1sf", "2"), ("3.5", "1sf", "4"),
    ("0.125", "2dp", "0.12"), ("-0.001", "1dp", "0.0"), ("1234.5678", "0dp", "1235"), ("2", "3dp", "2.000"), ("20.6", "2dp", "20.60"),
    ("231.0997", "4sf", "231.1"), ("0.1299657", "2sf", "0.13"),
)

DIV = """\
::: calc
Run 1: V = 20.60 - 0.00 = {ans:2dp} mL.\\
ppm = 0.02039 * 11.66 / 25.00 * 24.305 * 1000 = {ans:4sf} ppm

No placeholder, so V = 3 + 4 stays as it is.

Run 2: V = 41.11 - 20.60 = {ans:2dp} mL, double = V * 2 = {ans:1dp}.
:::

Later: `V`{=} and `ppm`{=}.
"""


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Variables(unittest.TestCase):
    def convert(self, text: str, *meta: str, writer: str = "plain") -> subprocess.CompletedProcess:
        arguments = [PANDOC, "-f", "markdown", "-t", writer, "--wrap=none"]
        for item in meta:
            arguments += ["-M", item]
        return subprocess.run(arguments + ["--lua-filter", str(CALC_LUA)], input=text, capture_output=True, text=True, encoding="utf-8")

    @staticmethod
    def flat(text: str) -> str:
        return " ".join(text.split())

    def test_style_markers_accept_spaces_in_divs_fences_and_spans(self):
        compact = ("::: calc\n"
                   "First: V = 2 {upright:V} + 1 = {ans} mL\n"
                   "Second: m = V + 1 = {ans} ng {upright:V,m}\n"
                   "Third: DNA = V + m = {ans}{italic:DNA}\n"
                   ":::\n\n"
                   "```{=calc}\nfence = DNA + 1 = {ans} {italic:fence,DNA}\n```\n\n"
                   "Span: `k = fence + 1 = {ans} {upright:k}`{=}.\n")
        spaced = (compact.replace("{upright:V}", "{upright: V }")
                  .replace("{upright:V,m}", "{upright: V , m }")
                  .replace("{italic:DNA}", "{italic: DNA }")
                  .replace("{italic:fence,DNA}", "{italic: fence,  DNA }")
                  .replace("{upright:k}", "{upright: k }"))
        for writer, mode in (("latex", "inline"), ("latex", "display"), ("typst", "display"), ("plain", "off")):
            with self.subTest(writer=writer, mode=mode):
                option = f"pdfmd-calc-typeset={mode}"
                expected = self.convert(compact, option, writer=writer)
                result = self.convert(spaced, option, writer=writer)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("WARN  calc:", result.stderr)
                self.assertEqual(result.stdout, expected.stdout)
        invalid = spaced.replace("{upright: V , m }", "{upright: V m }")
        self.assertIn("letters, comma separated", self.convert(invalid).stderr)

    def test_statements(self):
        for source, expected in STATEMENTS:
            with self.subTest(source=source):
                done = self.convert(source + "\n")
                self.assertEqual(self.flat(done.stdout), expected, done.stderr)
                self.assertEqual(done.stderr, "")

    def test_formats(self):
        for value, fmt, expected in FORMATS:
            with self.subTest(value=value, fmt=fmt):
                done = self.convert(f"`{value}`{{={fmt}}}\n")
                self.assertEqual(self.flat(done.stdout), expected, done.stderr)

    def test_the_default_digits_from_the_option(self):
        self.assertEqual(self.flat(self.convert("`2/3`{=} `1049`{=} `20.6 = {ans}`{=}\n", "pdfmd-calc-digits=4sf").stdout), "0.6667 1049 20.6 = 20.60")
        self.assertEqual(self.flat(self.convert("`2/3`{=} `V = 5 = {ans}`{=}\n", "pdfmd-calc-digits=2dp").stdout), "0.67 V = 5 = 5.00")
        self.assertEqual(self.flat(self.convert("`2/3 = {ans:3sf}`{=}\n", "pdfmd-calc-digits=2dp").stdout), "2/3 = 0.667")      # the span wins

    def test_the_div_calculates_its_lines_without_backticks(self):
        done = self.convert(DIV)
        self.assertEqual(done.stderr, "")
        out = done.stdout
        self.assertIn("Run 1: V = 20.60 - 0.00 = 20.60 mL.", out)
        self.assertIn("ppm = 0.02039 * 11.66 / 25.00 * 24.305 * 1000 = 231.1 ppm", out)
        self.assertIn("No placeholder, so V = 3 + 4 stays as it is.", out)
        self.assertIn("Run 2: V = 41.11 - 20.60 = 20.51 mL, double = V * 2 = 41.0.", out)
        self.assertIn("Later: 20.51 and 231.1.", self.flat(out))                  # V is the nearest definition above, ppm keeps 4sf
        self.assertNotIn(":::", out)

    def test_the_div_spellings(self):
        for fence in ("::: calc", "::: {.calc}", "::::: {.calc}", "::: {#c .calc}"):
            with self.subTest(fence=fence):
                closing = ":::::" if fence.startswith(":::::") else ":::"
                out = self.convert(f"{fence}\nV = 7 - 2 = {{ans}} mL\n{closing}\n", writer="html").stdout
                self.assertIn("V = 7 - 2 = 5 mL", out)
                self.assertIn('id="c"' if "#c" in fence else "<p>", out)
                self.assertNotIn("{ans}", out)
        self.assertIn("{ans}", self.convert("::: note\nV = 7 - 2 = {ans}\n:::\n").stdout)      # only a calc div

    def test_two_placeholders_in_a_line_and_other_blocks_of_the_div(self):
        out = self.convert("::: calc\n- a = 1 + 1 = {ans}, b = a * 3 = {ans}\n\n> c = b / 4 = {ans:2dp}\n:::\n").stdout
        self.assertIn("a = 1 + 1 = 2, b = a * 3 = 6", out)
        self.assertIn("c = b / 4 = 1.50", out)

    def test_what_goes_wrong_is_kept_and_warned_once_each(self):
        for source, kept, reason in (
            ("`x = y + 1 = {ans}`{=}", "x = y + 1 = {ans}", "'y' is not defined"),
            ("`1/0 = {ans}`{=}", "1/0 = {ans}", "division by zero"),
            ("`A = B`{=} `B = A`{=} `A`{=}", "A = B B = A A", "depends on itself"),
            ("`pi = 3`{=}", "pi = 3", "built in"),
            ("`Run 1 = 3`{=}", "Run 1 = 3", "is not a name"),
            ("`2 + 2 = {ans:9xx}`{=}", "2 + 2 = {ans:9xx}", "not a number format"),
            ("`2 + 2 {ans}`{=}", "2 + 2 {ans}", "right after an ="),
            ("`= {ans}`{=}", "= {ans}", "nothing to calculate"),
            ("`2 + 2 = {ans}`{=7zz}", "2 + 2 = {ans}", None),
        ):
            with self.subTest(source=source):
                done = self.convert(source + "\n")
                if reason is None:
                    continue
                self.assertEqual(self.flat(done.stdout), kept, done.stderr)
                self.assertIn("WARN  calc:", done.stderr)
                self.assertIn(reason, done.stderr)

    def test_a_div_line_with_formatting_or_a_bad_expression_is_left_as_written(self):
        out = self.convert("::: calc\nV = **2** + 2 = {ans}\n\nW = 1/0 = {ans}\n:::\n")
        self.assertIn("V = 2 + 2 = {ans}", out.stdout)
        self.assertIn("W = 1/0 = {ans}", out.stdout)
        self.assertIn("holds formatting", out.stderr)
        self.assertIn("division by zero", out.stderr)

    def test_the_other_writers(self):
        html = self.convert("`C = 1/3 = {ans:4sf} M`{=}\n", writer="html").stdout
        self.assertIn("<p>C = 1/3 = 0.3333 M</p>", html)
        latex = self.convert("`C = 1/3 = {ans:4sf} M`{=}\n", writer="latex").stdout
        self.assertIn("C = 1/3 = 0.3333 M", latex)

    # v3.30.8: what real use of a long Calculations section turned up

    def test_a_span_in_a_div_line_sees_the_definition_above_it_not_the_last_one(self):
        source = "::: calc\na = 1 + 1 = {ans:1dp}, so `a * 10`{=0dp}\na = 3 + 3 = {ans:1dp}, so `a * 10`{=0dp}\n:::\n"
        done = self.convert(source)
        self.assertEqual(self.flat(done.stdout), "a = 1 + 1 = 2.0, so 20 a = 3 + 3 = 6.0, so 60", done.stderr)
        self.assertEqual(done.stderr, "")
        paragraphs = self.convert("::: calc\na = 1 + 1 = {ans:1dp}, so `a * 10`{=}\n\na = 3 + 3 = {ans:1dp}, so `a * 10`{=}\n:::\n")
        self.assertEqual(self.flat(paragraphs.stdout), "a = 1 + 1 = 2.0, so 20 a = 3 + 3 = 6.0, so 60")
        defined_only_in_the_div = self.convert("::: calc\nn1 = 2.4 + 0 = {ans:1dp}\nn2 = n1 * 2 = {ans:1dp}, `round(n2)`{=}\n:::\n")
        self.assertEqual(self.flat(defined_only_in_the_div.stdout), "n1 = 2.4 + 0 = 2.4 n2 = n1 * 2 = 4.8, 5")
        self.assertEqual(defined_only_in_the_div.stderr, "")

    def test_what_follows_the_last_ans_of_a_div_line_is_copied_as_it_is(self):
        for tail, latex in (("ppm \\ce{Ca^2+}", "ppm \\ce{Ca^2+}"), ("ppm Ca^2+^", "ppm Ca\\textsuperscript{2+}"),
                            ("ppm **Ca**", "ppm \\textbf{Ca}"), ("ppm $x^2$", "ppm \\(x^2\\)"),
                            ("ppm [link](http://x.y)", "ppm \\href{http://x.y}{link}")):
            with self.subTest(tail=tail):
                done = self.convert(f"::: calc\ny = 2 + 2 = {{ans:1dp}} {tail}\n:::\n", writer="latex")
                self.assertIn("y = 2 + 2 = 4.0 " + latex, done.stdout, done.stderr)
                self.assertEqual(done.stderr, "")
        before = self.convert("::: calc\ny = **2** + 2 = {ans:1dp} ppm\n:::\n")
        self.assertIn("{ans:1dp}", before.stdout)                                   # formatting BEFORE the {ans} is still refused
        self.assertIn("holds formatting", before.stderr)

    def test_several_ans_in_one_text(self):
        for source, expected in (
            ("n = 9.7 * 9.7 / 1.0 = {ans:1dp}, so {ans:0dp}", "n = 9.7 * 9.7 / 1.0 = 94.1, so 94"),
            ("n = 9.7 * 9.7 = {ans:1dp}, so round(n) = {ans:0dp}, so n / 2 = {ans:3dp}", "n = 9.7 * 9.7 = 94.1, so round(n) = 94, so n / 2 = 47.045"),
            ("m = 2.5 * 7 = {ans:2dp}, then m2 = m / 2 = {ans:1dp}", "m = 2.5 * 7 = 17.50, then m2 = m / 2 = 8.8"),
            ("x = 3 * 3 = {ans}; {ans:2dp} {ans:0dp}", "x = 3 * 3 = 9; 9.00 9"),
        ):
            with self.subTest(source=source):
                done = self.convert(f"::: calc\n{source}\n:::\n")
                self.assertEqual(self.flat(done.stdout), expected, done.stderr)
                self.assertEqual(done.stderr, "")
        stored = self.convert("::: calc\nn = 9.7 * 9.7 = {ans:1dp}, so k = round(n) = {ans:0dp}\n\nk2 = k * 2 = {ans}\n:::\n")
        self.assertIn("k2 = k * 2 = 188", stored.stdout)                              # the second expression's name is stored
        self.assertIn("{ans} has to come right after an =", self.convert("`2 + 2 {ans}`{=}\n").stderr)

    def test_the_left_arrow_assigns(self):
        done = self.convert("`t18 <- 2.10092204`{=} `t18`{=4sf} ppm1 and\n\n::: calc\nppm1 <- t18 * 10 = {ans:2dp}\n\nk = ppm1 / 2 = {ans:1dp}\n:::\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(self.flat(done.stdout), "2.101 ppm1 and ppm1 \u2190 t18 * 10 = 21.01 k = ppm1 / 2 = 10.5")
        self.assertEqual(self.flat(self.convert("`a <- b <- 4`{=} `a + b`{=}\n").stdout), "8")
        self.assertEqual(self.flat(self.convert("`x<-2`{=}`x`{=}\n").stdout), "2")

    def test_the_assignment_arrow_prints_as_u2190_unless_the_setting_is_off(self):
        source = ("`t <- 2`{=}\n\n::: calc\nx <- t * 3 = {ans}, then y <- x * 2 = {ans} (a <- b stays after the last answer)\n:::\n\n"
                  "```{=calc}\nz <- t + 1 = {ans}\n```\n\nSpan: `w <- t * 5 = {ans}`{=}.\n")
        for done in (self.convert(source), self.convert(source, "pdfmd-calc-arrow=true")):          # on is the default
            self.assertEqual(done.stderr, "")
            flat = self.flat(done.stdout)
            for line in ("x \u2190 t * 3 = 6", "z \u2190 t + 1 = 3", "w \u2190 t * 5 = 10"):
                self.assertIn(line, flat)
            self.assertIn("(a <- b stays after the last answer)", flat)
        old = self.convert(source, "pdfmd-calc-arrow=false")
        self.assertIn("x <- t * 3 = 6", self.flat(old.stdout))
        self.assertNotIn("\u2190", old.stdout)
        typeset = self.convert(source, "pdfmd-calc-typeset=inline", writer="latex")
        self.assertIn("\\leftarrow", typeset.stdout)                                     # typeset mode had its own arrow already

    def test_the_arrow_setting_reaches_the_filter_and_rejects_a_bad_value(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def build(value):
                options = "" if value is None else "pdfmd-options:\n  calc: {arrow: " + value + "}\n"
                (root / "doc.md").write_text("---\n" + options + "---\n\n::: calc\nx <- 2 * 3 = {ans}\n:::\n",
                                             encoding="utf-8")
                return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "-t", "html", "-o", "out.html", "--no-backup"],
                                      cwd=root, capture_output=True, text=True, encoding="utf-8")
            for value in (None, "true"):                                                 # on is the default
                self.assertEqual(build(value).returncode, 0)
                self.assertIn("x \u2190 2 * 3 = 6", (root / "out.html").read_text(encoding="utf-8"))
            for value in ("false", "off"):
                self.assertEqual(build(value).returncode, 0)
                self.assertIn("x &lt;- 2 * 3 = 6", (root / "out.html").read_text(encoding="utf-8"))
            bad = build("sideways")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("calc.arrow", bad.stdout + bad.stderr)

    def test_a_constant_assignment_stores_and_prints_as_written(self):
        done = self.convert("::: calc\nM_Ca = 40.078 g/mol\nm = 2 g\nn = m / M_Ca = {ans:3sf} mol\n:::\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(self.flat(done.stdout), "M_Ca = 40.078 g/mol m = 2 g n = m / M_Ca = 0.0499 mol")
        words = self.convert("::: calc\nb = a * 2 = {subs} = {ans}\nA = 4 - 2 mol\na = 3 * 5\nrest = 1 kg\nc <- 2 kg\n"
                             "d = c + 1 = {ans}\n:::\n")
        self.assertEqual(words.stderr, "")
        self.assertIn("b = a * 2 = 15 * 2 = 30", self.flat(words.stdout))                # the line is printed with no second = value
        self.assertIn("A = 4 - 2 mol a = 3 * 5 rest = 1 kg", self.flat(words.stdout))
        self.assertIn("d = c + 1 = 3", self.flat(words.stdout))

    def test_a_left_arrow_assignment_stores_and_is_not_printed_unless_it_has_an_answer(self):
        done = self.convert("Before.\n\n::: calc\nx <- 3 * 2\ny <- x + 1 g\nz = y * 2 = {ans}\nshown <- 4 = {ans}\nw <- z\n:::\n\nAfter.\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(self.flat(done.stdout), "Before. z = y * 2 = 14 shown \u2190 4 = 4 After.")
        only = self.convert("Before.\n\n::: calc\nx <- 3 * 2\ny <- x + 1\n:::\n\nAfter `y`{=}.\n")
        self.assertEqual(only.stderr, "")
        self.assertEqual(self.flat(only.stdout), "Before. After 7.")                       # no empty paragraph is left behind
        html = self.convert("::: calc\nx <- 3 * 2\n:::\n\nAfter.\n", writer="html").stdout
        self.assertNotIn("<p></p>", html)
        self.assertNotIn("<br", self.convert("::: calc\nk = 1 g\nx <- 3 * 2\n:::\n", writer="html").stdout)

    def test_assignment_lines_that_are_prose_or_unclear_are_left_alone(self):
        for line in ("Result = good", "1 mol = 6.022e23 particles", "x = 2*3 + 4*5", "x = 5 = 7", "a == 5", "k = 5 + 3 = {nosubs}",
                     "T = see below 4", "Note: x <- 4 is read"):
            with self.subTest(line=line):
                done = self.convert(f"::: calc\n{line}\n:::\n\nUse `x`{{=}}.\n")
                self.assertIn("is not defined", done.stderr)                           # nothing stored x
                self.assertNotIn("WARN  calc: line", done.stderr)                       # nothing was found unevaluable either
        emphasised = self.convert("::: calc\nx = 2*3 + 4*5\n:::\n", writer="html")
        self.assertEqual(emphasised.stderr, "")
        self.assertIn("2<em>3 + 4</em>5", emphasised.stdout)                             # Pandoc's reading; nothing is guessed
        unit = self.convert("::: calc\nk = 0.5 *mol*\n:::\n\n`k * 2`{=}\n")
        self.assertEqual(unit.stderr, "")
        self.assertIn("1", self.flat(unit.stdout).split()[-1])

    def test_assignment_lines_that_cannot_be_evaluated_warn_and_stay_as_written(self):
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)],
                              input="::: calc\nb <- zz + 1\npi = 3 x\nfine = 2 g\n:::\n", capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PDFMD_LUA_IDS": "1"})
        self.assertEqual(done.stderr.count("calc-line"), 2, done.stderr)
        self.assertIn("'zz' is not defined", done.stderr)
        self.assertIn("'pi' is built in", done.stderr)
        self.assertEqual(self.flat(done.stdout), "b <- zz + 1 pi = 3 x fine = 2 g")

    def test_an_assignment_line_that_redefines_a_name_with_another_value_warns(self):
        env = {**os.environ, "PDFMD_LUA_IDS": "1"}

        def run(text, *meta):
            arguments = [PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)]
            for item in meta:
                arguments += ["-M", item]
            return subprocess.run(arguments, input=text, capture_output=True, text=True, encoding="utf-8", env=env)

        done = run("::: calc\nV = 25.00 mL\nV = 30.00 mL\n:::\n\nUse `V`{=}.\n")
        self.assertEqual(done.stderr.count("calc-redefine"), 2, done.stderr)      # the id prefix and the WARN label
        self.assertIn("WARN  calc-redefine: line `V = 30.00` gives V a new value (30; it was 25 above)", done.stderr)
        self.assertEqual(self.flat(done.stdout), "V = 25.00 mL V = 30.00 mL Use 30.")      # the line still prints as written
        quiet = run("::: calc\nx <- 4\ny <- 5\nx <- 6\n:::\n\n`x + y`{=}\n")
        self.assertIn("line `x <- 6` gives x a new value (6; it was 4 above)", quiet.stderr)
        self.assertEqual(quiet.stderr.count("WARN  calc-redefine"), 1, quiet.stderr)      # y is defined once
        self.assertEqual(self.flat(quiet.stdout), "11")
        self.assertIn("gives k a new value (2; it was 1 above)", run("`k = 1`{=}\n\n::: calc\nk = 2 g\n:::\n").stderr)

    def test_an_assignment_line_that_repeats_a_value_or_overrides_a_constant_is_silent(self):
        env = {**os.environ, "PDFMD_LUA_IDS": "1"}
        same = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)],
                              input="::: calc\nV = 25.00 mL\nV = 25.00 mL\nW = 2 * 3 g\nW = 6.0 g\nZ <- 1\nZ <- 1\n:::\n",
                              capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertNotIn("calc-redefine", same.stderr)                              # the same value is not a redefinition
        constants = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA),
                                    "-M", "pdfmd-calc-constants=M = 1"],
                                   input="::: calc\nM = 5 g\n:::\n\n`M`{=}\n", capture_output=True, text=True,
                                   encoding="utf-8", env=env)
        self.assertNotIn("calc-redefine", constants.stderr)                         # the constants file is a default
        self.assertEqual(self.flat(constants.stdout), "M = 5 g 5")

    def test_calc_redefine_has_an_id_the_build_record_reports_and_mute_accepts(self):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-redefine-"))
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "doc.md").write_text("::: calc\nV = 25.00 mL\nV = 30.00 mL\n:::\n", encoding="utf-8")

        def build(*arguments):
            return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--no-backup", "--to", "html", "-o", "out.html",
                                   *arguments], cwd=directory, capture_output=True, text=True, encoding="utf-8")

        loud = build("--json")
        self.assertEqual(loud.returncode, 0, loud.stdout + loud.stderr)
        self.assertIn("WARN  calc-redefine: line `V = 30.00` gives V a new value", loud.stderr)
        import json
        record = json.loads(loud.stdout)
        self.assertEqual([item["id"] for item in record["warnings"] if item["id"] == "calc-redefine"], ["calc-redefine"], record["warnings"])
        muted = build("--mute", "calc-redefine")
        self.assertEqual(muted.returncode, 0, muted.stdout + muted.stderr)
        self.assertNotIn("calc-redefine", muted.stdout + muted.stderr)

    def test_assignment_lines_in_every_writer(self):
        import zipfile
        source = ("::: calc\nM_Ca = 40.078 g/mol\nh <- 2 * M_Ca\nn = 2 / M_Ca = {ans:3sf} mol\nk = h / 2 = {ans} g\n:::\n\n"
                  "See `h`{=2dp}.\n")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for writer in ("html", "latex", "typst", "docx", "odt"):
                for typeset in ("", "typeset: inline"):
                    with self.subTest(writer=writer, typeset=typeset):
                        (root / "doc.md").write_text(f"---\npdfmd-options:\n  calc: {{{typeset}}}\n---\n\n" + source, encoding="utf-8")
                        output = root / ("out." + writer)
                        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "-t", writer, "-o", output.name, "--no-backup"],
                                              cwd=root, capture_output=True, text=True, encoding="utf-8")
                        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                        if writer in ("docx", "odt"):
                            with zipfile.ZipFile(output) as archive:
                                text = archive.read("word/document.xml" if writer == "docx" else "content.xml").decode("utf-8")
                            text = re.sub(r"<[^>]+>", "", text)
                        else:
                            text = output.read_text(encoding="utf-8")
                        flat = " ".join(text.replace("\\_", "_").split())
                        self.assertIn("40.078", flat)
                        self.assertIn("g/mol", flat)
                        self.assertIn("See 80.16", flat)
                        self.assertEqual(flat.count("40.078 g/mol"), 1)                       # printed once, with no second = value
                        self.assertNotIn("h <-", flat)                                       # the hidden line is gone
                        self.assertNotIn("2 * M_Ca", flat.replace("2 / M_Ca", ""))

    def test_subs_puts_the_values_into_the_expression(self):
        source = ("`C_dil <- 0.002039`{=} `V <- 34.41`{=2dp} `neg <- -0.5`{=}\n\n::: calc\n"
                  "ppm1 = C_dil * V / 100.0 * 40.078 * 1000 = {subs} = {ans:2dp} ppm\n\n"
                  "xbar = (ppm1 + V) / 3 = {subs} = {ans:2dp}\n\n"
                  "sq = neg^2 + neg * 2 = {subs} = {ans}\n\n"
                  "f = sqrt(V) + pi - neg = {subs} = {ans:3dp}\n:::\n")
        done = self.convert(source, "pdfmd-calc-digits=4sf")
        self.assertEqual(done.stderr, "")
        out = done.stdout
        self.assertIn("ppm1 = C_dil * V / 100.0 * 40.078 * 1000 = 0.002039 * 34.41 / 100.0 * 40.078 * 1000 = 28.12 ppm", out)
        self.assertIn("xbar = (ppm1 + V) / 3 = (28.12 + 34.41) / 3 = 20.84", out)           # each name in the digits it was defined with
        self.assertIn("sq = neg^2 + neg * 2 = (-0.5000)^2 + (-0.5000) * 2 = -0.7500", out)     # a negative value gets parentheses
        self.assertIn("f = sqrt(V) + pi - neg = sqrt(34.41) + pi - (-0.5000) = 9.508", out)   # functions and constants stay

    def test_subs_computes_with_the_full_value(self):
        done = self.convert("`a <- 1/3`{=3sf}\n\n::: calc\nb = a * 3 = {subs} = {ans:3sf}\n:::\n")
        self.assertIn("b = a * 3 = 0.333 * 3 = 1.00", done.stdout)                           # 0.333 * 3 is 0.999: the result is 1.00

    def test_the_switch_puts_subs_before_every_ans_that_has_names(self):
        source = ("`C <- 0.5`{=} `V <- 20`{=}\n\n::: calc\nx = C * V = {ans}\n\nx2 = 2 * 3 = {ans}\n\ny = C = {ans:3dp}\n\n"
                  "z = C * V = {ans} {nosubs}\n\nw = C * V = {ans:2dp}, so {ans:0dp}\n:::\n\n"
                  "Span: `q = C * V / 4 = {ans:2dp}`{=}.\n")
        off = self.convert(source).stdout
        self.assertIn("x = C * V = 10", off)
        on = self.convert(source, "pdfmd-calc-subs=true")
        self.assertEqual(on.stderr, "")
        self.assertIn("x = C * V = 0.5 * 20 = 10", on.stdout)
        self.assertIn("x2 = 2 * 3 = 6", on.stdout)                                           # nothing to put in: no second copy
        self.assertIn("y = C = 0.500", on.stdout)                                            # a lone name: it would only repeat the value
        self.assertIn("z = C * V = 10", on.stdout)                                           # {nosubs}
        self.assertNotIn("nosubs", on.stdout)
        self.assertIn("w = C * V = 0.5 * 20 = 10.00, so 10", on.stdout)                      # a repeat has no expression of its own
        self.assertIn("Span: q = C * V / 4 = 0.5 * 20 / 4 = 2.50.", on.stdout)
        forced = self.convert("`C <- 0.5`{=}\n\n::: calc\nx = 2 * 3 = {subs} = {ans}\n\ny = C * 2 = {subs} = {ans} {subs:off}\n:::\n")
        self.assertIn("x = 2 * 3 = 2 * 3 = 6", forced.stdout)                                # {subs} forces the copy
        self.assertIn("y = C * 2 = 0.5 * 2 = 1", forced.stdout)

    def test_a_misplaced_subs_is_kept_with_one_warning(self):
        done = self.convert("`x = 2 * 3 = {subs}`{=}\n")
        self.assertIn("{subs} has to stand in front of an {ans}", done.stderr)
        self.assertEqual(self.flat(done.stdout), "x = 2 * 3 = {subs}")

    def test_a_raw_span_of_another_format_is_left_alone(self):
        out = self.convert("`<b>x</b>`{=html} and `\\textbf{y}`{=latex}\n", writer="html").stdout
        self.assertIn("<b>x</b>", out)

@unittest.skipUnless(PANDOC, "needs Pandoc")
class Switches(unittest.TestCase):
    """--calc / --no-calc, --calc-round, the options that say the same, and which wins."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-switch-"))
        self.addCleanup(shutil.rmtree, self.directory, True)

    def html(self, header: str, *arguments: str, env: dict | None = None) -> str:
        (self.directory / "doc.md").write_text(f"{header}Half: `round(5/2)`{{=}}, sum: `1+2`{{=}}.\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "html", "--no-backup", *arguments],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})
        self.assertTrue((self.directory / "doc.html").exists(), done.stdout + done.stderr)
        return (self.directory / "doc.html").read_text(encoding="utf-8")

    def test_on_by_default_and_the_half_goes_to_even(self):
        self.assertIn("Half: 2, sum: 3.", self.html(""))

    def test_no_calc_leaves_the_span(self):
        out = self.html("", "--no-calc")
        self.assertIn("5/2", out)
        self.assertNotIn("Half: 2", out)

    def test_the_flag_beats_the_document(self):
        off = "---\npdfmd-options:\n  calc: off\n---\n\n"
        self.assertIn("5/2", self.html(off))
        self.assertIn("Half: 2, sum: 3.", self.html(off, "--calc"))
        self.assertIn("5/2", self.html("---\npdfmd-options:\n  calc: on\n---\n\n", "--no-calc"))

    def test_the_variable_reaches_a_worker(self):
        self.assertIn("5/2", self.html("", env={"PDFMD_CALC": "off"}))

    def test_calc_round_in_the_options_the_flag_and_the_variable(self):
        away = "---\npdfmd-options:\n  calc:\n    round: away\n---\n\n"
        self.assertIn("Half: 3, sum: 3.", self.html(away))
        self.assertIn("Half: 2, sum: 3.", self.html(away, "--calc-round", "even"))
        self.assertIn("Half: 3, sum: 3.", self.html("", "--calc-round", "away"))
        self.assertIn("Half: 3, sum: 3.", self.html("", env={"PDFMD_CALC_ROUND": "away"}))

    def test_calc_digits_in_the_options_the_flag_and_the_variable(self):
        def body(header, *arguments, env=None):
            (self.directory / "doc.md").write_text(f"{header}Third: `1/3`{{=}}, volume: `V = 5 - 1 = {{ans}} mL`{{=}}.\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "html", "--no-backup", *arguments],
                                  cwd=self.directory, capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})
            self.assertTrue((self.directory / "doc.html").exists(), done.stdout + done.stderr)
            return (self.directory / "doc.html").read_text(encoding="utf-8")
        self.assertIn("Third: 0.3333333, volume: V = 5 - 1 = 4 mL.", body(""))
        four = "---\npdfmd-options:\n  calc:\n    digits: 4sf\n---\n\n"
        self.assertIn("Third: 0.3333, volume: V = 5 - 1 = 4.000 mL.", body(four))
        self.assertIn("Third: 0.33, volume: V = 5 - 1 = 4.00 mL.", body(four, "--calc-digits", "2dp"))
        self.assertIn("Third: 0.3333333, volume: V = 5 - 1 = 4 mL.", body(four, env={"PDFMD_CALC_DIGITS": "none"}))
        self.assertIn("Third: 0.333, volume: V = 5 - 1 = 4.00 mL.", body("", env={"PDFMD_CALC_DIGITS": "3sf"}))

    def test_calc_subs_in_the_options_the_flag_and_the_variable(self):
        def body(header, *arguments, env=None):
            (self.directory / "doc.md").write_text(header + "`C <- 0.5`{=} `V <- 20`{=}\n\n`x = C * V = {ans}`{=}\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "html", "--no-backup", *arguments],
                                  cwd=self.directory, capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})
            self.assertTrue((self.directory / "doc.html").exists(), done.stdout + done.stderr)
            return (self.directory / "doc.html").read_text(encoding="utf-8")
        self.assertIn("x = C * V = 10", body(""))
        on = "---\npdfmd-options:\n  calc:\n    subs: true\n---\n\n"
        self.assertIn("x = C * V = 0.5 * 20 = 10", body(on))
        self.assertIn("x = C * V = 10", body(on, "--no-calc-subs"))
        self.assertIn("x = C * V = 0.5 * 20 = 10", body("", "--calc-subs"))
        self.assertIn("x = C * V = 0.5 * 20 = 10", body("", env={"PDFMD_CALC_SUBS": "true"}))

    def test_a_calc_div_has_no_indent_unless_asked_otherwise(self):
        source = "::: calc\nx = 2 * 3 = {ans}\n:::\n\n::: {.calc indent=2em}\ny = 2 * 4 = {ans}\n:::\n\n::: {.calc .indent}\nz = 2 * 5 = {ans}\n:::\n"

        def latex(*arguments, header="---\nindent: true\n---\n\n", env=None):
            (self.directory / "doc.md").write_text(header + source, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "latex", "--no-backup", *arguments],
                                  cwd=self.directory, capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})
            self.assertTrue((self.directory / "doc.tex").exists(), done.stdout + done.stderr)
            return (self.directory / "doc.tex").read_text(encoding="utf-8")
        on = latex()
        self.assertIn("\\begingroup\\setlength{\\parindent}{0pt}\n\nx = 2 * 3 = 6", on)       # the default
        self.assertIn("\\setlength{\\parindent}{2em}\n\ny = 2 * 4 = 8", on)                    # an indent= on the div wins
        self.assertIn("\\setlength{\\parindent}{1.5em}\n\nz = 2 * 5 = 10", on)                 # so does .indent
        self.assertEqual(on.count("\\endgroup"), 3)
        off = "---\npdfmd-options:\n  calc:\n    noindent: false\n---\n\n"
        self.assertEqual(latex(header=off).count("\\begingroup"), 2)                                # only the two explicit ones
        self.assertEqual(latex("--no-calc-noindent").count("\\begingroup"), 2)
        self.assertEqual(latex("--calc-noindent", header=off).count("\\begingroup"), 3)
        self.assertEqual(latex(env={"PDFMD_CALC_NOINDENT": "false"}).count("\\begingroup"), 2)
        self.assertEqual(latex("--no-calc").count("\\begingroup"), 2)                                               # no calculator: the explicit divs only

    def test_lines_takes_the_indent_off_calculation_lines_and_leaves_the_prose(self):
        # 3.33.18: `calc: {noindent: lines}`, the default. A paragraph that holds a calculation line gets a group of its own; a
        # paragraph of prose keeps the document's indent; one inside a nested `::: noindent` div follows that div.
        source = ("---\nindent: true\n---\n\n```{=calc}\nm = 4\n```\n\n::: calc\nx = m * 2 = {ans}\n\nProse in the div.\n\n"
                  "::: noindent\nFlush prose.\n:::\n\ny = m / 2 = {ans}\n:::\n")

        def latex(*arguments):
            (self.directory / "doc.md").write_text(source, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "latex", "--no-backup", *arguments],
                                  cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return (self.directory / "doc.tex").read_text(encoding="utf-8")
        group = "\\begingroup\\setlength{\\parindent}{0pt}\n\n"
        lines = latex()
        self.assertIn(group + "x = m * 2 = 8\n\n\\endgroup", lines)
        self.assertIn(group + "y = m / 2 = 2\n\n\\endgroup", lines)
        self.assertIn(group + "Flush prose.\n\n\\endgroup", lines)
        self.assertNotIn(group + "Prose in the div.", lines)
        self.assertIn("\\endgroup\n\nProse in the div.", lines)
        self.assertEqual(lines.count("\\begingroup"), 3)
        self.assertEqual(latex("--calc-noindent", "lines"), lines)
        every = latex("--calc-noindent")                                                      # all: one group around the div
        self.assertEqual(every.count("\\begingroup"), 2)
        self.assertLess(every.find("\\begingroup"), every.find("x = m * 2 = 8"))
        self.assertLess(every.find("Prose in the div."), every.rfind("\\endgroup"))
        self.assertEqual(latex("--no-calc-noindent").count("\\begingroup"), 1)                  # the nested div's only

    def test_a_calc_div_has_room_around_it_and_can_be_centred(self):
        source = "---\ntitle: T\n---\n\nBefore.\n\n::: calc\nx = 2 * 3 = {ans}\n:::\n\nAfter.\n"

        def convert(target, *arguments, env=None, header=""):
            (self.directory / "doc.md").write_text(source.replace("---\ntitle: T\n", "---\ntitle: T\n" + header, 1), encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", target, "--no-backup", "-o", "out." + target,
                                   *arguments], cwd=self.directory, capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, **(env or {})})
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return (self.directory / ("out." + target)).read_text(encoding="utf-8")
        latex = convert("latex")
        self.assertEqual(latex.count("\\par\\addvspace{0.75em}"), 2)                      # the default: above and below
        self.assertLess(latex.find("Before."), latex.find("\\addvspace"))
        self.assertLess(latex.find("x = 2 * 3 = 6"), latex.rfind("\\addvspace"))
        self.assertLess(latex.rfind("\\addvspace"), latex.find("After."))
        self.assertNotIn("\\centering", latex)                                              # left unless asked
        centred = convert("latex", "--calc-align", "center", "--calc-space", "6pt")
        self.assertEqual(centred.count("\\par\\addvspace{6pt}"), 2)
        self.assertLess(centred.find("\\begingroup\\centering"), centred.find("x = 2 * 3 = 6"))
        self.assertLess(centred.find("x = 2 * 3 = 6"), centred.find("\\par\\endgroup"))
        self.assertNotIn("addvspace", convert("latex", "--calc-space", "off"))
        self.assertNotIn("addvspace", convert("latex", header="pdfmd-options:\n  calc:\n    space: 0\n"))
        self.assertIn("addvspace{2mm}", convert("latex", header="pdfmd-options:\n  calc:\n    space: 2mm\n    align: center\n"))
        self.assertIn("\\centering", convert("latex", env={"PDFMD_CALC_ALIGN": "center"}))
        typst = convert("typst", "--calc-align", "center")
        self.assertEqual(typst.count("#v(0.75em, weak: true)"), 2)
        self.assertLess(typst.find("#align(center)["), re.search(r"x \\?= 2", typst).start())      # (Pandoc 3.1 writes Typst's = as \\=)
        html = convert("html", "--calc-align", "center")
        self.assertIn('style="padding-top: 0.75em; padding-bottom: 0.75em; text-align: center;"', html)
        self.assertNotIn("padding", convert("html", "--calc-space", "off"))

    def test_typeset_prints_a_calculation_as_maths_where_the_writer_has_maths(self):
        source = ("---\ntitle: T\n---\n\n```{=calc}\nc_s = 28.07\nV_el = 75\nA260_s = 0.561\nk_DNA = 50\nrho = 1.2\n```\n\n"
                  "::: calc\nTotal DNA: m = c_s * V_el = {subs} = {ans:2dp} ng/mL\n:::\n\n"
                  "::: calc\nCheck: c_check = A260_s * k_DNA = {ans} ng\n:::\n\n"
                  "Inline `x = rho * 2 = {ans}`{=} here, `r = sqrt(rho)^2 / 3e-5 = {ans:3sf}`{=}. Plain `c_s`{=}.\n\n"
                  "```{=calc}\nRate: v = |c_s - V_el| = {ans}%\n```\n")

        def convert(target, *arguments, env=None, header=None):
            text = source if header is None else source.replace("---\ntitle: T\n", "---\ntitle: T\n" + header, 1)
            (self.directory / "doc.md").write_text(text, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", target, "--no-backup", "-o", "out." + target,
                                   # --no-auto font: no font is chosen, so a machine without pdfmd's default one says no WARN
                                   "--no-auto", "font", *arguments], cwd=self.directory, capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, **(env or {})})
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertNotIn("WARN  calc", done.stdout + done.stderr)
            return (self.directory / ("out." + target)).read_text(encoding="utf-8")
        off = convert("latex")
        self.assertIn("Total DNA: m = c\\_s * V\\_el = 28.07 * 75 = 2105.25 ng/mL", off)         # off is the text, as before
        self.assertNotIn("\\mathrm{el}", off)
        on = convert("latex", "--calc-typeset")
        flat = " ".join(on.split())                                                                    # Pandoc wraps its lines
        self.assertIn("Total DNA: \\(m\\) \\(= c_{s}\\cdot V_{\\mathrm{el}}\\) \\(= 28.07\\cdot 75\\) \\(= 2105.25\\)~ng/mL", flat)
        self.assertIn("Check: \\(c_{\\mathrm{check}}\\) \\(= A_{260,s}\\cdot k_{\\mathrm{DNA}}\\) \\(= 28.05\\)~ng", flat)
        self.assertIn("\\(x\\) \\(= \\rho\\cdot 2\\) \\(= 2.4\\)", flat)                           # a span, a Greek name
        self.assertIn("\\sqrt{\\rho}", flat)
        self.assertIn("{3\\times 10^{-5}}", flat)                                                   # e-notation
        self.assertIn("\\(= \\lvert c_{s}-V_{\\mathrm{el}}\\rvert \\) \\(= 46.93\\)\\%", flat)   # bars, and a % after the value stays text
        self.assertIn("Plain 28.07.", flat)                                                            # a value alone is not maths
        self.assertEqual(convert("latex", header="pdfmd-options:\n  calc:\n    typeset: true\n"), on)
        self.assertEqual(convert("latex", env={"PDFMD_CALC_TYPESET": "true"}), on)
        self.assertEqual(convert("latex", "--calc-typeset", "--no-calc-typeset"), off)
        self.assertEqual(convert("latex", "--no-calc-typeset", header="pdfmd-options:\n  calc:\n    typeset: true\n"), off)
        self.assertIn("V_(upright(e l))", convert("typst", "--calc-typeset"))
        self.assertIn("<math", convert("html", "--calc-typeset"))
        for target in ("markdown", "gfm", "plain"):                                                 # no maths there: the text stays
            with self.subTest(target=target):
                self.assertEqual(convert(target, "--calc-typeset"), convert(target))

    def test_typeset_display_makes_each_line_a_centred_formula_with_its_text_inside(self):
        source = ("---\ntitle: T\n---\n\n```{=calc}\nc_s = 28.07\nV_el = 75\n```\n\n"
                  "::: calc\nTotal DNA: m = c_s * V_el = {ans:2dp} ng/$\\mu$L\n:::\n\n"
                  "Inline `x = c_s * 2 = {ans} ng`{=} stays inline.\n\n"
                  "```{=calc}\nRate: v = |c_s - V_el| = {ans}% of 50 & more_x\n```\n")

        def convert(target, *arguments, env=None, header=""):
            (self.directory / "doc.md").write_text(source.replace("---\ntitle: T\n", "---\ntitle: T\n" + header, 1), encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", target, "--no-backup", "-o", "out." + target,
                                   # --no-auto font: no font is chosen, so a machine without pdfmd's default one says no WARN
                                   "--no-auto", "font", *arguments], cwd=self.directory, capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, **(env or {})})
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertNotIn("WARN  calc", done.stdout + done.stderr)
            return (self.directory / ("out." + target)).read_text(encoding="utf-8")
        display = convert("latex", "--calc-typeset", "display")
        flat = " ".join(display.split())
        self.assertIn("\\[\\text{Total DNA: } m = c_{s}\\cdot V_{\\mathrm{el}} = 2105.25 \\text{ ng/} \\mu \\text{L}\\]", flat)
        self.assertIn("\\[\\text{Rate: } v = \\lvert c_{s}-V_{\\mathrm{el}}\\rvert = 46.93 \\text{\\% of 50 \\& more\\_x}\\]", flat)
        self.assertIn("Inline \\(x\\) \\(= c_{s}\\cdot 2\\) \\(= 56.14\\)~ng stays inline.", flat)        # a span stays inline
        self.assertNotEqual(display, convert("latex", "--calc-typeset"))
        self.assertEqual(convert("latex", header="pdfmd-options:\n  calc:\n    typeset: display\n"), display)
        self.assertEqual(convert("latex", env={"PDFMD_CALC_TYPESET": "display"}), display)
        self.assertEqual(convert("latex", "--calc-typeset", "display", "--no-calc-typeset"), convert("latex"))
        self.assertEqual(convert("latex", "--calc-typeset", "inline"), convert("latex", "--calc-typeset"))
        self.assertIn('upright("Total DNA: ")', convert("typst", "--calc-typeset", "display"))
        self.assertRegex(convert("html", "--calc-typeset", "display"), r'<math\b[^>]*\bdisplay="block"')
        for target in ("markdown", "plain"):
            with self.subTest(target=target):
                self.assertEqual(convert(target, "--calc-typeset", "display"), convert(target))

    def test_typeset_pieces_can_be_set_upright_or_italic(self):
        source = ("---\ntitle: T\n---\n\n```{=calc}\nc_s = 28.07\nV_el = 75\nk_DNA = 50\n```\n\n"
                  "::: calc\nm = c_s * V_el * k_DNA = {ans:2dp}\n:::\n")

        def convert(*arguments, env=None, header=""):
            (self.directory / "doc.md").write_text(source.replace("---\ntitle: T\n", "---\ntitle: T\n" + header, 1), encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "latex", "--no-backup", "-o", "out.tex",
                                   "--calc-typeset", "display", *arguments], cwd=self.directory, capture_output=True, text=True,
                                  encoding="utf-8", env={**os.environ, **(env or {})})
            return done, " ".join((self.directory / "out.tex").read_text(encoding="utf-8").split()) if done.returncode == 0 else ""
        done, plain = convert()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("c_{s}\\cdot V_{\\mathrm{el}}\\cdot k_{\\mathrm{DNA}}", plain)           # the default: one letter italic, a word upright
        done, styled = convert("--calc-typeset-upright", "s,V", "--calc-typeset-italic", "el, DNA")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("c_{\\mathrm{s}}\\cdot \\mathrm{V}_{\\mathit{el}}\\cdot k_{\\mathit{DNA}}", styled)
        self.assertEqual(convert(header="pdfmd-options:\n  calc:\n    typeset-upright: [s, V]\n    typeset-italic: el DNA\n")[1], styled)
        self.assertEqual(convert(env={"PDFMD_CALC_TYPESET_UPRIGHT": "s,V", "PDFMD_CALC_TYPESET_ITALIC": "el,DNA"})[1], styled)
        for arguments, word in ((("--calc-typeset-upright", "V_el"), "not a piece"), (("--calc-typeset-italic", "A260"), "not a piece"),
                                (("--calc-typeset-upright", "V", "--calc-typeset-italic", "V"), "both list V")):
            with self.subTest(arguments=arguments):
                done, _ = convert(*arguments)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(word, done.stdout + done.stderr)

    def test_a_marker_in_the_text_sets_pieces_upright_or_italic_for_that_line(self):
        source = ("---\ntitle: T\n---\n\n```{=calc}\nc_s = 28.07\nV_el = 75\nk_DNA = 50\n```\n\n"
                  "::: calc\nMid: m = c_s {upright:s} * V_el = {ans:2dp} ng\n"
                  "End: m = c_s * V_el * k_DNA = {ans:2dp} ng {italic:el,DNA} {upright:V}\n"
                  "Plain: m = c_s * V_el = {ans:2dp} ng\n:::\n\n"
                  "```{=calc}\nFenced: m = c_s * V_el {upright:V} = {ans}\n```\n")

        def convert(*arguments, text=source):
            (self.directory / "doc.md").write_text(text, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "latex", "--no-backup", "-o", "out.tex",
                                   # --no-auto font: no font is chosen, so a machine without pdfmd's default one says no WARN
                                   "--no-auto", "font", *arguments], cwd=self.directory, capture_output=True, text=True,
                                  encoding="utf-8")
            return done, " ".join((self.directory / "out.tex").read_text(encoding="utf-8").split()) if done.returncode == 0 else ""
        done, display = convert("--calc-typeset", "display", "--calc-typeset-upright", "k")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("WARN  calc", done.stdout + done.stderr)
        self.assertIn("\\text{Mid: } m = c_{\\mathrm{s}}\\cdot V_{\\mathrm{el}} = 2105.25", display)             # one piece, in its own line only
        self.assertIn("\\text{End: } m = c_{s}\\cdot \\mathrm{V}_{\\mathit{el}}\\cdot \\mathrm{k}_{\\mathit{DNA}} = 105262.50 \\text{ ng}\\]", display)           # k upright from the list, el and DNA italic from the line
        self.assertIn("\\text{Plain: } m = c_{s}\\cdot V_{\\mathrm{el}} = 2105.25", display)
        self.assertIn("\\text{Fenced: } m = c_{s}\\cdot \\mathrm{V}_{\\mathrm{el}} = 2105.25", display)
        self.assertNotIn("{upright", display)
        inline = convert("--calc-typeset")[1]
        self.assertIn("\\(= c_{s}\\cdot \\mathrm{V}_{\\mathit{el}}\\cdot k_{\\mathit{DNA}}\\)", inline)
        off = convert()[1]                                    # typeset off: the markers are still taken out, with their space
        self.assertNotIn("upright", off)
        self.assertNotIn("italic", off)
        self.assertIn("Mid: m = c\\_s * V\\_el = 2105.25 ng End: m = c\\_s * V\\_el * k\\_DNA = 105262.50 ng Plain:", off)
        for marker, word in (("{upright:V_el}", "letters"), ("{italic:s,V}{upright:V}", "both"), ("{upright:}", "letters")):
            with self.subTest(marker=marker):
                done, _ = convert("--calc-typeset", text=source.replace("{upright:V}", marker, 1))
                self.assertIn(word, done.stdout + done.stderr)
                self.assertIn("WARN", done.stdout + done.stderr)

    def test_a_style_for_a_greek_piece_warns_that_greek_names_keep_their_style(self):
        source = ("---\ntitle: T\n---\n\n```{=calc}\nalpha_s = 2\nV_el = 75\n```\n\n"
                  "::: calc\nm = alpha_s * V_el = {ans:2dp} ng {upright: alpha, V}\n:::\n")

        def convert(*arguments, text=source, writer="latex"):
            (self.directory / "doc.md").write_text(text, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", writer, "--no-backup", "-o", "out.tex",
                                   "--no-auto", "font", *arguments], cwd=self.directory, capture_output=True, text=True,
                                  encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return done, " ".join((self.directory / "out.tex").read_text(encoding="utf-8").split())
        done, marked = convert("--calc-typeset", "display")
        text = done.stdout + done.stderr
        self.assertEqual(text.count("calc-greek-style"), 1, text)
        self.assertIn("WARN  calc-greek-style: `{upright: alpha, V}` names a Greek piece (alpha); Greek names keep the writer's "
                      "default style", text)
        self.assertIn("\\alpha_{", marked)                                  # the Greek name is still drawn, in the writer's style
        self.assertNotIn("\\mathrm{\\alpha}", marked)
        self.assertIn("\\mathrm{V}", marked)                                # the non-Greek piece of the same marker is applied
        done, _ = convert("--calc-typeset", "--calc-typeset-italic", "Omega,el", "--calc-typeset-upright", "alpha,beta",
                          text=source.replace(" {upright: alpha, V}", ""))
        text = done.stdout + done.stderr
        self.assertIn("WARN  calc-greek-style: `calc: {typeset-upright}` names Greek pieces (alpha, beta);", text)
        self.assertIn("WARN  calc-greek-style: `calc: {typeset-italic}` names a Greek piece (Omega);", text)
        self.assertEqual(text.count("calc-greek-style"), 2, text)
        header = "---\ntitle: T\npdfmd-options:\n  calc:\n    typeset: true\n    typeset-upright: [alpha]\n---\n\n"
        done, _ = convert(text=source.replace("---\ntitle: T\n---\n\n", header).replace(" {upright: alpha, V}", ""))
        self.assertIn("`calc: {typeset-upright}` names a Greek piece (alpha)", done.stdout + done.stderr)
        for quiet, why in ((convert("--calc-typeset", text=source.replace("alpha", "a"))[0], "no Greek piece"),
                           (convert(text=source)[0], "typeset off: the style changes nothing for any piece"),
                           (convert("--calc-typeset", "--mute", "calc-greek-style")[0], "muted")):
            self.assertNotIn("calc-greek-style", quiet.stdout + quiet.stderr, why)

    def test_style_markers_after_formatted_units_keep_the_units_and_register_the_value(self):
        def build(line, writer, *options):
            source = self.directory / "doc.md"
            source.write_text(f"::: calc\n{line}\n:::\n\nLater: `V`{{=}}.\n", encoding="utf-8")
            output = self.directory / ("out.tex" if writer == "latex" else "out.html")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(source),
                                   "--from", "markdown", "--to", writer, "-o", str(output), "--no-auto", "font",
                                   "--no-stamp", *options], cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return output.read_text(encoding="utf-8"), done.stderr

        for unit, writer, options in ((r"$\mathrm{mL}$", "latex", ("--calc-typeset", "display")),
                                      ("*mL*", "latex", ("--calc-typeset",)),
                                      ("*mL*", "html", ("--no-calc-typeset",))):
            with self.subTest(unit=unit, writer=writer, options=options):
                expected, _ = build(f"V = 2 = {{ans}}{{upright: V}} {unit}", writer, *options)
                output, stderr = build(f"V = 2 = {{ans}} {unit} {{upright: V}}", writer, *options)
                self.assertNotIn("WARN  calc", stderr)
                self.assertIn("Later: 2.", output)
                self.assertEqual(output, expected)

        output, _ = build("V = 2 = {ans} *mL* {upright: V}", "html", "--no-calc")
        self.assertIn("{ans}", output)
        self.assertIn("{upright: V}", output)

    def test_calc_style_lists_accept_unicode_space_around_pieces(self):
        def build(spaces):
            marker = "{upright:" + spaces + "V" + spaces + "," + spaces + "s" + spaces + "}"
            source = self.directory / "doc.md"
            source.write_text(f"```{{=calc}}\nV_s = 2 = {{ans}} {marker}\n```\n\n"
                              f"::: calc\nM = V_s + 1 = {{ans}} {marker}\n:::\n\n"
                              f"Later: `M + V_s = {{ans}} {marker}`{{=}}.\n", encoding="utf-8")
            output = self.directory / "out.tex"
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(source),
                                   "--from", "markdown", "--to", "latex", "-o", str(output),
                                   "--calc-typeset", "--no-auto", "font", "--no-stamp"],
                                  cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return output.read_text(encoding="utf-8")

        expected = build(" ")
        self.assertIn(r"\mathrm{V}_{\mathrm{s}}", expected)
        for spacing in ("\N{NARROW NO-BREAK SPACE}", "\N{NO-BREAK SPACE}", "\N{THIN SPACE}\N{EM SPACE}"):
            with self.subTest(spacing=spacing):
                self.assertEqual(build(spacing), expected)

    def test_a_bad_typeset_value_is_an_error(self):
        (self.directory / "doc.md").write_text("---\ntitle: T\npdfmd-options:\n  calc:\n    typeset: maybe\n---\n\n::: calc\nx = 2 * 3 = {ans}\n:::\n",
                                               encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "latex", "--no-backup"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("calc.typeset", done.stdout + done.stderr)
        self.assertIn("display", done.stdout + done.stderr)

    def test_a_bad_space_or_align_is_an_error_and_the_other_writers_get_nothing(self):
        (self.directory / "doc.md").write_text("---\ntitle: T\n---\n\n::: calc\nx = 2 * 3 = {ans}\n:::\n", encoding="utf-8")
        for arguments in (("--calc-space", "big"), ("--calc-space", "3"), ("--calc-space", "2furlongs")):
            with self.subTest(arguments=arguments):
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "latex", "--no-backup", *arguments],
                                      cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("calc.space must be a length", done.stdout + done.stderr)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "gfm", "--no-backup", "-o", "out.md"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (self.directory / "out.md").read_text(encoding="utf-8")
        self.assertNotIn("addvspace", text)
        self.assertNotIn("padding", text)

    def test_the_other_writers_get_no_indent_attribute_and_no_note(self):
        (self.directory / "doc.md").write_text("---\ntitle: T\n---\n\n::: calc\nx = 2 * 3 = {ans}\n:::\n", encoding="utf-8")
        for target, suffix in (("gfm", "md"), ("docx", "docx"), ("html", "html")):
            with self.subTest(target=target):
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", target, "--no-backup", "-o", f"out.{suffix}"],
                                      cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
                self.assertTrue((self.directory / f"out.{suffix}").exists(), done.stdout + done.stderr)
                self.assertNotIn("indent", done.stdout + done.stderr)
                if suffix == "md":
                    self.assertEqual((self.directory / "out.md").read_text(encoding="utf-8").split("\n\n", 1)[1].strip(), "x = 2 \\* 3 = 6")
                if suffix == "html":
                    self.assertIn("text-indent: 0pt", (self.directory / "out.html").read_text(encoding="utf-8"))

    def test_a_wrong_calc_digits_is_refused(self):
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--calc-digits", "four", "doc.md"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("4sf", done.stderr)
        (self.directory / "bad.md").write_text("---\npdfmd-options:\n  calc:\n    digits: lots\n---\n\n`1+1`{=}\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "bad.md", "--to", "html", "--no-backup"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("calc.digits must be like 4sf", done.stdout + done.stderr)

    def test_a_wrong_calc_round_is_refused(self):
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--calc-round", "up", "doc.md"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("even", done.stderr)
        (self.directory / "bad.md").write_text("---\npdfmd-options:\n  calc:\n    round: up\n---\n\n`1+1`{=}\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "bad.md", "--to", "html", "--no-backup"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("calc.round must be even or away", done.stdout + done.stderr)


def words(pdf: Path) -> str:
    return " ".join(subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split())


# Reference values: qt(0.975, df) from R 4.6.1 (the first block, as printed to 12 figures), the rest from SciPy.
R_QT = (("1", "12.7062047362"), ("2", "4.30265272975"), ("3", "3.18244630528"), ("6", "2.44691185114"), ("8", "2.3060041352"),
        ("9", "2.2621571628"), ("10", "2.22813885199"), ("13", "2.16036865646"), ("16", "2.11990529922"),
        ("18", "2.10092204024"), ("93", "1.98580181435"), ("96", "1.98498431152"), ("13.947016149", "2.14555134732"),
        ("Inf", "1.95996398454"))
DISTRIBUTION_ROWS = (
    ("qnorm", "0.001", "-3.09023230617"),
    ("qnorm", "0.025", "-1.95996398454"),
    ("qnorm", "0.05", "-1.64485362695"),
    ("qnorm", "0.3", "-0.524400512708"),
    ("qnorm", "0.5", "0"),
    ("qnorm", "0.9", "1.28155156554"),
    ("qnorm", "0.975", "1.95996398454"),
    ("qnorm", "0.995", "2.57582930355"),
    ("qnorm", "0.999999", "4.75342430882"),
    ("pnorm", "-8", "6.22096057427e-16"),
    ("pnorm", "-3", "0.00134989803163"),
    ("pnorm", "-1.96", "0.0249978951482"),
    ("pnorm", "-0.5", "0.308537538726"),
    ("pnorm", "0", "0.5"),
    ("pnorm", "0.5", "0.691462461274"),
    ("pnorm", "1", "0.841344746069"),
    ("pnorm", "1.96", "0.975002104852"),
    ("pnorm", "3", "0.998650101968"),
    ("pnorm", "6", "0.999999999013"),
    ("qt", "0.025, 0.5", "-164.55767348"),
    ("qt", "0.2, 0.5", "-2.51271795367"),
    ("qt", "0.975, 0.5", "164.55767348"),
    ("qt", "0.025, 1", "-12.7062047362"),
    ("qt", "0.2, 1", "-1.37638192047"),
    ("qt", "0.975, 1", "12.7062047362"),
    ("qt", "0.025, 2", "-4.30265272975"),
    ("qt", "0.2, 2", "-1.06066017178"),
    ("qt", "0.975, 2", "4.30265272975"),
    ("qt", "0.025, 2.5", "-3.574654842"),
    ("qt", "0.2, 2.5", "-1.01016387472"),
    ("qt", "0.975, 2.5", "3.574654842"),
    ("qt", "0.025, 3", "-3.18244630528"),
    ("qt", "0.2, 3", "-0.978472312363"),
    ("qt", "0.975, 3", "3.18244630528"),
    ("qt", "0.025, 4", "-2.7764451052"),
    ("qt", "0.2, 4", "-0.940964577235"),
    ("qt", "0.975, 4", "2.7764451052"),
    ("qt", "0.025, 5", "-2.57058183564"),
    ("qt", "0.2, 5", "-0.919543780241"),
    ("qt", "0.975, 5", "2.57058183564"),
    ("qt", "0.025, 7", "-2.36462425159"),
    ("qt", "0.2, 7", "-0.896029644314"),
    ("qt", "0.975, 7", "2.36462425159"),
    ("qt", "0.025, 13", "-2.16036865646"),
    ("qt", "0.2, 13", "-0.870151533968"),
    ("qt", "0.975, 13", "2.16036865646"),
    ("qt", "0.025, 30", "-2.0422724563"),
    ("qt", "0.2, 30", "-0.853767261471"),
    ("qt", "0.975, 30", "2.0422724563"),
    ("qt", "0.025, 93", "-1.98580181435"),
    ("qt", "0.2, 93", "-0.845503281805"),
    ("qt", "0.975, 93", "1.98580181435"),
    ("qt", "0.025, 500", "-1.96471983747"),
    ("qt", "0.2, 500", "-0.842340706154"),
    ("qt", "0.975, 500", "1.96471983747"),
    ("qt", "0.025, 1000", "-1.96233908083"),
    ("qt", "0.2, 1000", "-0.841980822162"),
    ("qt", "0.975, 1000", "1.96233908083"),
    ("qt", "0.025, 1001", "-1.96233670528"),
    ("qt", "0.2, 1001", "-0.841980462786"),
    ("qt", "0.975, 1001", "1.96233670528"),
    ("qt", "0.025, 5000", "-1.96043855171"),
    ("qt", "0.2, 5000", "-0.841693127664"),
    ("qt", "0.975, 5000", "1.96043855171"),
    ("qt", "0.025, 1e+06", "-1.95996635681"),
    ("qt", "0.2, 1e+06", "-0.841621593014"),
    ("qt", "0.975, 1e+06", "1.95996635681"),
    ("qt", "0.025, 1e+08", "-1.95996400826"),
    ("qt", "0.2, 1e+08", "-0.841621237167"),
    ("qt", "0.975, 1e+08", "1.95996400826"),
    ("pt", "-3, 1", "0.10241638235"),
    ("pt", "-0.5, 1", "0.35241638235"),
    ("pt", "0.7, 1", "0.694400112214"),
    ("pt", "2.101, 1", "0.858595786365"),
    ("pt", "6, 1", "0.947431543289"),
    ("pt", "-3, 2.5", "0.0362880477745"),
    ("pt", "-0.5, 2.5", "0.328848959935"),
    ("pt", "0.7, 2.5", "0.728297528405"),
    ("pt", "2.101, 2.5", "0.927809809471"),
    ("pt", "6, 2.5", "0.992359135057"),
    ("pt", "-3, 8", "0.00853584061689"),
    ("pt", "-0.5, 8", "0.315268037778"),
    ("pt", "0.7, 8", "0.748114473991"),
    ("pt", "2.101, 8", "0.96558481435"),
    ("pt", "6, 8", "0.999838303389"),
    ("pt", "-3, 18", "0.00384270607016"),
    ("pt", "-0.5, 18", "0.311566228648"),
    ("pt", "0.7, 18", "0.753561964569"),
    ("pt", "2.101, 18", "0.975003818561"),
    ("pt", "6, 18", "0.999994365014"),
    ("pt", "-3, 100", "0.00170395767166"),
    ("pt", "-0.5, 100", "0.309086782915"),
    ("pt", "0.7, 100", "0.757223696773"),
    ("pt", "2.101, 100", "0.980922340486"),
    ("pt", "6, 100", "0.999999984138"),
    ("pt", "-3, 1000", "0.00138335452212"),
    ("pt", "-0.5, 1000", "0.308592540417"),
    ("pt", "0.7, 1000", "0.757954943004"),
    ("pt", "2.101, 1000", "0.982054605912"),
    ("pt", "6, 1000", "0.999999998622"),
    ("pt", "-3, 100000", "0.00135023044203"),
    ("pt", "-0.5, 100000", "0.308538088827"),
    ("pt", "0.7, 100000", "0.758035533576"),
    ("pt", "2.101, 100000", "0.982178268681"),
    ("pt", "6, 100000", "0.99999999901"),
)


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Distributions(unittest.TestCase):
    """qnorm, pnorm, qt and pt (3.30.10): no library, checked against R and SciPy."""

    def values(self, expressions: list[str]) -> list[float]:
        text = " | ".join(f"`{expression}`{{=12sf}}" for expression in expressions)
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)], input=text,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.stderr, "")
        return [float(part) for part in done.stdout.split("|")]

    def test_qt_against_r(self):
        got = self.values([f"qt(0.975, {df})" for df, _ in R_QT])
        for (df, want), value in zip(R_QT, got):
            with self.subTest(df=df):
                self.assertAlmostEqual(value / float(want), 1.0, delta=2e-11)

    def test_the_reference_table(self):
        got = self.values([f"{name}({arguments})" for name, arguments, _ in DISTRIBUTION_ROWS])
        for (name, arguments, want), value in zip(DISTRIBUTION_ROWS, got):
            with self.subTest(call=f"{name}({arguments})"):
                reference = float(want)
                loose = name == "pt" and float(arguments.split(",")[1]) > 1e4
                self.assertLessEqual(abs(value - reference), (2e-9 if loose else 3e-11) * max(abs(reference), 1e-12))

    def test_inf_and_the_symmetry(self):
        a, b, c, d = self.values(["qt(0.975, Inf)", "qnorm(0.975)", "qt(0.025, 18) + qt(0.975, 18)", "pt(0, 5)"])
        self.assertEqual(a, b)
        self.assertLess(abs(c), 1e-12)
        self.assertEqual(d, 0.5)

    def test_a_degree_of_freedom_from_a_name_and_a_table_value(self):
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)],
                              input="`df_w = 13.947016149`{=} t = `qt(0.975, df_w) = {ans:4sf}`{=}, `qt(0.975, 18)`{=4sf}\n",
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.stderr, "")
        self.assertIn("t = qt(0.975, df_w) = 2.146, 2.101", done.stdout)

    def test_a_value_outside_the_domain_keeps_the_text_and_warns_once(self):
        for expression, reason in (("qt(1.5, 3)", "probability between 0 and 1"), ("qt(0, 3)", "probability between 0 and 1"),
                                   ("qt(0.9, 0)", "degrees of freedom above 0"), ("qnorm(1)", "probability between 0 and 1"),
                                   ("pt(1, -2)", "degrees of freedom above 0"), ("qt(0.9)", "qt takes 2 arguments")):
            with self.subTest(expression=expression):
                done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--lua-filter", str(CALC_LUA)],
                                      input=f"`{expression}`{{=}}\n", capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.stderr.count("WARN"), 1, done.stderr)
                self.assertIn(reason, done.stderr)
                self.assertIn(expression, done.stdout)

    def test_the_new_names_are_built_in(self):
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--lua-filter", str(CALC_LUA)], input="`pt = 3`{=}\n",
                              capture_output=True, text=True, encoding="utf-8")
        self.assertIn("'pt' is built in", done.stderr)


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Blocks(unittest.TestCase):
    """Statement blocks (3.30.11): ```{=calc}, ```{=} (read again from the source), `::: {.calc .hide}`, `code`{=calc}, the constants file."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-blocks-"))
        self.addCleanup(shutil.rmtree, self.directory, True)

    def convert(self, text: str, *meta: str, name: str | None = "doc.md") -> subprocess.CompletedProcess:
        arguments = [PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)]
        for item in meta:
            arguments += ["-M", item]
        if name is None:
            return subprocess.run(arguments, input=text, capture_output=True, text=True, encoding="utf-8")
        (self.directory / name).write_text(text, encoding="utf-8")
        return subprocess.run(arguments + [name], cwd=self.directory, capture_output=True, text=True, encoding="utf-8")

    def test_the_calc_raw_block_stores_silently_and_prints_the_lines_with_an_ans(self):
        done = self.convert("```{=calc}\n# the constants\nt1 = 12.7\n\nt2 <- 4.3\nk = t1 * 2 = {ans:3sf}\n```\n\nSo `t1 + t2`{=}.\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.split(), "k = t1 * 2 = 25.4 So 17.".split())

    def test_statement_fences_without_front_matter_through_every_writer(self):
        for spelling in ("=calc", "="):
            (self.directory / "bare.md").write_text(
                "# Bare\n\n```{" + spelling + "}\nz = 5\nw = z + 1 = {ans}\n```\n\nResult: `w`{=}.\n",
                encoding="utf-8")
            for writer in ("html", "latex", "docx", "odt", "typst", "gfm", "plain"):
                with self.subTest(spelling=spelling, writer=writer):
                    target = self.directory / ("out." + writer)
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts/pdfmd"), "bare.md", "--to", writer,
                         "--no-backup", "-o", str(target)], cwd=self.directory,
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertNotIn("WARN  calc", done.stdout + done.stderr)
                    if writer in ("docx", "odt"):
                        read = subprocess.run([PANDOC, str(target), "-t", "plain"],
                                              capture_output=True, text=True, encoding="utf-8", check=True)
                        text = read.stdout
                    else:
                        text = target.read_text(encoding="utf-8")
                    self.assertIn("Result: 6.", text)
                    self.assertNotIn("z = 5", text)
                    self.assertIn("w = z + 1 = 6", text.replace("\\=", "="))

    def test_a_fence_with_an_empty_format_is_the_same_block(self):
        done = self.convert("```{=}\nt1 = 12.7\nt2 = 4.3\nk = t1 * 2 = {ans:3sf}\n```\n\nSo `t1 + t2`{=}.\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.split(), "k = t1 * 2 = 25.4 So 17.".split())

    def test_several_empty_format_fences_and_one_shown_in_a_longer_fence(self):
        text = ("````\n```{=}\nnot = 1\n```\n````\n\n```{=}\na = 2\n```\n\ntext\n\n```{=}\nb = a * 3\n```\n\n`a`{=}, `b`{=}\n")
        done = self.convert(text)
        self.assertEqual(done.stderr, "")
        self.assertIn("2, 6", done.stdout)
        self.assertIn("not = 1", done.stdout)                                    # the documented fence stays as shown

    def test_an_empty_format_fence_from_standard_input_warns_and_stays(self):
        done = self.convert("```{=}\na = 2\n```\n", name=None)
        self.assertIn("write ```{=calc}", done.stderr)
        self.assertIn("a = 2", done.stdout)

    def test_the_inline_raw_spelling(self):
        done = self.convert("`a = 2`{=calc}`a * 3`{=calc} and `a * 4`{=calc}.\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.strip(), "6 and 8.")

    def test_a_hidden_div_defines_and_prints_nothing(self):
        text = ("Before.\n\n::: {.calc .hide}\nc1 = 10\nc2 <- c1 / 4\n\n# note\nc3 = c2 * 2 = {ans}\n:::\n\n"
                "After: `c1`{=}, `c2`{=}, `c3`{=}.\n")
        done = self.convert(text)
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.split(), "Before. After: 10, 2.5, 5.".split())
        self.assertEqual(self.convert(text.replace(".calc .hide", ".calc .hidden")).stdout, done.stdout)

    def test_a_failing_line_warns_and_the_rest_goes_on(self):
        done = self.convert("```{=calc}\nbad = 1 / 0\ngood = 2 + 2\n```\n\n`good`{=}\n")
        self.assertEqual(done.stderr.count("WARN"), 1)
        self.assertIn("bad = 1 / 0", done.stdout)
        self.assertIn("4", done.stdout)
        hidden = self.convert("::: {.calc .hide}\nbad = 1 / 0\ngood = 2 + 2\n:::\n\n`good`{=}\n")
        self.assertEqual(hidden.stderr.count("WARN"), 1)
        self.assertEqual(hidden.stdout.strip(), "4")

    def test_fourteen_constants_in_one_block(self):
        lines = "\n".join(f"t{n} = {n}.5" for n in range(1, 15))
        done = self.convert(f"```{{=calc}}\n{lines}\n```\n\n`t14`{{=4sf}} and `t1 + t2`{{=}}\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.strip(), "14.50 and 4")

    def test_a_hash_starts_a_comment_at_the_end_of_a_line_too(self):
        done = self.convert("```{=calc}\n# a whole line\nM_Mg <- 24.305 # g/mol\nn = 2   #   moles #  more\n   # indented\n```\n\n`M_Mg * n`{=4sf}\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.strip(), "48.61")

    def test_constants_from_a_metadata_string(self):
        done = self.convert("`t18`{=4sf}, `x = t18 * 2 = {ans:3sf}`{=}\n", "pdfmd-calc-constants=t18 = 2.100922\nunused = 1")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.strip(), "2.101, x = t18 * 2 = 4.20")

    def test_detection(self):
        for text in ("```{=calc}\nx = 1\n```", "~~~{=}\nx = 1\n~~~", "  ````{=}\n", "`x = 1`{=calc}", "::: {.calc .hide}\n"):
            with self.subTest(text=text):
                self.assertTrue(pdfmd.CALC_SPAN_RE.search(text))
        for text in ("```{=latex}\nx\n```", "```{.calc}\nx = 1\n```", "```{=html}\n"):
            with self.subTest(text=text):
                self.assertFalse(pdfmd.CALC_SPAN_RE.search(text))

    def build(self, name: str, *arguments: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), name, "--to", "gfm", "--no-backup", "-o", "out.md", *arguments],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})

    def test_the_constants_file_in_the_options_the_flag_and_the_variable(self):
        (self.directory / "k.csv").write_text("name,value,digits,note\nt18,2.100922,4sf,\"R qt(0.975, 18)\"\n# a comment\nstock,0.1\n",
                                              encoding="utf-8")
        body = "`x = t18 * stock = {ans}`{=}, `t18`{=}, `t18`{=2dp}\n"
        (self.directory / "a.md").write_text("---\npdfmd-options:\n  calc:\n    constants: k.csv\n---\n\n" + body, encoding="utf-8")
        (self.directory / "b.md").write_text("---\ntitle: B\n---\n\n" + body, encoding="utf-8")
        done = self.build("a.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("x = t18 \\* stock = 0.2100922, 2.101, 2.10", (self.directory / "out.md").read_text(encoding="utf-8"))
        for arguments, env in ((("--calc-constants", "k.csv"), None), ((), {"PDFMD_CALC_CONSTANTS": "k.csv"})):
            with self.subTest(arguments=arguments, env=env):
                self.assertEqual(self.build("b.md", *arguments, env=env).returncode, 0)
                self.assertIn("2.101, 2.10", (self.directory / "out.md").read_text(encoding="utf-8"))

    def test_a_semicolon_file_and_the_errors(self):
        (self.directory / "s.csv").write_text("name;value\nk;1,5\n", encoding="utf-8")
        statements = pdfmd.calc_constants_statements(self.directory / "s.csv")
        self.assertEqual(statements, ["k = 1,5"])
        (self.directory / "bad.csv").write_text("name,value,digits\nk,2,lots\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as caught:
            pdfmd.calc_constants_statements(self.directory / "bad.csv")
        self.assertIn("4sf", str(caught.exception))
        (self.directory / "x.md").write_text("---\ntitle: X\n---\n\n`1+1`{=}\n", encoding="utf-8")
        done = self.build("x.md", "--calc-constants", "missing.csv")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("no file 'missing.csv'", done.stdout + done.stderr)

    def test_the_constants_file_named_in_a_metadata_file_travels_with_the_source(self):
        (self.directory / "tables").mkdir()
        (self.directory / "tables" / "k.csv").write_text("t18,2.100922,4sf\n", encoding="utf-8")
        (self.directory / "metadata.yaml").write_text("pdfmd-options:\n  calc: {constants: tables/k.csv}\n", encoding="utf-8")
        (self.directory / "d.md").write_text("---\ntitle: D\n---\n\n`t18`{=}\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--assemble-only", "--embed-metadata", "files",
                               "--no-backup", "-o", "asm.md"], cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("tables/k.csv", (self.directory / "asm.md").read_text(encoding="utf-8"))
        found, outside = [], []
        pdfmd.add_calc_constants(self.directory / "d.md", [self.directory / "metadata.yaml"], Path(os.path.abspath(self.directory)), set(), found, outside)
        self.assertEqual([item.name for item in found], ["k.csv"])
        self.assertEqual(outside, [])


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Statistics(unittest.TestCase):
    """mean, sd, rsd, ci, Grubbs' G (3.30.20) and the `.calc-table` div, which lists names with their values."""

    def convert(self, text: str, *meta: str) -> subprocess.CompletedProcess:
        arguments = [PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA)]
        for item in meta:
            arguments += ["-M", item]
        return subprocess.run(arguments, input=text, capture_output=True, text=True, encoding="utf-8")

    def values(self, expressions: list[str]) -> list[float]:
        done = self.convert(" | ".join(f"`{expression}`{{=12sf}}" for expression in expressions))
        self.assertEqual(done.stderr, "")
        return [float(part) for part in done.stdout.split("|")]

    def test_family_values_and_soft_ss(self):
        source = ("`ss=7`{=} `R_A1=2`{=} `R_A3=6`{=}\n\n"
                  "`mean(R_A1 .. R_A3)`{=} `ss(R_A1..R_A3)`{=} `sd(R_A1..R_A3)`{=} "
                  "`sum(1, R_A1..R_A3, ss)`{=} `ss(3)`{=}\n\n`R_A2=4`{=}")
        done = self.convert(source)
        self.assertEqual(" ".join(done.stdout.split()), "4 8 2 20 0", done.stderr)
        for bad, why in (("x1..x3", "'x2' is not defined"), ("x3..x1", "family"), ("x1..y3", "family"),
                         ("x1..x99999999999999999", "'x2' is not defined")):
            done = self.convert(f"`x1=1`{{=}} `x3=3`{{=}} `mean({bad})`{{=}}")
            self.assertIn(why, done.stderr)
            self.assertIn(bad, done.stdout)

    def test_family_expansion_and_substitution(self):
        names = "`x1=1/3`{=2dp} `x2=2`{=} `x3=-2`{=}\n\n"
        body = "::: calc\nm = mean(x1..x3) = {ans:3dp}, so {ans:1dp}\n:::\n"
        self.assertIn("mean(x1..x3) = 0.111, so 0.1", self.convert(names + body).stdout)
        steps = "(x1 + x2 + x3) / 3 = (0.33 + 2 + (-2)) / 3 = 0.111, so 0.1"
        self.assertIn(steps, self.convert(names + body, "pdfmd-calc-exp=true").stdout)
        self.assertIn(steps, self.convert(names + body.replace("{ans:3dp}", "{exp} = {ans:3dp}")).stdout)
        self.assertIn("(0.33 + 2 + (-2)) / 3 = 0.111", self.convert(
            names + body.replace("{ans:3dp}", "{subs} = {ans:3dp}")).stdout)
        done = self.convert(names + "`sd(x1..x3) = {exp} = {subs} = {ans}`{=}")
        self.assertIn("sqrt(ss(x1, x2, x3) / 2) = sqrt(ss(0.33, 2, -2) / 2)", done.stdout)
        old = self.convert(names + "`mean(x1, x2) = {subs} = {ans}`{=}")
        self.assertIn("mean(0.33, 2) = (0.33 + 2) / 2", old.stdout)
        self.assertIn("calc-aggregate", old.stderr)
        nested = self.convert(names + "`mean(1, sum(x2..x3), 2) = {ans}`{=} `2 * x2 = {ans}`{=}",
                              "pdfmd-calc-exp=true")
        self.assertIn("(1 + (x2 + x3) + 2) / 3 = (1 + (2 + (-2)) + 2) / 3 = 1", nested.stdout)
        self.assertIn("2 * x2 = 4", nested.stdout)
        no_values = self.convert(names + body.replace("{ans:3dp}", "{ans:3dp} {nosubs}"), "pdfmd-calc-exp=true")
        self.assertIn("(x1 + x2 + x3) / 3 = 0.111", no_values.stdout)

    def test_shortening_keeps_every_value_in_the_result(self):
        source = "".join(f"`x{i}={i}`{{=}}" for i in range(1, 10)) + "\n\n`2 * sum(x1..x9) = {ans}`{=}"
        short = self.convert(source, "pdfmd-calc-exp=true")
        self.assertIn("2 * (x1 + x2 + ... + x9) = 2 * (1 + 2 + ... + 9) = 90", short.stdout)
        full = self.convert(source, "pdfmd-calc-exp=true", "pdfmd-calc-shorten=false")
        self.assertIn("2 * (1 + 2 + 3 + 4 + 5 + 6 + 7 + 8 + 9) = 90", full.stdout)

    def test_family_writers_and_settings(self):
        import zipfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            doc = root / "doc.md"
            body = ("`x1=1`{=} `x2=2`{=} `x3=3`{=} `x4=4`{=} `x5=5`{=}\n\n"
                    "::: calc\nm = mean(x1..x5) = {ans}\n:::\n\nResult `m`{=}.")

            def build(options, writer):
                doc.write_text("---\npdfmd-options:\n  calc: {" + options + "}\n---\n\n" + body, encoding="utf-8")
                return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), doc.name, "-t", writer,
                                       "-o", "out." + writer], cwd=root, capture_output=True, text=True, encoding="utf-8")

            for key in ("calc.exp", "calc.shorten"):
                bad = build(key.split(".")[1] + ": sideways", "html")
                self.assertNotEqual(bad.returncode, 0)
                self.assertIn(key, bad.stdout + bad.stderr)
            for writer in ("html", "docx", "latex", "typst", "odt"):
                done = build("exp: true, typeset: true", writer)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("cannot be typeset", done.stdout + done.stderr)
                output = root / ("out." + writer)
                if writer in ("docx", "odt"):
                    with zipfile.ZipFile(output) as archive:
                        text = archive.read("word/document.xml" if writer == "docx" else "content.xml").decode("utf-8")
                    self.assertIn("oMath" if writer == "docx" else "draw:object", text)
                else:
                    text = output.read_text(encoding="utf-8")
                    # Pandoc 3.1.3's Typst writer spells the sign "plus"; newer ones write "+".
                    self.assertGreaterEqual(text.count("+") + text.count(" plus "), 6)
                self.assertIn("Result 3", text)
            done = build("exp: true, shorten: false", "html")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("(1 + 2 + 3 + 4 + 5) / 5", " ".join((root / "out.html").read_text(encoding="utf-8").split()))
            body = body.replace("`x3=3`{=}", "")
            doc.write_text(body, encoding="utf-8")
            check = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), doc.name, "--check"],
                                   cwd=root, capture_output=True, text=True, encoding="utf-8")
            self.assertIn("'x3' is not defined", check.stdout + check.stderr)

    def test_the_summary_functions_against_python(self):
        data = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
        listing = ", ".join(str(x) for x in data)
        got = self.values([f"mean({listing})", f"median({listing})", f"sum({listing})", f"sd({listing})", f"stdev({listing})",
                           f"var({listing})", f"sem({listing})", f"rsd({listing})", "median(5, 1, 3)", "mean(0.5, 0.7)"])
        want = [statistics.mean(data), statistics.median(data), sum(data), statistics.stdev(data), statistics.stdev(data),
                statistics.variance(data), statistics.stdev(data) / len(data) ** 0.5, statistics.stdev(data) / statistics.mean(data) * 100,
                3.0, 0.6]
        for value, expected in zip(got, want):
            self.assertAlmostEqual(value / expected, 1.0, delta=1e-10)

    def test_a_confidence_interval_and_grubbs(self):
        a, b, c, d, e = self.values(["ci(0.95, 10, 12, 11, 13)", "gstat(10.1, 10.2, 10.15, 10.3, 11.5)", "gcrit(3, 0.05)",
                                     "gcrit(10, 0.05)", "gcrit(25, 0.05)"])
        data = [10.1, 10.2, 10.15, 10.3, 11.5]
        self.assertAlmostEqual(a / (3.1824463052837078 * statistics.stdev([10, 12, 11, 13]) / 2), 1.0, delta=1e-10)
        self.assertAlmostEqual(b / (max(abs(x - statistics.mean(data)) for x in data) / statistics.stdev(data)), 1.0, delta=1e-10)
        for value, expected in ((c, 1.1543048513440386), (d, 2.289954084479603), (e, 2.8216812378051954)):   # SciPy
            self.assertAlmostEqual(value / expected, 1.0, delta=1e-9)

    def test_the_sentence_of_a_discussion(self):
        done = self.convert("`R_A = 0.0102`{=} `R_B2 = 0.0117`{=} `R_E4 = 0.3`{=}\n\nThey are ~`R_E4 / mean(R_A, R_B2)`{=0dp} times lower than the "
                            "`R_E4`{=3sf}% of Experiment 4.\n")
        self.assertEqual(done.stderr, "")
        self.assertIn("They are ~27 times lower than the 0.300% of Experiment 4.", done.stdout)

    def test_a_bad_call_keeps_the_code_with_one_warning(self):
        for expression, reason in (("mean()", "mean needs a number"), ("sd(1)", "sd needs at least two numbers"),
                                   ("ci(2, 1, 2)", "ci takes the confidence first"), ("gcrit(2, 0.05)", "3 or more"),
                                   ("gcrit(10, 5)", "between 0 and 1"), ("gstat(1, 1, 1)", "all the numbers are equal"),
                                   ("rsd(1, -1)", "the mean is 0")):
            with self.subTest(expression=expression):
                done = self.convert(f"`{expression}`{{=}}\n")
                self.assertEqual(done.stderr.count("WARN"), 1, done.stderr)
                self.assertIn(reason, done.stderr)
                self.assertIn(expression, done.stdout)

    def test_the_new_function_names_are_still_free_for_a_variable(self):
        done = self.convert("`mean = 5`{=} `sd = 2`{=} so `mean * sd`{=} and `mean(1, 3)`{=} and `sum = mean + sd = {ans}`{=}\n")
        self.assertEqual(done.stderr, "")
        self.assertIn("10 and 2 and sum = mean + sd = 7", done.stdout)

    def test_the_older_functions_stay_reserved(self):
        done = self.convert("`sqrt = 3`{=}\n")
        self.assertIn("'sqrt' is built in", done.stderr)

    TABLE = ("::: {#tbl:t .calc-table names=\"t*, V\" labels=\"t1=$t_{1}$; V=Volume\" head=\"Symbol; Value\" caption=\"Student's *t*\"}\n:::\n\n"
             "::: {.calc .hide}\nt1 = qt(0.975, 1)\nt2 = qt(0.975, 2)\nt10 = qt(0.975, 10)\nt3 = qt(0.975, 3)\nV = 3.47\nV = 11.82\n:::\n")

    def test_a_table_of_the_names_matching_a_pattern(self):
        done = self.convert(self.TABLE, "pdfmd-calc-digits=4sf")
        self.assertEqual(done.stderr, "")
        rows = [line.split() for line in done.stdout.splitlines() if line.strip() and not line.lstrip().startswith(("-", ":"))]
        self.assertEqual(rows[0][:2], ["Symbol", "Value"])
        self.assertEqual([row[0] for row in rows[1:-0 or None]][:5], ["t₁", "t2", "t3", "t10", "Volume"])     # natural order: t3 before t10
        self.assertEqual([row[-1] for row in rows[1:6]], ["12.71", "4.303", "3.182", "2.228", "3.470"])
        self.assertIn("Student", done.stdout)

    def test_the_table_is_a_real_table_with_the_identifier_and_caption(self):
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "native", "--lua-filter", str(CALC_LUA)], input=self.TABLE, capture_output=True,
                              text=True, encoding="utf-8")
        self.assertIn('"tbl:t"', done.stdout)
        self.assertIn("Emph", done.stdout)                                       # the caption is Markdown
        self.assertIn("InlineMath", done.stdout)                                 # and so is a label

    def test_a_name_counts_as_defined_where_the_table_stands(self):
        done = self.convert("::: {.calc-table names=\"V\" head=none}\n:::\n\n`V = 1`{=}\n\n::: {.calc-table names=\"V\" head=none}\n:::\n\n`V = 2`{=}\n\n"
                            "::: {.calc-table names=\"V\" head=none}\n:::\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual([line.split()[-1] for line in done.stdout.splitlines() if line.strip().startswith("V")], ["1", "1", "2"])

    def test_digits_override_and_the_names_digits(self):
        done = self.convert("`a = 2.71828 = {ans:3sf}`{=} `b = 2.71828`{=}\n\n::: {.calc-table names=\"a b\" digits=\"1dp\" head=none}\n:::\n\n"
                            "::: {.calc-table names=\"a b\" head=none}\n:::\n")
        self.assertEqual(done.stderr, "")
        self.assertEqual([line.split()[-1] for line in done.stdout.splitlines() if re.fullmatch(r"[ab]\s+\S+", line.strip())],
                         ["2.7", "2.7", "2.72", "2.71828"])

    def test_what_goes_wrong_is_visible_and_warned_once_each(self):
        done = self.convert("`ok = 1`{=} `bad = 1/0`{=}\n\n::: {.calc-table names=\"zz* ok nothing bad\"}\n:::\n\n::: {.calc-table}\n:::\n\n"
                            "::: {.calc-table names=\"qq*\"}\n:::\n")
        lines = [line for line in done.stderr.splitlines() if line.startswith("WARN  calc-table")]
        self.assertEqual(len(lines), 5, done.stderr)
        for fragment in ("no name matches 'zz*'", "'nothing' is not defined", "division by zero", "has no names", "no name matches 'qq*'"):
            self.assertTrue(any(fragment in line for line in lines), (fragment, lines))
        self.assertIn("calc-table: no names", done.stdout)
        self.assertIn('calc-table names="qq*": no name found', done.stdout)

    def test_the_names_as_the_text_of_the_div_and_the_digit_pattern(self):
        done = self.convert("::: calc-table\nt# tinf\n:::\n\n::: {.calc .hide}\nt1 = 1.5\nt10 = 2.5\nt2 = 3.5\nt = 9\nt_w = 8\ntinf = 1.96\n:::\n\n"
                            "::: calc-table\nt* V\n:::\n", "pdfmd-calc-digits=3sf")
        rows = [line.split() for line in done.stdout.splitlines() if re.match(r"\s*(t\w*|V)\s+[\d.]+$", line)]
        self.assertEqual([row[0] for row in rows], ["t1", "t2", "t10", "tinf", "t", "t1", "t2", "t10", "t_w", "tinf"])
        self.assertEqual(done.stderr.count("WARN  calc-table"), 1)                    # V is not defined
        self.assertIn("'V' is not defined", done.stderr)

    def test_a_silent_span_glued_to_an_ans_line_keeps_the_later_places(self):
        done = self.convert("::: calc\na = 2 + 3 = {ans:2dp}`b = a * 2`{=}\n\nc = b + 1 = {ans:2dp}\n:::\n\nSpan: `b`{=2dp}, `c`{=2dp}.\n")
        self.assertEqual(done.stderr, "")
        self.assertIn("Span: 10.00, 11.00.", done.stdout)
        self.assertIn("c = b + 1 = 11.00", done.stdout)

    def test_many_places_that_fail_end_with_one_summary_line(self):
        done = self.convert("`a1`{=} `a2`{=} `a3`{=}\n")
        self.assertEqual(done.stderr.count("WARN  calc: `"), 3, done.stderr)
        self.assertIn("WARN  calc: 3 places were not evaluated", done.stderr)
        self.assertNotIn("places were not evaluated", self.convert("`a1`{=} `a2`{=}\n").stderr)

    def test_a_caption_written_in_the_div(self):
        for form in ("t# tinf\n\n: Student *t*, 95%", "t# tinf\n\nTable: Student *t*, 95%", "t# tinf\n: Student *t*, 95%"):
            with self.subTest(form=form):
                done = subprocess.run([PANDOC, "-f", "markdown", "-t", "native", "--lua-filter", str(CALC_LUA)],
                                      input=f"`t1 = 12.7`{{=}} `t10 = 2.2`{{=}} `tinf = 1.96`{{=}}\n\n::: {{#tbl:t .calc-table}}\n{form}\n:::\n",
                                      capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.stderr, "")
                self.assertIn('"tbl:t"', done.stdout)
                self.assertIn("Emph", done.stdout)
                self.assertIn('Str "95%"', done.stdout)
                self.assertNotIn("Table:", done.stdout)
                self.assertIn('Str "tinf"', done.stdout)

    def test_a_bare_word_in_braces_is_not_a_div_and_says_so(self):
        done = self.convert("::: {.calc-table t*}\n:::\n")
        self.assertEqual(done.stderr.count("WARN  calc-table"), 1, done.stderr)
        self.assertIn('write ::: {.calc-table names="t*"}', done.stderr)
        self.assertIn("{.calc-table t*}", done.stdout)

    def test_the_detection_adds_the_filter_for_a_document_with_only_a_table(self):
        self.assertTrue(pdfmd.CALC_SPAN_RE.search('::: {.calc-table names="t*"}'))
        self.assertTrue(pdfmd.CALC_SPAN_RE.search("::: calc-table"))


@unittest.skipUnless(PANDOC, "needs Pandoc")
class PartBuiltAlone(unittest.TestCase):
    """A part (or a section) built alone knows the names of what stands above it (3.30.19): pandoc evaluates the parts left out
    with the calculator only, calc.lua writes each name's last value, and the build reads it back."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-seed-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        (self.directory / "report.md").write_text("---\npdfmd-options:\n  parts: auto\n  calc:\n    digits: 4sf\n---\n\nScaffold.\n",
                                                 encoding="utf-8")
        (self.directory / "parts").mkdir()
        self.parts = self.directory / "parts"
        (self.parts / "10-intro.md").write_text("# Intro\n\nNothing computed here.\n", encoding="utf-8")
        (self.parts / "50-calculations.md").write_text(
            "# Calculations\n\n::: calc\nV = 37.58 - 34.11 = {ans:2dp}\nV = 40.00 - 28.18 = {ans:2dp}\nn = V / 4 = {ans}\n:::\n\n"
            "```{=calc}\nt = 2.101\n```\n", encoding="utf-8")
        (self.parts / "60-discussion.md").write_text(
            "# Discussion\n\nThe tap volume was `V`{=} mL, so `n * 2`{=2dp} and `t`{=}; `ghost`{=2dp} is nowhere.\n", encoding="utf-8")

    def build(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments, "--no-backup", "--to", "latex", "-o", "out.tex"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")

    def tex(self) -> str:
        return (self.directory / "out.tex").read_text(encoding="utf-8")

    def test_the_dump_and_the_seed_round_trip_through_the_filter(self):
        before = self.directory / "before.md"
        before.write_text((self.parts / "50-calculations.md").read_text(encoding="utf-8"), encoding="utf-8")
        dump = self.directory / "names.tsv"
        first = subprocess.run([PANDOC, str(before), "-t", "native", "-o", str(self.directory / "discarded.native"), "--lua-filter", str(CALC_LUA), "-V", f"pdfmd-calc-dump={dump}"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(first.returncode, 0, first.stderr)
        lines = dump.read_text(encoding="utf-8").splitlines()
        self.assertEqual([line.split("\t")[0] for line in lines], ["V", "n", "t"])
        self.assertEqual(lines[0].split("\t")[1], "11.82")          # the LAST definition of V, at full precision
        self.assertEqual(lines[0].split("\t")[2], "2dp")
        self.assertEqual(lines[1].split("\t")[1:], ["2.9550000000000001", ""])
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "plain", "--wrap=none", "--lua-filter", str(CALC_LUA), "-V", f"pdfmd-calc-seed={dump}"],
                              input="`V`{=} and `n * 2`{=2dp} and `t`{=}\n", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.strip(), "11.82 and 5.91 and 2.101")

    def test_a_part_alone_prints_the_numbers_of_the_full_build_and_nothing_vanishes(self):
        full = self.build()
        self.assertEqual(full.returncode, 0, full.stdout + full.stderr)
        whole = self.tex()
        alone = self.build("@60")
        self.assertEqual(alone.returncode, 0, alone.stdout + alone.stderr)
        text = self.tex()
        self.assertIn("The tap volume was 11.82 mL, so 5.91 and 2.101;", text)
        self.assertIn("The tap volume was 11.82 mL, so 5.91 and 2.101;", whole)
        self.assertIn("NOTE  calc: 3 names taken from parts 10-50 (evaluated, not typeset)", alone.stdout)

    def test_constant_assignment_lines_seed_a_part_built_alone(self):
        (self.parts / "50-calculations.md").write_text(
            "# Calculations\n\n::: calc\nM_Ca = 40.078 g/mol\nk <- M_Ca * 2\n:::\n", encoding="utf-8")
        (self.parts / "60-discussion.md").write_text("# Discussion\n\nHalf `M_Ca / 2`{=3sf} and `k`{=}.\n", encoding="utf-8")
        full = self.build()
        self.assertEqual(full.returncode, 0, full.stdout + full.stderr)
        whole = self.tex()
        alone = self.build("@60")
        self.assertEqual(alone.returncode, 0, alone.stdout + alone.stderr)
        for text in (whole, self.tex()):
            self.assertIn("Half 20.0 and 80.16.", text)
        self.assertIn("M\\_Ca = 40.078 g/mol", whole)
        self.assertNotIn("k \\textless", whole)

    def test_a_name_that_is_nowhere_prints_as_code_with_one_warning_in_both_builds(self):
        for arguments in ((), ("@60",)):
            with self.subTest(arguments=arguments):
                done = self.build(*arguments)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("\\texttt{ghost}", self.tex())
                lines = [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("WARN  calc")]
                self.assertEqual(len(lines), 1, lines)
                self.assertIn("`ghost`{=2dp}", lines[0])

    def test_the_filter_alone_keeps_a_formatted_span_it_cannot_evaluate_visible(self):
        done = subprocess.run([PANDOC, "-f", "markdown", "-t", "latex", "--lua-filter", str(CALC_LUA)], input="a `nope + 1`{=3sf} b\n",
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.stderr.count("WARN"), 1, done.stderr)
        self.assertIn("\\texttt{nope\\ +\\ 1}", done.stdout)

    def test_the_setting_turns_it_off(self):
        done = self.build("@60", "--seed-calc", "off")
        self.assertNotIn("names taken from", done.stdout)
        self.assertIn("\\texttt{V}", self.tex())
        self.assertGreaterEqual(done.stdout.count("WARN  calc"), 3)
        (self.directory / "report.md").write_text("---\npdfmd-options:\n  parts: auto\n  seed-calc: off\n---\n", encoding="utf-8")
        done = self.build("@60")
        self.assertNotIn("names taken from", done.stdout)
        self.assertEqual(pdfmd.seed_calc_mode(self.directory / "report.md", []), "off")

    def test_a_part_that_defines_its_own_names_is_not_overridden_by_the_parts_above(self):
        (self.parts / "60-discussion.md").write_text("# Discussion\n\n::: calc\nV = 1.5 + 1 = {ans}\n:::\n\nNow `V`{=}.\n", encoding="utf-8")
        done = self.build("@60")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Now 2.500.", self.tex())

    def test_a_part_with_no_calculator_and_a_document_without_one_are_built_as_before(self):
        done = self.build("@10")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("calc", done.stdout)
        (self.directory / "plain.md").write_text("# One\n\ntext\n\n# Two\n\nmore\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "plain#Two", "--no-backup", "--to", "latex", "-o", "plain.tex"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("names taken from", done.stdout)

    def test_a_section_built_alone_knows_the_names_of_the_sections_above(self):
        (self.directory / "doc.md").write_text("---\ntitle: T\n---\n\n# Calculations\n\n::: calc\nC = 0.01 = {ans}\nV = 25.0 = {ans}\nm = C * V = {ans:3sf}\n:::\n\n"
                                               "# Discussion\n\nHere `m * 2`{=2dp} and `C`{=}.\n\n# Notes\n\nLater `m`{=3sf}.\n",
                                               encoding="utf-8")
        for section, expected in (("Discussion", "Here 0.50 and 0.01."), ("Notes", "Later 0.250.")):
            with self.subTest(section=section):
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), f"doc#{section}", "--no-backup", "--to", "latex", "-o", "doc.tex"],
                                      cwd=self.directory, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(expected, (self.directory / "doc.tex").read_text(encoding="utf-8"))
                self.assertIn("NOTE  calc: 3 names taken from the sections above it", done.stdout)
                self.assertNotIn("WARN  calc", done.stdout + done.stderr)

    def test_the_mode_is_checked(self):
        with self.assertRaises(SystemExit):
            old, pdfmd.SEED_CALC_CLI = pdfmd.SEED_CALC_CLI, "sometimes"
            try:
                pdfmd.seed_calc_mode(self.directory / "report.md", [])
            finally:
                pdfmd.SEED_CALC_CLI = old


@unittest.skipUnless(PANDOC, "needs Pandoc")
class NamesBelow(unittest.TestCase):
    """A part (or a section) built alone sees the names of the parts BELOW it as the full build does (3.31.44): the nearest
    definition above, else the first one below, every number evaluated in its own place in the whole document."""

    PARTS = {
        "10-introduction.md": "# Introduction\n\n`x = 2`{=}\n",
        "20-procedure.md": "# Procedure\n\nx is `x`{=}, y is `y`{=}.\n",
        "30-calculations.md": "# Calculations\n\n::: calc\ny = x * 2 = {ans}\nx = 3 = {ans}\n:::\n\nHere `y`{=}.\n",
        "40-discussion.md": "# Discussion\n\nNow x=`x`{=} and y=`y`{=}.\n",
    }

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-below-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        (self.directory / "report.md").write_text("---\npdfmd-options:\n  parts: auto\n  calc:\n    digits: 1dp\n---\n\nScaffold.\n",
                                                 encoding="utf-8")
        (self.directory / "parts").mkdir()
        for name, text in self.PARTS.items():
            (self.directory / "parts" / name).write_text(text, encoding="utf-8")

    def build(self, *arguments: str, source: str = "report") -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), source + (arguments[0] if arguments else ""), *arguments[1:],
                               "--no-backup", "--to", "latex", "-o", "out.tex"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8")

    def tex(self) -> str:
        return " ".join((self.directory / "out.tex").read_text(encoding="utf-8").split())

    def test_the_full_build_is_the_reference(self):
        done = self.build()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for line in ("x is 2.0, y is 4.0.", "Here 4.0.", "Now x=3.0 and y=4.0."):
            self.assertIn(line, self.tex())

    def test_a_part_alone_prints_what_the_full_build_prints(self):
        for part, line in (("procedure", "x is 2.0, y is 4.0."), ("discussion", "Now x=3.0 and y=4.0.")):
            with self.subTest(part=part):
                done = self.build("#" + part)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(line, self.tex())
                self.assertNotIn("WARN  calc", done.stdout + done.stderr)

    def test_the_note_says_what_came_from_above_and_what_from_below(self):
        done = self.build("#procedure")
        self.assertIn("NOTE  calc: 1 names taken from part 10, 2 from parts 30-40 (defined below) (evaluated, not typeset)", done.stdout)

    def test_the_first_part_has_only_names_from_below(self):
        (self.directory / "parts" / "10-introduction.md").write_text("# Introduction\n\nStart `y`{=} and `x`{=}.\n", encoding="utf-8")
        (self.directory / "parts" / "20-procedure.md").write_text("# Procedure\n\nx = 2 = {ans}\n\n::: calc\nx = 2 = {ans}\ny = x * 5 = {ans}\n:::\n", encoding="utf-8")
        done = self.build("#introduction")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Start 10.0 and 2.0.", self.tex())      # the first definitions below: y = 10 (x was 2 then), x = 2
        self.assertIn("NOTE  calc: 2 names taken from parts 20-40 (defined below)", done.stdout)
        self.assertNotIn("WARN  calc", done.stdout + done.stderr)

    def test_the_part_s_own_definition_below_a_use_wins_over_a_later_part(self):
        (self.directory / "parts" / "20-procedure.md").write_text("# Procedure\n\nUse `y`{=}.\n\n::: calc\ny = 7 = {ans}\n:::\n", encoding="utf-8")
        done = self.build("#procedure")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Use 7.0.", self.tex())

    def test_two_parts_side_by_side(self):
        done = self.build("#procedure+calculations")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("x is 2.0, y is 4.0.", self.tex())
        self.assertIn("Here 4.0.", self.tex())

    def test_gaps_replay_each_definition_form_in_document_order(self):
        forms = (
            "::: calc\nx = VALUE = {ans}\n:::\n",
            "::: {.calc .hide}\nx = VALUE\n:::\n",
            "```{=calc}\nx = VALUE\n```\n",
            "```{=}\nx = VALUE\n```\n",
            "Prose `x = VALUE`{=} remains hidden.\n",
            "Prose `x = VALUE`{=calc} remains hidden.\n",
            "- List `x = VALUE`{=}\n",
            "Prose `a = x = VALUE`{=} remains hidden.\n",
            "::: calc\nx = VALUE = {ans}, so y = x * 2 = {ans}\n:::\n",
            "| Name | Value |\n| --- | --- |\n| x | `x = VALUE`{=} |\n",
            "::: calc\nx = VALUE = {ans:2dp}\n:::\n\n::: {.calc-table names=\"x\"}\n:::\n",
        )
        for form in forms:
            with self.subTest(form=form):
                for number, title, value in ((10, "introduction", 2), (30, "calculations", 3)):
                    (self.directory / f"parts/{number}-{title}.md").write_text(
                        f"# {title}\n\n" + form.replace("VALUE", str(value)), encoding="utf-8")
                for number, title in ((20, "procedure"), (40, "discussion")):
                    (self.directory / f"parts/{number}-{title}.md").write_text(
                        f"# {title}\n\nValue{number}: `x`{{=1dp}}.\n", encoding="utf-8")
                done = self.build("#20+40")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Value20: 2.0.", self.tex())
                self.assertIn("Value40: 3.0.", self.tex())
                self.assertNotIn("Prose", self.tex())
                self.assertNotIn("x =", self.tex())
                self.assertNotIn("WARN  calc", done.stdout + done.stderr)

    def test_gap_expressions_keep_dependencies_and_formatted_span_defaults(self):
        (self.directory / "parts/10-introduction.md").write_text("# Intro\n\n`x = 2`{=2dp}\n", encoding="utf-8")
        (self.directory / "parts/20-procedure.md").write_text("# Procedure\n\nBefore `x`{=}. `y = x * 5`{=}\n", encoding="utf-8")
        (self.directory / "parts/30-calculations.md").write_text("# Calc\n\n`x = y + 1`{=3dp}\n", encoding="utf-8")
        (self.directory / "parts/40-discussion.md").write_text("# Discussion\n\nAfter `x`{=}.\n", encoding="utf-8")
        done = self.build("#20+40")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Before 2.00.", self.tex())
        self.assertIn("After 11.000.", self.tex())

    def test_multiple_gaps_replay_at_each_boundary(self):
        (self.directory / "parts/50-more.md").write_text("# More\n\n`x = 9`{=}\n", encoding="utf-8")
        (self.directory / "parts/60-end.md").write_text("# End\n\nEnd `x`{=}.\n", encoding="utf-8")
        done = self.build("#20+40+60")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for expected in ("x is 2.0, y is 4.0.", "Now x=3.0 and y=4.0.", "End 9.0."):
            self.assertIn(expected, self.tex())
        self.assertNotIn("WARN  calc", done.stdout + done.stderr)

    def test_selected_sections_with_a_gap_match_the_full_build(self):
        text = "\n".join(part.read_text(encoding="utf-8") for part in sorted((self.directory / "parts").iterdir()))
        (self.directory / "doc.md").write_text("---\ntitle: T\npdfmd-options:\n  calc: {digits: 1dp}\n---\n\n" + text, encoding="utf-8")
        done = self.build("#procedure+discussion", source="doc")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("x is 2.0, y is 4.0.", self.tex())
        self.assertIn("Now x=3.0 and y=4.0.", self.tex())
        self.assertNotIn("WARN  calc", done.stdout + done.stderr)

    def test_scaffold_prose_without_final_newline_preserves_prior_definitions(self):
        scaffold = self.directory / "report.md"
        scaffold.write_text(scaffold.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
        (self.directory / "parts/20-procedure.md").write_text("# Procedure\n\n`x = 2`{=}\n", encoding="utf-8")
        (self.directory / "parts/30-calculations.md").write_text("# Calculations\n\nValue: `x`{=}.\n", encoding="utf-8")
        (self.directory / "parts/40-discussion.md").write_text("# Discussion\n\n`x = 3`{=}\n", encoding="utf-8")
        for selection in ("", "#30"):
            with self.subTest(selection=selection):
                done = self.build(selection)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Value: 2.0.", self.tex())

    def test_scaffold_definitions_are_not_replayed_after_the_selected_part(self):
        source = self.directory / "report.md"
        source.write_text(source.read_text(encoding="utf-8") + "\n`start = 7`{=}\n", encoding="utf-8")
        (self.directory / "parts/20-procedure.md").write_text("# Procedure\n\n`start = 9`{=}\n", encoding="utf-8")
        (self.directory / "parts/30-calculations.md").write_text("# Calc\n\n`x = start + 1`{=}\n", encoding="utf-8")
        (self.directory / "parts/40-discussion.md").write_text("# Discussion\n\nEnd `x`{=} and `start`{=}.\n", encoding="utf-8")
        done = self.build("#20+40")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("End 10.0 and 9.0.", self.tex())

    def test_document_constants_keep_their_place_before_replayed_gaps(self):
        source = self.directory / "report.md"
        source.write_text(source.read_text(encoding="utf-8").replace("digits: 1dp", "digits: 1dp\n    constants: constants.csv"), encoding="utf-8")
        (self.directory / "constants.csv").write_text("name,value\nbase,1\n", encoding="utf-8")
        (self.directory / "parts/10-introduction.md").write_text("# Intro\n\n`x = base + 1`{=}\n", encoding="utf-8")
        (self.directory / "parts/30-calculations.md").write_text("# Calc\n\n`x = base + 2`{=}\n", encoding="utf-8")
        for number, title in ((20, "procedure"), (40, "discussion")):
            (self.directory / f"parts/{number}-{title}.md").write_text(f"# {title}\n\nValue{number}: `x`{{=}}.\n", encoding="utf-8")
        for selection in ("", "#20+40", "#20"):
            with self.subTest(selection=selection):
                done = self.build(selection)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Value20: 2.0.", self.tex())
                if selection != "#20":
                    self.assertIn("Value40: 3.0.", self.tex())

    def test_no_calc_does_not_insert_context_markers(self):
        done = self.build("#20+40", "--no-calc")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("pdfmd-calc-context", self.tex())

    def test_seed_calc_off_gives_up_both_halves(self):
        done = self.build("#procedure", "--seed-calc", "off")
        self.assertNotIn("names taken from", done.stdout)
        self.assertGreaterEqual(done.stdout.count("WARN  calc"), 1)

    def test_a_name_nowhere_still_warns(self):
        (self.directory / "parts" / "20-procedure.md").write_text("# Procedure\n\n`ghost`{=} and `y`{=}.\n", encoding="utf-8")
        done = self.build("#procedure")
        lines = [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("WARN  calc")]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("ghost", lines[0])

    def test_a_section_built_alone_sees_the_sections_below_it(self):
        text = "\n".join(part.read_text(encoding="utf-8") for part in sorted((self.directory / "parts").iterdir()))
        (self.directory / "doc.md").write_text("---\ntitle: T\npdfmd-options:\n  calc:\n    digits: 1dp\n---\n\n" + text, encoding="utf-8")
        for section, line in (("Procedure", "x is 2.0, y is 4.0."), ("Introduction", None), ("Discussion", "Now x=3.0 and y=4.0.")):
            with self.subTest(section=section):
                done = self.build("#" + section, source="doc")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("WARN  calc", done.stdout + done.stderr)
                if line:
                    self.assertIn(line, self.tex())


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Export(unittest.TestCase):
    """`calc: {export: FILE}` / --calc-export / PDFMD_CALC_EXPORT: the names of the calculator after a build, as name,value,digits
    -- the file `constants` reads (3.30.22)."""

    TEXT = ("---\ntitle: X\n---\n\nVolumes `V = 37.58 - 34.11 = {ans:2dp}`{=}, `n = V / 4`{=3sf}, `t = 2.101`{=} and "
            "`V = 40.00 - 28.18 = {ans:2dp}`{=}; `big = Inf`{=}.\n")
    EXPECTED = "name,value,digits\nV,11.82,2dp\nbig,inf,\nn,0.86749999999999972,3sf\nt,2.101,\n"

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-export-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        (self.directory / "x.md").write_text(self.TEXT, encoding="utf-8")

    def run_pdfmd(self, *arguments: str, env: dict | None = None, cwd: Path | None = None):
        environment = {key: value for key, value in os.environ.items() if not key.startswith("PDFMD_CALC")}
        environment.update({"PDFMD_CONFIG": "", **(env or {})})
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments, "--no-backup", "--no-stamp", "--to", "latex", "-o", "out.tex"],
                              cwd=cwd or self.directory, capture_output=True, text=True, encoding="utf-8", env=environment)

    def export(self, name: str = "results.csv") -> str:
        return (self.directory / name).read_text(encoding="utf-8")

    def test_the_last_value_of_each_name_in_its_digits_sorted_and_only_finite_numbers(self):
        done = self.run_pdfmd("x.md", "--calc-export", "results.csv")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.export(), self.EXPECTED.replace("big,inf,\n", ""))          # V: the LAST definition; Inf has no form to write
        self.assertIn("CALC  3 names written to results.csv", done.stdout)

    def test_the_file_is_a_constants_file_and_the_numbers_round_trip(self):
        self.run_pdfmd("x.md", "--calc-export", "results.csv")
        (self.directory / "y.md").write_text("---\ntitle: Y\npdfmd-options:\n  calc: {constants: results.csv}\n---\n\n"
                                            "`V`{=} and `n * 2`{=3sf} and `t`{=} and `V + 1`{=}.\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "y.md", "--no-backup", "--no-stamp", "--to", "plain", "-o", "y.txt"],
                              cwd=self.directory, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": ""})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.directory / "y.txt").read_text(encoding="utf-8").strip().replace("\r\n", "\n"), "11.82 and 1.73 and 2.101 and 12.82.")
        names = pdfmd.calc_constants_statements(self.directory / "results.csv")
        self.assertEqual(names, ["V = 11.82 = {ans:2dp}", "n = 0.86749999999999972 = {ans:3sf}", "t = 2.101"])

    def test_the_flag_the_environment_and_the_document_name_it_and_the_command_line_wins(self):
        self.run_pdfmd("x.md", env={"PDFMD_CALC_EXPORT": "from-env.csv"})                         # what a -j worker is given
        self.assertTrue((self.directory / "from-env.csv").is_file())
        (self.directory / "d.md").write_text(self.TEXT.replace("title: X", "title: D\npdfmd-options:\n  calc: {export: tables/from-doc.csv}"),
                                            encoding="utf-8")
        self.run_pdfmd("d.md")
        self.assertTrue((self.directory / "tables" / "from-doc.csv").is_file())                   # the folder is made
        self.run_pdfmd("d.md", "--calc-export", "from-flag.csv")
        self.assertTrue((self.directory / "from-flag.csv").is_file())
        self.assertEqual(self.export("from-flag.csv"), self.export("from-doc.csv".replace("from-doc.csv", "tables/from-doc.csv")))
        elsewhere = self.directory / "elsewhere"
        elsewhere.mkdir()
        self.run_pdfmd("x.md", "--calc-export", str(elsewhere / "abs.csv"))
        self.assertTrue((elsewhere / "abs.csv").is_file())                                          # an absolute path is where it says
        (self.directory / "sub").mkdir()
        (self.directory / "sub" / "z.md").write_text(self.TEXT, encoding="utf-8")
        self.run_pdfmd("sub/z.md", "--calc-export", "r.csv")
        self.assertTrue((self.directory / "sub" / "r.csv").is_file())                               # a relative one is beside the document
        self.assertFalse((self.directory / "r.csv").exists())

    def test_nothing_is_written_without_names_with_calc_off_or_when_the_build_fails(self):
        (self.directory / "plain.md").write_text("---\ntitle: P\n---\n\nOnly `2 + 2`{=} here.\n", encoding="utf-8")
        self.run_pdfmd("plain.md", "--calc-export", "none.csv")
        self.assertFalse((self.directory / "none.csv").exists())
        self.run_pdfmd("x.md", "--calc-export", "off.csv", "--no-calc")
        self.assertFalse((self.directory / "off.csv").exists())
        self.run_pdfmd("x.md", "--calc-export", "")
        self.assertEqual([path.name for path in self.directory.glob("*.csv")], [])

    def test_a_file_is_replaced_whole_and_a_path_that_cannot_be_written_is_a_warning_not_a_failure(self):
        (self.directory / "results.csv").write_text("old\n", encoding="utf-8")
        self.run_pdfmd("x.md", "--calc-export", "results.csv")
        self.assertEqual(self.export(), self.EXPECTED.replace("big,inf,\n", ""))
        self.assertEqual([path.name for path in self.directory.iterdir() if path.name.endswith(".part")], [])
        (self.directory / "adir").mkdir()
        done = self.run_pdfmd("x.md", "--calc-export", "adir")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("WARN  calc: could not write adir", done.stderr)
        self.assertTrue((self.directory / "out.tex").is_file())

    def test_a_part_built_alone_writes_it_with_the_seed_and_says_so_without(self):
        parts = self.directory / "parts"
        parts.mkdir()
        (self.directory / "report.md").write_text("---\npdfmd-options:\n  parts: auto\n  calc: {export: results.csv}\n---\n\nScaffold.\n", encoding="utf-8")
        (parts / "50-calc.md").write_text("# Calc\n\n::: calc\nV = 40.00 - 28.18 = {ans:2dp}\n:::\n", encoding="utf-8")
        (parts / "60-more.md").write_text("# More\n\nNow `V * 2`{=} and `w = 5`{=}.\n", encoding="utf-8")
        done = self.run_pdfmd("report.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        whole = self.export()
        self.assertEqual([line.split(",")[0] for line in whole.splitlines()], ["name", "V", "w"])
        (self.directory / "results.csv").unlink()
        done = self.run_pdfmd("report@60")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.export(), whole)                                                     # the seed carried V from part 50
        (self.directory / "results.csv").unlink()
        done = self.run_pdfmd("report@60", "--seed-calc", "off")
        self.assertFalse((self.directory / "results.csv").exists())
        self.assertIn("NOTE  calc: results.csv is not written for a part built alone", done.stderr)
        done = self.run_pdfmd("report@50")                                                    # nothing stands above part 50 but the scaffold
        self.assertFalse((self.directory / "results.csv").exists())

    @unittest.skipUnless(shutil.which("lualatex") and pypdf_available(), "needs LuaLaTeX and pypdf")
    def test_it_does_not_travel_with_attach_source_but_a_constants_file_does(self):
        def attached(extra: str = "", body: str = "") -> str:
            text = self.TEXT.replace("title: X", f"title: A\npdfmd-options:\n  calc: {{export: results.csv{extra}}}")
            (self.directory / "a.md").write_text(text + body, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "a.md", "--attach-source", "--no-backup", "--no-stamp",
                                   "-e", "lualatex"], cwd=self.directory, capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"})
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            import pypdf
            files = {name: (data[0] if isinstance(data, list) else data) for name, data in pypdf.PdfReader(self.directory / "a.pdf").attachments.items()}
            return files["pdfmd-source.md"].decode("utf-8")        # the source carries the files it reads inside itself

        source = attached()
        self.assertTrue((self.directory / "results.csv").is_file())
        self.assertNotIn("results.csv", source.split("---\n", 2)[2])                                 # (only the option naming it, in the front matter)
        self.assertNotIn("name: results.csv", source)
        source = attached(", constants: results.csv")                                              # the same file, now read as input
        self.assertIn("name: results.csv", source)
        with self.subTest(input="CSV table"):
            if not pdfmd.kpsewhich_path("booktabs.sty"):
                self.skipTest("needs LaTeX's booktabs package for the CSV table")
            source = attached(body='\n::: {.csv file="results.csv"}\n:::\n')  # reads last time's results
            self.assertIn("name: results.csv", source)


@unittest.skipUnless(PANDOC and shutil.which("lualatex") and shutil.which("pdftotext"), "needs Pandoc, LuaLaTeX and pdftotext")
class RealOutput(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-"))
        self.addCleanup(shutil.rmtree, self.directory, True)

    def build(self, name: str, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), name, "--no-backup", *arguments], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8")

    def test_calc_each_pdf(self):
        (self.directory / "water.csv").write_text("run,v\n1,.17\n2,1\n", encoding="utf-8")
        (self.directory / "doc.md").write_text(
            '::: {.calc-each data="water.csv"}\nppm{run} = {v} * 2 = {ans:2dp}\n:::\n\nTotal `ppm1 + ppm2`{=}.\n',
            encoding="utf-8")
        done = self.build("doc.md", "-e", "lualatex")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Total 2.34", words(self.directory / "doc.pdf"))

    def test_family_pdf(self):
        (self.directory / "doc.md").write_text(
            "---\npdfmd-options:\n  calc: {exp: true, typeset: true}\n---\n\n"
            "`x1=2`{=} `x2=4`{=}\n\n::: calc\nm = mean(x1..x2) = {ans}\n:::\n\nResult `m`{=}.",
            encoding="utf-8")
        done = self.build("doc.md", "-e", "lualatex")
        self.assertEqual(done.returncode, 0, done.stderr)
        text = words(self.directory / "doc.pdf")
        self.assertIn("Result 3", text)
        self.assertIn("2+4", "".join(text.split()))

    def test_assignment_lines_and_the_arrow_in_a_pdf(self):
        (self.directory / "doc.md").write_text(
            "::: calc\nM_Ca = 40.078 g/mol\nh <- 2 * M_Ca\nn = 2 / M_Ca = {ans:3sf} mol\nx <- h / 4 = {ans:2dp} g\n:::\n\nSee `h`{=}.\n",
            encoding="utf-8")
        done = self.build("doc.md", "-e", "lualatex")
        self.assertEqual(done.returncode, 0, done.stderr)
        text = words(self.directory / "doc.pdf")
        self.assertIn("M_Ca = 40.078 g/mol", text)
        self.assertIn("n = 2 / M_Ca = 0.0499 mol", text)
        self.assertIn("x \u2190 h / 4 = 20.04 g", text)
        self.assertIn("See 80.156.", text)
        self.assertNotIn("h <-", text)
        self.assertNotIn("Missing character", done.stdout + done.stderr)
        self.assertNotIn("rebuilt in", done.stdout + done.stderr)                       # the arrow does not change the font (3.35.59)

    def test_a_pdf_has_the_values(self):
        (self.directory / "doc.md").write_text("Years: `2026 - 2006`{=}, half: `1/2`{=}, angle: `sind(30)`{=}, "
                                               "inline code: `2+2`, price $`3*4`{=}.\n", encoding="utf-8")
        done = self.build("doc.md", "-e", "lualatex")
        self.assertTrue((self.directory / "doc.pdf").exists(), done.stdout + done.stderr)
        text = words(self.directory / "doc.pdf")
        self.assertIn("Years: 20, half: 0.5, angle: 0.5, inline code: 2+2, price $12.", text)
        self.assertNotIn("{=}", text)

    def test_calc_off_leaves_the_span_as_it_was(self):
        (self.directory / "doc.md").write_text("---\npdfmd-options:\n  calc: off\n---\n\nYears: `2026 - 2006`{=}.\n", encoding="utf-8")
        done = self.build("doc.md", "-e", "lualatex")
        self.assertTrue((self.directory / "doc.pdf").exists(), done.stdout + done.stderr)
        self.assertIn("2026 - 2006", words(self.directory / "doc.pdf"))

    def test_a_name_defined_in_one_part_is_used_in_another_and_the_div_builds(self):
        (self.directory / "report.md").write_text("---\npdfmd-options:\n  parts: auto\n  calc:\n    digits: 4sf\n---\n", encoding="utf-8")
        (self.directory / "parts").mkdir()
        (self.directory / "parts" / "45-results.md").write_text("The standardised molarity is `C_EDTA`{=} M.\n", encoding="utf-8")
        (self.directory / "parts" / "50-calculations.md").write_text(
            "::: calc\nRun 1: V = 20.60 - 0.00 = {ans:2dp} mL.\\\nC_EDTA = 0.4179 * 0.05000 / (100.09 * 0.5000 * V / 1000) = {ans} M\n:::\n",
            encoding="utf-8")
        done = self.build("report.md", "-e", "lualatex")
        self.assertTrue((self.directory / "report.pdf").exists(), done.stdout + done.stderr)
        text = words(self.directory / "report.pdf")
        self.assertIn("The standardised molarity is 0.02027 M.", text)
        self.assertIn("Run 1: V = 20.60 - 0.00 = 20.60 mL.", text)
        self.assertNotIn("{ans", text)

    def test_a_span_in_a_part_reaches_the_build(self):
        (self.directory / "report.md").write_text("---\npdfmd-options:\n  parts: auto\n---\n", encoding="utf-8")
        (self.directory / "parts").mkdir()
        (self.directory / "parts" / "10-text.md").write_text("Total: `40 + 2`{=} units.\n", encoding="utf-8")
        done = self.build("report.md", "-e", "lualatex")
        self.assertTrue((self.directory / "report.pdf").exists(), done.stdout + done.stderr)
        self.assertIn("Total: 42 units.", words(self.directory / "report.pdf"))


if __name__ == "__main__":
    unittest.main()
