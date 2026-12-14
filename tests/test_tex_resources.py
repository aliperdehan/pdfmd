"""v3.35.61 (3fg, D291): `tex-resources:` names extra folders for TeX's input search path.

A path read by a macro of the author's own inside an `\\input`-ed file (`\\labplot{uvvis.csv}` in parts/fig.tex) is searched by
TeX in the main document's folder, not in the folder of the `\\input`-ed file. The list adds folders to TEXINPUTS AFTER the
document's own folder and the default path, so nothing that resolves without it resolves differently."""

from __future__ import annotations

import contextlib
import io
import json
import os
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
from pdfmd_tex import inputs  # noqa: E402

PANDOC = shutil.which("pandoc")
PDFLATEX = shutil.which("pdflatex")

# the toy macro: a missing file aborts the run (a file error in nonstop mode is fatal)
FIGURE = (
    "\\newread\\myfile\n"
    "\\newcommand{\\readcsv}[1]{\\openin\\myfile=#1 \\relax\\ifeof\\myfile\\input missing-#1-stops-the-run \\else"
    "\\read\\myfile to\\myline FOUND #1\\fi\\closein\\myfile}\n"
    "\\readcsv{uvvis.csv}\n"
)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class Fresh(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="pdfmd-texres-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        saved = {key: os.environ.get(key) for key in ("PDFMD_CONFIG", "TEXINPUTS")}
        os.environ["PDFMD_CONFIG"] = "off"
        os.environ.pop("TEXINPUTS", None)
        self.addCleanup(lambda: [os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
                                 for key, value in saved.items()])
        pdfmd.load_config.cache_clear()
        self.addCleanup(pdfmd.load_config.cache_clear)
        pdfmd.BUILD.pop("tex-resources", None)

    def folders(self, document: Path) -> tuple[list[str], str]:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            found = inputs.tex_resource_folders(document)
        return found, errors.getvalue()


class Strings(unittest.TestCase):
    """String level: runs everywhere, with no TeX and no Pandoc."""

    def test_a_relative_entry_starts_beside_the_file_that_names_it(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name).resolve()
            (base / "data").mkdir()
            path, why = inputs.resolve_tex_resource(base, "data", False)
            self.assertEqual((path, why), (base / "data", ""))

    def test_a_project_entry_cannot_leave_its_folder(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name).resolve() / "project"
            base.mkdir()
            for value in ("../outside", "a/../../outside", "/etc", "~/x", "..\\shared", "sub\\..\\x", "C:\\data",
                          "\\\\server\\share\\d", "D:/data"):
                with self.subTest(value=value):
                    self.assertIsNone(inputs.resolve_tex_resource(base, value, False)[0])
            # permitted (the user's own setup, tool-path permission, folder trust): the same entries resolve
            path, _ = inputs.resolve_tex_resource(base, "../outside", True)
            self.assertEqual(path, base.parent / "outside")

    def test_entries_that_are_not_folder_names_or_that_kpathsea_would_misread(self):
        base = Path(tempfile.gettempdir()).resolve()
        for value in ("", "   ", None, 3, ["a"], "a\x00b", "a{b,c}", "price$", "x!y", f"a{os.pathsep}b"):
            with self.subTest(value=value):
                self.assertIsNone(inputs.resolve_tex_resource(base, value, True)[0])

    def test_a_windows_style_entry_means_the_same_everywhere(self):
        base = Path(tempfile.gettempdir()).resolve()
        for value in ("C:\\Users\\x\\data", "..\\up", "sub\\..\\x"):
            with self.subTest(value=value):
                path, why = inputs.resolve_tex_resource(base, value, False)
                self.assertIsNone(path)
                self.assertIn("leaves the folder", why)

    def test_folders_go_after_everything_the_path_already_names(self):
        sep = os.pathsep
        self.assertEqual(inputs.with_tex_resources(None, ["/a"]), f"{sep}/a")            # the default path, then /a
        self.assertEqual(inputs.with_tex_resources("", ["/a", "/b"]), f"{sep}/a{sep}/b")
        self.assertEqual(inputs.with_tex_resources(f"/doc{sep}", ["/a"]), f"/doc{sep}{sep}/a")   # /doc, the default, /a
        self.assertEqual(inputs.with_tex_resources("/doc", ["/a"]), f"/doc{sep}/a")      # a path without the default keeps none
        self.assertEqual(inputs.with_tex_resources("/doc", []), "/doc")
        self.assertEqual(inputs.with_tex_resources(None, []), "")


class Lists(Fresh):
    def document(self, options: str, name="report.md") -> Path:
        return write(self.root / "p" / name, f"---\ntitle: T\npdfmd-options:\n{options}\n---\n\nText.\n")

    def test_off_by_default_changes_nothing(self):
        md = self.document("  indent: false")
        self.assertEqual(self.folders(md), ([], ""))
        self.assertIsNone(pdfmd.tex_search_env(md.parent, md.parent, md))
        self.assertIsNone(inputs.tex_resources_env(md))

    def test_one_folder_and_two_folders_keep_their_order(self):
        (self.root / "p" / "one").mkdir(parents=True)
        (self.root / "p" / "two").mkdir()
        md = self.document("  tex-resources: [one]")
        self.assertEqual(self.folders(md), ([str(self.root / "p" / "one")], ""))
        md = self.document("  tex-resources: [two, one, two]")
        self.assertEqual(self.folders(md)[0], [str(self.root / "p" / "two"), str(self.root / "p" / "one")])
        env = pdfmd.tex_search_env(md.parent, md.parent, md)
        self.assertEqual(env["TEXINPUTS"], os.pathsep + os.pathsep.join([str(self.root / "p" / "two"), str(self.root / "p" / "one")]))

    def test_a_single_name_and_a_folder_with_spaces(self):
        (self.root / "p" / "my data").mkdir(parents=True)
        md = self.document("  tex-resources: my data")
        self.assertEqual(self.folders(md)[0], [str(self.root / "p" / "my data")])

    def test_the_document_folder_stays_first_when_the_build_runs_elsewhere(self):
        (self.root / "p" / "one").mkdir(parents=True)
        (self.root / "elsewhere").mkdir()
        md = self.document("  tex-resources: [one]")
        env = pdfmd.tex_search_env(md.parent, self.root / "elsewhere", md)
        parts = env["TEXINPUTS"].split(os.pathsep)
        self.assertEqual(parts[0], str(md.parent))
        self.assertEqual(parts[-1], str(self.root / "p" / "one"))
        self.assertEqual(parts[-2], "")                                       # the default path comes between them

    def test_a_missing_folder_warns_with_its_own_id_and_is_left_out(self):
        (self.root / "p" / "real").mkdir(parents=True)
        md = self.document("  tex-resources: [nodir, real]")
        found, errors = self.folders(md)
        self.assertEqual(found, [str(self.root / "p" / "real")])
        self.assertIn("tex-resources folder 'nodir' does not exist", errors)

    def test_a_file_is_not_a_folder(self):
        write(self.root / "p" / "file.txt", "x")
        md = self.document("  tex-resources: [file.txt]")
        found, errors = self.folders(md)
        self.assertEqual(found, [])
        self.assertIn("does not exist", errors)

    def test_an_entry_outside_the_project_is_refused_with_advice(self):
        (self.root / "outside").mkdir()
        md = self.document("  tex-resources: ['../outside']")
        found, errors = self.folders(md)
        self.assertEqual(found, [])
        self.assertIn("leaves the folder of the file that names it", errors)
        for hint in ("--allow-document-limits tool-paths", "allow-document-tool-paths", "--trust"):
            self.assertIn(hint, errors)

    @unittest.skipIf(os.name == "nt", "symlinks need a privilege on Windows")
    def test_a_link_out_of_the_project_is_refused(self):
        (self.root / "outside").mkdir()
        (self.root / "p").mkdir()
        (self.root / "p" / "link").symlink_to(self.root / "outside", target_is_directory=True)
        md = self.document("  tex-resources: [link]")
        self.assertEqual(self.folders(md)[0], [])

    def test_the_users_setup_may_name_any_folder_and_a_document_list_replaces_it(self):
        (self.root / "shared").mkdir()
        (self.root / "p" / "mine").mkdir(parents=True)
        config = write(self.root / "cfg" / "config.yaml", f"options:\n  tex-resources: ['{self.root / 'shared'}']\n")
        os.environ["PDFMD_CONFIG"] = str(config)
        pdfmd.load_config.cache_clear()
        md = self.document("  indent: false")
        self.assertEqual(self.folders(md)[0], [str(self.root / "shared")])
        md = self.document("  tex-resources: [mine]")
        self.assertEqual(self.folders(md)[0], [str(self.root / "p" / "mine")])             # the nearest list replaces
        md = self.document("  tex-resources+: [mine]")
        self.assertEqual(self.folders(md)[0], [str(self.root / "shared"), str(self.root / "p" / "mine")])

    def test_the_build_record_is_used_for_its_own_document_only(self):
        (self.root / "p" / "one").mkdir(parents=True)
        md = self.document("  tex-resources: [one]")
        other = write(self.root / "q" / "other.md", "x\n")
        inputs.register_tex_resources(md, [])
        self.assertEqual(inputs.build_tex_resources(md), [str(self.root / "p" / "one")])
        self.assertEqual(inputs.build_tex_resources(other), [])
        self.assertEqual(inputs.build_tex_resources(None), [])


@unittest.skipUnless(PANDOC, "Pandoc is not installed")
class Receipt(Fresh):
    def build(self, project: Path, *extra: str):
        env = {**os.environ, "PDFMD_CONFIG": "off", "XDG_CONFIG_HOME": str(self.root / "config"),
               "XDG_CACHE_HOME": str(self.root / "cache"), "APPDATA": str(self.root / "config"), "PDFMD_NO_PROMPT": "1"}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "a.md", "--to", "latex", "-o", "a.tex",
                               "--json", "--no-backup", *extra], cwd=project, env=env, capture_output=True, encoding="utf-8",
                              timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout), done.stderr

    def test_the_json_receipt_lists_the_folders_and_the_warnings_have_ids(self):
        project = self.root / "project"
        (project / "data").mkdir(parents=True)
        write(project / "a.md", "---\npdfmd-options:\n  tex-resources: [data, nodir, '../out']\n---\n\nText.\n")
        result, errors = self.build(project)
        listed = {entry["name"]: entry["value"] for entry in result["defaults"]}
        self.assertEqual(listed["tex-resources"], [str((project / "data").resolve())])
        ids = {entry["id"] for entry in result["warnings"]}
        self.assertIn("tex-resources-missing", ids)
        self.assertIn("tex-resources-path", ids)
        self.assertEqual(sum("tex-resources-missing" in line or "does not exist" in line for line in errors.splitlines()), 1)

    def test_no_key_no_receipt(self):
        project = self.root / "project"
        write(project / "a.md", "---\ntitle: T\n---\n\nText.\n")
        result, _ = self.build(project)
        self.assertNotIn("tex-resources", {entry["name"] for entry in result["defaults"]})

    def test_a_missing_folder_can_be_muted(self):
        project = self.root / "project"
        write(project / "a.md", "---\npdfmd-options:\n  tex-resources: [nodir]\n---\n\nText.\n")
        result, errors = self.build(project, "--mute", "tex-resources-missing")
        self.assertNotIn("does not exist", errors)                    # hidden from the screen, as --mute does everywhere

    def test_the_permission_and_then_folder_trust_let_an_outside_folder_in(self):
        project = self.root / "project"
        (self.root / "out").mkdir()
        write(project / "a.md", "---\npdfmd-options:\n  tex-resources: ['../out']\n---\n\nText.\n")
        wanted = [str((self.root / "out").resolve())]

        def listed(result):
            return {entry["name"]: entry["value"] for entry in result["defaults"]}.get("tex-resources")

        self.assertIsNone(listed(self.build(project)[0]))                         # refused without either
        self.assertEqual(listed(self.build(project, "--allow-document-limits", "tool-paths")[0]), wanted)
        env = {**os.environ, "PDFMD_CONFIG": "off", "XDG_CONFIG_HOME": str(self.root / "config"),
               "XDG_CACHE_HOME": str(self.root / "cache"), "APPDATA": str(self.root / "config"), "PDFMD_NO_PROMPT": "1"}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--trust", str(project)], cwd=project, env=env,
                              capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(listed(self.build(project)[0]), wanted)


@unittest.skipUnless(PDFLATEX, "pdflatex is not installed")
class Compile(Fresh):
    """A real build: a file of the author's own macro, read beside an `\\input`-ed file."""

    def project(self, options: str, folder="data") -> Path:
        project = self.root / "project"
        write(project / folder / "uvvis.csv", "x,y\n1,2\n")
        write(project / "parts" / "fig.tex", FIGURE)
        write(project / "report.md", f"---\ntitle: T\n{options}---\n\nText.\n\n```{{=latex}}\n\\input{{parts/fig}}\n```\n")
        write(project / "main.tex", "\\documentclass{article}\n\\begin{document}\n\\input{parts/fig}\n\\end{document}\n")
        return project

    def run_pdfmd(self, project: Path, name: str, config: Path | None = None):
        env = {**os.environ, "PDFMD_CONFIG": str(config) if config else "off", "XDG_CONFIG_HOME": str(self.root / "config"),
               "XDG_CACHE_HOME": str(self.root / "cache"), "XDG_DATA_HOME": str(self.root / "data"),
               "APPDATA": str(self.root / "config"), "PDFMD_NO_PROMPT": "1", "PDFMD_BUILD_LOG": "off"}
        env.pop("TEXINPUTS", None)
        (project / "out.pdf").unlink(missing_ok=True)
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), name, "-e", "pdflatex", "-o", "out.pdf",
                               "--no-backup", "--no-stamp"], cwd=project, env=env, capture_output=True, encoding="utf-8",
                              timeout=300)

    def test_off_the_neighbour_file_is_not_found(self):
        project = self.project("")
        done = self.run_pdfmd(project, "report.md")
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse((project / "out.pdf").exists())

    def test_one_folder_finds_it_from_markdown(self):
        project = self.project("pdfmd-options:\n  tex-resources: [data]\n")
        done = self.run_pdfmd(project, "report.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((project / "out.pdf").read_bytes().startswith(b"%PDF"))

    def test_the_csv_beside_the_input_file_itself(self):
        """The case of the report: parts/fig.tex reads uvvis.csv that sits next to it."""
        project = self.project("pdfmd-options:\n  tex-resources: [parts]\n", folder="parts")
        done = self.run_pdfmd(project, "report.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((project / "out.pdf").read_bytes().startswith(b"%PDF"))

    def test_two_folders_and_a_missing_one(self):
        project = self.project("pdfmd-options:\n  tex-resources: [nodir, empty, data]\n")
        (project / "empty").mkdir()
        done = self.run_pdfmd(project, "report.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("'nodir' does not exist", done.stderr)

    def test_a_folder_with_spaces(self):
        project = self.project("pdfmd-options:\n  tex-resources: ['my data']\n", folder="my data")
        done = self.run_pdfmd(project, "report.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_tex_route_reads_it_from_the_users_setup(self):
        project = self.project("")
        config = write(self.root / "user.yaml", f"options:\n  tex-resources: ['{project / 'data'}']\n")
        done = self.run_pdfmd(project, "main.tex", config)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((project / "out.pdf").read_bytes().startswith(b"%PDF"))
        self.assertNotEqual(self.run_pdfmd(project, "main.tex").returncode, 0)      # setting off: as before


if __name__ == "__main__":
    unittest.main()
