"""Tables to `.csv` blocks (extract) and back (expand)."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from . import sheets
from .scan import CsvBlock, FoundTable, caption_parts, find_csv_blocks, find_tables

from pdfmd_base import pandoc_run

DEFAULT_ROWS, DEFAULT_COLUMNS = 10, 7                   # the caps a `.csv` block applies unless `rows=`/`cols=` say
SEPARATOR_CELL_RE = re.compile(r"^\s*:?-+:?\s*$")
ALIGN_LETTERS = {"left": "l", "center": "c", "right": "r", "default": "d"}
ALIGN_NAMES = {"l": "left", "left": "left", "c": "center", "center": "center", "centre": "center", "r": "right",
               "right": "right", "d": "default", "default": "default"}
DELIMITER_NAMES = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|", "space": " ", "colon": ":"}
INLINE_FORMS = ("external", "inline")


class TablesError(Exception):
    """A request pdfmd cannot carry out; the message says what to change."""


@dataclass
class Extracted:
    text: str
    files: dict[str, str] = field(default_factory=dict)       # path (as written in file=) -> its CSV
    report: list[str] = field(default_factory=list)
    changed: int = 0


# ---- Pandoc reads the three table kinds that are not pipe tables ------------------------------------------------

def _run(command: list[str], text: str) -> str:
    done = pandoc_run(command, input=text, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise TablesError(done.stderr.strip() or f"{command[0]} failed")
    return done.stdout


def read_with_pandoc(table: FoundTable, pandoc: str) -> None:
    """Fill `table` from Pandoc's own reading: its header, rows, alignments and widths, or say why it cannot be CSV."""
    try:
        document = json.loads(_run([pandoc, "-f", "markdown", "-t", "json"], "\n".join(table.lines) + "\n"))
    except (TablesError, ValueError) as error:
        table.problem = f"Pandoc could not read it ({error})"
        return
    node = next((block for block in document["blocks"] if block["t"] == "Table"), None)
    if node is None:
        table.problem = "Pandoc does not read it as a table"
        return
    _, _, colspecs, head, bodies, _foot = node["c"]
    table.aligns = [spec[0]["t"].replace("Align", "").lower() for spec in colspecs]
    widths = [spec[1]["c"] if spec[1]["t"] == "ColWidth" else None for spec in colspecs]
    table.widths = widths if all(width is not None for width in widths) else None
    if not head[1]:
        table.problem = "it has no header row (a CSV block always has one)"
        return
    node["c"][1] = [None, []]                             # the caption is read separately
    document["blocks"] = [node]
    written = _run([pandoc, "-f", "json", "-t", "markdown+pipe_tables-simple_tables-multiline_tables-grid_tables",
                    "--columns=100000", "--wrap=none"], json.dumps(document))
    found = find_tables(written)
    if len(found) != 1 or found[0].kind != "pipe" or found[0].end - found[0].start < 3 or len(bodies) != 1:
        table.problem = "its cells hold more than one line of text (lists, paragraphs, code) or span rows/columns"
        return
    table.header, table.rows = found[0].header, found[0].rows
    width = len(table.aligns)
    if len(table.header) != width or any(len(row) != width for row in table.rows):
        table.problem = "its rows do not all have the same number of cells"


# ---- extract ---------------------------------------------------------------------------------------------------

def csv_text(header: list[str], rows: list[list[str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def slug(caption: str | None) -> str:
    """A file name from a caption: words only, lower case, at most 40 characters."""
    text = caption_parts(caption)[0]
    text = re.sub(r"[`*_$~^\\\[\]<>]|\{[^}]*\}", " ", text)
    text = unicodedata.normalize("NFKC", text).lower()
    words = re.findall(r"[^\W_]+", text)
    name = "-".join(words)[:40].strip("-")
    return name


def quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _first_row_is_separator(rows: list[list[str]]) -> bool:
    return bool(rows) and all(SEPARATOR_CELL_RE.match(cell) for cell in rows[0])


def _width_text(widths: list[float]) -> str:
    return ",".join(f"{width * 100:.4g}%" for width in widths)


def _attributes(table: FoundTable, file_name: str | None) -> tuple[str, bool]:
    """The `{.csv ...}` attribute text, and whether the caption has to follow the block as a paragraph."""
    parts = [".csv"]
    if file_name:
        parts.append(f"file={quoted(file_name)}")
    caption_below = False
    if table.caption:
        if '"' in table.caption or "\\" in table.caption or "\n" in table.caption:
            caption_below = True
        else:
            parts.append(f"caption={quoted(table.caption)}")
    if any(align != "default" for align in table.aligns):
        parts.append(f"align={quoted(''.join(ALIGN_LETTERS[align] for align in table.aligns))}")
    if table.widths:
        parts.append(f"widths={quoted(_width_text(table.widths))}")
    if len(table.rows) > DEFAULT_ROWS:
        parts.append("rows=all")
    if len(table.header) > DEFAULT_COLUMNS:
        parts.append("cols=all")
    if _first_row_is_separator(table.rows):
        parts.append("separator=none")
    return " ".join(parts), caption_below


def block_lines(table: FoundTable, data: str, file_name: str | None, indent: str = "") -> list[str]:
    attributes, caption_below = _attributes(table, file_name)
    lines = [f"{indent}::: {{{attributes}}}"]
    if not file_name:
        longest = max([len(run) for run in re.findall(r"`+", data)] + [2])
        fence = "`" * (longest + 1)
        lines += [f"{indent}{fence}", *[f"{indent}{row}" for row in data.rstrip("\n").split("\n")], f"{indent}{fence}"]
    lines.append(f"{indent}:::")
    if caption_below and table.caption:
        lines += ["", f"{indent}: {table.caption}"]
    return lines


def choose_names(tables: list[FoundTable], given: list[str] | None, prefix: str = "",
                 numbers: list[int] | None = None) -> list[str]:
    if given is not None:
        if len(given) != len(tables):
            raise TablesError(f"{len(given)} name{'' if len(given) == 1 else 's'} given for {len(tables)} "
                              f"table{'' if len(tables) == 1 else 's'} in the document; give one name per table, "
                              "in the order they appear")
        clean = [re.sub(r"\.csv$", "", name.strip(), flags=re.I) for name in given]
        if any(not name or re.search(r"[\\/]", name) for name in clean):
            raise TablesError("a table name is a file name without a folder: " + ", ".join(given))
        if len(set(clean)) != len(clean):
            raise TablesError("two tables were given the same name")
        return clean
    names: list[str] = []
    for position, table in zip(numbers or range(1, len(tables) + 1), tables):
        name = slug(table.caption) or f"{prefix}table{position}"
        base, counter = name, 2
        while name in names:
            name, counter = f"{base}-{counter}", counter + 1
        names.append(name)
    return names


def extract(text: str, base_dir: Path, *, pandoc: str | None, names: list[str] | None = None,
            directory: str = "tables", inline: bool = False, reader: str = "markdown",
            pandoc_version: tuple | None = None, inline_csv: bool = False, prefix: str = "",
            only: set[int] | None = None) -> Extracted:
    """Every table of `text` as a `.csv` block: the data in `directory` beside the document (`file=`), or inside
    the block with `inline`. Tables that cannot be written as CSV are left as they are, with the reason.
    `reader` is the Pandoc reader the document is built with: gfm and commonmark read pipe tables only, so a grid
    or simple table is plain text there and is not touched. A table with `<!-- pdfmd: ignore -->` above it or under its
    caption is left as it is. With `inline_csv` the `.csv` blocks that hold their data inside get it moved to a file too.
    `only` (1-based positions among the document's tables) leaves every other table as it is; `names` then name
    just the chosen ones."""
    tables = find_tables(text)
    plain_text = 0
    if reader.casefold().startswith(("gfm", "commonmark")):
        plain_text = sum(1 for table in tables if table.kind != "pipe")
        tables = [table for table in tables if table.kind == "pipe"]
        document_lines = text.split("\n")
        for table in tables:                    # no table_captions in these readers: a `: text` line is a paragraph
            below = next((line for line in document_lines[table.end:table.end + 2] if line.strip()), "")
            if table.caption is not None or below.startswith(": "):       # ... which a CSV block would take as its caption
                table.problem = (f"the `: ` line under it is a paragraph in {reader.split('+')[0]} but a caption to a CSV "
                                 "block (add YAML front matter, or --from markdown, to make it one)")
            table.caption, table.span = None, (table.start, table.end)
    result = Extracted(text)
    if plain_text:
        result.report.append(f"NOTE  {plain_text} grid/simple table{'' if plain_text == 1 else 's'} left as they are: "
                             f"the reader this document is built with ({reader.split('+')[0]}) does not read them as tables "
                             "(add YAML front matter, or --from markdown, to make them tables)")
    if not tables and not inline_csv:
        result.report.append("no tables found")
        return result
    wanted = [index for index in range(len(tables)) if only is None or index + 1 in only]
    if only and max(only) > len(tables):
        result.report.append(f"NOTE  table {max(only)} was asked for, but the document has {len(tables)}")
    names_by_index = dict(zip(wanted, choose_names([tables[index] for index in wanted], names, prefix,
                                                   [index + 1 for index in wanted]))) if tables else {}
    chosen = [names_by_index.get(index, "") for index in range(len(tables))]
    lines = text.split("\n")
    used: dict[str, str] = {}
    for position in range(len(tables) - 1, -1, -1):
        table, name = tables[position], chosen[position]
        if position not in names_by_index:
            continue
        if table.ignored:
            table.problem = "marked <!-- pdfmd: ignore -->"
        label = f"table {position + 1}" + (f" ({name})" if names or table.caption else "")
        if table.kind != "pipe":
            if pandoc is None:
                table.problem = f"{table.kind} tables need Pandoc to be read"
            else:
                read_with_pandoc(table, pandoc)
        elif not table.header:
            table.problem = "it has no header"
        if (not table.problem and pandoc_version and pandoc_version < (3, 8, 2) and table.caption
                and caption_parts(table.caption)[2]):
            table.problem = (f"its caption carries attributes ({{{caption_parts(table.caption)[2]}}}) and Pandoc "
                             f"{'.'.join(map(str, pandoc_version))} reads them as text, not as the table's (3.8.2 and later "
                             "do), so the change could not be checked; use a newer Pandoc to extract it")
        if table.problem:
            result.report.insert(0, f"SKIP  {label}: {table.problem}")
            continue
        data = csv_text(table.header, table.rows)
        file_name = None
        if not inline:
            file_name = f"{directory.rstrip('/')}/{name}.csv"
            target = base_dir / file_name
            counter = 2
            while (file_name in used and used[file_name] != data) or \
                    (target.exists() and target.read_text(encoding="utf-8") != data):
                if names is not None:
                    raise TablesError(f"{file_name} already exists and holds something else; choose another name")
                file_name = f"{directory.rstrip('/')}/{name}-{counter}.csv"
                target = base_dir / file_name
                counter += 1
            used[file_name] = data
            result.files[file_name] = data
        indent = re.match(r" *", lines[table.start]).group(0) if table.kind == "pipe" else ""
        lines[table.span[0]:table.span[1]] = block_lines(table, data, file_name, indent)
        result.report.insert(0, f"{'EXTRACT' if file_name else 'INLINE '}  {label}: " +
                             (file_name if file_name else f"{len(table.rows)} rows, inside the document"))
        result.changed += 1
    result.text = "\n".join(lines)
    result.files = dict(reversed(list(result.files.items())))     # in the order of the tables
    if inline_csv:
        _extract_inline_csv(result, base_dir, directory, used)
    return result


def _extract_inline_csv(result: Extracted, base_dir: Path, directory: str, used: dict[str, str]) -> None:
    """The `.csv` blocks of result.text that hold their data inside: the data goes to `directory/NAME.csv` (NAME from the
    block's caption or identifier, else csv<position>) and the block names the file. Its other attributes stay."""
    blocks = [block for block in find_csv_blocks(result.text) if block.data is not None]
    if not blocks:
        result.report.append("no inline .csv blocks found")
        return
    lines = result.text.split("\n")
    taken = set(used)
    plan = []
    for position, block in enumerate(blocks, 1):
        base = (slug(block.attributes.get("caption", "")) or slug(block.identifier.split(":")[-1])
                or f"csv{position}")
        plan.append(base)
    for position in range(len(blocks) - 1, -1, -1):
        block, base = blocks[position], plan[position]
        label = f"csv block {position + 1}" + (f" ({base})" if not base.startswith("csv") else "")
        if block.ignored:
            result.report.insert(0, f"SKIP  {label}: marked <!-- pdfmd: ignore -->")
            continue
        data = block.data.rstrip("\n") + "\n"
        name, counter = base, 2
        ending = "tsv" if "tsv" in block.classes else "csv"
        file_name = f"{directory.rstrip('/')}/{name}.{ending}"
        while (file_name in taken and used.get(file_name) != data) or \
                ((base_dir / file_name).exists() and (base_dir / file_name).read_text(encoding="utf-8") != data):
            name, counter = f"{base}-{counter}", counter + 1
            file_name = f"{directory.rstrip('/')}/{name}.{ending}"
        taken.add(file_name)
        used[file_name] = data
        result.files[file_name] = data
        opener = f"{block.indent}::: {{{block.attribute_text} file=\"{file_name}\"}}"
        lines[block.start:block.end] = [opener, f"{block.indent}:::"]
        result.report.insert(0, f"EXTRACT  {label}: {file_name}")
        result.changed += 1
    result.text = "\n".join(lines)


# ---- expand ----------------------------------------------------------------------------------------------------

def read_csv_data(block: CsvBlock, base_dir: Path) -> tuple[str, str]:
    """(the text, where it came from) of a `.csv` block's data."""
    name = block.attributes.get("file")
    if name and sheets.is_spreadsheet(name):
        try:
            return sheets.to_csv(base_dir / name, block.attributes.get("sheet") or None), name
        except (OSError, sheets.SheetError) as error:
            raise TablesError(f"cannot read {name}: {error}")
    if name:
        try:
            return (base_dir / name).read_text(encoding="utf-8-sig"), name
        except OSError as error:
            raise TablesError(f"cannot read {name}: {error.strerror or error}")
    if block.data is None:
        raise TablesError("a .csv block with neither file= nor data")
    return block.data, "inline data"


def guess_delimiter(text: str, name: str | None) -> str:
    if name and name.lower().endswith(".tsv"):
        return "\t"
    first = text.splitlines()[0] if text.strip() else ""
    best, best_count = ",", 0
    for candidate in (",", ";", "\t", "|"):
        count, in_quotes = 0, False
        for char in first:
            if char == '"':
                in_quotes = not in_quotes
            elif char == candidate and not in_quotes:
                count += 1
        if count > best_count:
            best, best_count = candidate, count
    return best


def csv_widths(words: list[str], header: list[str], rows: list[list[str]]) -> list[float] | None:
    """Explicit widths as fractions, matching the CSV Lua filter."""
    given = words[:len(header)]
    try:
        fixed = {index: float(word.removesuffix("%")) for index, word in enumerate(given) if word != "*"}
    except ValueError:
        return None
    if not words or any(not math.isfinite(width) or width <= 0 for width in fixed.values()):
        return None
    free = {index: max(1, len(cell), max((len(row[index]) for row in rows), default=0))
            for index, cell in enumerate(header) if index not in fixed}
    total = sum(fixed.values())
    percent = all(given[index].endswith("%") for index in fixed)
    if percent and free and total < 100:
        room, weight = 100 - total, sum(free.values())
        free = {index: size * room / weight for index, size in free.items()}
    widths = {**fixed, **free}
    divisor = 100 if percent and (total < 100 or (not free and total <= 100.5)) else sum(widths.values())
    if not math.isfinite(divisor):
        largest = max(widths.values())
        widths = {index: width / largest for index, width in widths.items()}
        divisor = sum(widths.values())
    return [widths[index] / divisor for index in range(len(header))]


def unread_widths(value: str) -> str | None:
    """What to say about a widths= that csv_widths could not use, in the words of the CSV Lua filter."""
    word = value.strip().lower()
    if not re.search(r"[^,\s]", word) or word == "auto":
        return None
    if word in ("keep", "force"):
        return (f'widths="{word}" is ignored on a .csv block, where widths= is a list of sizes; '
                f"write {{widths={word}}} at the end of its caption")
    return f'widths="{value}" is ignored; give numbers or percentages, as in widths="3,2,1" or widths="30%,*"'


def block_table(block: CsvBlock, base_dir: Path, report: list[str] | None = None
                ) -> tuple[list[str], list[list[str]], list[str], list[float] | None]:
    """(header, rows, alignments, widths) of a `.csv` block, as the Lua filter reads them (all rows, no caps)."""
    text, origin = read_csv_data(block, base_dir)
    delimiter = block.attributes.get("delimiter")
    delimiter = DELIMITER_NAMES.get(delimiter.lower(), delimiter[:1]) if delimiter and delimiter.lower() != "auto" else \
        guess_delimiter(text, block.attributes.get("file"))
    rows = [row for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter) if row]
    if not rows:
        raise TablesError(f"{origin} holds no data")
    columns = max(len(row) for row in rows)
    rows = [(row + [""] * columns)[:columns] for row in rows]
    has_header = block.attributes.get("header") != "false"
    header = rows.pop(0) if has_header else [f"Column {n}" for n in range(1, columns + 1)]
    aligns: list[str] | None = None
    widths: list[float] | None = None
    if has_header and rows and block.attributes.get("separator", "auto").lower() not in ("none", "false") \
            and all(SEPARATOR_CELL_RE.match(cell) for cell in rows[0]):
        separator = rows.pop(0)
        aligns = []
        counts = []
        for cell in separator:
            cell = cell.strip()
            left, right = cell.startswith(":"), cell.endswith(":")
            aligns.append("center" if left and right else "left" if left else "right" if right else "default")
            counts.append(len(cell))
        if len(set(counts)) > 1:
            widths = [count / sum(counts) for count in counts]
    given = block.attributes.get("align")
    if given:
        if re.fullmatch(r"[lcrdLCRD]+", given):
            aligns = [ALIGN_NAMES[letter] for letter in given.lower()]
        else:
            aligns = [ALIGN_NAMES.get(word, "default") for word in re.split(r"[,\s]+", given.lower()) if word]
    words = re.findall(r"[^,\s]+", block.attributes.get("widths", ""))
    own_widths = csv_widths(words, header, rows)
    if own_widths:
        widths = own_widths
        if report is not None and len(words) != columns:
            report.append(f"WARN  {origin}: CSV widths: repaired {len(words)} widths for {columns} columns")
    elif report is not None and (unread := unread_widths(block.attributes.get("widths", ""))):
        report.append(f"WARN  {origin}: {unread}")
    aligns = ((aligns or []) + ["default"] * columns)[:columns]
    if widths and len(widths) != columns:
        widths = None
    return header, rows, aligns, widths


def pipe_table(header: list[str], rows: list[list[str]], aligns: list[str], widths: list[float] | None) -> list[str]:
    def cell(value: str) -> str:
        return value.replace("\r", "").replace("\n", " ").replace("|", "\\|")

    if widths:
        smallest = min(widths)
        counts = [max(3, round(width / smallest * 3)) for width in widths]
    else:
        counts = [3] * len(header)
    marks = []
    for align, count in zip(aligns, counts):
        colons = {"left": 1, "right": 1, "center": 2}.get(align, 0)
        dashes = "-" * max(1, count - colons)
        marks.append({"left": ":" + dashes, "right": dashes + ":", "center": ":" + dashes + ":"}.get(align, dashes))
    lines = ["| " + " | ".join(cell(value) for value in header) + " |", "|" + "|".join(marks) + "|"]
    lines += ["| " + " | ".join(cell(value) for value in row) + " |" for row in rows]
    return lines


def expand(text: str, base_dir: Path) -> Extracted:
    """Every `.csv` block of `text` as a pipe table (all its rows: the block's `rows=`/`cols=` caps are not
    applied), with its `caption=` as the `: caption` line under the table."""
    blocks = find_csv_blocks(text)
    result = Extracted(text)
    if not blocks:
        result.report.append("no .csv blocks found")
        return result
    lines = text.split("\n")
    for position in range(len(blocks) - 1, -1, -1):
        block = blocks[position]
        label = f"block {position + 1}"
        if block.ignored:
            result.report.insert(0, f"SKIP  {label}: marked <!-- pdfmd: ignore -->")
            continue
        notes: list[str] = []
        try:
            header, rows, aligns, widths = block_table(block, base_dir, notes)
        except TablesError as error:
            result.report.insert(0, f"SKIP  {label}: {error}")
            continue
        new = [block.indent + line if line else line for line in pipe_table(header, rows, aligns, widths)]
        caption = block.attributes.get("caption")
        if caption:
            new += ["", f"{block.indent}: {caption}"]
        elif block.identifier:
            new += ["", f"{block.indent}: {{#{block.identifier}}}"]
        if widths:
            percentages = " ".join(f"{(Decimal(str(width)) * 100).normalize():f}%" for width in widths)
            new += ["", f'{block.indent}{{widths="{percentages}"}}']
        lines[block.start:block.end] = new
        origin = block.attributes.get("file", "inline data")
        result.report[:0] = [*notes, f"EXPAND  {label}: {origin} -> {len(rows)} rows"]
        result.changed += 1
    result.text = "\n".join(lines)
    return result
