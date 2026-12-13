"""Check all the selected install folders before the first download of a group."""
from __future__ import annotations

import sys
from tempfile import NamedTemporaryFile

from pdfmd_base import core
from pdfmd_config.destinations import PYTHON_KINDS, destination, font_targets, python_folder, python_setting, setting
from pdfmd_log import emit


def targets(kind):
    group, _, source = kind.partition(":")
    if kind == "eisvogel":
        group, source = "template", kind
    if kind in PYTHON_KINDS:
        if key := python_setting(kind):
            yield key, python_folder(kind)
    elif group in ("core", "full", "cortex"):
        yield from targets("pandoc")
        if kind in ("core:tex", "cortex"):
            yield "tools-dir", core.tools_directory()
        else:
            yield from targets("typst")
        yield "fonts-dir", core.fonts_directory()
    elif group == "emoji" or group == "fonts" and source:
        from pdfmd_unicode import install as fonts
        try:
            keys = fonts.resolve(["emoji"] if group == "emoji" else source.split(","))
        except fonts.UnknownPackage:
            return  # the installer diagnoses this before downloading
        for folder, packages in font_targets(keys):
            key = "emoji-dir" if "emoji" in packages and setting("emoji-dir") else "fonts-dir"
            yield key, folder
    elif group == "kit" and source:
        yield "kits-dir", core.kits_install_directory()
    elif group in ("template", "csl") and source:
        from pdfmd_config.installed_styles import directory
        yield ("templates-dir" if group == "template" else "csl-dir"), directory(group, source)
    elif group == "calibre":
        yield "calibre-dir", destination("calibre-app" if sys.platform == "darwin" else "calibre")
    elif group == "ocr" and source:
        yield "ocr-data-dir", core.tessdata_directory()
    elif group == "typst" or group == "diagram" and source:
        key = group + "-dir"
        yield key if setting(key) else "tools-dir", destination(group)
        if source in ("dot", "all"):
            yield "graphviz-dir", destination("graphviz")
            if not core.which("node"):
                yield "tools-dir", core.tools_directory()
    elif group == "math" and source:
        yield "math-dir", destination(source)
        if not core.which("node"):
            yield "tools-dir", core.tools_directory()


def prepare(kind):
    for key, folder in targets(kind):
        if not setting(key):
            if not setting("data-dir"):
                continue
            key = "data-dir"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=folder) as probe:
                probe.write(b".")
        except (OSError, ValueError) as error:
            emit("error", "install-dir-unwritable",
                 f"ERROR  {key}: cannot write to {folder} ({error})", file=sys.stderr)
            return False
    return True
