"""Flat Markdown (`--to gfm`, v3.26.3): the settings, the Lua filter through Pandoc, and the real command line."""

from __future__ import annotations

import json
import os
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
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
import pdfmd_flat  # noqa: E402
from pandoc_support import CROSSREF_USABLE, needs_pandoc  # noqa: E402

PANDOC = shutil.which("pandoc")
FLAT_LUA = ROOT / "lib" / "pdfmd_lua" / "flat.lua"
WRITER = pdfmd_flat.writer("gfm", "dollars", pdfmd.pandoc_extensions("gfm")) if PANDOC else "gfm-raw_html"


class Settings(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(pdfmd_flat.settings(None), {"scripts": "unicode", "math": "dollars", "title": True})

    def test_the_command_line_wins_over_the_document(self):
        chosen = pdfmd_flat.settings({"scripts": "html", "title": "no"}, scripts="drop")
        self.assertEqual((chosen["scripts"], chosen["title"]), ("drop", False))

    def test_a_wrong_value_names_the_choices(self):
        with self.assertRaisesRegex(pdfmd_flat.FlatError, "unicode, html, drop, ascii"):
            pdfmd_flat.settings({"scripts": "greek"})
        with self.assertRaisesRegex(pdfmd_flat.FlatError, "not a gfm setting"):
            pdfmd_flat.settings({"colour": "red"})

    def test_the_writer(self):
        both = frozenset({"tex_math_dollars", "tex_math_gfm"})
        self.assertEqual(pdfmd_flat.writer("gfm+raw", "dollars", both), "gfm")
        self.assertEqual(pdfmd_flat.writer("gfm", "dollars", both), "gfm-raw_html+tex_math_dollars-tex_math_gfm")
        self.assertEqual(pdfmd_flat.writer("gfm", "fenced", both), "gfm-raw_html")
        self.assertEqual(pdfmd_flat.writer("gfm", "dollars", frozenset()), "gfm-raw_html")     # an older Pandoc

    def test_text_is_the_plain_writer_and_takes_its_own_option(self):
        self.assertEqual(pdfmd_flat.writer("txt", "dollars", frozenset()), "plain")
        self.assertTrue(pdfmd_flat.is_flat("txt"))
        self.assertTrue(pdfmd_flat.is_family("txt"))
        with self.assertRaisesRegex(pdfmd_flat.FlatError, "pdfmd-options.txt must be a mapping"):
            pdfmd_flat.settings("no", target="txt")

    def test_the_two_targets(self):
        self.assertTrue(pdfmd_flat.is_flat("GFM"))
        self.assertFalse(pdfmd_flat.is_flat("gfm+raw"))
        self.assertTrue(pdfmd_flat.is_family("gfm+raw"))
        self.assertFalse(pdfmd_flat.is_family("html"))


@needs_pandoc(3, 1, 3)
class Filter(unittest.TestCase):
    """flat.lua itself, run by Pandoc on hand-written Markdown (captions as pandoc-crossref would have written them)."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-flat-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def flatten(self, text: str, scripts: str = "unicode", title: bool = True, *extra: str) -> tuple[str, str]:
        source = self.directory / "doc.md"
        source.write_text(text, encoding="utf-8")
        config = "pdfmd-flat=" + json.dumps({"scripts": scripts, "title": title})
        result = subprocess.run([PANDOC, str(source), "-V", config, "--lua-filter", str(FLAT_LUA),
                                 "-t", WRITER, "--wrap=none", *extra], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout, result.stderr

    def test_unicode_scripts_with_a_fallback(self):
        out, _ = self.flatten("H~2~O, x^2^, Na~2~CO~3~, CO~3~^2-^, Q^q+z^ and e^iπ^.\n")
        self.assertIn("H₂O, x², Na₂CO₃, CO₃²⁻, Q^(q+z)", out)
        self.assertNotIn("<su", out)

    def test_script_modes(self):
        text = "H~2~O and x^2^ and Q^q+z^\n"
        self.assertIn("H<sub>2</sub>O and x<sup>2</sup> and Q<sup>q+z</sup>", self.flatten(text, "html")[0])
        self.assertIn("H2O and x2 and Qq+z", self.flatten(text, "drop")[0])
        self.assertIn("H_2O and x^2 and Q^(q+z)", self.flatten(text, "ascii")[0])

    def test_captions_become_bold_text_above_a_table_and_below_a_figure(self):
        out, _ = self.flatten("| a | b |\n|---|---|\n| 1 | 2 |\n\n: Table 1: Moles {#tbl:m}\n\n"
                              "![Figure 2: A fig](x.png){#fig:a width=50%}\n", title=False)
        self.assertLess(out.index("**Table 1.** Moles"), out.index("| a "))
        self.assertGreater(out.index("**Figure 2.** A fig"), out.index("![Figure 2: A fig](x.png)"))
        self.assertNotIn("{#", out)
        self.assertNotIn("<", out)

    def test_a_caption_without_a_number_is_emphasis(self):
        out, _ = self.flatten("| a |\n|---|\n| 1 |\n\n: Just words\n", title=False)
        self.assertIn("*Just words*", out)

    def test_a_translated_label_is_split_at_its_number(self):
        out, _ = self.flatten("| a |\n|---|\n| 1 |\n\n: Таблица 3: Данные\n", title=False)
        self.assertIn("**Таблица 3.** Данные", out)

    def test_a_table_markdown_cannot_hold_is_html_and_counted(self):
        out, err = self.flatten("+---+-----+\n| a | b   |\n+===+=====+\n| x | - l1 |\n|   | - l2 |\n+---+-----+\n\n: Cap\n",
                                title=False)
        self.assertIn("<table", out)
        self.assertIn("too rich for a Markdown table", err)

    def test_a_simple_table_stays_a_pipe_table(self):
        out, err = self.flatten("| a | b |\n|---|---|\n| 1 | 2 |\n", title=False)
        self.assertIn("| a   | b   |", out)
        self.assertNotIn("too rich", err)

    def test_divisions_spans_and_attributes_are_gone(self):
        out, _ = self.flatten('::: {.note #n}\nA [small]{.smallcaps} and [span]{#s .c} here.\n:::\n\n'
                              '# Head {#h .unnumbered}\n\n``` {.python .numberLines #c}\nprint(1)\n```\n', title=False)
        self.assertNotIn("<", out)
        self.assertNotIn("{", out)
        self.assertIn("A small and span here.", out)
        self.assertIn("``` python", out)

    def test_definition_lists_and_line_blocks(self):
        out, _ = self.flatten("Term\n: The definition\n\n| line one\n| line two\n", title=False)
        self.assertIn("**Term**", out)
        self.assertIn("The definition", out)
        self.assertNotIn(":   ", out)
        self.assertIn("line one\\\nline two", out)

    def test_links_to_vanished_anchors_become_text_and_headings_get_github_slugs(self):
        out, _ = self.flatten("# Alpha {#sec:a}\n\nSee [the start](#sec:a), [gone](#fig:x) and [web](https://example.org/).\n",
                              title=False)
        self.assertIn("[the start](#alpha)", out)
        self.assertIn("See [the start](#alpha), gone and [web](https://example.org/).", out)

    def test_title_reserves_slug_before_duplicate_headings(self):
        text = "---\ntitle: Alpha\n---\n\n# Alpha {#first}\n\n# Alpha {#second}\n\n[Go](#second)\n"
        out, _ = self.flatten(text)
        self.assertEqual(out.count("# Alpha"), 3)
        self.assertIn("[Go](#alpha-2)", out)
        out, _ = self.flatten(text, title=False)
        self.assertIn("[Go](#alpha-1)", out)

    def test_section_numbers_are_written_into_the_headings(self):
        out, _ = self.flatten("# One\n\n## Two\n\n# Three {.unnumbered}\n\n# Four\n", "unicode", False,
                              "--number-sections")
        self.assertIn("# 1 One", out)
        self.assertIn("## 1.1 Two", out)
        self.assertIn("# Three", out)
        self.assertIn("# 2 Four", out)

    def test_the_title_block(self):
        out, _ = self.flatten("---\ntitle: The Title\nauthor: [A One, B Two]\ndate: 2026-10-09\nabstract: Short.\n---\n\nBody.\n")
        self.assertTrue(out.startswith("# The Title\n\n*A One, B Two — 2026-10-09*\n\n**Abstract.** Short.\n\nBody."), out)
        self.assertNotIn("Title", self.flatten("---\ntitle: The Title\n---\n\nBody.\n", title=False)[0])

    def test_generated_head_uses_the_body_normalisation_passes(self):
        source = ("---\ntitle: H~2~O\nsubtitle: x^2^\nabstract: |\n"
                  "  H~2~O and [jump](#sec:target).\n\n"
                  "  Term\n  : A definition.\n---\n\n# Target {#sec:target}\n")
        for mode, title, subtitle in (("unicode", "H₂O", "x²"), ("ascii", "H_2O", "x^2"),
                                      ("drop", "H2O", "x2")):
            with self.subTest(mode=mode):
                out, _ = self.flatten(source, mode)
                self.assertTrue(out.startswith("# " + title + "\n"), out)
                self.assertIn("**" + subtitle + "**", out)
                self.assertIn("[jump](#target)", out)
                self.assertIn("**Term**\n\nA definition.", out)
                self.assertNotIn("<sub>", out)

    def test_abstract_keeps_all_paragraphs_and_blocks(self):
        out, _ = self.flatten("---\nabstract: |\n  First *paragraph*.\n\n  Second paragraph.\n\n  - An item\n  - Another item\n---\n\nBody.\n")
        self.assertIn("**Abstract.** First *paragraph*.\n\nSecond paragraph.", out)
        self.assertIn("An item", out)
        self.assertIn("Another item", out)
        self.assertLess(out.index("Another item"), out.index("Body."))

    def test_raw_pieces_nothing_carried_are_counted_not_silent(self):
        out, err = self.flatten("Text.\n\n```{=openxml}\n<w:p/>\n```\n\nand `\\labsetup`{=latex} then.\n", title=False)
        self.assertNotIn("<w:p/>", out)
        self.assertRegex(err, r"WARN  gfm: 1 raw Word XML piece \(e\.g\. <w:p/>\) has no plain-Markdown form")
        self.assertRegex(err, r"1 raw LaTeX piece \(e\.g\. \\labsetup\)")

    def test_numbered_equation_environments_are_unwrapped(self):
        out, _ = self.flatten("---\ntitle: T\n---\n\n$$\\begin{equation}\n\\label{eq:a}\nx = 1\n\\end{equation}$$\n\n"
                              "$$\\begin{align}\na &= b \\nonumber\\\\\nc &= d\n\\end{align}$$\n", title=False)
        self.assertNotIn("\\label", out)
        self.assertNotIn("\\begin{equation}", out)
        self.assertIn("x = 1", out)
        self.assertIn("\\begin{aligned}", out)
        self.assertNotIn("\\nonumber", out)

    def test_math_stays_math(self):
        out, _ = self.flatten("Inline $a_1^2$ and\n\n$$E = mc^2$$\n", title=False)
        self.assertIn("$a_1^2$", out)
        self.assertIn("E = mc^2", out)


TEXT_DOCUMENT = """---
title: Study
subtitle: A sub
author: [A One, B Two]
date: 2026-10-09
abstract: Short abstract.
number-sections: true
bibliography: refs.bib
---

# One {#sec:one}

## Sub *emph*

Visit [the site](https://example.org) or [https://x.org](https://x.org) or [top](#sec:one). H~2~O, x^2^ and X~q+z~.

See @fig:a, @tbl:t and [@doe2020].

![A figure](fig.png){#fig:a}

| A | B |
|---|---|
| 1 | 2 |

: A table {#tbl:t}

<div class="k">

Raw <b>html</b> and \\textbf{tex}.

</div>

Term
:   Definition
"""


@needs_pandoc(3, 1, 3)
class FlatText(unittest.TestCase):
    """`--to txt`: the same pipeline as flat Markdown, written by Pandoc's plain writer (v3.26.7)."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-flat-txt-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"]}

    def run_pdfmd(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=self.env)

    def write(self, name: str, text: str) -> Path:
        path = self.directory / name
        path.write_text(text, encoding="utf-8")
        return path

    def build(self, *extra: str) -> str:
        self.write("refs.bib", "@article{doe2020, author={Doe, Jane}, title={A Title}, journal={J}, year={2020}}\n")
        self.write("doc.md", TEXT_DOCUMENT)
        result = self.run_pdfmd("doc.md", "--to", "txt", *extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return (self.directory / "doc.txt").read_text(encoding="utf-8")

    def test_title_headings_links_captions_and_notation(self):
        text = self.build()
        self.assertTrue(text.startswith("Study\n=====\n\nA sub\n\nA One, B Two — 2026-10-09\n\nAbstract. Short abstract.\n"), text)
        self.assertIn("1 One\n=====\n", text)
        self.assertIn("1.1 Sub emph\n------------\n", text)
        self.assertIn("the site <https://example.org>", text)
        self.assertIn("https://x.org", text)
        self.assertNotIn("<https://x.org>", text)              # the words are the address
        self.assertIn("top.", text)                           # a link to a heading is its words
        self.assertIn("H₂O, x² and X_(q+z).", " ".join(text.split()))
        if CROSSREF_USABLE:
            self.assertIn("[Figure 1. A figure]", text)
            self.assertIn("Table 1. A table\n", text)
        else:                                                 # no numbers, and no {#tbl:t} left (Pandoc 3.1.3)
            self.assertIn("[A figure]", text)
            self.assertIn("A table\n", text)
        self.assertIn("(Doe 2020)", text)
        self.assertIn("Raw html and tex.", text)
        self.assertNotIn("{#", text)
        self.assertNotIn("**", text)
        self.assertNotIn("<b>", text)

    def test_scripts_option_and_document_option(self):
        self.assertIn("H_2O", self.build("--gfm-scripts", "ascii"))
        self.assertIn("H2O", self.build("--gfm-scripts", "drop"))
        self.assertIn("H₂O", self.build("--gfm-scripts", "html"))          # nothing to hold <sub> in: unicode

    def test_dash_o_dot_txt_is_flat_text_and_plain_is_pandocs_own(self):
        self.write("refs.bib", "")
        self.write("doc.md", "---\ntitle: T\n---\n\nSee [it](https://example.org).\n")
        self.assertEqual(self.run_pdfmd("doc.md", "-o", "a.txt").returncode, 0)
        self.assertIn("it <https://example.org>", (self.directory / "a.txt").read_text(encoding="utf-8"))
        self.assertEqual(self.run_pdfmd("doc.md", "--to", "plain", "-o", "b.txt").returncode, 0)
        own = (self.directory / "b.txt").read_text(encoding="utf-8")
        self.assertNotIn("example.org", own)
        self.assertNotIn("=", own)

    def test_a_text_file_never_replaces_its_source(self):
        source = self.write("doc.txt", "---\ntitle: T\n---\n\nText.\n")
        result = self.run_pdfmd("doc.txt", "--to", "txt", "-f", "markdown")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(source.read_text(encoding="utf-8"), "---\ntitle: T\n---\n\nText.\n")

    def test_wrapping_is_pandocs_and_columns_are_honoured(self):
        self.write("doc.md", "---\ntitle: T\n---\n\n" + "word " * 40 + "\n")
        self.assertEqual(self.run_pdfmd("doc.md", "--to", "txt").returncode, 0)
        lines = (self.directory / "doc.txt").read_text(encoding="utf-8").splitlines()
        self.assertTrue(all(len(line) <= 72 for line in lines))
        self.assertEqual(self.run_pdfmd("doc.md", "--to", "txt", "--columns=30").returncode, 0)
        narrow = (self.directory / "doc.txt").read_text(encoding="utf-8").splitlines()
        self.assertTrue(all(len(line) <= 30 for line in narrow), narrow)


@needs_pandoc(3, 1, 3)
class CommandLine(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-flat-cli-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"]}

    def test_generated_title_and_abstract_receive_inline_and_block_passes(self):
        source = self.write("head.md", "---\ntitle: H~2~O\nsubtitle: x^2^\nabstract: |\n"
                            "  H~2~O and [jump](#sec:target).\n\n"
                            "  Term\n  : A definition.\n---\n\n"
                            "# Target {#sec:target}\n\nH~2~O and [jump](#sec:target).\n")
        for target in ("gfm", "txt"):
            with self.subTest(target=target):
                env = {**self.env, "PDFMD_NO_PROMPT": "1",
                       "XDG_CONFIG_HOME": str(self.directory / "config"),
                       "XDG_CACHE_HOME": str(self.directory / "cache"),
                       "XDG_DATA_HOME": str(self.directory / "data")}
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), str(source),
                                       "--to", target, "-o", "head.out", "--no-stamp", "--no-backup"],
                                      cwd=self.directory, env=env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                out = (self.directory / "head.out").read_text(encoding="utf-8")
                self.assertEqual(out.count("H₂O"), 3, out)
                self.assertIn("x²", out)
                self.assertNotIn("<sub>", out)
                self.assertNotIn("#sec:target", out)
                if target == "gfm":
                    self.assertEqual(out.count("[jump](#target)"), 2, out)
                    self.assertIn("**Term**\n\nA definition.", out)
                else:
                    self.assertEqual(out.count("jump."), 2, out)
                    self.assertIn("Term", out)
                    self.assertIn("A definition.", out)

    def test_multiblock_abstract_survives_gfm_and_text_builds(self):
        for target in ("gfm", "txt"):
            for abstract in ("  First *paragraph*.\n\n  Second paragraph.\n\n  - List item\n\n  Third paragraph.\n",
                             "  - Leading item\n\n  Later paragraph.\n"):
                with self.subTest(target=target, abstract=abstract):
                    source = self.directory / "abstract.md"
                    source.write_text("---\ntitle: Abstract test\nabstract: |\n" + abstract + "---\n\nBody.\n", encoding="utf-8")
                    env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                           "XDG_CONFIG_HOME": str(self.directory / "config"),
                           "XDG_CACHE_HOME": str(self.directory / "cache"), "XDG_DATA_HOME": str(self.directory / "data")}
                    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(source),
                                           "--to", target, "-o", "abstract.out"], cwd=self.directory, env=env,
                                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    out = (self.directory / "abstract.out").read_text(encoding="utf-8")
                    self.assertEqual(out.count("Abstract."), 1)
                    if "First" in abstract:
                        parts = ("First", "Second", "List item", "Third", "Body.")
                    else:
                        parts = ("Leading item", "Later paragraph.", "Body.")
                    for part in parts:
                        self.assertIn(part, out)
                    positions = [out.index(part) for part in parts]
                    self.assertEqual(positions, sorted(positions))

    def run_pdfmd(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=self.env)

    def write(self, name: str, text: str) -> Path:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_the_output_sits_beside_the_source_and_never_over_it(self):
        source = self.write("doc.md", "---\ntitle: T\n---\n\nH~2~O and <b>bold</b>.\n")
        result = self.run_pdfmd("doc.md", "--to", "gfm")
        self.assertEqual(result.returncode, 0, result.stderr)
        flat = (self.directory / "doc.gfm.md").read_text(encoding="utf-8")
        self.assertIn("# T", flat)
        self.assertIn("H₂O and **bold**.", flat)
        self.assertIn("title: T", source.read_text(encoding="utf-8"))

    def test_another_markdown_writer_refuses_to_replace_its_source(self):
        source = self.write("doc.md", "# Hi\n\nText.\n")
        result = self.run_pdfmd("doc.md", "--to", "markdown")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("is the source itself", result.stdout + result.stderr)
        self.assertEqual(source.read_text(encoding="utf-8"), "# Hi\n\nText.\n")

    def test_the_name_notes_gfm_md_is_flat_markdown_and_notes_md_alone_is_not(self):
        self.write("doc.md", "---\ntitle: T\n---\n\nH~2~O.\n")
        self.assertEqual(self.run_pdfmd("doc.md", "-o", "notes.gfm.md").returncode, 0)
        self.assertIn("H₂O", (self.directory / "notes.gfm.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_pdfmd("doc.md", "-o", "notes.md").returncode, 0)
        self.assertIn("H~2~O", (self.directory / "notes.md").read_text(encoding="utf-8"))

    def test_gfm_raw_is_pandocs_own_writer(self):
        self.write("doc.md", "---\ntitle: T\n---\n\nH~2~O.\n")
        result = self.run_pdfmd("doc.md", "--to", "gfm+raw", "-o", "own.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("H<sub>2</sub>O", (self.directory / "own.md").read_text(encoding="utf-8"))

    def test_csv_blocks_includes_and_raw_pieces_are_carried_over(self):
        self.write("data.csv", "Name,Mass\nWater,18.02\n")
        self.write("doc.md", '''---
title: T
---

::: {.csv file="data.csv"}
:::

<div class="x">

Raw <b>html</b> and \\textbf{tex}.

</div>
''')
        result = self.run_pdfmd("doc.md", "--to", "gfm")
        self.assertEqual(result.returncode, 0, result.stderr)
        flat = (self.directory / "doc.gfm.md").read_text(encoding="utf-8")
        self.assertIn("| Water | 18.02 |", flat)
        self.assertIn("Raw **html** and **tex**.", flat)
        self.assertNotIn(":::", flat)
        self.assertNotIn("<div", flat)

    def test_images_written_elsewhere_get_a_note(self):
        self.write("doc.md", "---\ntitle: T\n---\n\n![a](fig.png)\n")
        (self.directory / "out").mkdir()
        elsewhere = self.run_pdfmd("doc.md", "--to", "gfm", "-o", "out/doc.md", "--verbose")
        self.assertIn("relative to ITS folder", elsewhere.stdout + elsewhere.stderr)
        beside = self.run_pdfmd("doc.md", "--to", "gfm", "--verbose")
        self.assertNotIn("relative to ITS folder", beside.stdout + beside.stderr)

    def test_scripts_option_and_document_option(self):
        self.write("doc.md", "---\ntitle: T\n---\n\nH~2~O.\n")
        self.assertEqual(self.run_pdfmd("doc.md", "--to", "gfm", "--gfm-scripts", "ascii", "-o", "a.md").returncode, 0)
        self.assertIn("H_2O", (self.directory / "a.md").read_text(encoding="utf-8"))
        self.write("opt.md", "---\ntitle: T\npdfmd-options:\n  gfm:\n    scripts: drop\n---\n\nH~2~O.\n")
        self.assertEqual(self.run_pdfmd("opt.md", "--to", "gfm", "-o", "b.md").returncode, 0)
        self.assertIn("H2O", (self.directory / "b.md").read_text(encoding="utf-8"))
        bad = self.write("bad.md", "---\npdfmd-options:\n  gfm: {scripts: greek}\n---\n\nx\n")
        result = self.run_pdfmd(bad.name, "--to", "gfm", "-o", "c.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unicode, html, drop, ascii", result.stdout + result.stderr)

    def test_a_part_keeps_the_numbers_of_the_whole(self):
        self.write("report.md", "---\ntitle: P\npdfmd-options:\n  parts: auto\n---\n")
        self.write("parts/10-one.md", "# One\n\nText.\n")
        self.write("parts/20-two.md", "# Two\n\nText.\n")
        result = self.run_pdfmd("report.md", "--to", "gfm")
        self.assertEqual(result.returncode, 0, result.stderr)
        flat = (self.directory / "report.gfm.md").read_text(encoding="utf-8")
        self.assertLess(flat.index("# One"), flat.index("# Two"))


def _can_draw_latex() -> bool:
    if not (shutil.which("lualatex") and shutil.which("pdftocairo") and shutil.which("kpsewhich")):
        return False
    found = subprocess.run(["kpsewhich", "standalone.cls", "tikz.sty"], capture_output=True, text=True, encoding="utf-8").stdout.split()
    return len(found) == 2


@needs_pandoc(3, 1, 3)
@unittest.skipUnless(_can_draw_latex(), "needs lualatex with standalone and tikz, and poppler's pdftocairo")
class Pictures(unittest.TestCase):
    """Raw LaTeX pictures become SVG files beside the output, drawn with the document's own preamble."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-flat-pic-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        (self.directory / "doc.md").write_text("""---
title: Pics
header-includes: |
  \\usepackage{xcolor}
  \\newcommand{\\mydot}{\\textcolor{red}{$\\bullet$}}
---

Before.

\\begin{tikzpicture}
\\draw (0,0) circle (1cm);
\\node at (0,0) {\\mydot};
\\end{tikzpicture}

then a broken one:

\\begin{tikzpicture}
\\draw \\undefinedmacro;
\\end{tikzpicture}

After.
""", encoding="utf-8")

    def test_a_tikz_picture_becomes_an_svg_and_a_broken_one_is_reported(self):
        env = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"]}
        result = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", "gfm"], capture_output=True,
                                text=True, encoding="utf-8", cwd=self.directory, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        flat = (self.directory / "doc.gfm.md").read_text(encoding="utf-8")
        files = sorted(path.name for path in (self.directory / "doc.gfm_files").iterdir())
        self.assertEqual(len(files), 1, files)
        self.assertTrue(files[0].endswith(".svg"))
        self.assertIn(f"![](doc.gfm_files/{files[0]})", flat)
        self.assertIn("then a broken one:", flat)
        self.assertIn("After.", flat)
        self.assertRegex(result.stdout + result.stderr, r"WARN  raw: a LaTeX picture could not be drawn \(! Undefined control sequence")


if __name__ == "__main__":
    unittest.main()
