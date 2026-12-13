"""Non-interactive doctor repairs. The only core read is the running pdfmd path."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from pdfmd_base import core
from pdfmd_log import emit

# Each entry binds a doctor check to a specific built-in installer. Neither a
# project's tool descriptions nor a package manager's advice can supply argv.
_INSTALL = {
    "pandoc": "pandoc",
    "pandoc-version": "pandoc",
    "pdf-engines": "typst",
    "smoke-test": "typst",
    "weasyprint-math": "math:mathjax",
    "font:main": "fonts:core",
    "font:mono": "fonts:core",
    "emoji-font": "emoji",
    "cjk-font": "fonts:cjk-sc",
    "batchocr": "batchocr",
}


def apply(missing):
    ok = True
    attempted = set()
    for row in missing:
        need, command = row["need"], row["cmd"]
        kind = _INSTALL.get(need)
        if not kind or command != f"pdfmd --install {kind}":
            emit("error", "doctor-fix-refused", f"ERROR  --fix cannot run the advice for {need}.", file=sys.stderr)
            ok = False
            continue
        if kind in attempted:
            continue
        attempted.add(kind)
        # Invoke this copy and keep the installer's output off the JSON stream.
        try:
            flags = [f"--{key}={path}" for key, path in core.INSTALL_DIRS_CLI.items()]
            done = subprocess.run([sys.executable, str(Path(core.__file__).resolve()), *flags, "--install", kind],
                                  stdin=subprocess.DEVNULL, stdout=sys.stderr,
                                  env={**os.environ, "PDFMD_NO_PROMPT": "1", "PIP_NO_INPUT": "1"})
            if done.returncode == 0:
                continue
            reason = f"exit {done.returncode}"
        except OSError as error:
            reason = str(error)
        emit("error", "doctor-fix-failed", f"ERROR  {command} failed ({reason}).", file=sys.stderr)
        ok = False
    return ok
