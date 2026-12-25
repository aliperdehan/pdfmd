"""v3.32.0: Markdown inside raw LaTeX, `\\md{...}` and `\\begin{md}` (entry 3dc, pdfmd_lua/md_macro.lua); real builds through pdfmd."""

from __future__ import annotations

import os
import random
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

import pdfmd  # noqa: E402

BIB = "@book{smith2020, author={Smith, John}, title={A Book}, year={2020}, publisher={P}}\n"


class Detect(unittest.TestCase):
    def test_a_macro_outside_code_is_found(self):
        for text in ("a \\md{x}", "\\textbf{\\md {x}}", "\\begin{md}\nx\n\\end{md}"):
            self.assertTrue(pdfmd.md_macro_in(text), text)

    def test_code_other_commands_and_own_definitions_are_not(self):
        for text in ("`\\md{x}`", "```\n\\md{x}\n```", "\\mdseries{x}", "\\mathbf{x}", "nothing",
                     "\\newcommand{\\md}[1]{#1} \\md{x}", "\\def\\md#1{#1} \\md{x}", "\\newenvironment{md}{}{}\n\\begin{md}\\end{md}"):
            self.assertFalse(pdfmd.md_macro_in(text), text)

    def test_every_kind_of_code_is_left_alone(self):
        for text in ("    \\md{x}", "a\n\n    \\md{x}\n\n    \\begin{md}\n", "\t\\md{x}", "- a\n\n      \\md{x}", "- a\n\n        \\md{x}",
                     "> a\n>\n>     \\md{x}", "~~~~\n\\md{x}\n~~~~", "````\n```\n\\md{x}\n````", "> ```\n> \\md{x}\n> ```",
                     "- a\n\n  ```\n  \\md{x}\n  ```", "`` ` \\md{x} ``", "``\\md{x}``",
                     "---\ntitle: T\n---\n\n    \\md{x}\n", "Use `\\begin{md}`:\n\n    \\md{x}\n"):
            with self.subTest(text=text):
                self.assertFalse(pdfmd.md_macro_in(text))
                self.assertTrue(pdfmd.md_macro_in(text + "\n\nThen \\md{y}.\n"))

    # What Pandoc keeps as raw TeX although backticks or an indent stand near it.
    NEAR_CODE = ("\\textbf{``first'' \\md{some **bold** text} ``second''}", "\\footnote{`a' \\md{x} `b'}", "\\textbf{`\\md{x}`}",
                 "- the ` key\n- \\md{some **bold** text}\n- the ` key again", "a \\` b\n\\md{x}\nc \\` d", "a \\` b \\md{x} c \\` d",
                 "<!-- it`s -->\n\\md{x} here\n<!-- `s -->", "<!-- it`s --> \\md{x} <!-- `s -->", "$$\na ` b\n$$\n\\md{x} here ` c",
                 "$a`b$ \\md{x} $c`d$", "[a](u`v) \\md{x} [b](u`v)", "# H\n    \\md{x}", "***\n    \\md{x}", "`\\md{x}`{=latex}",
                 "```{=latex}\n\\md{x}\n```", "\\begin{center}\n`a' \\md{x} `b'\n\\end{center}", "| a ` b\n| \\md{x}\n| c ` d",
                 "<!--\n```\n-->\n\\md{x}\n```", "    \\md{x}\n---\n", "a ` b\n`\\md{x}` c", "\\md{some `code` in it}")

    def test_near_code_is_no_code(self):
        for text in self.NEAR_CODE:
            for top in ("", "---\ntitle: T\n---\n\n"):
                with self.subTest(text=text, top=top):
                    self.assertTrue(pdfmd.md_macro_in(top + text))

    def test_code_beside_other_backticks_is_code(self):
        for text in ("Costs $5 and `\\md{x}` and $6", "\\textbf{a} and `\\md{x}`", "Use `a`:\n```\n\\md{x}\n```", "<!-- it`s -->\n\n`\\md{x}`",
                     "- `a`\n- `\\md{x}`", "a \\` b `\\md{x}`", "\\begin{center}\na\n\\end{center}\n\n`\\md{x}`", "it ` s\n\n`\\md{x}`",
                     "| a | b |\n|---|---|\n| `\\md{x}` | c |", "`\\foo{` and `\\md{x}` and `}`", "```\n\\foo{\n```\n\n`\\md{x}`\n\n}"):
            with self.subTest(text=text):
                self.assertFalse(pdfmd.md_macro_in(text))

    # A fence, or a span, without an empty line above it: what both GitHub's reader and Pandoc's Markdown call code.
    UNDER = ("- a\n  ```\n  \\md{x}\n  ```", "- a\n```\n\\md{x}\n```", "- a\n~~~\n\\md{x}\n~~~", "- a\n- b\n  ```tex\n  c\n\n  \\md{x}\n  ```",
             "1. a\n   ```\n   \\md{x}\n   ```", "- a\n  - b\n    ```\n    \\md{x}\n    ```", "- a\n  more\n  ```\n  \\md{x}\n  ```",
             "p\n- a\n  ```\n  \\md{x}\n  ```", "> q\n```\n\\md{x}\n```", "> q\n> ```\n> \\md{x}\n> ```", "H\n---\n```\n\\md{x}\n```",
             "H\n===\n~~~\n\\md{x}\n~~~", "# H\n~~~\n\\md{x}\n~~~", "---\n```\n\\md{x}\n```", "***\n~~~\n\\md{x}\n~~~", "p\n```\na\n\n\\md{x}\n```",
             "H `\\md{x}`\n---", "p\n\n---\n`\\md{x}` q", "`\\md{x}` a\n[a]: b")
    # Here Pandoc's Markdown keeps the macro.
    DIFFER = ("p\n~~~\n\\md{x}\n~~~", "> q\n~~~\n\\md{x}\n~~~", "- a\n  ~~~\n  \\md{x}\n  ~~~", "- a\n  - b\n    ~~~\n    \\md{x}\n    ~~~",
              "> q\n> ~~~\n> \\md{x}\n> ~~~", "p\n  ```\n  a\n\n  \\md{x}\n  ```", "- a\n    ```\n    a\n\n    \\md{x}\n    ```",
              "p\n> ~~~\n> a\n>\n> \\md{x}\n> ~~~", "p\n>     a\n>\n>     \\md{x}")

    def test_code_without_an_empty_line_above_it(self):
        for text, macro in [(text, False) for text in self.UNDER] + [(text, True) for text in self.DIFFER]:
            with self.subTest(text=text):
                self.assertEqual(pdfmd.md_macro_in(text), macro)
                if shutil.which("pandoc"):
                    done = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=text, capture_output=True, encoding="utf-8")
                    self.assertEqual(re.search(r'Raw(?:Inline|Block)\s+\(Format\s+"tex"', done.stdout) is not None, macro, done.stdout)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_nothing_that_pandoc_keeps_as_tex_is_called_code(self):
        """A comparison with Pandoc's own reading. Only the texts we call code are given to Pandoc."""
        pick = random.Random(180)
        inline = ("a", "`", "``", "`c`", "\\`", "\\md{x}", "\\md{x}", " ", "$", "\\foo{", "}", "``q''", "`r'", "[l](u`v)", "\\{", "it's")
        lines = ("", "", "", "```", "~~~", "    ```", "- ```", "> ```", "    \\md{x}", "\\md{x}", "---", "***", "$$", "- a", "> b", "\\begin{center}",
                 "\\end{center}", "Term", ":   def", "[^1]: n")
        texts = ["\n".join(pick.choice(lines) if pick.random() < 0.5 else pick.choice(("", "", "- ", "> ", "    ", "| ", "# "))
                           + "".join(pick.choice(inline) for _ in range(pick.randint(1, 6))) for _ in range(pick.randint(2, 7)))
                 for _ in range(120)] + list(self.NEAR_CODE)
        for text in texts:
            if "\\md{" not in text or pdfmd.md_macro_in(text):
                continue
            done = subprocess.run(["pandoc", "-f", "markdown", "-t", "native"], input=text, capture_output=True, encoding="utf-8")
            with self.subTest(text=text):
                raw = re.findall(r'Raw(?:Inline|Block)\s+\(Format\s+"\w+"\)\s+"((?:[^"\\]|\\.)*)"', done.stdout)
                self.assertFalse([piece for piece in raw if "\\\\md{" in piece])

    def test_an_indented_macro_that_is_no_code(self):
        for text in ("a\n    \\md{x}", "- a\n\n    \\md{x}", "1. a\n\n    \\md{x}", "[^1]: a\n\n    \\md{x}", "   \\md{x}",
                     "\\begin{tabular}{l}\n\n    \\md{x}\n\\end{tabular}", "\\parbox{3cm}{\n\n    \\md{x}}",
                     "---\nabstract: |\n  a\n\n    \\md{x}\n---\n\nb", "```\nopen \\md{x}", "`` open \\md{x}", "`a\n\n\\md{x}`"):
            with self.subTest(text=text):
                self.assertTrue(pdfmd.md_macro_in(text))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Build(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        (self.root / "refs.bib").write_text(BIB, encoding="utf-8")

    def build(self, body: str, to: str = "tex", options: str = "", front: bool = True, extra: tuple[str, ...] = ()):
        head = f"pdfmd-options: {{{options}}}\n" if options else ""
        text = f"---\ntitle: T\n{head}---\n\n{body}" if front else body
        (self.root / "d.md").write_text(text, encoding="utf-8")
        out = self.root / f"out.{to}"
        out.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", *extra, "--to", to, "-o", out.name, "--no-stamp",
                               "--no-backup", "--no-auto", "crossref"], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_BUILD_LOG": "off", "XDG_CACHE_HOME": str(self.root / "cache")})
        return done, (out.read_text(encoding="utf-8") if out.exists() else "")

    def test_a_shown_macro_leaves_the_document_to_githubs_reader(self):
        done, html = self.build("# Use\nThe steps:\n- one\n  ```\n  \\md{x}\n  ```\n- two\n## Next\nb\n", to="html", front=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((html.count("<li>"), html.count('id="next"')), (2, 1), html[-1500:])

    def test_inline_inside_another_raw_command(self):
        done, tex = self.build("A \\textbf{\\md{**b** and $x^2$ and 50\\% \\{a\\}}} end.\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\textbf{\\textbf{b} and \\(x^2\\) and 50\\% \\{a\\}}", tex)
        self.assertNotIn("\\md", tex)

    def test_places_a_user_would_write_it(self):
        body = ("# Head \\md{with *em*}\n\n\\md{Alone *on* a line.}\n\n- item \\md{in *list*}\n\n| a | b |\n|---|---|\n| \\md{*cell*} | x |\n")
        done, tex = self.build(body)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(tex, r"Head with\s+\\emph\{em\}")           # Pandoc before 3.1.7 wraps the line inside \texorpdfstring
        for expected in ("Alone \\emph{on} a line.", "item in \\emph{list}", "\\emph{cell} & x"):
            self.assertIn(expected, tex)
        self.assertNotIn("\\md", tex)

    def test_inside_a_raw_block_for_latex_and_dropped_scaffold_for_html(self):
        body = "\\begin{tabular}{ll}\na & \\md{*it* b} \\\\\n\\end{tabular}\n"
        done, tex = self.build(body)
        self.assertIn("\\begin{tabular}{ll}\na & \\emph{it} b \\\\\n\\end{tabular}", tex)
        done, html = self.build(body, "html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("tabular", html)
        self.assertNotIn("\\md", html)

    def test_environment_gives_real_blocks_for_every_writer(self):
        body = "\\begin{md}\nText with *em*.\n\n- one\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\\end{md}\n"
        for to, marks in (("tex", ("\\emph{em}", "\\begin{itemize}", "longtable")), ("html", ("<em>em</em>", "<li>one</li>", "<td>1</td>")),
                          ("typ", ("#emph[em]", "table(")), ("md", ("*em*", "one"))):
            done, text = self.build(body, to)
            self.assertEqual(done.returncode, 0, to + done.stdout + done.stderr)
            for mark in marks:
                self.assertIn(mark, text, to)
            self.assertNotIn("begin{md}", text, to)

    def test_environment_inside_a_raw_environment(self):
        done, tex = self.build("\\begin{center}\n\\begin{md}\nInside *center*.\n\\end{md}\n\\end{center}\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(tex, r"\\begin\{center\}\s+Inside \\emph\{center\}\.\s+\\end\{center\}")

    def test_citation_inside_the_macro_is_resolved_and_listed(self):
        body = "A \\textbf{\\md{cited [@smith2020]}} and\n\n\\begin{tabular}{l}\n\\md{again [@smith2020]} \\\\\n\\end{tabular}\n\n# References\n"
        done, tex = self.build(body, "html", extra=("--bibliography", "refs.bib"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Smith", tex)
        self.assertIn('id="ref-smith2020"', tex)
        self.assertNotIn("[@smith2020]", tex)

    def test_a_file_without_front_matter_gets_the_markdown_reader(self):
        done, tex = self.build("Plain \\textbf{\\md{*em* $x^2$}} text.\n", front=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\textbf{\\emph{em} \\(x^2\\)}", tex)

    def test_the_macro_between_backticks_is_printed(self):
        for front in (True, False):
            for text, to in (("A \\textbf{``first'' \\md{some **bold** text} ``second''}.\n", "html"), ("a \\` b\n\\md{some **bold** text}\nc \\` d\n", "html"),
                             ("- the ` key\n- \\md{some **bold** text}\n- the ` key again\n", "tex")):        # alone in an item: a raw block, for TeX only
                with self.subTest(front=front, text=text):
                    done, page = self.build(text, to, front=front)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn("some <strong>bold</strong> text" if to == "html" else "some \\textbf{bold} text", page)

    def test_a_document_without_the_macro_hears_nothing_of_it(self):
        for body in ("Plain text.\n", "Shown:\n\n    \\md{x}\n"):
            done, _ = self.build(body)
            self.assertNotIn("\\md is defined", done.stdout + done.stderr)

    def test_off_leaves_the_macro_for_latex(self):
        done, tex = self.build("A \\textbf{\\md{*em*}} b.\n", options="md-macro: off")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\md{*em*}", tex)

    def test_a_bad_word_stops_the_build(self):
        done, _ = self.build("\\md{x}\n", options="md-macro: maybe")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("md-macro", done.stdout + done.stderr)

    def test_a_document_that_defines_md_itself_keeps_it(self):
        done, tex = self.build("\\newcommand{\\md}[1]{[#1]}\n\nA \\md{*em*} b.\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("A [*em*] b.", tex)                   # Pandoc applies the document's own macro; pdfmd stays out of it
        self.assertNotIn("\\emph{em}", tex)
        self.assertIn("defined by the document itself", done.stdout + done.stderr)

    def test_unbalanced_brace_is_kept_with_a_warning(self):
        done, tex = self.build("A \\md{open {brace} b.\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("md\\{open", tex)
        self.assertIn("braces do not balance", done.stdout + done.stderr)

    def test_a_command_that_only_starts_with_md_is_not_touched(self):
        done, tex = self.build("A {\\mdseries bold} b.\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("\\mdseries", tex)


if __name__ == "__main__":
    unittest.main()
