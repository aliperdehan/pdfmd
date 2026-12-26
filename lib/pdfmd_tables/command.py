"""The tables' commands and settings: the cap and cell reader of a `.csv` table (`csv_defaults`, with `CSV_CUTS`), the `.csv` filter's
arguments (`csv_table_filter_args`, `csv_file_args`), the table-keep row count Pandoc gets (`table_keep_metadata`), and
`--extract-tables` / `--expand-tables` (`tables_command`).

Moved out of `pdfmd.py` unchanged (v3.33.24, SPLIT.md), with `CSV_CUTS`. `core` is the `pdfmd` module, bound when the module is first
loaded (a stand-in in `pdfmd.py` loads it on the first call; the first binding wins); the pdfmd names the code uses
(`AUTO_METADATA_DISABLED`, `CSV_DEFAULTS`, `CSV_DELIMITER_NAMES`, `CSV_DELIMITER_WORDS`, `CSV_ENV`, `CSV_NOTE_ENV`, `TABLE_KEEP_ENV`,
`atomic_write_text`, `auto_disabled`, `backup_before_edit`, `cache_root`, `contains_csv_table`, `csv_count`, `csv_is_off`,
`csv_note_mode`, `display_path`, `find_markdown`, `find_metadata`, `first_pdfmd_option`, `option_flag`, `pandoc_version`,
`frontmatter_pdfmd_options`, `option_flag_number`, `option_sources`, `plan_scaffold`, `read_text_best_effort`,
`resolve_from_format`, `SOFFICE_TIMEOUT_NOW`, `soffice_limit`, `table_keep_count` and `which`) are
read as `core.X` when it runs. `core.cache_root`, `core.pandoc_version`, `core.resolve_soffice` and `core.which` are patched by tests
as `pdfmd.X`. `csv_defaults`, `csv_table_filter_args` and `table_keep_metadata` are called from functions that stay in `pdfmd.py`
through the stand-ins there.
"""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from pdfmd_base import EMBEDDED_RESOURCE_ROOT, LIVE_PROJECT, UsageError, core
from pdfmd_log import emit


CSV_CUTS = ("ends", "head")


def csv_defaults(md_path: Path | None, metadata_files: list[Path] = ()) -> dict:
    """The cap, the header rule and the cell reader of every `.csv` div of ``md_path`` (see CSV_DEFAULTS)."""
    chosen = dict(core.CSV_DEFAULTS)
    option = core.first_pdfmd_option(md_path, list(metadata_files), "csv") if md_path is not None else None
    where = core.display_path(md_path) if md_path is not None else "csv"
    if option is not None and not isinstance(option, dict):
        if core.option_flag(option) is None:
            raise UsageError(f"{where}: pdfmd-options.csv must be a mapping (rows, cols, header, reader) or on/off, not {option!r}")
        option = {"enabled": option}                   # `csv: off`: no caps to read (csv_is_off acts on it)
    option = option or {}
    for key in ("rows", "cols"):
        value = os.environ.get(core.CSV_ENV[key])
        if value is None and option.get(key) is not None:
            value = option[key]
            if core.csv_count(value) is None:
                raise UsageError(f"{where}: pdfmd-options.csv.{key} must be a whole number or all, not {value!r}")
        if value is not None and core.csv_count(value) is not None:
            chosen[key] = core.csv_count(value)
    if option.get("header") is not None:
        flag = core.option_flag(option["header"])
        if flag is None:
            raise UsageError(f"{where}: pdfmd-options.csv.header must be true or false, not {option['header']!r}")
        chosen["header"] = flag
    if option.get("reader"):
        chosen["reader"] = str(option["reader"]).strip()
    if option.get("delimiter"):
        text = str(option["delimiter"]).strip()
        if text.casefold() != "auto" and text.casefold() not in core.CSV_DELIMITER_NAMES and len(text) != 1:
            raise UsageError(f"{where}: pdfmd-options.csv.delimiter must be auto, a name "
                             f"({', '.join(core.CSV_DELIMITER_NAMES)}) or one character, not {text!r}")
        chosen["delimiter"] = text.casefold() if len(text) > 1 else text
    if option.get("cut"):
        cut = str(option["cut"]).strip().casefold()
        if cut not in CSV_CUTS:
            raise UsageError(f"{where}: pdfmd-options.csv.cut must be ends or head, not {option['cut']!r}")
        chosen["cut"] = cut
    note = os.environ.get(core.CSV_NOTE_ENV)
    if note is None and option.get("note") is not None:
        note = option["note"]
        if core.csv_note_mode(note) is None:
            raise UsageError(f"{where}: pdfmd-options.csv.note must be short, off or full, not {note!r}")
    if note is not None and core.csv_note_mode(note) is not None:
        chosen["note"] = core.csv_note_mode(note)
    return chosen


def table_keep_metadata(md_path: Path | None, metadata_files: list[Path] = ()) -> list[str]:
    """``["-M", "tablekeep=N"]`` when the command line or `pdfmd-options.table-keep` names N, else []."""
    value = os.environ.get(core.TABLE_KEEP_ENV)
    if value is None and md_path is not None:
        value = core.first_pdfmd_option(md_path, list(metadata_files), "table-keep")
    if value is None or str(value).strip() == "":
        return []
    found = core.table_keep_count(value)
    if found is None:
        where = core.display_path(md_path) if md_path is not None else "table-keep"
        raise UsageError(f"{where}: pdfmd-options.table-keep must be a whole number of rows (0 lets every table break), "
                         f"not {value!r}")
    return ["-M", f"tablekeep={found}"]


def csv_resource_folders(document, files, metadata, no_auto, options):
    """Match the CSV filter's search order, including Pandoc's resource directories."""
    from pdfmd_config.pandoc_defaults import defaults_value, option_arguments

    live = LIVE_PROJECT.get()
    if live is not None:
        project, cwd, _ = live
        return (cwd, project)
    cwd = core.pandoc_working_directory(core.metadata_cwd(metadata, document.parent))
    automatic = core.resource_path_option(document.parent, cwd, metadata, document=document, no_auto=no_auto)
    explicit = [value for flag, value in option_arguments(options) if flag == "--resource-path" and value]
    resources = [part for value in reversed(explicit) for part in value.split(os.pathsep)]
    if automatic:
        resources = [*automatic[1].split(os.pathsep), *resources]
    elif not resources:
        try:
            defaults = defaults_value("resource-path", options, cwd)
        except (UsageError, OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            defaults = None
        resources = defaults if isinstance(defaults, list) else str(defaults or "").split(os.pathsep)
    return tuple(dict.fromkeys([cwd, *(file.parent for file in files),
                               *(cwd / item for item in resources if isinstance(item, str))]))


def sheet_map_args(cache, mapping):
    """Only reuse a cache map whose contents match this build's checked paths."""
    from pdfmd_base.path_maps import store_path_map

    if not mapping:
        return []
    payload = (json.dumps(mapping, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    digest = hashlib.sha1(payload).hexdigest()
    name = hashlib.sha1(payload[:-1]).hexdigest()[:16]
    target = cache / "maps" / f"{name}.json"
    if not store_path_map(target, payload):
        return []
    return ["-V", f"pdfmd-sheet-map={target}", "-V", f"pdfmd-sheet-root={cache}",
            "-V", f"pdfmd-sheet-map-sha1={digest}"]


def csv_file_args(files, document, metadata=(), no_auto=None, options=(), *, folders=None, workbook_folder=None):
    """Approve direct CSVs and convert workbook sheets under the same path policy."""
    from pdfmd_config import ISOLATED
    from pdfmd_config.linked import linked_files
    from pdfmd_config.limits import TOOL_PATHS, _first_report, granted, permission_advice, trusted_roots
    from pdfmd_config.project_styles import inside_project
    from . import scan, sheets

    live = LIVE_PROJECT.get()
    base = live[0] if live else document.resolve().parent
    isolated = ISOLATED.get()
    allow = live is None and not isolated and granted(TOOL_PATHS)
    roots = [base]
    if live:
        roots.extend(Path(place).resolve() for place in live[2])
    if live is None and not (isolated or allow):
        roots.extend(trusted_roots(document))
        roots.extend(linked_files(document))          # single files: `--trust-file`
    embedded = EMBEDDED_RESOURCE_ROOT.get()
    if live is None and embedded and embedded[0] == document:
        roots.append(embedded[1])
    cache = core.cache_root().resolve() / "sheets"
    direct, mapping, seen = {}, {}, set()
    search_folders = folders
    for source in files:
        for name, sheet in scan.csv_file_references(core.read_text_best_effort(source)):
            workbook = sheets.is_spreadsheet(name)
            key = f"{name}|{sheet}" if workbook else name
            if (workbook, key) in seen:
                continue
            seen.add((workbook, key))
            try:
                if workbook:
                    origin = live[1] if live else workbook_folder or source.parent
                    path = (origin / name).resolve()
                else:
                    if search_folders is None:
                        search_folders = csv_resource_folders(document, files, metadata, no_auto, options)
                    path = next((candidate.resolve() for folder in search_folders
                                 if (candidate := folder / name).is_file()), None)
                    if path is None:
                        continue
                permitted = allow or any(inside_project(path, root) for root in roots)
                if live and inside_project(path, base / ".git"):
                    permitted = False
                if not permitted:
                    kind = "spreadsheet" if workbook else "csv"
                    if not workbook:
                        direct[key] = ""
                    if _first_report(document, f"{kind}-path", str(path)):
                        boundary = "project folder" if live else "document folder"
                        message = f"ignored {kind} file {name!r} outside the {boundary}."
                        if not live:
                            advice = ("Use --profile off to allow project paths through the usual permissions."
                                      if isolated else permission_advice(document, document, TOOL_PATHS, once_only=True,
                                                                         preserve_command=True))
                            if not isolated:
                                quote = subprocess.list2cmdline if os.name == "nt" else shlex.join
                                advice += f" Allow it for this document with `{quote(['pdfmd', '--trust-file', str(path), str(document.resolve())])}`."
                            message += " " + advice
                        emit("warning", "spreadsheet-path-refused" if workbook else "csv-path-refused",
                             f"WARN  {core.display_path(document)}: {message}", file=sys.stderr, source=document)
                    continue
                if workbook:
                    if not path.is_file():
                        raise FileNotFoundError(path)
                    if cache.resolve() != cache:
                        continue
                    csv = sheets.cached_csv(path, sheet or None, cache).resolve()
                    if inside_project(csv, cache) and csv.is_file():
                        mapping[key] = csv.as_posix()
                else:
                    direct[key] = path.as_posix()
            except (OSError, RuntimeError, ValueError, sheets.SheetError) as error:
                if workbook:
                    said = "no such file" if isinstance(error, FileNotFoundError) else error
                    emit("warning", "spreadsheet-unreadable", f"WARN  {core.display_path(source)}: {name}: {said}",
                         file=sys.stderr, source=source)
    args = sheet_map_args(cache, mapping)
    if direct:
        scratch = core.load_package("pdfmd_filters").temporary_filter_directory("pdfmd-csv-")
        target = Path(scratch) / "paths.json"
        target.write_text(json.dumps(direct, ensure_ascii=False), encoding="utf-8")
        args += ["-V", f"pdfmd-csv-paths={target}"]
    return args


def csv_table_filter_args(sources: Path | list[Path], no_auto: list[str] | None,
                          csv_filter_path: Path, metadata_files: list[Path] = (), *, document: Path | None = None, pandoc_options: list[str] = ()) -> list[str]:
    """``--lua-filter`` for CSV_TABLE_LUA_FILTER, only when actually needed.

    Mirrors crossref_filter_args()'s own shape and reasoning: silently a
    no-op when --no-auto csvtable disables it or no source actually uses
    a `.csv` div. Must run BEFORE the table-width filter (the caller is
    responsible for that ordering) so a CSV-generated table gets the same
    width-balancing pass a hand-written one would.
    """
    if core.auto_disabled(no_auto, "csvtable"):
        return []
    files = sources if isinstance(sources, list) else [sources]
    if not any(core.contains_csv_table(file) for file in files):
        return []
    if core.csv_is_off(files[0], metadata_files):               # `csv: off`: the div stays as written
        return []
    args = ["--lua-filter", str(csv_filter_path)]
    args += csv_file_args(files, document or files[0], metadata_files, no_auto, pandoc_options)
    chosen = csv_defaults(files[0], metadata_files)
    for key, value in chosen.items():            # only what differs: the filter's own defaults are the same
        if key == "delimiter":
            value = core.CSV_DELIMITER_WORDS.get(value, value)     # a name survives -M, a tab or a colon would not
        if value != core.CSV_DEFAULTS[key]:
            args += ["-M", f"pdfmd-csv-{key}={str(value).lower() if isinstance(value, bool) else value}"]
    return args


@contextlib.contextmanager
def table_soffice_limit(document: Path, owner: Path, metadata: list[Path]):
    """Keep the ambient cap and the resolved limits of the source and report."""
    from pdfmd_config.limits import MISSING, number_parser, option_value, resolve, timeout_rank

    previous = core.SOFFICE_TIMEOUT_NOW
    if os.environ.get("PDFMD_NO_SOFFICE"):
        yield
        return
    key = "soffice-timeout"
    part_limit = option_value(core.frontmatter_pdfmd_options(document), key) if document != owner else MISSING
    limit = resolve(owner, metadata, key, core.SOFFICE_TIMEOUT, number_parser(key),
                    rank=timeout_rank, extra=() if part_limit is MISSING else [(document, part_limit)])
    core.SOFFICE_TIMEOUT_NOW = min(previous, limit, key=timeout_rank) if previous is not None else limit
    try:
        yield
    finally:
        core.SOFFICE_TIMEOUT_NOW = previous


def tables_command(args, pandoc_options=()) -> int:
    """Rewrite tables as `.csv` blocks, expand them, or save normalised pipe tables."""
    try:
        import pdfmd_tables as tables
    except ImportError:
        emit("error", "tables-package", "ERROR  --extract-tables needs the pdfmd_tables package (a full install of pdfmd-cli).", file=sys.stderr)
        return 1
    if args.extract_inline_csv and not args.expand_tables:
        args.extract_tables = True
    if args.extract_tables and args.expand_tables:
        emit("error", "table-command-conflict", "ERROR  --extract-tables and --expand-tables are opposites; pick one.", file=sys.stderr)
        return 1
    if args.fix_tables is not None and (args.path or args.extract_tables or args.expand_tables):
        emit("error", "fix-tables-conflict", "ERROR  --fix-tables takes one file and is a separate command from --extract-tables and --expand-tables.", file=sys.stderr)
        return 1
    pandoc = core.which("pandoc") if args.fix_tables is None else None
    names = [name for name in re.split(r"[,\s]+", args.table_names or "") if name] or None
    only_tables: set[int] | None = None
    if args.table_numbers:
        only_tables = set()
        for piece in re.split(r"[,\s]+", args.table_numbers.strip()):
            span = re.fullmatch(r"(\d+)(?:-(\d+))?", piece)
            if not span or int(span.group(1)) < 1:
                emit("error", "table-numbers-invalid", f"ERROR  --table-numbers: {piece!r} is not a table number (1, 3 or 2-4)", file=sys.stderr)
                return 1
            only_tables.update(range(int(span.group(1)), int(span.group(2) or span.group(1)) + 1))
    csv_filter = None
    try:
        import pdfmd_lua
        csv_filter = pdfmd_lua.path("csv_table")
    except ImportError:
        pass
    documents: list[Path] = []
    scaffolds = {}        # a part -> the report plan it belongs to
    if args.fix_tables is not None:
        document = args.fix_tables.resolve()
        if not document.is_file() or document.suffix.lower() not in core.MARKDOWN_LIKE_SUFFIXES:
            emit("error", "fix-tables-input", f"ERROR  --fix-tables needs a Markdown file: {core.display_path(document)}", file=sys.stderr)
            return 1
        documents.append(document)
    for target in (() if args.fix_tables is not None else (args.path or [Path.cwd()])):
        try:
            document = core.find_markdown(target)
        except FileNotFoundError as error:
            emit("error", "table-input", f"ERROR  {error}", file=sys.stderr)
            return 1
        with contextlib.redirect_stderr(io.StringIO()):
            plan = core.plan_scaffold(document, [], args.no_auto, args.metadata_file)
        for item in (plan.files if plan else [document]):
            if item not in documents:
                documents.append(item)
            if plan:
                scaffolds[item] = plan
    if names and len(documents) > 1:       # a part given by name: the report's own file has no tables to name
        holding = [item for item in documents if tables.find_tables(item.read_text(encoding="utf-8"))]
        if len(holding) != 1:
            emit("error", "table-names-multiple", "ERROR  --table-names names the tables of one document; this is a document in parts "
                  f"with tables in {len(holding)} of its files (give the one part: pdfmd parts/NAME.md ...).",
                  file=sys.stderr)
            return 1
        names_for = holding[0]
    else:
        names_for = documents[0] if documents else None
    status = 0
    for document in documents:
        if args.fix_tables is not None:
            with document.open(encoding="utf-8", newline="") as source:
                text = source.read()
        else:
            text = document.read_text(encoding="utf-8")
        plan = scaffolds.get(document)
        owner = plan.scaffold if plan else document    # the report a part is built into: its folder and reader
        base = owner.parent
        found = core.find_metadata(base.resolve(), args.metadata_file, document_stem=owner.stem, document=owner)
        linked = [] if found is core.AUTO_METADATA_DISABLED or found is None else (found if isinstance(found, list) else [found])
        reader = (args.from_format or "markdown") if core.auto_disabled(args.no_auto, "reader") \
            else (core.resolve_from_format(owner, args.from_format, linked)[0] or "markdown")
        prefix = re.sub(r"^[\d._ -]+", "", document.stem) + "-" if document != owner else ""
        try:
            if args.fix_tables is not None:
                from .prepass import table_repair, table_source

                body = text.removeprefix("\ufeff")
                fixed = table_source(body, core.display_path(document), reader=reader, colons=None,
                                     repair=table_repair(document, linked))
                from .settings import repair_ascii_text, table_ascii_mode

                fixed = repair_ascii_text(fixed, table_ascii_mode(document, linked), core.display_path(document),
                                          reader=reader, source=document, boxes_only=True, metadata_files=linked)
                result = tables.Extracted(text[:len(text) - len(body)] + fixed, changed=int(body != fixed))
            elif args.extract_tables:
                result = tables.extract(text, base, pandoc=pandoc, names=names if document == names_for else None, directory=args.tables_dir,
                                        inline=args.tables_inline, reader=reader,
                                        pandoc_version=core.pandoc_version() if pandoc else None,
                                        inline_csv=args.extract_inline_csv, prefix=prefix, only=only_tables)
            else:
                with table_soffice_limit(document, owner, linked):
                    result = tables.expand(text, base)
            if result.changed and pandoc and args.extract_tables:
                scratch_files: list[Path] = []
                try:
                    for name, data in result.files.items():     # the new document reads them: put them there for the check
                        target = base / name
                        if not target.exists():
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_text(data, encoding="utf-8")
                            scratch_files.append(target)
                    folders = csv_resource_folders(owner, plan.files if plan else [document], linked,
                                                   core.effective_no_auto(owner, args.no_auto), pandoc_options)
                    with table_soffice_limit(document, owner, linked):
                        problems = tables.same_tables(pandoc, text, result.text, base, csv_filter, reader, document=owner,
                                                      folders=folders, workbook_folder=document.parent)
                    if not problems:
                        result.report.append("checked: Pandoc reads the same tables from the new document")
                finally:
                    for target in scratch_files:
                        target.unlink(missing_ok=True)
                        try:
                            target.parent.rmdir()
                        except OSError:
                            pass
                if problems:
                    emit("error", "table-roundtrip", f"ERROR  {core.display_path(document)}: Pandoc would read different tables after the change "
                          f"({'; '.join(problems)}). Nothing was written.", file=sys.stderr)
                    status = 1
                    continue
        except tables.TablesError as error:
            emit("error", "table-command-error", f"ERROR  {core.display_path(document)}: {error}", file=sys.stderr)
            status = 1
            continue
        print(f"{core.display_path(document)}:")
        for line in result.report:
            warning = line.startswith("WARN  ")
            emit("warning" if warning else "note", "table-command-notice", f"  {line}", file=sys.stderr if warning else sys.stdout)
        if not result.changed:
            continue
        if args.dry_run:
            diff = difflib.unified_diff(text.split("\n"), result.text.split("\n"), "before", "after", lineterm="", n=1)
            print("\n".join(diff))
            for name in result.files:
                print(f"  would write {name}")
            continue
        backup = core.backup_before_edit(document, linked if args.fix_tables is not None else None)
        if backup is None:
            status = 1
            emit("error", "table-backup", f"ERROR  {core.display_path(document)}: not changed, since its backup could not be made.", file=sys.stderr)
            continue
        for name, data in result.files.items():
            target = base / name
            target.parent.mkdir(parents=True, exist_ok=True)
            core.atomic_write_text(target, data)
        core.atomic_write_text(document, result.text, newline="" if args.fix_tables is not None else None)
        print(f"  BACKUP  {core.display_path(backup)}")
        print(f"  WROTE   {core.display_path(document)}" + (f" and {len(result.files)} CSV file"
              f"{'' if len(result.files) == 1 else 's'}" if result.files else ""))
    return status
