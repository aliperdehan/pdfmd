"""Obsidian note transclusion through the host document's normal readers."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from pandoc_support import needs_pandoc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402


class NativeNoteEmbeds(unittest.TestCase):
    def test_native_renderer_gets_note_body_and_preserves_literal_markers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            note = root / "Note.md"
            note.write_bytes(b"---\r\ntitle: ForeignTitle\r\n---\r\n\r\n- NestedList.\r\n")
            source = root / "host.md"
            text = "---\nflavour: obsidian\n---\n\nHost.\n\n![[Note]]\n\n`![[Note]]`\n"
            source.write_text(text, encoding="utf-8")
            prepared = pdfmd.obsidian_source(text, source, native=True)
            native, _ = pdfmd.normalise_gfm(prepared, "inkmd", source_path=source)
            self.assertIn("- NestedList.", native.text)
            self.assertIn("`![[Note]]`", native.text)
            self.assertNotIn("ForeignTitle", native.text)


@needs_pandoc(3, 1, 3)
class NoteEmbeds(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.document = self.write("vault/host.md", "")
        (self.root / "vault" / ".obsidian").mkdir()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def build(self, text, flavour="obsidian", *args, diagnostic_ids=("note-embed-unresolved",)):
        self.document.write_text(text, encoding="utf-8")
        output = self.root / "result.html"
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(self.document),
                               "--flavour", flavour, "--to", "html", "-o", str(output),
                               "--rewrite", "--no-stamp", "--no-backup", "--json", *args],
                              env={**os.environ, "PDFMD_NO_SOFFICE": "1", "PDFMD_CALIBRE": ""},
                              capture_output=True, encoding="utf-8", timeout=60, cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        record = json.loads(done.stdout)
        diagnostics = [dict(entry, level=level, message=entry.get("message", entry.get("text")))
                       for level, key in (("warning", "warnings"), ("note", "notes"))
                       for entry in record[key] if entry["id"] in diagnostic_ids]
        return output.read_text(encoding="utf-8"), diagnostics

    def test_whole_note_heading_and_inline_or_standalone_block(self):
        self.write("vault/whole.md", "---\ntitle: ForeignTitle\n---\n\nWholeParagraph.\n\n![[near]]\n")
        self.write("vault/nested/near.md", "NestedParagraph.\n")
        self.write("vault/select.md", "## Excluded\n\nBeforeSection.\n\nSelected section\n---\n\n"
                   "SelectedParagraph.\n\n### Descendant\n\nChildParagraph.\n\n"
                   "## Sibling\n\nAfterSection.\n\n"
                   "First line of block\nSecond line with target. ^chosen\n\nOtherParagraph.\n\n"
                   "StandaloneBlock.\n\n^standalone\n")
        html, warnings = self.build("Host.\n\n![[whole]]\n\n![[select#SELECTED SECTION]]\n\n"
                                    "![[select.md#^chosen]]\n\n![[select#^standalone]]\n")
        self.assertEqual(warnings, [])
        for word in ("WholeParagraph", "NestedParagraph", "SelectedParagraph", "Descendant", "ChildParagraph",
                     "First line of block", "Second line with target", "StandaloneBlock"):
            self.assertIn(word, html)
        for word in ("ForeignTitle", "BeforeSection", "AfterSection", "OtherParagraph", "^chosen", "^standalone"):
            self.assertNotIn(word, html)

    def test_comment_switches_across_callouts_embeds_wikilinks_code_and_tables(self):
        self.write("vault/Direct.md",
                   "## Direct %%heading-percent%% <!-- heading-html -->\n\n"
                   "Direct body %%embed-percent%% <!-- embed-html -->\n\n"
                   "```text\n%%embed-code%% <!-- embed-code-html -->\n```\n\n"
                   "| A | B |\n| --- | --- |\n| x %%table-percent | tail%% | y <!-- table-html | tail --> |\n")
        linked = self.write("vault/Linked.md", "## Linked\n\n![[Target]]\n")
        self.write("vault/Target.md", "## Target %%wiki-percent%% <!-- wiki-html -->\n\nVisible target\n")
        self.write("vault/Hidden.md", "HIDDEN-BODY\n")
        host = self.document
        source = (
            "---\npdfmd-options: {comment-blocks: true}\n---\n\n"
            "> [!note] A callout\n>\n> Visible %%callout-percent%% <!-- callout-html -->\n>\n"
            "> %%\n> callout-multiline\n> %%\n>\n> After comment\n\n"
            "![[Direct#Direct]]\n\n[[Linked#Target|Deep link]]\n\n"
            "%% ![[Hidden]] %%\n\n<!-- ![[Hidden]] -->\n\n"
            "Code `%%inline-code%% <!-- inline-code-html -->`\n\n"
            "::: comment\nINERT-BODY ![[Hidden]]\n:::\n"
        )
        for strip, show in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(strip=strip, show=show):
                flags = (["--strip-comments"] if strip else []) + (["--show-comments"] if show else [])
                html, warnings = self.build(source, "obsidian", "--wikilink-embed-depth", "1", *flags)
                self.assertEqual(warnings, [])
                for marker in ("Direct body", "After comment", "%%embed-code%%", "embed-code-html",
                               "%%inline-code%%", "inline-code-html", "<table>"):
                    self.assertIn(marker, html)
                for marker in ("HIDDEN-BODY", "INERT-BODY", "&gt; callout-multiline"):
                    self.assertNotIn(marker, html)
                for marker in ("callout-percent", "callout-multiline", "embed-percent", "table-percent"):
                    self.assertEqual(marker in html, show and not strip, marker)
                for marker in ("callout-html", "embed-html", "table-html"):
                    self.assertEqual(marker in html, not strip, marker)
                self.document = linked
                try:
                    target_html, warnings = self.build("## Linked\n\n![[Target]]\n", "obsidian", *flags)
                finally:
                    self.document = host
                self.assertEqual(warnings, [])
                heading = re.search(r'<h2 id="([^"]+)">Target', target_html)
                self.assertIsNotNone(heading, target_html)
                self.assertIn(f'href="vault/Linked.html#{heading[1]}">Deep link</a>', html)

    def test_unresolved_markers_are_literal_with_one_reason_each(self):
        self.write("vault/a/Same.md", "FirstMatch\n")
        self.write("vault/b/Same.md", "SecondMatch\n")
        self.write("vault/select.md", "## Section\n\nParagraph.\n")
        self.write("vault/Cycle.md", "InsideCycle.\n\n![[Cycle]]\n")
        self.write("vault/large.md", "LargeBody " * 60)
        text = ("---\npdfmd-options: {embed-max-bytes: 100}\n---\n\nVisible.\n\n"
                "![[Missing]]\n\n![[Same]]\n\n![[select#Absent]]\n\n![[select#^lost]]\n\n"
                "![[Cycle]]\n\n![[large]]\n")
        html, warnings = self.build(text)
        expected = {"![[Missing]]": "no note", "![[Same]]": "ambiguous", "![[select#Absent]]": "heading",
                    "![[select#^lost]]": "block", "![[Cycle]]": "cycle", "![[large]]": "embed-max-bytes"}
        self.assertEqual(len(warnings), len(expected), warnings)
        for marker, reason in expected.items():
            with self.subTest(marker=marker):
                self.assertIn(marker, html)
                self.assertTrue(any(marker in entry["message"] and reason in entry["message"] for entry in warnings))
        self.assertIn("InsideCycle", html)
        self.assertNotIn("LargeBody", html)

    def test_total_embed_cap_counts_repeated_paths_and_keeps_links(self):
        shared = "CommonBody 漢字" * 4
        left = "Left branch\n\n![[../Shared]]"
        right = "Right branch\n\n![[../Shared.md]]"
        self.write("vault/Shared.md", shared + "\n")
        self.write("vault/left/Left.md", left + "\n")
        self.write("vault/right/Right.md", right + "\n")
        cap = len((left + right + shared).encode("utf-8"))
        source = (f"---\npdfmd-options: {{embed-max-total-bytes: {cap}}}\n---\n\n"
                  "![[left/Left]]\n\n![[right/Right]]\n\n![[Shared]]\n")
        ids = ("note-embed-total-limit", "note-embed-unresolved")
        html, notes = self.build(source, "obsidian", "--strict", diagnostic_ids=ids)
        self.assertEqual(html.count("CommonBody"), 4)
        self.assertIn("Left branch", html)
        self.assertIn("Right branch", html)
        self.assertEqual(html.count('href="vault/Shared.html"'), 2)
        self.assertEqual([note["id"] for note in notes], ["note-embed-total-limit"])
        self.assertIn("--read-cap embed-max-total-bytes=COUNT", notes[0]["message"])
        self.assertIn("allow-document-embed-max-total-bytes", notes[0]["message"])
        html, notes = self.build(source, "obsidian", "--read-cap", "embed-max-total-bytes=4096",
                                 diagnostic_ids=ids)
        self.assertEqual(html.count("CommonBody"), 12)
        self.assertEqual(notes, [])

    def test_total_embed_cap_names_unchecked_heading_and_block_selectors(self):
        self.write("vault/Target.md", "## Present\n\nExisting block. ^present\n")
        source = ("---\npdfmd-options: {embed-max-total-bytes: 0}\n---\n\n"
                  "![[Target#Missing]]\n\n![[Target#^missing]]\n\n![[Target]]\n")
        html, notes = self.build(source, "obsidian", "--strict",
                                 diagnostic_ids=("note-embed-total-limit", "note-embed-selector-unverified"))
        self.assertIn("Target &gt; Missing", html)
        self.assertIn("Target &gt; ^missing", html)
        self.assertIn('href="vault/Target.html"', html)
        self.assertEqual([note["id"] for note in notes],
                         ["note-embed-total-limit", "note-embed-selector-unverified",
                          "note-embed-selector-unverified"])
        for note, selector in zip(notes[1:], ("heading 'Missing'", "block 'missing'")):
            self.assertIn(selector, note["message"])
            self.assertIn("embed-max-total-bytes", note["message"])

    def test_linked_heading_scan_keeps_the_target_total_cap(self):
        self.write("vault/Linked.md", "---\npdfmd-options: {embed-max-total-bytes: 0}\n---\n\n![[Target]]\n")
        self.write("vault/Target.md", "## Target\n\nBody\n")
        html, notes = self.build("[[Linked#Target]].\n", "obsidian", "--wikilink-embed-depth", "1", "--strict",
                                 diagnostic_ids=("note-embed-total-limit",))
        self.assertIn('href="vault/Linked.html"', html)
        self.assertNotIn("Linked.html#", html)
        self.assertEqual([note["id"] for note in notes], ["note-embed-total-limit"])
        self.assertIn(f"set by {Path('vault/Linked.md')}", notes[0]["message"])

    def test_vault_boundary_and_absolute_refusal(self):
        outside = self.write("private.md", "OutsideSecret\n")
        self.document = self.write("vault/sub/host.md", "")
        allowed = self.write("vault/shared.md", "AllowedText\n")
        text = f"Host.\n\n![[../shared]]\n\n![[{allowed.as_posix()}]]\n\n![[../../private]]\n\n![[{outside.as_posix()}]]\n"
        html, warnings = self.build(text)
        self.assertEqual(html.count("AllowedText"), 2)
        self.assertNotIn("OutsideSecret", html)
        self.assertEqual(len(warnings), 2, warnings)
        self.assertTrue(all("outside the document folder or vault" in entry["message"] for entry in warnings))

    def test_symlink_to_outside_the_vault_is_refused(self):
        outside = self.write("private.md", "OutsideSecret\n")
        link = self.document.parent / "alias.md"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("cannot create symlinks")
        html, warnings = self.build("Host.\n\n![[alias]]\n")
        self.assertIn("![[alias]]", html)
        self.assertNotIn("OutsideSecret", html)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("outside the document folder or vault", warnings[0]["message"])

    def test_depth_nearest_note_and_search_off(self):
        self.write("vault/deep/one.md", "DepthOne.\n\n![[two]]\n")
        self.write("vault/deep/two.md", "DepthTwo.\n")
        self.write("vault/else/far/one.md", "FarCopy.\n")
        html, warnings = self.build("---\npdfmd-options: {embed-depth: 1}\n---\n\nHost.\n\n![[one]]\n")
        self.assertIn("DepthOne", html)
        self.assertIn("![[two]]", html)
        self.assertNotIn("DepthTwo", html)
        self.assertNotIn("FarCopy", html)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("embed-depth", warnings[0]["message"])
        html, warnings = self.build("---\npdfmd-options: {embed-search: none}\n---\n\nHost.\n\n![[one]]\n")
        self.assertIn("![[one]]", html)
        self.assertEqual(len(warnings), 1, warnings)

    def test_document_cannot_raise_embed_limits(self):
        self.write("vault/one.md", "DepthOne.\n\n![[two]]\n")
        self.write("vault/two.md", "DepthTwo.\n")
        self.write("vault/large.md", "LargeBody " * 60)
        config = self.write("user.yaml", "options: {embed-depth: 1, embed-max-bytes: 100}\n")
        text = ("---\npdfmd-options: {embed-depth: 2, embed-max-bytes: 1000}\n---\n\n"
                "![[one]]\n\n![[large]]\n")
        with mock.patch.dict(os.environ, {"PDFMD_CONFIG": str(config)}):
            html, warnings = self.build(text)
            self.assertIn("DepthOne", html)
            self.assertNotIn("DepthTwo", html)
            self.assertNotIn("LargeBody", html)
            self.assertEqual(len(warnings), 2, warnings)
            html, warnings = self.build(text, "obsidian", "--allow-document-limits", "embed-depth,embed-max-bytes")
            self.assertIn("DepthTwo", html)
            self.assertIn("LargeBody", html)
            self.assertEqual(warnings, [])

    def test_external_heading_scan_does_not_expand_note_embeds(self):
        self.write("vault/external/target.md", "## Section\n\n![[UnwrittenSideNote]]\n")
        html, warnings = self.build("Host.\n\nSee [[external/target#Section]].\n")
        self.assertIn('href="vault/external/target.html#section"', html)
        self.assertEqual(warnings, [])

    def test_external_heading_and_block_share_the_same_read_and_parse(self):
        from pdfmd_config.limits import ReadBudget
        from pdfmd_obsidian import links

        linked = self.write("vault/external.md", "## Section\n\nA paragraph. ^local\n")
        resolver = links.Links([self.document], [""], "markdown", "html", self.root / "out.html", False, [])
        with mock.patch.object(ReadBudget, "read", autospec=True, side_effect=ReadBudget.read) as read, \
                mock.patch.object(links, "_read_headings", wraps=links._read_headings) as parse:
            self.assertEqual(resolver.identifier(self.document, linked, "Section"), "section")
            self.assertEqual(resolver.identifier(self.document, linked, "^local"), "local")
        read.assert_called_once()
        parse.assert_called_once()

    def wikilink_chain(self):
        # The linked source and both embedded notes use CRLF.
        for name, text in (("one", "## First\r\n\r\n![[two]]\r\n"),
                           ("two", "## Second\r\n\r\n![[three]]\r\n"),
                           ("three", "## Third\r\n\r\n![[one]]\r\n")):
            (self.document.parent / f"{name}.md").write_bytes(text.encode("utf-8"))

    def test_external_heading_embed_depth_and_one_hint(self):
        self.wikilink_chain()
        self.write("vault/other.md", "## Other\n\n![[three]]\n")
        source = "[[one#First]]; [[one#Second]]; [[one#third]]; [[other#Third]].\n"
        diagnostics = ("wikilink-embed-depth",)
        html, warnings = self.build(source, diagnostic_ids=diagnostics)
        self.assertIn('href="vault/one.html#first"', html)
        self.assertNotIn('href="vault/one.html#second"', html)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("--wikilink-embed-depth 1", warnings[0]["message"])

        for depth in ("1", "2"):
            with self.subTest(depth=depth):
                html, warnings = self.build(source, "obsidian", "--wikilink-embed-depth", depth,
                                            diagnostic_ids=diagnostics)
                self.assertIn('href="vault/one.html#second"', html)
                self.assertEqual('href="vault/one.html#third"' in html, depth == "2")
                self.assertIn('href="vault/other.html#third"', html)
                self.assertEqual(warnings, [])

        _, warnings = self.build(source, "obsidian", "--wikilink-embed-depth", "3")
        self.assertTrue(any("cycle" in warning["message"] for warning in warnings), warnings)

    def test_default_heading_embed_depth_hint_allows_strict_build(self):
        self.wikilink_chain()
        html, entries = self.build("[[one#First]]; [[one#Second]]; [[one#Third]].\n",
                                   "obsidian", "--strict", diagnostic_ids=("wikilink-embed-depth",))
        self.assertIn('href="vault/one.html#first"', html)
        self.assertNotIn('href="vault/one.html#second"', html)
        self.assertEqual([entry["level"] for entry in entries], ["note"])

    def test_external_heading_respects_the_target_build_depth(self):
        target = self.write("vault/Guide.md", "")
        self.write("vault/first.md", "## Details\n\n![[second]]\n")
        self.write("vault/second.md", "## Appendix\n")
        host = self.document
        source = "[[Guide#Overview]]; [[Guide#Details]]; [[Guide#Appendix|More]]; [[Guide#Appendix]].\n"
        for depth in (0, 1, 2):
            with self.subTest(depth=depth):
                body = f"---\npdfmd-options: {{embed-depth: {depth}}}\n---\n\n## Overview\n\n![[first]]\n"
                target.write_text(body, encoding="utf-8")
                html, notes = self.build(source, "obsidian", "--wikilink-embed-depth", "2", "--strict",
                                         diagnostic_ids=("wikilink-target-embed-depth",))
                self.assertIn('href="vault/Guide.html#overview"', html)
                self.assertEqual('href="vault/Guide.html#details"' in html, depth >= 1)
                self.assertEqual('href="vault/Guide.html#appendix"' in html, depth >= 2)
                self.assertEqual(html.count('href="vault/Guide.html"'), (3, 2, 0)[depth])
                self.assertEqual([note["level"] for note in notes], ["note"] if depth < 2 else [])
                if notes:
                    self.assertIn(f"embed-depth ({depth})", notes[0]["message"])
                self.document = target
                try:
                    target_html, _ = self.build(body)
                finally:
                    self.document = host
                self.assertIn('id="overview"', target_html)
                self.assertEqual('id="details"' in target_html, depth >= 1)
                self.assertEqual('id="appendix"' in target_html, depth >= 2)

    def test_linked_heading_scan_uses_linking_notes_per_note_byte_limit(self):
        target_body = "---\npdfmd-options: {embed-max-bytes: 64}\n---\n\n![[Inside]]\n"
        target = self.write("vault/Guide.md", target_body)
        self.write("vault/Inside.md", "## Detail\n\n" + "More content. " * 12 + "\n")
        source = "---\npdfmd-options: {embed-max-bytes: 512}\n---\n\n[[Guide#Detail]].\n"
        html, notes = self.build(source, "obsidian", "--wikilink-embed-depth", "1")
        self.assertIn('href="vault/Guide.html#detail"', html)
        self.assertEqual(notes, [])

        host = self.document
        try:
            self.document = target
            html, warnings = self.build(target_body)
        finally:
            self.document = host
        self.assertNotIn('id="detail"', html)
        self.assertEqual([warning["id"] for warning in warnings], ["note-embed-unresolved"])
        self.assertIn("embed-max-bytes (64)", warnings[0]["message"])

    def test_linked_note_named_metadata_outside_the_vault_needs_trust(self):
        self.write("outside.yaml", "pdfmd-options: {embed-depth: 0}\n")
        self.write("vault/files/inside.yaml", "pdfmd-options: {embed-depth: 0}\n")
        self.write("vault/details.md", "## Details\n")
        config = self.write("user/settings.yaml", "{}\n")
        source = "[[Guide#Details]]; [[Guide#Details|Again]].\n"
        diagnostics = ("wikilink-metadata-outside",)
        args = ("--wikilink-embed-depth", "1", "--strict")

        def guide(key, file):
            self.write("vault/Guide.md", f"---\npdfmd-options: {{{key}: {file}}}\n---\n\n![[details]]\n")

        with mock.patch.dict(os.environ, {"PDFMD_CONFIG": str(config), "XDG_CONFIG_HOME": str(config.parent),
                                          "APPDATA": str(config.parent)}):
            for key in ("yaml", "preset"):
                with self.subTest(key=key):
                    guide(key, "../outside.yaml")
                    html, entries = self.build(source, "obsidian", *args, diagnostic_ids=diagnostics)
                    self.assertEqual(html.count('href="vault/Guide.html#details"'), 2)
                    self.assertEqual([entry["level"] for entry in entries], ["note"])
                    self.assertIn("outside.yaml", entries[0]["message"])
                    self.assertIn("--trust", entries[0]["message"])

            guide("yaml", "files/inside.yaml")
            html, entries = self.build(source, "obsidian", *args, diagnostic_ids=diagnostics)
            self.assertEqual(html.count('href="vault/Guide.html"'), 2)
            self.assertEqual(entries, [])

            config.write_text("options: {preset: ../outside.yaml}\n", encoding="utf-8")
            guide("yaml", "../outside.yaml")
            html, entries = self.build(source, "obsidian", *args, diagnostic_ids=diagnostics)
            self.assertEqual(html.count('href="vault/Guide.html"'), 2)
            self.assertEqual(entries, [])
            config.write_text("{}\n", encoding="utf-8")

            trust = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--trust", str(self.root)],
                                   env={**os.environ}, cwd=self.root, capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual(trust.returncode, 0, trust.stdout + trust.stderr)
            for key in ("yaml", "preset"):
                with self.subTest(trusted=key):
                    guide(key, "../outside.yaml")
                    html, entries = self.build(source, "obsidian", *args, diagnostic_ids=diagnostics)
                    self.assertEqual(html.count('href="vault/Guide.html"'), 2)
                    self.assertEqual(entries, [])

    def test_linked_note_yaml_all_reports_outside_metadata_and_keeps_its_settings(self):
        outside = self.write("outside.yaml", "pdfmd-options: {embed-depth: 0}\n")
        candidate = self.root / "vault" / "guide" / "outside.yaml"
        self.write("vault/guide/Guide.md", "---\npdfmd-options: {yaml: all}\n---\n\n![[details]]\n")
        self.write("vault/guide/details.md", "## Details\n")
        try:
            candidate.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"symlink unavailable: {error}")
        source = "[[Guide#Details]]; [[Guide#Details|Again]].\n"
        ids = ("wikilink-metadata-discovery-outside",)
        args = ("obsidian", "--wikilink-embed-depth", "1", "--strict")
        html, entries = self.build(source, *args, diagnostic_ids=ids)
        self.assertEqual(html.count('href="vault/guide/Guide.html"'), 2)
        self.assertEqual([entry["level"] for entry in entries], ["note"])
        self.assertIn("outside.yaml", entries[0]["message"])
        self.assertIn("--trust", entries[0]["message"])

        candidate.unlink()
        candidate.write_text(outside.read_text(encoding="utf-8"), encoding="utf-8")
        html, entries = self.build(source, *args, diagnostic_ids=ids)
        self.assertEqual(html.count('href="vault/guide/Guide.html"'), 2)
        self.assertEqual(entries, [])

    def test_wikilink_embed_depth_obeys_document_limits(self):
        self.wikilink_chain()
        option = "wikilink-embed-depth"
        config = self.write("user.yaml", f"options: {{{option}: 2}}\n")
        diagnostics = ("document-limit-clamped", "wikilink-embed-depth")
        link = 'href="vault/one.html#third"'
        source = "[[one#Third]].\n"
        with mock.patch.dict(os.environ, {"PDFMD_CONFIG": str(config)}):
            html, warnings = self.build(source, diagnostic_ids=diagnostics)
            self.assertIn(link, html)
            self.assertEqual(warnings, [])
            lower = f"---\npdfmd-options: {{{option}: 0}}\n---\n\n{source}"
            html, warnings = self.build(lower, diagnostic_ids=diagnostics)
            self.assertNotIn(link, html)
            self.assertEqual([warning["id"] for warning in warnings], [option])

        raise_depth = f"---\npdfmd-options: {{{option}: 2}}\n---\n\n{source}[[two#Third]].\n"
        html, warnings = self.build(raise_depth, diagnostic_ids=diagnostics)
        self.assertNotIn(link, html)
        clamped = [warning for warning in warnings if warning["id"] == "document-limit-clamped"]
        self.assertEqual(len(clamped), 1, warnings)
        self.assertIn(f"--allow-document-limits {option}", clamped[0]["message"])
        html, warnings = self.build(raise_depth, "obsidian", "--allow-document-limits", option,
                                    diagnostic_ids=diagnostics)
        self.assertIn(link, html)
        self.assertEqual(warnings, [])

    def test_trusted_wikilink_scan_keeps_the_byte_limit_and_vault_boundary(self):
        self.write("outside.md", "## Outside\n")
        self.write("vault/linked.md", "## Direct\n\n![[big]]\n\n![[../outside]]\n")
        self.write("vault/big.md", "## Big\n\n" + "Large body. " * 30)
        config = self.root / "config"
        options = "{wikilink-embed-depth: 1, embed-max-bytes: 100}"
        source = f"---\npdfmd-options: {options}\n---\n\n[[linked#Direct]]; [[linked#Big]]; [[linked#Outside]].\n"
        diagnostics = ("document-limit-clamped", "wikilink-embed-depth", "note-embed-unresolved")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config), "APPDATA": str(config)}):
            trust = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--trust", str(self.document.parent)],
                                   env={**os.environ}, cwd=self.root, capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual(trust.returncode, 0, trust.stdout + trust.stderr)
            html, warnings = self.build(source, diagnostic_ids=diagnostics)
        self.assertIn('href="vault/linked.html#direct"', html)
        self.assertNotIn('href="vault/linked.html#big"', html)
        self.assertNotIn('href="vault/linked.html#outside"', html)
        self.assertEqual([warning["id"] for warning in warnings], ["note-embed-unresolved"] * 2)
        self.assertIn("embed-max-bytes (100)", warnings[0]["message"])
        self.assertIn("outside the document folder or vault", warnings[1]["message"])

    def test_wikilink_embed_hint_ignores_literal_markers_and_block_links(self):
        self.write("vault/examples.md", "## Direct\n\n`![[code]]`\n\n\\![[escaped]]\n\n"
                   "<!-- ![[commented]] -->\n\n%% ![[private]] %%\n\n![[picture.png]]\n")
        self.write("vault/linked.md", "A paragraph. ^local\n\n![[examples]]\n")
        html, warnings = self.build("[[examples#Absent]] and [[linked#^local]] and [[linked#^absent]].\n",
                                    diagnostic_ids=("wikilink-embed-depth",))
        self.assertIn('href="vault/linked.html#local"', html)
        self.assertEqual(warnings, [])

    def test_embedded_metadata_and_comments_cannot_supply_content(self):
        self.write("vault/Note.md", '+++\nabstract = "![[TomlNote]]"\n+++\n\n'
                   "Visible body.\n\n---\nheader-includes: SECONDHEADER\n---\n\n"
                   "After metadata.\n\n<!-- ![[HtmlNote]]\n")
        self.write("vault/TomlNote.md", "TOMLNOTEBODY\n")
        self.write("vault/HtmlNote.md", "HTMLNOTEBODY\n")
        html, warnings = self.build("Host.\n\n![[Note]]\n", "obsidian", "--standalone")
        self.assertEqual(warnings, [])
        for phrase in ("Visible body.", "After metadata."):
            self.assertIn(phrase, html)
        for phrase in ("SECONDHEADER", "TOMLNOTEBODY", "HTMLNOTEBODY"):
            self.assertNotIn(phrase, html)

    def test_embedded_pictures_and_linked_headings_stay_within_the_vault(self):
        self.write("outside/OutsideHeading.md", "## Outside section\n\nText.\n")
        self.write("outside/picture.png", "placeholder\n")
        self.write("vault/.obsidian/app.json", '{"attachmentFolderPath": "../outside"}\n')
        self.write("vault/Note.md", "![[picture.png]]\n\n[[../outside/OutsideHeading#Outside section|Visible link text]].\n")
        html, warnings = self.build("Host.\n\n![[Note]]\n")
        self.assertEqual(warnings, [])
        self.assertNotIn('src="../outside/picture.png"', html)
        self.assertNotIn("OutsideHeading.html", html)
        self.assertIn("Visible link text", html)

    def test_a_markdown_picture_link_in_an_embedded_note_is_left_to_pandoc(self):
        # The vault boundary covers `![[picture]]` embeds only (docs/reference.md, Obsidian note embeds): a plain
        # Markdown link in the embedded note keeps the path as written, read as Pandoc reads it for the host.
        self.write("outside/picture.png", "placeholder\n")
        self.write("vault/notes/Note.md", "![near](near.png)\n\n![away](../../outside/picture.png)\n")
        html, warnings = self.build("Host.\n\n![[notes/Note]]\n")
        self.assertEqual(warnings, [])
        self.assertIn('src="near.png"', html)
        self.assertIn('src="../../outside/picture.png"', html)

    def test_lookup_ignores_non_files_and_private_repository_folders(self):
        (self.document.parent / "nested" / "Directory.md").mkdir(parents=True)
        self.write("vault/.GiT/RepoNote.md", "Do not include.\n")
        html, warnings = self.build("Host.\n\n![[Directory]]\n\n![[.GiT/RepoNote]]\n")
        self.assertIn("![[Directory]]", html)
        self.assertIn("![[.GiT/RepoNote]]", html)
        self.assertNotIn("Do not include.", html)
        self.assertEqual(len(warnings), 2)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "named pipes unavailable")
    def test_casefolded_note_lookup_never_opens_a_pipe(self):
        folder = self.document.parent / "nested"
        folder.mkdir()
        pipe = folder / "PipeNote.md"
        os.mkfifo(pipe)
        self.document.write_text("![[pipenote]]\n", encoding="utf-8")
        original = Path.open

        def guarded(path, *args, **kwargs):
            self.assertNotEqual(Path(path).resolve(), pipe.resolve(), "opened a non-regular note")
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "open", guarded):
            prepared = pdfmd.obsidian_source("![[pipenote]]\n", self.document)
        self.assertIn(r"\!\[\[pipenote\]\]", prepared)

    def test_embed_keeps_the_enclosing_list_and_quote(self):
        self.write("vault/Note.md", "Embedded paragraph.\n\nSecond paragraph.\n")
        html, warnings = self.build("Host.\n\n- ![[Note]]\n\n> ![[Note]]\n")
        self.assertEqual(warnings, [])
        self.assertIn("<li><p>Embedded paragraph.</p>", html)
        self.assertIn("<blockquote>\n<p>Embedded paragraph.</p>", html)
        self.assertEqual(html.count("Second paragraph."), 2)

    def parts_document(self):
        """A document in parts: parts/a.md embeds a note that lies beside the main document, parts/b.md one that is nowhere."""
        self.write("vault/notes/Near.md", "Near body [@fresh].\n")
        self.write("vault/parts/a.md", "# Part a\n\n![[notes/Near]]\n")
        self.write("vault/parts/b.md", "# Part b\n\n![[Gone]]\n")
        return ("---\npdfmd-options: {parts: parts}\nreferences:\n- {id: fresh, type: book, title: BookTitle}\n---\n\n"
                "Host.\n")

    def test_a_part_looks_notes_up_from_the_main_document_everywhere(self):
        source = self.parts_document()
        (self.root / "vault" / ".obsidian").rmdir()      # in a vault the note is found by its name
        self.write("vault/parts/b.md", "# Part b\n\nText.\n")
        html, warnings = self.build(source, "obsidian", "--strict")
        self.assertEqual(warnings, [])
        self.assertIn("Near body", html)
        self.assertIn("BookTitle", html)           # the note's citation is seen, so the bibliography is made

    def test_a_missing_note_warns_only_when_its_part_is_built(self):
        source = self.parts_document()
        html, warnings = self.build(source, "obsidian", "--section", "a", "--strict")
        self.assertEqual(warnings, [])
        self.assertNotIn("Gone", html)
        for sections in ((), ("--section", "b")):
            with self.subTest(sections=sections):
                html, warnings = self.build(source, "obsidian", *sections)
                self.assertEqual([warning["id"] for warning in warnings], ["note-embed-unresolved"])
                self.assertIn("parts/b.md:3", warnings[0]["message"].replace("\\", "/"))
                self.assertIn("![[Gone]]", html)

    def test_one_section_of_a_part_below_an_embedded_note(self):
        """`s.md#Six` printed other lines of the part when a note of several lines was embedded above it."""
        self.write("vault/Long.md", "---\ntitle: No\n---\n\n" + "\n\n".join(f"Long{number}" for number in range(6)) + "\n")
        source = "---\npdfmd-options: {parts: parts, rst-constructs: true}\n---\n\nHost.\n"
        for above, below in (("![[Long]]", ""), ("- ![[Long]]", ""), ("Text ![[Long]] text.", ""), ("![[Long]]\n\n![[Long]]", ""),
                             ("![[Gone]]", ""), ("%%\nhidden\n%%\n\n![[Long]]", ""), ("T", "![[Long]]"), ("![[Long]]", "![[Long]]"),
                             (".. note:: Title\n\n   Admonition.\n\n![[Long]]", "")):
            with self.subTest(above=above, below=below):
                self.write("vault/parts/a.md", f"---\nx: y\n---\n\n# Five\n\n{above}\n\n# Six\n\nText6\n\n{below}\n\n# Seven\n\nText7\n")
                html, warnings = self.build(source, "obsidian", "--section", "Six")
                self.assertEqual(warnings, [])
                self.assertEqual(re.findall(r"Five|Six<|Seven|Text\d|Admonition", html), ["Six<", "Text6"], html)
                self.assertEqual(len(re.findall(r"Long\d", html)), 6 if below else 0)
                html, _ = self.build(source, "obsidian", "--section", "Seven")
                self.assertEqual(re.findall(r"Five|Six<|Seven<|Text\d|Long\d", html), ["Seven<", "Text7"], html)

    def test_the_label_scan_leaves_the_missing_note_to_the_build(self):
        self.document.write_text("![[Gone]]\n", encoding="utf-8")
        errors = io.StringIO()
        with mock.patch.dict(pdfmd.BUILD, {"scanning": True}), mock.patch.object(pdfmd, "_FLAVOUR_TOLD", set()), \
                mock.patch.dict(pdfmd.FLAVOUR_CLI, {"name": "obsidian"}):
            with contextlib.redirect_stderr(errors):
                pdfmd.obsidian_source("![[Gone]]\n", self.document)
            self.assertEqual(errors.getvalue(), "")
            del pdfmd.BUILD["scanning"]
            with contextlib.redirect_stderr(errors):
                pdfmd.obsidian_source("![[Gone]]\n", self.document)
            self.assertIn("no note of that name", errors.getvalue())

    def test_reader_citation_detection_reads_an_edited_note_again(self):
        note = self.write("vault/Note.md", "First body.\n")
        self.document.write_text("Host.\n\n![[Note]]\n", encoding="utf-8")
        self.assertFalse(pdfmd.contains_citations(self.document))
        note.write_text("Edited body [@fresh].\n", encoding="utf-8")
        self.assertTrue(pdfmd.contains_citations(self.document))

    def test_plain_flavours_and_protected_source_do_not_read_notes(self):
        self.write("vault/Note.md", "TranscludedText.\n")
        text = ("---\ntitle: Host\nabstract: '![[NotFront]]'\n---\n\n`![[NotInline]]`\n\n"
                "> ```text\n> ![[NotFence]]\n> ```\n\n    ![[NotIndented]]\n\n"
                "$![[NotMath]]$\n\n<!-- ![[NotHtml]] -->\n\n%% ![[NotPercent]] %%\n\n"
                "\\![[NotEscaped]]\n\n![[Note]]\n")
        html, warnings = self.build(text)
        self.assertEqual(warnings, [])
        self.assertIn("TranscludedText", html)
        self.assertIn("![[NotFence]]", html)
        for flavour in ("gfm", "commonmark", "pdfmd", "pandoc", "mkdocs"):
            with self.subTest(flavour=flavour):
                literal, warnings = self.build("Host.\n\n![[Note]]\n", flavour)
                self.assertIn("[[Note]]", literal)
                self.assertNotIn("TranscludedText", literal)
                self.assertEqual(warnings, [])
