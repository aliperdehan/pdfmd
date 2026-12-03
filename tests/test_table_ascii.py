"""v3.31.47-52: a text table Pandoc cannot read is read as a pipe table (entry 3el): an ASCII table with no `+` at its column
boundaries (what chat models write for "a plain-text table"), its lazy forms, box-drawing tables, psql and MySQL console
output. The pure function first, then real builds to LaTeX through pdfmd."""

from __future__ import annotations

import os
import re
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
                               "--no-backup", "--no-auto", "crossref"], cwd=self.root, capture_output=True, text=True,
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
                    cwd=self.root, capture_output=True, text=True,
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
