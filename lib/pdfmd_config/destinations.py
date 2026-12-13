"""Trusted destinations. Never derive a search path from the document cascade."""
from __future__ import annotations

import os
from pathlib import Path

from pdfmd_base import core

SETTINGS = {
    "fonts-dir": "Folder for downloaded fonts, including emoji. Overrides data-dir/fonts.",
    "tools-dir": "Folder for downloaded programs and launchers. Overrides data-dir/bin.",
    "data-dir": "Root for pdfmd installs. Overrides PDFMD_DATA_DIR. On builds the flag also goes to Pandoc.",
}


def expand(value: str, base: Path) -> Path:
    return base / Path(os.path.expanduser(os.path.expandvars(value)))


def command_line(args) -> dict[str, Path]:
    return {key: expand(value, Path.cwd()) for key in SETTINGS
            if (value := getattr(args, key.replace("-", "_"), None))}


def environment(key: str) -> str:
    return "PDFMD_" + key.upper().replace("-", "_")


def setting(key: str) -> Path | None:
    from . import global_option_layers

    if key in core.INSTALL_DIRS_CLI:
        return core.INSTALL_DIRS_CLI[key]
    if value := os.environ.get(environment(key)):
        return expand(value, Path.cwd())
    for _, path, options in global_option_layers():
        value = options.get(key)
        if isinstance(value, str) and value.strip():
            return expand(value, path.absolute().parent)
    return None
