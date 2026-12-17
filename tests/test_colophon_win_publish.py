"""gui/win/publish.ps1 must not empty a folder it did not make, and must say when dotnet fails."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "gui" / "win" / "publish.ps1"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


@unittest.skipUnless(sys.platform == "win32" and POWERSHELL, "requires Windows PowerShell")
class PublishScript(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def run_script(self, output, *, fake_dotnet_status=None):
        """Runs the script; with fake_dotnet_status a dotnet.cmd that exits with it is the only dotnet on PATH, else none is."""
        bin_dir = self.root / "bin"
        bin_dir.mkdir(exist_ok=True)
        if fake_dotnet_status is not None:
            (bin_dir / "dotnet.cmd").write_text(f"@echo off\r\nexit /b {fake_dotnet_status}\r\n", encoding="ascii")
        env = {**os.environ, "PATH": str(bin_dir)}
        return subprocess.run(
            [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Output", str(output)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)

    def test_a_folder_that_holds_files_and_is_not_ours_is_left_alone(self):
        out = self.root / "important"
        out.mkdir()
        (out / "keep.txt").write_text("mine", encoding="utf-8")
        result = self.run_script(out, fake_dotnet_status=0)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Refusing to empty", result.stdout + result.stderr)
        self.assertTrue((out / "keep.txt").exists())

    def test_a_folder_it_made_is_emptied_before_the_next_publish(self):
        out = self.root / "ours"
        out.mkdir()
        (out / ".colophon-publish").write_text("x", encoding="ascii")
        (out / "old.dll").write_text("old", encoding="utf-8")
        result = self.run_script(out, fake_dotnet_status=0)
        self.assertFalse((out / "old.dll").exists())
        self.assertNotEqual(result.returncode, 0)            # the fake dotnet made no colophon-win.exe
        self.assertIn("no colophon-win.exe", result.stdout + result.stderr)

    def test_a_failing_dotnet_is_reported_with_its_status(self):
        result = self.run_script(self.root / "out", fake_dotnet_status=9)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dotnet publish failed (exit status 9)", result.stdout + result.stderr)
        self.assertFalse((self.root / "out" / ".colophon-publish").exists())

    def test_a_missing_dotnet_is_named(self):
        result = self.run_script(self.root / "out")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dotnet was not found", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
