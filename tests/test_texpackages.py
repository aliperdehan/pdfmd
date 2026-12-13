"""The LaTeX packages a document's commands need (v3.27.16, auto kind `texpackages`): `\\ce` without mhchem and `\\SI`
without siunitx used to stop every LaTeX engine."""

from __future__ import annotations

import os
import shutil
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

CHEMISTRY = "---\ntitle: C\n---\n\nWater is $\\ce{H2O}$, at $\\SI{25}{\\celsius}$.\n"


def has_latex_package(name: str) -> bool:
    if not (shutil.which("lualatex") and shutil.which("kpsewhich") and shutil.which("pdftotext")):
        return False
    found = subprocess.run(["kpsewhich", f"{name}.sty"], capture_output=True, text=True, encoding="utf-8")
    return found.returncode == 0 and bool(found.stdout.strip())


class Arguments(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-texpackages-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def source(self, text: str) -> Path:
        path = self.directory / "doc.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_nothing_without_the_commands(self):
        self.assertEqual(pdfmd.tex_package_args(self.source("Plain $x^2$.\n"), None), [])

    def test_package_keys_need_metadata_before_discovering_packages(self):
        source = self.source("Plain prose.\n")
        tex = pdfmd.load_package("pdfmd_tex")
        with mock.patch.object(tex, "package_latex_keys", return_value={"experiment": "LabExperiment"}) as probe:
            self.assertEqual(pdfmd.document_latex_definitions(source), "")
            probe.assert_not_called()
            metadata = self.directory / "course.yaml"
            metadata.write_text("experiment: 'Course \\textbf{Fixture}'\n", encoding="utf-8")
            self.assertEqual(pdfmd.document_latex_definitions(source, [metadata]),
                             r"\renewcommand{\LabExperiment}{Course \textbf{Fixture}}")
            for value in ("null", '""'):
                with self.subTest(value=value):
                    source = self.source(f"---\nexperiment: {value}\n---\n\nBody.\n")
                    self.assertEqual(pdfmd.document_latex_definitions(source, [metadata]), "")

    def test_unrelated_pandoc_options_do_not_trigger_package_key_discovery(self):
        source = self.source("Plain prose.\n")
        tex = pdfmd.load_package("pdfmd_tex")
        with mock.patch.object(tex, "package_latex_keys", return_value={"experiment": "LabExperiment"}) as probe:
            self.assertEqual(pdfmd.document_latex_definitions(source, pandoc_options=["--wrap=none"]), "")
            probe.assert_not_called()
            expected = r"\renewcommand{\LabExperiment}{Fixture}"
            self.assertEqual(pdfmd.document_latex_definitions(source, pandoc_options=["-Mexperiment=Fixture"]), expected)
            defaults = self.directory / "defaults.yaml"
            defaults.write_text("metadata: {experiment: Fixture}\n", encoding="utf-8")
            self.assertEqual(pdfmd.document_latex_definitions(source, pandoc_options=["-d", str(defaults)]), expected)

    def test_a_header_file(self):
        arguments = pdfmd.tex_package_args(self.source(CHEMISTRY), None)
        self.assertEqual(arguments[0], "--include-in-header")
        header = Path(arguments[1]).read_text(encoding="utf-8")
        self.assertIn("\\@ifpackageloaded{mhchem}{}{\\ifdefined\\ce\\else\\IfFileExists{mhchem.sty}", header)
        self.assertIn("\\usepackage{siunitx}", header)

    def test_no_auto(self):
        self.assertEqual(pdfmd.tex_package_args(self.source(CHEMISTRY), ["texpackages"]), [])


@unittest.skipUnless(shutil.which("pandoc") and has_latex_package("mhchem") and has_latex_package("siunitx"),
                     "needs Pandoc, lualatex with mhchem and siunitx, and pdftotext")
class Building(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-texpackages-build-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def build(self, text: str, *arguments: str, files: dict | None = None) -> tuple[subprocess.CompletedProcess, str]:
        (self.directory / "doc.md").write_text(text, encoding="utf-8")
        for name, content in (files or {}).items():
            (self.directory / name).write_text(content, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "-e", "lualatex", *arguments],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.directory,
                              env={**os.environ, "PDFMD_NO_PROMPT": "1"})
        text_out = ""
        if (self.directory / "doc.pdf").is_file():
            text_out = subprocess.run(["pdftotext", str(self.directory / "doc.pdf"), "-"], capture_output=True,
                                      text=True, encoding="utf-8", errors="replace").stdout
        return done, text_out

    def test_chemistry_and_units_build_without_a_preamble(self):
        done, text = self.build(CHEMISTRY)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("H2 O", text)
        self.assertIn("25", text)

    def test_a_metadata_files_own_load_wins_and_stays(self):
        # the metadata file loads mhchem with its own options and defines a macro: both must survive
        meta = "header-includes:\n  - \\usepackage[version=3]{mhchem}\n  - \\newcommand{\\housemark}{HOUSE-MARK}\n"
        done, text = self.build(CHEMISTRY + "\nSigned \\housemark.\n", "-y", "meta.yaml", files={"meta.yaml": meta})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("HOUSE-MARK", text)

    def test_a_preamble_that_loads_it_already(self):
        done, _ = self.build(CHEMISTRY, files={"preamble.tex": "\\usepackage[version=3]{mhchem}\n"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_command_of_the_documents_own(self):
        # a \csname definition: Pandoc expands a \newcommand (and \def, \DeclareRobustCommand ...) itself, so LaTeX
        # would never see the document's own \ce and the test would pass whatever the preamble did
        text = ("---\ntitle: C\nheader-includes: |\n  \\expandafter\\def\\csname ce\\endcsname#1{OWN-#1}\n---\n\n"
                "Water is \\ce{H2O}.\n")
        done, out = self.build(text)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("OWN-H2O", out)


if __name__ == "__main__":
    unittest.main()
