"""Word (.docx, .docm, .doc), OpenDocument (.odt, .ott) and Rich Text (.rtf) inputs routed through Pandoc into Markdown.

An office file into another office format is LibreOffice's, which keeps the look (`converts_directly()`); Pandoc does it when
LibreOffice is missing or was not wanted (`look_lost()` says so). Pictures that a file only links to: `linked.py`.
An old .doc becomes a .docx by LibreOffice first, only when it really is one (`_word_binary()`).

`office_to_markdown(source, directory)` is the shared first half for both conversion routes and a later
`pdfmd --import`: it validates the input container, runs Pandoc with `office_input.lua` to extract
Markdown in which text stays text, and the embedded pictures, into `directory`, and verifies that no
picture lies outside it.

The core seam reads `DISPLAY_ALIAS`, `HTML_TARGETS`, `OFFICE_INPUT_EXTENSIONS`, `PANDOC_MISSING`,
`display_path`, `html_settings`, `log_cmd`, `resolve_soffice` and `which`.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
from pathlib import Path
from tempfile import mkdtemp

from pdfmd_base import UsageError, core, pandoc_run
from pdfmd_log import emit


PANDOC_OFFICE_EXTENSIONS = frozenset({".docx", ".docm", ".doc", ".odt", ".ott", ".rtf"})

OFFICE_FORMAT_BY_SUFFIX = {
    ".docx": "docx",
    ".docm": "docx",
    ".doc": "docx",
    ".odt": "odt",
    ".ott": "odt",
    ".rtf": "rtf",
}

SAME_FORMAT_TARGETS = {
    ".docx": frozenset({"docx"}),
    ".doc": frozenset({"doc"}),
    ".odt": frozenset({"odt", "opendocument"}),
    ".rtf": frozenset({"rtf"}),
}

EMBEDDED_PICTURE_TARGETS = frozenset({
    "docx", "odt", "opendocument", "pptx", "epub", "epub2", "epub3", "rtf",
})

NO_PICTURE_TARGETS = frozenset({"txt", "plain", "ansi"})

# LibreOffice writes these itself: the look of the file stays, which Pandoc would not take over.
LIBREOFFICE_TARGETS = frozenset({"docx", "odt", "rtf", "doc", "fodt"})

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
COMMENTS_XML = "word/comments.xml"


def word_comment_count(path: Path) -> int:
    """Count `<w:comment>` entries in a `.docx`/`.docm` archive (0 if none, empty, or unreadable)."""
    import xml.etree.ElementTree as ET
    import zipfile

    if path.suffix.lower() not in (".docx", ".docm") or not path.is_file():
        return 0
    try:
        with zipfile.ZipFile(path, "r") as archive:
            if COMMENTS_XML not in archive.namelist():
                return 0
            data = archive.read(COMMENTS_XML)
    except (OSError, zipfile.BadZipFile, KeyError):
        return 0
    if b"comment" not in data:
        return 0
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return 0
    tag = f"{{{WORD_NS}}}comment"
    return sum(1 for elem in root.iter(tag))


def _word_binary(source: Path) -> bool:
    """Whether a file is Word's old binary format. LibreOffice takes any file named .doc: an RTF file, whose links to
    pictures it follows, plain text, or bytes without a meaning."""
    try:
        data = source.read_bytes()
    except OSError:
        return False
    return data.startswith(OLE2_MAGIC) and "WordDocument".encode("utf-16-le") in data


def _readable_directly(source: Path) -> bool:
    """Whether the file is what it is called. LibreOffice goes by the contents, not by the name, so the contents are looked at."""
    from .linked import is_rtf

    suffix = source.suffix.lower()
    if suffix == ".doc":
        return _word_binary(source)
    if suffix == ".rtf":
        try:
            return is_rtf(source)
        except OSError:
            return False
    try:
        _validate_container(source)
    except SystemExit:
        return False
    return True


def libreoffice_pair(source: Path, target_format: str) -> bool:
    """Whether LibreOffice can make `target_format` out of such a file with its look."""
    suffix, target = source.suffix.lower(), target_format.casefold()
    return target == "pdf" or (suffix in PANDOC_OFFICE_EXTENSIONS and target in LIBREOFFICE_TARGETS
                               and target not in SAME_FORMAT_TARGETS.get(suffix, ()))


# Options of the command line that shape the document, which LibreOffice would not know: Pandoc builds with them.
SHAPING = ("variable", "metadata_file", "css", "paper", "font", "header", "footer", "paragraph_spacing", "preset", "global_metadata", "kit",
           "pandoc_template", "pandoc_csl", "pandoc_bibliography", "width", "color", "table_numbers", "table_names", "calc", "calc_digits",
           "calc_round", "calc_subs", "numbered_references", "flavour", "translit", "body_class", "document_title")


def shaping_options(args) -> list[str]:
    """What the command line asks of the document itself, as it was written."""
    given = [f"--{name.replace('_', '-')}" for name in SHAPING if getattr(args, name, None)]
    return given + [str(word).split("=")[0] for word in getattr(args, "to_pandoc", None) or [] if str(word).startswith("-")]


def _pandoc_asked(source: Path, target: str, args) -> bool:
    """Whether the run names Pandoc for this: as the engine or the converter, by a reader, or by switching this route off."""
    if args is None:
        return False
    if getattr(args, "from_format", None) or core.auto_disabled(getattr(args, "no_auto", None), "officedirect"):
        return True
    first = (getattr(args, "engine", None) or "").split(",")[0].strip().casefold()
    if first:
        return not core.soffice_asked_first(first)
    metadata = core.scaffold_metadata_files(source, None, no_auto=getattr(args, "no_auto", None))
    named = core.load_package("pdfmd_bridge.converters").configured(source, metadata, target)
    return bool(named) and named[0] != "soffice"


def converts_directly(source: Path, target_format: str, args=None) -> bool:
    """Whether LibreOffice makes `target_format` out of `source` by itself, with no Pandoc between."""
    if target_format == "pdf":
        return True
    return (libreoffice_pair(source, target_format) and not shaping_options(args)
            and not _pandoc_asked(source, target_format.casefold(), args)
            and core.resolve_soffice() is not None and _readable_directly(source))


def look_lost(source: Path, target_format: str, args=None) -> None:
    """Say why Pandoc writes an office file out of an office file, unless the run asked for Pandoc."""
    if not libreoffice_pair(source, target_format) or _pandoc_asked(source, target_format.casefold(), args):
        return
    if core.resolve_soffice() is None:
        why = "LibreOffice, which keeps the look, was not found"
    elif given := shaping_options(args):
        why = f"LibreOffice, which keeps the look, does not know {', '.join(dict.fromkeys(given))}"
    else:
        return
    emit("warning", "office-look-lost", f"WARN  {core.display_path(source)}: {why}. Pandoc makes the {target_format.casefold()}: text, tables and "
         "pictures stay; fonts, colours and page layout do not.", file=sys.stderr)


def office_origin(path: Path | None) -> Path | None:
    """Original Office input path when `path` is a scratch Markdown produced from .docx/.odt/.rtf."""
    if path is None or not core.DISPLAY_ALIAS:
        return None
    alias = core.DISPLAY_ALIAS.get(path)
    if alias is None:
        try:
            alias = core.DISPLAY_ALIAS.get(path.resolve())
        except OSError:
            alias = None
    from .outside import wanted

    if alias is not None and (alias.suffix.lower() in PANDOC_OFFICE_EXTENSIONS or wanted()):       # a Markdown file from outside goes the same way
        return alias
    return None


def is_office_routed(path: Path | None) -> bool:
    """Whether `path` is a scratch Markdown converted from a .docx, .odt or .rtf input."""
    return office_origin(path) is not None


def folder_anchor(path: Path) -> Path:
    """The path whose folder anchors project metadata, config and reference-doc discovery."""
    return office_origin(path) or path


def wants_pandoc_route(source: Path, target_format: str, *, export=None, args=None) -> bool:
    """Whether `source` should route through Pandoc Markdown rather than direct LibreOffice PDF."""
    return (
        source.suffix.lower() in PANDOC_OFFICE_EXTENSIONS
        and not converts_directly(source, target_format, args)
        and export is None
    )


def same_format_error(source: Path, target_format: str) -> str | None:
    """One-sentence refusal when `target_format` is the same format as `source`, else None."""
    suffix = source.suffix.lower()
    same = SAME_FORMAT_TARGETS.get(suffix)
    if same and target_format.casefold() in same:
        return (
            f"{core.display_path(source)}: the file is already in {target_format.casefold()} format; "
            "choose another output format."
        )
    return None


def refusal_message(source: Path, *, target_format: str = "pdf") -> str:
    """Clear refusal for office files or combinations without a supported route."""
    suffix = source.suffix.lower()
    shown = core.display_path(source)
    if suffix in PANDOC_OFFICE_EXTENSIONS:
        return (
            f"{shown}: PDF output from {suffix} uses LibreOffice directly (no --from or --no-auto officedirect); "
            "choose another format with --to FORMAT to convert through Pandoc."
        )
    return (
        f"{shown}: only direct PDF conversion (via LibreOffice) is supported for {suffix} files; "
        "other output formats work for Word (.docx, .docm, .doc), OpenDocument (.odt, .ott) and .rtf."
    )


def _validate_container(source: Path) -> None:
    """Reject damaged or password-protected files with one clear sentence."""
    import zipfile

    shown = core.display_path(source)
    suffix = source.suffix.lower()
    try:
        with source.open("rb") as handle:
            head = handle.read(64)
    except OSError as error:
        raise SystemExit(f"{shown}: could not read file ({error}).") from None

    if suffix == ".rtf":
        trimmed = head.lstrip(b"\xef\xbb\xbf \t\r\n")
        if not trimmed.startswith(b"{\\rtf"):
            raise SystemExit(f"{shown}: could not read it (the file is damaged or not valid Rich Text).")
        return

    if suffix in (".docx", ".docm") and head.startswith(OLE2_MAGIC):
        raise SystemExit(
            f"{shown}: could not read it (the file is password-protected or saved in an older binary Word format)."
        )

    try:
        with zipfile.ZipFile(source, "r") as archive:
            names = set(archive.namelist())
            if suffix in (".odt", ".ott") and "META-INF/manifest.xml" in names:
                manifest = archive.read("META-INF/manifest.xml").decode("utf-8", errors="replace")
                if "encryption-data" in manifest:
                    raise SystemExit(f"{shown}: could not read it (the file is password-protected).")
    except zipfile.BadZipFile:
        raise SystemExit(f"{shown}: could not read it (the file is damaged or not a valid {suffix} archive).") from None
    except OSError as error:
        raise SystemExit(f"{shown}: could not read file ({error}).") from None


def _newer_word(source: Path, directory: Path, verbose: bool) -> tuple[Path, str]:
    """(the file Pandoc reads, its reader) for an old .doc: LibreOffice makes a .docx of it in `directory`."""
    shown = core.display_path(source)
    if not _word_binary(source):
        with source.open("rb") as handle:
            if handle.read(64).lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{\\rtf"):
                return source, "rtf"
        raise SystemExit(f"{shown}: could not read it (it is no Word file, or it is damaged).")
    if core.resolve_soffice() is None:
        raise SystemExit(f"{shown}: an old .doc is read with LibreOffice, which was not found; install it, or save the file as .docx.")
    made = directory / "newer" / (source.stem + ".docx")
    ok, reason = core.run_soffice_convert(source, made, verbose, "docx", left_out=[])
    if not ok:
        raise SystemExit(f"{shown}: LibreOffice could not read it ({reason}); the file may be damaged or password-protected.")
    return made, "docx"


def _enforce_media_containment(directory: Path) -> None:
    """Ensure every extracted media entry is a regular file strictly inside `directory / 'media'`."""
    media_dir = directory / "media"
    if not media_dir.exists():
        return
    if media_dir.is_symlink() or not media_dir.is_dir():
        if media_dir.is_symlink():
            media_dir.unlink()
        return
    root = media_dir.resolve()
    for entry in sorted(media_dir.rglob("*"), reverse=True):
        if entry.is_symlink():
            entry.unlink()
            continue
        try:
            resolved = entry.resolve()
            resolved.relative_to(root)
        except (OSError, ValueError):
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)


def office_tree(markdown: Path) -> Path:
    """The document that `office_to_markdown()` read, as Pandoc's JSON beside its Markdown: what a build reads."""
    return markdown.with_suffix(".json")


def office_to_markdown(source: Path, directory: Path, *, verbose: bool = False,
                       keep_changes: bool = False) -> Path:
    """Convert a Word, OpenDocument or Rich Text file into sanitized Markdown + media/ in `directory`, and its tree (`office_tree()`).

    Reusable first half shared by conversion routing and `pdfmd --import`. When `keep_changes` is True,
    Pandoc runs with `--track-changes=all` and `office_input.lua` preserves review spans (insertions,
    deletions and comments).
    """
    if not source.is_file():
        raise UsageError(f"{source}: no such file")
    suffix = source.suffix.lower()
    if suffix not in PANDOC_OFFICE_EXTENSIONS:
        raise UsageError(refusal_message(source))
    if not core.which("pandoc"):
        raise SystemExit(core.PANDOC_MISSING)

    directory.mkdir(parents=True, exist_ok=True)
    readable, reader = source, OFFICE_FORMAT_BY_SUFFIX[suffix]
    if suffix == ".doc":
        readable, reader = _newer_word(source, directory, verbose)
    else:
        _validate_container(source)
    if os.environ.get("PDFMD_INCLUDE_LINKED") == "1":
        from .linked_in import filled

        readable, reader = filled(readable, directory, source, reader, verbose)
    markdown = directory / (source.stem + ".md")

    from pdfmd_lua import path as shipped_filter

    tree = office_tree(markdown)
    first_cmd = ["pandoc", str(readable.resolve()), "-f", reader, "-s", "-t", "json", "--extract-media=media",
                 "-o", str(tree), "--lua-filter", str(shipped_filter("office_input"))]
    if keep_changes:
        first_cmd += ["--track-changes=all", "-M", "pdfmd-office-track-changes=true"]
    # Two steps: what the build reads is the tree, and its text is never read as Markdown (office_input.lua).
    for command in (first_cmd,
                    ["pandoc", str(tree), "-f", "json", "-s", "-t", "markdown", "--wrap=none",
                     "-o", str(markdown), "--lua-filter", str(shipped_filter("office_markdown"))]):
        core.log_cmd(command, directory, verbose)
        made = pandoc_run(command, capture_output=True, encoding="utf-8", errors="replace", cwd=directory)
        if made.returncode != 0 or not Path(command[command.index("-o") + 1]).is_file():
            detail = next((line.strip() for line in reversed((made.stderr or "").splitlines()) if line.strip()), "no output")
            raise SystemExit(f"{core.display_path(source)}: Pandoc could not read it ({detail}).")

    _enforce_media_containment(directory)
    if os.environ.get("PDFMD_INCLUDE_LINKED") != "1":
        from .linked import pictures_closed

        pictures_closed(directory / "media")
    return markdown


def unpack_to_scratch(source: Path, *, verbose: bool = False) -> Path:
    """Convert `source` into a scratch Markdown file and register `DISPLAY_ALIAS`."""
    from . import linked

    scratch = Path(mkdtemp(prefix="pdfmd-office-in-"))
    atexit.register(shutil.rmtree, scratch, ignore_errors=True)
    markdown = office_to_markdown(source, scratch, verbose=verbose)
    has_media = (scratch / "media").is_dir() and any(p.is_file() for p in (scratch / "media").rglob("*"))
    size_kb = markdown.stat().st_size // 1024 or 1
    emit(
        "normal",
        "office-input",
        f"OFFICE    {core.display_path(source)} read as Markdown ({size_kb} KB"
        + (", with its pictures" if has_media else "") + ")",
    )
    if not linked.wanted():
        linked.report(source, linked.names(source))
    word_file = scratch / "newer" / (source.stem + ".docx") if source.suffix.lower() == ".doc" else source
    comments = word_comment_count(word_file)
    if comments:
        noun = "comment" if comments == 1 else "comments"
        emit(
            "note",
            "office-comments-left-out",
            f"NOTE  {core.display_path(source)}: {comments} Word {noun} left out",
            file=sys.stderr,
            source=source,
        )
    core.DISPLAY_ALIAS[markdown] = core.DISPLAY_ALIAS[markdown.resolve()] = source
    return markdown


def embeds_pictures(
    target_format: str,
    md_path: Path,
    metadata_files: list[Path],
    pandoc_options: list[str],
    self_contained: bool | None,
) -> bool:
    """Whether `target_format` embeds pictures into the output file itself."""
    target = target_format.casefold()
    if target in EMBEDDED_PICTURE_TARGETS:
        return True
    if target in core.HTML_TARGETS:
        if "--embed-resources" in pandoc_options or "--self-contained" in pandoc_options:
            return True
        if self_contained is not None:
            return bool(self_contained)
        settings = core.html_settings(md_path, metadata_files)
        val = settings.get("self-contained", False)
        return val is True or str(val).casefold() in {"true", "yes", "on"}
    return False


def copy_media_beside(scratch: Path, output_dir: Path, *, copied: dict[Path, bool] | None = None) -> None:
    """Copy extracted pictures into `output_dir / 'media'`. A name holds a part of the picture's hash (office_input.lua): one that
    is there already is the same picture, and two Word files with an `image1.png` each keep their own."""
    media_src = scratch / "media"
    if not media_src.is_dir() or media_src.is_symlink():
        return
    beside = output_dir / "media"
    if os.path.lexists(beside) and not beside.is_dir():
        emit("warning", "office-input-pictures", f"WARN  {core.display_path(beside)} is a file, so the pictures of the document were not saved beside it: "
             "choose another folder with -o, or --self-contained for a web page", file=sys.stderr)
        return
    src_root = media_src.resolve()
    dest_root = (output_dir / "media").resolve()
    for picture in sorted(media_src.rglob("*")):
        if not picture.is_file() or picture.is_symlink():
            continue
        try:
            rel = picture.resolve().relative_to(src_root)
        except (OSError, ValueError):
            continue
        if ".." in rel.parts or rel.is_absolute():
            continue
        target = output_dir / "media" / rel
        try:
            target.resolve().relative_to(dest_root)
        except (OSError, ValueError):
            continue
        if copied is not None:
            copied[target] = False  # even a reused picture belongs to the new document now
        if not os.path.lexists(target):
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with picture.open("rb") as src, target.open("xb") as dest:
                    shutil.copyfileobj(src, dest)
            except FileExistsError:
                continue
            if copied is not None:
                copied[target] = True


def _count_review_spans(tree_path: Path) -> tuple[int, int]:
    """Return `(comments, tracked_changes)` recorded in a Pandoc JSON AST."""
    import json

    try:
        data = json.loads(tree_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0, 0
    comments = 0
    changes = 0
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            if node.get("t") == "Span":
                content = node.get("c")
                if isinstance(content, list) and len(content) == 2 and isinstance(content[0], list) and len(content[0]) >= 2:
                    classes = content[0][1] if isinstance(content[0][1], list) else []
                    if "comment-start" in classes:
                        comments += 1
                    elif "insertion" in classes or "deletion" in classes:
                        changes += 1
                    stack.append(content[1])
                    continue
            stack.extend(node.values())
    return comments, changes


def _import_root(source: Path, out_dir: Path | None) -> Path:
    """Validate and return the destination folder for `pdfmd --import`, refusing links and non-empty directories."""
    folder = out_dir if out_dir is not None else source.parent / source.stem
    try:
        if os.path.islink(folder):
            raise ValueError("destination is a symbolic link; replace it with a directory or give another -o folder")
        if folder.exists():
            if not folder.is_dir():
                raise ValueError("destination is a file, and -o names a folder here; give another -o folder")
            if any(folder.iterdir()):
                raise ValueError("destination folder is not empty; choose another folder with -o")
        return folder
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(f"{core.display_path(folder)}: cannot import ({error})") from None


def import_office_project(source: Path, out_dir: Path | None = None, *, verbose: bool = False) -> int:
    """`pdfmd --import FILE [-o DIR]`: open a Word, OpenDocument or Rich Text file as a pdfmd project folder."""
    import tempfile
    from . import linked

    if not source.is_file():
        raise UsageError(f"{core.display_path(source)}: no such file")
    suffix = source.suffix.lower()
    if suffix not in PANDOC_OFFICE_EXTENSIONS:
        raise UsageError(refusal_message(source))
    if not core.which("pandoc"):
        raise SystemExit(core.PANDOC_MISSING)

    dest = _import_root(source, out_dir)
    md_name = f"{source.stem}.md"
    try:
        core.deferred("pdfmd_assemble.paths", "check_portable_parts")((md_name,))
    except ValueError as error:
        raise SystemExit(f"{core.display_path(source)}: cannot import ({error})") from None

    with tempfile.TemporaryDirectory(prefix="pdfmd-import-") as tmp:
        scratch = Path(tmp)
        markdown = office_to_markdown(source, scratch, verbose=verbose, keep_changes=True)
        comments, changes = _count_review_spans(office_tree(markdown))

        ref_source: Path | None = None
        ref_name: str | None = None
        if suffix == ".docx":
            ref_source, ref_name = source, "reference.docx"
        elif suffix == ".doc":
            converted = scratch / "newer" / (source.stem + ".docx")
            if converted.is_file():
                ref_source, ref_name = converted, "reference.docx"
        elif suffix in (".odt", ".ott"):
            ref_source, ref_name = source, "reference.odt"

        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(markdown, dest / md_name)
        copied_media: dict[Path, bool] = {}
        copy_media_beside(scratch, dest, copied=copied_media)
        if ref_source is not None and ref_name is not None:
            shutil.copyfile(ref_source, dest / ref_name)

        safe_label = source.name.replace("\r", " ").replace("\n", " ")
        meta_lines = [f"# Imported by pdfmd --import from {safe_label}"]
        if ref_name is not None:
            meta_lines.append(
                f"# {ref_name} in this folder is picked up automatically for {ref_name.split('.')[1].upper()} builds."
            )
        meta_lines += [
            "pdfmd-options:",
            "  pdf-engine: soffice",
            "",
        ]
        (dest / "metadata.yaml").write_text("\n".join(meta_lines), encoding="utf-8")

    if not linked.wanted():
        linked.report(source, linked.names(source))

    details = [md_name, "metadata.yaml"]
    if ref_name is not None:
        details.append(ref_name)
    if copied_media:
        n_pic = len(copied_media)
        details.append(f"{n_pic} {'picture' if n_pic == 1 else 'pictures'} in media/")
    if comments:
        details.append(f"{comments} {'comment' if comments == 1 else 'comments'}")
    if changes:
        details.append(f"{changes} tracked {'change' if changes == 1 else 'changes'}")
    emit(
        "normal",
        "office-import",
        f"IMPORT    {core.display_path(source)} -> {core.display_path(dest)}/ ({', '.join(details)})",
    )
    return 0
