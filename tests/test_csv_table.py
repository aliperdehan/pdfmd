"""`::: {.csv file=...}` blocks: Pandoc Markdown cells, captions after the block or inside it."""

from __future__ import annotations

import json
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


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class CsvTables(unittest.TestCase):
    def native(self, markdown: str, data: str = "Name,Formula\nwater,H~2~O\nacid,$x^2$\n") -> str:
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-"))
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "d.csv").write_text(data, encoding="utf-8")
        (directory / "d.md").write_text("---\ntitle: T\n---\n\n" + markdown, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", "native", "-o", "out.native",
                               "--no-stamp", "--no-backup", "--no-auto", "crossref"], cwd=directory, capture_output=True,
                              text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})
        self.assertEqual(done.returncode, 0, done.stderr)
        return (directory / "out.native").read_text(encoding="utf-8")

    def test_cells_are_pandoc_markdown_by_default_and_gfm_on_request(self):
        block = '::: {.csv file="d.csv"%s}\n:::\n'
        default = self.native(block % "")
        self.assertIn("Subscript", default)
        self.assertIn("Math InlineMath", default)
        gfm = self.native(block % ' reader="gfm"')
        self.assertNotIn("Subscript", gfm)

    def test_a_caption_with_several_attribute_words_is_read_and_a_brace_in_prose_is_not(self):
        out = self.native('::: {.csv file="d.csv"}\n:::\n\n: Raw data {#tbl:raw keep=9}\n\nAfter.\n')
        self.assertIn('( "tbl:raw" , [] , [ ( "keep" , "9" ) ] )', out)
        self.assertNotIn("keep=9", out.replace('"keep" , "9"', ""))
        prose = self.native('::: {.csv file="d.csv"}\n:::\n\n: Set {x} and {y}\n')
        self.assertIn('Str "{x}"', prose)

    def test_keep_on_the_div_reaches_the_table_and_the_caption_wins(self):
        block = '::: {.csv file="d.csv" %s}\n:::\n%s'
        self.assertIn('( "" , [] , [ ( "keep" , "4" ) ] )', self.native(block % ("keep=4", "")))
        self.assertIn('( "" , [ "keep" ] , [] )', self.native(block % (".keep", "")))
        self.assertIn('( "" , [ "nokeep" ] , [] )', self.native(block % (".nokeep", "")))
        both = self.native(block % ("keep=4", "\n: Raw {keep=9}\n"))
        self.assertIn('[ ( "keep" , "9" ) ]', both)
        self.assertNotIn('"keep" , "4"', both)

    def test_a_caption_line_after_the_block_becomes_the_tables_caption(self):
        out = self.native('::: {.csv file="d.csv"}\n:::\n\n: Raw data, H~2~O {#tbl:raw}\n\nAfter.\n')
        self.assertNotIn('Str ":"', out)
        self.assertIn('"tbl:raw"', out)
        self.assertIn("Raw", out.split("Caption")[1])
        self.assertNotIn("{#tbl:raw}", out)
        self.assertIn('Str "After."', out)

    def test_table_colon_form_works_too(self):
        out = self.native('::: {.csv file="d.csv"}\n:::\n\nTable: Plain caption\n')
        self.assertNotIn('Str "Table:"', out)
        self.assertIn('Str "Plain"', out)

    def test_the_caption_can_sit_in_the_attributes(self):
        out = self.native('::: {.csv file="d.csv" caption="Inside *the* block" #tbl:in}\n:::\n\n: Not used by the table\n')
        self.assertIn('"tbl:in"', out)
        self.assertIn("Emph", out.split("Caption")[1])
        self.assertIn('Str "Not"', out)           # a later paragraph is left alone when the block carried its own caption

    def test_a_table_without_a_caption_has_none(self):
        out = self.native('::: {.csv file="d.csv"}\n:::\n\nPlain paragraph.\n')
        self.assertIn("(Caption Nothing [])", out)


class TabTables(unittest.TestCase):
    """`.tsv` as a second name of `.csv`, and tabs typed into a block, which Pandoc turns into spaces before anything reads them."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pdfmd-tsv-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def write(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_bytes(text.encode("utf-8"))

    def run_pdfmd(self, *words):
        return subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), *words], cwd=self.root, capture_output=True, encoding="utf-8", timeout=60)

    def rows(self, *words):
        """The cells of every table of the output, row by row."""
        done = self.run_pdfmd("d.md", "-t", "gfm", "-o", "out.md", "--rewrite", "--no-stamp", *words)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        lines = (self.root / "out.md").read_text(encoding="utf-8").splitlines()
        return [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines if line.strip().startswith("|") and "--" not in line], done.stdout + done.stderr

    TYPED = "Name\tNote\nwater, pure\t18\n\tonly this\n"
    WANTED = [["Name", "Note"], ["water, pure", "18"], ["", "only this"]]

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_every_way_to_write_the_block(self):
        self.write("m.tsv", self.TYPED)
        fenced = "```\n" + self.TYPED + "```\n"
        for block in ("::: tsv\n" + self.TYPED + ":::\n", "::: {.tsv}\n" + fenced + ":::\n", '::: {.tsv file="m.tsv"}\n:::\n', ':::: {#tbl:a .tsv}\n' + self.TYPED + "::::\n",
                      ("::: tsv\n" + self.TYPED + ":::\n").replace("\n", "\r\n"), "- item\n\n" + "".join("  " + line + "\n" for line in ("::: tsv\n" + self.TYPED + ":::").split("\n"))):
            with self.subTest(block=block):
                self.write("d.md", "Text.\n\n" + block)
                rows, said = self.rows()
                self.assertEqual(rows, self.WANTED)
                self.assertNotIn("delimiter", said, "the name promises tabs")
        for block in ("::: csv\n" + self.TYPED + ":::\n", "::: {.csv}\n" + fenced + ":::\n"):
            with self.subTest(block=block):
                self.write("d.md", block)
                rows, said = self.rows()
                self.assertEqual(rows, self.WANTED)
                self.assertIn("read with tabs", said)
        self.write("d.md", "::: {.tsv delimiter=semicolon}\na;b\n1;2\n:::\n")
        self.assertEqual(self.rows()[0], [["a", "b"], ["1", "2"]])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_what_is_not_a_table_stays_as_it_is(self):
        sample = "```\n::: tsv\na\tb\n:::\n```\n\n::: tsvfile\nc\td\n:::\n"
        self.write("d.md", sample + "\n::: tsv\n" + self.TYPED + ":::\n")
        self.assertEqual(self.rows()[0], self.WANTED)
        shown = (self.root / "out.md").read_text(encoding="utf-8")
        self.assertIn("a   b", shown)
        self.assertEqual(self.rows("--no-csv")[0], [])
        for words in (("--no-csv",), ("--no-auto", "csvtable")):
            self.write("d.md", "::: tsv\n```\na\tb\n```\n:::\n")
            self.rows(*words)
            self.assertNotIn("\U00100009", (self.root / "out.md").read_text(encoding="utf-8"), words)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_parts_extraction_and_the_merged_source(self):
        self.write("d.md", "---\ntitle: T\npdfmd-options: {parts: auto}\n---\n")
        self.write("parts/1.md", "# One\n\n::: {#tbl:note .tsv}\n" + self.TYPED + ":::\n")
        self.assertEqual(self.rows()[0], self.WANTED)
        self.write("one.md", "::: {#tbl:note .tsv}\n" + self.TYPED + ":::\n")
        done = self.run_pdfmd("--extract-tables", "--extract-inline-csv", "one.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("note.tsv", done.stdout + done.stderr)
        self.assertEqual((self.root / "tables" / "note.tsv").read_text(encoding="utf-8"), self.TYPED)
        self.assertIn('::: {#tbl:note .tsv file="tables/note.tsv"}', (self.root / "one.md").read_text(encoding="utf-8"))

    def test_the_built_in_renderer_and_the_check(self):
        import pdfmd

        for attributes in (".tsv", "#tbl:a .tsv"):
            self.assertEqual([line.count("|") for line in pdfmd.csv_div_table(attributes, self.root, None, self.TYPED.rstrip("\n"))], [3, 3, 3, 3])
        self.assertTrue(pdfmd.CSV_DIV_LINE_RE.match("::: tsv") and not pdfmd.CSV_DIV_LINE_RE.match("::: tsv-x"))
        self.write("d.md", "# A\n\n::: {.tsv file=\"none.tsv\"}\n:::\n")
        self.assertIn("data file not found: none.tsv", self.run_pdfmd("--check", "d.md").stdout)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class CsvPaths(unittest.TestCase):
    def test_parent_absolute_symlink_and_resource_paths_require_permission(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "project"
            project.mkdir()
            outside = root / "outside.csv"
            outside.write_text("label,value\nOUTSIDEFIXTURE,12\n", encoding="utf-8")
            paths = [("../outside.csv", ()), (outside.as_posix(), ()), ("outside.csv", ("--resource-path", ".."))]
            link = project / "link.csv"
            try:
                link.symlink_to(outside)
            except OSError:
                pass
            else:
                paths.append((link.name, ()))
            for path, options in paths:
                with self.subTest(path=path):
                    (project / "d.md").write_text(f'::: {{.csv file="{path}"}}\n:::\n', encoding="utf-8")
                    command = [sys.executable, str(ROOT / "scripts/pdfmd"), "d.md", "-o", "out.html",
                               "--rewrite", "--no-stamp", "--json", *options]
                    for allow in ((), ("--allow-document-limits", "tool-paths")):
                        done = subprocess.run([*command, *allow], cwd=project, capture_output=True,
                                              encoding="utf-8", timeout=30)
                        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                        output = (project / "out.html").read_text(encoding="utf-8")
                        if allow:
                            self.assertIn("OUTSIDEFIXTURE", output)
                        else:
                            self.assertNotIn("OUTSIDEFIXTURE", output)
                            self.assertIn("csv-path-refused", done.stdout)
                            self.assertIn("--allow-document-limits tool-paths", done.stderr)

    def test_a_file_trusted_for_one_document_is_read_by_it_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            project = root / "project"
            (project / "parts").mkdir(parents=True)
            outside, other = root / "my table.csv", root / "other.csv"
            outside.write_text("label,value\nOUTSIDEFIXTURE,12\n", encoding="utf-8")
            other.write_text("label,value\nOTHERFIXTURE,12\n", encoding="utf-8")
            block = '::: {.csv file="../my table.csv"}\n:::\n'
            (project / "d.md").write_text("---\ntitle: T\npdfmd-options: {parts: auto}\n---\n", encoding="utf-8")
            (project / "parts" / "1.md").write_text("# One\n\n" + block, encoding="utf-8")
            (project / "alone.md").write_text(block, encoding="utf-8")
            environment = {**os.environ, "XDG_DATA_HOME": str(root / "data"), "LOCALAPPDATA": str(root / "data")}

            def run(*words):
                return subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), *map(str, words)], cwd=project, capture_output=True, encoding="utf-8", timeout=60, env=environment)

            def table(document, *words):
                done = run(document, "-o", "out.html", "--rewrite", "--no-stamp", "--json", *words)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                read = "FIXTURE" in (project / "out.html").read_text(encoding="utf-8")
                self.assertEqual("csv-path-refused" in done.stdout, not read)
                return read

            self.assertFalse(table("d.md"))
            self.assertIn("--trust-file", run("d.md", "-o", "out.html", "--rewrite").stderr)
            done = run("--trust-file", "../my table.csv", "parts/1.md")
            self.assertEqual((done.returncode, done.stdout.count("may read")), (0, 2), done.stdout + done.stderr)      # the part, and the document that it belongs to
            run("--trust-file", "../my table.csv", "d.md")
            self.assertTrue(table("d.md"))
            self.assertFalse(table("alone.md"), "another document of the folder")
            shown = json.loads(run("--show-config", "--json").stdout)["trusted_files"]
            self.assertEqual(shown, [{"file": str(outside), "document": str(project / name)} for name in ("d.md", "parts/1.md")])
            self.assertEqual(run("--show-config").stdout.count("Trusted file "), 2)
            (project / "own.md").write_text("---\nmetadata-files: [own.yaml]\n---\n\ntext\n", encoding="utf-8")
            (project / "own.yaml").write_text("lang: en\n", encoding="utf-8")
            (project / "parts" / "1.md").rename(project / "parts" / "gone.md")
            asked = run("own.md", "--show-config")          # about the document that was named, not the last one on the list, which may be gone
            self.assertEqual((asked.returncode, asked.stdout.count("Trusted file ")), (0, 2), asked.stdout + asked.stderr)
            (project / "parts" / "gone.md").rename(project / "parts" / "1.md")

            lists = [path for path in (root / "data").rglob("*.json") if path.parent.name == "links"]
            self.assertEqual(len(lists), 2)
            try:                                                    # the name leads elsewhere now: only the file that was chosen is allowed
                outside.rename(root / "kept.csv")
                outside.symlink_to(other)
            except OSError:
                (root / "kept.csv").rename(outside)
            else:
                self.assertFalse(table("d.md"))
                outside.unlink()
                (root / "kept.csv").rename(outside)
            self.assertTrue(table("d.md"))
            done = run("--untrust", "../my table.csv")
            self.assertEqual((done.returncode, done.stdout.count("may no longer read")), (0, 2), done.stdout + done.stderr)
            self.assertFalse(table("d.md"))
            self.assertIn("was not listed", run("--untrust", "../my table.csv").stdout)
            for words in (("--trust-file", "none.csv", "d.md"), ("--trust-file", "../my table.csv", "none.md"), ("--trust-file", "../my table.csv", "parts")):
                self.assertEqual(run(*words).returncode, 2, words)
            run("--trust-file", "../my table.csv", "d.md")
            run("--trust-file", "../my table.csv", "alone.md")
            self.assertTrue(table("alone.md"))
            self.assertFalse(table("alone.md", "--profile", "agent"), "agent defaults read no list")
            for path in (root / "data").rglob("links/*.json"):
                path.write_text('{"document": 3', encoding="utf-8")
            self.assertFalse(table("d.md"), "a damaged list allows nothing")

    def test_case_folded_absolute_parent_can_name_an_inside_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "Project"
            project.mkdir()
            variant = root / "PROJECT"
            if not variant.is_dir():
                self.skipTest("requires a case-insensitive volume")
            (project / "data.csv").write_text("label,value\nLOCALFIXTURE,12\n", encoding="utf-8")
            (project / "d.md").write_text(f'::: {{.csv file="{variant.as_posix()}/data.csv"}}\n:::\n',
                                         encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "d.md", "-o", "d.html"],
                                  cwd=project, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("LOCALFIXTURE", (project / "d.html").read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class InlineData(CsvTables):
    """Data written inside the div (no file=), delimiters, alignment and widths."""

    def cells(self, out: str) -> list[str]:
        import re
        return re.findall(r'Plain \[ Str "([^"]*)"', out)

    def test_data_in_a_code_block_inside_the_div_is_verbatim(self):
        out = self.native('::: {.csv}\n```\nname,note\n"a, b",*not emphasis*\nx,"say ""hi"""\n```\n:::\n')
        self.assertIn('Str "a,"', out)                          # the quoted comma stayed inside the cell
        self.assertIn("hi", out)
        self.assertNotIn("CodeBlock", out)

    def test_data_typed_straight_into_the_div_works_too(self):
        out = self.native('::: {.csv}\nname,qty\nwater,3\nacid,4\n:::\n')
        self.assertIn('Str "water"', out)
        self.assertIn('Str "acid"', out)

    def test_markup_typed_straight_into_the_div_reaches_the_cells(self):
        # v3.31.39: Pandoc has parsed the lines as a paragraph first; the markup used to be flattened to bare words ("pK1")
        out = self.native('::: {.csv}\nname,value\np*K*~1~,2.15\n**bold**,x^2^\n~~gone~~,$a+b$\n[l](http://x.org),[@k]\n:::\n')
        self.assertIn("Subscript", out)
        self.assertIn('Emph [ Str "K" ]', out)
        self.assertIn("Strong", out)
        self.assertIn("Superscript", out)
        self.assertIn("Strikeout", out)
        self.assertIn("Math InlineMath", out)
        self.assertIn('Link', out)
        self.assertIn('Cite', out)
        self.assertNotIn('Str "pK1"', out)

    def test_the_paragraph_form_and_the_fenced_form_of_one_table_agree(self):
        rows = "name,value\np*K*~1~,2.15\nH~2~O,**3**\n"
        straight = self.native("::: {.csv}\n" + rows + ":::\n")
        fenced = self.native("::: {.csv}\n```\n" + rows + "```\n:::\n")
        self.assertEqual(straight, fenced)

    def test_a_quoted_field_may_hold_a_line_break(self):
        out = self.native('::: {.csv}\n```\nk,v\n"one\ntwo",3\n```\n:::\n')
        self.assertIn('Str "one"', out)
        self.assertIn('Str "two"', out)

    def test_the_delimiter_is_guessed_named_or_given(self):
        for body, attribute in (("a;b\n1;2\n", ""), ("a\tb\n1\t2\n", ""), ("a|b\n1|2\n", ""),
                                ("a;b\n1;2\n", " delimiter=semicolon"), ("a b\n1 2\n", " delimiter=space")):
            out = self.native('::: {.csv%s}\n```\n%s```\n:::\n' % (attribute, body))
            self.assertTrue(out.startswith("[ Table"), body)
            self.assertIn('Str "b"', out, body)
            self.assertNotIn('Str "a;b"', out, body)

    def test_alignment_comes_from_align_or_from_a_separator_row(self):
        out = self.native('::: {.csv align="lcr"}\n```\nA,B,C\n1,2,3\n```\n:::\n')
        self.assertIn("AlignLeft , ColWidthDefault", out)
        self.assertIn("AlignCenter , ColWidthDefault", out)
        self.assertIn("AlignRight , ColWidthDefault", out)
        out = self.native('::: {.csv}\n```\nA,B,C\n:--,:-:,--:\n1,2,3\n```\n:::\n')
        self.assertIn("AlignRight , ColWidthDefault", out)
        self.assertNotIn(':--', out)                            # the separator row is not a data row
        out = self.native('::: {.csv align="rrr"}\n```\nA,B,C\n:--,:-:,--:\n1,2,3\n```\n:::\n')
        self.assertEqual(out.count("AlignRight , ColWidthDefault"), 3)                     # align= wins over the row

    def test_a_dashes_only_row_can_be_data(self):
        out = self.native('::: {.csv separator=none}\n```\nA,B\n---,---\n1,2\n```\n:::\n')
        self.assertEqual(out.count('Str "\\8212"'), 2)          # Markdown's `---` in a cell is an em dash
        out = self.native('::: {.csv header="false"}\n```\n---,---\n1,2\n```\n:::\n')
        self.assertEqual(out.count('Str "\\8212"'), 2)

    def test_widths_are_relative_and_kept_even_when_equal(self):
        out = self.native('::: {.csv widths="1,3"}\n```\nA,B\n1,2\n```\n:::\n')
        self.assertIn("ColWidth 0.25", out)
        self.assertIn("ColWidth 0.75", out)
        out = self.native('::: {.csv}\n```\nA,B\n--,------\n1,2\n```\n:::\n')
        self.assertIn("ColWidth 0.25", out)
        self.assertIn("ColWidth 0.75", out)

    def test_data_in_the_div_and_file_together_use_the_file(self):
        out = self.native('::: {.csv file="d.csv"}\n```\nx,y\n9,9\n```\n:::\n')
        self.assertIn('Str "water"', out)
        self.assertNotIn('Str "9"', out)


class Limits(unittest.TestCase):
    """The cap for every table (v3.27.2): --csv-rows/--csv-cols, `pdfmd-options: {csv: ...}`, the config; a div's own
    rows=/cols= still win."""

    DATA = "a,b,c,d,e,f,g,h,i\n" + "".join(f"{n},2,3,4,5,6,7,8,9\n" for n in range(1, 16))

    def build(self, markdown: str, *flags: str, front: str = "", config: str | None = None, target: str = "native",
              extra_env: dict | None = None):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-limits-"))
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "d.csv").write_text(self.DATA, encoding="utf-8")
        (directory / "d.md").write_text(f"---\ntitle: T\n{front}---\n\n" + markdown, encoding="utf-8")
        env = {**os.environ, "PDFMD_CONFIG": ""}
        env.pop("PDFMD_CSV_ROWS", None)
        env.pop("PDFMD_CSV_COLS", None)
        env.pop("PDFMD_CSV_NOTE", None)
        env.update(extra_env or {})
        if config is not None:
            (directory / "config.yaml").write_text(config, encoding="utf-8")
            env["PDFMD_CONFIG"] = str(directory / "config.yaml")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", target, "-o", f"out.{target}",
                               "--no-stamp", "--no-backup", "--no-auto", "crossref", *flags], cwd=directory,
                              capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return (directory / f"out.{target}").read_text(encoding="utf-8"), done.stdout + done.stderr

    def rows_and_columns(self, native: str) -> tuple[int, int]:
        import re
        rows = len(re.findall(r"\bRow\b", native.split("TableBody", 1)[1]))
        header = native.split("TableHead", 1)[1].split("TableBody", 1)[0]
        return rows, len(re.findall(r"\bCell\b", header))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_width_count_repairs_keep_all_fields(self):
        data = "A,B\nx,xx,xxxx\na\n"
        for widths, expected in (("40%", [0.4, 0.2, 0.4]), ("1,2,3,99", [1/6, 2/6, 3/6])):
            with self.subTest(widths=widths):
                native, said = self.build(f'::: {{.csv widths="{widths}"}}\n```\n{data}```\n:::\n')
                self.assertEqual(said.count("CSV widths: repaired"), 1, said)
                self.assertEqual(self.rows_and_columns(native), (2, 3))
                self.assertIn('Str "xxxx"', native)
                shares = re.findall(r"ColWidth ([0-9.]+)", native)
                self.assertEqual(len(shares), 3)
                for share, want in zip(shares, expected):
                    self.assertAlmostEqual(float(share), want)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_star_columns_use_the_content_without_a_count_warning(self):
        block = '::: {.csv widths="2, *  4" reader=gfm}\n```\nA,B,C\nx,xxxx,x\n```\n:::\n'
        native, said = self.build(block)
        shares = [float(width) for width in re.findall(r"ColWidth ([0-9.]+)", native)]
        self.assertEqual(shares, [0.2, 0.4, 0.4])
        self.assertNotIn("CSV widths: repaired", said)
        disabled, said = self.build(block, "--no-csv")
        self.assertNotIn("ColWidth", disabled)
        self.assertNotIn("CSV widths: repaired", said)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_widths_that_are_not_a_list_are_said_and_change_nothing(self):
        """v3.35.121: widths="keep" was ignored in silence; the caption is where a mode goes."""
        def block(attributes, dashes="-,---,-"):
            return f"::: {{.csv {attributes}}}\n```\nA,B,C\n{dashes}\nx,y,z\n```\n:::\n"
        plain, said = self.build(block(""))
        self.assertNotIn("WARN", said)
        for value, hint in (("keep", "{widths=keep} at the end of its caption"), ("Force ", "{widths=force} at the end of its caption"),
                            ("3cm,*,1", 'widths="30%,*"'), ("0,1,1", 'widths="30%,*"')):
            with self.subTest(value=value):
                native, said = self.build(block(f'widths="{value}"'))
                self.assertEqual(said.count("is ignored"), 1, said)
                self.assertIn(hint, said)
                self.assertEqual(native, plain)
        for value in ("", "auto", "1,2,3", "30%,*,*"):
            with self.subTest(value=value):
                _, said = self.build(block(f'widths="{value}"'))
                self.assertNotIn("WARN", said)
        _, said = self.build(block('widths=keep'), "--mute", "csv-widths-unread")
        self.assertNotIn("WARN", said)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_caption_mode_the_warning_names_keeps_the_dashes(self):
        dashes = "-,---------------------------,-"
        def block(attributes):
            return f"::: {{.csv {attributes}}}\n```\nA,B,C\n{dashes}\nInternationalisation of names,x,y\n```\n:::\n"
        shares = [re.findall(r"real\{([0-9.]+)\}", self.build(block(text), target="latex")[0])
                  for text in ("", 'caption="{widths=keep}"')]
        self.assertNotEqual(*shares)                                  # auto raises the first column to its longest word
        self.assertEqual(shares[1], ["0.0345", "0.9310", "0.0345"])

    def test_the_built_in_renderer_keeps_fields_beyond_the_header(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd
        lines = pdfmd.csv_div_table(".csv", Path("."), None, "A,B\nx,y,z\na\n")
        self.assertEqual(lines, ["| A | B |  |", "| --- | --- | --- |", "| x | y | z |", "| a |  |  |"])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_default_cap_and_its_note(self):
        native, stderr = self.build('::: {.csv file="d.csv"}\n:::\n')
        self.assertEqual(self.rows_and_columns(native), (11, 8))           # 7 + a row of … + 3; 5 + … + 2
        self.assertIn("(showing the first 7 and the last 3 of 15 rows, the first 5 and the last 2 of 9 columns)",
                      " ".join(re.findall(r'Str "([^"]*)"', native)))
        self.assertTrue('Str "15"' in native, "the last row is missing")
        self.assertNotIn("--csv-rows", native)                               # the note states the fact; the advice is in the WARN
        self.assertNotIn("rows=all", native)
        self.assertEqual(stderr.count("WARN"), 1, stderr)
        self.assertIn("rows=all or rows=N on the .csv div shows more rows, --csv-rows for every table", stderr)
        self.assertIn("cols=all or cols=N on the .csv div shows more columns, --csv-cols for every table", stderr)

    def words(self, native: str) -> str:
        return " ".join(re.findall(r'Str "([^"]*)"', native))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_note_names_only_what_was_cut(self):
        native, stderr = self.build('::: {.csv file="d.csv" cols="all"}\n:::\n')
        self.assertIn("(showing the first 7 and the last 3 of 15 rows)", self.words(native))
        self.assertNotIn("column", self.words(native))
        self.assertNotIn("cols=all", stderr)                                  # no advice about a dimension that was not cut
        native, stderr = self.build('::: {.csv file="d.csv" rows="all"}\n:::\n')
        self.assertIn("(showing the first 5 and the last 2 of 9 columns)", self.words(native))
        self.assertNotIn("15", self.words(native).split("(showing")[1])
        self.assertNotIn("rows=all", stderr)
        native, stderr = self.build('::: {.csv file="d.csv" rows="all" cols="all"}\n:::\n')
        self.assertNotIn("showing", self.words(native))                       # nothing cut: no note, no WARN
        self.assertNotIn("WARN", stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_note_can_be_off_or_full(self):
        for how in (dict(block='::: {.csv file="d.csv" note=off}\n:::\n'),
                    dict(block='::: {.csv file="d.csv"}\n:::\n', front="pdfmd-options:\n  csv: {note: off}\n"),
                    dict(block='::: {.csv file="d.csv"}\n:::\n', flags=("--csv-note", "off")),
                    dict(block='::: {.csv file="d.csv"}\n:::\n', extra_env={"PDFMD_CSV_NOTE": "off"}),
                    dict(block='::: {.csv file="d.csv"}\n:::\n', config="options:\n  csv: {note: off}\n")):
            native, stderr = self.build(how["block"], *how.get("flags", ()), front=how.get("front", ""), config=how.get("config"),
                                        extra_env=how.get("extra_env"))
            self.assertNotIn("showing", self.words(native), how)
            self.assertEqual(self.rows_and_columns(native), (11, 8), how)     # the … rows still mark the cut
            self.assertIn("WARN", stderr)                                     # and stderr still says how to see more
            self.assertIn("rows=all or rows=N", stderr)
        native, _ = self.build('::: {.csv file="d.csv" note=full}\n:::\n')
        self.assertIn('Code ( "" , [] , [] ) "rows=all"', native)             # the advice is back, in code spans, as it used to be
        self.assertIn('Code ( "" , [] , [] ) "--csv-cols"', native)
        self.assertIn("(showing the first 7 and the last 3 of 15 rows, the first 5 and the last 2 of 9 columns \\8211 use",
                      self.words(native))
        native, _ = self.build('::: {.csv file="d.csv" note=off}\n:::\n', "--csv-note", "full")
        self.assertNotIn("showing", self.words(native))                       # the div wins over the command line
        native, _ = self.build('::: {.csv file="d.csv"}\n:::\n', "--csv-note", "short", front="pdfmd-options:\n  csv: {note: off}\n")
        self.assertIn("(showing", self.words(native))                         # the command line wins over the document

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_bad_note_is_said(self):
        native, stderr = self.build('::: {.csv file="d.csv" note=loud}\n:::\n')
        self.assertIn("note=loud is not short, off or full; short is used", stderr)
        self.assertIn("(showing", self.words(native))
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-limits-"))
        self.addCleanup(shutil.rmtree, directory, True)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "x.md", "--csv-note", "loud"], cwd=directory,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("short, off or full", done.stderr)
        (directory / "d.md").write_text("---\ntitle: T\npdfmd-options:\n  csv: {note: loud}\n---\n\n::: {.csv}\na,b\n1,2\n:::\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", "native", "-o", "o.native"], cwd=directory,
                              capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("pdfmd-options.csv.note must be short, off or full", done.stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_command_line_the_document_and_the_config(self):
        block = '::: {.csv file="d.csv"}\n:::\n'
        self.assertEqual(self.rows_and_columns(self.build(block, "--csv-rows", "3", "--csv-cols", "all")[0]), (4, 9))   # 2 + … + 1
        front = "pdfmd-options:\n  csv: {rows: all, cols: 4}\n"
        self.assertEqual(self.rows_and_columns(self.build(block, front=front)[0]), (15, 5))      # 3 + … + 1
        config = "options:\n  csv: {rows: 5}\n"
        self.assertEqual(self.rows_and_columns(self.build(block, config=config)[0]), (6, 8))     # 4 + … + 1
        # the document over the config, field by field; the command line over both
        self.assertEqual(self.rows_and_columns(self.build(block, front="pdfmd-options:\n  csv: {cols: 2}\n",
                                                          config=config)[0]), (6, 2))           # under 3: the head
        self.assertEqual(self.rows_and_columns(self.build(block, "--csv-rows", "all", config=config)[0]), (15, 8))
        front = "pdfmd-options:\n  csv: {cut: head}\n"
        self.assertEqual(self.rows_and_columns(self.build(block, front=front)[0]), (10, 7))      # the old cut
        self.assertEqual(self.rows_and_columns(self.build('::: {.csv file="d.csv" cut="head"}\n:::\n')[0]), (10, 7))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_divs_own_attributes_win_and_header_and_reader_apply_to_every_table(self):
        native, _ = self.build('::: {.csv file="d.csv" rows="2"}\n:::\n', "--csv-rows", "all")
        self.assertEqual(self.rows_and_columns(native)[0], 2)
        native, _ = self.build('::: {.csv file="d.csv"}\n:::\n', front="pdfmd-options:\n  csv: {header: false, rows: all}\n")
        self.assertEqual(self.rows_and_columns(native)[0], 16)            # the first line is data now
        self.assertNotIn("pdfmd-csv", native)                              # the settings left no trace in the metadata

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_delimiter_is_guessed_with_a_warning_or_named(self):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-delimiter-"))
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "s.csv").write_text("name;value\nx;1,5\ny;2,25\n", encoding="utf-8")
        (directory / "t.tsv").write_text("a\tb\n1\t2\n", encoding="utf-8")

        def run(markdown, front=""):
            (directory / "d.md").write_text(f"---\ntitle: T\n{front}---\n\n" + markdown, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", "native", "-o", "o.native",
                                   "--no-stamp", "--no-backup", "--no-auto", "crossref"], cwd=directory,
                                  capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})
            self.assertEqual(done.returncode, 0, done.stderr)
            return (directory / "o.native").read_text(encoding="utf-8"), done.stdout + done.stderr

        native, said = run('::: {.csv file="s.csv"}\n:::\n')
        self.assertIn('Str "1,5"', native)                                  # a decimal comma stays in its cell
        self.assertIn("semicolons as the delimiter", said)
        native, said = run('::: {.csv file="s.csv"}\n:::\n', "pdfmd-options:\n  csv: {delimiter: semicolon}\n")
        self.assertIn('Str "1,5"', native)
        self.assertNotIn("as the delimiter", said)                          # named: no warning
        native, said = run('::: {.csv file="t.tsv"}\n:::\n')
        self.assertNotIn("as the delimiter", said)                          # a .tsv is tab-separated as it says
        native, said = run('::: {.csv file="s.csv" delimiter="comma"}\n:::\n')
        self.assertIn('Str "name;value"', native)                          # the div's own word wins

    def test_the_built_in_renderer_guesses_the_same_way(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd
        self.assertEqual(pdfmd.csv_guess_delimiter("name;value\nx;1,5\ny;2,25\n", "s.csv"), ";")
        self.assertEqual(pdfmd.csv_guess_delimiter('"a;b",c\n"1;2",3\n', "q.csv"), ",")     # quoted ; do not count
        self.assertEqual(pdfmd.csv_guess_delimiter("a,b\n1,2\n", "t.tsv"), ",")              # the lines win
        self.assertEqual(pdfmd.csv_guess_delimiter("one\ntwo\n", "t.tsv"), "\t")              # nothing: the name
        quoted = 'name;note\n"x";"a, b\nc, d, e"\n"y";"f"\n'                    # commas and a line break in a field
        self.assertEqual(pdfmd.csv_guess_delimiter(quoted, "q.csv"), ";")
        self.assertEqual(pdfmd.csv_guess_delimiter("a,b,c\n1,2,3\n4,5,6\n" * 3000, "big.csv"), ",")
        self.assertEqual(pdfmd.csv_keep(15, 10, "ends"), (list(range(7)) + [12, 13, 14], 7, 3))
        self.assertEqual(pdfmd.csv_keep(15, 10, "head"), (list(range(10)), 10, 0))
        self.assertEqual([pdfmd.csv_keep(1000, cap, "ends")[1:] for cap in (7, 10, 20, 30, 100)],
                         [(5, 2), (7, 3), (16, 4), (25, 5), (90, 10)])
        self.assertEqual(pdfmd.csv_keep(5, 10, "ends"), (list(range(5)), None, 0))

    def test_a_bad_value_is_an_error(self):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-limits-"))
        self.addCleanup(shutil.rmtree, directory, True)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "x.md", "--csv-rows", "many"], cwd=directory,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("whole number", done.stderr)

    def test_the_built_in_renderer_takes_the_same_cap(self):
        sys.path.insert(0, str(ROOT))
        import pdfmd
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-limits-"))
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "d.csv").write_text(self.DATA, encoding="utf-8")
        lines = pdfmd.csv_div_table('.csv file="d.csv"', directory, None, None, {**pdfmd.CSV_DEFAULTS, "rows": 3, "cols": "all"})
        self.assertEqual(len([line for line in lines if line.startswith("| ")]), 6)       # header, ---, 2 + … + 1
        self.assertEqual(lines[0].count("|"), 10)                                          # 9 columns
        lines = pdfmd.csv_div_table('.csv file="d.csv" rows="1"', directory, None, None, {**pdfmd.CSV_DEFAULTS, "rows": 3})
        self.assertEqual(len([line for line in lines if line.startswith("| ")]), 3)

    def test_the_built_in_renderer_writes_the_same_note(self):
        sys.path.insert(0, str(ROOT))
        import contextlib
        import io
        import pdfmd
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-csv-limits-"))
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "d.csv").write_text(self.DATA, encoding="utf-8")

        def table(attributes: str, **defaults):
            with contextlib.redirect_stderr(io.StringIO()) as seen:
                return pdfmd.csv_div_table(attributes, directory, None, None, {**pdfmd.CSV_DEFAULTS, **defaults}), seen.getvalue()

        lines, said = table('.csv file="d.csv"')
        self.assertEqual(lines[-1], "*(showing the first 7 and the last 3 of 15 rows, the first 5 and the last 2 of 9 columns)*")
        self.assertEqual(said.count("WARN"), 1, said)
        self.assertIn("rows=all or rows=N on the .csv div shows more rows, --csv-rows for every table", said)
        lines, said = table('.csv file="d.csv" cols="all"')
        self.assertEqual(lines[-1], "*(showing the first 7 and the last 3 of 15 rows)*")          # (it used to add "9 of 9 columns")
        self.assertNotIn("cols=all", said)
        lines, said = table('.csv file="d.csv" note=off')
        self.assertNotIn("showing", "\n".join(lines))
        self.assertIn("…", "\n".join(lines))
        lines, _ = table('.csv file="d.csv"', note="off")
        self.assertNotIn("showing", "\n".join(lines))
        lines, _ = table('.csv file="d.csv" note=full')
        self.assertIn("--csv-rows", lines[-1])
        self.assertIn("showing the first 7 and the last 3 of 15 rows, the first 5 and the last 2 of 9 columns -- use", lines[-1])
        lines, said = table('.csv file="d.csv" rows="all" cols="all"')
        self.assertEqual((said, "showing" in "\n".join(lines)), ("", False))
        lines, said = table('.csv file="d.csv" note=loud')
        self.assertIn("note='loud' is not short, off or full", said)


if __name__ == "__main__":
    unittest.main()
