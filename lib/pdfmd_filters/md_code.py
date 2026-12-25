"""Which parts of a Markdown text are certainly code, for the `\\md` macro. A `\\md{...}` wrongly taken for code loses its text. Code
wrongly taken for the macro gives a document without front matter to Pandoc's own Markdown instead of GitHub's reader, and then a
list or a heading without an empty line above it runs into the paragraph. So a place is code where both readers say so, and
stays in the text where they differ or where it is not known: a fence of tildes right under a paragraph, a quote or the text of a
list item, a fence of backticks there when Pandoc's rules for the indent differ, a span over two lines, anything inside a LaTeX
command or environment, and every span of a paragraph in which a backtick stands alone or may belong to something else."""

from __future__ import annotations

import re

from pdfmd_base.markdown import FENCE_RE, front_block_end
from pdfmd_reader import blocks

_BLANK = re.compile(r"[ \t>\r]*\Z")
_MARKERS = re.compile(r"(?:[ \t]*(?:>|[-+*](?=[ \t])|\(?(?:[0-9]+|[A-Za-z]|#|@[\w-]*)[.)](?=[ \t])))*[ \t]*")
_COMMAND = re.compile(r"\\([A-Za-z]+)\*?")
_NAMED = re.compile(r"\\(begin|end)[ \t]*\{([^{}\n]*)\}")
_BRACE = re.compile(r"\\.|[{}]", re.DOTALL)
_SPACE = re.compile(r"[ \t]*\n?[ \t]*")
_OPTION = re.compile(r"\[[^\]\n]*\]")
_SPECIAL = re.compile(r"\\|`+|<|\$|\]\(|\n")
# What may hold a backtick that opens no code: maths, a tag or an address in angle brackets, the target of a link.
_HOLDERS = {"$": re.compile(r"\$\$.*?\$\$|\$(?=\S)(?:\\.|[^$\\])*?(?<=\S)\$(?!\d)", re.DOTALL), "<": re.compile(r"<[A-Za-z/!?][^<>]*>"),
            "](": re.compile(r"\]\([^()]*(?:\([^()]*\)[^()]*)*\)")}
_VERBATIM = re.compile(r"<(pre|script|style|textarea)\b", re.IGNORECASE)
# The lines that make a paragraph a table whose cells are columns, or a footnote.
_COLUMNS = re.compile(r"(?m)^[ \t>]*(?:-+(?:[ \t]+-+)+[ \t\r]*$|\+[-=:+]+[ \t\r]*$|\[\^[^\]\n]+\]:)")
_REFERENCE = re.compile(r"[ \t>]*\[[^\]\n]+\]:")
_UNSURE = re.compile(r"[ \t>]*(?:[:~][ \t]|\[\^)")                      # a definition, a footnote: Pandoc's list rules are others
_STARTS = re.compile(r"[ \t]*(?:>|[-+*][ \t]|\(?(?:[0-9]+|[A-Za-z]+|#|@[\w-]*)[.)][ \t]|\|)")
_ITEM = re.compile(r"(?:[-+*]|[0-9]+[.)]) +(?=\S)")
_ITEM_ANYWHERE = re.compile(r"( *)(?:[-+*]|[0-9]+[.)]) +(?=\S)")
_QUOTES = re.compile(r"(?: {0,3}> ?)*")
_HEADING = re.compile(r" {0,3}#{1,6}[ \t]")
_RULE = re.compile(r" {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})\r?\Z")
_UNDERLINE = re.compile(r"(?:-+|=+)[ \t\r]*\Z")
_LIST = re.compile(r"[^ \t>]")
_COMMENT_END = re.compile("-->")
_SAME_LINE = re.compile(r"`[^`\n]*`")


def _pairs(text: str) -> tuple[dict[int, int], dict[int, int]]:
    """(the end of the group that each `{` opens, the end of the environment that each `\\begin` opens), for those that are closed."""
    groups, stack = {}, []
    for found in _BRACE.finditer(text):
        if found[0] == "{":
            stack.append(found.start())
        elif found[0] == "}" and stack:
            groups[stack.pop()] = found.end()
    environments, opened = {}, {}
    for found in _NAMED.finditer(text):
        if found[1] == "begin":
            opened.setdefault(found[2], []).append(found.start())
        elif opened.get(found[2]):
            environments[opened[found[2]].pop()] = found.end()
    return groups, environments


def _closed_by(text: str, position: int, end: re.Pattern, never: set) -> int:
    """Where ``end`` ends after ``position``, 0 without one; ``never`` remembers what is not there, so that no text is read twice."""
    found = None if end.pattern in never else end.search(text, position)
    if found is None:
        never.add(end.pattern)
    return found.end() if found else 0


def _command_end(text: str, found, groups: dict[int, int]) -> int:
    """Where the command at ``found`` ends, with its arguments."""
    end = found.end()
    while True:
        place = _SPACE.match(text, end).end()
        if place in groups and text[place] == "{":
            end = groups[place]
        elif option := _OPTION.match(text, place):
            end = option.end()
        else:
            return end


def _code_lines(lines: list[str]) -> set[int]:
    """The numbers of the lines that are certainly a closed code fence or indented code."""
    scanned = blocks.scan("\n".join(lines))
    unfenced = scanned.unfenced.split("\n")
    code, number = set(), 0

    def blank(index):
        return index < 0 or _BLANK.match(lines[index]) is not None

    def apart(index):
        """Whether an empty line stands above; one in a quote (`>`) counts when the quote is no paragraph's continuation for Pandoc."""
        if index < 1 or not lines[index - 1].strip():
            return True
        first = index
        while first and lines[first - 1].strip() and first - 1 not in code:
            first -= 1
        return blank(index - 1) and lines[first].lstrip().startswith(">")

    def closes(margin, markers):
        return not _LIST.search(margin) and margin.count(">") == markers.count(">") and len(margin) <= max(3, len(markers))

    def ended_above(index, markers, mark, one_span):
        """Whether the lines right above end where a fence opens, for GitHub's reader and for Pandoc's (measured with 3.13). A heading
        or a rule does for any fence. One of backticks at the margin ends a paragraph, a list or a quote, and one that stands between
        the marker and the text of a list item belongs to the item. One of tildes at the margin ends a list.
        ``one_span``: Pandoc reads the fence as a span of code wherever it does not read it as a fence."""
        first = index
        while not blank(first - 1) and first - 1 not in code:
            first -= 1
        above = [line.expandtabs(4) for line in lines[first:index]]
        text = "\n".join(above)
        if (_COLUMNS.search(text) or any(_UNSURE.match(line) for line in above) or text.count("$$") % 2 or "``" in text
                or "`" in _SAME_LINE.sub("", text)):
            return False
        if one_span:
            return True
        depths = {line[:_QUOTES.match(line).end()].count(">") for line in above}
        depth = markers.count(">")
        if depths == {depth}:
            above = [line[_QUOTES.match(line).end():] for line in above]
            markers = markers[_QUOTES.match(markers).end():]
        elif depth or markers:
            return not above
        if (not above or len(above) == 1 and (_HEADING.match(above[0]) or _RULE.match(above[0]))
                or len(above) == 2 and not _STARTS.match(above[0]) and _UNDERLINE.match(above[1])):
            return len(markers) <= 3 and not markers.strip()
        if not _ITEM.match(above[0]):
            return mark == "`" and not markers
        item = [found for line in above if (found := _ITEM_ANYWHERE.match(line))][-1]
        indent = len(markers) - len(markers.lstrip())
        return len(item[1]) <= indent <= (len(item[0]) if mark == "`" and not markers.strip() else 0)

    def mixed_above(index):
        while index and blank(index - 1):
            index -= 1
        last = index
        while not blank(index - 1) and index - 1 not in code:
            index -= 1
        block = [_ITEM_ANYWHERE.match(line.expandtabs(4)) is not None for line in lines[index:last]]
        return any(block) and not block[-1]

    def fence(line):
        line = line.expandtabs(4)
        column = _MARKERS.match(line).end()
        return line[:column], FENCE_RE.match(line[column:].rstrip("\r"))

    while number < len(lines):
        markers, opener = fence(lines[number])
        if opener and unfenced[number].endswith(".") and unfenced[number] != lines[number].expandtabs(4):
            last = number
            while last + 1 < len(lines) and unfenced[last + 1] == "" and (lines[last + 1].strip() or last + 2 < len(lines)):
                last += 1
                margin, closing = fence(lines[last])
                if closing and closes(margin, markers) and closing[2][0] == opener[2][0] and len(closing[2]) >= len(opener[2]) and not closing[3].strip():
                    inside = lines[number + 1:last]
                    one_span = (opener[2] == closing[2] and "`" in opener[2] and not any("`" in line or _BLANK.match(line)
                                                                                         or _STARTS.match(line) for line in inside))
                    if "{=" not in opener[3] and (apart(number) or ended_above(number, markers, opener[2][0], one_span)):
                        code.update(range(number, last + 1))
                    break
            number = last + 1
            continue
        last = number
        while last in scanned.code:
            last += 1
        # A line right above or below makes a paragraph, a heading, a table or a definition of it, however far it is indented.
        # After a list with a quote or a paragraph right below it, Pandoc may still count the indent from the list.
        if last > number and apart(number) and (last == len(lines) or blank(last)) and not mixed_above(number):
            code.update(range(number, last))
        number = max(last, number + 1)
    return code


def without_code(text: str) -> str:
    """``text`` without what is certainly code; nothing of the front matter is."""
    top = front_block_end(text)
    front, body = text[:top], text[top:]
    lines = body.split("\n")
    code = _code_lines(lines)
    starts, place = [], 0
    for line in lines:
        starts.append(place)
        place += len(line) + 1
    groups, environments = _pairs(body)
    kept, position, number = [front], 0, 0
    never: set[str] = set()
    doubtful = False                        # whether the paragraph has a backtick that may be anything
    fresh = True                            # whether a paragraph begins at the next line

    def keep(end):
        nonlocal position, number
        kept.append(body[position:end])
        position = end
        passed = number
        while number + 1 < len(lines) and starts[number + 1] <= position:
            number += 1
        if number > passed and position > starts[number]:               # a comment or a command ends inside what looked like code
            line = number
            while line in code:
                code.remove(line)
                line += 1

    while position < len(body):
        if position == starts[number]:
            if number in code:
                position = starts[number] + len(lines[number])
                fresh = True
                if position < len(body):
                    keep(position + 1)
                continue
            if _BLANK.match(lines[number]):
                fresh = True
            elif fresh:
                last = number
                while last + 1 < len(lines) and last + 1 not in code and not _BLANK.match(lines[last + 1]):
                    last += 1
                doubtful = _COLUMNS.search(body, position, starts[last] + len(lines[last])) is not None
                fresh = False
            doubtful |= _REFERENCE.match(lines[number]) is not None
        special = _SPECIAL.search(body, position)
        if special is None:
            keep(len(body))
            break
        if special[0] == "\n":
            keep(special.end())
            continue
        keep(special.start())
        end_of_line = starts[number] + len(lines[number])
        if special[0] == "\\":
            command = _COMMAND.match(body, position)
            if command is None:
                keep(min(position + 2, len(body)) if body[position + 1:position + 2] != "\n" else position + 1)
                continue
            if command[1] == "verb" or command[1] == "begin" and position not in environments:
                doubtful = True
            before = number
            keep(environments.get(position) or _command_end(body, command, groups))
            fresh = fresh and number == before
        elif special[0][0] == "`":
            run = special[0]
            closing = re.compile(r"(?<!`)" + run + r"(?!`)").search(body, special.end(), end_of_line)
            if closing is None:
                doubtful = True
                keep(special.end())
            elif doubtful or body.startswith("{=", closing.end()):
                keep(closing.end())
            else:
                keep(position)
                position = closing.end()
        elif body.startswith("<!--", position):
            end = _closed_by(body, position, _COMMENT_END, never)
            if not end:
                keep(position + 4)
                continue
            inside = body[position:end]                             # printed nowhere, whatever is in it
            kept.append(inside if doubtful or "<!--" in inside[4:] else _SAME_LINE.sub("", inside))
            position = end
            keep(position)
        elif (found := _VERBATIM.match(body, position)) and (end := _closed_by(body, position, re.compile(f"(?i)</{found[1].lower()}[ \\t]*>"), never)):
            keep(end)
        else:
            found = _HOLDERS[special[0]].match(body, position)
            doubtful |= found is not None and "`" in found[0]
            keep(special.end())
    return "".join(kept)
