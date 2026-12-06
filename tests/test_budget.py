"""Size budgets: --max-asset-mb and --max-output-mb (v3.26.18)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import struct
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
from test_document_limits import LimitProject  # noqa: E402
from pandoc_support import PANDOC_VERSION, needs_pandoc  # noqa: E402
from env_support import can_symlink  # noqa: E402

PANDOC_OK = PANDOC_VERSION >= (3, 1, 3)


def big_png(size: int = 1000) -> bytes:
    """A valid PNG of about 3 MB (uncompressed random pixels), which LaTeX reads too."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + os.urandom(size * 3) for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 0)) + chunk(b"IEND", b""))


class Resolution(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-budget-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        for variable in ("PDFMD_MAX_ASSET_MB", "PDFMD_MAX_OUTPUT_MB"):
            os.environ.pop(variable, None)
            self.addCleanup(os.environ.pop, variable, None)

    def test_no_budget_by_default_then_the_document_then_the_command_line(self):
        document = self.directory / "d.md"
        document.write_text("---\ntitle: T\n---\n\nText\n", encoding="utf-8")
        self.assertEqual(pdfmd.resolve_budget(document, []), (None, None))
        document.write_text("---\ntitle: T\npdfmd-options:\n  max-asset-mb: 5\n  max-output-mb: 0.5\n---\n\nText\n", encoding="utf-8")
        self.assertEqual(pdfmd.resolve_budget(document, []), (5.0, 0.5))
        os.environ["PDFMD_MAX_ASSET_MB"] = "2"
        self.assertEqual(pdfmd.resolve_budget(document, []), (2.0, 0.5))
        os.environ["PDFMD_MAX_ASSET_MB"] = "0"                           # 0 on the command line: off, whatever the document says
        self.assertEqual(pdfmd.resolve_budget(document, []), (None, 0.5))

    def test_budget_scans_confine_reference_images_before_probing(self):
        from pdfmd_config.limits import scope

        project = self.directory / "project"
        parts = project / "parts"
        parts.mkdir(parents=True)
        document = project / "doc.md"
        document.write_text("# Report\n", encoding="utf-8")
        part = parts / "chapter.md"
        outside = self.directory / "outside.png"
        inside = project / "inside.png"
        output = project / "doc.html"
        for target in (outside, inside, output):
            target.write_bytes(b"\0" * (2 * 1048576))
        text = b"> > ![outside][a] ![inside][b]\r\n\r\n[a]: ../../outside.png\r\n[b]: ../inside.png\r\n"
        excluded = {outside}
        if can_symlink():
            link = parts / "link.png"
            link.symlink_to(outside)
            excluded.add(link)
            text += b"\r\n![link][c]\r\n\r\n[c]: link.png\r\n"
        part.write_bytes(text)
        stat = Path.stat
        for check, arguments in ((pdfmd.check_asset_budget, ([part], document, [])),
                                 (pdfmd.check_output_budget, (output, [part], document, []))):
            with self.subTest(check=check.__name__):
                probed = []

                def watch(path, *args, **kwargs):
                    normal = Path(os.path.abspath(path))
                    if normal == inside or normal in excluded:
                        probed.append(normal)
                    return stat(path, *args, **kwargs)

                with scope(), mock.patch.dict(os.environ, {"PDFMD_MAX_ASSET_MB": "1", "PDFMD_MAX_OUTPUT_MB": "1"}), \
                        mock.patch.object(Path, "stat", watch), mock.patch("sys.stderr") as stderr:
                    check(*arguments)
                self.assertIn(inside, probed)
                self.assertTrue(excluded.isdisjoint(probed), probed)
                notes = str(stderr.write.call_args_list)
                self.assertIn("Point its definition at a file inside the document folder", notes)
                self.assertIn("inside.png is 2.0 MB" if check == pdfmd.check_asset_budget
                              else "largest images:", notes)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="pdfmd-budget-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        (self.directory / "big.png").write_bytes(big_png())
        (self.directory / "small.png").write_bytes(bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8ffff3f0005fe02fe"
            "a735810000000049454e44ae426082"))

    def run_pdfmd(self, *arguments: str) -> subprocess.CompletedProcess:
        environment = {**os.environ, "PDFMD_CONFIG": "", "XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"], "PDFMD_NO_PROMPT": "1"}
        for variable in ("PDFMD_STRICT", "PDFMD_MAX_ASSET_MB", "PDFMD_MAX_OUTPUT_MB"):
            environment.pop(variable, None)
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), *arguments], capture_output=True, text=True,
                              encoding="utf-8", cwd=self.directory, env=environment)

    def write(self, name: str, text: str) -> None:
        (self.directory / name).write_text(text, encoding="utf-8")

    def test_check_reports_the_image_only_when_a_budget_is_set(self):
        self.write("a.md", "---\ntitle: T\n---\n\n![big](big.png) ![small](small.png)\n")
        self.assertIn("no problems", self.run_pdfmd("a.md", "--check").stdout)
        done = self.run_pdfmd("a.md", "--check", "--max-asset-mb", "1")
        self.assertIn("a.md:5: warning: big.png is 2.9 MB, over the 1.0 MB budget  [asset-large]", done.stdout)
        self.assertNotIn("small.png", done.stdout)
        self.assertEqual(self.run_pdfmd("a.md", "--check", "--max-asset-mb", "1", "--strict").returncode, 1)

    @needs_pandoc(3, 1, 3)
    def test_the_build_names_the_image_before_it_starts(self):
        self.write("a.md", "---\ntitle: T\n---\n\n![big](big.png)\n")
        plain = self.run_pdfmd("a.md", "-t", "html")
        self.assertNotIn("budget", plain.stdout + plain.stderr)
        done = self.run_pdfmd("a.md", "-t", "html", "--max-asset-mb", "1")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("big.png is 2.9 MB, over the 1 MB asset budget", done.stdout + done.stderr)
        strict = self.run_pdfmd("a.md", "-t", "html", "--max-asset-mb", "1", "--strict")
        self.assertEqual(strict.returncode, 1)
        self.assertTrue((self.directory / "a.html").is_file())              # the output is kept

    @needs_pandoc(3, 1, 3)
    def test_the_document_sets_the_budget_and_zero_turns_it_off(self):
        self.write("a.md", "---\ntitle: T\npdfmd-options:\n  max-asset-mb: 1\n---\n\n![big](big.png)\n")
        first = self.run_pdfmd("a.md", "-t", "html")
        self.assertIn("asset budget", first.stdout + first.stderr)
        off = self.run_pdfmd("a.md", "-t", "html", "--max-asset-mb", "0")
        self.assertNotIn("asset budget", off.stdout + off.stderr)

    @needs_pandoc(3, 1, 3)
    def test_the_output_budget_names_the_largest_images(self):
        self.write("a.md", "---\ntitle: T\n---\n\n![big](big.png)\n")
        small = self.run_pdfmd("a.md", "-t", "html", "--max-output-mb", "1")
        self.assertNotIn("output budget", small.stdout + small.stderr)         # the HTML only points at the image
        done = self.run_pdfmd("a.md", "-t", "html", "--self-contained", "--max-output-mb", "1")
        self.assertRegex(done.stdout + done.stderr,
                         r"a\.html is \d+\.\d MB, over the 1 MB output budget.*largest images: big\.png 2\.9 MB")

    @needs_pandoc(3, 1, 3)
    def test_a_batch_with_workers_gets_the_budget(self):
        folder = self.directory / "batch"
        folder.mkdir()
        shutil.copy(self.directory / "big.png", folder / "big.png")
        (folder / "one.md").write_text("---\ntitle: One\n---\n\n![big](big.png)\n", encoding="utf-8")
        (folder / "two.md").write_text("---\ntitle: Two\n---\n\nNo images.\n", encoding="utf-8")
        done = self.run_pdfmd("batch", "-b", "-j", "2", "-t", "html", "--max-asset-mb", "1", "--strict")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertRegex(done.stdout, r"(?m)^FAIL  batch[\\/]one\.md")
        self.assertRegex(done.stdout, r"(?m)^OK    batch[\\/]two\.md")

    @unittest.skipUnless(shutil.which("lualatex") and PANDOC_OK, "needs Pandoc and lualatex")
    def test_a_section_of_parts_and_a_report_say_it_once(self):
        scaffold = self.directory / "book"
        (scaffold / "parts").mkdir(parents=True)
        shutil.copy(self.directory / "big.png", scaffold / "big.png")
        (scaffold / "book.md").write_text("---\ntitle: B\npdfmd-options:\n  parts: auto\n---\n", encoding="utf-8")
        (scaffold / "parts" / "10-intro.md").write_text("# Intro\n\nSee [methods](#methods).\n", encoding="utf-8")
        (scaffold / "parts" / "20-methods.md").write_text("# Methods\n\n![big](../big.png)\n", encoding="utf-8")
        for arguments in (("book/book", "-e", "lualatex"), ("book/book", "--section", "methods", "-e", "lualatex")):
            done = self.run_pdfmd(*arguments, "--max-asset-mb", "1", "--max-output-mb", "0.001")
            text = done.stdout + done.stderr
            self.assertEqual(done.returncode, 0, text)
            self.assertEqual(text.count("asset budget"), 1, (arguments, text))      # the label scan builds it again, silently
            self.assertRegex(text, r"book(\.methods)?\.pdf is \d+\.\d MB, over the 0\.001 MB output budget")
        folder = self.directory / "rr"
        folder.mkdir()
        shutil.copy(self.directory / "big.png", folder / "big.png")
        (folder / "a.md").write_text("---\ntitle: A\nchapter: 1\n---\n\n# A\n\n![big](big.png)\n", encoding="utf-8")
        (folder / "b.md").write_text("---\ntitle: B\nchapter: 2\n---\n\n# B\n\nText\n", encoding="utf-8")
        done = self.run_pdfmd("rr", "-r", "-o", "r.pdf", "-e", "lualatex", "--max-asset-mb", "1", "--max-output-mb", "0.001")
        text = done.stdout + done.stderr
        self.assertEqual(done.returncode, 0, text)
        self.assertEqual(text.count("asset budget"), 1, text)
        self.assertIn("r.pdf is", text)
        strict = self.run_pdfmd("rr", "-r", "-o", "r.pdf", "-e", "lualatex", "--max-asset-mb", "1", "--strict")
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        self.assertRegex(strict.stdout, r"FAIL  REPORT")


class AssetLimit(LimitProject):
    def test_global_size_budgets_use_the_smallest_positive_values(self):
        install = self.root / "install.yaml"
        install.write_text("options: {max-asset-mb: 9, max-output-mb: 0}\n", encoding="utf-8")
        self.configure("{max-asset-mb: 2, max-output-mb: 1}")
        self.put("{}")
        with mock.patch.dict(os.environ, self.env), \
                mock.patch("pdfmd_config.install_config_path", return_value=install):
            self.assertEqual(pdfmd.resolve_budget(self.source, []), (2, 1))

    def test_authorisation_is_required_to_remove_the_budget(self):
        self.assert_policy("max-asset-mb", "{max-asset-mb: 2}", "{max-asset-mb: 1}",
                           "{max-asset-mb: 0}", (2, 1, None),
                           lambda: pdfmd.resolve_budget(self.source, [])[0])

    def test_build_keeps_the_cli_ceiling(self):
        self.put("{max-asset-mb: 20}")
        self.assert_clamped_build("max-asset-mb", "--max-asset-mb", "2")


class OutputLimit(LimitProject):
    def test_authorisation_is_required_to_remove_the_budget(self):
        self.assert_policy("max-output-mb", "{max-output-mb: 2}", "{max-output-mb: 1}",
                           "{max-output-mb: 0}", (2, 1, None),
                           lambda: pdfmd.resolve_budget(self.source, [])[1])

    def test_build_keeps_the_cli_ceiling(self):
        self.put("{max-output-mb: 20}")
        self.assert_clamped_build("max-output-mb", "--max-output-mb", "2")


if __name__ == "__main__":
    unittest.main()
