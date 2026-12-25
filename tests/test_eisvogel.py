"""Bundled Eisvogel selection through the normal pdfmd launch path."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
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

    def test_invalid_utf8_local_eisvogel_falls_back_to_the_bundle(self):
        (self.folder / "eisvogel.latex").write_bytes(b"$body$\n\xff\n")
        defaults = self.folder / "defaults.yaml"
        defaults.write_text("template: eisvogel\n", encoding="utf-8")
        for selector, options in (("CLI", ("--template=eisvogel",)),
                                  ("defaults", ("--defaults", defaults.name)),
                                  ("metadata", ())):
            with self.subTest(selector=selector):
                if selector == "metadata":
                    (self.folder / "eisvogel").write_bytes(b"$body$\n\xff\n")
                    self.source.write_text("---\npdfmd-options: {template: eisvogel}\n---\n\nProse.\n", encoding="utf-8")
                done = self.build("--to", "latex", "-o", "out.tex", "--json", *options)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("eisvogel-local-unreadable", done.stdout)
                self.assertIn(r"\newpairofpagestyles{eisvogel-header-footer}",
                              (self.folder / "out.tex").read_text(encoding="utf-8"))

    def test_mixed_engine_chain_with_local_eisvogel(self):
        template = self.folder / "eisvogel.latex"
        chapter = self.folder / "chapter.md"
        chapter.write_text("Another chapter.\n", encoding="utf-8")
        # Exercise the PDF routes and real Pandoc, with the final TeX engine
        # replaced by a stand-in that leaves the rendered LaTeX for inspection.
        launcher = '''
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

root, *options = sys.argv[1:]
sys.path.insert(0, root)
import pdfmd

def run_engine(command, engine, output, run_pandoc, *args, **kwargs):
    Path("engine.txt").write_text(engine, encoding="utf-8")
    tex = output.with_suffix(".tex")
    command = [str(tex) if arg == str(output) else arg for arg in command
               if not arg.startswith(("--pdf-engine=", "--pdf-engine-opt="))]
    done = run_pandoc([*command, "--to=latex"], tex)
    if engine == "xelatex" and Path("no-xelatex-packages").is_file():
        return subprocess.CompletedProcess(command, 43, "", "LaTeX Error: File 'scrartcl.cls' not found.")
    if done.returncode == 0:
        output.write_bytes(b"%PDF-1.4\\n")
    return done

which = pdfmd.which
def find(name):
    return sys.executable if name in {"tectonic", "xelatex"} else which(name)

sys.argv = ["pdfmd", *options]
build = pdfmd.load_package("pdfmd_build")
with patch.object(pdfmd, "which", find), patch.object(build, "run_engine_command", run_engine):
    pdfmd.main()
'''
        for report in ((), ("--report", chapter.name)):
            for state in ("local", "invalid", "over-cap", "invalid-folder", "over-default-cap"):
                with self.subTest(report=bool(report), state=state):
                    local = b"% Local Eisvogel\n$body$\n"
                    if state == "over-cap":
                        local = b"% " + b"padding " * 8 + b"\n" + local
                    marker = self.folder / "no-xelatex-packages"
                    marker.unlink(missing_ok=True)
                    cap = ", eisvogel-template-max-bytes: 32"
                    if state == "over-default-cap":
                        local += b"%" + b"x" * (9 * 1024 * 1024 - len(local) - 2) + b"\n"
                        marker.touch()
                        cap = ""
                    flags = ("--template=eisvogel",)
                    if state == "invalid-folder":
                        folder = self.folder / ".pdfmd"
                        folder.mkdir(exist_ok=True)
                        (folder / "metadata.yaml").write_text(
                            "pdfmd-options: {template: eisvogel}\n", encoding="utf-8")
                        (self.folder / "eisvogel").write_bytes(b"$body$\n\xff\n")
                        flags = ()
                    else:
                        (self.folder / "eisvogel").unlink(missing_ok=True)
                    template.write_bytes(b"$body$\n\xff\n" if state == "invalid" else local)
                    self.source.write_text(
                        f"---\npdfmd-options: {{report-build: patch{cap}}}\n---\n\nProse.\n",
                        encoding="utf-8")
                    command = [sys.executable, "-c", launcher, str(ROOT), self.source.name, *report, *flags,
                               "-e", "tectonic,xelatex", "-o", "out.pdf", "--no-backup", "--no-stamp", "--json"]
                    done = subprocess.run(command, cwd=self.folder, capture_output=True, encoding="utf-8", timeout=120)
                    if state == "over-default-cap":
                        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
                        self.assertEqual((self.folder / "engine.txt").read_text(encoding="utf-8"), "xelatex")
                        notes = [item["text"] for item in json.loads(done.stdout)["notes"]
                                 if item["id"] == "auxiliary-read-limit"]
                        self.assertEqual(len(notes), 1, done.stdout)
                        self.assertIn("tectonic,xelatex", notes[0])
                        self.assertIn("trying only xelatex with the bundled Eisvogel template", notes[0])
                        self.assertIn("--read-cap eisvogel-template-max-bytes=COUNT", notes[0])
                        self.assertIn("8388608", notes[0])
                        override = subprocess.run(
                            [*command, "--read-cap", f"eisvogel-template-max-bytes={len(local)}"],
                            cwd=self.folder, capture_output=True, encoding="utf-8", timeout=120)
                        self.assertEqual(override.returncode, 0, override.stdout + override.stderr)
                        self.assertEqual((self.folder / "engine.txt").read_text(encoding="utf-8"), "tectonic")
                        self.assertIn("% Local Eisvogel", (self.folder / "out.tex").read_text(encoding="utf-8"))
                        continue
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual((self.folder / "engine.txt").read_text(encoding="utf-8"),
                                     "tectonic" if state == "local" else "xelatex")
                    tex = (self.folder / "out.tex").read_text(encoding="utf-8")
                    if state in ("invalid", "invalid-folder"):
                        self.assertIn("eisvogel-local-unreadable", done.stdout)
                        self.assertIn(r"\newpairofpagestyles{eisvogel-header-footer}", tex)
                    elif state == "over-cap":
                        self.assertEqual(done.stdout.count('"auxiliary-read-limit"'), 1)
                        self.assertNotIn("eisvogel-local-unreadable", done.stdout)
                        self.assertIn(r"\newpairofpagestyles{eisvogel-header-footer}", tex)
                    else:
                        self.assertIn("% Local Eisvogel", tex)

    def test_a_project_symlink_named_eisvogel_is_refused(self):
        project = self.folder / "project"
        project.mkdir()
        outside = self.folder / "outside.latex"
        outside.write_text("% Outside template\n$body$\n", encoding="utf-8")
        try:
            (project / "eisvogel").symlink_to(outside)
        except OSError as error:
            self.skipTest(f"symlinks unavailable: {error}")
        config = self.folder / "config.yaml"
        config.write_text("options: {project-template-symlink: refuse}\n", encoding="utf-8")
        self.folder = project
        self.source = project / "report.md"
        for source in ("cli", "defaults", "metadata"):
            with self.subTest(source=source), unittest.mock.patch.dict(os.environ, {"PDFMD_CONFIG": str(config)}):
                front = "---\npdfmd-options: {template: eisvogel}\n---\n\n" if source == "metadata" else ""
                self.source.write_text(front + "Prose.\n", encoding="utf-8")
                (project / "defaults.yaml").write_text("template: eisvogel\n", encoding="utf-8")
                flags = {"cli": ("--template", "eisvogel"), "defaults": ("--defaults", "defaults.yaml"), "metadata": ()}
                done = self.build("--to", "latex", "-o", "out.tex", "--json", *flags[source])
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("project-template-symlink", done.stderr)
                self.assertFalse((project / "out.tex").exists())

    def test_bundled_selection_checks_the_link_before_opening_it(self):
        import pdfmd
        from pdfmd_base import UsageError

        bundled_template_options = pdfmd.load_package("pdfmd_config.project_styles").bundled_template_options

        outside = self.folder / "outside.latex"
        outside.write_text("% Outside template\n", encoding="utf-8")
        project = self.folder / "project"
        project.mkdir()
        link = project / "eisvogel"
        try:
            link.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"symlinks unavailable: {error}")
        document = project / "doc.md"
        document.write_text("Text.\n", encoding="utf-8")
        original_read = Path.read_text

        def read(path, *args, **kwargs):
            self.assertNotEqual(path, link, "the template probe opened the refused link")
            return original_read(path, *args, **kwargs)

        with unittest.mock.patch("pdfmd_config.project_styles.user_option", return_value="refuse"), \
                unittest.mock.patch.object(Path, "read_text", read):
            with self.assertRaisesRegex(UsageError, "project-template-symlink"):
                bundled_template_options(document, [], "latex", [], False, ["--template", "eisvogel"])

    def test_bundled_selection_does_not_read_a_permitted_local_template(self):
        import pdfmd

        template = self.folder / "eisvogel.latex"
        template.write_text("% Local template\n$body$\n", encoding="utf-8")
        options = ["--template", "eisvogel"]
        original = Path.read_text

        def read(path, *args, **kwargs):
            self.assertNotEqual(path.resolve(), template.resolve(), "the presence probe read the template")
            return original(path, *args, **kwargs)

        project_styles = pdfmd.load_package("pdfmd_config.project_styles")
        with unittest.mock.patch.object(Path, "read_text", read):
            self.assertEqual(project_styles.bundled_template_options(self.source, [], "latex", [], False, options),
                             ([], options))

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
            "scrartcl.cls", "xcolor.sty", "colortbl.sty", "geometry.sty", "amsmath.sty", "amssymb.sty",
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
