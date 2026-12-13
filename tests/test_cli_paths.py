"""Command-line Pandoc paths retain the invocation folder when metadata changes the build's cwd."""

from __future__ import annotations

import errno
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402,F401
from pandoc_support import needs_pandoc  # noqa: E402
from pdfmd_args.paths import invocation_paths  # noqa: E402


class Tokens(unittest.TestCase):
    def test_nested_defaults_reuse_parsing_without_reusing_read_admission_or_mutable_values(self):
        from contextlib import redirect_stderr
        from io import StringIO

        from pdfmd_config.limits import scope
        from pdfmd_config.pandoc_defaults import defaults_value, resource_paths

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            source = root / "doc.md"
            source.write_text("Text.\n", encoding="utf-8")
            other = root / "other.md"
            other.write_text("Another document.\n", encoding="utf-8")
            parent = root / "parent.yaml"
            parent.write_text("defaults: child.yaml\n", encoding="utf-8")
            child = root / "child.yaml"
            original = "resource-path: [images]\nmetadata: {title: First, authors: [A]}\n"
            on_disk = original.replace("\n", "\r\n").encode("utf-8")
            child.write_bytes(on_disk)
            options = ["--defaults=parent.yaml"]
            child_reads = []
            load = pdfmd.yaml.safe_load

            def record(text):
                if text in (original, on_disk.decode("utf-8")):
                    child_reads.append(text)
                return load(text)

            with scope(), mock.patch.object(pdfmd.yaml, "safe_load", side_effect=record):
                self.assertIn("images", resource_paths(options, root, source, []))
                value = defaults_value("metadata", options, root)
                value["authors"].append("Only here")
                self.assertEqual(defaults_value("metadata", options, root), {"title": "First", "authors": ["A"]})
                with mock.patch.object(pdfmd, "READ_CAP_CLI", {"rst-defaults-max-bytes": len(original)}), \
                        redirect_stderr(StringIO()) as notes:
                    self.assertIsNone(resource_paths(options, root, other, [])[0])
                    self.assertIn("exceeds rst-defaults-max-bytes", notes.getvalue())
                child.write_bytes(on_disk.replace(b"First", b"Other"))
                self.assertEqual(defaults_value("metadata", options, root)["title"], "Other")
            self.assertEqual(len(child_reads), 1)

    def test_identical_defaults_resolve_dot_from_each_file_directory(self):
        from pdfmd_config.limits import scope
        from pdfmd_config.pandoc_defaults import defaults_value, resource_paths

        text = 'resource-path: ["${.}/images"]\n'
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            document = root / "doc.md"
            document.write_text("Text.\n", encoding="utf-8")
            for name in ("first", "second"):
                directory = root / name
                directory.mkdir()
                (directory / "options.yaml").write_bytes(text.encode("utf-8"))
            options = [f"--defaults={root / name / 'options.yaml'}" for name in ("first", "second")]
            with scope(), mock.patch.object(pdfmd.yaml, "safe_load", wraps=pdfmd.yaml.safe_load) as parse:
                folders = resource_paths(options, root, document, [])
                for option, name in zip(options, ("first", "second")):
                    selected = defaults_value("resource-path", [option], root)
                    self.assertEqual([Path(path) for path in selected], [root / name / "images"])
                selected = defaults_value("resource-path", options, root)
                self.assertEqual([Path(path) for path in selected],
                                 [root / "second" / "images", root / "first" / "images"])
            self.assertEqual([Path(path) for path in folders],
                             [root / "second" / "images", root / "first" / "images", Path(".")])
            self.assertEqual(sum(call.args == (text,) for call in parse.call_args_list), 1)

    def test_urls_stdin_builtins_and_path_executables_keep_their_meaning(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            origin = Path(scratch)
            arguments = ["--csl=https://example.org/style.csl", "--bibliography", "https://example.org/refs.bib",
                         "--include-in-header", "-", "--highlight-style", "pygments", "--template", "named",
                         "--filter", "pandoc-crossref", "--pdf-engine", "typst"]
            self.assertEqual(invocation_paths(arguments, origin), arguments)
            (origin / "f.lua").write_text("", encoding="utf-8")
            (origin / "filter.py").write_text("", encoding="utf-8")
            self.assertEqual(invocation_paths(["--lua-filter", "f.lua", "--filter=./filter.py"], origin),
                             ["--lua-filter", str(origin / "f.lua"), "--filter=" + str(origin / "filter.py")])

    def test_a_local_bare_file_wins_but_an_absent_data_file_name_keeps_pandocs_lookup(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            origin = Path(scratch)
            (origin / "style.csl").write_text("local", encoding="utf-8")
            self.assertEqual(invocation_paths(["--csl", "style.csl", "--reference-doc=named.docx"], origin),
                             ["--csl", str(origin / "style.csl"), "--reference-doc=named.docx"])

    def test_an_input_absent_from_the_start_folder_is_left_for_the_build_folder(self):
        # Before 3.33.217 every CLI path counted from the build's working folder; one not found here keeps that meaning.
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            origin = Path(scratch)
            arguments = ["--lua-filter", "f.lua", "-Hsub/head.tex", "--filter=./absent.py", "--data-dir", "data",
                         "--epub-embed-font", "fonts/*.ttf", "--resource-path", os.pathsep.join(["", ".", "missing"])]
            self.assertEqual(invocation_paths(arguments, origin), arguments)

    def test_outputs_count_from_the_start_folder_and_found_inputs_and_globs_are_anchored(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            origin = Path(scratch)
            (origin / "fonts").mkdir()
            (origin / "fonts" / "a.ttf").write_text("", encoding="utf-8")
            (origin / "here").mkdir()
            self.assertEqual(
                invocation_paths(["--extract-media", "media", "--log=build.log", "--epub-embed-font", "fonts/*.ttf",
                                  "--resource-path", os.pathsep.join([".", "missing", "here"])], origin),
                ["--extract-media", str(origin / "media"), "--log=" + str(origin / "build.log"),
                 "--epub-embed-font", str(origin / "fonts/*.ttf"),
                 "--resource-path", os.pathsep.join([".", "missing", str(origin / "here")])])

    def test_literal_paths_do_not_use_glob_matches_in_the_start_folder(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            origin = Path(scratch)
            (origin / "fix d.lua").write_text("", encoding="utf-8")
            (origin / "here [draft]").mkdir()
            arguments = ["--lua-filter", "fix [draft].lua", "--resource-path", "here [draft]"]
            self.assertEqual(invocation_paths(arguments, origin),
                             ["--lua-filter", "fix [draft].lua", "--resource-path", str(origin / "here [draft]")])

    def test_an_unresolved_home_is_left_for_the_normal_path_lookup(self):
        arguments = ["--lua-filter", "~pdfmd-no-such-user/filter.lua"]
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            with mock.patch.object(Path, "expanduser", side_effect=RuntimeError("Could not determine home directory.")):
                self.assertEqual(invocation_paths(arguments, Path(scratch)), arguments)

    def test_metadata_variables_and_tokens_after_the_separator_are_literal(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            arguments = ["-M", "--lua-filter=literal", "-V", "--template=literal", "--metadata=csl:relative.csl",
                         "--", "--lua-filter", "literal.lua"]
            self.assertEqual(invocation_paths(arguments, Path(scratch)), arguments)

    def test_defaults_suffix_note_checks_the_extensionless_siblings_boundary(self):
        import contextlib
        import io

        from pdfmd_config.limits import scope
        from pdfmd_config.pandoc_defaults import resource_paths

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            project = root / "project"
            project.mkdir()
            source = project / "doc.md"
            source.write_text("Text.\n", encoding="utf-8")
            (project / "settings.yaml").write_text("resource-path: ['images']\n", encoding="utf-8")
            outside = root / "outside.yaml"
            inside = project / "inside.yaml"
            literal = project / "settings"
            for path in (outside, inside):
                path.write_text("resource-path: ['other']\n", encoding="utf-8")
            is_file = os.path.isfile
            for target in (outside, inside, root / "missing.yaml", project / "missing.yaml"):
                with self.subTest(target=target.relative_to(root)):
                    if (os.name == "nt" and sys.version_info < (3, 10) and not target.exists()
                            and target.parent == root):
                        self.skipTest("Python 3.9 on Windows does not resolve a dangling symlink")
                    try:
                        literal.symlink_to(target)
                    except (OSError, NotImplementedError) as error:
                        self.skipTest(f"symlinks unavailable: {error}")
                    probes = []

                    def watch(path):
                        if Path(path) == literal:
                            probes.append(path)
                        return is_file(path)

                    with (scope(), contextlib.redirect_stderr(io.StringIO()) as notes,
                          mock.patch("pdfmd_config.pandoc_defaults._pandoc_appends_defaults_suffix", return_value=True),
                          mock.patch.object(os.path, "isfile", watch)):
                        folders = resource_paths(["--defaults", "settings"], project, source, [])
                    literal.unlink()
                    self.assertIn("images", folders)
                    self.assertEqual(bool(probes), target.parent == project, probes)
                    self.assertEqual(notes.getvalue().count("pandoc-defaults-suffix"), int(target == inside))

    @needs_pandoc(3, 1, 3)
    def test_a_builtin_highlight_style_wins_over_a_same_named_local_file(self):
        with tempfile.TemporaryDirectory(prefix="pdfmd-cli-tokens-") as scratch:
            origin = Path(scratch)
            (origin / "pygments").write_text("not a style", encoding="utf-8")
            self.assertEqual(invocation_paths(["--highlight-style", "pygments"], origin),
                             ["--highlight-style", "pygments"])


@needs_pandoc(3, 1, 3)
class Builds(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="pdfmd-cli-paths-")
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        self.env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                    "XDG_CONFIG_HOME": str(self.base / "config"), "XDG_CACHE_HOME": str(self.base / "cache"),
                    "XDG_DATA_HOME": str(self.base / "data"), "APPDATA": str(self.base / "config")}
        self.write("doc/metadata/metadata.yaml", "lang: en\n")
        self.write("doc/c.md", "Hello.\n")
        self.write("doc/f.lua", 'function Str(s) if s.text == "Hello." then return pandoc.Str("Passed.") end end\n')

    def write(self, name, text):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def missing_named_home(self, name):
        # Windows guesses a sibling profile when the current profile matches USERNAME.
        profile = self.base / "profiles" / "pdfmd-current-user"
        profile.mkdir(parents=True)
        profile_env = {"USERPROFILE": str(profile), "USERNAME": profile.name}
        self.env.update(profile_env)
        path = f"~pdfmd-no-such-user/{name}"
        with mock.patch.dict(os.environ, profile_env):
            expanded = os.path.expanduser(path)
        return path, Path(expanded) if expanded != path else None

    def build(self, *options, target="html", suffix="html", document="doc/c.md"):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), document, "--to", target,
                               "-o", "out." + suffix, "--no-backup", *options],
                              cwd=self.base, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return (self.base / ("out." + suffix)).read_text(encoding="utf-8")

    def test_cli_lua_filter_uses_the_start_folder_with_discovered_or_explicit_metadata(self):
        for spelling in (("--lua-filter", "doc/f.lua"), ("--lua-filter=doc/f.lua",),
                         ("-L", "doc/f.lua"), ("-Ldoc/f.lua",)):
            for metadata in ((), ("-y", "doc/metadata/metadata.yaml")):
                with self.subTest(spelling=spelling, metadata=metadata):
                    self.assertIn("Passed.", self.build(*spelling, *metadata))

    def test_cli_lua_filter_with_literal_brackets_uses_the_start_folder(self):
        self.write("filters/fix [draft].lua",
                   'function Str(s) if s.text == "Hello." then return pandoc.Str("Passed.") end end\n')
        for spelling in (("--lua-filter", "filters/fix [draft].lua"), ("-Lfilters/fix [draft].lua",)):
            with self.subTest(spelling=spelling):
                self.assertIn("Passed.", self.build(*spelling))

    def test_a_missing_named_home_reports_a_missing_filter(self):
        path, expanded = self.missing_named_home("filter.lua")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts/pdfmd"), "doc/c.md", "--to", "html", "--lua-filter", path,
             "--no-backup", "--no-stamp", "--verbose"],
            cwd=self.base, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
        )
        log = done.stdout + done.stderr
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(str(expanded or path), log)
        self.assertIn("cannot open", log)
        self.assertNotIn("Traceback", log)

    def test_a_missing_named_transcript_home_reports_a_log_error(self):
        path, expanded = self.missing_named_home("report.log")
        problem = "cannot resolve the home directory" if expanded is None else f"{expanded}: {os.strerror(errno.ENOENT)}"
        for flag in (True, False):
            with self.subTest(cli=flag):
                args = ["--log=" + path] if flag else []
                if not flag:
                    self.write("doc/c.md", f"---\npdfmd-options: {{log: {path}}}\n---\n\nHello.\n")
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts/pdfmd"), "doc/c.md", "--to", "html", *args],
                    cwd=self.base, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("ERROR  --log:", done.stderr)
                self.assertIn(problem, done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_a_path_relative_to_the_build_folder_still_works_when_absent_from_the_start_folder(self):
        # 3.33.217 first broke these: the build's working folder is the metadata folder, else the document's folder.
        self.write("plain/p.md", "Hello.\n")
        self.write("plain/near.lua", 'function Str(s) if s.text == "Hello." then return pandoc.Str("Plain.") end end\n')
        self.assertIn("Plain.", self.build("--lua-filter", "near.lua", document="plain/p.md"))
        self.write("doc/metadata/near.lua", 'function Str(s) if s.text == "Hello." then '
                   'return pandoc.Str("Metadata folder.") end end\n')
        self.assertIn("Metadata folder.", self.build("--lua-filter", "near.lua"))

    def test_one_cli_filter_name_serves_documents_in_different_folders(self):
        for folder in ("a", "b"):
            self.write(folder + "/x.md", "Hello.\n")
            self.write(folder + "/near.lua", 'function Str(s) if s.text == "Hello." then '
                       'return pandoc.Str("From ' + folder + '.") end end\n')
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "a/x.md", "b/x.md", "--to", "html",
                               "--no-backup", "--lua-filter", "near.lua"], cwd=self.base, env=self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for folder in ("a", "b"):
            self.assertIn("From " + folder + ".", (self.base / folder / "x.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_the_reported_typst_pdf_build(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc/c.md", "--engine", "typst",
                               "--lua-filter", "doc/f.lua"], cwd=self.base, env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.base / "doc/c.pdf").is_file())

    def test_resource_path_keeps_each_invocation_relative_directory(self):
        self.write("assets/payload.txt", "Passed.")
        probe = self.write("probe.lua", 'function Pandoc(d) local _, text = pandoc.mediabag.fetch("payload.txt"); '
                           'assert(text == "Passed."); return d end\n')
        for spelling in (("--resource-path", "unused" + os.pathsep + "assets"), ("--resource-path=assets",)):
            with self.subTest(spelling=spelling):
                self.build(*spelling, "--lua-filter", str(probe))

    def test_cli_bibliography_and_csl_are_read_from_the_start_folder(self):
        self.write("doc/c.md", "Cite @k.\n")
        self.write("doc/r.bib", "@book{k, title={Passed}, author={A, B}, year={2000}}\n")
        default = subprocess.run(["pandoc", "--print-default-data-file", "default.csl"], env=self.env,
                                 capture_output=True, text=True, encoding="utf-8", check=True)
        self.write("doc/style.csl", default.stdout)
        for options in (("--bibliography", "doc/r.bib", "--csl", "doc/style.csl"),
                        ("--bibliography=doc/r.bib", "--csl=doc/style.csl")):
            with self.subTest(options=options):
                html = self.build(*options)
                self.assertIn("Passed", html)
                self.assertNotIn("citation-not-found", html)

    def test_include_template_and_defaults_files_have_the_same_path_rule(self):
        self.write("doc/header.html", '<meta name="probe" content="Header">\n')
        self.write("doc/before.html", "Before\n")
        self.write("doc/after.html", "After\n")
        self.write("doc/template.html", "$include-before$ $body$ $include-after$ $header-includes$ $title$\n")
        self.write("doc/defaults.yaml", "metadata:\n  title: Defaults\n")
        html = self.build("-H", "doc/header.html", "-Bdoc/before.html", "--include-after-body=doc/after.html",
                          "--template", "doc/template.html", "--defaults=doc/defaults.yaml")
        for expected in ("Header", "Before", "After", "Defaults"):
            self.assertIn(expected, html)

    def test_grouped_relative_defaults_template_matches_the_writer_in_the_metadata_folder(self):
        working = self.base / "doc" / "metadata"
        for folder, name, marker in (
                (self.base, "settings.yaml", "Invocation"),
                (working, "settings.yaml", "Suffixed"),
                (working, "settings", "Literal")):
            relative = folder.relative_to(self.base)
            self.write(relative / f"{marker}.html", f"<main>{marker} $body$</main>\n")
            self.write(relative / name, f"template: {marker}.html\n")
        for spelling in (("-sdsettings.yaml",), ("-sd", "settings")):
            with self.subTest(spelling=spelling):
                plain = subprocess.run(
                    ["pandoc", "../c.md", "-t", "html", *spelling], cwd=working, env=self.env,
                    capture_output=True, encoding="utf-8", check=True, timeout=30,
                )
                marker = plain.stdout.split("<main>", 1)[1].split(" ", 1)[0]
                self.assertIn(marker, ("Suffixed", "Literal"))
                output = self.base / "out.html"
                actual = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), "doc/c.md", "--to", "html", "-o", str(output),
                     "--verbose", "--no-stamp", "--no-backup", *spelling],
                    cwd=self.base, env=self.env, capture_output=True, encoding="utf-8", timeout=90,
                )
                self.assertEqual(actual.returncode, 0, actual.stdout + actual.stderr)
                self.assertIn(f"<main>{marker} ", output.read_text(encoding="utf-8"))
                templates = [line for line in actual.stdout.splitlines() if line.startswith("AUTO TEMPLATE")]
                self.assertEqual(len(templates), 1, actual.stdout)
                self.assertEqual(Path(templates[0].removeprefix("AUTO TEMPLATE").strip()).name, f"{marker}.html")
                notes = [line for line in actual.stderr.splitlines() if "pandoc-defaults-suffix:" in line]
                if spelling == ("-sd", "settings") and marker == "Suffixed":
                    self.assertEqual(len(notes), 1, actual.stderr)
                    self.assertIn("settings.yaml", notes[0])
                    self.assertIn("explicit suffix", notes[0])
                else:
                    self.assertEqual(notes, [])

    def test_a_bare_cli_csl_still_uses_pandocs_user_data_folder(self):
        self.write("doc/c.md", "Cite @k.\n")
        bibliography = self.write("doc/r.bib", "@book{k, title={Passed}, year={2000}}\n")
        default = subprocess.run(["pandoc", "--print-default-data-file", "default.csl"], env=self.env,
                                 capture_output=True, text=True, encoding="utf-8", check=True)
        self.write("pandoc-data/csl/style.csl", default.stdout)
        html = self.build("--bibliography", str(bibliography), "--csl", "style.csl", "--data-dir", "pandoc-data")
        self.assertIn("Passed", html)

    def test_a_timed_out_defaults_probe_caches_literal_first_and_leaves_the_writer_in_charge(self):
        working = self.base / "doc"
        for name, marker in (("settings", "Literal"), ("settings.yaml", "Suffixed")):
            self.write(f"doc/{name}", f"template: {marker}.html\n")
            self.write(f"doc/{marker}.html", f"<main>{marker} $body$</main>\n")
        arguments = ["--defaults=settings", "--to", "html"]
        plain = subprocess.run(["pandoc", "c.md", *arguments], cwd=working, env=self.env,
                               capture_output=True, encoding="utf-8", check=True, timeout=30)
        marker = plain.stdout.split("<main>", 1)[1].split(" ", 1)[0]
        self.assertIn(marker, ("Literal", "Suffixed"))
        launcher = """
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_engines import tools

run = tools.pandoc_run
def timeout(command, **kwargs):
    if '--dump-args' in command:
        print('suffix probe timed out', file=sys.stderr)
        raise subprocess.TimeoutExpired(command, kwargs['timeout'])
    return run(command, **kwargs)

with patch.object(tools, 'pandoc_run', timeout):
    pdfmd.main()
"""
        actual = subprocess.run(
            [sys.executable, "-c", launcher, str(ROOT), "c.md", *arguments, "-o", "out.html",
             "--verbose", "--no-stamp", "--no-backup", "--no-auto", "metadata"],
            cwd=working, env=self.env, capture_output=True, encoding="utf-8", timeout=90,
        )
        self.assertEqual(actual.returncode, 0, actual.stdout + actual.stderr)
        self.assertEqual(actual.stderr.count("suffix probe timed out"), 1)
        self.assertNotIn("pandoc-defaults-suffix:", actual.stderr)
        templates = [line for line in actual.stdout.splitlines() if line.startswith("AUTO TEMPLATE")]
        self.assertEqual([Path(line.removeprefix("AUTO TEMPLATE").strip()).name for line in templates],
                         ["Literal.html"])
        self.assertIn(f"<main>{marker} ", (working / "out.html").read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "executable-script shebangs need POSIX")
    def test_external_filter_paths_are_anchored_and_program_names_still_use_path(self):
        script = ('#!/usr/bin/env python3\nimport json, sys\n'
                  'doc = json.load(sys.stdin)\n'
                  'doc["blocks"][0]["c"][0]["c"] = "Passed."\njson.dump(doc, sys.stdout)\n')
        path = self.write("doc/filter.py", script)
        path.chmod(0o755)
        self.assertIn("Passed.", self.build("--filter", "doc/filter.py"))
        named = self.write("bin/probe-filter", script)
        named.chmod(0o755)
        self.env["PATH"] = str(named.parent) + os.pathsep + self.env.get("PATH", "")
        self.assertIn("Passed.", self.build("--filter", "probe-filter"))

    def test_filter_paths_inside_files_keep_their_existing_origins(self):
        self.write("doc/metadata/meta-filter.lua", 'function Str(s) if s.text == "Hello." then '
                   'return pandoc.Str("Metadata.") end end\n')
        self.write("doc/metadata/metadata.yaml", "pdfmd-options:\n  lua-filter: meta-filter.lua\n")
        self.assertIn("Metadata.", self.build())
        self.write("doc/c.md", "---\npdfmd-options:\n  lua-filter: f.lua\n---\n\nHello.\n")
        self.assertIn("Passed.", self.build())


if __name__ == "__main__":
    unittest.main()
