"""Identify old files left in place by a failed build."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from stat import S_ISREG

from pdfmd_base import core
from pdfmd_base import result_event
from pdfmd_log import emit


def fingerprint(path: Path) -> tuple[int, int] | None:
    try:
        info = path.stat()
    except OSError:
        return None
    if S_ISREG(info.st_mode):
        return info.st_mtime_ns, info.st_size
    return None


class Outputs:
    def __init__(self):
        self.before = {}
        self.failed = False

    def report(self):
        for path, (before, sources) in self.before.items():
            if before is None or before != fingerprint(path):
                continue
            # A refused overwrite of a source (including an alias) is not an old build.
            for source in sources:
                try:
                    if path.samefile(source):
                        break
                except OSError:
                    continue
            else:
                written = datetime.fromtimestamp(before[0] // 10**9).strftime("%Y-%m-%d %H:%M")
                message = (f"{core.display_path(path)} is from an earlier build (written {written}) "
                           "and is out of date: this build failed")
                result_event("stale_output", path, message)
                emit("error", None, f"NOTE  {message}", file=sys.stderr, counted=False)


CURRENT = ContextVar("stale_outputs", default=None)


@contextmanager
def track(outputs=None):
    outputs = Outputs() if outputs is None else outputs
    token = CURRENT.set(outputs)
    try:
        yield outputs
    except SystemExit as error:
        outputs.failed = error.code not in (0, None)
        raise
    except BaseException:
        outputs.failed = True
        raise
    finally:
        CURRENT.reset(token)
        if outputs.failed:
            outputs.report()


def remember(path: Path, *, sources=()):
    """Stat a resolved public destination once, before anything writes it."""
    if (outputs := CURRENT.get()) is not None:
        path = path.absolute()
        if path not in outputs.before:
            outputs.before[path] = fingerprint(path), tuple(sources)


def remember_build(path: Path, export=None, *, sources=()):
    if export is None or export.keep_pdf:
        remember(path, sources=sources)
    if export is not None:
        from pdfmd_crop.images import ONE_FILE

        # Other picture destinations depend on the page count of the new PDF.
        for target, destination in export.destinations(path).items():
            if target in ONE_FILE:
                remember(destination, sources=sources)
