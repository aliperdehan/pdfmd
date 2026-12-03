"""Engine-card validation and the shell-free adapter exercised with a Python stand-in."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402
from pdfmd_kits import KitError, load_kit  # noqa: E402

CARD = {
    "program": {"name": "card-stand-in", "version-probe": ["--version"], "version-regex": r"card (\d+\.\d+)"},
    "command": ["convert", "{in}", "{out}"],
    "takes": ["docx"],
    "gives": ["pdf", "odt"],
    "errors": [{"exit": 3, "action": "stop"}, {"stderr": "^bad glyph", "action": "stop"}],
    "timeout": 5,
    "rank": 9,
    "after": "soffice",
}


class EngineCards(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.folder = Path(space.name).resolve()
        self.manifest = self.folder / ".kit"

    def load(self, card=CARD):
        self.manifest.write_text(pdfmd.yaml.safe_dump({"kit-format": 2, "kind": "engine", "engine": card}),
                                 encoding="utf-8")
        return load_kit(self.manifest)

    def test_a_card_name_must_be_one_engine_word(self):
        for name in ("two,words", "two words", "a/b", ""):
            with self.subTest(name=name):
                self.manifest.write_text(pdfmd.yaml.safe_dump({"kit-format": 2, "kind": "engine", "name": name,
                                                               "engine": CARD}), encoding="utf-8")
                with self.assertRaisesRegex(KitError, "engine word|must be a word"):
                    load_kit(self.manifest)

    def test_a_card_cannot_take_a_built_in_engine_word(self):
        for word in ("calibre", "soffice", "lualatex", "pandoc", "native"):
            with self.subTest(word=word):
                self.manifest.write_text(pdfmd.yaml.safe_dump({"kit-format": 2, "kind": "engine", "name": word,
                                                               "engine": CARD}), encoding="utf-8")
                kit = load_kit(self.manifest)
                with mock.patch("pdfmd_kits.engine.engine_cards", lambda: [kit]):
                    self.assertNotIn(word, pdfmd.registered_cards())

    def test_an_engine_card_requires_a_mapping(self):
        with self.assertRaisesRegex(KitError, r"\.kit:.*engine"):
            self.load(None)

    def test_an_engine_card_reads_the_command_and_route(self):
        kit = self.load()
        self.assertEqual(kit.kind, "engine")
        card = kit.engine
        self.assertEqual(card.program, "card-stand-in")
        self.assertEqual(card.command, ("convert", "{in}", "{out}"))
        self.assertEqual((card.takes, card.gives), (("docx",), ("pdf", "odt")))
        self.assertEqual((card.timeout, card.rank, card.after), (5, 9, "soffice"))

    def test_bad_fields_name_the_file_and_key(self):
        for key, value in (
            ("program", "../card-stand-in"), ("program", {"name": "test", "version-probe": "--version"}),
            ("program", {"name": "test", "version-regex": "["}), ("program", {"name": "test", "path": "/tool"}),
            ("command", "convert {in} {out}"), ("command", ["{in}", "{document}"]), ("command", [3, "{in}", "{out}"]),
            ("takes", {}), ("gives", [".pdf"]), ("errors", [{"exit": True, "action": "next"}]),
            ("errors", [{"stderr": "[", "action": "stop"}]), ("errors", [{"exit": 3, "action": "retry"}]),
            ("errors", [{"exit": 3, "stderr": "x", "action": "stop"}]), ("timeout", float("inf")),
            ("timeout", False), ("rank", "nine"), ("after", []), ("unexpected", True),
            ("retryable", "7"), ("retryable", [True]), ("retryable", [0]), ("retryable", ["bad-input"]),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(KitError) as caught:
                self.load({**CARD, key: value})
            self.assertEqual(caught.exception.path, self.manifest)
            self.assertIn(f"engine.{key}", str(caught.exception))

    def test_adapter_passes_paths_as_arguments_and_reads_the_version(self):
        from pdfmd_kits.engine import find_program, probe_version, run_card

        script = self.folder / "fake converter.py"
        script.write_text(
            "import pathlib, sys\n"
            "if sys.argv[1:] == ['--version']:\n"
            "    print('card 0.19')\n"
            "else:\n"
            "    source, output = map(pathlib.Path, sys.argv[1:])\n"
            "    output.write_bytes(source.read_bytes())\n",
            encoding="utf-8",
        )
        card = self.load({**CARD, "command": [str(script), "{in}", "{out}"],
                          "program": {**CARD["program"], "version-probe": [str(script), "--version"]}}).engine
        source = self.folder / "a & b {out}.docx"
        output = self.folder / "output name.pdf"
        source.write_bytes(b"test document")
        with mock.patch("pdfmd_kits.engine.shutil.which", return_value=sys.executable):
            program = find_program(card)
            self.assertEqual(probe_version(card, program), "0.19")
            result = run_card(card, source, output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.read_bytes(), b"test document")

    def test_adapter_reports_missing_program_without_launching(self):
        from pdfmd_kits.engine import run_card

        card = self.load().engine
        with mock.patch("pdfmd_kits.engine.shutil.which", return_value=None), mock.patch("subprocess.Popen") as start:
            result = run_card(card, self.folder / "input.docx", self.folder / "out.pdf")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.action, "next")
        self.assertIn("not installed", result.stderr)
        start.assert_not_called()

    def test_adapter_applies_exit_and_stderr_rules_and_preserves_previous_output(self):
        from pdfmd_kits.engine import run_card

        script = self.folder / "fake.py"
        script.write_text(
            "import pathlib, sys\n"
            "status, message, source, target = sys.argv[1:]\n"
            "pathlib.Path(target).write_bytes(b'partial')\n"
            "print(message, file=sys.stderr)\n"
            "sys.exit(int(status))\n",
            encoding="utf-8",
        )
        output = self.folder / "old.pdf"
        output.write_bytes(b"previous output")
        for status, message, action in ((3, "exit rule", "stop"), (2, "bad glyph", "stop"), (2, "other", "next"), (4, "other", "stop")):
            with self.subTest(status=status, message=message):
                card = self.load({**CARD, "retryable": [2, 3],
                                  "command": [str(script), str(status), message, "{in}", "{out}"]}).engine
                with mock.patch("pdfmd_kits.engine.shutil.which", return_value=sys.executable):
                    result = run_card(card, self.folder / "input.docx", output)
                self.assertEqual((result.returncode, result.action), (status, action), result.stderr)
                self.assertIn(message, result.stderr)
                self.assertEqual(output.read_bytes(), b"previous output")

    def test_adapter_times_out_with_its_child(self):
        from pdfmd_kits.engine import run_card

        script = self.folder / "wait.py"
        script.write_text(
            "import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
            "time.sleep(20)\n",
            encoding="utf-8",
        )
        card = self.load({**CARD, "command": [str(script), "{in}", "{out}"], "timeout": 1}).engine
        with mock.patch("pdfmd_kits.engine.shutil.which", return_value=sys.executable):
            result = run_card(card, self.folder / "input.docx", self.folder / "out.pdf")
        self.assertEqual(result.returncode, 124)
        self.assertIn("did not finish in 1 s", result.stderr)
        self.assertIn("engine.timeout", result.stderr)

    def test_adapter_matches_only_the_configured_stderr_ends(self):
        from pdfmd_kits.engine import run_card

        for kib in (None, 1):
            maximum = (kib or 64) * 1024
            padding = "é" * maximum
            settings = {} if kib is None else {"engine-error-scan-kib": kib}
            card = self.load({**CARD, "retryable": [7], "errors": [
                {"stderr": "bad glyph", "action": "stop"}, {"exit": 3, "action": "next"},
            ]}).engine
            for status, stderr, action in (
                (7, "bad glyph" + padding, "stop"),
                (7, padding + "bad glyph", "stop"),
                (7, padding + "bad glyph" + padding, "next"),
                (3, padding + "bad glyph" + padding, "next"),
                (7, "prefix bad glyph suffix", "stop"),
            ):
                with self.subTest(kib=kib, status=status, action=action), \
                        mock.patch("pdfmd_kits.engine.find_program", return_value=sys.executable), \
                        mock.patch("pdfmd_kits.engine.run_process_tree",
                                   return_value=subprocess.CompletedProcess([], status, "", stderr)), \
                        mock.patch.object(pdfmd, "config_options", return_value=settings):
                    result = run_card(card, self.folder / "input.docx", self.folder / "out.pdf")
                    self.assertEqual(result.action, action)
                    self.assertIn(stderr, result.stderr)

    def test_adapter_uses_the_document_setting_when_the_card_leaves_it_out(self):
        from pdfmd_kits.engine import run_card

        card = self.load({key: value for key, value in CARD.items() if key != "timeout"}).engine
        source = self.folder / "document.md"
        source.write_text("---\npdfmd-options: {engine-card-timeout: 7.5}\n---\nText.\n", encoding="utf-8")
        with mock.patch("pdfmd_kits.engine.shutil.which", return_value=sys.executable), \
                mock.patch("pdfmd_kits.engine.run_process_tree", side_effect=subprocess.TimeoutExpired([], 7.5)) as run:
            result = run_card(card, self.folder / "input.docx", self.folder / "out.pdf", document=source)
        self.assertEqual(run.call_args.args[1], 7.5)
        self.assertIn("engine-card-timeout", result.stderr)

    def test_success_without_a_file_does_not_replace_an_old_output(self):
        from pdfmd_kits.engine import run_card

        script = self.folder / "no_output.py"
        script.write_text("print('done')\n", encoding="utf-8")
        output = self.folder / "existing.pdf"
        output.write_bytes(b"previous output")
        card = self.load({**CARD, "command": [str(script), "{in}", "{out}"]}).engine
        with mock.patch("pdfmd_kits.engine.shutil.which", return_value=sys.executable):
            result = run_card(card, self.folder / "input.docx", output)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not produce existing.pdf", result.stderr)
        self.assertEqual(output.read_bytes(), b"previous output")


class CardSelection(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name).resolve()
        self.cards = self.folder / "configured"
        self.cards.mkdir()
        for patch in (
            mock.patch.object(pdfmd, "configured_kits", return_value=[(self.cards, {})]),
            mock.patch.object(pdfmd, "config_path", return_value=None),
            mock.patch.object(pdfmd, "which", return_value="/tools/pandoc"),
            mock.patch.object(pdfmd, "engine_executable",
                              side_effect=lambda name: "/tools/lualatex" if name == "lualatex" else None),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def write_card(self, name, **fields):
        manifest = self.cards / name
        manifest.mkdir()
        (manifest / ".kit").write_text(pdfmd.yaml.safe_dump({
            "kit-format": 2, "kind": "engine", "name": name,
            "install": {"hint": "Install the card tool from your package manager."},
            "engine": {**CARD, **fields},
        }), encoding="utf-8")

    def test_selects_a_named_card_in_order_and_reports_unavailable_programs(self):
        import contextlib
        import io

        self.write_card("paper-pdf")
        self.write_card("missing-pdf", program="absent-engine")
        shown = io.StringIO()
        with mock.patch("pdfmd_kits.engine.shutil.which",
                        side_effect=lambda program, **_: sys.executable if Path(program).stem == "card-stand-in" else None), \
                contextlib.redirect_stderr(shown):
            self.assertEqual(pdfmd.select_engines("missing-pdf, PAPER-PDF, lualatex, paper-pdf", False),
                             ["paper-pdf", "lualatex"])
            with self.assertRaisesRegex(SystemExit, "absent-engine is not installed.*package manager"):
                pdfmd.select_engines("missing-pdf", False)
            with self.assertRaisesRegex(SystemExit, r"(?s)none of it can run:.*absent-engine.*unavailable"):
                pdfmd.select_engines("missing-pdf,unavailable", False)
        self.assertIn("NOTE  --engine: missing-pdf:", shown.getvalue())
        self.assertIn("absent-engine is not installed", shown.getvalue())

    def test_selects_literal_exe_names_and_keeps_builtin_shorthand(self):
        self.write_card("paper-pdf.exe")
        self.write_card("lualatex.exe")
        self.write_card("other-pdf")
        with mock.patch("pdfmd_kits.engine.shutil.which", return_value=sys.executable):
            self.assertIn("paper-pdf.exe", pdfmd.registered_cards())
            self.assertEqual(pdfmd.select_engines("PAPER-PDF.EXE", False), ["paper-pdf.exe"])
            self.assertEqual(pdfmd.select_engines("lualatex.EXE,paper-pdf.exe", False), ["lualatex", "paper-pdf.exe"])
            self.assertEqual(pdfmd.select_engines("other-pdf.exe", False), ["other-pdf"])
            self.assertNotIn("lualatex.exe", pdfmd.registered_cards())

    def test_discovery_does_not_read_card_manifests_linked_outside_their_folder(self):
        from pdfmd_kits.engine import engine_cards

        for name in ("external", "contained"):
            self.write_card(name)
        outside = self.folder / "outside.kit"
        escaping = self.cards / "external" / ".kit"
        escaping.rename(outside)
        inside = self.cards / "contained" / "manifest.yaml"
        contained = inside.with_name(".kit")
        contained.rename(inside)
        try:
            escaping.symlink_to(outside)
            contained.symlink_to(inside.name)
        except (OSError, NotImplementedError):
            self.skipTest("needs symbolic links")
        self.assertNotIn("external", pdfmd.registered_cards())
        self.assertEqual(list(engine_cards("external")), [])
        self.assertIn("contained", pdfmd.registered_cards())
        self.assertEqual([kit.name for kit in engine_cards("contained")], ["contained"])

    def test_reports_converter_and_refuses_to_use_it_as_a_pdf_engine(self):
        import contextlib
        import io

        self.write_card("to-odt", gives="odt")
        with self.assertRaisesRegex(SystemExit, "to-odt converts docx to odt; it is not a PDF engine"):
            pdfmd.select_engines("to-odt", False)
        from pdfmd_kits import Location
        with mock.patch.object(pdfmd, "kit_locations", return_value=[Location("config", self.cards)]), \
                contextlib.redirect_stdout(io.StringIO()) as shown:
            pdfmd.kits_report([], ["kit"])
        self.assertIn("converter card (docx to odt)", shown.getvalue())

    def test_automatic_pdf_cards_use_rank_and_after_and_skip_unavailable_cards(self):
        self.write_card("early-pdf", rank=0, after="lualatex")
        self.write_card("first-pdf", rank=0, after="unknown-predecessor", program="first-tool")
        self.write_card("last-pdf", rank=1, after="soffice")
        self.write_card("missing-pdf", rank=-1, program="absent-tool")
        self.write_card("to-odt", rank=-1, gives="odt")
        with mock.patch("pdfmd_kits.engine.shutil.which",
                        side_effect=lambda program, **_: sys.executable if Path(program).stem in {"card-stand-in", "first-tool"} else None):
            self.assertEqual(pdfmd.select_engines(None, False), ["lualatex"])
            self.assertEqual(pdfmd.select_engines("last-pdf,lualatex,first-pdf", False),
                             ["last-pdf", "lualatex", "first-pdf"])
            with mock.patch("pdfmd_kits.engine.automatic_pdf_card", return_value=True):
                self.assertEqual(pdfmd.select_engines(None, False), ["first-pdf", "lualatex", "early-pdf", "last-pdf"])

    def test_unsupported_kinds_cannot_register_a_program(self):
        for kind in ("code", "unexpected"):
            name = f"{kind}-kit"
            folder = self.cards / name
            folder.mkdir()
            (folder / ".kit").write_text(pdfmd.yaml.safe_dump({
                "kit-format": 2, "name": name, "kind": kind, "engine": CARD,
            }), encoding="utf-8")
            with self.subTest(kind=kind), mock.patch("pdfmd_kits.engine.find_program") as find:
                with self.assertRaisesRegex(SystemExit, "kind"):
                    pdfmd.select_engines(name, False)
                find.assert_not_called()

    def test_document_local_card_is_not_an_engine(self):
        self.write_card("local-pdf")
        self.cards.rename(self.folder / "kits")
        document = self.folder / "document.md"
        document.write_text("---\nengine: local-pdf\n---\nText.\n", encoding="utf-8")
        with mock.patch.object(pdfmd, "configured_kits", return_value=[]), \
                mock.patch.object(pdfmd, "kit_locations", side_effect=AssertionError("project kit search")):
            with self.assertRaisesRegex(SystemExit, "Requested PDF engine 'local-pdf' was not found"):
                pdfmd.resolve_engines(document, None, [], False, "pdf")

    def test_document_cannot_raise_the_configured_or_default_timeout(self):
        from pdfmd_kits.engine import DEFAULT_TIMEOUT, _timeout

        self.write_card("paper-pdf", timeout=4)
        card = load_kit(self.cards / "paper-pdf" / ".kit").engine
        from dataclasses import replace
        card = replace(card, timeout=None)
        document = self.folder / "document.md"
        for configured, requested, expected in [(60, 90, 60), (60, 25, 25), (None, 600, DEFAULT_TIMEOUT)]:
            document.write_text(f"---\npdfmd-options: {{engine-card-timeout: {requested}}}\n---\nText.\n", encoding="utf-8")
            with self.subTest(configured=configured, requested=requested), \
                    mock.patch.object(pdfmd, "config_options", return_value={"engine-card-timeout": configured}):
                self.assertEqual(_timeout(card, document, [])[0], expected)


@unittest.skipUnless(os.name != "nt" and shutil.which("pandoc") and " " not in sys.executable,
                     "needs Pandoc and a POSIX executable Python stand-in")
class CardBuild(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.root = Path(space.name).resolve()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "pandoc").symlink_to(shutil.which("pandoc"))
        self.cards = self.root / "configured"
        self.cards.mkdir()
        self.config = self.root / "config" / "pdfmd.yaml"
        self.config.parent.mkdir()
        self.settings()
        self.source = self.root / "document.md"
        self.source.write_text("Text passed through DOCX.\n", encoding="utf-8")
        self.env = {**os.environ, "PATH": str(self.bin), "PDFMD_CONFIG": str(self.config), "PDFMD_CALIBRE": ""}

    def settings(self, **options):
        self.config.write_text(pdfmd.yaml.safe_dump({
            "kits": [str(self.cards)], "options": {"soffice-timeout": 0, **options},
        }), encoding="utf-8")

    def stand_in(self, name, status=0, *, bin_dir=None, register=True, retryable=()):
        script = (bin_dir or self.bin) / (f"{name}-tool" if register else name)
        script.write_text(
            f"#!{sys.executable}\n"
            "import sys, zipfile\n"
            "from pathlib import Path\n"
            "if sys.argv[1:] == ['--version']:\n"
            f"    print('{script.name} 0.19.1')\n"
            "    sys.exit(0)\n"
            "with zipfile.ZipFile(sys.argv[2]) as doc:\n"
            "    assert b'Text passed through DOCX.' in doc.read('word/document.xml')\n"
            "Path(sys.argv[3]).write_bytes(b'%PDF-1.4\\n')\n"
            f"if {status}:\n"
            "    print('Error: conversion failed', file=sys.stderr)\n"
            f"sys.exit({status})\n", encoding="utf-8")
        script.chmod(0o755)
        if not register:
            return
        folder = self.cards / name
        folder.mkdir()
        card = {**CARD, "program": script.name, "retryable": list(retryable)}
        (folder / ".kit").write_text(pdfmd.yaml.safe_dump({
            "kit-format": 2, "kind": "engine", "name": name, "engine": card,
        }), encoding="utf-8")

    def build(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"),
                               str(self.source), "--no-stamp", "--no-stamp-pdf-metadata", "--no-shrink", *args],
                              cwd=self.root, env=self.env, capture_output=True, encoding="utf-8", timeout=60)

    def test_named_card_receives_the_docx_and_next_can_try_another_card(self):
        self.stand_in("first-pdf", 2, retryable=[2])
        self.stand_in("second-pdf")
        result = self.build("-e", "first-pdf,second-pdf")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("first-pdf-tool exited with status 2", result.stderr)
        self.assertIn("trying second-pdf", result.stderr)
        self.assertTrue(self.source.with_suffix(".pdf").read_bytes().startswith(b"%PDF"))

    def test_document_and_metadata_and_config_can_name_the_card(self):
        self.stand_in("paper-pdf")
        self.source.write_text("---\nengine: PAPER-PDF\n---\nText passed through DOCX.\n", encoding="utf-8")
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.source.write_text("Text passed through DOCX.\n", encoding="utf-8")
        metadata = self.root / "settings.yaml"
        metadata.write_text("pdfmd-options: {pdf-engine: [paper-pdf]}\n", encoding="utf-8")
        result = self.build("-y", str(metadata))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        metadata.unlink()
        self.settings(**{"pdf-engine": ["paper-pdf"]})
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_stop_keeps_previous_output_and_explains_the_untried_engine(self):
        self.stand_in("first-pdf", 3)
        self.stand_in("second-pdf")
        output = self.source.with_suffix(".pdf")
        output.write_bytes(b"Previous output")
        result = self.build("-e", "first-pdf,second-pdf", "--engine-fallback", "on")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("first-pdf-tool exited with status 3", result.stderr)
        self.assertIn("second-pdf: not reached because an earlier engine stopped the build", result.stderr)
        self.assertEqual(output.read_bytes(), b"Previous output")

    def test_bundled_wordcraft_reuses_docx_and_notes_its_alpha_status_once(self):
        self.stand_in("wordcraft-cli", register=False)
        result = self.build("-e", "wordcraft-cli", "--strict")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((result.stdout + result.stderr).count("PDF built with wordcraft-cli, an alpha engine"), 1)
        self.assertTrue(self.source.with_suffix(".pdf").is_file())

    def test_wordcraft_stop_rule_explains_the_drawing_failure(self):
        self.stand_in("wordcraft-cli", status=3, register=False)
        self.stand_in("other-pdf")
        result = self.build("-e", "wordcraft-cli,other-pdf")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("a character or picture could not be drawn", result.stdout + result.stderr)
        self.assertFalse(self.source.with_suffix(".pdf").exists())

    def test_document_tool_path_cannot_supply_a_cards_program(self):
        project_bin = self.root / "project-bin"
        project_bin.mkdir()
        (project_bin / "pandoc").symlink_to(shutil.which("pandoc"))
        self.stand_in("paper-pdf", bin_dir=project_bin)
        front = pdfmd.yaml.safe_dump({
            "pdfmd-options": {"pandoc-path": str(project_bin / "pandoc"), "pdf-engine": "paper-pdf"},
        })
        self.source.write_text(f"---\n{front}---\nText passed through DOCX.\n", encoding="utf-8")
        for options in ((), ("-b", "-j", "2", "--to", "pdf,html"), ("-b", "-j", "1", "--to", "pdf,html")):
            with self.subTest(options=options):
                result = self.build("-e", "paper-pdf", *options)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("paper-pdf-tool is not installed", result.stdout + result.stderr)
                self.assertFalse(self.source.with_suffix(".pdf").exists())


@unittest.skipUnless(shutil.which("pandoc") and shutil.which("wordcraft-cli"), "needs Pandoc and real wordcraft-cli")
class RealWordcraft(unittest.TestCase):
    def test_the_bundled_card_writes_a_real_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source = root / "hello.md"
            source.write_text("# Wordcraft test\n\nA short paragraph.\n\n- An item\n- Another item\n", encoding="utf-8")
            config = root / "pdfmd.yaml"
            config.write_text("options: {soffice-timeout: 0}\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "pdfmd"), str(source), "-e", "wordcraft-cli",
                 "--no-stamp", "--no-shrink", "--strict"],
                cwd=root, env={**os.environ, "PDFMD_CONFIG": str(config), "PDFMD_CALIBRE": ""},
                capture_output=True, encoding="utf-8", timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            pdf = source.with_suffix(".pdf").read_bytes()
            self.assertTrue(pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF"))
