"""Colophon has one version on every platform: the Windows shell reads the one the Mac app names, the page carries a copy of it."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parents[1]
SWIFT = ROOT / "gui" / "mac" / "Sources" / "Settings" / "Settings.swift"
CSPROJ = ROOT / "gui" / "win" / "ColophonWin.csproj"
WORKFLOW = ROOT / ".github" / "workflows" / "gui-win.yml"
SWIFT_LINE = re.compile(r'^let appVersion = "([0-9]+\.[0-9]+\.[0-9]+)"', re.MULTILINE)


def mac_version():
    found = SWIFT_LINE.search(SWIFT.read_text(encoding="utf-8"))
    return found.group(1) if found else None


class OneVersion(unittest.TestCase):
    def test_the_mac_app_names_a_version_of_the_colophon_family(self):
        version = mac_version()
        self.assertIsNotNone(version, "no `let appVersion = \"N.N.N\"` line in Settings.swift")
        self.assertTrue(version.startswith("0.4."), version)

    def test_the_page_names_the_same_version(self):
        # pdfmd's number does not rise with the page (AGENTS.md), so the page has to say which one it is
        page = (ROOT / "gui" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'<meta name="colophon-version" content="([^"]*)">', page), [mac_version()])

    def test_the_project_reads_that_line_from_that_file(self):
        project = CSPROJ.read_text(encoding="utf-8")
        self.assertIn(r"..\mac\Sources\Settings\Settings.swift", project)
        pattern = re.search(r"Regex\]::Match\(.*?, '(.+?)'\)\.Groups\[1\]\.Value", project)
        self.assertIsNotNone(pattern, "the project does not match a version out of the file")
        # the project's own pattern, run on the Mac app's file, must find what the Mac app says
        found = re.search(pattern.group(1).replace("(?m)", ""), SWIFT.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertIsNotNone(found, "the project's pattern finds nothing in Settings.swift")
        self.assertEqual(found.group(1), mac_version())

    def test_the_project_has_no_version_of_its_own(self):
        project = CSPROJ.read_text(encoding="utf-8")
        for number in re.findall(r"<(?:Version|AssemblyVersion|FileVersion|InformationalVersion)>\s*([0-9][^<$]*)<", project):
            self.fail("a fixed version %r in the project: it must come from Settings.swift" % number)

    def test_the_windows_workflow_runs_when_the_version_file_changes(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("gui/mac/Sources/Settings/Settings.swift", workflow)
        self.assertIn("test_colophon_version.py", workflow)

    @unittest.skipUnless(shutil.which("dotnet"), "needs the .NET SDK to evaluate the project")
    def test_msbuild_evaluates_the_project_to_the_mac_version(self):
        env = dict(os.environ, DOTNET_NOLOGO="1", DOTNET_CLI_TELEMETRY_OPTOUT="1")
        result = subprocess.run(
            ["dotnet", "msbuild", str(CSPROJ), "-getProperty:Version", "-nologo"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), mac_version())


if __name__ == "__main__":
    unittest.main()
