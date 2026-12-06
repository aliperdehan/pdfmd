"""Source preparation for Markdown pipe tables."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
PROSE = "A cell with enough ordinary words to make Pandoc use the width of each separator cell."
SPELLINGS = (
    ("|–––|———|", "|------|---------|"),
    ("|−‒‐‑|------|", "|----|------|"),
    ("|====|======|", "|----|------|"),
    ("|---+-----|", "|---|-----|"),
    ("+:--+--:+", "|:--|--:|"),
    ("---+-----", "---|-----"),
    ("|: - :|---|", "|:-:|---|"),
)


class Source(unittest.TestCase):
    def test_header_repair_preserves_a_quoted_fence_across_literal_quote_markers(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import repair_pipe_tables

        for prefix in ("> ", "> > "):
            for fence in ("~~~", "```"):
                with self.subTest(prefix=prefix, fence=fence):
                    quoted = "".join(prefix + line + "\n" for line in
                                     (fence, ">>", "| A | B |", "|---|---|", "| a | b | PUBLIC |", fence))
                    source = quoted + "\n| C | D |\n|---|---|\n| a | b | EXTRA |\n"
                    for reader in ("gfm", "markdown"):
                        fixed, _ = repair_pipe_tables(source, "header", reader=reader)
                        self.assertTrue(fixed.startswith(quoted), fixed)
                        self.assertNotIn("EXTRA", fixed)

    def test_invalid_defaults_columns_and_deep_inheritance(self):
        sys.path.insert(0, str(ROOT))
        self.addCleanup(sys.path.pop, 0)
        import pdfmd  # noqa: F401 - bind the YAML loader used by defaults
        from pdfmd_tables.prepass import pandoc_column_limit

        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            defaults = root / "first.yaml"
            args = ["--defaults", str(defaults)]
            for value in (".inf", "-.inf", ".nan", "40.5", "true", "[]", "0", "-1"):
                with self.subTest(value=value):
                    defaults.write_text(f"columns: {value}\n", encoding="utf-8")
                    self.assertEqual(pandoc_column_limit(args, root), 72)
            for index in range(sys.getrecursionlimit()):
                defaults = root / f"{index}.yaml"
                defaults.write_text(f"defaults: {index + 1}.yaml\n", encoding="utf-8")
            (root / f"{sys.getrecursionlimit()}.yaml").write_text("columns: 91\n", encoding="utf-8")
            self.assertEqual(pandoc_column_limit(["-d", "0.yaml"], root), 91)
            self.assertEqual(pandoc_column_limit([*args, "--columns=40"], root), 40)

    def test_rewrites_only_the_separator_and_reports_its_line(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import normalise_separators

        for spelling, canonical in SPELLINGS:
            text = f"# Title\r\n\r\n| A | B |\r\n{spelling}\r\n| 1 | 2 |\r\n"
            with self.subTest(spelling=spelling):
                fixed, lines = normalise_separators(text)
                self.assertEqual(fixed, text.replace(spelling, canonical))
                self.assertEqual(lines, [4])

    def test_fix_tables_preserves_separator_shaped_body_cells(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / "doc.md"
            text = "| A | B |\n|---|---|\n| a | b |\n| — | − |\n"
            text += "\n| C | D |\n|—|−|\n| c | d |\n"
            source.write_text(text, encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"),
                                   "--fix-tables", "doc.md", "--from", "markdown"],
                                  cwd=root, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(source.read_text(encoding="utf-8"), text.replace("|—|−|", "|---|-|"))

    def test_fix_tables_preserves_quote_prefixes_and_repairs_inside_them(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / "doc.md"
            quoted = "> | A | B |\r\n>|---|---|\r\n> | a | b |\r\n"
            broken = ">> | C | D |\r\n> > |---|---|\r\n>>| c | d | e |\r\n"
            literal = "> ```\r\n> A | B\r\n> C | D\r\n> ```\r\n"
            text = quoted + "\r\n" + broken + "\r\n" + literal
            source.write_bytes(text.encode("utf-8"))
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--fix-tables", "doc.md",
                                   "--from", "markdown", "--table-repair", "widest"],
                                  cwd=root, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            repaired = ">> | C | D |  |\r\n> > |---|---|---|\r\n>>| c | d | e |\r\n"
            self.assertEqual(source.read_bytes(), (quoted + "\r\n" + repaired + "\r\n" + literal).encode("utf-8"))

    def test_fix_tables_preserves_headings_in_list_continuations(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / "doc.md"
            for item, indent, quote in (("100.", "     ", ""), ("10.", "    ", ""),
                                        ("10.", "    ", "> ")):
                for heading in ("## A | B", "######\tA | B | C"):
                    with self.subTest(item=item, quote=quote, heading=heading):
                        text = "\n".join(
                            quote + line if line else quote.rstrip()
                            for line in (f"{item} List", "", indent + "| A | B |",
                                         indent + "|---|---|", indent + "| a | b |",
                                         indent + heading, "", "")
                        )
                        source.write_text(text, encoding="utf-8")
                        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"),
                                               "--fix-tables", "doc.md", "--from", "gfm",
                                               "--table-repair", "widest"],
                                              cwd=root, capture_output=True, encoding="utf-8")
                        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                        self.assertEqual(source.read_text(encoding="utf-8"), text)

    def test_fix_tables_preserves_headings_in_a_quote_nested_in_a_list(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import repair_pipe_tables

        for marker in ("> ", "> > "):
            with self.subTest(marker=marker):
                text = f"10. Item\n\n    {marker}## A | B\n    {marker}C | D\n"
                self.assertEqual(repair_pipe_tables(text, "widest", reader="gfm"), (text, []))

    def test_skips_grid_tables_and_literal_blocks(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import normalise_separators

        table = "| A | B |\n|---+---|\n| 1 | 2 |\n"
        examples = (
            f"---\nraw: |\n{table}---\n", f"```{{=html}}\n{table}```\n",
            f"~~~\n{table}~~~\n", f"<!--\n{table}-->\n", f"<pre>\n{table}</pre>\n",
            f"$$\n{table}$$\n", f"\\[\n{table}\\]\n", f"::: {{.csv}}\n{table}:::\n",
            f"+-----+-----+\n{table}+-----+-----+\n", "\n".join("    " + row for row in table.splitlines()),
        )
        for text in examples:
            with self.subTest(text=text):
                self.assertEqual(normalise_separators(text), (text, []))

    def test_check_names_the_reader_problem_and_can_ignore_it(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "doc.md").write_text("| A | B | C |\n|---|---|\n| 1 | 2 | 3 |\n", encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--check", "--from", "gfm", "doc.md"]
            done = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8")
            self.assertIn("doc.md:2: warning:", done.stdout)
            self.assertIn("header 3 / separator 2", done.stdout)
            self.assertIn("[table-unparsed]", done.stdout)
            ignored = subprocess.run([*command, "--check-ignore", "table-unparsed"], cwd=root,
                                     capture_output=True, encoding="utf-8")
            self.assertEqual(ignored.returncode, 0, ignored.stderr)
            self.assertNotIn("[table-unparsed]", ignored.stdout)

    def test_inline_ignore_applies_to_unparsed_tables(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / "doc.md"
            command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--check", "--strict", "doc.md"]
            table = "| A | B |\n| 1 | 2 |\n"
            for directive, expected in (("table-unparsed", 0), ("heading-jump", 1)):
                with self.subTest(directive=directive):
                    source.write_text(f"<!-- pdfmd-check: ignore {directive} -->\n" + table, encoding="utf-8")
                    done = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8")
                    self.assertEqual(done.returncode, expected, done.stdout + done.stderr)
                    self.assertEqual("[table-unparsed]" in done.stdout, expected == 1)

    def test_fix_tables_previews_backs_up_and_preserves_line_endings(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / "doc.md"
            original = "A | B\r\n|:––:+--|\r\n| C | D | E |\r\n".encode("utf-8")
            source.write_bytes(original)
            env = {**os.environ, "PYTHONUTF8": "1"}  # the diff names the dashes: Windows writes cp1252 otherwise
            command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--fix-tables", "doc.md",
                       "--table-repair", "widest"]
            dry = subprocess.run([*command, "--dry-run"], cwd=root, capture_output=True, encoding="utf-8", env=env)
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertIn("--- before", dry.stdout)
            self.assertIn("+|:----:|--|---|", dry.stdout)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(list(root.iterdir()), [source])
            written = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8", env=env)
            self.assertEqual(written.returncode, 0, written.stdout + written.stderr)
            self.assertIn("BACKUP", written.stdout)
            self.assertEqual(source.read_bytes(), b"| A | B |  |\r\n|:----:|--|---|\r\n| C | D | E |\r\n")
            backups = list((root / ".backups").iterdir())
            self.assertEqual([path.read_bytes() for path in backups], [original])
            again = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8", env=env)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertNotIn("WROTE", again.stdout)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Writers(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def build(self, text, reader, writer, *extra):
        source, output = self.root / "doc.md", self.root / f"out.{writer}"
        source.write_text(text, encoding="utf-8")
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--from", reader,
                                 "--to", writer, "-o", str(output), "--no-stamp", *extra, str(source)],
                                cwd=self.root, env={**os.environ, "PDFMD_CONFIG": ""},
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(source.read_text(encoding="utf-8"), text)
        return result, output.read_text(encoding="utf-8")

    def proportions(self, output, writer):
        if writer == "latex":
            tables = re.findall(r"\\begin\{longtable\}.*?\\end\{longtable\}", output, re.S)
            return [re.findall(r"\\real\{([0-9.]+)\}", table) for table in tables]
        tables = re.findall(r"<table\b.*?</table>", output, re.S)
        return [re.findall(r'<col style="width: ([0-9.]+)%"', table) for table in tables]

    def test_spellings_have_the_proportions_of_the_canonical_separator(self):
        def document(separators):
            return "\n".join(f"| A | B |\n{line}\n| {PROSE} | {PROSE} |\n" for line in separators)

        spellings, canonical = zip(*SPELLINGS)
        for reader in ("gfm", "markdown"):
            for writer in ("latex", "html"):
                with self.subTest(reader=reader, writer=writer):
                    result, output = self.build(document(spellings), reader, writer)
                    _, expected = self.build(document(canonical), reader, writer)
                    for index in range(len(spellings)):
                        self.assertIn(f"line {2 + 4 * index}:", result.stdout + result.stderr)
                    widths = self.proportions(output, writer)
                    self.assertEqual(len(widths), len(spellings))
                    self.assertEqual(widths, self.proportions(expected, writer))

    def test_uses_the_reader_to_mask_a_raw_html_div(self):
        for reader in ("gfm", "markdown"):
            with self.subTest(reader=reader):
                text = ("<DiV class=\"fixture\">\n| Raw | Div |\n|–––|===|\n| a | b |\n</DiV>\n\n"
                        "| After | Div |\n|---+---|\n| c | d |\n")
                result, html = self.build(text, reader, "html", "--table-repair", "widest")
                notices = [line for line in result.stdout.splitlines() if "WARN  table-separator:" in line]
                self.assertEqual([int(re.search(r"line (\d+):", line)[1]) for line in notices],
                                 [8] if reader == "gfm" else [3, 8])
                self.assertEqual("|–––|===|" in html, reader == "gfm")
                self.assertEqual(len(self.proportions(html, "html")), 1 if reader == "gfm" else 2)

    def test_repairs_a_table_after_a_blank_inside_a_gfm_div(self):
        text = "<div>\n\n| A | B |\n|–––|===|\n| a | b |\n\n</div>\n"
        result, html = self.build(text, "gfm", "html")
        self.assertIn("WARN  table-separator: doc.md, line 4:", result.stdout)
        self.assertEqual(len(self.proportions(html, "html")), 1)

    def test_a_literal_fence_in_a_gfm_div_does_not_mask_the_next_table(self):
        for prefix in ("", "> > "):
            with self.subTest(prefix=prefix):
                lines = ("<div>", "~~~", "</div>", "", "| After | Div |", "|---|---|", "| a | b | extra |")
                text = "".join(prefix + line + "\n" for line in lines)
                native = subprocess.run(["pandoc", "-f", "gfm", "-t", "native"],
                                        input=text, capture_output=True, encoding="utf-8", check=True).stdout
                self.assertIn('RawBlock (Format "html")', native)
                self.assertIn("~~~", native)
                self.assertIn("Table", native)
                self.assertNotIn("CodeBlock", native)
                result, html = self.build(text, "gfm", "html", "--table-repair", "header")
                self.assertIn("WARN  table-repair: doc.md, line 7: cut the row from 3 cells to 2", result.stdout)
                self.assertEqual(len(self.proportions(html, "html")), 1)

    def test_named_gfm_html_blocks_protect_literal_fences(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import repair_pipe_tables

        names = """address article aside base basefont blockquote body caption center col colgroup
            dd details dialog dir div dl dt fieldset figcaption figure footer form frame frameset
            h1 h2 h3 h4 h5 h6 head header hr html iframe legend li link main menu menuitem nav noframes
            ol optgroup option p param search section summary table tbody td tfoot th thead title tr track ul"""
        raw_text = {"pre", "script", "style", "textarea"}
        for name in [*names.split(), *sorted(raw_text)]:
            with self.subTest(tag=name):
                # <search> cannot interrupt a paragraph in the oldest reader.
                lines = (["Prose.", ""] if name == "search" else ["Prose."])
                lines += [f"<{name.upper()}>"]
                if name in raw_text:
                    lines.append("")
                lines += ["~~~", f"</{name}>"]
                if name not in raw_text:
                    lines.append("")
                lines += ["| A | B |", "|---|---|", "| a | b | extra |"]
                text = "".join(f"> > {line}\r\n" if line else "> >\r\n" for line in lines)
                native = subprocess.run(["pandoc", "-f", "gfm", "-t", "native"], input=text, capture_output=True,
                                        encoding="utf-8", check=True, timeout=30).stdout
                self.assertRegex(native, r'RawBlock\s+\(Format "html"\)')
                self.assertIn("~~~", native)
                self.assertIn("Table", native)
                self.assertNotIn("CodeBlock", native)
                fixed, _ = repair_pipe_tables(text, "header", reader="gfm")
                self.assertIn("~~~", fixed)
                self.assertNotIn("extra", fixed)

    def test_search_at_the_start_of_a_fresh_quote_protects_the_literal_fence(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import repair_pipe_tables

        for prose, prefix, newline in (("Prose.", "> ", "\n"), ("- Prose.", "  > > ", "\r\n")):
            with self.subTest(prefix=prefix):
                lines = ("<search>", "~~~", "</search>", "", "| A | B |", "|---|---|", "| a | b | extra |")
                text = prose + newline + "".join(prefix + line + newline for line in lines)
                native = subprocess.run(["pandoc", "-f", "gfm", "-t", "native"], input=text,
                                        capture_output=True, encoding="utf-8", check=True, timeout=30).stdout
                self.assertRegex(native, r'RawBlock\s+\(Format "html"\)')
                self.assertIn("~~~", native)
                self.assertIn("Table", native)
                self.assertNotIn("CodeBlock", native)
                fixed, notices = repair_pipe_tables(text, "header", reader="gfm")
                self.assertEqual([notice[:2] for notice in notices], [(8, "table-mismatch")])
                self.assertEqual(fixed, text.replace("| a | b | extra |", "| a | b |"))

    def test_search_at_the_start_of_a_fresh_ordered_item_protects_the_literal_fence(self):
        text = ("Prose.\n1. <search>\n   ~~~\n   </search>\n\n"
                "   | A | B |\n   |---|---|\n   | a | b | extra |\n")
        native = subprocess.run(["pandoc", "-f", "gfm", "-t", "native"],
                                input=text, capture_output=True, encoding="utf-8", check=True, timeout=30).stdout
        self.assertIn("OrderedList", native)
        self.assertRegex(native, r'RawBlock\s+\(Format "html"\)')
        self.assertIn("~~~", native)
        self.assertIn("Table", native)
        self.assertNotIn("CodeBlock", native)
        result, html = self.build(text, "gfm", "html", "--table-repair", "header")
        self.assertIn("line 8: cut the row from 3 cells to 2", result.stdout)
        self.assertEqual(len(self.proportions(html, "html")), 1)

    def test_raw_div_at_the_start_of_a_nested_list_item_keeps_the_next_table_visible(self):
        for marker in ("- - ", "1. - "):
            with self.subTest(marker=marker):
                indent = " " * len(marker)
                text = marker + "<div>\n" + "\n".join(indent + line if line else "" for line in (
                    "~~~", "</div>", "", "| A | B |", "|---|---|", "| a | b | extra |", ""))
                result, html = self.build(text, "gfm", "html", "--table-repair", "header")
                self.assertIn("line 7: cut the row from 3 cells to 2", result.stdout)
                self.assertIn("~~~", html)
                self.assertEqual(len(self.proportions(html, "html")), 1)

    def test_list_padding_keeps_raw_div_spellings_inside_indented_code(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import normalise_separators

        for newline in ("\n", "\r\n"):
            for prefix in ("", "> > "):
                text = newline.join(prefix + line for line in (
                    "-     - <div>", "        ~~~", "        </div>", "",
                    "        | A | B |", "        |---|===|", "        | a | b |")) + newline
                for reader in ("markdown", "gfm"):
                    with self.subTest(newline=newline, prefix=prefix, reader=reader):
                        native = subprocess.run(["pandoc", "-f", reader, "-t", "native"], input=text,
                                                capture_output=True, encoding="utf-8", check=True).stdout
                        self.assertEqual(native.count("CodeBlock"), 1, native)
                        self.assertIn("|---|===|", native)
                        self.assertEqual(normalise_separators(text, reader=reader), (text, []))

    def test_raw_div_in_a_quote_opened_by_a_list_item_keeps_the_table_visible(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_tables.prepass import repair_pipe_tables

        for newline in ("\n", "\r\n"):
            for quote in ("> ", "> > "):
                text = "- " + quote + "<div>" + newline + newline.join(
                    "  " + quote + line for line in
                    ("~~~", "</div>", "", "| A | B |", "|---|---|", "| a | b | extra |")) + newline
                with self.subTest(newline=newline, quote=quote):
                    native = subprocess.run(["pandoc", "-f", "gfm", "-t", "native"], input=text,
                                            capture_output=True, encoding="utf-8", check=True).stdout
                    self.assertIn('RawBlock (Format "html")', native)
                    self.assertIn("Table", native)
                    fixed, notices = repair_pipe_tables(text, "header", reader="gfm")
                    self.assertEqual([notice[:2] for notice in notices], [(7, "table-mismatch")])
                    self.assertEqual(fixed.replace("\r\n", "\n").splitlines()[-1], "  " + quote + "| a | b |")

    def test_masks_a_nested_list_fence_with_blank_lines(self):
        literal = [spelling for spelling, _ in SPELLINGS]
        code = "\n\n".join(f"        | Raw | Code |\n        {spelling}" for spelling in literal)
        text = ("1.  Outer\n\n    -   Inner\n\n        ```\n" + code + "\n\n        ```\n\n"
                "| After | List |\n|: - :|———|\n| a | b |\n")
        outside_line = len(text.splitlines()) - 1
        for reader in ("gfm", "markdown"):
            with self.subTest(reader=reader):
                result, html = self.build(text, reader, "html", "--table-repair", "widest")
                notices = [line for line in result.stdout.splitlines() if "WARN  table-separator:" in line]
                self.assertEqual([int(re.search(r"line (\d+):", line)[1]) for line in notices], [outside_line])
                for spelling in literal:
                    self.assertIn(spelling, html)
                self.assertEqual(len(self.proportions(html, "html")), 1)

    def test_alignment_colons_do_not_change_chosen_widths_unless_counted(self):
        body = (f"| A | B |\n|:---:|---|\n| {PROSE} | {PROSE} |\n\n"
                f"| A | B |\n|:----:|------|\n| {PROSE} | {PROSE} |\n")
        for writer in ("latex", "html"):
            for mode, shares in (("ignore", [(50, 50), (40, 60)]), ("count", [(62, 37), (50, 50)])):
                with self.subTest(writer=writer, mode=mode):
                    options = f"column-widths: keep, table-colons: {mode}" if mode == "count" else "column-widths: keep"
                    _, output = self.build(f"---\npdfmd-options: {{{options}}}\n---\n\n{body}", "markdown", writer)
                    widths = self.proportions(output, writer)
                    if writer == "latex":
                        expected = [["0.5000", "0.5000"], ["0.4000", "0.6000"]] if mode == "ignore" else [
                            ["0.6250", "0.3750"], ["0.5000", "0.5000"]]
                    else:
                        expected = [[str(value) for value in columns] for columns in shares]
                    self.assertEqual(widths, expected)

    def test_invalid_defaults_columns_reaches_pandoc_without_a_traceback(self):
        (self.root / "doc.md").write_text("Ordinary prose.\n", encoding="utf-8")
        (self.root / "bad.yaml").write_text("columns: .inf\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--to", "html",
                               "--defaults", "bad.yaml", "doc.md"], cwd=self.root,
                              capture_output=True, encoding="utf-8")
        self.assertNotIn("Traceback (most recent call last)", done.stdout + done.stderr)

    def test_colon_normalisation_keeps_short_tables_at_natural_width(self):
        text = "| A | B |\n|:-:|" + "-" * 28 + "|\n| a | b |\n"
        for extra in ((), ("--columns=40",)):
            with self.subTest(extra=extra):
                _, html = self.build(text, "markdown", "html", *extra)
                self.assertEqual(self.proportions(html, "html"), [[]])
                self.assertIn('style="text-align: center;"', html)
        _, html = self.build(text, "markdown", "html", "--columns=30")
        self.assertEqual(self.proportions(html, "html"), [["3", "96"]])

    def test_caption_overrides_table_colons(self):
        first = f"| A | B |\n|:---:|---|\n| {PROSE} | {PROSE} |\n"
        second = first + "\n: Caption {table-colons=count}\n"
        _, output = self.build(first + "\n" + second, "markdown", "html")
        self.assertEqual(self.proportions(output, "html"), [[], ["62", "37"]])

    def test_build_warns_about_unparsed_table_shapes(self):
        text = ("a | b\nc | d\n\ncommand | other\n\n| A | B |\n|---+---|\n| x | y |\n\n"
                "+---+---+\n| a | b |\n+===+===+\n| x | y |\n+---+---+\n")
        result, _ = self.build(text, "gfm", "html")
        lines = [line for line in result.stdout.splitlines() if "WARN  table-unparsed" in line]
        self.assertEqual(len(lines), 3, lines)
        self.assertIn("line 1: looks like a table but was not read as one (no separator row)", lines[0])
        self.assertIn("line 7:", lines[1])
        self.assertIn("+ separator", lines[1])
        self.assertIn("line 10:", lines[2])
        self.assertIn("gfm does not read grid tables", lines[2])

    def test_repair_modes_pad_or_cut_as_requested(self):
        sample = "A | B\n|---|---|\n| short |\nwide | body | sentinel\n"
        for reader in ("gfm", "markdown"):
            with self.subTest(reader=reader):
                headline, html = self.build(sample, reader, "html", "--table-repair", "header")
                self.assertIn("padded", headline.stdout)
                self.assertIn("cut", headline.stdout)
                self.assertNotIn("sentinel", html)
                widest, html = self.build(sample, reader, "html", "--table-repair", "widest")
                self.assertIn("padded", widest.stdout)
                self.assertNotIn("cut from", widest.stdout)
                self.assertIn("sentinel", html)
                self.assertEqual(html.count("<th"), 4)  # thead and three cells
                _, original = self.build(sample, reader, "html")
                _, pandoc = self.build(sample, reader, "html", "--table-repair", "pandoc")
                self.assertEqual(original, pandoc)

    def test_repaired_table_renders_inside_the_blockquote(self):
        text = "> | A | B |\n> | 1 | 2 |\n\nOutside.\n"
        for reader in ("gfm", "markdown"):
            with self.subTest(reader=reader):
                _, html = self.build(text, reader, "html", "--table-repair", "widest")
                self.assertRegex(html, r"(?s)<blockquote>\s*<table>.*?</table>\s*</blockquote>")
                self.assertIn("<p>Outside.</p>", html)

    def test_repair_synthesises_the_missing_row(self):
        text = "A | B\nx | y\n\n|---|---|\n| c | d |\n"
        result, html = self.build(text, "gfm", "html", "--table-repair", "widest")
        self.assertEqual(html.count("<table>"), 2)
        self.assertIn("inserted a separator", result.stdout)
        self.assertIn("inserted an empty header", result.stdout)

    def test_repair_keeps_proportions_for_all_separator_spellings(self):
        def document(separators, repaired):
            header = "| A | B | |" if repaired else "| A | B |"
            return "\n".join(f"{header}\n{line}\n| {PROSE} | {PROSE} | marker |\n" for line in separators)

        spellings, canonical = zip(*SPELLINGS)
        padded = [line.rstrip("|") + "|---|" for line in canonical]
        for reader in ("gfm", "markdown"):
            for writer in ("latex", "html"):
                with self.subTest(reader=reader, writer=writer):
                    result, output = self.build(document(spellings, False), reader, writer, "--table-repair", "widest")
                    _, expected = self.build(document(padded, True), reader, writer)
                    self.assertEqual(output.count("marker"), len(spellings))
                    self.assertEqual(result.stdout.count("padded the separator"), len(spellings))
                    self.assertEqual(self.proportions(output, writer), self.proportions(expected, writer))
