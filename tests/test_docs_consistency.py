"""The documents say what the program does: the version they name is PDFMD_VERSION, a count in a heading is the count of what is
under it, and the default the agent guide states is the default the code has."""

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

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
import pdfmd_docs  # noqa: E402

VERSION_RE = re.compile(r"(?<![\w.])v?(\d+\.\d+\.\d+)(?![\w.])")
NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15}


class Version(unittest.TestCase):
    def test_the_docs_package_derives_its_version(self):
        self.assertEqual(pdfmd_docs.version(), pdfmd.PDFMD_VERSION)

    def test_a_version_the_docs_name_as_their_own_is_the_current_one(self):
        # these files state no number of their own; if one is added, it is this version or the test says so
        for path in (ROOT / "lib" / "pdfmd_docs" / "__init__.py", ROOT / "docs" / "agents.md"):
            for found in VERSION_RE.findall(path.read_text(encoding="utf-8")):
                with self.subTest(path=path.name, found=found):
                    self.assertEqual(found, pdfmd.PDFMD_VERSION)

    def test_the_changelog_names_the_current_version_first_and_gives_its_location(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"(?m)^## v(\d+\.\d+\.\d+)\b", text)[0], pdfmd.PDFMD_VERSION)
        header = text.split("\n---\n", 1)[0]
        self.assertIn("PDFMD_VERSION", header)
        source = (ROOT / "pdfmd.py").read_text(encoding="utf-8")
        self.assertRegex(source, r'(?m)^PDFMD_VERSION = "\d+\.\d+\.\d+"$')            # the line the header points at

    def test_the_changelog_header_says_what_the_numbering_rule_says(self):
        header = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
        self.assertNotIn("fixes a bug without changing what any flag does", header)    # AGENTS.md: a patch may add anything
        process = (ROOT / "AGENTS.md").read_text(encoding="utf-8")     # the process every agent follows (CLAUDE.md imports it)
        self.assertIn("every commit after it in that line", process)
        self.assertIn("(`3.N.x`)", header)


def github_anchor(title: str) -> str:
    return re.sub(r"[^\w\s-]", "", title.lower().replace("`", "")).replace(" ", "-")


class Readme(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_diagram_svg_conversion_has_its_own_timeout(self):
        line = next(line for line in self.text.splitlines() if "LibreOffice diagram converter" in line)
        self.assertIn("`diagram-timeout`", line)

    def test_the_contents_list_every_section_with_its_anchor(self):
        block = re.search(r"<!-- contents -->\n(.*?)<!-- /contents -->", self.text, re.S)
        self.assertIsNotNone(block, "the list of sections at the top of the README")
        listed = re.findall(r"\[([^\]]+)\]\(#([^)]+)\)", block.group(1))
        expected, seen = [], {}
        for _, level, title in pdfmd.document_headings(self.text):
            if level in (2, 3):
                base = github_anchor(title)
                count = seen.get(base, 0)
                seen[base] = count + 1
                expected.append((title, base if count == 0 else f"{base}-{count}"))
        shown = [(title, anchor) for title, anchor in listed]
        self.assertEqual(shown[len(shown) - len(expected):], expected)          # the one-line list first, then every section

    def test_every_doc_example_of_the_documents_finds_its_section(self):
        for name in ("README.md", "docs/recipes.md", "docs/agents.md", "docs/reference.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for document, selector in re.findall(r"`pdfmd --doc (readme|recipes|agents|changelog|reference) ([\w][\w ]*?)`", text) + \
                    re.findall(r"`--doc (readme|recipes|agents|changelog|reference) ([\w][\w ]*?)`", text):
                with self.subTest(name=name, document=document, selector=selector):
                    found = pdfmd.document_section(pdfmd.document_file(document).read_text(encoding="utf-8"), selector)
                    self.assertIsNotNone(found, f"{name}: --doc {document} {selector} finds no section")

    def test_the_search_example_is_one_the_command_answers(self):
        words = re.search(r"`pdfmd --doc search (\S+)`", self.text).group(1)
        hits = pdfmd.search_documents([words])
        self.assertTrue(any(hit.startswith("agents:") and words in hit for hit in hits), hits)


class AgentGuide(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")

    def test_a_number_in_a_heading_is_the_count_of_the_commands_under_it(self):
        heading = re.search(r"(?m)^## The (\w+ )?commands that matter\s*$", self.text)
        self.assertIsNotNone(heading, "the section on the commands that matter")
        block = re.search(r"```sh\n(.*?)```", self.text[heading.end():], re.S).group(1)
        commands = [line for line in block.splitlines() if line.startswith("pdfmd ")]
        self.assertGreater(len(commands), 5)
        word = (heading.group(1) or "").strip().lower()
        if word:
            self.assertEqual(NUMBER_WORDS.get(word, int(word) if word.isdigit() else None), len(commands))

    def test_attaching_the_source_is_off_unless_asked_and_the_guide_says_so(self):
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory) / "d.md"
            document.write_text("---\ntitle: T\n---\n\nText\n", encoding="utf-8")
            self.assertFalse(pdfmd.resolve_attach(document, []))
        row = next(line for line in self.text.splitlines() if "restorable PDF" in line)
        self.assertIn("--attach-source", row)
        self.assertNotRegex(row, r"the default")
        self.assertIn("off unless asked", row)


class Reference(unittest.TestCase):
    def test_optional_read_summary_distinguishes_the_rst_defaults_byte_cap(self):
        from pdfmd_config.limits import READ_CAP_DEFAULTS

        text = pdfmd.document_file("reference").read_text(encoding="utf-8")
        summary = text.split("Four optional readers", 1)[1].split("\n\n", 1)[0]
        summary = " ".join(summary.split())
        for setting, label in (("rst-defaults-max-bytes", "for rst defaults"),
                               ("pandoc-defaults-attribution-max-bytes", "for the other three")):
            with self.subTest(setting=setting):
                cap = READ_CAP_DEFAULTS[setting]
                self.assertIn(f"{cap:,} bytes ({cap // (1024 * 1024)} MiB) {label}", summary)

    def test_the_reference_names_table_options_including_aliases(self):
        from pdfmd_setup.inventory import OPTIONS

        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        for key in OPTIONS:
            if key == "cell-align" or key.startswith(("table-", "column-")):
                with self.subTest(key=key):
                    self.assertRegex(reference, rf"(?<![\w-]){re.escape(key)}(?![\w-])")

    def test_untrust_describes_relative_paths_and_deleted_aliases(self):
        text = pdfmd.document_file("reference").read_text(encoding="utf-8")
        section = text.split("### Trusted folders\n", 1)[1].split("\n### ", 1)[0]
        section = " ".join(section.split())
        self.assertIn("invocation's working directory", section)
        self.assertIn("deleted alias can leave its canonical folder listed", section)

    def test_the_agent_guide_links_the_json_build_schema(self):
        guide = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        self.assertIn("reference.md#json-build-result", guide)
        section = reference.split("### JSON build result\n", 1)[1].split("\n### ", 1)[0]
        for field in ("api", "status", "paths", "outputs", "engine", "fallbacks", "found", "defaults",
                      "warnings", "degraded", "error", "timings", "record"):
            self.assertIn(f"| `{field}` |", section)

    def test_json_path_documentation_includes_its_scope(self):
        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        reference = reference.split("### JSON build result\n", 1)[1].split("\n### ", 1)[0]
        guide = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
        guide = guide.split("## Reading a build result in code\n", 1)[1].split("\n## ", 1)[0]
        for text in (reference, guide):
            with self.subTest(document=text[:80].strip()):
                text = " ".join(text.split())
                for term in ("outputs[].path", "found[].path", "defaults[].value", "warnings[].source",
                             "PDF OCR", "text-to-Markdown", "may still contain absolute paths"):
                    self.assertIn(term, text)

    def test_restore_describes_front_matter_normalisation(self):
        text = pdfmd.document_file("reference").read_text(encoding="utf-8")
        restore = text.split("--restore FILE.pdf [-o DIR]", 1)[1].split("(v3.22.6)", 1)[0]
        restore = " ".join(restore.split())
        self.assertIn("may normalise front matter", restore)
        self.assertIn("reuses it as written", restore)
        self.assertIn("key order and comments may change", restore)


class TodoPointers(unittest.TestCase):
    """TODO.md and docs/design/ name each other: a line ends with the headings behind it, an open heading has a line."""

    POINTER = re.compile(r"\[([\w.-]+\.md): ([^\]]*)\]")
    OPEN = re.compile(r"(Not (built|fixed|verified|decided|now)|Partly built|Idea)\b")

    @classmethod
    def setUpClass(cls):
        cls.items = [line for line in (ROOT / "TODO.md").read_text(encoding="utf-8").splitlines() if line.startswith("- [ ] ")]
        cls.sections = {}  # file name -> [(heading, the first words under it)]
        for path in sorted((ROOT / "docs" / "design").glob("*.md")):
            found, fenced = [], False
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("```"):
                    fenced = not fenced
                heading = None if fenced else re.match(r"#{2,4} (.*)", line)
                if heading:
                    found.append([heading[1].strip(), ""])
                elif found and line.strip() and not found[-1][1]:
                    found[-1][1] = line.strip()
            cls.sections[path.name] = found
        cls.named = {(name, part.strip()) for item in cls.items for name, parts in cls.POINTER.findall(item)
                     for part in parts.split("; ")}

    def test_every_item_ends_with_the_design_behind_it(self):
        self.assertTrue(self.items)
        self.assertEqual([item for item in self.items if not re.search(self.POINTER.pattern + r"$", item)], [])

    def test_every_pointer_starts_a_real_heading(self):
        lost = [f"{name}: {part}" for name, part in sorted(self.named)
                if not any(heading.startswith(part) for heading, _ in self.sections.get(name, []))]
        self.assertEqual(lost, [], "TODO.md names headings that docs/design/ does not have")

    def test_every_open_heading_has_a_line(self):
        orphans = [f"{name}: {heading}" for name, found in self.sections.items() for heading, text in found
                   if self.OPEN.match(text) and not any(name == n and heading.startswith(p) for n, p in self.named)]
        self.assertEqual(orphans, [], "open designs that no TODO.md line names")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class TableExamples(unittest.TestCase):
    def test_worked_table_examples_build(self):
        sources = {}
        for name in ("reference.md", "recipes.md"):
            text = (ROOT / "docs" / name).read_text(encoding="utf-8")
            for label, _, source in re.findall(r"(?ms)^<!-- table example: ([\w-]+) -->\n(`{3,})markdown\n(.*?)^\2$", text):
                self.assertNotIn(label, sources)
                sources[label] = source
        expected = {
            "box": ('colspan="2"', 'Results &amp; notes', '>0.18<'),
            "caption": ('id="tbl:readings"', '<caption>Readings by sample</caption>'),
            "csv": ('<caption>Results</caption>', '>3.8<'),
            "keep": ('>Complete<',),
            "measure": ('<code>inline code with spaces</code>', 'Wide letters'),
            "pandoc": ('<th>Grid</th>', 'colspan="2"', 'Plain', 'Blue'),
            "repair": ('>Retained<',),
            "spreadsheet": ('<caption>Second run</caption>', '>Selected<'),
            "style": ('pdfmd-table-zebra', 'pdfmd-table-rules', 'border-bottom: thin'),
            "tags-and-widths": ('colspan="2"', 'height: 1.5cm', 'width: 80%'),
        }
        self.assertEqual(set(sources), set(expected))
        for label, markers in expected.items():
            with self.subTest(example=label), tempfile.TemporaryDirectory() as temp:
                project = Path(temp)
                if label == "spreadsheet":
                    try:
                        import openpyxl
                    except ImportError:
                        self.skipTest("the spreadsheet example needs openpyxl")
                    workbook = openpyxl.Workbook()
                    workbook.active.append(["Other"])
                    sheet = workbook.create_sheet("Run 2")
                    sheet.append(["Sample", "Reading"])
                    sheet.append(["Selected", 7])
                    workbook.save(project / "results.xlsx")
                    workbook.close()
                (project / "example.md").write_text(sources[label], encoding="utf-8")
                flags = ["--from", "markdown"] if label == "pandoc" else []
                if label == "keep":
                    flags.append("--verbose")
                done = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "pdfmd"), "example.md", "--to", "html",
                     "--no-stamp", "--no-backup", "--no-auto", "crossref", "-o", "out.html", *flags],
                    cwd=project, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                output = (project / "out.html").read_text(encoding="utf-8")
                self.assertIn("<table", output)
                for marker in markers:
                    self.assertIn(marker, output)
                if label == "keep":
                    self.assertIn("tablekeep=4", done.stdout + done.stderr)
                if label == "measure":
                    self.assertIn("using count", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()


class LiveBoundary(unittest.TestCase):
    def test_live_view_documents_the_document_boundary_and_trusted_project_code(self):
        from pdfmd_serve import contain
        for name, text in (("README", (ROOT / "README.md").read_text(encoding="utf-8").split("Every answer carries", 1)[1].split("### Other command names", 1)[0]), ("contain", contain.__doc__)):
            with self.subTest(document=name):
                text = " ".join(text.lower().split())
                self.assertIn("project filters are trusted code", text)
                self.assertIn("pandoc functions they call", text)
                self.assertIn("a document's own references", text)
                self.assertIn("stay inside the project", text)
                for reference in ("images", "includes", "csv", "raw-latex inputs", "fetches", "cache folders"):
                    self.assertIn(reference, text)
