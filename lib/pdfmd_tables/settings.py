"""Moved out of pdfmd.py in phase 2 of the split (SPLIT.md, `pdfmd_tables.settings`). pdfmd's own helpers, settings and
state are read as `core.X` when the code runs (`core` is pdfmd: lib/pdfmd_base), never imported."""

from __future__ import annotations

import functools
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator

from pdfmd_base import UsageError, core
from pdfmd_log import emit


# Used for LaTeX balancing and to restore writer-default widths in other builds.
# Pandoc's LaTeX writer only wraps pipe-table cells when every column has an
# explicit width; a table with none (ColWidth "default" -- what gfm's reader
# always produces, see resolve_from_format()) instead gets plain unwrapped
# `l`/`c`/`r` columns, so a long cell just runs past the page margin instead
# of breaking. This filter leaves any table that already has explicit widths
# alone, and for one that doesn't AND whose content is actually wide enough
# to risk overflowing the page, sizes each column proportionally to its
# longest cell's text length (spreading a spanning cell's length evenly
# across the columns it covers) instead of Pandoc's own default-`markdown`
# behaviour of forcing every column to the same equal fraction regardless of
# content -- see resolve_from_format()'s docstring for why that's also worth
# avoiding. A floor keeps a column with only short labels from collapsing to
# unreadable thinness next to a verbose neighbor.
#
# BUG, found and fixed 2026-09-16 (the author, via a nulabreport/QCA report): this
# used to fire on EVERY table with any default-width column, regardless of
# whether the table's own content came anywhere near overflowing -- a short
# 4-column numeric table ("Sample #" / four-digit masses / a percentage) got
# stretched across the FULL page width for no reason, fighting a downstream
# package Lua filter (nulabreport.lua) that deliberately sizes such a table
# to its natural content width instead. The intent (see the paragraph above,
# unchanged) was always "rescue a table that would otherwise overflow," not
# "give every unwidthed table an opinion" -- this was never meant to fire on
# a table that already fits comfortably. Fixed with a real, if approximate,
# overflow check: estimate the table's natural width by summing each column's
# longest-cell character count and comparing against the number of characters
# its document's line can hold. The optional measured mode uses engine metrics.
TABLE_WIDTH_LUA_FILTER = "table_width"   # pdfmd_lua/table_width.lua


# Auto-applied whenever a document uses a `.csv`-classed fenced Div (see
# contains_csv_table()) -- turns a Div like
#
#     ::: {.csv file="data.csv"}
#     :::
#
# into an actual table, read from that CSV/TSV file, instead of a hand-
# transcribed pipe table -- requested directly (2026-09-19, the author), alongside
# a size cap so an accidentally-huge file doesn't produce a many-page
# table nobody intended: 10 rows and 7 columns by default (`rows`/`cols`
# attributes override either, or set to `all` for no cap), matching the
# request's own suggested numbers. A Div, not raw-text substitution keyed
# on some new sigil character (`\input`-style inclusion was floated for
# the same underlying reason, and rejected for exactly the risk this
# avoids): Pandoc has already correctly told code blocks/spans apart from
# real content by the time a Lua filter's Div() callback ever fires, so
# `::: {.csv ...}` typed inside a fenced code block as a literal example
# is never mistaken for the real thing -- the false-fire risk the author raised
# for a raw-text approach simply can't happen at this level.
#
# Builds the table via pandoc.read() on a hand-assembled GFM pipe-table
# string, rather than constructing pandoc.Table's own AST nodes directly
# -- both produce an equivalent Table block, but this one reuses Pandoc's
# own (already-correct) pipe-table parser instead of this filter needing
# to get every field of TableHead/TableBody/Cell/ColSpec exactly right by
# hand, and it guarantees the result looks EXACTLY like a table pdfmd
# already knows how to handle everywhere else (including
# TABLE_WIDTH_LUA_FILTER re-balancing it afterward, since a pipe-table's
# parsed colspecs are the same "default width" shape a document's own
# hand-written table would produce).
#
# The CSV/TSV line parser handles quoted fields (comma/tab inside a
# quoted cell, and a doubled `""` for a literal quote) but, deliberately,
# not a quoted field containing a literal embedded newline spanning
# multiple physical lines -- a genuine RFC 4180 parser is real added
# complexity for a case simple spreadsheet exports essentially never
# produce, and this filter is explicitly meant to stay simple.
CSV_TABLE_LUA_FILTER = "csv_table"   # pdfmd_lua/csv_table.lua
TABLE_STYLES = ("off", "spaced", "zebra", "rules")


def has_styled_table(source: Path) -> bool:
    try:
        text = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return False
    if "table-style" not in text:
        return False
    from pdfmd_base.markdown import FRONT_LINES_RE, PARAGRAPH_BOUNDARY_RE, continue_containers, open_containers
    from pdfmd_check.lint import blank_matches, mask_code
    from .scan import caption_parts, find_csv_blocks, find_tables, parse_attributes

    visible, _ = mask_code(blank_matches(FRONT_LINES_RE, text), container_fences=True)
    containers = []
    paragraph_open = False
    lines = []
    for line in visible.split("\n"):
        relative, continued = continue_containers(line.expandtabs(4), containers)
        same_container = continued == len(containers)
        del containers[continued:]
        line = open_containers(relative, containers, paragraph_open=paragraph_open and same_container)
        lines.append(line)
        paragraph_open = bool(line.strip() and not PARAGRAPH_BOUNDARY_RE.match(line.lstrip()))
    prose = "\n".join(lines)
    attributes = [block.attributes for block in find_csv_blocks(prose)]
    attributes.extend(parse_attributes(caption_parts(table.caption)[2])[2] for table in find_tables(prose) if table.caption)
    return any(table_setting_text("table-style", attrs.get("table-style")) in ("zebra", "rules") for attrs in attributes)


def table_setting_text(key, value):
    """Validate the three layered values with the table filter's rules."""
    if key == "table-style":
        if value is False:
            return "off"
        word = value.strip(" \t\r\n\v\f").lower() if isinstance(value, str) else ""
        return "off" if word == "false" else word if word in TABLE_STYLES else None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    text = str(value).strip(" \t\r\n\v\f")
    pattern = r"[0-9]+" if key == "table-chars" else r"[0-9]+(?:\.[0-9]*)?"
    if re.fullmatch(pattern, text):
        number = float(text)
        if math.isfinite(number) and number >= 1:
            return text


TABLE_LAYER_ADVICE = {
    "table-chars": "a positive whole number",
    "table-style": "off, spaced, zebra or rules",
    "table-row-spacing": "a decimal of at least 1",
}
LINKED_WIDTH_OPTIONS = frozenset(("column-widths", "table-widths", "column-estimate", "column-word-floor",
                                  "table-word-floor", "column-word-ceil", "column-ceil-margin", "column-count-raw-tex",
                                  "column-outlier", "column-outlier-rows", "column-outlier-length",
                                  "column-word-floor-limit"))


def table_option_note(document: Path, message: str, *, scalar=False) -> None:
    seen = core.BUILD.setdefault("table-option-notes", set())
    marker = (document, message)
    if marker not in seen:
        seen.add(marker)
        emit("note", "table-options-scalar" if scalar else "table-option-invalid",
             f"NOTE  {core.display_path(document)}: {message}", source=document)


def note_scalar_table_options(document: Path, metadata_files: list[Path]) -> None:
    linked = next((mapping["pdfmd-options"] for path in core.metadata_files_by_priority(metadata_files)
                   if "pdfmd-options" in (mapping := core.metadata_file_yaml(path))), None)
    if not isinstance(linked, dict) or not (keys := LINKED_WIDTH_OPTIONS.intersection(linked)):
        return
    front = core.front_matter_dict(core.read_text_best_effort(document)).get("pdfmd-options")
    if front is not None and not isinstance(front, (dict, list)):
        table_option_note(document, f"scalar pdfmd-options hides linked table settings ({', '.join(sorted(keys))}). "
                          "Use a pdfmd-options mapping to set the values here or remove it to inherit them.", scalar=True)


def width_filter_args(width_filter: Path, *, command: list[str] | None = None, cwd: Path | None = None,
                      latex_sources: tuple[Path, ...] = (), document: Path | None = None,
                      metadata_files: list[Path] | None = None) -> list[str]:
    """``--lua-filter`` for the table-width filter, with the document's folder and global config settings handed
    to it (`column-widths`, `column-estimate`, `column-word-floor`, `column-word-ceil`, `column-ceil-margin`,
    `column-count-raw-tex`, and the numbers `column-outlier`,
    `column-outlier-rows`, `column-outlier-length`, `column-word-floor-limit`); a document's own `pdfmd-options` reaches
    it through the metadata and wins. `table-widths` and `table-word-floor` are the older names, still read."""
    args = ["--lua-filter", str(width_filter)]
    options = core.config_options(document)
    words = (("column-widths", "table-widths", ("auto", "keep", "force")),
             ("column-estimate", None, ("count", "measure")),
             ("column-word-floor", "table-word-floor", ("on", "off", "true", "false")),
             ("column-word-ceil", None, ("on", "off", "true", "false")),
             ("column-count-raw-tex", None, ("on", "off", "true", "false")))
    for key, older, allowed in words:
        value = options.get(key)
        if value is None and older:
            value = options.get(older)
        if isinstance(value, bool):
            value = "on" if value else "off"
        if isinstance(value, str) and value.strip().casefold() in allowed:
            args += ["-M", f"pdfmd-{key}={value.strip().casefold()}"]
    margin = options.get("column-ceil-margin")
    if margin is False:
        margin = "off"
    if isinstance(margin, (int, float, str)) and not isinstance(margin, bool):
        args += ["-M", f"pdfmd-column-ceil-margin={str(margin).strip()}"]
    for key in ("column-outlier", "column-outlier-rows", "column-outlier-length", "column-word-floor-limit"):
        number = options.get(key)
        if isinstance(number, str) and number.strip().casefold() in ("off", "false"):
            number = 0
        elif isinstance(number, str) and number.strip().replace(".", "", 1).isdigit():
            number = float(number) if "." in number else int(number)
        if isinstance(number, (int, float)) and not isinstance(number, bool) and number >= 0:
            args += ["-M", f"pdfmd-{key}={number}"]
    fallback = table_setting_text("table-chars", options.get("table-chars"))
    if fallback is not None:
        args += ["-M", f"pdfmd-table-chars-fallback={fallback}"]
    spacing = str(options.get("table-row-spacing", "")).strip()
    if re.fullmatch(r"[0-9]+(?:\.[0-9]*)?", spacing):
        args += ["-M", f"pdfmd-table-row-spacing={spacing}"]
    style = table_setting_text("table-style", options.get("table-style"))
    if style is not None:
        args += ["-M", f"pdfmd-table-style={style}"]
    if document is not None:
        # Resolve these settings before Pandoc merges the metadata mappings.
        metadata = metadata_files or []
        note_scalar_table_options(document, metadata)
        layers = core.option_sources(document, metadata)
        for key, advice in TABLE_LAYER_ADVICE.items():
            candidates = [(where, layer[key]) for where, layer in layers if key in layer]
            if not candidates:
                continue
            selected = ""
            for where, value in candidates:
                if (parsed := table_setting_text(key, value)) is not None:
                    selected = parsed
                    break
                table_option_note(document, f"ignored {key}={value!r} from {where}. Set {key} to {advice} in that layer "
                                  "or remove it to inherit the next value.")
            # An explicit empty marker stops Lua from re-reading an invalid merged value.
            args += ["-M", f"pdfmd-document-{key}={selected}"]
            if key == "table-style" and selected:
                style = selected
    if latex_sources and (style in ("zebra", "rules") or any(map(has_styled_table, latex_sources))):
        args += ["-M", "pdfmd-table-style-header=true"]
    if command is not None:
        directory = cwd or Path.cwd()
        if latex_sources:
            try:
                chars = character_budget(latex_sources, command, directory)
            except (OverflowError, ValueError):
                chars = None                       # an invalid dimension is for the writer to diagnose
            if chars is not None:
                args += ["-M", f"pdfmd-table-chars={chars}"]
        args += width_cache_args(width_filter, command, directory)
    return args


def writer_width_filter_args(width_filter: Path, target: str, source: Path, reader: str | None, *,
                             measure: bool = False, command: list[str] | None = None,
                             cwd: Path | None = None, metadata_files: list[Path] | None = None) -> list[str]:
    """Restore default pipe-table widths before the non-LaTeX writer, or use Typst measurements when requested."""
    from .prepass import reader_family

    natural = (target in core.HTML_TARGETS or target in ("typst", "docx", "odt", "epub", "epub2", "epub3", "calibre")
               or target in core.ENGINE_GROUPS["html"] or target in core.BROWSER_ENGINES)
    natural = (natural and reader_family(reader) == "markdown"
               and (reader is not None or source.suffix.lower() in (".md", ".markdown")))
    if not natural and not measure:
        return []
    args = width_filter_args(width_filter, command=command if measure else None, cwd=cwd, document=source,
                             metadata_files=metadata_files)
    if natural:
        args += ["-M", "pdfmd-writer-widths=true"]
    return args


def character_budget(sources: tuple[Path, ...], command: list[str], cwd: Path) -> int | None:
    """Estimate a LaTeX line from the paper variables and geometry the writer will receive."""
    from pdfmd_config.pandoc_defaults import custom_template, option_values
    from pdfmd_office.units import PAPER_TWIPS, length_to_twips, parse_geometry, parse_paper

    writers = [re.split(r"[+-]", writer, maxsplit=1)[0] for writer in option_values(command, "--to", "-t")]
    if "context" in writers or "context" in option_values(command, "--pdf-engine"):
        return None
    try:
        if custom_template(command, cwd) is not None:
            return None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None                     # Pandoc diagnoses unreadable defaults

    meta = {}
    for name in option_values(command, "--metadata-file"):
        meta.update(core.metadata_file_yaml(cwd / name))
    for source in sources:
        # Any enabled pagesize translation already appears in the writer's variables.
        meta.update(core.effective_metadata(source, [], [], pagesize_alias=False))
    for long, short in (("--metadata", "-M"), ("--variable", "-V")):
        values: dict[str, list[str]] = {}
        for word in option_values(command, long, short):
            match = re.fullmatch(r"(papersize|geometry|fontsize|documentclass|classoption|aspectratio)(?:[:=](.*))?", word)
            if match:
                key, value = match.groups()
                values.setdefault(key, []).append(value if value is not None else "true")
        for key, entries in values.items():
            meta[key] = entries if short == "-V" and len(entries) > 1 else entries[-1]

    beamer = "beamer" in writers
    documentclass = meta.get("documentclass") or ("beamer" if beamer else "article")
    classoptions = meta.get("classoption") or []
    if not isinstance(classoptions, list):
        classoptions = [classoptions]
    classwords = [word.strip() for option in classoptions for word in str(option).split(",")]
    if "twocolumn" in classwords:
        return None
    size = meta.get("fontsize")
    for word in classwords:
        if re.fullmatch(r"\d+(?:\.\d+)?pt", word):
            size = word
    if size is None:
        size = {"article": "10pt", "report": "10pt", "book": "10pt", "beamer": "11pt",
                "scrartcl": "11pt", "scrreprt": "11pt", "scrbook": "11pt"}.get(str(documentclass))
    font = length_to_twips(size) if re.fullmatch(r"\s*\d+(?:\.\d+)?pt\s*", str(size)) else None
    if not font:
        return None

    geometry = meta.get("geometry")
    options = geometry if isinstance(geometry, list) else [geometry] if geometry else []
    if not all(isinstance(item, str) for item in options):
        return None
    # Keep a braced pair such as hmargin={1in,2in} or papersize={8in,10in} together.
    bits = [bit.strip() for item in options for bit in re.split(r",(?![^{}]*\})", item)]
    geometry_options = []
    for bit in bits:
        key, _, value = bit.partition("=")
        key, value = key.strip(), value.strip()
        pair = {"papersize": ("paperwidth", "paperheight"), "hmargin": ("left", "right")}.get(key)
        if key in ("hdivide", "divide"):
            # geometry applies these as left margin, body width and right margin, in order.
            dimensions = [part.strip() for part in value.strip("{}").split(",")]
            if len(dimensions) != 3 or any(length_to_twips(part) is None for part in dimensions):
                return None
            geometry_options.extend(zip(("left", "width", "right"), dimensions))
        elif pair and value.startswith("{") and "," in value:
            geometry_options.extend(zip(pair, value.strip("{}").split(",", maxsplit=1)))
        else:
            geometry_options.append((key, value))
    geometry_words = dict(geometry_options)
    page = parse_geometry([f"{key}={value}" if value else key for key, value in geometry_options])
    paper_name, orientation = core.paper_words(meta.get("papersize"))
    paper, landscape = parse_paper([paper_name, *classwords])
    landscape = landscape or orientation == "landscape" or page["landscape"]
    if "portrait" in geometry_words:
        landscape = False

    margins = page["margins"]
    if beamer:
        # Dimensions and margins from beamer.cls and beamerbaseframecomponents.sty.
        aspect = str(meta.get("aspectratio") or "43")
        aspect = next((word.partition("=")[2] for word in reversed(classwords) if word.startswith("aspectratio=")), aspect)
        width_cm = {"43": 12.8, "141": 14, "1610": 16, "169": 16, "149": 14, "54": 12.5, "32": 13.5, "2013": 14.85}.get(aspect)
        if width_cm is None:
            return None
        paper_width = length_to_twips(f"{width_cm}cm")
        margin = length_to_twips("1cm")
    else:
        if paper_name and parse_paper(paper_name)[0] is None and not page["paper"]:
            return None
        paper_width = (page["paper"] or paper or PAPER_TWIPS["letter"])[int(landscape)]
        margin = None

    # These options can decide the horizontal size independently of the paper and side margins.
    width = geometry_words.get("textwidth", geometry_words.get("width", geometry_words.get("totalwidth")))
    paper_side = "paperheight" if landscape else "paperwidth"
    if paper_side in geometry_words:
        paper_width = length_to_twips(geometry_words[paper_side].strip("{}"))
    left, right = (margins.get(side, margin) for side in ("left", "right"))
    binding = length_to_twips(geometry_words.get("bindingoffset", "0pt"))
    if geometry_words.keys() & {"total", "scale", "hscale", "layout", "layoutsize", "layoutwidth", "layoutheight", "body"}:
        return None
    if left is not None and right is not None and paper_width is not None and binding is not None:
        text_width = paper_width - left - right - binding
    else:
        text_width = length_to_twips(width)
    # 3dj's estimate of roughly 100 characters in a 451pt line at 10pt.
    chars = int(text_width / (font * 0.45)) if text_width and text_width > 0 else 0
    return chars or None


_WIDTH_LAYOUT_ARGS = ("-V", "--variable", "--pdf-engine", "--pdf-engine-opt", "-H", "--include-in-header", "--template")
_WIDTH_LAYOUT_FILES = ("-H", "--include-in-header", "--template")


def width_cache_args(width_filter: Path, command: list[str], cwd: Path) -> list[str]:
    """Supply the layout inputs outside the Pandoc metadata, including preamble contents."""
    root = core.cache_root() / "column-widths"
    try:
        root.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(width_filter.read_bytes())
    except OSError:
        return []
    for index, arg in enumerate(command):
        name, equal, value = arg.partition("=")
        if name in _WIDTH_LAYOUT_ARGS:
            if not equal and index + 1 == len(command):
                continue
            value = value if equal else command[index + 1]
        elif arg.startswith("-V") and len(arg) > 2:
            name, value = "-V", arg[2:]
        elif arg.startswith("-H") and len(arg) > 2:
            name, value = "-H", arg[2:]
        else:
            continue
        digest.update(name.encode("utf-8") + b"\0")
        if name in _WIDTH_LAYOUT_FILES:
            try:
                digest.update(hashlib.sha256((cwd / value).read_bytes()).digest())
            except OSError:
                digest.update(value.encode("utf-8"))
        else:
            digest.update(value.encode("utf-8"))
        digest.update(b"\0")
    return ["-V", f"pdfmd-width-cache-dir={root}", "-V", f"pdfmd-width-cache-layout={digest.hexdigest()}"]


@contextmanager
def csv_table_filter() -> Iterator[Path]:
    """pdfmd_lua/csv_table.lua, for --lua-filter."""
    with core.lua_filter_file(CSV_TABLE_LUA_FILTER, "pdfmd-csvtable-") as path:
        yield path


# `::: {.csv ...}` (`.tsv` is a second name), or the bare `::: csv` for inline data (`file=` and `align=` need the braces; `::: csvfile` and
# `::: csv-x` are other classes)
CSV_DIV_RE = re.compile(r"""\{(?:[^}"\n]|"(?:[^"\\\n]|\\.)*")*\.[ct]sv\b|^[ \t]*:{3,}[ \t]*[ct]sv[ \t]*$""", re.MULTILINE)


def contains_csv_table(md_path: Path) -> bool:
    """Detect a `.csv`-classed fenced Div (see CSV_TABLE_LUA_FILTER)."""
    text = core.EMBED_BLOCK_RE.sub("", md_path.read_text(encoding="utf-8-sig"))
    return bool(CSV_DIV_RE.search(text))


# The cap of a `.csv` table, for every table of a document (v3.27.2): --csv-rows / --csv-cols (reaching -j workers as
# PDFMD_CSV_ROWS / PDFMD_CSV_COLS, as --strict does), else `pdfmd-options: {csv: {rows, cols, header, reader}}` (the
# document, its metadata files, the config: field by field), else 10 rows x 7 columns, a header row and Pandoc's
# Markdown in the cells. A div's own rows= / cols= / header= / reader= still win for that one table.
CSV_DEFAULTS = {"rows": 10, "cols": 7, "header": True, "reader": "markdown", "delimiter": "auto", "cut": "ends", "note": "short"}


CSV_ENV = {"rows": "PDFMD_CSV_ROWS", "cols": "PDFMD_CSV_COLS"}


# The note under a table that was cut (v3.30.22): `short` states the fact only ("showing the first 7 and the last 3 of 11 rows", only
# for what was cut), `full` adds the advice that used to stand in every PDF, `off` leaves it out (the `...` row still marks the cut).
# The advice is in the WARN on stderr, once per table, whatever the note says. --csv-note (PDFMD_CSV_NOTE for -j workers), else
# `pdfmd-options: {csv: {note: off}}`, else short; a div's own note= wins for that table.
CSV_NOTES = ("short", "off", "full")


CSV_NOTE_ENV = "PDFMD_CSV_NOTE"


def csv_note_mode(value) -> str | None:
    """A note mode from a command line, an option or a div attribute: short, off or full (YAML reads a bare `off` as False and
    `on` as True, so those count too); None when it is none of them."""
    if value is True:
        return "short"
    if value is False:
        return "off"
    text = str(value).strip().casefold()
    text = {"on": "short", "true": "short", "false": "off", "no": "off", "yes": "short", "none": "off"}.get(text, text)
    return text if text in CSV_NOTES else None


def csv_count(value) -> int | str | None:
    """A rows/cols cap: a positive whole number or "all"; None when it is neither."""
    text = str(value).strip().casefold()
    if text == "all":
        return "all"
    return int(text) if text.isdigit() and int(text) > 0 else None


# `csv: off` switches the `.csv` div off for a document, the way `calc: off` does the calculator: the Lua filter is not
# added and the div stays as written (a plain div with its text), with no WARN. `pdfmd-options: {csv: off}` is the short form of
# `{csv: {enabled: false}}`, and a mapping (`csv: {rows: 30}`) leaves the tables on. --csv / --no-csv for a run (reaching -j
# workers as PDFMD_CSV); the command line wins over the options.
CSV_ENABLED_ENV = "PDFMD_CSV"


def csv_enabled_option(md_path: Path | None, metadata_files: list[Path] = ()):
    """`pdfmd-options.csv.enabled`; `csv: off` alone means `enabled: off`. None when nothing says."""
    value = core.first_pdfmd_option(md_path, list(metadata_files), "csv") if md_path is not None else None
    if isinstance(value, dict):
        return value.get("enabled")
    return value


def csv_is_off(md_path: Path | None, metadata_files: list[Path] = ()) -> bool:
    value = os.environ.get(CSV_ENABLED_ENV)
    if value is None:
        value = csv_enabled_option(md_path, metadata_files)
    if value is None:
        return False
    flag = core.option_flag(value)
    if flag is None:
        where = core.display_path(md_path) if md_path is not None else "csv"
        raise UsageError(f"{where}: pdfmd-options.csv.enabled must be true or false, not {value!r}")
    return not flag


def csv_source(text: str, md_path: Path | None, metadata_files: list[Path] = ()) -> str:
    """The text with the tabs of inline `.csv` and `.tsv` data kept for Pandoc (`inline_tabs`), unless those tables are off."""
    if "\t" not in text or not CSV_DIV_RE.search(text) or csv_is_off(md_path, metadata_files) \
            or core.auto_disabled(core.effective_no_auto(md_path, core.NO_AUTO_CLI), "csvtable"):
        return text
    from .scan import inline_tabs
    return inline_tabs(text)


# `tablekeep` for a Lua filter (v3.30.2): nulabreport.lua keeps a Markdown table of up to that many body rows on one page.
# --table-keep N (reaching -j workers as PDFMD_TABLE_KEEP), else `pdfmd-options: {table-keep: N}` (the document, its
# metadata files, the config: first one wins), else nothing, and the metadata's own `tablekeep:` or the filter's default
# stands. N reaches Pandoc as -M, which wins over a metadata file; 0 means "let every table break".
TABLE_KEEP_ENV = "PDFMD_TABLE_KEEP"


def table_keep_count(value) -> int | None:
    """A table-keep row count: a whole number, 0 included; None when it is not one."""
    text = str(value).strip()
    return int(text) if text.isdigit() else None


# Table captions typed by hand (v3.31.46, entry 3dy): `**Table 1: Results**` next to a table becomes the table's caption.
# pdfmd-options: table-captions: note (the default: nothing changes, one NOTE says how many lines would have been captions),
# on, off; table-caption-label: strip (default) | keep; table-caption-words: extra label words (the dictionary of
# pdfmd_tables/captions.py follows `lang:`); table-caption-need-label: on (default) | off (any bold line is a caption);
# table-caption-colon-words: a number, 0 (default) off: a gfm `: Results` of at most
# that many words is a caption too.
TABLE_CAPTION_MODES = ("note", "on", "off")


TABLE_CAPTION_LABELS = ("strip", "keep")


TABLE_CAPTION_NEED = ("on", "off")


def table_caption_settings(md_path: Path, metadata_files: list[Path]) -> dict:
    """The table-caption options as they stand (documented above), checked: a word that is not one of the choices stops the build."""
    from pdfmd_config.limits import LimitValueError, _first_report, nonnegative_integer

    def switch(value, name, choices, default):
        if value is None:
            return default
        word = {True: "on", False: "off"}[value] if isinstance(value, bool) else str(value).strip().casefold()
        if word not in choices:
            raise UsageError(f"pdfmd-options {name}: {value!r} is not one of {', '.join(choices)}")
        return word
    mode = switch(core.first_pdfmd_option(md_path, metadata_files, "table-captions"), "table-captions", TABLE_CAPTION_MODES, "note")
    label = switch(core.first_pdfmd_option(md_path, metadata_files, "table-caption-label"), "table-caption-label", TABLE_CAPTION_LABELS, "strip")
    need = switch(core.first_pdfmd_option(md_path, metadata_files, "table-caption-need-label"), "table-caption-need-label", TABLE_CAPTION_NEED, "on")
    colon = core.first_pdfmd_option(md_path, metadata_files, "table-caption-colon-words")
    try:
        count = int(colon) if isinstance(colon, float) and math.isfinite(colon) else colon
        colon_words = 0 if count is None or count is False else nonnegative_integer(count)
    except LimitValueError:
        raise UsageError(f"pdfmd-options table-caption-colon-words: {colon!r} must be a whole number of words (0 is off)") from None
    if count != colon and _first_report(md_path, "caption-option", "table-caption-colon-words"):
        emit("note", "table-caption-colon-words-truncated",
             f"NOTE  table-caption-colon-words-truncated: {core.display_path(md_path)}: "
             f"table-caption-colon-words {colon} is fractional. Using {colon_words}.",
             file=sys.stderr, source=md_path)
    extra = core.first_pdfmd_option(md_path, metadata_files, "table-caption-words")
    if extra is None or extra is False:
        extra = []
    elif isinstance(extra, str):
        extra = re.split(r"[,;]", extra)
    elif not isinstance(extra, list) or not all(isinstance(word, str) for word in extra):
        raise UsageError(f"pdfmd-options table-caption-words: {extra!r} must be text or a list of words")
    return {"mode": mode, "label": label, "need": need, "colon": colon_words, "extra": extra}


def table_caption_args(sources: Path | list[Path], metadata_files: list[Path]) -> list[str]:
    """``--lua-filter table_caption.lua`` with its settings (`-M pdfmd-table-captions=...`), for a document that has a line
    which could be a caption; nothing for `off`, and nothing for a document without such a line (the filter would only look)."""
    files = sources if isinstance(sources, list) else [sources]
    if not files:
        return []
    settings = table_caption_settings(files[0], metadata_files)
    if settings["mode"] == "off":
        return []
    try:
        from pdfmd_base.markdown import container_lines
        from pdfmd_tables.captions import label_words
    except ImportError:
        return []
    words = label_words(core.document_font_setting("lang", files, metadata_files, []), settings["extra"])
    bold = r"^[ \t]*(?:\*\*|__)"
    start = bold + r"[ \t]*(?:[*_]+[ \t]*)?(?:" + "|".join(re.escape(word) for word in words) + ")"
    if settings["need"] == "off":
        start = bold + r"\S"
    if settings["colon"] > 0:
        start = "(?:" + start + r")|(?:^[ \t]*: \S)"
    pattern = re.compile(start, re.MULTILINE | re.IGNORECASE)

    def could_be_caption(text):
        if pattern.search(text):
            return True
        if "**" in text or "__" in text or settings["colon"] > 0 and ": " in text:
            return any(containers and pattern.match(content)
                       for content, containers, _ in container_lines(line.expandtabs(4) for line in text.splitlines()))
        return False

    for file in files:
        text = core.EMBED_BLOCK_RE.sub("", core.read_text_best_effort(file))
        if could_be_caption(text):
            break
        if "&" in text:
            from html import unescape

            # Keep the raw spelling eligible as well. Pandoc's AST decides
            # which references and markup are part of a caption.
            decoded = unescape(text)
            if decoded != text and could_be_caption(decoded):
                break
    else:
        return []
    try:
        import pdfmd_lua
    except ImportError:
        core.pdfmd_lua_missing()
        return []
    shipped = pdfmd_lua.path("table_caption")
    if shipped is None:
        return []
    return ["-M", "pdfmd-table-captions=" + settings["mode"], "-M", "pdfmd-table-caption-label=" + settings["label"],
            "-M", "pdfmd-table-caption-need-label=" + settings["need"],
            "-M", f"pdfmd-table-caption-colon-words={settings['colon']}", "-M", "pdfmd-table-caption-words=" + ",".join(words),
            "--lua-filter", str(shipped)]


# Cell tags of pipe tables: one cell's alignment (v3.31.52, entry 3el) and merged cells (v3.32.31, entry 3fa). A cell may carry a tag
# (`<c>`, `&mc&`, `&<<&`, `<merge-up, top>`, a bare `<<` or `^^`) anywhere in it; lib/pdfmd_tables/celltags.py (a pre-pass on a temporary
# copy) reads every spelling and writes one canonical raw tag, and pdfmd_lua/cellalign.lua makes the spans and the alignment from it (the
# filter goes in after the table-width filter). pdfmd-options: cell-align: on (the default) | off, which switches every cell tag off;
# table-tag-brackets: which spellings are read (a list of angle, amp, brace, guillemet; default angle, amp).
CELL_TAG_KINDS = ("angle", "amp", "brace", "guillemet")


CELL_TAG_DEFAULT_KINDS = ("angle", "amp")


def cell_align_on(md_path: Path, metadata_files: list[Path]) -> bool:
    """The `cell-align` option: on unless the document, a metadata file or the config says off (anything else stops the build)."""
    value = core.first_pdfmd_option(md_path, metadata_files, "cell-align")
    if value is None:
        return True
    word = {True: "on", False: "off"}.get(value, str(value).strip().casefold())
    if word not in ("on", "off"):
        raise UsageError(f"pdfmd-options cell-align: {value!r} is not one of on, off")
    return word == "on"


def cell_tag_kinds(md_path: Path, metadata_files: list[Path]) -> tuple[str, ...]:
    """The `table-tag-brackets` option: the spellings of a cell tag that are read (a list, or words split by commas or spaces)."""
    value = core.first_pdfmd_option(md_path, metadata_files, "table-tag-brackets")
    if value is None:
        return CELL_TAG_DEFAULT_KINDS
    words = [str(item) for item in value] if isinstance(value, list) else re.split(r"[,\s]+", str(value))
    kinds = tuple(dict.fromkeys(word.strip().casefold() for word in words if word.strip()))
    for kind in kinds:
        if kind not in CELL_TAG_KINDS:
            raise UsageError(f"pdfmd-options table-tag-brackets: {kind!r} is not one of {', '.join(CELL_TAG_KINDS)}")
    return kinds


CELL_ALIGN_WORDS = {"l": "l", "left": "l", "r": "r", "right": "r", "c": "c", "center": "c", "centre": "c",
                    "j": "j", "justify": "j"}


CELL_VALIGN_WORDS = {"t": "t", "top": "t", "m": "m", "middle": "m", "b": "b", "bottom": "b"}


def table_defaults(md_path: Path, metadata_files: list[Path]) -> dict[str, str]:
    """The `table-align` (left, right, centre, justify) and `table-valign` (top, middle, bottom) options: the alignment every cell has when
    nothing more specific says (its tag, row, column or the table's own `{align=}`); {} for neither. A word that is not one of them
    stops the build. Either one set makes every table of the document go through cellalign.lua (a vertical one through tabularray)."""
    found: dict[str, str] = {}
    for option, words, key in (("table-align", CELL_ALIGN_WORDS, "h"), ("table-valign", CELL_VALIGN_WORDS, "v")):
        value = core.first_pdfmd_option(md_path, metadata_files, option)
        if value in (None, "", False):
            continue
        word = str(value).strip().casefold()
        if word not in words:
            raise UsageError(f"pdfmd-options {option}: {value!r} is not one of {', '.join(sorted(set(words)))}")
        found[key] = words[word]
    return found


def table_height_mode(document: Path, metadata_files: list[Path], *, report: bool = False) -> str:
    """The document's default for explicitly sized rows."""
    value = core.first_pdfmd_option(document, metadata_files, "table-height-mode")
    if value is not None:
        word = str(value).strip().casefold()
        if word in ("grow", "pin"):
            return word
        if report:
            emit("note", "table-height-mode-invalid",
                 f"NOTE  table-height-mode-invalid: {value!r} is not grow or pin. Using grow.")
    return "grow"


def table_shrink_options(document: Path, metadata_files: list[Path], *, report: bool = False) -> tuple[bool, int]:
    from .celltags import SHRINK_MIN_DEFAULT, shrink_floor

    flags = core.first_pdfmd_option(document, metadata_files, "table-height-shrink")
    minimum = core.first_pdfmd_option(document, metadata_files, "table-height-shrink-min")
    shrink, floor = core.option_flag(flags), shrink_floor(minimum)
    if report:
        if flags is not None and shrink is None:
            emit("note", "table-height-shrink-invalid",
                 f"NOTE  table-height-shrink-invalid: table-height-shrink {flags!r} is not on or off. Using off.")
        if minimum is not None and floor is None:
            emit("note", "table-height-shrink-invalid", f"NOTE  table-height-shrink-invalid: table-height-shrink-min "
                 f"{minimum!r} is not a whole percentage from 1 to 100. Using {SHRINK_MIN_DEFAULT}.")
    return bool(shrink), floor or SHRINK_MIN_DEFAULT


def note_native_shrink(text: str, document: Path, metadata_files: list[Path]) -> None:
    """The native renderer leaves the source alone, including its table layout instructions."""
    if "|" not in text or not cell_align_on(document, metadata_files):
        return
    shrink, _ = table_shrink_options(document, metadata_files, report=True)
    if not shrink and "shrink" not in text.casefold():
        return
    from .celltags import normalise

    mode = table_height_mode(document, metadata_files)
    result = normalise(text, cell_tag_kinds(document, metadata_files), reader="gfm",
                       shrink_defaults=(mode, shrink))
    if result.pinned_shrink:
        emit("note", "table-height-shrink-unavailable", "NOTE  table-height-shrink-unavailable: "
             "the native renderer cannot apply pinned row heights or shrink their contents.", file=sys.stderr)


_PREPARED_SHRINK = ContextVar("prepared_table_shrink", default=None)


@contextmanager
def prepared_shrink_scope():
    """Track whether source preparation introduced a request to check for shrink."""
    token = _PREPARED_SHRINK.set(False)
    try:
        yield
    finally:
        _PREPARED_SHRINK.reset(token)


def cell_tags_text(text: str, md_path: Path, metadata_files: list[Path], label: str, *, reader: str | None = None) -> str:
    """``text`` with the cell tags of its pipe tables written as canonical tags (a WARN for each thing that could not be done)."""
    if "|" not in text or not cell_align_on(md_path, list(metadata_files)):
        return text
    try:
        from pdfmd_tables.celltags import SHRINK_CARRIER, normalise
    except ImportError:
        return text
    result = normalise(text, cell_tag_kinds(md_path, list(metadata_files)), reader=reader)
    if _PREPARED_SHRINK.get() is False and (result.shrink or SHRINK_CARRIER.search(result.text)):
        _PREPARED_SHRINK.set(True)
    for note in result.notes:
        emit("warning", "cell-tags", f"WARN  cell-tags: {label}, line {note.line}: {note.message}")
    return result.text


@functools.cache
def _table_tex_package(package: str) -> bool:
    kpsewhich = shutil.which("kpsewhich")
    if not kpsewhich:
        return False
    try:
        found = subprocess.run([kpsewhich, package], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(found.strip())


def tabularray_available() -> bool:
    """Whether LaTeX has the package that draws a cell's vertical alignment."""
    return _table_tex_package("tabularray.sty")


def cell_tag_counts(sources: Path | list[Path], metadata_files: list[Path], *,
                    reader: str | None = None, document: Path | None = None,
                    prepared: bool = False) -> tuple[int, int, bool, bool, bool, bool]:
    """Count tagged cells and legacy tabularray features, and detect carriers, pin, shrink and justify."""
    files = sources if isinstance(sources, list) else [sources]
    if not files:
        return 0, 0, False, False, False, False
    try:
        from pdfmd_tables.ascii import repair_ascii_tables
        from pdfmd_tables.celltags import BOX_CARRIER, PREPARED_CARRIER, SHRINK_CARRIER, normalise
        from pdfmd_tables.prepass import table_colons, table_repair, table_source
    except ImportError:
        return 0, 0, False, False, False, False
    document = document or files[0]
    tags_on = cell_align_on(document, metadata_files)
    kinds = cell_tag_kinds(document, metadata_files) if tags_on else ()
    mode = table_repair(document, metadata_files) if tags_on else "pandoc"
    colons = table_colons(document, metadata_files) if tags_on else None
    ascii_mode = table_ascii_mode(document, metadata_files)
    tagged = vertical = 0
    carrier = pinned = shrink = justify = False
    for file in files:
        original = core.read_text_best_effort(file)
        carrier = carrier or BOX_CARRIER.search(original) is not None
        text = core.EMBED_BLOCK_RE.sub("", original)
        if _PREPARED_SHRINK.get() is False and SHRINK_CARRIER.search(text):
            _PREPARED_SHRINK.set(True)
        has_tags = tags_on and "|" in text and re.search(r"[<>&{«]|\^\^|vv", text, re.I)
        if prepared and has_tags and PREPARED_CARRIER.search(text):
            # The rewrite already handled these tags. The Lua table walk
            # decides whether the writer's reader placed them in cells.
            tagged += 1
            shrink = shrink or SHRINK_CARRIER.search(text) is not None
        if has_tags:
            text = table_source(text, "", colons=colons, reader=reader, repair=mode, report=False)
        if ascii_mode == "repair":
            maximum, _ = box_cap(text, document, metadata_files)
            text, repairs = repair_ascii_tables(text, reader=reader, canonical_spans=True, boxes_only=not tags_on,
                                               max_box_bytes=maximum)
            tagged += sum(repair.spanning for repair in repairs)
        if has_tags:
            result = normalise(text, kinds, reader=reader)
            tagged += result.cells
            vertical += result.tblr
            justify = justify or result.justify
            pinned = pinned or result.pin
            shrink = shrink or result.shrink
    return tagged, vertical, carrier, pinned, shrink, justify


TABLAY_NOTED: set[str] = set()


def _prepared_shrink(sources: tuple[Path, ...], shrink: bool, pin: bool) -> tuple[bool, bool]:
    """Find shrink carriers introduced by assembled text, for example an Obsidian embed."""
    from .celltags import HEIGHT_CARRIER, PIN_CARRIER, SHRINK_CARRIER

    found = False
    for path in sources:
        text = core.EMBED_BLOCK_RE.sub("", core.read_text_best_effort(path))
        height = HEIGHT_CARRIER.search(text)
        local = SHRINK_CARRIER.search(text)
        if local or shrink and height:
            found = True
            if height and (pin or PIN_CARRIER.search(text)):
                return True, True
    return found, False


def cellalign_args(sources: Path | list[Path], metadata_files: list[Path], *, reader: str | None = None,
                   document: Path | None = None, prepared: bool = False,
                   prepared_sources: tuple[Path, ...] = ()) -> list[str]:
    """Load the filter for cell tags, defaults and imported box spans. With `cell-align` off, it
    still handles imported spans and reports pasted internal carriers, leaving public tags literal. Vertical
    alignment is drawn in LaTeX with tabularray; without it the filter is told (`-M pdfmd-tblr=off`) and says so once."""
    from .celltags import box_span_token

    files = sources if isinstance(sources, list) else [sources]
    document = document or (files[0] if files else None)
    tagged, vertical, carrier, _, local_shrink, justify = cell_tag_counts(files, metadata_files, reader=reader, document=document,
                                                               prepared=prepared)
    tags_on = document is not None and cell_align_on(document, metadata_files)
    defaults = table_defaults(document, metadata_files) if tags_on else {}
    pinned_default = tags_on and table_height_mode(document, metadata_files, report=True) == "pin"
    shrink, floor = table_shrink_options(document, metadata_files, report=True) if tags_on else (False, None)
    if tags_on and prepared_sources and (shrink or local_shrink or _PREPARED_SHRINK.get() is not False):
        prepared_shrink, prepared_pin = _prepared_shrink(prepared_sources, shrink, pinned_default)
        if prepared_shrink:
            local_shrink = True
            tagged += 1
        if prepared_pin:
            vertical += 1
    token = box_span_token()
    if not (tagged or defaults or pinned_default or token or carrier):
        return []
    try:
        import pdfmd_lua
    except ImportError:
        core.pdfmd_lua_missing()
        return []
    shipped = pdfmd_lua.path("cellalign")
    if shipped is None:
        return []
    arguments = ["--lua-filter", str(shipped)]
    if not tags_on:
        arguments += ["-V", "pdfmd-box-spans-only=true"]
    if token:
        arguments = ["-V", "pdfmd-box-span-token=" + token] + arguments
    if pinned_default:
        arguments = ["-V", "pdfmd-table-height-mode=pin"] + arguments
    if shrink or local_shrink:
        arguments = ["-V", f"pdfmd-table-height-shrink-min={floor}"] + arguments
    if shrink:
        arguments = ["-V", "pdfmd-table-height-shrink=on"] + arguments
    for key, option in (("h", "pdfmd-table-align"), ("v", "pdfmd-table-valign")):
        if key in defaults:
            arguments = ["-M", f"{option}={defaults[key]}"] + arguments
    legacy_tblr = vertical or "v" in defaults
    justify = justify or defaults.get("h") == "j"
    if (legacy_tblr or justify) and not core.tabularray_available():
        arguments = ["-M", "pdfmd-tblr=off"] + arguments
        label = core.display_path(document)
        if label not in core.TABLAY_NOTED:
            core.TABLAY_NOTED.add(label)
            if legacy_tblr:
                emit("note", "cell-tags", f"NOTE  cell-tags: {label}: a table has a vertical alignment, a width or a height, "
                     "which LaTeX draws with its `tabularray` package; it was not found (kpsewhich), so LaTeX ignores "
                     "these except percentage widths. HTML is unaffected.")
            if justify:
                emit("note", "table-tabularray-unavailable",
                     f"NOTE  table-tabularray-unavailable: {label}: LaTeX's tabularray package was not found "
                     "(kpsewhich). LaTeX uses its basic paragraph justification.")
    return arguments


_TBLR_PIN_BOX = r"""  \ifinner
    \shortstack[l]{#3}% tabularray's natural-width measuring pass
  \else
    \begingroup
      \setbox\pdfmdPinnedBox=\vbox{\noindent#3\par}%
"""
_TBLR_PIN_OUTPUT = r"""      \pdfmdPinnedCut=\dimexpr\ht\pdfmdPinnedBox+\dp\pdfmdPinnedBox-#1\relax
      \pdfmdPinnedShift=0pt
      \ifdim\pdfmdPinnedCut>0pt
        \edef\pdfmdPinnedClip{\noexpand\clipbox{0pt \the\pdfmdPinnedCut\space 0pt 0pt}}%
        \setbox\pdfmdPinnedBox=\hbox{\pdfmdPinnedClip{\usebox{\pdfmdPinnedBox}}}%
      \else
        \if m#2\pdfmdPinnedShift=-.5\pdfmdPinnedCut\fi
        \if b#2\pdfmdPinnedShift=-\pdfmdPinnedCut\fi
      \fi
      \raisebox{\dimexpr#1-\ht\pdfmdPinnedBox-\pdfmdPinnedShift\relax}[#1][0pt]{\usebox{\pdfmdPinnedBox}}%
    \endgroup
  \fi
}
"""
_TBLR_PIN_HEADER = r"""\usepackage{trimclip}
\newsavebox{\pdfmdPinnedBox}
\newdimen\pdfmdPinnedCut
\newdimen\pdfmdPinnedShift
\newcommand{\pdfmdPinnedCell}[3]{%
""" + _TBLR_PIN_BOX + _TBLR_PIN_OUTPUT

_TBLR_SHRINK_HEADER = (r"""\newcommand{\pdfmdShrinkPinnedCell}[5]{%
""" + _TBLR_PIN_BOX.replace("#3", "#5") + r"""%
      \pdfmdPinnedCut=\dimexpr\ht\pdfmdPinnedBox+\dp\pdfmdPinnedBox\relax
      \ifdim\pdfmdPinnedCut>\dimexpr#1\relax
        \edef\pdfmdFitScale{\fpeval{max(#4/100,\number\dimexpr#1\relax/\number\pdfmdPinnedCut)}}%
        \setbox\pdfmdPinnedBox=\hbox to\hsize{%
          \if r#3\hss\fi\if c#3\hss\fi
          \scalebox{\pdfmdFitScale}{\usebox{\pdfmdPinnedBox}}%
          \if r#3\else\hss\fi}%
      \fi
""" + _TBLR_PIN_OUTPUT)


def tblr_header_args(sources: Path | list[Path], metadata_files: list[Path], *, reader: str | None = None,
                     prepared_sources: tuple[Path, ...] = ()) -> list[str]:
    """`--include-in-header` with tabularray for a LaTeX build of a document with a vertical alignment in a cell, or [] (a filter's
    `header-includes` is dropped by every header file of pdfmd's, so the package goes in a file of its own)."""
    files = sources if isinstance(sources, list) else [sources]
    _, vertical, _, pinned, shrink, justify = cell_tag_counts(files, metadata_files, reader=reader)
    if files and cell_align_on(files[0], metadata_files):
        defaults = table_defaults(files[0], metadata_files)
        pin_default = table_height_mode(files[0], metadata_files) == "pin"
        shrink_default, _ = table_shrink_options(files[0], metadata_files)
        pinned = pinned or pin_default
        shrink = shrink or shrink_default
        if prepared_sources and (shrink or _PREPARED_SHRINK.get() is not False):
            _, prepared_pin = _prepared_shrink(prepared_sources, shrink_default, pin_default)
            if prepared_pin:
                vertical += 1
                pinned = shrink = True
        if "v" in defaults or defaults.get("h") == "j":
            vertical += 1
    if not (vertical or justify) or not core.tabularray_available():
        return []
    text = ("% pdfmd: vertical alignment of table cells (cell tags, entry 3fa)\n\\usepackage{tabularray}\n\\UseTblrLibrary{booktabs}\n"
            "% a long table repeats its header on every page, as Pandoc's own tables do, without tabularray's continuation texts\n"
            "\\DeclareTblrTemplate{contfoot-text}{pdfmd}{}\n\\SetTblrTemplate{contfoot-text}{pdfmd}\n"
            "\\DeclareTblrTemplate{conthead-text}{pdfmd}{}\n\\SetTblrTemplate{conthead-text}{pdfmd}\n")
    pin_available = pinned and _table_tex_package("trimclip.sty")
    if pin_available:
        text += _TBLR_PIN_HEADER
        if shrink:
            text += _TBLR_SHRINK_HEADER
    header = core.tex_export_cache("tex") / f"packages-tblr-{hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]}.tex"
    try:
        if not header.is_file():
            header.parent.mkdir(parents=True, exist_ok=True)
            header.write_text(text, encoding="utf-8")
    except OSError:
        return []
    arguments = ["--include-in-header", str(header)]
    if pin_available:
        arguments += ["-V", "pdfmd-table-pin-tex=true"]
        if shrink:
            arguments += ["-V", "pdfmd-table-shrink-tex=true"]
    return arguments


CSV_DELIMITER_NAMES = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|", "space": " ", "colon": ":"}


CSV_DELIMITER_WORDS = {",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe", " ": "space", ":": "colon"}


@contextmanager
def table_width_filter() -> Iterator[Path]:
    """pdfmd_lua/table_width.lua, for --lua-filter. The filter appends a line to PDFMD_TABLEWIDTH_LOG for every table
    it resizes; tablewidth_note() reads that back (v3.28.18)."""
    log = Path(tempfile.gettempdir()) / f"pdfmd-tablewidth-{os.getpid()}.log"
    log.unlink(missing_ok=True)
    os.environ["PDFMD_TABLEWIDTH_LOG"] = str(log)
    with core.lua_filter_file(TABLE_WIDTH_LUA_FILTER, "pdfmd-tablewidth-") as path:
        yield path


def tablewidth_note(md_path, note) -> None:
    """Say that the table-width filter resized tables in the build just made, once (AUTO TABLEWIDTH), and forget it."""
    name = os.environ.get("PDFMD_TABLEWIDTH_LOG")
    if not name:
        return
    log = Path(name)
    try:
        seen = set(log.read_text(encoding="utf-8").split())
        log.unlink(missing_ok=True)
    except OSError:
        return
    count = sum(1 for mark in seen if mark.isdigit())
    widened = sum(1 for mark in seen if "w" in mark)
    narrowed = sum(1 for mark in seen if "c" in mark)
    mismatched = sum(1 for mark in seen if mark.endswith("m"))
    if any(mark.endswith("s") for mark in seen):
        emit("note", "table-style-office", "NOTE  table-style: zebra and rules are skipped in Word and ODT")
    if mismatched:
        emit("note", "table-measure-shape",
             f"NOTE  column-estimate: measurement shape did not match {mismatched} table(s); using count for them. "
             "Set column-estimate: count in pdfmd-options to select counting explicitly.")
    if count:
        note("TABLEWIDTH", f"{md_path}: {count} wide table{'s' if count != 1 else ''} had no column widths (or "
                           "`column-widths: force` is set); pdfmd balanced the columns (--no-auto tablewidth stops it)")
    if widened:
        note("TABLEWIDTH", f"{md_path}: {widened} table{'s' if widened != 1 else ''} had a column too narrow for its "
                           "longest word; pdfmd widened it and took the room from the others (`column-widths: keep` "
                           "leaves the widths as written)")
    if narrowed:
        note("TABLEWIDTH", f"{md_path}: {narrowed} table{'s' if narrowed != 1 else ''} had a column wider than its "
                           "longest cell plus the ceiling margin; pdfmd narrowed it (`column-word-ceil: off` stops it)")


# Text tables Pandoc does not read as tables (v3.31.47-52, entry 3el): ASCII tables without the inner `+` of a grid table
# (what chat models write for "a plain-text table", lazy forms too), box-drawing tables, psql and MySQL console output,
# Org-mode tables (`|---+---|`) and `|` lines with no separator row.
# pdfmd_tables/ascii.py turns them into pipe tables, in memory (a temporary copy, the file is never touched). pdfmd-options: table-ascii: repair (the default, one WARN per table) | note (leave
# it, say so) | off.
TABLE_ASCII_MODES = ("repair", "note", "off")


ORG_CAPTION_RE = re.compile(r"^ {0,3}#\+CAPTION(?:\[[^\]]*\])?:", re.MULTILINE | re.IGNORECASE)


def table_ascii_mode(md_path: Path, metadata_files: list[Path]) -> str:
    """The `table-ascii` option (documented above), checked: a word that is not one of the choices stops the build."""
    value = core.first_pdfmd_option(md_path, metadata_files, "table-ascii")
    if value is None:
        return "repair"
    word = {True: "repair", False: "off"}.get(value, str(value).strip().casefold())
    if word not in TABLE_ASCII_MODES:
        raise UsageError(f"pdfmd-options table-ascii: {value!r} is not one of {', '.join(TABLE_ASCII_MODES)}")
    return word


def box_cap(text: str, document: Path | None, metadata_files) -> tuple[int | None, str | None]:
    from .box import BOX_START

    if not BOX_START.search(text):
        return None, None
    limits = core.load_package("pdfmd_config.limits")
    return limits.read_budget("table-box", document, metadata_files).caps[1]


def repair_ascii_text(text: str, mode: str, label: str, *, reader: str | None = None, source=None,
                      line_shifts: list[tuple[int, int]] | None = None, boxes_only: bool = False,
                      columns: int | None = None, document: Path | None = None, metadata_files=()) -> str:
    """``text`` with its ASCII tables turned into pipe tables (mode `repair`), or unchanged with a NOTE for each (`note`);
    ``label`` names the file in the messages. Nothing to say, and nothing done, when there is no such table."""
    if mode == "off":
        return text
    try:
        from pdfmd_tables.ascii import repair_ascii_tables
    except ImportError:
        return text
    document = document or source
    maximum, layer = box_cap(text, document, metadata_files)
    fixed, repairs = repair_ascii_tables(text, reader=reader, line_shifts=line_shifts if mode == "repair" else None,
                                         canonical_spans=not boxes_only, boxes_only=boxes_only, columns=columns,
                                         max_box_bytes=maximum)
    for repair in repairs:
        if repair.kind == "box-limit":
            limits = core.load_package("pdfmd_config.limits")
            key = "table-box-max-bytes"
            if limits._first_report(source, key, str(repair.line)):
                emit("note", "table-box-limit",
                     f"NOTE  table-box-limit: {label}, line {repair.line}: kept a box as written because it exceeds "
                     f"{key} ({maximum}, set by {layer}). " + limits.read_cap_advice(key, document, None),
                     source=source, line=repair.line)
            continue
        if repair.kind == "mixed-box":
            emit("note", "table-ascii-mixed-box",
                 f"NOTE  table-ascii-mixed-box: {label}, line {repair.line}: kept a box with both closed corners "
                 "and bare horizontal rules as written. Use closed corners throughout or bare rules throughout "
                 "to import it as a table.",
                 source=source, line=repair.line)
            continue
        if repair.kind == "extras":          # a pipe table that was fine: only the `#+` lines around it were dealt with
            if mode != "note":
                for problem in repair.problems:
                    emit("warning", "table-ascii", f"WARN  table-ascii: {label}, line {repair.line}: {problem}", source=source, line=repair.line)
            continue
        shape = f"{repair.columns} columns, {repair.rows} row{'s' if repair.rows != 1 else ''}"
        if mode == "note":
            emit("note", "table-ascii", f"NOTE  table-ascii: {label}, line {repair.line}: {repair.what} ({shape}) that Pandoc does not read as a "
                  "table; pdfmd-options: table-ascii: repair rewrites it as a pipe table, off ends this note")
            continue
        emit("warning", "table-ascii", f"WARN  table-ascii: {label}, line {repair.line}: {repair.what} was read as a pipe table ({shape}); "
              "pdfmd-options: table-ascii: off keeps it as written", source=source, line=repair.line)
        for problem in repair.problems:
            emit("warning", "table-ascii", f"WARN  table-ascii: {label}, line {repair.line}: {problem}", source=source, line=repair.line)
    return text if mode == "note" else fixed
