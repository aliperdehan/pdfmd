"""Lookup and portability of format-2 template resources."""
from __future__ import annotations

import ast
import base64
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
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

    def doctor_json(self, *args):
        command = ["pdfmd", str(self.doc), "--doctor", "--json", "-e", "inkmd", "--kit", "sample", *args]
        with mock.patch.object(sys, "argv", command), mock.patch.object(pdfmd, "NO_AUTO_CLI", None), \
                contextlib.redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as exit_status:
            pdfmd.main()
        self.assertEqual(exit_status.exception.code, 0, exit_status.exception.code)
        return {check["id"]: check for check in json.loads(output.getvalue())["checks"]}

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
        later = write(self.root / "later" / ".kit", "kit-format: 2\n")
        result = self.run_pdfmd("--kits", str(self.manifest), str(later))
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stderr, r"fixture-pdfmd\.yaml.*leaves.*sample.*refused")
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("\nlater\n", result.stdout)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_folded_package_helper_in_a_shelved_kit_is_checked_before_reading(self):
        named = self.manifest.rename(self.kit / "sample.kit")
        named.write_text("kit-format: 2\nresources: [first, second]\npackage: fixture\n", encoding="utf-8")
        self.manifest.symlink_to(write(self.root / "outside.kit", "package: fixture\nlatex-keys: {name: Escaped}\n"))
        with self.assertRaisesRegex(SystemExit, r"\.kit.*leaves.*sample.*refused"):
            pdfmd.read_package_helper(self.kit, "fixture", checked=True)
        write(self.kit / "fixture-pdfmd.yaml", "latex-keys: {name: Local}\n")
        result = self.run_pdfmd("--kits", str(named))
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stderr, r"\.kit.*leaves.*sample.*refused")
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
        self.assertEqual(manifest["resource_data"], {"refs.bib": True, "lab-style.csl": True})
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
        self.assertEqual(manifest["resource_data"], {"refs.bib": True, "command.bib": True, "other.csl": True})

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

    def test_doctor_reports_one_note_per_name_hidden_by_the_report(self):
        local = write(self.doc.parent / "refs.bib")
        first = write(self.first / local.name)
        second = write(self.second / local.name)
        write(self.second / "kit-only.bib")
        if can_symlink():
            outside = write(self.doc.parent / "outside.bib")
            (self.first / outside.name).symlink_to(outside)
        flags = ("--doctor", "-e", "inkmd", "--path-style", "full")
        done = self.run_pdfmd(*flags)
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        notes = [line for line in done.stdout.splitlines() if line.startswith("NOTE  kit-resource-hidden:")]
        self.assertEqual(len(notes), 1, done.stdout)
        for path in (local, first, second):
            self.assertIn(str(path), notes[0])
        self.assertNotIn("kit-only.bib", notes[0])
        self.assertIn("the report's own file", notes[0])
        self.assertIn("Remove or rename the report file to use the kit resource.", notes[0])
        self.assertIn("--mute kit-resource-hidden", notes[0])

        structured = self.run_pdfmd(*flags, "--json")
        self.assertEqual(structured.returncode, 0, structured.stderr)
        self.assertIn({"id": "kit-resource-hidden:refs.bib", "status": "info",
                       "message": notes[0].removeprefix("NOTE  kit-resource-hidden: ")},
                      json.loads(structured.stdout)["checks"])
        for extra in ((), ("--json",)):
            muted = self.run_pdfmd(*flags, *extra, "--mute", "kit-resource-hidden")
            self.assertEqual(muted.returncode, 0, muted.stderr)
            self.assertNotIn("kit-resource-hidden", muted.stdout)

    def test_doctor_names_every_report_file_hiding_the_kit(self):
        first = write(self.doc.parent / "refs.bib")
        second = write(self.doc.parent / "metadata" / first.name)
        shelf = write(self.first / first.name)
        done = self.run_pdfmd("--doctor", "-e", "inkmd", "--path-style", "full")
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        note, = [line for line in done.stdout.splitlines() if line.startswith("NOTE  kit-resource-hidden:")]
        for path in (first, second, shelf):
            self.assertIn(str(path), note)
        self.assertIn("Remove or rename all report files", note)

    def test_doctor_reports_package_and_filter_shadows_with_known_versions(self):
        self.manifest.write_text(
            "kit-format: 2\npackage: sample\nresources: [first, second]\nlua: filter.lua\n",
            encoding="utf-8")
        local_style = write(self.doc.parent / "sample.sty",
                            "\\ProvidesPackage{sample}[2026/12/01 v1.2.0 Local]\n")
        bundled_style = write(self.kit / "sample.sty",
                              "\\ProvidesPackage{sample}[2026/12/02 v1.3.0 Bundled]\n")
        installed_style = write(self.root / "texmf" / "sample.sty",
                                "\\ProvidesPackage{sample}\n  [2026/12/03 v1.10.0 Installed]\n")
        local_filter = write(self.doc.parent / "filter.lua", "-- local fixture\n")
        kit_filter = write(self.first / "filter.lua", "-- kit fixture\n")
        write(self.doc.parent / "unrelated.sty")
        with mock.patch.object(pdfmd, "kpsewhich_locate", return_value={installed_style.name: installed_style}):
            found = self.doctor_json("--path-style", "full")
            muted = self.doctor_json("--mute", "kit-resource-hidden")
        self.assertEqual({key for key in found if key.startswith("kit-resource-hidden:")},
                         {"kit-resource-hidden:sample.sty", "kit-resource-hidden:filter.lua"})
        package = found["kit-resource-hidden:sample.sty"]["message"]
        for path in (local_style, bundled_style, installed_style):
            self.assertIn(str(path), package)
        for stamp in ("2026/12/01 v1.2.0", "2026/12/02 v1.3.0", "2026/12/03 v1.10.0"):
            self.assertIn(stamp, package)
        for path in (local_filter, kit_filter):
            self.assertIn(str(path), found["kit-resource-hidden:filter.lua"]["message"])
        self.assertFalse(any(key.startswith("kit-resource-hidden:") for key in muted))

    def test_kpsewhich_passes_dash_prefixed_resources_as_operands(self):
        installed = write(self.root / "texmf" / "-dash.sty")
        with mock.patch.object(pdfmd, "which", return_value=sys.executable), \
                mock.patch.object(pdfmd, "run_probe",
                                  return_value=subprocess.CompletedProcess([], 0, stdout=f"{installed}\n")) as probe:
            found = pdfmd.kpsewhich_locate(["-dash.sty", "normal.sty"])
        self.assertEqual(found, {"-dash.sty": installed})
        probe.assert_called_once_with([sys.executable, "--", "-dash.sty", "normal.sty"], cwd=None)

    def test_dependency_cap_uses_the_ordinary_tex_search_and_can_be_raised(self):
        self.manifest.write_text("kit-format: 2\ndependencies: [fakepkg]\n", encoding="utf-8")
        style = write(self.kit / "fakepkg.sty", "% padding\n" * 20 +
                      "\\ProvidesPackage{fakepkg}[2026/12/01 v1.0 bundled]\n")
        with mock.patch.object(pdfmd, "READ_CAP_CLI", {"kit-style-max-bytes": 32}), \
                mock.patch.object(pdfmd, "NO_AUTO_CLI", ["kpsewhich"]), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            folder = pdfmd.dependency_search_folder(self.doc)
        self.assertIsNone(folder)
        self.assertIn("kit-style-max-bytes (32, set by the command line)", errors.getvalue())
        pdfmd.set_kit_cli(["sample"], None)
        with mock.patch.object(pdfmd, "READ_CAP_CLI", {"kit-style-max-bytes": style.stat().st_size}), \
                mock.patch.object(pdfmd, "NO_AUTO_CLI", ["kpsewhich"]):
            folder = pdfmd.dependency_search_folder(self.doc)
        self.assertIsNotNone(folder)
        self.assertEqual((folder / style.name).read_bytes(), style.read_bytes())

    def test_unstaged_kit_dependency_remains_on_both_tex_search_paths(self):
        from pdfmd_config.limits import ReadBudget

        self.manifest.write_text("kit-format: 2\nresources: [first, second]\ndependencies: [fakepkg]\n",
                                 encoding="utf-8")
        style = write(self.first / "fakepkg.sty", "% kit-only dependency\n")
        read = ReadBudget.read

        def read_with_staging_error(budget, path, **kwargs):
            if path == style and kwargs.get("refusal_detail", "").startswith("Keeping"):
                raise PermissionError("injected staging read failure")
            return read(budget, path, **kwargs)

        for cap, override, notice in (
            (1, read, "kit-style-max-bytes (1, set by the command line)"),
            (style.stat().st_size, read_with_staging_error, "kit-dependency-unreadable"),
        ):
            with self.subTest(cap=cap), contextlib.redirect_stderr(io.StringIO()) as errors, \
                    mock.patch.object(pdfmd, "READ_CAP_CLI", {"kit-style-max-bytes": cap}), \
                    mock.patch.object(pdfmd, "NO_AUTO_CLI", ["kpsewhich"]), \
                    mock.patch.object(ReadBudget, "read", override):
                pdfmd.set_kit_cli(["sample"], None)
                env = pdfmd.tex_search_env(self.doc.parent, self.doc.parent, self.doc)
                self.assertIsNone(pdfmd.dependency_search_folder(self.doc))
                self.assertIn(notice, errors.getvalue())
                for variable in ("TEXINPUTS", "PDFMD_TECTONIC_SEARCH"):
                    with self.subTest(variable=variable):
                        self.assertIn(str(style.parent), env[variable].split(os.pathsep))

    def test_shadow_scan_caps_style_version_reads(self):
        local = write(self.doc.parent / "sample.sty", "% padding\n" * 20 +
                      "\\ProvidesPackage{sample}[2026/12/01 v1.2.0 Local]\n")
        write(self.first / "sample.sty", "\\ProvidesPackage{sample}[2026/12/02 v1.3.0 Bundled]\n")
        with mock.patch.object(pdfmd, "kpsewhich_locate", return_value={}), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            checks = self.doctor_json("--read-cap", "kit-style-max-bytes=64")
        note = checks["kit-resource-hidden:sample.sty"]["message"]
        self.assertIn(local.name, note)
        self.assertIn("v1.3.0", note)
        self.assertNotIn("v1.2.0", note)
        self.assertIn("kit-style-max-bytes (64, set by the command line)", errors.getvalue())

    def test_dependency_winner_removed_before_staging_keeps_the_tex_search(self):
        from pdfmd_config.limits import read_budget
        from pdfmd_kits.dependencies import choices, search_folder

        self.manifest.write_text("kit-format: 2\ndependencies: [fakepkg]\n", encoding="utf-8")
        style = write(self.kit / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/01 v1.0 bundled]\n")
        kits = pdfmd.active_kits(self.doc, [], ["kpsewhich"])
        budget = read_budget("kit-style", self.doc)
        selected = choices(kits, (self.doc.parent,), ["kpsewhich"], budget)
        self.assertEqual(selected["fakepkg.sty"].winner.path, style)
        style.unlink()
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertIsNone(search_folder(self.doc, selected, budget))
        self.assertIn("kit-dependency-unreadable", errors.getvalue())
        self.assertIn("continuing with the existing TeX search", errors.getvalue())

    def test_dependency_selection_reaches_tex_and_honours_mode_pins(self):
        bundled = write(self.kit / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/02 v0.6.5 bundled]\n")
        installed = write(self.root / "texmf" / "fakepkg.sty",
                          "\\ProvidesPackage{fakepkg}[2026/12/02 v0.6.5 installed]\n")
        newer = write(self.second / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/02 v0.10.0 newer]\n")
        named = write(self.root / "named" / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/03 v0.1.0 named]\n")
        write(self.first / "fakepkg.sty", "% no version declaration\n")
        self.manifest.write_text(
            "kit-format: 2\nresources: [first, second]\ndependencies: [fakepkg]\nfakepkg: 0.6.5\n"
            "modes:\n  newer: {fakepkg: 0.10.0}\n  absent: {fakepkg: 9.9.9}\n", encoding="utf-8")

        def lookup(names, cwd=None, **kwargs):
            if "fakepkg.sty" not in names:
                return {}
            if kwargs.get("env", {}).get("TEXINPUTS") == "":
                return {"fakepkg.sty": installed}
            return {"fakepkg.sty": named}

        with mock.patch.object(pdfmd, "kpsewhich_locate", side_effect=lookup), \
                mock.patch.dict(os.environ, {"TEXINPUTS": str(named.parent)}):
            for mode, expected in (("", installed), (":newer", newer), (":absent", named)):
                with self.subTest(mode=mode), contextlib.redirect_stderr(io.StringIO()) as errors:
                    pdfmd.set_kit_cli(["sample" + mode], None)
                    env = pdfmd.tex_search_env(self.doc.parent, self.doc.parent, self.doc)
                    repeated = pdfmd.tex_search_env(self.doc.parent, self.doc.parent, self.doc)
                    first = Path(env["TEXINPUTS"].split(os.pathsep)[0])
                    self.assertEqual((first / bundled.name).read_bytes(), expected.read_bytes())
                    self.assertEqual(env["TEXINPUTS"], repeated["TEXINPUTS"])
                    self.assertEqual(Path(env["PDFMD_TECTONIC_SEARCH"].split(os.pathsep)[0]), first)
                    self.assertEqual(errors.getvalue().count("kit-dependency-pin-missing"), int(mode == ":absent"))

            self.manifest.write_text("kit-format: 2\nresources: [first, second]\ndependencies: [fakepkg]\n",
                                     encoding="utf-8")
            pdfmd.set_kit_cli(["sample"], None)
            env = pdfmd.tex_search_env(self.doc.parent, self.doc.parent, self.doc)
            selected = Path(env["TEXINPUTS"].split(os.pathsep)[0]) / bundled.name
            self.assertEqual(selected.read_bytes(), named.read_bytes())
            # With no newer path, compare the numeric components on the shared date.
            named.rename(named.with_suffix(".saved"))
            pdfmd.set_kit_cli(["sample"], None)
            env = pdfmd.tex_search_env(self.doc.parent, self.doc.parent, self.doc)
            selected = Path(env["TEXINPUTS"].split(os.pathsep)[0]) / bundled.name
            self.assertEqual(selected.read_bytes(), newer.read_bytes())

    def test_only_declared_package_names_can_be_pins(self):
        from pdfmd_kits import KitError, load_kit

        self.manifest.write_text("kit-format: 2\ndependencies: [fakepkg]\nfakepkg: 0.6.5\nunknown: 1\n"
                                 "modes: {demo: {fakepkg: 0.10.0, stray: 2}}\n", encoding="utf-8")
        kit = load_kit(self.manifest)
        self.assertEqual(kit.dependencies, ("fakepkg",))
        self.assertEqual(kit.dependency_pins, {"fakepkg": "0.6.5"})
        self.assertEqual(kit.modes["demo"].dependency_pins, {"fakepkg": "0.10.0"})
        self.assertEqual(len(kit.warnings), 2, kit.warnings)
        for name in ("name", "kind", "modes", "resources", "options"):
            with self.subTest(name=name):
                self.manifest.write_text(f"kit-format: 2\ndependencies: [{name}]\n", encoding="utf-8")
                with self.assertRaisesRegex(KitError, rf"{name}.*kit key"):
                    load_kit(self.manifest)

    def test_stacked_kits_compare_carried_copies_and_keep_the_first_pin(self):
        self.manifest.write_text("kit-format: 1\ndependencies: [fakepkg]\nfakepkg: v2.1\n", encoding="utf-8")
        write(self.kit / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/04 v1.0 first]\n")
        other = self.kit.with_name("other")
        write(other / ".kit", "kit-format: 2\ndependencies: [fakepkg]\nfakepkg: 3.0\ncarry: [assets/]\n")
        matching = write(other / "assets" / "sub" / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/03 v2.1 carried]\n")
        write(other / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/04 v3.0 other]\n")
        with mock.patch.object(pdfmd, "NO_AUTO_CLI", ["kpsewhich"]), \
                mock.patch.object(pdfmd, "kpsewhich_locate") as lookup:
            pdfmd.set_kit_cli(["sample", "other"], None)
            env = pdfmd.tex_search_env(self.doc.parent, self.doc.parent, self.doc)
            lookup.assert_not_called()
        selected = Path(env["TEXINPUTS"].split(os.pathsep)[0]) / "fakepkg.sty"
        self.assertEqual(selected.read_bytes(), matching.read_bytes())

    def test_dependency_shadow_note_follows_the_selected_copy(self):
        self.manifest.write_text("kit-format: 2\ndependencies: [fakepkg]\n", encoding="utf-8")
        bundled = write(self.kit / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/01 v1.0 bundled]\n")
        local = write(self.doc.parent / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/02 v1.1 local]\n")
        installed = write(self.root / "texmf" / "fakepkg.sty", "\\ProvidesPackage{fakepkg}[2026/12/02 v1.1 installed]\n")
        with mock.patch.dict(os.environ, {"TEXINPUTS": ""}), \
                mock.patch.object(pdfmd, "kpsewhich_locate", return_value={"fakepkg.sty": installed}):
            key = "kit-resource-hidden:fakepkg.sty"
            self.assertNotIn(key, self.doctor_json())
            local.write_text("\\ProvidesPackage{fakepkg}[2026/12/03 v1.2 local]\n", encoding="utf-8")
            message = self.doctor_json("--path-style", "full")[key]["message"]
            for path in (local, bundled, installed):
                self.assertIn(str(path), message)
            self.assertNotIn(key, self.doctor_json("--mute", "kit-resource-hidden"))

    def test_kit_listing_shows_dependency_pins(self):
        self.manifest.write_text("kit-format: 2\ndependencies: [fakepkg]\nfakepkg: 0.6.5\n"
                                 "modes: {demo: {fakepkg: 0.10.0}}\n", encoding="utf-8")
        result = self.run_pdfmd("--kits", str(self.manifest))
        self.assertEqual(result.returncode, 0, result.stderr)
        for line in ("dependencies fakepkg", "pins fakepkg: 0.6.5", "mode demo pins: fakepkg: 0.10.0"):
            self.assertIn(line, " ".join(result.stdout.split()))

    def test_dependency_resolver_contains_no_consumer_specific_names(self):
        for relative in ("pdfmd_kits/dependencies.py", "pdfmd_kits/kitfile.py", "pdfmd_kits/versions.py", "pdfmd_kits/locate.py",
                         "pdfmd_kitset/__init__.py"):
            text = (ROOT / "lib" / relative).read_text(encoding="utf-8")
            docstring = ast.parse(text).body[0]
            source = "\n".join(text.splitlines()[docstring.end_lineno:])
            self.assertNotRegex(source.casefold(), r"irspec|nulabreport", relative)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_shadow_note_distinguishes_a_report_alias_from_its_target(self):
        target = write(self.doc.parent / "metadata" / "refs.bib")
        alias = self.doc.parent / target.name
        alias.symlink_to(target.relative_to(alias.parent))
        shelf = write(self.first / target.name)
        flags = ("--doctor", "-e", "inkmd", "--path-style", "full")
        done = self.run_pdfmd(*flags)
        self.assertEqual(done.returncode, 0, done.stderr)
        note, = [line for line in done.stdout.splitlines() if line.startswith("NOTE  kit-resource-hidden:")]
        for path in (alias, target, shelf):
            self.assertIn(str(path), note)
        self.assertIn(f"Remove or rename {target} to use the kit resource.", note)
        target.rename(target.with_suffix(".saved"))
        done = self.run_pdfmd(*flags)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("kit-resource-hidden:", done.stdout)

    def test_shadow_note_survives_a_failed_check_of_a_later_report_file(self):
        from pdfmd_kitset import resource_shadow_notes

        write(self.doc.parent / "refs.bib")
        failing = write(self.doc.parent / "metadata" / "refs.bib")
        write(self.first / "refs.bib")
        original_is_file = Path.is_file

        def is_file(path):
            if path == failing:
                raise PermissionError("fixture denies checking this report file")
            return original_is_file(path)

        pdfmd.find_metadata(self.doc.parent, None, document=self.doc)
        with mock.patch.object(Path, "is_file", is_file):
            notes = list(resource_shadow_notes(self.doc, [], None))
        self.assertIn("kit-resource-hidden", [code for code, _, _ in notes])
        self.assertTrue(any(code == "kit-resource-scan" and pdfmd.display_path(failing) in message
                            for code, _, message in notes), notes)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_build_reports_local_resource_precedence_only_in_verbose_and_the_record(self):
        # Windows CI puts temporary files beneath the user profile.
        home = mock.patch.dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root))
        home.start()
        self.addCleanup(home.stop)
        self.doc.write_text("---\nbibliography: refs.bib\n---\nBody [@key].\n", encoding="utf-8")
        local = write(self.doc.parent / "refs.bib", "@book{key, title={Report title}, author={Local}, year=2026}\n")
        hidden = write(self.first / local.name, "@book{key, title={Kit title}, author={Shelf}, year=2020}\n")
        flags = ("--to", "html", "-o", "out.html", "--build-log", "on", "--path-style", "full")
        normal = self.run_pdfmd(*flags)
        self.assertEqual(normal.returncode, 0, normal.stderr + normal.stdout)
        self.assertNotIn("kit-resource-hidden", normal.stdout + normal.stderr)
        html = (self.doc.parent / "out.html").read_text(encoding="utf-8")
        self.assertIn("report title", html.casefold())
        self.assertNotIn("kit title", html.casefold())
        record = self.run_pdfmd("--last-build")
        self.assertEqual(record.returncode, 0, record.stderr + record.stdout)

        loud = self.run_pdfmd(*flags, "--verbose")
        self.assertEqual(loud.returncode, 0, loud.stderr + loud.stdout)
        prefix = "NOTE  kit-resource-hidden:"
        notes = [line for line in loud.stdout.splitlines() if line.startswith(prefix)]
        self.assertEqual(len(notes), 1, loud.stdout)
        recorded_notes = [line for line in record.stdout.splitlines() if line.startswith(prefix)]
        self.assertEqual(recorded_notes, [notes[0].replace(str(self.root), "~")])
        self.assertIn("Remove or rename the report file to use the kit resource.", notes[0])
        self.assertIn("--mute kit-resource-hidden", notes[0])
        for path in (local, hidden):
            self.assertIn(str(path), notes[0])

        muted = self.run_pdfmd(*flags, "--verbose", "--mute", "kit-resource-hidden")
        self.assertEqual(muted.returncode, 0, muted.stderr + muted.stdout)
        self.assertNotIn(prefix, muted.stdout + muted.stderr)

    def test_shadow_scan_names_unreadable_shelves_and_failed_candidates(self):
        from pdfmd_kitset import resource_shadow_notes

        failing = write(self.second / "bad.bib")
        original_iterdir, original_is_file = Path.iterdir, Path.is_file

        def iterdir(path):
            if path == self.first:
                raise PermissionError("fixture denies reading this shelf")
            return original_iterdir(path)

        def is_file(path):
            if path == failing:
                raise PermissionError("fixture denies checking this file")
            return original_is_file(path)

        pdfmd.find_metadata(self.doc.parent, None, document=self.doc)
        with mock.patch.object(Path, "iterdir", iterdir), mock.patch.object(Path, "is_file", is_file):
            messages = "\n".join(note[-1] for note in resource_shadow_notes(self.doc, [], None))
        self.assertIn("restore read and search access", messages)
        self.assertIn("bad.bib", messages)
        self.assertIn("keep the resource inside its search folder", messages)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_a_later_kit_copy_is_named_without_changing_the_selected_bibliography(self):
        self.doc.write_text("---\nbibliography: refs.bib\n---\nBody [@key].\n", encoding="utf-8")
        earlier = write(self.first / "refs.bib", "@book{key, title={Earlier title}, year=2020}\n")
        later = write(self.second / "refs.bib", "@book{key, title={Later title}, year=2021}\n")
        done = self.run_pdfmd("-t", "html", "-o", "out.html", "--verbose", "--path-style", "full")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        html = (self.doc.parent / "out.html").read_text(encoding="utf-8").casefold()
        self.assertIn("earlier title", html)
        self.assertNotIn("later title", html)
        note = next((line for line in done.stdout.splitlines() if "kit-resource-shadowed:" in line), "")
        for value in (str(earlier), str(later), "change the kit selection or resources order"):
            self.assertIn(value, note)

    def test_doctor_honours_kpsewhich_opt_out_and_still_finds_a_local_helper(self):
        self.doc.write_text("---\nheader-includes: ['\\usepackage{fixture}']\n---\nBody\n", encoding="utf-8")
        write(self.doc.parent / "fixture.sty", "% Only located by this test\n")
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\npackage: fixture\n", encoding="utf-8")
        helper = write(self.first / "fixture-pdfmd.yaml", "latex-keys: {name: ShelfMacro}\n")
        with mock.patch.object(pdfmd, "kpsewhich_locate", return_value={}) as probe:
            checks = self.doctor_json("--no-auto", "kpsewhich")
        probe.assert_not_called()
        self.assertIn(str(helper.parent.name), checks[f"resource:package helper:{helper.name}"]["message"])

    def test_kpsewhich_opt_out_also_skips_the_installed_helper_probe(self):
        self.doc.write_text("---\nheader-includes: ['\\usepackage{fixture}']\n---\nBody\n", encoding="utf-8")
        write(self.doc.parent / "fixture.sty", "% Only located by this test\n")
        with mock.patch.object(pdfmd, "kpsewhich_locate", return_value={}) as locate, \
                mock.patch.object(pdfmd, "installed_package_folder", return_value=None) as installed:
            self.doctor_json("--no-auto", "kpsewhich")
            locate.assert_not_called()
            installed.assert_not_called()
            self.doctor_json()
            locate.assert_any_call(["fixture.sty"])
            installed.assert_any_call("fixture")

    def test_doctor_adds_no_probes_or_cache_writes_for_a_kit_without_shelves(self):
        kit = self.root / "installed"
        write(kit / ".kit", "kit-format: 2\nname: sample\nlatex: ['% inert header']\n")
        self.manifest.unlink()
        with mock.patch.object(pdfmd, "installed_package_folder", return_value=kit) as probe, \
                mock.patch("pdfmd_kits.Cache.put") as write_kit, mock.patch.object(pdfmd, "kit_cache_tex") as write_tex:
            checks = self.doctor_json("--no-auto", "metadata")
            self.assertFalse(any(key.startswith("resource:") for key in checks))
            self.assertEqual((probe.call_count, write_kit.call_count, write_tex.call_count), (0, 0, 0))
            self.doctor_json()
            self.assertEqual((probe.call_count, write_kit.call_count, write_tex.call_count), (1, 1, 0))

    def test_doctor_scans_inline_latex_without_caching_a_preamble(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "latex: ['\\input{snippet}']\n", encoding="utf-8")
        write(self.first / "snippet.tex", "% Only scanned as text\n")
        with mock.patch.object(pdfmd, "kit_cache_tex", wraps=pdfmd.kit_cache_tex) as write_tex:
            checks = self.doctor_json("--no-auto", "kpsewhich")
        self.assertIn("first", checks["resource:file:snippet.tex"]["message"])
        write_tex.assert_not_called()

    def test_doctor_does_not_discover_disabled_preambles_with_a_shelved_kit(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "latex: ['\\input{snippet}']\n", encoding="utf-8")
        write(self.first / "snippet.tex", "% Only scanned as text\n")
        preamble = write(self.doc.parent / "preamble.tex", "% Discoverable preamble\n")
        with mock.patch.object(pdfmd, "is_latex_preamble", wraps=pdfmd.is_latex_preamble) as read:
            self.doctor_json("--no-auto", "kpsewhich")
        read.assert_any_call(preamble)

        folder = self.doc.parent / ".pdfmd" / "config.yaml"
        config = self.root / "config.yaml"
        self.addCleanup(pdfmd.folder_walk.cache_clear)
        self.addCleanup(pdfmd.load_config.cache_clear)
        setting = "auto: {preamble: off}"
        for layer in ("CLI", "document", "folder", "config"):
            with self.subTest(layer=layer):
                write(self.doc, f"---\npdfmd-options: {{{setting}}}\n---\nBody\n" if layer == "document" else "Body\n")
                write(folder, f"options: {{{setting}}}\n" if layer == "folder" else "{}\n")
                write(config, f"options: {{{setting}}}\n" if layer == "config" else "{}\n")
                pdfmd.folder_walk.cache_clear()
                pdfmd.load_config.cache_clear()
                kinds = ["kpsewhich", "preamble"] if layer == "CLI" else ["kpsewhich"]
                with mock.patch.dict(os.environ, {"PDFMD_CONFIG": str(config)}), \
                        mock.patch.object(pdfmd, "find_preambles", wraps=pdfmd.find_preambles) as discover, \
                        mock.patch.object(pdfmd, "is_latex_preamble", wraps=pdfmd.is_latex_preamble) as read:
                    checks = self.doctor_json("--no-auto", *kinds)
                discover.assert_not_called()
                read.assert_not_called()
                self.assertIn("resource:file:snippet.tex", checks)

    @unittest.skipUnless(shutil.which("pandoc"), "needs pandoc")
    def test_latex_export_does_not_discover_disabled_preambles_with_a_shelved_kit(self):
        self.manifest.write_text("kit-format: 2\nresources: [first, second]\n"
                                 "latex: ['% kit header']\n", encoding="utf-8")
        write(self.doc.parent / "preamble.tex", "% Discoverable preamble\n")
        target = self.root / "result.tex"
        command = ["pdfmd", str(self.doc), "--kit", "sample", "--to", "latex", "-o", str(target),
                   "--no-backup", "--no-stamp", "--no-auto", "preamble", "kpsewhich"]
        with mock.patch.object(sys, "argv", command), mock.patch.object(pdfmd, "NO_AUTO_CLI", None), \
                mock.patch.object(pdfmd, "is_latex_preamble", wraps=pdfmd.is_latex_preamble) as read, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            pdfmd.main()
        read.assert_not_called()
        self.assertIn("% kit header", target.read_text(encoding="utf-8"))

    def test_doctor_reports_malformed_auto_and_finishes_its_json(self):
        for value in ("invalid", "{kpsewhich: invalid}"):
            with self.subTest(value=value):
                self.doc.write_text(f"---\npdfmd-options: {{auto: {value}}}\n---\nBody\n", encoding="utf-8")
                result = self.run_pdfmd("--doctor", "--json", "-e", "inkmd")
                self.assertEqual(result.returncode, 0, result.stderr)
                checks = {check["id"]: check for check in json.loads(result.stdout)["checks"]}
                self.assertEqual(checks["document-metadata"]["status"], "warn")
                self.assertIn("pdfmd-options.auto", checks["document-metadata"]["message"])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_doctor_reports_resource_refusals_from_metadata_and_from_the_scan(self):
        (self.first / "base.yaml").symlink_to(write(self.root / "base.yaml", "title: Outside\n"))
        (self.first / "paper.csl").symlink_to(write(self.root / "paper.csl"))
        for manifest, expected_id, expected_name in (
                ("defaults: base.yaml\n", "document-metadata", "base.yaml"),
                ("metadata: {csl: paper.csl}\n", "document-resources", "paper.csl")):
            with self.subTest(name=expected_name):
                self.manifest.write_text("kit-format: 2\nresources: [first, second]\n" + manifest, encoding="utf-8")
                result = self.run_pdfmd("--doctor", "--json", "-e", "inkmd")
                self.assertEqual(result.returncode, 0, result.stderr)
                checks = {check["id"]: check for check in json.loads(result.stdout)["checks"]}
                self.assertEqual(checks[expected_id]["status"], "warn")
                self.assertIn(f"{expected_name}: resource leaves", checks[expected_id]["message"])

    def test_doctor_reports_missing_named_files_and_finishes_its_json(self):
        for kind, setting, expected_id in (
                ("metadata", "yaml: missing.yaml", "document-metadata"),
                ("preamble", "preamble: missing.tex", "document-resources"),
                ("Lua", "lua-filter: missing.lua", "document-resources")):
            with self.subTest(kind=kind):
                self.doc.write_text(f"---\npdfmd-options: {{{setting}}}\n---\nBody\n", encoding="utf-8")
                result = self.run_pdfmd("--doctor", "--json", "-e", "inkmd")
                self.assertEqual(result.returncode, 0, result.stderr)
                checks = {check["id"]: check for check in json.loads(result.stdout)["checks"]}
                self.assertEqual(checks[expected_id]["status"], "warn")
                self.assertIn("missing.", checks[expected_id]["message"])
