"""The reader pdfmd picks for a Markdown file: the `reader:` option and the notice when gfm would print Pandoc syntax (v3.26.13)."""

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
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
from pandoc_support import needs_pandoc  # noqa: E402


class ReaderNeeds(unittest.TestCase):
    def test_markdown_reader_alias_matches_a_complete_reader_specification(self):
        parser = pdfmd.build_parser()
        for spec, expected in (
            ("md", "markdown"), ("MD+smart-fenced_code_blocks", "markdown+smart-fenced_code_blocks"),
            ("md-reader.lua", "md-reader.lua"), ("MD-reader.lua+smart", "MD-reader.lua+smart"),
            ("md+reader.lua", "md+reader.lua"), ("md-reader with spaces.lua", "md-reader with spaces.lua"),
            ("adoc", "adoc"),
        ):
            with self.subTest(spec=spec):
                self.assertEqual(parser.parse_args(["--from", spec]).from_format, expected)

    """What a file with no front matter uses that gfm does not read (v3.32.5): an extension gfm takes, or Pandoc's own reader."""

    def needs(self, text):
        return dict(pdfmd.reader_needs(text))

    def test_what_gfm_takes_as_an_extension(self):
        found = self.needs("# T\n\nH~2~O, x^2^.\n\n## S {#sec}\n\nTerm\n: definition\n\n::: note\nText\n:::\n")
        self.assertEqual(found, {"subscripts (H~2~O)": "subscript", "superscripts (x^2^)": "superscript",
                                 "{#id .class} attributes": "attributes+bracketed_spans", "fenced divs (:::)": "fenced_divs",
                                 "definition lists": "definition_lists"})

    def test_what_only_pandocs_own_reader_reads(self):
        for text, name in (("A note^[inline].\n", "inline footnotes (^[...])"),
                           ("\\begin{equation} a \\end{equation}\n", "raw LaTeX (\\begin{...}, \\newcommand{...}, \\ce{...})"),
                           ("Text \\textbf{bold} and \\ref{x}\n", "raw LaTeX (\\begin{...}, \\newcommand{...}, \\ce{...})"),
                           ("+---+---+\n| a | b |\n+===+===+\n", "grid tables"),
                           ("  A    B\n ---- ----\n  1    2\n", "simple tables"),
                           ("(@) First\n(@) Second\n", "example lists ((@))")):
            with self.subTest(text=text):
                self.assertIsNone(self.needs(text).get(name, "missing"), text)

    def test_code_math_and_comments_are_not_syntax_the_document_uses(self):
        text = ("# T\n\n~~struck~~ and `H~2~O` and `\\begin{a}` and a | table |\n\n```\nx^2^ \\begin{a} ^[n]\n```\n\n"
                "Math $\\frac{a}{b}$ and $$\\ce{H2O}$$ and a price of $5 or $10.\n\n<!-- \\newcommand{x}{y} H~2~O -->\n")
        self.assertEqual(pdfmd.reader_needs(text), [])

    def test_a_fence_that_opens_with_attributes_is_looked_at(self):
        self.assertEqual(self.needs("```{.smiles caption=\"x\"}\nCCO\n```\n"),
                         {"fenced code attributes ({.class key=value})": "attributes"})

    def test_a_fence_of_raw_content_needs_the_extension(self):
        raw = {"raw blocks (```{=latex})": "raw_attribute"}
        for text in ("```{=latex}\n\\clearpage\n```\n", "``` {=html}\n<b>x</b>\n```\n", "~~~~{=typst}\n#x\n~~~~\n",
                     "Text\n```{=latex}\nx\n```\n", "> ```{=latex}\n> x\n> ```\n", "1. item\n\n   ```{=latex}\n   x\n   ```\n",
                     "- ```{=latex}\n  x\n  ```\n", "```\ncode\n```\n\n```{=latex}\nx\n```\n", "```{=latex}\r\nx\r\n```\r\n"):
            with self.subTest(text=text):
                self.assertEqual({key: value for key, value in self.needs(text).items() if key in raw}, raw)
        for text in ("````\n```{=latex}\nx\n```\n````\n", "~~~ markdown\n```{=latex}\nx\n```\n~~~\n",
                     "    ```{=latex}\n    x\n    ```\n", "Write `{=latex}` after the fence.\n", "```latex\n\\clearpage\n```\n",
                     "> ````\n> ```{=latex}\n> ````\n", "```{.latex}\nx\n```\n"):
            with self.subTest(text=text):
                self.assertFalse(raw.keys() & self.needs(text).keys())

    def test_line_blocks_are_not_tables(self):
        found = {"line blocks (| line)": None}
        for text in ("| The first line\n| the second\n", "Text.\n\n| a\n|\n|     indented\n| b\n\nMore.\n",
                     "| a long line\n  that goes on\n| b\n", "> | a\n> | b\n", "- item\n\n  | a\n  | b\n", "- | a\n  | b\n",
                     "# T\n| a\n| b\n", "| a\r\n| b\r\n", "| `code | bar`\n| $|x|$ and \\| more\n"):
            with self.subTest(text=text):
                self.assertEqual(self.needs(text), found)
        for text in ("| a | b |\n|---|---|\n| 1 | 2 |\n", "a | b\n--|--\n1 | 2\n", "| a | b\n| --- | ---\n| 1 | 2\n",
                     "| a\n| ---\n| 1\n", "| a\n|---\n| 1\n", "a |\n--|\n1 |\n", "| a | b |\n| 1 | 2 |\n", "| a |\n| b |\n",
                     "|a\n|b\n", "| one line alone\n", "ls\n| grep x\n| wc\n", "    | a\n    | b\n", "```\n| a\n| b\n```\n",
                     "<!--\n\n| a\n| b\n\n-->\n", "> ```\n> | a\n> | b\n> ```\n", "|\n|\n", "| a\n| b\nand text\n",
                     "| a\n|-----+----|\n| b\n"):
            with self.subTest(text=text):
                self.assertEqual(self.needs(text), {})

    def test_bars_inside_any_fence_are_no_line_block(self):
        inside = "root\n\n| a\n| b\n\n"
        quoted = "".join(f"> {line}".rstrip() + "\n" for line in inside.splitlines())
        listed = "".join(f"  {line}".rstrip() + "\n" for line in inside.splitlines())
        for name, text in (("quote", f"> ```\n{quoted}> ```\n"), ("quote, tildes", f"> ~~~ text\n{quoted}> ~~~\n"),
                           ("list marker", f"- ```\n{listed}  ```\n"), ("number", "1. ~~~\n" + listed.replace("  ", "   ") + "   ~~~\n"),
                           ("closed by four", f"```\n{inside}````\n"), ("tildes closed by five", f"~~~\n{inside}~~~~~\n"),
                           ("three inside four", f"````\n```\n{inside}````\n"), ("never closed", f"```\n{inside}"),
                           ("other fence inside", f"```\n~~~\n{inside}```\n"),
                           ("quote in a list", "- > ```\n" + "".join("  " + line + "\n" for line in quoted.splitlines()) + "  > ```\n"),
                           ("list in a quote", "> - ```\n" + "".join(f"> {line}".rstrip() + "\n" for line in listed.splitlines()) + ">   ```\n"),
                           ("nested lists", "- a\n  - ```\n" + "".join(f"  {line}".rstrip() + "\n" for line in listed.splitlines()) + "    ```\n")):
            for end in ("", "\ntext\n- y\n"):
                with self.subTest(name, end=end):
                    self.assertEqual(self.needs(text + end), {})
            if name != "never closed":
                with self.subTest(name + ", and a line block after it"):
                    self.assertEqual(self.needs(text + "\nText.\n\n| a\n| b\n"), {"line blocks (| line)": None})

    def test_an_end_that_looks_like_indented_code_still_ends_a_comment(self):
        for text in ("<!-- \\ce{H} old\n\n    foo -->\n\ntext\n- y\n", "$$\n\\ce{H}\n\n    x $$\n\ntext\n",
                     "<!--\n\n    \\ce{H}\n\n-->\n\ntext\n", "<!-- \\ce{H}\n\n\tfoo -->\n\n    ^[x]\n"):
            with self.subTest(text=text):
                self.assertEqual(self.needs(text), {})
        self.assertIn(None, self.needs("<!-- a\n\n    b -->\n\n\\ce{H}\n\n    code\n").values())
        self.assertIn(None, self.needs("`a`    \\ce{H}\n\n    code\n").values())

    def test_a_long_line_of_dashes_is_read_in_linear_time(self):
        from pdfmd_reader import blocks
        from time import process_time

        start = process_time()
        self.assertEqual(blocks.scan("| a\n| " + "-" * 40_000 + "x\n").line_blocks, 1)
        self.assertLess(process_time() - start, 5)

    def test_indented_code_does_not_switch_the_reader(self):
        for text in ("Text.\n\n    \\ce{H2O} ^[n]\n", "Text.\n\n\t\\ce{H2O}\n\n\tmore^[n]\n\nEnd.\n", "# T\n    \\ce{x}\n",
                     "> Text.\n>\n>     \\ce{x}\n", "- item\n\n      \\ce{x}\n", "- item\n\nText.\n\n    \\ce{x}\n",
                     "    \\ce{x}\n", "Text.\r\n\r\n    \\ce{x}\r\n"):
            with self.subTest(text=text):
                self.assertEqual(self.needs(text), {})
        for text in ("Text\n    \\ce{x}\n", "- item\n\n    \\ce{x}\n", "- item\n\n\t\\ce{x}\n", "10. item\n\n    \\ce{x}\n",
                     "100. item\n\n    \\ce{x}\n", "a. item\n\n    \\ce{x}\n", "(@) item\n\n    \\ce{x}\n",
                     "Term\n:   text\n\n    \\ce{x}\n", "[^1]: note\n\n    \\ce{x}\n\n    \\ce{y}\n", "!!! note\n    \\ce{x}\n",
                     "    code\n\nText \\ce{x}.\n", "Text.\n\n   \\ce{x}\n"):
            with self.subTest(text=text):
                self.assertIn(None, self.needs(text).values())

    def test_lettered_lists_need_two_items_in_a_row(self):
        self.assertEqual(self.needs("a. one\nb. two\n"), {"lettered or Roman-numeral lists": "fancy_lists"})
        self.assertEqual(self.needs("(i) one\n(ii) two\n"), {"lettered or Roman-numeral lists": "fancy_lists"})
        self.assertEqual(self.needs("I. Introduction\n\nSome text.\n"), {})
        self.assertEqual(self.needs("A. one\n\nlater text\n\nc. unrelated\n"), {})


@needs_pandoc(3, 1, 3)
class CommandLine(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-reader-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": str(self.directory / "config"),
                    "APPDATA": str(self.directory / "config")}

    def run_pdfmd(self, *arguments):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=self.env)

    def write(self, name, text):
        (self.directory / name).write_text(text, encoding="utf-8")

    def test_a_custom_reader_named_like_the_markdown_alias(self):
        self.write("a.md", "Ordinary source.\n")
        self.write("md-reader.lua", 'Extensions = {smart = true}\n'
                   'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("Custom output")})}) end\n')
        for reader in ("md-reader.lua", "md-reader.lua+smart"):
            with self.subTest(reader=reader):
                done = self.run_pdfmd("a.md", "--from", reader, "--to", "html", "--strict", "--no-backup", "--no-stamp")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Custom output", (self.directory / "a.html").read_text(encoding="utf-8"))

    def test_what_gfm_can_take_is_added_to_it_and_nothing_is_said_but_in_verbose(self):
        self.write("a.md", "# Water\n\nH~2~O\n")
        self.write("b.md", "# Plain\n\nNothing special.\n")
        done = self.run_pdfmd("a.md", "-t", "html")
        self.assertNotIn("NOTE", done.stdout)
        self.assertIn("<sub>2</sub>", (self.directory / "a.html").read_text(encoding="utf-8"))
        said = self.run_pdfmd("a.md", "-t", "html", "-v").stdout
        self.assertIn("reading as gfm+subscript+smart+implicit_figures (it uses subscripts (H~2~O))", said)
        self.assertIn("reading as gfm+smart+implicit_figures\n", self.run_pdfmd("b.md", "-t", "html", "-v").stdout)

    def test_a_raw_block_is_raw_and_not_a_listing(self):
        self.write("a.md", "# Raw\n\n```{=html}\n<b>as written</b>\n```\n\n````\n```{=html}\n<i>shown</i>\n```\n````\n")
        self.run_pdfmd("a.md", "-t", "html")
        text = (self.directory / "a.html").read_text(encoding="utf-8")
        self.assertIn("<b>as written</b>", text)
        self.assertIn("&lt;i&gt;shown&lt;/i&gt;", text)

    def test_a_line_block_keeps_its_lines(self):
        self.write("a.md", "# Verse\n\n| The first line\n|    the second\n")
        self.run_pdfmd("a.md", "-t", "html")
        text = (self.directory / "a.html").read_text(encoding="utf-8")
        self.assertIn('class="line-block"', text)
        self.assertNotIn("| The first", text)

    def test_what_gfm_cannot_read_switches_the_reader(self):
        self.write("a.md", "# Note\n\nText with a note^[the inline note].\n")
        said = self.run_pdfmd("a.md", "-t", "html", "-v").stdout
        self.assertIn("it uses inline footnotes (^[...]), which gfm cannot read; keeping the default markdown reader", said)
        self.assertIn("the inline note", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.assertIn("footnote", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.write("b.md", "# Raw\n\n\\textbf{bold} here and ```` ``` ```` no.\n")
        self.assertIn("raw LaTeX", self.run_pdfmd("b.md", "-t", "html", "-v").stdout)

    def test_verbose_reader_reports_the_effective_extension_override(self):
        (self.directory / ".pdfmd").mkdir()
        self.write(".pdfmd/config.yaml", "options: {flavour-overrides: {gfm-extensions: [-subscript]}}\n")
        self.write("a.md", "H~2~O.\n")
        done = self.run_pdfmd("a.md", "-t", "html", "--verbose")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("reading as gfm-subscript (it uses subscripts", done.stdout)
        self.assertIn(" -f gfm-subscript ", done.stderr)
        self.assertIn("H~2~O", (self.directory / "a.html").read_text(encoding="utf-8"))

    def test_the_same_syntax_in_a_code_block_changes_nothing(self):
        self.write("a.md", "# Example\n\n```\nH~2~O ^[note] \\begin{x}\n```\n")
        said = self.run_pdfmd("a.md", "-t", "html", "-v").stdout
        self.assertIn("reading as gfm+smart+implicit_figures\n", said)

    def test_the_reader_option_picks_the_dialect_for_one_document_or_a_folder(self):
        self.write("a.md", "---\ntitle: T\npdfmd-options:\n  reader: gfm\n---\n\nH~2~O\n")
        self.assertEqual(self.run_pdfmd("a.md", "-t", "html").returncode, 0)
        self.assertNotIn("<sub>", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.write("b.md", "# Water\n\nH~2~O\n")
        self.write("metadata.yaml", "pdfmd-options:\n  reader: markdown\n")
        said = self.run_pdfmd("b.md", "-t", "html")
        self.assertNotIn("read as gfm", said.stdout)
        self.assertIn("<sub>", (self.directory / "b.html").read_text(encoding="utf-8"))


    def test_a_folder_lua_reader_uses_the_named_lua_trust_policy(self):
        (self.directory / ".pdfmd").mkdir()
        self.write("a.md", "Ordinary source.\n")
        self.write("Fixture.lua", 'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("Lua output")})}) end\n')
        permit = ("--allow-document-limits", "tool-paths")

        for option in ("flavour: Fixture.lua", "reader: Fixture.lua",
                       "flavour-overrides: {reader: ' Fixture.lua '}"):
            with self.subTest(option=option):
                self.write(".pdfmd/config.yaml", f"options: {{{option}}}\n")
                skipped = self.run_pdfmd("a.md", "--to", "html", "--strict", *permit)
                self.assertEqual(skipped.returncode, 1, skipped.stdout + skipped.stderr)
                self.assertIn("the Lua reader Fixture.lua is new here and was not run (--strict)", skipped.stderr)
                self.assertIn("Ordinary source.", (self.directory / "a.html").read_text(encoding="utf-8"))

        explicit = self.run_pdfmd("a.md", "--to", "html", "--strict", "--from", "Fixture.lua")
        self.assertEqual(explicit.returncode, 0, explicit.stdout + explicit.stderr)
        self.assertIn("Lua output", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.assertEqual(self.run_pdfmd("--trust-lua", "Fixture.lua").returncode, 0)
        trusted = self.run_pdfmd("a.md", "--to", "html", "--strict", *permit)
        self.assertEqual(trusted.returncode, 0, trusted.stdout + trusted.stderr)
        self.assertIn("Lua output", (self.directory / "a.html").read_text(encoding="utf-8"))

        self.write("Fixture.lua", 'Extensions = {smart = true}\n'
                   'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("Edited reader")})}) end\n')
        self.write(".pdfmd/config.yaml", "options: {flavour-overrides: {reader: Fixture.lua+smart}, single-newline: hard}\n")
        edited = self.run_pdfmd("a.md", "--to", "html", "--strict", *permit)
        self.assertEqual(edited.returncode, 1, edited.stdout + edited.stderr)
        self.assertIn("the Lua reader Fixture.lua has changed since it last ran here", edited.stderr)
        self.assertIn("Ordinary source.", (self.directory / "a.html").read_text(encoding="utf-8"))
        first = self.run_pdfmd("a.md", "--to", "plain", *permit)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("the Lua reader Fixture.lua has changed since it last ran here", first.stdout)
        self.assertIn("Edited reader", (self.directory / "a.txt").read_text(encoding="utf-8"))
        known = self.run_pdfmd("a.md", "--to", "plain", "--strict", *permit)
        self.assertEqual(known.returncode, 0, known.stdout + known.stderr)
        self.assertNotIn("the Lua reader Fixture.lua", known.stderr)

    def test_user_preset_reader_uses_its_config_folder(self):
        for folder in ("config", "plain", "shadow"):
            (self.directory / folder).mkdir(exist_ok=True)
        config = self.directory / "config" / "preset.yaml"
        self.env["PDFMD_CONFIG"] = str(config)
        self.write("config/preset.yaml", "flavour-presets:\n  house:\n    base: pdfmd\n"
                   "    overrides: {reader: Custom.lua+smart}\n")
        reader = ('Extensions = {smart = true}\n'
                  'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("Config reader")})}) end\n')
        self.write("config/Custom.lua", reader)
        self.write("shadow/Custom.lua", 'local marker = assert(io.open("ran-shadow", "w"))\n'
                   "marker:close()\n" + reader.replace("Config reader", "Shadow reader"))
        for folder in ("shadow", "plain"):
            with self.subTest(folder=folder):
                self.write(f"{folder}/a.md", "---\nflavour: house\n---\n\nOrdinary source.\n")
                done = self.run_pdfmd(f"{folder}/a.md", "--to", "html")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("Config reader", (self.directory / folder / "a.html").read_text(encoding="utf-8"))
                self.assertEqual(list(self.directory.rglob("ran-shadow")), [])

    def test_cli_lua_flavour_needs_an_absolute_path(self):
        self.write("a.md", "Ordinary source.\n")
        self.write("reader.lua", 'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("Lua output")})}) end\n')
        for spec in ("reader.lua", "reader.lua ", " reader.lua\t"):
            with self.subTest(spec=spec):
                relative = self.run_pdfmd("a.md", "--to", "html", "--flavour", spec)
                self.assertEqual(relative.returncode, 2, relative.stdout + relative.stderr)
                self.assertIn("--flavour needs an absolute Lua reader path", relative.stderr)
        (self.directory / "reader.lua").rename(self.directory / "Custom.lua")
        absolute = self.run_pdfmd("a.md", "--to", "html", "--flavour", str(self.directory / "Custom.lua"))
        self.assertEqual(absolute.returncode, 0, absolute.stdout + absolute.stderr)
        self.assertIn("Lua output", (self.directory / "a.html").read_text(encoding="utf-8"))

    def test_project_bare_lua_reader_requires_the_tool_path_permission(self):
        self.write("Fixture.lua", 'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("Lua output")})}) end\n')
        options = ("reader: Fixture.lua", "flavour: Fixture.lua", "flavour-overrides: {reader: Fixture.lua}")
        for option in options:
            self.write("a.md", f"---\npdfmd-options: {{{option}}}\n---\n\nOrdinary source.\n")
            for flags in ((), ("--strict",)):
                with self.subTest(option=option, flags=flags):
                    done = self.run_pdfmd("a.md", "--to", "html", *flags)
                    self.assertIn("ignored the Lua reader", done.stderr)
                    for hint in ("allow-document-tool-paths", "--allow-document-limits tool-paths", "--trust"):
                        self.assertIn(hint, done.stderr)
                    self.assertIn("Ordinary source.", (self.directory / "a.html").read_text(encoding="utf-8"))
            allowed = self.run_pdfmd("a.md", "--to", "html", "--allow-document-limits", "tool-paths")
            self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)
            self.assertIn("Lua output", (self.directory / "a.html").read_text(encoding="utf-8"))

        trusted = self.run_pdfmd("--trust", str(self.directory))
        self.assertEqual(trusted.returncode, 0, trusted.stdout + trusted.stderr)
        for option in options:
            with self.subTest(trusted=option):
                self.write("a.md", f"---\npdfmd-options: {{{option}}}\n---\n\nOrdinary source.\n")
                allowed = self.run_pdfmd("a.md", "--to", "html", "--strict")
                self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)
                self.assertIn("Lua output", (self.directory / "a.html").read_text(encoding="utf-8"))

    def test_deep_reads_adjacent_blocks_after_front_matter(self):
        body = ("Intro followed by a list.\n- entry\n\n"
                "Intro followed by a heading.\n## Section\n\n"
                "Intro followed by a quote.\n> quoted\n\n"
                "Intro followed by a table.\nName | Value\n--- | ---\nA | B\n")
        self.write("a.md", "---\ntitle: Sample\npdfmd-options: {dialect-detect: deep}\n---\n\n" + body)
        done = self.run_pdfmd("a.md", "-t", "html", "-v")
        self.assertEqual(done.returncode, 0, done.stderr)
        html = (self.directory / "a.html").read_text(encoding="utf-8")
        for tag in ("<ul>", "<h2", "<blockquote>", "<table>"):
            self.assertIn(tag, html)
        self.assertIn("lines 7, 10, 13, 16", done.stdout)

    def test_deep_detects_lists_inside_blockquotes(self):
        self.write("a.md", "---\npdfmd-options: {dialect-detect: deep}\n---\n\n> Quoted prose\n> - Item\n")
        done = self.run_pdfmd("a.md", "-t", "html", "-v")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("<ul>", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.assertIn("using relaxed Markdown", done.stdout)

    def test_a_blank_quote_line_already_separates_a_list_from_prose(self):
        for prefix, blank in (("> ", ">"), ("> > ", "> >  ")):
            with self.subTest(prefix=prefix):
                self.write("a.md", "---\npdfmd-options: {dialect-detect: deep}\n---\n\n"
                           f"{prefix}Quoted prose\n{blank}\n{prefix}- Item\n")
                done = self.run_pdfmd("a.md", "-t", "html", "-v")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("<ul>", (self.directory / "a.html").read_text(encoding="utf-8"))
                self.assertNotIn("using relaxed Markdown", done.stdout)

    def test_deep_reads_adjacent_pipe_tables_inside_blockquotes(self):
        for prefix, table in (("> ", ("Name | Value", "--- | ---", "A | B")),
                              ("> > ", ("| Name | Value |", "|---|---|", "| A | B |"))):
            with self.subTest(prefix=prefix):
                body = "\n".join(prefix + line for line in ("Quoted prose", *table)) + "\n"
                self.write("a.md", "---\npdfmd-options: {dialect-detect: deep}\n---\n\n" + body)
                done = self.run_pdfmd("a.md", "-t", "html", "-v")
                self.assertEqual(done.returncode, 0, done.stderr)
                html = (self.directory / "a.html").read_text(encoding="utf-8")
                quoted = "<blockquote>\n" * prefix.count(">")
                self.assertIn(quoted + "<p>Quoted prose</p>\n<table>", html)
                self.assertIn("at lines 6; using relaxed Markdown", done.stdout)

    def test_deep_preserves_fenced_code_when_quote_depth_changes(self):
        literal = "~~~\n>>\nExample\nName | Value\n--- | ---\nA | B\n~~~"
        for prefix in ("> ", "> > "):
            with self.subTest(prefix=prefix):
                quoted = "\n".join(prefix + line for line in literal.splitlines())
                self.write("a.md", "---\npdfmd-options: {dialect-detect: deep}\n---\n\n"
                           + quoted + "\n\nProse.\nName | Value\n--- | ---\nC | D\n")
                done = self.run_pdfmd("a.md", "-t", "html", "-v")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                html = (self.directory / "a.html").read_text(encoding="utf-8")
                self.assertIn("<pre><code>&gt;&gt;\nExample\nName | Value\n--- | ---\nA | B", html)
                self.assertEqual(html.count("<table>"), 1)

    def test_deep_ignores_an_escaped_display_maths_opener_before_a_quoted_fence(self):
        self.write("a.md", "---\npdfmd-options: {dialect-detect: deep}\n---\n\n"
                   "> \\$$\n>\n> ~~~\n> $$\n> >>\n> Example\n> Name | Value\n> --- | ---\n"
                   "> A | B\n> ~~~\n")
        done = self.run_pdfmd("a.md", "-t", "html", "-v")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("using relaxed Markdown", done.stdout)

    def test_deep_reads_a_table_after_a_fence_spelling_in_display_maths(self):
        for prefix in ("", "> "):
            with self.subTest(prefix=prefix):
                body = "\n".join(prefix + line for line in
                                   ("$$", "~~~", "x > y", "$$", "", "Prose.", "Name | Value", "--- | ---", "C | D"))
                self.write("a.md", "---\npdfmd-options: {dialect-detect: deep}\n---\n\n" + body + "\n")
                done = self.run_pdfmd("a.md", "-t", "html", "-v")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("using relaxed Markdown", done.stdout)
                self.assertIn("<table>", (self.directory / "a.html").read_text(encoding="utf-8"))

    def test_basic_keeps_its_body_and_hints_at_deep(self):
        self.write("a.md", "---\ntitle: Sample\n---\n\nProse.\n- entry\n")
        done = self.run_pdfmd("a.md", "-t", "html", "-v")
        self.assertEqual(done.returncode, 0, done.stderr)
        html = (self.directory / "a.html").read_text(encoding="utf-8")
        self.assertNotIn("<ul>", html)
        self.assertIn("dialect-detect: deep", done.stdout)
        self.write("a.md", "---\ntitle: Sample\npdfmd-options: {dialect-detect: basic}\n---\n\nProse.\n- entry\n")
        done = self.run_pdfmd("a.md", "-t", "html")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.directory / "a.html").read_text(encoding="utf-8"), html)

    def test_toml_front_matter_has_a_default_warning_and_deep_reads_it(self):
        source = '+++\ntitle = "Synthetic note"\n+++\n\nProse.\n- entry\n'
        self.write("a.md", source)
        done = self.run_pdfmd("a.md", "-t", "html")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr.count("TOML front matter"), 1)
        self.assertIn("dialect-detect: deep", done.stderr)
        self.assertIn("+++", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.write("dialect.yaml", "pdfmd-options: {dialect-detect: deep}\n")
        done = self.run_pdfmd("a.md", "-t", "html", "-y", "dialect.yaml", "--standalone")
        self.assertEqual(done.returncode, 0, done.stderr)
        html = (self.directory / "a.html").read_text(encoding="utf-8")
        self.assertNotIn("+++", html)
        self.assertIn("<ul>", html)
        if sys.version_info >= (3, 11):
            self.assertIn("<title>Synthetic note</title>", html)
        else:
            self.assertIn("NOTE", done.stderr)
        self.assertEqual((self.directory / "a.md").read_text(encoding="utf-8"), source)


    def test_deep_probe_corpus(self):
        self.write("dialect.yaml", "pdfmd-options: {dialect-detect: DeEp}\n")
        probes = {
            "gfm": ("- plain list\n", "<ul>"),
            "pandoc": ("% Synthetic title\n\nA note^[footnote].\n", "footnote"),
            "commonmark": ("---\ntitle: Synthetic\n---\n\nParagraph.\n\n> quote\n", "<blockquote>"),
            "obsidian": ("---\ntitle: Synthetic\n---\n\nTry this.\n%%\n# Hidden\n%%\n\n==marked==\n", "marked"),
            "r-markdown": ("```{r}\nx <- 2\n```\n", "x &lt;- 2"),
            "multimarkdown": ("Title: Synthetic\nAuthor: Example\n\nBody.\n", "Author: Example"),
            "jekyll": ("---\nlayout: post\n---\n\nText.\n## Heading\n", "<h2"),
            "mixed": ("---\ntitle: Synthetic\n---\n\n<!-- Prose\n# Example\n-->\n\n"
                      "```\nExample\n- Item\n```\n\n$$\ntext\n- x\n$$\n", "<pre>"),
            "not-toml": ("+++\nOrdinary fenced-looking prose.\n+++\n", "+++"),
        }
        for name, (source, expected) in probes.items():
            with self.subTest(name=name):
                self.write("a.md", source)
                done = self.run_pdfmd("a.md", "-t", "html", "-y", "dialect.yaml", "-v")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("TOML front matter", done.stderr)
                self.assertIn(expected, (self.directory / "a.html").read_text(encoding="utf-8"))
                self.assertEqual("GFM-style blocks after front matter" in done.stdout, name == "jekyll")


class FrontMatterCheck(unittest.TestCase):
    """`has_yaml_frontmatter` says what Pandoc's own Markdown reader says (v3.32.4). The table was measured with Pandoc 3.13
    (`pandoc -f markdown -t json`): a block opens with `---` and a non-blank line, closes with `---` or `...`."""

    def test_what_pandoc_reads_as_a_metadata_block(self):
        for text in ("---\ntitle: T\n---\n\nBody\n",
                     "---\ntitle: T\n...\n\nBody\n",
                     "---\n---\n\nBody\n",                                  # an empty block still is one (the documented escape hatch)
                     "---\n...\n\nBody\n",
                     "---\r\ntitle: T\r\n---\r\n\r\nBody\r\n",
                     "---  \ntitle: T\n---\n\nBody\n",
                     "﻿---\ntitle: T\n---\n\nBody\n",
                     "\n---\ntitle: T\n---\n\nBody\n",                      # Pandoc allows blank lines before the block
                     "---\ntitle: T\n\nauthor: A\n---\n\nBody\n"):
            with self.subTest(text=text):
                self.assertTrue(pdfmd.has_yaml_frontmatter(text))

    def test_what_pandoc_reads_as_a_horizontal_rule(self):
        for text in ("---\n\nBody\n",
                     "---\n\nBody\n\n---\n\nMore\n",                        # a second rule does not close a block the first never opened
                     "---\nBody text\n\nmore\n",                            # no closing line
                     "---\ntitle: T\n\nBody\n",
                     "---\n\n| a | b |\n|---|---|\n| 1 | 2 |\n",
                     "----\ntitle: T\n---\n",                               # four dashes are a rule
                     "Text first\n\n---\ntitle: T\n---\n",
                     ""):
            with self.subTest(text=text):
                self.assertFalse(pdfmd.has_yaml_frontmatter(text))


class OneFrontMatterRule(unittest.TestCase):
    """Every lookup of a setting reads front matter by the rule of `has_yaml_frontmatter`: the text between two horizontal
    rules at the top of a file is prose, whatever it looks like."""

    KEYS = ("title: T", "chapter: 3", "pagesize: a4", "geometry: margin=1cm", "margin: 3cm", "mainfont: Arial",
            "priority: 5", "pdfmd-options: {flavour: obsidian, alias: other}", "pdfmd-assembled: true",
            "header-includes: |", "  \\newcommand{\\x}{y}")
    PROSE = "---\n\n" + "\n".join(KEYS) + "\n\n---\n\nThe rest.\n"
    FRONT = "---\n" + "\n".join(KEYS) + "\n---\n\nThe rest.\n"

    def read(self, text, newline="", bom=False):
        """What each lookup finds in a file with this text."""
        from pdfmd_config import front_matter_dict, frontmatter_value, split_front_matter
        from pdfmd_lookup import document_priority
        from pdfmd_page import pagesize_typo_value

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "note.md"
        path.write_bytes((("\ufeff" if bom else "") + (text.replace("\n", newline) if newline else text)).encode("utf-8"))
        text = path.read_text(encoding="utf-8-sig")
        return {
            "value": frontmatter_value(path, "title"),
            "dict": front_matter_dict(text).get("title"),
            "split": split_front_matter(text)[0].get("title"),
            "options": pdfmd.frontmatter_pdfmd_options(path).get("flavour"),
            "chapter": pdfmd.chapter_value(path),
            "has chapter": pdfmd.has_chapter_field(path) or None,
            "pagesize": pagesize_typo_value(path, []),
            "margin": pdfmd.has_geometry(path, [], [], []) or None,
            "font": pdfmd.has_mainfont(path, []) or None,
            "header": pdfmd.document_header_includes(text),
            "priority": document_priority(path)[1] or None,
            "alias": next((value for kind, value in pdfmd.lookup_fields(path) if kind == "alias"), None),
            "assembled": pdfmd.is_assembled_text(text) or None,
        }

    def test_text_between_two_rules_is_no_setting(self):
        for name, text in (("two rules", self.PROSE), ("spaces after the dashes", self.PROSE.replace("---\n", "---  \n")),
                           ("a line of spaces", self.PROSE.replace("---\n\n", "---\n  \n", 1)),
                           ("blank lines first", "\n \n" + self.PROSE), ("an indented opening line", "\n " + self.FRONT),
                           ("text first", "Text.\n\n" + self.FRONT), ("a zero-width space first", "\u200b" + self.FRONT),
                           ("a no-break space, then prose", "\u00a0" + self.PROSE), ("a narrow no-break space first", "\u202f" + self.FRONT),
                           ("a no-break space, then a space", "\u00a0 " + self.FRONT),
                           ("an empty block first", "---\n---\n\n" + self.PROSE[5:]),
                           ("closed by dots", self.PROSE.replace("\n\n---\n\nThe", "\n\n...\n\nThe"))):
            for newline in ("", "\r\n"):
                with self.subTest(name, newline=newline):
                    self.assertEqual({key: value for key, value in self.read(text, newline).items() if value is not None}, {})

    def test_front_matter_is_read_as_before(self):
        for name, text, newline, bom in (("plain", self.FRONT, "", False), ("crlf", self.FRONT, "\r\n", False),
                                         ("bom", self.FRONT, "", True), ("bom and crlf", self.FRONT, "\r\n", True),
                                         ("dots", self.FRONT.replace("\n---\n\nThe", "\n...\n\nThe"), "", False),
                                         ("a blank line first", "\n" + self.FRONT, "", False),
                                         ("many lines, spaces and tabs first", "\n \n\t\n      \n" + "\n" * 50 + self.FRONT, "", False),
                                         ("a no-break space first", "\u00a0" + self.FRONT, "", False),
                                         ("a no-break space, crlf and bom", "\u00a0" + self.FRONT, "\r\n", True),
                                         ("lines of no-break spaces", "\u00a0\n\n \u00a0\u00a0\n" + self.FRONT, "", False),
                                         ("blank lines, crlf and bom", "\n \n" + self.FRONT, "\r\n", True)):
            with self.subTest(name):
                found = self.read(text, newline, bom)
                self.assertEqual([key for key, value in found.items() if value is None], [])
                self.assertEqual((found["value"], found["options"], found["pagesize"]), ("T", "obsidian", "a4"))

    def test_a_no_break_space_before_front_matter_is_taken_out_of_the_text(self):
        from pdfmd_base.markdown import front_block_end, front_line_count
        from pdfmd_reader.controls import repair_controls
        for before, left in (("\u00a0", ""), ("\u00a0\u00a0", ""), ("\u00a0\n \u00a0\n", "\n \n"), ("\ufeff\u00a0", "\ufeff"), ("\n", "\n")):
            with self.subTest(before=before):
                text = before + self.FRONT + "\u00a0Kept.\n"
                self.assertEqual(repair_controls(text), left + self.FRONT + "\u00a0Kept.\n")
                self.assertEqual(text[front_block_end(text):], "\nThe rest.\n\u00a0Kept.\n")
                self.assertEqual(front_line_count(text.split("\n")), text[:front_block_end(text)].count("\n"))
        for text in ("\u00a0" + self.PROSE, "\u00a0Text.\n\n" + self.FRONT, "\u00a0", "\u00a0\u00a0Indented.\n", "\u200b" + self.FRONT):
            with self.subTest(text=text):
                self.assertEqual(repair_controls(text), text)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_no_break_space_before_front_matter_changes_no_output(self):
        body = "---\ntitle: TheTitle\npdfmd-options: {markup: off, flavour: obsidian}\n---\n\n# One\n\n![[note]]\n"
        with tempfile.TemporaryDirectory() as folder:
            results = []
            for before in ("", "\u00a0", "\u00a0\n"):
                root = Path(folder, f"f{len(results)}")
                root.mkdir()
                (root / "a.md").write_text(before + body, encoding="utf-8")
                (root / "note.md").write_text(before + "---\nx: y\n---\n\nNote.\n", encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "a.md", "-s", "--to", "html", "-o", "a.html"],
                                      cwd=root, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                results.append((root / "a.html").read_text(encoding="utf-8"))
            self.assertIn("TheTitle", results[0])
            self.assertIn("Note.", results[0])
            self.assertNotIn("x: y", results[0])
            self.assertEqual(results[1:], results[:1] * 2)

    def test_the_text_stays_whole(self):
        self.assertEqual(pdfmd.split_front_matter(self.PROSE), ({}, self.PROSE))
        self.assertEqual(pdfmd.strip_part_front_matter(self.PROSE), self.PROSE)
        from pdfmd_ansi.native import from_markdown
        self.assertEqual(from_markdown(self.PROSE)["meta"], {})
        self.assertIn("chapter:", json.dumps(from_markdown(self.PROSE)["blocks"]))

    def test_the_assembled_mark_does_not_make_front_matter_of_prose(self):
        from pdfmd_assemble import mark_assembled

        marked = mark_assembled(self.PROSE.replace("pdfmd-assembled: true\n", ""))
        self.assertTrue(marked.startswith("---\n\ntitle"), marked[:40])
        self.assertTrue(pdfmd.is_assembled_text(marked))
        self.assertTrue(mark_assembled("---\ntitle: T\n---\n").startswith("---\npdfmd-assembled: true\ntitle"))

    def test_blank_lines_before_the_block_stay_in_what_is_written(self):
        from pdfmd_assemble import mark_assembled
        from pdfmd_assemble.embed import embedded_lines

        text = "\n \n---\ntitle: T\nheader-includes: x\n---\n\nBody.\n"
        marked = mark_assembled(text)
        self.assertEqual(marked, text.replace("---\ntitle", "---\npdfmd-assembled: true\ntitle"))
        self.assertTrue(pdfmd.is_assembled_text(marked))
        self.assertEqual(embedded_lines(text), {"front matter": 3, "preamble": 5})
        self.assertEqual(pdfmd.strip_part_front_matter(text), "\nBody.\n")

    def test_blank_lines_first_are_allowed_as_pandoc_allows_them(self):
        """Measured with Pandoc 3.13: any number of lines, empty or of spaces and tabs. A no-break space is
        passed over as well, which Pandoc does not do (3.35.182)."""
        for start in ("\n", "\n" * 200, "   \n", "\t\n", "      \n", "\n \n\t \n", "\ufeff\n"):
            with self.subTest(start=start):
                self.assertTrue(pdfmd.has_yaml_frontmatter(start + self.FRONT))
        for start in ("\f\n", "\v\n", "\u2007\n", "\n ", "\n\t", "\n\ufeff", "<!-- c -->\n"):
            with self.subTest(start=start):
                self.assertFalse(pdfmd.has_yaml_frontmatter(start + self.FRONT))

    # Measured with Pandoc 3.13, with and without blank lines before the block.
    TEXT_BLOCKS = ("Important prose, no YAML", "two lines\nof prose", "42", "true", "- a\n- b", "- a: b", "[a, b]", "a:b", "http://x.y/z",
                   '"quoted: prose"', "# Heading\ntext", "# c\n\nprose", "x #y: z", "\u2014 dash", "text\n--- more")
    FRONT_BLOCKS = ("a: b", "a:", "# c\na: b", "a: b\n\nc: d", '"a": b', "? a\n: b", "{a: b}", "{}", "&x a: b", "1: b", "\u0416\u0443\u043a: b",
                    "Note: important text", "# c", "# c\n# d", "null", "~",                              # empty, or only comments
                    "a: b: c", "[unclosed", "**Bold** text", "one\ntwo: three", "text\n\nmore: x", "- a\nb", "a\x07b", "- *x")   # mistakes

    def test_a_block_that_is_no_mapping_is_text(self):
        import pdfmd_yaml
        import pdfmd_yaml_support
        from pdfmd_assemble import mark_assembled
        from pdfmd_base import markdown

        self.addCleanup(markdown.yaml_root_is_text.cache_clear)
        for backend in (pdfmd_yaml_support.yaml, pdfmd_yaml):
            markdown.yaml_root_is_text.cache_clear()
            with mock.patch.object(pdfmd_yaml_support, "yaml", backend):
                for blocks, front in ((self.TEXT_BLOCKS, False), (self.FRONT_BLOCKS, True)):
                    for block in blocks:
                        for start in ("", "\n", " \n\n"):
                            with self.subTest(backend=backend.__name__, block=block, start=start):
                                text = f"{start}---\n{block}\n---\n\nBeta\n"
                                self.assertEqual(pdfmd.has_yaml_frontmatter(text), front)
                                self.assertEqual(markdown.front_block_end(text) > 0, front)
                                self.assertEqual(markdown.front_line_count(text.split("\n")) > 0, front)
                                self.assertEqual(pdfmd.strip_part_front_matter(text), "\nBeta\n" if front else text)
                                if not front:
                                    self.assertTrue(mark_assembled(text).startswith(text))
        self.assertTrue(pdfmd.has_yaml_frontmatter("---\n---\n\nBeta\n"))
        self.assertEqual(markdown.front_block_end("+++\nprose\n+++\n"), 14)

    def test_the_yaml_is_parsed_only_when_the_first_line_leaves_a_doubt(self):
        import pdfmd_yaml_support
        from pdfmd_base import markdown

        markdown.yaml_root_is_text.cache_clear()
        self.addCleanup(markdown.yaml_root_is_text.cache_clear)
        with mock.patch.object(pdfmd_yaml_support, "yaml") as backend:
            for text in (self.FRONT, "---\n# c\n\n  a b-c.d: 1\n---\n", "---\n# c\n---\n", "---\n---\n", "Text.\n", "\n# Title\n"):
                pdfmd.has_yaml_frontmatter(text)
            self.assertEqual(backend.mock_calls, [])

    @needs_pandoc(3, 1, 3)
    def test_prose_between_two_rules_reaches_the_output(self):
        for start in ("\n", ""):
            with self.subTest(start=start), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                prose = f"{start}---\nImportant prose, no YAML\n---\n\nBeta\n"
                (root / "parts").mkdir()
                for name, text in (("c.md", prose), ("parts/01.md", prose), ("a.md", "# First\n"),
                                   ("s.md", "---\ntitle: T\npdfmd-options: {parts: true}\n---\n\nStart\n"),
                                   ("n.md", "---\ntitle: T\npdfmd-options: {flavour: obsidian}\n---\n\n![[c]]\n")):
                    (root / name).write_text(text, encoding="utf-8")
                for arguments, output in ((("s.md", "--to", "plain"), "s.txt"), (("-r", "a.md", "c.md", "--to", "plain"), "r.txt"),
                                          (("n.md", "--to", "plain"), "n.txt"), (("c.md", "--stop-at", "markdown"), "whole.md"),
                                          (("whole.md", "--to", "plain"), "w.txt")):
                    done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments, "-o", output], cwd=root,
                                          capture_output=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn("Important prose, no YAML", (root / output).read_text(encoding="utf-8"), output)
                self.assertTrue((root / "whole.md").read_text(encoding="utf-8").startswith(prose))

    def test_the_line_of_a_mistake_in_the_front_matter(self):
        from pdfmd_base.markdown import front_matter_mistake

        for text, line in (("---\n**Bold** text\n---\n", 2), ("\n \n---\na: 1\nb: c: d\n---\n", 5), ("---\nauthor: [a, b\n---\n\nT\n", 2),
                           ("---\nx: *gone\n---\n", 2)):
            with self.subTest(text=text):
                self.assertEqual(front_matter_mistake(text)[0], line)
                self.assertTrue(front_matter_mistake(text)[1])
        import pdfmd_yaml
        import pdfmd_yaml_support

        for loader in (pdfmd_yaml_support.yaml, pdfmd_yaml):                    # Pandoc's verdict, with and without PyYAML's C part
            with mock.patch.object(pdfmd_yaml_support, "yaml", loader):
                for block in ("title:\tFoo", "a:\n\tb: 1\n\tc: 2", "\ta: 1", "a: [1,\n\t2]", "a: |\n\tx", "a: >\n  x\n\ty", "a: 1\t# c",
                              "a: x\u0085y", "a\u0085: 1", "a: x\u2028y", "a: &x 1\nb: &x 2", "a: &x 1\nb:\t&x 2\nc: *x",
                              'icon: "\\ud83d\\ude00"', 'icon: "\\\\\\uD83D\\uDE00 x"', ": x", "a: 1\n: x", "a:\n  : x\n  b: 1", ":",
                              'icon: "\\ud83d\\ude00"\n: x\nb:\t&q 1\nc: &q 2',
                              "a: {: x}", "a: { : x }", "a: {b: 1, : x}", "a: {:}", "a: {b: 1, :}", "a: {:, b: 1}", "a: [: x]", "a: [b, : x, c]",
                              "a: {b: {: x}}", "a: {: {: x}}", "{: x}", "a: {:\tx}", "a: {b: ':', : x}", "a: {: 'x}'}", ": x\na: {: y}",
                              "a: \"b, : x, {: y}\"\nc: {: 'it, : z'}", "a: {: x}\nb: |\n  {: y}"):
                    with self.subTest(loader=loader.__name__, reads=block):
                        self.assertIsNone(front_matter_mistake(f"---\n{block}\n---\n"))
                for block, line in (("a:\tb: c", 2), ("a:\n\tb: @x", 3), ("a:\n  b: 1\n\tc: 2", 4), ("\ta: 1\nb: 2", 3), ("t:\tx\nb: @x", 3),
                                    ("a: x\u0085y\nb: @x", 3), ("a: &x 1\nb: &x 2\nc: *y", 4), ('a: "\\ud83d\\ude00"\nb: @x', 3),
                                    (": x\nb: @x", 3), ("a: {: x}\nb: @x", 3), ("a: {: x", 2), ("a: x {: y}", 2), ("a: {,: x}", 2),
                                    ("a: {b: 1,, : x}", 2), ("a: {b: c : d}", 2), ("title: &nbsp;", 2), ("title: &amp; x", 2)):       # Pandoc drops the `&nbsp;`
                    with self.subTest(loader=loader.__name__, refuses=block):
                        self.assertEqual((front_matter_mistake(f"---\n{block}\n---\n") or (0,))[0], line)
        for text in (self.FRONT, self.PROSE, "---\nprose\n---\n", "---\n# c\n---\n", "---\n---\n", "Text.\n", "---\na: [b\n"):
            with self.subTest(text=text):
                self.assertIsNone(front_matter_mistake(text))

    @needs_pandoc(3, 1, 3)
    def test_a_block_that_does_not_parse_is_said_where_it_is_left_out(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "parts").mkdir()
            bad = "\n---\n%s\n---\n\n# Sec\n\nBeta\n"
            note = "---\ntitle: T\npdfmd-options: {flavour: obsidian}\n---\n\n"
            for name, text in (("c.md", bad % "**KEEPME** do not do this"), ("d.md", bad % "title: X\nauthor: [a, b"), ("parts/01.md", bad % "Note: a: b"),
                               ("parts/02.md", "# Two\n\nTwo.\n"), ("a.md", "First.\n"),
                               ("s.md", "---\ntitle: T\npdfmd-options: {parts: true}\n---\n\nStart.\n"),
                               ("n.md", note + "![[c]]\n\n![[c]]\n"), ("h.md", note + "![[c#Sec]]\n\n[[c#Sec]]\n")):
                (root / name).write_text(text, encoding="utf-8")

            def run(*arguments):
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], cwd=root, capture_output=True, encoding="utf-8")
                return done.returncode, done.stdout + done.stderr

            plain = ("--to", "plain", "-o", "out.txt")
            for arguments, said in ((("s.md", *plain), ("parts/01.md:3",)), (("s.md", "--stop-at", "markdown", "-o", "whole.md"), ("parts/01.md:3",)),
                                    (("s.md", "--engine", "inkmd", "--to", "pdf", "-o", "s.pdf"), ("parts/01.md:3",)),
                                    (("-r", "a.md", "c.md", "d.md", *plain), ("c.md:3", "d.md:4")), (("n.md", *plain), ("c.md:3",)),
                                    (("c.md", "--engine", "inkmd", "--to", "pdf", "-o", "c.pdf"), ("c.md:3",)),
                                    (("h.md", *plain), ()), (("s.md#Two", *plain), ()),                    # only a section is asked for
                                    (("n.md", "--stop-at", "markdown", "-o", "n2.md"), ()),               # the embed stays a link
                                    (("-r", "a.md", "c.md", "--stop-at", "markdown", "-o", "r2.md"), ())):  # the block is in the file
                with self.subTest(arguments=arguments):
                    code, output = run(*arguments)
                    self.assertEqual(code, 0, output)
                    self.assertEqual(output.count("is left out, because its YAML does not parse"), len(said), output)
                    for place in said:
                        self.assertIn(f"WARN  {place}: ", output.replace("\\", "/"))
            self.assertIn("KEEPME", (root / "r2.md").read_text(encoding="utf-8"))
            for arguments in (("s.md",), ("-r", "a.md", "c.md"), ("n.md",)):
                with self.subTest(strict=arguments):
                    self.assertEqual(run(*arguments, *plain, "--strict")[0], 1)
                    self.assertEqual(run(*arguments, *plain, "--strict", "--mute", "front-matter-left-out,report-chapter-unnumbered")[0], 0)
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "s.md", *plain, "--json"], cwd=root, capture_output=True, encoding="utf-8")
            warning, = json.loads(done.stdout)["warnings"]
            self.assertEqual((warning["id"], warning["line"], Path(warning["source"]).name), ("front-matter-left-out", 3, "01.md"))

    @needs_pandoc(3, 1, 3)
    def test_a_block_that_does_not_parse_is_not_said_where_it_is_not_built(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "parts").mkdir()
            front = "---\npdfmd-options: {flavour: obsidian%s}\n---\n\n"
            for name, text in (("bad.md", "---\nx: [a, b\n---\n\nBad.\n"), ("c.md", "---\nx: [a, b\n---\n\n# One\n\nA\n\n# Two\n\nB\n"),
                               ("n.md", front % "" + "# One\n\nFirst.\n\n# Two\n\n![[bad]]\n"), ("s.md", front % ", parts: true" + "Start.\n"),
                               ("parts/01.md", front % "" + "# P1\n\nT\n"), ("parts/02.md", front % "" + "# P2\n\nU\n\n# P3\n\n![[bad]]\n")):
                (root / name).write_text(text, encoding="utf-8")
            shutil.copy(root / "bad.md", root / "parts" / "bad.md")
            cases = [("c.md#Two", ("--engine", "inkmd", "--to", "pdf"), 0)]
            for target in (("--to", "html"), ("--to", "docx"), ("--engine", "inkmd", "--to", "pdf"),
                           *([("--engine", "lualatex", "--to", "pdf")] if shutil.which("lualatex") else [])):
                cases += [("n.md#One", target, 0), ("n.md#Two", target, 1), ("s.md#01", target, 0), ("s.md#P2", target, 0)]
            cases += [("s.md#P3", ("--to", "html"), 1), ("s.md#02", ("--to", "html"), 1), ("n.md", ("--to", "html"), 1)]
            for source, target, count in cases:
                with self.subTest(source=source, target=target):
                    done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), source, *target, "--strict", "-o", "out." + target[-1],
                                           "--mute", "preferred-font-missing,main-font-missing,mono-font-missing"],
                                          cwd=root, capture_output=True, encoding="utf-8")
                    output = done.stdout + done.stderr
                    self.assertEqual("bad.md:2: the block" in output or "c.md:2: the block" in output, bool(count), output)
                    self.assertEqual(done.returncode, count, output)

    def test_chapter_in_prose_leaves_the_file_in_a_report(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (("a.md", self.PROSE), ("b.md", "Words.\nchapter: one of them\n"),
                               ("c.md", "---\nchapter: none\n---\n\nOut.\n")):
                Path(folder, name).write_text(text, encoding="utf-8")
            included, excluded = pdfmd.report_sources([Path(folder)], [])
            self.assertEqual(([path.name for path in included], [path.name for path in excluded]), (["a.md", "b.md"], ["c.md"]))

    def test_chapter_after_leading_blank_lines_is_a_field(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "a.md")
            for start in ("\n", "\n  \n\n", ""):
                for value in ("", " 3"):
                    for end in ("---", "..."):
                        with self.subTest(start=start, value=value, end=end):
                            path.write_text(f"{start}---\nchapter:{value}\n{end}\n\nText.\n", encoding="utf-8")
                            self.assertTrue(pdfmd.has_chapter_field(path))
            path.write_text("\n---\nchapter:\n---\n\nText.\n", encoding="utf-8")
            self.assertEqual(pdfmd.report_sources([Path(folder)], []), ([], [path.resolve()]))
            path.write_text("\n---\n\nchapter: x\n\n---\n\nText.\n", encoding="utf-8")
            self.assertFalse(pdfmd.has_chapter_field(path))

    def scans(self, text):
        """The lines at which each scan of tables and pictures finds something."""
        from pdfmd_images.scan import find_references
        from pdfmd_tables.ascii import repair_ascii_tables
        from pdfmd_tables.prepass import visible_lines
        from pdfmd_tables.scan import csv_file_references, find_csv_blocks, find_tables

        return {
            "tables": [table.start for table in find_tables(text)],
            "csv blocks": len(find_csv_blocks(text)),
            "csv files": len(list(csv_file_references(text))),
            "drawn tables": len(repair_ascii_tables(text)[1]),
            "visible": [index for index, line in enumerate(visible_lines(text)) if "one" in line],
            "pictures": [reference.line for reference in find_references(text)],
        }

    CONTENT = ("| one | two |\n|---|---|\n| 1 | 2 |\n\n![a](a.png)\n\n::: {.csv file=\"a.csv\"}\n:::\n\n"
               "+-----------+\n| a | b |\n+-----------+\n| 1 | 2 |\n+-----------+\n")

    def test_scans_read_the_text_between_two_rules(self):
        nothing = {"tables": [], "csv blocks": 0, "csv files": 0, "drawn tables": 0, "visible": [], "pictures": []}
        for newline in ("\n", "\r\n"):
            for bom in ("", "\ufeff"):
                for start, end in (("---\n\n", "\n---\n"), ("---  \n \n", "\n---\n"), ("---\n\n", "\n...\n"),
                                   ("---\n---\n\n", "\n---\n"), ("---\n\n", "\n---\ntitle: T\n---\n")):
                    with self.subTest(start=start, end=end, newline=newline, bom=bom):
                        found = self.scans(bom + (start + self.CONTENT + end).replace("\n", newline))
                        lines = start.count("\n")
                        self.assertEqual(found["visible"], [lines])
                        self.assertEqual(found["tables"][0], lines)
                        self.assertEqual(found["pictures"], [lines + 5])
                        self.assertEqual((found["csv blocks"], found["csv files"], found["drawn tables"]), (1, 1, 1))
                for start, end in (("---\nabstract: |\n", "\n---\n"), ("---\nabstract: |\n", "\n...\n"),
                                   ("\n \t\n---\nabstract: |\n", "\n---"), ("---\n", "---  \n")):
                    with self.subTest("front matter", start=start, end=end, newline=newline, bom=bom):
                        self.assertEqual(self.scans(bom + (start + self.CONTENT + end).replace("\n", newline)), nothing)

    def test_two_rules_around_prose_make_no_table(self):
        for text in ("---\n\nWords.\n\n---\n\nMore.\n", "---\n\n- a\n- b\n\n---\n", "---\n\n---\n\n---\n"):
            with self.subTest(text):
                self.assertEqual(self.scans(text)["tables"], [])

    def test_a_metadata_file_may_have_a_blank_line_after_its_dashes(self):
        """Pandoc reads a metadata file as YAML from its first line."""
        from pdfmd_page import frontmatter_margin_geometry_options

        with tempfile.TemporaryDirectory() as folder:
            note, metadata = Path(folder, "note.md"), Path(folder, "metadata.yaml")
            note.write_text("Text.\n", encoding="utf-8")
            for text in ("---\n\nmargin: 3cm\n---\n", "---\nmargin: 3cm\n---\n", "\nmargin: 3cm\n", "margin: 3cm\n",
                         "\n \n---\nmargin: 3cm\n---\n"):
                with self.subTest(text):
                    metadata.write_text(text, encoding="utf-8")
                    self.assertEqual(pdfmd.metadata_file_yaml(metadata).get("margin"), "3cm")
                    self.assertEqual(frontmatter_margin_geometry_options(note, [], [metadata]), ["margin=3cm"])

    def test_excerpt_edits_keep_every_shape_of_a_metadata_file(self):
        from pdfmd_excerpts import detach

        seen = []

        def rewrite(text, *_):
            seen.append(pdfmd.front_matter_dict(text).get("abstract"))
            return text.replace("@a", "@changed"), 1

        with mock.patch.object(detach, "rewrite", rewrite):
            for text in ("abstract: see @a\n", "\nabstract: see @a\n", "---\nabstract: see @a\n---\n",
                         "---\n\nabstract: see @a\n---\n", "---\nabstract: see @a\n",
                         "\n---\nabstract: see @a\n---\n"):
                with self.subTest(text):
                    self.assertEqual(detach.rewrite_metadata(text, None, [], None), text.replace("@a", "@changed"))
        self.assertEqual(seen, ["see @a"] * 6)


@needs_pandoc(3, 1, 3)
class GlobalMetadataAndTheReader(unittest.TestCase):
    """The global metadata (`pdfmd --setup`) is the machine's, not the document's: it no longer makes pdfmd keep Pandoc's reader
    for a file with no front matter (v3.32.4), and everything it sets still applies."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-reader-global-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.config = self.directory / "config" / "config.yaml"             # the global metadata is `metadata.yaml` beside it
        self.config.parent.mkdir()
        self.env = {**os.environ, "PDFMD_CONFIG": str(self.config), "XDG_CONFIG_HOME": str(self.directory / "xdg"),
                    "APPDATA": str(self.directory / "xdg")}

    def global_metadata(self, text):
        (self.config.parent / "metadata.yaml").write_text(text, encoding="utf-8")

    def write(self, name, text):
        (self.directory / name).write_text(text, encoding="utf-8")

    def run_pdfmd(self, *arguments):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=self.env)

    def tex(self, name="a.md"):
        done = self.run_pdfmd(name, "-v", "--stop-at", "tex")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return (self.directory / name).with_suffix(".tex").read_text(encoding="utf-8"), done.stdout

    def test_a_file_without_front_matter_is_read_as_gfm_with_global_metadata_in_place(self):
        self.global_metadata("title: Global title\n")
        self.write("a.md", "Plain text.\n\nH~2~O\n")
        tex, said = self.tex()
        self.assertIn("no YAML front matter; reading as gfm", said)
        self.assertIn("reading as gfm+subscript", said)
        self.assertIn("H\\textsubscript{2}O", tex)                               # gfm with the subscript extension
        self.assertIn("\\title{Global title}", tex)                              # ...and the global metadata still applies

    def test_what_the_global_metadata_holds_still_applies_under_gfm(self):
        self.global_metadata("title: Global title\nheader-includes:\n  - |\n    \\newcommand{\\fromglobal}{x}\nabstract: Water is H~2~O.\n")
        self.write("a.md", "Plain text.\n")
        tex, said = self.tex()
        self.assertNotIn("keeping the default markdown reader", said)
        self.assertIn("\\newcommand{\\fromglobal}{x}", tex)                      # raw LaTeX in a metadata string
        self.assertIn("H\\textsubscript{2}O", tex)                               # Markdown in a metadata string

    def test_the_global_reader_option_still_wins(self):
        self.global_metadata("pdfmd-options:\n  reader: markdown\n")
        self.write("a.md", "Plain text.\n\nH~2~O\n")
        tex, said = self.tex()
        self.assertNotIn("read as gfm", said)
        self.assertIn("H\\textsubscript{2}O", tex)

    def test_bare_global_lua_reader_reports_a_different_settings_file(self):
        self.config.write_text("options: {allow-document-tool-paths: true}\n", encoding="utf-8")
        self.write("a.md", "Ordinary source.\n")
        reader = ('Extensions = {smart = true}\n'
                  'function Reader() return pandoc.Pandoc({pandoc.Para({pandoc.Str("%s")})}) end\n')
        self.write("Custom reader.lua", reader % "Project reader")
        self.write("config/Custom reader.lua", reader % "Settings reader")
        for option in ("reader: 'Custom reader.lua+smart'", "flavor: 'Custom reader.lua+smart'",
                       "flavour-overrides: {reader: 'Custom reader.lua+smart'}"):
            with self.subTest(option=option):
                self.global_metadata(f"pdfmd-options: {{{option}}}\n")
                done = self.run_pdfmd("a.md", "--to", "html", "--json", "--rewrite")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                html = (self.directory / "a.html").read_text(encoding="utf-8")
                self.assertIn("Project reader", html)
                self.assertNotIn("Settings reader", html)
                notes = [row["text"] for row in json.loads(done.stdout)["notes"]
                         if row["id"] == "global-lua-reader-relative"]
                self.assertEqual(len(notes), 1)
                selected = notes[0].partition("the relative Lua reader selects ")[2].partition(". To select")[0]
                alternative = notes[0].partition("the reader beside the settings file (")[2].partition("), use")[0]
                # A Windows temporary directory can reach the same file by its short and long names.
                self.assertTrue(Path(selected).samefile(self.directory / "Custom reader.lua"), notes[0])
                self.assertTrue(Path(alternative).samefile(self.config.parent / "Custom reader.lua"), notes[0])
                self.assertIn("--from", notes[0])
                self.assertIn("Custom reader.lua+smart", notes[0])

        explicit = self.run_pdfmd("a.md", "--to", "html", "--json", "--rewrite", "--from",
                                  str(self.config.parent / "Custom reader.lua") + "+smart")
        self.assertEqual(explicit.returncode, 0, explicit.stdout + explicit.stderr)
        self.assertIn("Settings reader", (self.directory / "a.html").read_text(encoding="utf-8"))
        self.assertNotIn("global-lua-reader-relative", explicit.stdout)

        (self.config.parent / "Custom reader.lua").unlink()
        unambiguous = self.run_pdfmd("a.md", "--to", "html", "--json", "--rewrite")
        self.assertEqual(unambiguous.returncode, 0, unambiguous.stdout + unambiguous.stderr)
        self.assertNotIn("global-lua-reader-relative", unambiguous.stdout)

    def test_folder_flavour_overrides_win_over_global_metadata_field_by_field(self):
        self.global_metadata("pdfmd-options: {flavour-overrides: {comments: true, wikilinks: true}}\n")
        self.config.write_text("options: {flavour-overrides: {comments: false, wikilinks: false}}\n", encoding="utf-8")
        (self.directory / ".pdfmd").mkdir()

        def render(header=""):
            self.write("a.md", header + "Before %%draft%% and [[Note|Alias]].\n")
            done = self.run_pdfmd("a.md", "--to", "html", "--no-stamp")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return (self.directory / "a.html").read_text(encoding="utf-8")

        self.assertIn("Before and Alias.", render())
        self.write(".pdfmd/config.yaml", "options: {flavour-overrides: {comments: false}}\n")
        self.assertIn("Before %%draft%% and Alias.", render())
        self.assertIn("Before and Alias.", render("---\npdfmd-options: {flavour-overrides: {comments: true}}\n---\n\n"))

    def test_a_metadata_file_beside_the_document_still_means_pandoc_markdown(self):
        self.global_metadata("title: Global title\n")
        self.write("metadata.yaml", "author: Someone\n")
        self.write("a.md", "Plain text.\n\nH~2~O\n")
        tex, said = self.tex()
        self.assertIn("metadata.yaml is linked; keeping the default markdown reader", said)
        self.assertIn("H\\textsubscript{2}O", tex)

    def test_a_leading_rule_is_not_front_matter(self):
        self.write("a.md", "---\n\nPlain text.\n\nH~2~O\n")
        tex, said = self.tex()
        self.assertIn("no YAML front matter; reading as gfm", said)

    def test_a_bare_title_is_still_left_alone_next_to_global_metadata(self):
        """pinned, not changed: promote_bare_title() treats the global metadata as external, as before."""
        self.global_metadata("title: Global title\n")
        self.write("a.md", "# Water\n\nText\n")
        tex, _ = self.tex()
        self.assertIn("\\title{Global title}", tex)
        self.assertIn("\\section{Water}", tex)                                   # the heading was not promoted to the title



class OnlyHeading(unittest.TestCase):
    """The first `# ` becomes the title only when no other level-1 heading stands in the document (the author, 2026-12-25)."""

    ALONE = ("# T\n", "# T\n\ntext\n\n## A\n\n### B\n", "\n\n# T #\n\n## A\n", "# T\n\n```sh\n# a comment\n```\n", "# T\n\n~~~\n# in\n~~~\n\n## A\n",
             "# T\n\n````\n```\n# in\n```\n````\n", "# T\n\n- ```sh\n  # in a list\n  ```\n\n## A\n", "# T\n\n<!--\n# hidden\n-->\n", "# T\n\n    # indented\n",
             "# T\n\n> # quoted\n", "# T\n\n#tag and #5\n", "# T\n\na | b\n--|--\n1 | 2\n", "# T\n\nSub\n---\n", "# T\r\n\r\n## A\r\n")
    SEVERAL = ("# T\n\n# U\n", "# T\n\ntext\n\n## A\n\n# U\n\ntext\n", "# T\n\nU\n===\n", "# T\r\n\r\nU\r\n===\r\n", "# T\r\n\r\n# U\r\n", "# T\n\n   # U\n",
               "# T\n\n```\n# in\n```\n\n# U\n", "# T\n\n- ```sh\n  # in\n  ```\n\n# U\n", "# T\n\n<!-- a -->\n\n#\tU\n", "# T\n# U\n", "# T\n\n# T\n")

    def test_one_heading_is_the_title_and_several_stay_headings(self):
        for text in self.ALONE:
            with self.subTest(text):
                made, shifted = pdfmd.promote_bare_title(text)
                self.assertTrue(shifted)
                self.assertIn("title: 'T'", made)
        for text in self.SEVERAL:
            with self.subTest(text):
                self.assertEqual(pdfmd.promote_bare_title(text), (text, False))

    @needs_pandoc(3, 1, 3)
    def test_every_heading_of_a_document_with_several_is_printed_as_one(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-several-") as folder:
            document = Path(folder, "doc.md")
            for text, wanted in (("# One\n\n# Two\n\n[to it](#two)\n\n## Under\n", ["h1", "h1", "h2"]), ("# One\n\n## Two\n\n[to it](#two)\n\n### Under\n", ["h1", "h2"])):
                document.write_text(text, encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "--to", "html", "-o", "doc.html", "--no-stamp"], cwd=folder, check=False,
                                      env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                page = Path(folder, "doc.html").read_text(encoding="utf-8")
                self.assertEqual(re.findall(r'<(h\d)[^>]* id="', page), wanted, page[-900:])
                self.assertRegex(page, r'<h1[^>]* id="two"')


@needs_pandoc(3, 1, 3)
class ReaderHistory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pdfmd-reader-history-")
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.document = self.directory / "doc.md"
        self.hst = self.directory / ".backups" / "doc.hst"
        self.env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}

    def write(self, text):
        self.document.write_text(text, encoding="utf-8")

    def build(self, *extra, source="doc.md", ok=True):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), source, "--to", "html",
                               *([] if "--no-stamp" in extra else ["--stamp"]),
                               "--stamp-store", "file", "--no-backup", *extra],
                              cwd=self.directory, env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def entries(self):
        import pdfmd_history
        return pdfmd_history.read_file(self.hst)[0]

    def test_front_matter_changes_the_reader_once_and_preserves_the_output(self):
        self.write("Ordinary text.\n")
        self.assertNotIn("reader changed from", self.build())
        first = self.entries()[0].meta_dict()["reader"]
        self.assertTrue(first.startswith("gfm"), first)
        self.assertNotIn("reader changed from", self.build())
        self.write("---\ntitle: Title\n---\n\nOrdinary text.\n")
        said = self.build()
        newest = self.entries()[0].meta_dict()["reader"]
        self.assertTrue(newest.startswith("markdown"), newest)
        self.assertEqual(said.count("reader changed from"), 1, said)
        self.assertIn(f"reader changed from {first} to {newest}", said)
        self.assertIn("front matter", said)
        output = (self.directory / "doc.html").read_bytes()
        self.assertNotIn("reader changed from", self.build())
        self.assertEqual((self.directory / "doc.html").read_bytes(), output)

    def test_latest_legacy_entry_without_a_reader_never_warns(self):
        import pdfmd_history
        self.write("---\ntitle: Title\n---\n\nOrdinary text.\n")
        entries = [pdfmd_history.Entry("2000-01-02 00:00:00", "compiled", "legacy"),
                   pdfmd_history.Entry("2000-01-01 00:00:00", "compiled", "older", (("reader", "commonmark_x"),))]
        pdfmd_history.write_file(self.hst, entries, "doc.md")
        self.assertNotIn("reader changed from", self.build())
        self.assertTrue(self.entries()[0].meta_dict()["reader"].startswith("markdown"))

    def test_disabled_history_and_failed_builds_leave_the_baseline_alone(self):
        self.write("Ordinary text.\n")
        self.build()
        before = self.hst.read_bytes()
        self.write("---\ntitle: Title\n---\n\nOrdinary text.\n")
        self.assertNotIn("reader changed from", self.build("--no-stamp"))
        self.assertEqual(self.hst.read_bytes(), before)
        self.build("--from", "not_a_pandoc_reader", ok=False)
        self.assertEqual(self.hst.read_bytes(), before)
        self.assertIn("reader changed from", self.build())

    def test_explicit_readers_are_recorded_without_warning(self):
        self.write("Ordinary text.\n")
        self.build()
        self.assertNotIn("reader changed from", self.build("--from", "commonmark_x"))
        self.assertEqual(self.entries()[0].meta_dict()["reader"], "commonmark_x")
        self.write("---\npdfmd-options: {reader: gfm}\n---\n\nOrdinary text.\n")
        self.assertNotIn("reader changed from", self.build())
        self.assertEqual(self.entries()[0].meta_dict()["reader"], "gfm")
        self.write("---\npdfmd-options: {reader: commonmark_x}\n---\n\nOrdinary text.\n")
        self.assertNotIn("reader changed from", self.build())
        self.assertEqual(self.entries()[0].meta_dict()["reader"], "commonmark_x")

    def test_partial_history_entries_do_not_record_or_compare_a_reader(self):
        self.write("Ordinary text.\n")
        self.build()
        baseline = self.entries()[0]
        self.write("---\ntitle: Title\n---\n\n# One\n\nOne.\n\n# Two\n\nTwo.\n")
        self.assertNotIn("reader changed from", self.build("--stamp-partial", source="doc#one"))
        entries = self.entries()
        partial = [entry for entry in entries if entry.kind == "partial"]
        self.assertEqual(len(partial), 1)
        self.assertNotIn("reader", partial[0].meta_dict())
        compiled = [entry for entry in entries if entry.kind == "compiled"]
        self.assertEqual(compiled[0].meta_dict()["reader"], baseline.meta_dict()["reader"])

    def test_a_strict_failure_does_not_commit_the_new_reader(self):
        self.write("Ordinary text.\n")
        self.build()
        before = self.hst.read_bytes()
        self.write("---\ntitle: Title\n---\n\nOrdinary text.\n")
        self.assertIn("reader changed from", self.build("--strict", ok=False))
        self.assertEqual(self.hst.read_bytes(), before)
        self.assertIn("reader changed from", self.build())

    def test_metadata_reader_and_no_auto_reader_are_explicit_choices(self):
        self.write("Ordinary text.\n")
        self.build()
        metadata = self.directory / "chosen.yaml"
        metadata.write_text("pdfmd-options: {reader: commonmark_x}\n", encoding="utf-8")
        self.assertNotIn("reader changed from", self.build("--metadata-file", str(metadata)))
        self.assertEqual(self.entries()[0].meta_dict()["reader"], "commonmark_x")
        self.assertNotIn("reader changed from", self.build("--no-auto", "reader"))
        self.assertEqual(self.entries()[0].meta_dict()["reader"], "markdown")

    def test_report_readers_are_compared_in_both_routes(self):
        for route in ("route", "patch"):
            with self.subTest(route=route):
                self.write("Ordinary text.\n")
                if self.hst.exists():
                    self.hst.unlink()
                self.build("--report")
                self.write(f"---\ntitle: Title\npdfmd-options: {{report-build: {route}}}\n---\n\nOrdinary text.\n")
                before = self.hst.read_bytes()
                self.assertIn("reader changed from", self.build("--report", "--strict", ok=False))
                self.assertEqual(self.hst.read_bytes(), before)
                self.assertIn("reader changed from", self.build("--report"))
                self.assertNotIn("reader changed from", self.build("--report"))

    def test_config_reader_is_an_explicit_choice(self):
        self.write("Ordinary text.\n")
        self.build()
        config = self.directory / "config.yaml"
        config.write_text("options:\n  reader: commonmark_x\n", encoding="utf-8")
        self.env["PDFMD_CONFIG"] = str(config)
        self.assertNotIn("reader changed from", self.build())
        self.assertEqual(self.entries()[0].meta_dict()["reader"], "commonmark_x")

    def test_an_automatic_flavour_still_warns_and_removing_front_matter_warns(self):
        self.write("Ordinary text.\n")
        self.build("--flavour", "pdfmd")
        self.write("---\ntitle: Title\n---\n\nOrdinary text.\n")
        self.assertIn("reader changed from", self.build("--flavour", "pdfmd"))
        self.write("Ordinary text.\n")
        said = self.build("--flavour", "pdfmd")
        self.assertIn("reader changed from markdown", said)
        self.assertIn("no YAML front matter", said)

    def test_a_batch_keeps_each_files_reader_and_override_separate(self):
        self.write("Ordinary text.\n")
        other = self.directory / "other.md"
        other.write_text("---\npdfmd-options: {reader: commonmark_x}\n---\n\nOther.\n", encoding="utf-8")
        self.build("other.md")
        self.write("---\ntitle: Title\n---\n\nOrdinary text.\n")
        said = self.build("other.md")
        self.assertEqual(said.count("reader changed from"), 1, said)
        self.assertIn("doc.md: reader changed from", said)


if __name__ == "__main__":
    unittest.main()
