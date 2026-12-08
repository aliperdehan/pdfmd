"""Recognise bordered text tables relative to Markdown list and quote containers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from pdfmd_base.markdown import container_lines, escaped_opener

from .prepass import visible_lines


VERTICAL = "│┃║"
HORIZONTAL = "─━═┄┅┈┉╌╍"
CORNERS = (
    ("┌┍┎┏╒╓╔╭", "┐┑┒┓╕╖╗╮"),
    ("├┝┞┟┠┡┢┣╞╟╠", "┤┥┦┧┨┩┪┫╡╢╣"),
    ("└┕┖┗╘╙╚╰", "┘┙┚┛╛╜╝╯"),
)
JOINS = "┬┭┮┯┰┱┲┳┴┵┶┷┸┹┺┻┼┽┾┿╀╁╂╃╄╅╆╇╈╉╊╋╤╥╦╧╨╩╪╫╬"
BOX_START = re.compile(r"[" + CORNERS[0][0] + HORIZONTAL + r"]|\+[-=]+\+(?=[ \t]+\|)")
BOX_LINE = re.compile(r"^ {0,3}(?:[" + CORNERS[0][0] + r"]|\+[-=])")
_CLOSED_EDGES = "".join(left + right for left, right in CORNERS)
_HORIZONTAL_EDGE = "".join(chr(code) for code in range(ord("─"), ord("╿") + 1)
                           if chr(code) not in VERTICAL + "╎╏┆┇┊┋" + _CLOSED_EDGES)
BARE_RULE = re.compile(rf"(?=[{_HORIZONTAL_EDGE}]*[{HORIZONTAL}])(?P<bare>[{_HORIZONTAL_EDGE}]+)")
RULE = re.compile(
    "|".join(rf"(?P<r{index}>[{left}][{HORIZONTAL}]+(?:[{JOINS}][{HORIZONTAL}]+)*[{right}])"
             for index, (left, right) in enumerate(CORNERS))
    + r"|(?P<ascii>\+[-=]+(?:\+[-=]+)*\+)"
)
RULE_TOKEN = re.compile(r"(?<!\S)(?:" + RULE.pattern + r")(?!\S)")


@dataclass
class BoxLine:
    text: str
    visible: str
    prefix: str
    continuation: str
    starts: bool


@dataclass
class Box:
    rules: list[re.Match]
    groups: list[list[list[str]]]
    end: int
    flattened: bool = False
    missing_final_divider: bool = False

    def mixed_rules(self) -> bool:
        return self.rules[0].lastgroup == "r0" and any(rule.lastgroup == "bare" for rule in self.rules[1:])

    def spanning_columns(self) -> int:
        """An unpartitioned title followed by a rule that opens several columns."""
        if len(self.rules) < 3 or self.rules[0].lastgroup == "bare" or rule_columns(self.rules[0]) != 1:
            return 0
        count = rule_columns(self.rules[1])
        return count if count > 1 and all(len(line) == 1 for line in self.groups[0]) else 0


@dataclass
class BoxLimit:
    """A box to pass through without parsing its remaining cells."""

    end: int


class BoxSize:
    def __init__(self, limit: int | None):
        self.remaining = limit

    def exceeded(self, line: BoxLine, newline: bool) -> bool:
        if self.remaining is None or self.remaining < 0:
            return self.remaining is not None
        if len(line.prefix) + len(line.text) + newline > self.remaining:
            self.remaining = -1
        else:
            self.remaining -= len(line.prefix.encode("utf-8")) + len(line.text.encode("utf-8")) + newline
        return self.remaining < 0


def rule_columns(rule: re.Match) -> int:
    if rule.lastgroup == "ascii":
        return rule[0].count("+") - 1
    return 1 + sum(char in JOINS for char in rule[0])


def source_lines(text: str, reader: str | None) -> list[BoxLine]:
    lines = text.split("\n")
    visible = visible_lines(text, reader, container_fences=True)
    clipped = []
    prefixes = []
    expanded = [line.expandtabs(4) for line in lines]
    for line, wide, (content, containers, starts) in zip(lines, expanded, container_lines(expanded)):
        width = len(wide) - len(content)
        # Keep offsets in the original line. A tab can cover the last part of a
        # list indent as well as some additional space before a table.
        column = end = 0
        while column < width:
            column += 4 - column % 4 if line[end] == "\t" else 1
            end += 1
        continuation = "".join("> " if item is None else " " * item for item in containers)
        prefixes.append((end, continuation, starts))
        clipped.append(line[end:])
    # Raw blocks and CSV fences also start relative to their container.
    relative = visible_lines("\n".join(clipped), reader)
    return [BoxLine(line[end:], "".join(char if inside.strip() else " " for char, inside in zip(outer[end:], inner)),
                    line[:end], continuation, starts)
            for line, outer, inner, (end, continuation, starts) in zip(lines, visible, relative, prefixes)]


def cell_bounds(text: str, visible: str, bars: str) -> tuple[int, int] | None:
    # Tighten the ends against the source, so masked code cannot serve as padding.
    end = len(text.rstrip())
    start = len(text) - len(text.lstrip())
    if start >= end or visible[start] not in bars or visible[end - 1] not in bars:
        return None
    return start, end


def cell_lines(text: str, visible: str, bars: str, columns: int | None = None, *,
               extract: bool = True) -> tuple[int, list[list[str]]] | None:
    """Validate visible dividers, optionally keeping Markdown from each cell."""
    bounds = cell_bounds(text, visible, bars)
    if bounds is None:
        return None
    start, end = bounds
    stride = columns + 1 if columns is not None else None
    lines, row = [], []
    count, previous = 0, None
    for index in range(start, end):
        if visible[index] not in bars or escaped_opener(text, index):
            continue
        if count and stride is not None and count % stride == 0:
            # A flattened wrap separates its closing and opening bars with whitespace.
            gap = text[previous + 1:index]
            if not gap or not gap.isspace():
                return None
            if extract:
                lines.append(row)
                row = []
        elif previous is not None and extract:
            row.append(text[previous + 1:index].strip())
        count += 1
        previous = index
    if count < 2 or previous != end - 1 or (stride is not None and count % stride):
        return None
    if extract:
        lines.append(row)
    return (columns if columns is not None else count - 1), lines


def flattened(line: BoxLine, index: int, *, over: bool = False) -> Box | BoxLimit | None:
    matches = RULE_TOKEN.finditer(line.visible)
    left, right = next(matches, None), next(matches, None)
    if left is None or right is None or line.text[:left.start()].strip():
        return None
    ascii_box = left.lastgroup == "ascii"
    if not ascii_box and left.lastgroup != "r0":
        return None
    over = over and not ascii_box
    following = next(matches, None)
    head_width = rule_columns(left)
    width = rule_columns(right) if head_width == 1 and following is not None else head_width
    rules, groups = [left], []
    columns = head_width
    while right is not None:
        kind = "ascii" if ascii_box else "r1" if following is not None else "r2"
        if right.lastgroup != kind or rule_columns(right) != width:
            return None
        start, end = left.end(), right.start()
        row = cell_lines(line.text[start:end], line.visible[start:end], "|" if ascii_box else VERTICAL,
                         columns, extract=not over)
        if row is None:
            return None
        if not over:
            rules.append(right)
            groups.append(row[1])
        columns = width
        left, right, following = right, following, next(matches, None)
    if line.text[left.end():].strip():
        return None
    return BoxLimit(index + 1) if over else Box(rules, groups, index + 1, flattened=True)


def bare_rule(line: BoxLine) -> re.Match | None:
    text = line.text.strip()
    if line.visible.strip() == text:
        return BARE_RULE.fullmatch(text)
    return None


def bare_row(line: BoxLine) -> list[str] | None:
    text = line.text.rstrip()
    start = len(text) - len(text.lstrip())
    if start >= len(line.visible) or line.visible[start] not in VERTICAL:
        return None
    bars = [i for i, char in enumerate(line.visible[:len(text)]) if char in VERTICAL]
    cells = [text[left + 1:right].strip() for left, right in zip(bars, [*bars[1:], len(text)])]
    if not cells[-1]:
        cells.pop()
    return cells or None


def bare_row_width(line: BoxLine) -> int:
    """Count a horizontal-box row's cells without retaining their text."""
    end = len(line.text.rstrip())
    start = len(line.text) - len(line.text.lstrip())
    if start >= end or line.visible[start] not in VERTICAL:
        return 0
    last, count = start, 0
    for index in range(start, end):
        if line.visible[index] in VERTICAL:
            last, count = index, count + 1
    return count - (last + 1 == end)


def horizontal_box(lines: list[BoxLine], start: int, top: re.Match, size: BoxSize) -> Box | BoxLimit | None:
    """Read the older multi-line form with horizontal rules and a leading Unicode divider per row."""
    first = lines[start]
    if start and not first.starts:
        previous = lines[start - 1]
        if previous.continuation == first.continuation and (bare_rule(previous) or bare_row(previous)):
            return None
    rules, groups, group = [top], [], []
    over = size.exceeded(first, start + 1 < len(lines))
    has_columns = False
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.starts or line.continuation != first.continuation:
            break
        if rule := bare_rule(line):
            over = size.exceeded(line, index + 1 < len(lines))
            if not over:
                rules.append(rule)
                groups.append(group)
            group = []
        elif over or size.exceeded(line, index + 1 < len(lines)):
            width = bare_row_width(line)
            if not width:
                break
            over = True
            has_columns |= width >= 2
            group = [[]]  # remember that the last line was a row
        elif (cells := bare_row(line)) is not None:
            has_columns |= len(cells) >= 2
            group.append(cells)
        else:
            break
    else:
        index = len(lines)
    if not group and has_columns:
        return BoxLimit(index) if over else Box(rules, groups, index)
    return None


def match_box(lines: list[BoxLine], start: int, max_bytes: int | None = None) -> Box | BoxLimit | None:
    first = lines[start]
    visible = first.visible.rstrip()
    size = BoxSize(max_bytes)
    if not BOX_LINE.match(visible):
        top = bare_rule(first)
        return horizontal_box(lines, start, top, size) if top is not None else None
    top = RULE.fullmatch(visible.lstrip())
    if top is None:
        return flattened(first, start, over=size.exceeded(first, start + 1 < len(lines)))
    if top.lastgroup != "r0" or first.text.strip() != top[0]:
        return None
    rules, groups, group = [top], [], []
    bare_middle = missing_final_divider = has_rows = False
    first_section, single_title, consistent = True, rule_columns(top) == 1, True
    span = 0
    over = size.exceeded(first, start + 1 < len(lines))
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.starts or line.continuation != first.continuation:
            return None
        over = size.exceeded(line, index + 1 < len(lines))
        if rule := RULE.fullmatch(line.visible.strip()) or bare_rule(line):
            if not has_rows or line.text.strip() != rule[0] or rule.lastgroup not in ("r1", "r2", "bare"):
                return None
            if span:
                consistent &= rule_columns(rule) == span
            if rule.lastgroup == "r2":
                if not bare_middle and not consistent:
                    return None
                if over:
                    return BoxLimit(index + 1)
                return Box([*rules, rule], [*groups, group], index + 1, missing_final_divider=missing_final_divider)
            if first_section and single_title and rule_columns(rule) > 1:
                span = rule_columns(rule)
            first_section = False
            if not over:
                rules.append(rule)
                groups.append(group)
            bare_middle |= rule.lastgroup == "bare"
            group, has_rows = [], False
            continue
        row = cell_lines(line.text, line.visible, VERTICAL, extract=not over)
        if row is not None:
            width, cells = row
            group.extend(cells)
        elif bare_middle:
            cells = None if over else bare_row(line)
            width = bare_row_width(line) if over else len(cells or [])
            if not width:
                return None
            if cells:
                group.append(cells)
            missing_final_divider = True
        else:
            return None
        has_rows = True
        if first_section:
            single_title &= width == 1
        if span:
            consistent &= width == span
    return None
