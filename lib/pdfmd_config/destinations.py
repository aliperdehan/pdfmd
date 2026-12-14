"""Trusted destinations. Never derive a search path from the document cascade."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from pdfmd_base import core

SETTINGS = {
    "fonts-dir": "Folder for downloaded fonts, including emoji. Overrides data-dir/fonts.",
    "emoji-dir": "Font package folder for emoji, including fonts:emoji. Overrides fonts-dir.",
    "typst-dir": "Folder for the downloaded Typst executable. Overrides tools-dir.",
    "diagram-dir": "Folder for D2, resvg and Graphviz launchers. Overrides tools-dir.",
    "tools-dir": "Folder for downloaded programs and launchers. Overrides data-dir/bin.",
    "kits-dir": "Folder for installed kits. Overrides data-dir/kits.",
    "templates-dir": "Folder for templates. Pins go under installed/. Overrides data-dir/templates.",
    "csl-dir": "Folder for CSL styles. Pins go under installed/. Overrides data-dir/csl.",
    "math-dir": "Parent of katex, mathjax and versioned Python math packages.",
    "ocr-data-dir": "Folder for OCR language files. Overrides data-dir/tessdata.",
    "graphviz-dir": "Folder for Graphviz releases. Launchers use diagram-dir or tools-dir.",
    "calibre-dir": "Folder for Calibre downloads. A system package manager chooses its own location.",
    "python-dir": "Parent of the versioned Python package folders for pip extras.",
    "pikepdf-dir": "Parent of the versioned Python folder for pikepdf. Overrides python-dir.",
    "pandoc-dir": "Parent of the versioned Python folder for pypandoc_binary.",
    "translit-dir": "Parent of the versioned Python folder for transliteration packs.",
    "batchocr-dir": "Parent of the versioned Python folder for batchocr.",
    "tui-dir": "Parent of the versioned Python folder for the interactive setup package.",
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
    from pdfmd_base import default_data_root

    if kind in ("typst", "diagram"):
        return original("tools")
    if kind == "emoji":
        return original("fonts")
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
    if kind in ("typst", "diagram"):
        return core.tools_directory()
    if kind == "emoji":
        return core.fonts_directory()
    if kind in ("kits", "templates", "csl", "calibre-app") and not setting("data-dir"):
        return original(kind)
    return core.data_root() / child(kind)


def font_targets(keys):
    """Split groups only when emoji has a different destination."""
    targets = {}
    for key in keys:
        folder = destination("emoji") if key == "emoji" else core.fonts_directory()
        targets.setdefault(folder, []).append(key)
    return targets.items()


def search(kind: str, primary: Path | None = None) -> tuple[Path, ...]:
    """Existing installs remain readable. Never send installs or removals here."""
    folder = primary or destination(kind)
    if folder is None:
        return ()
    old = original(kind)
    return (folder, old) if old and old != folder else (folder,)


def fallback(folder: Path):
    from .limits import _first_report
    from pdfmd_log import emit

    if _first_report(None, "install-dir-fallback", ""):
        emit("note", "install-dir-fallback",
             f"NOTE  Found an installed asset in the old folder {folder.absolute()}. "
             "New installs use the configured destination.", file=sys.stderr)


def find_asset(kind, lookup, primary=None):
    """Consult each location for the requested asset, skipping incomplete copies."""
    for index, folder in enumerate(search(kind, primary)):
        found = lookup(folder)
        if found is not None:
            if index:
                fallback(folder)
            return found
    return None


def installed_names(kind, primary, read):
    """For doctor and the install lists. Removals still affect only the target."""
    names = set()
    for index, folder in enumerate(search(kind, primary)):
        found = set(read(folder))
        if index and found - names:
            fallback(folder)
        names.update(found)
    if kind == "fonts" and setting("emoji-dir") and "emoji" in read(destination("emoji")):
        names.add("emoji")
    return sorted(names)


def kit_folders():
    for folder in search("kits", core.kits_install_directory()):
        label = "the kits/ folder beside the config file" if folder == original("kits") else "the kit install folder"
        yield label, folder


def kit_hit(found):
    if found.source == "the kits/ folder beside the config file" and len(search("kits")) > 1:
        fallback(original("kits"))


PYTHON_KINDS = ("pandoc", "batchocr", "tui", "translit", "math", "pikepdf")


def python_setting(kind: str) -> str | None:
    return next((key for key in (kind + "-dir", "python-dir", "data-dir") if setting(key)), None)


def python_folder(kind: str = "python") -> Path:
    # Keep different Python ABIs apart, including for per-package overrides.
    base = setting(kind + "-dir") or destination("python")
    return base / f"{sys.version_info.major}.{sys.version_info.minor}"


def use_python_folder(folder: Path, stack=None):
    """After Python's environment, before any old PEP 668 fallback."""
    if not folder.is_dir() or str(folder) in sys.path:
        return
    old = str(original("python") / folder.name)
    sys.path.insert(sys.path.index(old) if old in sys.path else len(sys.path), str(folder))
    if stack is not None:
        stack.callback(sys.path.remove, str(folder))


def use_python_folders(stack):
    for kind in PYTHON_KINDS:
        if python_setting(kind):
            use_python_folder(python_folder(kind), stack)
