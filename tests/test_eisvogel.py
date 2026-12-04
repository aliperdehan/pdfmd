"""Bundled Eisvogel selection through the normal pdfmd launch path."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
PANDOC = shutil.which("pandoc")


@unittest.skipUnless(PANDOC, "needs Pandoc")
class Eisvogel(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.source = self.folder / "report.md"
        self.source.write_text("---\ntitle: Eisvogel example\n---\n\nA short report.\n", encoding="utf-8")

    def build(self, *options):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "pdfmd"), self.source.name,
             "--no-stamp", "--no-backup", "--no-auto", "crossref", *options],
            cwd=self.folder, capture_output=True, encoding="utf-8", timeout=120,
        )

    def test_cli_and_metadata_select_the_bundled_template(self):
        for selector in ("cli", "defaults", "metadata"):
            with self.subTest(selector=selector):
                options = ["--template", "eisvogel"] if selector == "cli" else []
                if selector == "defaults":
                    (self.folder / "defaults.yaml").write_text("template: eisvogel\n", encoding="utf-8")
                    options = ["--defaults", "defaults.yaml"]
                if selector == "metadata":
                    self.source.write_text("---\npdfmd-options: {template: eisvogel}\n---\n\nA short report.\n",
                                           encoding="utf-8")
                done = self.build("--to", "latex", "-o", "out.tex", *options)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(r"\newpairofpagestyles{eisvogel-header-footer}",
                              (self.folder / "out.tex").read_text(encoding="utf-8"))

    def test_a_local_file_named_eisvogel_takes_precedence(self):
        template = self.folder / "eisvogel"
        template.write_text("<main>Local template: $body$</main>\n", encoding="utf-8")
        plain = subprocess.run([PANDOC, "--to=html", "--template=eisvogel", self.source.name],
                               cwd=self.folder, capture_output=True, encoding="utf-8", timeout=30)
        for selector in ("cli", "metadata"):
            with self.subTest(selector=selector):
                options = ["--template=eisvogel"] if selector == "cli" else []
                if selector == "metadata":
                    self.source.write_text("---\npdfmd-options: {template: eisvogel}\n---\n\nA short report.\n",
                                           encoding="utf-8")
                done = self.build("--to", "html", "-o", "out.html", "--verbose", *options)
                self.assertRegex(done.stdout + done.stderr, r"AUTO TEMPLATE[ \t]+(?:[^\n]*[/\\])?eisvogel(?:\n|$)")
                # Older Pandoc appends the writer suffix to extensionless paths.
                # pdfmd gives the local file precedence and retains Pandoc's lookup.
                if plain.returncode:
                    self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn("templates/eisvogel.html", plain.stderr.replace("\\", "/"))
                    self.assertIn("templates/eisvogel.html", (done.stdout + done.stderr).replace("\\", "/"))
                else:
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn("<main>Local template:", (self.folder / "out.html").read_text(encoding="utf-8"))

    def test_other_writers_refuse_the_bundle_with_one_message(self):
        for writer, suffix in (("typst", "typ"), ("html", "html"), ("docx", "docx"), ("pdf", "pdf")):
            for selector in ("cli", "metadata"):
                with self.subTest(writer=writer, selector=selector):
                    self.source.write_text(
                        "---\npdfmd-options: {template: eisvogel}\n---\n\nA short report.\n"
                        if selector == "metadata" else "A short report.\n", encoding="utf-8")
                    options = ["--template=eisvogel"] if selector == "cli" else []
                    if writer == "pdf":
                        options += ["-e", "inkmd"]
                    output = f"out.{suffix}"
                    done = self.build("--to", writer, "-o", output, "--json", *options)
                    self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                    record = json.loads(done.stdout)
                    message = record["error"]["message"]
                    self.assertIn("bundled Eisvogel template requires", message)
                    self.assertIn("remove --template", message)
                    self.assertEqual(done.stderr.count(message), 1)
                    self.assertFalse((self.folder / output).exists())

    def test_eisvogel_builds_with_pdflatex_when_its_packages_are_installed(self):
        if not shutil.which("pdflatex") or not (kpsewhich := shutil.which("kpsewhich")):
            self.skipTest("needs pdflatex and kpsewhich")
        packages = (
            "scrartcl.cls", "xcolor.sty", "geometry.sty", "amsmath.sty", "amssymb.sty",
            "footnotebackref.sty", "iftex.sty", "fontenc.sty", "inputenc.sty", "textcomp.sty",
            "lmodern.sty", "bookmark.sty", "caption.sty", "mdframed.sty",
            "sourcesans.sty", "sourcecodepro.sty", "scrlayer-scrpage.sty",
        )
        missing = []
        for name in packages:
            found = subprocess.run([kpsewhich, name], env={**os.environ}, capture_output=True, timeout=20)
            if found.returncode:
                missing.append(name)
        if missing:
            self.skipTest("Eisvogel needs TeX files missing from kpsewhich: " + ", ".join(missing))
        done = self.build("--template", "eisvogel", "-e", "pdflatex", "-o", "out.pdf")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.folder / "out.pdf").read_bytes().startswith(b"%PDF-"))
