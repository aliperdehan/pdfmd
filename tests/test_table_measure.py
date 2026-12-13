"""Opt-in column measurements use the build's writer, engine and page setup."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from env_support import can_symlink  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402

TEXT = """---
pdfmd-options:
  column-estimate: measure
  stamp: off
---

| A | B |
|---|---|
| iiiiiiiiii iiiiiiiiii iiiiiiiiii | WWWWWWWWWW WWWWWWWWWW WWWWWWWWWW |
| `\\rule{20pt}{1pt}`{=latex} | fixed width |
"""

INLINE_CODE = """---
pdfmd-options: {column-estimate: measure, stamp: off}
---

| Phrase | Longest segment | Identifier |
|---|---|---|
| **`read configuration twice`** | **`configuration`** | `cached_configuration_revision` |
"""

CODE_LAYOUT = """---
geometry: textwidth=450pt
pdfmd-options: {column-widths: force, column-estimate: measure, stamp: off}
---

| Signal | Inspect | Explanation |
|-------------|----------|---------------------|
| Local and remote catalogues disagree | A copy of the local manifest | Refresh the local catalogue before asking the operator to restore the latest backup. |
| Stale copy | Recorded revision number | Compare the recorded revision with the manifest and repeat the export once they agree. |
| `the current configuration file could not be found` | Settings in the active runner | Read the runner settings and check if the file moved when the workspace was restored. |
| Blank status | Log from the previous attempt | Find the last completed step in the process log and verify its write permission. |
| Timeout | Jobs still active in the queue | Let active jobs finish, then check for a slow step in the queue before retrying. |
| Retry | Most recent complete result | Publish the new report once the last result is complete and the checks have passed. |
"""


class Settings(unittest.TestCase):
    def test_config_reaches_filter(self):
        with mock.patch.object(pdfmd, "config_options", return_value={"column-estimate": " Measure "}):
            self.assertIn("pdfmd-column-estimate=measure", pdfmd.width_filter_args(Path("f.lua")))


class Fallbacks(unittest.TestCase):
    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_measurement_does_not_replace_conflicting_asset(self):
        self.check_asset_conflict(False)

    @unittest.skipUnless(shutil.which("pandoc") and can_symlink(), "needs Pandoc and permission to create symlinks")
    def test_measurement_does_not_follow_asset_symlink(self):
        self.check_asset_conflict(True)

    def check_asset_conflict(self, link):
        import hashlib
        from io import StringIO
        from pdfmd_tables.measure import prepare
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source = root / "doc.md"
            source.write_text(TEXT + "| ![](tiny.png) | text |\n", encoding="utf-8")
            data = b"\x89PNG\r\n\x1a\nsample"
            (root / "tiny.png").write_bytes(data)
            assets = root / "column-measure" / "assets"
            assets.mkdir(parents=True)
            name = assets / (hashlib.sha1(data).hexdigest() + ".png")
            target = root / "unrelated" if link else name
            target.write_bytes(b"untouched")
            if link:
                name.symlink_to(target)
            for engine in ("typst", "xelatex"):
                with self.subTest(engine=engine), mock.patch.object(pdfmd, "cache_root", return_value=root), \
                        mock.patch.object(pdfmd, "which", return_value=sys.executable), \
                        contextlib.redirect_stderr(StringIO()) as err:
                    command = ["pandoc", str(source), "-V", "pdfmd-column-estimate=measure"]
                    self.assertEqual(prepare(command, engine, [source], [], root), command)
                    self.assertEqual(target.read_bytes(), b"untouched")
                    self.assertIn("occupied", err.getvalue())

    def test_rejected_pandoc_dump_falls_back_in_a_structured_build(self):
        from pdfmd_base import RESULT_LISTENER
        from pdfmd_tables.measure import prepare

        with tempfile.TemporaryDirectory(prefix="pdfmd-measure-rejected-") as folder:
            root = Path(folder)
            source = root / "doc.md"
            source.write_text(TEXT, encoding="utf-8")
            stand_in = root / "pandoc.py"
            stand_in.write_text("import sys\nprint('measurement options rejected', file=sys.stderr)\nsys.exit(22)\n",
                                encoding="utf-8")
            command = ["pandoc", str(source)]
            events = mock.Mock()
            token = RESULT_LISTENER.set(events)
            try:
                with mock.patch.object(pdfmd, "which", return_value=sys.executable), mock.patch.object(
                        pdfmd, "cache_root", return_value=root), mock.patch(
                        "pdfmd_engines.memory.run", side_effect=lambda cmd, **kw: subprocess.run(
                            [sys.executable, str(stand_in), *cmd[1:]], **kw)) as run:
                    state = {}
                    for _ in range(2):
                        self.assertEqual(prepare(command, "xelatex", [source], [], root, state=state), command)
                self.assertEqual(run.call_count, 1)
            finally:
                RESULT_LISTENER.reset(token)
            diagnostics = [call.args[2:4] for call in events.call_args_list
                           if call.args[:2] == ("diagnostic", "warning")]
            self.assertEqual(diagnostics, [("column-measure-failed",
                "WARN  column-estimate: measurement failed (measurement options rejected); using count")])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_measurement_pandoc_refuses_over_cap_headers(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from pdfmd_tables.measure import prepare

        pandoc = shutil.which("pandoc")
        with tempfile.TemporaryDirectory(prefix="pdfmd-measure-headers-") as folder:
            root = Path(folder)
            source = root / "doc.md"
            header = root / "extra.tex"
            local = root / "local.tex"
            source.write_text("---\npdfmd-options: {column-estimate: measure, header-max-kib: 1}\n"
                              "pdfmd-header-file-1: extra.tex\npdfmd-header-file-2: local.tex\n"
                              "---\n\nText.\n", encoding="utf-8")
            header.write_text("% Header over cap\n" * 100, encoding="utf-8")
            local.write_text("% Header under cap\n", encoding="utf-8")
            from pdfmd_tex.inputs import document_header_paths, header_max_kib
            payload = json.dumps({"files": document_header_paths(source, [source], []),
                                  "max_kib": header_max_kib(source, [])})
            command = [pandoc, str(source), "-V", "pdfmd-document-headers=" + payload]
            run_pandoc = subprocess.run
            outputs = []

            def capture(cmd, **kwargs):
                result = run_pandoc(cmd, **kwargs)
                if "pdfmd-measure-role=dump" in cmd:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    outputs.append(Path(cmd[cmd.index("-o") + 1]).read_text(encoding="utf-8"))
                return result

            with mock.patch.object(pdfmd, "which", return_value=sys.executable), mock.patch.object(
                    pdfmd, "cache_root", return_value=root), mock.patch.object(subprocess, "run", side_effect=capture), \
                    redirect_stderr(StringIO()) as warnings:
                self.assertEqual(prepare(command, "xelatex", [source], [], root), command)
            self.assertEqual(len(outputs), 1)
            self.assertIn("Header under cap", outputs[0])
            self.assertNotIn("Header over cap", outputs[0])
            self.assertIn("exceeds header-max-kib", warnings.getvalue())

    def test_count_and_disabled_measure_do_no_extra_work(self):
        from pdfmd_tables.measure import prepare
        with mock.patch.object(pdfmd, "first_pdfmd_option", return_value="count"), mock.patch(
                "pdfmd_tables.measure.run") as run:
            with tempfile.TemporaryDirectory(prefix="pdfmd-count-gate-") as folder:
                source = Path(folder) / "plain.md"
                source.write_text("plain text", encoding="utf-8")
                self.assertEqual(prepare(["pandoc"], "xelatex", [source], [], ROOT), ["pandoc"])
            self.assertEqual(run.call_count, 0)
        with mock.patch("pdfmd_tables.measure.requested") as gate:
            prepare(["pandoc"], "xelatex", [Path(__file__)], [], ROOT, enabled=False)
            gate.assert_not_called()

    def test_exports_and_other_writers_note_once_without_an_engine(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from pdfmd_tables.measure import prepare
        for engine, export in (("latex", True), ("typst", True), ("docx", True), ("odt", True),
                               ("html", True), ("epub", True), ("weasyprint", False)):
            with self.subTest(engine=engine), mock.patch("pdfmd_tables.measure.requested", return_value=True), mock.patch(
                    "pdfmd_tables.measure.run") as run, redirect_stderr(StringIO()) as out:
                self.assertEqual(prepare(["pandoc"], engine, [Path(__file__)], [], ROOT, export=export), ["pandoc"])
                self.assertEqual(out.getvalue().count("NOTE  column-estimate"), 1)
                self.assertIn("using count", out.getvalue())
                run.assert_not_called()

    def test_failed_measurement_keeps_the_build_command_and_names_cause(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from pdfmd_tables.measure import prepare
        with mock.patch("pdfmd_tables.measure.requested", return_value=True), mock.patch.object(
                pdfmd, "which", return_value=sys.executable), mock.patch("pdfmd_tables.measure.run", return_value=
                subprocess.CompletedProcess([], 1, "", "error: bad measurement")), redirect_stderr(StringIO()) as out:
            state = {}
            for _ in range(2):
                self.assertEqual(prepare(["pandoc"], "xelatex", [Path(__file__)], [], ROOT, state=state), ["pandoc"])
        self.assertEqual(out.getvalue().count("WARN  column-estimate"), 1)
        self.assertIn("bad measurement", out.getvalue())

    def test_typst_failure_warns_once_even_without_a_diagnostic(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from pdfmd_tables.measure import prepare
        with mock.patch("pdfmd_tables.measure.requested", return_value=True), mock.patch.object(
                pdfmd, "which", return_value=sys.executable), mock.patch("pdfmd_tables.measure.run", return_value=
                subprocess.CompletedProcess([], 1, "", "  \n")), redirect_stderr(StringIO()) as out:
            state = {}
            for _ in range(2):
                self.assertEqual(prepare(["pandoc"], "typst", [Path(__file__)], [], ROOT, state=state), ["pandoc"])
        self.assertEqual(out.getvalue().count("WARN  column-estimate"), 1)
        self.assertIn("measurement Pandoc: no diagnostic", out.getvalue())

    def test_typst_scratch_and_images_follow_the_document_across_drives(self):
        from pdfmd_tables.measure import prepare

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            doc = root / "document"
            doc.mkdir()
            source = doc / "page.md"
            source.write_text(TEXT, encoding="utf-8")
            captured = {}

            def run(command, *args):
                if "-o" in command:
                    path = Path(command[command.index("-o") + 1])
                    captured["source"] = path
                    captured["assets"] = Path(next(word.split("=", 1)[1] for word in command
                                                   if word.startswith("pdfmd-measure-assets=")))
                    assets = captured["assets"]
                    image = assets.as_posix()[len(assets.drive):] + "/content.png"
                    path.write_text(f'#image("{image}") #metadata(()) <pdfmd-measure>', encoding="utf-8")
                    return subprocess.CompletedProcess(command, 0, "", "")
                self.assertNotIn("queried", captured)
                captured["queried"] = True
                self.assertIn(str(captured["source"]), command)
                self.assertTrue(captured["assets"].is_dir())
                records = [{"kind": "T", "table": 1, "line": 100, "inset": 1, "gutter": 1, "sep": 2},
                           {"kind": "C", "table": 1, "row": 1, "col": 1, "width": 8}]
                return subprocess.CompletedProcess(command, 0, json.dumps(records), "")

            with mock.patch("pdfmd_tables.measure.different_drive", return_value=True), \
                    mock.patch.object(pdfmd, "cache_root", return_value=root / "cache"), \
                    mock.patch.object(pdfmd, "which", return_value=sys.executable), \
                    mock.patch("pdfmd_tables.measure.run", side_effect=run):
                result = prepare(["pandoc", "--pdf-engine=typst"], "typst", [source], [], doc)
                self.assertEqual(prepare(["pandoc", "--pdf-engine=typst"], "typst", [source], [], doc), result)
            self.assertTrue(any(word.startswith("pdfmd-column-measurements=") for word in result))
            self.assertEqual(captured["source"].parent.parent, doc)
            self.assertTrue(captured["assets"].is_relative_to(captured["source"].parent))
            self.assertFalse(captured["source"].parent.exists())

    def test_typst_query_failure_keeps_count_and_names_the_engine_cause(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from pdfmd_tables.measure import prepare
        with tempfile.TemporaryDirectory(prefix="pdfmd-query-failure-") as folder:
            def run(command, *args):
                if "-o" in command:
                    Path(command[command.index("-o") + 1]).write_text("#metadata(()) <pdfmd-measure>", encoding="utf-8")
                    return subprocess.CompletedProcess(command, 0, "", "")
                return subprocess.CompletedProcess(command, 1, "", "error: font unavailable")
            with mock.patch("pdfmd_tables.measure.requested", return_value=True), mock.patch.object(
                    pdfmd, "which", return_value=sys.executable), mock.patch.object(
                    pdfmd, "cache_root", return_value=Path(folder)), mock.patch(
                    "pdfmd_tables.measure.run", side_effect=run) as invoked, redirect_stderr(StringIO()) as out:
                command = ["pandoc", "--pdf-engine=typst", "--pdf-engine-opt=--font-path=fonts"]
                state = {}
                for _ in range(2):
                    self.assertEqual(prepare(command, "typst", [Path(__file__)], [], ROOT, state=state), command)
            self.assertEqual(invoked.call_count, 2)
            query = invoked.call_args.args[0]
            self.assertIn("query", query)
            self.assertIn("--font-path=fonts", query)
            self.assertEqual(out.getvalue().count("WARN  column-estimate"), 1)
            self.assertIn("measurement typst: error: font unavailable", out.getvalue())

    def test_measurement_pandoc_receives_the_resolved_heap_cap(self):
        from pdfmd_engines import memory
        from pdfmd_tables.measure import prepare

        with tempfile.TemporaryDirectory(prefix="pdfmd-measure-heap-") as folder:
            root = Path(folder)
            source = root / "doc.md"
            source.write_text(TEXT.replace("  stamp: off", "  pandoc-memory: 128m"), encoding="utf-8")
            command = ["pandoc", str(source)]
            failed = subprocess.CompletedProcess(command, 1, "", "pandoc: heap overflow")
            with memory.scope(), mock.patch.object(pdfmd, "which", return_value=sys.executable), mock.patch.object(
                    pdfmd, "cache_root", return_value=root), mock.patch.object(subprocess, "run", return_value=failed) as run:
                memory.set_limit(source, [])
                self.assertEqual(prepare(command, "xelatex", [source], [], root), command)
            invoked = next(call.args[0] for call in run.call_args_list if "pdfmd-measure-role=dump" in call.args[0])
            self.assertEqual(invoked[-3:], ["+RTS", "-M128m", "-RTS"])

    def test_dump_preserves_filter_order_and_engine_options_are_separate(self):
        from pdfmd_tables.measure import dump_command, engine_options
        width = Path("width.lua")
        command = ["pandoc", "input.md", "--lua-filter", str(width), "--lua-filter", "after.lua",
                   "--pdf-engine=xelatex", "--pdf-engine-opt=-shell-escape", "-o", "old.pdf"]
        dumped = dump_command(command, Path("measure.tex"), width)
        self.assertLess(dumped.index(str(width)), dumped.index("after.lua"))
        self.assertNotIn("old.pdf", dumped)
        self.assertNotIn("--pdf-engine=xelatex", dumped)
        self.assertEqual(engine_options(command), ["-shell-escape"])

    def test_office_collection_does_not_measure_but_final_render_does(self):
        from types import SimpleNamespace
        from pdfmd_office.build import build_office_pandoc
        with tempfile.TemporaryDirectory(prefix="pdfmd-office-measure-") as folder:
            scratch = Path(folder)
            arguments = SimpleNamespace(context={"target": "typst"}, scratch=scratch, filter_arguments=["filter"])
            command = ["pandoc", "d.md", "--pdf-engine=typst", "-o", str(scratch / "out.pdf")]
            def run(cmd, **kwargs):
                if "pdfmd-office-mode=collect" in cmd:
                    (scratch / "wanted.json").write_text("[]", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            prepare = mock.Mock(side_effect=lambda cmd: [*cmd, "-M", "prepared=true"])
            with mock.patch.object(pdfmd, "office_module", return_value=object()), mock.patch(
                    "pdfmd_office.build.subprocess.run", side_effect=run), mock.patch.object(pdfmd, "log_cmd"):
                build_office_pandoc(command, scratch / "out.pdf", arguments, scratch, False, prepare_command=prepare)
            self.assertEqual(prepare.call_count, 1)
            self.assertEqual(prepare.call_args.args[0], command)

    def test_typst_records_reject_invalid_measurements(self):
        from pdfmd_tables.measure import parse_typst
        records = [{"kind": "T", "table": "1", "line": 120, "sep": 12, "inset": 12, "gutter": 0},
                   {"kind": "C", "table": "1", "row": 1, "col": 1, "width": 50},
                   {"kind": "W", "table": "1", "row": 1, "col": 1, "width": 20}]
        self.assertEqual(parse_typst(json.dumps(records))["tables"]["1"]["cells"], [[{"width": 50, "word": 20}]])
        for value in (float("nan"), float("inf"), -1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_typst(json.dumps([records[0], {**records[1], "width": value}]))
        for values in ({"line": 0}, {"line": 10}, {"inset": float("inf")}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                parse_typst(json.dumps([{**records[0], **values}, records[1]]))
        with self.assertRaises(ValueError):
            parse_typst(json.dumps([records[0]]))

    def test_parse_records_and_reject_invalid_dimensions(self):
        from pdfmd_tables.measure import parse_latex
        data = parse_latex("T 1 400.0 12.0\nC 1 1 1 50.5\nW 1 1 1 10.0\nW 1 1 1 20.5\n")
        self.assertEqual(data["tables"]["1"]["cells"], [[{"width": 50.5, "word": 20.5}]])
        for value in ("nan", "-1", "0"):
            with self.assertRaises(ValueError):
                parse_latex(f"T 1 {value} 12\n")


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
class MeasuredAlgorithm(unittest.TestCase):
    @staticmethod
    @contextlib.contextmanager
    def measurement_file(folder, payload, *, linked=False):
        cache = Path(folder) / "pdfmd" / "column-measure"
        cache.mkdir(parents=True)
        path = cache / ("0" * 64 + ".json")
        if linked:
            outside = Path(folder) / "outside.json"
            outside.write_text(payload, encoding="utf-8")
            path.symlink_to(outside)
        else:
            path.write_text(payload, encoding="utf-8")
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(folder), "LOCALAPPDATA": str(folder)}):
            yield "-V", "pdfmd-column-measurements=" + path.name, "-V", f"pdfmd-measure-python={sys.executable}"

    @staticmethod
    def apply(text, table, *args):
        from tests.test_table_widths import widths
        with tempfile.TemporaryDirectory(prefix="pdfmd-measured-algorithm-") as folder:
            with MeasuredAlgorithm.measurement_file(folder, json.dumps({"tables": {"1": table}})) as cache:
                return widths(text, "-M", "pdfmd-column-estimate=measure", *cache, *args)[0]

    def test_points_drive_allocation_and_count_override_stays_natural(self):
        text = "| A | B |\n|---|---|\n| iii iii iii | WWW WWW WWW |\n"
        data = {"line": 100, "sep": 10, "cells": [[{"width": 5, "word": 5}]*2,
                [{"width": 50, "word": 10}, {"width": 150, "word": 30}]]}
        measured = self.apply(text, data)
        self.assertGreater(measured[1], measured[0])
        self.assertAlmostEqual(sum(measured), 1)
        self.assertEqual(self.apply("---\npdfmd-options: {column-estimate: count}\n---\n" + text, data), [None, None])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_link_outside_the_measurement_cache_falls_back_to_count(self):
        from tests.test_table_widths import widths
        text = "| A | B |\n|---|---|\n| iii iii iii | WWW WWW WWW |\n"
        data = {"line": 100, "sep": 10, "cells": [[{"width": 5, "word": 5}] * 2,
                [{"width": 50, "word": 10}, {"width": 150, "word": 30}]]}
        with tempfile.TemporaryDirectory() as folder, self.measurement_file(
                folder, json.dumps({"tables": {"1": data}}), linked=True) as cache:
            self.assertEqual(widths(text, "-M", "pdfmd-column-estimate=measure", *cache), widths(text))

    def test_measurements_follow_physical_columns_after_spans(self):
        head = "+---+---+---+\n| A | B | C |\n+===+===+===+\n"
        small = {"width": 5, "word": 5}
        wide = {"width": 150, "word": 20}
        for label, body, cells in (
            ("colspan", "| ab    | c |\n+-------+---+\n", [[small, wide]]),
            ("rowspan", "| a | b | c |\n|   +---+---+\n|   | d | e |\n+---+---+---+\n",
             [[small] * 3, [small, wide]]),
        ):
            with self.subTest(span=label):
                data = {"line": 100, "sep": 2, "cells": [[small] * 3, *cells]}
                result = self.apply(head + body, data)
                self.assertGreater(result[2], 0.6, result)

    def test_short_nonempty_measurement_row_falls_back_for_only_that_table(self):
        from tests.test_table_widths import widths
        text = "| A | B | C |\n|---|---|---|\n| alpha | beta | gamma |\n"
        small = {"width": 5, "word": 5}
        large = {"width": 150, "word": 20}
        good = {"line": 100, "sep": 2, "cells": [[small] * 3, [small, small, large]]}
        for rows in ([[small] * 3, [small, large]], [[small] * 3],
                     [[small] * 3, [small, {"width": "bad", "word": 5}, large]]):
            with self.subTest(rows=rows), tempfile.TemporaryDirectory() as name:
                with self.measurement_file(name, json.dumps({"tables": {"1": {**good, "cells": rows}, "2": good}})) as cache:
                    measured = widths(text + "\n" + text, "-M", "pdfmd-column-estimate=measure", *cache)
                self.assertEqual(measured[0], widths(text)[0])
                self.assertGreater(measured[1][2], 0.6)

    def test_raw_measurement_metadata_is_ignored(self):
        from tests.test_table_widths import CharacterBudget, export_table
        text = CharacterBudget.TEXT
        count, _ = export_table(self, text, "", "--no-auto", "margin")
        metadata = "pdfmd-column-measurements: missing-measurements.json"
        for source in ("document", "linked"):
            with self.subTest(source=source):
                tex, log = export_table(self, text, metadata if source == "document" else "",
                                        "--no-auto", "margin", linked=metadata if source == "linked" else "")
                self.assertEqual(tex, count)
                self.assertIn("internal-key-ignored", log)
                self.assertIn("pdfmd-column-measurements", log)

    def test_malformed_measurement_record_uses_count_and_reports_shape(self):
        from tests.test_table_widths import CharacterBudget, export_table
        text = CharacterBudget.TEXT
        count, _ = export_table(self, text, "", "--no-auto", "margin")
        for record in ({"line": 100, "sep": 2}, 42, False, {"cells": [42]}):
            with self.subTest(record=record), tempfile.TemporaryDirectory() as name:
                with self.measurement_file(name, json.dumps({"tables": {"1": record}})) as cache:
                    tex, log = export_table(self, text, "", "--no-auto", "margin",
                                            "-M", "pdfmd-column-estimate=measure", *cache)
                self.assertEqual(tex, count)
                self.assertIn("measurement shape did not match 1 table(s); using count for them", log)

    def test_malformed_measurement_file_uses_count_and_reports_shape(self):
        from tests.test_table_widths import CharacterBudget, export_table
        text = CharacterBudget.TEXT
        count, _ = export_table(self, text, "", "--no-auto", "margin")
        for content in ("{}", "", "42", "false", "[]"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as name:
                with self.measurement_file(name, content) as cache:
                    tex, log = export_table(self, text, "", "--no-auto", "margin",
                                            "-M", "pdfmd-column-estimate=measure", *cache)
                self.assertEqual(tex, count)
                self.assertIn("measurement shape did not match 1 table(s); using count for them", log)

    def test_a_missing_measurement_ordinal_names_the_count_fallback(self):
        from tests.test_table_widths import CharacterBudget, export_table

        text = CharacterBudget.TEXT
        count, _ = export_table(self, text, "", "--no-auto", "margin")
        with tempfile.TemporaryDirectory() as name:
            with MeasuredAlgorithm.measurement_file(name, '{"tables": {}}') as cache:
                tex, log = export_table(self, text, "", "--no-auto", "margin", "-M", "pdfmd-column-estimate=measure",
                                        *cache)
        self.assertEqual(tex, count)
        self.assertIn("measurement shape did not match 1 table(s)", log)
        self.assertIn("column-estimate: count", log)

    def test_missing_first_measurement_keeps_the_second_tables_widths(self):
        from tests.test_table_widths import widths

        first = "| A | B |\n|---|---|\n| first | table |\n"
        second = "| C | D |\n|---|---|\n| second | table |\n"
        text = first + "\n" + second
        count = widths(text)
        small = {"width": 5, "word": 5}
        wide = {"width": 150, "word": 20}
        second_record = {"line": 100, "sep": 2, "cells": [[small, small], [small, wide]]}
        with tempfile.TemporaryDirectory() as folder, self.measurement_file(
                folder, json.dumps({"tables": {"2": second_record}})) as cache:
            measured = widths(text, "-M", "pdfmd-column-estimate=measure", *cache)
        self.assertEqual(len(measured), 2)
        self.assertEqual(measured[0], count[0])
        self.assertNotEqual(measured[1], count[1])
        self.assertEqual(measured[1], self.apply(second, second_record))

    def test_oversized_measurement_file_yields_to_count(self):
        from tests.test_table_widths import widths
        from pdfmd_tables.measure import CACHE_BYTES

        text = "| A | B |\n|---|---|\n| iii iii iii | WWW WWW WWW |\n"
        small, wide = {"width": 5, "word": 5}, {"width": 150, "word": 20}
        table = {"line": 100, "sep": 2, "cells": [[small, small], [small, wide]]}
        payload = json.dumps({"tables": {"1": table}})
        with tempfile.TemporaryDirectory() as name:
            with self.measurement_file(name, payload + " " * CACHE_BYTES) as cache:
                self.assertEqual(widths(text, "-M", "pdfmd-column-estimate=measure", *cache), widths(text))

    def test_the_python_and_lua_readers_share_one_size_ceiling(self):
        # pdfmd_tables keeps its own bounded reader (a copy without pdfmd_lua must still build); the Lua filter reads
        # through pdfmd_lua/read_measurement.py. The two must not drift apart.
        from pdfmd_tables.measure import CACHE_BYTES
        try:
            from pdfmd_lua.read_measurement import CACHE_BYTES as LUA_CACHE_BYTES
        except ImportError:
            self.skipTest("pdfmd_lua is not installed beside this copy")
        self.assertEqual(CACHE_BYTES, LUA_CACHE_BYTES)

    def test_latex_word_dump_respects_the_writer_syntax(self):
        from tests.test_table_widths import FILTER
        text = "| Plain | Language |\n|---|---|\n| `word  word` | `word word`{.python} |\n"
        command = ["pandoc", "-f", "markdown", "-t", "latex", "--lua-filter", str(FILTER),
                   "-M", "pdfmd-column-estimate=measure", "-V", "pdfmd-measure-role=dump"]
        for options, expected in (([], (2, 1)), (["--listings"], (1, 1)), (["--no-highlight"], (2, 2))):
            with self.subTest(options=options):
                done = subprocess.run([*command, *options], input=text, capture_output=True, encoding="utf-8", check=True)
                actual = tuple(done.stdout.count(rf"\pdfmdword{{1}}{{2}}{{{col}}}{{") for col in (1, 2))
                self.assertEqual(actual, expected)

    def test_word_floor_cap_uses_measured_points_per_character(self):
        # Equal counted lengths, but 4 points/character in the first column. Limit 4 means a 16-point floor.
        text = "| aa | bb |\n|-|---------|\n| aaaaaaaa | bbbbbbbb |\n"
        data = {"line": 120, "sep": 10, "cells": [[{"width": 8, "word": 8}, {"width": 4, "word": 4}],
                [{"width": 32, "word": 32}, {"width": 16, "word": 16}]]}
        result = self.apply(text, data, "--columns=10", "-M", "pdfmd-column-word-floor-limit=4",
                              "-M", "pdfmd-column-ceil-margin=0")  # the floor alone: no ceiling (3.34.56)
        self.assertAlmostEqual(result[0], 0.16)

    def test_typst_count_override_and_failed_measurement_preserve_the_writer(self):
        from tests.test_table_widths import SITES, FILTER
        base = ["pandoc", "-f", "markdown", "-t", "typst"]
        plain = subprocess.run(base, input=SITES, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        for mode in ("count", "measure"):
            filtered = subprocess.run([*base, "--lua-filter", str(FILTER), "-M", "pdfmd-column-estimate=" + mode],
                                      input=SITES, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(filtered.returncode, 0, filtered.stderr)
            self.assertEqual(filtered.stdout, plain.stdout)

    def test_typst_measured_percentages_reserve_inset_and_gutters(self):
        from tests.test_table_widths import FILTER
        table = {"line": 120, "sep": 15.5, "inset": 14, "gutter": 3,
                 "cells": [[{"width": 5, "word": 5}] * 2,
                           [{"width": 90, "word": 12}, {"width": 270, "word": 36}]]}
        text = "| A | B |\n|---|---|\n| iii iii iii | WWW WWW WWW |\n\n: Caption\n"
        with tempfile.TemporaryDirectory(prefix="pdfmd-typst-widths-") as folder:
            with self.measurement_file(folder, json.dumps({"tables": {"1": table}})) as cache:
                self.check_typst_percentages(text, cache, FILTER)

    def check_typst_percentages(self, text, cache, filter_path):
        for extra in ([], ["-M", "lot=true"]):
            with self.subTest(extra=extra):
                done = subprocess.run(["pandoc", "-f", "markdown", "-t", "typst", "--lua-filter", str(filter_path),
                                       "--lua-filter", str(ROOT / "lib" / "pdfmd_lua" / "typst.lua"),
                                       "-M", "pdfmd-column-estimate=measure", *cache, *extra],
                                      input=text, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                columns = re.search(r"columns: \(([^)]+)\)", done.stdout)
                self.assertIsNotNone(columns, done.stdout)
                left, right = [float(value) / 100 for value in re.findall(r"([0-9.]+)%", columns[1])]
                self.assertGreater(right, left)
                self.assertAlmostEqual((left + right) * 120 + 3, 120, places=2)
                self.assertGreater(left * 120, 14)  # each percentage includes that column's inset
                if extra:
                    self.assertIn("target: figure.where(kind: table)", done.stdout)
                    self.assertIn("caption: [Caption]", done.stdout)

    def test_outlier_minimum_stays_in_characters(self):
        from tests.test_table_widths import SITES
        data = {"line": 100, "sep": 2, "cells": [[{"width": a, "word": 3}, {"width": b, "word": 3},
                {"width": c, "word": 3}] for a, b, c in [(10,10,10),(14,20,34),(3,15,20),(3,12,0),(14,66,20),(14,10,0)]]}
        # Scaling the measured dimensions changes no character-based eligibility.
        base = self.apply(SITES, data)
        off = self.apply(SITES, data, "-M", "pdfmd-column-outlier-length=80")
        self.assertGreater(off[1], base[1])


class Build(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pdfmd-measure-test-")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def build(self, text=TEXT, *args):
        source = self.folder / "d.md"
        source.write_text(text, encoding="utf-8")
        target = self.folder / "out.pdf"
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(source),
                               "-e", getattr(self, "engine", "xelatex"), "-o", str(target), *args],
                              capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1",
                                   # pdfmd's cache is under LOCALAPPDATA on Windows, XDG_CACHE_HOME elsewhere
                                   "XDG_CACHE_HOME": str(self.folder / "cache"), "LOCALAPPDATA": str(self.folder / "cache")})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done, target.read_bytes()

    def measurements(self, done):
        records = list((self.folder / "cache").rglob("column-measure/*.json"))
        self.assertEqual(len(records), 1, done.stderr)
        return json.loads(records[0].read_text(encoding="utf-8"))["tables"]["1"]


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("pdflatex"), "needs Pandoc and pdfLaTeX")
class InlineCodeLatex(Build):
    engine = "pdflatex"

    def test_the_build_record_does_not_change_measurement_output_or_cache_key(self):
        recorded, _ = self.build(INLINE_CODE, "--build-log", "on", "--verbose")
        self.assertIn("MEASURE  pdflatex: measured widths for 1 table(s)", recorded.stderr)
        self.assertNotIn("measurement failed", recorded.stderr)
        self.measurements(recorded)
        self.assertEqual(len(list((self.folder / "cache").rglob("builds/*/*-ok.log"))), 1)
        unrecorded, _ = self.build(INLINE_CODE, "--build-log", "off", "--verbose")
        self.assertIn("MEASURE  pdflatex: cached widths for 1 table(s)", unrecorded.stderr)

    def test_inline_code_measures_the_full_phrase_and_each_word(self):
        done, _ = self.build(INLINE_CODE)
        phrase, longest, identifier = self.measurements(done)["cells"][1]
        self.assertGreater(phrase["width"], 1.5 * longest["width"])
        self.assertAlmostEqual(phrase["word"], longest["width"], places=3)
        self.assertGreater(identifier["word"], longest["width"])
        self.assertAlmostEqual(identifier["word"], identifier["width"], places=3)

    def test_forced_measured_layout_gives_the_explanation_room(self):
        done, _ = self.build(CODE_LAYOUT)
        table = self.measurements(done)
        with self.subTest("balanced widths"):
            fractions = MeasuredAlgorithm.apply(CODE_LAYOUT, table)
            self.assertLess(fractions[0], 0.35, fractions)
            self.assertGreater(fractions[2], 0.43, fractions)
        with self.subTest("author-specified widths"):
            kept = CODE_LAYOUT.replace("column-widths: force", "column-widths: keep")
            self.assertEqual(MeasuredAlgorithm.apply(kept, table), [13 / 44, 10 / 44, 21 / 44])

        def height():
            done = subprocess.run(["pdftotext", "-bbox", str(self.folder / "out.pdf"), "-"],
                                  capture_output=True, encoding="utf-8", check=True)
            pages = ET.fromstring(done.stdout).findall(".//{*}page")
            self.assertEqual(len(pages), 1)
            words = pages[0].findall(".//{*}word")
            top = next(float(word.attrib["yMin"]) for word in words if word.text == "Signal")
            bottom = next(float(word.attrib["yMax"]) for word in words if word.text == "passed.")
            return bottom - top

        with self.subTest("rendered height"):
            if not shutil.which("pdftotext"):
                self.skipTest("needs pdftotext")
            measured = height()
            self.build(CODE_LAYOUT.replace("column-estimate: measure", "column-estimate: count"))
            counted = height()
            self.assertLessEqual(measured, 1.10 * counted, (measured, counted))


@unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
@unittest.skipIf(os.name == "nt", "the engine stand-ins use POSIX shebangs")
class CachedFallback(Build):
    engine = "xelatex,lualatex"

    def test_aux_cache_remeasures_with_the_fallback_pdf_engine(self):
        from pypdf import PdfWriter

        sample_pdf = self.folder / "sample.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(sample_pdf)
        for engine, padding in (("xelatex", 12), ("lualatex", 24)):
            program = self.folder / engine
            program.write_text(
                f"#!{sys.executable}\n"
                "import shutil, sys\n"
                "from pathlib import Path\n"
                "tex = Path(sys.argv[-1])\n"
                "if tex.name == 'measure.tex':\n"
                f"    rows = ['T 1 400 {padding}']\n"
                "    rows.extend(f'C 1 {row} {col} 10' for row in range(1, 4) for col in range(1, 3))\n"
                "    tex.with_suffix('.pdfmdwidths').write_text('\\n'.join(rows), encoding='utf-8')\n"
                "    sys.exit(0)\n"
                f"if {engine!r} == 'xelatex':\n"
                "    print('! Intentional XeLaTeX test failure', file=sys.stderr)\n"
                "    sys.exit(1)\n"
                "out = Path(next(arg.split('=', 1)[1] for arg in sys.argv if arg.startswith('-output-directory=')))\n"
                f"shutil.copyfile({str(sample_pdf)!r}, out / (tex.stem + '.pdf'))\n",
                encoding="utf-8")
            program.chmod(0o755)
        text = TEXT.replace("  stamp: off", "  stamp: off\n  tex-repair: off")
        path = str(self.folder) + os.pathsep + os.environ.get("PATH", "")
        with mock.patch.dict(os.environ, PATH=path):
            done, output = self.build(text, "--cache", "--engine-fallback", "on", "--verbose", "--no-auto", "mainfont")
        self.assertTrue(output.startswith(b"%PDF"))
        self.assertIn("MEASURE  xelatex: measured widths for 1 table(s)", done.stderr)
        self.assertIn("MEASURE  lualatex: measured widths for 1 table(s)", done.stderr)
        self.assertIn("compiled with lualatex", done.stdout + done.stderr)
        records = (self.folder / "cache").rglob("column-measure/*.json")
        padding = {json.loads(path.read_text(encoding="utf-8"))["tables"]["1"]["sep"] for path in records}
        self.assertEqual(padding, {12, 24})


    def test_failed_middle_engine_reexport_ends_the_chain(self):
        trace = self.folder / "engines.txt"
        marker = self.folder / "lualatex-measured"
        for engine in ("xelatex", "lualatex", "pdflatex"):
            program = self.folder / engine
            program.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "from pathlib import Path\n"
                "tex = Path(sys.argv[-1])\n"
                "if tex.suffix != '.tex': sys.exit(0)\n"
                "measuring = tex.name == 'measure.tex'\n"
                f"with Path({str(trace)!r}).open('a', encoding='utf-8') as log:\n"
                f"    print({engine!r}, 'measure' if measuring else 'compile', file=log)\n"
                "if measuring:\n"
                "    rows = ['T 1 400 12']\n"
                "    rows.extend(f'C 1 {row} {col} 10' for row in range(1, 4) for col in range(1, 3))\n"
                "    tex.with_suffix('.pdfmdwidths').write_text('\\n'.join(rows), encoding='utf-8')\n"
                f"    if {engine!r} == 'lualatex': Path({str(marker)!r}).touch()\n"
                "    sys.exit(0)\n"
                "print('! Intentional first engine failure', file=sys.stderr)\n"
                "sys.exit(1)\n", encoding="utf-8")
            program.chmod(0o755)
        source = self.folder / "d.md"
        source.write_text(TEXT.replace("  stamp: off", "  stamp: off\n  tex-repair: off"), encoding="utf-8")
        lua = self.folder / "fail-export.lua"
        reason = "Intentional LuaLaTeX re-export failure"
        lua.write_text(
            "function Pandoc(doc)\n"
            f"  local marker = io.open({json.dumps(str(marker))}, 'r')\n"
            f"  if marker then marker:close(); error({json.dumps(reason)}) end\n"
            "end\n", encoding="utf-8")
        output = self.folder / "out.pdf"
        cache = str(self.folder / "cache")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts/pdfmd"), str(source), "-e", "xelatex,lualatex,pdflatex",
             "-o", str(output), "--cache", "--engine-fallback", "on", "--verbose", "--no-auto", "mainfont",
             "--lua-filter=" + str(lua)],
            env={**os.environ, "PATH": str(self.folder) + os.pathsep + os.environ.get("PATH", ""),
                 "XDG_CACHE_HOME": cache, "LOCALAPPDATA": cache},
            capture_output=True, encoding="utf-8", timeout=60)
        report = done.stdout + done.stderr
        self.assertEqual(done.returncode, 1, report)
        self.assertIn("MEASURE  lualatex: measured widths for 1 table(s)", report)
        self.assertIn(reason, report)
        self.assertFalse(output.exists())
        attempts = trace.read_text(encoding="utf-8").splitlines()
        self.assertIn("xelatex compile", attempts)
        self.assertEqual([attempt for attempt in attempts if not attempt.startswith("xelatex ")], ["lualatex measure"])



@unittest.skipUnless(shutil.which("pandoc") and shutil.which("xelatex"), "needs Pandoc and XeLaTeX")
class Latex(Build):
    def test_landscape_table_uses_its_local_line_width(self):
        front, table = TEXT.split("---\n", 2)[1:]
        text = "---\n" + front + "---\n" + table + "\n::: landscape\n" + table + "\n:::\n"
        text += "\n" + table
        done, _ = self.build(text, "--no-cache", "--verbose")
        records = list((self.folder / "cache").rglob("column-measure/*.json"))
        self.assertEqual(len(records), 1, done.stderr)
        widths = json.loads(records[0].read_text(encoding="utf-8"))["tables"]
        self.assertGreater(widths["2"]["line"], widths["1"]["line"], done.stderr)
        self.assertEqual(widths["3"]["line"], widths["1"]["line"], done.stderr)

    def test_aux_cache_build_measures_with_the_pdf_engine(self):
        done, _ = self.build(TEXT, "--cache", "--verbose")
        self.assertIn("MEASURE  xelatex: measured widths for 1 table(s)", done.stderr)
        self.assertEqual(len(list((self.folder / "cache").rglob("out.tex"))), 1, done.stderr)
        self.assertNotIn("using count", done.stderr)
        self.measurements(done)

    def test_a_temporary_folder_with_a_tilde_is_measured(self):
        # Windows' short folder names (C:\\Users\\RUNNER~1\\...) put `~` in the temporary folder. The engine was given the
        # measuring file's absolute path, which TeX reads with `~` active: "I can't find file", and the build fell back
        # to the count (the branch CI's windows-latex job, v3.33.333)
        tilde = self.folder / "a~b"
        tilde.mkdir()
        with mock.patch.dict(os.environ, {"TMPDIR": str(tilde), "TEMP": str(tilde), "TMP": str(tilde)}):
            done, _ = self.build()
        self.assertNotIn("measurement failed", done.stderr)
        self.assertEqual(len(list((self.folder / "cache").rglob("column-measure/*.json"))), 1, done.stderr)

    def test_printed_widths_and_linewidth_are_cached(self):
        done, measured = self.build(TEXT, "--verbose")
        engine = getattr(self, "engine", "xelatex")
        self.assertIn(f"MEASURE  {engine}: measured widths for 1 table(s)", done.stderr)
        self.assertIn("table 1: line", done.stderr)
        records = list((self.folder / "cache").rglob("column-measure/*.json"))
        self.assertEqual(len(records), 1, done.stderr)
        data = json.loads(records[0].read_text(encoding="utf-8"))
        table = data["tables"]["1"]
        self.assertGreater(table["line"], 200)
        self.assertGreater(table["sep"], 0)
        if engine == "typst":
            self.assertAlmostEqual(table["inset"], 12)  # both supported Pandoc writers use a 6pt default
        left, right = table["cells"][1]
        self.assertGreater(right["width"], left["width"] * 2)
        self.assertGreater(right["word"], left["word"] * 2)
        self.assertAlmostEqual(table["cells"][2][0]["width"], 20, places=3)
        stamp = records[0].stat().st_mtime_ns
        reused, _ = self.build(TEXT, "--verbose")
        self.assertIn(f"MEASURE  {engine}: cached widths for 1 table(s)", reused.stderr)
        self.assertEqual(records[0].stat().st_mtime_ns, stamp)
        _, counted = self.build(TEXT.replace("measure", "count"))
        self.assertNotEqual(measured, counted)


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("typst"), "needs Pandoc and Typst")
class Typst(Build):
    engine = "typst"

    def build(self, text=TEXT, *args):
        text = text.replace("`\\rule{20pt}{1pt}`{=latex}", "`#box(width:20pt,height:1pt)`{=typst}")
        return super().build(text, *args)

    test_landscape_table_uses_its_local_line_width = Latex.test_landscape_table_uses_its_local_line_width
    test_printed_widths_and_linewidth_are_cached = Latex.test_printed_widths_and_linewidth_are_cached
    test_inline_code_measures_the_full_phrase_and_each_word = (
        InlineCodeLatex.test_inline_code_measures_the_full_phrase_and_each_word)

    def test_measurement_respects_an_ordered_list_inside_a_blockquote(self):
        front, table = TEXT.split("---\n", 2)[1:]
        rows = table.strip().splitlines()
        quoted = "\n".join("> " + row for row in rows)
        listed = "> 1. Item\n>\n" + "\n".join(">     " + row for row in rows)
        text = "---\n" + front + "---\n" + table + "\n" + quoted + "\n\n" + listed + "\n"
        done, _ = self.build(text, "--no-cache", "--verbose", "--from", "markdown")
        files = list((self.folder / "cache").rglob("column-measure/*.json"))
        self.assertEqual(len(files), 1, done.stderr)
        tables = json.loads(files[0].read_text(encoding="utf-8"))["tables"]
        self.assertEqual(set(tables), {"1", "2", "3"}, done.stderr)
        self.assertLess(tables["2"]["line"], tables["1"]["line"])
        self.assertLess(tables["3"]["line"], tables["2"]["line"])

    @unittest.skipIf(os.name == "nt", "uses a POSIX Pandoc launcher")
    def test_the_measurement_writer_uses_the_exact_pandoc_pin(self):
        pandoc = shutil.which("pandoc")
        program = self.folder / "alternate pandoc"
        measured = self.folder / "measured"
        program.write_text(f"#!{sys.executable}\n"
                           "from pathlib import Path\n"
                           "import subprocess, sys\n"
                           f"if 'pdfmd-measure-role=dump' in sys.argv: Path({str(measured)!r}).touch()\n"
                           f"sys.exit(subprocess.call([{pandoc!r}, *sys.argv[1:]]))\n", encoding="utf-8")
        program.chmod(0o755)
        self.build(TEXT, "--pandoc-path", str(program))
        self.assertTrue(measured.exists())
        measured.unlink()
        self.build(TEXT.replace("measure", "count"), "--pandoc-path", str(program))
        self.assertFalse(measured.exists())

    def test_relative_image_is_measured_from_its_document_folder(self):
        import struct
        import zlib
        def chunk(kind, data):
            return struct.pack("!I", len(data)) + kind + data + struct.pack("!I", zlib.crc32(kind + data) & 0xffffffff)
        picture = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!2I5B", 1, 1, 8, 2, 0, 0, 0)) +
                   chunk(b"IDAT", zlib.compress(b"\x00\x20\x80\xc0")) + chunk(b"IEND", b""))
        (self.folder / "tiny.png").write_bytes(picture)
        self.build(TEXT + "| ![tiny](tiny.png){width=10pt} | image |\n")
        record = next((self.folder / "cache").rglob("column-measure/*.json"))
        data = json.loads(record.read_text(encoding="utf-8"))
        self.assertAlmostEqual(data["tables"]["1"]["cells"][-1][0]["width"], 10, places=3)

    def test_count_keep_and_disabled_measure_leave_no_measurements(self):
        for text, args in ((TEXT.replace("measure", "count"), ()),
                           (TEXT.replace("column-estimate: measure", "column-estimate: measure\n  column-widths: keep"), ()),
                           (TEXT, ("--no-auto", "tablewidth"))):
            with self.subTest(args=args, text=text):
                done, _ = self.build(text, *args)
                self.assertEqual(list((self.folder / "cache").rglob("column-measure/*.json")), [])
                self.assertNotIn("WARN  column-estimate", done.stderr)
                self.assertNotIn("MEASURE  typst:", done.stderr)

    def test_latex_cells_are_measured_after_office_conversion(self):
        # A Typst build converts raw LaTeX only when the document asks (or when pdfmd falls back to Typst because no LaTeX
        # engine works, as in a sandbox): ask, so the test does not depend on the machine's engines
        text = (TEXT.replace("  stamp: off\n", "  stamp: off\n  office: {latex: auto}\n")
                + r"| `\textbf{iiiiiiiiii}`{=latex} | `\textbf{WWWWWWWWWW}`{=latex} |" + "\n")
        done, _ = self.build(text)
        records = list((self.folder / "cache").rglob("column-measure/*.json"))
        self.assertEqual(len(records), 1, done.stderr)
        cells = json.loads(records[0].read_text(encoding="utf-8"))["tables"]["1"]["cells"]
        left, right = cells[-1]
        self.assertGreater(left["width"], 0)
        self.assertGreater(right["width"], 2 * left["width"])

    def test_page_and_table_gutter_are_measured(self):
        text = TEXT.replace("pdfmd-options:", "papersize: a5\npdfmd-options:")
        before = self.folder / "before.typ"
        before.write_text("#set table(inset: 7pt, column-gutter: 3pt)", encoding="utf-8")
        self.build(text, "--include-before-body", str(before))
        records = list((self.folder / "cache").rglob("column-measure/*.json"))
        self.assertEqual(len(records), 1)
        data = json.loads(records[0].read_text(encoding="utf-8"))["tables"]["1"]
        self.assertLess(data["line"], 300)
        written = subprocess.run(["pandoc", "-f", "markdown", "-t", "typst"], input="| A | B |\n|---|---|\n| a | b |\n",
                                 capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(written.returncode, 0, written.stderr)
        # Older writers override #set table(inset: 7pt) in every table; measure the inset the writer actually uses.
        explicit = re.search(r"\n[ ]*inset: ([0-9.]+)pt,", written.stdout)
        inset = 2 * float(explicit[1]) if explicit else 14
        self.assertAlmostEqual(data["sep"], inset + 1.5)
        self.assertAlmostEqual(data["inset"], inset)
        self.assertAlmostEqual(data["gutter"], 3)


if __name__ == "__main__":
    unittest.main()
