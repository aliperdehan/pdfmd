"""v3.29.26: `pdfmd --doc`: the documents of this version, offline."""

from __future__ import annotations

import os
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


def run(*args: str, columns: str | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "PDFMD_NO_PROMPT": "1", "PDFMD_CONFIG": ""}
    if columns:
        env["COLUMNS"] = columns
    return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


class Command(unittest.TestCase):
    def test_the_list_names_each_document_with_its_size(self):
        done = run("--doc")
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in ("readme", "recipes", "agents", "changelog", "reference", "templates", "windows"):
            self.assertRegex(done.stdout, rf"(?m)^\s+{name}\s+\d+ KB")
        self.assertIn(pdfmd.PDFMD_VERSION, done.stdout)

    def test_a_document_is_printed_when_the_output_is_not_a_terminal(self):
        done = run("--doc", "agents")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("# pdfmd for an agent"))
        self.assertEqual(run("--doc", "agents", "--print").stdout, done.stdout)

    def test_the_reference_prints_its_bundled_text_and_selects_a_section(self):
        done = run("--doc", "reference", "--print")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, (ROOT / "docs" / "reference.md").read_text(encoding="utf-8"))
        section = run("--doc", "reference", "input formats", "--print")
        self.assertEqual(section.returncode, 0, section.stderr)
        self.assertTrue(section.stdout.startswith("## Input formats\n"))
        self.assertIn(".qmd (Quarto)", section.stdout)
        self.assertNotIn("## Older Pandoc", section.stdout)

    def test_the_path_is_the_file(self):
        done = run("--doc", "recipes", "--path")
        self.assertEqual(Path(done.stdout.strip()).name, "recipes.md")
        self.assertTrue(Path(done.stdout.strip()).is_file())

    def test_the_template_guide_is_listed_and_can_be_printed(self):
        printed = run("--doc", "templates", "--print")
        self.assertEqual(printed.returncode, 0, printed.stderr)
        self.assertIn("project-template-symlink: refuse", printed.stdout)
        self.assertIn("--install template:SOURCE", printed.stdout)
        self.assertEqual(printed.stdout, (ROOT / "docs/templates.md").read_text(encoding="utf-8"))

    def test_windows_guide_can_be_printed_located_and_searched(self):
        source = ROOT / "docs" / "windows.md"
        printed = run("--doc", "windows", "--print")
        self.assertEqual(printed.returncode, 0, printed.stderr)
        self.assertEqual(printed.stdout, source.read_text(encoding="utf-8"))
        self.assertEqual(Path(run("--doc", "windows", "--path").stdout.strip()), source)
        section = run("--doc", "windows", "16", "--print")
        self.assertEqual(section.returncode, 0, section.stderr)
        self.assertTrue(section.stdout.startswith("## 16. Tests that need a symbolic link"))
        self.assertRegex(run("--doc", "search", "WinError 1314").stdout, r"(?m)^windows: ")

    def test_generated_reference_pages_are_listed_and_readable(self):
        listed = run("--doc")
        for path in sorted((ROOT / "docs" / "generated").glob("*.md")):
            name = "generated" if path.stem == "README" else f"generated/{path.stem}"
            with self.subTest(name=name):
                self.assertRegex(listed.stdout, rf"(?m)^\s+{re.escape(name)}\s+\d+ KB")
                done = run("--doc", name, "--print")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout, path.read_text(encoding="utf-8"))
                self.assertEqual(Path(run("--doc", name, "--path").stdout.strip()), path)
        search = run("--doc", "search", "Options and aliases from pdfmd")
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertRegex(search.stdout, r"(?m)^generated/options: ")

    def test_a_section_by_number_and_by_word(self):
        by_number = run("--doc", "agents", "3").stdout          # section 1 is the agent profile (3.34.380), 2 the missing-tools page (3.35)
        self.assertTrue(by_number.startswith("## The commands that matter"), by_number[:60])
        self.assertNotIn("## Reading what pdfmd says", by_number)            # it ends at the next heading of its level
        by_word = run("--doc", "agents", "running", "without").stdout
        self.assertTrue(by_word.startswith("## Running without a person"))
        self.assertIn("PDFMD_NO_PROMPT", by_word)

    def test_a_section_that_is_not_there_is_an_error(self):
        done = run("--doc", "agents", "no such part")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no section", done.stderr)

    def test_an_unknown_name_lists_the_known_ones(self):
        done = run("--doc", "manual")
        self.assertEqual(done.returncode, 2)
        self.assertIn("readme, recipes, agents, changelog", done.stderr)

    def test_search_finds_a_heading_path_and_a_line(self):
        done = run("--doc", "search", "doctor", "deep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r"(?m)^agents: .* \(line \d+\): ")
        self.assertEqual(run("--doc", "search", "zzzzqqqq").returncode, 1)

    def test_print_and_path_need_doc(self):
        done = run("--print")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("go with --doc", done.stdout + done.stderr)


class Reading(unittest.TestCase):
    def test_headings_ignore_fenced_code(self):
        text = "# One\n\n```sh\n# a comment, not a heading\n```\n\n## Two\n\n~~~\n## nor this\n~~~\n\n### Three ###\n"
        self.assertEqual([(level, title) for _, level, title in pdfmd.document_headings(text)],
                         [(1, "One"), (2, "Two"), (3, "Three")])

    def test_headings_ignore_html_comments(self):
        text = ("# One\n\n<!--\n## Hidden\ntext\n-->\n\n## Two\n\n<!-- ## nor this -->\n<!-- start\n## nor this\n-->\n## Three\n\n"
                "```\n<!-- not a comment, a code line\n```\n\n## Four\n")
        self.assertEqual([title for _, _, title in pdfmd.document_headings(text)], ["One", "Two", "Three", "Four"])
        self.assertEqual(pdfmd.document_section(text, "1")[0], "Two")                     # `1` is the first visible ## heading

    def test_the_first_section_of_the_changelog_is_its_newest_entry(self):
        first = pdfmd.document_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), "1")
        newest = re.compile(rf"v{re.escape(pdfmd.PDFMD_VERSION)}[a-z]*")                  # (a docs- or test-only commit adds a letter)
        self.assertRegex(first[0].split()[0], newest)
        self.assertRegex(run("--doc", "changelog", "1").stdout.splitlines()[0].split()[1], newest)
        header = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
        self.assertNotIn("<!--", header)                                                  # the "why 2.0.0" paragraph is visible

    def test_a_section_runs_to_the_next_heading_of_its_level_or_higher(self):
        text = "# A\n\n## B\nb text\n\n### C\nc text\n\n## D\nd text\n"
        self.assertEqual(pdfmd.document_section(text, "B")[1], "## B\nb text\n\n### C\nc text\n")
        self.assertEqual(pdfmd.document_section(text, "2")[0], "D")
        self.assertIsNone(pdfmd.document_section(text, "9"))


class Contents(unittest.TestCase):
    def test_every_flag_the_agent_guide_names_exists(self):
        guide = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
        flags = set(re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", guide))
        # a wide terminal: at 80 columns argparse breaks a long flag at its hyphen (`--reference-` / `doc`) and the regex misses it
        known = set(re.findall(r"(--[a-z][a-z0-9-]*)", run("--help", "all", columns="400").stdout))
        known |= set(re.findall(r"(--[a-z][a-z0-9-]*)", run("--excerpts", "--help").stdout))    # its actions' own options
        known |= {"--defaults"}                      # Pandoc's own option, passed through (the guide names it for the agent profile)
        self.assertTrue(flags)
        self.assertEqual(sorted(flags - known), [])

    def test_every_pdfmd_command_of_the_guide_parses(self):
        guide = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
        parser = pdfmd.build_parser()
        for line in guide.splitlines():
            if line.startswith("pdfmd "):
                command = line.split("#")[0].strip()
                import shlex
                words = shlex.split(command)[1:]
                try:
                    parser.parse_known_args(words)
                except SystemExit as error:
                    self.fail(f"{command}: {error}")

    def test_the_documents_of_a_checkout_exist(self):
        for name in pdfmd.DOCUMENTS:
            self.assertIsNotNone(pdfmd.document_file(name), name)


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class Render(unittest.TestCase):
    def test_generated_index_uses_its_own_rendered_cache_file(self):
        with tempfile.TemporaryDirectory() as folder:
            from unittest import mock
            cache = Path(folder)
            with mock.patch.object(pdfmd, "cache_root", lambda: cache):
                ordinary = pdfmd.render_document(ROOT / "README.md", "PDF manual")
                generated = pdfmd.render_document(ROOT / "docs" / "generated" / "README.md", "Generated reference")
            self.assertIsNotNone(ordinary)
            self.assertIsNotNone(generated)
            self.assertNotEqual(ordinary, generated)
            html = generated.read_text(encoding="utf-8")
            self.assertIn("Generated reference", html)
            links = re.findall(r'<a href="([^":/#]+)">', html)
            self.assertEqual(links, ["options.html", "settings.html", "help-topics.html", "diagnostics.html", "gaps.html"])
            for link in links:
                self.assertIn("<body>", (generated.parent / link).read_text(encoding="utf-8"))
            removed = generated.parent / "settings.html"
            removed.unlink()
            with mock.patch.object(pdfmd, "cache_root", lambda: cache):
                self.assertEqual(pdfmd.render_document(ROOT / "docs" / "generated" / "README.md",
                                                       "Generated reference"), generated)
            self.assertTrue(removed.is_file())

    def test_generated_index_rewrites_a_link_when_the_page_renders_on_retry(self):
        from unittest import mock

        from pdfmd_docs import reader

        source = ROOT / "docs" / "generated" / "README.md"
        render = reader.pandoc_run

        def fail_options(command, **kwargs):
            if Path(command[-1]).name == "options.html":
                return subprocess.CompletedProcess(command, 1)
            return render(command, **kwargs)

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(pdfmd, "cache_root", return_value=Path(folder)):
            with mock.patch.object(reader, "pandoc_run", side_effect=fail_options):
                index = pdfmd.render_document(source, "Generated reference")
            self.assertIsNotNone(index)
            self.assertIn('href="options.md"', index.read_text(encoding="utf-8"))
            self.assertFalse(index.with_name("options.html").exists())
            stamp = source.stat().st_mtime_ns
            os.utime(index, ns=(stamp, stamp))

            self.assertEqual(pdfmd.render_document(source, "Generated reference"), index)
            self.assertTrue(index.with_name("options.html").is_file())
            html = index.read_text(encoding="utf-8")
            self.assertIn('href="options.html"', html)
            self.assertNotIn('href="options.md"', html)

    def test_a_page_is_made_once_per_version(self):
        with tempfile.TemporaryDirectory() as cache:
            from unittest import mock
            with mock.patch.object(pdfmd, "cache_root", lambda: Path(cache)):
                page = pdfmd.render_document(ROOT / "docs" / "agents.md", "pdfmd: agents")
                self.assertTrue(page and page.is_file())
                text = page.read_text(encoding="utf-8")
                self.assertIn("The commands that matter", text)
                before = page.stat().st_mtime_ns
                self.assertEqual(pdfmd.render_document(ROOT / "docs" / "agents.md", "pdfmd: agents"), page)
                self.assertEqual(page.stat().st_mtime_ns, before)


@unittest.skipUnless(shutil.which("pip") or True, "")
class Bundling(unittest.TestCase):
    def test_the_build_copies_the_documents_into_the_package(self):
        try:
            import setuptools
        except ImportError:
            self.skipTest("needs setuptools")
        try:
            version = tuple(int(part) for part in setuptools.__version__.split(".")[:2])
        except ValueError:
            version = (0, 0)
        if version < (77, 0):               # PEP 639 licence expressions require setuptools 77 or later
            self.skipTest(f"the license of pyproject.toml needs setuptools 77 or newer (this is {setuptools.__version__})")
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, "setup.py", "-q", "egg_info", "--egg-base", folder, "build_py", "--build-lib", folder], cwd=ROOT,
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            for name in ("README.md", "CHANGELOG.md", "recipes.md", "agents.md", "reference.md", "templates.md", "windows.md"):
                self.assertTrue((Path(folder) / "pdfmd_docs" / name).is_file(), name)
            self.assertEqual((Path(folder) / "pdfmd_docs" / "agents.md").read_text(encoding="utf-8"),
                             (ROOT / "docs" / "agents.md").read_text(encoding="utf-8"))
            self.assertTrue((Path(folder) / "pdfmd_docs" / "__init__.py").is_file())
            env = {**os.environ, "PYTHONPATH": folder, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
            printed = subprocess.run([sys.executable, str(Path(folder) / "pdfmd.py"), "--doc", "reference", "--print"],
                                     cwd=folder, capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(printed.returncode, 0, printed.stderr)
            self.assertEqual(printed.stdout, (ROOT / "docs" / "reference.md").read_text(encoding="utf-8"))
            for document, source in (("windows", "windows.md"), ("generated/options", "generated/options.md")):
                printed = subprocess.run([sys.executable, str(Path(folder) / "pdfmd.py"), "--doc", document, "--print"],
                                         cwd=folder, capture_output=True, encoding="utf-8", env=env)
                self.assertEqual(printed.returncode, 0, printed.stderr)
                self.assertEqual(printed.stdout, (ROOT / "docs" / source).read_text(encoding="utf-8"))
        # (the git checkout has no copies: they are made by the build)
        self.assertFalse((ROOT / "lib" / "pdfmd_docs" / "README.md").exists())


if __name__ == "__main__":
    unittest.main()
