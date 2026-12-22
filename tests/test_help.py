"""`pdfmd --help` in tiers: a short page, one page per topic, and the complete list."""

from __future__ import annotations

import argparse
import os
import re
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

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
import pdfmd_help  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"], "APPDATA": os.environ["XDG_CONFIG_HOME"]})


class TieredHelp(unittest.TestCase):
    def test_every_option_belongs_to_a_topic(self):
        self.assertEqual(pdfmd_help.uncovered(pdfmd.build_parser()), [])

    def test_quiet_help_qualifies_chatter_precedence_for_pdf_reading(self):
        for topic in ("debug", "all"):
            with self.subTest(topic=topic):
                text = " ".join(run("--help", topic).stdout.split())
                self.assertIn("--chatter takes precedence for pdfmd", text)
                self.assertIn("When reading a PDF, the quiet flags still pass one -q to batchocr", text)

    def test_the_default_page_is_short_and_names_the_topics(self):
        done = run("--help")
        self.assertEqual(done.returncode, 0)
        self.assertLess(len(done.stdout.splitlines()), 45)
        for topic in pdfmd_help.TOPICS:
            self.assertIn(topic, done.stdout)
        self.assertEqual(run("-h").stdout, done.stdout)

    def test_all_lists_every_option_and_a_topic_only_its_own(self):
        everything = run("--help", "all").stdout
        for action in pdfmd.build_parser()._actions:
            if action.help == argparse.SUPPRESS:
                continue                       # internal: the ASCII filter's helper
            for option in action.option_strings:
                self.assertIn(option, everything, option)
        with mock.patch.dict(os.environ, {"COLUMNS": "80"}):
            tables = run("--help", "tables").stdout
        self.assertIn("--extract-tables", tables)
        self.assertNotIn("--stamp-mode", tables)
        self.assertLessEqual(len(tables.splitlines()), 80)    # 78 until flags stopped breaking at hyphens (3.35.65: 79 lines on 3.10)

    def test_profile_is_in_setup_help(self):
        text = run("--help", "setup").stdout
        for word in ("--profile NAME", "PDFMD_PROFILE", "user config"):
            self.assertIn(word, text)

    def test_degraded_exit_is_in_debug_help(self):
        text = " ".join(run("--help", "debug").stdout.split())
        for phrase in ("--exit-degraded", "pdfmd-options.exit-degraded: true", "substituted a font",
                       "Off by default, including under --profile agent"):
            self.assertIn(phrase, text)

    def test_json_build_result_has_help(self):
        self.assertIn("--json", run("--help").stdout)
        for topic in ("debug", "all"):
            with self.subTest(topic=topic):
                text = run("--help", topic).stdout
                for word in ("--json-paths", "JSON build result", "additive-only", "total_s",
                             "engine-fallback", "stale-output", "diagram-failed", "structured path fields",
                             "may still contain absolute paths", "PDF OCR", "text-to-Markdown"):
                    self.assertIn(word, text)

    def test_font_fallback_help_names_word_as_the_default(self):
        for topic in ("fonts", "all"):
            with self.subTest(topic=topic):
                text = " ".join(run("--help", topic).stdout.split())
                self.assertIn("word (the default, using another font for the whole word)", text)

    def test_pandoc_memory_key_has_a_help_topic(self):
        for topic in ("output", "all"):
            self.assertIn("pdfmd-options.pandoc-memory", run("--help", topic).stdout)

    def test_kit_listing_help_mentions_template_resources_and_dependencies(self):
        text = " ".join(run("--help", "output").stdout.split())
        self.assertIn("including template resource folders", text)
        self.assertIn("TeX dependencies and pins", text)

    def test_presentation_setting_and_override_have_a_help_topic(self):
        text = run("--help", "modes").stdout
        self.assertIn("pdfmd-options.presentation", text)
        self.assertIn("--no-presentation", text)

    def test_converter_lists_have_an_output_help_topic(self):
        text = run("--help", "output").stdout
        self.assertIn("--converter", text)
        self.assertIn("pdfmd-options.converters", text)

    def test_engine_card_timeout_has_a_help_topic(self):
        for topic in ("output", "all"):
            self.assertIn("pdfmd-options.engine-card-timeout", run("--help", topic).stdout)

    def test_engine_error_scan_limit_has_a_help_topic(self):
        for topic in ("output", "all"):
            self.assertIn("options.engine-error-scan-kib", run("--help", topic).stdout)

    def test_office_profile_fallback_has_a_help_topic(self):
        self.assertIn("options.office-profile-fallback", run("--help", "office").stdout)

    def test_auxiliary_read_caps_have_a_help_topic(self):
        for topic in ("debug", "all"):
            text = run("--help", topic).stdout
            self.assertIn("--read-cap", text)
            self.assertIn("retained-global-metadata-max-bytes", text)
            self.assertIn("eisvogel-template-max-bytes", text)
            self.assertIn("kit-style-max-bytes", text)
            self.assertIn("table-box-max-bytes", text)
            self.assertIn("embed-max-total-bytes", text)
            for name in ("pandoc-defaults-attribution", "rst-defaults", "wikilink-heading", "obsidian-vault"):
                for unit in ("files", "bytes"):
                    self.assertIn(f"{name}-max-{unit}", text)

    def test_profile_defaults_limit_has_a_help_topic(self):
        for topic in ("setup", "all"):
            self.assertIn("--agent-defaults-max-kib", run("--help", topic).stdout)

    def test_the_setup_help_points_to_the_generated_reference(self):
        self.assertIn("--doc generated/options", run("--help", "setup").stdout)

    def test_the_output_help_names_registered_engine_cards(self):
        text = run("--help", "output").stdout
        for phrase in ("-e CARD", "converter card", "--doctor", "lower, never raise"):
            self.assertIn(phrase, text)

    def test_document_indent_key_has_a_help_topic(self):
        for topic in ("output", "all"):
            self.assertIn("pdfmd-options.indent", run("--help", topic).stdout)

    def test_figure_fit_key_has_a_help_topic(self):
        for topic in ("output", "all"):
            self.assertIn("pdfmd-options.figure-fit", run("--help", topic).stdout)

    def test_properties_help_explains_the_slide_rule(self):
        for topic in ("output", "all"):
            help_text = " ".join(run("--help", topic).stdout.split())
            self.assertIn("pdfmd-options.properties", help_text)
            self.assertIn("Slides use properties only when the document sets properties in its own front matter", help_text)

    def test_check_codes_are_listed_in_debug_and_full_help(self):
        from pdfmd_check import CODES

        for topic in ("debug", "all"):
            lines = run("--help", topic).stdout.splitlines()
            for code in CODES:
                self.assertTrue(any(line.startswith(f"  {code} (") for line in lines), code)

    def test_restore_help_mentions_front_matter_normalisation(self):
        for args in (("--help",), ("--help", "source")):
            with self.subTest(args=args):
                self.assertIn("may normalise front matter", " ".join(run(*args).stdout.split()))

    def test_numbered_references_has_a_help_topic(self):
        for topic in ("output", "all"):
            text = run("--help", topic).stdout
            self.assertIn("pdfmd-options.numbered-references", text)
            self.assertIn("numbered-references-off", text)

    def test_citation_aliases_has_a_help_topic(self):
        for topic in ("output", "all"):
            self.assertIn("pdfmd-options.citation-aliases", run("--help", topic).stdout)

    def test_pagecite_keys_have_a_help_topic(self):
        text = run("--help", "output").stdout.replace("-\n                        ", "-")
        self.assertIn("--pagecite", text)
        self.assertIn("pdfmd-options.pagecite-terms", text)
        self.assertIn("off (default)", text)

    def test_excerpts_command_and_path_have_a_help_topic(self):
        text = re.sub(r"-\n\s+", "-", run("--help", "excerpts").stdout)
        text = " ".join(text.split())
        self.assertIn("--excerpts", text)
        self.assertIn("pdfmd-options.excerpts", text)

        self.assertIn("pdfmd-options.excerpt-repeat", text)
        self.assertIn("pdfmd-options.excerpt-prefix", text)
        self.assertIn("@x:ID and @KEY#ID", text)
        self.assertIn("--json", text)
        self.assertIn("--in PATH", text)
        self.assertIn("excerpt-quote-min-words", text)
        self.assertIn("excerpt-overlap-words", text)
        for action in ("reanchor", "renumber", "rekey", "import FILE.pdf", "--dry-run"):
            self.assertIn(action, text)

    def test_import_excerpts_help_names_the_source_key_and_preview(self):
        text = run("--excerpts", "import", "--help").stdout
        for option in ("FILE.pdf", "--key", "--dry-run", "--json"):
            self.assertIn(option, text)

    def test_serve_help_names_the_excerpt_api(self):
        text = run("--help", "serve").stdout
        self.assertIn("/api/excerpts", text)
        self.assertIn("/api/source", text)

    def test_private_attach_mode_has_source_help(self):
        text = " ".join(run("--help", "source").stdout.split())
        self.assertIn("--attach-source private", text)
        self.assertIn("attach-source: private", text)
        self.assertIn("Keeping excerpts in attached PDF source", text)
        self.assertIn("A PDF bundle keeps comments and excerpt records by default", text)

    def test_template_discovery_and_attachment_have_help(self):
        self.assertIn("pdfmd-options.template", run("--help", "debug").stdout)
        self.assertIn("pdfmd-options.attach-template", run("--help", "source").stdout)
        self.assertIn("bundled eisvogel template", " ".join(run("--help", "output").stdout.split()))

    def test_pinned_styles_have_install_help(self):
        text = " ".join(run("--help", "setup").stdout.split())
        for phrase in ("template:SOURCE", "csl:SOURCE", "#ASSET-PATH", "refresh a pinned copy"):
            self.assertIn(phrase, text)

    def test_csl_line_spacing_is_in_output_help(self):
        text = " ".join(re.sub(r"-\n\s+", "-", run("--help", "output").stdout).split())
        self.assertIn("bibliography-line-spacing", text)
        self.assertIn("style (CSL line-spacing)", text)
        self.assertIn("pdfmd-options.csl", text)

    def test_tables_help_names_auto_as_the_default_of_column_widths(self):
        flat = " ".join(run("--help", "tables").stdout.split()).replace("- ", "-")
        self.assertIn("column-widths: auto (default) | keep | force", flat)
        self.assertNotIn("column-widths: keep.", flat)       # `keep` is a choice; the default is `auto` (3.35.87)

    def test_tables_help_explains_column_estimate(self):
        text = run("--help", "tables").stdout
        self.assertIn("column-estimate", text)
        self.assertIn("Typst", text)
        self.assertIn("measured/cached", text)
        self.assertIn("measure", text)
        self.assertIn("count (default)", " ".join(text.split()))
        self.assertIn("table-chars", text)
        self.assertIn("table-style", text)
        self.assertIn("zebra", text)
        self.assertIn("rules", text)
        flat = " ".join(text.split())
        # the help wraps at a hyphen ("table-row-" then "spacing"): rejoin what the wrapper split
        self.assertIn("table-row-spacing", flat.replace("- ", "-"))
        self.assertIn("default sizing in Typst, HTML, EPUB, Word and ODT", flat)
        self.assertIn("table-align: justify", flat.replace("- ", "-"))
        self.assertIn("&j&", text)
        self.assertIn("table-height-mode: grow (default) | pin", flat.replace("- ", "-"))
        self.assertIn("&pin&", text)
        self.assertIn("table-height-shrink: off (default) | on", flat.replace("- ", "-"))
        self.assertIn("table-height-shrink-min: 50 (percent)", flat.replace("- ", "-"))
        for spelling in ("align=j", "&shrink&", "&no-shrink&", "table-unparsed", "--setup"):
            self.assertIn(spelling, flat.replace("- ", "-"))

    def test_agent_help_fits_a_small_context(self):
        done = run("--help", "agent")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertLessEqual(len(done.stdout.splitlines()), 40)
        for word in ("--profile agent", "--dry-run --json", "--doctor --json", "--explain CODE",
                     "receipt", "outputs", "degraded", "stderr", "stdout", "--exit-degraded", "exit 3"):
            self.assertIn(word, done.stdout)

    def test_every_topic_prints(self):
        for topic in [*pdfmd_help.TOPICS, "other"]:
            done = run("--help", topic)
            self.assertEqual(done.returncode, 0, topic)
            self.assertIn(topic, done.stdout)

    def test_output_usage_wraps_with_hidden_groups_and_visible_aliases(self):
        with mock.patch.dict(os.environ, {"COLUMNS": "60"}):
            done = run("--help", "output")
        self.assertEqual(done.returncode, 0, done.stderr)
        usage = done.stdout.partition("\n\n")[0]
        self.assertIn("[-o OUT]", usage)
        self.assertIn("[--input FILE]", usage)
        self.assertNotIn("--stamp-output", usage)

    def test_setup_help_explains_the_install_catalogue_and_diagram_group(self):
        text = run("--help", "setup").stdout
        self.assertIn("diagram:all", text)
        self.assertIn("source, target and removal", " ".join(text.split()))

    def test_setup_help_describes_upgrade_guidance_and_version_check_settings(self):
        text = " ".join(run("--help", "setup").stdout.split())
        self.assertIn("--upgrade", text)
        self.assertIn("print upgrade guidance for this install", text)
        self.assertIn("Check PyPI for a newer pdfmd release", text)
        self.assertIn("caches results for 24 hours", text)

    def test_setup_help_describes_the_folder_trust_commands_and_alias(self):
        text = " ".join(run("--help", "setup").stdout.split())
        self.assertIn("--trust DIR", text)
        self.assertIn("--untrust DIR", text)
        self.assertIn("alias for --trust for folders", text)

    def test_an_unknown_topic_is_an_error_that_lists_them(self):
        done = run("--help", "nonsense")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("tables", done.stderr)


class FlagsStayWhole(unittest.TestCase):
    """A full help line used to end `--reference-` with `doc` on the next, so a flag copied from `--help` was wrong."""

    def test_the_formatter_does_not_break_a_flag_at_its_hyphen(self):
        from pdfmd_args import HelpFormatter
        formatter = HelpFormatter("pdfmd")
        for width in range(24, 60):
            with self.subTest(width=width):
                lines = formatter._split_lines("Use a pinned Office reference with --reference-doc SOURCE today", width)
                self.assertIn("--reference-doc", " ".join(lines).split())
                self.assertFalse([line for line in lines if line.endswith("-")], lines)
        self.assertEqual(formatter._fill_text("see --reference-doc and --assemble-only now", 24, "  ").splitlines(),
                         ["  see --reference-doc", "  and --assemble-only", "  now"])

    def test_no_line_of_the_complete_help_ends_in_a_broken_flag_at_80_columns(self):
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--help", "all"], capture_output=True, text=True,
                              encoding="utf-8", check=False,
                              env={**os.environ, "COLUMNS": "80", "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"],
                                   "APPDATA": os.environ["XDG_CONFIG_HOME"]})
        self.assertEqual(done.returncode, 0)
        broken = [line for line in done.stdout.splitlines() if re.search(r"(?<![\w-])--[a-z][a-z0-9-]*-$", line)]
        self.assertEqual(broken, [])
        self.assertIn("--reference-doc", done.stdout)


if __name__ == "__main__":
    unittest.main()
