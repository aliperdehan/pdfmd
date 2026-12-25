"""Dispatch standalone PDF exports and lists spanning different build writers."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from contextlib import ExitStack, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from pdfmd_base import core
from pdfmd_base import RESULT_LISTENER, UsageError, pandoc_run, result_event
from pdfmd_crop import CropError, crop_pdf
from pdfmd_crop.build import CROPPED_OFFICE, Export, crop_settings, draw_targets, invalid_option, pdf_formats
from pdfmd_log import document_chatter, emit, summary
from pdfmd_output import stale

WRITER_TARGETS = "PDFMD_WRITER_TARGETS"                    # for each writer's process: all targets of the list


def writer_targets() -> list[str]:
    """All targets of the list this writer subprocess builds one of; a word that is no target is ignored."""
    from pdfmd_output import CALIBRE_ONLY_FORMATS

    names = [name for name in os.environ.pop(WRITER_TARGETS, "").split(",") if re.fullmatch(r"[a-z][a-z0-9_]*(?:[+-][a-z0-9_]+)*", name)]
    known = {*core.FORMAT_EXTENSION, *CALIBRE_ONLY_FORMATS}
    if any(re.split("[+-]", name)[0] not in known for name in names) and core.which("pandoc"):
        # a writer whose extension pdfmd guesses, such as jira
        known.update(pandoc_run(["pandoc", "--list-output-formats"], capture_output=True, text=True, encoding="utf-8").stdout.split())
    return [name for name in names if re.split("[+-]", name)[0] in known]


def picture_target(args) -> str | None:
    """An explicit target or the format implied by an output file's suffix."""
    return args.to or (core.format_from_output(args.out) if args.out and not args.batch else None)


def standalone_metadata(source: Path, args) -> list[Path]:
    no_auto = core.effective_no_auto(source, args.no_auto)
    requested = args.metadata_file
    if requested is None and core.auto_disabled(no_auto, "metadata"):
        return []
    metadata = core.find_metadata(source.parent, requested, document_stem=source.stem, document=source,
                                  discover=requested is not None or not core.discovery_disabled(no_auto, "metadata"))
    return metadata if isinstance(metadata, list) else [metadata] if isinstance(metadata, Path) else []


def picture_command(args) -> int:
    """Export a PDF that already exists, without invoking a document writer."""
    targets = list(args.to_many or [picture_target(args) or "pdf"])
    if any(target not in pdf_formats(True) for target in targets):
        names = ", ".join(core.PICTURE_FORMATS[:-1]) + " or " + core.PICTURE_FORMATS[-1]
        raise UsageError(f"--crop cuts a PDF page: it goes with --to {names}. Cropped pages can also be exported as docx or odt.")
    if args.batch:
        raise UsageError("-b takes one folder")
    many = len(args.path) > 1 or len(targets) > 1
    out = output_folder(args.out, many)
    if out is not None and out.suffix and not out.is_dir():
        check_suffix(out, targets[0])
    status = 0
    sources = [source for source in args.path if source.suffix.casefold() == ".pdf"]
    documents = [source for source in args.path if source not in sources]
    if documents:
        options = {"--input": 1}
        kept = kept_arguments(sys.argv[1:], options, set(args.original_source_paths))
        command = [sys.executable, str(Path(core.__file__).resolve()), *kept, "--", *map(str, documents)]
        status = summary.run_child(command)
    for source in sources:
        source = source.resolve()
        if not source.is_file():
            if RESULT_LISTENER.get() is not None:
                raise UsageError(f"{core.display_path(source)}: no such file")
            summary.include_result()
            emit("error", "crop-input-missing", f"ERROR  {core.display_path(source)}: no such file", file=sys.stderr)
            status = 1
            continue
        home = Path.cwd() if args.destination_cwd else source.parent
        with ExitStack() as diagnostics:
            outputs = None
            try:
                metadata = standalone_metadata(source, args)
                result_event("source", source, metadata)
                diagnostics.enter_context(document_chatter(source, metadata))
                outputs = diagnostics.enter_context(stale.track())
                crop = crop_settings(source, metadata, "pdf")
                if crop is None and any(target in CROPPED_OFFICE for target in targets):
                    invalid_option("Exporting PDF pages to Word or OpenDocument requires --crop")
                from pdfmd_engines.tools import tool_paths

                with tool_paths(source, metadata), TemporaryDirectory(prefix="pdfmd-pictures-") as scratch:
                    pdf = source
                    pictures = tuple(target for target in targets if target != "pdf")
                    if pictures:
                        destination = picture_destination(out, home, source.stem + core.output_extension_for(pictures[0]))
                        stale.remember_build(destination, Export(pictures, keep_pdf=False), sources=(source,))
                    if "pdf" in targets and crop is not None:
                        cropped_destination = picture_destination(out, home, source.stem + "-crop.pdf")
                        stale.remember(cropped_destination, sources=(source,))
                    if crop is not None:
                        pdf = Path(scratch) / "cropped.pdf"
                        cropped = crop_pdf(source, pdf, **crop)
                        empty = [str(n) for n, box in enumerate(cropped.boxes, crop["page"] or 1) if box is None]
                        if empty:
                            emit("note", "crop-empty-page", f"NOTE  nothing is drawn on page {', '.join(empty)}: left as it is",
                                 file=sys.stderr)
                    written = []
                    if "pdf" in targets:
                        if crop is None:
                            level = "error" if len(targets) == 1 else "note"
                            emit(level, "crop-already-pdf",
                                 f"{level.upper()}  {core.display_path(source)} is a PDF already: nothing to write for pdf",
                                 file=sys.stderr)
                        else:
                            part = cropped_destination.with_name(cropped_destination.name + ".part")
                            shutil.copyfile(pdf, part)
                            part.replace(cropped_destination)
                            written.append(cropped_destination)
                            result_event("written", cropped_destination, "pdf")
                    if pictures:
                        written += draw_targets(pdf, destination, pictures, source, metadata, exact=len(pictures) == 1)
                for path in written:
                    emit("result", "crop-written", f"OK    {core.display_path(source)} > {core.display_path(path)}")
                if not written:
                    status = 1
                    outputs.failed = True
            except (CropError, FileNotFoundError, ValueError, OSError) as error:
                emit("error", "crop-failed", f"ERROR  {core.display_path(source)}: {error}", file=sys.stderr)
                status = 1
                if outputs is not None:
                    outputs.failed = True
            finally:
                summary.include_result()
    return status


def check_suffix(output: Path, target: str) -> None:
    named = core.format_from_output(output)
    if named is not None and named != target and not output.is_dir():
        raise UsageError(f"-o {output} is a {named} file, but the target is {target}")


def output_folder(output: Path | None, many: bool, *, create=True) -> Path | None:
    if output is not None and (many or not output.suffix):
        if output.is_file() or (output.suffix and not output.is_dir()):
            raise UsageError(f"Several outputs: -o names a folder, not a file ({output})")
        if create:
            output.mkdir(parents=True, exist_ok=True)
    return output


def picture_destination(output: Path | None, home: Path, name: str) -> Path:
    if output is None:
        return home / name
    return output / name if output.is_dir() else output


# Other writers get their own invocation, as with explicit --to lists since
# 3.31.28. The PDF and all of its derivatives share one normal PDF invocation.
_TARGET_OPTIONS = {"-t": 1, "--to": 1, "--as-html": 0}
_DESTINATION_OPTIONS = {"-o": 1, "--out": 1, "--output": 1, "-d": 0, "-cwd": 0, "--cwd": 0, "--destination-cwd": 0}
_PICTURE_OPTIONS = {"--crop": 0, "--crop-pad": 1, "--crop-ignore-bottom": 1, "--crop-page": 1,
                    "--image-quality": 1, "--image-background": 1, "--page-folder": 0, "--no-page-folder": 0}
_WRITER_DESTINATION = "PDFMD_WRITER_DESTINATION"


def writer_destination() -> Path | None:
    """The final name already reserved by the batch for this writer subprocess."""
    value = os.environ.pop(_WRITER_DESTINATION, None)
    return Path(value) if value else None


def kept_arguments(argv, options, paths=()):
    from pdfmd_args import normalise_style_options

    kept, skip = [], 0
    literal = False
    for word in normalise_style_options(argv):
        key, equals, _ = word.partition("=")
        if key.startswith("--as-") and "--as-html".startswith(key):
            key = "--as-html"
        if skip:
            skip -= 1
        elif word == "--" and not literal:
            literal = True
            if not paths:
                kept.append(word)
        elif not literal and key in options:
            skip = 0 if equals else options[key]
        elif not literal and any(word.startswith(flag) and word != flag for flag in ("-t", "-j", "-o") if flag in options):
            continue
        elif not paths or str(Path(word)) not in paths:
            kept.append(word)
    return kept


def multi_target_command(args, *, formats=None, source=None, batch_file=False, original=None, cropped=False,
                         output_overrides=None) -> int:
    """Build unrelated writer targets separately. Pin a resolved default to its input."""
    from pdfmd_config.limits import shared_command_hints
    from pdfmd_config.project_styles import writer_environment

    if RESULT_LISTENER.get() is not None:
        raise UsageError("--json accepts one build; run separate commands for unrelated writers")
    formats = list(formats or args.to_many)
    supported = pdf_formats(cropped)
    pdf_targets = [name for name in formats if name in supported]
    others = [name for name in formats if name not in supported]
    output_folder(args.out, len(formats) > 1)
    argv = [sys.executable, str(Path(core.__file__).resolve())]
    removed = _TARGET_OPTIONS.copy()
    paths = ()
    if source is not None:
        paths = set(args.original_source_paths)
        removed["--input"] = 1
        if batch_file:
            removed.update({"-b": 0, "--batch": 0, "--recursive": 0, "--jobs": 1, "-j": 1})
    status = 0
    degraded = False
    stdin_source = getattr(args, "stdin_source", None)
    with shared_command_hints(), writer_environment() as environment:
        for targets in [[name] for name in others] + ([pdf_targets] if pdf_targets else []):
            options = removed if targets == pdf_targets else {**removed, **_PICTURE_OPTIONS}
            destination = (output_overrides or {}).get(tuple(targets))
            if destination is not None:
                options = {**options, **_DESTINATION_OPTIONS}
            command = [*argv, "--to", ",".join(targets),
                       *kept_arguments(sys.argv[1:] if original is None else original, options, paths)]
            writer_env = {**environment, WRITER_TARGETS: ",".join(formats)}
            if destination is not None:
                writer_env = {**writer_env, _WRITER_DESTINATION: str(destination)}
            if source is not None:
                command.extend(("--", str(source)))
            sys.stdout.flush()
            # Each writer needs the whole input, starting at byte zero.
            with stdin_source.open("rb") if stdin_source else nullcontext() as stream:
                code = subprocess.run(command, env=writer_env, stdin=stream).returncode
                if code == 3:
                    degraded = True
                else:
                    status = max(status, code)
    return status or (3 if degraded else 0)


def build_batch_writers(args, source, formats, cropped, original=None, *, chatter=None, output_overrides=None):
    status = multi_target_command(args, formats=formats, source=source, batch_file=True, original=original,
                                  cropped=cropped, output_overrides=output_overrides)
    built = core.Built((source, status in (0, 3), ""))
    built.degraded_success = status == 3
    built.chatter = chatter
    return built
