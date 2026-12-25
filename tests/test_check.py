"""`pdfmd --check`: the Markdown linter (v3.26.15)."""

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
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd_check  # noqa: E402
from pdfmd_check import Bibliography, Source, lint  # noqa: E402
from pdfmd_check.lint import Analysis, heading_identifiers  # noqa: E402
from pandoc_support import needs_pandoc  # noqa: E402
from env_support import hidden_tools  # noqa: E402


def codes(text: str, bibliography=None, folder: Path | None = None, **extra) -> list[str]:
    return [problem.code for problem in lint([Source("doc.md", folder, text)], bibliography, **extra)]


class Reading(unittest.TestCase):
    def test_a_clean_document_has_no_problems(self):
        text = "---\ntitle: T\n---\n\n# One {#one}\n\nText [link](#one) and [site](https://x.org/@user).\n\n## Two\n\nMore.\n"
        self.assertEqual(codes(text), [])

    def test_code_comments_and_math_are_not_read(self):
        text = ("# A\n\n```python\n@decorator\n![x](nope.png) [l](#zzz)\n```\n\n`![x](nope.png)` and `@cite`\n\n"
                "<!-- ![x](nope.png) @gone -->\n\n$a[b](c) @d$ and $$x_{[1]}(y) @e$$\n\n"
                "Mail me@x.org, \\@ifnextchar, https://m.example/@someone and <https://m.example/@other>.\n"
                "\\newcommand{\\a}[1]{\\b{#1}}\n")
        self.assertEqual(codes(text, Bibliography(True, frozenset(), True)), [])

    def test_stray_attributes_are_reported_as_literal_text(self):
        text = ('{.class}\n\n{#id}\n\n{key="a value" .second}\n\n'
                '## A {#heading}\n\n[A]{.class}\n\n'
                '::: {#div}\nText.\n:::\n\n'
                '```{.text}\n{#code}\n```\n\n'
                '`code`{.class}\n\n<!--\n{#comment}\n-->\n\n'
                '$$\n{#math}\n$$\n\n    {#indented}\n\n'
                '| A | B |\n|---|---|\n| a | b |\n\n{widths="30%, 70%"}\n')
        found = [p for p in lint([Source("doc.md", None, text)]) if p.code == "attr-stray"]
        self.assertEqual([(p.line, p.severity) for p in found], [(1, "warning"), (3, "warning"), (5, "warning")])
        self.assertIn("prints", found[-1].message)
        self.assertEqual(codes("<!-- pdfmd-check: ignore attr-stray -->\n{.class}\n"), [])

    def test_empty_emphasis_only_in_visible_text(self):
        text = ("Text **** stays.\nText __ stays.\nText **  ** stays.\n\n__\n\n"
                "****\n\n**  **\n\n> ****\n\n"
                "**one**  **two** and ***both***, \\****, `****`, $x_{__}$ and <!-- **** -->.\n\n"
                "```{=latex}\n****\n```\n\n    ****\n\n"
                "<pre>\nraw **** text\n</pre>\n\n\\begin{verbatim}\nraw **** text\n\\end{verbatim}\n\n"
                "[link](https://example.org/****) [span]{title=\"****\"}.\n")
        found = [p for p in lint([Source("doc.md", None, text)]) if p.code == "emphasis-empty"]
        self.assertEqual([(p.line, p.severity) for p in found], [(1, "warning"), (2, "warning"),
                                                               (3, "warning"), (5, "warning")])

    def test_pre_masks_literal_attributes_and_headings(self):
        examples = {
            "attr-stray": "\n{.detached}\n",
            "duplicate-heading": "# Example\n\nBody.\n\n# Example\n\nMore.\n",
            "heading-only": "# Empty\n\n# Next\n\nBody.\n",
        }
        for code, text in examples.items():
            with self.subTest(code=code):
                self.assertIn(code, codes(text))
                self.assertNotIn(code, codes("<pre>\n" + text + "</pre>\n"))
        self.assertEqual(codes("# Example\n\n<pre>\n# Example\n</pre>\n\n# Next\n\nBody.\n"), [])
        self.assertEqual(codes("<pre>Literal.</pre> {.detached}\n"), ["attr-stray"])
        self.assertEqual(codes("# Earlier\n\n<pre>Literal.</pre># Later\n\nBody.\n"), [])
        self.assertEqual(codes("<pre>Literal.</pre># Example\n\n# Example\n\nBody.\n"),
                         ["heading-only", "duplicate-heading"])

    def test_pre_keeps_offsets_and_does_not_open_a_markdown_fence(self):
        text = ("  <PRE class=\"example\">\n"
                "```\nraw **** text\n<!-- a literal opener\n  </pRe > Outside **** text.\n")
        found = lint([Source("doc.md", None, text)])
        self.assertEqual([(p.line, p.code) for p in found], [(5, "emphasis-empty")])
        self.assertEqual(codes("<pre> **** </pre>\n\nOutside **** text.\n"), ["emphasis-empty"])
        self.assertEqual(codes("```html\n<pre>\n```\n\nOutside **** text.\n\n</pre>\n"), ["emphasis-empty"])
        self.assertEqual(codes("<pre>\n\nOutside **** text.\n"), ["emphasis-empty"])

    def test_pre_citations_do_not_use_bibliography_entries(self):
        bibliography = Bibliography(True, frozenset({"shown", "example", "latex"}), has_files=True)
        text = "See [@shown].\n\nExample [@example] and \\cite{latex}.\n"
        self.assertEqual(codes(text, bibliography), [])
        text = "See [@shown].\n\n<pre>\nExample [@example] and \\cite{latex}.\n</pre>\n"
        found = lint([Source("doc.md", None, text)], bibliography)
        self.assertEqual([(p.code, p.message) for p in found], [
            ("bib-uncited", "bibliography keys never cited: @example, @latex"),
        ])

    def test_pre_preserves_html_anchors_and_image_checks(self):
        text = ('<pre id="example">\n<span id="inner">Text.</span>\n<img src="absent.png">\n</pre>\n'
                '\n[Example](#example) and [Inner](#inner).\n')
        found = lint([Source("doc.md", None, text)])
        self.assertEqual([(p.line, p.code) for p in found], [(3, "image-missing")])
        self.assertEqual(codes('<pre>\n<!-- <img src="comment.png"> -->\n</pre>\n'), [])

    def test_indented_code_is_masked_but_list_and_paragraph_continuations_are_checked(self):
        text = "# A\n\n    @fig:code ![x](missing.png)\n\n\t@fig:other\n\nText\n    @fig:paragraph\n\n- item\n\n    @fig:list ![x](list.png)\n"
        found = lint([Source("d.md", None, text)])
        self.assertEqual([(p.line, p.code) for p in found],
                         [(8, "crossref-missing"), (12, "image-missing"), (12, "crossref-missing")])

    def test_inline_code_across_a_line_break(self):
        self.assertEqual(codes("# A\n\nThe `$for(a)$$a.b$\nand `$x` text, $$ is fine\n"), ["math-open"])
        self.assertEqual(codes("# A\n\nWrap `code $$\nacross` lines.\n"), [])

    def test_dollars_closed_before_a_digit_are_not_math(self):
        text = "# A\n\na $\\geq$3 and $\\pm$10, but $\\geq 3$ is math\n\n| c |\n|--|\n| $\\geq$3 |\n"
        self.assertEqual(codes(text), ["math-digit", "math-digit", "math-digit"])
        found = lint([Source("d.md", None, text)])
        self.assertEqual([(problem.line, problem.code) for problem in found], [(3, "math-digit"), (3, "math-digit"), (7, "math-digit")])
        self.assertIn("write $\\geq 3$", found[0].message)
        self.assertEqual(codes("# A\n\nprices $5 and $10, $5/$10, $5-$10, `$\\geq$3`, \\$\\geq\\$3\n\n$$\\geq$3$$\n\n```\n$\\geq$3\n```\n"), [])
        self.assertEqual(codes("# A\n\n$\\geq$3 <!-- pdfmd-check: ignore math-digit -->\n"), [])

    def test_things_never_closed(self):
        self.assertEqual(codes("# A\n\n```\nopen\n"), ["fence-open"])
        self.assertEqual(codes("# A\n\ntext <!-- never\n\nmore\n"), ["comment-open"])
        self.assertEqual(codes("# A\n\n::: note\ntext\n"), ["div-open"])
        self.assertEqual(codes("# A\n\ntext\n:::\n"), ["div-stray"])
        self.assertEqual(codes("# A\n\n::: {.a}\n::: {.b}\nx\n:::\n:::\n"), [])

    def test_front_matter(self):
        self.assertEqual(codes("---\ntitle: [unclosed\n---\n\n# A\n"), ["front-matter"])
        self.assertEqual(codes("---\ntitle: T\nauthor: X\n\n# A\n"), ["front-matter"])
        self.assertEqual(codes("---\ntitle: T\ntitle: U\n---\n\n# A\n"), ["front-matter-duplicate"])
        for block, line, code in (("---\ntitle: [unclosed\n---\n", 4, "front-matter"), ("---\ntitle: T\n", 3, "front-matter"),
                                  ("---\ntitle: T\ntitle: U\n---\n", 5, "front-matter-duplicate")):
            with self.subTest(block):                                        # blank lines may come first
                self.assertEqual([(item.line, item.code) for item in
                                  lint([Source("doc.md", None, "\n \n" + block + "\n# A\n")])], [(line, code)])
        self.assertEqual(codes("---\n\n# A\n\ntext\n"), [])                 # a rule, not metadata
        problem = lint([Source("d.md", None, "---\ntitle: T\nbad: [x\n---\n\n# A\n")])[0]
        self.assertEqual((problem.line, problem.severity), (3, "error"))

    def test_headings(self):
        self.assertEqual(codes("# A\n\n### C\n"), ["heading-jump"])
        self.assertEqual(codes("## A\n\n### B\n\n# C\n\n## D\n"), ["heading-only"])
        self.assertEqual(codes("# A\n\n#B\n"), ["heading-space"])
        self.assertEqual(codes("# A\n\n##\n"), ["heading-empty"])
        self.assertEqual(codes("A\n=\n\nB\n-\n\n#### D\n"), ["heading-jump"])         # setext headings count

    def test_ids_and_anchors(self):
        text = "# Intro {#a}\n\n## Intro\n\n## Intro\n\n[x](#a) [y](#intro) [z](#intro-1) [w](#intro-2) [v](#missing)\n"
        found = lint([Source("d.md", None, text)])
        self.assertEqual([problem.code for problem in found], ["heading-only", "duplicate-heading", "anchor-missing"])
        self.assertIn("missing", found[-1].message)
        self.assertEqual(codes("# A {#x}\n\n## B {#x .c}\n"), ["id-duplicate"])
        self.assertEqual(codes("# A\n\n`{#x}` and {#1} and \\textbf{#1}.\n\n{#1}\n"), ["attr-stray"])
        self.assertEqual(codes("# The $\\alpha$ decay\n\n[x](#the-alpha-decay)\n"), [])         # math is part of the id

    def test_repeated_headings_report_each_repeat_at_the_same_level(self):
        sources = [Source("doc.md", None, "# Report\n\n## Results {#results-1}\n\n### Results\n\nText.\n"),
                   Source("parts/one.md", None, "## *Results*\n\nText.\n\nResults\n-------\n\nText.\n")]
        found = [p for p in lint(sources) if p.code == "duplicate-heading"]
        self.assertEqual([(p.file, p.line, p.severity) for p in found],
                         [("parts/one.md", 1, "note"), ("parts/one.md", 5, "note")])
        for problem, repeat_id in zip(found, ("#results-2", "#results-3")):
            self.assertIn("'Results'", problem.message)
            self.assertIn("level 2", problem.message)
            self.assertIn("#results-1", problem.message)
            self.assertIn(repeat_id, problem.message)
        self.assertEqual(codes("# Results\n\n## Results\n\nBody.\n"), [])
        self.assertEqual(codes("# Results\n\nBody.\n\n<!-- pdfmd-check: ignore heading-repeated -->\n"
                               "# Results\n\nBody.\n"), [])

    def test_sections_with_only_a_heading(self):
        text = ("# Report\n\n## Empty\n\n<!-- draft -->\n\n## With code\n\n```text\nexample\n```\n\n"
                "A Setext heading\n----------------\n\n# Next\n\n## Child\n\n$$x$$\n\n# End\n")
        found = [p for p in lint([Source("doc.md", None, text)]) if p.code == "heading-only"]
        self.assertEqual([(p.line, p.severity) for p in found], [(3, "warning"), (13, "warning")])

    def test_a_heading_only_part_counts_even_at_the_end(self):
        sources = [Source("book.md", None, "---\ntitle: Book\n---\n\nLead.\n"),
                   Source("parts/content.md", None, "# With text\n\nText.\n"),
                   Source("parts/empty.md", None, "---\ntitle: Part\n---\n\n# Heading only\n\n<!-- draft -->\n")]
        found = [p for p in lint(sources) if p.code == "heading-only"]
        self.assertEqual([(p.file, p.line) for p in found], [("parts/empty.md", 5)])

    def test_crossref_and_latex_refs(self):
        text = "# A\n\n![cap](a.png){#fig:one}\n\nSee @fig:one, @fig:two and \\ref{eq:e}.\n\n\\begin{equation}\\label{eq:e}\\end{equation}\n"
        found = lint([Source("d.md", None, text)])
        self.assertEqual([problem.code for problem in found if problem.code != "image-missing"], ["crossref-missing"])
        self.assertEqual(codes("# A\n\n\\ref{nowhere}\n"), ["ref-missing"])
        self.assertEqual(codes("# A {#sec:a}\n\n@sec:a\n"), [])

    def test_footnotes(self):
        self.assertEqual(codes("# A\n\nx[^1] y[^2]\n\n[^1]: one\n[^3]: three\n"), ["footnote-missing", "footnote-unused"])
        self.assertEqual(codes("# A\n\nx[^n] and ^[inline note].\n\n[^n]: text with @k\n", Bibliography(True, frozenset({"k"}))), [])

    def test_citations(self):
        bibliography = Bibliography(True, frozenset({"smith2020", "lee"}), True)
        found = lint([Source("d.md", None, "# A\n\n[@smith2020; @gone] and @gone again, [@Lee], \\cite{lee,zed}.\n")], bibliography)
        self.assertEqual([problem.code for problem in found], ["cite-missing", "cite-missing"])
        self.assertIn("2 uses", found[0].message)
        self.assertEqual(codes("# A\n\n[@x]\n", Bibliography(False)), ["cite-no-bibliography"])
        self.assertEqual(codes("# A\n\n[@x]\n", Bibliography(True, frozenset(), complete=False)), [])    # a kind of file not read
        self.assertEqual(codes("# A\n\n[@x]\n", None), [])
        self.assertEqual(codes("# A\n\n---\nnocite: |\n  @*\n---\n", Bibliography(True, frozenset(), True)), [])

    def test_unused_citations_are_listed_once_in_order(self):
        bibliography = Bibliography(True, frozenset({"used", "unused-a", "unused-z"}))
        sources = [Source("book.md", None, "# Book\n\n`@unused-a`\n"),
                   Source("parts/one.md", None, "## Part\n\n[@used]\n")]
        found = lint(sources, bibliography)
        self.assertEqual([(p.file, p.line, p.code, p.severity) for p in found],
                         [("book.md", 0, "bib-uncited", "note")])
        self.assertIn("@unused-a, @unused-z", found[0].message)
        self.assertEqual(lint(sources, Bibliography(True, bibliography.keys, complete=False)), [])
        self.assertEqual(codes("\\nocite{*}\n", bibliography), [])

    def test_files_that_must_exist(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "a.png").write_bytes(b"x")
            (base / "plots").mkdir()
            (base / "plots" / "b.pdf").write_bytes(b"x")
            (base / "d.csv").write_text("a,b\n1,2\n", encoding="utf-8")
            text = ("# A\n\n![ok](a.png) ![ok2](plots/b) ![no](c.png) ![web](https://x.org/y.png) ![d](data:image/png;base64,xx)\n"
                    "![sp](a%20b.png)\n\n\\includegraphics[width=2cm]{plots/b} \\includegraphics{zz}\n\n"
                    '[ok](d.csv) [no](nothing.pdf) [mail](mailto:a@b.c) [dir](plots)\n\n::: {.csv file="d.csv"}\n:::\n\n'
                    '::: {.csv file="gone.csv"}\n:::\n')
            found = lint([Source("d.md", base, text)])
            self.assertEqual(sorted(problem.code for problem in found),
                             ["file-missing", "image-missing", "image-missing", "image-missing", "link-missing"])

    def test_ignore(self):
        text = "# A\n\n### C\n"
        self.assertEqual(codes(text, ignore=frozenset({"heading-jump"})), [])
        self.assertEqual(codes("# A\n\n<!-- pdfmd-check: ignore heading-jump -->\n### C\n"), [])
        self.assertEqual(codes("# A\n\n![x](gone.png) <!-- pdfmd-check: ignore -->\n"), [])
        self.assertEqual(codes("# A\n\n<!-- pdfmd-check: ignore heading-jump -->\n![x](gone.png)\n"), ["image-missing"])
        self.assertEqual(pdfmd_check.parse_ignore(["heading-jump,div-open", "math-open"]),
                         frozenset({"heading-jump", "div-open", "math-open"}))
        with self.assertRaises(ValueError):
            pdfmd_check.parse_ignore("nope")

    def test_a_scaffold_and_its_parts_are_one_document(self):
        sources = [Source("book.md", None, "---\ntitle: B\n---\n\nSee [m](#methods) and @fig:p and [^n].\n"),
                   Source("parts/1.md", None, "# Methods\n\n![p](x.png){#fig:p}\n\n[^n]: note\n")]
        self.assertEqual([problem.code for problem in lint(sources) if problem.code != "image-missing"], [])
        sources[1].text = sources[1].text.replace("{#fig:p}", "")
        self.assertEqual([(problem.file, problem.code) for problem in lint(sources)],
                         [("book.md", "crossref-missing"), ("parts/1.md", "image-missing")])

    def test_every_code_has_a_severity_and_text(self):
        for code, (severity, text) in pdfmd_check.CODES.items():
            self.assertIn(severity, ("error", "warning", "note"), code)
            self.assertTrue(text, code)

    @needs_pandoc(3, 1, 3)
    def test_heading_ids_are_the_ones_pandoc_makes(self):
        headings = ["Results & Discussion", "A - B", "2. Methods", "Café au lait", "snake_case_name", "Dry  run",
                    "What's new?", "The `code` and *emphasis*", "x.y.z version", "Über uns", "100% sure"]
        text = "\n\n".join(f"## {heading}" for heading in headings) + "\n"
        done = subprocess.run(["pandoc", "-f", "markdown", "-t", "html"], input=text, capture_output=True, text=True,
                              encoding="utf-8")
        made = re.findall(r'<h2 id="([^"]*)"', done.stdout)
        self.assertEqual(len(made), len(headings))
        for heading, identifier in zip(headings, made):
            self.assertIn(identifier, heading_identifiers(heading), heading)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-check-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def run_pdfmd(self, *arguments: str) -> subprocess.CompletedProcess:
        environment = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"],
                       "PDFMD_NO_PROMPT": "1"}
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=environment)

    def write(self, name: str, text: str) -> Path:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_report_and_exit_code(self):
        self.write("doc.md", "---\ntitle: T\n---\n\n# A\n\n![x](gone.png)\n\n### C\n")
        done = self.run_pdfmd("doc.md", "--check")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("doc.md:7: error: image not found: gone.png  [image-missing]", done.stdout)
        self.assertIn("doc.md:9: warning: heading level 1 is followed by level 3", done.stdout)
        self.assertIn("CHECK  doc.md: 1 error(s), 1 warning(s)", done.stdout)
        self.assertFalse((self.directory / "doc.pdf").exists())                       # nothing is built

    def test_clean_and_warnings_only(self):
        self.write("doc.md", "# A\n\n### C\n")
        done = self.run_pdfmd("doc", "--check")
        self.assertEqual(done.returncode, 0)
        self.assertIn("CHECK  doc.md: 1 warning(s)", done.stdout)
        self.assertEqual(self.run_pdfmd("doc", "--check", "--strict").returncode, 1)       # --strict: a warning fails
        self.assertEqual(self.run_pdfmd("doc", "--check", "--check-ignore", "heading-jump").returncode, 0)
        clean = self.run_pdfmd("doc", "--check", "--check-ignore", "heading-jump")
        self.assertIn("no problems", clean.stdout)

    def test_pre_examples_are_literal_in_a_strict_check(self):
        self.write("doc.bib", "@book{used, title={Used}}\n@book{example, title={Example}}\n")
        self.write("doc.md", "---\nbibliography: doc.bib\n---\n\n# Example\n\nSee [@used].\n\n"
                   "<pre>\n# Example\n\n# Another\n\n{.class}\n\nraw **** text [@example]\n</pre>\n")
        done = self.run_pdfmd("doc.md", "--check", "--strict")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("bibliography keys never cited: @example  [bib-uncited]", done.stdout)
        for code in ("attr-stray", "duplicate-heading", "heading-only", "emphasis-empty"):
            self.assertNotIn(f"[{code}]", done.stdout)

    @needs_pandoc(3, 1, 3)
    def test_repeated_heading_ids_follow_the_selected_pandoc_reader(self):
        self.write("doc.md", "## 2. Results\n\nText.\n\n## 2. Results\n\nText.\n")
        for reader, ids in (("gfm", "#2-results, #2-results-1"), ("markdown", "#results, #results-1")):
            with self.subTest(reader=reader):
                done = self.run_pdfmd("doc.md", "--check", "--strict", "--from", reader)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(f"doc.md:5: note: '2. Results' repeats a level 2 heading ({ids})  [duplicate-heading]",
                              done.stdout)
                for code in ("duplicate-heading", "heading-repeated"):
                    ignored = self.run_pdfmd("doc.md", "--check", "--from", reader, "--check-ignore", code)
                    self.assertEqual(ignored.returncode, 0, ignored.stdout + ignored.stderr)
                    self.assertIn("no problems", ignored.stdout)

    def test_ignore_in_the_document_and_unknown_codes(self):
        self.write("doc.md", "---\ntitle: T\npdfmd-options:\n  check-ignore: [heading-jump]\n---\n\n# A\n\n### C\n")
        self.assertIn("no problems", self.run_pdfmd("doc.md", "--check").stdout)
        bad = self.run_pdfmd("doc.md", "--check", "--check-ignore", "nonsense")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("unknown check(s): nonsense", bad.stderr)
        self.assertEqual(self.run_pdfmd("doc.md", "--check-ignore", "heading-jump").returncode, 1)     # needs --check

    def test_table_header_directive_also_covers_the_separator(self):
        for prefix in ("", "> "):
            for code, ignored in ((" table-unparsed", True), ("", True), (" heading-jump", False)):
                with self.subTest(prefix=prefix, code=code):
                    lines = [f"<!-- pdfmd-check: ignore{code} -->", "| A | B | C |", "|---|---|", "| 1 | 2 | 3 |"]
                    table = "\n".join(prefix + line for line in lines)
                    self.write("doc.md", table + "\n\n| D | E | F |\n|---|---|\n| 4 | 5 | 6 |\n")
                    done = self.run_pdfmd("doc.md", "--check", "--from", "markdown")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual(done.stdout.count("[table-unparsed]"), 1 if ignored else 2, done.stdout)
                    self.assertIn("doc.md:7: warning:", done.stdout)
                    self.assertEqual("doc.md:3: warning:" in done.stdout, not ignored, done.stdout)

    def test_display_maths_directive_does_not_suppress_a_table_finding(self):
        for prefix in ("", "> "):
            with self.subTest(prefix=prefix):
                lines = ("$$<!-- pdfmd-check: ignore table-unparsed -->$$",
                         "| A | B | C |", "|---|---|", "| 1 | 2 | 3 |")
                self.write("doc.md", "".join(prefix + line + "\n" for line in lines))
                done = self.run_pdfmd("doc.md", "--check", "--from", "markdown", "--strict")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("[table-unparsed]", done.stdout)

    def test_markdown_escaped_openers_do_not_ignore_a_finding(self):
        for slashes, ignored in ((1, False), (2, True), (3, False)):
            with self.subTest(slashes=slashes):
                self.write("doc.md", "\\" * slashes + "<!-- pdfmd-check: ignore table-unparsed -->\n"
                           "| A | B | C |\n|---|---|\n| 1 | 2 | 3 |\n")
                done = self.run_pdfmd("doc.md", "--check", "--strict", "--from", "gfm")
                self.assertEqual(done.returncode, 0 if ignored else 1, done.stdout + done.stderr)
                self.assertEqual("[table-unparsed]" in done.stdout, not ignored, done.stdout)

    def test_literal_examples_do_not_ignore_table_warnings_in_strict_check(self):
        directive = "<!-- pdfmd-check: ignore table-unparsed -->"
        table = "| A | B | C |\n|---|---|\n| 1 | 2 | 3 |\n"
        cases = (
            ("`" + directive + "`\n" + table, 3),
            ("Use ``example\n" + directive + " ```example``` ``\n" + table, 4),
            ("    " + directive + "\n" + table, 3),
            ("~~~\n" + directive + "\n~~~\n" + table, 5),
            (">     " + directive + "\n" + table, 3),
            ("> ~~~\n> " + directive + "\n> ~~~\n" + table, 5),
        )
        for text, line in cases:
            with self.subTest(text=text):
                self.write("doc.md", text)
                done = self.run_pdfmd("doc.md", "--check", "--strict", "--from", "gfm")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn(f"doc.md:{line}: warning:", done.stdout)
                self.assertIn("[table-unparsed]", done.stdout)

    def test_check_reuses_the_source_analysis_for_tables_and_figures(self):
        import pdfmd
        from pdfmd_check.command import check_command

        doc = self.write("doc.md", "| A | B | C |\n|---|---|\n| 1 | 2 | 3 |\n")
        args = pdfmd.build_parser().parse_args([str(doc), "--check", "--from", "markdown", "--no-auto", "bib"])
        with patch.object(Analysis, "__init__", autospec=True, side_effect=Analysis.__init__) as init:
            self.assertEqual(check_command(args, []), 0)
        self.assertEqual(init.call_count, 1)

    def test_heading_only_is_a_warning_and_both_ignore_spellings_work(self):
        self.write("doc.md", "# Empty\n\n<!-- draft -->\n\n# Full\n\nBody.\n")
        command = ("doc.md", "--check", "--strict")
        done = self.run_pdfmd(*command)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("doc.md:1: warning: this section contains only its heading  [heading-only]", done.stdout)
        for code in ("heading-only", "section-empty"):
            ignored = self.run_pdfmd(*command, "--check-ignore", code)
            self.assertEqual(ignored.returncode, 0, ignored.stdout + ignored.stderr)
            self.assertIn("no problems", ignored.stdout)
        self.write("doc.md", "# Parent\n\n## Child\n\nBody.\n")
        self.assertIn("no problems", self.run_pdfmd(*command).stdout)

    def test_bibliography_from_front_matter_and_metadata_file(self):
        self.write("refs.bib", "@article{smith2020,\n  title={T}}\n@book{lee1999, title={U}}\n")
        self.write("doc.md", "---\ntitle: T\nbibliography: refs.bib\n---\n\n# A\n\n[@smith2020; @lee1999; @gone]\n")
        done = self.run_pdfmd("doc.md", "--check")
        self.assertIn("doc.md:8: error: @gone is not in the bibliography", done.stdout)
        self.assertNotIn("smith2020", done.stdout)
        self.write("meta.yaml", "bibliography: refs.bib\n")
        self.write("other.md", "---\ntitle: T\n---\n\n# A\n\n[@smith2020; @gone2]\n")
        done = self.run_pdfmd("other.md", "--check", "-y", "meta.yaml")
        self.assertIn("@gone2 is not in the bibliography", done.stdout)
        self.write("json.md", "---\ntitle: T\nbibliography: c.json\n---\n\n# A\n\n[@a1; @b2]\n")
        self.write("c.json", '[{"id": "a1", "title": "x"}]')
        self.assertIn("@b2 is not in", self.run_pdfmd("json.md", "--check").stdout)
        self.write("inline.md", "---\ntitle: T\nreferences:\n- id: k1\n  title: x\n---\n\n# A\n\n[@k1; @k2]\n")
        self.assertIn("@k2 is not in", self.run_pdfmd("inline.md", "--check").stdout)

    def test_citation_checks_use_discovered_bibliographies_and_aliases(self):
        self.write("main.bib", "@book{main, title={Main Book}}\n")
        self.write("extra.bib", "@book{extra, title={Extra Book}}\n")
        self.write("doc.md", "---\nbibliography: main.bib\n"
                   "pdfmd-options: {citation-aliases: {short: extra}}\n---\n\n[@main; @extra; @short]\n")
        for flags, missing in (((), []), (("--no-auto", "bib"), ["extra", "short"]),
                               (("--no-citeproc",), ["short"])):
            with self.subTest(flags=flags):
                done = self.run_pdfmd("doc.md", "--check", *flags)
                self.assertEqual(done.returncode, int(bool(missing)), done.stdout + done.stderr)
                self.assertEqual(done.stdout.count("[cite-missing]"), len(missing), done.stdout)
                for key in missing:
                    self.assertIn(f"@{key} is not in the bibliography", done.stdout)
                self.assertNotIn("[bib-uncited]", done.stdout)

    def test_explicit_citeproc_discovers_a_key_cited_only_by_alias(self):
        self.write("main.bib", "@book{main, title={Main Book}}\n")
        self.write("extra.bib", "@book{extra, title={Extra Book}}\n")
        self.write("doc.md", "---\nbibliography: main.bib\n"
                   "pdfmd-options: {citation-aliases: {short: extra}}\n---\n\n[@short]\n")
        for extra in ((), ("--citeproc",), ("-C",)):
            with self.subTest(extra=extra):
                done = self.run_pdfmd("doc.md", "--check", "--no-citeproc", *extra)
                self.assertEqual(done.returncode, 0 if extra else 1, done.stdout + done.stderr)
                self.assertEqual("[cite-missing]" in done.stdout, not extra)
                self.assertNotIn("@extra  [bib-uncited]", done.stdout)

    def test_unused_bibliography_keys_include_declared_layers_and_respect_nocite(self):
        self.write("cli.bib", "@article{Cli, title={One}}\n@misc{Unused-Z, title={Two}}\n")
        self.write("meta.yaml", "references: [{id: Unused-A, title: Three}, {id: Include, title: Four}]\n")
        self.write("doc.md", "---\nreferences: [{id: Inline, title: Five}]\nnocite: '@Include'\n---\n\n[@Cli; @Inline]\n")
        command = ("doc.md", "--check", "--strict", "-y", "meta.yaml", "--bibliography", "cli.bib")
        done = self.run_pdfmd(*command)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("doc.md: note: bibliography keys never cited: @Unused-A, @Unused-Z  [bib-uncited]", done.stdout)
        self.assertIn("no problems", self.run_pdfmd(*command, "-M", "nocite=@*").stdout)
        for code in ("bib-uncited", "citation-unused"):
            ignored = self.run_pdfmd(*command, "--check-ignore", code)
            self.assertEqual(ignored.returncode, 0, ignored.stdout + ignored.stderr)
            self.assertIn("no problems", ignored.stdout)

    def test_uncited_keys_need_citations_or_a_bibliography_file(self):
        self.write("refs.bib", "@book{unused, title={An entry}}\n")
        self.write("file.md", "---\nbibliography: refs.bib\n---\n\nNo citations.\n")
        done = self.run_pdfmd("file.md", "--check", "--strict")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("file.md: note: bibliography keys never cited: @unused  [bib-uncited]", done.stdout)
        self.write("inline.md", "---\nreferences: [{id: inline, title: An entry}]\n---\n\nNo citations.\n")
        done = self.run_pdfmd("inline.md", "--check", "--strict")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("no problems", done.stdout)

    def test_missing_bibliography_file_and_unknown_kinds(self):
        self.write("doc.md", "---\ntitle: T\nbibliography: nothere.bib\n---\n\n# A\n\n[@a]\n")
        done = self.run_pdfmd("doc.md", "--check")
        self.assertIn("doc.md:3: error: bibliography file not found: nothere.bib  [bibliography-missing]", done.stdout)
        self.assertNotIn("cite-missing", done.stdout)
        self.write("ris.md", "---\ntitle: T\nbibliography: refs.ris\n---\n\n# A\n\n[@a]\n")
        self.write("refs.ris", "TY  - JOUR\n")
        self.assertIn("no problems", self.run_pdfmd("ris.md", "--check").stdout)

    def test_a_scaffold_is_checked_with_its_parts(self):
        self.write("book.md", "---\ntitle: B\npdfmd-options:\n  parts: true\n---\n\nSee [m](#methods).\n")
        self.write("parts/10-intro.md", "# Intro\n\n![x](gone.png)\n")
        self.write("parts/20-methods.md", "# Methods\n\nText.\n")
        done = self.run_pdfmd("book.md", "--check")
        self.assertIn("CHECK  book.md and 2 part(s): 1 error(s)", done.stdout)
        self.assertRegex(done.stdout, r"parts[\\/]10-intro\.md:3: error: image not found: gone\.png")
        self.assertNotIn("anchor-missing", done.stdout)                                  # #methods is in another part

    def test_parts_check_references_against_own_folder_then_scaffold_root(self):
        self.write("book.md", "---\npdfmd-options: {parts: true}\n---\n\n# Book\n")
        part = ("## Part\n\n![c](figures/plot.png)\n\n"
                "\\includegraphics{figures/plot.png}\n\n"
                "[Open the data](data/sample.csv)\n\n"
                '::: {.csv file="data/sample.csv"}\n:::\n\n'
                "![local](local.png)\n\n![missing](gone.png)\n")
        self.write("parts/10-a/part.md", part)
        self.write("parts/10-a/local.png", "part image")
        self.write("figures/plot.png", "root image")
        self.write("data/sample.csv", "value\n1\n")
        self.write("local.png", "x" * (1048576 + 1))
        for name in ("book.md", "single.md"):
            with self.subTest(name=name):
                if name == "single.md":
                    self.write("single.md", part.replace("## Part", "# Single"))
                done = self.run_pdfmd(name, "--check", "--check-ignore", "figure-too-tall", "--max-asset-mb", "1")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("image not found: gone.png  [image-missing]", done.stdout)
                self.assertEqual(done.stdout.count("[image-missing]"), 1, done.stdout)
                self.assertNotIn("[file-missing]", done.stdout)
                self.assertNotIn("[link-missing]", done.stdout)
                self.assertEqual("[asset-large]" in done.stdout, name == "single.md", done.stdout)

    def test_figure_measurement_child_receives_cli_kits_and_tool_paths(self):
        import pdfmd
        from pdfmd_check import figures

        doc = self.write("doc.md", "![Caption](figure.png){#fig-fit}\n")
        pins = {name: str(self.directory / "custom tools" / path) for name, path in
                (("typst-path", "typst-custom"), ("pandoc-path", "pandoc-custom"))}
        pin_flags = [f"--{name}={place}" for name, place in pins.items()]
        for kit_flags in (["--kit=lab", "--kit=style", "--kit-stack=folder"], ["--kit=none"], ["--kit="], []):
            with self.subTest(kit_flags=kit_flags):
                args = pdfmd.build_parser().parse_args(["--check", "-e", "typst", *kit_flags, *pin_flags, str(doc)])

                def measure(command, *, env, **kwargs):
                    self.assertIn("--engine=typst", command)
                    self.assertEqual([flag for flag in command if flag.startswith("--kit")], kit_flags)
                    for flag in pin_flags:
                        self.assertIn(flag, command)
                    Path(env[figures.REPORT_ENV]).write_text('[[1, "s", "fig-fit"]]', encoding="utf-8")

                with patch.object(pdfmd, "TOOL_PATHS_CLI", pins), patch.object(pdfmd, "which", return_value="pandoc"), \
                        patch.object(pdfmd, "select_engines", return_value=["typst"]), \
                        patch.object(pdfmd, "resolve_engines", return_value=["typst"]), \
                        patch.object(figures.subprocess, "run", side_effect=measure):
                    analysis = Analysis(Source("doc.md", doc.parent, doc.read_text(encoding="utf-8")))
                    problems = figures.figure_problems([analysis], doc, [], args, [])
                self.assertEqual([problem.code for problem in problems], ["figure-too-tall"])

    @needs_pandoc(3, 1, 3)
    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_figure_height_check_reports_fit_and_opt_out_at_the_source(self):
        (self.directory / "narrow.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="400">'
            '<rect width="100" height="400" fill="black"/></svg>', encoding="utf-8")
        source = self.directory / "doc.md"
        source.write_text("Before.\n\n```{=typst}\n#set figure(placement: auto)\n```\n\n"
                          "![First caption.](narrow.svg){#fig-fit height=30cm}\n\n"
                          "![Second caption.](narrow.svg){height=30cm fit=off}\n", encoding="utf-8")
        done = self.run_pdfmd("doc.md", "--check", "-e", "typst")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("doc.md:7: warning: figure 'fig-fit': build shrinks it", done.stdout)
        self.assertIn("doc.md:9: warning: figure 'Second caption.': build lets it run past the page body", done.stdout)
        self.assertEqual(done.stdout.count("[figure-too-tall]"), 2, done.stdout)
        self.assertFalse((self.directory / "doc.pdf").exists())
        self.assertEqual(self.run_pdfmd("doc.md", "--check", "-e", "typst", "--strict").returncode, 1)
        ignored = self.run_pdfmd("doc.md", "--check", "-e", "typst", "--check-ignore", "figure-too-tall")
        self.assertIn("no problems", ignored.stdout)
        source.write_text("![Short caption.](narrow.svg){height=20mm}\n", encoding="utf-8")
        clean = self.run_pdfmd("doc.md", "--check", "-e", "typst")
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.assertIn("no problems", clean.stdout)

    def test_not_markdown_and_not_found(self):
        self.write("a.tex", "x")
        done = self.run_pdfmd("a.tex", "--check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("reads Markdown", done.stderr)
        self.assertEqual(self.run_pdfmd("nothing", "--check").returncode, 1)

    def test_several_files(self):
        self.write("a.md", "# A\n")
        self.write("b.md", "# B\n\n![x](no.png)\n")
        done = self.run_pdfmd("a.md", "b.md", "--check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("CHECK  a.md: no problems", done.stdout)
        self.assertIn("CHECK  b.md: 1 error(s)", done.stdout)


class CheckJson(unittest.TestCase):
    """v3.35.122: `--check --json` is the build record with the findings in it."""

    setUp, run_pdfmd, write = CommandLine.setUp, CommandLine.run_pdfmd, CommandLine.write
    KEYS = {"code", "level", "file", "line", "message", "fix"}

    def record(self, *arguments: str, code: int = 0) -> dict:
        done = self.run_pdfmd(*arguments, "--check", "--json")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        record = json.loads(done.stdout)                                  # stdout is the object and nothing else
        self.assertEqual((record["api"], record["exit_code"]), (1, code))
        self.console = done.stderr
        return record

    def test_findings_with_an_error(self):
        path = self.write("doc.md", "---\ntitle: T\n---\n\n# A\n\n![x](gone.png)\n\n### C\n\n![y](gone.png)\n")
        record = self.record("doc.md", code=1)
        self.assertEqual([(row["code"], row["level"], row["line"]) for row in record["findings"]],
                         [("image-missing", "error", 7), ("heading-jump", "warning", 9), ("image-missing", "error", 11)])
        for row in record["findings"]:
            self.assertEqual(set(row), self.KEYS)
            self.assertEqual(Path(row["file"]).resolve(), path.resolve())
            self.assertTrue(row["fix"])
        self.assertEqual(record["findings"][0]["message"], "image not found: gone.png")
        self.assertEqual((record["status"], record["outputs"], record["record"]), ("failed", [], None))
        self.assertEqual((record["error"]["id"], record["error"]["message"], record["error"]["fix"]),
                         ("image-missing", "image not found: gone.png", None))
        jump, = record["warnings"]
        self.assertEqual((jump["id"], jump["line"]), ("heading-jump", 9))
        self.assertTrue(jump["message"].startswith("heading level 1"), jump)
        self.assertIn("doc.md:7: error: image not found: gone.png  [image-missing]", self.console)

    def test_warnings_only_strict_ignored_and_clean(self):
        self.write("doc.md", "# A\n\n### C\n")
        record = self.record("doc.md", "--json-paths", "typed")
        self.assertEqual((record["status"], record["error"]), ("ok", None))
        self.assertEqual([row["file"] for row in record["findings"]], ["doc.md"])
        record = self.record("doc.md", "--strict", code=1)
        self.assertEqual((record["status"], record["error"]["id"]), ("failed", "check-strict"))
        self.assertIn("1 warning,", record["error"]["message"])
        for flag in ("--check-ignore", "--mute"):
            self.assertEqual(self.record("doc.md", flag, "heading-jump")["findings"], [])

    def test_the_file_of_a_part_and_a_missing_document(self):
        self.write("doc.md", "---\ntitle: T\npdfmd-options:\n  parts: parts\n---\n\n# A\n\nText.\n")
        self.write("parts/01-b.md", "# B\n\n![x](gone.png)\n")
        record = self.record("doc.md", "--json-paths", "typed", code=1)
        self.assertEqual([(Path(row["file"]).as_posix(), row["line"]) for row in record["findings"]], [("parts/01-b.md", 3)])
        record = self.record("nowhere.md", code=1)
        self.assertEqual((record["findings"], record["error"]["id"]), ([], "check-options"))

    def test_one_document_per_record(self):
        self.write("a.md", "# A\n")
        self.write("b.md", "# B\n")
        done = self.run_pdfmd("a.md", "b.md", "--check", "--json")
        self.assertEqual((done.returncode, json.loads(done.stdout)["error"]["id"]), (2, "usage-error"))
        self.assertEqual(json.loads(done.stdout)["findings"], [])
        done = self.run_pdfmd("a.md", "--dry-run", "--json")
        self.assertNotIn("findings", json.loads(done.stdout))                    # only a check has them


class CalcNames(unittest.TestCase):
    """What the calculator's filter reports about names (pdfmd_lua/calc.lua in check mode) is put on the lines that hold them."""

    REPORT = Source("report.md", None, "---\ntitle: R\n---\n\nIntro `V = 2 + 2`{=} and `W = V * y`{=} and `V = 5`{=}.\n")
    PART_A = Source("parts/10-a.md", None, "# A\n\n::: calc\nRun 1: A = V * zz = {ans:2dp} mL.\n\nV = 7 = {ans}\n:::\n")
    PART_B = Source("parts/60-b.md", None, "# B\n\n```{=calc}\nq = 3\n```\n\n```python\nW = V * y\n```\n\nSo `a + b = {ans}`{=} and `V = 5`{=}.\n")

    def found(self, sources, uses, definitions, ignore=frozenset()):
        return [(problem.file, problem.line, problem.severity, problem.code)
                for problem in lint(sources, calc=(uses, definitions), ignore=ignore)]

    def test_a_use_of_an_undefined_name_is_on_its_line_in_its_part(self):
        uses = [("y", "W = V * y"), ("zz", "Run 1: A = V * zz = {ans:2dp}"), ("a", "a + b = {ans}"), ("b", "a + b = {ans}")]
        problems = [problem for problem in lint([self.REPORT, self.PART_A, self.PART_B], calc=(uses, []))]
        self.assertEqual([(problem.file, problem.line, problem.code) for problem in problems],
                         [("report.md", 5, "calc-undefined"), ("parts/10-a.md", 4, "calc-undefined"),
                          ("parts/60-b.md", 11, "calc-undefined"), ("parts/60-b.md", 11, "calc-undefined")])     # (not the line in the python fence)
        self.assertIn("'y' is not defined for the calculator; give it a value with `y = 2 + 2`{=} somewhere (used in `W = V * y`)",
                      problems[0].message)
        self.assertEqual({problem.severity for problem in problems}, {"error"})
        self.assertTrue(problems[2].message.startswith("'a' ") and problems[3].message.startswith("'b' "))   # one statement, two names

    def test_the_same_text_in_two_places_is_two_places(self):
        source = Source("r.md", None, "`x * 2`{=}\n\ntext\n\n`x * 2`{=}\n")
        found = self.found([source], [("x", "x * 2"), ("x", "x * 2")], [])
        self.assertEqual([line for _, line, _, _ in found], [1, 5])

    def test_a_name_defined_several_times_is_a_note_that_says_where_and_which_one_a_use_sees(self):
        definitions = [("V", "V = 2 + 2", "document"), ("V", "V = 5", "document"), ("V", "V = 7 = {ans}", "document"),
                       ("V", "V = 5", "document")]
        [problem] = lint([self.REPORT, self.PART_A, self.PART_B], calc=([], definitions))
        self.assertEqual((problem.file, problem.line, problem.severity, problem.code), ("report.md", 5, "note", "calc-redefined"))
        self.assertEqual(problem.message, "V is defined 4 times (report.md: line 5 (x2); parts/10-a.md: line 6; parts/60-b.md: line 11); "
                                          "a use below them sees the last one (parts/60-b.md: line 11)")

    def test_constants_count_and_a_name_only_there_is_not_reported(self):
        [problem] = lint([self.REPORT], calc=([], [("V", "V = 1", "constants"), ("V", "V = 2 + 2", "document")]))
        self.assertIn("V is defined 2 times (the constants file; report.md: line 5)", problem.message)
        self.assertEqual(lint([self.REPORT], calc=([], [("V", "V = 1", "constants"), ("V", "V = 2", "constants")])), [])

    def test_the_ignore_codes_and_the_directive_work_for_them_too(self):
        uses = [("y", "W = V * y")]
        self.assertEqual(self.found([self.REPORT], uses, [], frozenset({"calc-undefined"})), [])
        silenced = Source("r.md", None, "<!-- pdfmd-check: ignore calc-undefined -->\n`W = V * y`{=}\n")
        self.assertEqual(self.found([silenced], uses, []), [])
        self.assertEqual(len(self.found([Source("r.md", None, "`W = V * y`{=}\n")], uses, [])), 1)

    def test_a_place_that_cannot_be_found_is_still_reported(self):
        [problem] = lint([self.REPORT], calc=([("q", "nowhere to be seen")], []))
        self.assertEqual((problem.file, problem.line, problem.code), ("report.md", 0, "calc-undefined"))


@needs_pandoc(3, 1, 3)
class CalcCheck(unittest.TestCase):
    """`pdfmd FILE --check` on a document with a calculator: Pandoc runs the filter once, only when a calculator is there."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-calc-check-"))
        self.addCleanup(shutil.rmtree, self.directory, True)
        (self.directory / "parts").mkdir()
        (self.directory / "report.md").write_text(
            "---\ntitle: R\npdfmd-options:\n  parts: auto\n---\n\nIntro `V = 2 + 2`{=} and `W = V * y`{=}.\n", encoding="utf-8")
        (self.directory / "parts" / "10-a.md").write_text(
            "# A\n\n::: calc\nRun 1: A = V * zz = {ans:2dp} mL.\n\nV = 7 = {ans}\n:::\n", encoding="utf-8")
        (self.directory / "parts" / "60-b.md").write_text("# B\n\nSo `a + b = {ans}`{=} and `V = 5`{=}.\n", encoding="utf-8")

    def check(self, *arguments, folder=None):
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], cwd=folder or self.directory,
                              capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": ""})

    def test_undefined_names_and_a_name_defined_often_are_reported_in_document_order(self):
        done = self.check("report.md", "--check")
        lines = done.stdout.replace("\\", "/").splitlines()       # (Windows prints parts\10-a.md)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual([line.split(": ")[0] for line in lines[:-1]],
                         ["report.md:7", "report.md:7", "parts/10-a.md:4", "parts/60-b.md:3", "parts/60-b.md:3"])
        self.assertIn("report.md:7: error: 'y' is not defined for the calculator", lines[0])
        self.assertIn("report.md:7: note: V is defined 3 times (report.md: line 7; parts/10-a.md: line 6; parts/60-b.md: line 3); "
                      "a use below them sees the last one (parts/60-b.md: line 3)  [calc-redefined]", lines[1])
        self.assertIn("parts/10-a.md:4: error: 'zz' is not defined", lines[2])
        self.assertIn("'a' is not defined", lines[3])
        self.assertIn("'b' is not defined", lines[4])
        self.assertEqual(lines[-1], "CHECK  report.md and 2 part(s): 4 error(s), 1 note(s)")

    def test_a_normal_build_says_nothing_about_a_name_that_is_defined_often(self):
        (self.directory / "parts" / "10-a.md").write_text("# A\n\nRun `V = 7`{=}.\n", encoding="utf-8")
        built = self.check("report.md", "--to", "latex", "-o", "out.tex", "--no-backup", "--no-stamp")
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        said = built.stdout + built.stderr
        self.assertNotIn("times", said)                                   # (the WARNs about y, a and b are the build's own, as before)
        self.assertNotIn("redefined", said)
        self.assertNotIn("V is defined", said)

    def test_a_note_alone_does_not_fail_even_with_strict(self):
        (self.directory / "report.md").write_text(
            "---\ntitle: R\npdfmd-options:\n  parts: auto\n---\n\n`V = 2`{=}\n", encoding="utf-8")
        (self.directory / "parts" / "10-a.md").write_text("# A\n\n`V = 3`{=}\n", encoding="utf-8")
        (self.directory / "parts" / "60-b.md").write_text("# B\n\nOK\n", encoding="utf-8")
        done = self.check("report.md", "--check", "--strict")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("1 note(s)", done.stdout)
        self.assertNotIn("error", done.stdout.split("CHECK")[-1])
        ignored = self.check("report.md", "--check", "--check-ignore", "calc-redefined")
        self.assertIn("no problems", ignored.stdout)

    def test_a_document_without_a_calculator_never_starts_pandoc(self):
        (self.directory / "plain.md").write_text("---\ntitle: P\n---\n\nA `code` span and {braces}.\n", encoding="utf-8")
        bin_dir = self.directory / "bin"
        bin_dir.mkdir()
        marker = self.directory / "pandoc-ran"
        wrapper = bin_dir / "pandoc"
        wrapper.write_text(f"#!/bin/sh\ntouch '{marker}'\nexec '{shutil.which('pandoc')}' \"$@\"\n", encoding="utf-8")
        wrapper.chmod(0o755)
        if os.name == "nt":
            self.skipTest("a shell wrapper stands in for Pandoc")
        env = {**os.environ, "PDFMD_CONFIG": "", "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "plain.md", "--check"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertIn("no problems", done.stdout)
        self.assertFalse(marker.exists(), "Pandoc was started for a document with no calculator")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "report.md", "--check"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertTrue(marker.exists())                                      # with one it is started once for the whole document
        self.assertEqual(wrapper.read_text(encoding="utf-8").count("touch"), 1)

    def test_calc_off_and_a_missing_pandoc_leave_names_alone(self):
        off = self.check("report.md", "--check", "--no-calc")
        self.assertIn("no problems", off.stdout, off.stdout + off.stderr)
        empty = self.directory / "empty"
        empty.mkdir()
        environment = {**os.environ, "PDFMD_CONFIG": "", "PATH": str(empty), **hidden_tools(empty)}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "report.md", "--check"], cwd=self.directory,
                              capture_output=True, text=True, encoding="utf-8", env=environment)
        self.assertIn("NOTE  --check: the names of the calculator are not checked without Pandoc", done.stderr)
        self.assertIn("no problems", done.stdout)



if __name__ == "__main__":
    unittest.main()
