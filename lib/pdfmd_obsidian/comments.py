"""``%%comments%%``: text Obsidian's reading view hides (v3.32.20).

A comment opens at one ``%%`` and closes at the next, on the same line or many lines later. Fenced and indented code, inline code, math,
front matter and HTML comments are not looked into (a ``%%`` there is the text it looks like). A ``%%`` with no closing mate
hides the rest of the note, as in Obsidian (checked in its reading view, v3.32.21), and its line is reported: it is usually a typo.
``unclosed="keep"`` keeps it as text instead (still reported).

``hide_comments`` returns the note without its comments (what Obsidian shows), or, with ``show``, with each comment turned into
an HTML comment, which pdfmd's ``show-comments`` then draws as a Comment box and every writer otherwise drops.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from pdfmd_base.markdown import DISPLAY_MATH, FENCE_RE, PARAGRAPH_BOUNDARY_RE, continue_containers, open_containers

# What a `%%` is not looked for in, leftmost match first: front matter, fenced code (an unclosed fence runs to the end, as in
# CommonMark), an HTML comment, display math, inline code, inline math.
_PROTECTED = (
    r"(?P<front>\A\ufeff?(?:[ \t]*\r?\n)*(?:---[ \t]*\r?\n(?=[ \t]*\S).*?^(?:---|\.\.\.)"
    r"|\+\+\+[ \t]*\r?\n.*?^\+\+\+)[ \t]*\r?$)"
    r"|(?P<fence>^[ \t]{0,3}(?P<mark>`{3,}|~{3,})[^\n]*\n.*?(?:^[ \t]{0,3}(?P=mark)[`~]*[ \t]*\r?$|\Z))"
    r"|(?P<html>(?<!\\)(?:\\\\)*<!--.*?(?:-->|\Z))"
    rf"|(?P<display>{DISPLAY_MATH})"
    r"|(?P<code>(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\r?\n).)*?(?<!`)(?P=ticks)(?!`))"
    r"|(?P<math>(?<![\\$])\$(?!\s)[^$\n]*?(?<!\s)\$(?!\d))"
)
_SCAN = re.compile(_PROTECTED + r"|(?P<percent>%%)", re.DOTALL | re.MULTILINE)


class Comments(NamedTuple):
    text: str                       # the note, comments hidden or turned into HTML comments
    count: int                      # how many comments were found
    unclosed: list[int]             # the lines (from 1) of a `%%` with no closing `%%` (its comment runs to the end)


def _indented_code(text: str, *, container_fences=False):
    """Offsets of indented code lines and optionally fences inside containers."""
    containers = []
    boundary, in_code = True, False
    fence = ""
    html = (match for match in _SCAN.finditer(text) if match.lastgroup == "html")
    comment = next(html, None)
    end = 0
    for line in text.split("\n"):
        start = end
        end = start + len(line) + 1
        while comment is not None and comment.end() <= start:
            comment = next(html, None)
        in_html = comment is not None and comment.start() < start
        relative, continued = continue_containers(line.expandtabs(4), containers)
        left_container = continued < len(containers)
        if fence:
            if not left_container:
                if container_fences and containers:
                    yield start, end
                closing = FENCE_RE.match(relative)
                if closing and closing[2].startswith(fence) and not closing[3].strip():
                    fence = ""
                continue
            fence = ""
        del containers[continued:]
        relative = open_containers(relative, containers, paragraph_open=not (boundary or in_code or left_container))
        if left_container or continued < len(containers):
            in_code = False
        boundary = boundary or continued < len(containers)
        body = relative.lstrip(" ")
        if not body.strip():
            boundary = True
        else:
            in_code = relative.startswith("    ") and (boundary or in_code)
            if in_code:
                yield start, end
            else:
                opening = None if in_html else FENCE_RE.match(relative)
                if opening and (opening[2][0] == "~" or "`" not in opening[3]):
                    fence = opening[2]
                    if container_fences and containers:
                        yield start, end
                boundary = bool(fence or PARAGRAPH_BOUNDARY_RE.match(body.rstrip("\r")))


def _marks(text: str) -> list[int]:
    if "    " not in text and "\t" not in text and ">" not in text:
        return [match.start() for match in _SCAN.finditer(text) if match.lastgroup == "percent"]
    spans = iter(_indented_code(text, container_fences=True))
    span = next(spans, None)
    marks = []
    cursor = 0
    while match := _SCAN.search(text, cursor):
        while span and span[1] <= match.start():
            span = next(spans, None)
        if span and span[0] <= match.start():
            cursor = span[1]
        else:
            if match.lastgroup == "percent":
                marks.append(match.start())
            cursor = match.end()
    return marks


def _pairs(text: str, unclosed: str) -> tuple[list[tuple[int, int, bool]], list[int]]:
    """The (opening, closing, closed) positions of each comment, and the lines of a `%%` left without a mate. With
    ``unclosed="hide"`` that one is a comment too, to the end of the text (closed False, closing = the length of the text)."""
    marks = _marks(text)
    pairs = [(marks[index], marks[index + 1], True) for index in range(0, len(marks) - 1, 2)]
    lines: list[int] = []
    if len(marks) % 2:
        lines = [text.count("\n", 0, marks[-1]) + 1]
        if unclosed != "keep":
            pairs.append((marks[-1], len(text), False))
    return pairs, lines


def _shown(body: str) -> str:
    """The body as the inside of an HTML comment: a `-->` in it would end the comment early, and a `>` first would make
    `<!-->` an empty comment."""
    return "<!-- " + body.replace("-->", "-- >").strip() + " -->"


def _unquote(body: str, prefix: str) -> str:
    """Remove the opener's quote continuation markers from the displayed body."""
    containers: list[int | None] = []
    open_containers(prefix, containers, paragraph_open=False)
    if None not in containers:
        return body
    first, *rest = body.split("\n")
    lines = [first]
    for line in rest:
        relative, continued = continue_containers(line, containers)
        lines.append(relative if continued == len(containers) else line)
    return "\n".join(lines)


def mask_comments(text: str, unclosed: str) -> str:
    """Blank percent comments for source scans that must keep the original line numbers."""
    pairs, _ = _pairs(text, unclosed)
    for start, closing, closed in reversed(pairs):
        end = closing + 2 if closed else closing
        text = text[:start] + re.sub(r"[^\r\n]", " ", text[start:end]) + text[end:]
    return text


def hide_comments(text: str, show: bool = False, unclosed: str = "hide") -> Comments:
    """``text`` with its ``%%comments%%`` hidden, or (``show``) kept as HTML comments. A ``%%`` with no closing ``%%`` hides the
    rest of the text (``unclosed="hide"``, Obsidian's way) or is kept as text (``"keep"``); its line is in ``Comments.unclosed``."""
    if "%%" not in text:
        return Comments(text, 0, [])
    pairs, unclosed_lines = _pairs(text, unclosed)
    pieces: list[str] = []
    cursor = 0
    for opening, closing, closed in pairs:
        end = closing + 2 if closed else len(text)
        start_of_line = text.rfind("\n", 0, opening) + 1
        next_newline = text.find("\n", end)
        end_of_line = len(text) if next_newline == -1 else next_newline
        opens_line = not text[start_of_line:opening].strip()
        closes_line = not text[end:end_of_line].strip()
        before = text[cursor:opening]
        if not show:
            if opens_line and closes_line:                      # a comment on lines of its own: the lines go
                pieces.append(text[cursor:start_of_line])
                cursor = min(end_of_line + 1, len(text))
            elif closes_line:                                   # the end of a line: no trailing spaces left (two make a line break)
                pieces.append(before.rstrip(" \t"))
                cursor = end
            else:
                pieces.append(before)
                cursor = end
            continue
        body = text[opening + 2:closing]
        blank = re.search(r"\n[ \t]*\r?\n", body) is not None
        if "\n" in body and ">" in text[start_of_line:opening]:
            body = _unquote(body, text[start_of_line:opening])
        if opens_line and closes_line:
            pieces += [before, _shown(body)]
        elif opens_line:                                        # text follows the comment: an HTML block would swallow it
            pieces += [before, "<span></span>", _shown(body)]
        elif blank:                                             # an inline comment cannot hold a paragraph break
            pieces += [before.rstrip(" \t"), "\n\n", _shown(body), "\n\n"]
            end = end + len(text[end:end_of_line]) - len(text[end:end_of_line].lstrip(" \t"))
        else:
            pieces += [before, _shown(body)]
        cursor = end
    pieces.append(text[cursor:])
    return Comments("".join(pieces), len(pairs), unclosed_lines)
