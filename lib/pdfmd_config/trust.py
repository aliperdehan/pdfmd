"""The user-owned folder trust lists. Uses core.config_root, core.atomic_write_text and core.display_path."""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path

from pdfmd_base import core


FOLDERS = "trusted-folders.txt"
LEGACY = "trusted-lua-folders.txt"


def _read_lines(path: Path) -> list[str]:
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            if path.name == LEGACY:
                return handle.read().splitlines(keepends=True)
            return handle.readlines()
    except FileNotFoundError:
        return []


def _folder(path: Path, line: str) -> Path | None:
    if path.name == LEGACY:
        if line.startswith("#"):
            return None
        line = line.strip()
    else:
        line = line.rstrip("\r\n")
    entry = Path(line)
    return entry if entry.is_absolute() else None


def trusted_folder_entries() -> list[tuple[Path, Path]]:
    """Each trusted folder and the user config file that lists it."""
    entries = {}
    root = core.config_root()
    for name in (FOLDERS, LEGACY):
        path = root / name
        try:
            lines = _read_lines(path)
        except (OSError, UnicodeError):
            continue
        for line in lines:
            folder = _folder(path, line)
            if folder is not None:
                entries[folder, path] = None
    return list(entries)


@contextmanager
def _edit_lists(root: Path):
    """Serialise updates across processes, including when a list is replaced."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".trusted-folders.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def trust_folder(folder: Path, *, include_legacy: bool = False) -> None:
    """Record a resolved folder in the current list. The alias accepts existing legacy entries."""
    if "\n" in str(folder) or "\r" in str(folder):
        raise ValueError("a trusted folder path must fit on one line")
    root = core.config_root()
    path = root / FOLDERS
    if include_legacy and any(entry == folder for entry, _ in trusted_folder_entries()):
        return
    with _edit_lists(root):
        lines = _read_lines(path)
        if any(_folder(path, line) == folder for line in lines):
            return
        if include_legacy:
            legacy = root / LEGACY
            if any(_folder(legacy, line) == folder for line in _read_lines(legacy)):
                return
        previous = "".join(lines)
        separator = "\n" if previous and not previous.endswith(("\r", "\n")) else ""
        core.atomic_write_text(path, f"{previous}{separator}{folder}\n", newline="")


def untrust_folder(folder: Path) -> bool:
    """Remove every entry for this folder, preserving unrelated lines and their endings."""
    root = core.config_root()
    if not root.exists():
        return False
    with _edit_lists(root):
        changed = {}
        for name in (FOLDERS, LEGACY):
            path = root / name
            lines = _read_lines(path)
            retained = [line for line in lines if _folder(path, line) != folder]
            if retained != lines:
                changed[path] = "".join(retained)
        for path, contents in changed.items():
            core.atomic_write_text(path, contents, newline="")
    return bool(changed)


def folder_command(parser, argument: str, *, remove: bool) -> int:
    flag = "--untrust" if remove else "--trust"
    try:
        # A missing relative folder can stay relative after resolve() on older Windows.
        folder = Path(argument).expanduser().absolute().resolve()
        if not argument or "\n" in str(folder) or "\r" in str(folder):
            parser.error(f"{flag} requires a folder path on one line")
        if not remove and not folder.is_dir():
            parser.error(f"{flag}: {argument!r} is not a directory")
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(f"{flag}: {error}")

    shown = core.display_path(folder)
    try:
        if remove:
            from .linked import unlink_file

            documents = unlink_file(folder)          # a file that --trust-file let a document read
            removed = untrust_folder(folder)
            message = "\n".join(f"{core.display_path(Path(name))} may no longer read {shown}" for name in documents) \
                or (f"Removed trust for {shown}" if removed else f"Folder {shown} was not listed")
        else:
            trust_folder(folder)
            message = f"Trusted folder {shown}"
    except (OSError, UnicodeError) as error:
        print(f"{flag}: {error}", file=sys.stderr)
        return 1
    print(message)
    return 0
