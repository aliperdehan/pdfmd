"""Named preambles and Lua filters, with the file that owns each relative path."""
import sys
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_log import emit
from pdfmd_config import global_option_layers


def sources(document, metadata_files):
    """The ordinary option cascade, retaining file paths instead of display labels."""
    yield document, core.frontmatter_pdfmd_options(document)
    metadata = core.metadata_files_by_priority(metadata_files)

    def options(path):
        found = core.metadata_file_yaml(path).get('pdfmd-options')
        return found if isinstance(found, dict) else {}

    for path in metadata:
        if not (core.is_global_metadata(path) or path in core.KIT_METADATA or core.is_folder_metadata(path)):
            yield path, options(path)
    # Include metadata-only folders too, but only metadata selected for this build.
    for directory, data, _ in core.folder_walk(str(document.resolve().parent)):
        for path in metadata:
            if core.is_folder_metadata(path) and path.parent == directory:
                yield path, options(path)
        if data is not None:
            found = data.get('options')
            yield directory / 'config.yaml', found if isinstance(found, dict) else {}
    for path in metadata:
        if path in core.KIT_METADATA and not core.is_global_metadata(path):
            yield path, options(path)
    for path in metadata:
        if core.is_global_metadata(path):
            yield path, options(path)
    for _, path, options in global_option_layers():
        yield path, options


def names(options, kind, suffix=''):
    """Flat and grouped spellings add within one layer; empty values still replace."""
    present, found = False, []
    grouped = options.get('metadata')
    aliases = ('lua-filter', 'lua') if kind == 'lua-filter' else (kind,)
    for mapping, keys in ((options, (kind,)), (grouped, aliases)):
        if not isinstance(mapping, dict):
            continue
        for key in keys:
            key += suffix
            if key not in mapping:
                continue
            present = True
            value = mapping[key]
            found.extend(str(item) for item in ([value] if isinstance(value, str) else value if isinstance(value, list) else []))
    return present, found


def files(document, metadata_files, kind, *, no_auto=None):
    """Nearest lists replace, key+: (or key+=:) appends; resolve only the effective names."""
    held = []
    for owner, options in reversed(list(sources(document, metadata_files))):
        present, values = names(options, kind)
        if present:
            held = [(owner, name) for name in values]
        for suffix in ('+', '+='):
            _, values = names(options, kind, suffix)
            held.extend((owner, name) for name in values)
    resolved = []
    for owner, name in held:
        path = (owner.parent / name).resolve()
        if kind == 'lua-filter' and len(Path(name).parts) == 1:
            match = core.deferred("pdfmd_kitset", "find_resource")(document, (name,), metadata_files,
                                                                  fallback=(owner.parent,), no_auto=no_auto)
            if match is not None:
                path = match
        if not path.is_file():
            if kind == 'lua-filter' and owner == document and core.is_assembled_document(document):
                # An assembled --lua-mode ref document retains its existing best-effort behaviour.
                emit("warning", "assemble-lua-missing", f"WARN  {core.display_path(document)}: the Lua filter it names, {name!r}, was not found "
                      f"at {path}; building without it", file=sys.stderr)
                continue
            raise UsageError(f"{owner}: pdfmd-options.{kind} names {name!r}, which doesn't exist at {path}")
        if path not in resolved:
            resolved.append(path)
    return resolved
