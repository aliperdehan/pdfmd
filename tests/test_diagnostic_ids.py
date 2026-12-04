"""New diagnostics need IDs accepted by --mute (D191).

Growth of the allowlist is visible in review.
"""

from __future__ import annotations

import ast
import hashlib
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
from pdfmd_log import LUA_WARNING_FILTERS, MUTED, is_muted, parse_mutes  # noqa: E402

ALLOWLIST = Path(__file__).with_name("unnamed_diagnostics.txt")

BASELINE_COUNT = 456
LEVELS = {"warning", "note", "error"}
LABEL = re.compile(r"^\s*(?:\[pdfmd\]\s*)?(?:WARN(?:ING)?\b|NOTE\b|ERROR\b|\[WARNING\])")


def name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def choices(node):
    if isinstance(node, ast.IfExp):
        return choices(node.body) | choices(node.orelse)
    return {node.value} if isinstance(node, ast.Constant) else {None}


def prefix(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return prefix(node.values[0])
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return prefix(node.left)
    return ""


def argument(call, index, name):
    if len(call.args) > index:
        return call.args[index]
    return next((item.value for item in call.keywords if item.arg == name), None)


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
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        name = name_of(node.func)
        if name == "emit" and (message := argument(node, 2, "text")) is not None:
            level = choices(argument(node, 0, "level"))
            ident = choices(argument(node, 1, "id"))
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
        if call[:6] == ["io", ".", "stderr", ":", "write", "("]:
            literal = re.match(r"""["']WARN  ([a-z0-9-]+): \[pdfmd-lua:([a-z0-9_]+\.lua)\] """, call[6])
            if literal and LUA_WARNING_FILTERS.get(literal[1]) == literal[2] == filename:
                continue  # The Pandoc stderr bridge records this literal ID for that filter.
        if word != "print" or any(LABEL.match(piece[1:]) for piece in call if piece.startswith(('"', "'"))):
            yield " ".join(call), text.count("\n", 0, tokens[start][1]) + 1


def unnamed_diagnostics():
    lib = ROOT / "lib"
    sources = [ROOT / "pdfmd.py", *lib.glob("pdfmd_*/**/*.py"), *lib.glob("pdfmd_*/**/*.lua")]
    generated = {lib / "pdfmd_inkmd", lib / "pdfmd_yaml"}
    for path in sorted(sources):
        if generated.intersection(path.parents):
            continue
        text = path.read_text(encoding="utf-8")
        diagnostics = lua_diagnostics(text, path.name) if path.suffix == ".lua" else python_diagnostics(text)
        lines = text.splitlines()
        for signature, line in diagnostics:
            digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]
            location = path.relative_to(ROOT).as_posix()
            yield (location, digest), line, lines[line - 1].strip().replace("\t", " ")


class DiagnosticIds(unittest.TestCase):
    def test_a_writer_output_name_does_not_attribute_a_lua_warning(self):
        from pdfmd_base import pandoc_run

        argv = ["pandoc", "-o", "output-cellalign.lua"]
        plain = "WARN  cell-tag-length: a warning from a different source\n"
        marked = "WARN  cell-tag-length: [pdfmd-lua:cellalign.lua] a table warning\n"
        for binary in (False, True):
            with self.subTest(binary=binary), mock.patch("pdfmd_log.emit") as emit, \
                    mock.patch("pdfmd_engines.memory.run") as run:
                stderr = plain + marked
                run.return_value = subprocess.CompletedProcess(argv, 0, stderr=stderr.encode() if binary else stderr)
                result = pandoc_run(argv)
                self.assertEqual(result.stderr, plain.encode() if binary else plain)
                emit.assert_called_once_with("warning", "cell-tag-length", "WARN  cell-tag-length: a table warning",
                                             file=sys.stderr)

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
        named = 'io.stderr:write("WARN  internal-key-ignored: [pdfmd-lua:internal_metadata.lua] a warning")'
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
