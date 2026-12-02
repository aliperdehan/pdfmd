"""Lookup and portability of format-2 template resources."""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from importlib.util import find_spec
from unittest import mock

import isolation_support  # noqa: F401  (use the test run's scratch folders)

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
                              env={**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1",
                                   "TEXMFHOME": str(self.root / "texmf"), "TEXINPUTS": ""},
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
    def test_named_kit_listing_refuses_an_escaping_package_sidecar(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\npackage: fixture\n", encoding="utf-8")
        helper = self.kit / "fixture-pdfmd.yaml"
        helper.symlink_to(write(self.root / helper.name, "latex-keys: {name: Escaped}\n"))
        result = self.run_pdfmd("--kits", str(self.manifest))
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stderr, r"fixture-pdfmd\.yaml.*leaves.*sample.*refused")
        self.assertNotIn("Traceback", result.stderr)

    def test_resource_lookup_keeps_the_kit_search_opt_out(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\npackage: fixture\n", encoding="utf-8")
        helper = write(self.first / "fixture-pdfmd.yaml", "latex-keys: {name: ShelfMacro}\n")
        style = write(self.first / "sample.csl")
        lua = write(self.second / "doc.lua", "-- discovered without executing the filter\n")
        off = ["kpsewhich"]
        with mock.patch("pdfmd_kitset.kit_cache") as cache:
            self.assertEqual(pdfmd.csl_args([self.doc], [], ["--csl", style.name], off), ["--csl", str(style)])
            self.assertIn(str(self.first), pdfmd.resource_path_option(
                self.doc.parent, self.doc.parent, [], document=self.doc, no_auto=off)[1].split(os.pathsep))
            self.assertEqual(pdfmd.find_lua_filters(self.doc, [], off), [lua])
            self.assertEqual(pdfmd.package_helper(self.doc.parent, "fixture", off, self.doc)[1], helper)
            cache.assert_not_called()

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

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed")
    def test_restore_returns_only_the_used_shelf_files_beside_the_document(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "latex: ['\\input{chemicals}']\n", encoding="utf-8")
        chemicals = write(self.first / "chemicals.tex", "% Selected library fragment\n")
        write(self.second / "chemicals.tex", "% Shadowed library fragment\n")
        write(self.first / "unused.tex", "% Unused\n")
        for local in (False, True):
            with self.subTest(local=local):
                if local:
                    write(self.doc.parent / chemicals.name, "% Report library fragment\n")
                kept = self.run_pdfmd("--to", "md", "--keep-source", "-o", "kept.md")
                self.assertEqual(kept.returncode, 0, kept.stderr + kept.stdout)
                target = self.root / ("restored-local" if local else "restored")
                result = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--restore",
                                         "kept.md", "-o", str(target)], cwd=self.doc.parent,
                                        env={**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1"},
                                        capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertTrue((target / self.doc.name).is_file())
                if local:
                    self.assertFalse((target / chemicals.name).exists())
                else:
                    self.assertEqual((target / chemicals.name).read_bytes(), chemicals.read_bytes())
                self.assertFalse((target / "first").exists())
                self.assertFalse((target / "unused.tex").exists())

    @unittest.skipUnless(find_spec("pypdf"), "PDF attachments need pypdf")
    def test_pdf_source_stores_selected_metadata_citations_and_images_flat(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\ndefaults: style.yaml\n",
                                 encoding="utf-8")
        self.doc.write_text("Body [@test].\n\n![A mark][mark]\n\n[mark]: mark.svg\n", encoding="utf-8")
        write(self.doc.parent / "metadata" / "local.yaml", "title: Report\n")
        write(self.first / "style.yaml", "bibliography: refs.bib\ncsl: lab-style\n")
        write(self.first / "refs.bib", "@book{test, title={Kept}}\n@book{other, title={Pruned}}\n")
        write(self.first / "lab-style.csl", '<style xmlns="http://purl.org/net/xbiblio/csl"/>\n')
        image = write(self.second / "mark.svg", '<svg xmlns="http://www.w3.org/2000/svg"/>\n')
        metadata = pdfmd.find_metadata(self.doc.parent, None, document=self.doc)
        output = self.doc.parent / "out.pdf"
        writer = pdfmd.pypdf.PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(output)
        entries, _, manifest = pdfmd.source_attachments(self.doc, output, [], metadata, [], ["lua"])
        pdfmd.write_pdf_attachments(output, entries)
        self.assertIn("mark.svg", manifest["kits"][0]["carried"])
        self.assertEqual(set(manifest["resource_data"]), {"refs.bib", "lab-style.csl"})
        target = self.root / "restored-pdf"
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--restore",
                               str(output), "-o", str(target)], cwd=self.doc.parent,
                              env={**os.environ, "PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "1"},
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        for name in ("style.yaml", "refs.bib", "lab-style.csl", "mark.svg"):
            self.assertTrue((target / name).is_file(), name)
        self.assertEqual((target / image.name).read_bytes(), image.read_bytes())
        self.assertNotIn("Pruned", (target / "refs.bib").read_text(encoding="utf-8"))

        write(self.second / "command.bib", "@book{test, title={Command}}\n")
        write(self.second / "other.csl", '<style xmlns="http://purl.org/net/xbiblio/csl"/>\n')
        _, _, manifest = pdfmd.source_attachments(self.doc, output, [], metadata, [], ["lua"],
                                                   pandoc_options=("--bibliography", "command.bib", "--csl=other"))
        self.assertEqual(set(manifest["resource_data"]), {"refs.bib", "command.bib", "other.csl"})

    def test_doctor_shows_only_the_selected_resource_folders(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "defaults: style.yaml\nlua: markup.lua\n", encoding="utf-8")
        write(self.first / "style.yaml", "bibliography: refs.bib\ncsl: paper\n")
        write(self.first / "refs.bib")
        write(self.second / "refs.bib")
        write(self.second / "paper.csl")
        write(self.second / "markup.lua", "-- discovered without executing the filter\n")
        write(self.first / "unused.bib")
        plain = self.run_pdfmd("--doctor", "-e", "inkmd")
        self.assertEqual(plain.returncode, 0, plain.stderr + plain.stdout)
        self.assertRegex(plain.stdout, r"NOTE +bibliography refs\.bib .*resource folder .*first")
        structured = self.run_pdfmd("--doctor", "--json", "-e", "inkmd")
        self.assertEqual(structured.returncode, 0, structured.stderr)
        checks = {check["id"]: check["message"] for check in json.loads(structured.stdout)["checks"]}
        for kind, name, folder in (("bibliography", "refs.bib", "first"), ("metadata", "style.yaml", "first"),
                                   ("CSL", "paper.csl", "second"), ("Lua", "markup.lua", "second")):
            self.assertIn(folder, checks[f"resource:{kind}:{name}"])
        self.assertNotIn("resource:bibliography:unused.bib", checks)
