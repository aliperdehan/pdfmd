"""The block structure the reader detector needs, followed through quotes and lists: the lines that open a code fence,
indented code, and line blocks."""

from __future__ import annotations

import re
from typing import NamedTuple

from pdfmd_base.markdown import FENCE_RE, PARAGRAPH_BOUNDARY_RE, continue_containers, open_containers

# What takes an indented paragraph as its own but is no container to `open_containers`: lettered and example lists,
# definitions, footnotes, admonitions. Indented text below one is not taken for code.
_INDENTS_BELOW = re.compile(r" {0,3}(?:(?:\(?(?:[0-9]+|[A-Za-z]|[ivxlcIVXLC]+|#)[.)]|\(@[\w-]*\)|[:~]|!!!|\?{3}\+?)(?: |$)|\[\^[^\]\s]+\]:)")
_LINE = re.compile(r"\|(?: |$)")
_BAR = re.compile(r"(?<!\\)\|")


class Blocks(NamedTuple):
    openers: list[str]              # the line that opens each fence, without its indent and its quote and list markers
    code: set[int]                  # the lines of indented code (0-based)
    line_blocks: int                # how many line blocks there are
    unfenced: str                   # the text, line for line, with a dot for each fence and nothing for what is in it


def _line_block(lines: list[str]) -> bool:
    """Whether a paragraph's lines are a line block (`| line`, a line that begins with a space goes on with the one before)
    and no table: a second bar in a line, or a line of dashes, is a table. One line alone is text, as one lettered line is."""
    return (sum(line.startswith("|") for line in lines) > 1 and lines[0].startswith("|")
            and any(line.startswith("| ") for line in lines)
            and all(line.startswith(" ") or _LINE.match(line) for line in lines)
            and not any(_BAR.search(line, 1) or ("-" in line and not line.strip("-:=+| ")) for line in lines))


def scan(text: str, *, to_line_block: bool = False) -> Blocks:
    """Read the whole text, or with ``to_line_block`` as far as the first line block."""
    openers: list[str] = []
    code: set[int] = set()
    line_blocks = 0
    unfenced: list[str] = []
    containers: list[int | None] = []
    fence = None                    # (its character, its length) while one is open
    lines: list[str] = []           # the paragraph being read
    indents_below = False           # below something that takes an indented paragraph (_INDENTS_BELOW)

    def end_paragraph() -> None:
        nonlocal line_blocks
        line_blocks += bool(lines) and _line_block(lines)
        lines.clear()

    for number, line in enumerate(text.expandtabs(4).split("\n")):
        relative, continued = continue_containers(line, containers)
        if to_line_block and line_blocks:
            break
        unfenced.append(line)
        same = continued == len(containers)
        if fence and same:
            closing = FENCE_RE.match(relative)
            if closing and closing[2][0] == fence[0] and len(closing[2]) >= fence[1] and not closing[3].strip():
                fence = None
            unfenced[-1] = ""
            continue
        fence = None                # the end of a quote or a list item ends its fence too
        # A list item that a less indented line leaves: Pandoc's older rule still gives it the text at four spaces.
        indents_below |= any(width is not None for width in containers[continued:])
        del containers[continued:]
        if not relative.strip():
            end_paragraph()
            continue
        if relative.startswith("    ") and not lines:
            if not indents_below:
                code.add(number)
            continue
        depth = len(containers)
        content = open_containers(relative, containers, paragraph_open=bool(lines) and same)
        if len(containers) > depth:
            end_paragraph()
        opening = FENCE_RE.match(content)
        if opening and not (opening[2][0] == "`" and "`" in opening[3]):
            end_paragraph()
            fence = opening[2][0], len(opening[2])
            openers.append(content.strip())
            unfenced[-1] = line[:len(line) - len(content)] + "."      # its quote and list markers stay
            continue
        if _INDENTS_BELOW.match(content):
            indents_below = True
        elif not lines and not content.startswith(" "):
            indents_below = False
        if PARAGRAPH_BOUNDARY_RE.match(content.strip()):
            end_paragraph()
        else:
            lines.append(content.rstrip("\r"))
    end_paragraph()
    return Blocks(openers, code, line_blocks, "\n".join(unfenced))
