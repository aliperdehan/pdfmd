"""Trusted destinations. Never derive a search path from the document cascade."""
from __future__ import annotations

import os
from pathlib import Path

from pdfmd_base import core

SETTINGS = {
    "fonts-dir": "Folder for downloaded fonts, including emoji. Overrides data-dir/fonts.",
    "tools-dir": "Folder for downloaded programs and launchers. Overrides data-dir/bin.",
    "kits-dir": "Folder for installed kits. Overrides data-dir/kits.",
    "templates-dir": "Folder for templates. Pins go under installed/. Overrides data-dir/templates.",
    "csl-dir": "Folder for CSL styles. Pins go under installed/. Overrides data-dir/csl.",
    "math-dir": "Parent of katex and mathjax. Overrides the data root for these downloads.",
    "ocr-data-dir": "Folder for OCR language files. Overrides data-dir/tessdata.",
    "graphviz-dir": "Folder for Graphviz releases. Launchers use tools-dir.",
    "calibre-dir": "Folder for Calibre downloads. A system package manager chooses its own location.",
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


def original(kind: str) -> Path | None:
    """The original paths, including the exceptions outside the data root."""
    from . import default_data_root

    if kind == "kits":
        config = core.config_path()
        return None if config is None else config.parent / "kits"
    if kind == "templates":
        return core.config_root() / "templates"
    if kind == "csl":
        return core.cache_root() / "csl"
    if kind == "calibre-app":
        return Path.home() / "Applications"
    return default_data_root() / child(kind)


def child(kind: str) -> str:
    return {"tools": "bin", "ocr-data": "tessdata", "calibre-app": "calibre"}.get(kind, kind)


def destination(kind: str) -> Path | None:
    """The write target. Only kits can be disabled, when there is no user config."""
    if kind in ("katex", "mathjax"):
        return (setting("math-dir") or core.data_root()) / kind
    override = setting(("calibre" if kind == "calibre-app" else kind) + "-dir")
    if override is not None:
        return override
    if kind in ("kits", "templates", "csl", "calibre-app") and not setting("data-dir"):
        return original(kind)
    return core.data_root() / child(kind)


def kit_folders():
    if folder := core.kits_install_directory():
        label = "the kits/ folder beside the config file" if folder == original("kits") else "the kit install folder"
        yield label, folder
