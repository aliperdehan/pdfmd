"""New diagnostics need IDs accepted by --mute (D191).

Growth of the allowlist is visible in review.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))
from pdfmd_log import LUA_WARNING_FILTERS, MUTED, is_muted, parse_mutes  # noqa: E402
from scripts.gen_reference import argument, choices, diagnostic_calls, diagnostic_sources  # noqa: E402

ALLOWLIST = Path(__file__).with_name("unnamed_diagnostics.txt")

BASELINE_COUNT = 456
LEVELS = {"warning", "note", "error"}
LABEL = re.compile(r"^\s*(?:\[pdfmd\]\s*)?(?:WARN(?:ING)?\b|NOTE\b|ERROR\b|\[WARNING\])")


def prefix(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return prefix(node.values[0])
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return prefix(node.left)
    return ""


def fingerprint(node):
    """Serialise AST fields without ast.dump's version-dependent empty fields."""
    if isinstance(node, ast.AST):
        fields = [f"{name}={fingerprint(value)}" for name, value in ast.iter_fields(node)
                  if value != [] and (value is not None or name == "value" and isinstance(node, ast.Constant))]
        return f"{type(node).__name__}({', '.join(fields)})"
    if isinstance(node, list):
        return f"[{', '.join(map(fingerprint, node))}]"
    return repr(node)


def python_diagnostics(text):
    for name, node in diagnostic_calls(text):
        if name == "emit" and (message := argument(node, 2, "text")) is not None:
            level = choices(argument(node, 0, "level"))
            value = argument(node, 1, "id")
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "validated_id":
                continue  # Dynamic check codes are validated at the call site.
            ident = choices(value)
            if (level & LEVELS or None in level) and not all(
                    isinstance(word, str) and parse_mutes(word) == {word} for word in ident):
                yield fingerprint(message), node.lineno
        elif name in ("print", "write", "vprint", "record_note", "notice_once", "note_place_once"):
            position = 1 if name in ("vprint", "notice_once", "note_place_once") else 0
            strings = node.args[position:]
            if any(LABEL.match(prefix(value)) for value in strings):
                yield fingerprint(ast.Tuple(elts=strings, ctx=ast.Load())), node.lineno
        elif name in ("warn", "warning") and isinstance(node.func, ast.Attribute):
            yield fingerprint(node), node.lineno


_LUA_TOKEN = re.compile(
    r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|"
    r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[A-Za-z_][A-Za-z0-9_]*|[^\s]''',
    re.DOTALL,
)


def lua_diagnostics(text, filename=None):
    tokens = [(match[0], match.start()) for match in _LUA_TOKEN.finditer(text) if not match[0].startswith("--")]
    words = [word for word, _ in tokens]
    for index, word in enumerate(words):
        if words[index + 1:index + 2] != ["("]:
            continue
        if word in {"warn", "warning", "warn_images", "message"} and words[index - 1:index] != ["function"]:
            start = index
        elif word == "write" and words[index - 4:index] in (["io", ".", "stderr", ":"], ["io", ".", "stdout", ":"]):
            start = index - 4
        elif word == "print":
            start = index
        else:
            continue
        depth = 0
        for end in range(index + 1, len(words)):
            depth += (words[end] == "(") - (words[end] == ")")
            if depth == 0:
                break
        call = words[start:end + 1]
        first = call[6] if word == "write" else call[2]
        if (word == "write" and call[6:12] == ["os", ".", "getenv", "(", '"PDFMD_LUA_IDS"', ")"]
                and call[12] == "and" and call[14:17] == ["or", '""', ","]):
            first = call[13]
        marker = re.fullmatch(r'"\[pdfmd-lua:([a-z0-9_]+\.lua):([a-z0-9-]+)\] "', first)
        if marker and LUA_WARNING_FILTERS.get(marker[2]) == marker[1] == filename:
            continue
        if first == "diagnostic_prefix" and re.search(
                r"local function (?:warn|message|warn_images)\(diagnostic_prefix, ", text):
            continue  # The helper's callers above must supply a registered literal prefix.
        if call[:6] == ["io", ".", "stderr", ":", "write", "("]:
            literal = re.match(r"""["']\[pdfmd-lua:([a-z0-9_]+\.lua)\] (?:WARN|NOTE)  ([a-z0-9-]+): """, call[6])
            if literal and LUA_WARNING_FILTERS.get(literal[2]) == literal[1] == filename:
                continue  # The Pandoc stderr bridge records this literal ID for that filter.
        if word != "print" or any(LABEL.match(piece[1:]) for piece in call if piece.startswith(('"', "'"))):
            yield " ".join(call), text.count("\n", 0, tokens[start][1]) + 1


def unnamed_diagnostics():
    for path in diagnostic_sources(ROOT):
        text = path.read_text(encoding="utf-8")
        diagnostics = lua_diagnostics(text, path.name) if path.suffix == ".lua" else python_diagnostics(text)
        lines = text.splitlines()
        for signature, line in diagnostics:
            digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]
            location = path.relative_to(ROOT).as_posix()
            yield (location, digest), line, lines[line - 1].strip().replace("\t", " ")


class Explain(unittest.TestCase):
    def explain(self, *args):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--explain", *args],
                                  cwd=folder, capture_output=True, encoding="utf-8", timeout=30)

    def test_plain_json_and_suggestions(self):
        plain = self.explain("table-mismatch")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertIn("cells", plain.stdout)
        done = self.explain("TABLE-MISMATCH", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        item = json.loads(done.stdout)
        self.assertEqual(item["id"], "table-mismatch")
        for key in ("cause", "fix"):
            self.assertIn(item[key], plain.stdout)
        unknown = self.explain("table-mismatc", "--json")
        self.assertNotEqual(unknown.returncode, 0)
        self.assertIn("table-mismatch", json.loads(unknown.stdout)["suggestions"])
        self.assertIn("table-mismatch", self.explain("table-mismatc").stderr)
        self.assertEqual(self.explain("--json").returncode, 2)

    def test_all_registered_names_have_advice(self):
        from pdfmd_check import CODES
        from pdfmd_result.explain import catalogue

        names = set(re.findall(r"^\| `([a-z0-9-]+)`", (ROOT / "docs/generated/diagnostics.md").read_text(
            encoding="utf-8"), re.MULTILINE))
        self.assertIn("indent-div-invalid", names)
        items = catalogue()
        for name in names | set(CODES) | {"step-failed:attach-source", "engine-fallback", "usage-error"}:
            with self.subTest(name=name):
                cause, fix = items[name]
                self.assertTrue(cause and fix)
                self.assertNotEqual(cause, fix)


class DiagnosticIds(unittest.TestCase):
    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_private_metadata_keys_share_one_guard(self):
        folders = [ROOT / "lib" / package for package in ("pdfmd_lua", "pdfmd_office")]
        guard = folders[0] / "internal_metadata.lua"
        # Discover literal private keys in the same filters that consume them.
        key = re.compile(r"""(?:variables|meta)\s*\[\s*["'](pdfmd-[a-z0-9-]+)["']\s*\]""")
        controls = {name for folder in folders for script in folder.glob("*.lua") if script != guard
                    for name in key.findall(script.read_text(encoding="utf-8"))}
        controls.add("pdfmd-csv-delimiter")  # The CSV filter constructs this key at runtime.
        controls.discard("pdfmd-options")
        metadata = {name: "source value" for name in controls}
        done = subprocess.run(["pandoc", "-f", "markdown", "-t", "json", "--lua-filter", str(guard)],
                              input=f"---\n{json.dumps(metadata)}\n---\n\nBody.\n",
                              capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(controls.intersection(json.loads(done.stdout)["meta"]), set())

    def test_inactive_filter_marker_is_ordinary_stderr(self):
        from pdfmd_base import pandoc_run

        shipped = ROOT / "lib" / "pdfmd_lua" / "cellalign.lua"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        same_name = Path(folder.name) / shipped.name
        same_name.write_text("-- unrelated filter\n", encoding="utf-8")
        for argv in (["pandoc", "-o", str(shipped)],
                     ["pandoc", "--lua-filter", str(same_name)],
                     ["pandoc", "-o", "-L" + str(shipped)],
                     ["pandoc", "--pdf-engine-opt", "--lua-filter=" + str(shipped)],
                     ["pandoc", "-V", "-L", str(shipped)]):
            with self.subTest(argv=argv), mock.patch("pdfmd_log.emit") as emit, \
                    mock.patch("pdfmd_engines.memory.run") as run:
                lines = ("WARN  cell-tag-length: [pdfmd-lua:cellalign.lua] unrelated warning\n"
                         "[pdfmd-lua:cellalign.lua] WARN  cell-tag-length: unrelated warning\n")
                run.return_value = subprocess.CompletedProcess(argv, 0, stderr=lines)
                self.assertEqual(pandoc_run(argv).stderr, lines)
                emit.assert_not_called()

    def test_a_writer_output_name_does_not_attribute_a_lua_warning(self):
        from pdfmd_base import pandoc_run

        argv = ["pandoc", "-o", "output-cellalign.lua",
                "--lua-filter", str(ROOT / "lib" / "pdfmd_lua" / "cellalign.lua")]
        plain = ("WARN  cell-tag-length: a warning from a different source\n"
                 "WARN  .csv: could not open '[pdfmd-lua:cellalign.lua] WARN  cell-tag-length: example.csv'\n")
        marked = "[pdfmd-lua:cellalign.lua] WARN  cell-tag-length: a table warning\n"
        for binary in (False, True):
            with self.subTest(binary=binary), mock.patch("pdfmd_log.emit") as emit, \
                    mock.patch("pdfmd_engines.memory.run") as run:
                stderr = plain + marked
                run.return_value = subprocess.CompletedProcess(argv, 0, stderr=stderr.encode() if binary else stderr)
                result = pandoc_run(argv)
                self.assertEqual(result.stderr, plain.encode() if binary else plain)
                emit.assert_called_once_with("warning", "cell-tag-length", "WARN  cell-tag-length: a table warning",
                                             file=sys.stderr)

    def test_default_filter_attribution_caps_the_number_and_size_of_reads(self):
        import pdfmd  # noqa: F401 -- bind the core used by the defaults reader
        from pdfmd_log import _lua_warning_scripts

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shipped = ROOT / "lib" / "pdfmd_lua" / "cellalign.lua"
            data = ("filters: [" + json.dumps(shipped.as_posix()) + "]\n").encode("utf-8")
            (root / "parent.yaml").write_bytes(b"defaults: [child.yaml, child.yaml]\n")
            (root / "child.yaml").write_bytes(data)
            for files, size, present, key in (
                (1, len(data), False, "pandoc-defaults-attribution-max-files"),
                (2, len(data) - 1, False, "pandoc-defaults-attribution-max-bytes"),
                (2, len(data), True, None), (3, len(data) + 1, True, None),
            ):
                config = {"pandoc-defaults-attribution-max-files": files,
                          "pandoc-defaults-attribution-max-bytes": size}
                layers = [("user", root / "config.yaml", config)]
                with self.subTest(files=files, size=size), \
                        mock.patch("pdfmd_config.global_option_layers", return_value=layers), \
                        mock.patch("pdfmd_config.limits.emit") as emit:
                    found = _lua_warning_scripts(["pandoc", "--defaults=parent.yaml"], root)
                    self.assertEqual("cellalign.lua" in found, present)
                    if key:
                        self.assertEqual(emit.call_count, 1)
                        self.assertEqual(emit.call_args.args[:2], ("note", "context-free-read-cap"))
                        self.assertIn(key, emit.call_args.args[2])
                        self.assertIn("Raise", emit.call_args.args[2])
                    else:
                        emit.assert_not_called()

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_shipped_filter_selected_by_defaults_attributes_its_warning(self):
        import pdfmd  # noqa: F401 -- bind the core used by the defaults reader
        from pdfmd_base import pandoc_run

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shipped = ROOT / "lib" / "pdfmd_lua" / "cellalign.lua"
            (root / "settings.yaml").write_text(
                "filters:\n  - " + json.dumps(shipped.as_posix()) + "\n", encoding="utf-8")
            for options in (["--defaults", "settings.yaml"], ["-sdsettings.yaml"],
                            ["-Ndsettings.yaml"], ["-pNid", "settings.yaml"]):
                with self.subTest(options=options), mock.patch("pdfmd_log.emit") as emit:
                    done = pandoc_run(
                        ["pandoc", "-f", "markdown", "-t", "latex", *options],
                        cwd=root, input="| <pt w=boguscm> A | B |\n|---|---|\n| X | Y |\n",
                        capture_output=True, encoding="utf-8", timeout=20)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertNotIn("[pdfmd-lua:cellalign.lua]", done.stderr)
                    self.assertTrue(any(call.args[:2] == ("warning", "cell-tag-length") for call in emit.call_args_list))

    @unittest.skipIf(os.name == "nt", "Windows filenames cannot contain the marker's colon")
    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_csv_filename_marker_stays_in_pandoc_stderr(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            name = "missing [pdfmd-lua:cellalign.lua] fixture.csv"
            source = root / "table.md"
            source.write_text(f'::: {{.csv file="{name}"}}\n:::\n', encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), source.name,
                                   "--to", "html", "--json", "--no-backup"], cwd=root,
                                  capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn(f"could not open '{name}'", done.stderr)
            self.assertNotIn('"id": "cell-tag-length"', done.stdout)

    def test_lua_ids_keep_text_and_require_the_shipped_filter(self):
        from pdfmd_log import lua_warnings

        marker = "[pdfmd-lua:diagram.lua:diagram-draw] "
        text = "WARN  diagram: could not draw a diagram"
        shipped = ROOT / "lib" / "pdfmd_lua" / "diagram.lua"
        for binary in (True, False):
            for active in (True, False):
                raw = marker + text + "\n"
                result = subprocess.CompletedProcess([], 0, stderr=raw.encode() if binary else raw)
                with mock.patch("pdfmd_log.emit") as emit:
                    lua_warnings(result, ["pandoc", "--lua-filter" if active else "-o", str(shipped)])
                    if active:
                        emit.assert_called_once_with("warning", "diagram-draw", text, file=sys.stderr)
                        self.assertFalse(result.stderr)
                    else:
                        emit.assert_not_called()
                        self.assertTrue(result.stderr)

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_csv_warning_can_be_muted_without_losing_its_id(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.md"
            path.write_text('::: {.csv file="missing.csv"}\n:::\n', encoding="utf-8")
            for mute in ([], ["--mute", "csv-open"]):
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), path.name,
                                       "--to", "html", "--json", "--no-backup", "--rewrite", *mute],
                                      cwd=folder, capture_output=True, encoding="utf-8", timeout=30)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("[pdfmd-lua:", done.stderr)
                self.assertEqual("could not open 'missing.csv'" in done.stderr, not mute)
                self.assertIn("csv-open", [w["id"] for w in json.loads(done.stdout)["warnings"]])

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_indent_warning_keeps_its_text_and_id(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.md"
            path.write_text("::: .indent3in\nx\n:::\n", encoding="utf-8")
            for mute in ([], ["--mute", "indent-div-invalid"]):
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), path.name,
                                       "--to", "html", "--json", "--no-backup", "--rewrite", *mute],
                                      cwd=folder, capture_output=True, encoding="utf-8", timeout=30)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("[pdfmd-lua:", done.stderr)
                self.assertEqual("WARN  indent: '.indent3in'" in done.stderr, not mute)
                self.assertIn("indent-div-invalid", [w["id"] for w in json.loads(done.stdout)["warnings"]])

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_calc_warning_follows_the_build_stream(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.md"
            path.write_text("---\ntitle: Example\n---\n\nA `ghost`{=} here.\n", encoding="utf-8")
            for flags in ([], ["--json"], ["--json", "--strict", "--mute", "calc-inline"]):
                with self.subTest(flags=flags):
                    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), path.name,
                                           "--to", "html", "--no-backup", "--rewrite", *flags],
                                          cwd=folder, capture_output=True, encoding="utf-8", timeout=30)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    warning = "WARN  calc: `ghost`"
                    self.assertEqual(done.stdout.count(warning), int(not flags))
                    self.assertEqual(done.stderr.count(warning), int(flags == ["--json"]))
                    if flags:
                        ids = [w["id"] for w in json.loads(done.stdout)["warnings"]]
                        self.assertEqual(ids.count("calc-inline"), 1)

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_docx_prints_each_calc_warning_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.md"
            for count in (1, 2):
                with self.subTest(count=count):
                    path.write_text("A `ghost`{=} here.\n\n" * count, encoding="utf-8")
                    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), path.name,
                                           "-o", "out.docx", "--no-backup", "--rewrite"],
                                          cwd=folder, capture_output=True, encoding="utf-8", timeout=30)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    warning = "WARN  calc: `ghost`"
                    self.assertEqual((done.stdout + done.stderr).count(warning), count)
                    self.assertEqual(done.stdout.count(warning), count)

    def test_a_result_without_captured_stderr_is_left_alone(self):
        from pdfmd_log import lua_warnings

        for stderr in (None, mock.Mock()):
            with self.subTest(stderr=type(stderr).__name__):
                result = subprocess.CompletedProcess(["pandoc"], 0, stderr=stderr)
                lua_warnings(result)
                self.assertIs(result.stderr, stderr)

    def test_all_unnamed_diagnostics_are_grandfathered(self):
        self.assert_grandfathered(ALLOWLIST.read_text(encoding="utf-8"), unnamed_diagnostics())

    def test_fingerprints_omit_optional_empty_fields(self):
        self.assertEqual(list(python_diagnostics("logger.warning(None, arguments())")), [
            ("Call(func=Attribute(value=Name(id='logger', ctx=Load()), attr='warning', ctx=Load()), "
             "args=[Constant(value=None), Call(func=Name(id='arguments', ctx=Load()))])", 1)
        ])

    def assert_grandfathered(self, entries, diagnostics):
        allowed = {}
        for row in entries.splitlines():
            if not row or row.startswith("#"):
                continue
            location, digest, _, *count = row.split("\t")
            key = location, digest
            self.assertNotIn(key, allowed, f"Duplicate allowlist entry: {location} {digest}")
            self.assertLessEqual(len(count), 1, f"Invalid allowlist row: {row}")
            allowed[key] = int(count[0]) if count else 1
            self.assertGreater(allowed[key], 0, f"Invalid occurrence count: {row}")
        self.assertLessEqual(sum(allowed.values()), BASELINE_COUNT, "The allowlist may only shrink")
        new = []
        for key, line, excerpt in diagnostics:
            if allowed.get(key, 0):
                allowed[key] -= 1
            else:
                new.append(f"{key[0]}:{line}: {excerpt}")
        self.assertFalse(new, "Give each new diagnostic a --mute ID.\n" + "\n".join(new))
        unused = [f"{location} {digest} ({count})" for (location, digest), count in allowed.items() if count]
        self.assertFalse(unused, "Remove unused allowlist occurrences.\n" + "\n".join(unused))

    def test_dynamic_validated_ids(self):
        from pdfmd_check import CODES
        from pdfmd_log import validated_id

        for code in CODES:
            self.assertEqual(validated_id(code), code)
        for bad in ("", None, "A", "a,b", " a"):
            with self.assertRaises(ValueError):
                validated_id(bad)

    def test_new_warnings_require_an_id(self):
        self.assertEqual(len(list(python_diagnostics('emit("warning", None, "a warning")'))), 1)
        ident = "a-warning"
        self.assertEqual(list(python_diagnostics(f'emit("warning", {ident!r}, "a warning")')), [])
        token = MUTED.set(parse_mutes(ident))
        try:
            self.assertTrue(is_muted(ident))
        finally:
            MUTED.reset(token)
        self.assertEqual(len(list(python_diagnostics('print("NOTE  a note")'))), 1)
        self.assertEqual(len(list(lua_diagnostics('io.stderr:write("WARN  a warning")'))), 1)
        named = 'io.stderr:write("[pdfmd-lua:internal_metadata.lua] WARN  internal-key-ignored: a warning")'
        self.assertEqual(list(lua_diagnostics(named, "internal_metadata.lua")), [])
        self.assertEqual(len(list(lua_diagnostics(named, "some_other_filter.lua"))), 1)
        self.assertEqual(len(list(lua_diagnostics(named.replace("internal-key-ignored", "unknown"), "internal_metadata.lua"))), 1)


    def test_noncanonical_ids_require_correction(self):
        for ident in ("", " a-warning", "a-warning ", "A-Warning", "a-warning,other"):
            with self.subTest(ident=ident):
                self.assertEqual(len(list(python_diagnostics(f'emit("warning", {ident!r}, "text")'))), 1)

    def test_allowlist_rejects_a_stale_row_or_occurrence(self):
        key = ("source.py", "1234567890123456")
        row = "\t".join((*key, "diagnostic"))
        cases = [(row, []), (row + "\t2", [(key, 1, "diagnostic")])]
        for content, diagnostics in cases:
            with self.subTest(content=content), self.assertRaisesRegex(AssertionError, "Remove unused allowlist"):
                self.assert_grandfathered(content, diagnostics)

    def test_allowlist_rejects_duplicate_rows(self):
        key = ("source.py", "1234567890123456")
        row = "\t".join((*key, "diagnostic"))
        diagnostics = [(key, 1, "diagnostic"), (key, 2, "diagnostic")]
        with self.assertRaisesRegex(AssertionError, "Duplicate allowlist entry"):
            self.assert_grandfathered("\n".join((row, row)), diagnostics)
