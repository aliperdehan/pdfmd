"""Guards on what `pip install pdfmd-cli` ships and declares.

v3.20.0 once dropped `dependencies = ["pyyaml", "pypdf"]` from pyproject.toml
while adding the extras; every test still passed on a machine that happened to
have both installed, and only CI (which installs what is declared) noticed.
These read pyproject.toml itself, so that cannot go unnoticed again.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# never read or write the real user's config and state while testing
import os as _os, tempfile as _tempfile  # noqa: E402
_os.environ["PDFMD_CONFIG"] = ""
_os.environ["XDG_CONFIG_HOME"] = _tempfile.mkdtemp(prefix="pdfmd-test-config-")
_os.environ["APPDATA"] = _os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None


def requirement_name(requirement: str) -> str:
    """'pymd2pdf>=0.6,<0.7; python_version >= "3.11"' -> 'pymd2pdf'."""
    return re.match(r"[A-Za-z0-9_.-]+", requirement.strip()).group(0).lower().replace("_", "-")


def load_pyproject() -> dict:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    if tomllib is not None:
        return tomllib.loads(text)
    return {"project": _project_without_toml(text)}  # pragma: no cover -- 3.10 only


def _project_without_toml(text: str) -> dict:  # pragma: no cover -- 3.10 only
    """Just enough of the file for these tests when tomllib is not there."""
    def array(body: str) -> list[str]:
        return re.findall(r'"([^"]+)"', body)

    project = re.search(r"^\[project\]\n(.*?)(?=^\[)", text, re.S | re.M).group(1)
    extras = re.search(r"^\[project\.optional-dependencies\]\n(.*?)(?=^\[)", text, re.S | re.M).group(1)
    setuptools = re.search(r"^\[tool\.setuptools\]\n(.*?)(?=^\[)", text, re.S | re.M).group(1)
    package_data = re.search(r"^\[tool\.setuptools\.package-data\]\n(.*?)(?=^\[|\Z)", text, re.S | re.M).group(1)

    def key(body: str, name: str) -> list[str]:
        found = re.search(rf"^{re.escape(name)}\s*=\s*\[(.*?)\]", body, re.S | re.M)
        return array(found.group(1)) if found else []

    return {
        "dependencies": key(project, "dependencies"),
        "license": re.search(r'^license\s*=\s*"([^"]+)"', project, re.M).group(1),
        "license-files": key(project, "license-files"),
        "optional-dependencies": {name: key(extras, name) for name in re.findall(r"^(\w[\w-]*)\s*=", extras, re.M)},
        "_setuptools": {"py-modules": key(setuptools, "py-modules"), "packages": key(setuptools, "packages"),
                        "package-data": {name: key(package_data, name)
                                         for name in re.findall(r"^(\w[\w-]*)\s*=", package_data, re.M)}},
    }


class PyprojectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_pyproject()
        cls.project = cls.data["project"]
        cls.setuptools = cls.data.get("tool", {}).get("setuptools") or cls.project.get("_setuptools", {})

    def test_runtime_dependencies_are_declared(self):
        declared = {requirement_name(item) for item in self.project.get("dependencies", [])}
        self.assertEqual(declared, {"pypdf"})

    def test_ci_covers_python_315_and_keeps_md2pdf_on_313(self):
        from pdfmd_yaml_support import yaml
        workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8"))
        native = workflow["jobs"]["native"]
        self.assertIn("3.15", native["strategy"]["matrix"]["python"])
        math = next(step for step in native["steps"] if step.get("name", "").startswith("With md2pdf and math"))
        self.assertEqual(math["if"], "matrix.python == '3.13'")

    def test_ci_runs_a_non_gating_pandoc_and_latex_subset_on_macos(self):
        from pdfmd_yaml_support import yaml
        workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8"))
        job = workflow["jobs"]["macos-latex"]
        self.assertTrue(job["runs-on"].startswith("macos-"))
        self.assertIs(job["continue-on-error"], True)
        self.assertTrue(any(step.get("uses", "").startswith("pandoc/actions/setup@") for step in job["steps"]))
        commands = [line.split() for step in job["steps"] for line in step.get("run", "").splitlines()]
        install = ["brew", "install", "--cask", "basictex"]
        self.assertIn(install, commands)
        run = next(command for command in commands if "scripts/test_parallel.py" in command)
        self.assertLess(commands.index(install), commands.index(run))
        self.assertIn("test_sections", run)
        self.assertIn("test_slide_notes", run)
        self.assertIn("test_tex_cause", run)

    def test_yaml_acceleration_is_an_optional_extra(self):
        self.assertEqual(self.project["optional-dependencies"].get("yaml"), ["pyyaml"])

    @unittest.skipIf(tomllib is None, "needs tomllib (3.11+)")
    def test_the_command_is_installed_under_both_names(self):
        # `pdfmd` is also an unrelated PDF-to-Markdown tool's command; `pdfmd-cli` is never ambiguous
        scripts = self.project.get("scripts", {})
        self.assertEqual(scripts.get("pdfmd"), "pdfmd:main")
        self.assertEqual(scripts.get("pdfmd-cli"), "pdfmd:main")

    def test_every_install_kind_with_a_package_has_a_matching_extra(self):
        extras = self.project["optional-dependencies"]
        for kind, specs in pdfmd.INSTALL_SPECS.items():
            self.assertIn(kind, extras, f"pdfmd --install {kind} has no pdfmd-cli[{kind}] extra")
            wanted = {requirement_name(spec) for spec in specs}
            declared = {requirement_name(item) for item in extras[kind]}
            self.assertEqual(wanted, declared, kind)

    def test_the_vendored_package_and_its_licences_are_shipped(self):
        self.assertIn("pdfmd", self.setuptools["py-modules"])
        self.assertIn("pdfmd_inkmd", self.setuptools["packages"])
        package_data = self.setuptools["package-data"]["pdfmd_inkmd"]
        self.assertIn("assets/fonts/*", package_data)
        self.assertIn("LICENSE", package_data)
        licences = self.project["license-files"]
        self.assertIn("lib/pdfmd_inkmd/LICENSE", licences)
        self.assertIn("lib/pdfmd_inkmd/assets/fonts/DejaVuSans-LICENSE.txt", licences)
        for name in ("LICENSE", "assets/fonts/DejaVuSans.ttf", "assets/fonts/DejaVuSans-LICENSE.txt"):
            self.assertTrue((ROOT / "lib" / "pdfmd_inkmd" / name).is_file(), name)

    def test_pdfmd_is_dual_licensed_in_the_distribution_metadata(self):
        self.assertEqual(self.project["license"], "(MIT OR Apache-2.0) AND MIT AND Apache-2.0 AND BSD-3-Clause")
        licences = set(self.project["license-files"])
        self.assertTrue({"LICENSE-MIT", "LICENSE-APACHE", "lib/pdfmd_yaml/LICENSE", "lib/pdfmd_mhchem/LICENSE"} <= licences)
        self.assertTrue((ROOT / "LICENSE-MIT").read_text(encoding="utf-8").startswith("MIT License\n"))
        apache = (ROOT / "LICENSE-APACHE").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.md5(apache, usedforsecurity=False).hexdigest(), "3b83ef96387f14655fc854ddc3c6bd57")
        self.assertIn('license any_of: ["MIT", "Apache-2.0"]', (ROOT / "Formula/pdfmd.rb").read_text(encoding="utf-8"))
        scoop = json.loads((ROOT / "bucket/pdfmd.json").read_text(encoding="utf-8"))
        self.assertEqual(scoop["license"], "MIT OR Apache-2.0")  # the app's own licence; vendored parts are in pyproject

    def test_citation_names_the_copyright_holder_and_the_software_licences(self):
        from pdfmd_yaml import safe_load

        citation = safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
        licence = (ROOT / "LICENSE-MIT").read_text(encoding="utf-8")
        holder = re.search(r"^Copyright \(c\) \d+ (.+)$", licence, re.M).group(1)
        given, family = holder.rsplit(" ", 1)
        self.assertEqual(citation["authors"], [{"given-names": given, "family-names": family}])
        self.assertEqual(citation["license"], re.search(r"\(([^)]+)\)", self.project["license"]).group(1).split(" OR "))
        self.assertEqual(citation["cff-version"], "1.2.0")
        self.assertEqual(citation["type"], "software")
        self.assertEqual(citation["title"], "pdfmd")
        self.assertRegex(citation["repository-code"], r"^https://github\.com/[^/]+/pdfmd(?:\.git)?$")
        self.assertNotIn("version", citation)
        self.assertNotIn("date-released", citation)

    def test_the_zipapp_and_the_wheel_ship_the_same_packages(self):
        # build_zipapp.py's list once lacked pdfmd_edit, pdfmd_help and pdfmd_raw (found in v3.28.26)
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_zipapp", ROOT / "scripts" / "build_zipapp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(sorted(module.PACKAGES), sorted(self.setuptools["packages"]))
        folders = sorted(path.name for path in (ROOT / "lib").glob("pdfmd_*") if (path / "__init__.py").is_file())
        self.assertEqual(sorted(self.setuptools["packages"]), sorted([*folders, "pdfmd_web"]))

    def test_eisvogel_is_pinned_and_shipped_with_its_licence(self):
        import importlib.util
        import io
        import zipfile

        package = ROOT / "lib" / "pdfmd_config"
        template, notice, provenance = ("templates/eisvogel.latex", "templates/EISVOGEL-LICENSE",
                                        "templates/EISVOGEL-PROVENANCE.txt")
        details = dict(line.split(": ", 1) for line in (package / provenance).read_text(encoding="utf-8").splitlines())
        self.assertEqual(details["Name"], "Eisvogel")
        self.assertEqual(details["Version"], "3.5.1")
        self.assertEqual(details["Licence"], "BSD-3-Clause")
        self.assertEqual(details["Release archive SHA-256"],
                         "321ff753b4017e331575651bf97ba51004650762fe116be97a4c60a68c570181")
        self.assertEqual(hashlib.sha256((package / template).read_bytes()).hexdigest(), details["eisvogel.latex SHA-256"])
        self.assertIn("lib/pdfmd_config/" + notice, self.project["license-files"])
        wheel_data = {path.relative_to(package).as_posix()
                      for pattern in self.setuptools["package-data"]["pdfmd_config"] for path in package.glob(pattern)}
        self.assertTrue({template, notice, provenance} <= wheel_data)
        spec = importlib.util.spec_from_file_location("build_zipapp", ROOT / "scripts" / "build_zipapp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIn("pdfmd_config", module.PACKAGES)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            module.add_tree(bundle, package, package.name)
        with zipfile.ZipFile(archive) as bundle:
            for name in (template, notice, provenance):
                self.assertEqual(bundle.read("pdfmd_config/" + name), (package / name).read_bytes())

    def test_the_studio_page_lives_in_gui_and_ships_as_a_package(self):
        # v3.35.104: `gui/web` is Colophon's, and pip, the zipapp and `pdfmd --serve` carry it as `pdfmd_web`
        import importlib.util
        import io
        import zipfile

        spec = importlib.util.spec_from_file_location("build_zipapp", ROOT / "scripts" / "build_zipapp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            module.add_tree(bundle, module.FOLDERS["pdfmd_web"], "pdfmd_web")
        names = set(bundle.namelist())
        shipped = {path.relative_to(ROOT / "gui" / "web").as_posix() for pattern in self.setuptools["package-data"]["pdfmd_web"]
                   for path in (ROOT / "gui" / "web").glob(pattern)}
        self.assertIn("index.html", shipped)
        self.assertLessEqual({f"pdfmd_web/{name}" for name in (*shipped, "__init__.py")}, names)
        self.assertEqual([name for name in names if "node_modules" in name or "/demo/" in name or "/tools/" in name], [])
        from pdfmd_serve.commands import page_folder
        self.assertEqual(page_folder(), ROOT / "gui" / "web")

    def test_every_package_is_mapped_to_lib_and_the_root_holds_none(self):
        # v3.32.28: the packages moved to lib/; a package missing from [tool.setuptools.package-dir] would import in a
        # checkout (pdfmd.py puts lib/ on sys.path) and be absent from the wheel
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        for name in self.setuptools["packages"]:
            place = "gui/web" if name == "pdfmd_web" else f"lib/{name}"      # the page is Colophon's
            self.assertIn(f'\n{name} = "{place}"\n', text, name)
        self.assertEqual([path.name for path in ROOT.glob("pdfmd_*") if (path / "__init__.py").is_file()], [])

    def test_bundled_engine_cards_are_shipped_in_both_bundles(self):
        import importlib.util
        import io
        import zipfile

        spec = importlib.util.spec_from_file_location("build_zipapp", ROOT / "scripts" / "build_zipapp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIn("cards/*/.kit", self.setuptools["package-data"]["pdfmd_kits"])
        self.assertIn("pdfmd_kits", module.PACKAGES)
        card = "pdfmd_kits/cards/wordcraft-cli/.kit"
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            module.add_tree(bundle, ROOT / "lib" / "pdfmd_kits", "pdfmd_kits")
        with zipfile.ZipFile(archive) as bundle:
            self.assertEqual(bundle.read(card), (ROOT / "lib" / card).read_bytes())

    def test_the_zipapp_copies_the_documents_the_wheel_does(self):
        import ast
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_zipapp", ROOT / "scripts" / "build_zipapp.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tree = ast.parse((ROOT / "setup.py").read_text(encoding="utf-8"))
        wheel = next(ast.literal_eval(node.value) for node in tree.body
                     if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "DOCUMENTS")
        self.assertEqual(tuple(module.DOCUMENTS), tuple(wheel))
        self.assertEqual({name for _, name in module.DOCUMENTS}, {packaged for packaged, _, _ in pdfmd.DOCUMENTS.values()})
        for source, _ in module.DOCUMENTS:
            self.assertTrue((ROOT / source).is_file(), source)
        generated = {f"generated/{path.name}" for path in (ROOT / "docs" / "generated").glob("*.md")}
        self.assertEqual({name for _, name in wheel if name.startswith("generated/")}, generated)
        self.assertIn("generated/*.md", self.setuptools["package-data"]["pdfmd_docs"])

    def test_windows_guide_is_in_both_bundles_and_the_source_distribution(self):
        import ast
        for path in ("setup.py", "scripts/build_zipapp.py"):
            tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
            bundled = next(ast.literal_eval(node.value) for node in tree.body
                           if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "DOCUMENTS")
            self.assertIn(("docs/windows.md", "windows.md"), bundled, path)
        self.assertIn("docs/windows.md", (ROOT / "MANIFEST.in").read_text(encoding="utf-8").split())

    def test_the_build_requires_the_setuptools_that_reads_the_license_fields(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        required = re.search(r'(?m)^requires = \["setuptools>=(\d+)', text)
        self.assertIsNotNone(required)
        self.assertGreaterEqual(int(required.group(1)), 77)                    # PEP 639: SPDX expressions and license-files
        self.assertRegex(text, r'(?m)^license = "[^"]+"')

    def test_the_changelog_starts_with_the_current_version(self):
        headings = re.findall(r"^## v(\d+\.\d+\.\d+)\b", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(headings[0], pdfmd.PDFMD_VERSION)


@unittest.skipIf(tomllib is None, "tomllib is not there; the fallback is what the tests above ran on")
class FallbackParserTests(unittest.TestCase):
    """The Python 3.10 path (no tomllib) must read the same things, or CI on 3.10
    would be checking something other than the 3.13 run does."""

    def test_the_fallback_agrees_with_tomllib(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        real = tomllib.loads(text)
        fallback = _project_without_toml(text)
        self.assertEqual(fallback["dependencies"], real["project"]["dependencies"])
        self.assertEqual(fallback["license"], real["project"]["license"])
        self.assertEqual(fallback["license-files"], real["project"]["license-files"])
        self.assertEqual(fallback["optional-dependencies"], real["project"]["optional-dependencies"])
        self.assertEqual(fallback["_setuptools"]["py-modules"], real["tool"]["setuptools"]["py-modules"])
        self.assertEqual(fallback["_setuptools"]["packages"], real["tool"]["setuptools"]["packages"])
        self.assertEqual(fallback["_setuptools"]["package-data"], real["tool"]["setuptools"]["package-data"])


if __name__ == "__main__":
    unittest.main()
