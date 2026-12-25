r"""An image named without its extension: `![Cap](pic)` with `pic.png` beside the document. LaTeX tries the extensions itself; Pandoc,
Typst, browsers and office programs do not. The rule is in pdfmd_lua/image_extension.lua, the filter of every build and the live view."""

from __future__ import annotations

import re
from pathlib import Path

from pdfmd_base import core

# Any way a source names an image: Markdown, HTML, LaTeX, reStructuredText, Org and wiki links. Only a document without one gets no filter.
IMAGE = re.compile(r"!\[|\[\[|<img\b|\\includegraphics|::")


def filter_args(inputs: Path | list[Path]) -> list[str]:
    files = inputs if isinstance(inputs, list) else [inputs]
    if not any(IMAGE.search(core.read_text_best_effort(file)) for file in files):
        return []
    try:
        import pdfmd_lua
    except ImportError:
        core.pdfmd_lua_missing()
        return []
    shipped = pdfmd_lua.path("image_extension")
    return ["--lua-filter", str(shipped)] if shipped is not None else []
