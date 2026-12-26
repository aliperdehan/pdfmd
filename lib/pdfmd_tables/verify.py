"""Checking an extraction against Pandoc's own reading: the tables of the new document must be the tables of the old."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .convert import TablesError

from pdfmd_base import pandoc_run


def _tables(node, found: list) -> None:
    if isinstance(node, dict):
        if node.get("t") == "Table":
            found.append(node)
        for value in node.values():
            _tables(value, found)
    elif isinstance(node, list):
        for value in node:
            _tables(value, found)


def _normal(table: dict) -> dict:
    attr, caption, colspecs, head, bodies, foot = table["c"]
    widths = [round(spec[1]["c"], 3) if spec[1]["t"] == "ColWidth" else None for spec in colspecs]
    if len(widths) > 1 and len(set(widths)) == 1:
        widths = [None] * len(widths)        # equal shares are what a pipe table's equal dashes give: nobody chose them
    return {"id": attr[0], "classes": attr[1], "caption": caption, "aligns": [spec[0]["t"] for spec in colspecs],
            "widths": widths, "head": head, "bodies": bodies, "foot": foot}


def pandoc_tables(pandoc: str, text: str, directory: Path, *filters: Path, reader: str = "markdown",
                  csv_filter: Path | None = None, document: Path | None = None,
                  folders: tuple[Path, ...] | None = None, workbook_folder: Path | None = None) -> list[dict]:
    """The tables Pandoc reads from `text` with the build's asset lookup when supplied."""
    from .command import csv_file_args
    from .scan import inline_tabs
    from pdfmd_filters import document_filter_scope
    from pdfmd_lua import path as shipped_filter

    with tempfile.TemporaryDirectory(prefix="pdfmd-verify-") as folder, document_filter_scope():
        scratch = Path(folder) / "verify.md"
        scratch.write_text(inline_tabs(text), encoding="utf-8")
        command = [pandoc, "-f", reader, "-t", "json"]
        for item in (*([csv_filter] if csv_filter is not None else []), *filters):
            command += ["--lua-filter", str(item)]
            if item == csv_filter or item.resolve() == shipped_filter("csv_table"):
                command += csv_file_args([scratch], document or directory / scratch.name,
                                         folders=folders or (directory,), workbook_folder=workbook_folder or directory)
        done = pandoc_run(command + [str(scratch)], capture_output=True, text=True, encoding="utf-8", cwd=directory)
    if done.returncode != 0:
        raise TablesError("Pandoc could not read the result: " + done.stderr.strip())
    found: list = []
    _tables(json.loads(done.stdout), found)
    return [_normal(table) for table in found]


def same_tables(pandoc: str, before: str, after: str, directory: Path, csv_filter: Path | None,
                reader: str = "markdown", *, document: Path | None = None, folders: tuple[Path, ...] | None = None,
                workbook_folder: Path | None = None) -> list[str]:
    """What differs between the tables of `before` and of `after` (read with the CSV filter): [] when nothing."""
    from pdfmd_config.limits import scope

    # a document read as gfm is built as gfm+fenced_divs once it has a `.csv` block, so that is how it is read back
    after_reader = reader + "+fenced_divs" if reader.casefold().startswith("gfm") and "fenced_divs" not in reader else reader
    with scope():
        old = pandoc_tables(pandoc, before, directory, reader=reader, csv_filter=csv_filter, document=document,
                            folders=folders, workbook_folder=workbook_folder)
        new = pandoc_tables(pandoc, after, directory, reader=after_reader, csv_filter=csv_filter, document=document,
                            folders=folders, workbook_folder=workbook_folder)
    if len(old) != len(new):
        return [f"{len(old)} tables before, {len(new)} after"]
    problems = []
    for number, (one, other) in enumerate(zip(old, new), 1):
        for key in one:
            if one[key] != other[key]:
                problems.append(f"table {number}: {key} differs")
    return problems
