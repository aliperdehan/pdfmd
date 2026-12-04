"""Per-invocation warning, note and error totals."""

from __future__ import annotations

import os
import re
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar

from pdfmd_base import core


CURRENT = ContextVar("diagnostic_summary", default=None)
LEVELS = ("warning", "note", "error")
_CHILD_SUMMARY = "PDFMD_CHILD_SUMMARY"
RETURNED = re.compile(r"^\s*(WARN\b|\[WARNING\]|NOTE\b)")


class Summary:
    def __init__(self):
        self.counts = Counter()
        self.requested = False
        self.batch_result_visible = None

    def include_result(self, visible: bool) -> None:
        self.batch_result_visible = bool(self.batch_result_visible or visible)

    def result_visible(self) -> bool:
        from pdfmd_log import CHATTER

        if self.batch_result_visible is None:
            return CHATTER.get() != "off"
        return self.batch_result_visible

    def show(self):
        from pdfmd_log import chatter_scope, emit

        if self.requested and self.result_visible():
            parts = [f"{count} {level}{'s' if count != 1 else ''}"
                     for level in LEVELS if (count := self.counts[level])]
            if parts:
                with chatter_scope("result"):
                    emit("result", None, ", ".join(parts))


@contextmanager
def scope(*, display=False):
    destination = os.environ.pop(_CHILD_SUMMARY, None) if display else None
    tally = Summary()
    token = CURRENT.set(tally)
    try:
        yield tally
    except SystemExit as error:
        if isinstance(error.code, str) and (not display or not hasattr(error, "diagnostic_counts")):
            tally.counts["error"] += 1
        raise
    finally:
        try:
            if destination is not None:
                import json

                with open(destination, "x", encoding="utf-8") as handle:
                    json.dump([tally.counts, tally.requested, tally.result_visible()], handle)
            elif display:
                tally.show()
        finally:
            CURRENT.reset(token)


def select(cli, document, metadata=(), *, batch=False) -> None:
    from pdfmd_log import output_setting

    tally = CURRENT.get()
    if tally is not None:
        wanted = bool(cli or core.option_flag(output_setting("summary", document, metadata)))
        tally.requested = wanted or (batch and tally.requested)
        if batch:
            include_result()


def include_result() -> None:
    from pdfmd_log import CHATTER

    tally = CURRENT.get()
    if tally is not None:
        tally.include_result(CHATTER.get() != "off")


def count(level: str) -> None:
    tally = CURRENT.get()
    if tally is not None and level in LEVELS:
        tally.counts[level] += 1


def returned_diagnostics(text, previously_seen=()) -> None:
    """Count warnings and notes returned by an engine, including those a strict failure will quote."""
    if isinstance(text, str):
        from pdfmd_base import result_event

        result_event("writer", text)
    if CURRENT.get() is None or not isinstance(text, str):
        return
    known = {line.strip() for line in previously_seen}
    for line in text.splitlines():
        match = RETURNED.match(line)
        if match and line.strip() not in known:
            count("note" if match[1] == "NOTE" else "warning")


def collect(result):
    tally = CURRENT.get()
    if tally is not None:
        tally.counts.update(getattr(result, "diagnostic_counts", {}))


@contextmanager
def child_environment(*, child_visibility=False, **overrides):
    """Ask a pdfmd child for structured totals instead of its own summary line."""
    import json
    from pathlib import Path
    from tempfile import TemporaryDirectory

    environment = {**os.environ, **overrides}
    tally = CURRENT.get()
    if tally is None:
        yield environment
        return
    with TemporaryDirectory(prefix="pdfmd-summary-") as folder:
        result = Path(folder) / "summary.json"
        yield {**environment, _CHILD_SUMMARY: str(result)}
        if result.is_file():
            counts, requested, visible = json.loads(result.read_text(encoding="utf-8"))
            tally.counts.update(counts)
            tally.requested |= requested
            if child_visibility:
                tally.include_result(visible)


def run_child(command) -> int:
    """Run pdfmd with its diagnostic totals returned to this invocation."""
    import subprocess

    with child_environment(child_visibility=True) as environment:
        return subprocess.run(command, env=environment).returncode
