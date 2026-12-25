"""v3.28.32: every file of pdfmd parses on the oldest Python it supports (3.9). A backslash inside an f-string's braces,
nested quotes of the same kind and the like are errors there and fine on 3.12+, where the suite mostly runs: such a line
went unseen for days and broke every Word/ODF build on 3.9-3.11 (pdfmd_office/properties.py, v3.28.5). v3.35.167: and no
file has an annotation that parses there but fails when the module loads (`str | None`, pdfmd_office/page_numbers.py)."""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
SKIPPED = {".git", "__pycache__", "dist", "build"}
CHECK = ("import ast, pathlib, sys\nbad = []\nfor name in sys.argv[1:]:\n"
         "    try:\n        ast.parse(pathlib.Path(name).read_text(encoding='utf-8'), filename=name)\n"
         "    except SyntaxError as error:\n        bad.append(f'{name}:{error.lineno}: {error.msg}')\n"
         "print('\\n'.join(bad))\nsys.exit(1 if bad else 0)\n")


def sources() -> list[str]:
    return sorted(str(path) for path in ROOT.rglob("*.py") if not SKIPPED & set(path.relative_to(ROOT).parts))


def unions_read_at_load(text: str) -> list[int]:
    """The lines whose annotation is a union written with `|`, in a file that does not postpone its annotations: Python 3.9
    evaluates them when the module loads, and there `str | None` is a TypeError."""
    tree = ast.parse(text)
    if any(isinstance(node, ast.ImportFrom) and node.module == "__future__" and any(name.name == "annotations" for name in node.names)
           for node in tree.body):
        return []
    found: list = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            found += [arg.annotation for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg] if arg is not None]
            found.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            found.append(node.annotation)
    return sorted({note.lineno for note in found if note is not None
                   and any(isinstance(part, ast.BinOp) and isinstance(part.op, ast.BitOr) for part in ast.walk(note))})


def older_pythons() -> list[str]:
    """This interpreter when it is older than 3.12, and the other old ones on PATH (and macOS's own 3.9)."""
    found: list[str] = []
    for name in ("python3.9", "python3.10", "python3.11", "/usr/bin/python3"):
        path = shutil.which(name)
        if path and path not in found:
            found.append(path)
    if sys.version_info < (3, 12) and sys.executable not in found:
        found.append(sys.executable)
    old = []
    for path in found:
        try:
            version = subprocess.run([path, "-c", "import sys; print(sys.version_info[0] * 100 + sys.version_info[1])"],
                                     capture_output=True, text=True, encoding="utf-8", timeout=30).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            continue
        if version.isdigit() and int(version) < 312:
            old.append(path)
    return old


class OldPython(unittest.TestCase):
    def test_every_file_parses_on_the_oldest_python_here(self):
        pythons = older_pythons()
        if not pythons:
            self.skipTest("no Python older than 3.12 on this machine (CI's matrix runs it on 3.9)")
        files = sources()
        self.assertGreater(len(files), 50)
        for python in pythons:
            with self.subTest(python):
                done = subprocess.run([python, "-c", CHECK, *files], capture_output=True, text=True, encoding="utf-8", timeout=300)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_no_annotation_fails_on_3_9_when_its_module_loads(self):
        bad = [f"{Path(name).relative_to(ROOT).as_posix()}:{line}" for name in sources()
               for line in unions_read_at_load(Path(name).read_text(encoding="utf-8"))]
        self.assertEqual(bad, [], "`X | Y` in an annotation needs `from __future__ import annotations` on Python 3.9")

    def test_that_check_itself(self):
        for text in ("def f(a: str | None): pass", "def f(*, a: str | None = None): pass", "def f() -> list[int | str]: pass",
                     "class C:\n    a: int | None = None", "async def f(*a: int | str): pass"):
            with self.subTest(text):
                self.assertEqual(len(unions_read_at_load(text)), 1)
                self.assertEqual(unions_read_at_load("from __future__ import annotations\n" + text), [])
        self.assertEqual(unions_read_at_load("flags = 1 | 2\ndef f(a: str = 'x' or None): return 1 | 2"), [])

    def test_the_check_itself_finds_a_backslash_in_an_f_string_on_3_9(self):
        if sys.version_info >= (3, 12):
            self.skipTest("3.12+ accepts it")
        with self.assertRaises(SyntaxError):
            ast.parse("x = f'{y[\"a\\\\\"]}'")


if __name__ == "__main__":
    unittest.main()
