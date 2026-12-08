"""Cell tags of pipe tables: merging cells and aligning one cell (entry 3fa, `[tables]`).

A pipe table cell may carry a *tag* that says how that one cell is drawn:

    | Scores &<<& | &mc& 12 | Total <c> | << |

* horizontal alignment `l` `r` `c` `j`, vertical alignment `t` `m` `b` (a lone `c` is horizontal; with one other letter it
  takes the free axis, `cc` is both: `mc` = `cm` = `cc` = centred both ways),
* row-height mode `grow` or `pin` for the cell's physical row,
* merging `<<` `>>` `^^` `vv`: the cell belongs to the neighbour in that direction (the arrow points at the owner of the
  content); a chain is followed, the merged region must be a rectangle.

The tag is found anywhere in the cell, in one of these spellings (the order of the letters and their case do not matter, the
separators are a comma, a space or nothing, and full words are read too: `top middle bottom left right center centre justify`,
`merge-left merge-right merge-up merge-down`, matched after lowercasing and dropping `-`, `_` and `.`):

* `&...&`: the recommended form, takes anything, arrows included (`&mc&`, `&<<&`, `&^^,t,c&`, `&merge-up,top&`);
* `<...>`: letters and words (`<c>`, `<mc>`, `<merge-up, top>`), never a symbolic arrow; `<br>`, `<tr>` and `<tt>` stay HTML,
  `<b>` and `<center>` are tags only when the cell has no closing `</b>` / `</center>`;
* a bare `<<` `>>` `^^` `vv` that is the whole content of the cell;
* `{...}` and `«...»`, off unless asked for (`brackets`).

`&`, `{}` and `«»` tags must stand apart (start or end of the cell, or whitespace around them). Code spans and math are
skipped, a `\\<` escape is a literal. Pandoc does not read any of this as a table feature, so the pre-pass (a temporary
copy, the file is never changed) resolves the merges and writes ONE canonical raw tag in front of each cell it touches:

    <pc c2 r2 hc vm>      the owner of a merged region (2 columns, 2 rows), centred both ways; each word is optional
    <pc xl> / <pc xu>     a cell the owner covers (the filter drops it); the owner is to its left, or above it

The tag is short on purpose: Pandoc reads a pipe table whose source line is longer than its column limit as a table of
fixed, dash-proportional widths, so a long tag would stretch a small table to the page width.
A line `{...}` right under a table (or under its `Table:` caption) is the table's *attribute line*: sizes and defaults for the whole
table, a column or a row (step 3 of entry 3fa):

    {widths="2cm * 30%" col2.align=r,m row3.height=1.5cm valign=middle}

    width / widths   a length (`3cm`, `12mm`, `2in`, `40pt`, `10em`), a percentage of the text width, `*` (a share of what is left)
                     or `auto` (the text's own width); `widths="..."` lists every column, `col2.width=3cm` sets one, `width=80%`
                     alone is the whole table's
    height           the height of a row (`row3.height=1.5cm`), or of every row (`height=1cm`)
    height-mode      `grow` for a minimum height (default), `pin` for a fixed height
    align            alignment words as in a cell tag (`col2.align=r,m`, `row1.align=c`, `align=c`)
    valign           top, middle or bottom (`valign=m` = `align=m`)

and is written, short, into the first header cell as `<pt c2w=3cm r3ht=1.5cm v=m>` (the carrier is a cell because Pandoc ties a
`Table:` caption to the table it follows, and a block between them would cut the tie). pdfmd_lua/cellalign.lua reads both tags.
Functions are pure: text in, text and notes out.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from .prepass import grid_lines, pipe_blocks, pipe_contexts

KINDS = ("angle", "amp", "brace", "guillemet")
DEFAULT_KINDS = ("angle", "amp")
TAG = "pc"
BOX_CARRIER = re.compile(r"<pc\s[^>]*\bbox(?:=[^\s>]+)?\s*>")
PIN_CARRIER = re.compile(r"<pt [^>]*\b(?:r\d+)?hm=pin(?=\s|>)")
HEIGHT_CARRIER = re.compile(r"<pt [^>]*\b(?:r\d+)?ht=[^\s>]+")
SHRINK_CARRIER = re.compile(r"<pc [^>]*\bs1(?=\s|>)|<pt [^>]*\b(?:r\d+)?hs=on(?=\s|>)")
PREPARED_CARRIER = re.compile(r"<p[ct](?:[ \t]|>)")
_BOX_TOKEN = ContextVar("box_span_token", default=None)


@contextmanager
def box_span_scope():
    scope = _BOX_TOKEN.set("")
    try:
        yield
    finally:
        _BOX_TOKEN.reset(scope)


def box_span_token(*, create=False):
    token = _BOX_TOKEN.get()
    if token == "" and create:
        from secrets import token_hex

        token = token_hex(16)
        _BOX_TOKEN.set(token)
    return token


_ARROWS = {"<<": "left", ">>": "right", "^^": "up", "vv": "down"}
HEIGHT_MODES = ("grow", "pin")
SHRINK_TAGS = {"shrink": "on", "no-shrink": "off"}
SHRINK_MIN_DEFAULT = 50
_STEP = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
_WORDS = {
    "left": ("h", "l"), "right": ("h", "r"), "justify": ("h", "j"), "center": ("c", ""), "centre": ("c", ""),
    "top": ("v", "t"), "middle": ("v", "m"), "bottom": ("v", "b"),
    "mergeleft": ("m", "left"), "mergeright": ("m", "right"), "mergeup": ("m", "up"), "mergedown": ("m", "down"),
}
_LETTER = {"l": ("h", "l"), "r": ("h", "r"), "j": ("h", "j"), "c": ("c", ""),
           "t": ("v", "t"), "m": ("v", "m"), "b": ("v", "b")}
_CHUNK_ARROWS = re.compile(r"(?:<<|>>|\^\^|vv|[lrcjtmb])+")
_CHUNK_LETTERS = re.compile(r"[lrcjtmb]+")
_SPLIT = re.compile(r"[,;\s]+")
_ARROW_ONLY = re.compile(r"\s*(?:(?:<<|>>|\^\^|vv)\s*)+", re.IGNORECASE)
_ARROW_FIND = re.compile(r"<<|>>|\^\^|vv", re.IGNORECASE)
_CODE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)", re.DOTALL)
_MATH = re.compile(r"\$\$.+?\$\$|(?<![\\$])\$(?=[^\s$])(?:[^$\\\n]|\\.)+?(?<=[^\s\\])\$(?![\d$])|\\\(.+?\\\)", re.DOTALL)
_ANGLE = re.compile(r"<([A-Za-z][A-Za-z\-_., ;]*)>")
_HTML_OPEN = re.compile(r"""<[A-Za-z][A-Za-z0-9-]*[ \t]+(?:[^"'<>]|"[^"]*"|'[^']*')*>""")
_HTML_NAMES = {"br", "tr", "tt"}
_PAIRED = {"b": "</b>", "center": "</center>"}
_APART_AFTER = ".,;:)]!?"


@dataclass
class Spec:
    """What the tags of one cell say."""
    merge: list[str] = field(default_factory=list)
    h: str = ""
    v: str = ""
    problems: list[str] = field(default_factory=list)
    height_mode: str = ""
    height_shrink: str = ""

    @property
    def empty(self) -> bool:
        return not (self.merge or self.h or self.v or self.height_mode or self.height_shrink)


def parse_tokens(content: str, arrows: bool) -> Spec | None:
    """The tokens of a tag's content as a Spec, or None when the content is not made of tokens only (so it is not a tag)."""
    chunks = [chunk for chunk in _SPLIT.split(content.strip()) if chunk]
    if not chunks:
        return None
    spec = Spec()
    centres = 0
    letters: list[tuple[str, str]] = []
    for chunk in chunks:
        low = chunk.casefold()
        word = re.sub(r"[-_.]", "", low)
        if low in HEIGHT_MODES:
            letters.append(("height_mode", low))
        elif low in SHRINK_TAGS:
            letters.append(("height_shrink", SHRINK_TAGS[low]))
        elif word in _WORDS:
            letters.append(_WORDS[word])
        elif (_CHUNK_ARROWS if arrows else _CHUNK_LETTERS).fullmatch(low):
            for token in re.findall(r"<<|>>|\^\^|vv|[lrcjtmb]" if arrows else r"[lrcjtmb]", low):
                letters.append(("m", _ARROWS[token]) if token in _ARROWS else _LETTER[token])
        else:
            return None
    for axis, value in letters:
        if axis == "m":
            if value not in spec.merge:
                spec.merge.append(value)
        elif axis == "c":
            centres += 1
        else:
            current = getattr(spec, axis)
            if current and current != value:
                choice = {"h": "horizontal alignments", "v": "vertical alignments",
                          "height_mode": "height modes", "height_shrink": "shrink settings"}[axis]
                spec.problems.append(f"two {choice} in one tag ({current}, {value}); the last one wins")
            setattr(spec, axis, value)
    if centres:
        if centres > 2:
            spec.problems.append("more than two `c` in one tag; read as two")
        if centres >= 2:
            _place(spec, "h", "c")
            _place(spec, "v", "m")
        elif spec.v:
            _place(spec, "h", "c")
        elif spec.h:
            _place(spec, "v", "m")
        else:
            spec.h = "c"
    return spec


def _place(spec: Spec, axis: str, value: str) -> None:
    current = getattr(spec, axis)
    if current and current != value:
        spec.problems.append(f"`c` and {current} are both a {'horizontal' if axis == 'h' else 'vertical'} alignment; "
                             f"the last one wins")
    setattr(spec, axis, value)


def _masked(text: str) -> list[tuple[int, int]]:
    return [match.span() for pattern in (_CODE, _MATH) for match in pattern.finditer(text)]


def _inside(masks: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(a < end and start < b for a, b in masks)


def _apart(text: str, start: int, end: int) -> bool:
    before = start == 0 or text[start - 1].isspace()
    after = end >= len(text) or text[end].isspace() or text[end] in _APART_AFTER
    return before and after


def find_tags(cell: str, kinds: tuple[str, ...] = DEFAULT_KINDS) -> tuple[list[tuple[int, int, Spec]], bool]:
    """The tags of one cell as (start, end, Spec), and whether the cell is a bare arrow cell (then the one tag spans it)."""
    if _ARROW_ONLY.fullmatch(cell):
        spec = Spec(merge=[])
        for token in _ARROW_FIND.findall(cell):
            direction = _ARROWS[token.casefold()]
            if direction not in spec.merge:
                spec.merge.append(direction)
        return [(0, len(cell), spec)], True
    masks = _masked(cell)
    found: list[tuple[int, int, Spec]] = []

    def take(start: int, end: int, content: str, arrows: bool) -> bool:
        if _inside(masks, start, end) or (start and cell[start - 1] == "\\"):
            return False
        spec = parse_tokens(content, arrows)
        if spec is None:
            return False
        found.append((start, end, spec))
        return True

    if "angle" in kinds:
        html = []
        at = 0
        while match := _HTML_OPEN.search(cell, at):
            start, end = match.span()
            if _inside(masks, start, start + 1) or _inside(masks, end - 1, end):
                at = start + 1  # A real opening tag can start inside this rejected match.
                continue
            html.append((start, end))
            at = end
        for match in _ANGLE.finditer(cell):
            if any(start < match.start() < end for start, end in html):
                continue
            low = match.group(1).strip().casefold()
            if low in _HTML_NAMES:
                continue
            if low in _PAIRED and _PAIRED[low] in cell.casefold():
                continue
            take(match.start(), match.end(), match.group(1), False)
    if "amp" in kinds:
        spots = [index for index, char in enumerate(cell) if char == "&" and not _inside(masks, index, index + 1)
                 and (index == 0 or cell[index - 1] != "\\")]
        at = 0
        while at + 1 < len(spots):
            start, end = spots[at], spots[at + 1]
            if _apart(cell, start, end + 1) and end > start + 1 and take(start, end + 1, cell[start + 1:end], True):
                at += 2
            else:
                at += 1
    for kind, opener, closer in (("brace", "{", "}"), ("guillemet", "«", "»")):
        if kind not in kinds:
            continue
        for match in re.finditer(re.escape(opener) + r"([^" + re.escape(opener + closer) + r"\n]+)" + re.escape(closer), cell):
            if _apart(cell, match.start(), match.end()):
                take(match.start(), match.end(), match.group(1), True)
    found.sort(key=lambda item: item[0])
    clean: list[tuple[int, int, Spec]] = []
    for item in found:
        if clean and item[0] < clean[-1][1]:
            continue
        clean.append(item)
    return clean, False


def _combine(specs: list[Spec]) -> Spec:
    total = Spec()
    for spec in specs:
        for direction in spec.merge:
            if direction not in total.merge:
                total.merge.append(direction)
        for axis in ("h", "v"):
            value = getattr(spec, axis)
            if value:
                if getattr(total, axis) and getattr(total, axis) != value:
                    total.problems.append(f"two tags set the {'horizontal' if axis == 'h' else 'vertical'} alignment "
                                          f"({getattr(total, axis)}, {value}); the last one wins")
                setattr(total, axis, value)
        if spec.height_mode:
            if total.height_mode and total.height_mode != spec.height_mode:
                total.problems.append(f"two height modes in one cell ({total.height_mode}, {spec.height_mode}); the last wins")
            total.height_mode = spec.height_mode
        if spec.height_shrink:
            if total.height_shrink and total.height_shrink != spec.height_shrink:
                total.problems.append("two shrink settings in one cell; the last wins")
            total.height_shrink = spec.height_shrink
        total.problems.extend(spec.problems)
    return total


def strip_tags(cell: str, tags: list[tuple[int, int, Spec]]) -> str:
    """``cell`` without its tags (and one space next to each), trimmed."""
    pieces: list[str] = []
    position = 0
    for start, end, _ in tags:
        pieces.append(cell[position:start])
        pieces.append("\0")
        position = end
    pieces.append(cell[position:])
    text = "".join(pieces)
    text = re.sub(r"([ \t]?)\0([ \t]?)", lambda m: " " if m.group(1) or m.group(2) else "", text)
    return text.strip()


@dataclass
class Note:
    line: int
    message: str


@dataclass
class Result:
    text: str
    notes: list[Note] = field(default_factory=list)
    tables: int = 0                  # tables with at least one tag
    cells: int = 0                   # cells with a tag
    tblr: int = 0                    # cells and tables needing the legacy tabularray layout
    justify: bool = False
    pin: bool = False
    shrink: bool = False
    pinned_shrink: bool = False


def _split_row(line: str) -> tuple[str, list[str], str]:
    body = line.rstrip("\r")
    start = len(body) - len(body.lstrip())
    lead = body[:start]
    rest = body[start:]
    masks = _masked(rest)
    separators = []
    for position, character in enumerate(rest):
        if character != "|" or _inside(masks, position, position + 1):
            continue
        before = position
        while before and rest[before - 1] == "\\":
            before -= 1
        if (position - before) % 2 == 0:
            separators.append(position)
    opening = ""
    if separators and separators[0] == 0:
        opening = "|"
        separators.pop(0)
        start = 1
    else:
        start = 0
    closing = ""
    if separators and not rest[separators[-1] + 1:].strip():
        end = separators.pop()
        closing = rest[end:]
    else:
        end = len(rest)
    cells = []
    for position in separators:
        cells.append(rest[start:position])
        start = position + 1
    cells.append(rest[start:end])
    return lead + opening, cells, closing


def _canon(spec: Spec | None, colspan: int = 1, rowspan: int = 1, covered: str = "", *, box_token=None) -> str:
    suffix = f" box={box_token}" if box_token else ""
    if covered:
        return f"<{TAG} x{covered}{suffix}>"
    words = []
    if colspan > 1:
        words.append(f"c{colspan}")
    if rowspan > 1:
        words.append(f"r{rowspan}")
    if spec is not None and spec.h:
        words.append(f"h{spec.h}")
    if spec is not None and spec.v:
        words.append(f"v{spec.v}")
    if spec is not None and spec.height_shrink:
        words.append("s1" if spec.height_shrink == "on" else "s0")
    return f"<{TAG}{' ' if words else ''}{' '.join(words)}{suffix}>"


def spanning_header(text: str, columns: int) -> list[str]:
    """Use the usual cell carriers for a span already established by the source format."""
    token = box_span_token(create=True)
    return [f"{_canon(None, colspan=columns, box_token=token)} {text}".rstrip(),
            *([_canon(None, covered="l", box_token=token)] * (columns - 1))]


_LENGTH = re.compile(r"(\d+(?:\.\d+)?)(cm|mm|in|pt|em|ex)")
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)%")
# TeX's absolute dimension range, in points. Relative units have the same multiplier bound.
_POINTS = {"cm": 72.27 / 2.54, "mm": 72.27 / 25.4, "in": 72.27, "pt": 1, "em": 1, "ex": 1}
_ATTR_ITEM = re.compile(r"""([A-Za-z][A-Za-z0-9.\-_]*)\s*=\s*("[^"]*"|'[^']*'|[^\s"']+)""")
_ATTR_LINE = re.compile(r"^\s{0,3}\{(.*)\}\s*$")
_ATTR_NAMES = {"width": "w", "widths": "ws", "height": "ht", "height-mode": "hm", "align": "h", "valign": "v",
               "height-shrink": "hs", "height-shrink-min": "hf"}
_ATTR_CARRIER = "pt"
# Pandoc reads a pipe table whose longest source line is over its column limit (`--columns`, 72 unless told otherwise) as a table of fixed
# widths from the dashes of the separator row. The tags make lines longer, so a table that was under the limit must not cross it
# because of them: the padding of rewritten rows is cut, and if that is not enough the carrier says `nw` (natural widths) and the
# filters give the table back the widths it would have had. A Pandoc fact, not a setting.
PANDOC_COLUMNS = 72


def _word(value: str, kind: str, notes: list[str]) -> str | None:
    """One width, height or alignment value as the carrier's short word, or None (with a note)."""
    low = value.strip().casefold()
    if kind == "w" and low in ("*", "auto"):
        return low
    length = _LENGTH.fullmatch(low)
    percent = _PERCENT.fullmatch(low) if kind == "w" else None
    if length or percent:
        if ((length and float(length[1]) * _POINTS[length[2]] <= 16383)
                or (percent and float(percent[1]) <= 100)):
            return low
        notes.append(f"`{value}` exceeds the table dimension range")
    elif kind == "w":
        notes.append(f"`{value}` is not a width (3cm, 12mm, 2in, 40pt, 10em, 30%, * or auto)")
    else:
        notes.append(f"`{value}` is not a height (3cm, 12mm, 2in, 40pt or 10em)")
    return None


def shrink_floor(value) -> int | None:
    """A whole percentage of the original size, with 100 keeping the original size."""
    digits = str(value).strip().lstrip("0")
    if re.fullmatch(r"[0-9]{1,3}", digits) and 1 <= int(digits) <= 100:
        return int(digits)
    return None


def parse_attribute_line(content: str, columns: int) -> tuple[list[str], list[str]]:
    """The words of a table's attribute line (`<pt ...>` carrier words like `c2w=3cm`) and the problems found."""
    words: list[str] = []
    notes: list[str] = []
    rest = _ATTR_ITEM.sub(" ", content)
    if rest.strip(" ,;"):
        notes.append(f"`{rest.strip()}` in the attribute line is not understood and was left out")
    for match in _ATTR_ITEM.finditer(content):
        key, value = match.group(1).casefold(), match.group(2).strip("\"'")
        scope = ""
        scoped = re.fullmatch(r"(?:col|column|c)(\d+)\.([\w-]+)|(?:row|r)(\d+)\.([\w-]+)", key)
        if scoped:
            scope, key = (f"c{scoped.group(1)}", scoped.group(2)) if scoped.group(1) else (f"r{scoped.group(3)}", scoped.group(4))
            digits = scope[1:].lstrip("0")
            maximum = str(columns)
            if scope[0] == "c" and (not digits or (len(digits), digits) > (len(maximum), maximum)):
                notes.append(f"`{match.group(1)}`: the table has {columns} columns")
                continue
            scope = scope[0] + digits if digits else scope
        if key not in _ATTR_NAMES:
            notes.append(f"`{match.group(1)}` is not a table setting (width, widths, height, height-mode, height-shrink, "
                         "height-shrink-min, align, valign)")
            continue
        name = _ATTR_NAMES[key]
        if name == "ws":
            parts = [part for part in re.split(r"[\s,]+", value) if part]
            for index, part in enumerate(parts[:columns], 1):
                word = _word(part, "w", notes)
                if word:
                    words.append(f"c{index}w={word}")
            if len(parts) > columns:
                notes.append(f"`widths` lists {len(parts)} widths for {columns} columns; the extra were left out")
        elif name in ("w", "ht"):
            word = _word(value, name, notes)
            if word and name == "ht" and scope.startswith("c"):
                notes.append("a height belongs to a row (`row3.height=1cm`) or to the table, not to a column")
            elif word:
                words.append(f"{scope}{name}={word}")
        elif name == "hm":
            mode = value.strip().casefold()
            if scope.startswith("c"):
                notes.append("a height mode belongs to a row (`row3.height-mode=pin`) or to the table, not to a column")
            elif mode not in HEIGHT_MODES:
                notes.append(f"`{value}` is not a height mode (grow or pin)")
            else:
                words.append(f"{scope}hm={mode}")
        elif name in ("hs", "hf"):
            setting = value.strip().casefold()
            if scope.startswith("c"):
                notes.append(f"`{key}` belongs to a row or the table.")
            elif name == "hs" and setting in ("on", "off"):
                words.append(f"{scope}hs={setting}")
            elif name == "hf" and (floor := shrink_floor(setting)) is not None:
                words.append(f"{scope}hf={floor}")
            else:
                allowed = "on or off" if name == "hs" else "a whole percentage from 1 to 100"
                notes.append(f"`{value}` is not a valid {key} value ({allowed})")
        elif name in ("h", "v"):
            spec = parse_tokens(value, False)
            if spec is None or spec.merge or spec.height_mode or spec.height_shrink:
                vertical = {"top": "t", "middle": "m", "bottom": "b"}.get(value.casefold())
                if key == "valign" and vertical:
                    words.append(f"{scope}v={vertical}")
                else:
                    notes.append(f"`{value}` is not an alignment (l, r, c, j, t, m, b, or words like top, centre)")
                continue
            notes.extend(spec.problems)
            if key == "valign":
                if spec.h:
                    notes.append("`valign` takes top, middle or bottom")
                spec.h, spec.v = "", spec.v or ("m" if spec.h == "c" else "")
            if spec.h:
                words.append(f"{scope}h={spec.h}")
            if spec.v:
                words.append(f"{scope}v={spec.v}")
    return words, notes


@dataclass
class _Cell:
    raw: str
    text: str
    spec: Spec | None = None
    new: str | None = None
    virtual: bool = False


def _process_table(rows: list[tuple[int, str]], kinds: tuple[str, ...], notes: list[Note],
                   attributes: list[str] | None = None) -> dict[int, str]:
    """The rewritten lines of one table (line number -> new text), ``rows`` being its header and body lines. ``attributes`` are the
    words of its attribute line, which go in front of the first header cell."""
    parsed = []
    for number, line in rows:
        lead, cells, closing = _split_row(line)
        parsed.append((number, lead, closing, cells))
    columns = len(parsed[0][3])
    grid: list[list[_Cell]] = []
    any_tag = False
    row_modes: list[str] = []
    for row_number, (number, lead, closing, cells) in enumerate(parsed, 1):
        row: list[_Cell] = []
        row_mode = ""
        for raw in cells:
            tags, bare = find_tags(raw.strip(), kinds)
            if tags:
                any_tag = True
                spec = _combine([tag[2] for tag in tags])
                for problem in spec.problems:
                    notes.append(Note(number, problem))
                if spec.height_mode:
                    if row_mode and row_mode != spec.height_mode:
                        notes.append(Note(number, f"two height modes in one row ({row_mode}, {spec.height_mode}); the last wins"))
                    row_mode = spec.height_mode
                text = "" if bare else strip_tags(raw.strip(), tags)
                row.append(_Cell(raw, text, spec))
            else:
                row.append(_Cell(raw, raw.strip()))
        grid.append(row)
        if row_mode:
            row_modes.append(f"r{row_number}hm={row_mode}")
    if row_modes:
        attributes = [*(attributes or []), *row_modes]
    if not any_tag and not attributes:
        return {}
    width = max(columns, *(len(row) for row in grid))
    for row in grid:
        while len(row) < width:
            row.append(_Cell("", "", None, None, True))      # a cell Pandoc pads; written out only if something covers it
    # union of the cells an arrow joins
    parent = {(r, c): (r, c) for r in range(len(grid)) for c in range(width)}

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell.spec is None:
                continue
            for direction in cell.spec.merge:
                dr, dc = _STEP[direction]
                if not (0 <= r + dr < len(grid) and 0 <= c + dc < width):
                    notes.append(Note(rows[r][0], f"column {c + 1}: `{direction}` points outside the table; ignored"))
                    continue
                parent[find((r, c))] = find((r + dr, c + dc))
    groups: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for item in parent:
        groups.setdefault(find(item), []).append(item)
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort()
        rs, cs = [m[0] for m in members], [m[1] for m in members]
        top, left, bottom, right = min(rs), min(cs), max(rs), max(cs)
        area = (bottom - top + 1) * (right - left + 1)
        if area != len(members):
            notes.append(Note(rows[top][0], f"cells merged by arrows do not form a rectangle (rows {rows_label(rows, top, bottom)}, "
                                            f"columns {left + 1}-{right + 1}); not merged"))
            continue
        texts = [grid[r][c].text for r, c in members if grid[r][c].text]
        owner = grid[top][left]
        merged = texts[0] if texts else ""
        if len(texts) > 1:
            merged = "<br>".join(texts)
            notes.append(Note(rows[top][0], f"column {left + 1}: {len(texts) - 1} merged cell(s) held text; it was added to "
                                            "the merged cell on a new line, nothing is dropped"))
        h = next((grid[r][c].spec.h for r, c in members if grid[r][c].spec and grid[r][c].spec.h), "")
        v = next((grid[r][c].spec.v for r, c in members if grid[r][c].spec and grid[r][c].spec.v), "")
        spec = Spec(h=h, v=v, height_shrink=owner.spec.height_shrink if owner.spec else "")
        owner.new = _canon(spec, right - left + 1, bottom - top + 1) + (" " + merged if merged else "")
        owner.spec = None
        for r, c in members:
            if (r, c) != (top, left):
                grid[r][c].new = _canon(None, covered="l" if c > left else "u")
                grid[r][c].spec = None
    # cells with an alignment tag only, and merge arrows that were dropped (their text stays)
    for row in grid:
        for cell in row:
            if cell.new is None and cell.spec is not None:
                spec = cell.spec
                if spec.h or spec.v or spec.height_shrink:
                    cell.new = _canon(spec) + (" " + cell.text if cell.text else "")
                else:
                    cell.new = cell.text
    if attributes:
        first = grid[0][0]
        carrier = f"<{_ATTR_CARRIER} {' '.join(attributes)}>"
        first.new = carrier + (" " + (first.new if first.new is not None else first.text) if (first.new or first.text) else "")
    changed: dict[int, str] = {}
    for r, (number, lead, closing, cells) in enumerate(parsed):
        row = grid[r]
        if all(cell.new is None for cell in row):
            continue
        used = max([len(cells)] + [c + 1 for c, cell in enumerate(row) if cell.new is not None])
        pieces = [f" {row[c].new} " if row[c].new is not None else (cells[c] if c < len(cells) else " ") for c in range(used)]
        if not closing:
            closing = "|"
        if not lead.strip():
            lead = lead + "|"
        changed[number] = lead + "|".join(pieces) + closing
    return changed


def _compact(line: str) -> str:
    """A table row with one space on each side of every cell (the padding of a rewritten row is what makes it long)."""
    lead, cells, closing = _split_row(line)
    return lead.rstrip() + "|".join(f" {cell.strip()} " for cell in cells) + "|" + ("\r" if line.endswith("\r") else "")


def _longest(lines: list[str], numbers: range, changes: dict[int, str]) -> int:
    return max(len(changes.get(number, lines[number]).rstrip("\r")) for number in numbers)


def _find_attribute_line(lines: list[str], end: int) -> int | None:
    """The index of the attribute line of the table that ends before line ``end``: the first line after it (one blank line allowed)
    or after its `Table:` caption, if it is `{...}` with at least one `key=value`; else None."""
    index = end
    if index < len(lines) and not lines[index].strip():
        index += 1
    if index < len(lines) and re.match(r"^\s{0,3}(?:Table)?:\s", lines[index]):
        while index < len(lines) and lines[index].strip():
            index += 1
        if index < len(lines):
            index += 1
    if index < len(lines):
        match = _ATTR_LINE.match(lines[index].rstrip("\r"))
        if match and _ATTR_ITEM.search(match.group(1)):
            return index
    return None


def rows_label(rows: list[tuple[int, str]], top: int, bottom: int) -> str:
    return f"{top + 1}-{bottom + 1}" if top != bottom else str(top + 1)


def _has_pinned_shrink(rows: list[tuple[int, str]], changes: dict[int, str], mode: str, shrink: bool) -> bool:
    """Recognise an effective request in the carriers for a route that never runs the Lua filter."""
    first = changes.get(rows[0][0], "")
    carrier = re.search(r"<pt ([^>]+)>", first)
    if not carrier:
        return False
    attributes = dict(word.split("=", 1) for word in carrier[1].split() if "=" in word)
    pinned = [
        bool(attributes.get(f"r{row}ht", attributes.get("ht")))
        and attributes.get(f"r{row}hm", attributes.get("hm", mode)) == "pin"
        for row in range(1, len(rows) + 1)
    ]
    if not any(pinned):
        return False
    for index, (number, line) in enumerate(rows):
        default = attributes.get(f"r{index + 1}hs", attributes.get("hs", "on" if shrink else "off"))
        for cell in _split_row(changes.get(number, line))[1]:
            tag = re.match(r"\s*(?:<pt [^>]+>\s*)?<pc ([^>]+)>", cell)
            words = tag[1].split() if tag else ()
            if "xl" in words or "xu" in words or "s0" in words or ("s1" not in words and default == "off"):
                continue
            span = next((int(word[1:]) for word in words if word.startswith("r") and len(word) <= len(str(len(rows))) + 1
                         and word[1:].isascii() and word[1:].isdecimal()), 1)
            if any(pinned[index:index + span]):
                return True
    return False


def normalise(text: str, kinds: tuple[str, ...] = DEFAULT_KINDS, *, reader: str | None = None,
              shrink_defaults: tuple[str, bool] | None = None) -> Result:
    """Rewrite cell tags to their canonical form, with notes for what could not be done."""
    result = Result(text)
    if "|" not in text:
        return result
    source = text.split("\n")
    changed: dict[int, str] = {}
    removals: set[int] = set()
    for offset, lines, visible, prefixes in pipe_contexts(text, reader):
        for start, end, separator in pipe_blocks(visible, grid_lines(visible)):
            if separator != start + 1:
                continue
            rows = [(start, lines[start]), *((n, lines[n]) for n in range(separator + 1, end))]
            notes: list[Note] = []
            attributes: list[str] = []
            drop = _find_attribute_line(lines, end)
            if drop is not None:
                content = _ATTR_LINE.fullmatch(lines[drop].rstrip("\r"))[1]
                attributes, problems = parse_attribute_line(content, len(_split_row(lines[start])[1]))
                notes.extend(Note(drop, problem) for problem in problems)
                removals.add(offset + drop)
                if drop + 1 < len(lines) and not lines[drop + 1].strip() and not lines[drop - 1].strip():
                    removals.add(offset + drop - 1)
            table_changes = _process_table(rows, kinds, notes, attributes)
            numbers = range(start, end)
            if table_changes and _longest(lines, numbers, {}) <= PANDOC_COLUMNS < _longest(lines, numbers, table_changes):
                table_changes = {number: _compact(row) for number, row in table_changes.items()}
                if _longest(lines, numbers, table_changes) > PANDOC_COLUMNS:
                    table_changes = {number: _compact(row) for number, row in
                                     _process_table(rows, kinds, [], [*attributes, "nw"]).items()}
            result.notes.extend(Note(offset + note.line + 1, note.message) for note in notes)
            if table_changes:
                result.tables += 1
                result.cells += sum(piece.count(f"<{TAG}") + piece.count(f"<{_ATTR_CARRIER} ") for piece in table_changes.values())
                for piece in table_changes.values():
                    result.tblr += len(re.findall(rf"<{TAG} [^>]*\bv[tmb]\b", piece))
                    result.justify = result.justify or bool(re.search(rf"<{TAG} [^>]*\bhj\b", piece))
                    for carrier in re.findall(r"<pt ([^>]*)>", piece):
                        words = carrier.split()
                        justified = [word for word in words if re.fullmatch(r"(?:[cr][0-9]+)?h=j", word)]
                        result.justify = result.justify or bool(justified)
                        result.tblr += len(justified) != len(words)
                result.pin = result.pin or any(PIN_CARRIER.search(piece) for piece in table_changes.values())
                result.shrink = result.shrink or any(SHRINK_CARRIER.search(piece) for piece in table_changes.values())
                if shrink_defaults and not result.pinned_shrink:
                    result.pinned_shrink = _has_pinned_shrink(rows, table_changes, *shrink_defaults)
                for number, row in table_changes.items():
                    ending = "\r" if lines[number].endswith("\r") else ""
                    changed[offset + number] = prefixes[number] + row + ending
    if changed or removals:
        result.text = "\n".join(changed.get(number, line) for number, line in enumerate(source) if number not in removals)
    return result
