"""Recognise Markdown block quote and list prefixes independently of the content."""
from __future__ import annotations

import re


LIST_MARKER_RE = re.compile(r"^ {0,3}(?:[-+*]|([0-9]+)[.)]) +")
QUOTE_MARKER_RE = re.compile(r"^ {0,3}> ?")
ATX_START_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
DISPLAY_MATH = r"(?<![\\$])(?:\\\\)*\$\$.*?(?<![\\$])(?:\\\\)*\$\$"
THEMATIC_BREAK_RE = re.compile(r"^(?:(?:- *){3,}|(?:\* *){3,}|(?:_ *){3,})$")
PARAGRAPH_BOUNDARY_RE = re.compile(r"(?:#{1,6}(?: |$)|(?:=+|-+) *$|" + THEMATIC_BREAK_RE.pattern[1:] + ")")


def escaped_opener(text: str, start: int) -> bool:
    back = start
    while back and text[back - 1] == "\\":
        back -= 1
    return (start - back) % 2 == 1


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


def open_containers(line: str, containers: list[int | None], *, paragraph_open: bool) -> str:
    """Follow new quote and list markers to the line's content."""
    while line:
        if quote := QUOTE_MARKER_RE.match(line):
            containers.append(None)
            line = line[quote.end():]
            paragraph_open = False
        elif THEMATIC_BREAK_RE.fullmatch(line.lstrip(" ").rstrip("\r")):
            break
        elif item := LIST_MARKER_RE.match(line):
            ordinal = item[1]
            if paragraph_open and (ordinal is not None and ordinal.lstrip("0") != "1"
                                   or not line[item.end():].strip()):
                break
            paragraph_open = False
            padding = item.end() - len(item[0].rstrip(" "))
            width = item.end() - (padding - 1 if padding > 4 else 0)
            containers.append(width)
            line = line[width:]
        else:
            break
    return line
