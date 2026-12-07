"""Text tables that Pandoc does not read as the table they are, repaired into pipe tables (3.31.47-52, entry 3el).

Six spellings, one result (a pipe table, with equal columns that pdfmd's own width filter balances):

* ASCII tables with no inner ``+`` (what chat models write for "a plain-text table"; 3.31.47)::

      +---------------------------------------------+
      | Model Name        | Origin                  |
      +---------------------------------------------+
      | Replacement Model | Africa;                 |
      |                   | ~200-100 ka             |
      +---------------------------------------------+

  Every border is one rule without a ``+`` at the column boundaries, the header has no ``+===+`` line under it, and the
  ``|`` bars drift by a character. The lazy forms work too (3.31.48): a border as short as ``+-+``, rows without outer
  bars (``1 | 2``), middle borders left out. Pandoc reads all of them as a one-column table.
* Box-drawing tables (``┌─┬─┐ │ ├─┼─┤ └─┴─┘``, double, rounded and heavy lines): what a terminal, Rich, pandas or tabulate prints.
* psql output: a header ``a | b``, a rule ``---+---``, rows, an optional ``(2 rows)``.
* MySQL console output: a real grid table (inner ``+``) with no header rule and three rules only. Pandoc reads its body
  lines as ONE row. (A body line with an empty first cell is a wrapped line of a real grid table: then nothing is touched.)
* Org-mode tables (3.31.50): ``| a | b |``, a rule ``|---+---|`` (or just ``|-``) under the header, more rules between row
  groups. Only Pandoc's ``markdown`` reader reads the ``+`` rule as a table; ``gfm`` makes a paragraph of it.
* A block of ``|`` lines with no separator row at all (an Org table without a rule, what some chat models write): Pandoc reads
  it as a paragraph or a line block. The first row is the header.

An Org table also brings its own extras (3.31.51-52): a row of alignment cookies (``| <l> | <r> | <c> |``, a width ``<r10>`` or ``<10>``)
is dropped and sets the alignment of the columns; ``#+CAPTION:`` directly above the table (and ``#+NAME: tbl:id``) become its
caption, as a ``: caption {#tbl:id}`` line below it, which only Pandoc's ``markdown`` reader reads as a caption. These lines are
taken above ANY table, a valid pipe table too (``extras``: nothing else of it is touched). ``#+ATTR_*:`` lines above are consumed
(``:align lcr`` sets the columns when no cookie row does; every other option is dropped with a warning) and ``#+TBLFM:`` lines below
are dropped with a warning (the cells already hold what the formula calculated).

The repair is position-independent, because bars cannot be trusted to line up: a row is split on its bars. The lines
between two borders are one row (the lines of a wrapped cell are joined with a space); when the body has no border between
its lines, a line whose first cell is empty continues the row above and any other line starts a row. The first row is the
header (every row above a header rule, ``+===+`` or a ``═``/``━`` rule, when there is one). A valid grid table is never touched
(except the MySQL shape above). The caller decides what to do with the result: write a temporary copy, or only count.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pdfmd_base.markdown import ATX_START_RE

from . import box

# a border: one rule, no inner `+` (a real grid table has one at every column boundary); `=` marks the header rule
BORDER = re.compile(r"^ {0,3}\+([-=]+)\+[ \t]*$")
GRID_RULE = re.compile(r"^ {0,3}\+[-=]+(?:\+[-=]+)+\+[ \t]*$")           # a real grid rule (inner `+`): MySQL's shape only
GRID_ROW = re.compile(r"^ {0,3}\|")
PSQL_RULE = re.compile(r"^ {0,3}-+(?:\+-+)+[ \t]*$")
PSQL_FOOTER = re.compile(r"^\(\d+ rows?\)[ \t]*$")
BAR = re.compile(r"(?<!\\)\|")
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
LOOKS_LIKE_ONE = re.compile(r"^ {0,3}(?:\+[-=]|[─-╿]|-+\+|\||#\+)|:?-+:?\|", re.MULTILINE)
ORG_ROW = re.compile(r"^ {0,3}\|")
ORG_RULE = re.compile(r"^ {0,3}\|[-+]*-[-+]*\|?[ \t]*$")           # `|---+---|`, `|-`: an Org rule (no inner bar)
SEPARATOR_CELL = re.compile(r":?-+:?$")
COOKIE = re.compile(r"<(?:([lrc])\d*|\d+)>$", re.IGNORECASE)                # an Org alignment cookie: <l> <r> <c>, <r10>, <10>
ORG_KEYWORD = re.compile(r"^ {0,3}#\+([A-Za-z_]+)(?:\[[^\]]*\])?:[ \t]*(.*?)[ \t]*$")                              # a cell of a pipe table's separator row

KINDS = {
    "ascii": "an ASCII table without a `+` at its column boundaries",
    "box": "a box-drawing table",
    "psql": "a psql table",
    "mysql": "a console table whose body Pandoc reads as one row",
    "org": "an Org-mode table (a `|---+---|` rule)",
    "pipe": "a table of `|` lines with no separator row",
    "extras": "",                 # a pipe table that was fine: only its `#+` lines were taken
}


@dataclass
class Repair:
    """One table considered for repair."""
    line: int                 # 1-based line of its first line in the source
    columns: int
    rows: int                 # body rows
    problems: list[str]       # what had to be fitted (a row with another number of cells), for the warning
    kind: str = "ascii"       # a key of KINDS
    spanning: bool = False   # the border opens more columns below an undivided title

    @property
    def what(self) -> str:
        return KINDS.get(self.kind, KINDS["ascii"])


Item = tuple[str, object]       # ("rule", heavy: bool) or ("row", cells: list[str])


def split_cells(line: str) -> list[str]:
    """The cells of one ``| a | b |`` (or ``a | b``) line: outer bars dropped, an escaped bar kept, every cell stripped."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [cell.strip() for cell in BAR.split(body)]


def psql_cells(line: str) -> list[str]:
    """The cells of a psql line, which has no outer bars: a last cell that is empty is a bar and then nothing."""
    return [cell.strip() for cell in BAR.split(line.strip())]


def split_rows(lines: list[list[str]]) -> list[list[list[str]]]:
    """Lines with no border between them as rows: a line whose first cell is empty continues the row above."""
    rows: list[list[list[str]]] = []
    for cells in lines:
        if rows and not cells[0]:
            rows[-1].append(cells)
        else:
            rows.append([cells])
    return rows


def assemble(items: list[Item], first_line: int, kind: str, aligns: list[str] | None = None, *,
             spanning: int = 0, canonical_spans: bool = False, flattened: bool = False,
             columns: int | None = None) -> tuple[list[str], Repair] | None:
    """The pipe-table lines for the items of one table (rules and rows, the first and the last a rule), or None."""
    groups: list[list[list[str]]] = [[]]      # each group = the lines between two rules, each line = its cells
    header_end: int | None = None             # the index of the last group of the header, when a header rule says so
    for position, (what, value) in enumerate(items):
        if what == "rule":
            inner = 0 < position < len(items) - 1
            if inner and value and header_end is None and groups[-1]:
                header_end = len(groups) - 1
            if groups[-1]:
                groups.append([])
            continue
        groups[-1].append(value)              # type: ignore[arg-type]
    if not groups[-1]:
        groups.pop()
    if not groups or (kind != "box" and not any(len(cells) >= 2 for group in groups for cells in group)):
        return None
    if header_end is not None:
        head, body = [line for group in groups[:header_end + 1] for line in group], groups[header_end + 1:]
        if len(body) == 1 and not flattened:
            body = [group for group in split_rows(body[0])]
    elif len(groups) == 1 and not flattened:
        split = split_rows(groups[0])
        head, body = split[0], split[1:]
    else:
        head, body = groups[0], groups[1:]
        if len(body) == 1 and not (spanning or flattened):
            body = split_rows(body[0])
    width = spanning or max(len(cells) for cells in head)

    def merge(group: list[list[str]]) -> list[str]:
        cells = ["" for _ in range(width)]
        for line_cells in group:
            for index in range(min(width, len(line_cells))):
                if line_cells[index]:
                    cells[index] = (cells[index] + " " + line_cells[index]).strip()
        return cells

    problems: list[str] = []
    rows = [merge(head)]
    if spanning:
        if canonical_spans:
            from .celltags import spanning_header

            bare_header = "| " + " | ".join(rows[0]) + " |"
            rows[0] = spanning_header(rows[0][0], spanning)
        else:
            rows[0][1:] = ["<<"] * (spanning - 1)
    for number, group in enumerate(body, 1):
        widest = max(len(cells) for cells in group)
        if widest != width:
            problems.append(f"row {number} has {widest} cell{'s' if widest != 1 else ''}, the header {width}"
                            + (" (cut)" if widest > width else " (padded)"))
        rows.append(merge(group))
    # aligned columns: every separator cell as wide as the others (Pandoc's markdown reader takes unequal dashes for a choice of widths)
    marks = {"l": ":----", "r": "----:", "c": ":---:"}
    separator = ([marks.get(aligns[index] if index < len(aligns) else "", "-----") for index in range(width)]
                 if aligns and any(aligns) else ["---"] * width)
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(separator) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    if spanning and canonical_spans:
        from .celltags import box_span_token
        from .prepass import PANDOC_COLUMNS

        token = box_span_token()
        limit = PANDOC_COLUMNS if columns is None else columns
        if token and len(lines[0]) > limit >= max(len(bare_header), max(map(len, lines[1:]))):
            lines[0] = lines[0].replace(" box=" + token, " nw box=" + token, 1)
    return lines, Repair(first_line, width, len(rows) - 1, problems, kind, bool(spanning))


def one_row_each(rows: list[list[str]]) -> list[Item]:
    """Items for lines that are one row each (psql, MySQL): a rule between every two, so none is taken for a wrapped cell."""
    items: list[Item] = [("rule", False)]
    for cells in rows:
        items += [("row", cells), ("rule", False)]
    return items


def mysql_rows(items: list[Item]) -> list[list[str]] | None:
    """The rows of a console table shaped rule, one header line, rule, two or more lines, rule; else None."""
    kinds = [what for what, _ in items]
    if kinds.count("rule") != 3 or kinds[0] != "rule" or kinds[-1] != "rule" or kinds[2] != "rule":
        return None
    if kinds[1] != "row" or any(value for what, value in items if what == "rule") or len(items) < 6:
        return None
    rows = [value for what, value in items if what == "row"]
    if any(not cells[0] for cells in rows[1:]):        # an empty first cell: the wrapped line of a real grid table's row
        return None
    return rows                                         # type: ignore[return-value]


def org_table(block: list[str], first_line: int, default_aligns: list[str] = ()) -> tuple[list[str], Repair] | None:
    """The pipe table for a block of lines that all start with ``|`` when it is an Org table (it has a ``|---+---|`` rule)
    or a table with no separator row at all; None for anything else, a valid pipe table first of all."""
    cells = {number: split_cells(text) for number, text in enumerate(block) if not ORG_RULE.match(text)}
    aligns: list[str] = []
    for number, row in list(cells.items()):          # a row of alignment cookies is not data: it says how the columns are set
        if any(COOKIE.match(cell) for cell in row) and all(not cell or COOKIE.match(cell) for cell in row):
            for column, cell in enumerate(row):
                found = COOKIE.match(cell)
                if found and found.group(1) and not (column < len(aligns) and aligns[column]):
                    aligns += [""] * (column + 1 - len(aligns))
                    aligns[column] = found.group(1).lower()
            del cells[number]
    rules = [text for number, text in enumerate(block) if ORG_RULE.match(text)]
    if len(cells) < 2 or any(all(SEPARATOR_CELL.match(cell) for cell in row) for row in cells.values()):
        return None                  # a real pipe table's separator row is among the lines: Pandoc reads it
    if rules:
        # a lone `|---|` closes like a one-column pipe table's separator: not Org's spelling
        if len(rules) < 2 and all("+" not in rule and rule.rstrip().endswith("|") for rule in rules):
            return None
    else:
        if any(not text.rstrip().endswith("|") or text.rstrip().endswith("\\|") for text in block):
            return None
        if len({len(row) for row in cells.values()}) != 1 or len(next(iter(cells.values()))) < 2:
            return None
    sequence = [("rule", False) if ORG_RULE.match(text) else ("row", cells[number])
                for number, text in enumerate(block) if number in cells or ORG_RULE.match(text)]
    while sequence and sequence[0][0] == "rule":
        sequence.pop(0)
    while sequence and sequence[-1][0] == "rule":
        sequence.pop()
    first_rule = next((place for place, (what, _) in enumerate(sequence) if what == "rule"), None)
    if first_rule is None:
        items = one_row_each([value for _, value in sequence])           # type: ignore[misc]
    else:                            # the rows above the first rule are the header, every later rule only groups rows
        items = [("rule", False), *sequence[:first_rule], ("rule", True)]
        for what, value in sequence[first_rule + 1:]:
            if what == "row":
                items += [("row", value), ("rule", False)]
    built = assemble(items, first_line, "org" if rules else "pipe", aligns if any(aligns) else list(default_aligns))
    if built is None:
        return None
    indent = block[0][:len(block[0]) - len(block[0].lstrip())]
    return [indent + line for line in built[0]], built[1]


@dataclass
class Keywords:
    """The Org ``#+`` lines right above a table: where they start in ``out``, what they say, what is left of them."""
    start: int
    kept: list[str]                    # the lines that are not ours (`#+OTHER:`), in order
    caption: list[str]
    name: str
    aligns: list[str]                  # from `:align lcr` of an `#+ATTR_*:` line
    problems: list[str]                # what was dropped

    @property
    def found(self) -> bool:
        return bool(self.caption or self.name or self.aligns or self.problems)

    def caption_lines(self) -> list[str]:
        """``["", ": caption {#tbl:id}"]``, or nothing."""
        ident = " {#" + self.name + "}" if re.match(r"tbl:[-\w]+$", self.name) else ""    # a plain Org name would show as words before Pandoc 3.8.2
        return ["", ": " + " ".join(self.caption) + ident] if self.caption else []


def peek_keywords(out: list[str]) -> Keywords:
    """The ``#+CAPTION:``, ``#+NAME:`` and ``#+ATTR_*:`` lines right above the table about to be written (the run of ``#+`` lines
    at the end of ``out``). ``out`` is not changed: the caller puts ``out[start:] = kept`` when it uses them."""
    start = len(out)
    while start and ORG_KEYWORD.match(out[start - 1].rstrip("\r")):
        start -= 1
    found = Keywords(start, [], [], "", [], [])
    for line in out[start:]:
        match = ORG_KEYWORD.match(line.rstrip("\r"))
        word = match.group(1).upper() if match else ""
        value = match.group(2) if match else ""
        if word == "CAPTION":
            if value:
                found.caption.append(value)
        elif word in ("NAME", "TBLNAME"):
            found.name = found.name or value
        elif word.startswith("ATTR_"):
            wanted = re.search(r":align[ \t]+(\S+)", value)
            if wanted and not found.aligns:
                found.aligns = [letter for letter in wanted.group(1).lower() if letter in "lrc"]
            rest = re.sub(r":align[ \t]+\S+", "", value).strip()
            if rest:
                found.problems.append(f"`#+{word}:` options are not used ({rest[:40]}); only :align is")
        else:
            found.kept.append(line)
    return found


def tblfm_lines(lines: list[str], end: int) -> list[str]:
    """The ``#+TBLFM:`` lines that start at ``lines[end]`` (a spreadsheet formula under an Org table)."""
    found = []
    while end + len(found) < len(lines):
        match = ORG_KEYWORD.match(lines[end + len(found)].rstrip("\r"))
        if not match or match.group(1).upper() != "TBLFM":
            break
        found.append(lines[end + len(found)])
    return found


def pipe_table_end(lines: list[str], index: int) -> int | None:
    """The end (exclusive) of a pipe table that Pandoc reads as one, a header line and a separator row (``:-|:-:|-:``) and its
    rows up to a blank line, heading or a ``#+`` line, when it starts at ``lines[index]``; else None."""
    if index + 1 >= len(lines) or not BAR.search(lines[index]) or lines[index].startswith(("    ", "\t")) \
            or ATX_START_RE.match(lines[index]):
        return None
    separator = lines[index + 1]
    if not BAR.search(separator) or not all(SEPARATOR_CELL.match(cell) for cell in split_cells(separator)):
        return None
    end = index + 2
    while end < len(lines) and lines[end].strip() and not ORG_KEYWORD.match(lines[end].rstrip("\r")) \
            and not FENCE.match(lines[end]) and not ATX_START_RE.match(lines[end]):
        end += 1
    return end


def repair_ascii_tables(text: str, *, reader: str | None = None, line_shifts: list[tuple[int, int]] | None = None,
                        canonical_spans: bool = False, boxes_only: bool = False,
                        columns: int | None = None, max_box_bytes: int | None = None) -> tuple[str, list[Repair]]:
    """``text`` with every table of the kinds in the module docstring turned into a pipe table, and one Repair for
    each. Not inside code (fenced or indented), HTML comments, YAML front matter or raw blocks."""
    lines = text.split("\n")
    has_box = box.BOX_START.search(text)
    if not has_box and (boxes_only or not LOOKS_LIKE_ONE.search(text)):
        return text, []
    from .prepass import visible_lines

    visible = visible_lines(text, reader, loose_fences=True) if not boxes_only else []
    box_lines = box.source_lines(text, reader) if has_box else []
    out: list[str] = []
    repairs: list[Repair] = []
    changed = False                       # a caption or a `#+` line was taken from a table that needed no repair
    index = 0
    # front matter: a `---` on the first line up to the next `---` / `...`
    if lines and lines[0].rstrip("\r") == "---":
        for closing in range(1, len(lines)):
            if lines[closing].rstrip("\r") in ("---", "..."):
                out.extend(lines[:closing + 1])
                index = closing + 1
                break

    def record_shift(end: int) -> None:
        # At this original line boundary, all earlier replacements are in out.
        if line_shifts is not None:
            line_shifts.append((end, len(out) - end))

    def put(table: list[str], repair: Repair, end: int, blank: str = "") -> int:
        ending = "\r" if lines[index].endswith("\r") else ""
        if out and out[-1].strip():
            out.append(blank + ending)
        out.extend(row + ending for row in table)
        if end < len(lines) and lines[end].strip():
            out.append(blank + ending)
        repairs.append(repair)
        record_shift(end)
        return end

    while index < len(lines):
        line = lines[index]
        bare = line.rstrip("\r")
        bordered = box.match_box(box_lines, index, max_box_bytes) if box_lines else None
        if isinstance(bordered, box.BoxLimit):
            repairs.append(Repair(index + 1, 0, 0, [], "box-limit"))
            out.extend(lines[index:bordered.end])
            index = bordered.end
            continue
        if bordered is not None and bordered.mixed_rules():
            repairs.append(Repair(index + 1, 0, 0, [], "mixed-box"))
            if not bordered.missing_final_divider:
                out.extend(lines[index:bordered.end])
                index = bordered.end
                continue
            # Preserve any other interpretation that previously applied to these lines.
            bordered = None
        if bordered is not None:
            spanning = bordered.spanning_columns()
            items = [("rule", False)]
            for section, rule in zip(bordered.groups, bordered.rules[1:]):
                items.extend(("row", [BAR.sub("\\|", cell) for cell in row]) for row in section)
                items.append(("rule", not spanning and any(char in "═━=" for char in rule[0])))
            built = assemble(items, index + 1, "box", spanning=spanning, canonical_spans=canonical_spans,
                             flattened=bordered.flattened, columns=columns)
            if built is not None:
                table, repair = built
                context = box_lines[index]
                # A saved header with public cell tags must start after the
                # list marker for the cell-tag source scan to read it back.
                if boxes_only and context.starts and context.prefix != context.continuation:
                    table = [context.prefix, *(context.continuation + row for row in table)]
                else:
                    table = [context.prefix + table[0], *(context.continuation + row for row in table[1:])]
                blank = context.continuation.rstrip()
                if context.starts and context.prefix != context.continuation:
                    # A new list marker belongs to the header, not a blank line before it.
                    if out and out[-1].strip():
                        out.append("\r" if line.endswith("\r") else "")
                index = put(table, repair, bordered.end, blank)
                continue
        if boxes_only:
            out.append(line)
            index += 1
            continue
        if not visible[index].strip() and bare.strip():
            out.append(line)
            index += 1
            continue
        indented_code = bare.startswith("    ") or bare.startswith("\t")
        built = None
        end = index
        if indented_code:
            pass
        elif BORDER.match(bare):                                       # ASCII, the lazy forms included
            end = index
            while end < len(lines) and not ATX_START_RE.match(lines[end]) \
                    and (BORDER.match(lines[end].rstrip("\r")) or BAR.search(lines[end])):
                end += 1
            while end > index and not BORDER.match(lines[end - 1].rstrip("\r")):     # it must close with a border
                end -= 1
            items: list[Item] = []
            for item in lines[index:end]:
                item = item.rstrip("\r")
                found = BORDER.match(item)
                items.append(("rule", "=" in found.group(1)) if found else ("row", split_cells(item)))
            built = assemble(items, index + 1, "ascii") if end - index >= 3 else None
        elif GRID_RULE.match(bare):                                    # MySQL's console table
            end = index
            while end < len(lines) and (GRID_RULE.match(lines[end].rstrip("\r")) or GRID_ROW.match(lines[end])):
                end += 1
            while end > index and not GRID_RULE.match(lines[end - 1].rstrip("\r")):
                end -= 1
            items = []
            for item in lines[index:end]:
                item = item.rstrip("\r")
                items.append(("rule", "=" in item) if GRID_RULE.match(item) else ("row", split_cells(item)))
            rows = mysql_rows(items)
            built = assemble(one_row_each(rows), index + 1, "mysql") if rows else None
            if built is None:                       # a real grid table: all of it stays, not to be started again at its second rule
                skip = max(end, index + 1)
                out.extend(lines[index:skip])
                index = skip
                continue
        elif pipe_table_end(lines, index) is not None:                 # a pipe table as Pandoc reads it: only its `#+` lines are taken
            end = pipe_table_end(lines, index)
            keys = peek_keywords(out)
            formulas = tblfm_lines(lines, end)
            problems = keys.problems + [f"dropped `{line.strip()[:50]}` (a spreadsheet formula; the cells hold its result)" for line in formulas]
            if keys.aligns:
                problems.append("an `#+ATTR_*: :align` is not used: the separator row of the table sets the alignment")
            if keys.found or formulas:
                out[keys.start:] = keys.kept
                changed = True
                out.extend(lines[index:end])
                ending = "\r" if lines[index].endswith("\r") else ""
                out.extend(row + ending for row in keys.caption_lines())
                if keys.caption and end + len(formulas) < len(lines) and lines[end + len(formulas)].strip():
                    out.append(ending)
                if problems:
                    repairs.append(Repair(index + 1, 0, 0, problems, "extras"))
                index = end + len(formulas)
                record_shift(index)
            else:
                out.extend(lines[index:end])
                index = end
            continue
        elif ORG_ROW.match(bare):                                      # Org-mode, and `|` lines with no separator row
            end = index
            while end < len(lines) and ORG_ROW.match(lines[end].rstrip("\r")):
                end += 1
            keys = peek_keywords(out)
            built = org_table([item.rstrip("\r") for item in lines[index:end]], index + 1, keys.aligns)
            if built is None:                       # not one of those (a real pipe table): all of it stays, not to be read again from its second line
                out.extend(lines[index:end])
                index = end
                continue
            formulas = tblfm_lines(lines, end)
            out[keys.start:] = keys.kept
            built[1].problems.extend(keys.problems)
            built[1].problems.extend(f"dropped `{line.strip()[:50]}` (a spreadsheet formula; the cells hold its result)" for line in formulas)
            built = (built[0] + keys.caption_lines(), built[1])
            end += len(formulas)
        elif PSQL_RULE.match(bare) and out and out[-1].strip() and not out[-1].lstrip().startswith("|"):
            plus = bare.count("+")
            if len(BAR.findall(out[-1])) == plus and not ATX_START_RE.match(out[-1]):
                end = index + 1
                body: list[list[str]] = []
                while end < len(lines) and not ATX_START_RE.match(lines[end]) and len(BAR.findall(lines[end])) == plus:
                    body.append(psql_cells(lines[end]))
                    end += 1
                if body:
                    built = assemble(one_row_each([psql_cells(out[-1]), *body]), index, "psql")
                    if built is not None:
                        if end < len(lines) and PSQL_FOOTER.match(lines[end].strip()):
                            end += 1                                   # `(2 rows)` goes with the table
                        out.pop()                                      # the header line, now part of the table
        if built is not None:
            table, repair = built
            index = put(table, repair, end)
            continue
        out.append(line)
        index += 1
    if not repairs and not changed:
        return text, []
    if out and not text.endswith(("\n", "\r")):
        out[-1] = out[-1].removesuffix("\r")
    return "\n".join(out), repairs
