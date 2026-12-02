"""Lookup and portability of format-2 template resources."""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
import unittest

from test_kits import ROOT, Scratch, can_symlink, pdfmd, write


class Resources(Scratch):
    def setUp(self):
        super().setUp()
        self.kit = self.root / "kits" / "sample"
        self.first, self.second = self.kit / "first", self.kit / "second"
        self.first.mkdir(parents=True)
        self.second.mkdir()
        self.manifest = write(self.kit / ".kit", "kit-format: 2\nresources: [first, second]\n")
        self.doc = write(self.root / "report" / "doc.md", "Body\n")
        pdfmd.set_kit_cli(["sample"], None)
        self.addCleanup(pdfmd.set_kit_cli, None, None)

    def run_pdfmd(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), self.doc.name,
                               "--kit", "sample", *args], cwd=self.doc.parent,
                              env={**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1"},
                              capture_output=True, text=True, encoding="utf-8")

    def test_kit_yaml_and_lua_follow_search_order(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "defaults: base.yaml\nlua: fixture.lua\n", encoding="utf-8")
        write(self.first / "base.yaml", "pdfmd-options: {yaml: extra.yaml}\n")
        write(self.first / "fixture.lua", "-- only located by this test\n")
        write(self.second / "extra.yaml", "subtitle: From the second shelf\n")
        local = write(self.doc.parent / "metadata" / "fixture.lua", "-- only located by this test\n")
        metadata = pdfmd.find_metadata(self.doc.parent, None, document=self.doc)
        self.assertEqual(metadata, [self.first / "base.yaml", self.second / "extra.yaml"])
        self.assertEqual(pdfmd.find_lua_filters(self.doc, metadata), [local])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_a_resource_hit_cannot_leave_its_shelf(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\ndefaults: base.yaml\n",
                                 encoding="utf-8")
        (self.first / "base.yaml").symlink_to(write(self.second / "base.yaml", "title: Escaped\n"))
        with self.assertRaisesRegex(SystemExit, r"base\.yaml.*leaves.*first"):
            pdfmd.find_metadata(self.doc.parent, None, document=self.doc)

    def test_package_helper_falls_back_to_the_shelves(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\npackage: fixture\n", encoding="utf-8")
        helper = write(self.first / "fixture-pdfmd.yaml", "latex-keys: {name: ShelfMacro}\n")
        self.assertEqual(pdfmd.package_helper(self.doc.parent, "fixture", document=self.doc),
                         ({"latex-keys": {"name": "ShelfMacro"}}, helper))

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_a_bibliography_link_in_a_report_cannot_leave_its_folder(self):
        from pdfmd_bibliography.sources import locate

        report_bib = self.doc.parent / "references.bib"
        report_bib.symlink_to(write(self.first / report_bib.name))
        with self.assertRaisesRegex(SystemExit, r"references\.bib.*leaves.*report"):
            locate(report_bib.name, [self.doc.parent], self.doc)

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed")
    def test_pandoc_uses_report_then_kit_then_listed_shelves(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "metadata: {bibliography: references.bib, csl: lab-style}\n", encoding="utf-8")
        self.doc.write_text("Body [@key].\n\n![Mark](mark.svg)\n", encoding="utf-8")
        style = ('<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0">'
                 '<info><title>Lab</title><id>https://example.org/lab</id></info>'
                 '<citation><layout><text variable="title" prefix="{label} "/></layout></citation></style>')
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><title>{label}</title></svg>'
        for folder, label in ((self.doc.parent, "Report"), (self.kit, "Kit"),
                              (self.first, "First"), (self.second, "Second")):
            write(folder / "references.bib", f"@book{{key, title={{{label} title}}, author={{Someone}}, year=2000}}")
            write(folder / "lab-style.csl", style.format(label=label))
            write(folder / "mark.svg", svg.format(label=label))
        for folder, label in ((self.doc.parent, "Report"), (self.kit, "Kit"),
                              (self.first, "First"), (self.second, "Second")):
            with self.subTest(label=label):
                result = self.run_pdfmd("--to", "html", "--standalone", "--embed-resources",
                                        "--no-auto", "svg", "-o", "out.html")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                html = (self.doc.parent / "out.html").read_text(encoding="utf-8")
                self.assertIn(f"{label} {label} title", html)
                image = re.search(r"data:image/svg\+xml;base64,([^\s\"]+)", html)
                self.assertIsNotNone(image)
                self.assertIn(f"<title>{label}</title>".encode(), base64.b64decode(image[1]))
                for name in ("references.bib", "lab-style.csl", "mark.svg"):
                    (folder / name).unlink()

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed")
    def test_missing_bibliography_keeps_pandocs_error(self):
        self.doc.write_text("---\nbibliography: absent.bib\n---\nBody [@key].\n", encoding="utf-8")
        before = self.run_pdfmd("--kit", "none", "--to", "html", "-o", "out.html")
        after = self.run_pdfmd("--to", "html", "-o", "out.html")
        self.assertNotEqual(before.returncode, 0)
        self.assertEqual(after.returncode, before.returncode)
        def errors(result):
            return [line for line in (result.stdout + result.stderr).splitlines() if "absent.bib" in line]
        self.assertTrue(errors(before), before.stderr)
        self.assertEqual(errors(after), errors(before))
