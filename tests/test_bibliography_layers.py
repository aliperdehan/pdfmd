"""Bibliography sources accumulate in the existing metadata layer order (D61)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from env_support import can_symlink  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class Tree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.doc = self.root / "course" / "report"
        self.doc.mkdir(parents=True)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1", "PDFMD_BUILD_LOG": "off",
                    "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_CACHE_HOME": str(self.root / "cache"), "LOCALAPPDATA": str(self.root / "cache"),
                    "XDG_DATA_HOME": str(self.root / "data")}

    def write(self, name, text):
        path = self.doc / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def bib(self, name, key, title):
        return self.write(name, f"@book{{{key}, title={{{title}}}, author={{Example, A.}}, year={{2020}}}}\n")

    def run_pdfmd(self, *args, target="html"):
        return subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "d.md", "--to", target,
                               "-o", "out." + target, "--no-stamp", "--no-backup", *args], cwd=self.doc,
                              env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")

    def output(self, done, target="html"):
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return (self.doc / ("out." + target)).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Layers(Tree):
    def test_citation_aliases_follow_the_option_layers(self):
        self.bib("refs.bib", "book", "Aliased Book")
        self.bib("other.bib", "other", "Other Book")
        self.env["PDFMD_CONFIG"] = str(self.write("user.yaml", "options: {citation-aliases: {global: book, short: other}}\n"))
        self.write("../.pdfmd/config.yaml", "options: {citation-aliases: {project: book}}\n")
        self.write(".pdfmd/config.yaml", "options: {citation-aliases: {folder: book}}\n")
        self.write("d.yaml", "pdfmd-options: {citation-aliases: {meta: book, short: other}}\n")
        self.write("d.md", "---\nbibliography: [refs.bib, other.bib]\n"
                   "pdfmd-options: {citation-aliases: {short: book}}\n---\n"
                   "[@global; @project; @folder; @meta; @short, p. 7]\n")
        done = self.run_pdfmd()
        html = self.output(done)
        self.assertIn('data-cites="book book book book book"', html)
        self.assertIn("Aliased Book", html)
        self.assertNotIn("Other Book", html)
        self.assertNotIn("Citeproc: citation", done.stderr)
        for writer in ("latex", "typst", "gfm", "rst"):
            with self.subTest(writer=writer):
                self.assertIn("Aliased Book", self.output(self.run_pdfmd(target=writer), writer))

    def test_citation_aliases_keep_real_keys_and_warn_about_missing_targets(self):
        self.bib("refs.bib", "book", "Real Book")
        self.write("d.md", "---\nbibliography: refs.bib\n"
                   "references: [{id: inline, type: book, title: Inline Book}]\n"
                   "pdfmd-options: {citation-aliases: {book: inline, gone: missing, short: inline}}\n"
                   "---\n[@book; @short; @gone]\n")
        done = self.run_pdfmd("--no-citeproc", "--citeproc")
        html = self.output(done)
        self.assertIn("Real Book", html)
        self.assertIn("Inline Book", html)
        self.assertIn('data-cites="book inline gone"', html)
        self.assertIn("citation-aliases: 'book' is a bibliography key", done.stderr)
        self.assertIn("citation-aliases: 'gone' targets missing key 'missing'", done.stderr)

        quiet = self.run_pdfmd("--no-citeproc", "--citeproc", "--chatter", "result", "--log", "aliases.log")
        self.assertEqual(quiet.returncode, 0, quiet.stdout + quiet.stderr)
        transcript = (self.doc / "aliases.log").read_text(encoding="utf-8")
        for message in ("citation-aliases: 'book' is a bibliography key",
                        "citation-aliases: 'gone' targets missing key 'missing'"):
            self.assertNotIn(message, quiet.stderr)
            self.assertEqual(transcript.count(message), 1)

    def test_citation_alias_target_can_be_found_by_bibliography_discovery(self):
        self.bib("sources.bib", "long-key", "Discovered Book")
        self.write("d.md", "---\npdfmd-options: {citation-aliases: {short: long-key}}\n---\n[@short]\n")
        done = self.run_pdfmd()
        html = self.output(done)
        self.assertIn('data-cites="long-key"', html)
        self.assertIn("Discovered Book", html)

    def test_sources_from_every_layer_and_plus_keys_add(self):
        layers = [("../.pdfmd/metadata.yaml", "folder"), ("../metadata/metadata.yaml", "parent"),
                  ("metadata/metadata.yaml", "accessory"), ("d.yaml", "local")]
        for name, key in layers:
            self.bib(key + ".bib", key, key.title() + " Book")
            self.write(name, f"bibliography: {self.doc / (key + '.bib')}\n")
        self.bib("front.bib", "front", "Front Book")
        self.bib("plus.bib", "plus", "Plus Book")
        self.write("d.md", "---\nbibliography: front.bib\nbibliography+: plus.bib\n---\n"
                   "[@folder; @parent; @accessory; @local; @front; @plus]\n")
        text = self.output(self.run_pdfmd())
        for key in ("folder", "parent", "accessory", "local", "front", "plus"):
            self.assertIn(key.title() + " Book", text)

    def test_each_clashing_key_warns_once_names_both_files_and_strict_counts_it(self):
        self.bib("low.bib", "same", "Lower Book")
        self.bib("high.bib", "same", "Higher Book")
        self.write("metadata.yaml", "bibliography: low.bib\n")
        self.write("d.md", "---\nbibliography: high.bib\n---\n[@same]\n")
        done = self.run_pdfmd()
        text = self.output(done)
        self.assertIn("Higher Book", text)
        self.assertNotIn("Lower Book", text)
        warnings = [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("WARN") and "same" in line]
        self.assertEqual(len(warnings), 1, done.stdout + done.stderr)
        self.assertIn("high.bib", warnings[0])
        self.assertIn("low.bib", warnings[0])
        strict = self.run_pdfmd("--strict")
        self.assertNotEqual(strict.returncode, 0)
        self.assertIn("strict", (strict.stdout + strict.stderr).lower())

    def test_inline_precedence_is_per_layer_not_all_references_over_all_files(self):
        self.bib("front.bib", "same", "Document File")
        self.write("metadata.yaml", "references: [{id: same, type: book, title: Lower Inline}]\n")
        self.write("d.md", "---\nbibliography: front.bib\n---\n[@same]\n")
        text = self.output(self.run_pdfmd())
        self.assertIn("Document File", text)
        self.assertNotIn("Lower Inline", text)
        self.write("d.md", "---\nbibliography: front.bib\nreferences: [{id: same, type: book, title: Document Inline}]\n---\n[@same]\n")
        text = self.output(self.run_pdfmd())
        self.assertIn("Document Inline", text)
        self.assertNotIn("Document File", text)

    def test_cli_bibliographies_and_metadata_forms_are_highest_and_additive(self):
        self.bib("front.bib", "same", "Document File")
        self.bib("cli.bib", "same", "Command File")
        self.bib("other.bib", "other", "Other Command")
        self.write("d.md", "---\nbibliography: front.bib\nreferences: [{id: same, type: book, title: Document Inline}]\n---\n[@same; @other]\n")
        for args in [("--bibliography", "cli.bib"), ("--bibliography=cli.bib",),
                     ("-M", "bibliography=cli.bib"), ("-Mbibliography:cli.bib",),
                     ("--metadata=bibliography=cli.bib",)]:
            with self.subTest(args=args):
                text = self.output(self.run_pdfmd(*args, "--bibliography", "other.bib"))
                self.assertIn("Command File", text)
                self.assertIn("Other Command", text)
                self.assertNotIn("Document Inline", text)

    def test_explicit_metadata_is_above_document_but_variables_are_not_sources(self):
        self.write("named.yaml", "references: [{id: same, type: book, title: Explicit Inline}]\n")
        self.write("d.md", "---\nreferences: [{id: same, type: book, title: Document Inline}]\n---\n[@same]\n")
        done = self.run_pdfmd("-y", "named.yaml", "-V", "references=Template Only")
        text = self.output(done)
        self.assertIn("Explicit Inline", text)
        self.assertNotIn("Document Inline", text)
        self.assertNotIn("Template Only", text)

    def test_folder_metadata_wins_only_when_explicitly_selected(self):
        self.write(".pdfmd/metadata.yaml", "references: [{id: same, type: book, title: Folder Book}]\n")
        self.write("d.md", "---\nreferences: [{id: same, type: book, title: Document Book}]\n---\n[@same]\n")
        automatic = self.output(self.run_pdfmd())
        self.assertIn("Document Book", automatic)
        self.assertNotIn("Folder Book", automatic)
        explicit = self.output(self.run_pdfmd("-y", ".pdfmd/metadata.yaml"))
        self.assertIn("Folder Book", explicit)
        self.assertNotIn("Document Book", explicit)

    def test_explicit_bibliography_priority_follows_metadata_file_order(self):
        folder, local = ".pdfmd/metadata.yaml", "named.yaml"
        self.bib("folder.bib", "same", "Folder Book")
        self.bib("local.bib", "same", "Local Book")
        self.write(folder, "bibliography: folder.bib\n")
        self.write(local, "bibliography: local.bib\n")
        self.write("d.md", "[@same]\n")
        for mode, paths, winner, loser in (
            ("first", (folder, local), "Folder Book", "Local Book"),
            ("first", (local, folder), "Local Book", "Folder Book"),
            ("later", (folder, local), "Local Book", "Folder Book"),
            ("later", (local, folder), "Folder Book", "Local Book"),
        ):
            with self.subTest(mode=mode, paths=paths):
                html = self.output(self.run_pdfmd("-y", paths[0], paths[1], "--metadata-precedence", mode))
                self.assertIn(winner, html)
                self.assertNotIn(loser, html)

    def test_json_yaml_and_bibtex_clashes_preserve_unique_entries(self):
        self.write("refs.json", json.dumps([{"id": "same", "type": "book", "title": "JSON Winner"},
                                           {"id": "json", "type": "book", "title": "JSON Unique"}]))
        self.write("refs.yaml", "references: [{id: same, type: book, title: YAML Loser}, {id: yaml, type: book, title: YAML Unique}]\n")
        self.bib("refs.bib", "same", "Bib Loser")
        self.write("d.md", "---\nbibliography: [refs.bib, refs.yaml, refs.json]\n---\n[@same; @json; @yaml]\n")
        done = self.run_pdfmd()
        text = self.output(done)
        for title in ("JSON Winner", "JSON Unique", "YAML Unique"):
            self.assertIn(title, text)
        for title in ("YAML Loser", "Bib Loser"):
            self.assertNotIn(title, text)
        warnings = [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("WARN") and "same" in line]
        self.assertEqual(len(warnings), 1)
        for name in ("refs.json", "refs.yaml", "refs.bib"):
            self.assertIn(name, warnings[0])

    def test_natbib_and_biblatex_receive_all_files_and_inline_references(self):
        cache = self.root / "cache_with_underscores"
        self.env.update(XDG_CACHE_HOME=str(cache), LOCALAPPDATA=str(cache))
        self.bib("low.bib", "low", "Low Book")
        self.bib("high.bib", "high", "High Book")
        self.write("metadata.yaml", "bibliography: low.bib\n")
        self.write("d.md", "---\nbibliography: high.bib\nreferences: [{id: inline, type: book, title: Inline Book}]\n---\n[@low; @high; @inline]\n")
        for mode in ("natbib", "biblatex"):
            with self.subTest(mode=mode):
                tex = self.output(self.run_pdfmd("--" + mode, target="tex"), "tex")
                self.assertIn("low.bib" if mode == "biblatex" else "low", tex)
                self.assertIn("high.bib" if mode == "biblatex" else "high", tex)
                self.assertIn("inline", tex)
                # The generated bib resource, not merely a citation command, must hold the inline entry.
                resources = list(cache.rglob("*.bib"))
                self.assertTrue(any("Inline {Book}" in p.read_text(encoding="utf-8") for p in resources))
                for resource in resources:
                    self.assertIn(resource.resolve().as_posix(), tex)     # paths reach BibTeX/Biber literally, including `_`

    def test_typst_keeps_inline_references_when_a_latex_engine_is_configured(self):
        self.env["PDFMD_CONFIG"] = str(self.write("../../user.yaml",
                                                 "options: {outside-project-bibliography: refuse}\n"))
        for method in ("biblatex", "natbib"):
            with self.subTest(method=method):
                self.write("d.md", "---\ntitle: Test\nreferences: [{id: inline, type: book, title: Inline Book}]\n"
                           f"pdfmd-options: {{citation-engine: {method}}}\n---\n\n[@inline]\n")
                done = self.run_pdfmd("--no-citeproc", "--standalone", target="typst")
                typ = self.output(done, "typst")
                self.assertNotIn("#bibliography(", typ)
                self.assertFalse(list((self.root / "cache").rglob("*.bib")))
                self.assertNotIn("outside-project bibliography refused", done.stderr)

    def test_outside_bibliography_keeps_its_cached_copy_and_names_raw_tex(self):
        original = self.bib("../shared refs%2024.bib", "outside", "Outside Book")
        original.write_text(original.read_text(encoding="utf-8") + '@PREAMBLE{"example"}\n', encoding="utf-8")
        self.write("d.md", "---\nbibliography: ../shared refs%2024.bib\n---\n[@outside]\n")
        done = self.run_pdfmd("--biblatex", target="tex")
        tex = self.output(done, "tex")
        aliases = list((self.root / "cache").rglob("*.bib"))
        self.assertEqual(len(aliases), 1)
        self.assertEqual(aliases[0].read_bytes(), original.read_bytes())
        self.assertIn(r"\addbibresource{" + aliases[0].resolve().as_posix() + "}", tex)
        self.assertIn("raw TeX", done.stderr)
        self.assertIn("outside-project-bibliography: refuse", done.stderr)

    def test_refusal_excludes_outside_data_from_metadata_and_cli(self):
        self.bib("../outside.bib", "outside", "Outside BibTeX")
        self.write("../outside.json", '[{"id":"json","type":"book","title":"Outside JSON"}]\n')
        self.write("../outside.yaml", "references: [{id: yaml, type: book, title: Outside YAML}]\n")
        self.bib("local.bib", "local", "Local Book")
        self.write("d.md", "---\nbibliography: [../outside.bib, ../outside.yaml, local.bib]\n"
                   "pdfmd-options: {outside-project-bibliography: allow}\n---\n"
                   "[@local; @outside; @json; @yaml]\n")
        flag = ("--bibliography", "../outside.json")
        allowed = self.run_pdfmd(*flag)
        for name in ("BibTeX", "JSON", "YAML"):
            self.assertIn("Outside " + name, self.output(allowed))
        self.assertNotIn("raw TeX", allowed.stderr)

        self.env["PDFMD_CONFIG"] = str(self.write("../../user.yaml",
                                                 "options: {outside-project-bibliography: refuse}\n"))
        denied = self.run_pdfmd(*flag, "--json")
        html = self.output(denied)
        self.assertIn("Local Book", html)
        for extension in ("bib", "json", "yaml"):
            self.assertIn("outside." + extension, denied.stderr)
        self.assertIn("outside-project-bibliography: allow", denied.stderr)
        self.assertIn("outside-bibliography-refused", denied.stdout)
        for name in ("BibTeX", "JSON", "YAML"):
            self.assertNotIn("Outside " + name, html)

    def test_shared_outside_bibliography_warns_once_per_serial_batch_document(self):
        self.write("../shared.bib", '@preamble{"example"}\n@book{one, title={Book}}\n')
        for name in ("a.md", "b.md"):
            self.write(name, "---\ntitle: Test\nbibliography: [../shared.bib, ../shared.bib]\n---\n\nText.\n")
        for policy, warning in (("refuse", "outside-project bibliography refused"),
                                ("allow", "outside-project bibliography contains a BibTeX @preamble")):
            with self.subTest(policy=policy):
                self.env["PDFMD_CONFIG"] = str(self.write("../../user.yaml",
                                                         f"options: {{outside-project-bibliography: {policy}}}\n"))
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "-b", ".", "-j", "1",
                                       "--to", "html", "--strict", "--no-backup", "--no-stamp"],
                                      cwd=self.doc, env=self.env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, encoding="utf-8")
                log = done.stdout + done.stderr
                self.assertEqual(done.returncode, 1, log)
                # The strict failure summary repeats each warning with indentation.
                reports = [line for line in log.splitlines() if line.startswith("WARN") and warning in line]
                self.assertEqual(len(reports), 2, log)
                self.assertEqual(log.count("--strict: the build printed"), 2, log)

    def test_refusal_covers_a_bibliography_named_only_by_defaults(self):
        self.bib("../shared.bib", "outside", "Outside Defaults Book")
        self.write("d.md", "---\ntitle: T\n---\n\n[@outside]\n")
        self.write("reading.yaml", "bibliography: ../shared.bib\nciteproc: true\n")
        flags = ("--defaults=reading.yaml", "--no-auto", "bib")
        self.assertIn("Outside Defaults Book", self.output(self.run_pdfmd(*flags)))
        (self.doc / "out.html").unlink()
        self.env["PDFMD_CONFIG"] = str(self.write("../../user.yaml",
                                                 "options: {outside-project-bibliography: refuse}\n"))
        for mode in ("--json", "--check"):
            with self.subTest(mode=mode):
                denied = self.run_pdfmd(*flags, mode)
                self.assertIn("outside-project bibliography refused", denied.stderr)
                self.assertIn("shared.bib", denied.stderr)
                if mode == "--json":
                    self.assertEqual(denied.returncode, 2, denied.stdout + denied.stderr)
                    self.assertIn("outside-bibliography-refused", denied.stdout)
                    self.assertFalse((self.doc / "out.html").exists())

    def test_a_file_beside_the_document_keeps_its_name_in_the_native_writers(self):
        """Pandoc 3.1.3 writes the bibliography command with every `_` of a long absolute path escaped (Pandoc issue 7414), which broke
        natbib in a temporary folder whose name has one; the name as written is what 3.33.231 and earlier gave it."""
        self.bib("low.bib", "low", "Low Book")
        self.write("d.md", "---\nbibliography: low.bib\n---\n[@low]\n")
        for mode, command in (("natbib", r"\bibliography{"), ("biblatex", r"\addbibresource{")):
            with self.subTest(mode=mode):
                tex = self.output(self.run_pdfmd("--" + mode, target="tex"), "tex")
                self.assertIn(command + "low.bib}", tex)
                self.assertNotIn(str(self.root), tex)

    def test_repeated_file_is_not_a_clash(self):
        self.bib("refs.bib", "same", "Single Book")
        self.write("metadata.yaml", "bibliography: refs.bib\n")
        self.write("d.md", "---\nbibliography: refs.bib\n---\n[@same]\n")
        done = self.run_pdfmd()
        self.assertIn("Single Book", self.output(done))
        self.assertNotIn("WARN", done.stderr)

    def test_every_key_warns_even_when_entries_are_identical(self):
        text = "@book{one, title={Identical}}\n@book{two, title={Identical}}\n"
        self.write("one.bib", text)
        self.write("two.bib", text)
        self.write("d.md", "---\nbibliography: [one.bib, two.bib]\n---\n[@one; @two]\n")
        done = self.run_pdfmd()
        self.output(done)
        warnings = [line for line in done.stderr.splitlines() if line.startswith("WARN")]
        self.assertEqual(len(warnings), 2, done.stderr)
        for key in ("one", "two"):
            self.assertTrue(any(f"key {key}:" in line and "one.bib" in line and "two.bib" in line for line in warnings))

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_same_named_files_use_existing_resource_lookup_and_symlink_target(self):
        self.bib("metadata/refs.bib", "accessory", "Accessory Book")
        self.write("metadata/metadata.yaml", "bibliography: refs.bib\n")
        self.write("d.md", "---\ntitle: T\n---\n[@accessory]\n")
        self.assertIn("Accessory Book", self.output(self.run_pdfmd()))
        # A symlinked metadata file's real directory is already on the resource path.
        (self.doc / "metadata/metadata.yaml").unlink()
        self.bib("../shared/other.bib", "shared", "Shared Book")
        real = self.write("../shared/shared.yaml", "bibliography: other.bib\n")
        (self.doc / "metadata/metadata.yaml").symlink_to(real)
        self.write("d.md", "[@shared]\n")
        self.assertIn("Shared Book", self.output(self.run_pdfmd()))

    def pdf_build(self, method):
        if not all(shutil.which(tool) for tool in ("pdflatex", "pdftotext", *({"natbib": ["bibtex"], "biblatex": ["biber"]}.get(method, [])))):
            self.skipTest("needs TeX, its bibliography tool and pdftotext")
        self.bib("low.bib", "same", "Losing Book")
        with (self.doc / "low.bib").open("a", encoding="utf-8") as handle:
            handle.write("@book{low, title={Lower Unique}, author={Example, A.}, year={2020}}\n")
        self.bib("high.bib", "same", "Winning Book")
        self.write("metadata.yaml", "bibliography: low.bib\n")
        self.write("d.md", "---\nbibliography: high.bib\nreferences: [{id: inline, type: book, title: Inline Book}]\n"
                   f"pdfmd-options: {{citation-engine: {method}}}\n---\n[@same; @low; @inline]\n")
        done = self.run_pdfmd("-e", "pdflatex", "--no-cache", "--engine-fallback", "missing", target="pdf")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = subprocess.run(["pdftotext", str(self.doc / "out.pdf"), "-"],
                              capture_output=True, text=True, encoding="utf-8", check=True).stdout
        for title in ("Winning Book", "Lower Unique", "Inline Book"):
            self.assertIn(title, text)
        self.assertNotIn("Losing Book", text)

    def test_citeproc_pdf(self):
        self.pdf_build("citeproc")

    def test_natbib_pdf(self):
        self.pdf_build("natbib")

    def test_biblatex_pdf(self):
        self.pdf_build("biblatex")

    def test_tex_safe_cache_keeps_standalone_bibliographies_reusable(self):
        original = self.bib("refs%2024.bib", "book", "Reusable Book")
        self.write("d.md", "---\nbibliography: refs%2024.bib\n"
                   "pdfmd-options: {citation-engine: natbib}\n---\n[@book]\n")
        hostile = self.root / "100% complete #1"
        safe = self.root / "tex-cache"
        self.env.update(XDG_CACHE_HOME=str(hostile), LOCALAPPDATA=str(hostile))
        config = self.write("../../user.yaml",
                            "options: {tex-safe-cache-dir: " + json.dumps(safe.as_posix()) + "}\n")
        self.env["PDFMD_CONFIG"] = str(config)
        tex = self.output(self.run_pdfmd(target="tex"), "tex")
        self.assertIn(r"\bibliography{", tex)
        self.assertNotIn(r"100\% complete", tex)
        aliases = list(safe.rglob("*.bib"))
        self.assertEqual(len(aliases), 1)
        self.assertIn(aliases[0].resolve().as_posix(), tex)
        self.assertEqual(aliases[0].read_bytes(), original.read_bytes())

        if all(shutil.which(tool) for tool in ("pdflatex", "bibtex", "pdftotext")):
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "out.tex", "-e", "pdflatex",
                                   "--no-stamp", "--no-backup", "--no-shrink"], cwd=self.doc, env=self.env,
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            text = subprocess.run(["pdftotext", "out.pdf", "-"], cwd=self.doc, env=self.env,
                                  capture_output=True, text=True, encoding="utf-8", check=True).stdout
            self.assertIn("Reusable Book", text)

        config.write_text("options: {tex-safe-cache-dir: " + json.dumps(hostile.as_posix()) + "}\n",
                          encoding="utf-8")
        invalid = self.run_pdfmd(target="tex")
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("options.tex-safe-cache-dir must name an absolute, writable folder", invalid.stderr)

    def test_tex_safe_cache_blocked_child_falls_back_only_for_that_asset(self):
        original = self.bib("refs%2024.bib", "book", "Cached Book")
        self.write("d.md", "---\nbibliography: refs%2024.bib\n"
                   "pdfmd-options: {paragraph-spacing: 3pt}\n---\n[@book]\n")
        safe = self.root / "tex-cache"
        safe.mkdir()
        blocked = safe / "bibliography"
        blocked.write_text("keep this file", encoding="utf-8")
        unused = safe / "images"
        unused.write_text("keep this file too", encoding="utf-8")
        config = self.write("../../user.yaml",
                            "options: {tex-safe-cache-dir: " + json.dumps(safe.as_posix()) + "}\n")
        self.env["PDFMD_CONFIG"] = str(config)

        done = self.run_pdfmd("--biblatex", "--json", target="tex")
        tex = self.output(done, "tex")
        alias, = (self.root / "cache" / "pdfmd" / "bibliography").glob("*.bib")
        self.assertEqual(alias.read_bytes(), original.read_bytes())
        self.assertIn(r"\addbibresource{" + alias.as_posix() + "}", tex)
        self.assertTrue(list((safe / "tex").glob("parskip-*.tex")))
        notes = [entry for entry in json.loads(done.stdout)["notes"]
                 if entry["id"] == "tex-cache-child-fallback"]
        self.assertEqual(len(notes), 1)
        self.assertIn(str(blocked), notes[0]["text"])
        self.assertIn("tex-safe-cache-dir", notes[0]["text"])
        self.assertEqual(done.stderr.count(str(blocked)), 1)
        self.assertEqual(blocked.read_text(encoding="utf-8"), "keep this file")
        self.assertEqual(unused.read_text(encoding="utf-8"), "keep this file too")

    def test_tex_safe_cache_bad_paths_have_a_named_diagnostic(self):
        self.write("d.md", "---\ntitle: T\n---\n\nText.\n")
        config = self.write("../../user.yaml", "")
        self.env["PDFMD_CONFIG"] = str(config)
        safe = self.root / "cache-root"
        safe.mkdir()
        cases = [safe.as_posix() + "\x00"]
        if can_symlink():
            loop = self.root / "loop"
            loop.symlink_to(loop)
            cases.append(loop.as_posix())
        for path in cases:
            with self.subTest(path=path):
                config.write_text("options: {tex-safe-cache-dir: " + json.dumps(path) + "}\n", encoding="utf-8")
                done = self.run_pdfmd("--json", target="tex")
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("tex-cache-directory", done.stdout)
                self.assertNotIn("Traceback", done.stderr)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_tex_safe_cache_children_cannot_link_outside_the_root(self):
        self.write("d.md", "---\ntitle: T\n---\n\nText.\n")
        safe = self.root / "cache-root"
        safe.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        config = self.write("../../user.yaml", "options: {tex-safe-cache-dir: " + json.dumps(safe.as_posix()) + "}\n")
        self.env["PDFMD_CONFIG"] = str(config)
        for name in ("tex", "bibliography", "images"):
            with self.subTest(child=name):
                link = safe / name
                link.symlink_to(outside, target_is_directory=True)
                try:
                    done = self.run_pdfmd("--json", target="tex")
                    self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                    self.assertIn("tex-cache-directory", done.stdout)
                    self.assertIn(name, done.stderr)
                    self.assertEqual(list(outside.iterdir()), [])
                finally:
                    link.unlink()

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_tex_safe_cache_fallback_children_cannot_link_outside(self):
        import pdfmd
        from pdfmd_base import UsageError

        safe = self.root / "safe"
        usual = self.root / "usual"
        outside = self.root / "outside"
        for folder in (safe, usual, outside):
            folder.mkdir()
        with mock.patch.object(pdfmd, "cache_root", return_value=usual), \
                mock.patch("pdfmd_config.limits.user_option", return_value=str(safe)):
            for name in ("tex", "bibliography", "images"):
                with self.subTest(child=name):
                    (safe / name).touch()
                    (usual / name).symlink_to(outside, target_is_directory=True)
                    with self.assertRaisesRegex(UsageError, f"{name} folder resolves outside"):
                        pdfmd.tex_export_cache(name)

    def test_tex_safe_cache_refuses_an_unresolvable_child(self):
        import pdfmd
        from pdfmd_base import UsageError

        safe = self.root / "safe"
        safe.mkdir()
        resolve = Path.resolve

        def fail_child(path, *args, **kwargs):
            if path == safe / "images":
                raise PermissionError("test cannot resolve images")
            return resolve(path, *args, **kwargs)

        with mock.patch("pdfmd_config.limits.user_option", return_value=str(safe)), \
                mock.patch.object(Path, "resolve", fail_child):
            with self.assertRaisesRegex(UsageError, "images folder"):
                pdfmd.tex_export_cache("tex")

    def test_tex_safe_cache_unwritable_directory_falls_back(self):
        import pdfmd

        safe = self.root / "safe"
        (safe / "bibliography").mkdir(parents=True)
        usual = self.root / "usual"
        access = os.access

        def deny_child(path, mode):
            return path != safe / "bibliography" and access(path, mode)

        with mock.patch.object(pdfmd, "cache_root", return_value=usual), \
                mock.patch("pdfmd_config.limits.user_option", return_value=str(safe)), \
                mock.patch("pdfmd_cache.os.access", side_effect=deny_child):
            self.assertEqual(pdfmd.tex_export_cache("bibliography"), usual / "bibliography")
            self.assertEqual(pdfmd.tex_export_cache("tex"), safe / "tex")

    def test_failed_native_cache_copy_names_the_recovery_setting(self):
        import contextlib
        import io

        import pdfmd
        from pdfmd_bibliography.sources import native_name

        original = self.bib("refs%2024.bib", "name", "Book")
        with mock.patch.object(pdfmd, "cache_root", return_value=self.root / "cache"), \
                mock.patch("pdfmd_base.atomic_file", side_effect=PermissionError("test write denied")), \
                contextlib.redirect_stderr(io.StringIO()) as messages:
            self.assertEqual(native_name(original.name, original), original.name)
        self.assertIn("tex-safe-cache-dir", messages.getvalue())

    def test_native_bibliography_with_percent_in_the_filename(self):
        original = self.bib("refs_%2024.bib", "book", "Percent Path Book")
        for method in ("natbib", "biblatex"):
            with self.subTest(method=method):
                self.write("d.md", "---\nbibliography: refs_%2024.bib\n"
                           f"pdfmd-options: {{citation-engine: {method}}}\n---\n[@book]\n")
                tex = self.output(self.run_pdfmd(target="tex"), "tex")
                self.assertNotIn("refs_%2024.bib}", tex)
                aliases = list((self.root / "cache").rglob("*.bib"))
                self.assertEqual(len(aliases), 1)
                self.assertIn(aliases[0].resolve().as_posix(), tex)
                self.assertEqual(aliases[0].read_bytes(), original.read_bytes())


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Literal(Tree):
    """The metadata file pdfmd hands Pandoc is Markdown: a path must come out of it exactly as it went in."""

    PATHS = (r"C:\Users\runneradmin\AppData\Local\Temp\tmp22wg_n_7.bib", "C:/Users/RUNNER~1/Temp/tmp_a_b/refs.bib",
             "/tmp/my refs/a_b_c.bib", "/tmp/x*y*/it's [1] <a>.bib", "../a...b/c--d.bib")

    def through_pandoc(self, names, reader="markdown"):
        sys.path.insert(0, str(ROOT / "lib"))
        try:
            from pdfmd_bibliography.sources import literal
        finally:
            sys.path.pop(0)
        merged = self.root / "merged.yaml"          # JSON is YAML, and CI has no PyYAML (pdfmd writes it with its own copy)
        merged.write_text(json.dumps({"bibliography": [literal(name) for name in names]}), encoding="utf-8")
        template = self.root / "t.txt"
        template.write_text("$for(bibliography)$$bibliography$\n$endfor$", encoding="utf-8")
        done = subprocess.run(["pandoc", "-f", reader, "-t", "plain", "--metadata-file", str(merged),
                               "--template", str(template)], input="x", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_a_path_with_backslashes_or_markdown_marks_reaches_pandoc_intact(self):
        for reader in ("markdown", "gfm", "commonmark_x"):
            with self.subTest(reader=reader):
                self.assertEqual(self.through_pandoc(self.PATHS, reader), list(self.PATHS))

    def test_plain_commonmark_reads_the_folders_and_drive_too(self):
        """Pandoc's plain `commonmark` reader keeps `\\/` and `\\:` as written, so they are not escaped (it also keeps `\\'`
        and `\\~`, which Pandoc's Markdown needs: a path with those is the one case it reads wrong)."""
        paths = [path for path in self.PATHS if "'" not in path and "~" not in path]
        self.assertEqual(self.through_pandoc(paths, "commonmark"), paths)

    def test_the_escape_is_only_backslashes_before_punctuation(self):
        sys.path.insert(0, str(ROOT / "lib"))
        try:
            from pdfmd_bibliography.sources import literal
        finally:
            sys.path.pop(0)
        self.assertEqual(literal(r"C:\a_b.bib"), r"C:\\a\_b\.bib")
        self.assertEqual(literal("/x/y:z"), "/x/y:z")
        self.assertEqual(literal("plain name 7"), "plain name 7")


class Native(Tree):
    def test_native_tier_still_says_citations_are_left_as_written(self):
        self.write("metadata.yaml", "references: [{id: low, type: book, title: Lower}]\n")
        self.write("d.md", "---\nreferences: [{id: high, type: book, title: Higher}]\n---\n[@low; @high]\n")
        done = self.run_pdfmd("-e", "inkmd", target="pdf")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("citation(s) left as written", done.stdout + done.stderr)


class TypstProject(unittest.TestCase):
    def test_only_the_effective_native_latex_route_converts_inline_references(self):
        from pdfmd_bibliography import sources

        self.document.write_text("---\nreferences: [{id: one, type: book}]\n---\n[@one]\n", encoding="utf-8")
        with mock.patch.object(sources, "native_references", return_value=self.resource) as convert:
            for flag in ("--biblatex", "--natbib"):
                result = sources.merge_sources([self.document], [], [flag], no_auto=["bib"])
                self.assertEqual(result, {"references": [{"id": "one", "type": "book"}], "bibliography": []})
            convert.assert_not_called()
            native = sources.merge_sources([self.document], [], [], no_auto=["bib"], native_latex=True)
            convert.assert_called_once_with([{"id": "one", "type": "book"}])
            self.assertEqual(native, {"references": [], "bibliography": [sources.literal(self.resource.as_posix())]})

    def test_latex_safe_copy_verifies_the_original_bytes(self):
        import hashlib
        from pdfmd_bibliography import sources
        from pdfmd_base import UsageError

        source = self.document.parent / "refs%2024.bib"
        data = b"@book{one,title={Book}}\r\n"
        source.write_bytes(data)
        self.document.write_text("---\nbibliography: refs%2024.bib\n---\n[@one]", encoding="utf-8")
        target = self.root / (hashlib.sha256(data).hexdigest() + ".bib")

        def merge():
            return sources.merge_sources([self.document], [], ["--biblatex"], no_auto=["bib"], native_latex=True)

        with mock.patch("pdfmd.tex_export_cache", return_value=self.root), \
                mock.patch.object(sources, "outside_policy", return_value="refuse"):
            self.assertEqual(merge()["bibliography"], [sources.literal(target.as_posix())])
            self.assertEqual(target.read_bytes(), data)
            for link in ([False, True] if can_symlink() else [False]):
                with self.subTest(link=link):
                    if link:
                        target.unlink()
                        target.symlink_to(source)
                    else:
                        target.write_bytes(b"wrong")
                    with self.assertRaisesRegex(UsageError, "bibliography cache"):
                        merge()
                    self.assertEqual(source.read_bytes(), data)

    @unittest.skipUnless(can_symlink(), "needs permission to create symlinks")
    def test_swap_after_admission_cannot_feed_the_merger(self):
        from pdfmd_bibliography import sources
        from pdfmd_base import UsageError
        local = self.document.with_suffix(".bib")
        local.write_bytes(b"@book{local,title={Local}}")
        self.document.write_text("---\nbibliography: page.bib\n---\n[@local]", encoding="utf-8")
        original = sources.read_entries

        def swap(path, **kwargs):
            local.unlink()
            local.symlink_to(self.resource)
            return original(path, **kwargs)

        with mock.patch.object(sources, "outside_policy", return_value="refuse"), \
                mock.patch.object(sources, "read_entries", side_effect=swap), \
                mock.patch("pdfmd.parse_bibliography") as parse:
            with self.assertRaisesRegex(UsageError, "changed"):
                sources.merge_sources([self.document], [], [], no_auto=["bib"])
            parse.assert_not_called()

    def test_same_drive_helper_pins_the_admitted_bytes(self):
        source = self.document.with_suffix(".bib")
        source.write_bytes(b"approved")
        with mock.patch("pdfmd_bibliography.sources.outside_policy", return_value="refuse"), \
                self.typst.project(self.document, []) as project:
            done = subprocess.run([sys.executable, "-I", self.typst.__file__, "bibliography", "check"],
                                  env=project.environment(None), capture_output=True,
                                  input=str(source).encode("utf-8"))
            self.assertEqual(done.returncode, 0, done.stderr)
            source.write_bytes(b"replacement")
            snapshot = Path(done.stdout.decode("utf-8"))
            self.assertEqual(snapshot.parent, project.scratch)
            self.assertEqual(snapshot.read_bytes(), b"approved")
        self.assertFalse(snapshot.exists())

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_drive_root_is_removed_only_once(self):
        wrapper = self.root / "roots.lua"
        script = ROOT / "lib" / "pdfmd_lua" / "typst_path.lua"
        wrapper.write_text(r'''
package.config = "\\" .. package.config:sub(2)
local path = dofile([[%s]])
function Pandoc(doc)
  for _, name in ipairs({"D://project/data/refs.bib", [[D:\\\project\data\refs.bib]],
                         "//host/share/project/data/refs.bib"}) do
    local result = path(name, nil, "bibliography")
    assert(result == "/project/data/refs.bib", result)
  end
end
''' % script.as_posix(), encoding="utf-8")
        done = subprocess.run(["pandoc", "-t", "plain", "--lua-filter", str(wrapper)],
                              capture_output=True, input="text", encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("repeated drive separators", done.stderr)

    def test_export_conflict_at_publication_preserves_both_destinations(self):
        from pdfmd_base import UsageError
        export = self.document.with_suffix(".typ")
        with self.typst.project(self.document, [], export) as project:
            self.typst.copy_resource(self.resource, project.staging, None)
            other = self.typst.copy_resource(self.document, project.staging, None)
            conflict = export.parent / other.name
            conflict.write_bytes(b"keep")
            with self.assertRaisesRegex(UsageError, "publish"):
                project.publish_export()
        self.assertEqual(list(export.parent.glob("pdfmd-*")), [conflict])
        self.assertEqual(conflict.read_bytes(), b"keep")

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_export_uses_the_selected_image_on_the_output_drive(self):
        wrapper = self.root / "export.lua"
        script = ROOT / "lib" / "pdfmd_lua" / "typst_path.lua"
        wrapper.write_text(r'''
package.config = "\\" .. package.config:sub(2)
local path = dofile([[%s]])
pandoc.pipe = function(program, args, input)
  assert(args[3] == "same-file")
  local files = pandoc.json.decode(input)
  assert(files[1] == "C:/shared/logo.png" and files[2] == "C:/out/logo.png")
  return "0"
end
function Pandoc(doc)
  assert(path("C:/shared/logo.png", "logo.png", "export") == "/shared/logo.png")
  assert(path("C:/out/logo.png", "logo.png", "export") == "logo.png")
end
''' % script.as_posix(), encoding="utf-8")
        with self.typst.project(self.document, [], self.document.with_suffix(".typ")) as project:
            env = project.environment(None)
            settings = json.loads(env["PDFMD_TYPST_PROJECT"])
            env["PDFMD_TYPST_PROJECT"] = json.dumps({**settings, "drive": "C:", "directory": "C:/out"})
            done = subprocess.run(["pandoc", "-t", "plain", "--lua-filter", str(wrapper)],
                                  env=env, capture_output=True, input="text", encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_successful_exports_can_share_a_copy(self):
        export = self.document.with_suffix(".typ")
        with self.typst.project(self.document, [], export) as first, \
                self.typst.project(self.document, [], export) as second:
            for project in (first, second):
                self.typst.copy_resource(self.resource, project.staging, None)
            first.publish_export()
            shared, = export.parent.glob("pdfmd-*.bib")
            original = shared.stat()
            second.publish_export()
            self.assertTrue(os.path.samestat(original, shared.stat()))
        self.assertEqual(shared.read_bytes(), self.resource.read_bytes())

    def test_failed_export_does_not_publish_partial_resources(self):
        large = self.root / "large.png"
        large.write_bytes(b"x" * 1024)
        export = self.document.with_suffix(".typ")
        shared = self.typst.copy_resource(large, export.parent, None)
        with self.typst.project(self.document, [], export) as project:
            project.limit = 0.0001
            for source in (self.resource, large):
                done = subprocess.run([sys.executable, "-I", self.typst.__file__, "image"],
                                      env=project.environment(None), capture_output=True,
                                      input=str(source).encode("utf-8"))
                self.assertEqual(done.returncode == 0, source == self.resource, done.stderr)
        self.assertEqual(list(export.parent.glob("pdfmd-*")), [shared])
        self.assertEqual(shared.read_bytes(), large.read_bytes())

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_unused_native_bibliography_and_style_are_not_staged(self):
        wrapper = self.root / "uncited.lua"
        script = ROOT / "lib" / "pdfmd_lua" / "bibliography_paths.lua"
        wrapper.write_text(r'''
PANDOC_SCRIPT_FILE = [[%s]]
package.config = "\\" .. package.config:sub(2)
dofile(PANDOC_SCRIPT_FILE)
local convert = Meta
function Meta(meta)
  meta.bibliography = pandoc.MetaString("C:/missing.bib")
  meta.csl = pandoc.MetaString("C:/missing.csl")
  return convert(meta)
end
function forbidden() error("unused resource requested") end
pandoc.pipe = forbidden
''' % script.as_posix(), encoding="utf-8")
        with self.typst.project(self.document, [], self.document.with_suffix(".typ")) as project:
            env = project.environment(None)
            settings = json.loads(env["PDFMD_TYPST_PROJECT"])
            env["PDFMD_TYPST_PROJECT"] = json.dumps({**settings, "drive": "D:"})
            for text, needed in [("Text.", False), ("[@one]", True), ("---\nnocite: '@*'\n---\nText.", True),
                                 ("---\nfull-bibliography: true\n---\nText.", True), ("`@one`{=typst}", True)]:
                with self.subTest(text=text):
                    done = subprocess.run(["pandoc", "-t", "typst", "-s", "--lua-filter", str(wrapper)],
                                          env=env, capture_output=True, input=text, encoding="utf-8")
                    self.assertEqual("unused resource requested" in done.stderr, needed, done.stderr)
                    if not needed:
                        self.assertEqual(done.returncode, 0, done.stderr)
                        self.assertNotIn("#bibliography(", done.stdout)

    def test_global_asset_budget_applies_to_all_typst_inputs(self):
        import pdfmd
        with mock.patch.object(pdfmd, "config_options", return_value={"max-asset-mb": 1}), \
                mock.patch.dict(os.environ, {"PDFMD_MAX_ASSET_MB": ""}):
            for suffix in (".md", ".mdown", ".rst", ".docx"):
                source = self.document.with_suffix(suffix)
                source.write_bytes(b"Text.")
                for cli, expected in (("", 1), ("0", None), ("2", 2)):
                    os.environ["PDFMD_MAX_ASSET_MB"] = cli
                    with self.subTest(suffix=suffix, cli=cli), self.typst.project(source, []) as project:
                        self.assertEqual(project.limit, expected)
            os.environ["PDFMD_MAX_ASSET_MB"] = ""
            metadata = self.root / "metadata.yaml"
            metadata.write_text("pdfmd-options: {max-asset-mb: 0.5}", encoding="utf-8")
            with mock.patch.object(pdfmd, "is_global_metadata", return_value=True), \
                    mock.patch.object(pdfmd, "frontmatter_pdfmd_options", side_effect=AssertionError), \
                    self.typst.project(self.document.with_suffix(".docx"), [metadata]) as project:
                self.assertEqual(project.limit, 0.5)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_late_same_drive_bibliography_checks_the_resolved_file(self):
        self.check_late_bibliography(self.resource, False)
        local = self.document.with_suffix(".bib")
        local.write_bytes(self.resource.read_bytes())
        self.check_late_bibliography(local, True)

    @unittest.skipUnless(shutil.which("pandoc") and can_symlink(), "needs Pandoc and permission to create symlinks")
    def test_late_same_drive_bibliography_cannot_escape_by_symlink(self):
        link = self.document.with_suffix(".bib")
        link.symlink_to(self.resource)
        self.check_late_bibliography(link, False)

    def check_late_bibliography(self, source, allowed):
        wrapper = self.root / "late.lua"
        script = ROOT / "lib" / "pdfmd_lua" / "typst_path.lua"
        # The name sits in the script as a UTF-8 literal, not in an environment variable: Lua's
        # os.getenv on Windows answers in the ANSI code page, so a name like "références" reached
        # the helper as invalid UTF-8 and it died before it could write copy-error.txt.
        wrapper.write_text(r'''
package.config = "\\" .. package.config:sub(2)
local path = dofile([[%s]])
local pipe = pandoc.pipe
pandoc.pipe = function(program, args, source)
  assert(source == "D:/shared/late.bib")
  return pipe(program, args, [==[%s]==])
end
function Pandoc(doc)
  local result = path("D://shared/late.bib", nil, "bibliography")
  assert(result:match("/pdfmd%%-[0-9a-f]+%%.bib$"), result)
end
''' % (script.as_posix(), source), encoding="utf-8")
        with self.subTest(source=source), mock.patch("pdfmd_bibliography.sources.outside_policy",
                                                     return_value="refuse"), \
                self.typst.project(self.document, []) as project:
            env = project.environment(None)
            settings = json.loads(env["PDFMD_TYPST_PROJECT"])
            env["PDFMD_TYPST_PROJECT"] = json.dumps({**settings, "drive": "D:"})
            done = subprocess.run(["pandoc", "-t", "plain", "--lua-filter", str(wrapper)],
                                  env=env, capture_output=True, input="text", encoding="utf-8")
            self.assertEqual(done.returncode == 0, allowed, done.stderr)
            if not allowed:
                self.assertTrue(project.problem.is_file(), done.stderr)
                self.assertIn("outside-project", project.problem.read_text(encoding="utf-8"))
                self.assertFalse(list(project.folder.glob("*.bib")))
            else:
                snapshot, = project.folder.glob("*.bib")
                self.assertEqual(snapshot.read_bytes(), source.read_bytes())
                self.assertIn("checked bibliography copy", done.stderr)

    def test_merged_winners_are_verified_before_admission_and_copy(self):
        from pdfmd_bibliography import sources
        from pdfmd_base import UsageError
        import pdfmd
        local = self.document.parent / "local.bib"
        local.write_bytes(b"@book{one,title={A}}\n@book{one,title={B}}\n")
        self.document.write_text("---\nbibliography: local.bib\n---\n\n[@one]", encoding="utf-8")
        with mock.patch.object(sources, "outside_policy", return_value="refuse"), \
                mock.patch.object(pdfmd, "cache_root", return_value=self.root):
            with self.typst.project(self.document, []) as project:
                sources.merge_sources([self.document], [], [], no_auto=[])
                merged, = (self.root / "bibliography").glob("*.bib")
                merged.write_bytes(b"@book{one,title={Unexpected}}")
                done = subprocess.run([sys.executable, "-I", self.typst.__file__, "bibliography"],
                                      env=project.environment(None), capture_output=True,
                                      input=str(merged).encode("utf-8"))
                self.assertNotEqual(done.returncode, 0)
                self.assertFalse(list(project.folder.glob("*.bib")))
            with self.typst.project(self.document, []) as project:
                with self.assertRaisesRegex(UsageError, "bibliography cache"):
                    sources.merge_sources([self.document], [], [], no_auto=[])
                self.assertFalse(project.merged)

    def test_missing_bibliography_never_reads_the_invocation_folder(self):
        from pdfmd_bibliography import sources
        outside = self.root / "refs.bib"
        outside.write_bytes(b"@book{a,title={outside}}\n@book{a,title={other}}\n")
        self.document.write_text("---\nbibliography: refs.bib\n---\n\n[@a]", encoding="utf-8")
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root)
        with mock.patch.object(sources, "outside_policy", return_value="refuse"), \
                mock.patch.object(sources, "read_entries", wraps=sources.read_entries) as read:
            result = sources.merge_sources([self.document], [], [], no_auto=["bib"])
        self.assertNotIn(outside, [call.args[0] for call in read.call_args_list])
        self.assertEqual(result["bibliography"], [sources.literal("refs.bib")])

    def setUp(self):
        import pdfmd  # noqa: F401
        from pdfmd_build import typst
        self.typst = typst
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.document = self.root / "report" / "page.md"
        self.document.parent.mkdir()
        self.document.write_text("Text.", encoding="utf-8")
        self.resource = self.root / "local références.bib"
        self.resource.write_bytes(b"@book{one,title={Book}}")

    def test_drive_comparison_includes_the_share_and_ignores_case(self):
        from pathlib import PureWindowsPath as W
        for left, right, different in [
                ("D:/test", "d:/test", False), ("D:/test", "S:/other", True),
                ("//server/a/doc", "//SERVER/A/cache", False),
                ("//server/a/doc", "//server/b/data", True)]:
            self.assertEqual(self.typst.different_drive(W(left), W(right)), different)

    def test_copy_is_bounded_and_does_not_overwrite_an_existing_destination(self):
        copy = self.typst.copy_resource
        folder = self.document.parent
        with self.assertRaisesRegex(ValueError, "--max-asset-mb"):
            copy(self.resource, folder, 0.000001)
        self.assertEqual(list(folder.iterdir()), [self.document])
        name = copy(self.resource, folder, None)
        self.assertEqual(name.read_bytes(), self.resource.read_bytes())
        self.assertEqual(copy(self.resource, folder, None), name)
        name.write_bytes(b"leave alone")
        with self.assertRaisesRegex(ValueError, "occupied"):
            copy(self.resource, folder, None)
        self.assertEqual(name.read_bytes(), b"leave alone")

    def test_project_keeps_scratch_templates_and_fonts_on_the_document_drive(self):
        fonts = self.root / "my fonts"
        fonts.mkdir()
        (fonts / "font.otf").write_bytes(b"font")
        (fonts / "ignore.txt").write_bytes(b"other")
        with mock.patch.object(self.typst, "different_drive", return_value=True), \
                self.typst.project(self.document, []) as project:
            env = project.environment({"TYPST_FONT_PATHS": str(fonts), "EXTRA": "preserved"})
            self.assertEqual(env["EXTRA"], "preserved")
            self.assertEqual(project.scratch.parent, self.document.parent)
            for key in ("TMP", "TEMP", "TMPDIR"):
                self.assertEqual(Path(env[key]), project.scratch)
            self.assertEqual(self.typst.local_folder(self.root), project.scratch)
            local = Path(env["TYPST_FONT_PATHS"])
            self.assertEqual(local.parent, project.scratch)
            self.assertEqual([p.read_bytes() for p in local.iterdir()], [b"font"])
            cmd = ["pandoc", "--pdf-engine-opt=--font-path=" + str(fonts),
                   "--pdf-engine-opt", "--font-path", "--pdf-engine-opt", str(fonts)]
            project.command(cmd)
            self.assertEqual(cmd[1], "--pdf-engine-opt=--font-path=" + str(local))
            self.assertEqual(cmd[-1], str(local))
            text = project.scratch.as_posix()[len(project.scratch.drive):] + "/pdfmd-hash.bib"
            stable, options = self.typst.measurement_inputs(text, cmd)
            self.assertEqual(stable, "/pdfmd-project/pdfmd-hash.bib")
            self.assertEqual(options[-1], str(fonts))
        self.assertFalse(project.scratch.exists())
        self.assertEqual(self.typst.local_folder(self.root), self.root)

    def test_a_late_filter_cannot_reintroduce_a_refused_bibliography(self):
        with mock.patch("pdfmd_bibliography.sources.outside_policy", return_value="refuse"), \
                self.typst.project(self.document, []) as project:
            done = subprocess.run([sys.executable, "-I", self.typst.__file__, "bibliography"],
                                  env=project.environment(None), capture_output=True,
                                  input=str(self.resource).encode("utf-8"))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("outside-project-bibliography: allow", project.problem.read_text(encoding="utf-8"))
            self.assertFalse(list(project.folder.glob("*.bib")))

    def test_permission_for_a_merged_file_ends_with_the_project(self):
        import hashlib
        from pdfmd_bibliography import sources
        local = self.document.parent / "local.bib"
        local.write_text("@book{one,title={A}}\n@book{one,title={B}}\n", encoding="utf-8")
        self.document.write_text("---\nbibliography: local.bib\n---\n\n[@one]", encoding="utf-8")
        with mock.patch.object(sources, "outside_policy", return_value="refuse"), \
                mock.patch.object(sources, "cached", return_value=self.resource) as cached:
            with self.typst.project(self.document, []) as project:
                sources.merge_sources([self.document], [], [], no_auto=[])
                cached.assert_called_once()
                self.assertEqual(json.loads(project.environment(None)["PDFMD_TYPST_PROJECT"])["merged"],
                                 {str(self.resource): hashlib.sha256(
                                     sources.cache_bytes(cached.call_args.args[0])).hexdigest()})
            with self.typst.project(self.document, []) as project:
                self.assertEqual(json.loads(project.environment(None)["PDFMD_TYPST_PROJECT"])["merged"], {})

    def test_refused_copy_warns_in_the_build_record(self):
        from pdfmd_base import RESULT_LISTENER
        events = mock.Mock()
        token = RESULT_LISTENER.set(events)
        self.addCleanup(RESULT_LISTENER.reset, token)
        with self.typst.project(self.document, []) as project:
            project.limit = 0.000001
            done = subprocess.run([sys.executable, "-I", self.typst.__file__], env=project.environment(None),
                                  input=str(self.resource).encode("utf-8"), capture_output=True)
            self.assertNotEqual(done.returncode, 0)
        self.assertFalse(project.scratch.exists())
        warnings = [c.args[3] for c in events.call_args_list
                    if c.args[:3] == ("diagnostic", "warning", "typst-resource-copy")]
        self.assertEqual(len(warnings), 1)
        self.assertIn("--max-asset-mb", warnings[0])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_windows_writer_copies_foreign_resources_and_keeps_export_copies(self):
        # Give the writer two drive letters, translating only the foreign
        # source at the OS boundary so the real helper can open it everywhere.
        wrapper = self.root / "drives.lua"
        script = ROOT / "lib" / "pdfmd_lua" / "typst_path.lua"
        script_text = r'''
package.config = "\\" .. package.config:sub(2)
local path, image_path = dofile([[%s]])
local pipe = pandoc.pipe
pandoc.pipe = function(program, args, source)
  assert(source == [[C:\local références.bib]])
  return pipe(program, args, [[%s]])
end
function Pandoc(doc)
  assert(path([[d:\same\é.csl]]) == "/same/é.csl")
  assert(image_path([[d:\same\é.png]], "fetch") == [[d:\same\é.png]])
  assert(image_path([[C:\local références.bib]], "fetch") == [[%s]])
  return pandoc.Pandoc({pandoc.Plain({pandoc.Str(path([[C:\local références.bib]]))})})
end
'''
        import hashlib
        name = "pdfmd-" + hashlib.sha256(self.resource.read_bytes()).hexdigest() + ".bib"
        for export in (None, self.document.with_suffix(".typ")):
            with self.typst.project(self.document, [], export) as project:
                wrapper.write_text(script_text % (script.as_posix(), self.resource, project.staging / name),
                                   encoding="utf-8")
                env = project.environment(None)
                settings = json.loads(env["PDFMD_TYPST_PROJECT"])
                env["PDFMD_TYPST_PROJECT"] = json.dumps({**settings, "drive": "D:"})
                done = subprocess.run(["pandoc", "-t", "plain", "--wrap=none", "--lua-filter", str(wrapper)],
                                      env=env, capture_output=True, input="text", encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                if export:
                    self.assertFalse(list(project.folder.glob("pdfmd-*.bib")))
                    self.assertEqual((project.staging / name).read_bytes(), self.resource.read_bytes())
                    project.publish_export()
                staged, = project.folder.glob("pdfmd-*.bib")
                self.assertEqual(done.stdout.strip(), staged.as_posix()[len(staged.drive):])
                self.assertEqual(staged.read_bytes(), self.resource.read_bytes())
            self.assertEqual(staged.exists(), export is not None)


class TypstRoot(unittest.TestCase):
    def test_another_metadata_drive_does_not_move_the_default_root(self):
        import pdfmd  # noqa: F401
        from pathlib import PureWindowsPath as W
        from pdfmd_bibliography import typst_path_args
        command = ["pandoc", "--pdf-engine=typst", "--citeproc"]
        for name, anchor in (("D:/doc.md", "D:/"), ("//host/share/doc.md", "//host/share/")):
            with self.subTest(name=name):
                def arguments(*extra):
                    return typst_path_args(command + list(extra), document=W(name), cwd=W("C:/metadata"))
                self.assertIn("--pdf-engine-opt=--root=" + anchor, arguments())
                self.assertFalse(any("--root=" in opt for opt in arguments("--pdf-engine-opt=--root=/chosen")))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_windows_native_paths_are_relative_to_the_drive_or_share_root(self):
        # Exercise the final writer boundary, after resource lookup and Markdown parsing.
        script = ROOT / "lib" / "pdfmd_lua" / "bibliography_paths.lua"
        with tempfile.TemporaryDirectory() as folder:
            wrapper = Path(folder) / "windows.lua"
            wrapper.write_text(r'''
PANDOC_SCRIPT_FILE = [[%s]]
package.config = "\\" .. package.config:sub(2)
dofile(PANDOC_SCRIPT_FILE)
local convert = Meta
function Meta(meta)
  meta.bibliography = pandoc.MetaList({
    pandoc.MetaString([[D:\My docs\текст.bib]]), pandoc.MetaString([[S:/subst/é.bib]]),
    pandoc.MetaString([[\\server\share\dir\a.bib]]), pandoc.MetaString([[https://host/ref.bib]])})
  meta.csl = pandoc.MetaString([[D:\My docs\style.csl]])
  return convert(meta)
end
''' % script.as_posix(), encoding="utf-8")
            done = subprocess.run(["pandoc", "-f", "markdown", "-t", "typst", "-s", "--lua-filter", str(wrapper)],
                                  input="[@item]", capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            for path in ("/My docs/текст.bib", "/subst/é.bib", "/dir/a.bib", "https://host/ref.bib"):
                self.assertIn('"' + path + '"', done.stdout)
            # Pandoc 3.1.3's Typst writer never writes the `csl` metadata (no `#set bibliography(style: ...)`);
            # newer ones do. Ask the same Pandoc without the filter whether it can show the style at all.
            probe = subprocess.run(["pandoc", "-f", "markdown", "-t", "typst", "-s", "-M", "csl=probe.csl"],
                                   input="[@item]", capture_output=True, encoding="utf-8")
            self.assertEqual(probe.returncode, 0, probe.stderr)
            if 'bibliography(style: "probe.csl")' not in probe.stdout:
                self.skipTest("this Pandoc's Typst writer does not write the csl metadata (3.1.3); "
                              "the bibliography paths above were checked")
            self.assertIn('"/My docs/style.csl"', done.stdout)

    def test_typst_default_root_checks_exact_option_spellings(self):
        import pdfmd

        command = ["pandoc", "--pdf-engine=typst", "--citeproc"]
        default = "--pdf-engine-opt=--root=/"
        non_roots = (
            ["notes--root.md"],
            ["--metadata=title:notes--root.md"],
            ["--pdf-engine-opt=--rooted"],
            ["--pdf-engine-opt=--font-path=fonts--root"],
        )
        roots = (
            ["--root"],
            ["--root=/chosen"],
            ["--pdf-engine-opt=--root", "--pdf-engine-opt=/chosen"],
            ["--pdf-engine-opt=--root=/chosen"],
            ["--pdf-engine-opt", "--root=/chosen"],
        )
        for flags in non_roots:
            with self.subTest(flags=flags):
                self.assertIn(default, pdfmd.typst_filter_args("typst", command + flags))
        for flags in roots:
            with self.subTest(flags=flags):
                self.assertNotIn(default, pdfmd.typst_filter_args("typst", command + flags))


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("typst"), "needs Pandoc and Typst")
class NativePaths(Tree):
    def prepare(self, parent=False, clash=False):
        self.bib("metadata/references.bib", "local", "Local Book")
        style = subprocess.run(["pandoc", "--print-default-data-file", "default.csl"],
                               env=self.env, capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.write("metadata/apa6.csl", style)
        self.write("metadata/metadata.yaml", "bibliography: references.bib\ncsl: apa6.csl\n"
                   "pdfmd-options: {engine: typst}\n")
        front, citations = "", "@local"
        if parent:
            self.bib("../metadata/parent.bib", "parent", "Parent Book")
            self.write("../metadata/metadata.yaml", "bibliography: parent.bib\n")
            citations += "; @parent"
        if clash:
            with (self.doc / "metadata/references.bib").open("a", encoding="utf-8") as handle:
                handle.write("@book{same, title={Losing Book}, author={Example, A.}, year={2020}}\n")
            self.bib("SR/high.bib", "same", "Winning Book")
            front = "bibliography: high.bib\n"
            citations += "; @same"
        self.write("SR/x.md", "---\ntitle: T\npdfmd-options: {metadata-parents: 2}\n" + front + "---\n\n[" + citations + "]\n")

    def build(self, *flags, source="SR/x.md", output="out.pdf"):
        done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), source, "-o", output,
                               "--no-stamp", "--no-backup", "--engine-fallback", "missing", "--no-cache", *flags],
                              cwd=self.doc, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def pdf_text(self, output="out.pdf"):
        import pypdf
        return "\n".join(page.extract_text() for page in pypdf.PdfReader(self.doc / output).pages)

    def test_typst_uncited_native_bibliography_has_no_heading_or_block(self):
        self.prepare(parent=True)
        metadata = self.doc / "metadata/metadata.yaml"
        metadata.write_text(metadata.read_text(encoding="utf-8") + "reference-section-title: References\n", encoding="utf-8")
        for front in ("", "bibliography: null\n"):
            with self.subTest(front=front):
                self.write("SR/x.md", "---\ntitle: T\n" + front + "---\n\n"
                           "Uncited prose, `[@local]`, <reader@example.org>.\n\n```text\n[@parent]\n```\n")
                self.build("--no-citeproc")
                text = self.pdf_text()
                for absent in ("Bibliography", "References", "Local Book", "Parent Book"):
                    self.assertNotIn(absent, text)
                self.build("--no-citeproc", "--to", "typst", "--standalone", output="out.typ")
                self.assertNotIn("#bibliography(", (self.doc / "out.typ").read_text(encoding="utf-8"))

    def test_typst_cited_native_bibliography_keeps_the_released_title(self):
        self.prepare()
        metadata = self.doc / "metadata/metadata.yaml"
        metadata.write_text(metadata.read_text(encoding="utf-8") + "reference-section-title: References\n", encoding="utf-8")
        self.build("--no-citeproc")
        text = self.pdf_text()
        self.assertIn("Bibliography", text)  # v3.33.191: Typst's automatic title, not citeproc's title metadata.
        self.assertNotIn("References", text)
        self.assertIn("Local Book", text)
        self.build()  # Citeproc still owns its list and honours reference-section-title.
        text = self.pdf_text()
        self.assertIn("References", text)
        self.assertNotIn("Bibliography", text)
        self.assertIn("Local Book", text)

    def test_typst_native_bibliography_uses_citations_after_document_filters(self):
        self.prepare()
        filter_path = self.write("citations.lua", "")
        for body, cited in (("Plain prose.", False), ("A footnote.[^1]\n\n[^1]: [@local]", True)):
            with self.subTest(cited=cited):
                filter_path.write_text("function Pandoc(doc) doc.blocks = pandoc.read("
                                       + json.dumps(body) + ', "markdown").blocks; return doc end\n', encoding="utf-8")
                self.build("--no-citeproc", "--lua-filter", str(filter_path))
                text = self.pdf_text()
                self.assertEqual("Bibliography" in text, cited)
                self.assertEqual("Local Book" in text, cited)

    def test_typst_native_raw_citations_keep_the_bibliography(self):
        self.prepare()
        for body in ('`@local`{=typst}', '```{=typst}\n#cite(label("local"))\n```'):
            with self.subTest(body=body):
                self.write("SR/x.md", "---\ntitle: T\n---\n\n" + body + "\n")
                self.build("--no-citeproc")
                text = self.pdf_text()
                self.assertIn("Bibliography", text)
                self.assertIn("Local Book", text)

    def test_typst_native_bibliography_keeps_explicit_uncited_requests(self):
        self.prepare()
        for extra in ("nocite: '@local'", "nocite: '@*'", "full-bibliography: true"):
            with self.subTest(extra=extra):
                self.write("SR/x.md", "---\ntitle: T\n" + extra + "\n---\n\nPlain prose.\n")
                self.build("--no-citeproc", "--to", "typst", "--standalone", output="out.typ")
                self.assertIn("#bibliography(", (self.doc / "out.typ").read_text(encoding="utf-8"))

    def test_typst_without_citeproc_resolves_metadata_and_parent_bibliographies(self):
        for parent in (False, True):
            with self.subTest(parent=parent):
                self.prepare(parent=parent)
                self.build("--no-citeproc")
                text = self.pdf_text()
                self.assertIn("Local Book", text)
                if parent:
                    self.assertIn("Parent Book", text)

    def test_typst_without_citeproc_reads_cached_winners_and_keeps_layers(self):
        self.prepare(parent=True, clash=True)
        self.build("--no-citeproc")
        text = self.pdf_text()
        for title in ("Local Book", "Parent Book", "Winning Book"):
            self.assertIn(title, text)
        self.assertNotIn("Losing Book", text)

    def test_typst_citeproc_still_resolves_metadata_and_parent_layers(self):
        self.prepare(parent=True, clash=True)
        self.build()
        text = self.pdf_text()
        for title in ("Local Book", "Parent Book", "Winning Book"):
            self.assertIn(title, text)
        self.assertNotIn("Losing Book", text)

    def test_typst_export_has_literal_names_and_compiles_with_its_root(self):
        self.prepare(parent=True, clash=True)
        self.build("--no-citeproc", "--to", "typst", "--standalone", "-V", "mainfont=Libertinus Serif", output="out.typ")
        typ = (self.doc / "out.typ").read_text(encoding="utf-8")
        self.assertNotIn(r"\_", next(line for line in typ.splitlines() if line.startswith("#bibliography(")))
        done = subprocess.run(["typst", "compile", "--root=/", "out.typ", "export.pdf"], cwd=self.doc,
                              env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Parent Book", self.pdf_text("export.pdf"))

    def test_direct_typst_with_a_local_bibliography_still_builds(self):
        self.prepare()
        self.write("metadata/direct.typ", 'Cite @local.\n#bibliography("references.bib")\n')
        done = self.build("--verbose", source="metadata/direct.typ")
        self.assertIn("TYPSTDIRECT", done.stdout + done.stderr)
        self.assertIn("Local Book", self.pdf_text())

    def test_latex_native_bibliography_tools_read_metadata_and_parent_layers(self):
        for mode, tool in (("natbib", "bibtex"), ("biblatex", "biber")):
            with self.subTest(mode=mode):
                if not shutil.which("pdflatex") or not shutil.which(tool):
                    self.skipTest("needs pdfLaTeX and " + tool)
                self.prepare(parent=True, clash=True)
                source = self.doc / "SR/x.md"
                source.write_text(source.read_text(encoding="utf-8").replace("metadata-parents: 2", "metadata-parents: 2, citation-engine: " + mode), encoding="utf-8")
                self.build("-e", "pdflatex", "--" + mode)
                text = self.pdf_text()
                for title in ("Local Book", "Parent Book", "Winning Book"):
                    self.assertIn(title, text)
                self.assertNotIn("Losing Book", text)


    @unittest.skipIf(os.name == "nt", "Windows file names cannot contain double quotes")
    def test_typst_native_resource_names_keep_spaces_quotes_and_unicode(self):
        self.prepare()
        metadata = self.doc / "metadata/metadata.yaml"
        text = metadata.read_text(encoding="utf-8")
        for old, new in (("references.bib", 'refs_é "quoted".bib'), ("apa6.csl", 'style_é "quoted".csl')):
            (metadata.parent / old).rename(metadata.parent / new)
            text = text.replace(old, "'" + new + "'")
        metadata.write_text(text, encoding="utf-8")
        self.build("--no-citeproc")
        self.assertIn("Local Book", self.pdf_text())

    def test_typst_csl_front_matter_and_cli_precedence(self):
        self.prepare()
        metadata = self.doc / "metadata/metadata.yaml"
        metadata.write_text(metadata.read_text(encoding="utf-8").replace("apa6.csl", "missing.csl"), encoding="utf-8")
        source = self.doc / "SR/x.md"
        source.write_text(source.read_text(encoding="utf-8").replace("title: T", "title: T\ncsl: apa6.csl"), encoding="utf-8")
        self.build("--no-citeproc")
        self.assertIn("Local Book", self.pdf_text())
        source.write_text(source.read_text(encoding="utf-8").replace("csl: apa6.csl", "csl: missing.csl"), encoding="utf-8")
        for flags in (("--csl", "metadata/apa6.csl"), ("-M", "csl=" + str(self.doc / "metadata/apa6.csl"))):
            with self.subTest(flags=flags):
                self.build("--no-citeproc", *flags)
                self.assertIn("Local Book", self.pdf_text())

    def test_typst_native_citation_forms_compile(self):
        self.prepare()
        source = self.doc / "SR/x.md"
        source.write_text(source.read_text(encoding="utf-8").replace("[@local]", "Author @local; [see @local, p. 2]; [-@local]."), encoding="utf-8")
        self.build("--no-citeproc")
        self.assertIn("Local Book", self.pdf_text())
        self.assertIn("Author", self.pdf_text())

    def test_typst_root_defaults_and_explicit_root(self):
        import pdfmd
        command = ["pandoc", "--pdf-engine=typst"]
        self.assertIn("--pdf-engine-opt=--root=/", pdfmd.typst_filter_args("typst", command))
        for flags in (["--pdf-engine-opt=--root=/chosen"], ["--pdf-engine-opt", "--root=/chosen"]):
            with self.subTest(flags=flags):
                self.assertNotIn("--pdf-engine-opt=--root=/", pdfmd.typst_filter_args("typst", command + flags))
        self.assertNotIn("--pdf-engine-opt=--root=/", pdfmd.typst_filter_args("typst", ["pandoc", "-t", "typst"]))


class CslOldPandoc(Tree):
    """v3.35.58 (D290): Pandoc before 3.1.10 drops a CSL style for a native Typst bibliography; pdfmd says so."""

    def warn(self, version, *extra, citations=True, style="s.csl"):
        import pdfmd
        import pdfmd_bibliography
        document = self.write("d.md", "---\nbibliography: r.bib\ncsl: " + style + "\n---\n\nSee @k.\n")
        command = ["pandoc", "-t", "typst", *extra]
        with mock.patch.object(pdfmd, "pandoc_version", return_value=version), \
                mock.patch.object(pdfmd, "contains_citations", return_value=citations), \
                mock.patch.object(pdfmd_bibliography, "emit") as emit:
            pdfmd.BUILD.pop("csl-old-pandoc-warnings", None)
            pdfmd_bibliography.warn_csl_dropped(command, document=document, metadata_files=[])
            pdfmd_bibliography.warn_csl_dropped(command, document=document, metadata_files=[])
        return [call.args for call in emit.call_args_list]

    def test_only_a_pandoc_before_3_1_10_warns_and_only_once(self):
        for version in ((3, 1, 3), (3, 1, 9)):
            with self.subTest(version=version):
                calls = self.warn(version)
                self.assertEqual(len(calls), 1, calls)
                level, ident, text = calls[0]
                self.assertEqual((level, ident), ("warning", "typst-csl-old-pandoc"))
                self.assertIn("the CSL style s.csl is not applied: Pandoc " + ".".join(map(str, version)) + " writes no style "
                              "for a native Typst bibliography", text)
                self.assertIn("upgrade Pandoc", text)
        for version in ((3, 1, 10), (3, 13), (0,)):
            with self.subTest(version=version):
                self.assertEqual(self.warn(version), [])

    def test_no_warning_without_a_native_bibliography_a_citation_or_a_style(self):
        self.assertEqual(self.warn((3, 1, 3), "--citeproc"), [])
        self.assertEqual(self.warn((3, 1, 3), "--template", "own.typ"), [])
        self.assertEqual(self.warn((3, 1, 3), "--template=own.typ"), [])
        self.assertEqual(self.warn((3, 1, 3), citations=False), [])
        self.assertEqual(len(self.warn((3, 1, 3), "--csl", "other.csl")), 1)
        self.assertIn("other.csl", self.warn((3, 1, 3), "--csl=other.csl")[0][2])
        self.assertIn("meta.csl", self.warn((3, 1, 3), "-M", "csl=meta.csl")[0][2])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_build_warns_exactly_when_pandoc_leaves_the_style_out(self):
        import re
        banner = subprocess.run(["pandoc", "--version"], capture_output=True, text=True, encoding="utf-8").stdout
        version = tuple(int(part) for part in re.search(r"pandoc (\d+(?:\.\d+)*)", banner).group(1).split("."))
        self.bib("r.bib", "k", "A Book")
        self.write("s.csl", "<style/>\n")
        self.write("d.md", "---\nbibliography: r.bib\ncsl: s.csl\n---\n\nSee @k.\n")
        done = self.run_pdfmd("--no-citeproc", "--standalone", "--chatter", "normal", target="typst")
        typst = self.output(done, "typst")
        written = bool(re.search(r'#set bibliography\(style: "[^"]*s\.csl"\)', typst))
        warned = "typst-csl-old-pandoc" in done.stderr or "the CSL style s.csl is not applied" in done.stderr + done.stdout
        self.assertEqual(warned, not written, (version, done.stdout + done.stderr))
        self.assertEqual(written, version >= (3, 1, 10), version)
        if warned:
            self.assertEqual((done.stdout + done.stderr).count("the CSL style s.csl is not applied"), 1)
            muted = self.run_pdfmd("--no-citeproc", "--standalone", "--mute", "typst-csl-old-pandoc", target="typst")
            self.output(muted, "typst")
            self.assertNotIn("is not applied", muted.stdout + muted.stderr)
