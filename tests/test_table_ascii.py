"""v3.31.47-52: a text table Pandoc cannot read is read as a pipe table (entry 3el): an ASCII table with no `+` at its column
boundaries (what chat models write for "a plain-text table"), its lazy forms, box-drawing tables, psql and MySQL console
output. The pure function first, then real builds to LaTeX through pdfmd."""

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

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_tables.ascii import repair_ascii_tables  # noqa: E402

RULE = "+" + "-" * 40 + "+"
SLOPPY = f"""{RULE}
| Model Name         | Origin            |
{RULE}
| Replacement Model  | Africa;           |
| (Out of Africa II) | ~200-100 ka       |
{RULE}
| Hybridization      | Africa; |
| (Brauer)           | ~100-40 ka       |
{RULE}
"""


NOTEBOOK = r"""┌─────────────────────┐
│ Episode &amp; notes │
├───────┬─────────────┤
│ **1** │ Dispersals (\~50m) │
│       │ next `a│b` │
├───────┼─────────────┤
│ 2 │ café &#x03B1; │
└───────┴─────────────┘
"""
NOTEBOOK_FLAT = " ".join(line for line in NOTEBOOK.splitlines() if "next" not in line)
HORIZONTAL_BOX = "─────────\n│ A │ B │\n─────────\n│ x │ y │\n─────────\n"


class Repair(unittest.TestCase):
    def test_the_header_is_the_first_row_and_wrapped_cell_lines_are_joined(self):
        text, repairs = repair_ascii_tables(SLOPPY)
        self.assertEqual(text.splitlines(), [
            "| Model Name | Origin |", "| --- | --- |",
            "| Replacement Model (Out of Africa II) | Africa; ~200-100 ka |",
            "| Hybridization (Brauer) | Africa; ~100-40 ka |"])
        self.assertEqual((repairs[0].line, repairs[0].columns, repairs[0].rows, repairs[0].problems), (1, 2, 2, []))

    def test_the_bars_need_not_line_up(self):
        drifting = f"{RULE}\n| a|b |\n{RULE}\n|   1 |2|\n{RULE}\n"
        self.assertEqual(repair_ascii_tables(drifting)[0].splitlines(), ["| a | b |", "| --- | --- |", "| 1 | 2 |"])

    def test_a_header_rule_makes_every_row_above_it_the_header(self):
        text = f"{RULE}\n| a | b |\n| c | d |\n+{'=' * 40}+\n| 1 | 2 |\n{RULE}\n"
        self.assertEqual(repair_ascii_tables(text)[0].splitlines(), ["| a c | b d |", "| --- | --- |", "| 1 | 2 |"])

    def test_a_row_with_another_number_of_cells_is_fitted_to_the_header_and_reported(self):
        text = f"{RULE}\n| a | b | c |\n{RULE}\n| 1 | 2 |\n{RULE}\n| 1 | 2 | 3 | 4 |\n{RULE}\n"
        fixed, repairs = repair_ascii_tables(text)
        self.assertEqual(fixed.splitlines(), ["| a | b | c |", "| --- | --- | --- |", "| 1 | 2 |  |", "| 1 | 2 | 3 |"])
        self.assertEqual(len(repairs[0].problems), 2)
        self.assertIn("padded", repairs[0].problems[0])
        self.assertIn("cut", repairs[0].problems[1])

    def test_an_escaped_bar_stays_in_its_cell(self):
        text = f"{RULE}\n| a | b |\n{RULE}\n| x \\| y | z |\n{RULE}\n"
        self.assertEqual(repair_ascii_tables(text)[0].splitlines()[-1], "| x \\| y | z |")

    def test_text_around_the_table_is_kept_and_a_blank_line_is_put_between(self):
        text, _ = repair_ascii_tables(f"before\n{SLOPPY}after\n")
        lines = text.splitlines()
        self.assertEqual(lines[0:2], ["before", ""])
        self.assertEqual(lines[-2:], ["", "after"])

    def test_two_tables_in_one_document(self):
        text, repairs = repair_ascii_tables(f"{SLOPPY}\nmiddle\n\n{SLOPPY}")
        self.assertEqual([repair.line for repair in repairs], [1, 13])
        self.assertIn("middle", text)

    def test_a_crlf_file_keeps_its_line_ends(self):
        text, repairs = repair_ascii_tables(SLOPPY.replace("\n", "\r\n"))
        self.assertTrue(repairs)
        self.assertNotIn("\r\r", text)
        self.assertTrue(all(line.endswith("\r") for line in text.split("\n")[:-1]))

    def test_nothing_is_touched_that_is_not_such_a_table(self):
        real = "+---+---+\n| a | b |\n+===+===+\n| 1 | 2 |\n+---+---+\n"            # a Pandoc grid table: an inner +
        one_column = f"{RULE}\n| just one cell |\n{RULE}\n| and another |\n{RULE}\n"   # a grid table of one column
        for text in (real, one_column, "+---+\n", "no table here\n", f"{RULE}\n| a | b |\n"):
            self.assertEqual(repair_ascii_tables(text), (text, []), text)

    def test_nothing_is_touched_in_code_comments_or_front_matter(self):
        fenced = f"```\n{SLOPPY}```\n"
        tilde = f"~~~text\n{SLOPPY}~~~\n"
        indented = "".join("    " + line + "\n" for line in SLOPPY.splitlines())
        comment = f"<!--\n{SLOPPY}-->\n"
        front = f"---\nnote: |\n{SLOPPY}---\n\nbody\n"
        for text in (fenced, tilde, indented, comment, front):
            self.assertEqual(repair_ascii_tables(text), (text, []), text)

    def test_fences_after_pipe_tables_are_left_verbatim(self):
        for fence in ("```", "~~~~~"):
            for prefix in ("", "    "):
                text = ("| A | B |\n|---|---|\n| 1 | 2 |\n" +
                        prefix + fence + "\n\n" + SLOPPY + prefix + fence + "\n")
                if prefix:
                    text = "- item\n\n" + text
                with self.subTest(fence=fence, prefix=prefix):
                    self.assertEqual(repair_ascii_tables(text), (text, []))

    def test_a_table_after_a_closed_fence_is_repaired(self):
        text, repairs = repair_ascii_tables(f"```\ncode\n```\n\n{SLOPPY}")
        self.assertEqual(len(repairs), 1)
        self.assertTrue(text.startswith("```\ncode\n```\n\n| Model Name"))


class Forms(unittest.TestCase):
    def table(self, text: str):
        fixed, repairs = repair_ascii_tables(text)
        return fixed.splitlines(), repairs

    def test_the_lazy_ascii_forms(self):
        for text in ("+-+\n1 | 2\n+-+\n3 | 4\n+-+\n", "+-+\n1 | 2\n3 | 4\n+-+\n"):
            lines, repairs = self.table(text)
            self.assertEqual(lines, ["| 1 | 2 |", "| --- | --- |", "| 3 | 4 |"], text)
            self.assertEqual(repairs[0].kind, "ascii")

    def test_without_borders_between_the_rows_an_empty_first_cell_continues_the_row(self):
        text = f"{RULE}\n| h1 | h2 |\n+{'=' * 40}+\n| a | b |\n|   | more |\n| c | d |\n{RULE}\n"
        self.assertEqual(self.table(text)[0], ["| h1 | h2 |", "| --- | --- |", "| a | b more |", "| c | d |"])

    def test_a_lazy_table_must_be_closed_by_a_border(self):
        for text in ("+-+\n1 | 2\n3 | 4\n", "text\n1 | 2\n+-+\n"):
            self.assertEqual(repair_ascii_tables(text), (text, []), text)

    def test_box_drawing_tables(self):
        thin = "┌────┬────┐\n│ id │ nm │\n├────┼────┤\n│ 1  │ a  │\n├────┼────┤\n│ 2  │ b  │\n└────┴────┘\n"
        rich = "┏━━━━┳━━━━┓\n┃ id ┃ nm ┃\n┡━━━━╇━━━━┩\n│ 1  │ a  │\n│ 2  │ b  │\n└────┴────┘\n"
        double = "╔════╦════╗\n║ id ║ nm ║\n╠════╬════╣\n║ 1  ║ a  ║\n╠════╬════╣\n║ 2  ║ b  ║\n╚════╩════╝\n"
        for text in (thin, rich, double):
            lines, repairs = self.table(text)
            self.assertEqual(lines, ["| id | nm |", "| --- | --- |", "| 1 | a |", "| 2 | b |"], text)
            self.assertEqual(repairs[0].kind, "box")

    def test_horizontal_unicode_box_corpus_matches_the_old_repair(self):
        box = HORIZONTAL_BOX
        expected = "| A | B |\n| --- | --- |\n| x | y |\n"
        for source, pipe in (
            (box, expected),
            (box.replace(" │\n", "\n"), expected),
            (box.replace("─────────", "────┼────"), expected),
            (box.replace("│ x", "─────────\n│ x"), expected),
            (box.replace("B │\n─────────\n", "B │\n━━━━━━━━━\n"), expected),
            (box.replace("B │\n─────────\n", "B │\n"), expected),
            (box.replace("│ x", "│ x|z"), expected.replace("x", r"x\|z")),
            (box.replace("│ x │ y │", "│ x │ y │\n│   │ tail │"), expected.replace("y", "y tail")),
            (box.replace("│ A │ B │", "│ Title │"), "| Title |\n| --- |\n| x |\n"),
            (box.replace("\n", "\r\n"), expected.replace("\n", "\r\n")),
        ):
            with self.subTest(source=source):
                fixed, repairs = repair_ascii_tables(source, reader="markdown", boxes_only=True)
                self.assertEqual(fixed, pipe)
                self.assertEqual([repair.kind for repair in repairs], ["box"])
                if "Title" in source:
                    self.assertEqual(repairs[0].problems, ["row 1 has 2 cells, the header 1 (cut)"])

    def test_horizontal_unicode_box_masks_and_unrecognised_forms(self):
        box = HORIZONTAL_BOX
        for source in (
            box.replace("\n│ ", "\n"),
            box.replace("\n│ ", "\n").replace(" │\n", "\n"),
            box.replace("│", "|"),
            box.replace("│", " "),
            box.replace(" │ ", "   "),
            " ".join(box.splitlines()) + "\n",
            box + "│ unclosed │\n",
            box.replace("─────────", "---"),
            "```\n" + box + "```\n",
            "> > - Item\n> >\n" + "".join("> >       " + line + "\n" for line in box.splitlines()),
        ):
            with self.subTest(source=source):
                self.assertEqual(repair_ascii_tables(source, reader="gfm", boxes_only=True), (source, []))

    def test_a_box_title_sets_the_span_and_keeps_body_cells(self):
        for source in (NOTEBOOK, NOTEBOOK_FLAT):
            with self.subTest(source=source):
                lines, repairs = self.table(source)
                self.assertEqual(len(repairs), 1)
                self.assertEqual((repairs[0].columns, repairs[0].rows, repairs[0].problems), (2, 2, []))
                self.assertEqual(lines[0], "| Episode &amp; notes | << |")
                self.assertEqual(lines[-1], "| 2 | café &#x03B1; |")
        self.assertIn("Dispersals (\\~50m) next `a│b`", self.table(NOTEBOOK)[0][2])

    def test_flattening_a_wrapped_row_keeps_each_cells_continuation(self):
        flat = " ".join(NOTEBOOK.splitlines())
        lines, repairs = self.table(flat)
        self.assertEqual(lines, self.table(NOTEBOOK)[0])
        self.assertEqual(len(repairs), 1)

    def test_flattened_last_row_wrap_keeps_both_nonempty_first_cells(self):
        for edge, middle, bottom, side in (("┌─┬─┐", "├─┼─┤", "└─┴─┘", "│"), ("+-+-+", "+-+-+", "+-+-+", "|")):
            row = f"{side} left {side} right {side} {side} continued {side} tail {side}"
            text = f"{edge} {side} A {side} B {side} {middle} {row} {bottom}\n"
            with self.subTest(side=side):
                lines, repairs = self.table(text)
                self.assertEqual(lines, ["| A | B |", "| --- | --- |", "| left continued | right tail |"])
                self.assertEqual(repairs[0].rows, 1)

    def test_mixed_endings_keep_scanner_positions_and_untouched_lines(self):
        text = "Before\n\n┌─┬─┐\r\n│ A │ B │\n├─┼─┤\r\n│ x │ y │\n└─┴─┘\r\n\nAfter\r\n"
        result, repairs = repair_ascii_tables(text, reader="markdown", boxes_only=True)
        self.assertEqual(result, "Before\n\n| A | B |\r\n| --- | --- |\r\n| x | y |\r\n\nAfter\r\n")
        self.assertEqual([repair.line for repair in repairs], [3])
        text = "┌─┬─┐\r\n│ A │ B │\n└─┴─┘"
        self.assertEqual(repair_ascii_tables(text, boxes_only=True)[0], "| A | B |\r\n| --- | --- |")

    def test_heavy_double_and_flat_ascii_boxes_have_the_same_title(self):
        variants = (
            str.maketrans("┌─┐│├┬┤┼└┴┘", "┏━┓┃┣┳┫╋┗┻┛"),
            str.maketrans("┌─┐│├┬┤┼└┴┘", "╔═╗║╠╦╣╬╚╩╝"),
            str.maketrans("┌─┐│├┬┤┼└┴┘", "+-+|+++++++"),
        )
        for variant in variants:
            text = NOTEBOOK_FLAT.translate(variant)
            with self.subTest(text=text):
                self.assertEqual(self.table(text)[0], self.table(NOTEBOOK_FLAT)[0])
        self.assertEqual(self.table("┌───┐ │ Only │ └───┘")[0], ["| Only |", "| --- |"])

    def test_consecutive_box_tables_are_separate_inside_nested_quotes_and_lists(self):
        quoted = lambda box: "\r\n".join("> > " + line for line in box.splitlines()) + "\r\n"
        source = quoted(NOTEBOOK) + quoted(NOTEBOOK_FLAT)
        lines, repairs = self.table(source)
        self.assertEqual([repair.line for repair in repairs], [1, 9])
        self.assertEqual(lines.count("> > | Episode &amp; notes | << |"), 2)
        fixed, _ = repair_ascii_tables(source)
        self.assertNotIn("\n", fixed.replace("\r\n", ""))
        source = "- " + NOTEBOOK.replace("\n", "\n  ").rstrip() + "\n"
        lines, repairs = self.table(source)
        self.assertEqual(len(repairs), 1)
        self.assertEqual(lines[0], "- | Episode &amp; notes | << |")
        self.assertTrue(all(line.startswith("  |") for line in lines[1:]))

    def test_flat_boxes_require_matching_corners_and_cells_outside_literal_blocks(self):
        for text in (
            "`" + NOTEBOOK_FLAT + "`",
            "A sentence with │ a │ b │ and a border └───────┴───────┘.",
            NOTEBOOK_FLAT.replace("┘", "┐"),
            NOTEBOOK_FLAT.replace("│ 2 │", "│ 2 "),
            NOTEBOOK_FLAT + " in the prose",
            "> ~~~\r\n>> " + NOTEBOOK_FLAT + "\r\n> ~~~\r\n",
            "- example\n\n  ```\n  " + NOTEBOOK_FLAT + "\n  ```\n",
            "- example\n\n      " + NOTEBOOK_FLAT + "\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(repair_ascii_tables(text), (text, []))

    def test_a_bar_inside_a_box_cell_is_escaped(self):
        text = "┌───┬───┐\n│ a │ b │\n├───┼───┤\n│ x|y │ z │\n└───┴───┘\n"
        self.assertEqual(self.table(text)[0][-1], "| x\\|y | z |")

    def test_psql_output_with_its_row_count(self):
        text = "before\n id | name\n----+------\n  1 | a\n  2 |\n(2 rows)\n\nafter\n"
        lines, repairs = self.table(text)
        self.assertEqual(lines, ["before", "", "| id | name |", "| --- | --- |", "| 1 | a |", "| 2 |  |", "", "after"])
        self.assertEqual((repairs[0].kind, repairs[0].line), ("psql", 2))

    def test_atx_heading_with_a_pipe_ends_psql_rows(self):
        for heading in ("## A | B", "  ###\tA | B"):
            with self.subTest(heading=heading):
                text = f" id | name\n----+------\n  1 | a\n{heading}\n\nProse.\n"
                lines, repairs = self.table(text)
                self.assertEqual(lines, ["| id | name |", "| --- | --- |", "| 1 | a |",
                                         "", heading, "", "Prose."])
                self.assertEqual(repairs[0].rows, 1)

    def test_mysql_output_has_a_header_and_a_row_for_each_line(self):
        text = "+----+------+\n| id | name |\n+----+------+\n|  1 | a    |\n|  2 | b    |\n+----+------+\n"
        lines, repairs = self.table(text)
        self.assertEqual(lines, ["| id | name |", "| --- | --- |", "| 1 | a |", "| 2 | b |"])
        self.assertEqual(repairs[0].kind, "mysql")

    def test_real_grid_tables_stay_even_when_they_have_the_shape_of_mysql_output(self):
        two_bodies = "+---+---+\n| a | b |\n+===+===+\n| 1 | 2 |\n+---+---+\n| 3 | 4 |\n+---+---+\n"
        wrapped = "+---+---+\n| a | b |\n+---+---+\n| 1 | 2 |\n|   | x |\n+---+---+\n"
        header_rule = "+---+---+\n| a | b |\n+===+===+\n| 1 | 2 |\n| 3 | 4 |\n+---+---+\n"
        for text in (two_bodies, wrapped, header_rule):
            self.assertEqual(repair_ascii_tables(text), (text, []), text)

    def test_rules_and_underlines_are_not_tables(self):
        for text in ("text\n\n---\n\nmore\n", "Title\n-----\n", "a | b\n--- | ---\n1 | 2\n", "+ a list\n+ item\n"):
            self.assertEqual(repair_ascii_tables(text), (text, []), text)

    def test_an_org_table_has_its_header_above_the_first_rule(self):
        text = "Text\n\n| Name | Qty |\n|------+-----|\n| a    |   1 |\n| b    |   2 |\n\nAfter\n"
        lines, repairs = self.table(text)
        self.assertEqual(lines, ["Text", "", "| Name | Qty |", "| --- | --- |", "| a | 1 |", "| b | 2 |", "", "After"])
        self.assertEqual((repairs[0].kind, repairs[0].line, repairs[0].columns, repairs[0].rows), ("org", 3, 2, 2))

    def test_org_rules_between_rows_only_group_them_and_a_bare_rule_is_one(self):
        lines, repairs = self.table("|-\n| H1 | H2 |\n|-\n| a | 1 |\n|-\n| b | 2 |\n|-\n")
        self.assertEqual(lines, ["| H1 | H2 |", "| --- | --- |", "| a | 1 |", "| b | 2 |"])
        self.assertEqual(repairs[0].kind, "org")

    def test_an_org_table_with_a_ragged_row_is_fitted_and_reported(self):
        lines, repairs = self.table("| a | b |\n|---+---|\n| 1 | 2 | 3 |\n")
        self.assertEqual(lines[-1], "| 1 | 2 |")
        self.assertEqual(len(repairs[0].problems), 1)

    def test_lines_with_no_separator_row_are_a_table_with_the_first_row_as_header(self):
        lines, repairs = self.table("| a | b |\n| 1 | 2 |\n| 3 | 4 |\n")
        self.assertEqual(lines, ["| a | b |", "| --- | --- |", "| 1 | 2 |", "| 3 | 4 |"])
        self.assertEqual(repairs[0].kind, "pipe")

    def test_an_org_table_inside_a_list_item_keeps_its_indent(self):
        lines, _ = self.table("- item\n\n  | a | b |\n  |---+---|\n  | 1 | 2 |\n")
        self.assertEqual(lines[2:], ["  | a | b |", "  | --- | --- |", "  | 1 | 2 |"])

    def test_org_alignment_cookies_are_dropped_and_set_the_alignment(self):
        lines, _ = self.table("| Name | Qty | Note |\n| <l> | <r10> | <c> |\n|---+---+---|\n| a | 1 | x |\n")
        self.assertEqual(lines, ["| Name | Qty | Note |", "| :---- | ----: | :---: |", "| a | 1 | x |"])
        lines, _ = self.table("| a | b |\n| <r> | <10> |\n| 1 | 2 |\n")          # a width alone sets no alignment
        self.assertEqual(lines, ["| a | b |", "| ----: | ----- |", "| 1 | 2 |"])

    def test_org_caption_and_name_lines_above_the_table_become_its_caption(self):
        text = "#+NAME: tbl:fruit\n#+ATTR_LATEX: :align lr\n#+CAPTION: Fruit *prices*\n| a | b |\n|---+---|\n| 1 | 2 |\n\nAfter\n"
        lines, _ = self.table(text)
        self.assertEqual(lines, ["| a | b |", "| :---- | ----: |", "| 1 | 2 |", "",         # `:align lr` of the ATTR line
                                 ": Fruit *prices* {#tbl:fruit}", "", "After"])
        lines, _ = self.table("#+CAPTION: Two\n#+CAPTION: lines\n#+NAME: plain\n| a | b |\n| 1 | 2 |\n")
        self.assertEqual(lines[-1], ": Two lines")                   # a plain name would show as words in an old Pandoc: dropped
        lines, _ = self.table("#+CAPTION: x\ntext\n\n| a | b |\n| 1 | 2 |\n")      # not directly above: stays
        self.assertEqual(lines[0], "#+CAPTION: x")

    def test_a_caption_above_a_pipe_table_that_needs_no_repair_is_taken_too(self):
        lines, repairs = self.table("#+caption: Demo\n#+NAME: tbl:d\n1 | 2 | 3\n:-|:-:|-:\n<c> a | <r> b | <l> c\n\nAfter\n")
        self.assertEqual(lines, ["1 | 2 | 3", ":-|:-:|-:", "<c> a | <r> b | <l> c", "", ": Demo {#tbl:d}", "", "After"])
        self.assertEqual(repairs, [])                          # silent: nothing was repaired
        lines, _ = self.table("#+CAPTION: Valid\n| a | b |\n|---|---|\n| 1 | 2 |\n\nNext\n")
        self.assertEqual(lines[-3:], [": Valid", "", "Next"])

    def test_attr_and_tblfm_lines_are_consumed_with_a_warning_for_what_is_not_used(self):
        lines, repairs = self.table("#+ATTR_LATEX: :align |l|r| :width 5cm\n| a | b |\n|---+---|\n| 1 | 2 |\n#+TBLFM: $2=$1*2\n")
        self.assertEqual(lines, ["| a | b |", "| :---- | ----: |", "| 1 | 2 |"])
        self.assertEqual(len(repairs[0].problems), 2)
        self.assertIn(":width 5cm", repairs[0].problems[0])
        self.assertIn("#+TBLFM", repairs[0].problems[1])
        lines, repairs = self.table("#+ATTR_HTML: :align lr\n| a | b |\n|---|---|\n| 1 | 2 |\n#+TBLFM: x\n\ntext\n")
        self.assertEqual(lines, ["| a | b |", "|---|---|", "| 1 | 2 |", "", "text"])       # a valid table: its separator row decides
        self.assertEqual((repairs[0].kind, len(repairs[0].problems)), ("extras", 2))

    def test_other_org_lines_and_a_caption_in_code_stay(self):
        text = "#+TITLE: x\n\n```\n#+CAPTION: c\n| a | b |\n|--|--|\n```\n"
        self.assertEqual(repair_ascii_tables(text), (text, []))
        lines, _ = self.table("#+RESULTS:\n#+CAPTION: c\n| a | b |\n| 1 | 2 |\n")
        self.assertEqual(lines[:2], ["#+RESULTS:", ""])

    def test_real_pipe_tables_and_line_blocks_are_never_touched(self):
        for text in ("| a | b |\n|---|---|\n| 1 | 2 |\n", "| a | b |\n|:--|--:|\n| 1 | 2 |\n", "| a |\n|---|\n| 1 |\n",
                     "| roses are red\n| violets are blue\n", "| a | b |\n", "| a | b |\n| 1 |\n", "| a | b |\n| 1 | 2\n",
                     "| a | b |\n|---|---|\n| 1 | 2 |\n|---+---|\n"):
            self.assertEqual(repair_ascii_tables(text), (text, []), text)

    def test_box_tables_in_code_are_left_alone(self):
        text = "```\n┌───┬───┐\n│ a │ b │\n└───┴───┘\n```\n"
        self.assertEqual(repair_ascii_tables(text), (text, []))

    def test_byte_cap_does_not_report_a_malformed_box(self):
        for text in ("┌───┬───┐ not-a-row └───┴───┘\n",
                     "────\n│ a │ b\n│\n────\n",
                     "┌───┐\n│ heading │\n├───┬───┤\n│ body │\n└───┴───┘\n",
                     "┌───┐\n│\n└───┘\n",
                     "┌───┬───┐ │ a │ └───┴───┘\n"):
            with self.subTest(text=text):
                self.assertEqual(repair_ascii_tables(text), (text, []))
                self.assertEqual(repair_ascii_tables(text, max_box_bytes=0), (text, []))

    def test_byte_cap_preserves_corner_flattened_and_horizontal_boxes(self):
        for box in (NOTEBOOK, NOTEBOOK_FLAT, HORIZONTAL_BOX.replace("\n", "\r\n")):
            with self.subTest(box=box):
                size = len(box.encode("utf-8"))
                text, repairs = repair_ascii_tables(box, max_box_bytes=size - 1)
                self.assertEqual(text, box)
                self.assertEqual([repair.kind for repair in repairs], ["box-limit"])
                self.assertEqual(repair_ascii_tables(box, max_box_bytes=size), repair_ascii_tables(box))
        ascii_box = "+---+---+ | A | B | +---+---+ | 1 | 2 | +---+---+"
        self.assertEqual(repair_ascii_tables(ascii_box, max_box_bytes=0), repair_ascii_tables(ascii_box))
        fenced = f"```text\n{NOTEBOOK}```\n"
        self.assertEqual(repair_ascii_tables(fenced, max_box_bytes=0), (fenced, []))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Build(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def build(self, name: str = "d.md", options: str = "", body: str | None = None, extra: list[str] = ()):
        if body is not None:
            front = f"pdfmd-options: {{{options}}}\n" if options else ""
            (self.root / name).write_text(f"---\ntitle: T\n{front}---\n\n{body}", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), name, *extra, "--to", "tex", "-o", "out.tex", "--no-stamp",
                               "--no-backup", "--no-auto", "crossref"], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_BUILD_LOG": "off", "XDG_CACHE_HOME": str(self.root / "cache")})
        out = self.root / "out.tex"
        return done, (out.read_text(encoding="utf-8") if out.exists() else "")

    def columns(self, tex: str) -> list[str]:
        found = re.search(r"\\begin\{longtable\}\[\]\{@\{\}(.*?)@\{\}\}", tex, re.DOTALL)
        return re.findall(r"[lrc]|p\{", found.group(1)) if found else []

    def test_the_default_repairs_it_and_says_so(self):
        done, tex = self.build(body=SLOPPY)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("WARN  table-ascii: d.md, line 5", done.stdout)
        self.assertEqual(len(self.columns(tex)), 2)
        self.assertIn("Replacement Model (Out of Africa II)", " ".join(tex.split()))
        self.assertNotIn("| Model Name", tex)
        self.assertIn("+----", (self.root / "d.md").read_text(encoding="utf-8"), "the file is never touched")

    def test_note_leaves_it_and_off_is_silent(self):
        done, tex = self.build(options="table-ascii: note", body=SLOPPY)
        self.assertIn("NOTE  table-ascii: d.md, line 6", done.stdout)
        self.assertEqual(len(self.columns(tex)), 1)
        done, tex = self.build(options="table-ascii: off", body=SLOPPY)
        self.assertNotIn("table-ascii", done.stdout)
        self.assertEqual(len(self.columns(tex)), 1)

    def test_literal_fence_in_gfm_div_does_not_hide_the_next_table(self):
        for tag, fence, target, pattern in (
            ("div", "```", "html", r"<th>Model Name</th>"),
            ("DIV", "  ~~~", "latex", r"Model Name & Origin"),
        ):
            with self.subTest(target=target):
                body = f"<{tag}>\n{fence}\n</{tag}>\n\n{SLOPPY}"
                (self.root / "d.md").write_text(body, encoding="utf-8")
                output = self.root / (f"result.{target}" if target == "html" else "result.tex")
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), "d.md", "--from", "gfm", "--to", target,
                     "--no-stamp", "--no-backup", "-o", str(output)],
                    cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("WARN  table-ascii: d.md, line 5", done.stdout)
                self.assertRegex(output.read_text(encoding="utf-8"), pattern)

    def test_a_word_that_is_not_a_choice_stops_the_build(self):
        done, _ = self.build(options="table-ascii: maybe", body=SLOPPY)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("table-ascii", done.stderr + done.stdout)

    def test_a_real_grid_table_is_left_alone_and_silent(self):
        done, tex = self.build(body="+------+------+\n| a    | b    |\n+======+======+\n| 1    | 2    |\n+------+------+\n")
        self.assertNotIn("table-ascii", done.stdout)
        self.assertEqual(len(self.columns(tex)), 2)

    def test_horizontal_unicode_box_builds_inside_a_nested_quote_and_list(self):
        source = "> > - Item\n> >\n" + "".join(
            "> >   " + line + "\r\n" for line in HORIZONTAL_BOX.splitlines()
        )
        path = self.root / "box.md"
        for reader in ("markdown", "gfm"):
            for mode in ("repair", "off"):
                with self.subTest(reader=reader, mode=mode):
                    front = f"---\npdfmd-options: {{table-ascii: {mode}}}\n---\n\n"
                    path.write_bytes((front + source).encode("utf-8"))
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "pdfmd"), path.name, "--from", reader,
                         "--to", "native", "--no-stamp", "--no-backup", "-o", "box.native"],
                        cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    native = (self.root / "box.native").read_text(encoding="utf-8")
                    self.assertIn("BulletList", native)
                    self.assertEqual(native.count("BlockQuote"), 2)
                    self.assertEqual("Table" in native, mode == "repair")

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_unicode_box_byte_cap_keeps_the_large_box_and_repairs_the_next(self):
        large = HORIZONTAL_BOX.replace("x │ y", "漢" * 90 + " │ y")
        small = HORIZONTAL_BOX.replace("x │ y", "small │ y")
        cap = len(small.encode("utf-8"))
        path = self.root / "d.md"
        path.write_text(
            f"---\ntitle: T\npdfmd-options: {{table-box-max-bytes: {cap}}}\n---\n\n{large}\n{small}",
            encoding="utf-8",
        )
        command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), path.name, "--json", "--to", "html",
                   "--no-stamp", "--no-backup", "--rewrite", "-o", "out.html"]

        def build(*flags):
            done = subprocess.run([*command, *flags], cwd=self.root, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            actual = (self.root / "out.html").read_text(encoding="utf-8")
            notes = [note for note in json.loads(done.stdout)["notes"] if note["id"] == "table-box-limit"]
            return actual, notes

        actual, notes = build()
        self.assertEqual(actual.count("<table>"), 1)
        self.assertRegex(actual, "│\\s+" + "漢" * 90)
        self.assertIn("<td>small</td>", actual)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("--read-cap table-box-max-bytes=COUNT", notes[0]["text"])
        actual, notes = build("--read-cap", "table-box-max-bytes=4096")
        self.assertEqual(actual.count("<table>"), 2)
        self.assertEqual(notes, [])

    def test_fix_tables_respects_the_smaller_cap_and_the_off_setting(self):
        path = self.root / "notebook.md"
        config = self.root / "config.yaml"
        config.write_text("options: {table-box-max-bytes: 1}\n", encoding="utf-8")
        source = ("---\npdfmd-options: {table-box-max-bytes: 4096}\n---\n\n" + NOTEBOOK_FLAT + "\n")
        command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--fix-tables", path.name]
        for mode in ("repair", "off"):
            with self.subTest(mode=mode):
                current = source.replace("4096}", f"4096, table-ascii: {mode}}}")
                path.write_text(current, encoding="utf-8")
                done = subprocess.run(command, cwd=self.root, capture_output=True, encoding="utf-8",
                                      env={**os.environ, "PDFMD_CONFIG": str(config)})
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(path.read_text(encoding="utf-8"), current)
                self.assertEqual(done.stdout.count("NOTE  table-box-limit:"), int(mode == "repair"))
                if mode == "repair":
                    self.assertIn(f"set by {config.name}", done.stdout)

    def test_mixed_unicode_rules_stay_literal_with_one_note(self):
        source = self.root / "mixed.md"
        for row in ("│ x │ y │ wider │", "│ x │ y"):
            lines = ("┌─┬─┐", "│ A │ B │", "──┼──", row, "└─┴─┘")
            for reader, mode in (("markdown", "repair"), ("gfm", "note"), ("gfm", "off")):
                with self.subTest(row=row, reader=reader, mode=mode):
                    body = "> > - Item\r\n> >\r\n" + "".join("> >   " + line + "\r\n" for line in lines)
                    expected = subprocess.run(["pandoc", "-f", reader, "-t", "native"], input=body,
                                              capture_output=True, encoding="utf-8", check=True).stdout
                    self.assertNotIn("TableHead", expected)
                    front = f"---\npdfmd-options: {{table-ascii: {mode}}}\n---\n\n"
                    source.write_bytes((front + body).encode("utf-8"))
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", reader,
                         "--to", "native", "--rewrite", "--no-stamp", "--no-backup", "-o", "mixed.native"],
                        cwd=self.root, capture_output=True, encoding="utf-8", timeout=40)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual((self.root / "mixed.native").read_text(encoding="utf-8"), expected)
                    self.assertEqual((done.stdout + done.stderr).count("table-ascii-mixed-box"), int(mode != "off"))

    def test_a_flattened_box_on_a_mixed_ending_nested_gfm_list_continuation(self):
        box = ("┌─┬─┐ │ A │ B │ ├─┼─┤ │ left │ right │ "
               "│ continued │ tail │ └─┴─┘")
        lead = "> > - Item\r\n> >\n"
        tail = "> >\n> >   After the table.\n"
        source = self.root / "box.md"
        source.write_bytes((lead + "> >   " + box + "\r\n" + tail).encode("utf-8"))
        pipe = (lead + "> >   | A | B |\r\n> >   | --- | --- |\r\n"
                "> >   | left continued | right tail |\r\n" + tail)
        expected = subprocess.run(["pandoc", "-f", "gfm", "-t", "native"], input=pipe,
                                  capture_output=True, encoding="utf-8", check=True).stdout
        self.assertIn("BulletList", expected)
        self.assertIn("TableHead", expected)
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "gfm", "--to", "native",
             "--no-stamp", "--no-backup", "-o", "box.native"],
            cwd=self.root, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.root / "box.native").read_text(encoding="utf-8"), expected)

    def test_box_psql_and_mysql_tables_build_as_tables(self):
        for name, body, kind in (("box", "┌────┬────┐\n│ id │ nm │\n├────┼────┤\n│ 1  │ a  │\n└────┴────┘\n", "box-drawing"),
                                 ("psql", " id | nm\n----+----\n  1 | a\n(1 row)\n", "psql"),
                                 ("lazy", "+-+\n1 | 2\n+-+\n3 | 4\n+-+\n", "ASCII")):
            done, tex = self.build(body=body)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            if kind == "psql":
                self.assertIn("WARN  table-separator: d.md, line 6", done.stdout, name)
            else:
                self.assertIn("WARN  table-ascii: d.md, line", done.stdout, name)
                self.assertIn(kind, done.stdout, name)
            self.assertEqual(len(self.columns(tex)), 2, name)

    def test_notebook_tables_keep_a_spanning_title_in_three_writers(self):
        paths = {"html": "out.html", "latex": "out.tex", "docx": "out.docx"}
        markers = {"html": 'colspan="2"', "latex": r"\multicolumn{2}", "docx": '<w:gridSpan w:val="2"'}
        for source in (NOTEBOOK, NOTEBOOK_FLAT, " ".join(NOTEBOOK.splitlines())):
            for writer, name in paths.items():
                with self.subTest(writer=writer, flattened="\n" not in source, wrapped="next" in source):
                    document = self.root / "notebook.md"
                    document.write_text(source, encoding="utf-8")
                    out = self.root / name
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "pdfmd"), document.name, "--to", writer,
                         "--no-stamp", "--no-backup", "-o", name],
                        cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    if writer == "docx":
                        with zipfile.ZipFile(out) as archive:
                            result = archive.read("word/document.xml").decode("utf-8")
                    else:
                        result = out.read_text(encoding="utf-8")
                    self.assertIn(markers[writer], result)
                    self.assertIn("Episode", result)
                    self.assertIn("Dispersals", result)
                    self.assertNotIn("&amp;amp;", result)
                    self.assertNotIn("│ 2", result)
                    self.assertNotIn("<pc", result)
                    if "next" in source:
                        self.assertIn("a│b", result)

    def test_box_spans_survive_cell_align_off_and_a_literal_fence_in_a_gfm_div(self):
        document = self.root / "notebook.md"
        for prefix in ("---\npdfmd-options: {cell-align: off}\n---\n\n",
                       "<div>\n```\n</div>\n\n"):
            with self.subTest(prefix=prefix):
                document.write_text(prefix + NOTEBOOK_FLAT, encoding="utf-8")
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), document.name, "--from", "gfm", "--to", "html",
                     "--no-stamp", "--no-backup", "-o", "out.html"],
                    cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                result = (self.root / "out.html").read_text(encoding="utf-8")
                self.assertIn('<th colspan="2">Episode &amp; notes</th>', result)

    def test_cell_align_off_keeps_literal_tags_when_a_box_enables_spans(self):
        source = self.root / "notebook.md"
        table = "| H | I |\n|---|---|\n| <c> Regular | Other |\n\n"
        box = NOTEBOOK_FLAT.replace("│ 2 │", "│ <c> Box │")
        source.write_text("---\npdfmd-options: {cell-align: off}\n---\n\n" + table + box, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--to", "html",
             "--no-stamp", "--no-backup", "-o", "out.html"],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.root / "out.html").read_text(encoding="utf-8")
        self.assertIn('<th colspan="2">Episode &amp; notes</th>', html)
        self.assertIn("<td><c> Regular</td>", html)
        self.assertIn("<td><c> Box</td>", html)

    def test_imported_box_spans_ignore_document_carriers(self):
        document = self.root / "notebook.md"
        prefix = "---\npdfmd-options: {cell-align: off}\n---\n\n"
        table = ("| <pc c2 box> Old carrier | <pc xl box> |\n|---|---|\n| a | b |\n\n"
                 "| <pc c2 box=deadbeef> Guessed token | <pc xl box=deadbeef> |\n|---|---|\n| c | d |\n\n")
        document.write_text(prefix + table + NOTEBOOK_FLAT, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), document.name, "--from", "gfm", "--to", "html",
             "--no-stamp", "--no-backup", "-o", "out.html", "--json"],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.root / "out.html").read_text(encoding="utf-8")
        self.assertEqual(html.count('colspan="2"'), 1, html)
        self.assertIn('<th colspan="2">Episode &amp; notes</th>', html)
        self.assertIn("&lt;pc c2 box&gt; Old carrier", html)
        self.assertIn("&lt;pc c2 box=deadbeef&gt; Guessed token", html)
        self.assertIn('"box-carrier-ignored"', done.stdout)
        self.assertEqual(done.stderr.count("box-carrier-ignored"), 1)

    def test_fenced_raw_html_box_carriers_stay_visible_with_cell_align_off(self):
        source = self.root / "notebook.md"
        source.write_text("---\npdfmd-options: {cell-align: off}\n---\n\n"
                          "```{=html}\n<div><pc c2 box> Pasted</div>\n"
                          "<div><pc xl box=deadbeef> Also pasted</div>\n```\n", encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "markdown", "--to", "html",
             "--no-stamp", "--no-backup", "-o", "out.html"],
            cwd=self.root, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.root / "out.html").read_text(encoding="utf-8")
        self.assertIn("<div>&lt;pc c2 box&gt; Pasted</div>", html)
        self.assertIn("<div>&lt;pc xl box=deadbeef&gt; Also pasted</div>", html)
        self.assertEqual(done.stderr.count("box-carrier-ignored"), 1, done.stderr)

    def test_raw_html_comments_keep_their_literal_box_carriers(self):
        source = self.root / "notebook.md"
        comment = "<!-- <pc c2 box>\n<pc xl box=deadbeef> -->"
        for active in (False, True):
            with self.subTest(active=active):
                raw = ["```{=html}", *comment.splitlines()]
                if active:
                    raw.append('<div title="<!--"><pc c2 box> Active</div>')
                raw += ["```", ""]
                body = "\r\n".join("> > " + line for line in raw)
                expected = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=body,
                                          capture_output=True, encoding="utf-8", check=True).stdout
                self.assertIn("RawBlock", expected)
                self.assertIn("<pc c2 box>", expected)
                source.write_bytes(body.encode("utf-8"))
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "markdown",
                     "--to", "html", "--no-backup", "--no-stamp", "--rewrite", "-o", "out.html"],
                    cwd=self.root, capture_output=True, encoding="utf-8", timeout=40)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                html = (self.root / "out.html").read_text(encoding="utf-8")
                self.assertIn(comment, html)
                self.assertEqual("&lt;pc c2 box&gt; Active" in html, active)
                self.assertEqual(done.stderr.count("box-carrier-ignored"), int(active))

    def assert_raw_text_does_not_hide_a_box_carrier(self, element):
        source = self.root / "notebook.md"
        comment = "<pre><!-- <pc xl box> stays a comment --></pre>"
        active = "<div><pc c2 box> Active</div>"
        for hostile in (False, True):
            with self.subTest(element=element, hostile=hostile):
                raw = f'<{element}>"<!--"</{element}>'
                if hostile:
                    raw = f'<{element.upper()} data-value=">">"<!--" </{element}-suffix></{element} >'
                lines = ["```{=html}", comment, raw, active, "```", ""]
                body = "\r\n".join("> > " + line for line in lines) if hostile else "\n".join(lines)
                native = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=body,
                                        capture_output=True, encoding="utf-8", check=True).stdout
                self.assertEqual(native.count("RawBlock"), 1)
                self.assertIn(active, native)
                source.write_bytes(body.encode("utf-8"))
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "markdown",
                     "--to", "html", "--no-backup", "--no-stamp", "--rewrite", "-o", "out.html"],
                    cwd=self.root, capture_output=True, encoding="utf-8", timeout=40)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                html = (self.root / "out.html").read_text(encoding="utf-8")
                self.assertIn(comment, html)
                self.assertIn(raw, html)
                self.assertIn("<div>&lt;pc c2 box&gt; Active</div>", html)
                self.assertEqual(done.stderr.count("box-carrier-ignored"), 1)

    def test_script_text_does_not_hide_a_box_carrier(self):
        self.assert_raw_text_does_not_hide_a_box_carrier("script")

    def test_script_carrier_boundary_follows_pandocs_first_closing_tag(self):
        script = "<script><!-- <script> <pc c3 box> --></script>"
        following = "<div><pc c2 box> Following</div>"
        text = f"{script}\n{following}\n</script>\n"
        native = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=text,
                                capture_output=True, encoding="utf-8", check=True, timeout=30).stdout
        self.assertIn(f'(Format "html") "{script}"', " ".join(native.split()))
        self.assertIn('RawInline (Format "html") "<pc c2 box>"', native)
        source = self.root / "script.md"
        source.write_text(text, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "markdown",
             "--to", "html", "--no-backup", "--no-stamp", "-o", "out.html"],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=40)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.root / "out.html").read_text(encoding="utf-8")
        self.assertIn(script, html)
        self.assertIn("&lt;pc c2 box&gt; Following", html)
        self.assertEqual(done.stderr.count("box-carrier-ignored"), 1)

    def test_style_text_does_not_hide_a_box_carrier(self):
        self.assert_raw_text_does_not_hide_a_box_carrier("style")

    def test_textarea_text_does_not_hide_a_box_carrier(self):
        self.assert_raw_text_does_not_hide_a_box_carrier("textarea")

    def test_title_text_does_not_hide_a_box_carrier(self):
        self.assert_raw_text_does_not_hide_a_box_carrier("title")

    def test_a_small_box_stays_natural_below_the_legacy_carrier_length(self):
        source = self.root / "small-box.md"
        source.write_text("┌─────┐\n│ Title │\n├─┬─┤\n│ a │ b │\n└─┴─┘\n", encoding="utf-8")
        bare = "| Title |  |\n| --- | --- |\n| a | b |\n"
        legacy = bare.replace("Title |  |", "<pc c2 box> Title | <pc xl box> |")
        for table, natural in ((bare, True), (legacy, False)):
            ast = subprocess.run(["pandoc", "-f", "markdown", "-t", "native", "--columns", "22"],
                                 input=table, capture_output=True, encoding="utf-8", check=True).stdout
            self.assertEqual("ColWidthDefault" in ast, natural, ast)
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "markdown",
             "--to", "html", "--columns", "22", "--no-auto", "tablewidth",
             "--no-stamp", "--no-backup", "-o", "out.html"],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=40)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.root / "out.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<th\s+colspan="2">Title</th>')
        self.assertNotIn("<colgroup>", html)

    def test_imported_box_widths_follow_pandoc_columns(self):
        source = self.root / "notebook.md"
        source.write_text(NOTEBOOK, encoding="utf-8")
        for columns, widths in ((24, True), (120, False)):
            with self.subTest(columns=columns):
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name, "--from", "markdown",
                     "--to", "html", "--columns", str(columns), "--no-auto", "tablewidth",
                     "--no-stamp", "--no-backup", "--rewrite", "-o", "out.html"],
                    cwd=self.root, capture_output=True, encoding="utf-8",
                )
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                html = (self.root / "out.html").read_text(encoding="utf-8")
                self.assertIn('colspan="2"', html)
                self.assertEqual("<colgroup>" in html, widths, html)

    def test_a_saved_box_table_keeps_its_list_and_can_be_built_again(self):
        document = self.root / "notebook.md"
        document.write_text("- " + NOTEBOOK_FLAT + "\n", encoding="utf-8")
        cli = [sys.executable, str(ROOT / "scripts" / "pdfmd")]
        for arguments in (["--fix-tables", document.name],
                          [document.name, "--from", "gfm", "--to", "html", "--no-stamp", "-o", "out.html"]):
            done = subprocess.run([*cli, *arguments], cwd=self.root, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        result = (self.root / "out.html").read_text(encoding="utf-8")
        self.assertRegex(result, r"<li>\s*<table>")
        self.assertIn('<th colspan="2">Episode &amp; notes</th>', result)

    def test_fix_tables_saves_flat_notebook_boxes_and_honours_off(self):
        document = self.root / "notebook.md"
        for option in ("off", "note", "repair"):
            with self.subTest(option=option):
                source = ("---\r\npdfmd-options:\r\n  table-ascii: " + option + "\r\n---\r\n\r\n"
                          + NOTEBOOK_FLAT + "\r\n")
                document.write_bytes(source.encode("utf-8"))
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--fix-tables", document.name],
                    cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                fixed = document.read_bytes().decode("utf-8")
                if option == "repair":
                    self.assertIn("| Episode &amp; notes | << |\r\n", fixed)
                    self.assertIn("| 2 | café &#x03B1; |\r\n", fixed)
                    self.assertNotIn("\n", fixed.replace("\r\n", ""))
                else:
                    self.assertEqual(fixed, source)

    def test_org_tables_build_as_tables_under_gfm_and_markdown(self):
        for body in ("| Name | Qty |\n|------+-----|\n| a    |   1 |\n", "| Name | Qty |\n| a | 1 |\n| b | 2 |\n"):
            done, tex = self.build(body=body)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            code = "table-separator" if "+" in body else "table-ascii"
            self.assertIn(f"WARN  {code}: d.md, line", done.stdout)
            self.assertEqual(len(self.columns(tex)), 2, body)

    def test_an_org_caption_is_the_tables_caption_even_in_a_file_with_no_front_matter(self):
        (self.root / "bare.md").write_text("#+CAPTION: Fruit prices\n| a | b |\n|---+---|\n| 1 | 2 |\n", encoding="utf-8")
        done, tex = self.build("bare.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\caption{Fruit prices}", tex)
        self.assertNotIn("#+CAPTION", tex)

    def test_the_parts_of_a_document_are_repaired_too(self):
        (self.root / "parts").mkdir()
        (self.root / "parts" / "10-a.md").write_text(f"## A\n\n{SLOPPY}", encoding="utf-8")
        done, tex = self.build(options="parts: auto", body="Intro.\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("WARN  table-ascii: ", done.stdout)
        self.assertIn("10-a.md", done.stdout)
        self.assertEqual(len(self.columns(tex)), 2, tex[-1500:])


if __name__ == "__main__":
    unittest.main()
