"""Expand calculator templates in Markdown before Pandoc. No expression language here."""

from __future__ import annotations

import csv
import io
import re
import sys
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

from pdfmd_base import UsageError, core
from pdfmd_log import emit

from . import calc_is_off


OPEN = re.compile(r'^(\s*)(:{3,})[ \t]*\{[ \t]*\.calc-each(?=[ \t}]|$)')
ATTRIBUTE = re.compile(r'[ \t]+(data|where|skip|map)="([^"]+)"')
COLUMN = re.compile(r'(?<!\\)\{([\w][\w .-]*)\}')
RESERVED = {"ans", "subs", "nosubs", "exp"}
NUMBER = re.compile(r'([+-]?)([0-9]*)(?:\.([0-9]*))?([eE][+-]?[0-9]+)?')
LOCATIONS = ContextVar("calc_each_locations", default=())


def read_rows(document, filename):
    """Use the Python counterpart of csv_table.lua, including its delimiter inference."""
    root = document.resolve().parent
    path = (root / filename).resolve()
    if (Path(filename).is_absolute() or not path.is_relative_to(root)
            or ".git" in path.relative_to(root).parts or path.suffix.lower() not in (".csv", ".tsv", ".tab")):
        raise ValueError("data must name a CSV or TSV file inside the document folder")
    if not path.is_file():
        raise ValueError(f"no such CSV file {filename!r}")
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=core.csv_guess_delimiter(text, filename), strict=True)
    rows = []
    widths = {}
    header = None
    for fields in reader:
        if not fields:
            continue
        fields = [field.strip() for field in fields]
        if header is None:
            if not all(fields) or len(set(fields)) != len(fields):
                raise ValueError("column names must be non-empty and distinct")
            header = fields
            continue
        if len(fields) != len(header):
            raise ValueError(f"CSV line {reader.line_num} has {len(fields)} cells, expected {len(header)}")
        row = dict(zip(header, fields))
        rows.append((reader.line_num, row))
        for name, value in row.items():
            if match := NUMBER.fullmatch(value):
                widths[name] = max(widths.get(name, 0), len(match[3] or ""))
    if not header:
        raise ValueError("no column names")
    return header, rows, widths


def display(value, width):
    """Pad the decimal part as text so long readings and trailing zeroes survive."""
    match = NUMBER.fullmatch(value)
    if not match or not (match[2] or match[3]):
        # A quoted newline must never start another Markdown block.
        return " ".join(value.splitlines())
    sign, whole, fraction, exponent = match.groups()
    decimals = "." + (fraction or "").ljust(width, "0") if width else ""
    return sign + (whole or "0") + decimals + (exponent or "")


def attributes(line, start):
    values, columns = {}, {}
    while match := ATTRIBUTE.match(line, start):
        key, value = match.groups()
        if key in values:
            break
        values[key], columns[key] = value, match.start(2) + 1
        start = match.end()
    if line[start:].strip() != "}" or "data" not in values:
        raise ValueError(start + 1, 'expected data="file.csv" and optional where, skip or map, each once')
    where, aliases = None, {}
    for key in ("where", "map"):
        if key not in values:
            continue
        for item in values[key].split(",") if key == "map" else [values[key]]:
            left, sep, right = item.partition("=")
            if not sep or not left or not right:
                raise ValueError(columns[key], f"expected {key}=" + ('"column=value"' if key == "where" else '"alias=column"'))
            if key == "where":
                where = left, right
            elif not re.fullmatch(r"[A-Za-z_]\w*", left) or left in aliases or left in RESERVED:
                raise ValueError(columns[key], f"invalid or repeated alias {left!r}")
            else:
                aliases[left] = right
    return values, columns, where, aliases


def expand(text, source, document, metadata, *, locations=None, reader=None, quiet=False):
    if "calc-each" not in text.lower() or calc_is_off(document, metadata):
        return text
    masked = core.block_comment_source(text, source, metadata)
    visible = core.deferred("pdfmd_tables.prepass", "visible_lines")(masked, reader, container_fences=True)
    lines = text.split("\n")
    out = []

    def position(index, column):
        return f"{core.display_path(source)}, line {index + 1}, column {column}"

    def warn(index, column, message):
        if not quiet:
            emit("warning", "calc-each", f"WARN  calc-each: {position(index, column)}: {message}",
                 file=sys.stderr, source=source, line=index + 1)

    i = 0
    while i < len(lines):
        opening = OPEN.match(visible[i])
        if not opening:
            if re.match(r"^\s*:{3,}\s*(?:\{\s*\.)?calc-each\b", visible[i], re.I):
                warn(i, lines[i].lower().index("calc-each") + 1, 'expected ::: {.calc-each data="file.csv"}')
            out.append(lines[i])
            i += 1
            continue
        indent, fence = opening.groups()
        end = i + 1
        while end < len(lines) and not re.fullmatch(r"\s*:{3,}\s*", visible[end]):
            end += 1
        if end == len(lines):
            warn(i, opening.start(2) + 1, "no closing :::")
            out.extend(lines[i:])
            break
        try:
            values, columns, where, aliases = attributes(lines[i], opening.end())
        except ValueError as error:
            warn(i, *error.args)
            out.extend(lines[i:end + 1])
            i = end + 1
            continue
        try:
            header, rows, widths = read_rows(document, values["data"])
        except (OSError, ValueError, RuntimeError, csv.Error) as error:
            raise UsageError(f"{position(i, columns['data'])}: calc-each: {values['data']}: {error}") from error

        def require(name, index, column):
            if name not in header:
                raise UsageError(f"{position(index, column)}: calc-each: unknown {{{name}}}, columns: {', '.join(header)}")

        if where:
            require(where[0], i, columns["where"])
        for name in aliases.values():
            require(name, i, columns["map"])
        template = []
        for j in range(i + 1, end):
            fields = []
            for miss in re.finditer(r"(?<!\\)\{[\w .-]*(?=\{|$)", lines[j]):
                warn(j, miss.start() + 1, "unclosed placeholder")
            for marker in COLUMN.finditer(lines[j]):
                if marker[1] in RESERVED:
                    continue
                key = aliases.get(marker[1], marker[1])
                require(key, j, marker.start() + 1)
                fields.append((marker, key))
            template.append((j, fields))
        if not any(fields for _, fields in template):
            warn(i, opening.start(2) + 1, "template has no placeholders")
        matched = False
        for record, row in rows:
            if (where and row[where[0]] != where[1]) or values.get("skip") in row.values():
                continue
            if matched:
                out.append("")
            matched = True
            out.append(indent + fence + " calc")
            for j, fields in template:
                parts, start = [], 0
                for marker, key in fields:
                    value = row[key]
                    if not value:
                        warn(j, marker.start() + 1, f"empty {{{key}}} on CSV line {record}")
                    parts.extend((lines[j][start:marker.start()], display(value, widths.get(key, 0))))
                    start = marker.end()
                line = "".join(parts) + lines[j][start:]
                out.append(line)
                if locations is not None:
                    locations.append((source, j + 1, len(line) - len(line.lstrip()) + 1, " ".join(line.split())))
            out.append(lines[end])
        if not matched:
            warn(i, columns.get("where", columns["data"]), "matched 0 rows")
        i = end + 1
    return "\n".join(out)


@contextmanager
def inputs(prepared, originals, document, metadata, *, reader=None, seed=False):
    """Use only the prepared copies. The native route and the author's files stay intact."""
    locations, files = [], []
    with ExitStack() as stack:
        folder = None
        for path, original in zip(prepared, originals):
            if original.suffix.lower() in core.MARKDOWN_LIKE_SUFFIXES:
                text = core.read_text_best_effort(path)
                result = expand(text, original, document, metadata, locations=locations, reader=reader, quiet=seed)
                if result != text:
                    if folder is None:
                        folder = Path(stack.enter_context(TemporaryDirectory(prefix="pdfmd-each-")))
                    path = folder / f"{len(files)}-{original.name}"
                    path.write_text(result, encoding="utf-8")
            files.append(path)
        token = LOCATIONS.set(locations)
        try:
            yield files
        finally:
            LOCATIONS.reset(token)


def locate(message):
    """Pandoc gives the calculator the text of the statement, without source locations."""
    if LOCATIONS.get() and (match := re.search(r"`(.*?)`", message)):
        key = " ".join(match[1].split())
        for path, line, column, text in LOCATIONS.get():
            if key and key in text:
                return f"{message} ({core.display_path(path)}, line {line}, column {column})", path, line
    return message, None, None


def preview(args):
    if len(args.path or []) != 1 or not args.path[0].is_file():
        raise UsageError("--expand-calc needs one Markdown file")
    source = args.path[0]
    if source.suffix.lower() not in core.MARKDOWN_LIKE_SUFFIXES:
        raise UsageError("--expand-calc needs a Markdown file")
    metadata = core.scaffold_metadata_files(source, args.metadata_file)
    text = source.read_text(encoding="utf-8-sig")
    sys.stdout.write(expand(text, source, source, metadata, reader=args.from_format))
    return 0
