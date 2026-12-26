"""Files outside a document's folder that a person let this one document read (`--trust-file FILE DOCUMENT`, Colophon's Link the Original).

Each document has a list of its own in pdfmd's data folder, beside Colophon's pins (`studio/links/`), never in the document: a document cannot allow itself anything. The list
names files, not folders, by their real places: a link that leads elsewhere later is refused again. Agent defaults (`ISOLATED`) read no list.
Uses core.data_root, core.atomic_write_text and core.display_path.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from pdfmd_base import core


def _folder() -> Path:
    return core.data_root() / "studio" / "links"


def _list_of(document: Path) -> Path:
    return _folder() / (hashlib.sha256(str(document).encode("utf-8", "surrogatepass")).hexdigest()[:16] + ".json")


def _read(path: Path) -> tuple[str, list[str]]:
    """The document a list belongs to, and its files; a damaged list allows nothing."""
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        document, files = kept["document"], kept["files"]
    except (OSError, ValueError, KeyError, TypeError):
        return "", []
    return (document, [name for name in files if isinstance(name, str)]) if isinstance(document, str) and isinstance(files, list) else ("", [])


def _write(path: Path, document: str, files: list[str]) -> None:
    if files:
        core.atomic_write_text(path, json.dumps({"document": document, "files": files}, ensure_ascii=False) + "\n")
    else:
        path.unlink(missing_ok=True)


def _is_itself(file: Path) -> bool:
    """Whether the path still is the file that was chosen, not a link put in its place: the callers follow links when they compare."""
    try:
        return file.is_absolute() and file.resolve() == file
    except (OSError, RuntimeError):
        return False


def linked_files(document: Path) -> list[Path]:
    """The files that this document may read although they lie outside its folder."""
    from . import ISOLATED

    if ISOLATED.get():
        return []
    document = document.resolve()
    owner, files = _read(_list_of(document))
    return [Path(name) for name in files if _is_itself(Path(name))] if owner == str(document) else []


def link_file(document: Path, file: Path) -> None:
    from .trust import _edit_lists

    document, file = document.resolve(), file.resolve()
    with _edit_lists(_folder()):
        path = _list_of(document)
        owner, files = _read(path)
        files = files if owner == str(document) else []
        if str(file) not in files:
            _write(path, str(document), [*files, str(file)])


def linked_entries() -> list[tuple[str, str]]:
    """(file, document) for everything on the lists, for `--show-config`."""
    folder = _folder()
    found = [_read(path) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    return sorted((file, document) for document, files in found for file in files)


def unlink_file(file: Path) -> list[str]:
    """Takes a file off every list; the documents that could read it."""
    from .trust import _edit_lists

    folder, found = _folder(), []
    if not folder.is_dir():
        return found
    with _edit_lists(folder):
        for path in sorted(folder.glob("*.json")):
            document, files = _read(path)
            if str(file) in files:
                _write(path, document, [name for name in files if name != str(file)])
                found.append(document)
    return found


def file_command(parser, file: str, document: str, *, whole) -> int:
    """`--trust-file FILE DOCUMENT`. A part of a longer document is built with it too: `whole(part)` names that document, and both may read the file."""
    paths = []
    for name in (file, document):
        path = Path(name).expanduser().absolute().resolve()
        if not name or not path.is_file():
            parser.error(f"--trust-file: {name!r} is not a file")
        if "\n" in str(path) or "\r" in str(path):
            parser.error("--trust-file requires paths on one line")
        paths.append(path)
    file, document = paths
    try:
        for reader in dict.fromkeys(path for path in (document, whole(document)) if path):
            link_file(reader, file)
            print(f"{core.display_path(reader)} may read {core.display_path(file)}")
    except (OSError, UnicodeError) as error:
        print(f"--trust-file: {error}", file=sys.stderr)
        return 1
    return 0
