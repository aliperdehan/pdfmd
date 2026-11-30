"""v3.29.16: universal markup, the fourth kind: centred text. <center>, <div align="center">, ::: center, \\begin{center}."""

from __future__ import annotations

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

from pandoc_support import ODF, office_markup  # noqa: E402

PANDOC = shutil.which("pandoc")
FILTER = ROOT / "lib" / "pdfmd_lua" / "markup.lua"

SOURCE = """\
Before.

<center>

Centred para

</center>

<div align="center">

A div

</div>

::: center
Colon div
:::

\\begin{center}

tex centred

\\end{center}

<div style="text-align: center">

Styled

</div>

After.
"""


def convert(writer: str, enabled: str = "center", text: str = SOURCE) -> tuple[str, str]:
    done = subprocess.run([PANDOC, "-f", "markdown", "-t", writer, "--lua-filter", str(FILTER), "-M", f"pdfmd-markup={enabled}"],
                          input=text, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout, done.stderr


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Filter(unittest.TestCase):
    def test_latex_gets_one_environment_per_spelling(self):
        out, _ = convert("latex")
        self.assertEqual(out.count("\\begin{center}"), 5)
        self.assertEqual(out.count("\\end{center}"), 5)
        for word in ("Centred para", "A div", "Colon div", "tex centred", "Styled"):
            self.assertIn(word, out)

    def test_typst_gets_an_align_block_per_spelling(self):
        out, _ = convert("typst")
        self.assertEqual(out.count("#align(center)["), 5)
        for word in ("Centred para", "tex centred", "Styled"):
            self.assertIn(word, out)

    def test_html_gets_a_text_align_div_and_loses_no_raw_tex_text(self):
        out, _ = convert("html5")
        self.assertEqual(out.count('<div style="text-align: center">'), 5)
        self.assertIn("<p>tex centred</p>", out)
        self.assertNotIn("<center>", out)

    def test_html_keeps_the_other_declarations_of_a_styled_centre_div(self):
        # v3.32.29: calc.lua's div (padding and text-align) was rebuilt as a bare text-align div, the padding lost
        styled = '<div style="padding-top: 0.75em; padding-bottom: 0.75em; text-align: center;">\n\nBox\n\n</div>\n'
        for writer in ("html5", "html4"):
            out, _ = convert(writer, text=styled)
            self.assertIn("padding-top: 0.75em; padding-bottom: 0.75em; text-align: center;", out, writer)
        latex, _ = convert("latex", text=styled)                                 # the other writers still get their own centring
        self.assertIn("\\begin{center}", latex)
        self.assertNotIn("padding", latex)

    def test_other_writers_keep_the_text(self):
        out, err = convert("markdown")
        for word in ("Centred para", "A div", "Colon div", "tex centred", "Styled"):
            self.assertIn(word, out)
        self.assertEqual(err, "")

    def test_opendocument_styles_the_centred_paragraphs(self):
        with tempfile.TemporaryDirectory() as folder:
            document, styles = office_markup(folder, SOURCE, "odt", "--markup", "centre")
            disabled, _ = office_markup(folder, SOURCE, "odt", "--no-markup")
        centered = styles.find(".//style:style[@style:name='PdfmdCenter']/style:paragraph-properties", ODF)
        self.assertIsNotNone(centered)
        self.assertEqual(centered.get(f"{{{ODF['fo']}}}text-align"), "center")
        query = ".//text:p[@text:style-name='PdfmdCenter']"
        self.assertEqual(["".join(para.itertext()) for para in document.findall(query, ODF)],
                         ["Centred para", "A div", "Colon div", "tex centred", "Styled"])
        self.assertEqual(disabled.findall(query, ODF), [])

    def test_explicit_odt_writer_finishes_centring_with_a_word_suffix(self):
        with tempfile.TemporaryDirectory() as folder:
            document, styles = office_markup(folder, SOURCE, "odt", "--markup", "centre", output_name="output.docx")
        self.assertIsNotNone(document.find(".//text:p[@text:style-name='PdfmdCenter']", ODF))
        self.assertIsNotNone(styles.find(".//style:style[@style:name='PdfmdCenter']", ODF))

    def test_only_when_the_kind_is_on(self):
        out, _ = convert("html5", enabled="toc")
        self.assertNotIn("text-align: center", out.replace('<div style="text-align: center">\n<p>Styled', ""))
        self.assertIn("<center>", out)

    def test_an_unclosed_center_is_left_alone(self):
        out, _ = convert("html5", text="<center>\n\nno end\n")
        self.assertIn("no end", out)


if __name__ == "__main__":
    unittest.main()
