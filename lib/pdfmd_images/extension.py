r"""An image named without its extension: `![Cap](pic)` with `pic.png` beside the document. LaTeX tries the extensions itself; Pandoc,
Typst, browsers and office programs do not. The rule is in pdfmd_lua/image_extension.lua, the filter of every build and the live view."""

from __future__ import annotations

import os
import re
from pathlib import Path

from pdfmd_base import core

# The same names as in the filter: what an output of pdfmd shows, and every ending that is taken for a picture's.
SHOWN = frozenset({"pdf", "png", "jpg", "jpeg", "gif", "svg", "webp"})
KNOWN = SHOWN | {"eps", "ps", "tif", "tiff", "bmp", "avif", "emf", "wmf"}

# How a Markdown document names an image. Only such a document without one gets no filter: any other format always gets it, so that
# no format's own way of naming images has to be known here.
IMAGE = re.compile(r"!\[|\[\[|<img\b|\\includegraphics|::")
MARKDOWN_READERS = ("auto", "default", "markdown", "gfm", "commonmark")


def _markdown(files: list[Path], document: Path, metadata_files, named_reader: str | None, pandoc_options) -> bool:
    """Whether every one of ``files`` is certainly read as Markdown."""
    from pdfmd_config.pandoc_defaults import option_arguments

    if any(file.suffix.lower() not in core.MARKDOWN_LIKE_SUFFIXES for file in files) or any(
            option in ("--from", "--read", "-f", "-r", "--defaults", "-d") for option, _ in option_arguments(list(pandoc_options or ()))):
        return False
    reader = named_reader
    if not reader:
        name, reader = core.flavour_setting(document, metadata_files)
        if not reader:
            preset = core.effective_preset(document, metadata_files, name)
            reader = preset.reader if preset is not None else "auto"
    return re.split(r"[+_-]", reader, maxsplit=1)[0] in MARKDOWN_READERS


def pictures_named(path: Path) -> list[Path]:
    """The pictures that the name ``path``, written without an extension, can mean: those of its folder that some output shows. Which
    one it is depends on the writer, so all of them; none when a file has the plain name or the name ends like a picture's."""
    if not path.name or path.suffix[1:].lower() in KNOWN:
        return []
    try:
        if path.is_file():
            return []
        return [path.with_name(name) for name in sorted(os.listdir(path.parent))
                if name.startswith(path.name + ".") and name[len(path.name) + 1:].lower() in SHOWN]
    except (OSError, ValueError):
        return []


def filter_args(inputs: Path | list[Path], document: Path | None = None, metadata_files=(), named_reader: str | None = None,
                pandoc_options=()) -> list[str]:
    files = inputs if isinstance(inputs, list) else [inputs]
    if not any(IMAGE.search(core.read_text_best_effort(file)) for file in files) and _markdown(
            files, document or files[0], list(metadata_files), named_reader, pandoc_options):
        return []
    try:
        import pdfmd_lua
    except ImportError:
        core.pdfmd_lua_missing()
        return []
    shipped = pdfmd_lua.path("image_extension")
    return ["--lua-filter", str(shipped)] if shipped is not None else []
