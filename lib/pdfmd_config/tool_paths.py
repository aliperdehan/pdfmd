"""Project executable pins use the document permission and folder trust policy."""
from __future__ import annotations

import os
import re
import sys
from pathlib import PureWindowsPath

from pdfmd_base import core
from pdfmd_log import emit

from . import ISOLATED
from .limits import TOOL_PATHS, _first_report, granted, permission_advice, trusted_roots, trusted_source

# Tool locations and other options that accept a program or a Lua reader.
ENGINE_KEYS = ("pdf-engine", "engine")
READER_KEYS = ("reader", "flavour", "flavor")


def has_directory(value: str) -> bool:
    path = os.path.expanduser(os.path.expandvars(value.strip()))
    return "/" in path or "\\" in path or bool(PureWindowsPath(path).drive) or path in (".", "..")


def reader_path(value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r".+\.lua(?:[+-][a-z0-9_]+)*", value.strip(), re.I))


def project_pins(document, source, options):
    """Drop paths in a single option layer, keeping its bare names and other settings."""
    result = dict(options)
    removed = []
    isolated = ISOLATED.get()
    keys = core.load_package("pdfmd_engines.tools").TOOL_KEYS
    if isolated:
        keys = (*keys, "pager_command", "pager-command")
    for key in keys:
        value = result.get(key)
        if key in result and (isolated or isinstance(value, str) and has_directory(value)):
            result.pop(key)
            removed.append(key)
    for key in ENGINE_KEYS:
        value = result.get(key)
        if value is None:
            continue
        words = value if isinstance(value, (list, tuple)) else str(value).split(",")
        kept = [word for word in words if not has_directory(str(word))]
        if len(kept) != len(words):
            removed.append(key)
            if kept:
                result[key] = kept
            else:
                result.pop(key)
    for key in READER_KEYS:
        if reader_path(result.get(key)):
            result.pop(key)
            removed.append(key)
    overrides = result.get("flavour-overrides")
    if isinstance(overrides, dict) and reader_path(overrides.get("reader")):
        result["flavour-overrides"] = {key: value for key, value in overrides.items() if key != "reader"}
        removed.append("flavour-overrides.reader")
    if not removed or not isolated and (granted(TOOL_PATHS) or trusted_source(source, trusted_roots(document))):
        return options
    for key in removed:
        if _first_report(source, "tool-path", key):
            if isolated:
                message = f"{key} is ignored under the agent profile. Name tools on the command line, or use --profile off."
            else:
                reason = ("needs permission to select a Lua reader; ignored the Lua reader. "
                          if key in (*READER_KEYS, "flavour-overrides.reader")
                          else "can name a tool only by name here; ignored the path. ")
                message = f"{key} {reason}" + permission_advice(document, source, TOOL_PATHS)
            emit("warning", "document-tool-path", f"WARN  {core.display_path(source)}: {message}",
                 file=sys.stderr, source=source)
    return result
