"""Recognise Markdown block quote and list prefixes independently of the content."""
from __future__ import annotations

import re


LIST_MARKER_RE = re.compile(r"^ {0,3}(?:[-+*]|[0-9]+[.)]) +")
QUOTE_MARKER_RE = re.compile(r"^ {0,3}> ?")


def continue_containers(line: str, containers: list[int | None]) -> tuple[str, int]:
    """Consume the quote markers and list indentation continued from the preceding line."""
    for index, width in enumerate(containers):
        if width is None:
            quote = QUOTE_MARKER_RE.match(line)
            if quote is None:
                return line, index
            line = line[quote.end():]
        elif line.startswith(" " * width) or not line.strip():
            line = line[width:]
        else:
            return line, index
    return line, len(containers)


def open_containers(line: str, containers: list[int | None]) -> str:
    """Follow new quote and list markers to the line's content."""
    while line:
        if quote := QUOTE_MARKER_RE.match(line):
            containers.append(None)
            line = line[quote.end():]
        elif item := LIST_MARKER_RE.match(line):
            padding = item.end() - len(item[0].rstrip(" "))
            width = item.end() - (padding - 1 if padding > 4 else 0)
            containers.append(width)
            line = line[width:]
        else:
            break
    return line
