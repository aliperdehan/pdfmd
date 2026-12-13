"""Resolve the protected final destination before a conversion route writes it."""

from __future__ import annotations

import os
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_log import emit


def planned(source: Path, directory: Path | None, target: str) -> Path:
    """The ordinary destination before rewrite protection."""
    extension = core.output_extension_for(target, source)
    return directory / (source.stem + extension) if directory else source.with_suffix(extension)


def protected(source: Path, output: Path, target: str, metadata, *, reserved: set[Path] | None = None,
              source_clash: bool = False, export=None) -> Path:
    files = metadata if isinstance(metadata, list) else ([metadata] if metadata else [])
    if not source_clash and (target == core.ASSEMBLED_FORMAT or core.rewrite_wanted(source, files)):
        return output
    related = (lambda path: export.destinations(path).values()) if export else None
    return core.numbered_output(output, core.rewrite_template(source, files), reserved=reserved, related=related)


def cropped_office(source, output, target, metadata, sources, reserved):
    """Apply normal numbering to an Office export unless a build record proves ownership."""
    from pdfmd_buildinfo import record

    planned = output
    fingerprint = None
    if os.path.lexists(output):
        roots = {core.cache_root() / "builds",
                 *(folder / core.LOCAL_CACHE_DIRNAME / "builds"
                   for folder in (source.parent, output.parent, Path.cwd()))}
        if output.is_file() and not output.is_symlink() and not any(
            path.is_file() and output.samefile(path) for path in (source, *sources)
        ):
            before = record.output_fingerprint(output)
            if before is not None and record.matching_outputs([output], roots):
                fingerprint = before
        output = protected(source, output, target, metadata, reserved=reserved, source_clash=fingerprint is None)
    if output != planned:
        emit("note", "output-preserved", f"NOTE  writing {core.display_path(output)} to keep {core.display_path(planned)}")
    reserved.add(output.resolve())
    return output, fingerprint if output == planned else None


def job_target(final: Path | None, source: Path, goal: str) -> Path:
    extension = "." + goal
    if final is None:
        return source.with_suffix(extension)
    if final.is_dir():
        return final / (source.stem + extension)
    return final if final.suffix else final.with_suffix(extension)


def single(source: Path, output: Path, job: dict | None, target: str, metadata_for, *, reserved_output=None,
           export=None) -> Path:
    if reserved_output is not None:
        if job is None:
            return reserved_output
        job["resolved_final"] = reserved_output
        return output
    metadata = []
    if source.suffix.lower() != ".qmd":
        try:
            document_class = (None if source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS else
                              core.frontmatter_value(source, "documentclass") or core.frontmatter_value(source, "class"))
            metadata = metadata_for(source, document_class=document_class)
        except (FileNotFoundError, ValueError) as error:
            raise UsageError(str(error))
    if job is not None:
        final = job_target(job["final"], source, job["goal"])
        job["final"] = protected(source, final, job["goal"], metadata)
        return output  # the intermediate is private to this build
    return protected(source, output, target, metadata, export=export)
