"""Recognise Markdown block quote and list prefixes independently of the content."""
from __future__ import annotations

import re


LIST_MARKER_RE = re.compile(r" {0,3}(?:[-+*]|([0-9]+)[.)]) +")
QUOTE_MARKER_RE = re.compile(r" {0,3}> ?")
ATX_START_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
FRONT_BLOCK_RE = re.compile(r"(?ms)\A\ufeff?(?:[ \t]*\n)*(?:---[ \t]*\n(?=[ \t]*\S).*?^(?:---|\.\.\.)"
                    r"|\+\+\+[ \t]*\n.*?^\+\+\+)[ \t]*(?:\n|$)")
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
    position = 0
    end = len(line.rstrip())
    for index, width in enumerate(containers):
        if width is None:
            quote = QUOTE_MARKER_RE.match(line, position)
            if quote is None:
                return line[position:], index
            position = quote.end()
        elif position >= end or line.startswith(" " * width, position):
            position += width
        else:
            return line[position:], index
    return line[position:], len(containers)


def open_containers(line: str, containers: list[int | None], *, paragraph_open: bool) -> str:
    """Follow new quote and list markers to the line's content."""
    position = 0
    # Only a suffix made from one rule character can be a thematic break.
    # Find that suffix once so a long chain of markers is scanned in linear time.
    rule_text = line.rstrip(" \r")
    rule = rule_text[-1:]
    rule_start = len(rule_text.rstrip(" " + rule)) if rule in ("-", "*", "_") else len(line)
    end = len(line.rstrip())
    while position < len(line):
        if quote := QUOTE_MARKER_RE.match(line, position):
            containers.append(None)
            position = quote.end()
            paragraph_open = False
        elif position >= rule_start and THEMATIC_BREAK_RE.fullmatch(line[position:].lstrip(" ").rstrip("\r")):
            break
        elif item := LIST_MARKER_RE.match(line, position):
            ordinal = item[1]
            if paragraph_open and (ordinal is not None and ordinal.lstrip("0") != "1"
                                   or item.end() >= end):
                break
            paragraph_open = False
            padding = len(item[0]) - len(item[0].rstrip(" "))
            next_position = item.end() - (padding - 1 if padding > 4 else 0)
            containers.append(next_position - position)
            position = next_position
        else:
            break
    return line[position:]


def container_lines(lines):
    """Yield content, active containers, and paragraph starts for source scans."""
    containers: list[int | None] = []
    paragraph = False
    for line in lines:
        relative, continued = continue_containers(line, containers)
        same = continued == len(containers)
        del containers[continued:]
        content = open_containers(relative, containers, paragraph_open=paragraph and same)
        starts = not paragraph or not same or continued != len(containers)
        yield content, tuple(containers), starts
        trimmed = content.strip()
        paragraph = bool(trimmed and not PARAGRAPH_BOUNDARY_RE.match(trimmed))


def front_block_end(text: str) -> int:
    """End of leading YAML or TOML, including its closing delimiter."""
    front = FRONT_BLOCK_RE.match(text)
    return front.end() if front else 0
