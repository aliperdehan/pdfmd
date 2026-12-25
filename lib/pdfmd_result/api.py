"""One-shot build requests. Run the same CLI in a child so its state stays local.

The command supplies a project-checked file and optional engine. The only core
read is the path to the running pdfmd module, including in an unpacked zipapp.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from pdfmd_base import core


def failure(ident, message):
    return {"ok": False, "error": {"id": ident, "message": message, "fix": None, "summary": message}}


def build_command(source: Path, engine: str = "", profile: str | None = None, words: tuple = ("--to", "pdf"), output: Path | None = None) -> list[str]:
    """The pdfmd that is running, asked for one file and its record on stdout (its progress goes to stderr): the PDF, or what the `words` of an
    export format make, written as `output`."""
    command = [sys.executable, str(Path(core.__file__).resolve()), "--json", *words]
    if output is not None:
        command.append("--out=" + str(output))
    if engine:
        command.append("--engine=" + engine)
    if profile:
        command.extend(["--profile", profile])
    return [*command, str(source)]


def build(source: Path, engine: str, profile: str | None, **export):
    try:
        done = subprocess.run(build_command(source, engine, profile, **export), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              env={**os.environ, "PDFMD_NO_PROMPT": "1"})
        receipt = json.loads(done.stdout)
    except (OSError, ValueError) as error:
        return failure("build-failed", str(error))
    if not isinstance(receipt, dict) or "error" not in receipt:
        return failure("build-failed", "The build did not return a receipt.")
    if receipt["error"] is not None:
        return {"ok": False, "result": receipt, "error": receipt["error"]}
    return {"ok": True, "result": receipt}
