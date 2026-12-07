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


def cell_lines(text: str, visible: str, bars: str, columns: int | None = None) -> list[list[str]] | None:
    """Split on visible dividers, keeping Markdown in the original substrings."""
    bounds = cell_bounds(text, visible, bars)
    if bounds is None:
        return None
    start, end = bounds
    dividers = [i for i in range(start, end) if visible[i] in bars and not escaped_opener(text, i)]
    if len(dividers) < 2 or dividers[-1] != end - 1:
        return None
    stride = len(dividers) if columns is None else columns + 1
    if len(dividers) % stride:
        return None
    lines = []
    for offset in range(0, len(dividers), stride):
        # A flattened wrap has a closing and an opening bar with only
        # whitespace between them, at the boundary fixed by the rules.
        if offset:
            gap = text[dividers[offset - 1] + 1:dividers[offset]]
            if not gap or not gap.isspace():
                return None
        row = dividers[offset:offset + stride]
        lines.append([text[left + 1:right].strip() for left, right in zip(row, row[1:])])
    return lines


def flattened(line: BoxLine, index: int) -> Box | None:
    rules = list(RULE_TOKEN.finditer(line.visible))
    if len(rules) < 2 or line.text[:rules[0].start()].strip() or line.text[rules[-1].end():].strip():
        return None
    ascii_box = rules[0].lastgroup == "ascii"
    kinds = [rule.lastgroup for rule in rules]
    if kinds != (["ascii"] * len(rules) if ascii_box else ["r0", *(["r1"] * (len(rules) - 2)), "r2"]):
        return None
    head_width = rule_columns(rules[0])
    width = rule_columns(rules[1]) if head_width == 1 and len(rules) > 2 else head_width
    if any(rule_columns(rule) != width for rule in rules[1:]):
        return None
    groups = []
    for section, (left, right) in enumerate(zip(rules, rules[1:])):
        start, end = left.end(), right.start()
        wraps = cell_lines(line.text[start:end], line.visible[start:end], "|" if ascii_box else VERTICAL,
                           width if section else head_width)
        if wraps is None:
            return None
        groups.append(wraps)
    return Box(rules, groups, index + 1, flattened=True)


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
            visible = line.visible.lstrip()
            if not visible or visible[0] not in VERTICAL:
                break
            over = True
            if not has_columns:
                has_columns = re.search(rf"[{VERTICAL}][^{VERTICAL}]*[{VERTICAL}]\s*\S", visible) is not None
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
        if visible.lstrip()[0] in CORNERS[0][0] and size.exceeded(first, start + 1 < len(lines)):
            matches = RULE_TOKEN.finditer(visible)
            left = next(matches, None)
            if left is not None and left.lastgroup == "r0" and not first.text[:left.start()].strip():
                right = left
                for rule in matches:
                    right = rule
                if right.lastgroup == "r2" and not first.text[right.end():].strip():
                    return BoxLimit(start + 1)
            return None
        return flattened(first, start)
    if top.lastgroup != "r0" or first.text.strip() != top[0]:
        return None
    rules, groups = [top], []
    group = []
    bare_middle = missing_final_divider = False
    over = size.exceeded(first, start + 1 < len(lines))
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.starts or line.continuation != first.continuation:
            return None
        over = size.exceeded(line, index + 1 < len(lines))
        if rule := RULE.fullmatch(line.visible.strip()) or bare_rule(line):
            if not group or line.text.strip() != rule[0] or rule.lastgroup not in ("r1", "r2", "bare"):
                return None
            if over and rule.lastgroup == "r2":
                return BoxLimit(index + 1)
            if not over:
                rules.append(rule)
                groups.append(group)
            if rule.lastgroup == "r2":
                box = Box(rules, groups, index + 1, missing_final_divider=missing_final_divider)
                width = box.spanning_columns()
                if not box.mixed_rules() and width and (any(rule_columns(edge) != width for edge in rules[1:])
                              or any(len(row) != width for section in groups[1:] for row in section)):
                    return None
                return box
            bare_middle |= rule.lastgroup == "bare"
            group = []
        elif over:
            if cell_bounds(line.text, line.visible, VERTICAL) or bare_middle and line.visible.lstrip().startswith(tuple(VERTICAL)):
                group = [[]]  # only the closing boundary is needed now
            else:
                return None
        elif (rows := cell_lines(line.text, line.visible, VERTICAL)) is not None:
            group.extend(rows)
        elif bare_middle and (cells := bare_row(line)) is not None:
            # Recognise this shape for the mixed-box note only.
            group.append(cells)
            missing_final_divider = True
        else:
            return None
    return None
