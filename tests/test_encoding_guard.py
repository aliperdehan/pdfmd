"""Catch locale-dependent text I/O even when CI defaults to UTF-8."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
ALLOW = Path(__file__).with_name("encoding_exceptions.txt")


def bare_calls(source):
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = getattr(func, "attr", getattr(func, "id", ""))
        kw = {k.arg: k.value for k in node.keywords}
        if "encoding" in kw:
            continue
        if name in ("read_text", "write_text"):
            if len(node.args) > int(name == "write_text"):
                continue
        elif name in ("open", "fdopen"):
            owner = getattr(getattr(func, "value", None), "id", None)
            if owner in ("Image", "tarfile", "webbrowser", "pikepdf") or (owner == "os" and name == "open"):
                continue
            index = int(isinstance(func, ast.Name) or owner in ("io", "os", "builtins"))
            mode = kw.get("mode", node.args[index] if len(node.args) > index else None)
            if "b" in str(getattr(mode, "value", "")) or len(node.args) > index + 2:
                continue
        elif not any(getattr(kw.get(k), "value", None) is True for k in ("text", "universal_newlines")):
            continue
        yield node


class EncodingGuard(unittest.TestCase):
    def test_multiline_and_binary(self):
        source = """p.read_text()
p.write_text('é')
open('doc')
p.open('rb')
subprocess.run(
    command, text=True)
subprocess.run(command, text=True, encoding='utf-8')
"""
        self.assertEqual([n.lineno for n in bare_calls(source)], [1, 2, 3, 5])

    def test_explicit_encoding(self):
        allowed = {line for line in ALLOW.read_text(encoding="utf-8").splitlines()
                   if line and not line.startswith("#")}
        issues = []
        for pattern in ("tests/*.py", "lib/**/*.py", "scripts/**/*.py"):
            for path in sorted(ROOT.glob(pattern)):
                source = path.read_text(encoding="utf-8")
                for node in bare_calls(source):
                    key = f"{path.relative_to(ROOT).as_posix()} {ast.unparse(node.func)}"
                    if key not in allowed:
                        issues.append(f"{key} at line {node.lineno}")
        self.assertTrue(not issues, "Specify encoding= for text I/O:\n" + "\n".join(issues))
