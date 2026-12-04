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
BOX_START = re.compile(r"[" + CORNERS[0][0] + r"]|\+[-=]+\+(?=[ \t]+\|)")
BOX_LINE = re.compile(r"^ {0,3}(?:[" + CORNERS[0][0] + r"]|\+[-=])")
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

    def spanning_columns(self) -> int:
        """An unpartitioned title followed by a rule that opens several columns."""
        if len(self.rules) < 3 or rule_columns(self.rules[0]) != 1:
            return 0
        count = rule_columns(self.rules[1])
        return count if count > 1 and all(len(line) == 1 for line in self.groups[0]) else 0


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


def cells(text: str, visible: str, bars: str) -> list[str] | None:
    """Split on visible dividers, keeping Markdown in the original substrings."""
    # Tighten the ends against the source, so masked code cannot serve as padding.
    text = text.rstrip()
    start = len(text) - len(text.lstrip())
    if start == len(text) or visible[start] not in bars or visible[len(text) - 1] not in bars:
        return None
    dividers = [i for i in range(start, len(text)) if visible[i] in bars and not escaped_opener(text, i)]
    if len(dividers) < 2 or dividers[-1] != len(text) - 1:
        return None
    return [text[left + 1:right].strip() for left, right in zip(dividers, dividers[1:])]


def flattened(line: BoxLine, index: int) -> Box | None:
    rules = list(RULE_TOKEN.finditer(line.visible))
    if len(rules) < 2 or line.text[:rules[0].start()].strip() or line.text[rules[-1].end():].strip():
        return None
    ascii_box = rules[0].lastgroup == "ascii"
    kinds = [rule.lastgroup for rule in rules]
    if kinds != (["ascii"] * len(rules) if ascii_box else ["r0", *(["r1"] * (len(rules) - 2)), "r2"]):
        return None
    groups = []
    for left, right in zip(rules, rules[1:]):
        start, end = left.end(), right.start()
        row = cells(line.text[start:end], line.visible[start:end], "|" if ascii_box else VERTICAL)
        if row is None:
            return None
        groups.append([row])
    box = Box(rules, groups, index + 1)
    width = box.spanning_columns() or rule_columns(rules[0])
    merged = box.spanning_columns() > 0
    if any(rule_columns(rule) != width for rule in rules[1 if merged else 0:]):
        return None
    if any(len(group[0]) != (1 if merged and i == 0 else width) for i, group in enumerate(groups)):
        return None
    return box


def match_box(lines: list[BoxLine], start: int) -> Box | None:
    first = lines[start]
    visible = first.visible.rstrip()
    if not BOX_LINE.match(visible):
        return None
    top = RULE.fullmatch(visible.lstrip())
    if top is None:
        return flattened(first, start)
    if top.lastgroup != "r0" or first.text.strip() != top[0]:
        return None
    rules, groups = [top], []
    group = []
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.starts or line.continuation != first.continuation:
            return None
        if rule := RULE.fullmatch(line.visible.strip()):
            if not group or line.text.strip() != rule[0] or rule.lastgroup not in ("r1", "r2"):
                return None
            rules.append(rule)
            groups.append(group)
            if rule.lastgroup == "r2":
                box = Box(rules, groups, index + 1)
                width = box.spanning_columns()
                if width and (any(rule_columns(edge) != width for edge in rules[1:])
                              or any(len(row) != width for section in groups[1:] for row in section)):
                    return None
                return box
            group = []
        elif (row := cells(line.text, line.visible, VERTICAL)) is not None:
            group.append(row)
        else:
            return None
    return None
