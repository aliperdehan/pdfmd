"""v3.32.31: cell tags of pipe tables and merged cells (entry 3fa, lib/pdfmd_tables/celltags.py + pdfmd_lua/cellalign.lua).

The pre-pass is tested as plain text in and out; the spans through real builds of pdfmd (LaTeX, HTML, Typst, Word, Markdown)."""

from __future__ import annotations

import html
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from xml.dom import minidom

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "lib"))

import pdfmd  # noqa: E402
from pandoc_support import PANDOC_VERSION, needs_pandoc  # noqa: E402
from pdfmd_tables.celltags import DEFAULT_KINDS, normalise, parse_attribute_line, parse_tokens  # noqa: E402

HEAD = "| h | i | j |\n|---|---|---|\n"


def cell(text: str, kinds=DEFAULT_KINDS):
    """The canonical text of a one-cell body row `| text |` in a one-column table."""
    out = normalise("| h |\n|---|\n| " + text + " |\n", kinds).text.splitlines()[2]
    return out.strip("| ").strip()


def longtblr_start(caption: str, label: str) -> str:
    """How a captioned longtblr begins. A caption's `{#id}` is the table's identifier from Pandoc 3.8.2 on; an older Pandoc leaves
    it in the caption as text (in its own longtable too), so there is no label for pdfmd to write."""
    if PANDOC_VERSION >= (3, 8, 2):
        return f"\\begin{{longtblr}}[caption={{{caption}}},label={{{label}}}]"
    return f"\\begin{{longtblr}}[caption={{{caption} \\{{\\#{label}\\}}}}]"


class Tokens(unittest.TestCase):
    def spec(self, content: str, arrows: bool = True):
        found = parse_tokens(content, arrows)
        return None if found is None else (found.h, found.v, tuple(found.merge))

    def test_letters_words_and_their_order(self):
        self.assertEqual(self.spec("tl"), ("l", "t", ()))
        self.assertEqual(self.spec("LT"), ("l", "t", ()))
        self.assertEqual(self.spec("top, left"), ("l", "t", ()))
        self.assertEqual(self.spec("bottom right"), ("r", "b", ()))
        self.assertEqual(self.spec("r"), ("r", "", ()))
        self.assertEqual(self.spec("b"), ("", "b", ()))

    def test_justify_is_a_horizontal_token(self):
        for content in ("J", "justify", "Justify", "j", "j,m", "jc"):
            with self.subTest(content=content):
                self.assertEqual(self.spec(content), ("j", "m" if "," in content or "c" in content else "", ()))
        self.assertEqual(cell("text &j&"), "<pc hj> text")
        self.assertEqual(parse_attribute_line("col2.align=justify row3.align=J", 2), (["c2h=j", "r3h=j"], []))

    def test_a_lone_c_is_horizontal_and_takes_the_free_axis_with_another_letter(self):
        self.assertEqual(self.spec("c"), ("c", "", ()))
        self.assertEqual(self.spec("m"), ("", "m", ()))
        for word in ("mc", "cm", "cc", "CM", "c,m", "centre middle", "center, middle"):
            self.assertEqual(self.spec(word), ("c", "m", ()), word)
        self.assertEqual(self.spec("lc"), ("l", "m", ()))
        self.assertEqual(self.spec("ct"), ("c", "t", ()))

    def test_merge_words_and_arrows_with_any_separators(self):
        for word in ("merge-up", "merge_up", "merge.up", "mergeup", "MergeUp", "^^"):
            self.assertEqual(self.spec(word), ("", "", ("up",)), word)
        self.assertEqual(self.spec("<<,t"), ("", "t", ("left",)))
        self.assertEqual(self.spec("^^tc"), ("c", "t", ("up",)))
        self.assertEqual(self.spec("vv >>"), ("", "", ("down", "right")))
        self.assertEqual(self.spec("merge-left, top, centre"), ("c", "t", ("left",)))

    def test_conflicts_are_reported_and_the_last_one_wins(self):
        found = parse_tokens("tb", True)
        self.assertEqual(found.v, "b")
        self.assertTrue(found.problems)
        self.assertTrue(parse_tokens("lr", True).problems)
        self.assertTrue(parse_tokens("lcc", True).problems)

    def test_anything_else_is_not_a_tag(self):
        for content in ("foo", "b c d", "mc12", "x", "", "http://a.b"):
            self.assertIsNone(self.spec(content), content)
        self.assertIsNone(self.spec("<<", arrows=False))


class Spellings(unittest.TestCase):
    def test_the_recommended_ampersand_form_takes_anything(self):
        self.assertEqual(cell("&mc& 12"), "<pc hc vm> 12")
        self.assertEqual(cell("12 &c&"), "<pc hc> 12")
        self.assertEqual(cell("a &c& b"), "<pc hc> a b")
        self.assertEqual(cell("&merge-left,top& x"), "<pc vt> x")   # nothing to the left: reported, the arrow is dropped, the rest stays

    def test_angle_form_for_letters_and_words_and_the_old_c(self):
        self.assertEqual(cell("<c> total"), "<pc hc> total")
        self.assertEqual(cell("<c>mid"), "<pc hc> mid")
        self.assertEqual(cell("<R> x"), "<pc hr> x")
        self.assertEqual(cell("<mc> x"), "<pc hc vm> x")
        self.assertEqual(cell("<bottom,right> x"), "<pc hr vb> x")
        self.assertEqual(cell("<C>"), "<pc hc>")

    def test_symbolic_arrows_are_never_read_inside_angle_brackets(self):
        self.assertEqual(cell("<<<> x"), "<<<> x")
        self.assertEqual(cell("<^^> x"), "<^^> x")

    def test_html_that_looks_like_a_tag_stays_html(self):
        for text in ("a<br>b", "<tr>", "<tt>x</tt>", "<b>bold</b> x", "<B>bold</B>", "<center>x</center>", "<i>it</i>", "<br/>"):
            self.assertEqual(cell(text), text, text)
        self.assertEqual(cell("<b> x"), "<pc vb> x")               # no closing tag: bottom
        self.assertEqual(cell("<rb> x"), "<pc hr vb> x")           # bottom right, written so that it is not <br>
        self.assertEqual(cell("<b,r> x"), "<pc hr vb> x")

    def test_angle_tags_inside_quoted_html_attributes_stay_literal(self):
        for text in ('<span title="<j>">text</span>', "<span title='a > <J>'>text</span>",
                     '<span title="<r>" data-label="<justify>">text</span>'):
            with self.subTest(text=text):
                self.assertEqual(cell(text), text)
                self.assertEqual(cell(text + " <j>"), "<pc hj> " + text)

    def test_an_angle_tag_between_code_spans_is_recognised(self):
        for left, right in (('`<span title="`', '`">`'), ("``<span title='``", "``'>``")):
            with self.subTest(left=left, right=right):
                self.assertEqual(cell(f"{left} <j> {right}"), f"<pc hj> {left} {right}")
        literal = "<span title='`example` <j>'>Text</span>"
        self.assertEqual(cell(literal), literal)
        mixed = '`<span title="` ' + literal + ' `">`'
        self.assertEqual(cell(mixed), mixed)

    def test_ampersand_and_brace_tags_must_stand_apart(self):
        for text in ("AT&T and R&D", "Tom & Jerry &c& done", "a&c&b", "Q&A &x& z"):
            self.assertNotIn("<pc", cell(text) if "&c&" not in text else "", text)
        self.assertEqual(cell("Tom & Jerry &c&"), "<pc hc> Tom & Jerry")
        self.assertEqual(cell("{c} x", ("brace",)), "<pc hc> x")
        self.assertEqual(cell("K_{c} and \\textbf{b}", ("angle", "amp", "brace")), "K_{c} and \\textbf{b}")
        self.assertEqual(cell("[x]{.cls}", ("brace",)), "[x]{.cls}")

    def test_the_other_brackets_are_off_unless_asked_for(self):
        self.assertEqual(cell("{c} x"), "{c} x")
        self.assertEqual(cell("«c» x"), "«c» x")
        self.assertEqual(cell("«mc» x", ("guillemet",)), "<pc hc vm> x")

    def test_pipes_inside_code_and_maths_do_not_expose_tags(self):
        for literal in ("`a| <c>`", "``a| <c>``", "$a| <c>$", r"\(a| <c>\)"):
            source = "| h | i |\n|---|---|\n| " + literal + " | x |\n"
            self.assertEqual(normalise(source).text, source, literal)
            tagged = source.replace("| x |", "| <r> x |")
            result = normalise(tagged).text
            self.assertIn(literal, result)
            self.assertIn("<pc hr> x", result)

    def test_code_math_and_escapes_are_left_alone(self):
        for text in ("`&c&` x", "$a &c& b$ x", "\\&c& x", "\\<c> x", "$K<c>$"):
            self.assertNotIn("<pc", cell(text), text)

    def test_two_tags_in_one_cell_are_combined(self):
        self.assertEqual(cell("&c& x <t>"), "<pc hc vt> x")
        out = normalise("| h |\n|---|\n| &l& &r& x |\n")
        self.assertTrue(out.notes)
        self.assertIn("<pc hr> x", out.text)

    def test_only_pipe_tables_outside_code_are_read(self):
        text = "text &c& <c>\n\n```\n| a |\n|---|\n| &c& |\n```\n"
        self.assertEqual(normalise(text).text, text)
        front = "---\ntitle: T\nnote: '| a |'\n---\n\n| a |\n|---|\n| &c& |\n"
        self.assertIn("<pc hc>", normalise(front).text)

    def test_a_quoted_table_keeps_its_prefixes_and_ignores_a_quoted_fence(self):
        literal = "> ```\r\n> | h |\r\n>> |---|\r\n> | &mc& sample |\r\n> ```\r\n"
        table = ">> | h |\r\n> > |---|\r\n>>| &R& value |\r\n> > {row2.height=1cm}\r\n"
        result = normalise(literal + ">\r\n" + table)
        self.assertEqual(result.text, literal + ">\r\n" +
                         ">> | <pt r2ht=1cm> h |\r\n> > |---|\r\n>>| <pc hr> value |\r\n")
        self.assertEqual(result.notes, [])

    def test_rows_without_outer_bars_are_rewritten_with_them(self):
        out = normalise("a | b\n--|--\n&c& 1 | 2\n").text
        self.assertEqual(out.splitlines()[2], "| <pc hc> 1 | 2|")


class Merging(unittest.TestCase):
    def table(self, *rows: str) -> list[str]:
        result = normalise(HEAD + "\n".join(rows) + "\n")
        self.notes = result.notes
        return [line.replace(" ", "") for line in result.text.splitlines()[2:]]

    def test_a_cell_to_the_left_and_above(self):
        out = self.table("| a | << | c |", "| d | e | f |")
        self.assertEqual(out, ["|<pcc2>a|<pcxl>|c|", "|d|e|f|"])
        out = self.table("| a | b | c |", "| ^^ | e | f |")
        self.assertEqual(out, ["|<pcr2>a|b|c|", "|<pcxu>|e|f|"])

    def test_the_arrow_points_at_the_owner_so_the_text_can_sit_on_either_side(self):
        self.assertEqual(self.table("| >> | b | c |"), ["|<pcc2>b|<pcxl>|c|"])
        self.assertEqual(self.table("| a | b | c |", "| vv | e | f |", "| x | y | z |"),
                         ["|a|b|c|", "|<pcr2>x|e|f|", "|<pcxu>|y|z|"])

    def test_a_two_by_two_region_and_a_chain(self):
        out = self.table("| a | << | << |", "| ^^ | << | << |")
        self.assertEqual(out, ["|<pcc3r2>a|<pcxl>|<pcxl>|", "|<pcxu>|<pcxl>|<pcxl>|"])

    def test_an_arrow_inside_a_tag_and_with_letters(self):
        self.assertEqual(self.table("| a | &<<,m& | c |", "| x | y | z |"), ["|<pcc2vm>a|<pcxl>|c|", "|x|y|z|"])
        out = normalise(HEAD + "| &^^,tc& | b | c |\n").text        # the arrow reaches the header cell: it spans two rows
        self.assertIn("| <pc r2 hc vt> h | i | j |", out)

    def test_header_cells_can_span_and_reach_into_the_body(self):
        out = normalise("| Name | Score | << |\n|--|--|--|\n| ^^ | A | B |\n").text
        self.assertIn("| <pc c2> Score | <pc xl> |", out)
        out = normalise("| Name | S |\n|--|--|\n| ^^ | A |\n").text
        self.assertIn("| <pc r2> Name | S |", out)

    def test_covered_text_is_never_dropped(self):
        out = self.table("| a | extra &<<& | c |")
        self.assertEqual(out, ["|<pcc2>a<br>extra|<pcxl>|c|"])
        self.assertTrue(any("nothing is dropped" in note.message for note in self.notes))
        self.assertEqual(self.table("| a | extra << | c |"), ["|a|extra<<|c|"])      # a bare arrow must be the whole cell

    def test_a_region_that_is_not_a_rectangle_is_not_merged(self):
        out = self.table("| a | << | c |", "| ^^ | e | f |")
        self.assertTrue(self.notes)
        self.assertNotIn("<pc", " ".join(out))
        self.assertIn("rectangle", self.notes[0].message)

    def test_an_arrow_that_points_outside_the_table_is_reported_and_dropped(self):
        self.assertEqual(self.table("| << | b | c |"), ["||b|c|"])
        self.assertTrue(self.notes)

    def test_an_empty_cell_is_never_merged_by_itself(self):
        self.assertEqual(self.table("| a | | c |"), ["|a||c|"])

    def test_a_short_row_is_padded_when_a_span_reaches_past_its_end(self):
        out = self.table("| a | b | c |", "| d | vv |", "| x | y | z |")
        self.assertEqual(out, ["|a|b|c|", "|d|<pcr2>y|", "|x|<pcxu>|z|"])
        self.assertEqual(self.notes, [])

    def test_a_bare_arrow_is_a_cell_of_its_own_and_a_word_in_prose_is_not_an_arrow(self):
        self.assertEqual(self.table("| a | vv | c |", "| d | y | f |")[0], "|a|<pcr2>y|c|")
        self.assertEqual(self.table("| a | vv b | c |"), ["|a|vvb|c|"])
        self.assertEqual(self.table("| a | ^^ and << | c |"), ["|a|^^and<<|c|"])

    def test_the_tag_stays_short_so_that_a_small_table_keeps_its_natural_width(self):
        out = normalise(HEAD + "| &cc& x | << | c |\n").text.splitlines()[2]
        self.assertLess(len(out), 72)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Build(unittest.TestCase):
    TABLE = ("| Name | Scores | << |\n|:-----|-------:|---:|\n| vv | A | B |\n| x | 1 | 2 |\n| Total | &c& 12 | << |\n| ^^ | y | z |\n")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def build(self, body: str, to: str = "tex", options: str = "") -> tuple[subprocess.CompletedProcess, str]:
        front = f"pdfmd-options: {{{options}}}\n" if options else ""
        (self.root / "d.md").write_text(f"---\ntitle: T\n{front}---\n\n{body}", encoding="utf-8")
        out = self.root / f"out.{to}"
        out.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", to, "-o", out.name, "--no-stamp",
                               "--no-backup", "--no-auto", "crossref"], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_BUILD_LOG": "off", "XDG_CACHE_HOME": str(self.root / "cache")})
        if to == "docx" and out.exists():
            with zipfile.ZipFile(out) as archive:
                return done, archive.read("word/document.xml").decode("utf-8")
        return done, (out.read_text(encoding="utf-8") if out.exists() else "")

    def test_latex_gets_multirow_and_multicolumn_and_no_tag(self):
        done, tex = self.build(self.TABLE)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\multirow{2}{*}{x}", tex)
        self.assertIn("\\multirow{2}{*}{Total}", tex)
        self.assertRegex(tex, r"\\multicolumn\{2\}\{c(?:@\{\})?\}\{(?:%\n)?12\}")
        self.assertNotIn("<pc", tex)
        self.assertNotIn("&<<&", tex)

    def test_tags_and_attributes_in_a_blockquote_reach_the_writer(self):
        body = "> | h | i |\n> |---|---|\n> | &mc& value | << |\n> {row2.height=1cm}\n"
        done, html = self.build(body, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(html, r'<td colspan="2"[^>]*vertical-align: middle; height: 1cm;[^>]*>value</td>')
        self.assertNotIn("row2.height", html)

    def test_a_table_created_by_repair_still_uses_the_cell_filter(self):
        cases = (
            ("| Name | Score |\n| value &m& | << |\n", "table-repair: widest"),
            ("+-----------+\n| Name | Score |\n| value &m& | << |\n+-----------+\n", "table-ascii: repair"),
        )
        for body, options in cases:
            with self.subTest(options=options):
                done, html = self.build(body, "html", options)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertRegex(html, r'<td colspan="2"[^>]*vertical-align: middle[^>]*>value</td>')
                self.assertNotIn("<pc", html)

    def test_office_bridge_uses_the_effective_reader_for_the_repair_preview(self):
        from pdfmd_filters import document_filter_scope

        path = self.root / "d.md"
        source = ("<div>\n~~~\n</div>\n\n| A | B |\n|—|—|\n| Merged | << |\n\n~~~\n")
        path.write_text(source, encoding="utf-8")

        def inspect_docx(intermediate, output, verbose):
            with zipfile.ZipFile(intermediate) as archive:
                xml = archive.read("word/document.xml").decode("utf-8")
            return subprocess.CompletedProcess([], 0, xml, "")

        canonical = source.replace("|—|—|", "|---|---|")
        for reader in ("gfm", "markdown"):
            with self.subTest(reader=reader):
                native = subprocess.run(["pandoc", "-f", reader, "-t", "native"], input=canonical,
                                        capture_output=True, encoding="utf-8", check=True).stdout
                self.assertEqual("TableHead" in native, reader == "gfm", native)
                self.assertEqual("CodeBlock" in native and "TableHead" not in native, reader == "markdown", native)
                with document_filter_scope(), pdfmd.prepared_title_source(path, reader=reader) as (prepared, _), \
                        pdfmd.csv_table_filter() as csv_filter:
                    result = pdfmd.convert_via_soffice_bridge(path, self.root / "out.pdf", reader, [], [], [], [],
                                                             csv_filter, [], False, title_source=prepared,
                                                             converter=inspect_docx)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual('<w:gridSpan w:val="2"' in result.stdout, reader == "gfm", result.stdout)

    def test_two_quoted_blank_lines_leave_an_attribute_paragraph(self):
        source = "> > | A | B |\r\n> > |---|---|\r\n> > | Data | << |\r\n> >\r\n> >\r\n> > {row2.height=1cm}\r\n"
        for reader in ("gfm", "markdown"):
            with self.subTest(reader=reader):
                native = subprocess.run(["pandoc", "-f", reader, "-t", "native"], input=source,
                                        capture_output=True, encoding="utf-8", check=True).stdout
                self.assertIn('Para [ Str "{row2.height=1cm}" ]', native)
                fixed = normalise(source, reader=reader).text
                self.assertIn("<pc c2>", fixed)
                self.assertIn("> >\r\n> >\r\n> > {row2.height=1cm}\r\n", fixed)

    def test_a_tagged_table_can_start_a_list_item(self):
        for marker in ("- ", "12. ", "> - "):
            with self.subTest(marker=marker):
                continuation = ">   " if marker.startswith(">") else " " * len(marker)
                body = (marker + "| &mc& Lead | << |\n" + continuation + "|---|---|\n"
                        + continuation + "| First | Second |\n")
                done, html = self.build(body, "html")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertRegex(html, r"<li>\s*<table>")
                self.assertRegex(html, r'<th colspan="2"[^>]*>Lead</th>')
                self.assertIn("<td>First</td>", html)
                self.assertIn("<td>Second</td>", html)

    def test_a_small_table_with_tags_keeps_its_natural_width(self):
        done, tex = self.build(self.TABLE)
        self.assertNotIn("real{", tex)
        self.assertIn("\\begin{longtable}[]{@{}lrr@{}}", tex)

    def test_html_typst_and_word_get_the_spans(self):
        done, html = self.build(self.TABLE, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('<th colspan="2"', html)
        self.assertIn('<td rowspan="2"', html)
        self.assertNotIn("<pc", html)
        done, word = self.build(self.TABLE, "docx")
        self.assertIn('<w:gridSpan w:val="2"', word)
        self.assertIn('<w:vMerge w:val="restart"', word)

    @needs_pandoc(3, 1, 13, why="the Typst writer draws cell spans from then on")
    def test_typst_gets_the_spans(self):
        done, typst = self.build(self.TABLE, "typ")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("rowspan: 2", typst)
        self.assertIn("colspan: 2", typst)

    def test_a_span_down_from_the_header_moves_the_rows_into_the_header(self):
        done, html = self.build("| Name | Score | << |\n|--|--|--|\n| ^^ | A | B |\n| x | 1 | 2 |\n", "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        head = html.split("</thead>")[0]
        self.assertIn('<th rowspan="2"', head)
        self.assertIn("<th>A</th>", head.replace(' style="text-align: left;"', "").replace(' style="text-align: right;"', ""))
        self.assertIn("<td", html.split("</thead>")[1])

    def test_markdown_gets_the_tags_back_in_the_safe_form_and_they_read_again(self):
        done, md = self.build(self.TABLE, "commonmark_x")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("&<<&", md)
        self.assertIn("&^^&", md)
        self.assertNotIn("<pc", md)
        again = normalise(md)
        self.assertEqual(again.notes, [])
        self.assertGreaterEqual(again.cells, 4)

    def test_a_note_for_a_region_that_cannot_be_merged_and_the_build_goes_on(self):
        done, tex = self.build("| a | << | c |\n|--|--|--|\n| ^^ | e | f |\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("WARN  cell-tags", done.stdout)
        self.assertIn("rectangle", done.stdout)
        self.assertNotIn("multirow", tex)

    def test_off_leaves_every_tag_as_text(self):
        done, tex = self.build(self.TABLE, options="cell-align: off")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("multirow", tex)

    def test_the_bracket_setting_chooses_the_spellings(self):
        done, tex = self.build("| a | b |\n|--|--|\n| {c} x | &c& y |\n", options="table-tag-brackets: [brace]")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\multicolumn{1}{c}{x}", tex)
        self.assertNotIn("\\multicolumn{1}{c}{y}", tex)
        done, _ = self.build("| a |\n|--|\n| x |\n", options="table-tag-brackets: [round]")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("table-tag-brackets", done.stdout + done.stderr)


TABULARRAY = bool(shutil.which("kpsewhich") and subprocess.run(["kpsewhich", "tabularray.sty"], capture_output=True, text=True, encoding="utf-8").stdout.strip())
TRIMCLIP = TABULARRAY and bool(subprocess.run(["kpsewhich", "trimclip.sty"], capture_output=True, text=True, encoding="utf-8").stdout.strip())
VERTICAL = ("| Description | Top | Middle | Bottom |\n|:--|:--|:--|:--|\n"
            "| a long long long long long long long long long text that wraps over lines | &t& top | &m& middle | &b& bottom |\n"
            "| x | &mc& centred | y | z |\n\nTable: A caption {#tbl:v}\n")


class Vertical(unittest.TestCase):
    """Vertical alignment (v3.32.32): LaTeX draws it with tabularray's longtblr, HTML with a style."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def build(self, body: str, to: str = "tex") -> tuple[subprocess.CompletedProcess, str]:
        (self.root / "d.md").write_text(f"---\ntitle: T\n---\n\n{body}", encoding="utf-8")
        out = self.root / f"out.{to}"
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", to, "-o", out.name, "--no-stamp",
                               "--no-backup", "--no-auto", "crossref"], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_BUILD_LOG": "off", "XDG_CACHE_HOME": str(self.root / "cache")})
        return done, (out.read_text(encoding="utf-8") if out.exists() else "")

    def test_the_pre_pass_counts_the_cells_with_a_vertical_alignment(self):
        result = normalise(HEAD + "| &t& a | &lc& b | &c& c |\n")
        self.assertEqual((result.cells, result.tblr), (3, 2))

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and LaTeX's tabularray")
    def test_latex_gets_a_longtblr_with_the_tabularray_words_for_top_middle_bottom(self):
        done, tex = self.build(VERTICAL)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(longtblr_start("A caption", "tbl:v"), tex)
        self.assertIn("\\usepackage{tabularray}", tex)
        for key in ("cell{2}{2}={}{valign=h}", "cell{2}{3}={}{valign=m}", "cell{2}{4}={}{valign=f}", "cell{3}{2}={}{halign=c,valign=m}"):
            self.assertIn(key, tex)
        self.assertIn("cells={valign=h}", tex)           # a baseline cell beside a middle one would misalign
        self.assertIn("rowhead=1", tex)
        self.assertNotIn("<pc", tex)
        self.assertNotIn("\\begin{longtable}", tex)

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and LaTeX's tabularray")
    def test_a_table_without_a_caption_prints_no_caption_and_a_table_without_tags_stays_a_longtable(self):
        done, tex = self.build("| a | b |\n|--|--|\n| &m& x | y |\n\n| c | d |\n|--|--|\n| &c& p | q |\n")
        self.assertIn("caption={},entry=none,label=none", tex)
        self.assertIn("\\begin{longtable}", tex)                       # the second table has no vertical letter
        self.assertIn("\\multicolumn{1}{c}{p}", tex)

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and LaTeX's tabularray")
    def test_spans_and_vertical_letters_together(self):
        done, tex = self.build("| G | S | << |\n|--|--|--|\n| ^^ | A | B |\n| tall &m& | 1 | 2 |\n| ^^ | 3 | 4 |\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("cell{1}{2}={c=2}{}", tex)
        self.assertIn("cell{1}{1}={r=2}{}", tex)
        self.assertIn("cell{3}{1}={r=2}{valign=m}", tex)
        self.assertIn("rowhead=2", tex)
        self.assertEqual(tex.count("\\\\"), 4)                          # the header row and three body rows

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY and shutil.which("lualatex"), "needs Pandoc and a LaTeX with tabularray")
    def test_the_pdf_builds(self):
        (self.root / "d.md").write_text("---\ntitle: T\n---\n\n" + VERTICAL, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "-o", "o.pdf", "--no-stamp", "--no-backup", "--no-auto",
                               "crossref"], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_BUILD_LOG": "off", "XDG_CACHE_HOME": str(self.root / "cache")})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.root / "o.pdf").stat().st_size > 1000)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_html_gets_a_vertical_align_style(self):
        done, html = self.build(VERTICAL, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("vertical-align: top;", html)
        self.assertIn('vertical-align: middle;">middle</td>', html)
        self.assertIn('vertical-align: bottom;">bottom</td>', html)
        self.assertNotIn("data-valign", html)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_without_tabularray_the_vertical_letters_are_ignored_in_latex_and_the_build_says_so(self):
        source = self.root / "w.md"
        source.write_text(VERTICAL, encoding="utf-8")
        with mock.patch.object(pdfmd, "tabularray_available", return_value=False), mock.patch.object(pdfmd, "TABLAY_NOTED", set()):
            arguments = pdfmd.cellalign_args(source, [])
            self.assertEqual(pdfmd.tblr_header_args(source, []), [])
        self.assertEqual(arguments[:2], ["-M", "pdfmd-tblr=off"])
        filter_path = arguments[-1]
        canonical = "| a | b |\n|--|--|\n| <pc vm> x | y |\n"
        done = subprocess.run(["pandoc", "-f", "markdown", "-t", "latex", "-M", "pdfmd-tblr=off", "--lua-filter", filter_path],
                              input=canonical, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("\\begin{longtable}", done.stdout)
        self.assertNotIn("longtblr", done.stdout)
        self.assertNotIn("<pc", done.stdout)

    def test_missing_tabularray_reports_the_requested_feature(self):
        source = self.root / "d.md"
        for tag, ids in (("&m&", ("cell-tags:",)), ("&j&", ("table-tabularray-unavailable:",)),
                         ("&j,m&", ("cell-tags:", "table-tabularray-unavailable:"))):
            with self.subTest(tag=tag), mock.patch.object(pdfmd, "tabularray_available", return_value=False), \
                    mock.patch.object(pdfmd, "TABLAY_NOTED", set()), redirect_stdout(io.StringIO()) as notes:
                source.write_text(f"| h |\n|---|\n| {tag} text |\n", encoding="utf-8")
                pdfmd.cellalign_args(source, [])
                pdfmd.cellalign_args(source, [])
                lines = notes.getvalue().splitlines()
                self.assertEqual(tuple(line.split()[1] for line in lines), ids)
                if "cell-tags:" in ids:
                    self.assertIn("so LaTeX ignores these except percentage widths. HTML is unaffected.", lines[0])


SIZED = ("| Name | Description | Qty |\n|:--|:--|--:|\n| apples | a long description that goes on and on and on | 3 |\n"
         "| pears | short | 12 |\n\n{widths=\"3cm * 15%\" row2.height=1.8cm col2.align=l,m valign=m}\n\nTable: Sized {#tbl:sized}\n")


class MergedTextAndGrid(unittest.TestCase):
    """v3.32.35: the text of a covered cell is a real line break in LaTeX; `tablestyle: grid` rules a rebuilt table."""

    MERGED = "| Name | Scores &<<& |\n|:--|:--|\n| &m& a | b |\n"
    setUp = Vertical.setUp
    build = Vertical.build

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and LaTeX's tabularray")
    def test_covered_text_is_joined_with_a_line_break_not_dropped(self):
        done, tex = self.build(self.MERGED)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(tex, r"\{Name\\\\\s*Scores\}")
        self.assertNotIn("NameScores", tex)

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and LaTeX's tabularray")
    def test_tablestyle_grid_draws_every_rule_and_keeps_the_outer_padding(self):
        done, tex = self.build(self.MERGED)
        plain = tex
        (self.root / "d.md").write_text("---\ntitle: T\ntablestyle: grid\n---\n\n" + self.MERGED, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--to", "tex", "-o", "g.tex", "--no-stamp", "--no-backup",
                               "--no-auto", "crossref"], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_BUILD_LOG": "off", "XDG_CACHE_HOME": str(self.root / "cache")})
        grid = (self.root / "g.tex").read_text(encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("hlines,vlines", grid)
        self.assertNotIn("\\toprule", grid.split("\\begin{longtblr}")[1])
        self.assertIn("\\toprule", plain)
        self.assertNotIn("hlines", plain)


class AttributeLine(unittest.TestCase):
    """Step 3 (v3.32.33): a `{...}` line under a table sets widths, heights and alignments for the table, a column or a row."""

    def words(self, line: str, columns: int = 3):
        return parse_attribute_line(line, columns)

    def test_widths_take_lengths_percentages_stars_and_auto(self):
        words, notes = self.words('widths="3cm, 30% * auto"', 4)
        self.assertEqual(words, ["c1w=3cm", "c2w=30%", "c3w=*", "c4w=auto"])
        self.assertEqual(notes, [])
        self.assertEqual(self.words("col2.width=12mm width=80%")[0], ["c2w=12mm", "w=80%"])

    def test_heights_belong_to_rows_or_the_table(self):
        self.assertEqual(self.words("row3.height=1.5cm height=1cm")[0], ["r3ht=1.5cm", "ht=1cm"])
        words, notes = self.words("col2.height=1cm")
        self.assertEqual(words, [])
        self.assertTrue(notes)

    def test_alignment_words_and_the_tiers_of_scope(self):
        self.assertEqual(self.words("col2.align=r,m row1.align=c align=left valign=middle")[0],
                         ["c2h=r", "c2v=m", "r1h=c", "h=l", "v=m"])
        self.assertEqual(self.words("valign=bottom")[0], ["v=b"])

    def test_what_is_wrong_is_reported_and_left_out(self):
        words, notes = self.words("width=big col9.width=2cm bogus=1 widths=1cm,2cm,3cm,4cm")
        self.assertEqual(words, ["c1w=1cm", "c2w=2cm", "c3w=3cm"])
        text = " ".join(notes)
        for part in ("big", "col9.width", "bogus", "4 widths"):
            self.assertIn(part, text)

    def test_the_line_under_a_table_becomes_a_carrier_in_its_first_header_cell_and_the_caption_stays_attached(self):
        out = normalise("| a | b |\n|--|--|\n| 1 | 2 |\n\n{col2.width=3cm}\n\nTable: Cap {#tbl:x}\n").text
        self.assertEqual(out, "| <pt c2w=3cm> a | b |\n|--|--|\n| 1 | 2 |\n\nTable: Cap {#tbl:x}\n")
        again = normalise("| a | b |\n|--|--|\n| 1 | 2 |\n\nTable: Cap {#tbl:x}\n\n{col2.width=3cm}\n").text
        self.assertEqual(again, out)                                   # under the caption too

    def test_height_modes_are_row_scoped_and_use_the_existing_carrier(self):
        words, notes = parse_attribute_line(
            "Height-Mode = pin ROW02.Height-Mode=GROW col2.height-mode=pin row2.height=1.5cm", 2)
        self.assertEqual(words, ["hm=pin", "r2hm=grow", "r2ht=1.5cm"])
        self.assertEqual(len(notes), 1)
        self.assertIn("a height mode belongs to a row", notes[0])

    def test_cell_height_mode_uses_the_physical_row_even_when_covered(self):
        source = ("A | B\n-- | --\nName | &<<, PiN& Extra\n"
                  "Value | &grow& Text &pin&\nNext &pin& | &grow& Final\n\n{row2.height-mode=grow height=1cm}\n")
        out = normalise(source)
        self.assertIn("r2hm=grow ht=1cm r2hm=pin r3hm=pin r4hm=grow", out.text)
        self.assertNotIn("&grow&", out.text)
        for scope in ("cell", "row"):
            self.assertTrue(any(f"two height modes in one {scope}" in note.message for note in out.notes))

    def test_a_braced_line_with_no_setting_is_not_an_attribute_line(self):
        for text in ("| a |\n|--|\n| 1 |\n\n{#tbl:x .unnumbered}\n", "| a |\n|--|\n| 1 |\n\nplain text {width=3cm}\n",
                     "| a |\n|--|\n| 1 |\n\n\n{width=3cm}\n"):
            self.assertEqual(normalise(text).text, text)

    def test_the_carrier_goes_before_the_cell_s_own_tag_and_a_table_without_one_is_untouched(self):
        out = normalise("| &c& a | b |\n|--|--|\n| 1 | 2 |\n{valign=m}\n").text
        self.assertEqual(out.splitlines()[0], "| <pt v=m> <pc hc> a | b |")
        self.assertEqual(normalise("| a | b |\n|--|--|\n| 1 | 2 |\n").text, "| a | b |\n|--|--|\n| 1 | 2 |\n")

    NEAR = ("| Name | Description | Qty | Price | Note |\n|:------------|:----------------|------:|--------:|:---|\n"
            "| apple | red fruit that is sold | 3 | 1.20 | ok ok |\n| pear | green | 12 | 0.80 | n/a |\n")

    def test_tags_that_would_push_a_table_over_pandoc_s_line_limit_do_not_change_its_widths(self):
        lines = lambda text: [line for line in text.splitlines() if line.startswith("|")]
        self.assertLessEqual(max(map(len, lines(self.NEAR))), 72)
        # the padding of a rewritten row is cut first: a small tag fits
        small = normalise(self.NEAR.replace("| apple |", "| &c& apple |")).text
        self.assertLessEqual(max(map(len, lines(small))), 72)
        self.assertNotIn(" nw", small)
        # a carrier that cannot fit says `nw`, and the filters give the natural widths back
        big = normalise(self.NEAR + "\n{valign=m height=1cm col3.align=r widths=\"1cm 2cm 3cm 4cm 5cm\"}\n").text
        self.assertIn(" nw>", big)
        long_already = self.NEAR.replace("red fruit that is sold", "red fruit that is sold " * 3)
        self.assertNotIn("nw", normalise(long_already + "\n{valign=m}\n").text)    # it was a fixed-width table before the tags

    def test_oversized_column_index_is_diagnosed_without_integer_conversion(self):
        key = "col" + "9" * 5000 + ".width"
        words, notes = parse_attribute_line(key + "=2cm", 2)
        self.assertEqual(words, [])
        self.assertIn("the table has 2 columns", notes[0])

    def test_odf_never_reuses_a_malformed_length_spelling(self):
        from pdfmd_office.table_layout import odf_length

        self.assertEqual(odf_length("boguscm", 1440), "1.000000in")
        self.assertEqual(odf_length("3cm", 1701), "3cm")

    def test_office_xml_with_literal_marker_text_is_byte_for_byte_unchanged(self):
        from pdfmd_office.table_layout import finish_odf_tables, finish_word_tables

        for literal in ("pdfmd-table-width:", "<![CDATA[<!--pdfmd-table-width:]]>"):
            with self.subTest(literal=literal):
                word = f"<document><paragraph>{literal}</paragraph></document>"
                odf = (f'<office:document-content xmlns:office="urn:office"><office:automatic-styles/>'
                       f"<paragraph>{literal}</paragraph></office:document-content>")
                self.assertEqual(finish_word_tables(word), word)
                self.assertEqual(finish_odf_tables(odf, "<styles/>"), odf)

    def test_a_note_names_the_line_of_the_attribute_line(self):
        result = normalise("text\n\n| a | b |\n|--|--|\n| 1 | 2 |\n\n{bogus=1}\n")
        self.assertEqual([note.line for note in result.notes], [7])


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Sizes(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def build(self, body: str, to: str = "tex", options: str = "", *extra: str,
              config: str = "off") -> tuple[subprocess.CompletedProcess, str]:
        front = f"pdfmd-options: {{{options}}}\n" if options else ""
        (self.root / "d.md").write_text(f"---\ntitle: T\n{front}---\n\n{body}", encoding="utf-8")
        out = self.root / ("out.tex" if to == "beamer" else f"out.{to}")
        out.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "d.md", "--to", to, "-o", out.name, "--no-stamp",
                               "--no-backup", "--no-auto", "crossref", *extra], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": config, "PDFMD_BUILD_LOG": "off",
                                   "XDG_CACHE_HOME": str(self.root / "cache"), "PDFMD_NO_SOFFICE": "1"})
        if to in ("docx", "odt") and out.exists():
            with zipfile.ZipFile(out) as archive:
                member = "word/document.xml" if to == "docx" else "content.xml"
                return done, archive.read(member).decode("utf-8")
        return done, (out.read_text(encoding="utf-8") if out.exists() else "")

    JUSTIFIED = ("| Tag | Column | Default | Separator |\n"
                 "|---|---|---|---:|\n"
                 "| &J& Tagged | Column text | Default text | Separator text |\n"
                 "| &left& Left | Row text | Row text | Row text |\n\n"
                 "{col2.align=justify row3.align=c}\n")

    def test_justification_and_alignment_precedence_in_the_writers(self):
        writers = ("html", "typst", "docx", "odt", "commonmark_x", "gfm") + (("latex",) if TABULARRAY else ())
        for writer in writers:
            with self.subTest(writer=writer):
                done, output = self.build(self.JUSTIFIED, writer, "table-align: justify, odt: {engine: pandoc}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                if writer == "html":
                    self.assertEqual(output.count("text-align: justify"), 6)
                    self.assertRegex(output, r'<td[^>]*text-align: right[^>]*>Separator text')
                    self.assertRegex(output, r'<td[^>]*text-align: center[^>]*>Row text')
                elif writer == "typst":
                    self.assertEqual(output.count("#set par(justify: true)"), 6)
                    self.assertIn("[#set par(justify: true); Tagged]", output)
                elif writer == "docx":
                    xml = minidom.parseString(output)
                    self.assertEqual(sum(p.getAttribute("w:val") == "both" for p in xml.getElementsByTagName("w:jc")), 6)
                elif writer == "odt":
                    xml = minidom.parseString(output)
                    styles = {p.parentNode.getAttribute("style:name") for p in
                              xml.getElementsByTagName("style:paragraph-properties")
                              if p.getAttribute("fo:text-align") == "justify"}
                    self.assertEqual(sum(p.getAttribute("text:style-name") in styles
                                         for p in xml.getElementsByTagName("text:p")), 6)
                elif writer == "latex":
                    self.assertEqual(output.count("halign=j"), 6)
                    self.assertIn("cell{3}{1}={}{halign=l}", output)
                else:
                    self.assertIn("&j& Tagged", output)
                    self.assertIn("{col2.align=j row3.align=c}", output)
                    self.assertIn("hj", normalise(output).text)

    def test_html_keeps_the_angle_tag_spelling_inside_an_attribute(self):
        body = '| One | Two |\n|---|---|\n| <span title="<j>">Attribute</span> | <j> Aligned |\n'
        done, output = self.build(body, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('<span title="<j>">Attribute</span>', html.unescape(output))
        self.assertEqual(output.count("text-align: justify"), 1)

    def test_html_justifies_an_angle_tag_between_code_spans(self):
        body = '| One | Two |\n|---|---|\n| `<span title="` <j> `">` | Plain |\n'
        done, output = self.build(body, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(output.count("text-align: justify"), 1)
        self.assertEqual(output.count("<code>"), 2)

    def test_justify_with_cell_align_off_leaves_the_source_literal(self):
        done, html = self.build(self.JUSTIFIED, "html", "cell-align: off, table-align: j")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("&amp;J&amp; Tagged", html)
        self.assertIn("col2.align=justify", html)
        self.assertNotIn("text-align: justify", html)

    def test_justify_as_an_attribute_line_table_default(self):
        body = "| A | B |\n|---|---:|\n| X | Y |\n\n{align=j}\n"
        done, html = self.build(body, "html", "table-align: centre")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(html.count("text-align: justify"), 2)
        self.assertEqual(html.count("text-align: right"), 2)

    HEIGHT_MODES = ("| Name | Content |\n|---|---|\n"
                    "| &grow& Grow | One<br>Two<br>Three |\n"
                    "| Pin by row | One<br>Two<br>Three |\n"
                    "| Pin by cell &pin& | One<br>Two<br>Three |\n"
                    "| Inherit | One<br>Two<br>Three |\n\n"
                    "{height=18pt height-mode=grow row2.height=12pt row2.height-mode=pin"
                    " row3.height-mode=pin row4.height-mode=grow row5.height=8pt}\n")

    def test_pin_mode_reaches_each_writer_and_preserves_grow(self):
        writers = ("html", "typst", "docx", "odt", "commonmark_x", "gfm") + (("latex",) if TRIMCLIP else ())
        for writer in writers:
            with self.subTest(writer=writer):
                done, output = self.build(self.HEIGHT_MODES, writer, "table-height-mode: pin, odt: {engine: pandoc}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                if writer == "html":
                    self.assertEqual(output.count("overflow: hidden"), 4)
                    self.assertIn("max-height: 18pt", output)
                    self.assertIn('height: 12pt;">Grow', output)
                elif writer == "typst":
                    self.assertIn("(auto, auto, 18pt, 18pt, auto)", output)
                    self.assertIn("clip: true", output)
                    self.assertIn("(18pt, 12pt, 0pt, 0pt, 8pt)", output)
                elif writer == "docx":
                    xml = minidom.parseString(output)
                    self.assertEqual([(h.getAttribute("w:val"), h.getAttribute("w:hRule"))
                                      for h in xml.getElementsByTagName("w:trHeight")],
                                     [("360", "atLeast"), ("240", "atLeast"), ("360", "exact"), ("360", "exact"),
                                      ("160", "atLeast")])
                elif writer == "odt":
                    xml = minidom.parseString(output)
                    rows = xml.getElementsByTagName("style:table-row-properties")
                    self.assertEqual({p.getAttribute("style:min-row-height") for p in rows} - {""},
                                     {"18pt", "12pt", "8pt"})
                    exact = [p for p in rows if p.hasAttribute("style:row-height")]
                    self.assertEqual([p.getAttribute("style:row-height") for p in exact], ["18pt"])
                    self.assertEqual(exact[0].getAttribute("style:use-optimal-row-height"), "false")
                    self.assertFalse(exact[0].hasAttribute("style:min-row-height"))
                elif writer == "latex":
                    self.assertIn("row{2}={ht=12pt}", output)
                    self.assertIn("row{3}={ht=18pt,rowsep=0pt}", output)
                    self.assertIn("row{4}={ht=18pt,rowsep=0pt}", output)
                    self.assertIn("row{5}={ht=8pt}", output)
                    self.assertIn(r"\pdfmdPinnedCell{18pt}", output)
                else:
                    self.assertIn("row4.height-mode=pin", output)
                    self.assertIn("row2.height-mode=grow", output)
                self.assertNotIn("pdfmd-table-height:", output)

    def test_vertical_span_uses_the_pinned_height_with_an_adjacent_unsized_row(self):
        body = ("| Name | Result |\n|---|---|\n"
                "| Spanning<br>Text | Fixed |\n| ^^ | Natural |\n\n"
                "{row2.height=12pt row2.height-mode=pin}\n")
        done, html = self.build(body, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(html, r'<td rowspan="2"[^>]*>\s*<div[^>]*max-height: 12pt[^>]*overflow: hidden')
        self.assertIn("<td>Natural</td>", html)

    def test_pin_markdown_round_trip(self):
        body = "Name | Result\n--- | ---\nA &pin& | B\n\n{height=1cm}\n"
        for writer in ("markdown", "commonmark_x", "gfm"):
            with self.subTest(writer=writer):
                done, exported = self.build(body, writer)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("row2.height-mode=pin", exported)
                done, html = self.build(exported, "html")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(html.count("overflow: hidden"), 2)

    def test_pin_inherits_config_and_allows_document_override(self):
        config = self.root / "settings.yaml"
        config.write_text("options: {table-height-mode: pin}\n", encoding="utf-8")
        for options, pinned in (("", True), ("table-height-mode: grow", False)):
            with self.subTest(options=options):
                done, html = self.build(self.HEIGHTS, "html", options, config=str(config))
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual("overflow: hidden" in html, pinned)

    SHRINK = ("| Head<br>Two | &no-shrink& Other |\n"
              "|---|---|\n"
              "| &j& One<br>Two | &Shrink& Short |\n"
              "| Unchanged<br>Two | Also unchanged<br>Two |\n"
              "| &j,shrink& Joined<br>Two | << |\n"
              "| &shrink& Grow<br>Two | Grows |\n\n"
              '{height=19pt height-mode=pin height-shrink=on height-shrink-min=65 '
              'row3.height-shrink=off row4.height-shrink=off row5.height-mode=grow widths="4cm 4cm"}\n')

    @unittest.skipUnless(TRIMCLIP, "needs tabularray and trimclip")
    def test_shrink_latex_cascade_with_headers_justification_and_spans(self):
        done, tex = self.build(self.SHRINK, "latex", "table-height-shrink: off")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(tex.count(r"\pdfmdShrinkPinnedCell{19pt}"), 4)
        self.assertIn(r"\pdfmdShrinkPinnedCell{19pt}{t}{j}{65}", tex)
        self.assertIn(r"\pdfmdPinnedCell{19pt}{t}{Other}", tex)
        self.assertIn(r"\pdfmdPinnedCell{19pt}{t}{Unchanged", tex)
        self.assertIn("cell{4}{1}={c=2}{halign=j}", tex)
        self.assertNotIn(r"\pdfmdShrinkPinnedCell{19pt}{t}{l}{65}{Grow", tex)

    def test_shrink_typst_in_a_part_and_an_unsized_row(self):
        parts = self.root / "parts"
        parts.mkdir()
        part = parts / "part.md"
        part.write_text(self.SHRINK + "\nTitle | Header\n--- | ---\n&shrink& Auto | Normal\n",
                        encoding="utf-8")
        done, typst = self.build("Main.\n", "typst", "parts: auto")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("measure(", typst)
        self.assertIn("scale(", typst)
        self.assertIn("let shrink = ((65, none), (65, 65), (none, none), (65,", typst)
        self.assertNotIn("&shrink&", typst)
        self.assertIn("[Auto]", typst)

    def test_ordinary_build_does_not_reopen_prepared_sources_for_shrink(self):
        from pdfmd_tables import settings

        source = self.root / "d.md"
        source.write_text("# A title\n\n| A | B |\n|---|---|\n| One | Two |\n", encoding="utf-8")
        command = ["pdfmd", str(source), "--to", "latex", "-o", str(self.root / "out.tex"),
                   "--no-stamp", "--no-backup", "--no-auto", "crossref"]
        self.addCleanup(os.chdir, Path.cwd())
        with mock.patch.object(sys, "argv", command), \
                mock.patch.object(settings, "_prepared_shrink", wraps=settings._prepared_shrink) as reopened:
            pdfmd.main()
        reopened.assert_not_called()
        self.assertIn("One", (self.root / "out.tex").read_text(encoding="utf-8"))

    def test_shrink_in_an_obsidian_note_embed(self):
        (self.root / "inside.md").write_text(
            "| A | B |\n|---|---|\n| One<br>Two | X |\n\n{height=19pt height-mode=pin}\n",
            encoding="utf-8")
        writers = ("typst", "html") + (("latex",) if TRIMCLIP else ())
        for writer in writers:
            with self.subTest(writer=writer):
                done, output = self.build("![[inside]]\n", writer, "flavour: obsidian, table-height-shrink: on")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                if writer == "typst":
                    self.assertIn("let shrink = ((50, 50), (50, 50),)", output)
                elif writer == "latex":
                    self.assertIn(r"\pdfmdShrinkPinnedCell{19pt}", output)
                else:
                    self.assertIn("overflow: hidden", output)
                    self.assertEqual((done.stdout + done.stderr).count("table-height-shrink-unavailable"), 1)

    def test_local_shrink_in_an_embed_with_document_shrink_off(self):
        (self.root / "inside.md").write_text(
            "| A | B |\n|---|---|\n| &shrink& One<br>Two | X |\n\n{height=19pt height-mode=pin}\n",
            encoding="utf-8")
        done, typst = self.build("![[inside]]\n", "typst", "flavour: obsidian, table-height-shrink: off")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("let shrink = ((none, none), (50, none),)", typst)

    def test_unsupported_shrink_writers_keep_pin_output_and_note_once(self):
        import json

        body = ("| Head | Other |\n|---|---|\n| One<br>Two<br>Three | X |\n\n"
                "{height=10pt height-mode=pin}\n")
        for writer in ("html", "docx", "odt", "rst", "txt"):
            with self.subTest(writer=writer):
                options = "odt: {engine: pandoc}"
                previous, unshrunk = self.build(body + "\n" + body, writer, options)
                self.assertEqual(previous.returncode, 0, previous.stdout + previous.stderr)
                done, output = self.build(body + "\n" + body, writer,
                                          options + ", table-height-shrink: on",
                                          "--json", "--mute", "table-height-shrink-unavailable")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(output, unshrunk)
                notes = json.loads(done.stdout)["notes"]
                self.assertEqual(sum(n["id"] == "table-height-shrink-unavailable" for n in notes), 1)
                self.assertNotIn("table-height-shrink-unavailable", done.stderr)

    def test_shrink_inherits_configuration_and_validates_floors(self):
        import json

        config = self.root / "settings.yaml"
        config.write_text("options: {table-height-shrink: on, table-height-shrink-min: 75}\n", encoding="utf-8")
        body = ("| Name | Result |\n|---|---|\n| One<br>Two | X |\n\n"
                "{height=18pt height-mode=pin row2.height-shrink=ON row2.height-shrink-min=60}\n")
        for options, header_floor in (("", "75"), ("table-height-shrink: off", "none")):
            with self.subTest(options=options):
                done, typst = self.build(body, "typst", options, config=str(config))
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(f"let shrink = (({header_floor}, {header_floor}), (60, 60),)", typst)
        invalid = body.replace("row2.height-shrink-min=60", "row2.height-shrink-min=0")
        done, typst = self.build(invalid, "typst", "table-height-shrink-min: 101", "--json", config=str(config))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("let shrink = ((50, 50), (50, 50),)", typst)
        record = json.loads(done.stdout)
        self.assertTrue(any(n["id"] == "table-height-shrink-invalid" for n in record["notes"]))
        self.assertTrue(any(w["id"] == "cell-tags" for w in record["warnings"]))

    def test_shrink_floor_100_keeps_scale_and_long_quoted_floor_uses_default(self):
        import json

        body = ("| Name | Result |\n|---|---|\n| &shrink& One<br>Two<br>Three | X |\n\n"
                "{row2.height=10pt row2.height-mode=pin}\n")
        for value, expected in (("100", 100), ("'" + "9" * 5000 + "'", 50)):
            with self.subTest(expected=expected):
                done, typst = self.build(body, "typst", f"table-height-shrink-min: {value}", "--json")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(f"let shrink = ((none, none), ({expected}, none),)", typst)
                self.assertIn("floor == 100 { return body }", typst)
                self.assertIn("block(height: height, clip: true, body)", typst)
                notes = json.loads(done.stdout)["notes"]
                self.assertEqual(sum(note["id"] == "table-height-shrink-invalid" for note in notes),
                                 int(expected == 50))

    def test_shrink_markdown_preserves_the_cell_and_attribute_overrides(self):
        for writer in ("markdown", "commonmark_x", "gfm"):
            with self.subTest(writer=writer):
                done, output = self.build(self.SHRINK.replace("<br>", " "), writer)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("&no-shrink&", output)
                self.assertIn("&j,shrink&", output)
                self.assertIn("row4.height-shrink=off", output)
                self.assertIn("height-shrink-min=65", output)
                self.assertIn("table-height-shrink-unavailable", done.stdout + done.stderr)

    def test_shrink_does_nothing_when_a_row_can_grow_or_cell_tags_are_off(self):
        body = "| A | B |\n|---|---|\n| One<br>Two | X |\n\n{height=10pt}\n"
        for options in ("table-height-shrink: on", "table-height-shrink: on, cell-align: off"):
            with self.subTest(options=options):
                done, html = self.build(body, "html", options, "--json")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("overflow: hidden", html)
                self.assertNotIn("table-height-shrink-unavailable", done.stdout)

    def test_pin_after_repair_in_a_quoted_list(self):
        body = ("> - | A | B |\n>   |—|—|\n>   | &Pin& Top | Value |\n"
                ">   | Next | Value |\n>\n>   {row2.height=1cm}\n")
        done, html = self.build(body, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("<blockquote>", html)
        self.assertRegex(html, r"<li>\s*<table>")
        self.assertEqual(html.count("overflow: hidden"), 2)
        self.assertIn("<td>Next</td>", html)

    def test_unsupported_pin_writer_keeps_contents_and_records_one_note(self):
        import json

        body = "A | B\n--- | ---\nText | X\n\n{height=1cm height-mode=pin}\n"
        done, output = self.build(body + "\n" + body, "rst", "", "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(output.count("Text"), 2)
        notes = json.loads(done.stdout)["notes"]
        self.assertEqual(sum(note["id"] == "table-height-pin-unavailable" for note in notes), 1)

    def test_document_pin_mode_needs_a_height_and_obeys_cell_align_off(self):
        body = "| A | B |\n|---|---|\n| Pins | X |\n| Auto | Y |\n\n{row2.height=1cm}\n"
        for options, pinned in (("table-height-mode: PiN", True), ("table-height-mode: grow", False),
                                ("table-height-mode: pin, cell-align: off", False), ("", False)):
            with self.subTest(options=options):
                done, html = self.build(body, "html", options)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(html.count("overflow: hidden"), 2 if pinned else 0)
                if "off" in options:
                    self.assertIn("{row2.height=1cm}", html)
                else:
                    self.assertRegex(html, r"<td[^>]*>Auto</td>")

    def test_invalid_document_height_mode_keeps_grow_and_reports_one_note(self):
        done, html = self.build(self.HEIGHTS, "html", "table-height-mode: invalid", "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("table-height-mode-invalid", done.stdout)
        self.assertIn("height: 2cm", html)
        self.assertNotIn("overflow: hidden", html)

    def test_odt_notes_a_definite_overflow_once(self):
        import base64
        import json

        (self.root / "one.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg=="))
        body = ("| A | B |\n|---|---|\n"
                "| ![A](one.png){height=3cm} | ![B](one.png){height=2cm} |\n"
                "| ![C](one.png){height=3cm} | Other |\n\n{height=1cm height-mode=pin}\n")
        done, _ = self.build(body, "odt", "odt: {engine: pandoc}", "--json", "--mute", "table-height-overflow")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        notes = [item for item in json.loads(done.stdout)["notes"] if item["id"] == "table-height-overflow"]
        self.assertEqual(len(notes), 1)
        self.assertIn("taller than its pinned ODT row", notes[0]["text"])
        self.assertNotIn("table-height-overflow", done.stderr)

    MIXED = ("A | B | C | D\n--- | --- | --- | ---\nJoined | << | Y | Z\n\n"
             "{Width = 12cm col1.width=25% col2.width=3CM col3.width=* col4.width=auto}\n\n"
             "Table: Mixed dimensions {#tbl:mixed}\n\nSee [the table](#tbl:mixed).\n")

    def test_raw_carrier_dimensions_are_validated_in_each_table_path(self):
        text = "| <pt w=boguscm c1w=12..cm c2w=3cm ht=boguspt> A | B |\n|---|---|\n| X | Y |\n"
        for writer in ("html", "typst", "docx", "odt", "latex"):
            with self.subTest(writer=writer):
                done, output = self.build(text, writer, "odt: {engine: pandoc}, table-align: left", "--json")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("cell-tag-length", done.stdout)
                for invalid in ("boguscm", "12..cm", "boguspt"):
                    self.assertNotIn(invalid, output)
                self.assertIn("A", output)

    def test_oversized_dimensions_leave_the_table_buildable(self):
        text = ("| A | B |\n|---|---|\n| X | Y |\n\n"
                "{width=9000000pt col2.width=10000cm height=10000000em}\n")
        done, output = self.build(text, "html", "", "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("cell-tags", done.stdout)
        for invalid in ("9000000pt", "10000cm", "10000000em"):
            self.assertNotIn(invalid, output)

    def test_relative_dimensions_resolve_within_range_and_column_heights_are_rejected(self):
        for word in ("ht=2000em", "c1ht=2cm"):
            with self.subTest(word=word):
                text = f"| <pt {word}> A | B |\n|---|---|\n| X | Y |\n"
                done, output = self.build(text, "latex", "table-align: left", "--json")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("cell-tag-length", done.stdout)
                self.assertNotIn(word, output)

    def test_odt_literal_marker_does_not_require_automatic_styles(self):
        from pdfmd_office.table_layout import finish_odf_tables
        value = '<office:document-content xmlns:office="urn:office"><p><![CDATA[<!--pdfmd-table-height:1cm-->]]></p></office:document-content>'
        self.assertEqual(finish_odf_tables(value, "<styles/>"), value)

    def test_mixed_widths_in_four_writers(self):
        for writer in ("html", "typst", "docx", "odt"):
            with self.subTest(writer=writer):
                done, output = self.build(self.MIXED, writer, "odt: {engine: pandoc}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Mixed dimensions", output)
                self.assertIn("Joined", output)
                if writer != "docx" or PANDOC_VERSION < (3, 8, 2):
                    self.assertIn("tbl:mixed", output)
                self.assertNotIn("<pt", output)
                self.assertNotIn("pdfmd-table-width:", output)
                if writer == "html":
                    self.assertRegex(output, r'<table[^>]*style="[^"]*width: 12cm')
                    self.assertIn("width: 3cm", output)
                    self.assertIn("width: 25%", output)
                    self.assertIn('colspan="2"', output)
                elif writer == "typst":
                    self.assertIn("block(width: 12cm)", output)
                    self.assertIn("(25%, 3cm, 1fr, auto)", output)
                    if PANDOC_VERSION >= (3, 1, 13):
                        self.assertIn("colspan: 2", output)
                elif writer == "docx":
                    xml = minidom.parseString(output)
                    width = xml.getElementsByTagName("w:tblW")[0]
                    grid = xml.getElementsByTagName("w:gridCol")
                    self.assertEqual((width.getAttribute("w:type"), width.getAttribute("w:w")), ("dxa", "6803"))
                    self.assertEqual([col.getAttribute("w:w") for col in grid[:2]], ["1701", "1701"])
                    self.assertEqual(xml.getElementsByTagName("w:gridSpan")[0].getAttribute("w:val"), "2")
                    self.assertTrue(any(cell.getAttribute("w:w") == "3402"
                                        for cell in xml.getElementsByTagName("w:tcW")))
                    if PANDOC_VERSION >= (3, 8, 2):
                        target = xml.getElementsByTagName("w:hyperlink")[0].getAttribute("w:anchor")
                        self.assertTrue(target)
                        self.assertIn(target, [mark.getAttribute("w:name")
                                               for mark in xml.getElementsByTagName("w:bookmarkStart")])
                else:
                    xml = minidom.parseString(output)
                    props = xml.getElementsByTagName("style:table-properties")[0]
                    columns = xml.getElementsByTagName("style:table-column-properties")
                    self.assertEqual(props.getAttribute("style:width"), "12cm")
                    self.assertEqual(columns[1].getAttribute("style:column-width"), "3cm")
                    self.assertTrue(columns[0].hasAttribute("style:column-width"))
                    self.assertEqual(columns[3].getAttribute("style:use-optimal-column-width"), "true")
                    self.assertIn('table:number-columns-spanned="2"', output)

    def test_cell_align_off_leaves_the_width_attribute_as_text(self):
        for writer in ("html", "typst", "docx", "odt"):
            with self.subTest(writer=writer):
                done, output = self.build(self.MIXED, writer, "cell-align: off, odt: {engine: pandoc}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("col2.width", output)
                for changed in ('width: 12cm', 'w:w="6803"', 'style:width="12cm"', 'pdfmd-table-width:'):
                    self.assertNotIn(changed, output)

    HEIGHTS = ("| Name | Left | Right |\n|:---|:---:|---:|\n"
               "| &T& Tall | &R,m& Joined | << |\n| &bottom& Lower | stays | Z |\n\n"
               "{height=1cm row2.height=2cm col3.valign=m}\n\nTable: Minimum rows {#tbl:height}\n")

    def test_minimum_heights_and_vertical_alignment_in_three_writers(self):
        for writer in ("typst", "docx", "odt"):
            with self.subTest(writer=writer):
                done, output = self.build(self.HEIGHTS, writer, "odt: {engine: pandoc}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Minimum rows", output)
                self.assertNotIn("pdfmd-table-height:", output)
                self.assertNotIn("pdfmd-cell-valign:", output)
                if writer == "typst":
                    self.assertIn("tbl:height", output)
                    self.assertIn("(1cm, 2cm, 1cm)", output)
                    self.assertIn("box(height: minimums.at(row))", output)
                    for alignment in ("top", "horizon", "bottom"):
                        self.assertIn(f"+ {alignment}", output)
                    if PANDOC_VERSION >= (3, 1, 13):
                        self.assertIn("colspan: 2", output)
                elif writer == "docx":
                    xml = minidom.parseString(output)
                    heights = xml.getElementsByTagName("w:trHeight")
                    self.assertEqual([h.getAttribute("w:val") for h in heights], ["567", "1134", "567"])
                    self.assertEqual({h.getAttribute("w:hRule") for h in heights}, {"atLeast"})
                    merged = xml.getElementsByTagName("w:gridSpan")[0].parentNode
                    self.assertEqual(merged.getElementsByTagName("w:vAlign")[0].getAttribute("w:val"), "center")
                    self.assertEqual({v.getAttribute("w:val") for v in xml.getElementsByTagName("w:vAlign")},
                                     {"top", "center", "bottom"})
                else:
                    xml = minidom.parseString(output)
                    rows = xml.getElementsByTagName("style:table-row-properties")
                    self.assertEqual({r.getAttribute("style:min-row-height") for r in rows}, {"1cm", "2cm"})
                    self.assertFalse(any(r.hasAttribute("style:row-height") for r in rows))
                    cells = xml.getElementsByTagName("style:table-cell-properties")
                    self.assertEqual({c.getAttribute("style:vertical-align") for c in cells
                                      if c.hasAttribute("style:vertical-align")}, {"top", "middle", "bottom"})
                    self.assertIn('table:number-columns-spanned="2"', output)

    def test_cell_align_off_disables_vertical_alignment_and_minimum_heights(self):
        for writer in ("typst", "docx", "odt"):
            with self.subTest(writer=writer):
                done, output = self.build(self.HEIGHTS, writer, "cell-align: off, odt: {engine: pandoc}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("row2.height", output)
                for native in ("minimums.at(row)", 'w:hRule="atLeast"', "style:min-row-height"):
                    self.assertNotIn(native, output)

    @unittest.skipUnless(TABULARRAY, "needs LaTeX's tabularray")
    def test_latex_gets_widths_heights_and_the_tiers(self):
        done, tex = self.build(SIZED)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("colspec={@{}Q[l,wd=3cm]X[1,l]Q[r,wd=0.1500\\linewidth]@{}}", tex)
        self.assertIn("width=\\linewidth", tex)
        self.assertIn("row{2}={ht=1.8cm}", tex)
        self.assertIn("cell{2}{2}={}{halign=l,valign=m}", tex)          # the column's alignment words, the table's valign
        self.assertIn(longtblr_start("Sized", "tbl:sized"), tex)
        self.assertNotIn("<pt", tex)
        self.assertNotIn("{widths=", tex)

    def test_a_tagged_table_keeps_the_natural_width_it_had_with_unequal_dashes(self):
        near = AttributeLine.NEAR
        done, plain = self.build(near)
        done, tagged = self.build(near + "\n{height=1cm col3.align=r col5.align=c width=auto}\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("real{", plain)
        self.assertNotIn("real{", tagged)
        self.assertNotIn("X[", tagged)

    def test_the_width_filter_survives_tables_with_nothing_in_the_first_header_cell(self):
        for body in ("|  | b |\n|--|--|\n| 1 | 2 |\n", "| a | b |\n|--|--|\n| 1 | 2 |\n", "+--+--+\n| a| b|\n+--+--+\n"):
            done, tex = self.build(body)
            self.assertEqual(done.returncode, 0, body + done.stdout + done.stderr)
            self.assertIn("longtable", tex)

    @unittest.skipUnless(TABULARRAY, "needs LaTeX's tabularray")
    def test_a_table_width_alone_and_a_height_alone(self):
        done, tex = self.build("| a | b |\n|--|--|\n| 1 | 2 |\n\n{width=80% height=1cm}\n")
        self.assertIn("width=0.8000\\linewidth", tex)
        self.assertIn("row{1}={ht=1cm}", tex)
        self.assertIn("row{2}={ht=1cm}", tex)

    @unittest.skipUnless(TABULARRAY, "needs LaTeX's tabularray")
    def test_rebuilt_tables_use_native_row_styles(self):
        for style, marker in (("zebra", "row{2}={bg=lightgray}"), ("rules", "\nhlines,")):
            with self.subTest(style=style):
                done, tex = self.build(self.HEIGHTS, options=f"table-style: {style}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(marker, tex)
                self.assertIn("row{2}={ht=2cm}", tex)

    def test_html_gets_percent_widths_vertical_align_and_heights(self):
        done, html = self.build("| a | b | c |\n|:--|:--|--:|\n| 1 | 2 | 3 |\n| 4 | 5 | 6 |\n\n{widths=\"20% 60% *\" row2.height=1cm valign=bottom}\n", "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('<col style="width: 20%" />', html)
        self.assertIn('<col style="width: 60%" />', html)
        self.assertIn("vertical-align: bottom;", html)
        self.assertIn("height: 1cm;", html)
        self.assertNotIn("<pt", html)

    def test_markdown_gets_the_attribute_line_back_and_it_reads_again(self):
        done, md = self.build("| a | b |\n|:--|:--|\n| 1 | 2 |\n\n{widths=\"2cm *\" row2.height=1cm col2.align=r valign=m}\n", "commonmark_x")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        line = [text for text in md.splitlines() if text.startswith("{")][0]
        self.assertEqual(line, "{col1.width=2cm col2.width=* row2.height=1cm col2.align=r valign=m}")
        again = normalise(md)
        self.assertEqual(again.notes, [])
        self.assertIn("<pt", again.text)

    @unittest.skipUnless(TABULARRAY, "needs LaTeX's tabularray")
    def test_the_options_are_the_lowest_tier(self):
        done, tex = self.build("| a | b |\n|:--|--|\n| x | y |\n", options="table-valign: middle, table-align: right")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("cell{2}{1}={}{valign=m}", tex)                    # the separator row's `:--` beats the option
        self.assertIn("cell{2}{2}={}{halign=r,valign=m}", tex)
        done, tex = self.build("| a | b |\n|:--|--|\n| x | y |\n\n{valign=top align=c}\n", options="table-valign: middle, table-align: right")
        self.assertIn("cell{2}{1}={}{valign=h}", tex)                    # the table's own words beat the option
        self.assertIn("cell{2}{2}={}{halign=c,valign=h}", tex)

    def test_a_word_that_is_not_a_choice_stops_the_build(self):
        for option in ("table-align: sideways", "table-valign: up"):
            done, _ = self.build("| a |\n|--|\n| x |\n", options=option)
            self.assertNotEqual(done.returncode, 0, option)
            self.assertIn(option.split(":")[0], done.stdout + done.stderr)

    def test_an_attribute_line_problem_is_a_warning_and_the_build_goes_on(self):
        done, _ = self.build("| a | b |\n|--|--|\n| 1 | 2 |\n\n{col9.width=2cm}\n", "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("WARN  cell-tags", done.stdout)
        self.assertIn("col9.width", done.stdout)


class TagCompatibility(unittest.TestCase):
    PIPE = "| Name | Score | Extra |\n|---|---|---|\n| &c& Joined | << | Last |\n"
    GRID = ("+-----------+-------+\n| Name      | Score |\n+===========+=======+\n"
            "| &c& Token | 2     |\n+-----------+-------+\n\n{width=3cm}\n")

    setUp = Sizes.setUp
    build = Sizes.build

    def probe(self):
        (self.root / "d.lua").write_text(r"""
function Pandoc(doc)
  local blocks = doc.blocks:walk({
    Table = function(tbl)
      local cell = tbl.bodies[1].body[1].cells[1]
      local info = string.format("%% table seen with colspan %d and %s", cell.col_span, cell.alignment)
      return {pandoc.RawBlock("latex", info), tbl}
    end,
  })
  local keep = doc.meta.tablekeep
  if keep then blocks:insert(1, pandoc.RawBlock("latex", "% tablekeep " .. pandoc.utils.stringify(keep))) end
  return pandoc.Pandoc(blocks, doc.meta)
end
""", encoding="utf-8")

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_pipe_table_tags_remain_visible_to_project_filters(self):
        self.probe()
        done, tex = self.build(self.PIPE)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("% table seen with colspan 2 and AlignCenter", tex)
        self.assertIn(r"\begin{longtable}", tex)

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and tabularray")
    def test_a_rebuilt_table_bypasses_the_table_handler_used_by_labtabular(self):
        (self.root / "d.lua").write_text(r"""
function Table(tbl)
  return pandoc.RawBlock("latex", "\\begin{labtabular}{}{}\n\\end{labtabular}")
end
""", encoding="utf-8")
        done, tex = self.build(self.PIPE + "\n" + self.PIPE + "\n{height=1cm}\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(tex.count(r"\begin{labtabular}"), 1)
        self.assertEqual(tex.count(r"\begin{longtblr}"), 1)

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and tabularray")
    def test_table_keep_forwards_metadata_even_when_the_table_is_raw_latex(self):
        self.probe()
        done, tex = self.build(self.PIPE + "\n{height=1cm}\n", "tex", "", "--table-keep", "3")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("% tablekeep 3", tex)
        self.assertIn(r"\begin{longtblr}", tex)
        self.assertNotIn("% table seen", tex)

    @unittest.skipUnless(shutil.which("pandoc") and TABULARRAY, "needs Pandoc and tabularray")
    def test_beamer_export_uses_longtblr_inside_the_frame(self):
        text = "## Slide\n\n" + self.PIPE + "\n{height=1cm}\n"
        done, tex = self.build(text, "beamer")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        frame = tex.split(r"\begin{frame}", 1)[1].split(r"\end{frame}", 1)[0]
        self.assertIn(r"\begin{longtblr}", frame)
        self.assertIn("row{2}={ht=1cm}", frame)
        self.assertIn("cell{2}{1}={c=2}{halign=c}", frame)

    def test_native_prepass_leaves_tags_and_attribute_line_as_text(self):
        source, _ = pdfmd.normalise_gfm(self.PIPE + "\n{width=3cm}\n", "inkmd")
        self.assertIn("&c& Joined | <<", source.text)
        self.assertIn("{width=3cm}", source.text)
        self.assertNotIn("<pc", source.text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_grid_table_does_not_read_pipe_table_tags_or_attributes(self):
        done, html = self.build(self.GRID, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("<table", html)
        self.assertIn("&amp;c&amp; Token", html)
        self.assertIn("{width=3cm}", html)
        self.assertNotIn("width: 3cm", html)


if __name__ == "__main__":
    unittest.main()
