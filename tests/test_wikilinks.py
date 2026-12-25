"""`[[Note|alias]]` written as the text Obsidian shows (entry 3ee, v3.32.26), and `<u>` underlined in every writer."""

from __future__ import annotations

import json
import os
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
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

from pandoc_support import needs_pandoc  # noqa: E402
from pdfmd_obsidian import wikilinks_as_text  # noqa: E402


class Transform(unittest.TestCase):
    def text(self, source):
        return wikilinks_as_text(source).text

    def test_the_name_the_alias_and_the_heading_as_obsidian_shows_them(self):
        self.assertEqual(self.text("a [[Some note]] b"), "a Some note b")
        self.assertEqual(self.text("a [[Some note|an alias]] b"), "a an alias b")
        self.assertEqual(self.text("a [[Some note#Heading]] b"), "a Some note > Heading b")
        self.assertEqual(self.text("a [[#Heading]] b"), "a Heading b")
        self.assertEqual(self.text("a [[folder/Note#H|shown]] b"), "a shown b")
        self.assertEqual(wikilinks_as_text("[[a]] [[b]]").count, 2)

    def test_a_pipe_escaped_for_a_table_is_still_the_bar(self):
        self.assertEqual(self.text("| [[Note\\|alias]] |"), "| alias |")

    def test_a_colon_in_the_target_keeps_the_marker_but_aliases_and_anchors_allow_it(self):
        for marker in ("[[fullcite:key]]", "[[fullcite:key|shown]]", "[[name:key#Heading]]", "[[name:key^block]]"):
            with self.subTest(marker=marker):
                self.assertEqual(self.text(marker), marker)
        self.assertEqual(self.text("[[Note|Time: 10]]"), "Time: 10")
        self.assertEqual(self.text("[[Note#Time: 10]]"), "Note > Time: 10")
        self.assertEqual(self.text("[[Note^block:one|shown]]"), "shown")

    def test_markdown_in_a_name_is_kept_as_text(self):
        self.assertEqual(self.text("[[a_b*c]]"), "a\\_b\\*c")

    def test_what_is_not_a_wikilink_is_left_alone(self):
        for kept in ("[[_TOC_]]", "[[1]](http://example.org)", "![[picture.png]]", "![[note]]", "[[ ]]", "[[a]][b]",
                     "`[[code]]`", "$[[x]]$", "<!-- [[c]] -->", "```\n[[fenced]]\n```", "---\nt: '[[front]]'\n---\n"):
            with self.subTest(kept=kept):
                self.assertEqual(self.text(kept), kept)


@needs_pandoc(3, 1, 3)
class Build(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-wikilinks-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": str(self.directory / "config"),
                    "APPDATA": str(self.directory / "config")}

    def build(self, text, target, *arguments):
        (self.directory / "n.md").write_text(text, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "n.md", "-t", target, "--no-stamp", *arguments],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.directory, env=self.env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        suffix = {"latex": "tex", "typst": "typ", "markdown": "markdown"}.get(target, target)
        if "-o" in arguments:
            return " ".join((self.directory / arguments[arguments.index("-o") + 1]).read_text(encoding="utf-8").split())
        return " ".join((self.directory / f"n.{suffix}").read_text(encoding="utf-8").split())

    def test_wikilinks_are_text_in_the_pdfmd_flavour_and_literal_in_pandoc(self):
        html = self.build("A [[Note|alias]] and [[Other#Part]].\n", "html")
        self.assertIn("A alias and Other &gt; Part.", html)
        html = self.build("---\npdfmd-options:\n  flavour: pandoc\n---\n\nA [[Note|alias]].\n", "html")
        self.assertIn("[[Note|alias]]", html)

    def test_colon_markers_reach_pandoc_and_user_filters_in_every_flavour(self):
        source = "before\n\n[[marker:key]]\n\n[[Note|Time: 10]]\n\n[[Note]]\n\nafter\n"
        note = self.directory / "n.md"
        note.write_text(source, encoding="utf-8")
        probe = self.directory / "probe.lua"
        probe.write_text('function Pandoc(doc)\n'
                         '  assert(pandoc.utils.stringify(doc):find("[[marker:key]]", 1, true))\n'
                         'end\n', encoding="utf-8")
        for flavour in ("pdfmd", "obsidian", "pandoc", "gfm", "commonmark"):
            with self.subTest(flavour=flavour):
                output = self.directory / "out.md"
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(note), "--to", "md",
                                       "--flavour", flavour, "--lua-filter", str(probe), "-o", str(output)],
                                      cwd=self.directory, env={**self.env, "PDFMD_NO_PROMPT": "1"},
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                text = output.read_text(encoding="utf-8").replace("\\[", "[").replace("\\]", "]")
                self.assertIn("[[marker:key]]", text)
                if flavour in ("pdfmd", "obsidian"):
                    self.assertIn("Time: 10", text)
                    self.assertNotIn("[[Note", text)

    def test_obsidian_resolves_local_and_built_note_links(self):
        (self.directory / "Other Note.md").write_text("## Related {#custom}\n\nText.\n", encoding="utf-8")
        source = ("---\ntitle: Index\n---\n\n"
                  "[[#Local heading]] and [[Other Note#Related|read more]] and [[Other Note]].\n\n"
                  "## Local heading {#local}\n\nHere.\n")
        html = self.build(source, "html", "--flavour", "obsidian")
        self.assertIn('<a href="#local">Local heading</a>', html)
        self.assertIn('<a href="Other%20Note.html#custom">read more</a>', html)
        self.assertIn('<a href="Other%20Note.html">Other Note</a>', html)
        for target, expected in (("latex", r"(?:\\hyperref\[local\]|\\hyperlink\{local\})\{Local heading\}"),
                                 ("typst", r"#link\(<local>\)\[Local heading\]"),
                                 ("markdown", r"\[Local heading\]\(#local\)")):
            with self.subTest(target=target):
                self.assertRegex(self.build(source, target, "--flavour", "obsidian", "-o", f"n.{target}"), expected)

    def test_obsidian_reports_one_missing_note_warning_and_strict_fails(self):
        (self.directory / "n.md").write_text("[[Missing|first]] and [[Missing|second]].\n", encoding="utf-8")
        args = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "n.md", "-t", "html", "--flavour", "obsidian"]
        done = subprocess.run(args, cwd=self.directory, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr.count("wikilink note not found"), 1, done.stderr)
        self.assertIn("<p>first and second.</p>", (self.directory / "n.html").read_text(encoding="utf-8"))
        strict = subprocess.run([*args, "--strict"], cwd=self.directory, env=self.env, capture_output=True, encoding="utf-8")
        self.assertNotEqual(strict.returncode, 0)
        self.assertIn("wikilink note not found", strict.stderr)

    def vault(self, text, *arguments, **files):
        """(the HTML of `vault/n.md` with this text, [(id, message)] of its warnings, exit code); the vault has these files."""
        root = self.directory / "vault"
        (root / ".obsidian").mkdir(parents=True, exist_ok=True)
        for name, content in {"n.md": text, **files.pop("files", {})}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(content, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "n.md", "-t", "html", "--json", "--rewrite",
                               "--no-stamp", "--no-backup", *arguments],
                              cwd=root, env=self.env, capture_output=True, encoding="utf-8")
        warnings = [(entry["id"], entry["message"]) for entry in json.loads(done.stdout)["warnings"]
                    if entry["id"].startswith("wikilink-")]
        output = root / "n.html"
        return " ".join(output.read_text(encoding="utf-8").split()) if output.is_file() else "", warnings, done.returncode

    def test_a_name_that_notes_share_is_told_with_the_candidates(self):
        files = {"a/Note.md": "A.\n", "b/note.md": "B.\n", "c/d/Only.md": "C.\n"}
        html, warnings, _ = self.vault("[[Note]], [[Note|again]], [[note#H]], [[a/Note|chosen]] and [[Only]].\n", files=files)
        self.assertEqual([identifier for identifier, _ in warnings], ["wikilink-note-ambiguous"], warnings)
        self.assertIn("a/Note.md, b/note.md", warnings[0][1])
        self.assertIn("<p>Note, again, note &gt; H, ", html)
        self.assertIn('<a href="a/Note.html">chosen</a>', html)
        self.assertIn('<a href="c/d/Only.html">Only</a>', html)
        _, warnings, code = self.vault("[[Note]]\n", "--strict", files=files)
        self.assertNotEqual(code, 0)

    def test_a_heading_or_block_that_is_not_there_is_told(self):
        files = {"Other.md": "# Title\n\n## Real *one*\n\nText. ^here\n"}
        html, warnings, _ = self.vault("[[Other#Gone]], [[Other#gone|twice]], [[#Nowhere]], [[Other#^none]], [[#^no]].\n\n## Here\n",
                                       files=files)
        self.assertEqual([identifier for identifier, _ in warnings], ["wikilink-heading-missing"] * 4, warnings)
        self.assertIn("heading not found in Other.md: 'Gone'", warnings[0][1])
        self.assertIn("block not found in Other.md: ^none", warnings[2][1])
        self.assertIn("<p>Other &gt; Gone, twice, Nowhere,", html)
        # `Title` is there: it became the note's title, which has no anchor
        html, warnings, _ = self.vault("[[Other#Real one]], [[Other#^here]], [[#Here]], [[Other#Title]].\n\n## Here\n", files=files)
        self.assertEqual(warnings, [])
        self.assertEqual(html.count("<a href="), 3, html)

    def test_a_note_that_cannot_be_read_is_told_once_with_the_reason(self):
        (self.directory / "Out.md").write_text("## H\n", encoding="utf-8")
        private = self.directory / "vault" / "node_modules" / "Kept.md"
        latin = self.directory / "vault" / "Latin.md"
        private.parent.mkdir(parents=True)
        private.write_text("## H\n", encoding="utf-8")
        latin.write_bytes("## Caf\u00e9\n".encode("latin-1"))
        files = {"Fine.md": "## H\n\nText. ^b\n"}
        text = ("[[../Out#H]], [[../Out#^b|twice]], [[../Out]], [[Latin#H]], [[latin#Other]], [[Latin]], [[node_modules/Kept#H]], "
                "[[Fine#H]], [[Fine#^b]].\n\n[[../Out#H]] `[[../Out#H]]`\n")
        html, warnings, code = self.vault(text, files=files)
        self.assertEqual([identifier for identifier, _ in warnings], ["wikilink-note-unread"] * 3, warnings)
        for (_, message), name, reason in zip(warnings, ("Out.md", "Latin.md", "Kept.md"),
                                              ("is outside the vault or folder", "is not UTF-8 text", "in a folder that pdfmd does not read")):
            self.assertRegex(message, f"(?s)n\\.md: a wikilink to a heading or block of .*{name} stays text.*{reason}")
        self.assertEqual(code, 0)
        self.assertIn("<p>../Out &gt; H, twice, <a", html)
        self.assertEqual(html.count("<a href="), 4, html)                 # the links without a heading, and those to Fine
        self.assertNotEqual(self.vault("[[Latin#H]]\n", "--strict")[2], 0)
        self.assertEqual(self.vault("[[Latin#H]]\n", "--strict", "--mute", "wikilink-note-unread")[2], 0)
        self.assertEqual(self.vault("[[Latin]], [[../Out]], [[Fine#H]].\n", "--strict")[1:], ([], 0))

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, "needs file permissions that hold")
    def test_a_note_without_read_permission_is_told(self):
        locked = self.directory / "vault" / "Locked.md"
        locked.parent.mkdir()
        locked.write_text("## H\n", encoding="utf-8")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o600)
        _, warnings, _ = self.vault("[[Locked#H]]\n")
        self.assertEqual([identifier for identifier, _ in warnings], ["wikilink-note-unread"], warnings)
        self.assertIn("its permissions refuse it", warnings[0][1])

    def test_a_heading_left_out_of_a_partial_build_is_not_missing(self):
        html, warnings, code = self.vault("---\ntitle: T\n---\n\n## One\n\n[[#Two]]\n\n## Two\n\nText.\n", files={})
        self.assertEqual((warnings, html.count('href="#two"')), ([], 1))
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "n.md#one", "-t", "html", "--no-stamp"],
                              cwd=self.directory / "vault", env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("wikilink", done.stderr)

    def test_a_file_that_is_no_note_is_linked(self):
        files = {"paper.pdf": "x", "files/My data (1).CSV": "x", "files/deep/plot.png": "x", "a/two.pdf": "x", "b/two.pdf": "x",
                 "paper.md": "A note.\n", ".hidden/secret.pdf": "x"}
        (self.directory / "outside.pdf").write_text("x", encoding="utf-8")
        text = ("[[paper.pdf]], [[paper.pdf#page=3|page 3]], [[my data (1).csv]], [[files/deep/plot.png|plot]], [[plot.png|by name]], "
                "[[paper]], [[two.pdf]], [[gone.pdf]], [[secret.pdf]], [[../outside.pdf]], [[files]].\n")
        html, warnings, _ = self.vault(text, files=files)
        for link in ('<a href="paper.pdf">paper.pdf</a>', '<a href="paper.pdf#page=3">page 3</a>',
                     '<a href="files/My%20data%20%281%29.CSV">my data (1).csv</a>', '<a href="files/deep/plot.png">plot</a>',
                     '<a href="files/deep/plot.png">by name</a>', '<a href="paper.html">paper</a>'):
            self.assertIn(link, html)
        self.assertEqual(html.count("<a href="), 6, html)
        self.assertEqual([identifier for identifier, _ in warnings],
                         ["wikilink-note-ambiguous"] + ["wikilink-note-missing"] * 4, warnings)
        self.assertIn("a/two.pdf, b/two.pdf", warnings[0][1])
        (self.directory / "out").mkdir()
        (self.directory / "vault" / "n.html").unlink()       # beside the note it would be this build's HTML template
        self.vault(text, "-o", "../out/n.html", files=files)
        self.assertIn('href="../vault/paper.pdf"', (self.directory / "out" / "n.html").read_text(encoding="utf-8"))

    def test_notes_that_are_parts_become_internal_links(self):
        (self.directory / "Later.md").write_text(
            "---\nchapter: 2\n---\n\n## Repeated\n\n[[#Repeated|self]].\n", encoding="utf-8")
        (self.directory / "n.md").write_text(
            "---\nchapter: 1\n---\n\n[[Later|part]] or [[Later#Repeated|section]].\n\n## Repeated\n",
            encoding="utf-8")
        for route in ("route", "patch"):
            with self.subTest(route=route):
                (self.directory / "metadata.yaml").write_text(
                    f"pdfmd-options: {{report-build: {route}}}\n", encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--report", "--flavour",
                                       "obsidian", "-t", "html", "-o", "book.html"],
                                      cwd=self.directory, env=self.env, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                html = " ".join((self.directory / "book.html").read_text(encoding="utf-8").split())
                self.assertRegex(html, r'<a href="#pdfmd-wikilink-[^"]+">part</a>')
                self.assertIn('<a href="#repeated-1">section</a>', html)
                self.assertIn('<a href="#repeated-1">self</a>', html)

    def test_scaffold_links_and_office_bookmarks(self):
        parts = self.directory / "parts"
        parts.mkdir()
        (parts / "other.md").write_text("## Café\n\nPart body.\n", encoding="utf-8")
        source = "---\ntitle: Index\npdfmd-options: {parts: auto, flavour: obsidian}\n---\n\n[[other#Café|Read it]].\n"
        (self.directory / "n.md").write_text(source, encoding="utf-8")
        for target, xml, anchor in (("docx", "word/document.xml", 'w:anchor="_?café"'),
                                     ("odt", "content.xml", 'xlink:href="#_?café"')):
            with self.subTest(target=target):
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "n.md", "-t", target],
                                      cwd=self.directory, env=self.env, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                with zipfile.ZipFile(self.directory / f"n.{target}") as archive:
                    self.assertRegex(archive.read(xml).decode("utf-8"), anchor)

    def test_underline_is_the_writers_own(self):
        source = "x <u>under</u> and <ins>ins</ins> y\n"
        self.assertIn("<u>under</u>", self.build(source, "html"))
        self.assertIn("\\ul{under}", self.build(source, "latex"))
        self.assertIn("#underline[under]", self.build(source, "typst"))
        html = self.build(source, "html", "--no-markup")
        self.assertIn("<u>under</u>", html)                 # raw HTML is what an HTML build keeps either way
        self.assertIn("under", self.build(source, "latex", "--no-markup"))
        self.assertNotIn("\\ul{", self.build(source, "latex", "--no-markup"))


if __name__ == "__main__":
    unittest.main()
