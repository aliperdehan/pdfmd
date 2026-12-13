"""Read and normalise Markdown pipe separators before they reach a reader."""

from __future__ import annotations

import re
import subprocess
from itertools import groupby
from math import gcd

from pdfmd_base import UsageError, core
from pdfmd_base.markdown import (ATX_START_RE, LIST_MARKER_RE, PARAGRAPH_BOUNDARY_RE, continue_containers,
                                 open_containers)
from pdfmd_log import emit

from .scan import (CSV_OPEN_RE, DIV_CLOSE_RE, GRID_EDGE_RE, PANDOC_COLUMNS, PIPE_SEPARATOR_RE, _caption, _grid_end, caption_parts,
                   parse_attributes, split_row)


DASHES = str.maketrans({"–": "--", "—": "---", "−": "-", "‒": "-", "‐": "-", "‑": "-", "=": "-", "+": "|"})
QUOTE_PREFIX = re.compile(r"(?: {0,3}>[ \t]?)*")
COLON_SPACE = re.compile(r":[ \t]+(?=-)|(?<=-)[ \t]+(?=:)")
SUSPECT = re.compile(r"(?m)^[ \t|+:=–—−‒‐‑-]*[-=–—−‒‐‑][ \t|+:=–—−‒‐‑-]*\r?$")
LITERAL = re.compile(
    r"(?ms)^ *\$\$.*?(?:\$\$|\Z)|^ *\\\[.*?(?:\\\]|\Z)"
    r"|^ *\\begin\{(?P<env>[\w*]+)\}.*?(?:\\end\{(?P=env)\}|\Z)"
    r"|(?i:^ *<(?P<tag>pre|script|style|textarea|xmp|iframe)\b.*?(?:</(?P=tag)\s*>|\Z))"
)
FRONT = re.compile(r"\A\ufeff?(?:[ \t]*\r?\n)*---[ \t]*\r?\n.*?^(?:---|\.\.\.)[ \t]*\r?$", re.M | re.S)
REPAIR_MODES = ("pandoc", "header", "widest")
MARKDOWN_READERS = frozenset({"markdown", "markdown_strict", "markdown_mmd", "markdown_phpextra", "gfm",
                              "commonmark_x", "commonmark"})


def visible_lines(text: str, reader: str | None = None, *, loose_fences: bool = False,
                  container_fences: bool = False) -> list[str]:
    """Keep line indices while blanking the places whose text is literal or hidden."""
    from pdfmd_check.lint import blank_matches, mask_code

    prose = blank_matches(FRONT, text)
    gfm = reader_family(reader) == "gfm"
    prose, _ = mask_code(prose, list_fences=not gfm, container_fences=gfm or container_fences,
                         container_indents=gfm or container_fences, raw_divs=gfm, loose_fences=loose_fences)
    return mask_literal_lines(prose)


def mask_literal_lines(text: str) -> list[str]:
    from pdfmd_check.lint import blank_matches

    lines = blank_matches(LITERAL, text).split("\n")
    csv_fence = 0
    for index, line in enumerate(lines):
        if csv_fence:
            if DIV_CLOSE_RE.fullmatch(line) and len(line.strip()) >= csv_fence:
                csv_fence = 0
            lines[index] = ""
        elif match := CSV_OPEN_RE.fullmatch(line):
            csv_fence = len(match[2])
            lines[index] = ""
    return lines


def pipe_contexts(text: str, reader: str | None):
    """Scan runs at one blockquote depth. Keep the original prefixes for edits."""
    from pdfmd_check.lint import blank_matches, mask_code

    source = text.split("\n")
    visible = visible_lines(text, reader)
    gfm = reader_family(reader) == "gfm"
    if not gfm and ">" in text and ("```" in text or "~~~" in text):
        fenced_lines = set()
        # The opening fence fixes the container. Deeper quote markers in
        # its body are literal and must be masked before splitting by depth.
        mask_code(blank_matches(FRONT, text), container_fences=True, fenced_lines=fenced_lines)
        for number in fenced_lines:
            visible[number - 1] = ""
    containers = []
    paragraph_open = False
    for index, line in enumerate(visible):
        relative, continued = continue_containers(line.expandtabs(4), containers)
        same_container = continued == len(containers)
        del containers[continued:]
        content = open_containers(relative, containers, paragraph_open=paragraph_open and same_container)
        if ATX_START_RE.match(content.rstrip("\r")):
            visible[index] = ""
        content = content.strip()
        paragraph_open = bool(content and not PARAGRAPH_BOUNDARY_RE.match(content))
    prefixes = [QUOTE_PREFIX.match(line)[0] for line in source]
    offset = 0
    for depth, group in groupby(prefixes, key=lambda prefix: prefix.count(">")):
        quotes = list(group)
        end = offset + len(quotes)
        lines = source[offset:end]
        masked = visible[offset:end]
        if depth and gfm:
            lines = [line[len(prefix):] for line, prefix in zip(lines, quotes)]
            # The code mask already followed the full container, even if it
            # opened on a line in the preceding group.
            masked = mask_literal_lines("\n".join(line[len(prefix):] for line, prefix in zip(masked, quotes)))
        elif depth:
            lines = [line[len(prefix):] for line, prefix in zip(lines, quotes)]
            # The ordinary mask keeps surrounding literal blocks blank. Mask
            # again inside a quote, where fences and raw blocks start after >.
            masked = [quoted if outer.strip() else "" for quoted, outer in
                      zip(visible_lines("\n".join(lines), reader), masked)]
        for index, line in enumerate(masked[:-1]):
            item = LIST_MARKER_RE.match(line)
            if not item or not pipe_row(line[item.end():]):
                continue
            separator = masked[index + 1]
            if separator.expandtabs(4).startswith(" " * item.end()) and normal_separator(separator):
                quotes[index] += lines[index][:item.end()]
                lines[index] = lines[index][item.end():]
                masked[index] = line[item.end():]
        yield offset, lines, masked, quotes
        offset = end


def pipe_row(line: str) -> bool:
    if "|" not in line or ATX_START_RE.match(line):
        return False
    bare = line.strip()
    return bool(bare and (bare.startswith("|") or (bare.endswith("|") and not bare.endswith(r"\|"))
                          or len(split_row(bare)) > 1))


def normal_separator(line: str) -> str | None:
    """The same separator with conventional dashes, dividers and alignment marks."""
    if "|" not in line and "+" not in line:
        return None
    line = COLON_SPACE.sub(lambda match: match[0].strip(), line.translate(DASHES))
    if "|" in line and PIPE_SEPARATOR_RE.fullmatch(line):
        return line
    return None


def grid_lines(lines: list[str]) -> set[int]:
    """Do not mistake any part of a grid table for a pipe table."""
    found = set()
    for index, line in enumerate(lines):
        if index in found or not GRID_EDGE_RE.fullmatch(line) or (index and pipe_row(lines[index - 1])):
            continue
        end = index + 1
        while end < len(lines) and (pipe_row(lines[end]) or GRID_EDGE_RE.fullmatch(lines[end])):
            end += 1
        found.update(range(index, end))
    return found


def pipe_blocks(lines: list[str], grids: set[int]):
    """Spans that have a pipe separator or at least two consecutive pipe rows."""
    start = 0
    while start < len(lines):
        if start in grids:
            start += 1
            continue
        if normal_separator(lines[start]) is not None:
            separator = start
        elif pipe_row(lines[start]):
            separator = start + 1 if start + 1 < len(lines) and start + 1 not in grids \
                and normal_separator(lines[start + 1]) is not None else None
        else:
            start += 1
            continue
        end = start + 1 if separator is None else separator + 1
        while end < len(lines) and end not in grids and pipe_row(lines[end]):
            end += 1
        if separator is not None or end > start + 1:
            yield start, end, separator
        start = end


def reader_family(reader: str | None) -> str:
    return re.split(r"[+-]", reader or "markdown", maxsplit=1)[0].casefold()


def unparsed_tables(text: str, reader: str | None) -> list[tuple[int, int, str]]:
    """Return the diagnostic line, table start line and message for each likely unparsed table."""
    family = reader_family(reader)
    if family not in MARKDOWN_READERS:
        return []
    if "|" not in text and "+" not in text:
        return []
    reasons = []
    for offset, _, lines, _ in pipe_contexts(text, reader):
        grids = grid_lines(lines)
        for start, _, separator in pipe_blocks(lines, grids):
            header_line = offset + start + 1
            if separator is None:
                reasons.append((header_line, header_line, "no separator row"))
                continue
            if separator == start:
                reasons.append((header_line, header_line, "no header row"))
                continue
            original = lines[separator]
            fixed = normal_separator(original)
            header_count, separator_count = len(split_row(lines[start])), len(split_row(fixed))
            if header_count != separator_count:
                reason = f"header {header_count} / separator {separator_count}"
            elif "+" in original and (family != "markdown" or original.strip().startswith("+") or ":" in original):
                reason = "+ separator"
            elif original.replace("+", "|") != fixed:
                reason = "non-standard separator spelling"
            elif reader and "-pipe_tables" in reader:
                reason = f"{family} has pipe tables disabled"
            else:
                continue
            reasons.append((offset + separator + 1, header_line, reason))
        if family == "gfm":
            for index in sorted(grids):
                if index - 1 not in grids and _grid_end(lines, index) is not None:
                    line = offset + index + 1
                    reasons.append((line, line, "gfm does not read grid tables"))
    return [(line, start, f"looks like a table but was not read as one ({reason})")
            for line, start, reason in sorted(reasons)]


def table_colons(path, metadata_files) -> str:
    value = core.first_pdfmd_option(path, list(metadata_files), "table-colons")
    mode = "ignore" if value is None else str(value).strip().casefold()
    if mode not in ("ignore", "count"):
        raise UsageError(f"pdfmd-options table-colons: {value!r} is not one of ignore, count")
    return mode


def table_repair(path, metadata_files) -> str:
    value = core.TABLE_REPAIR_CLI or core.first_pdfmd_option(path, list(metadata_files), "table-repair")
    mode = "pandoc" if value is None else str(value).strip().casefold()
    if mode not in REPAIR_MODES:
        raise UsageError(f"pdfmd-options table-repair: {value!r} is not one of {', '.join(REPAIR_MODES)}")
    return mode


def caption_options(lines: list[str], start: int, end: int) -> dict[str, str]:
    caption, _ = _caption(lines, start, end)
    return parse_attributes(caption_parts(caption)[2])[2]


def ignore_colons(separator: str) -> str:
    """Encode the dash-only ratios in the cell lengths Pandoc counts, including colons."""
    cells = list(re.finditer(r":?-+:?", separator))
    dashes = [cell[0].count("-") for cell in cells]
    colons = [cell[0].count(":") for cell in cells]
    if all(mark * dashes[0] == colons[0] * count for count, mark in zip(dashes, colons)):
        return separator
    divisor = gcd(*dashes)
    ratios = [count // divisor for count in dashes]
    scale = max(mark // ratio + 1 for ratio, mark in zip(ratios, colons))
    replacements = []
    for cell, ratio, marks in zip(cells, ratios, colons):
        count = scale * ratio - marks
        replacements.append(re.sub(r"-+", "-" * count, cell[0]))
    encoded = iter(replacements)
    return re.sub(r":?-+:?", lambda _: next(encoded), separator)


def pandoc_column_limit(options, cwd) -> int:
    """Use the reader's column limit, including explicit Pandoc defaults."""
    from pdfmd_config.pandoc_defaults import defaults_value, option_values

    explicit = option_values(options, "--columns")
    try:
        value = explicit[-1] if explicit else defaults_value("columns", options, cwd)
        if type(value) is int or isinstance(value, str):
            limit = int(value)
            if limit > 0:
                return limit
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass  # Pandoc reports invalid arguments itself.
    return PANDOC_COLUMNS


def normalise_separators(text: str, *, colons: str | None = None, reader: str | None = None,
                         columns: int = PANDOC_COLUMNS) -> tuple[str, list[int]]:
    """Return the prepared text and the one-based lines of changed separators."""
    if not SUSPECT.search(text):
        return text, []
    rewritten = text.split("\n")
    changed = []
    for offset, lines, visible, prefixes in pipe_contexts(text, reader):
        for start, end, index in pipe_blocks(visible, grid_lines(visible)):
            if index != start + 1 or not (fixed := normal_separator(lines[index])):
                continue
            if fixed != lines[index]:
                changed.append(offset + index + 1)
            if colons is not None and ":" in fixed:
                if caption_options(lines, start, end).get("table-colons", colons).strip().casefold() == "ignore":
                    encoded = ignore_colons(fixed)
                    if len(encoded.rstrip()) <= columns or any(len(row.rstrip()) > columns for row in lines[start:end]):
                        fixed = encoded
            rewritten[offset + index] = prefixes[index] + fixed
    return "\n".join(rewritten), changed


def render_row(line: str, cells: list[str], separator: bool) -> str:
    indent = re.match(r"[ \t]*", line)[0]
    ending = "\r" if line.endswith("\r") else ""
    inner = "|".join(cells) if separator else " " + " | ".join(cells) + " "
    return f"{indent}|{inner}|{ending}"


def repair_pipe_tables(text: str, mode: str, *, reader: str | None = None,
                       insertions: list[int] | None = None) -> tuple[str, list[tuple[int, str, str]]]:
    """Fit pipe rows to the header or widest row. In pandoc mode leave the bytes as received."""
    if "|" not in text:
        return text, []
    fixed = text.split("\n")
    notices = []
    for offset, lines, visible, prefixes in pipe_contexts(text, reader):
        for start, end, separator in pipe_blocks(visible, grid_lines(visible)):
            rows = {index: split_row(lines[index]) for index in range(start, end)}
            if mode == "pandoc":
                if separator == start + 1 and len(rows[start]) == len(rows[separator]):
                    count = len(rows[start])
                    for index in range(separator + 1, end):
                        found = len(rows[index])
                        if found != count:
                            action = "pad" if found < count else "cut"
                            notices.append((offset + index + 1, "table-mismatch", f"Pandoc can {action} a row with {found} cells to {count}"))
                continue
            if separator is None and len({len(cells) for cells in rows.values()}) != 1:
                continue
            if separator == start and end == start + 1:
                continue
            count = len(rows[start]) if mode == "header" else max(map(len, rows.values()))
            for index, cells in rows.items():
                is_separator = index == separator
                found = len(cells)
                bare = lines[index].strip()
                if found != count:
                    action = "padded" if found < count else "cut"
                    notices.append((offset + index + 1, "table-mismatch", f"{action} the {'separator' if is_separator else 'row'} from {found} cells to {count}"))
                elif not bare.startswith("|") or not bare.endswith("|") or bare.endswith(r"\|"):
                    notices.append((offset + index + 1, "table-repair", "normalised the row's outer pipes"))
                else:
                    continue
                fill = "---" if is_separator else ""
                fixed[offset + index] = prefixes[index] + render_row(lines[index], cells[:count] + [fill] * max(0, count - found), is_separator)
            if insertions is not None and (separator is None or separator == start):
                insertions.append(offset + start)  # the original line that owns the new row
            if separator is None:
                fixed[offset + start] += "\n" + prefixes[start] + render_row(lines[start], ["---"] * count, True)
                notices.append((offset + start + 1, "table-repair", "inserted a separator below the header"))
            elif separator == start:
                fixed[offset + start] = (prefixes[start] + render_row(lines[start], [""] * count, False)
                                         + "\n" + fixed[offset + start])
                notices.append((offset + start + 1, "table-repair", "inserted an empty header above the separator"))
    return "\n".join(fixed), sorted(notices, key=lambda notice: notice[0])


def table_source(text: str, label: str, *, colons: str | None = "ignore", reader: str | None = None,
                 repair: str = "pandoc", source=None, columns: int = PANDOC_COLUMNS,
                 insertions: list[int] | None = None, report=True) -> str:
    if reader_family(reader) not in MARKDOWN_READERS or "|" not in text:
        return text
    if report:
        for line, _, reason in unparsed_tables(text, reader):
            emit("warning", "table-unparsed", f"WARN  table-unparsed: {label}, line {line}: {reason}", source=source, line=line)
    fixed, changes = normalise_separators(text, reader=reader)
    if report:
        for line in changes:
            emit("warning", "table-separator", f"WARN  table-separator: {label}, line {line}: normalised the pipe-table separator",
                 source=source, line=line)
    fixed, notices = repair_pipe_tables(fixed, repair, reader=reader, insertions=insertions)
    if report:
        for line, code, reason in notices:
            emit("warning", "table-mismatch" if code == "table-mismatch" else "table-repair", f"WARN  table-repair: {label}, line {line}: {reason}", source=source, line=line)
    if colons is not None and ":" in fixed:
        fixed, _ = normalise_separators(fixed, colons=colons, reader=reader, columns=columns)
    return fixed
