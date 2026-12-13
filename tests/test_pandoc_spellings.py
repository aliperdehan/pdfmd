"""British aliases of Pandoc's variables, through the checkout launcher."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: F401


def template_has(writer: str, *variables: str) -> bool:
    """Whether the installed Pandoc's default template for ``writer`` uses every variable: older Pandoc (3.1.3 in CI) has no
    `backgroundcolordark` in HTML and no link colours in Typst, so a test of those spellings means nothing there."""
    if not shutil.which("pandoc"):
        return False
    text = ""
    for command in (["pandoc", "-D", writer], ["pandoc", "--print-default-data-file", "templates/styles.html"]):
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)    # HTML's CSS is a partial
        text += done.stdout if done.returncode == 0 else ""
    return all(variable in text for variable in variables)


class PdfmdSpellings(unittest.TestCase):
    def test_flags_are_british_first_and_aliases_share_an_action(self):
        from pdfmd_help import topics_of

        parser = pdfmd.build_parser()
        for british, american, value in (("--colour", "--color", "never"), ("--flavour", "--flavor", "pandoc")):
            with self.subTest(flag=british):
                action = parser._option_string_actions[american]
                self.assertEqual(action.option_strings[0], british)
                self.assertIs(parser._option_string_actions[british], action)
                self.assertTrue(topics_of(action))
                self.assertEqual(parser.parse_args([british, value]), parser.parse_args([american, value]))

    def test_the_old_colour_abbreviation_still_works(self):
        parser = pdfmd.build_parser()
        self.assertEqual(parser.parse_args(["--colo=never"]), parser.parse_args(["--color=never"]))

    def test_inventory_and_setup_choices_cover_the_spelling_pairs(self):
        from pdfmd_base.spelling import ALIASES, spellings
        from pdfmd_setup import inventory, registry

        flags = pdfmd.build_parser()._option_string_actions
        rows = registry.settings_for(())
        for american, british in ALIASES.items():
            if "--" + american in flags or "--" + british in flags:
                self.assertEqual(flags["--" + british].option_strings,
                                 ["--" + name for name in spellings(british)])
            if american in inventory.OPTIONS or british in inventory.OPTIONS:
                self.assertEqual(inventory.OPTIONS[american], inventory.OPTIONS[british])
            for row in rows:
                with self.subTest(row=row.key, spelling=american):
                    self.assertNotIn(american, dict(row.choices))

    def test_values_and_setup_show_the_same_british_spelling(self):
        from pdfmd_setup import registry
        from pdfmd_smiles import resolve
        from pdfmd_tables.settings import CELL_ALIGN_WORDS

        self.assertEqual(pdfmd.markup_value([" Center ", "centre"]), ["centre"])
        parser = pdfmd.build_parser()
        for spelling in ("center", "centre"):
            self.assertEqual(parser.parse_args(["--calc-align", spelling]).calc_align, "centre")
            self.assertEqual(CELL_ALIGN_WORDS[spelling], "c")
        self.assertEqual(resolve({"palette": "color"}), resolve({"palette": "colour"}))
        row = next(row for row in registry.settings_for(()) if row.key == "options.flavour")
        stores = {"config": {"options": {"flavor": "pandoc"}}}
        self.assertEqual(registry.read(stores, row), "pandoc")
        registry.write(stores, row, None)
        self.assertIsNone(registry.read(stores, row))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Spellings(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-spellings-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_CACHE_HOME": str(self.root / "cache"), "LOCALAPPDATA": str(self.root / "cache"),
                    "XDG_DATA_HOME": str(self.root / "data")}

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def build(self, front="", writer="latex", args=()):
        self.write("d.md", "---\ntitle: T\n" + front + "---\n\n[Link](https://example.org).\n")
        out = self.root / "out.txt"
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "d.md", "--to", writer,
                               "-s", "-o", str(out), "--no-stamp", "--no-backup", "--no-auto", "crossref", *args],
                              check=False, cwd=self.root, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return out.read_text(encoding="utf-8"), done.stdout + done.stderr

    def test_both_markup_setting_and_fenced_div_spellings(self):
        for spelling in ("centre", "center"):
            self.write("metadata.yaml", "pdfmd-options: {flavor: pandoc, markup: " + spelling + "}\n")
            source = self.write("d.md", "::: " + spelling + "\nCentred text\n:::\n")
            out = self.root / "out.html"
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), str(source), "-o", str(out),
                                   "--rewrite", "--no-stamp", "--no-backup"],
                                  cwd=self.root, env=self.env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn('style="text-align: center"', out.read_text(encoding="utf-8"))
            self.assertNotIn("not a kind of universal markup", done.stderr)

    def test_front_matter_latex_hypersetup(self):
        text, _ = self.build("colourlinks: true\nlinkcolour: red\nurlcolour: blue\n")
        self.assertIn("colorlinks=true", text)
        self.assertIn("linkcolor={red}", text)
        self.assertIn("urlcolor={blue}", text)

    @unittest.skipUnless(template_has("html5", "fontcolor", "backgroundcolordark"), "this Pandoc's HTML template has no such colours")
    def test_html_css_light_and_dark_colours(self):
        text, _ = self.build("fontcolour: '#123456'\nbackgroundcolourdark: '#abcdef'\n", "html5")
        self.assertIn("#123456", text)
        self.assertIn("#abcdef", text)

    @unittest.skipUnless(template_has("typst", "linkcolor", "citecolor", "filecolor"), "this Pandoc's Typst template has no link colours")
    def test_typst_link_colours(self):
        text, _ = self.build("linkcolour: '123456'\ncitecolour: 'abcdef'\nfilecolour: '654321'\n", "typst")
        for key, colour in (("linkcolor", "123456"), ("citecolor", "abcdef"), ("filecolor", "654321")):
            self.assertIn(key + ": [" + colour + "],", text)

    def test_metadata_file(self):
        self.write("metadata.yaml", "colourlinks: true\nurlcolour: green\n")
        text, _ = self.build()
        self.assertIn("urlcolor={green}", text)

    def test_document_alias_overrides_lower_pandoc_spelling_and_conversely(self):
        self.write("metadata.yaml", "urlcolor: red\n")
        self.assertIn("urlcolor={blue}", self.build("urlcolour: blue\n")[0])
        self.write("metadata.yaml", "urlcolour: red\n")
        self.assertIn("urlcolor={blue}", self.build("urlcolor: blue\n")[0])

    def test_assembly_keeps_alias_precedence_and_records_the_winning_layer(self):
        for lower, front, owner in (
            ("urlcolor: red\n", "urlcolour: blue\n", "document"),
            ("urlcolour: red\n", "urlcolor: blue\n", "document"),
            ("urlcolour: red\nurlcolor: blue\n", "", "metadata.yaml"),
        ):
            with self.subTest(lower=lower, front=front):
                self.write("metadata.yaml", lower)
                direct, _ = self.build(front)
                self.assertIn("urlcolor={blue}", direct)
                for source, args in (("d.md", ("--merge",)),
                                     ("d.assembled.md", ("--to", "latex", "-s"))):
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts/pdfmd"), source, *args, "--no-backup", "--no-stamp"],
                        cwd=self.root, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                tex = (self.root / "d.assembled.tex").read_text(encoding="utf-8")
                self.assertIn("urlcolor={blue}", tex)
                data = pdfmd.front_matter_dict((self.root / "d.assembled.md").read_text(encoding="utf-8"))
                self.assertEqual(data["urlcolor"], "blue")
                self.assertNotIn("urlcolour", data)
                origin = data["pdfmd-options"]["origin"]
                self.assertIn("urlcolor", origin["document"] if owner == "document" else origin["files"][owner])
                self.assertNotIn("urlcolor", origin["files"]["metadata.yaml"] if owner == "document" else origin["document"])

    def test_folder_and_global_setup_metadata(self):
        self.write(".pdfmd/metadata.yaml", "urlcolour: green\n")
        self.assertIn("urlcolor={green}", self.build()[0])
        self.write("config/pdfmd/metadata.yaml", "linkcolour: red\n")
        self.assertIn("linkcolor={red}", self.build(args=("--preset", str(self.root / "config/pdfmd/metadata.yaml")))[0])

    def test_kit_metadata(self):
        self.write("kits/colours/.kit", "kit-format: 1\nname: colours\ndefaults: metadata.yaml\n")
        self.write("kits/colours/metadata.yaml", "urlcolour: green\n")
        text, _ = self.build("pdfmd-options: {kit: colours}\n")
        self.assertIn("urlcolor={green}", text)

    def test_cli_token_forms(self):
        for args in (("-V", "urlcolour=red"), ("-Vurlcolour=red",), ("--variable=urlcolour=red",),
                     ("--variable", "urlcolour=red"), ("--var", "urlcolour=red"),
                     ("-M", "urlcolour:red"), ("-Murlcolour=red",),
                     ("--metadata", "urlcolour:red"), ("--metadata=urlcolour=red",)):
            with self.subTest(args=args):
                self.assertIn("urlcolor={red}", self.build(args=args)[0])

    def test_pandoc_spelling_wins_in_one_place_with_one_note(self):
        for front in ("urlcolour: red\nurlcolor: blue\n", "urlcolor: blue\nurlcolour: red\n"):
            text, log = self.build(front)
            self.assertIn("urlcolor={blue}", text)
            notes = [line for line in log.splitlines() if line.startswith("NOTE") and "urlcolour" in line]
            self.assertEqual(len(notes), 1, log)
            self.assertIn("ignored", notes[0])

    def test_cli_pandoc_spelling_wins_in_both_orders(self):
        for flag in ("-V", "-M"):
            for args in ((flag, "urlcolour=red", flag, "urlcolor=blue"),
                         (flag, "urlcolor=blue", flag, "urlcolour=red")):
                with self.subTest(args=args):
                    text, log = self.build(args=args)
                    self.assertIn("urlcolor={blue}", text)
                    self.assertEqual(sum(line.startswith("NOTE") and "urlcolour" in line
                                         for line in log.splitlines()), 1, log)

    def test_non_colour_spellings_and_beamer(self):
        self.assertIn("\\usecolortheme", self.build("colourtheme: dove\n", "beamer")[0])
        self.assertIn("Example Organisation", self.build("organisation: Example Organisation\n", "rst")[0])
        self.assertIn("MIT", self.build("licence: MIT\n", "tei")[0])
        self.assertIn("center: false", self.build("centre: false\n", "revealjs")[0])

    def test_cli_metadata_still_overrides_front_matter_alias(self):
        self.assertIn("urlcolor={green}", self.build("urlcolour: red\n", args=("-M", "urlcolor=green"))[0])

    def test_metadata_file_collision_and_aliases_are_removed_before_user_filters(self):
        self.write("metadata.yaml", "urlcolour: red\nurlcolor: blue\n")
        self.write("inspect.lua", 'function Meta(m)\nassert(m.urlcolour == nil)\n'
                   'assert(pandoc.utils.stringify(m.urlcolor) == "blue")\nend\n')
        text, log = self.build(args=("--lua-filter", str(self.root / "inspect.lua")))
        self.assertIn("urlcolor={blue}", text)
        self.assertEqual(sum(line.startswith("NOTE") and "urlcolour" in line for line in log.splitlines()), 1, log)

    def test_alias_values_and_tokens_after_separator_remain_literal(self):
        from pdfmd_args.metadata import command_aliases

        original = ["-M", "title=urlcolour: red", "-Vlinkcolour=https://example.org/a=b:c", "--", "-Vurlcolour=red"]
        self.assertEqual(command_aliases(original),
                         ["-M", "title=urlcolour: red", "-Vlinkcolor=https://example.org/a=b:c", "--", "-Vurlcolour=red"])


if __name__ == "__main__":
    unittest.main()
