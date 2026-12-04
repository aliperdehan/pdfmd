"""Publish a build's generated path map without following links in its cache."""

from __future__ import annotations

from pathlib import Path

from . import atomic_file


def store_path_map(target: Path, payload: bytes) -> bool:
    try:
        if target.parent.resolve() != target.parent:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_symlink() and target.is_file():
            with target.open("rb") as stream:
                if stream.read(len(payload) + 1) == payload:
                    return True
        with atomic_file(target, follow_symlinks=False) as temporary:
            temporary.write_bytes(payload)
    except (OSError, RuntimeError):
        return False
    return True
