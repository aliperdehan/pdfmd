"""v3.29.23: a spreadsheet as the data of a `.csv` block: `::: {.csv file="results.xlsx" sheet="Run 2"}`."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_tables import sheets  # noqa: E402
import pdfmd  # noqa: E402

try:
    import openpyxl
except ImportError:                                           # pragma: no cover
    openpyxl = None

PANDOC = shutil.which("pandoc")


@unittest.skipIf(openpyxl is None, "needs openpyxl")
class Reading(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        book = openpyxl.Workbook()
        first = book.active
        first.title = "Data"
        first.append(["name", "value", "when"])
        first.append(["a, b", 1.0, datetime.date(2026, 1, 2)])
        first.append(["c", 'x"y', 2.5])
        first.append([None, None, None])
        second = book.create_sheet("Second")
        second.append(["p", "q"])
        second.append([1, 2])
        self.file = self.root / "t.xlsx"
        book.save(self.file)

    def test_the_first_sheet_is_the_default_values_not_formats(self):
        self.assertEqual(sheets.to_csv(self.file), 'name,value,when\n"a, b",1,2026-01-02\nc,"x""y",2.5\n')

    def test_a_sheet_by_name_or_number(self):
        self.assertEqual(sheets.to_csv(self.file, "Second"), "p,q\n1,2\n")
        self.assertEqual(sheets.to_csv(self.file, "2"), "p,q\n1,2\n")

    def test_an_unknown_sheet_names_the_ones_there_are(self):
        with self.assertRaises(sheets.SheetError) as raised:
            sheets.to_csv(self.file, "Nope")
        self.assertIn("Data, Second", str(raised.exception))

    def test_the_csv_is_cached_by_content_and_sheet(self):
        cache = self.root / "cache"
        one = sheets.cached_csv(self.file, None, cache)
        self.assertEqual(one, sheets.cached_csv(self.file, None, cache))
        self.assertNotEqual(one, sheets.cached_csv(self.file, "Second", cache))
        self.assertEqual(one.read_text(encoding="utf-8").splitlines()[0], "name,value,when")

    def test_pandas_reads_it_too(self):
        try:
            import pandas  # noqa: F401
        except ImportError:
            self.skipTest("needs pandas")
        self.assertEqual(sheets._with_pandas(self.file, None), 'name,value,when\n"a, b",1,2026-01-02\nc,"x""y",2.5\n')

    def test_blank_cells_in_each_python_reader(self):
        book = openpyxl.Workbook()
        book.active.append(["name", "blank", "value"])
        book.active.append(["x", None, 2])
        book.save(self.file)
        expected = "name,blank,value\nx,,2\n"
        self.assertEqual(sheets._with_openpyxl(self.file, None), expected)
        try:
            import pandas  # noqa: F401
        except ImportError:
            self.skipTest("needs pandas")
        self.assertEqual(sheets._with_pandas(self.file, None), expected)

    def test_a_file_nothing_can_read_says_what_to_install(self):
        broken = self.root / "b.xlsx"
        broken.write_bytes(b"not a zip")
        with unittest.mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": ""}), \
             unittest.mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", 30), \
             unittest.mock.patch.object(pdfmd, "resolve_soffice", return_value=None):
            with self.assertRaises(sheets.SheetError) as raised:
                sheets.to_csv(broken)
        self.assertIn("Install openpyxl", str(raised.exception))


class Names(unittest.TestCase):
    def test_suffixes(self):
        for name in ("a.xlsx", "A.XLSM", "b.xls", "c.ods"):
            self.assertTrue(sheets.is_spreadsheet(name), name)
        for name in ("a.csv", "b.tsv", "c.xlsx.bak", "d"):
            self.assertFalse(sheets.is_spreadsheet(name), name)


@unittest.skipUnless(PANDOC, "needs Pandoc")
class SheetMap(unittest.TestCase):
    def test_lua_discards_a_map_with_invalid_keys_values_or_paths(self):
        from pdfmd_lua import path as lua_filter

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cache = root / "sheets"
            cache.mkdir()
            outside = root / "outside.csv"
            outside.write_text("name,value\nOUTSIDEFIXTURE,42\n", encoding="utf-8")
            inside = cache / "inside.csv"
            inside.write_text("name,value\nINSIDEFIXTURE,12\n", encoding="utf-8")
            target = cache / "map.json"
            payloads = (
                (["not a mapping"], False),
                ({"t.xlsx|": ["not a path"]}, False),
                ({"t.xlsx|": outside.as_posix()}, False),
                ({"t.xlsx|": inside.as_posix()}, True),
            )
            for payload, valid in payloads:
                with self.subTest(payload=payload):
                    content = json.dumps(payload).encode("utf-8")
                    target.write_bytes(content)
                    done = subprocess.run(
                        [PANDOC, "-f", "markdown", "-t", "html", "--lua-filter", str(lua_filter("csv_table")),
                         "-V", f"pdfmd-sheet-map={target}", "-V", f"pdfmd-sheet-root={cache}",
                         "-V", f"pdfmd-sheet-map-sha1={hashlib.sha1(content).hexdigest()}"],
                        cwd=root, input='::: {.csv file="t.xlsx"}\n:::\n', capture_output=True,
                        encoding="utf-8", timeout=30)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertNotIn("OUTSIDEFIXTURE", done.stdout)
                    self.assertEqual("INSIDEFIXTURE" in done.stdout, valid)

    def test_document_map_cannot_select_a_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "project"
            project.mkdir()
            (root / "outside.csv").write_text("name,number\nUnrelated data,12\n", encoding="utf-8")
            document = project / "d.md"
            document.write_text('---\npdfmd-sheet-map: {"t.xlsx|": ../outside.csv}\n---\n\n'
                                '::: {.csv file="t.xlsx"}\n:::\n', encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "d.md", "-o", "d.html"],
                                  cwd=project, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertNotIn("Unrelated data", (project / "d.html").read_text(encoding="utf-8"))
            self.assertIn("pdfmd-sheet-map is internal", done.stderr)


class LibreOfficeFallback(unittest.TestCase):
    def test_disabled_fallback_reports_why_without_launching(self):
        for environment, timeout in (("1", 30), ("", 0)):
            with self.subTest(environment=environment, timeout=timeout), \
                 unittest.mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": environment}), \
                 unittest.mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", timeout), \
                 unittest.mock.patch.object(shutil, "which", return_value="soffice"), \
                 unittest.mock.patch.object(sheets, "_with_pandas", side_effect=ImportError), \
                 unittest.mock.patch.object(subprocess, "Popen", side_effect=AssertionError("launched soffice")) as launch:
                with self.assertRaises(sheets.SheetError) as raised:
                    sheets.to_csv(Path("fixture.ods"))
                launch.assert_not_called()
                self.assertIn("LibreOffice is turned off", str(raised.exception))

    def test_fallback_uses_the_build_timeout(self):
        with unittest.mock.patch.dict(os.environ, {"PDFMD_NO_SOFFICE": ""}), \
             unittest.mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", 7), \
             unittest.mock.patch.object(pdfmd, "resolve_soffice", return_value="soffice"), \
             unittest.mock.patch.object(sheets, "_with_pandas", side_effect=ImportError), \
             unittest.mock.patch.object(subprocess, "Popen") as launch:
            process = launch.return_value
            process.communicate.return_value = ("", "Fixture failure")
            process.returncode = 1
            with self.assertRaisesRegex(sheets.SheetError, "Fixture failure"):
                sheets.to_csv(Path("fixture.ods"))
            process.communicate.assert_called_once_with(timeout=7)


@unittest.skipUnless(PANDOC and openpyxl is not None, "needs Pandoc and openpyxl")
class Build(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        book = openpyxl.Workbook()
        first = book.active
        first.title = "Data"
        first.append(["name", "value"])
        first.append(["alpha", 1.5])
        first.append(["beta", 2])
        second = book.create_sheet("Second")
        second.append(["p", "q"])
        second.append(["x", "y"])
        book.save(self.root / "t.xlsx")
        self.env = {**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}

    def run_pdfmd(self, text: str, *args: str) -> subprocess.CompletedProcess:
        (self.root / "d.md").write_text("---\ntitle: T\n---\n\n" + text, encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "d.md", "--no-stamp", *args], cwd=self.root, env=self.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=300)

    def test_a_sheet_becomes_a_table(self):
        done = self.run_pdfmd('::: {.csv file="t.xlsx"}\n:::\n\n::: {.csv file="t.xlsx" sheet="Second"}\n:::\n', "--to", "gfm", "-o", "o.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (self.root / "o.md").read_text(encoding="utf-8")
        self.assertIn("| alpha | 1.5   |", text)
        self.assertIn("| x   | y   |", text)

    def test_invalid_cache_map_is_replaced_with_the_checked_sheet_paths(self):
        cache = self.root / "cache"
        self.env.update(XDG_CACHE_HOME=str(cache), LOCALAPPDATA=str(cache))
        document = '::: {.csv file="t.xlsx"}\n:::\n'
        args = ("-o", "o.html", "--rewrite")
        done = self.run_pdfmd(document, *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        maps = list(cache.rglob("sheets/maps/*.json"))
        self.assertEqual(len(maps), 1)
        target = maps[0]
        good = json.loads(target.read_text(encoding="utf-8"))
        outside = self.root / "outside.csv"
        outside.write_text("name,value\nOUTSIDEFIXTURE,42\n", encoding="utf-8")
        for payload in ({"t.xlsx|": outside.as_posix()}, {"t.xlsx|": ["wrong type"]}):
            with self.subTest(payload=payload):
                target.write_text(json.dumps(payload), encoding="utf-8")
                done = self.run_pdfmd(document, *args)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                body = (self.root / "o.html").read_text(encoding="utf-8")
                self.assertNotIn("OUTSIDEFIXTURE", body)
                self.assertIn("alpha", body)
                self.assertEqual(json.loads(target.read_text(encoding="utf-8")), good)

    def test_a_missing_spreadsheet_is_a_warning_and_an_empty_block(self):
        done = self.run_pdfmd('::: {.csv file="gone.xlsx"}\n:::\n', "--to", "gfm", "-o", "o.md")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("gone.xlsx: no such file", done.stderr)
        self.assertIn("is a spreadsheet pdfmd did not convert", done.stdout + done.stderr)

    def test_outside_spreadsheet_needs_the_tool_path_permission(self):
        parent = self.root
        self.root = parent / "project"
        self.root.mkdir()
        source = '::: {.csv file="../t.xlsx"}\n:::\n'
        done = self.run_pdfmd(source, "-o", "d.html")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("alpha", (self.root / "d.html").read_text(encoding="utf-8"))
        self.assertIn("--allow-document-limits tool-paths", done.stderr)
        done = self.run_pdfmd(source, "-o", "d.html", "--rewrite", "--allow-document-limits", "tool-paths")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("alpha", (self.root / "d.html").read_text(encoding="utf-8"))

    def test_expand_tables_reads_a_sheet_too(self):
        (self.root / "d.md").write_text('---\ntitle: T\n---\n\n::: {.csv file="t.xlsx"}\n:::\n', encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "--expand-tables", "d.md"], cwd=self.root, env=self.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("alpha", (self.root / "d.md").read_text(encoding="utf-8") + done.stdout)


if __name__ == "__main__":
    import unittest.mock  # noqa: F401
    unittest.main()
