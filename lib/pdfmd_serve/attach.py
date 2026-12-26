"""A picture or a table's file that a person chose for a text: `POST /api/attach`.

A page gets the bytes and the name of a file from the system's panel, never its place. So a file that the project has already, by its name and its
bytes, is linked where it is (a window that knows the place says it: `path`); another one is copied into a folder of the document. The answer names the link as a build reads it: from the folder
of the document that a part belongs to, not from the part's own. Nothing that is there is ever written over.
Reads nothing of pdfmd; `Core` gives the paths, the lock and the atomic write.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
from itertools import count
from pathlib import Path

from .core import KINDS, ApiError

FILES = {"image": tuple(ending for ending, kind in KINDS.items() if kind == "image"),
         "table": (".csv", ".tsv", ".xlsx", ".xlsm", ".xls", ".ods")}        # what a `.csv` div reads
FIELDS = re.compile(r"\{(document|name|number)\}")
UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')          # Windows takes none of these in a name


def _text(body: dict, key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ApiError(400, "body", f"`{key}` is needed")
    return value


def _there(studio, name: str, data: bytes, first: Path) -> Path | None:
    """The file of the project with this name and these bytes; of several the one in the folder that a copy would go to, then the highest."""
    found = []
    for item in studio.tree()[0]:
        if item["name"].rsplit("/", 1)[-1].casefold() != name.casefold():
            continue
        path, _ = studio.resolve(item["name"])
        if path.stat().st_size == len(data) and path.read_bytes() == data:
            found.append(path)
    return min(found, key=lambda path: (path.parent != first, len(path.parts), str(path)), default=None)


def _free(folder: Path, pattern: str, document: str, name: str) -> Path:
    """The first name of the pattern that no file has, whatever its ending: notes-1.png and notes-1.jpg would be told apart by nobody."""
    stem, ending = os.path.splitext(name)
    taken = {os.path.splitext(entry.name)[0].casefold() for entry in folder.iterdir()} if folder.is_dir() else set()
    for number in count(1):
        numbered = pattern if "{number}" in pattern or number == 1 else pattern + "-{number}"
        made = FIELDS.sub(lambda field: {"document": document, "name": stem, "number": str(number)}[field[1]], numbered)
        made = UNSAFE.sub("-", made).strip(" .") or f"file-{number}"
        if made.casefold() not in taken:
            return folder / (made + ending.lower())
    raise AssertionError("unreachable")


def attach(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`{document, kind, name, data, folder, pattern}`: `data` is base64, `folder` stands beside the document, `pattern` names a copy. Or `path`, a file of the
    project, instead of the last four. `home` in the answer is the folder that links are read from. `look: true` writes nothing: the answer says what would be done, so that a window can warn before a copy."""
    document, shown = studio.resolve(body.get("document"))
    kind, own, look = body.get("kind"), body.get("path"), body.get("look") is True
    name = _text(body, "name" if own is None else "path").replace("\\", "/").rsplit("/", 1)[-1]
    if not document.is_file():
        raise ApiError(404, "no_file", f"{shown} is not a file of this project")
    if kind not in FILES:
        raise ApiError(400, "body", f"`kind` is one of {', '.join(sorted(FILES))}")
    if os.path.splitext(name)[1].lower() not in FILES[kind]:
        raise ApiError(415, "not_attachable", f"{name} cannot be used here: choose one of {', '.join(FILES[kind])}")
    if own is not None:
        path, own = studio.resolve(own)
        if not path.is_file():
            raise ApiError(404, "no_file", f"{own} is not a file of this project")
        with studio.lock:
            home = (studio.document_of(document) or document).parent
        return 200, {"path": own, "link": Path(os.path.relpath(path, home)).as_posix(), "home": Path(os.path.relpath(home, studio.root)).as_posix(), "copied": False}
    try:
        data = base64.b64decode(_text(body, "data"), validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "body", "`data` must be base64") from None
    with studio.lock:
        home = (studio.document_of(document) or document).parent
        folder, _ = studio.resolve(os.path.relpath(home / _text(body, "folder"), studio.root))
        path = _there(studio, name, data, folder)
        copied = path is None
        if copied:
            path = _free(folder, _text(body, "pattern"), document.stem, name)
            path, _ = studio.resolve(path.relative_to(studio.root).as_posix())
            if not look:
                folder.mkdir(parents=True, exist_ok=True)
                studio.write_bytes(path, data)
    return 201 if copied and not look else 200, {"path": path.relative_to(studio.root).as_posix(), "link": Path(os.path.relpath(path, home)).as_posix(),
                                                    "home": Path(os.path.relpath(home, studio.root)).as_posix(), "copied": copied}
