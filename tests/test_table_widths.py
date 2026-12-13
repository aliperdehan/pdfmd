"""The table-width filter (pdfmd_lua/table_width.lua): `---|---` means "no opinion", unequal dashes are a choice."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
FILTER = ROOT / "lib" / "pdfmd_lua" / "table_width.lua"

LONG = ("Chooses how the columns of a pipe table share the text width when the separator row says nothing at all "
        "about them")


def widths(markdown: str, *extra: str) -> list[list]:
    """The column widths (None = natural) of every table the filter leaves."""
    done = subprocess.run(["pandoc", "-f", "markdown", "-t", "json", "--lua-filter", str(FILTER), *extra],
                          input=markdown, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    found = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("t") == "Table":
                found.append([None if spec[1] == {"t": "ColWidthDefault"} else spec[1]["c"]
                              for spec in node["c"][2]])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(done.stdout))
    return found


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Auto(unittest.TestCase):
    def test_equal_dashes_under_long_prose_give_the_prose_the_room(self):
        [(key, what, example)] = widths(
            f"| Key | What it does | Example |\n|---|---|---|\n| `table-widths` | {LONG} | `auto` |\n"
            "| `x` | short | `keep` |\n")
        self.assertAlmostEqual(key + what + example, 1.0, places=6)
        self.assertGreater(what, 0.6)
        self.assertGreater(key, example * 0.9)          # the key column keeps its longest word whole

    def test_a_table_that_fits_goes_back_to_its_natural_width(self):
        [cols] = widths("| a | b |\n|---|---|\n| 1 | 2 |\n")
        self.assertEqual(cols, [None, None])
        [cols] = widths("| a | b |\n|---|---|\n| " + "x" * 40 + " | y |\n")      # long line, short cells
        self.assertEqual(cols, [None, None])

    def test_unequal_dashes_are_the_authors_choice(self):
        [cols] = widths(f"| A | B |\n|--|-----------|\n| {LONG} | {LONG} |\n")
        self.assertAlmostEqual(cols[0], 2 / 13, places=6)
        self.assertAlmostEqual(cols[1], 11 / 13, places=6)

    def test_keep_leaves_even_equal_dashes_alone(self):
        text = f"| A | B |\n|---|---|\n| {LONG} | ok |\n"
        [cols] = widths(text, "-M", "pdfmd-column-widths=keep")
        self.assertEqual(cols, [0.5, 0.5])
        [cols] = widths("---\npdfmd-options:\n  column-widths: keep\n---\n\n" + text)
        self.assertEqual(cols, [0.5, 0.5])
        [cols] = widths(text)
        self.assertGreater(cols[0], 0.7)

    def test_a_wide_table_without_dashes_to_go_by_is_still_rescued(self):
        words = " ".join(["word"] * 30)
        [cols] = widths(f"A | B\n--|--\n{words} | {words}\n\n")
        self.assertIsNotNone(cols[0])

    def test_the_height_is_what_is_minimised(self):
        # one column of long text next to two of medium text: the long one is widest, none is starved
        a, b, c = " ".join(["alpha"] * 12), " ".join(["beta"] * 5), " ".join(["gamma"] * 5)
        [(x, y, z)] = widths(f"| A | B | C |\n|---|---|---|\n| {a} | {b} | {c} |\n| {a} | {b} | {c} |\n")
        self.assertGreater(x, y)
        self.assertGreater(x, z)
        self.assertGreater(min(x, y, z), 0.1)


def pandoc_version() -> tuple:
    if not shutil.which("pandoc"):
        return (0,)                                   # read when the decorators run, before any skip
    out = subprocess.run(["pandoc", "--version"], capture_output=True, text=True, encoding="utf-8").stdout.split()[1]
    return tuple(int(part) for part in out.split(".")[:3])


# a chosen table (1 : 12 : 6 dashes) whose first column is a few characters wide but holds "Immediate"
NARROW = (f"| Type | What it is | Example |\n|-|------------|------|\n"
          f"| Immediate | {LONG} | tablets, patches |\n| Targeted | short | carriers |\n")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Modes(unittest.TestCase):
    """v3.31.0: `column-word-floor` and the `force` mode of `column-widths`, global, per document and per table."""

    def test_a_chosen_column_too_narrow_for_its_longest_word_is_widened_to_it(self):
        [cols] = widths(NARROW)
        self.assertAlmostEqual(sum(cols), 1.0, places=6)
        self.assertGreaterEqual(cols[0] * (95 - 3 * 3), 9 - 1e-6)       # "Immediate" fits whole
        self.assertGreater(cols[1], cols[2])                           # the others keep their order

    def test_a_chosen_table_that_already_fits_is_left_exactly_as_written(self):
        [cols] = widths(f"| A | B |\n|----------|-----------|\n| {LONG} | several ordinary words that fit |\n")
        self.assertAlmostEqual(cols[0], 10 / 21, places=9)
        self.assertAlmostEqual(cols[1], 11 / 21, places=9)

    def test_the_longest_protected_word_is_a_setting(self):
        [default] = widths(NARROW)
        [small] = widths(NARROW, "-M", "pdfmd-column-word-floor-limit=4")          # "Immediate" (9) is longer than the limit
        self.assertAlmostEqual(small[0], 1 / 19, places=6)
        self.assertGreater(default[0], small[0])
        [same] = widths(NARROW, "-M", "pdfmd-column-word-floor-limit=9")
        self.assertEqual(same, default)

    def test_the_older_names_still_work(self):
        [cols] = widths(NARROW, "-M", "pdfmd-table-word-floor=off")
        self.assertAlmostEqual(cols[0], 1 / 19, places=6)
        [cols] = widths(NARROW, "-M", "pdfmd-table-widths=keep")
        self.assertAlmostEqual(cols[0], 1 / 19, places=6)

    def test_the_floor_can_be_switched_off_everywhere(self):
        for extra in (["-M", "pdfmd-column-word-floor=off"],):
            [cols] = widths(NARROW, *extra)
            self.assertAlmostEqual(cols[0], 1 / 19, places=6)
        [cols] = widths("---\npdfmd-options:\n  column-word-floor: off\n---\n\n" + NARROW)
        self.assertAlmostEqual(cols[0], 1 / 19, places=6)

    def test_the_document_wins_over_the_global_setting(self):
        [cols] = widths("---\npdfmd-options:\n  column-word-floor: on\n---\n\n" + NARROW, "-M", "pdfmd-column-word-floor=off")
        self.assertGreater(cols[0], 1 / 19)

    def test_document_floor_alias_wins_over_the_global_canonical_key(self):
        text = "---\npdfmd-options: {table-word-floor: off}\n---\n\n" + NARROW
        [cols] = widths(text, "-M", "pdfmd-column-word-floor=on")
        self.assertAlmostEqual(cols[0], 1 / 19, places=6)

    def test_keep_means_exactly_as_written_without_the_floor(self):
        [cols] = widths(NARROW, "-M", "pdfmd-column-widths=keep")
        self.assertAlmostEqual(cols[0], 1 / 19, places=6)

    def test_force_ignores_unequal_dashes(self):
        text = f"| A | B |\n|--|-----------|\n| {LONG} | ok |\n"
        [cols] = widths(text, "-M", "pdfmd-column-widths=force")
        self.assertGreater(cols[0], 0.6)                               # the dashes said 2 : 11
        [cols] = widths("---\npdfmd-options:\n  column-widths: force\n---\n\n" + text)
        self.assertGreater(cols[0], 0.6)

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_one_table_can_say_so_after_its_caption(self):
        [cols] = widths(NARROW + "\n: Caption {word-floor=off}\n")
        self.assertAlmostEqual(cols[0], 1 / 19, places=6)
        text = f"| A | B |\n|--|-----------|\n| {LONG} | ok |\n\n: Caption {{widths=force}}\n"
        [cols] = widths(text)
        self.assertGreater(cols[0], 0.6)
        [cols] = widths(text.replace("force", "keep"), "-M", "pdfmd-column-widths=force")
        self.assertAlmostEqual(cols[0], 2 / 13, places=6)


class Config(unittest.TestCase):
    def test_the_global_settings_reach_the_filter(self):
        import pdfmd
        from unittest import mock
        with mock.patch.object(pdfmd, "config_options", lambda *a: {"column-widths": "Force", "column-word-floor": False}):
            args = pdfmd.width_filter_args(Path("f.lua"))
        self.assertEqual(args[2:], ["-M", "pdfmd-column-widths=force", "-M", "pdfmd-column-word-floor=off"])
        with mock.patch.object(pdfmd, "config_options", lambda *a: {"table-widths": "Force", "table-word-floor": False}):   # the older names
            self.assertEqual(pdfmd.width_filter_args(Path("f.lua"))[2:], args[2:])
        with mock.patch.object(pdfmd, "config_options", lambda *a: {"column-widths": "sideways"}):
            self.assertEqual(len(pdfmd.width_filter_args(Path("f.lua"))), 2)

    def test_the_config_supplies_the_fallback_budget(self):
        import pdfmd
        from unittest import mock
        with mock.patch.object(pdfmd, "config_options", return_value={"table-chars": "120"}):
            self.assertIn("pdfmd-table-chars-fallback=120", pdfmd.width_filter_args(FILTER))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class CharacterBudget(unittest.TestCase):
    TEXT = "| A | B |\n|---|---|\n| " + " ".join(["abcd"] * 16) + " | short |\n"

    def build(self, front="", *options, writer="latex", linked="", body=None, files=None):
        return export_table(self, body or self.TEXT, front, *options, writer=writer, linked=linked, files=files)

    def test_paper_margins_and_font_size_determine_when_a_table_wraps(self):
        layout = "papersize: a4\nfontsize: 12pt\ngeometry: margin=1in"
        for front, options, wrap in (
            (layout, (), True),
            (layout, ("-V", "fontsize=10pt"), False),
            (layout, ("-V", "geometry:left=15mm,right=20mm"), False),
            ("fontsize: 12pt", ("--paper", "a4,landscape"), False),
            ("fontsize: 12pt\nmargin: {x: 1in}", ("--paper", "a5"), True),
        ):
            with self.subTest(front=front, options=options):
                tex, _ = self.build(front, *options)
                self.assertEqual(r"\real{" in tex, wrap)

    def test_linked_layout_and_beamer_use_their_own_widths(self):
        tex, log = self.build(linked="papersize: a4\nfontsize: 12pt\ngeometry: margin=1in\n")
        self.assertIn("pdfmd-table-chars=83", log)
        self.assertIn(r"\real{", tex)
        _, log = self.build(writer="beamer")
        self.assertIn("pdfmd-table-chars=61", log)

    def test_paper_budget_follows_the_pagesize_alias_switch(self):
        front = "pagesize: a5\ngeometry: margin=1in"
        tex, log = self.build(front)
        self.assertIn("pdfmd-table-chars=61", log)
        self.assertIn(r"\real{", tex)
        tex, log = self.build(front, "--no-auto", "papersize")
        self.assertIn("pdfmd-table-chars=104", log)
        self.assertNotIn(r"\real{", tex)
        _, log = self.build(front.replace("pagesize", "papersize"), "--no-auto", "papersize")
        self.assertIn("pdfmd-table-chars=61", log)

    def test_fallback_is_used_only_when_the_layout_is_unknown(self):
        fallback = "pdfmd-options: {table-chars: 60}"
        self.assertNotIn(r"\real{", self.build(fallback)[0])
        self.assertIn(r"\real{", self.build(fallback, "--no-auto", "margin")[0])
        tex, log = self.build(fallback, "--no-auto", "tablewidth")
        self.assertNotIn("pdfmd-table-chars", log)
        self.assertIn(r"\real{0.5000}", tex)

    def test_fallback_budget_requires_decimal_digits_in_both_layers(self):
        for text, budget in (("120", 120), ("1_20", 60), ("6e1", 60)):
            with self.subTest(text=text):
                linked = "pdfmd-options: {table-chars: 60}"
                front = f"pdfmd-options: {{table-chars: '{text}'}}"
                tex, log = self.build(front, "--no-auto", "margin", linked=linked)
                self.assertIn(f"pdfmd-document-table-chars={budget}", log)
                self.assertEqual(r"\real{" in tex, budget == 60)
        for text, wraps in (("60", True), ("6_0", False), ("6e1", False)):
            with self.subTest(lua=text):
                cols = widths(self.TEXT, "-M", f"pdfmd-table-chars-fallback={text}")[0]
                self.assertEqual(cols[0] is not None, wraps)

    def test_yaml_hex_scalar_is_decoded_before_fallback_budget_validation(self):
        linked = "pdfmd-options: {table-chars: 60}"
        for value, budget in (("0x78", 120), ("'0x78'", 60)):
            with self.subTest(value=value):
                front = f"pdfmd-options: {{table-chars: {value}}}"
                tex, log = self.build(front, "--no-auto", "margin", linked=linked)
                self.assertIn(f"pdfmd-document-table-chars={budget}", log)
                self.assertEqual(r"\real{" in tex, budget == 60)

    def test_a_template_in_pandoc_defaults_uses_the_fallback_budget(self):
        files = {"layout/writer.yaml": "template: narrow.latex\n", "narrow.latex": "CUSTOM\n$body$\n",
                 "layout/plain.yaml": "standalone: true\n"}
        front = "geometry: margin=1in\npdfmd-options: {table-chars: 60}"
        for options in (("--defaults=layout/writer.yaml",), ("--defaults", "layout/writer.yaml"), ("--template=narrow.latex",)):
            with self.subTest(options=options):
                tex, log = self.build(front, *options, files=files)
                self.assertIn("CUSTOM", tex)
                self.assertNotIn("pdfmd-table-chars=", log)
                self.assertIn(r"\real{", tex)
        tex, log = self.build(front, "--defaults=layout/plain.yaml", files=files)
        self.assertIn("pdfmd-table-chars=104", log)
        self.assertNotIn(r"\real{", tex)

    def test_geometry_division_sets_the_horizontal_table_budget(self):
        for key in ("hdivide", "divide"):
            for geometry in (f"'margin=1in,{key}={{2in,4.5in,2in}}'",
                             f"['margin=1in', '{key} = {{ 2in, 4.5in, 2in }}']"):
                with self.subTest(geometry=geometry):
                    tex, log = self.build("geometry: " + geometry)
                    self.assertIn("pdfmd-table-chars=72", log)
                    self.assertIn(r"\real{", tex)
        front = "geometry: 'margin=1in,hdivide={*,4.5in,*}'\npdfmd-options: {table-chars: 60}"
        tex, log = self.build(front)
        self.assertNotIn("pdfmd-table-chars=", log)
        self.assertIn(r"\real{", tex)

    def test_a_csv_div_can_override_the_fallback(self):
        csv = f'::: {{.csv table-chars=60}}\nA,B\n{" ".join(["abcd"] * 16)},short\n:::\n'
        self.assertIn(r"\real{", self.build("", "--no-auto", "margin", body=csv)[0])
        self.assertNotIn(r"\real{", self.build(body=csv)[0])

    def test_top_level_fallback_is_read(self):
        tex, _ = self.build("table-chars: 60", "--no-auto", "margin")
        self.assertIn(r"\real{", tex)

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_one_table_can_override_the_fallback(self):
        text = self.TEXT + "\n: Caption {table-chars=60}\n"
        self.assertIsNotNone(widths(text)[0][0])
        self.assertEqual(widths(text, "-M", "pdfmd-table-chars=100"), [[None, None]])


def export_table(test, text, front="", *options, writer="latex", linked="", files=None):
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        source = root / "doc.md"
        output = root / ("out.epub" if writer.startswith("epub") else "out.tex")
        source.write_text((f"---\n{front}\n---\n\n" if front else "") + text, encoding="utf-8")
        for filename, contents in (files or {}).items():
            path = root / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")
        if linked:
            (root / "layout.yaml").write_text(linked, encoding="utf-8")
            options = ("--metadata-file", "layout.yaml", *options)
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "-v", "--to", writer,
                               "-o", str(output), str(source), *options], cwd=root, capture_output=True, encoding="utf-8")
        test.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        if writer.startswith("epub"):
            with zipfile.ZipFile(output) as archive:
                chapters = [archive.read(name).decode("utf-8") for name in archive.namelist() if name.endswith(".xhtml")]
                return "\n".join(chapters), done.stdout + done.stderr
        if writer in ("docx", "odt"):
            with zipfile.ZipFile(output) as archive:
                member = "word/document.xml" if writer == "docx" else "content.xml"
                return archive.read(member).decode("utf-8"), done.stdout + done.stderr
        return output.read_text(encoding="utf-8"), done.stdout + done.stderr


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class WriterWidths(unittest.TestCase):
    TABLE = f"| A | B | C |\n|---|---|---|\n| {LONG} | short | z |\n"
    MARKDOWN = ("--from", "markdown")

    def test_non_mapping_options_leave_default_table_widths(self):
        expected, _ = export_table(self, self.TABLE, "", *self.MARKDOWN, writer="html")
        self.assertIn("<table>", expected)
        for value in ("draft", "false", "[draft]", "17"):
            for location in ("front matter", "metadata file"):
                with self.subTest(value=value, location=location):
                    options = f"pdfmd-options: {value}"
                    front = options if location == "front matter" else ""
                    linked = options if location == "metadata file" else ""
                    html, _ = export_table(self, self.TABLE, front, *self.MARKDOWN, writer="html", linked=linked)
                    self.assertEqual(html, expected)

    def test_front_matter_scalar_replaces_linked_width_options_map(self):
        linked = "pdfmd-options: {column-widths: keep}"
        auto, _ = export_table(self, self.TABLE, "", *self.MARKDOWN, writer="html")
        keep, _ = export_table(self, self.TABLE, "", *self.MARKDOWN, writer="html", linked=linked)
        mixed, log = export_table(self, self.TABLE, "pdfmd-options: false", *self.MARKDOWN,
                                writer="html", linked=linked)
        self.assertIn("<table>", auto)
        self.assertNotIn("<colgroup>", auto)
        self.assertIn("<colgroup>", keep)
        self.assertEqual(mixed, auto)
        self.assertIn("scalar pdfmd-options hides linked table settings (column-widths)", log)
        self.assertIn("remove it to inherit them", log)

    def test_equal_dashes_leave_widths_to_each_writer(self):
        with self.subTest(writer="html"):
            html, _ = export_table(self, self.TABLE, "", *self.MARKDOWN, writer="html")
            self.assertNotIn("<colgroup>", html)
        if pandoc_version() >= (3, 13):  # the older Typst writer can already omit the widths
            with self.subTest(writer="typst"):
                typst, _ = export_table(self, self.TABLE, "", *self.MARKDOWN, writer="typst")
                self.assertRegex(typst, r"\bcolumns:\s*3\b")
        for writer, pattern in (("docx", r'<w:gridCol\b[^>]*\bw:w="(\d+)"'),
                                ("odt", r'\bstyle:rel-column-width="(\d+)\*"')):
            with self.subTest(writer=writer):
                front = "pdfmd-options: {odt: {engine: pandoc}}" if writer == "odt" else ""
                xml, _ = export_table(self, self.TABLE, front, *self.MARKDOWN, writer=writer)
                wide, short, narrow = map(int, re.findall(pattern, xml))
                self.assertGreater(wide, short)
                self.assertGreater(short, narrow)

    def test_epub_restores_writer_defaults_and_respects_explicit_widths(self):
        chosen = self.TABLE.replace("|---|---|---|", "|------|---|---|")
        for writer in ("epub", "epub2", "epub3"):
            with self.subTest(writer=writer):
                xhtml, _ = export_table(self, self.TABLE, "", *self.MARKDOWN, writer=writer)
                self.assertIn("<table>", xhtml)
                self.assertNotIn("<colgroup>", xhtml)
        for text, front, extra in ((chosen, "", ()), (self.TABLE, "pdfmd-options: {column-widths: keep}", ()),
                                   (self.TABLE, "", ("--no-auto", "tablewidth"))):
            with self.subTest(front=front, extra=extra, chosen=text == chosen):
                xhtml, _ = export_table(self, text, front, *self.MARKDOWN, *extra, writer="epub")
                self.assertIn("<colgroup>", xhtml)

    def test_column_width_choices_and_opt_out_are_respected(self):
        chosen = self.TABLE.replace("|---|---|---|", "|------|---|---|")
        nearly_equal = self.TABLE.replace("|---|---|---|", "|" + "-" * 100 + "|" + "-" * 101 + "|" + "-" * 100 + "|")
        csv = '::: {.csv widths="1,1,1"}\nA,B,C\nlong text,short,z\n:::\n'
        grid = "+---------+---------+\n| A       | B       |\n+=========+=========+\n| a       | b       |\n+---------+---------+\n"
        for text, front, extra in (
            (chosen, "", ()),
            (nearly_equal, "", ()),
            (csv, "", ()),
            (grid, "", ()),
            (self.TABLE, "pdfmd-options: {column-widths: keep}", ()),
            (self.TABLE, "", ("--no-auto", "tablewidth")),
        ):
            with self.subTest(text=text, front=front, extra=extra):
                html, _ = export_table(self, text, front, *self.MARKDOWN, *extra, writer="html")
                self.assertIn("<colgroup>", html)

    def test_equal_repaired_dashes_keep_alignment_and_explicit_percentages(self):
        text = self.TABLE.replace("|---|---|---|", "|:––– + :–––: + –––:|")
        html, _ = export_table(self, text, "", *self.MARKDOWN, writer="html")
        self.assertNotIn("<colgroup>", html)
        for alignment in ("left", "center", "right"):
            self.assertIn(f"text-align: {alignment}", html)
        html, _ = export_table(self, self.TABLE + '\n{widths="20% * *"}\n', "", *self.MARKDOWN, writer="html")
        self.assertRegex(html, r'<col style="width:\s*20%')

    def test_document_width_alias_wins_over_global_canonical_mode(self):
        with tempfile.TemporaryDirectory() as name:
            config = Path(name) / "global.yaml"
            config.write_text("options: {column-widths: auto}\n", encoding="utf-8")
            with patch.dict(os.environ, PDFMD_CONFIG=str(config)):
                keep = "pdfmd-options: {table-widths: ' Keep '}"
                html, _ = export_table(self, self.TABLE, keep, *self.MARKDOWN, writer="html")
                self.assertIn("<colgroup>", html)
                tex, _ = export_table(self, self.TABLE, keep, *self.MARKDOWN)
                self.assertEqual(re.findall(r"\\real\{([0-9.]+)\}", tex), ["0.3333"] * 3)
                auto = "pdfmd-options: {column-widths: auto, table-widths: keep}"
                html, _ = export_table(self, self.TABLE, auto, *self.MARKDOWN, writer="html")
                self.assertNotIn("<colgroup>", html)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class RowSpacing(unittest.TestCase):
    LONG_TABLE = f"| A | B |\n|---|---|\n| row | {LONG} {LONG} |\n"
    SHORT_TABLE = "| Narrow | B |\n|---|---|\n| 1 | 2 |\n"
    SPACED = "pdfmd-options: {table-style: spaced}"
    ADJUST = r"\renewcommand{\arraystretch}"

    def test_spacing_is_opt_in_local_to_a_wrapping_latex_table_and_adjustable(self):
        body = self.LONG_TABLE + "\n" + self.SHORT_TABLE
        self.assertNotIn(self.ADJUST, export_table(self, body)[0])
        spaced, _ = export_table(self, body, self.SPACED)
        group = spaced.split("\\begingroup\n" + self.ADJUST + "{1.4}", 1)
        self.assertEqual(len(group), 2)
        wrapped, end, rest = group[1].partition(r"\endgroup")
        self.assertTrue(end)
        self.assertEqual(wrapped.count(r"\begin{longtable}"), 1)
        self.assertIn(r"\end{longtable}", wrapped)
        self.assertNotIn("Narrow", wrapped)
        self.assertIn("Narrow", rest)
        self.assertEqual(spaced.count(self.ADJUST), 1)
        tuned, _ = export_table(self, body, "pdfmd-options: {table-style: ' Spaced ', table-row-spacing: 1.6}")
        self.assertIn(self.ADJUST + "{1.6}", tuned)
        off, _ = export_table(self, body, self.SPACED, "--no-auto", "tablewidth")
        self.assertNotIn(self.ADJUST, off)

    def test_csv_divs_can_override_the_style_and_spacing_with_fixed_widths(self):
        csv = f'::: {{.csv widths="1,1" table-style=spaced table-row-spacing=1.7}}\nA,B\nrow,{LONG}\n:::\n'
        self.assertIn(self.ADJUST + "{1.7}", export_table(self, csv)[0])
        self.assertNotIn(self.ADJUST, export_table(self, csv.replace("spaced", "off"), self.SPACED)[0])

    def test_folder_row_style_overrides_global_and_yields_to_the_document(self):
        files = {".pdfmd/config.yaml": "options: {table-style: ' SPACED ', table-row-spacing: 1.6}\n"}
        with tempfile.TemporaryDirectory() as name:
            config = Path(name) / "global.yaml"
            config.write_text("options: {table-style: off, table-row-spacing: 2}\n", encoding="utf-8")
            with patch.dict(os.environ, PDFMD_CONFIG=str(config)):
                tex, _ = export_table(self, self.LONG_TABLE, files=files)
                self.assertIn(self.ADJUST + "{1.6}", tex)
                disabled = "pdfmd-options: {table-style: off}"
                self.assertNotIn(self.ADJUST, export_table(self, self.LONG_TABLE, disabled, files=files)[0])
                self.assertNotIn(self.ADJUST, export_table(self, self.LONG_TABLE)[0])

    def test_folder_table_settings_outrank_global_metadata(self):
        with tempfile.TemporaryDirectory() as name:
            config = Path(name) / "config.yaml"
            config.write_text("options: {}\n", encoding="utf-8")
            config.with_name("metadata.yaml").write_text(
                "pdfmd-options: {table-style: spaced, table-row-spacing: 2, table-chars: 60}\n", encoding="utf-8")
            with patch.dict(os.environ, PDFMD_CONFIG=str(config)):
                for setting, sample, expected, excluded in (
                    ("table-style: off", self.LONG_TABLE, "", self.ADJUST),
                    ("table-style: spaced, table-row-spacing: 1.6", self.LONG_TABLE,
                     self.ADJUST + "{1.6}", self.ADJUST + "{2}"),
                    ("table-chars: 120", CharacterBudget.TEXT, "", r"\real{"),
                ):
                    with self.subTest(setting=setting):
                        files = {".pdfmd/config.yaml": "options: {" + setting + "}\n"}
                        tex, _ = export_table(self, sample, "", "--no-auto", "margin", files=files)
                        if expected:
                            self.assertIn(expected, tex)
                        self.assertNotIn(excluded, tex)

    def test_invalid_folder_table_settings_yield_to_global_metadata(self):
        with tempfile.TemporaryDirectory() as name:
            config = Path(name) / "config.yaml"
            config.write_text("options: {}\n", encoding="utf-8")
            config.with_name("metadata.yaml").write_text(
                "pdfmd-options: {table-style: spaced, table-row-spacing: 2, table-chars: 60}\n",
                encoding="utf-8")
            with patch.dict(os.environ, PDFMD_CONFIG=str(config)):
                for setting, sample, expected in (
                    ("table-style: []", self.LONG_TABLE, self.ADJUST + "{2}"),
                    ("table-row-spacing: 0.5", self.LONG_TABLE, self.ADJUST + "{2}"),
                    ("table-chars: 55.5", CharacterBudget.TEXT, r"\real{"),
                ):
                    with self.subTest(setting=setting):
                        files = {".pdfmd/config.yaml": "options: {" + setting + "}\n"}
                        tex, _ = export_table(self, sample, "", "--no-auto", "margin", files=files)
                        self.assertIn(expected, tex)

    def test_top_level_row_style_follows_metadata_precedence(self):
        spaced = "table-style: ' Spaced '\ntable-row-spacing: 1.6"
        disabled = "pdfmd-options: {table-style: off}"
        for front, linked in ((spaced, ""), ("", spaced), (spaced, disabled)):
            with self.subTest(front=front, linked=linked):
                tex, _ = export_table(self, self.LONG_TABLE, front, linked=linked)
                self.assertIn(self.ADJUST + "{1.6}", tex)
        tex, _ = export_table(self, self.LONG_TABLE, spaced + "\n" + disabled)
        self.assertNotIn(self.ADJUST, tex)

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_a_caption_can_opt_out_and_preserves_the_table_label(self):
        body = self.LONG_TABLE + "\n: Result {#tbl:result table-style=off}\n"
        self.assertNotIn(self.ADJUST, export_table(self, body, self.SPACED, "--from", "markdown")[0])
        tex, _ = export_table(self, body.replace("table-style=off", "table-style=spaced table-row-spacing=1.5"),
                              "", "--from", "markdown")
        self.assertIn(self.ADJUST + "{1.5}", tex)
        self.assertIn(r"\label{tbl:result}", tex)

    def test_other_writers_keep_their_own_spacing(self):
        for writer in ("typst", "html"):
            with self.subTest(writer=writer):
                tex, _ = export_table(self, self.LONG_TABLE, self.SPACED, writer=writer)
                self.assertNotIn("arraystretch", tex)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class RowStyles(unittest.TestCase):
    TABLE = "| A | B | C |\n|---|---|---|\n| &c& Joined | << | last |\n| aa | bb | cc |\n"
    MARKS = {
        "latex": (r"\rowcolors{2}{}{lightgray}", r"\hrule height\arrayrulewidth"),
        "typst": ("#set table(fill: (x, y)", "#set table(stroke: (bottom: black))"),
        "html": ("background-color: lightgray", "border-bottom: thin solid currentColor"),
    }

    def test_style_spellings_in_prose_and_code_do_not_enable_the_header_merger(self):
        for text in ("This text says table-style=zebra.\n",
                     "~~~markdown\n| A | B |\n|---|---|\n| X | Y |\n\n"
                     "Table: Example {table-style=rules}\n~~~\n"):
            with self.subTest(text=text):
                tex, log = export_table(self, self.TABLE + "\n" + text, "",
                                        "--include-in-header", "real.tex", files={"real.tex": "% REAL HEADER\n"})
                self.assertIn("% REAL HEADER", tex)
                self.assertNotIn("header_merge.lua", log)
                self.assertNotIn("pdfmd-table-style-header=true", log)

    def test_zebra_rules_and_off_in_three_writers(self):
        for writer, (zebra, rules) in self.MARKS.items():
            for style, marker, absent in (("' ZeBrA '", zebra, rules), ("rules", rules, zebra), ("off", "", zebra)):
                with self.subTest(writer=writer, style=style):
                    text, _ = export_table(self, self.TABLE + "\nTable: Legible {#tbl:legible}\n",
                                           f"pdfmd-options: {{table-style: {style}}}", writer=writer)
                    self.assertIn("Legible", text)
                    self.assertIn("tbl:legible", text)
                    self.assertNotIn(absent, text)
                    if marker:
                        self.assertIn(marker, text)
                    else:
                        self.assertNotIn(rules, text)
                    if writer == "latex" and marker:
                        self.assertIn(r"\usepackage{colortbl}", text)
                    elif writer == "html":
                        self.assertIn('colspan="2"', text)
                    elif writer == "typst" and pandoc_version() >= (3, 1, 13):
                        self.assertIn("colspan: 2", text)

    def test_invalid_higher_layer_values_fall_through_in_python_and_lua(self):
        for invalid in ("[zebra]", "'zebra+rules'", "{style: zebra}"):
            with self.subTest(value=invalid):
                front = f"pdfmd-options: {{table-style: {invalid}}}"
                text, log = export_table(self, self.TABLE, front, writer="html",
                                         linked="pdfmd-options: {table-style: ' Rules '}")
                self.assertIn("ignored table-style", log)
                self.assertIn("off, spaced, zebra or rules", log)
                self.assertIn("pdfmd-document-table-style=rules", log)
                self.assertIn(self.MARKS["html"][1], text)
                done = subprocess.run(["pandoc", "-f", "markdown", "-t", "html", "--lua-filter", str(FILTER),
                                       "-M", "pdfmd-table-style=rules"],
                                      input=f"---\n{front}\n---\n\n{self.TABLE}", capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(self.MARKS["html"][1], done.stdout)
                self.assertNotIn(self.MARKS["html"][0], done.stdout)

    def test_invalid_character_budget_and_spacing_name_the_accepted_values(self):
        _, log = export_table(self, self.TABLE, "pdfmd-options: {table-chars: -1, table-row-spacing: 0}",
                              linked="pdfmd-options: {table-chars: 100, table-row-spacing: 1.4}")
        for key, valid in (("table-chars", "a positive whole number"), ("table-row-spacing", "a decimal of at least 1")):
            with self.subTest(key=key):
                self.assertIn(f"ignored {key}", log)
                self.assertIn(valid, log)

    def test_a_styled_standalone_export_keeps_a_real_header_with_extra_metadata(self):
        tex, log = export_table(
            self, self.TABLE, "pdfmd-options: {table-style: zebra, markup: false}\npdfmd-header-file-2: absent-fixture.tex",
            "--include-in-header", "real.tex", files={"real.tex": "% REAL HEADER\n"})
        for expected in ("% REAL HEADER", r"\usepackage{colortbl}", self.MARKS["latex"][0]):
            self.assertIn(expected, tex)
        self.assertIn("header_merge.lua", log)
        self.assertIn("header-file-unreadable: could not read", log)
        self.assertIn("absent-fixture.tex", log)

    def test_a_csv_div_can_override_the_style(self):
        front = "pdfmd-options: {table-style: zebra}"
        table = '::: {.csv widths="1,1" table-style=rules}\nA,B\nx,y\n:::\n'
        html, _ = export_table(self, table, front, writer="html")
        self.assertIn(self.MARKS["html"][1], html)
        self.assertNotIn(self.MARKS["html"][0], html)
        html, _ = export_table(self, table.replace("rules", "bogus"), front, writer="html")
        self.assertIn(self.MARKS["html"][0], html)
        self.assertNotIn(self.MARKS["html"][1], html)
        latex, _ = export_table(self, table, writer="latex")
        self.assertIn(r"\usepackage{colortbl}", latex)
        self.assertIn(self.MARKS["latex"][1], latex)

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_a_caption_overrides_zebra_for_one_table_without_losing_the_label(self):
        body = self.TABLE + "\nTable: Tagged {#tbl:tagged table-style=off}\n\n" + self.TABLE
        html, _ = export_table(self, body, "pdfmd-options: {table-style: zebra}", writer="html")
        # Pandoc 3.13 keeps the caption's own `table-style` as a data attribute on the table: harmless, and the label stays
        self.assertRegex(html, r'<table id="tbl:tagged"(?: data-table-style="off")?>')
        self.assertNotIn("pdfmd-table-zebra", html.split("</table>")[0])
        self.assertEqual(html.count('class="pdfmd-table-zebra"'), 1)

    def test_office_skips_styles_with_one_muteable_note(self):
        front = "pdfmd-options: {table-style: zebra, odt: {engine: pandoc}}"
        for writer in ("docx", "odt"):
            with self.subTest(writer=writer):
                body = self.TABLE + "\n" + self.TABLE
                _, log = export_table(self, body, front, writer=writer)
                self.assertEqual(log.count("NOTE  table-style:"), 1)
                _, log = export_table(self, body, front, "--mute", "table-style-office", writer=writer)
                self.assertNotIn("NOTE  table-style:", log)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Ceiling(unittest.TestCase):
    TEXT = f"| A | B | C |\n|---|---------------|---------|\n| {LONG} | ok | yes |\n"

    def test_airy_columns_give_up_room_to_the_long_cells(self):
        [cols] = widths(self.TEXT)
        self.assertAlmostEqual(sum(cols), 1)
        self.assertAlmostEqual(cols[1], (2 + 95 * 0.25) / 86)
        self.assertAlmostEqual(cols[2], (3 + 95 * 0.25) / 86)
        self.assertGreater(cols[0], 0.35)

    def test_switch_margin_and_keep(self):
        [original] = widths(self.TEXT, "-M", "pdfmd-column-widths=keep")
        for key, value in (("column-word-ceil", "off"), ("column-ceil-margin", "0"), ("column-ceil-margin", "off")):
            with self.subTest(key=key, value=value):
                self.assertEqual(widths(self.TEXT, "-M", f"pdfmd-{key}={value}"), [original])
        self.assertEqual(widths(self.TEXT, "-M", "pdfmd-column-ceil-margin=50%"),
                         widths(self.TEXT, "-M", "pdfmd-column-ceil-margin=0.5"))
        self.assertGreater(original[1], 0.5)

    def test_latex_exports_the_redistributed_fractions(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            document, output = root / "doc.md", root / "doc.tex"
            document.write_text(self.TEXT, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--from", "markdown",
                                   "--to", "latex", str(document), "-o", str(output)], cwd=root,
                                  capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            result = output.read_text(encoding="utf-8")
        shares = [float(value) for value in re.findall(r"\\real\{([0-9.]+)\}", result)]
        self.assertEqual(len(shares), 3)
        for drawn, expected in zip(shares, widths(self.TEXT, "-M", "pdfmd-table-chars=104")[0]):
            self.assertAlmostEqual(drawn, expected, delta=0.0001)
        self.assertLess(shares[1], 0.31)

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_caption_overrides_the_document(self):
        for attrs in ("word-ceil=off", "column-ceil-margin=0", "widths=keep"):
            with self.subTest(attrs=attrs):
                self.assertEqual(widths(self.TEXT + f"\n: Caption {{{attrs}}}\n"),
                                 widths(self.TEXT, "-M", "pdfmd-column-widths=keep"))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class WidthCache(unittest.TestCase):
    def test_reuses_balancing_only_for_the_same_table_and_settings(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, output = root / "doc.md", root / "out.tex"
            cache = root / "cache"
            env = {**os.environ, "XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache)}
            command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--from", "markdown", "--to", "latex",
                       "--no-stamp", "-o", str(output), str(source)]
            body = f"| A | B |\n|---|---|\n| short | {LONG} |\n"

            def build(text, *options):
                source.write_text(text, encoding="utf-8")
                done = subprocess.run([*command, *options], cwd=root, capture_output=True, encoding="utf-8", env=env)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                files = {path: path.stat().st_mtime_ns for path in cache.rglob("column-widths/*.widths")}
                shares = re.findall(r"\\real\{([0-9.]+)\}", output.read_text(encoding="utf-8"))
                self.assertEqual(len(shares), 2)
                return files, shares

            entries, shares = build(body)
            self.assertEqual(len(entries), 1)
            self.assertEqual(build(body), (entries, shares))
            [entry] = entries
            entry.write_text("bad entry", encoding="utf-8")
            repaired, same = build(body)
            self.assertEqual(set(repaired), set(entries))
            self.assertEqual(same, shares)
            self.assertNotEqual(entry.read_text(encoding="utf-8"), "bad entry")
            for text, args in ((body.replace("short", "longer"), []), (body, ["-V", "papersize:a5"]),
                               (body, ["-V", "geometry:margin=2in"]), (body, ["-V", "mainfont=Latin Modern Roman"]),
                               ("---\npdfmd-options: {column-outlier: 0}\n---\n\n" + body, [])):
                with self.subTest(args=args, text=text[:24]):
                    current, _ = build(text, *args)
                    self.assertEqual(len(set(current) - set(entries)), 1)
                    entries = current

    def test_changes_in_measured_cells_are_part_of_the_key(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            measured = root / "pdfmd" / "column-measure" / ("0" * 64 + ".json")
            measured.parent.mkdir(parents=True)
            text = f"| A | B |\n|---|---|\n| short | {LONG} |\n"
            options = ("-M", "pdfmd-column-estimate=measure", "-V", f"pdfmd-column-measurements={measured.name}",
                       "-V", f"pdfmd-width-cache-dir={root}", "-V", "pdfmd-width-cache-layout=sample",
                       "-V", f"pdfmd-measure-python={sys.executable}")
            with patch.dict(os.environ, {"XDG_CACHE_HOME": str(root), "LOCALAPPDATA": str(root)}):
                for first in (30, 45):
                    data = {"tables": {"1": {"line": 100, "sep": 2, "cells": [
                        [{"width": 5, "word": 5}, {"width": 5, "word": 5}],
                        [{"width": first, "word": 8}, {"width": 120, "word": 11}]]}}}
                    measured.write_text(json.dumps(data), encoding="utf-8")
                    self.assertEqual(widths(text, *options), widths(text, *options))
            self.assertEqual(len(list(root.glob("*.widths"))), 2)


SITES = ("| Site | pH of mucus | Clearance of mucus |\n|---|---|---|\n"
         "| Nose and lung | 5.5 to 6.5 | respiratory tract 10 min to 20 min |\n"
         "| Eye | 7.8 (slightly basic) | 5.0 min to 7.7 min |\n| Mouth | 6.2 to 7.4 | |\n"
         "| Stomach | lumen 1.0 to 2.0 to 7.0 at the epithelial surface; food changes it | GI tract 4 h to 6 h |\n"
         "| Vagina (adult) | 4.0 to 5.0 | |\n")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Outliers(unittest.TestCase):
    """v3.31.0: one very long cell does not size its column (`column-outlier`, default 2 times the next-longest cell)."""

    ROOM = 95 - 3 * 3

    def chars(self, text, *extra):
        [cols] = widths(text, *extra)
        return [round(share * self.ROOM, 1) for share in cols]

    def test_the_others_keep_their_room_and_the_outlier_wraps(self):
        site, ph, clearance = self.chars(SITES)
        self.assertGreaterEqual(clearance, 34)                         # "respiratory tract 10 min to 20 min" on one line
        self.assertGreaterEqual(site, 14)                              # "Vagina (adult)"
        self.assertLess(ph, 66)                                        # the 66-character note wraps
        off = self.chars(SITES, "-M", "pdfmd-column-outlier=0")
        self.assertGreater(off[1], ph)                                 # without the rule the note took its full width
        self.assertLess(off[2], clearance)

    def test_the_ratio_is_adjustable_and_a_higher_one_does_not_fire(self):
        self.assertEqual(self.chars(SITES, "-M", "pdfmd-column-outlier=3.5"), self.chars(SITES, "-M", "pdfmd-column-outlier=0"))
        self.assertEqual(self.chars("---\npdfmd-options:\n  column-outlier: off\n---\n\n" + SITES),
                         self.chars(SITES, "-M", "pdfmd-column-outlier=0"))

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_one_table_can_say_so_after_its_caption(self):
        self.assertEqual(self.chars(SITES + "\n: Sites {column-outlier=0}\n"), self.chars(SITES, "-M", "pdfmd-column-outlier=0"))

    def test_a_table_of_only_long_cells_is_not_judged(self):
        long = " ".join(["alpha"] * 12)
        text = "| A | B |\n|---|---|\n" + f"| {long} | {long[:-6]} |\n" * 5
        self.assertEqual(self.chars(text), self.chars(text, "-M", "pdfmd-column-outlier=0"))

    def test_a_short_column_is_not_judged(self):
        text = f"| A | B |\n|---|---|\n| x | {LONG} |\n| y | short |\n| z | tiny |\n"      # three rows only
        self.assertEqual(self.chars(text), self.chars(text, "-M", "pdfmd-column-outlier=0"))

    def test_the_config_value_reaches_the_filter(self):
        import pdfmd
        from unittest import mock
        for value, expected in ((3, "3"), ("off", "0"), ("2.5", "2.5")):
            with mock.patch.object(pdfmd, "config_options", lambda *a, v=value: {"column-outlier": v}):
                self.assertEqual(pdfmd.width_filter_args(Path("f.lua"))[2:], ["-M", f"pdfmd-column-outlier={expected}"])
        every = {"column-outlier-rows": 6, "column-outlier-length": "40", "column-word-floor-limit": 24, "column-count-raw-tex": "off"}
        with mock.patch.object(pdfmd, "config_options", lambda *a: every):
            self.assertEqual(pdfmd.width_filter_args(Path("f.lua"))[2:],
                             ["-M", "pdfmd-column-count-raw-tex=off", "-M", "pdfmd-column-outlier-rows=6",
                              "-M", "pdfmd-column-outlier-length=40", "-M", "pdfmd-column-word-floor-limit=24"])
        with mock.patch.object(pdfmd, "config_options", lambda *a: {"column-outlier": "sideways"}):
            self.assertEqual(len(pdfmd.width_filter_args(Path("f.lua"))), 2)

    def test_the_two_limits_are_settings_not_constants(self):
        base = self.chars(SITES)
        # a column needs more rows than the table has, or the cell is shorter than the limit: nobody is an outlier
        self.assertNotEqual(self.chars(SITES, "-M", "pdfmd-column-outlier-rows=9"), base)
        self.assertNotEqual(self.chars(SITES, "-M", "pdfmd-column-outlier-length=80"), base)
        self.assertEqual(self.chars(SITES, "-M", "pdfmd-column-outlier-rows=9"), self.chars(SITES, "-M", "pdfmd-column-outlier=0"))
        self.assertEqual(self.chars(SITES, "-M", "pdfmd-column-outlier-length=80"), self.chars(SITES, "-M", "pdfmd-column-outlier=0"))
        self.assertEqual(self.chars("---\npdfmd-options:\n  column-outlier-rows: 9\n---\n\n" + SITES),
                         self.chars(SITES, "-M", "pdfmd-column-outlier=0"))

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_a_table_can_carry_the_limits_too(self):
        self.assertEqual(self.chars(SITES + "\n: Sites {column-outlier-rows=9}\n"), self.chars(SITES, "-M", "pdfmd-column-outlier=0"))


# the real table of a study guide: raw siunitx commands in the cells of the third column
SITES_TEX = SITES.replace("respiratory tract 10 min to 20 min", r"respiratory tract \SIrange{10}{20}{\minute}") \
                 .replace("5.0 min to 7.7 min", r"**\SIrange{5.0}{7.7}{\minute}**") \
                 .replace("GI tract 4 h to 6 h", r"GI tract \SIrange{4}{6}{\hour}")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class RawTex(unittest.TestCase):
    """v3.31.0, a KLUDGE until the true width estimator: raw TeX in a cell counts as about what it prints."""

    ROOM = 95 - 3 * 3

    def chars(self, text, *extra):
        [cols] = widths(text, *extra)
        return [round(share * self.ROOM, 1) for share in cols]

    def test_a_siunitx_cell_is_measured_by_what_it_prints(self):
        counted = self.chars(SITES_TEX)
        self.assertGreaterEqual(counted[2], 30)                                  # "respiratory tract 10 min to 20 min"
        plain = self.chars(SITES)                                                 # the text it prints as: a unit counts 2 characters, not 3
        self.assertLessEqual(max(abs(a - b) for a, b in zip(counted, plain)), 4)
        off = self.chars(SITES_TEX, "-M", "pdfmd-column-count-raw-tex=off")
        self.assertLess(off[2], 25)                                              # raw TeX as nothing: the column was starved

    def test_the_switch_is_per_document_and_per_table(self):
        off = self.chars(SITES_TEX, "-M", "pdfmd-column-count-raw-tex=off")
        self.assertEqual(self.chars("---\npdfmd-options:\n  column-count-raw-tex: off\n---\n\n" + SITES_TEX), off)

    @unittest.skipUnless(pandoc_version() >= (3, 8, 2), "caption attributes need Pandoc 3.8.2")
    def test_one_table_can_say_so(self):
        off = self.chars(SITES_TEX, "-M", "pdfmd-column-count-raw-tex=off")
        self.assertEqual(self.chars(SITES_TEX + "\n: Sites {count-raw-tex=off}\n"), off)

    def test_other_raw_tex_counts_its_characters_outside_command_names(self):
        word = "a" * 20
        plain = f"| A | B |\n|---|---|\n| {word} | {LONG} |\n| b | c |\n"
        raw = plain.replace(word, r"\textbf{" + word + "}")
        self.assertEqual(self.chars(raw), self.chars(plain))
        self.assertNotEqual(self.chars(raw, "-M", "pdfmd-column-count-raw-tex=off"), self.chars(plain))

class Packaging(unittest.TestCase):
    def test_the_filters_ship_as_files_in_a_package(self):
        sys.path.insert(0, str(ROOT / "lib"))
        try:
            import pdfmd_lua
        finally:
            sys.path.pop(0)
        for name in ("table_width", "csv_table"):
            self.assertTrue(pdfmd_lua.path(name).is_file(), name)
        self.assertIsNone(pdfmd_lua.path("nope"))
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"pdfmd_lua"', pyproject)
        line = next(line for line in pyproject.splitlines() if line.startswith("pdfmd_lua = ["))
        # *.cjs: katex.cjs (v3.28.11); *.typ: figure_fit.typ (v3.34.4)
        for pattern in ("*.lua", "*.tex", "*.typ", "*.cjs"):
            self.assertIn(f'"{pattern}"', line)
        self.assertTrue((pdfmd_lua.FILTERS / "katex.cjs").is_file())
        self.assertTrue((pdfmd_lua.FILTERS / "figure_fit.typ").is_file())

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_copy_without_the_package_still_builds_a_table(self):
        """Since 3.33.0 pdfmd.py needs its lib/ folder, so the copy carries lib/ and only pdfmd_lua is missing; it is blocked
        as well, since an installed pdfmd (`pip install .` in CI) has it on the path too."""
        import tempfile
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-lone-"))
        self.addCleanup(shutil.rmtree, directory, True)
        shutil.copy(ROOT / "pdfmd.py", directory / "pdfmd.py")
        skip = {"pdfmd_lua", "pdfmd_web", "__pycache__", "node_modules"}
        shutil.copytree(ROOT / "lib", directory / "lib", ignore=lambda folder, names: [name for name in names if name in skip])
        (directory / "d.md").write_text("| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
        program = ("import runpy, sys; sys.modules['pdfmd_lua'] = None; "
                   "sys.argv = ['pdfmd.py', 'd.md', '--to', 'latex', '-o', 'o.tex']; runpy.run_path('pdfmd.py', run_name='__main__')")
        done = subprocess.run([sys.executable, "-c", program], cwd=directory, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("longtable", (directory / "o.tex").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
