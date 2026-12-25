"""Offline previews and explicit installation of PDF tools."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402
from pdfmd_install.catalogue import table  # noqa: E402


class PdfTools(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.settings = {"data-dir": self.root / "data"}
        stack.enter_context(mock.patch.dict(os.environ, PDFMD_NO_PROMPT="1", PDFMD_DATA_DIR="",
                                            PDFMD_PYTHON_DIR="", PDFMD_PIKEPDF_DIR=""))
        stack.enter_context(mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", self.settings))
        stack.enter_context(mock.patch.object(sys, "path", sys.path.copy()))
        self.output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(self.output))
        self.run_command = stack.enter_context(mock.patch.object(
            subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stderr="")))
        self.which = stack.enter_context(mock.patch.object(pdfmd, "which", side_effect=lambda name: name))
        self.download = stack.enter_context(mock.patch.object(pdfmd, "download_file", wraps=pdfmd.download_file))
        self.http = stack.enter_context(mock.patch.object(pdfmd, "open_url", side_effect=AssertionError("network")))

    def test_cli_preview_and_bare_list_do_not_install(self):
        for kind, expected in (("pikepdf", "-m pip install --upgrade --target"),
                               ("mutool", "installer chooses"), ("ghostscript", "installer chooses"),
                               ("", "pikepdf |")):
            flags = [kind, "--dry-run", "--yes"] if kind else []
            folder = self.root / "local packages"
            with mock.patch.object(pdfmd, "install_extra", wraps=pdfmd.install_extra) as install, \
                    mock.patch.object(sys, "argv", ["pdfmd", "--pikepdf-dir", str(folder), "--install", *flags]), \
                    contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as result:
                pdfmd.run_main()
            self.assertEqual(result.exception.code, 0)
            self.assertIn(expected, out.getvalue())
            if kind:
                install.assert_not_called()
            self.assertFalse(folder.exists())
        self.http.assert_not_called()
        self.download.assert_not_called()
        self.run_command.assert_not_called()

    def doctor(self, platform, *programs):
        """The doctor's lines and its list of what to run, on a machine that has only the named programs."""
        from pdfmd_crop import tools as crop_tools
        programs = {name: "/x/" + name for name in programs}
        shown = io.StringIO()
        with mock.patch.object(sys, "platform", platform), mock.patch.object(pdfmd, "which", programs.get), \
                mock.patch.object(crop_tools, "find", programs.get), \
                mock.patch.object(pdfmd.load_package("pdfmd_shrink"), "available", return_value=[]), \
                mock.patch.object(pdfmd, "engine_executable", return_value=None), \
                mock.patch.object(pdfmd, "find_batchocr", return_value=None), \
                contextlib.redirect_stdout(shown):
            pdfmd.doctor_report()
        return shown.getvalue()

    def test_doctor_names_the_installer_where_it_can_run(self):
        """v3.35.119: advice only; without Homebrew or winget the system's own command stays."""
        said = self.doctor(sys.platform if sys.platform != "win32" else "darwin", "brew", "tesseract")
        for line in ("PDF finishing ghostscript: not found  (pdfmd --install ghostscript)",
                     "PDF finishing mutool: not found  (pdfmd --install mutool)",
                     "PDF finishing pdftocairo: not found  (pdfmd --install poppler)",
                     "(pdfmd --install qpdf, or pdfmd --install pikepdf)", "poppler (scanned PDFs)\n       pdfmd --install poppler"):
            self.assertIn(line, said)
        self.assertNotIn("sips: not found  (", said)

    def test_doctor_without_a_package_manager_keeps_the_old_advice(self):
        platform = sys.platform if sys.platform != "win32" else "darwin"
        said = self.doctor(platform)
        self.assertRegex(said, r"PDF finishing ghostscript: not found\n")
        with mock.patch.object(sys, "platform", platform):          # the hint names the system's own package manager
            self.assertIn(pdfmd.load_package("pdfmd_shrink").install_hint(), said)
        for kind in ("qpdf", "mutool", "poppler", "ghostscript"):
            self.assertNotIn(f"pdfmd --install {kind}", said)

    def test_doctor_keeps_one_command_when_tesseract_is_missing_too(self):
        said = self.doctor(sys.platform if sys.platform != "win32" else "darwin", "brew")
        self.assertIn("tesseract (scanned PDFs) and poppler (scanned PDFs)\n", said)

    def test_doctor_fix_does_not_install_them(self):
        from pdfmd_doctor.fixes import _INSTALL
        self.assertFalse(set(_INSTALL.values()) & {"qpdf", "mutool", "mupdf", "poppler", "ghostscript", "pikepdf"})

    def test_the_katex_row_names_the_npm_registry_that_the_installer_downloads_from(self):
        import pdfmd_html
        row = " ".join(table("math:katex").split())
        self.assertIn("download: KaTeX npm package", row)
        self.assertNotIn("GitHub release", row)
        self.assertIn("registry.npmjs.org", pdfmd_html.KATEX_PACKAGE)    # the row and the installer say the same (3.35.87)

    def test_pikepdf_preview_matches_pip_and_respects_the_most_specific_folder(self):
        self.assertEqual(pdfmd.install_kind("pikepdf"), "pikepdf")
        for key in ("data-dir", "python-dir", "pikepdf-dir"):
            self.settings[key] = self.root / (key + " with spaces")
            base = self.settings[key]
            target = (base / "python" if key == "data-dir" else base) / f"{sys.version_info.major}.{sys.version_info.minor}"
            plan = table("pikepdf")
            self.assertFalse(base.exists())
            self.run_command.assert_not_called()
            self.assertTrue(pdfmd.install_extra("pikepdf"))
            command = self.run_command.call_args.args[0]
            self.assertEqual(command, [sys.executable, "-m", "pip", "install", "--upgrade", "--target",
                                       str(target), "pikepdf"])
            self.assertIn(str(target), plan)
            rendered = subprocess.list2cmdline(command) if sys.platform == "win32" else shlex.join(command)
            self.assertIn(rendered, plan)
            self.assertIn(str(target), sys.path)
            self.run_command.reset_mock()

    def test_pikepdf_default_and_managed_python_fallback(self):
        self.settings.clear()
        self.run_command.assert_not_called()
        self.run_command.side_effect = [subprocess.CompletedProcess([], 1, stderr="externally-managed-environment"),
                                        subprocess.CompletedProcess([], 0)]
        with mock.patch.object(pdfmd, "own_python_folder", return_value=self.root / "fallback"):
            plan = table("pikepdf")
            self.assertTrue(pdfmd.install_extra("pikepdf"))
        self.assertIn("-m pip install pikepdf", plan)
        self.assertIn(str(self.root / "fallback"), plan)
        first, retry = [call.args[0] for call in self.run_command.call_args_list]
        self.assertEqual(first, [sys.executable, "-m", "pip", "install", "pikepdf"])
        self.assertEqual(retry[-3:], ["--target", str(self.root / "fallback"), "pikepdf"])

    def test_pikepdf_errors_are_reported_without_an_unrequested_retry(self):
        from pdfmd_result.explain import catalogue

        with mock.patch("pdfmd_log.result_event") as event:
            self.run_command.side_effect = [OSError("missing pip"), subprocess.CompletedProcess([], 2, stderr="error")]
            for _ in range(2):
                self.assertFalse(pdfmd.install_extra("pikepdf"))
            self.assertEqual(self.run_command.call_count, 2)
            self.assertEqual([call.args[2] for call in event.call_args_list], ["pdf-tool-install"] * 2)
        for code in ("pdf-tool-confirm", "pdf-tool-install"):
            self.assertIn(code, catalogue())

    def test_system_install_requires_confirmation_and_matches_preview(self):
        for platform, manager in (("darwin", "brew"), ("win32", "winget")):
            for kind in ("qpdf", "mutool", "mupdf", "poppler", "ghostscript"):
                if platform == "win32" and kind == "ghostscript":
                    continue
                with self.subTest(platform=platform, kind=kind), mock.patch.object(sys, "platform", platform):
                    self.assertEqual(pdfmd.install_kind(kind), kind)
                    plan = table(kind)
                    self.assertIn(manager + " install", plan)
                    self.assertFalse(pdfmd.install_extra(kind))
                    self.run_command.assert_not_called()
                    self.assertTrue(pdfmd.install_extra(kind, assume_yes=True))
                    command = self.run_command.call_args.args[0]
                    self.assertIn(" ".join(command), plan)
                    if manager == "brew":
                        formula = "mupdf-tools" if kind in ("mupdf", "mutool") else kind
                        self.assertEqual(command, ["brew", "install", formula])
                    else:
                        name = {"qpdf": "QPDF", "poppler": "Poppler"}.get(kind, "MuPDF")
                        self.assertEqual(command, ["winget", "install", "--source", "winget", "--exact", "--name", name])
                    self.assertFalse(self.settings["data-dir"].exists())
                    self.run_command.reset_mock()
        self.download.assert_not_called()

    def test_terminal_refusal_and_approval(self):
        with mock.patch.dict(os.environ, PDFMD_NO_PROMPT=""), mock.patch.object(sys.stdin, "isatty", return_value=True), \
                mock.patch.object(sys.stdout, "isatty", return_value=True), mock.patch("builtins.input", side_effect=["", "y"]):
            self.assertFalse(pdfmd.install_extra("poppler"))
            self.run_command.assert_not_called()
            self.assertTrue(pdfmd.install_extra("poppler"))
            self.run_command.assert_called_once()

    def test_windows_ghostscript_only_runs_a_checked_installer(self):
        self.assertEqual(pdfmd.install_kind("ghostscript"), "ghostscript")
        url = "https://github.com/ArtifexSoftware/ghostpdl-downloads/releases/download/gs10060/gs10060w64.exe"
        with mock.patch.object(sys, "platform", "win32"), mock.patch("platform.machine", return_value="AMD64"):
            plan = table("ghostscript")
            self.assertIn("SHA-256", plan)
            self.assertIn("ghostscript-installer.exe", plan)
            with mock.patch("pdfmd_log.result_event") as event:
                self.assertFalse(pdfmd.install_extra("ghostscript"))
                self.assertIn("pdf-tool-confirm", [call.args[2] for call in event.call_args_list])
            self.http.assert_not_called()
            self.run_command.assert_not_called()
            data = b"fake executable"
            checksum = hashlib.sha256(data).hexdigest()
            for digest in ("", "sha256:", "sha256:1234", "sha256:" + checksum):
                record = {"assets": [{"name": "gs10060w64.exe", "browser_download_url": url, "digest": digest}]}
                self.http.side_effect = [io.BytesIO(json.dumps(record).encode("utf-8")), io.BytesIO(data)]
                checked = digest == "sha256:" + checksum
                self.assertEqual(pdfmd.install_extra("ghostscript", assume_yes=True), checked)
                if not checked:
                    self.download.assert_not_called()
                    self.run_command.assert_not_called()
            request = self.http.call_args_list[-2].args[0]
            self.assertIsInstance(request, Request)
            self.assertEqual(request.full_url, "https://api.github.com/repos/ArtifexSoftware/ghostpdl-downloads/releases/latest")
            self.download.assert_called_once_with(url, mock.ANY, checksum)
            self.run_command.assert_called_once()
            self.assertIn(self.run_command.call_args.args[0][0], plan)
            path = self.download.call_args.args[1]
            self.assertEqual(self.run_command.call_args.kwargs["executable"], str(path))
            self.assertEqual(self.run_command.call_args.kwargs["cwd"], str(path.parent))
            self.assertFalse(path.parent.exists())

    def test_ghostscript_architecture_and_source(self):
        with mock.patch.object(sys, "platform", "win32"), mock.patch("platform.machine") as machine:
            machine.return_value = "unsupported"
            self.assertFalse(pdfmd.install_extra("ghostscript", assume_yes=True))
            self.http.assert_not_called()
            machine.return_value = "x86"
            self.http.side_effect = None
            for name in ("gs10060w64.exe", "gs10060w32.exe"):
                record = {"assets": [{"name": name, "browser_download_url": "https://example.invalid/" + name,
                                      "digest": "sha256:" + "ab" * 32}]}
                self.http.return_value = io.BytesIO(json.dumps(record).encode("utf-8"))
                self.assertFalse(pdfmd.install_extra("ghostscript", assume_yes=True))
            self.assertIn("no checked 32-bit", self.output.getvalue())
            self.assertIn("unexpected Ghostscript release URL", self.output.getvalue())
        self.download.assert_not_called()
        self.run_command.assert_not_called()

    def test_ghostscript_rejects_a_failed_download(self):
        asset = ("gs10060w64.exe", "https://github.com/ArtifexSoftware/ghostpdl-downloads/"
                 "releases/download/gs10060/gs10060w64.exe", "ab" * 32)
        self.http.side_effect = [io.BytesIO(b"corrupt installer")]
        with mock.patch.object(sys, "platform", "win32"), mock.patch("platform.machine", return_value="AMD64"), \
                mock.patch.object(pdfmd, "release_asset_matching", return_value=asset):
            self.assertFalse(pdfmd.install_extra("ghostscript", assume_yes=True))
        self.assertIn("SHA-256 mismatch", self.output.getvalue())
        self.run_command.assert_not_called()

    def test_manager_failure_is_explained_and_no_other_installer_runs(self):
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("pdfmd_log.result_event") as event:
            self.which.side_effect = None
            self.which.return_value = None
            self.assertIn("Requires brew on PATH", table("qpdf"))
            self.assertFalse(pdfmd.install_extra(pdfmd.install_kind("qpdf"), assume_yes=True))
            self.run_command.assert_not_called()
            self.which.return_value = "brew"
            self.run_command.return_value.returncode = 1
            self.assertFalse(pdfmd.install_extra("qpdf", assume_yes=True))
            self.run_command.assert_called_once()
            self.assertIn("pdf-tool-install", [call.args[2] for call in event.call_args_list])
        self.download.assert_not_called()
