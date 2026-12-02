"""New diagnostics need IDs accepted by --mute (D191)."""

from __future__ import annotations

import ast
import hashlib
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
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


def python_diagnostics(text):
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        name = name_of(node.func)
        if name == "emit" and (message := argument(node, 2, "text")) is not None:
            level = choices(argument(node, 0, "level"))
            ident = choices(argument(node, 1, "id"))
            if (level & LEVELS or None in level) and not all(isinstance(word, str) and word.strip() for word in ident):
                yield ast.dump(message), node.lineno
        elif name in ("print", "write", "vprint", "record_note", "notice_once", "note_place_once"):
            position = 1 if name in ("vprint", "notice_once", "note_place_once") else 0
            strings = node.args[position:]
            if any(LABEL.match(prefix(value)) for value in strings):
                yield ast.dump(ast.Tuple(elts=strings, ctx=ast.Load())), node.lineno
        elif name in ("warn", "warning") and isinstance(node.func, ast.Attribute):
            yield ast.dump(node), node.lineno


_LUA_TOKEN = re.compile(
    r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|"
    r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[A-Za-z_][A-Za-z0-9_]*|[^\s]''',
    re.DOTALL,
)


def lua_diagnostics(text):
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
        scanner = lua_diagnostics if path.suffix == ".lua" else python_diagnostics
        lines = text.splitlines()
        for signature, line in scanner(text):
            digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]
            location = path.relative_to(ROOT).as_posix()
            yield (location, digest), line, lines[line - 1].strip().replace("\t", " ")


class DiagnosticIds(unittest.TestCase):
    def test_all_unnamed_diagnostics_are_grandfathered(self):
        allowed = Counter(
            tuple(line.split("\t", 2)[:2])
            for line in ALLOWLIST.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")
        )
        self.assertLessEqual(sum(allowed.values()), BASELINE_COUNT, "The allowlist may only shrink")
        new = []
        for key, line, excerpt in unnamed_diagnostics():
            allowed[key] -= 1
            if allowed[key] < 0:
                new.append(f"{key[0]}:{line}: {excerpt}")
        self.assertFalse(new, "Give each new diagnostic a --mute ID.\n" + "\n".join(new))

    def test_new_warnings_require_an_id(self):
        self.assertEqual(len(list(python_diagnostics('emit("warning", None, "a warning")'))), 1)
        self.assertEqual(list(python_diagnostics('emit("warning", "a-warning", "a warning")')), [])
        self.assertEqual(len(list(python_diagnostics('print("NOTE  a note")'))), 1)
        self.assertEqual(len(list(lua_diagnostics('io.stderr:write("WARN  a warning")'))), 1)
