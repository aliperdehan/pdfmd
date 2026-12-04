"""Lua filters pdfmd applies to Pandoc builds, kept as real `.lua` files (the filter's name is the file's stem).

`path(name)` is where a filter lives; Pandoc reads it from there. pdfmd.py works without this package (a lone
copy of the script): the filters are then simply not applied.
"""

from __future__ import annotations

from pathlib import Path

FILTERS = Path(__file__).resolve().parent


def path(name: str) -> Path | None:
    """The file of filter `name` (`table_width`), or None when it is not there."""
    candidate = FILTERS / f"{name}.lua"
    return candidate if candidate.is_file() else None


def private_metadata_args(command):
    """Identify private metadata set by command arguments, after Pandoc has merged sources."""
    import json
    import re

    from pdfmd_config.pandoc_defaults import option_arguments

    allowed = set()
    guard = False
    for option, value in option_arguments(command):
        if not value:
            continue
        if option in ("--lua-filter", "-L") and Path(value).name == "internal_metadata.lua":
            guard = True
        if option in ("--metadata", "-M"):
            key = re.split("[:=]", value, maxsplit=1)[0]
            if key.startswith("pdfmd-"):
                allowed.add(key)
        if option in ("--variable", "-V") and value.startswith("pdfmd-header-files="):
            # The first header filter always replaces this key with its own snapshot.
            allowed.add("pdfmd-header-base")
    return ["-V", "pdfmd-internal-meta=" + json.dumps(sorted(allowed))] if guard and allowed else []
