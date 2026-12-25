"""`report-build: route` (the default, v3.32.14, entry 3ek): the report is built by the build of one document.

The files of the folder go to `convert_one()` as the first file and its parts, the way a parts-mode scaffold and its parts do
(`extra_inputs`), so the report gets everything a single document gets: the document font and the math font, `-f/--font`, the
retry with another font when a glyph is missing, the engine chain with the Typst and Calibre routes, `citation-engine`, the
cache route, the style sheets, the table-width note, the budgets and `--strict`. What is the report's own stays here: the
files and their order, the metadata found for the folder, the name `book.EXT`, the chapters' stamps (`REPORT_BUILD`), and the
lines that say which files went in.

`report-build: patch` keeps the report's own Pandoc command over the file list (see `pdfmd_report.run`). `core` is the
`pdfmd` module (see there)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pdfmd_base import UsageError, result_event
from pdfmd_log import emit, emit_outcome, is_muted

BUILDS = ("route", "patch")
DEFAULT_BUILD = "route"


def resolve_build(core, first: Path, metadata_files: list[Path]) -> str:
    """`pdfmd-options: report-build`, else `route`."""
    value = core.first_pdfmd_option(first, metadata_files, "report-build")
    if value is None or value == "":
        return DEFAULT_BUILD
    word = str(value).strip().lower()
    if word not in BUILDS:
        raise UsageError(f"pdfmd-options: report-build: {value!r} is not one of {', '.join(BUILDS)}")
    return word


def output_paths(core, args, target_format: str, export=None) -> tuple[Path, Path]:
    """Where the report is written: `book.EXT` in the current folder, or in/at what `-o` names. As it is written, and with the
    links in it followed."""
    output_kind = export.primary if export else target_format
    extension = core.output_extension_for(output_kind)
    if export and args.out:
        from pdfmd_crop.targets import check_suffix, output_folder
        many = export.keep_pdf or len(export.formats) > 1
        if not many:
            check_suffix(args.out, export.primary)
        output_folder(args.out, many, create=not (args.json and args.dry_run))
    if (export or (target_format == "pdf" and args.crop)) and len(args.path or []) == 1:
        source = args.path[0].resolve()
        name = (source.name if source.is_dir() else source.stem) + extension
        if args.out is None:
            place = (Path.cwd() if args.destination_cwd else source if source.is_dir() else source.parent) / name
            return place, place
        if args.out.is_dir() or not args.out.suffix:
            if not (args.json and args.dry_run):
                args.out.mkdir(parents=True, exist_ok=True)
            return args.out / name, (args.out / name).resolve()
    if args.out:
        # Check is-a-directory BEFORE adding a default suffix -- a dot-less directory name (e.g. "out/") would otherwise
        # get ".pdf" appended to the directory's own name instead of being used as a directory.
        output = args.out / f"book{extension}" if args.out.is_dir() else core.default_output_path(args.out, output_kind)
    else:
        output = Path.cwd() / f"book{extension}"
    return output, output.resolve()


def is_chapter_name(file: Path) -> bool:
    return file.suffix.lower() == ".md"


def destinations(core, output: Path, export=None, target_format: str = "", siblings=()) -> list[tuple[str, Path]]:
    """(format, file) for what a build of ``output`` writes; ``siblings`` are the other targets of a list, each built by itself."""
    from pdfmd_crop.images import KINDS

    return [*([] if export and not export.keep_pdf else [(target_format, output)]), *(export.destinations(output).items() if export else ()),
            *((name if name in KINDS else "", output.with_name("book" + core.output_extension_for(name))) for name in siblings)]


def with_pages(core, planned, document: Path, metadata) -> list[tuple[str, Path]]:
    """``planned`` and the page files that an earlier export of several pages left under the same names."""
    if not planned:
        return []
    from pdfmd_crop.build import page_folder
    from pdfmd_crop.images import written_pages

    folder = page_folder(document, metadata)
    return [*planned, *((kind, page) for kind, target in planned for page in written_pages(target, kind, folder))]


def numbered_names(core, planned, listed: list[Path], document: Path, metadata) -> list[Path]:
    """With `rewrite: false`, those of the ``listed`` files that earlier runs wrote as numbered copies of the output (`book (1).html`)."""
    from pdfmd_output import is_numbered, rewrite_template, rewrite_wanted

    if not listed or rewrite_wanted(document, metadata):
        return []
    template = rewrite_template(document, metadata)
    return [target.with_name(file.name) for file in listed for _, target in planned if is_numbered(file.name, target, template)]


def output_folders(planned, out: Path | None, document: Path, metadata) -> list[Path]:
    """The folders this run writes in: the one ``-o`` names, and those that take the pages of a picture format."""
    from pdfmd_crop.build import page_folder
    from pdfmd_crop.images import KINDS, ONE_FILE

    folders = []
    if out is not None and planned:
        folder = planned[0][1].parent.absolute()
        if os.path.realpath(folder) != os.path.realpath(Path.cwd()):            # the current folder is no folder for outputs
            folders.append(folder)
    pages = [target.with_suffix("").absolute() for kind, target in planned if kind in KINDS and kind not in ONE_FILE]
    return [*folders, *(pages if pages and page_folder(document, metadata) else ())]


def same_place(left: Path, right: Path) -> bool:
    """Whether two paths are one name in one folder, in any letter case where the disk makes no difference. A link in the last
    place is itself and not what it leads to, so another name of the same file is another place."""
    from unicodedata import normalize

    if left.name != right.name and normalize("NFC", left.name).casefold() != normalize("NFC", right.name).casefold():
        return False
    parents = [Path(os.path.realpath(path.parent)) for path in (left, right)]
    try:
        if parents[0] != parents[1] and not parents[0].samefile(parents[1]):
            return False
    except OSError:
        return False
    if left.name == right.name:
        return True
    from pdfmd_output import _case_insensitive

    return _case_insensitive(parents[0])


def name_missing(core, missing: list) -> None:
    """Say which files the document should have had and why each is not in it."""
    from pdfmd_run.undecodable import message

    for file, error in missing:
        if isinstance(error, UnicodeDecodeError):
            emit("error", "input-not-text", message(error) or str(error), file=sys.stderr)
        else:
            emit("error", "report-file-unusable", f"{core.display_path(file)}: {error}", file=sys.stderr)


def name_empty(core, folders: list[Path]) -> list[Path]:
    """Warn about the folders given that hold no chapter; return those --strict counts, none when the warning is muted."""
    for folder in folders:
        emit("warning", "report-folder-empty", f"WARN  {core.display_path(folder)}: no Markdown (.md) file in this folder, so the report "
             "has nothing from it", file=sys.stderr, source=folder)
    return [] if is_muted("report-folder-empty") else folders


def name_closed(core, folders: list[Path]) -> list[Path]:
    """Warn about the folders below a given one that cannot be opened; return those --strict counts, none when the warning is muted."""
    for folder in folders:
        emit("warning", "report-folder-closed", f"WARN  {core.display_path(folder)}: this folder cannot be opened, so chapters in it are not "
             "in the report", file=sys.stderr, source=folder)
    return [] if is_muted("report-folder-closed") else folders


def keep_unread(core, unread: list[Path], written: list[tuple[str, Path]]) -> None:
    """Refuse to write over a file the build no longer knows: one left out as unreadable, or one named that is no chapter. A link
    at the output's place, symbolic or hard, leads to such a file as well."""
    for file, (target_format, output) in ((file, item) for file in unread for item in written):
        try:
            clash = output.samefile(file)
        except (OSError, RuntimeError):                    # no such output yet
            continue
        if not clash:
            continue
        if target_format == core.ASSEMBLED_FORMAT:
            raise UsageError(f"{core.display_path(output)} is one of the files being assembled; "
                             f"pick another name (the default is NAME{core.ASSEMBLED_SUFFIX})")
        raise UsageError(f"{core.display_path(output)} is the source itself; the {target_format} output would replace it. "
                         "Give another name with -o, or another folder.")


def build(core, *, args, files: list[Path], excluded: list[Path], metadata, metadata_files: list[Path], target_format: str,
          engines: list[str], variables: list[str], pandoc_options: list[str], stamp_overrides: dict, embed_request,
          no_auto: list[str] | None, chapters: dict, notes: list[str], output: Path, export=None) -> None:
    preambles: list[Path] = []
    if target_format in {"pdf", *core.TEX_STANDALONE_FORMATS}:
        preambles = core.document_preambles(files[0], pandoc_options, no_auto, metadata_files)
        core.announce_preambles(preambles)
    for note in notes:
        emit("note", "report-route-note", f"NOTE  {note}")
    given = None if metadata is core.AUTO_METADATA_DISABLED else metadata
    core.REPORT_BUILD.clear()
    core.REPORT_BUILD.update(chapters=chapters, files=list(files), base=core.report_common_folder(files))
    try:
        built = core.convert_one(files[0], None, False, args.font, engines, variables, args.slide_level, pandoc_options,
                                 given, output, preambles, target_format=target_format, from_format=args.from_format,
                                 no_auto=args.no_auto, verbose=args.verbose, debug=args.debug,
                                 stamp_overrides=stamp_overrides, keep_aux=args.keep_aux, backup=args.backup,
                                 backup_format=args.backup_format, extra_inputs=list(files[1:]) or None,
                                 cache_cli=args.cache, embed=embed_request, trust_embedded=args.trust_embedded,
                                 self_contained=args.self_contained, output_resolved=True, export=export)
    finally:
        core.REPORT_BUILD.clear()
    result_event("build", built, None if export else target_format)
    ok = bool(built[1])
    for file in files:
        if not core.has_chapter_field(file):
            emit("warning", "report-chapter-unnumbered", f"[WARNING] unnumbered Markdown included: {core.display_path(file)}")
        emit("normal", None, f"OK    {core.display_path(file)}")
    for file in excluded:
        emit("normal", None, f"SKIP  {core.display_path(file)}")
    if metadata is not core.AUTO_METADATA_DISABLED:
        for metadata_file in metadata_files:
            if args.metadata_file is None:
                core.AUTO_LOG.record_file("YAML", metadata_file, args.verbose)
            else:
                emit("normal", None, f"YAML  {core.display_path(metadata_file)}")
    core.AUTO_LOG.flush(shown=not args.verbose)
    output = getattr(built, "output", None) or output
    emit("result" if ok else "error", "report-result", f"{'OK  ' if ok else 'FAIL'}  REPORT  {core.display_path(output)}" + core.time_label(built) + core.engine_label(built))
    if args.verbose:
        for line in core.time_breakdown(built):
            emit("verbose", None, line)
    emit_outcome(built[2], ok, full_text=getattr(built, "diagnostics", None))
    if getattr(built, "record_path", None) and (args.verbose or not ok):
        emit("verbose" if ok else "error", "report-record", f"{'      full record: ' if not ok else 'RECORD  '}{core.under_home(built.record_path)}",
             counted=False)
    if not ok:
        raise SystemExit(1)
    if args.open:
        core.open_file(output)
    if getattr(built, "degraded_success", False):
        raise SystemExit(core.load_package("pdfmd_profile.degraded").EXIT_CODE)
