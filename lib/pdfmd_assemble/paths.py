"""Paths written beneath a build, extraction or unpack folder, on every host OS."""

from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

_WINDOWS_DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]")
_WINDOWS_RESERVED = re.compile(r'[<>:"|?*\x00-\x1f]')


def check_portable_parts(parts: tuple[str, ...]) -> None:
    """Refuse Windows-reserved file and directory names on every host."""
    for part in parts:
        stem = part.partition(".")[0].rstrip(" ").upper()
        if part.endswith((".", " ")) or _WINDOWS_RESERVED.search(part) or _WINDOWS_DEVICE.fullmatch(stem):
            raise ValueError(f"Windows-reserved path component {part!r}")


def relative_parts(name: str) -> tuple[str, ...]:
    """POSIX relative components, refusing Windows roots, drives and separators too."""
    path = PurePosixPath(name)
    windows = PureWindowsPath(name)
    if (not path.parts or path.is_absolute() or windows.drive or windows.root
            or "\\" in name or "\x00" in name or ".." in path.parts
            or any(PureWindowsPath(part).drive for part in path.parts)):
        raise ValueError(f"{name!r} is not a safe relative path")
    return path.parts


def confined_destination(folder: Path, name: str) -> Path:
    """A safe relative destination whose existing links also stay beneath ``folder``."""
    target = folder.joinpath(*relative_parts(name))
    base = folder.resolve()
    resolved = target.resolve()
    # Older Windows pathlib can stop at a dangling file link. Check the path the
    # atomic writer will use when it writes through that link.
    if not resolved.is_relative_to(base) or (
            target.is_symlink() and not Path(os.path.realpath(target)).is_relative_to(base)):
        raise ValueError(f"{name!r} resolves outside its folder")
    if target.is_symlink() and not target.exists():
        raise ValueError(f"{name!r} is a dangling link")
    return target
