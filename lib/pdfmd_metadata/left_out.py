"""The warning for a block between two rules that a build takes off as front matter although its YAML does not parse.

A part, a chapter after the first and an embedded note lose their front matter before Pandoc reads them, so Pandoc never
sees the mistake and cannot name it, and what stands in the block is in no output. A build without Pandoc (inkmd) has
nobody to name it in the document itself either. Reads `core.BUILD` and
`core.display_path`; `core.BUILD["front-matter-left-out"]` holds the files a build has named (emptied when a build starts)."""

from __future__ import annotations

import sys
from pathlib import Path

from pdfmd_base import core
from pdfmd_base.markdown import front_matter_mistake
from pdfmd_log import emit


def warn(text: str, source: Path) -> None:
    """Name ``source``, whose own text is ``text``, once in a build when its front matter has a mistake. The label scan reads
    the whole document for a build of one part and prints none of it."""
    if core.BUILD.get("scanning"):
        return
    told = core.BUILD.setdefault("front-matter-left-out", set())
    if source in told or not (mistake := front_matter_mistake(text)):
        return
    told.add(source)
    line, reason = mistake
    emit("warning", "front-matter-left-out",
         f"WARN  {core.display_path(source)}:{line}: the block between the rules at the top is left out, because its YAML does "
         f"not parse: {reason} (correct it, or put a blank line after the first --- to make it text)",
         file=sys.stderr, source=source, line=line)
