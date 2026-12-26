"""A text that has no place yet (`pdfmd --serve-new`): a folder of its own in pdfmd's data folder, `studio/unsaved/`, until it is saved for the first time.

The folder is an ordinary project, so the live view, a build and a pasted picture work before anybody has said where the text belongs. The first
save copies what was written and put in to that place (`keep`); then the folder is taken away (`drop`), as it is when nobody wants the text.
`keep` writes outside the project, so only the command line does it (`pdfmd --api POST /api/unsaved`, after the system's own panel): the page,
which shows other people's text, has no way to it. Reads nothing of pdfmd; the caller gives the paths and the atomic write.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import time
from pathlib import Path
from typing import Callable
from urllib.parse import quote

from .core import ApiError, export_formats, project_path

FIRST = "untitled.md"
NAME = "Untitled"            # what a window calls the folder
TEXTS = (".md", ".markdown", ".typ", ".tex", ".txt", ".yaml", ".yml", ".html", ".htm")        # where a name that had to change is changed too


def new_folder(place: Path) -> Path:
    """A fresh folder with one empty text."""
    place.mkdir(parents=True, exist_ok=True, mode=0o700)
    while True:
        folder = place / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
        try:
            folder.mkdir(mode=0o700)
        except FileExistsError:
            continue
        (folder / FIRST).write_bytes(b"")
        return folder.resolve()


def is_unsaved(place: Path, folder: Path) -> bool:
    return folder.resolve().parent == place.resolve() and folder.is_dir()


def _files(folder: Path) -> list[Path]:
    """What was written and put in: not what a build made of it, a backup, an empty text, a hidden file or a link."""
    found = [path for path in sorted(folder.rglob("*")) if path.is_file() and not path.is_symlink()
             and not any(part.startswith(".") for part in path.relative_to(folder).parts)]
    endings = {"." + str(item["extension"]).lstrip(".").casefold() for item in export_formats()} - {".md"}

    def result(path: Path) -> bool:
        return path.parent == folder and path.suffix.casefold() in endings and path.with_suffix(".md").is_file()

    return [path for path in found if path.stat().st_size and path.suffix.casefold() != ".bak" and not result(path)]


def _free(path: Path, taken: set) -> Path:
    number = 2
    while (made := path.with_name(f"{path.stem}-{number}{path.suffix}")).exists() or made in taken:
        number += 1
    return made


def _renamed(text: str, names: dict[str, str]) -> str:
    """The links of a text after some files got another name; a longer name that only holds the old one is another file."""
    both = {**names, **{quote(old): quote(new) for old, new in names.items()}}
    if not both:
        return text
    found = "|".join(re.escape(old) for old in sorted(both, key=len, reverse=True))
    return re.sub(rf"(?<![\w/.%-])(\./)?({found})(?![\w/%-]|\.\w)", lambda m: (m[1] or "") + both[m[2]], text)


def keep(folder: Path, body: dict, *, document_of: Callable, write_bytes: Callable) -> dict:
    """`{path, file, replace}`: the text `path` goes to `file`, a full path, and the rest of the folder beside it. Nothing that is there is written
    over, but `file` itself with `replace: true`: another file of the same name is left alone, and the one that comes gets a number, also in the text.
    The answer: `folder`, the project it now belongs to, `file` in it, and `names`, the old names to the new ones."""
    source, name = project_path(folder, body.get("path") if isinstance(body.get("path"), str) and body["path"] else FIRST)
    wanted = body.get("file")
    if not isinstance(wanted, str) or not wanted.strip() or "\0" in wanted or not Path(wanted).expanduser().is_absolute():
        raise ApiError(400, "body", "`file` is the full path of the place the text is saved to")
    target = Path(wanted).expanduser()
    if not source.is_file():
        raise ApiError(404, "no_file", f"{name} is not a file of this project")
    if not target.parent.is_dir():
        raise ApiError(404, "no_folder", f"there is no folder {target.parent}")
    target = target.parent.resolve() / target.name
    if target.is_dir() or folder.parent in target.parents:
        raise ApiError(400, "body", f"{target} is no place for a text")
    was = target.read_bytes() if target.exists() else None
    if was is not None and body.get("replace") is not True:
        raise ApiError(409, "exists", f"{target} already exists")
    made: list[Path] = []
    try:
        made.append(target)
        write_bytes(target, source.read_bytes())
        home = (document_of(target) or target).parent          # a part's links are read from its document's folder
        places, changed = {source: target}, {}
        for path in _files(folder):
            if path == source:
                continue
            old, new = path.relative_to(folder), home / path.relative_to(folder)
            if new in places.values() or new.exists() and (new.is_dir() or new.read_bytes() != path.read_bytes()):
                new = _free(new, set(places.values()))
            places[path] = new
            if new != home / old:
                changed[old.as_posix()] = new.relative_to(home).as_posix()
        link = Path(os.path.relpath(target, home)).as_posix()
        if link != name:
            changed[name] = link
        for path, new in places.items():
            data = path.read_bytes()
            if changed and path.suffix.casefold() in TEXTS:
                try:
                    data = _renamed(data.decode("utf-8"), changed).encode("utf-8")
                except UnicodeDecodeError:
                    pass                                       # no text that a name could be found in
            if new.exists() and new.read_bytes() == data:
                continue
            if new != target:
                new.parent.mkdir(parents=True, exist_ok=True)
                made.append(new)
            write_bytes(new, data)
    except BaseException:
        for path in made:                                      # all or nothing: the text is still where it was
            if path != target or was is None:
                path.unlink(missing_ok=True)
            else:
                write_bytes(target, was)
        raise
    project = target.parent.parent if target.parent.name == "parts" else target.parent
    names = {path.relative_to(folder).as_posix(): new.relative_to(project).as_posix() for path, new in places.items() if project in new.parents}
    return {"folder": str(project), "file": target.relative_to(project).as_posix(), "names": names}


def drop(place: Path, folder: Path) -> None:
    """Takes an unsaved text away, with everything of its folder."""
    if not is_unsaved(place, folder) or folder.is_symlink():
        raise ApiError(409, "saved", "this folder is a project of its own, not an unsaved text")
    shutil.rmtree(folder)
