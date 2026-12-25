"""The append-only diagnostic log requested for a build."""

from __future__ import annotations

import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from pdfmd_base import UsageError, core


CURRENT = ContextVar("transcript", default=None)


@contextmanager
def append_file(path: Path):
    with path.open("ab", buffering=0) as handle:
        if os.name != "nt":
            yield handle
            return
        # The Windows C runtime seeks to the end for O_APPEND. Lock byte zero
        # across the seek and writes so two workers cannot write at the same offset.
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield handle
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


LOG_START_RE = re.compile(rb"pdfmd [0-9][^ ]*  [0-9]{4}-[0-9]{2}-[0-9]{2}T")


class Transcript:
    def __init__(self, path: Path | None = None, *, pending=False):
        self.path = path
        self.pending = [] if pending else None
        self.defer_write_errors = False
        self.write_error: SystemExit | None = None

    def add(self, text: str, *, muted=False) -> None:
        lines = [line + (" (muted)" if muted else "") for line in text.splitlines()]
        if self.pending is not None:
            self.pending.extend(lines)
        elif self.path is not None:
            try:
                self.append(self.path, lines)
            except SystemExit as error:
                if not self.defer_write_errors:
                    raise
                self.write_error = error
                self.path = None

    @staticmethod
    def append(path: Path, lines: list[str]) -> None:
        if not lines:
            return
        try:
            with append_file(path) as handle:
                for line in lines:
                    data = (line + "\n").encode("utf-8", errors="backslashreplace")
                    if handle.write(data) != len(data):
                        raise OSError("short write")
        except OSError as error:
            raise SystemExit(f"ERROR  --log: {path}: {error.strerror or error}") from None

    def start(self, path: Path | None, source: Path, output: Path, metadata=(), *, companions=()) -> None:
        if path is not None:
            from datetime import datetime
            from pdfmd_config.project_styles import selected_inputs

            inputs = selected_inputs() | {source, core.DISPLAY_ALIAS.get(source, source), output, *metadata, *companions}
            resolved = path.resolve()
            if any(resolved == item.resolve() or same_file(resolved, item) for item in inputs):
                raise UsageError(f"ERROR  --log: {path} is the build input or output")
            stamp = datetime.now().astimezone().isoformat(timespec="seconds")
            label = f"{core.display_path(source)} > {core.display_path(output)}"
            label = label.replace("\r", r"\r").replace("\n", r"\n")
            self.append(path, [f"pdfmd {core.PDFMD_VERSION}  {stamp}  {label}", *(self.pending or [])])
        self.path = path
        self.pending = None


def is_log(path: Path) -> bool:
    """Whether ``path`` starts as a log does that `start` wrote, or is not there yet."""
    try:
        with path.open("rb") as handle:
            return LOG_START_RE.match(handle.read(200)) is not None
    except FileNotFoundError:
        return not path.is_symlink()
    except OSError:
        return False


def same_file(left: Path, right: Path) -> bool:
    try:
        return left.samefile(right)
    except OSError:
        return False


@contextmanager
def scope(path: Path | None = None, *, pending=False):
    log = Transcript(path, pending=pending)
    token = CURRENT.set(log)
    try:
        yield log
    except SystemExit as error:
        if isinstance(error.code, str) and not error.code.startswith("ERROR  --log:"):
            log.add(f"ERROR  {error.code}")
        raise
    finally:
        CURRENT.reset(token)


def recording() -> bool:
    log = CURRENT.get()
    return log is not None and (log.path is not None or log.pending is not None)


def defer_output_write_errors() -> None:
    """Once the writer succeeds, let output housekeeping finish before reporting a log error."""
    if (log := CURRENT.get()) is not None:
        log.defer_write_errors = True


def check_output_write_errors() -> None:
    if (log := CURRENT.get()) is not None:
        log.defer_write_errors = False
        if log.write_error is not None:
            raise log.write_error


def record(text: str, *, muted=False) -> None:
    log = CURRENT.get()
    if log is not None and (log.path is not None or log.pending is not None):
        log.add(text, muted=muted)


@contextmanager
def result_scope(batch: bool, result):
    if batch:
        with scope(getattr(result, "log_path", None)):
            yield
    else:
        yield


def destination(cli: Path | None, document: Path, metadata=()) -> Path | None:
    from pdfmd_log import output_setting

    if cli is None and core.load_package("pdfmd_config").ISOLATED.get():
        return None
    value = cli if cli is not None else output_setting("log", document, metadata)
    if value is None or value is False or value == "":
        return None
    if cli is None and not isinstance(value, str):
        raise UsageError(f"ERROR  --log: {document}: pdfmd-options.log must be a file path")
    try:
        path = Path(value).expanduser()
    except RuntimeError:
        raise UsageError(f"ERROR  --log: {value}: cannot resolve the home directory") from None
    return path.absolute() if cli is not None else document.parent / path
