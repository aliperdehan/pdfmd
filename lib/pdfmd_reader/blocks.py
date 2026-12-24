"""The block structure the reader detector needs: which lines open a code fence, through quotes and lists."""

from __future__ import annotations

from typing import NamedTuple

from pdfmd_base.markdown import FENCE_RE, PARAGRAPH_BOUNDARY_RE, continue_containers, open_containers


class Blocks(NamedTuple):
    openers: list[str]              # the line that opens each fence, without its indent and its quote and list markers


def scan(text: str) -> Blocks:
    openers: list[str] = []
    containers: list[int | None] = []
    fence = None                    # (its character, its length) while one is open
    paragraph = False
    for line in text.expandtabs(4).splitlines():
        relative, continued = continue_containers(line, containers)
        same = continued == len(containers)
        if fence and same:
            closing = FENCE_RE.match(relative)
            if closing and closing[2][0] == fence[0] and len(closing[2]) >= fence[1] and not closing[3].strip():
                fence = None
            continue
        fence = None                # the end of a quote or a list item ends its fence too
        del containers[continued:]
        if not relative.strip():
            paragraph = False
            continue
        content = open_containers(relative, containers, paragraph_open=paragraph and same)
        opening = FENCE_RE.match(content)
        if opening and not (opening[2][0] == "`" and "`" in opening[3]):
            fence = opening[2][0], len(opening[2])
            openers.append(content.strip())
            paragraph = False
            continue
        paragraph = not PARAGRAPH_BOUNDARY_RE.match(content.strip())
    return Blocks(openers)
