"""`--extract-tables` / `--expand-tables` and the pdfmd_tables package behind them."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

sys.path.insert(0, str(ROOT / "tests"))

import pdfmd  # noqa: E402
import pdfmd_tables as tables  # noqa: E402
from pandoc_support import PANDOC_VERSION, needs_pandoc  # noqa: E402
from env_support import config_env  # noqa: E402

FILTER = ROOT / "lib" / "pdfmd_lua" / "csv_table.lua"
PANDOC = shutil.which("pandoc")

DOCUMENT_WITH_ID = """---
title: Tables
---

Before.

| Key | What it does | Example |
|:---|:---:|---:|
| `table-widths` | Chooses how the columns share the width | `auto` |
| `x` | has a \\| pipe | `keep` |

: Settings and what they do {#tbl:settings}

A simple table:

  Right     Left     Center     Default
-------     ------ ----------   -------
     12     12        12            12
    123     123       123          123

Table: Demonstration of simple table syntax.

+---------------------+-----------------------+
| Fruit               | Price                 |
+=====================+=======================+
| Bananas             | $1.34                 |
+---------------------+-----------------------+
| Oranges             | $2.10                 |
+---------------------+-----------------------+

```
| not | a table |
|-----|---------|
| in  | code    |
```

| a | b |
|---|---|
| 1 | 2 |
"""

# Before Pandoc 3.8.2 a table caption's `{#id}` is words, not the table's identifier: --extract-tables leaves such a table
# (and says why), so the tests that count what it extracts use the document without it there.
DOCUMENT = DOCUMENT_WITH_ID if PANDOC_VERSION >= (3, 8, 2) else DOCUMENT_WITH_ID.replace(" {#tbl:settings}", "")


class Scan(unittest.TestCase):
    def test_every_kind_is_found_and_code_is_not(self):
        found = tables.find_tables(DOCUMENT_WITH_ID)
        self.assertEqual([table.kind for table in found], ["pipe", "simple", "grid", "pipe"])
        self.assertEqual(found[0].caption, "Settings and what they do {#tbl:settings}")
        self.assertEqual(found[0].identifier, "tbl:settings")
        self.assertEqual(found[0].aligns, ["left", "center", "right"])
        self.assertEqual(found[0].rows[1], ["`x`", "has a | pipe", "`keep`"])
        self.assertEqual(found[1].caption, "Demonstration of simple table syntax.")
        self.assertIsNone(found[2].caption)               # the caption after the simple table is not the grid table's
        self.assertIsNone(found[3].caption)

    def test_a_caption_may_come_before_the_table(self):
        [table] = tables.find_tables("Table: Before it\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
        self.assertEqual(table.caption, "Before it")
        self.assertEqual(table.span, (0, 5))

    def test_equal_dashes_say_nothing_and_unequal_long_lines_say_widths(self):
        [short] = tables.find_tables("| a | b |\n|-|-----|\n| 1 | 2 |\n")
        self.assertIsNone(short.widths)                   # Pandoc ignores the dashes while every line is short
        long_cell = "word " * 20
        [long] = tables.find_tables(f"| a | b |\n|--|------|\n| {long_cell} | 2 |\n")
        self.assertAlmostEqual(long.widths[0], 0.25)

    def test_cells_split_outside_code_and_escapes(self):
        from pdfmd_tables.scan import split_row
        self.assertEqual(split_row("| a | `b | c` | d \\| e |"), ["a", "`b | c`", "d \\| e"])
        self.assertEqual(split_row("a | b"), ["a", "b"])

    def test_csv_blocks_are_found_with_quoted_braces_in_their_attributes(self):
        text = '::: {.csv file="t.csv" caption="A {#tbl:a}" align="lr"}\n:::\n\n::: {.csv}\n```\nx,y\n```\n:::\n'
        [one, two] = tables.find_csv_blocks(text)
        self.assertEqual(one.attributes["file"], "t.csv")
        self.assertEqual(one.attributes["caption"], "A {#tbl:a}")
        self.assertIsNone(one.data)
        self.assertEqual(two.data, "x,y")

    def test_a_backslash_in_a_quoted_attribute_stays_unless_it_escapes_a_quote_or_a_backslash(self):
        """Pandoc unescapes only `\\"` and `\\\\` in a quoted value; a Windows path keeps every backslash."""
        from pdfmd_tables.scan import csv_file_references, parse_attributes
        _, _, pairs = parse_attributes(r'file="D:\dev\x\a.csv" two="a\\b" q="say \"hi\" \n"')
        self.assertEqual(pairs, {"file": r"D:\dev\x\a.csv", "two": "a\\b", "q": 'say "hi" \\n'})
        text = '::: {.csv file="C:\\data\\in side.csv" sheet="s"}\n:::\n'
        self.assertEqual(list(csv_file_references(text)), [("C:\\data\\in side.csv", "s")])


@unittest.skipUnless(PANDOC, "needs Pandoc")
class RoundTrip(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-tables-"))
        self.addCleanup(shutil.rmtree, self.directory, True)

    def extract(self, text=DOCUMENT, **options):
        result = tables.extract(text, self.directory, pandoc=PANDOC, **options)
        for name, data in result.files.items():
            (self.directory / name).parent.mkdir(parents=True, exist_ok=True)
            (self.directory / name).write_text(data, encoding="utf-8")
        return result

    def test_verification_reads_direct_csv_from_the_build_resource_path(self):
        from pdfmd_tables.command import csv_resource_folders

        resources = self.directory / "assets"
        resources.mkdir()
        (resources / "data.csv").write_text("label,value\nresource,12\n", encoding="utf-8")
        document = self.directory / "doc.md"
        text = '::: {.csv file="data.csv"}\n:::\n'
        document.write_text(text, encoding="utf-8")
        folders = csv_resource_folders(document, [document], (), None, [f"--resource-path={resources}"])
        actual = tables.pandoc_tables(PANDOC, text, self.directory, csv_filter=FILTER, document=document,
                                      folders=folders)
        expected = tables.pandoc_tables(PANDOC, "| label | value |\n|---|---|\n| resource | 12 |\n", self.directory)
        self.assertEqual(actual, expected)

    def test_verification_opens_the_workbook_beside_its_part(self):
        part = self.directory / "parts"
        part.mkdir()
        workbook = part / "data.xlsx"
        workbook.touch()
        cache = self.directory / "generated" / "sheets"
        cache.mkdir(parents=True)
        converted = cache / "sheet.csv"
        converted.write_text("label,value\nworkbook,12\n", encoding="utf-8")
        document = self.directory / "report.md"
        text = '::: {.csv file="data.xlsx" sheet="Run 2"}\n:::\n'
        with mock.patch.object(pdfmd, "cache_root", return_value=cache.parent), \
                mock.patch("pdfmd_tables.sheets.cached_csv", return_value=converted) as convert:
            actual = tables.pandoc_tables(PANDOC, text, self.directory, csv_filter=FILTER, document=document,
                                          workbook_folder=part)
        expected = tables.pandoc_tables(PANDOC, "| label | value |\n|---|---|\n| workbook | 12 |\n", self.directory)
        self.assertEqual(actual, expected)
        convert.assert_called_once_with(workbook.resolve(), "Run 2", cache.resolve())

    def test_only_the_chosen_tables_are_extracted_and_named(self):
        text = ("| a | b |\n|--|--|\n| 1 | 2 |\n\nbetween\n\n| c | d |\n|--|--|\n| 3 | 4 |\n\nand\n\n"
                "| e | f |\n|--|--|\n| 5 | 6 |\n")
        result = self.extract(text, only={2, 3}, names=["second", "third"])
        self.assertEqual(result.changed, 2)
        self.assertIn("| a | b |", result.text)                      # the first stays a table
        self.assertEqual(sorted(result.files), ["tables/second.csv", "tables/third.csv"])
        again = self.extract(text, only={3})
        self.assertEqual(sorted(again.files), ["tables/table3.csv"])   # the position in the document names it

    def test_a_gfm_document_is_checked_as_the_gfm_it_is_built_as(self):
        # no front matter: built as gfm, plus fenced_divs once a .csv block is there -- the check must read it so too
        text = "# Note\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
        result = tables.extract(text, self.directory, pandoc=PANDOC, reader="gfm")
        for name, data in result.files.items():
            (self.directory / name).parent.mkdir(parents=True, exist_ok=True)
            (self.directory / name).write_text(data, encoding="utf-8")
        self.assertEqual(result.changed, 1)
        self.assertEqual(tables.same_tables(PANDOC, text, result.text, self.directory, FILTER, "gfm"), [])

    def test_a_gfm_table_with_a_colon_line_under_it_is_left_alone_and_says_why(self):
        text = "# Note\n\n| a | b |\n|---|---|\n| 1 | 2 |\n: Not a caption in gfm\n"
        result = tables.extract(text, self.directory, pandoc=PANDOC, reader="gfm")
        self.assertEqual(result.changed, 0)
        self.assertTrue(any("paragraph in gfm" in line for line in result.report), result.report)

    def test_a_wide_table_with_equal_dashes_is_extracted_without_widths(self):
        # Pandoc gives its columns equal shares once a line is too long, and the table-width filter reads equal
        # shares as "not chosen"; a widths= attribute would make them chosen, so none is written and the check agrees
        text = ("| A | B | C |\n|:-:|:-:|:--|\n| " + "word " * 25 + " | 2 | 3 |\n: Wide one\n")
        result = self.extract(text)
        self.assertEqual(result.changed, 1)
        self.assertNotIn("widths=", result.text)
        self.assertEqual(tables.same_tables(PANDOC, text, result.text, self.directory, FILTER), [])

    def test_pandoc_reads_the_same_tables_after_extracting_every_kind(self):
        result = self.extract()
        self.assertEqual(result.changed, 4)
        self.assertEqual(tables.same_tables(PANDOC, DOCUMENT, result.text, self.directory, FILTER), [])
        self.assertIn('{.csv file="tables/settings-and-what-they-do.csv"', result.text)
        self.assertIn('align="lcr"', result.text)
        self.assertIn("table3.csv", result.text)                  # no caption: table<position>
        self.assertIn("| not | a table |", result.text)            # the one inside code stays

    def test_extraction_checks_local_csv_and_reports_a_refused_csv_once(self):
        project = self.directory / "project"
        project.mkdir()
        (self.directory / "outside.csv").write_text("k,v\nOutsideFixture,1\n", encoding="utf-8")
        (project / "local.csv").write_text("k,v\nLocalFixture,2\n", encoding="utf-8")
        (project / "d.md").write_text(
            DOCUMENT + '\n\n::: {.csv file="local.csv"}\n:::\n\n::: {.csv file="../outside.csv"}\n:::\n',
            encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "--extract-tables", "d.md"],
                              cwd=project, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("checked: Pandoc reads the same tables", done.stdout)
        self.assertEqual(done.stderr.count("ignored csv file '../outside.csv'"), 1, done.stderr)

    def test_extraction_verification_uses_the_part_soffice_timeout(self):
        from pdfmd_run import command_line_parser
        from pdfmd_tables import sheets
        from pdfmd_tables.command import tables_command

        parser, _ = command_line_parser()
        for timeout in (0, 3):
            with self.subTest(timeout=timeout):
                root = self.directory / str(timeout)
                parts = root / "parts"
                parts.mkdir(parents=True)
                report = root / "report.md"
                report.write_text("---\npdfmd-options: {parts: auto}\n---\n", encoding="utf-8")
                (parts / "chapter.md").write_text(
                    f"---\npdfmd-options: {{soffice-timeout: {timeout}}}\n---\n\n"
                    "# Chapter\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
                    '::: {.csv file="sheet.ods"}\n:::\n', encoding="utf-8")
                (parts / "sheet.ods").write_bytes(f"Workbook {timeout}".encode("ascii"))

                def convert(command, limit, *, cwd):
                    output = Path(command[command.index("--outdir") + 1]) / "sheet.csv"
                    output.write_text("X,Y\n3,4\n", encoding="utf-8")
                    return subprocess.CompletedProcess(command, 0, "", "")

                args = parser.parse_args(["--extract-tables", str(report), "--dry-run"])
                with mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": "", **config_env(root / "xdg")}), \
                        mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", 19), \
                        mock.patch.object(pdfmd, "cache_root", return_value=root / "cache"), \
                        mock.patch.object(pdfmd, "config_options", return_value={"soffice-timeout": 19}), \
                        mock.patch.object(pdfmd, "resolve_soffice", return_value="stand-in-soffice"), \
                        mock.patch.object(sheets, "_with_pandas", side_effect=ImportError), \
                        mock.patch("pdfmd_base.process.run_process_tree", side_effect=convert) as process, \
                        mock.patch("sys.stdout") as stdout, mock.patch("sys.stderr") as stderr:
                    self.assertEqual(tables_command(args), 0)
                    self.assertEqual(pdfmd.SOFFICE_TIMEOUT_NOW, 19)
                self.assertIn("checked: Pandoc reads the same tables", str(stdout.write.call_args_list))
                if timeout:
                    process.assert_called_once()
                    self.assertEqual(process.call_args.args[1], timeout)
                else:
                    process.assert_not_called()
                    self.assertIn("soffice-timeout", str(stderr.write.call_args_list))

    def test_inline_data_round_trips_too(self):
        result = self.extract(inline=True)
        self.assertEqual(result.files, {})
        self.assertIn("```\nKey,What it does,Example\n", result.text)
        self.assertEqual(tables.same_tables(PANDOC, DOCUMENT, result.text, self.directory, FILTER), [])

    def test_expanding_gives_the_tables_back(self):
        result = self.extract()
        back = tables.expand(result.text, self.directory)
        self.assertEqual(back.changed, 4)
        self.assertEqual(len(tables.find_tables(back.text)), 5 - 1)
        again = tables.pandoc_tables(PANDOC, back.text, self.directory)
        before = tables.pandoc_tables(PANDOC, DOCUMENT, self.directory)
        self.assertEqual([t["head"] for t in again], [t["head"] for t in before])
        self.assertEqual([t["bodies"] for t in again], [t["bodies"] for t in before])
        self.assertEqual([t["aligns"] for t in again], [t["aligns"] for t in before])
        self.assertEqual(again[0]["caption"], before[0]["caption"])
        if PANDOC_VERSION >= (3, 8, 2):
            self.assertEqual(again[0]["id"], "tbl:settings")

    def test_a_table_longer_than_the_default_cap_is_not_cut(self):
        rows = "\n".join(f"| {n} | {n * n} |" for n in range(1, 31))
        text = f"| n | square |\n|---|---|\n{rows}\n"
        result = self.extract(text)
        self.assertIn("rows=all", result.text)
        self.assertEqual(tables.same_tables(PANDOC, text, result.text, self.directory, FILTER), [])

    def test_a_data_row_of_dashes_is_marked_as_data(self):
        text = "| a | b |\n|---|---|\n| --- | --- |\n| 1 | 2 |\n"
        result = self.extract(text)
        self.assertIn("separator=none", result.text)
        self.assertEqual(tables.same_tables(PANDOC, text, result.text, self.directory, FILTER), [])

    @needs_pandoc(3, 8, 2, why="the caption's {#id} is the table's identifier from then on")
    def test_a_caption_with_quotes_goes_under_the_block(self):
        text = '| a | b |\n|---|---|\n| 1 | 2 |\n\n: Say "hi" {#tbl:q}\n'
        result = self.extract(text)
        self.assertNotIn("caption=", result.text)
        self.assertIn(': Say "hi" {#tbl:q}', result.text)
        self.assertEqual(tables.same_tables(PANDOC, text, result.text, self.directory, FILTER), [])

    def test_a_table_whose_cells_are_blocks_is_left_with_the_reason(self):
        text = ("+------+------------------+\n| a    | b                |\n+======+==================+\n"
                "| 1    | - one            |\n|      | - two            |\n+------+------------------+\n")
        result = tables.extract(text, self.directory, pandoc=PANDOC)
        self.assertEqual(result.changed, 0)
        self.assertEqual(result.text, text)
        self.assertTrue(any(line.startswith("SKIP") for line in result.report))

    def test_names_must_match_the_table_count(self):
        with self.assertRaises(tables.TablesError) as caught:
            tables.extract(DOCUMENT, self.directory, pandoc=PANDOC, names=["a", "b"])
        self.assertIn("2 names given for 4 tables", str(caught.exception))
        result = self.extract(names=["one", "two", "three", "four"])
        self.assertTrue((self.directory / "tables" / "three.csv").is_file())
        self.assertIn('file="tables/one.csv"', result.text)

    def test_an_existing_file_with_other_content_is_not_overwritten(self):
        (self.directory / "tables").mkdir()
        (self.directory / "tables" / "table4.csv").write_text("other\n", encoding="utf-8")
        result = tables.extract(DOCUMENT, self.directory, pandoc=PANDOC)
        self.assertIn("tables/table4-2.csv", result.text)
        with self.assertRaises(tables.TablesError):
            tables.extract(DOCUMENT, self.directory, pandoc=PANDOC, names=["a", "b", "c", "table4"])

    def test_a_given_folder_is_used(self):
        result = self.extract(directory="data/csv")
        self.assertIn('file="data/csv/', result.text)
        self.assertTrue((self.directory / "data" / "csv").is_dir())


IGNORING = """---
title: Ignore
---

<!-- pdfmd: ignore -->
| A | B |
|---|---|
| 1 | 2 |

| C | D |
|---|---|
| 3 | 4 |

: Kept

<!-- pdfmd: ignore -->

| E | F |
|---|---|
| 5 | 6 |

: Under caption

::: {.csv delimiter=semicolon caption="Fruit"}
name;qty
Pen;3
:::

<!-- pdfmd: ignore -->
::: {.csv}
x,y
1,2
:::

::: {.csv}
p,q
9,8
:::
"""


class Ignoring(unittest.TestCase):
    def test_a_comment_above_a_table_or_under_its_caption_marks_it(self):
        found = tables.find_tables(IGNORING)
        self.assertEqual([table.ignored for table in found], [True, False, True])
        blocks = tables.find_csv_blocks(IGNORING)
        self.assertEqual([block.ignored for block in blocks], [False, True, False])

    def test_the_comment_under_a_caption_belongs_to_the_next_table_not_the_one_before(self):
        text = "| a |\n|---|\n| 1 |\n\n: One\n\n<!-- pdfmd: ignore -->\n\n| b |\n|---|\n| 2 |\n"
        self.assertEqual([table.ignored for table in tables.find_tables(text)], [False, True])

    def test_a_comment_after_the_last_thing_marks_it(self):
        text = "| a |\n|---|\n| 1 |\n\n: One\n\n<!-- pdfmd: ignore -->\n"
        self.assertEqual([table.ignored for table in tables.find_tables(text)], [True])

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_extract_and_expand_leave_marked_things_alone_and_say_so(self):
        done = tables.extract(IGNORING, Path("."), pandoc=PANDOC, inline_csv=True)
        self.assertEqual(sum("marked <!-- pdfmd: ignore -->" in line for line in done.report), 3)
        self.assertIn("| A | B |", done.text)                          # marked: still a table
        self.assertIn("| E | F |", done.text)
        self.assertIn("1,2", done.text)                               # marked: its data is still inside
        self.assertNotIn("| C | D |", done.text)
        self.assertIn("<!-- pdfmd: ignore -->", done.text)            # the comments stay
        self.assertEqual(sorted(done.files), ["tables/csv3.csv", "tables/fruit.csv", "tables/kept.csv"])
        back = tables.expand(done.text, Path("."))
        self.assertIn("SKIP", " ".join(back.report))

    def test_comments_that_start_with_pdfmd_survive_stripping_and_the_build_notes_do_not(self):
        text = ("Text\n\n<!-- pdfmd: ignore -->\n| a |\n|---|\n| 1 |\n\n<!-- a remark -->\n\n"
                "<!-- ====\n     BUILD NOTES\n\n     Compiled with pdfmd v1 -- 2026-10-09 10:00:00\n     ==== -->\n")
        stripped = pdfmd.strip_markdown_comments(text)
        self.assertIn("<!-- pdfmd: ignore -->", stripped)
        self.assertNotIn("a remark", stripped)
        self.assertNotIn("BUILD NOTES", stripped)


@unittest.skipUnless(PANDOC, "needs Pandoc")
class InlineCsv(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-inline-csv-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.env = {**os.environ, **config_env(self.directory / "xdg"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
        (self.directory / "doc.md").write_text(IGNORING, encoding="utf-8")

    def run_pdfmd(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8", env=self.env)

    def test_inline_blocks_stay_inside_unless_asked(self):
        done = self.run_pdfmd("--extract-tables", "doc.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("name;qty", (self.directory / "doc.md").read_text(encoding="utf-8"))
        self.assertFalse((self.directory / "tables" / "fruit.csv").exists())

    def test_the_flag_moves_their_data_to_files_with_their_attributes_kept(self):
        done = self.run_pdfmd("--extract-inline-csv", "doc.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("checked: Pandoc reads the same tables", done.stdout)
        text = (self.directory / "doc.md").read_text(encoding="utf-8")
        self.assertIn('::: {.csv delimiter=semicolon caption="Fruit" file="tables/fruit.csv"}', text)
        self.assertEqual((self.directory / "tables" / "fruit.csv").read_text(encoding="utf-8"), "name;qty\nPen;3\n")
        self.assertIn("x,y\n1,2", text)                              # the marked block kept its data
        again = self.run_pdfmd("--extract-inline-csv", "doc.md")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("SKIP  csv block 1: marked", again.stdout)      # only the marked block still holds data


class OldPandoc(unittest.TestCase):
    def test_a_caption_with_attributes_is_left_when_pandoc_would_read_them_as_words(self):
        text = "| a | b |\n|---|---|\n| 1 | 2 |\n\n: Stock {#tbl:stock}\n"
        old = tables.extract(text, Path("."), pandoc=PANDOC, pandoc_version=(3, 1, 3))
        self.assertEqual(old.changed, 0)
        self.assertIn("reads them as text", " ".join(old.report))
        self.assertIn("3.8.2", " ".join(old.report))
        if PANDOC and PANDOC_VERSION >= (3, 8, 2):
            new = tables.extract(text, Path("."), pandoc=PANDOC, pandoc_version=PANDOC_VERSION)
            self.assertEqual(new.changed, 1)


class Expand(unittest.TestCase):
    def test_expand_scopes_soffice_limits_without_loosening_them(self):
        from pdfmd_run import command_line_parser
        from pdfmd_tables import sheets
        from pdfmd_tables.command import tables_command

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "sheet.ods").touch()
            parser, _ = command_line_parser()
            source = root / "doc.md"
            for configured, document, expected in ((19, 0, 0), (0, 19, 0), (19, 3, 3), (19, -1, 19)):
                with self.subTest(configured=configured, document=document):
                    source.write_text("---\npdfmd-options: {soffice-timeout: " + str(document)
                                      + "}\n---\n\n::: {.csv file=sheet.ods}\n:::\n", encoding="utf-8")
                    args = parser.parse_args(["--expand-tables", str(source), "--dry-run"])
                    reached = []
                    def discover():
                        reached.append(pdfmd.soffice_limit())
                        return None
                    with mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": ""}), mock.patch.object(
                            pdfmd, "SOFFICE_TIMEOUT_NOW", configured), mock.patch.object(
                            pdfmd, "config_options", return_value={"soffice-timeout": configured}), mock.patch.object(
                            pdfmd, "resolve_soffice", side_effect=discover), mock.patch.object(
                            pdfmd, "run_soffice", side_effect=AssertionError("real launcher must not be reached")), mock.patch.object(
                            sheets, "_with_pandas", side_effect=ImportError), mock.patch("sys.stdout"):
                        self.assertEqual(tables_command(args), 0)
                        self.assertEqual(reached, [expected] if expected else [])
                        self.assertEqual(pdfmd.SOFFICE_TIMEOUT_NOW, configured)

    def test_a_csv_block_becomes_a_pipe_table_with_its_caption_and_alignment(self):
        text = ('::: {.csv align="lr" caption="Masses {#tbl:m}" widths="1,3"}\n```\nname,mass\n"a, b",1\n```\n:::\n')
        result = tables.expand(text, Path("."))
        self.assertEqual(result.text, "| name | mass |\n|:--|--------:|\n| a, b | 1 |\n\n: Masses {#tbl:m}\n\n{widths=\"25% 75%\"}\n")  # 1:3, colons counted

    def test_expansion_keeps_explicit_widths_as_table_attributes(self):
        source = '::: {.csv widths="1,3" caption="Results"}\n```\na,b\nx,2\n```\n:::\n'
        result = tables.expand(source, Path("."))
        self.assertIn('{widths="25% 75%"}', result.text)
        self.assertIn(': Results', result.text)

    def test_expansion_keeps_repaired_widths_and_extra_fields(self):
        source = '::: {.csv widths="40% *"}\n```\nA,B\nx,xx,xxxx\n```\n:::\n'
        result = tables.expand(source, Path("."))
        self.assertIn('| x | xx | xxxx |', result.text)
        self.assertIn('{widths="40% 20% 40%"}', result.text)
        self.assertEqual(sum("CSV widths: repaired" in line for line in result.report), 1)

    def test_expansion_says_which_widths_it_cannot_use(self):
        """v3.35.121: the same words as the CSV Lua filter."""
        for value, said in (("keep", "{widths=keep} at the end of its caption"), ("3cm,*", 'widths="30%,*"'), ("auto", None), ("", None)):
            source = f'::: {{.csv widths="{value}"}}\n```\na,b\nx,2\n```\n:::\n'
            result = tables.expand(source, Path("."))
            lines = [line for line in result.report if line.startswith("WARN")]
            self.assertEqual(len(lines), 1 if said else 0, lines)
            self.assertIn(said or "", "".join(lines))
            self.assertNotIn("{widths", result.text)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_expanded_widths_survive_the_checkout_pipeline(self):
        from pdfmd_tables.celltags import normalise
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = root / "doc.md"
            document.write_text('---\ntitle: Widths\n---\n\n::: {.csv widths="1,3"}\n```\na,b\nx,2\n```\n:::\n', encoding="utf-8")
            env = {**os.environ, "XDG_CONFIG_HOME": str(root / "config"), "XDG_CACHE_HOME": str(root / "cache"),
                   "XDG_DATA_HOME": str(root / "data"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
            command = [sys.executable, str(ROOT / "scripts" / "pdfmd")]
            def run(*args):
                result = subprocess.run([*command, *args], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)
            run("doc.md", "--to", "html", "-o", "before.html")
            run("--expand-tables", "doc.md")
            run("doc.md", "--to", "html", "-o", "after.html")
            for name in ("before.html", "after.html"):
                html = (root / name).read_text(encoding="utf-8")
                self.assertIn('width: 25%', html)
                self.assertIn('width: 75%', html)
            prepared = normalise(document.read_text(encoding="utf-8")).text
            latex = subprocess.run([PANDOC, "-f", "markdown", "-t", "latex", "-M", "pdfmd-tblr=off",
                                    "--lua-filter", str(ROOT / "lib" / "pdfmd_lua" / "cellalign.lua")],
                                   input=prepared, capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(latex.returncode, 0, latex.stderr)
            self.assertIn(r"\real{0.25", latex.stdout)
            self.assertIn(r"\real{0.75", latex.stdout)

    def test_all_rows_are_kept_whatever_the_cap(self):
        data = "n\n" + "\n".join(str(n) for n in range(30)) + "\n"
        result = tables.expand("::: {.csv}\n```\n" + data + "```\n:::\n", Path("."))
        self.assertEqual(result.text.count("\n| "), 30)

    def test_expand_auto_delimiter_sniffs_data(self):
        for delimiter, data in ((",", "Name,Amount\nx,2\n"), (";", "Name;Amount\nx;2\n")):
            with self.subTest(delimiter=delimiter):
                result = tables.expand('::: {.csv delimiter="auto"}\n' + data + ':::\n', Path("."))
                self.assertIn("| Name | Amount |", result.text)
                self.assertIn("| x", result.text)

    def test_a_missing_file_is_reported_and_left(self):
        text = '::: {.csv file="missing.csv"}\n:::\n'
        result = tables.expand(text, Path(tempfile.gettempdir()))
        self.assertEqual(result.changed, 0)
        self.assertEqual(result.text, text)
        self.assertTrue(result.report[0].startswith("SKIP"))


@unittest.skipUnless(PANDOC, "needs Pandoc")
class CommandLine(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-tables-cli-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        (self.directory / "doc.md").write_text(DOCUMENT, encoding="utf-8")
        self.env = {**os.environ, **config_env(self.directory / "xdg"), "PDFMD_CONFIG": ""}
        self.env.pop("PDFMD_NO_PROMPT", None)       # the backup-folder note is checked below, and PDFMD_NO_PROMPT silences it

    def run_pdfmd(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8", env=self.env)

    def test_a_dry_run_writes_nothing(self):
        done = self.run_pdfmd("--extract-tables", "doc.md", "--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.directory / "doc.md").read_text(encoding="utf-8"), DOCUMENT)
        self.assertFalse((self.directory / "tables").exists())
        self.assertFalse((self.directory / ".backups").exists())
        self.assertIn("would write tables/table4.csv", done.stdout)

    def test_extract_backs_up_the_old_file_and_expand_undoes_it(self):
        done = self.run_pdfmd("--extract-tables", "doc.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("checked: Pandoc reads the same tables", done.stdout)
        self.assertIn("backups go to .backups/", done.stdout)
        [backup] = list((self.directory / ".backups").iterdir())
        self.assertEqual(backup.read_text(encoding="utf-8"), DOCUMENT)
        self.assertTrue((self.directory / "tables" / "table4.csv").is_file())
        self.assertIn("::: {.csv", (self.directory / "doc.md").read_text(encoding="utf-8"))
        again = self.run_pdfmd("--extract-tables", "doc.md")
        self.assertIn("no tables found", again.stdout)
        self.assertNotIn("backups go to", again.stdout)         # said once
        back = self.run_pdfmd("--expand-tables", "doc.md")
        self.assertEqual(back.returncode, 0, back.stderr)
        self.assertNotIn("::: {.csv", (self.directory / "doc.md").read_text(encoding="utf-8"))
        self.assertEqual(len(list((self.directory / ".backups").iterdir())), 2)

    def test_wrong_name_count_is_an_error_that_changes_nothing(self):
        done = self.run_pdfmd("--extract-tables", "doc.md", "--table-names", "a,b")
        self.assertEqual(done.returncode, 1)
        self.assertIn("2 names given for 4 tables", done.stderr)
        self.assertEqual((self.directory / "doc.md").read_text(encoding="utf-8"), DOCUMENT)

    def test_an_existing_backup_folder_of_the_older_spelling_is_kept_using(self):
        (self.directory / "backup").mkdir()
        self.run_pdfmd("--extract-tables", "doc.md")
        self.assertEqual(len(list((self.directory / "backup").iterdir())), 1)
        self.assertFalse((self.directory / ".backups").exists())


MIXED = """---
title: Mixed
---

# Mixed

::: {.csv delimiter=semicolon caption="Inline one"}
a;b;c
1;2;3
:::

::: {.csv file="old.csv"}
:::

| Name | Qty |
|------|----:|
| Pen  |   3 |

+------+----------+
| H1   | H2       |
+======+==========+
| a    | - item 1 |
|      | - item 2 |
+------+----------+

-------  ------
 1        2
 3        4
-------  ------

| X | Y |
|---|---|
| 1 | 2 |
"""


class MixedDocument(unittest.TestCase):
    """csv blocks and tables side by side; a table that cannot be CSV, or a check that fails."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-tables-mixed-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        (self.directory / "doc.md").write_text(MIXED, encoding="utf-8")
        (self.directory / "old.csv").write_text("p,q\n7,8\n", encoding="utf-8")
        self.env = {**os.environ, **config_env(self.directory / "xdg"), "PDFMD_CONFIG": ""}

    def run_pdfmd(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8", env=self.env)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_extract_leaves_csv_blocks_and_unconvertible_tables_alone(self):
        done = self.run_pdfmd("--extract-tables", "doc.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("SKIP  table 2: its cells hold more than one line", done.stdout)
        self.assertIn("SKIP  table 3: it has no header row", done.stdout)      # the headerless simple table
        after = (self.directory / "doc.md").read_text(encoding="utf-8")
        self.assertIn('::: {.csv delimiter=semicolon caption="Inline one"}', after)
        self.assertIn("a;b;c\n1;2;3", after)                                    # the inline block is untouched
        self.assertIn('::: {.csv file="old.csv"}', after)
        self.assertIn("| a    | - item 1 |", after)                             # the skipped grid table is as it was
        self.assertEqual(after.count("::: {.csv"), 4)
        back = self.run_pdfmd("--expand-tables", "doc.md")
        self.assertEqual(back.returncode, 0, back.stderr)
        self.assertEqual((self.directory / "old.csv").read_text(encoding="utf-8"), "p,q\n7,8\n")

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_document_read_as_gfm_has_pipe_tables_only(self):
        gfm = MIXED.replace("---\ntitle: Mixed\n---\n\n", "", 1)
        (self.directory / "doc.md").write_text(gfm, encoding="utf-8")
        done = self.run_pdfmd("--extract-tables", "--from", "gfm+fenced_divs", "doc.md")     # gfm asked for: since 3.32.5 a grid table would switch the reader
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("NOTE  2 grid/simple tables left as they are", done.stdout)
        after = (self.directory / "doc.md").read_text(encoding="utf-8")
        self.assertIn("| a    | - item 1 |", after)
        self.assertIn(" 1        2", after)
        self.assertEqual(after.count("::: {.csv"), 4)                         # 2 existing + the 2 pipe tables

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_grid_and_simple_tables_without_front_matter_switch_to_the_markdown_reader(self):
        gfm = MIXED.replace("---\ntitle: Mixed\n---\n\n", "", 1)
        (self.directory / "doc.md").write_text(gfm, encoding="utf-8")
        done = self.run_pdfmd("--extract-tables", "doc.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("left as they are", done.stdout)                         # read as Pandoc's Markdown: they are tables
        self.assertIn("SKIP  table 2: its cells hold more than one line", done.stdout)
        self.assertIn("SKIP  table 3: it has no header row", done.stdout)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_a_failed_check_stops_the_document_and_writes_nothing(self):
        from unittest import mock
        with mock.patch.object(tables, "same_tables", return_value=["table 1 differs"]), \
                mock.patch.object(sys, "argv", ["pdfmd", "--extract-tables", str(self.directory / "doc.md")]), \
                mock.patch.dict(os.environ, self.env, clear=True):
            with self.assertRaises(SystemExit) as raised:
                pdfmd.main()
        self.assertEqual(raised.exception.code, 1)
        self.assertEqual((self.directory / "doc.md").read_text(encoding="utf-8"), MIXED)
        self.assertFalse((self.directory / "tables").exists())
        self.assertFalse((self.directory / ".backups").exists())


class BackupDirectory(unittest.TestCase):
    def test_default_legacy_and_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory) / "d.md"
            self.assertEqual(pdfmd.backup_directory(document, {"dir": ""}), Path(directory) / ".backups")
            (Path(directory) / "backups").mkdir()
            self.assertEqual(pdfmd.backup_directory(document, {"dir": ""}), Path(directory) / "backups")
            self.assertEqual(pdfmd.backup_directory(document, {"dir": "old"}), Path(directory) / "old")
            elsewhere = Path(tempfile.gettempdir()) / "abs"
            self.assertEqual(pdfmd.backup_directory(document, {"dir": str(elsewhere)}), elsewhere)


class BareCsv(unittest.TestCase):
    """The bare `::: csv` (v3.30.15) is a `.csv` block for --extract-tables, --expand-tables and --check too."""

    BARE = "# H\n\n::: csv\nname,qty\nwater,3\nacid,4\n:::\n\n: Fruit {#tbl:fruit}\n\nSee @tbl:fruit.\n"

    def test_the_scan_finds_it_and_only_it(self):
        [block] = tables.find_csv_blocks(self.BARE)
        self.assertEqual((block.classes, block.data, block.attribute_text), (["csv"], "name,qty\nwater,3\nacid,4", ".csv"))
        for other in ("::: csvfile\nx\n:::\n", "::: csv-x\nx\n:::\n", "::: csv extra\nx\n:::\n", "::: {.csvx}\nx\n:::\n"):
            self.assertEqual(tables.find_csv_blocks(other), [], other)
        [indented] = tables.find_csv_blocks("- item\n\n  ::: csv\n  a,b\n  :::\n")
        self.assertEqual(indented.indent, "  ")

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_extract_inline_moves_its_data_to_a_file_and_names_it_in_braces(self):
        done = tables.extract(self.BARE, Path("."), pandoc=PANDOC, inline_csv=True)
        self.assertEqual(done.changed, 1, done.report)
        self.assertIn('::: {.csv file="tables/csv1.csv"}\n:::', done.text)
        self.assertNotIn("::: csv\n", done.text)
        self.assertEqual(done.files["tables/csv1.csv"], "name,qty\nwater,3\nacid,4\n")

    def test_a_marked_bare_block_is_skipped(self):
        text = "<!-- pdfmd: ignore -->\n::: csv\na,b\n:::\n"
        done = tables.extract(text, Path("."), pandoc=PANDOC, inline_csv=True)
        self.assertEqual((done.changed, done.text), (0, text))
        self.assertTrue(any(line.startswith("SKIP") for line in done.report), done.report)

    def test_expand_makes_a_pipe_table_of_it_and_keeps_its_caption(self):
        done = tables.expand(self.BARE, Path("."))
        self.assertEqual(done.changed, 1)
        self.assertIn("| name | qty |\n|---|---|\n| water | 3 |\n| acid | 4 |\n", done.text)
        self.assertIn(": Fruit {#tbl:fruit}", done.text)
        self.assertNotIn("::: csv", done.text)

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_standalone_csv_uses_pandocs_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "data.csv").write_text("k,v\nBareFixture,2\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "data.csv", "-o", "out.html"],
                                  cwd=directory, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("<td>BareFixture</td>", (directory / "out.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(PANDOC, "needs Pandoc")
    def test_the_command_lines_and_check(self):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-bare-csv-"))
        self.addCleanup(shutil.rmtree, directory, True)
        env = {**os.environ, "XDG_CONFIG_HOME": str(directory / "xdg"), "APPDATA": str(directory / "xdg"), "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}

        def run(*args):
            return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], cwd=directory, capture_output=True, text=True, encoding="utf-8", env=env)

        (directory / "doc.md").write_text("---\ntitle: T\n---\n\n" + self.BARE, encoding="utf-8")
        before = run("doc.md", "--check")
        self.assertEqual((before.returncode, "no problems" in before.stdout), (0, True), before.stdout + before.stderr)
        extracted = run("--extract-inline-csv", "doc.md")
        self.assertEqual(extracted.returncode, 0, extracted.stdout + extracted.stderr)
        self.assertIn('::: {.csv file="tables/csv1.csv"}', (directory / "doc.md").read_text(encoding="utf-8"))
        self.assertTrue((directory / "tables" / "csv1.csv").is_file())
        expanded = run("--expand-tables", "doc.md")
        self.assertEqual(expanded.returncode, 0, expanded.stdout + expanded.stderr)
        self.assertIn("| water | 3 |", (directory / "doc.md").read_text(encoding="utf-8"))
        # --check reads the bare block as it reads the braced one: the same findings for the same data, and a missing file= is still named
        for opener in ("::: {.csv}", "::: csv"):
            (directory / "c.md").write_text(f"---\ntitle: T\n---\n\n# H\n\n{opener}\nname,ref\nwater,@fig:nope\n:::\n", encoding="utf-8")
            checked = run("c.md", "--check")
            self.assertIn("c.md:9: error: @fig:nope has no {#fig:nope} to point at", checked.stdout, opener)
        (directory / "m.md").write_text('---\ntitle: T\n---\n\n::: {.csv file="gone.csv"}\n:::\n', encoding="utf-8")
        self.assertIn("data file not found: gone.csv", run("m.md", "--check").stdout)


if __name__ == "__main__":
    unittest.main()
