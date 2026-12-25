"""Marks (highlights, pen strokes, notes) in a PDF of the project: `/api/pdf`.

The page's viewer writes them as standard annotations in an incremental update: new bytes after the old ones, which stay as they are. So the
page sends only that end, and what stands before it is never taken from the page: a fault there can lose marks, never the document.
Reads nothing of pdfmd; `Core` gives the paths, the lock and the atomic write.
"""

from __future__ import annotations

import base64
import binascii
from pathlib import Path

from .core import ApiError, content_hash, kind_of

SUFFIX = "-marked"


def _pdf(studio, name: object) -> tuple[Path, str]:
    path, name = studio.resolve(name)
    if path.suffix.lower() != ".pdf":
        raise ApiError(415, "not_pdf", f"{name} is not a PDF")
    if not path.is_file():
        raise ApiError(404, "no_file", f"{name} is not a file of this project")
    return path, name


def _made(path: Path) -> str | None:
    """The document a build makes this PDF from: a Markdown file of the same name beside it. Its next build replaces the PDF, marks and all."""
    return next((other.name for other in sorted(path.parent.iterdir())
                 if other.stem == path.stem and kind_of(other.name) == "markdown" and other.is_file()), None)


def _answer(path: Path, name: str, data: bytes) -> dict:
    return {"path": name, "size": len(data), "hash": content_hash(data), "madeFrom": _made(path)}


def ends(data: bytes) -> bool:
    """The bytes can be a revision of a PDF: `%%EOF` stands in the last 1024 bytes, where readers look for it (some programs write on after it)."""
    return b"%%EOF" in data[-1024:]


def state(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`GET /api/pdf?path=NAME`: its size and `hash` (a save sends them back) and `madeFrom`, the Markdown file whose build replaces it."""
    path, name = _pdf(studio, query.get("path"))
    return 200, _answer(path, name, path.read_bytes())


def save(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`PUT /api/pdf {path, hash, keep, tail}`: the first `keep` bytes of the file, then `tail` (base64). `hash`: the file as the client knows
    it. Without a tail the file goes back to its first `keep` bytes, the revision before the marks."""
    path, name = _pdf(studio, body.get("path"))
    keep, tail = body.get("keep"), body.get("tail")
    try:
        new = base64.b64decode(tail, validate=True) if isinstance(tail, str) else None
    except (binascii.Error, ValueError):
        new = None
    if new is None or isinstance(keep, bool) or not isinstance(keep, int) or keep <= 0:
        raise ApiError(400, "body", "`keep` (how many bytes of the file stay) and `tail` (what follows them, in base64) are needed")
    with studio.lock:
        old = path.read_bytes()
        found = content_hash(old)
        if body.get("hash") != found:
            raise ApiError(409, "conflict", f"{name} changed on disk since it was read: read it again", hash=found)
        if keep > len(old) or keep < len(old) and not ends(old[:keep]):
            raise ApiError(400, "keep", "`keep` must be the end of a revision of this PDF")
        data = old[:keep] + new
        if new and not new.rstrip(b"\r\n \t\0").endswith(b"%%EOF"):
            raise ApiError(400, "tail", "`tail` must be an incremental update that ends with %%EOF")
        if data != old:
            studio.write_bytes(path, data)
        return 200, _answer(path, name, data)


def copy(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`POST /api/pdf {path}`: a copy that no build replaces, `report-marked.pdf`, then `report-marked-2.pdf`; it never overwrites."""
    path, name = _pdf(studio, body.get("path"))
    with studio.lock:
        data, number = path.read_bytes(), 1
        while True:
            there = path.with_name(path.stem + SUFFIX + (f"-{number}" if number > 1 else "") + path.suffix)
            if not there.exists() and not there.is_symlink() and _made(there) is None:
                break
            number += 1
        studio.write_bytes(there, data)
        return 201, _answer(there, studio._name_of(there), data)
