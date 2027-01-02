"""An `.mdz` in the studio (`pdfmd --serve FILE.mdz`): `/api/mdz` says what the opened archive is and does what the person answers.

The project is the archive's working folder, so everything else of the API works on it as on any folder; a save of a file (`PUT /api/file`) stays in
that folder. Only `POST /api/mdz` writes the archive, and only the one that the server was started on: a request names no path.
While the archive is protected the server answers what is in `WHILE_PROTECTED` and every GET, and refuses the rest: the page is not what keeps a
stranger's file from being built. `core.archive` is the opened archive (`pdfmd_mdz.workspace.Workspace`), passed in like the rest of pdfmd.
"""

from __future__ import annotations

import errno
import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path

from .core import RAW_TYPES, ApiError, is_binary, is_utf8
from .stream import FilePart

WHILE_PROTECTED = frozenset({("PUT", "/api/project"), ("POST", "/api/render"), ("POST", "/api/picture"), ("PUT", "/api/tabs"), ("PUT", "/api/hints"), ("PUT", "/api/mdz"), ("DELETE", "/api/mdz"), ("POST", "/api/link")})
LINKS = ("keep", "remove", "regular")
OUTSIDE_TEXT = frozenset({".txt"})


@dataclass
class OutsideFile(FilePart):
    mime: str = "application/octet-stream"
    headers = {}


def _outside_kind(path: Path) -> tuple[str, str] | None:
    """Kind and MIME type of an outside file Colophon may show in a read-only tab, or None."""
    from pdfmd_routing.outside import MARKDOWN

    suffix = path.suffix.lower()
    if suffix in MARKDOWN:
        return "markdown", "text/markdown; charset=utf-8"
    if suffix in OUTSIDE_TEXT:
        return "text", "text/plain; charset=utf-8"
    if suffix == ".pdf":
        return "pdf", "application/pdf"
    if suffix in RAW_TYPES:
        return "image", RAW_TYPES[suffix]
    return None


def _open_regular(path: Path, max_bytes: int | None):
    """Open ``path`` without following a symlink at the leaf, verify it is a regular file within the size cap."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise ApiError(409, "target_changed", f"{path.name} changed while opening: look at it again") from None
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ApiError(400, "not_file", f"{path.name} is not a regular file")
        if max_bytes is not None and st.st_size > max_bytes:
            raise ApiError(413, "file_too_large", f"{path.name} is {st.st_size} bytes, over the limit of {max_bytes} (the setting serve-max-file-mb)")
        handle = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    return handle, st.st_size


def _outside_target(studio, path: Path, to: str):
    """Resolve an outside link from ``path`` in the opened archive relative to ``archive.archive.parent``.

    Returns ``(host, origin, denied_target, resolved, refusal)``. When ``refusal`` is not None it is
    ``(status, code, message)`` for a link refused without a question.
    """
    from pdfmd_mdz.links import FilesystemHost, LinkContext, LinkOrigin, _is_mdz_name, resolve_link

    archive = studio.archive
    file = archive.archive.name
    if not archive.archive.is_file():
        return None, None, None, None, (404, "gone", f"{file} is no longer where it was opened, so {to} cannot be followed")
    if to.split("#", 1)[0].split("?", 1)[0].endswith("/"):
        return None, None, None, None, (400, "folder", f"{to} is a folder, not a file")
    origin_archive = archive.archive.parent.resolve() / file
    host = FilesystemHost(Path(origin_archive.anchor))
    rel_archive = origin_archive.relative_to(host.root).as_posix()
    origin_name = path.relative_to(archive.folder).as_posix()
    origin = LinkOrigin(archive=rel_archive, path=origin_name)
    found = resolve_link(to, origin, host, context=LinkContext(into_archive_links=False, trust_root=None), use="navigate")
    if found.reason != "denied" or found.target is None:
        return None, None, None, None, (403, "outside", f"{to} leads out of {file}, and is not followed")
    if not found.target:
        return None, None, None, None, (400, "folder", f"{to} is a folder, not a file")
    if _is_mdz_name(Path(found.target).name):
        return None, None, None, None, (403, "archive_link", f"{to} leads into another .mdz, which is not followed")
    try:
        resolved = (host.root / found.target).resolve()
    except (OSError, RuntimeError):
        return None, None, None, None, (400, "invalid", f"{to} could not be resolved")
    return host, origin, found.target, resolved, None


def _refuse_resolved(resolved: Path, to: str, archive_name: str):
    """Refusal for a resolved host target that cannot be opened: another .mdz, a folder, or an unsupported type."""
    from pdfmd_mdz.links import _is_mdz_name

    if _is_mdz_name(resolved.name):
        return 403, "archive_link", f"{to} leads into another .mdz, which is not followed"
    if resolved.is_dir():
        return 400, "folder", f"{to} is a folder, not a file"
    if _outside_kind(resolved) is None:
        return 415, "unsupported_type", f"{resolved.name} cannot be opened from outside {archive_name}: only Markdown, plain text, pictures and PDFs are opened"
    return None


def check(studio, route: tuple[str, str]) -> None:
    """Refuses what a protected archive does not allow."""
    if studio.archive is not None and studio.archive.protected and route[0] != "GET" and route not in WHILE_PROTECTED:
        raise ApiError(403, "protected", f"{studio.archive.archive.name} is open to read only: choose Enable Editing first")


def _opened(studio):
    if studio.archive_closed:
        raise ApiError(410, "closed", "the archive was closed")
    if studio.archive is None:
        raise ApiError(409, "no_archive", "this project is a folder, not an .mdz")
    return studio.archive


def told(studio) -> dict:
    """What a window shows of the archive. `changed`: what a save would write, "" nothing, "results" only what builds left, "text" more."""
    archive = studio.archive
    from pdfmd_mdz.trust import code_digest

    state, items = archive.code_told()
    files = [{"kind": item.kind, "path": item.path, "preview": item.preview} for item in items]
    return {"file": archive.archive.name, "place": studio.display(archive.archive.parent), "protected": archive.protected, "why": archive.why,
            "code": {"state": state, "files": files, "shown": code_digest(items)}, "changed": archive.changed(), "outside": archive.outside(),
            "gone": not archive.archive.is_file(), "recovered": archive.recovered, "links": list(archive.record.symlinks)}


def state(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`GET /api/mdz`"""
    _opened(studio)
    return 200, told(studio)


def named(studio, path: Path | None):
    """`find(link)` for the links and pictures of the text ``path``, by MDZip's rule: what `pdfmd_mdz.inside.Inside.resolve` answers, a sentence when the link
    leads nowhere, and the file whose name differs in upper and lower case only. What a part of a document names counts from the document's folder as well, as in its build."""
    from pdfmd_mdz.inside import Inside

    folder, file = studio.archive.folder, studio.archive.archive.name
    inside, name = Inside(folder), path.relative_to(folder).as_posix() if path else "index.md"
    whole = studio.archive.whole_of(path, studio.document_of) if path else None

    def find(link: str):
        found = inside.resolve(link, name)
        if found.kind == "unresolved" and whole:
            found = (again := inside.resolve(link, whole)).kind == "internal" and again or found
        if found.kind != "unresolved":
            return found, "", None
        if found.reason == "unsupported":
            return found, f"{link} leads out of {file}, and is not followed", None
        near = inside.near(link, name) if found.reason == "not-found" else None
        return found, f"Not in {file}: {link}" + (f" ({near} is)" if near else ""), near
    return find


def link(studio, query: dict, body: dict) -> tuple[int, dict | FilePart]:
    """`GET /api/link?from=NAME&to=LINK`: the file of the opened archive that a link of the text NAME leads to (`path`, null for none, and then `why`),
    and the `place` in it. For an askable link leading out of the archive, also names `target` (symlinks followed) and whether it was already `allowed`
    in this opening. `GET /api/link?id=TOKEN` streams an already-allowed outside picture or PDF."""
    archive = _opened(studio)
    if "id" in query:
        entry = studio.outside_link_files.get(query.get("id") or "")
        if entry is None:
            raise ApiError(404, "no_file", "that outside file is not open")
        resolved, mime = entry
        handle, size = _open_regular(resolved, studio.max_file_bytes)
        return 200, OutsideFile(handle, 0, size, size, False, mime=mime)
    path, _name = studio.resolve(query.get("from"))
    to = query.get("to") or ""
    found, why, _near = named(studio, path)(to)
    if found.entry is not None:
        return 200, {"path": found.entry, "place": found.fragment or ""}
    if found.reason == "unsupported":
        _host, _origin, _rel, resolved, refusal = _outside_target(studio, path, to)
        if refusal is None:
            refusal = _refuse_resolved(resolved, to, archive.archive.name)
        if refusal is not None:
            return 200, {"path": None, "place": "", "why": refusal[2]}
        shown = str(resolved)
        return 200, {"path": None, "place": "", "why": why, "target": shown, "allowed": shown in studio.outside_links_allowed}
    return 200, {"path": None, "place": "", "why": why or "Not a link to a file"}


def open_link(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`POST /api/link {from, to, target}`: opens an outside file after the person said Open Anyway. Re-resolves the link on the server
    against the archive's real folder, refuses if the target changed, is not an allowed type, or is missing, and returns read-only text
    or a session token for a picture/PDF. Never takes a bare path from the page."""
    from pdfmd_mdz.links import LinkContext, resolve_link

    archive = _opened(studio)
    if (not isinstance(body, dict) or set(body.keys()) != {"from", "to", "target"}
            or not all(isinstance(body[k], str) and body[k] for k in ("from", "to", "target"))):
        raise ApiError(400, "body", "`from`, `to` and `target` are needed")
    path, _name = studio.resolve(body["from"])
    to, shown = body["to"], body["target"]
    found, why, _near = named(studio, path)(to)
    if found.reason != "unsupported":
        raise ApiError(400, "not_outside", why or f"{to} does not lead out of {archive.archive.name}")
    host, origin, rel_target, resolved, refusal = _outside_target(studio, path, to)
    if refusal is not None:
        raise ApiError(*refusal)
    if str(resolved) != shown:
        raise ApiError(409, "target_changed", f"{to} now points to another file: look at it again")
    refusal = _refuse_resolved(resolved, to, archive.archive.name)
    if refusal is not None:
        raise ApiError(*refusal)
    kind, mime = _outside_kind(resolved)
    allowed = resolve_link(
        to,
        origin,
        host,
        context=LinkContext(into_archive_links=False, trust_root=None, allowed_paths=(rel_target,)),
        use="navigate",
    )
    if allowed.kind != "host":
        raise ApiError(404, "no_file", f"{resolved.name} is not there")
    place = allowed.fragment or ""
    handle, _size = _open_regular(resolved, studio.max_file_bytes)
    with handle:
        if kind in ("markdown", "text"):
            data = handle.read()
            if is_binary(data):
                raise ApiError(415, "binary", f"{resolved.name} is not a text file")
            if not is_utf8(data):
                raise ApiError(415, "not_text", f"{resolved.name} is not UTF-8 text")
            encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
            text = data.decode(encoding).replace("\r\n", "\n")
            with studio.lock:
                studio.outside_links_allowed.add(shown)
            return 200, {"kind": kind, "name": resolved.name, "target": shown, "place": place, "text": text, "readOnly": True}
    with studio.lock:
        studio.outside_links_allowed.add(shown)
        ident = next((key for key, value in studio.outside_link_files.items() if value[0] == resolved), None)
        if ident is None:
            ident = secrets.token_hex(16)
            studio.outside_link_files[ident] = (resolved, mime)
    return 200, {"kind": kind, "name": resolved.name, "target": shown, "place": place, "id": ident, "readOnly": True}


def allow(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`PUT /api/mdz {editing: true}` or `{code: "once" | "always", shown}`: two permissions, each asked for by itself. `shown` is the one of `code` that came with
    the files that the person saw; when the code is another by now nothing is allowed (409 `code_changed`)."""
    from pdfmd_mdz.workspace import CodeChanged

    archive = _opened(studio)
    if (not body or body.keys() - {"editing", "code", "shown"} or body.get("editing", True) is not True or body.get("code", "once") not in ("once", "always")
            or ("code" in body) != isinstance(body.get("shown"), str)):
        raise ApiError(400, "body", '`editing` is true, or `code` is "once" or "always" and `shown` says which code')
    with studio.lock:
        if "code" in body:
            try:
                archive.allow_code(always=body["code"] == "always", shown=body["shown"])
            except CodeChanged:
                raise ApiError(409, "code_changed", f"the code in {archive.archive.name} has changed since you were asked: look at it again") from None
        if "editing" in body:
            archive.allow_editing()
        return 200, told(studio)


def save(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`POST /api/mdz {links?, main?}`: writes the archive. `saved` is the name it has now; `conflict` the name of the one that another program changed and that
    was left alone. `repacked` are the files that were packed by a method an .mdz may not use, which the save has put right. An archive with symbolic links is asked about once (409 `links`): keep them, leave them out, or make small text files of them. Where no file would be
    the first, 409 `first` names the `candidates`, and `main` is the one that the person chose."""
    archive = _opened(studio)
    links, main = body.get("links", studio.archive_links), body.get("main")
    if links is not None and links not in LINKS or body.keys() - {"links", "main"}:
        raise ApiError(400, "body", "`links` is one of " + ", ".join(LINKS))
    if "main" in body and main not in archive.first()[2]:
        raise ApiError(400, "main", "`main` is one of the `candidates`")
    with studio.lock:
        if main:
            archive.choose(main)
        if archive.record.symlinks and links is None:
            raise ApiError(409, "links", f"{archive.archive.name} holds symbolic links, which are not followed", links=list(archive.record.symlinks))
        try:
            result = archive.save(links=links or "keep")
        except ValueError as error:                                # an MdzError: a name that no archive takes, a file that is a folder too
            _main, why, names = archive.first()
            if getattr(error, "code", "") in ("ERR_ENTRYPOINT_MISSING", "ERR_ENTRYPOINT_UNRESOLVED") and names:
                raise ApiError(409, "first", why, candidates=names) from error
            raise ApiError(422, "save", f"{archive.archive.name} was not saved: {error}", reason=getattr(error, "code", "")) from error
        except OSError as error:
            raise ApiError(500, "save", f"{archive.archive.name} was not saved: {error.strerror or error}") from error
        studio.archive_links = links
        return 200, {**told(studio), "saved": result.path.name, "conflict": result.original_path.name if result.conflicted else None,
                     "repacked": result.repacked}


def close(studio, query: dict, body: dict) -> tuple[int, dict]:
    """`DELETE /api/mdz {discard?}`: takes the working folder away. Text that is not in the archive (409 `changed`), or an archive that is not on the disk any more (409 `gone`), is refused unless
    `discard` is true."""
    archive = _opened(studio)
    if body.keys() - {"discard"} or not isinstance(body.get("discard", False), bool):
        raise ApiError(400, "body", "`discard` is true or false")
    with studio.lock:
        if studio.job is not None:
            studio.job.stop()
        if not body.get("discard") and archive.changed() == "text":
            raise ApiError(409, "changed", f"{archive.archive.name} has changes that are not saved")
        if not body.get("discard") and archive.gone():
            raise ApiError(409, "gone", f"{archive.archive.name} is not on the disk any more: it was moved, renamed or deleted")
        kept = finish(studio, discard=body.get("discard", False))
        return 200, {"closed": True, **({"kept": studio.display(kept)} if kept else {})}


def finish(studio, *, discard: bool = False):
    """The end of the opening. What builds left is saved first, unless another program changed the archive: that is no reason for a second copy."""
    archive = studio.archive
    if not discard and not archive.protected and archive.changed() == "results" and not archive.gone() and not archive.outside():
        try:
            archive.save(links=studio.archive_links or "keep")
        except (OSError, ValueError):
            pass                                                   # a PDF that can be built again
    if studio.root in (Path.cwd().resolve(), *Path.cwd().resolve().parents):
        os.chdir(archive.root.parent)                              # Windows removes no folder that is a program's working one
    studio.end_views()
    kept = archive.close()
    for file in (studio._pin_file(), studio._folder_file(studio.tabs)):
        if file is not None:
            file.unlink(missing_ok=True)
    studio.outside_links_allowed.clear()
    studio.outside_link_files.clear()
    studio.archive, studio.archive_closed = None, True
    return kept


def server_ends(studio) -> None:
    """The server ends without a word from its window. Text that is not in the archive, and the folder of an archive that is gone, wait
    for the next start; anything else is tidied up."""
    archive = studio.archive
    if archive is None:
        return
    if archive.changed() == "text" or archive.gone():
        archive.unlock()
    else:
        finish(studio)
