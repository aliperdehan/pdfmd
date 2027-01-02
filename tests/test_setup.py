"""pdfmd --setup: the numbered list, the config it writes, and the full-screen one when prompt_toolkit is there."""

from __future__ import annotations

import os
import re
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

import pdfmd  # noqa: E402
from pdfmd_yaml_support import yaml  # noqa: E402
from source_support import source_text  # noqa: E402
from pdfmd_setup import fancy, inventory, registry, settings_for  # noqa: E402


SETTINGS = settings_for(pdfmd.NO_AUTO_KINDS)


def number(key: str) -> int:
    return [setting.key for setting in SETTINGS if setting.store == "config" or "." not in key].index(key) + 1 \
        if False else [setting.key for setting in SETTINGS].index(key) + 1


class Plain(unittest.TestCase):
    def run_setup(self, lines: list[str], config: str | None = None, *flags: str):
        directory = tempfile.mkdtemp(prefix="pdfmd-setup-")
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        path = Path(directory) / "config.yaml"
        if config is not None:
            path.write_text(config, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--setup", *flags], input="\n".join(lines) + "\n",
                              capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PDFMD_CONFIG": str(path)})
        return done, path

    def test_a_choice_is_saved_to_the_config_file(self):
        fallback, engine = number("options.fallback"), number("options.pdf-engine")
        done, path = self.run_setup([str(fallback), "2", str(engine), "4", "s"])
        self.assertEqual(done.returncode, 0, done.stderr)
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual(data, {"options": {"fallback": "char", "pdf-engine": "typst"}})
        self.assertIn("Saved", done.stdout)
        if not fancy.available():
            self.assertIn("pdfmd --install tui", done.stdout)       # the nudge to the full-screen one

    def test_on_off_settings_are_booleans_and_a_list_is_toggled(self):
        done, path = self.run_setup([str(number("options.unicode")), "1", str(number("options.no-auto")), "1 3", "s"])
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertIs(data["options"]["unicode"], True)
        self.assertEqual(len(data["options"]["no-auto"]), 2)                   # two kinds toggled on

    def test_presentation_is_saved_as_a_boolean(self):
        done, path = self.run_setup([str(number("options.presentation")), "1", "s"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIs(yaml.safe_load(path.read_text(encoding="utf-8"))["options"]["presentation"], True)

    def test_row_spacing_rejects_values_below_one_and_nondecimal_values(self):
        row = str(number("options.table-row-spacing"))
        for entered, expected in (("0.5", 1.4), ("1e2", 1.4), ("inf", 1.4), ("1", 1), (" 1.6 ", 1.6)):
            with self.subTest(entered=entered):
                done, path = self.run_setup([row, entered, "s"], "options: {table-row-spacing: 1.4}\n")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8"))["options"]["table-row-spacing"],
                                 expected)
                self.assertEqual("A decimal of at least 1, please." in done.stdout, expected == 1.4)

    def test_image_quality_checks_the_export_range(self):
        from pdfmd_setup import plain
        setting = next(item for item in SETTINGS if item.key == "options.image-quality")
        for answer, expected in (("0", 50), ("101", 50), ("abc", 50), ("1", 1), ("100", 100)):
            with self.subTest(answer=answer):
                stores = {"config": {"options": {"image-quality": 50}}}
                plain.edit(stores, setting, lambda prompt: answer, lambda line: None)
                self.assertEqual(registry.read(stores, setting), expected)

    @unittest.skipUnless(getattr(sys, "get_int_max_str_digits", lambda: 0)(), "needs an integer conversion limit")
    def test_wikilink_depth_conversion_limit_keeps_the_existing_setup_value(self):
        key = "wikilink-embed-depth"
        row = str(number("options." + key))
        digits = "9" * (sys.get_int_max_str_digits() + 1)
        done, path = self.run_setup([row, digits, "s"], "options: {wikilink-embed-depth: 1}\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("A non-negative whole number, please.", done.stdout)
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8"))["options"][key], 1)

    def test_version_check_and_cache_hours_are_global_settings(self):
        screen, _ = self.run_setup(["q"])
        numbers = re.findall(r"(?m)^ +([0-9]+)\. (?:Check PyPI for a newer pdfmd release|"
                             r"Keep the latest pdfmd release result) ", screen.stdout)
        self.assertEqual(len(numbers), 2)
        flag, hours = numbers
        done, path = self.run_setup([flag, "1", hours, "8", "s"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Saved", done.stdout)
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8"))["options"],
                         {"version-check": True, "version-check-cache-hours": 8})
        self.assertTrue({"options.version-check", "options.version-check-cache-hours"} <= registry.MACHINE)

    def test_properties_fields_save_their_yaml_shapes(self):
        fields = (("show", "[stage, tags]"), ("hide", "private, scratch"), ("labels", "{stage: Phase}"),
                  ("place", "2"), ("style", "3"))
        replies = [reply for key, value in fields for reply in (str(number(f"options.properties.{key}")), value)]
        done, path = self.run_setup([*replies, "s"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8"))["options"]["properties"],
                         {"show": ["stage", "tags"], "hide": ["private", "scratch"], "labels": {"stage": "Phase"},
                          "place": "end", "style": "inline"})

    def test_flavour_overrides_save_a_mapping_with_an_explicit_empty_list(self):
        row = str(number("options.flavour-overrides"))
        done, path = self.run_setup([row, "{gfm-extensions: smart}", row,
                                     "{comments: false, gfm-extensions: []}", "s"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Flavour overrides: gfm-extensions", done.stdout)
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8"))["options"]["flavour-overrides"],
                         {"comments": False, "gfm-extensions": []})

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_no_families_are_disabled_and_a_separate_reset_restores_defaults(self):
        from pdfmd_setup import plain
        stores = {"config": {"options": {}}}
        for key in ("options.markup", "options.pagebreak"):
            setting = next(item for item in SETTINGS if item.key == key)
            registry.write(stores, setting, [setting.choices[0][0]])
            self.assertTrue(plain.edit(stores, setting, lambda prompt: "n", lambda line: None))
            self.assertEqual(registry.read(stores, setting), [])
        with tempfile.TemporaryDirectory(prefix="pdfmd-setup-none-") as directory:
            folder = Path(directory)
            (folder / "doc.md").write_text("==keep literal==\n\n<!-- pagebreak -->\n", encoding="utf-8")
            config = folder / ".pdfmd"
            config.mkdir(parents=True)
            (config / "config.yaml").write_text(yaml.safe_dump(stores["config"]), encoding="utf-8")
            env = dict(os.environ, PDFMD_CONFIG="", PDFMD_NO_PROMPT="1", APPDATA=str(folder / "config"),
                       XDG_CONFIG_HOME=str(folder / "config"), XDG_CACHE_HOME=str(folder / "cache"),
                       XDG_DATA_HOME=str(folder / "data"))
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "--to", "html",
                                   "--verbose", "--no-backup"], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertNotIn("markup.lua", done.stdout + done.stderr)
            self.assertNotIn("pagebreak.lua", done.stdout + done.stderr)
            self.assertIn("==keep literal==", (folder / "doc.html").read_text(encoding="utf-8"))
        for key in ("options.markup", "options.pagebreak"):
            setting = next(item for item in SETTINGS if item.key == key)
            self.assertTrue(plain.edit(stores, setting, lambda prompt: "-", lambda line: None))
            self.assertIsNone(registry.read(stores, setting))

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_table_counts_accept_zero_and_reject_all(self):
        from pdfmd_setup import plain
        for key in ("options.table-keep", "options.table-caption-colon-words"):
            setting = next(item for item in SETTINGS if item.key == key)
            stores = {"config": {}}
            self.assertTrue(plain.edit(stores, setting, lambda prompt: "0", lambda line: None))
            self.assertEqual(registry.read(stores, setting), 0)
            self.assertFalse(plain.edit(stores, setting, lambda prompt: "all", lambda line: None))
            self.assertEqual(registry.read(stores, setting), 0)
        with tempfile.TemporaryDirectory(prefix="pdfmd-setup-count-") as directory:
            root = Path(directory)
            (root / "doc.md").write_text("Hello.\n", encoding="utf-8")
            config = root / ".pdfmd"
            config.mkdir()
            (config / "config.yaml").write_text(yaml.safe_dump(stores["config"]), encoding="utf-8")
            env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                   "XDG_CONFIG_HOME": str(root / "config"), "XDG_CACHE_HOME": str(root / "cache"),
                   "XDG_DATA_HOME": str(root / "data")}
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc.md", "--to", "html"],
                                  cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_editing_details_keeps_disabled_calc_and_csv_off(self):
        from pdfmd_setup import plain
        stores = {"config": {"options": {"calc": False, "csv": False}}}
        for key, answer in (("options.calc.digits", "4sf"), ("options.csv.rows", "4")):
            setting = next(item for item in SETTINGS if item.key == key)
            self.assertTrue(plain.edit(stores, setting, lambda prompt: answer, lambda line: None))
        self.assertEqual(stores["config"]["options"],
                         {"calc": {"enabled": False, "digits": "4sf"}, "csv": {"enabled": False, "rows": 4}})
        with tempfile.TemporaryDirectory(prefix="pdfmd-setup-off-") as directory:
            folder = Path(directory)
            doc = folder / "doc.md"
            doc.write_text("---\n" + yaml.safe_dump({"pdfmd-options": stores["config"]["options"]})
                           + "---\n\n`2+2`{=}\n\n::: {.csv}\na,b\n1,2\n:::\n", encoding="utf-8")
            self.assertTrue(pdfmd.calc_is_off(doc, []))
            self.assertTrue(pdfmd.csv_is_off(doc, []))
            env = dict(os.environ, PDFMD_CONFIG="", PDFMD_NO_PROMPT="1")
            for key in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
                env[key] = str(folder / key)
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(doc), "--to", "html", "--verbose"],
                                  cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertNotIn("calc.lua", done.stdout + done.stderr)
            self.assertNotIn("csv_table.lua", done.stdout + done.stderr)
            self.assertIn("2+2", (folder / "doc.html").read_text(encoding="utf-8"))

    def test_zero_restores_the_default_and_empty_sections_go(self):
        done, path = self.run_setup([str(number("options.fallback")), "0", "s"], "options:\n  fallback: box\n")
        self.assertFalse(path.exists())                      # nothing left to keep: the file goes

    def test_quitting_saves_nothing(self):
        done, path = self.run_setup([str(number("options.fallback")), "2", "q", "y"])
        self.assertFalse(path.exists())
        self.assertIn("Nothing saved", done.stdout)

    def test_comments_are_kept_in_a_backup(self):
        done, path = self.run_setup([str(number("options.missing")), "3", "s"], "# my note\noptions:\n  fallback: box\n")
        self.assertTrue(path.with_name("config.yaml.bak").is_file())
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8")), {"options": {"fallback": "box", "missing": "error"}})

    def test_o_lists_what_is_not_settable_and_why(self):
        done, path = self.run_setup(["o", "q"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Not settable here, on purpose", done.stdout)
        self.assertIn("--history-restore", done.stdout)                       # a command, written as people type it
        self.assertIn("--no-embed-metadata", done.stdout)                     # a dest spelled from the parser
        self.assertIn("office.title-page", done.stdout)                       # a pdfmd-options key
        self.assertIn(inventory.REASONS["trust"], done.stdout)

    def test_a_list_setting_is_stored_as_a_list(self):
        done, path = self.run_setup([str(number("options.check-ignore")), "heading-skip, link-anchor", "s"])
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8")),
                         {"options": {"check-ignore": ["heading-skip", "link-anchor"]}})

    def test_fancy_without_the_package_falls_back_with_a_note(self):
        if fancy.available():
            self.skipTest("prompt_toolkit is installed")
        done, path = self.run_setup(["q"], None, "fancy")
        self.assertIn("pdfmd --install tui", done.stdout)
        self.assertIn("numbered list", done.stdout)

    def test_metadata_settings_go_to_metadata_yaml_beside_the_config(self):
        author, fontsize = number("author"), number("fontsize")
        done, path = self.run_setup([str(author), "Ali P.", str(fontsize), "2", "s"])
        self.assertEqual(done.returncode, 0, done.stderr)
        data = yaml.safe_load(path.with_name("metadata.yaml").read_text(encoding="utf-8"))
        self.assertEqual(data, {"author": "Ali P.", "fontsize": "11pt"})
        self.assertFalse(path.exists())                                  # nothing in config.yaml

    def test_a_number_is_checked(self):
        done, path = self.run_setup([str(number("linestretch")), "wide", str(number("linestretch")), "1.5", "s"])
        self.assertEqual(yaml.safe_load(path.with_name("metadata.yaml").read_text(encoding="utf-8")), {"linestretch": 1.5})

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_the_global_metadata_reaches_a_build_below_the_documents_own(self):
        directory = tempfile.mkdtemp(prefix="pdfmd-setup-")
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        folder = Path(directory)
        (folder / "config.yaml").write_text("options: {}\n", encoding="utf-8")
        (folder / "metadata.yaml").write_text("author: Global Author\nlang: de\n", encoding="utf-8")
        (folder / "a.md").write_text("---\ntitle: T\nlang: fr\n---\n\nText.\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "a.md", "-o", "a.html", "--standalone", "--no-stamp",
                               "--no-backup"], cwd=folder, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": str(folder / "config.yaml")})
        self.assertEqual(done.returncode, 0, done.stderr)
        html = (folder / "a.html").read_text(encoding="utf-8")
        self.assertIn("Global Author", html)            # the document names no author: the global one
        self.assertIn('lang="fr"', html)                # its own language wins

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_the_folders_metadata_beats_the_global_metadata(self):
        # v3.27.17: Pandoc prefers a later --metadata-file, and the global file used to come last
        directory = tempfile.mkdtemp(prefix="pdfmd-setup-")
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        config, project = Path(directory) / "config", Path(directory) / "project"
        config.mkdir()
        project.mkdir()
        (config / "config.yaml").write_text("options: {}\n", encoding="utf-8")
        (config / "metadata.yaml").write_text("author: Global Author\nsubtitle: Global Subtitle\n", encoding="utf-8")
        (project / "metadata.yaml").write_text("subtitle: Folder Subtitle\n", encoding="utf-8")
        (project / "a.md").write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        environment = {**os.environ, "PDFMD_CONFIG": str(config / "config.yaml")}
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "a.md", "-o", "a.html", "--standalone", "--no-stamp",
                               "--no-backup"], cwd=project, capture_output=True, text=True, encoding="utf-8", env=environment)
        self.assertEqual(done.returncode, 0, done.stderr)
        html = (project / "a.html").read_text(encoding="utf-8")
        self.assertIn("Folder Subtitle", html)
        self.assertNotIn("Global Subtitle", html)
        self.assertIn("Global Author", html)            # what the folder does not say still comes from the global file
        old = os.environ.get("PDFMD_CONFIG")
        os.environ["PDFMD_CONFIG"] = environment["PDFMD_CONFIG"]
        pdfmd.load_config.cache_clear()
        try:
            files = [project / "metadata.yaml", config / "metadata.yaml"]
            self.assertEqual(pdfmd.pandoc_metadata_order(files), [config / "metadata.yaml", project / "metadata.yaml"])
            self.assertEqual(pdfmd.effective_metadata(project / "a.md", files, [])["subtitle"], "Folder Subtitle")
        finally:
            if old is None:
                os.environ.pop("PDFMD_CONFIG", None)
            else:
                os.environ["PDFMD_CONFIG"] = old
            pdfmd.load_config.cache_clear()

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_fonts_a_metadata_file_names_are_not_replaced_by_pdfmds_defaults(self):
        # v3.28.14: pdfmd's -V mainfont/-V monofont overrode a metadata file's own (the global one's too)
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-setup-"))
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        config, project = directory / "config", directory / "project"
        config.mkdir()
        project.mkdir()
        (config / "config.yaml").write_text("options: {}\n", encoding="utf-8")
        (config / "metadata.yaml").write_text("monofont: Global Mono\n", encoding="utf-8")
        (project / "metadata.yaml").write_text("mainfont: Folder Serif\n", encoding="utf-8")
        (project / "a.md").write_text("---\ntitle: T\n---\n\nSome `code`.\n", encoding="utf-8")
        (project / "b.md").write_text("---\ntitle: T\n---\n\nSome `code`.\n", encoding="utf-8")

        def build(name: str, config_file: str) -> tuple[str, str]:
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), name, "--to", "latex", "-o", "out.tex",
                                   "--no-stamp", "--no-backup"], cwd=project, capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, "PDFMD_CONFIG": config_file})
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout, (project / "out.tex").read_text(encoding="utf-8")

        shown, tex = build("a.md", str(config / "config.yaml"))
        self.assertIn("\\setmainfont[]{Folder Serif}", tex)
        self.assertIn("\\setmonofont[]{Global Mono}", tex)
        self.assertNotIn("font STIX", shown)             # neither font is a default: the metadata names them
        self.assertNotIn("code in", shown)
        self.assertIn("global metadata", shown)
        (project / "metadata.yaml").unlink()
        shown, tex = build("b.md", "")
        # pdfmd's own defaults, named like its other defaults: the fonts it chooses on this machine (its own two where they are
        # installed, else a stand-in, as in test_autolog since 3.33.174f)
        pdfmd.reset_font_caches()
        with __import__("contextlib").redirect_stderr(__import__("io").StringIO()):
            main, mono = pdfmd.preferred_font(), pdfmd.default_monofont()
        self.assertIn(f"font {main}", shown)
        self.assertIn(f"code in {mono}", shown)

    def test_a_later_metadata_file_wins_as_in_pandoc(self):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-setup-"))
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        (directory / "metadata.yaml").write_text("subtitle: Shared\nauthor: Shared Author\n", encoding="utf-8")
        (directory / "a.yaml").write_text("subtitle: Own\n", encoding="utf-8")
        (directory / "a.md").write_text("Text.\n", encoding="utf-8")
        merged = pdfmd.effective_metadata(directory / "a.md", [directory / "metadata.yaml", directory / "a.yaml"], [])
        self.assertEqual((merged["subtitle"], merged["author"]), ("Own", "Shared Author"))

    def metadata_pair(self):
        directory = Path(tempfile.mkdtemp(prefix="pdfmd-setup-"))
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        (directory / "metadata.yaml").write_text("subtitle: Shared\nmargin: 1in\npdfmd-options:\n  seed-labels: scan\n"
                                                 "  citation-engine: biblatex\n", encoding="utf-8")
        (directory / "a.yaml").write_text("subtitle: Own\nmargin: 2cm\npdfmd-options:\n  seed-labels: draft\n",
                                          encoding="utf-8")
        (directory / "a.md").write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        return directory, [directory / "metadata.yaml", directory / "a.yaml"]

    def test_pdfmd_options_follow_the_same_rule(self):
        # v3.27.22: pdfmd's own keys took the FIRST file while Pandoc took the later one
        from unittest import mock
        directory, files = self.metadata_pair()
        doc = directory / "a.md"
        with mock.patch.object(pdfmd, "SEED_LABELS_CLI", None):
            self.assertEqual(pdfmd.seed_labels_mode(doc, files), "draft")
        self.assertEqual(pdfmd.first_pdfmd_option(doc, files, "seed-labels", with_config=False), "draft")
        self.assertEqual(pdfmd.frontmatter_citation_engine(doc, files), "biblatex")     # only the shared file says it
        self.assertEqual(pdfmd.frontmatter_margin_geometry_options(doc, [], files), ["margin=2cm"])
        self.assertEqual(pdfmd.metadata_files_by_priority(files), list(reversed(files)))

    def test_the_rule_can_be_turned_round(self):
        from unittest import mock
        directory, files = self.metadata_pair()
        doc = directory / "a.md"
        with mock.patch.object(pdfmd, "METADATA_PRECEDENCE_CLI", "first"), mock.patch.object(pdfmd, "SEED_LABELS_CLI", None):
            self.assertEqual(pdfmd.pandoc_metadata_order(files), list(reversed(files)))
            self.assertEqual(pdfmd.effective_metadata(doc, files, [])["subtitle"], "Shared")
            self.assertEqual(pdfmd.seed_labels_mode(doc, files), "scan")
            self.assertEqual(pdfmd.frontmatter_margin_geometry_options(doc, [], files), ["margin=1in"])
        config = directory / "config.yaml"
        config.write_text("options:\n  metadata-precedence: first\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"PDFMD_CONFIG": str(config)}):
            pdfmd.load_config.cache_clear()
            try:
                self.assertEqual(pdfmd.metadata_precedence(), "first")
                config.write_text("options:\n  metadata-precedence: sideways\n", encoding="utf-8")
                pdfmd.load_config.cache_clear()
                with self.assertRaises(SystemExit) as caught:
                    pdfmd.metadata_precedence()
                self.assertIn("later, first", str(caught.exception))
            finally:
                pdfmd.load_config.cache_clear()

    @unittest.skipUnless(__import__("shutil").which("pandoc"), "needs Pandoc")
    def test_the_flag_reaches_pandoc(self):
        directory, _ = self.metadata_pair()
        for flag, expected in (([], "Own"), (["--metadata-precedence", "first"], "Shared")):
            done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "a.md", "-y", "metadata.yaml", "a.yaml",
                                   "-o", "a.html", "--standalone", "--no-stamp", "--no-backup", *flag],
                                  cwd=directory, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(f'class="subtitle">{expected}<', (directory / "a.html").read_text(encoding="utf-8"), flag)

    def test_the_config_can_switch_automatic_behaviour_off_for_every_document(self):
        directory = tempfile.mkdtemp(prefix="pdfmd-setup-")
        self.addCleanup(__import__("shutil").rmtree, directory, True)
        path = Path(directory) / "config.yaml"
        path.write_text("options:\n  no-auto: [margin, monofont]\n", encoding="utf-8")
        document = Path(directory) / "d.md"
        document.write_text("Hello.\n", encoding="utf-8")
        old = os.environ.get("PDFMD_CONFIG")
        os.environ["PDFMD_CONFIG"] = str(path)
        pdfmd.load_config.cache_clear()
        try:
            self.assertEqual(pdfmd.effective_no_auto(document, ["title"]), ["margin", "monofont", "title"])
        finally:
            if old is None:
                os.environ.pop("PDFMD_CONFIG", None)
            else:
                os.environ["PDFMD_CONFIG"] = old
            pdfmd.load_config.cache_clear()


class ConfigLayer(unittest.TestCase):
    """What `pdfmd --setup` writes under `options:` is honoured: below the document, above the built-in default."""

    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="pdfmd-config-")
        self.addCleanup(__import__("shutil").rmtree, self.directory, True)
        self.old = os.environ.get("PDFMD_CONFIG")
        self.addCleanup(self.restore)

    def restore(self):
        if self.old is None:
            os.environ.pop("PDFMD_CONFIG", None)
        else:
            os.environ["PDFMD_CONFIG"] = self.old
        pdfmd.load_config.cache_clear()

    def use(self, text: str) -> Path:
        path = Path(self.directory) / "config.yaml"
        path.write_text(text, encoding="utf-8")
        os.environ["PDFMD_CONFIG"] = str(path)
        pdfmd.load_config.cache_clear()
        document = Path(self.directory) / "d.md"
        document.write_text("Hello.\n", encoding="utf-8")
        return document

    def test_stamp_backup_and_unicode_follow_the_config(self):
        document = self.use("options:\n  stamp: {enabled: true}\n  backup: {enabled: true}\n  unicode: true\n")
        self.assertTrue(pdfmd.resolve_stamp_options(document, [], {})["enabled"])
        self.assertTrue(pdfmd.resolve_backup_options(document, [], None)["enabled"])
        self.assertTrue(pdfmd.unicode_forced(document))

    def test_the_documents_own_setting_wins(self):
        document = self.use("options:\n  stamp: {enabled: true}\n  unicode: true\n")
        document.write_text("---\npdfmd-options:\n  stamp: false\n  unicode: false\n---\n\nHello.\n", encoding="utf-8")
        self.assertFalse(pdfmd.resolve_stamp_options(document, [], {})["enabled"])
        self.assertFalse(pdfmd.unicode_forced(document))

    def test_without_the_config_nothing_is_on(self):
        document = self.use("options: {}\n")
        self.assertFalse(pdfmd.resolve_stamp_options(document, [], {})["enabled"])
        self.assertFalse(pdfmd.resolve_backup_options(document, [], None)["enabled"])
        self.assertFalse(pdfmd.unicode_forced(document))


class NewRows(unittest.TestCase):
    """The rows added in 3.27.0 reach a build: each value as `--setup` stores it, read by the function pdfmd uses."""

    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="pdfmd-config-")
        self.addCleanup(__import__("shutil").rmtree, self.directory, True)
        self.old = os.environ.get("PDFMD_CONFIG")
        self.addCleanup(self.restore)

    def restore(self):
        if self.old is None:
            os.environ.pop("PDFMD_CONFIG", None)
        else:
            os.environ["PDFMD_CONFIG"] = self.old
        pdfmd.load_config.cache_clear()

    def use(self, values: dict) -> Path:
        config: dict = {}
        by_key = {setting.key: setting for setting in SETTINGS}
        for key, value in values.items():
            registry.write({"config": config}, by_key[key], value)
        path = Path(self.directory) / "config.yaml"
        path.write_text(yaml.safe_dump(config), encoding="utf-8")
        os.environ["PDFMD_CONFIG"] = str(path)
        pdfmd.load_config.cache_clear()
        document = Path(self.directory) / "d.md"
        document.write_text("Hello.\n", encoding="utf-8")
        return document

    def test_checks_and_limits(self):
        document = self.use({"options.strict": True, "options.max-asset-mb": 5, "options.max-output-mb": 20,
                             "options.check-ignore": ["heading-skip"]})
        self.assertIs(pdfmd.first_pdfmd_option(document, [], "strict"), True)
        self.assertEqual(pdfmd.resolve_budget(document, []), (5, 20))
        self.assertEqual(pdfmd.first_pdfmd_option(document, [], "check-ignore"), ["heading-skip"])

    def test_the_reader(self):
        document = self.use({"options.flavour": "commonmark_x"})
        self.assertEqual(pdfmd.resolve_from_format(document, None, [])[0], "commonmark_x")

    def test_stamp_and_backup_details(self):
        document = self.use({"options.stamp.mode": "history", "options.stamp.scope": "report",
                             "options.stamp.packages": ["nulabreport"], "options.stamp.include-output": True,
                             "options.stamp.pdf-metadata": False, "options.backup.format": "dashed",
                             "options.backup.keep": 3})
        stamp = pdfmd.resolve_stamp_options(document, [], {})
        self.assertEqual((stamp["mode"], stamp["scope"], stamp["packages"], stamp["include_output"], stamp["pdf_metadata"]),
                         ("history", "report", ["nulabreport"], True, False))
        backup = pdfmd.resolve_backup_options(document, [], None)
        self.assertEqual((backup["format"], backup["keep"]), ("dashed", 3))

    def test_plain_markdown_and_text(self):
        import pdfmd_flat
        document = self.use({"options.gfm.scripts": "ascii", "options.gfm.math": "fenced", "options.gfm.title": False,
                             "options.txt.scripts": "drop", "options.txt.title": False, "options.ascii.missing": "escape",
                             "options.keep-source": "readable"})
        gfm = pdfmd_flat.settings(pdfmd.cascaded_option(document, [], "gfm"))
        self.assertEqual(gfm, {"scripts": "ascii", "math": "fenced", "title": False})
        txt = pdfmd_flat.settings(pdfmd.cascaded_option(document, [], "txt"), target="txt")
        self.assertEqual((txt["scripts"], txt["title"]), ("drop", False))
        self.assertEqual(pdfmd.cascaded_option(document, [], "ascii"), {"missing": "escape"})
        self.assertEqual(pdfmd.resolve_keep_source(document, []), "readable")

    def test_a_house_styles_word_defaults_are_above_the_config(self):
        document = self.use({"options.office.reference-doc": "/global/template.dotx", "options.office.latex": "images"})
        package = Path(self.directory) / "house"
        package.mkdir()
        (package / "house.sty").write_text("\\ProvidesPackage{house}\n", encoding="utf-8")
        (package / "house-office.yaml").write_text("reference-doc: dept.dotx\n", encoding="utf-8")
        original = pdfmd.office_packages
        pdfmd.office_packages = lambda *args, **kwargs: [(package, "house", [])]
        try:
            options = pdfmd.office_options(document, [])
        finally:
            pdfmd.office_packages = original
        self.assertEqual(options["reference-doc"], str((package / "dept.dotx").resolve()))   # the house style's
        self.assertEqual(options["latex"], "images")                                          # the config's, below it

    def test_html_word_cache_and_bundle(self):
        document = self.use({"options.html.standalone": True, "options.html.css": "/styles/a.css",
                             "options.office.reference-doc": "/templates/house.dotx", "options.cache.plots": True,
                             "options.seed-labels": "scan", "options.bundle-packages": True})
        html = pdfmd.html_settings(document, [])
        self.assertEqual((html["standalone"], html["css"]), (True, "/styles/a.css"))
        self.assertEqual(pdfmd.office_options(document, [])["reference-doc"], "/templates/house.dotx")
        self.assertTrue(pdfmd.cache_settings(document, [], None)["plots"])
        self.assertEqual(pdfmd.seed_labels_mode(document, []), "scan")
        self.assertIs(pdfmd.first_pdfmd_option(document, [], "bundle-packages"), True)


class FieldByField(unittest.TestCase):
    """v3.27.1: a mapping-valued option is merged field by field down document > metadata files > config, and a
    config mapping says only what it says (a detail row does not switch stamping or backups on)."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-layers-"))
        self.addCleanup(__import__("shutil").rmtree, self.directory, True)
        self.old = os.environ.get("PDFMD_CONFIG")
        self.addCleanup(self.restore)

    def restore(self):
        if self.old is None:
            os.environ.pop("PDFMD_CONFIG", None)
        else:
            os.environ["PDFMD_CONFIG"] = self.old
        pdfmd.load_config.cache_clear()

    def layers(self, config: str, document: str = "", metadata: str = ""):
        (self.directory / "config.yaml").write_text(config, encoding="utf-8")
        os.environ["PDFMD_CONFIG"] = str(self.directory / "config.yaml")
        pdfmd.load_config.cache_clear()
        path = self.directory / "d.md"
        path.write_text((f"---\n{document}---\n\n" if document else "") + "Text.\n", encoding="utf-8")
        files = []
        if metadata:
            (self.directory / "metadata.yaml").write_text(metadata, encoding="utf-8")
            files.append(self.directory / "metadata.yaml")
        return path, files

    def test_a_detail_in_the_config_does_not_switch_stamping_or_backups_on(self):
        path, files = self.layers("options:\n  stamp: {store: file, mode: history}\n  backup: {dir: old, keep: 2}\n")
        stamp = pdfmd.resolve_stamp_options(path, files, {})
        backup = pdfmd.resolve_backup_options(path, files, None)
        self.assertFalse(stamp["enabled"])
        self.assertFalse(backup["enabled"])
        self.assertEqual((stamp["store"], stamp["mode"], backup["dir"], backup["keep"]), ("file", "history", "old", 2))

    def test_a_document_switches_it_on_and_keeps_the_details_below(self):
        path, files = self.layers("options:\n  stamp: {store: file}\n  backup: {dir: old}\n",
                                  "pdfmd-options:\n  stamp: true\n  backup: true\n")
        stamp = pdfmd.resolve_stamp_options(path, files, {})
        self.assertEqual((stamp["enabled"], stamp["store"]), (True, "file"))
        backup = pdfmd.resolve_backup_options(path, files, None)
        self.assertEqual((backup["enabled"], backup["dir"]), (True, "old"))

    def test_a_shared_metadata_file_still_switches_on_by_naming_details(self):
        path, files = self.layers("options: {}\n", "pdfmd-options:\n  stamp: {mode: replace}\n",
                                  "pdfmd-options:\n  stamp: {packages: [nulabreport], mode: history, store: file}\n")
        stamp = pdfmd.resolve_stamp_options(path, files, {})
        self.assertEqual((stamp["enabled"], stamp["mode"], stamp["store"], stamp["packages"]),
                         (True, "replace", "file", ["nulabreport"]))

    def test_the_documents_explicit_off_wins(self):
        path, files = self.layers("options: {}\n", "pdfmd-options:\n  stamp: false\n",
                                  "pdfmd-options:\n  stamp: {store: file}\n")
        self.assertFalse(pdfmd.resolve_stamp_options(path, files, {})["enabled"])

    def test_a_list_shorthand_in_the_config_still_means_on(self):
        path, files = self.layers("options:\n  stamp: [nulabreport]\n")
        self.assertTrue(pdfmd.resolve_stamp_options(path, files, {})["enabled"])

    def test_other_mappings_merge_and_a_plain_value_ends_the_merge(self):
        path, files = self.layers("options:\n  html: {css: a.css}\n  cache: {aux: true}\n  raw: {html: [tex]}\n",
                                  "pdfmd-options:\n  html: {math: katex}\n  cache: {plots: true}\n  raw: true\n")
        self.assertEqual(pdfmd.html_settings(path, files), {"math": "katex", "css": "a.css"})
        self.assertEqual(pdfmd.cache_settings(path, files, None), {"aux": True, "plots": True})
        self.assertIs(pdfmd.first_pdfmd_option(path, files, "raw"), True)

    def test_the_first_place_to_set_a_field_wins(self):
        path, files = self.layers("options:\n  html: {math: mathml, css: c.css}\n", "pdfmd-options:\n  html: {math: katex}\n",
                                  "pdfmd-options:\n  html: {math: webtex, css: m.css}\n")
        self.assertEqual(pdfmd.html_settings(path, files), {"math": "katex", "css": "m.css"})


class Completeness(unittest.TestCase):
    """Every flag and every pdfmd-options key is a --setup row or left out on purpose (pdfmd_setup/inventory.py)."""

    @classmethod
    def setUpClass(cls):
        cls.keys = {setting.key for setting in SETTINGS}
        cls.dests = {action.dest for action in pdfmd.build_parser()._actions}

    def test_every_flag_is_accounted_for(self):
        missing = sorted(self.dests - set(inventory.FLAGS))
        self.assertEqual(missing, [], "flags in neither --setup nor pdfmd_setup.inventory.FLAGS (add them there)")
        stale = sorted(set(inventory.FLAGS) - self.dests)
        self.assertEqual(stale, [], "inventory.FLAGS names flags the parser no longer has")

    def test_every_row_named_exists_and_every_reason_is_known(self):
        for table in (inventory.FLAGS, inventory.OPTIONS):
            for name, where in table.items():
                if isinstance(where, inventory.Omitted):
                    self.assertIn(where.reason, inventory.REASONS, name)
                else:
                    self.assertIn(where, self.keys, f"{name} points at {where!r}, which is no --setup row")

    def test_every_options_row_is_a_key_people_can_write(self):
        written = {where for where in inventory.OPTIONS.values() if isinstance(where, str)}
        for key in self.keys:
            if key.startswith("options."):
                self.assertIn(key, written, f"the row {key} has no pdfmd-options key in inventory.OPTIONS")
                self.assertIn(key[len("options."):], inventory.OPTIONS, key)

    def test_the_keys_pdfmd_reads_are_accounted_for(self):
        import re
        source = source_text()                         # pdfmd.py and lib/: a function that moved to a package still counts
        found: set[str] = set()
        # A call with nested parentheses (`list(metadata_files)`) escapes this scan; the recorder run of 3.27.0 (every key
        # read during the whole suite) found nothing missing, but a key added that way must be listed by hand.
        for call in re.findall(r"(?:first_pdfmd_option|cascaded_option)\(([^()]*)\)", source):
            found.update(re.findall(r'"([a-z][a-z0-9-]*)"', call))
        found.update(re.findall(r'config_options\(\)(?:\.get\(|\[)"([a-z][a-z0-9-]*)"', source))
        found.update(re.findall(r'"([a-z][a-z0-9-]*)" in config_options\(\)', source))
        found.update(re.findall(r'frontmatter_pdfmd_options\([^()]*\)\.get\("([a-z][a-z0-9-]*)"', source))
        found.update(re.findall(r'"([a-z][a-z0-9-]*)" in (?:options|own|nested)\b', source))
        found.update(re.findall(r'\b(?:options|own|nested)\["([a-z][a-z0-9-]*)"\]', source))
        found -= {"info"}                              # the PDF Info record pdfmd builds for itself
        self.assertGreater(len(found), 25)             # the scan itself still works
        # a mapping's field read inside its normaliser (`options["mode"]` of stamp) counts as its dotted key
        listed = {part for key in inventory.OPTIONS for part in (key, key.split(".")[0], key.split(".")[-1])}
        self.assertEqual(sorted(found - listed), [], "pdfmd reads pdfmd-options keys inventory.OPTIONS does not list")

    def test_the_fields_of_mappings_are_accounted_for(self):
        import pdfmd_flat
        fields = {f"stamp.{key.replace('_', '-')}" for key in pdfmd.DEFAULT_STAMP_OPTIONS}
        fields |= {f"backup.{key}" for key in pdfmd.DEFAULT_BACKUP_OPTIONS}
        fields |= {f"cache.{key}" for key in pdfmd.CACHE_DEFAULTS} | {"cache.location"}
        fields |= {f"{target}.{key}" for target in pdfmd_flat.TARGETS for key in pdfmd_flat.DEFAULTS}
        fields |= {f"office.{key}" for key in pdfmd.OFFICE_OPTION_KEYS}
        self.assertEqual(sorted(fields - set(inventory.OPTIONS)), [])

    def test_document_limit_permissions_have_user_setup_rows(self):
        from pdfmd_config.limits import LIMITS, permission

        indexed = {setting.key: setting for setting in SETTINGS}
        allowed, _ = registry.folder_split(SETTINGS)
        for name in LIMITS:
            key = permission(name)
            row = indexed[inventory.OPTIONS[key]]
            self.assertEqual(row.scope, "machine")
            self.assertIn("off", row.unset)
            self.assertNotIn(row, allowed)

    def test_every_setting_has_a_scope(self):
        for setting in SETTINGS:
            self.assertIn(setting.scope, ("any", "machine"), setting.key)
        self.assertEqual({s.key for s in SETTINGS if s.scope == "machine"}, set(registry.MACHINE))

    def test_the_list_of_what_is_left_out_names_every_one(self):
        text = "\n".join(inventory.omitted_lines(pdfmd.flag_names(), width=10000))
        for dest, where in inventory.FLAGS.items():
            if isinstance(where, inventory.Omitted):
                self.assertIn(pdfmd.flag_names()[dest], text, dest)


class SwitchedOff(unittest.TestCase):
    """`disabled:` in the config (v3.27.8): whole features leave --help, completion and --setup, and the command line
    refuses them unless --disabled is given."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-disabled-"))
        self.addCleanup(__import__("shutil").rmtree, self.directory, True)

    def pdfmd(self, *argv: str, config: str = "disabled: [history, tables]\n", stdin: str = ""):
        (self.directory / "config.yaml").write_text(config, encoding="utf-8")
        env = {**os.environ, "PDFMD_CONFIG": str(self.directory / "config.yaml")}
        env.pop(pdfmd.DISABLED_OK_ENV, None)          # set by an in-process main() of another test
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *argv], input=stdin, capture_output=True,
                              text=True, encoding="utf-8", cwd=self.directory, env=env)

    @staticmethod
    def listed(option: str, text: str) -> bool:
        """Whether `option` has a line of its own in a help page (other options' help may name it)."""
        import re
        return re.search(rf"^\s+{re.escape(option)}\b", text, re.MULTILINE) is not None

    def test_help_hides_them_and_disabled_shows_them(self):
        self.assertFalse(self.listed("--history-restore", self.pdfmd("--help", "all").stdout))
        self.assertTrue(self.listed("--history-restore", self.pdfmd("--disabled", "--help", "all").stdout))
        self.assertIn("switched off", self.pdfmd("--help", "history").stdout)
        self.assertIn("--line-numbers", self.pdfmd("--help", "all").stdout)        # code is still on

    def test_the_command_line_refuses_them_unless_disabled_is_given(self):
        done = self.pdfmd("--history", "x.md")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("switched off", done.stderr)
        self.assertNotIn("switched off", self.pdfmd("--disabled", "--history", "x.md").stderr)

    def test_an_option_of_a_feature_still_on_stays(self):
        done = self.pdfmd("--dry-run", "x.md", config="disabled: [tables]\n")       # --dry-run is history's too
        self.assertNotIn("switched off", done.stderr)

    def test_a_plain_build_is_never_refused_whatever_is_off(self):
        from pdfmd_help import DISABLEABLE
        (self.directory / "x.md").write_text("Hello.\n", encoding="utf-8")
        for topic in DISABLEABLE:                    # --keep-comments and --no-cache share a dest with a None default
            done = self.pdfmd("x.md", "--to", "html", "-o", "x.html", config=f"disabled: [{topic}]\n")
            self.assertNotIn("switched off", done.stderr, topic)

    def test_pdfmds_own_child_processes_are_not_refused(self):
        (self.directory / "config.yaml").write_text("disabled: [history]\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--no-stamp", "--version"], capture_output=True,
                              text=True, encoding="utf-8", cwd=self.directory,
                              env={**os.environ, "PDFMD_CONFIG": str(self.directory / "config.yaml"),
                                   pdfmd.DISABLED_OK_ENV: "1"})
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_core_features_cannot_be_switched_off(self):
        done = self.pdfmd("--help", "all", config="disabled: [output, history]\n")
        self.assertIn("not a feature that can be switched off", done.stderr)
        self.assertTrue(self.listed("-o", done.stdout))
        self.assertFalse(self.listed("--history-restore", done.stdout))

    def test_completion_leaves_them_out(self):
        old = os.environ.get("PDFMD_CONFIG")
        (self.directory / "config.yaml").write_text("disabled: [history]\n", encoding="utf-8")
        os.environ["PDFMD_CONFIG"] = str(self.directory / "config.yaml")
        pdfmd.load_config.cache_clear()
        try:
            flags = {flag for option in pdfmd.completion_options() for flag in option["flags"]}
        finally:
            if old is None:
                os.environ.pop("PDFMD_CONFIG", None)
            else:
                os.environ["PDFMD_CONFIG"] = old
            pdfmd.load_config.cache_clear()
        self.assertNotIn("--history", flags)
        self.assertIn("--line-numbers", flags)

    def test_config_is_another_name_for_setup(self):
        # v3.27.24, the author's request
        self.assertEqual(pdfmd.build_parser().parse_args(["--config"]).setup, "")
        self.assertEqual(pdfmd.build_parser().parse_args(["--config", "fancy"]).setup, "fancy")
        self.assertIn("rows of switched-off features are hidden", self.pdfmd("--config", stdin="q\n").stdout)

    def test_setup_hides_their_rows_and_d_switches_features(self):
        done = self.pdfmd("--setup", stdin="q\n")
        self.assertIn("rows of switched-off features are hidden", done.stdout)
        self.assertNotIn("Backup file names", done.stdout)
        self.assertIn("Number code lines", done.stdout)
        from pdfmd_help import DISABLEABLE
        number = DISABLEABLE.index("code") + 1
        done = self.pdfmd("--setup", stdin=f"d\n{number}\ns\n", config="disabled: [history]\n")
        self.assertEqual(yaml.safe_load((self.directory / "config.yaml").read_text(encoding="utf-8"))["disabled"],
                         ["history", "code"])                              # in the order of the list


class Registry(unittest.TestCase):
    def test_put_and_get_nest_and_prune(self):
        config: dict = {}
        registry.put(config, "options.office.latex", "off")
        registry.put(config, "options.cache.aux", True)
        self.assertEqual(registry.get(config, "options.office.latex"), "off")
        registry.put(config, "options.office.latex", None)
        self.assertEqual(config, {"options": {"cache": {"aux": True}}})
        registry.put(config, "options.cache.aux", None)
        self.assertEqual(config, {})

    def test_calc_and_csv_scalar_shorthand_survives_detail_edits(self):
        for feature in ("calc", "csv"):
            for scalar in (False, "off", True, "on"):
                with self.subTest(feature=feature, scalar=scalar):
                    config = {"options": {feature: scalar}}
                    registry.put(config, f"options.{feature}.digits", "4sf")
                    self.assertEqual(config["options"][feature], {"enabled": scalar, "digits": "4sf"})
                    registry.put(config, f"options.{feature}.digits", None)
                    self.assertEqual(config["options"][feature], {"enabled": scalar})
                    registry.put(config, f"options.{feature}.enabled", True)
                    self.assertIs(config["options"][feature]["enabled"], True)

    def test_table_help_describes_box_titles_and_current_vertical_alignment(self):
        by_key = {setting.key: setting for setting in SETTINGS}
        self.assertIn("spanning header", by_key["options.table-ascii"].help)
        self.assertIn("--fix-tables", by_key["options.table-ascii"].help)
        self.assertIn("Word and ODT store the alignment", by_key["options.table-valign"].help)
        mode = by_key["options.table-height-mode"]
        self.assertEqual(mode.default, "grow")
        self.assertEqual([value for value, _ in mode.choices], ["grow", "pin"])
        self.assertIn("&pin&", mode.help)
        shrink = by_key["options.table-height-shrink"]
        self.assertEqual(shrink.default, "off")
        self.assertEqual([value for value, _ in shrink.choices], ["on", "off"])
        self.assertIn("&no-shrink&", shrink.help)
        floor = by_key["options.table-height-shrink-min"]
        self.assertEqual(floor.unset, "50% of the original size")

    def test_every_setting_has_a_key_a_kind_and_choices(self):
        for setting in SETTINGS:
            self.assertIn(setting.kind, ("choice", "multi", "text", "action"))
            self.assertIn(setting.store, ("config", "metadata"))
            self.assertEqual(bool(setting.choices), setting.kind not in ("text", "action"), setting.key)

    def test_an_unset_setting_says_what_pdfmd_does_instead(self):
        for setting in SETTINGS:
            self.assertTrue(setting.unset or setting.default, f"{setting.key}: nothing says what the default is")
            self.assertNotIn("not set", registry.shown(setting, None), setting.key)
        for key in registry.UNSET:
            self.assertIn(key, [setting.key for setting in SETTINGS], f"UNSET names {key}, which is no setting")

    def test_the_screen_shows_the_fonts_pdfmd_picks(self):
        by_key = {setting.key: setting for setting in SETTINGS}
        self.assertIn("STIX Two Text", registry.shown(by_key["mainfont"], None))
        self.assertIn("Monaspace Neon", registry.shown(by_key["monofont"], None))
        self.assertIn("JetBrains Mono", registry.shown(by_key["monofont"], None))
        self.assertEqual(registry.shown(by_key["mainfont"], "Georgia"), "Georgia")


@unittest.skipUnless(fancy.available(), "needs prompt_toolkit")
class Fancy(unittest.TestCase):
    def drive(self, keys: str, stores: dict, ask=None):
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        with create_pipe_input() as pipe:
            pipe.send_text(keys)
            return fancy.run(stores, SETTINGS, "config.yaml", input=pipe, output=DummyOutput(), ask=ask)

    def test_space_cycles_a_choice_and_s_saves(self):
        stores: dict = {}
        down = "j" * [s.key for s in SETTINGS].index("options.fallback")
        self.assertTrue(self.drive(down + " s", stores))          # unset -> first choice
        self.assertEqual(stores["config"], {"options": {"fallback": "word"}})

    def test_row_spacing_uses_the_same_minimum_as_plain_setup(self):
        down = "j" * (number("options.table-row-spacing") - 1)
        stores = {"config": {"options": {"table-row-spacing": 1.4}}}
        self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: "0.5"))
        self.assertEqual(stores["config"]["options"]["table-row-spacing"], 1.4)
        self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: "1.0"))
        self.assertEqual(stores["config"]["options"]["table-row-spacing"], 1)

    @unittest.skipUnless(getattr(sys, "get_int_max_str_digits", lambda: 0)(), "needs an integer conversion limit")
    def test_wikilink_depth_conversion_limit_keeps_the_fancy_setup_value(self):
        key = "wikilink-embed-depth"
        down = "j" * (number("options." + key) - 1)
        digits = "9" * (sys.get_int_max_str_digits() + 1)
        stores = {"config": {"options": {key: 1}}}
        self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: digits))
        self.assertEqual(stores["config"]["options"][key], 1)

    def test_image_quality_checks_the_export_range(self):
        down = "j" * (number("options.image-quality") - 1)
        for answer, expected in (("0", 50), ("101", 50), ("1", 1), ("100", 100)):
            with self.subTest(answer=answer):
                stores = {"config": {"options": {"image-quality": 50}}}
                self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: answer))
                self.assertEqual(stores["config"]["options"]["image-quality"], expected)

    def test_removing_the_last_family_stores_none_and_r_restores_the_default(self):
        for key in ("options.markup", "options.pagebreak"):
            with self.subTest(key=key):
                setting = next(item for item in SETTINGS if item.key == key)
                stores = {"config": {}}
                registry.write(stores, setting, [setting.choices[0][0]])
                down = "j" * [item.key for item in SETTINGS].index(key)
                self.assertTrue(self.drive(down + "\r \rs", stores))
                self.assertEqual(registry.read(stores, setting), [])
                self.assertTrue(self.drive(down + "rs", stores))
                self.assertIsNone(registry.read(stores, setting))

    def test_a_text_setting_is_asked_for_and_stored_in_its_file(self):
        stores: dict = {}
        self.assertTrue(self.drive("\rs", stores, ask=lambda setting, now: "Ali P."))   # the first row is the author
        self.assertEqual(stores["metadata"], {"author": "Ali P."})

    def test_editing_details_preserves_disabled_scalar_features(self):
        for feature, field, answer in (("calc", "digits", "4sf"), ("csv", "rows", "4")):
            with self.subTest(feature=feature):
                stores = {"config": {"options": {feature: False}}}
                down = "j" * [item.key for item in SETTINGS].index(f"options.{feature}.{field}")
                self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: answer))
                self.assertIs(stores["config"]["options"][feature].get("enabled"), False)
                with tempfile.TemporaryDirectory(prefix="pdfmd-setup-reader-") as directory:
                    doc = Path(directory) / "doc.md"
                    doc.write_text("---\n" + yaml.safe_dump({"pdfmd-options": stores["config"]["options"]}) + "---\n", encoding="utf-8")
                    reader = pdfmd.calc_is_off if feature == "calc" else pdfmd.csv_is_off
                    self.assertTrue(reader(doc, []))

    def test_table_counts_accept_zero_and_reject_all(self):
        for key in ("options.table-keep", "options.table-caption-colon-words"):
            setting = next(item for item in SETTINGS if item.key == key)
            down = "j" * [item.key for item in SETTINGS].index(key)
            stores = {"config": {}}
            self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: "0"))
            self.assertEqual(registry.read(stores, setting), 0)
            self.assertTrue(self.drive(down + "\rs", stores, ask=lambda setting, now: "all"))
            self.assertEqual(registry.read(stores, setting), 0)

    def test_q_quits_without_saving(self):
        stores: dict = {}
        self.assertFalse(self.drive("q", stores))
        self.assertEqual(stores.get("config", {}), {})

    def test_d_opens_the_features_and_r_resets_a_row(self):
        stores: dict = {"config": {"options": {"fallback": "box"}}}
        down = "j" * [s.key for s in SETTINGS].index("options.fallback")
        self.assertTrue(self.drive("d \r" + down + "rs", stores))          # d, space toggles the first, enter back
        self.assertEqual(stores["config"]["disabled"], [registry.feature_choices()[0][0]])
        self.assertNotIn("fallback", stores["config"].get("options", {}))

    def test_o_shows_what_is_left_out_and_a_key_goes_back(self):
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        stores: dict = {}
        with create_pipe_input() as pipe:
            pipe.send_text("oqq")                     # o shows the list, q goes back, q quits
            saved = fancy.run(stores, SETTINGS, "config.yaml", input=pipe, output=DummyOutput(),
                              left_out=inventory.omitted_lines())
        self.assertFalse(saved)


if __name__ == "__main__":
    unittest.main()
