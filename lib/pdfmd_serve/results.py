"""Private Convert results. Only the server chooses a place for them, under its locked folder."""

from __future__ import annotations

import errno
import hashlib
import math
import os
import secrets
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import share
from .core import PAGE_PICTURES, ApiError
from .jobs import Job
from .stream import Download

RESULTS, RESULTS_WARN_PERCENT = 8, 20       # the defaults of `serve-results` and `serve-results-warn-percent`
OFFICE = {".docx", ".docm", ".doc", ".odt", ".ott", ".rtf"}


def digest(path):
    with path.open("rb") as file:
        value = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            value.update(chunk)
        return value.digest()


@dataclass
class Result:
    output: Path
    source: Path
    format: str
    original: bytes
    files: tuple[str, ...] = ()
    outside: bool = False               # the source is no file of the project
    run: str = ""                       # the results of one run of Convert stay and go together; "": one by itself, a preview

    def member(self, name=None):
        path = self.output
        if self.files:
            if name not in self.files:
                raise ApiError(404, "no_page", "No such page.")
            path = path.with_suffix("") / name
        if not safe_file(path):
            raise ApiError(404, "no_result", "This result is no longer available.")
        return path


def safe_file(path):
    return path.resolve() == path and path.is_file() and path.stat().st_nlink == 1



class Preview(Job):
    def __init__(self, studio, source, output, row, outside=False, run="", chapters=()):
        self.studio, self.source, self.output = studio, source, output
        self.result = Result(output, source, row["id"], digest(source), outside=outside, run=run)
        # Names of pictures in the result are written for the source's folder, where it is saved. Those of a Word file come out of it, beside the result.
        beside = {} if source.suffix.lower() in OFFICE else {"PDFMD_EXPORT_HOME": str(source.parent)}
        if outside:
            from .outside import environment
            self.upload = studio.outside.get(source.parent.name)
            beside = environment(source, output.parent, exact=bool(self.upload and self.upload.archive))
        words = tuple(row["pdfmd"])
        if chapters:
            words = ("--report", "--report-in-order", *words)
        command = studio.build_command(chapters[0] if chapters else source, "", words=words, output=output)
        super().__init__([*command, *map(str, chapters[1:])],
                         source.parent if outside else studio.root, studio._name_of, env=beside)

    def _said(self, error):
        """The reason that pdfmd gives, without the names of the private folder."""
        says = str(error.get("summary") or error.get("message") or "")
        for folder in (self.output.parent, self.source.parent, self.output.parent.parent) if self.result.outside else (self.output.parent, self.output.parent.parent):
            says = says.replace(str(folder) + os.sep, "").replace(str(folder), "")
        return says or "The preview could not be made."

    def _read_lines(self):
        # Both the progress lines and the full build record may contain private paths.
        with self.process.stderr as lines:
            for _ in lines:
                pass

    def _answer(self, printed):
        answer = super()._answer(printed)
        output = self.output
        extension = output.suffix[1:]
        folder = output.with_suffix("")
        if self.result.outside:
            from .outside import left_out
            answer["left_out"] = left_out(output.parent)
            if self.upload and self.upload.omitted:
                answer["left_out"]["archive"] = self.upload.omitted
        if not answer["ok"]:
            return {**self._failed("build-failed", self._said(answer["error"] or {})), **{key: answer[key] for key in ("left_out",) if key in answer}}
        ident = secrets.token_hex(16)
        info = {"id": ident, "name": output.name, "extension": extension}
        used = (answer["result"].get("engine") or {}).get("used")
        if isinstance(used, str) and used.replace("-", "").isalnum():
            info["engine"] = {"used": used}
        if safe_file(output):
            info["size"] = output.stat().st_size
        elif extension in PAGE_PICTURES and folder.resolve() == folder and folder.is_dir():
            files = sorted(folder.iterdir())
            if not files or any(p.suffix != output.suffix or not safe_file(p) for p in files):
                return self._failed("build-failed", "The page pictures could not be read.")
            self.result.files = tuple(p.name for p in files)
            info.update(files=self.result.files, size=sum(p.stat().st_size for p in files))
        else:
            return self._failed("build-failed", "The preview could not be made.")
        if self.result.files or (output.parent / "media").is_dir():
            info["zip"] = True                  # more than one file: `GET /api/result?id=ID&zip=1` gives them together
        with self.studio.lock:
            if self.stopped or self.studio.closed:
                return self._stopped()
            self.studio.results[ident] = self.result
            kept = make_room(self.studio, self.result)
        return {**answer, "result": info, "kept": kept}

    def _end(self, answer, **kwargs):
        if not answer.get("ok"):
            shutil.rmtree(self.output.parent, ignore_errors=True)
        super()._end(answer, **kwargs)


def make_room(studio, newest: Result) -> dict:
    """The oldest go when there are more than `serve-results` (under the studio's lock). A run counts as one, however many files it had, and the previews
    are counted by themselves, so that a look at a file never costs a download. What the page has to say comes back: the ids that went, and whether few places are left."""
    limit, gone = studio.result_limit, []

    def groups():
        found: dict = {}
        for ident, result in studio.results.items():
            if bool(result.run) == bool(newest.run):
                found.setdefault(result.run or ident, []).append(ident)
        return found

    held = groups()
    if limit is not None:
        for ids in list(held.values())[:max(0, len(held) - max(1, limit))]:
            if any(studio.results[ident] is newest for ident in ids):
                continue
            for ident in ids:
                remove(studio, ident)
                gone.append(ident)
    count = len(groups())
    return {"count": count, "limit": limit, "gone": gone, "few": few(count, limit, studio.result_warn)}


def few(count: int, limit: int | None, percent: float) -> bool:
    return limit is not None and percent > 0 and count >= max(1, math.ceil(limit * (100 - min(percent, 100)) / 100))


def keep(studio, body):
    """`PUT /api/result {keep: N}`: how many stay, from now on and in the person's own setup (-1: all of them)."""
    number = body.get("keep")
    if body.keys() != {"keep"} or isinstance(number, bool) or not isinstance(number, int) or not (number > 0 or number == -1):
        raise ApiError(400, "keep", "Say how many results to keep: a whole number from 1, or -1 for all.")
    from .programs import _update_user_config_option
    with studio.lock:
        _update_user_config_option("serve-results", str(number))
        studio.result_limit = None if number < 0 else number
    return 200, {"limit": studio.result_limit}


def begin(studio, source: Path, row: dict, outside: bool = False, run: str = "", chapters=()):
    if studio.shares is None or studio.shares.resolve().is_relative_to(studio.root):
        raise ApiError(503, "no_preview", "No private folder is available outside the project.")
    folder = share._home(studio).resolve() / secrets.token_hex(16)      # a data folder may lie behind a link
    folder.mkdir(mode=0o700)
    try:
        first = chapters[0] if chapters else source
        return Preview(studio, source, folder / first.with_suffix("." + row["extension"]).name, row, outside, run, chapters)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def find(studio, query):
    ident = query.get("id")
    if not isinstance(ident, str) or ident not in studio.results:
        raise ApiError(404, "no_result", "There is no such result.")
    return studio.results[ident]


def paragraphs(path):
    """A bounded text preview from document parts. No extraction, relationships or active markup."""
    import zipfile
    from xml.etree import ElementTree as xml

    parts = {".docx": "word/document.xml", ".odt": "content.xml"}
    lines = []
    remaining = 4 * 1024 * 1024
    try:
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                name = item.filename
                if path.suffix == ".epub":
                    if not name.endswith((".xhtml", ".html")) or name.endswith("nav.xhtml"):
                        continue
                elif path.suffix == ".pptx":
                    if not name.startswith("ppt/slides/slide") or not name.endswith(".xml"):
                        continue
                elif name != parts.get(path.suffix):
                    continue
                if item.file_size > remaining:
                    break
                data = archive.read(item)
                remaining -= len(data)
                if b"<!ENTITY" in data or b"\0" in data:
                    continue
                for node in xml.fromstring(data).iter():
                    tag = node.tag.split("}")[-1]
                    if tag not in {"p", "h", "h1", "h2", "h3", "h4"}:
                        continue
                    text = "".join(node.itertext()).strip()
                    if text:
                        lines.append(["h2" if tag == "h" else tag, text])
                    if len(lines) >= 300:
                        return lines
    except (zipfile.BadZipFile, xml.ParseError, RuntimeError, ValueError):
        return []
    return lines


def packed(result):
    """The result and the pictures beside it in one ZIP, for a browser, which saves one file: an open file without a name, so that a
    second download does not write into the one that is still on its way."""
    import tempfile
    import zipfile

    home = result.output.parent
    target = tempfile.TemporaryFile(dir=home)
    names = [result.output] if not result.files else [result.member(name) for name in result.files]
    media = home / "media"
    names += [path for path in sorted(media.rglob("*")) if path.is_file() and not path.is_symlink()] if media.is_dir() and not media.is_symlink() else []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in names:
            archive.write(path, path.relative_to(home).as_posix())
    target.seek(0)
    return target


def fetch(studio, query):
    with studio.lock:
        result = find(studio, query)
        # The desktop chooses a destination by upload id. Never pair a result with another upload.
        desktop = query.get("desktop")
        if desktop is not None and (not result.outside or result.source.parent.name != desktop):
            raise ApiError(404, "no_result", "No result for this file.")
        bundle = result.files or (result.output.parent / "media").is_dir() if desktop is not None else False
        if query.get("zip") == "1" or bundle:
            file = packed(result)
            size = os.fstat(file.fileno()).st_size
            return 200, Download(file, 0, size, size, False, name=result.output.stem + ".zip")
        if result.files and "file" not in query:
            return 200, {"files": result.files}
        output = result.member(query.get("file"))
        if query.get("text") == "1":
            return 200, {"paragraphs": paragraphs(output)}
        file = output.open("rb")
        size = os.fstat(file.fileno()).st_size
        download = Download(file, 0, size, size, False, name=output.name)
        download.mime = "application/octet-stream"
        return 200, download


def remove(studio, ident):
    result = studio.results.pop(ident)
    shutil.rmtree(result.output.parent, ignore_errors=True)


def discard(studio, query):
    with studio.lock:
        find(studio, query)
        remove(studio, query["id"])
        return 200, {"ok": True}


def publish(temp: Path, output: Path):
    """Create the final name atomically. No way of doing it replaces an existing destination."""
    if os.name == "nt":
        temp.rename(output)
        return
    try:
        os.link(temp, output)
    except FileExistsError:
        raise
    except OSError:                         # a disk without hard links, such as a USB stick
        with output.open("xb") as made:
            try:
                with temp.open("rb") as data:
                    shutil.copyfileobj(data, made)
            except BaseException:
                output.unlink(missing_ok=True)
                raise


def usual_rights(path: Path):
    """What any new file here gets. A temporary file is for its owner alone."""
    if os.name == "nt":
        return
    probe = path.with_name(path.name + ".new")
    folder = path.is_dir()
    probe.mkdir() if folder else probe.touch(exist_ok=False)
    try:
        path.chmod(stat.S_IMODE(probe.stat().st_mode))
    finally:
        probe.rmdir() if folder else probe.unlink()


def pictures(studio, result, output: Path) -> Path | None:
    """The folder with the pictures that came out of a Word file, when the result has one and it can lie beside `output`."""
    made = result.output.parent / "media"
    if result.files or not made.is_dir():
        return None
    beside, shown = studio.resolve((output.parent / "media").relative_to(studio.root).as_posix())
    if beside.exists() and not beside.is_dir():
        raise ApiError(409, "media", f"{shown} is a file, so the pictures of the document cannot be saved beside it.")
    return made


def publish_folder(temp, output):
    """A plain POSIX rename could replace an empty folder that just appeared."""
    if os.name == "nt":
        temp.rename(output)
        return
    import ctypes
    import sys
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "linux" and hasattr(libc, "renameat2"):
        status = libc.renameat2(-100, os.fsencode(temp), -100, os.fsencode(output), 1)  # RENAME_NOREPLACE
    elif sys.platform == "darwin":
        status = libc.renamex_np(os.fsencode(temp), os.fsencode(output), 4)  # RENAME_EXCL
    else:
        raise ApiError(501, "folder", "This system cannot safely publish a folder.")
    if status:
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise FileExistsError(code, os.strerror(code))
        output.mkdir()                      # a disk that knows no such rename: making a folder is exclusive too
        try:
            for item in temp.iterdir():
                shutil.copyfile(item, output / item.name)
        except BaseException:
            shutil.rmtree(output, ignore_errors=True)
            raise
        shutil.rmtree(temp, ignore_errors=True)


def save(studio, body):
    with studio.lock:
        result = find(studio, body)
        from . import undo
        again = body.get("again", "")
        if body.keys() - {"again"} != {"id", "output"} or not isinstance(again, str) or result.outside and "again" in body:
            raise ApiError(400, "body", "Save takes an id and an output name.")
        source = result.source
        prior = studio.remakes.get(again)

        def matches(path):
            if not prior or prior[:3] != (source, result.format, path) or result.files:
                return False
            try:
                return prior[3] == undo.fingerprint(path, ())
            except (OSError, ValueError, RuntimeError):
                return False

        def check():
            if result.outside:                  # the copy may be off the list by now; the result is what it is
                target = studio.export_output(body, studio.export_row({"format": result.format}, source))
                if (studio.root / body["output"]).is_symlink():
                    raise ApiError(409, "exists", "The file is there already.", exists=body["output"])
                return target
            request = {"file": source.relative_to(studio.root).as_posix(), "format": result.format, "output": body["output"]}
            if not source.is_file() or source.resolve() != source or digest(source) != result.original:
                raise ApiError(409, "source_changed", "The source has changed. Make the preview again.")
            if prior:
                request["replace"] = True
            target = studio.build_request(request)[2]["output"]
            if prior and not matches(target):
                raise ApiError(409, "exists", "The earlier result has changed.", exists=body["output"])
            if (studio.root / body["output"]).is_symlink():
                raise ApiError(409, "exists", "The file is there already.", exists=body["output"])
            return target

        output = check()
        media = pictures(studio, result, output)
        temp = None
        try:
            if result.files:
                temp = Path(tempfile.mkdtemp(dir=output.parent))
                for name in result.files:
                    shutil.copyfile(result.member(name), temp / name)
            else:
                with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as written:
                    temp = Path(written.name)
                    with result.member().open("rb") as data:
                        shutil.copyfileobj(data, written)
            usual_rights(temp)
            if check() != output:
                raise ApiError(409, "path", "The destination has changed.")
            try:
                if result.files:
                    output = output.with_suffix("")
                    publish_folder(temp, output)
                    temp = None
                else:
                    if prior:
                        os.replace(temp, output)
                        temp = None
                        del studio.remakes[again]
                    else:
                        publish(temp, output)
                    if os.name == "nt":
                        temp = None  # rename consumed the temporary name
            except FileExistsError:
                raise ApiError(409, "exists", "The file is there already.", exists=body["output"]) from None
        finally:
            if temp is not None:
                if result.files:
                    shutil.rmtree(temp, ignore_errors=True)
                else:
                    temp.unlink(missing_ok=True)
        copied = {}
        if media is not None:
            from pdfmd_routing.office import copy_media_beside
            copy_media_beside(result.output.parent, output.parent, copied=copied)
        answer = {"file": output.relative_to(studio.root).as_posix()}
        # Only the adjacent Convert view requests a remake. A folder of pages always gets a fresh name.
        if "again" in body and not result.files:
            try:
                stamp = undo.fingerprint(output, ())
            except (OSError, ValueError, RuntimeError):
                pass
            else:
                token = secrets.token_hex(16)
                studio.remakes[token] = (source, result.format, output, stamp)
                answer["again"] = token
        undo.remember(studio, output, answer, result.files, copied)
        return 200, answer
