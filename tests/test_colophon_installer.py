"""Colophon's installer for Windows (gui/win/installer): what goes in, and that it offers itself without taking a file type over. The installer itself is built and tried
on Windows by .github/workflows/gui-win.yml."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
import sys
import unittest
from pathlib import Path

import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "lib")]
HERE = ROOT / "gui/win/installer"
SCRIPT = (HERE / "colophon.iss").read_text(encoding="utf-8")
BUILD = (HERE / "build.ps1").read_text(encoding="utf-8")


def section(name: str) -> str:
    return re.search(rf"^\[{name}\]\n(.*?)(?=^\[|\Z)", SCRIPT, re.MULTILINE | re.DOTALL)[1]


class Installer(unittest.TestCase):
    def test_every_part_has_a_checksum_or_microsofts_signature(self):
        parts = json.loads((HERE / "parts.json").read_text(encoding="utf-8"))
        self.assertEqual({name for name in parts if name != "about"}, {"python", "pypdf", "setuptools", "webview2"})
        for name in ("python", "pypdf", "setuptools"):
            self.assertRegex(parts[name]["sha256"], r"\A[0-9a-f]{64}\Z")
            self.assertIn(parts[name]["version"], parts[name]["url"])
        self.assertIn("Get-AuthenticodeSignature", BUILD)
        self.assertEqual(BUILD.count("Invoke-WebRequest"), 2, "a new download needs a checksum or a signature")
        calls = [line for line in BUILD.splitlines() if "-m pip " in line]
        self.assertEqual(len(calls), 4)
        for line in calls:
            with self.subTest(line.strip()):
                self.assertTrue("--require-hashes" in line or "--no-index" in line, "pip may fetch what nobody checked")
                self.assertTrue("pip wheel" not in line or "--no-build-isolation" in line, "pip fetches a build tool of its own")

    def test_the_programs_that_colophon_offers_are_not_inside(self):
        for name in ("pandoc", "typst", "tectonic"):
            self.assertNotIn(name + ".exe", (SCRIPT + BUILD).casefold())

    def test_the_page_and_the_registry_name_the_same_types(self):
        tasks = dict(re.findall(r'^Name: "([a-z\\]+)"; Description: "([^"]+)"', section("Tasks"), re.MULTILINE))
        rows = re.findall(r'^#expr Task = "([^"]+)", Ext = "([^"]+)", What = "[^"]+", Icon = "([^"]+)"\n#expr OpenWith$', section("Registry"), re.MULTILINE)
        self.assertEqual(2 * len(rows), section("Registry").count("#expr"))
        used = {task for task, _, _ in rows}
        self.assertEqual(used - set(tasks), set())
        self.assertEqual({task for task in tasks if "\\" in task} - used, set(), "a tick that does nothing")
        for task in used - {"pdf"}:
            with self.subTest(task):
                self.assertIn(task.split("\\")[0], tasks)
                ending = tasks[task].split()[0]
                self.assertIn(ending.lstrip("."), [ext for name, ext, _ in rows if name == task])
        endings = [ext for _, ext, _ in rows]
        self.assertEqual(len(endings), len(set(endings)))
        types = json.loads((ROOT / "gui/web/fileicons.json").read_text(encoding="utf-8"))["types"]
        for _, ext, icon in rows:
            self.assertIn(ext, types[icon]["endings"])
            self.assertEqual((ROOT / f"gui/win/Resources/filetypes/{icon}.ico").read_bytes()[:4], b"\0\0\1\0")
        known = {ending for kind in types.values() for ending in kind["endings"]}
        self.assertEqual(set(endings) - known, set(), "a type that Colophon has no sign for")
        self.assertEqual(known - set(endings), {"bak", "html5"}, "a type that is offered nowhere")

    def test_convert_is_a_separate_optional_per_user_verb(self):
        self.assertRegex(section("Tasks"), r'(?m)^Name: "convert"; Description: "Convert with Colophon".*Flags: unchecked')
        self.assertIn('#include "convert.ish"', section("Registry"))
        registry = (HERE / "convert.ish").read_text(encoding="utf-8")
        for ext in ("md", "markdown", "mdown", "mkd", "mkdn", "mdwn", "mdz", "doc", "docx", "docm", "odt", "ott", "rtf"):
            self.assertIn(f'#expr Ext = "{ext}", ConvertFile', registry)
        from pdfmd_routing.office import PANDOC_OFFICE_EXTENSIONS
        from pdfmd_routing.outside import MARKDOWN
        takes = {ending.lstrip(".") for ending in MARKDOWN | PANDOC_OFFICE_EXTENSIONS | {".mdz"}}        # what the server takes; the program has the list once more
        self.assertEqual(set(re.findall(r'Ext = "(\w+)", ConvertFile', registry)), takes)
        program = (HERE.parent / "Sources" / "App" / "CommandLineTarget.cs").read_text(encoding="utf-8")
        listed = program[program.index("Convertible = new("):program.index("};", program.index("Convertible = new("))]
        self.assertEqual(set(re.findall(r'"\.(\w+)"', listed)), takes)
        verb = registry.split("#sub ConvertFile")[1].split("#endsub")[0]
        self.assertIn(r"Software\Classes\SystemFileAssociations\.", verb)
        self.assertIn(r"\shell\Colophon.Convert", verb)
        self.assertIn('Tasks: convert; Flags: uninsdeletekey', verb)
        self.assertIn('Tasks: not convert; Flags: deletekey', verb)
        self.assertIn('""{app}\\colophon-win.exe"" --convert ""%1""', verb)
        self.assertIn('ValueName: "MultiSelectModel"; ValueData: "Document"', verb)

    def test_merge_task_only_routes_pdfs_to_the_dedicated_listener(self):
        task = next((line for line in section("Tasks").splitlines() if line.startswith('Name: "merge";')), "")
        self.assertIn("unchecked", task)
        entries = [line for line in section("Registry").splitlines() if "Colophon.Merge" in line]
        self.assertTrue(entries)
        for line in entries:
            self.assertIn(r"Software\Classes\SystemFileAssociations\.pdf\shell\Colophon.Merge", line)
            self.assertIn("HKCU", line)
        self.assertTrue(any(' --merge ""%1""' in line and 'Tasks: merge' in line for line in entries))
        self.assertTrue(any('uninsdeletekey' in line for line in entries))
        self.assertTrue(any('Tasks: not merge' in line and 'deletekey' in line for line in entries))

    def test_silent_uninstall_never_requests_extra_removal(self):
        code = section("Code")
        self.assertIn("if UninstallSilent then exit;", code)
        for choice in ("SettingsBox", "ProgramsBox"):
            self.assertIn(choice + ".Checked := False", code)
            self.assertIn("if " + choice + ".Checked then", code)
        self.assertIn('Source: "uninstall.py"', section("Files"))

    def test_uninstall_keeps_recovery_documents_and_modified_tools(self):
        import hashlib
        import runpy
        import pdfmd  # noqa: F401
        from pdfmd_install import extract_tree

        script = HERE / "uninstall.py"
        self.assertTrue(script.is_file(), "missing uninstall choices")
        clean = runpy.run_path(str(script))["clean"]
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            app, tools = home / "Colophon", home / "pdfmd/bin"
            app.mkdir()
            tools.mkdir(parents=True)
            for name in ("settings.json", "page-settings.json", "waiting-texts.json", "open-archives.json", "my.md"):
                (app / name).write_text("keep until selected")
            for name in ("typst.exe", "pandoc.exe", "other.exe"):
                (tools / name).write_bytes(b"program")
                (tools / ("." + name + ".pdfmd-program")).write_text(hashlib.sha256(b"program").hexdigest())
            (tools / "typst.exe").write_bytes(b"changed")
            archive = home / "test.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("bin/qpdf.exe", b"program")
                bundle.writestr("bin/extra.dll", b"library")
            extract_tree(archive, tools / "qpdf")
            (tools / "qpdf/bin/user.pdf").write_bytes(b"keep")
            clean(home, settings=False, programs=False)
            self.assertTrue((app / "settings.json").exists())
            self.assertTrue((tools / "pandoc.exe").exists())
            clean(home, settings=True, programs=False)
            self.assertEqual({p.name for p in app.iterdir()}, {"my.md", "open-archives.json", "waiting-texts.json"})
            self.assertTrue((tools / "pandoc.exe").exists())
            clean(home, settings=False, programs=True)
            self.assertEqual((tools / "typst.exe").read_bytes(), b"changed")
            self.assertTrue((tools / "other.exe").exists())
            self.assertFalse((tools / "pandoc.exe").exists())
            self.assertFalse((tools / "qpdf/bin/qpdf.exe").exists())
            self.assertEqual((tools / "qpdf/bin/user.pdf").read_bytes(), b"keep")

    def test_new_document_opens_after_explorer_names_the_copy(self):
        import pdfmd  # noqa: F401
        from pdfmd_mdz import workspace

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            template = folder / "Colophon.mdz"
            env = dict(os.environ, PYTHONPATH=str(ROOT), PATH="")
            self.assertIn("new_document.py", BUILD, "the build must generate the Explorer template")
            subprocess.run([sys.executable, str(HERE / "new_document.py"), str(template)], env=env, check=True)
            document = folder / "Заметки.mdz"
            shutil.copyfile(template, document)
            with zipfile.ZipFile(document) as archive:
                self.assertEqual(set(archive.namelist()), {"manifest.json", "untitled.md"})
                self.assertEqual(archive.read("untitled.md"), b"")
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest["entryPoint"], "untitled.md")
                self.assertNotIn("author", manifest)
                self.assertNotIn("title", manifest)
                self.assertEqual(archive.getinfo("untitled.md").date_time, (1980, 1, 1, 0, 0, 0))
            opened = workspace.open_archive(document, folder / "work")
            try:
                self.assertEqual((opened.protected, opened.why), (False, ""), "the person made it a moment ago")
                self.assertEqual(opened.archive.name, "Заметки.mdz")
                self.assertEqual((opened.folder / "untitled.md").read_bytes(), b"")
            finally:
                opened.unlock()

    def test_new_uses_a_template_only_for_our_association(self):
        self.assertIn(r"Software\Classes\.mdz\ShellNew", SCRIPT)
        self.assertIn(r"{app}\Colophon.mdz", SCRIPT)
        self.assertNotIn("NullFile", SCRIPT)
        self.assertNotIn("RegDeleteKeyIncludingSubkeys", SCRIPT)
        self.assertIn("RegDeleteKeyIfEmpty", SCRIPT)
        self.assertIn(r"RegKeyExists(HKCR, '.mdz\ShellNew')", SCRIPT)

    def test_it_takes_no_type_over(self):
        self.assertNotIn("UserChoice", SCRIPT)
        for line in section("Registry").splitlines():
            if r"Software\Classes\.{#Ext}" in line:
                self.assertIn(r".{#Ext}\OpenWithProgids", line)
        self.assertEqual(re.findall(r"RegWriteStringValue\((.*)\);", SCRIPT), [
            r"HKCU, 'Software\Classes\.mdz', '', 'Colophon.File.mdz'",
            r"HKCU, NewMdzKey, 'FileName', ExpandConstant('{app}\Colophon.mdz')",
        ])

    def test_it_is_for_one_person_and_asks_for_no_folder(self):
        setup = section("Setup")
        for line in ("PrivilegesRequired=lowest", "DisableDirPage=yes", "DisableFinishedPage=yes", r"DefaultDirName={autopf}\Colophon"):
            self.assertIn("\n" + line + "\n", setup)
        self.assertNotIn("HKLM;", SCRIPT)
        self.assertNotIn("postinstall", section("Run"))

    def test_it_sees_an_open_colophon(self):
        name = re.search(r"^AppMutex=(\w+)$", SCRIPT, re.MULTILINE)[1]
        self.assertIn(f'new Mutex(false, "{name}")', (ROOT / "gui/win/App.xaml.cs").read_text(encoding="utf-8"))
        self.assertIn(f"CheckForMutexes('{name}')", SCRIPT)          # again right before it copies: Colophon may have been opened since
        self.assertIn("\nCloseApplications=no\n", SCRIPT)

    def test_it_deletes_only_in_its_own_folder(self):
        self.assertIn("if CompareText(RemoveBackslashUnlessRoot(WizardDirValue), ExpandConstant('{autopf}\\Colophon')) <> 0 then", SCRIPT)
        for name in ("InstallDelete", "UninstallDelete"):
            for line in re.findall(r"^Type: .*$", section(name), re.MULTILINE):
                self.assertRegex(line, r'^Type: filesandordirs; Name: "\{app\}\\(python|licences)"$')

    def test_the_folder_of_the_python_is_the_one_colophon_looks_in(self):
        self.assertIn('Join-Path $stage "python"', BUILD)
        self.assertIn('Path.Combine(folder, "python", "python.exe")', (ROOT / "gui/win/Sources/App/Pdfmd.cs").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
