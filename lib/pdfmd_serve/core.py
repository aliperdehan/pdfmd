"""The handlers of `pdfmd --serve` and `pdfmd --api` (entry 3do of the maintainer's notes): a request goes in (method, target, JSON body),
a status and a JSON object or an opened source PDF come out. No sockets here, so the command line and the HTTP shell use the same handlers.

The API is a public contract: every JSON answer carries `api: 1`, an addition keeps the number, a change of meaning raises it. A list is never
an answer by itself (`{"api": 1, "items": [...]}`), so the number always has a place to be.

What belongs to pdfmd itself (which file a bare `pdfmd` builds and why, which metadata files it finds, how a file is written to disk) is passed
in by pdfmd.py as functions, so this package imports nothing from it.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import html as html_lib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from .contain import contained

from pdfmd_base import LIVE_CITATION_PATH, LIVE_PROJECT, UsageError, pandoc_run, replace_file
from pdfmd_base.markdown import front_line_count
from pdfmd_bridge.goals import OFFICE_INPUT_EXTENSIONS
from pdfmd_log import emit
from pdfmd_routing.office import PANDOC_OFFICE_EXTENSIONS

if TYPE_CHECKING:
    from .stream import FilePart

API_VERSION = 1

# Seconds one render may take. A live render is pandoc on a few pages (0.05 s measured); the limit only keeps a hung process from holding a
# request for good, and no sensible knob exists for it (entry 3do records it as a constant on purpose).
RENDER_TIMEOUT = 60

# The defaults of the settings `serve-max-files` (files and folders of a project that are looked at and listed) and `serve-max-file-mb` (the
# largest text the page may open). A negative number: no limit. 0: nothing is listed, no text is opened.
MAX_FILES = 5000
# The default of `serve-settings-seconds`: how long the settings of the project's folders are kept before they are read again. A negative number: for good.
SETTINGS_SECONDS = 2
MAX_FILE_MB = 50
# The defaults of `serve-picture-mb` and `serve-picture-seconds`: the largest picture from the web that the live view gets, and how long it may take. A negative
# number: no limit. 0: none is fetched.
PICTURE_MB, PICTURE_SECONDS = 20, 15
# The defaults of `serve-outside-files` and `serve-outside-mb`: how many files from outside the project Convert holds at once, pictures counted, and
# how much they may take together. A negative number: no limit; 0: none is taken in.
OUTSIDE_FILES, OUTSIDE_MB = 500, 500
# The default of `serve-outside-seconds`: how long Pandoc may look for the pictures that a Markdown file from outside names. Negative: no limit; 0: not looked for.
OUTSIDE_SECONDS = 10

KINDS = {
    **dict.fromkeys(OFFICE_INPUT_EXTENSIONS | {".epub", ".mobi", ".azw3", ".kepub", ".tif", ".tiff", ".zip", ".7z", ".rar"}, "external"),
    **dict.fromkeys(PANDOC_OFFICE_EXTENSIONS, "word"),
    ".md": "markdown", ".markdown": "markdown", ".bib": "bib", ".yaml": "metadata", ".yml": "metadata", ".csl": "csl", ".csv": "csv",
    ".typ": "typst", ".tex": "tex", ".html": "html", ".htm": "html", ".css": "css", ".lua": "lua", ".pdf": "pdf", ".txt": "text",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".gif": "image", ".svg": "image", ".webp": "image",
}
# What /api/raw serves as it is: what the page's viewer can show (a text file goes through /api/file, which keeps its line endings and its mtime).
RAW_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".svg": "image/svg+xml",
             ".webp": "image/webp", ".pdf": "application/pdf"}
PROJECT_PRIVATE_DIRS = frozenset({".git", "__pycache__", "node_modules"})
# a position from pandoc reading standard input has no file name (`5:1-6:1`); the page's source mirror wants `name@5:1-6:1`
HIDDEN_COPY = re.compile(r"[^\s:]*\.pdfmd-live-")      # the name of the copy of an unsaved text (see document_file): a note names the document instead
POSITION = re.compile(r'data-pos="(\d+:\d+-\d+:\d+(?:;\d+:\d+-\d+:\d+)*)"')      # a table has two, `4:1-5:1;3:1-6:1`
# lines of Pandoc's that say nothing about the document: the option's newer name, and its own second position on a list item (3.1.3)
PANDOC_NOISE = ("Deprecated: --mathml", "Ignoring duplicate attribute data-pos=")

LIVE_TEMPLATE = """$if(title)$
<header id="title-block-header">
<h1 class="title">$title$</h1>
$for(author)$
<p class="author">$if(it.name)$$it.name$$else$$it$$endif$</p>
$endfor$
$if(date)$
<p class="date">$date$</p>
$endif$
</header>
$endif$
$body$
"""


def _remove_preview_copy(path: Path, identity: os.stat_result) -> None:
    """Remove this render's file, leaving any replacement at its old name alone."""
    try:
        current = path.lstat()
    except FileNotFoundError:
        return
    if os.path.samestat(current, identity):
        path.unlink()


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


PAGE_PICTURES = {"png", "jpg", "tiff", "svg", "eps", "ps"}      # formats that hold one page: a longer document becomes a folder of numbered files


def export_formats() -> list[dict]:
    """The export table, `formats.json`: one row for each thing Export As can write."""
    from importlib import resources
    return json.loads((resources.files(__package__) / "formats.json").read_text(encoding="utf-8"))


def project_path(root: Path, name: str) -> tuple[Path, str]:
    """Share the direct routes' canonical boundary with main-file discovery."""
    target = (root / name).resolve()
    try:
        relative = target.relative_to(root)
    except ValueError:
        raise ApiError(403, "outside", "that path is outside the project folder") from None
    private = next((part for part in relative.parts if part.casefold() in PROJECT_PRIVATE_DIRS), None)
    if private is not None:
        label = "the repository's own folder" if private.casefold() == ".git" else f"the {private} folder"
        raise ApiError(403, "outside", f"{label} is not served")
    return target, relative.as_posix()


def filesystem_error(error: OSError) -> ApiError:
    """Turn expected filesystem failures into the same API error contract for JSON and raw requests."""
    if isinstance(error, FileNotFoundError):
        return ApiError(404, "no_file", "the file no longer exists")
    if isinstance(error, PermissionError):
        return ApiError(403, "permission", "you may not read or write this file")
    return ApiError(500, "filesystem", "a filesystem operation failed")


@contextlib.contextmanager
def writing(name: str):
    """What stops ``name`` from being written, in words that a window can show as they are."""
    try:
        yield
    except OSError as error:
        if isinstance(error, PermissionError) or error.errno == errno.EROFS:
            raise ApiError(403, "permission", f"{name} was not written: you may not write in this folder") from error
        if error.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", None)):
            raise ApiError(507, "no_space", f"{name} was not written: the disk is full") from error
        raise


def content_hash(data: bytes) -> str:
    """The version of a file as `GET /api/file` names it: SHA-256 of the bytes on disk, so the BOM and the line endings count."""
    return hashlib.sha256(data).hexdigest()


def is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


# how files that are never text begin: zip (Word, Excel, EPUB), PDF, old Office, PNG, JPEG, GIF, gzip, xz, 7z, RAR
BINARY_STARTS = (b"PK\x03\x04", b"%PDF-", b"\xd0\xcf\x11\xe0", b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"\x1f\x8b", b"\xfd7zXZ", b"7z\xbc\xaf", b"Rar!")
WIDE_MARKS = (b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff")       # UTF-16 and UTF-32, whose texts are full of zero bytes


def is_binary(data: bytes, encoding: object = None) -> bool:
    """Whether bytes that are not UTF-8 are no text at all (a Word file, a picture): in Latin-1 every byte is a character, so such a
    file "reads", and saved as UTF-8 it would be destroyed. A zero byte says so too, except in the wide encodings: a text with their
    mark, or one that a person reads as `encoding`, one of them."""
    if data.startswith(BINARY_STARTS):
        return True
    wide = isinstance(encoding, str) and re.match(r"utf-?_?(?:16|32)|ucs", encoding, re.I)
    return b"\0" in data and not wide and not data.startswith(WIDE_MARKS)


def windows_code_page() -> int:
    """The number of the encoding this Windows PC's older programs write text in (1251 for Russian); 0 on another system."""
    if os.name != "nt":
        return 0
    import ctypes
    return ctypes.windll.kernel32.GetACP()


def likely_encoding(data: bytes) -> str:
    """The encoding to try first for a file that is not UTF-8 (an IANA name): the PC's own one, when every byte means something in it; else none."""
    page = windows_code_page()
    name = {932: "shift_jis", 936: "gb18030", 949: "euc-kr", 950: "big5"}.get(page, f"windows-{page}")
    if page in (0, 65001):          # 65001 is UTF-8, which it is not
        return ""
    try:
        data.decode(name)
    except (LookupError, ValueError):
        return ""
    return name


def read_as(data: bytes, encoding: object, name: str) -> str:
    """The text of a file that is not UTF-8, in the encoding a person has chosen (an IANA name)."""
    if is_binary(data, encoding):
        raise ApiError(415, "binary", f"{name} is not a text file: open it in its own program")
    if not isinstance(encoding, str) or not encoding:
        utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
        raise ApiError(415, "not_text", f"{name} is not UTF-8 text", utf16=utf16, likely="utf-16" if utf16 else likely_encoding(data))
    try:
        return data.decode(encoding[2:] if encoding.lower().startswith("x-") else encoding)       # Python knows x-mac-cyrillic without the x
    except LookupError:
        raise ApiError(400, "encoding", f"no encoding is called {encoding}") from None
    except ValueError:
        raise ApiError(415, "not_text", f"{name} cannot be read as {encoding}: some of its bytes mean nothing in it") from None


def line_ends(data: bytes) -> dict:
    """How the lines of a file end, as the answers name it: `crlf` when any line does, and whether some end otherwise."""
    windows = data.count(b"\r\n")
    return {"lineEnding": "crlf" if windows else "lf", "mixedLineEndings": 0 < windows < data.count(b"\n")}


def file_bytes(text: str, body: dict) -> bytes:
    """The bytes of a file that has no older version to go by: `encoding` and `lineEnding` as `GET /api/file` names them (none sent: UTF-8 without a BOM, LF)."""
    encoding, ending = body.get("encoding") or "utf-8", body.get("lineEnding") or "lf"
    if encoding not in ("utf-8", "utf-8-sig") or ending not in ("lf", "crlf"):
        raise ApiError(400, "text", "`encoding` is utf-8 or utf-8-sig, `lineEnding` is lf or crlf")
    text = text.replace("\r\n", "\n")
    return (text.replace("\n", "\r\n") if ending == "crlf" else text).encode(encoding)


def restore_line_endings(old: bytes, text: bytes) -> bytes:
    """Restore the separator after each retained line, then fill inserted separators."""
    if b"\r\n" not in old:
        return text
    normal = old.replace(b"\r\n", b"\n")
    if normal == text:
        return old
    if old.count(b"\r\n") == normal.count(b"\n"):
        return text.replace(b"\n", b"\r\n")

    from bisect import bisect_left
    from difflib import SequenceMatcher

    original, changed = normal.split(b"\n"), text.split(b"\n")
    separators = [b"\r\n" if line.endswith(b"\r") else b"\n" for line in old.split(b"\n")[:-1]]
    # Diff the changed span only. In a replacement, pair the edited lines in order.
    start, old_end, new_end = 0, len(original), len(changed)
    while start < min(old_end, new_end) and original[start] == changed[start]:
        start += 1
    while start < min(old_end, new_end) and original[old_end - 1] == changed[new_end - 1]:
        old_end -= 1
        new_end -= 1
    matches = {i: separators[i] for i in range(min(start, len(separators), len(changed) - 1))}
    diff = SequenceMatcher(None, original[start:old_end], changed[start:new_end], autojunk=False)
    for _, a, b, c, d in diff.get_opcodes():
        for i, j in zip(range(start + a, start + b), range(start + c, start + d)):
            if i < len(separators) and j < len(changed) - 1:
                matches[j] = separators[i]
    for i, j in zip(range(old_end, len(separators)), range(new_end, len(changed) - 1)):
        matches[j] = separators[i]

    anchors = list(matches)
    result = bytearray()
    for i, line in enumerate(changed[:-1]):
        result.extend(line)
        if not anchors:
            result.extend(separators[0])
            continue
        right = bisect_left(anchors, i)
        before = anchors[max(0, right - 1)]
        after = anchors[min(right, len(anchors) - 1)]
        result.extend(matches[before if abs(i - before) <= abs(after - i) else after])
    result.extend(changed[-1])
    return bytes(result)


def kind_of(name: str) -> str:
    return KINDS.get(os.path.splitext(name)[1].lower(), "other")


def is_document(path: Path) -> bool:
    """A file that is built itself: Markdown, Typst, and LaTeX with a \\documentclass or a document environment (else it is a chapter or a preamble of another file)."""
    kind = kind_of(path.name)
    return kind in ("markdown", "typst") or kind == "tex" and re.search(rb"^[^%\r\n]*\\(?:document(?:class|style)\b|begin\s*\{document\})", path.read_bytes(), re.M) is not None


def strip_wrappers(html: str) -> str:
    """Pandoc's `sourcepos` wraps every word in a span of its own; the blocks keep their position, the word wrappers go. A wrapper is
    marked `data-wrapper="1"`; an older Pandoc (3.1.3) does not mark it, and there it is the span whose only attribute is its position."""
    pattern = re.compile(r'<span (?:data-wrapper="1"[^>]*|data-pos="[^"]*")>((?:(?!<span).)*?)</span>', re.S)
    while True:
        html, n = pattern.subn(r"\1", html)
        if not n:
            return html


def place_items(html: str) -> str:
    """The places of a list's items, which the filter `sourcepos.lua` left in the list's `data-items`, go to the `<li>`s. A filter that
    added or took out an item makes the numbers differ: then the list keeps its own place only."""
    out, at, tags = [], 0, re.compile(r"<(/?)(ul|ol|li)\b")
    for match in re.finditer(r'(<(?:ul|ol|div)\b[^>]*?)\s+data-items="([^"]*)"', html):
        if match.start() < at:
            continue
        items, depth, end = [], 0, len(html)
        for tag in tags.finditer(html, match.start()):
            if tag[2] == "li":
                items += [tag.end()] if not tag[1] else []
            else:
                depth += -1 if tag[1] else 1
                if depth == 0:
                    end = tag.start()
                    break
        places = match[2].split(",")
        out += [html[at:match.start()], match[1]]
        at = match.end()
        for start, place in zip(items, places) if len(items) == len(places) else ():
            out += [html[at:start], f' data-pos="{place}"' if place else ""]
            at = start
        out.append(html[at:end])
        at = end
    return "".join(out) + html[at:]


def one_position(value: str) -> str:
    """`4:1-5:1;3:1-6:1` (a table's two) as the one range that holds them all."""
    if ";" not in value:
        return value
    places = [[tuple(map(int, end.split(":"))) for end in part.split("-")] for part in value.split(";")]
    first, last = min(place[0] for place in places), max(place[1] for place in places)
    return f"{first[0]}:{first[1]}-{last[0]}:{last[1]}"


def headings(text: str) -> list[dict]:
    """ATX headings of a Markdown text, outside the front matter and the code fences: `[{level, title, line}]`."""
    items, fence, lines = [], None, text.split("\n")
    for i in range(front_line_count(lines), len(lines)):
        line = lines[i]
        opener = re.match(r"\s{0,3}(`{3,}|~{3,})", line)
        if opener:
            mark = opener.group(1)[0]
            if fence is None:
                fence = mark
            elif fence == mark:
                fence = None
            continue
        if fence is None:
            m = re.match(r"\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$", line)
            if m:
                items.append({"level": len(m.group(1)), "title": m.group(2).strip(), "line": i + 1})
    return items


LIVE_READER = "commonmark_x+sourcepos+tex_math_dollars"


class Core:
    """One project folder. `pick_main(root)` -> (path or None, why[, tied paths]); `discover(root, main)` -> [{"role", "file"}];
    `write_bytes(path, data)` is an atomic write; `filters(source, metadata)` is a context manager that yields the Pandoc arguments (the
    filters) pdfmd puts on the document in ``source``, a file holding the text being rendered: the very list a build writes (entry 3do);
    `places()` names the folders outside the project that those filters may open (pdfmd's cache; see contain.py)."""

    def __init__(self, root: Path, pick_main: Optional[Callable] = None, discover: Optional[Callable] = None,
                 write_bytes: Optional[Callable] = None, which: Callable = shutil.which, display: Optional[Callable] = None,
                 filters: Optional[Callable] = None, places: Optional[Callable] = None, linked: Optional[Callable] = None,
                 render_text: Optional[Callable] = None,
                 metadata_order: Optional[Callable] = None, title_options: Optional[Callable] = None,
                 heading_ids: Optional[Callable] = None,
                 max_files: int | None = None, max_file_bytes: int | None = None, max_picture_bytes: int | None = None, picture_seconds: float | None = None,
                 build_command: Optional[Callable] = None, document_of: Optional[Callable] = None, pdf_of: Optional[Callable] = None, pins: Path | None = None, hints: Path | None = None,
                 tabs: Path | None = None, unsaved: Path | None = None, archive=None, shares: Path | None = None, read_settings: Optional[Callable] = None,
                 history_page: object = ..., history_minutes: object = ..., history_before_build: object = ...,
                 history_keep_failed: object = ..., result_limit: int | None = 8, result_warn: float = 20,
                 outside_files: int | None = None, outside_bytes: int | None = None, outside_seconds: float | None = None):
        self.root = Path(root).resolve()
        self.reader_file = None
        self.pick_main = pick_main or (lambda root: (None, "not asked"))
        self.discover = discover or (lambda root, main: [])
        self.write_bytes = write_bytes or self._write_bytes
        self.which = which
        self.read_settings = read_settings or (lambda: None)       # asked before each request: what other programs may have changed in the settings
        self.display = display or str
        self.filters = filters or self._no_filters
        self.places = places or (lambda: [])
        self.linked = linked or (lambda path: [])      # the single files outside the project that this document may read
        self.render_text = render_text
        self.metadata_order = metadata_order or list
        self.title_options = title_options
        self.heading_ids = heading_ids
        self.max_files, self.max_file_bytes = max_files, max_file_bytes      # None: no limit
        self.max_picture_bytes, self.picture_seconds = max_picture_bytes, picture_seconds
        self.build_command = build_command      # (source, engine) -> the command line of a build that prints its record
        self.document_of = document_of or (lambda path: None)      # a part of a longer document -> that document's file, else None
        self.pdf_of = pdf_of or (lambda path: (path.with_suffix(".pdf"), [path]))        # a document or a part -> its PDF, and the files that hold its text
        self.job = None                         # the running build, or the last one
        self.closed = False
        self.views: set | None = set()          # the Pandoc processes of the live view; None: the folder goes, and none starts any more
        self.lock = threading.Lock()
        self.pins = pins                        # the folder that remembers which main document was pinned; None: until the server ends
        self.session_pin: str | None = None
        self.hints = hints                      # the file that remembers which first-time explanations this person has read; None: until the server ends
        self.session_hints: list[str] = []
        self.tabs = tabs                        # the folder that remembers the files that were open in each project; None: until the server ends
        self.session_tabs: dict = {}
        self.unsaved = unsaved                  # the place of the texts that nobody has saved yet, when this folder is one of them (unsaved.py)
        self.archive = archive                  # the opened .mdz whose working folder this is (archive.py)
        self.archive_closed = False
        self.archive_links: str | None = None   # what the person wants done with its symbolic links
        self.outside_links_allowed: set[str] = set()   # resolved paths allowed for this .mdz opening only (never stored)
        self.outside_link_files: dict[str, tuple[Path, str]] = {}   # session tokens -> (resolved path, mime) for outside images/PDFs
        self.shares = shares                    # where a copy for sharing waits until the window has it (share.py)
        self.result_limit, self.result_warn = result_limit, result_warn     # how many stay (None: all); say so when this share of them is left, in per cent
        self.word_page = None
        self.results = {}
        self.outside = {}                       # the files from outside the project that Convert holds (outside.py)
        self.outside_seconds = outside_seconds
        self.outside_files, self.outside_bytes = outside_files, outside_bytes       # the most of them, pictures counted, and of their bytes (None: any)
        self.receipts = {}
        self.remakes = {}
        if shares is not None and not shares.resolve().is_relative_to(self.root):
            from . import share
            share._tidy(self)
        self.shared = None                      # the job that made the last one
        self.share_folders: list[Path] = []     # the folders this server made for them
        self.removed: dict[str, tuple] = {}    # what the person deleted here: its name and the kept file (removal.py)
        self.share_home = None                  # the folder that they lie in, and its lock
        self.opened_main: str | None = None     # the main document since the folder was opened
        self.opened_why = ""
        self.program_jobs = None                # background program download queue (programs.py)
        self.history_page = history_page        # default page size for GET /api/history (None: all)
        self.history_minutes = history_minutes  # default period (minutes) for pre-save versions (... reads user config)
        self.history_before_build = history_before_build  # pre-build versions (... reads user config)
        self.history_keep_failed = history_keep_failed    # failed builds kept in .hst (... reads user config)
        self.history_cache = None               # in-memory history metadata/change cache (history.py)
        self.history_failures: dict[str, dict[str, str]] = {}  # last copy failure per project file (keeps.failed)
        self.history_in_git: set[str] = set()   # the files whose versions went to the git branch the last time
        self.history_last_mono: dict[str, float] = {}          # monotonic timestamp of last version kept per file

    # ---- dispatch ---------------------------------------------------------------------------------------------------------------

    def handle(self, method: str, target: str, body: object = None, *, range_header: str | None = None) -> tuple[int, dict | FilePart]:
        try:
            parts = urlsplit(target)
        except ValueError:
            return 400, {"error": "Use a valid request path.", "code": "request-target", "api": API_VERSION}
        query = {key: values[-1] for key, values in parse_qs(parts.query, keep_blank_values=True).items()}
        route = (method.upper(), parts.path.rstrip("/") or "/")
        self.read_settings()
        try:
            if self.reader_file is not None and not self.reader_route(route, query):
                raise ApiError(403, "reader", "Only the opened PDF is available in this window.")
            if self.archive is not None and route not in PROGRAM_ROUTES:
                from .archive import check
                check(self, route)
            job = JOB_ROUTE.fullmatch(route[1])
            handler = JOB_METHODS.get(route[0]) if job else ROUTES.get(route)
            if job:
                query["id"] = job[1]
                if handler is None:
                    raise ApiError(405, "method", f"/api/job/ID answers {', '.join(sorted(JOB_METHODS))}, not {route[0]}")
            excerpt = EXCERPT_ROUTES.get(route)
            history_action = HISTORY_ROUTES.get(route)
            if handler is None and excerpt is None and history_action is None:
                known = {m for (m, p) in ROUTES.keys() | EXCERPT_ROUTES.keys() | HISTORY_ROUTES.keys() if p == route[1]}
                if known:
                    raise ApiError(405, "method", f"{route[1]} answers {', '.join(sorted(known))}, not {route[0]}")
                raise ApiError(404, "no_route", f"no such endpoint: {route[0]} {route[1]}")
            as_it_is = route in TAKES_BYTES
            if isinstance(body, (bytes, bytearray)) and not as_it_is:
                body = parse_body(bytes(body))
            if body is not None and not as_it_is and not isinstance(body, dict):
                raise ApiError(400, "body", "the body must be a JSON object")
            if excerpt is not None:
                from pdfmd_excerpts.api import dispatch
                status, answer = dispatch(self, excerpt, query, body or {}, range_header)
                if not isinstance(answer, dict):
                    return status, answer
            elif history_action is not None:
                from . import history
                status, answer = getattr(history, history_action)(self, query, body or {})
                if not isinstance(answer, dict):
                    return status, answer
            else:
                status, answer = handler(self, query, body or {})
                if not isinstance(answer, dict):
                    return status, answer
        except UsageError as error:                                # what the text or its settings ask for is not to be had here, such as a kit: a run would end with this message
            return 422, {"error": str(error), "code": "settings", "api": API_VERSION}
        except (ApiError, OSError) as error:
            if isinstance(error, OSError):
                error = filesystem_error(error)
            status, answer = error.status, {"error": error.message, "code": error.code, **error.extra}
        return status, {**answer, "api": API_VERSION}

    # ---- paths ------------------------------------------------------------------------------------------------------------------

    @staticmethod
    def reader_route(route, query):
        # No listing, project exports, copying into the folder or fetching a sibling.
        if route == ("POST", "/api/outside"):
            return (query.keys() == {"tray", "name"} and query["tray"] == "1"
                    and Path(query["name"]).suffix.lower() == ".pdf")
        if route in {("DELETE", "/api/outside"), ("GET", "/api/result")}:
            return query.keys() == {"id"}
        return route in {("GET", "/api/pdf"), ("PUT", "/api/pdf"), ("POST", "/api/pdf-trays")}

    def resolve(self, name: object) -> tuple[Path, str]:
        """A path below the project folder: resolved on both sides (a symlink out of the folder, `..` and an absolute name are refused)."""
        if not isinstance(name, str) or not name or "\0" in name:
            raise ApiError(400, "path", "a `path` (a file of the project) is needed")
        if self.reader_file is not None:
            if name != self.reader_file or (self.root / name).resolve() != self.root / name:
                raise ApiError(403, "reader", "Only the opened PDF is available in this window.")
        return project_path(self.root, name)

    def tree(self) -> tuple[list[dict], bool]:
        """The project's files, folder by folder in the order of their names, and whether the limit left some out. The folders are read level
        by level, so the files near the top are listed whatever lies below them; folders count too, or a home folder would be walked whole."""
        found, seen, cut = [], 0, False
        folders = deque([(self.root, "")])
        while folders and not cut:
            folder, prefix = folders.popleft()
            try:
                entries = sorted(os.scandir(folder), key=lambda e: e.name.casefold())
            except OSError:
                continue
            for entry in entries:
                if entry.name.startswith(".") or entry.name.casefold() in PROJECT_PRIVATE_DIRS:
                    continue
                if self.max_files is not None and seen >= self.max_files:
                    cut = True
                    break
                seen += 1
                if entry.is_dir(follow_symlinks=False):
                    folders.append((Path(entry.path), prefix + entry.name + "/"))
                elif entry.is_file():
                    found.append({"name": prefix + entry.name, "kind": kind_of(entry.name)})
        found.sort(key=lambda item: [(part.casefold(), part) for part in item["name"].split("/")])
        return found, cut

    def check_size(self, path: Path, name: str) -> None:
        size = path.stat().st_size
        if self.max_file_bytes is not None and size > self.max_file_bytes:
            raise ApiError(413, "file_too_large", f"{name} is {size} bytes, over the limit of {self.max_file_bytes} (the setting serve-max-file-mb)")

    # ---- endpoints --------------------------------------------------------------------------------------------------------------

    def _project_name(self, path: Path | None) -> str | None:
        if path is None:
            return None
        try:
            resolved, name = self.resolve(str(path))
            return name if resolved.is_file() else None
        except (ApiError, OSError, RuntimeError, ValueError):
            return None

    def _there(self, name: object) -> bool:
        """A project name that still stands for a file of the project."""
        return isinstance(name, str) and self._project_name(self.root / name) == name

    def _main(self, newest: bool = False, ranked: tuple | None = None) -> tuple[str | None, str, list[str]]:
        """The main document: the pinned one, else the one the folder was opened with, else what pdfmd's rule takes (`ranked`, asked when it is
        needed). The rule takes the newest of equals, so without this every save could make another file the main document. `newest`: the
        rule alone, as a bare `pdfmd` has it."""
        pinned = self._pinned()
        if self._there(pinned):
            return pinned, "pinned as the main document of this folder", []
        if not newest and self._there(self.opened_main):
            return self.opened_main, self.opened_why, []
        main, why, names = ranked or self._ranked()
        self.opened_main, self.opened_why = main, why
        return main, why, names

    def _ranked(self) -> tuple[str | None, str, list[str]]:
        if self.archive is not None:                            # the archive says which file is its first: pdfmd's rule is for folders
            first, why, names = self.archive.first()
            return self._project_name(self.root / first) if first else None, why, names
        main, why, *tie = self.pick_main(self.root)
        return self._project_name(main), why, list(dict.fromkeys(n for path in (tie[0] if tie else []) if (n := self._project_name(path)) is not None))

    # The pin and the open files are kept outside the folder, in a file for each folder: two servers of different folders never write the same one.
    def _folder_file(self, where: Path | None) -> Path | None:
        return where / (hashlib.sha256(str(self.root).encode("utf-8", "surrogatepass")).hexdigest()[:16] + ".json") if where else None

    def _pin_file(self) -> Path | None:
        return self._folder_file(self.pins)

    def read_tabs(self, query: dict, body: dict) -> tuple[int, dict]:
        """`GET /api/tabs`: the files that were open in this folder's window, in their order, and the one in front; a file that is gone is left out."""
        file, kept = self._folder_file(self.tabs), self.session_tabs
        if file is not None:
            try:
                kept = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                kept = {}
        if not isinstance(kept, dict) or kept.get("folder") != str(self.root) or not isinstance(kept.get("open"), list):
            kept = {"open": []}
        names = list(dict.fromkeys(name for name in kept["open"] if self._there(name)))
        return 200, {"open": names, "front": kept.get("front") if kept.get("front") in names else None}

    def keep_tabs(self, query: dict, body: dict) -> tuple[int, dict]:
        """`PUT /api/tabs {open, front}`: the files that are open now, for the next time."""
        names, front = body.get("open"), body.get("front")
        if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names) or not (front is None or front in names):
            raise ApiError(400, "tabs", "`open` is a list of the project's files, `front` one of them or null")
        with self.lock:
            self.session_tabs = {"folder": str(self.root), "open": names, "front": front}
            file = self._folder_file(self.tabs)
            if file is not None:
                file.parent.mkdir(parents=True, exist_ok=True)
                self.write_bytes(file, json.dumps(self.session_tabs, ensure_ascii=False).encode("utf-8", "surrogatepass"))
        return 200, {"open": names, "front": front}

    def _pinned(self) -> str | None:
        if self.archive is not None:
            return self.archive.chosen
        file = self._pin_file()
        if file is None:
            return self.session_pin
        try:
            kept = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return kept.get("main") if isinstance(kept, dict) and kept.get("folder") == str(self.root) and isinstance(kept.get("main"), str) else None

    def _pin(self, name: str | None) -> None:
        if self.archive is not None:
            self.archive.choose(name)
            return
        file, self.session_pin = self._pin_file(), name
        if file is None:
            return
        if name is None:
            file.unlink(missing_ok=True)
            return
        file.parent.mkdir(parents=True, exist_ok=True)
        self.write_bytes(file, json.dumps({"folder": str(self.root), "main": name}, ensure_ascii=False).encode("utf-8", "surrogatepass"))

    def project(self, query: dict, body: dict) -> tuple[int, dict]:
        """`GET /api/project[?main=newest]`. `mainPinned`: the main document is pinned; `mainPinLost`: the pinned one, when it is not there any
        more; `mainByRule`: the one pdfmd's rule takes now."""
        ranked, pinned = self._ranked(), self._pinned()
        main, why, candidates = self._main(query.get("main") == "newest", ranked)
        tree, cut = self.tree()
        from .unsaved import NAME
        about = {}
        if self.archive is not None:
            from .archive import told
            about = {"mdz": told(self)}
        return 200, {"name": NAME if self.unsaved else self.archive.name if self.archive else self.root.name, **about, **({"unsaved": True} if self.unsaved else {}), "root": self.display(self.root), "main": main, "mainWhy": why,
                     "mainPinned": main is not None and main == pinned, "mainByRule": ranked[0], **({"mainPinLost": pinned} if pinned and not self._there(pinned) else {}),
                     "mainCandidates": candidates, "discovered": self.discover(self.root, self.root / main if main else None),
                     "tree": tree, **({"treeTruncated": self.max_files} if cut else {})}

    def drop_unsaved(self, query: dict, body: dict) -> tuple[int, dict]:
        """`DELETE /api/unsaved`: takes the folder of an unsaved text away, with what was remembered of it. Any other folder is refused."""
        from .unsaved import drop
        with self.lock:
            if self.job is not None:
                self.job.stop()
            if self.unsaved is not None:
                self.end_views()
            if self.unsaved is not None and Path.cwd().resolve() == self.root:
                os.chdir(self.unsaved)          # Windows removes no folder that is a program's working one
            try:
                drop(self.unsaved or self.root, self.root)
            except (ApiError, OSError):
                self.views = set()              # the folder is still here, and so is its live view
                raise
            for file in (self._pin_file(), self._folder_file(self.tabs)):
                if file is not None:
                    file.unlink(missing_ok=True)
        return 200, {"dropped": True}

    def mdz_state(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import archive
        return archive.state(self, query, body)

    def mdz_link(self, query: dict, body: dict) -> tuple[int, dict | FilePart]:
        from . import archive
        return archive.link(self, query, body)

    def mdz_link_open(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import archive
        return archive.open_link(self, query, body)

    def mdz_allow(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import archive
        return archive.allow(self, query, body)

    def mdz_save(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import archive
        return archive.save(self, query, body)

    def mdz_close(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import archive
        return archive.close(self, query, body)

    def choose_main(self, query: dict, body: dict) -> tuple[int, dict]:
        """`PUT /api/project {main}` pins a document of the project (`is_document`) as its main one; null takes the pin away, and pdfmd's rule chooses anew."""
        name = body.get("main")
        if "main" not in body or not (name is None or isinstance(name, str) and name):
            raise ApiError(400, "main", "`main` is a document of the project, or null")
        with self.lock:
            if name is not None:
                try:
                    path, name = self.resolve(name)
                    fits = path.is_file() and is_document(path) and is_utf8(path.read_bytes())
                except (ApiError, OSError):
                    fits = False
                if not fits:
                    raise ApiError(400, "main", "the main document must be a Markdown or Typst file of this project, or a LaTeX file with a \\documentclass, in UTF-8")
            self._pin(name)
            self.opened_main = name
            return self.project(query, body)

    def read_file(self, query: dict, body: dict) -> tuple[int, dict]:
        path, name = self.resolve(query.get("path"))
        if not path.is_file():
            raise ApiError(404, "no_file", f"{name} is not a file of this project")
        self.check_size(path, name)
        # the version a save sends back is the mtime from BEFORE the bytes were read: a file replaced while it is being read then has a
        # newer mtime than the answer, so the save is refused (409); taken after the read, it would name the new file and authorise
        # overwriting a text nobody saw
        version = path.stat().st_mtime_ns
        data = path.read_bytes()
        encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
        if is_utf8(data):
            text, ends = data.decode(encoding), line_ends(data)
        else:
            encoding = query.get("encoding")
            text = read_as(data, encoding, name)
            ends = line_ends(text.encode("utf-8", "replace"))
        return 200, {"path": name, "text": text.replace("\r\n", "\n"), "encoding": encoding, **ends,
                     "mtime": str(version), "hash": content_hash(data)}

    def raw(self, query: dict) -> tuple[FilePart, str]:
        """`GET /api/raw?path=NAME`: a picture or a PDF of the project, byte for byte, and its type. The answer is the open file, not JSON: the
        HTTP shell sends it in pieces and closes it. An error is an `ApiError` as everywhere."""
        from .stream import FilePart
        try:
            path, name = self.resolve(query.get("path"))
            mime = RAW_TYPES.get(path.suffix.lower())
            if mime is None:
                raise ApiError(415, "not_viewable", f"{name} is not a picture or a PDF")
            if not path.is_file():
                raise ApiError(404, "no_file", f"{name} is not a file of this project")
            file = path.open("rb")
            try:
                size = os.fstat(file.fileno()).st_size
            except BaseException:
                file.close()
                raise
            return FilePart(file, 0, size, size, False), mime
        except OSError as error:
            raise filesystem_error(error) from error

    def put_file(self, query: dict, body: dict) -> tuple[int, dict]:
        path, name = self.resolve(body.get("path"))
        text = body.get("text")
        if not isinstance(text, str):
            raise ApiError(400, "text", "`text` (the whole file) is needed")
        convert = body.get("convertLineEnding")
        if convert not in (None, "lf", "crlf"):
            raise ApiError(400, "text", "`convertLineEnding` (every line of the file gets this end) is lf or crlf")
        encoding = body.get("convertEncoding")
        if encoding not in (None, "utf-8", "utf-8-sig"):
            raise ApiError(400, "text", "`convertEncoding` is utf-8 or utf-8-sig (with a BOM)")
        with self.lock:
            if path.exists():
                if not path.is_file():
                    raise ApiError(400, "path", f"{name} is not a file")
                current = str(path.stat().st_mtime_ns)
                old = path.read_bytes()
                found = content_hash(old)
                # The content decides when the client sends the `hash` it read: a time can stay the same over two quick writes, and a
                # touch changes it without changing the text. A client that knows only `mtime` is judged by the time, as before.
                same = body["hash"] == found if "hash" in body else body.get("mtime") == current
                if not same:
                    raise ApiError(409, "conflict", f"{name} changed on disk since it was read (or no `hash` was sent): read it again",
                                   mtime=current, hash=found)
            else:
                raise ApiError(404, "no_file", f"{name} does not exist: create it with POST /api/file")
            if is_utf8(old):
                had = b"\xef\xbb\xbf" if old.startswith(b"\xef\xbb\xbf") else b""
                bom = had if encoding is None else b"\xef\xbb\xbf" if encoding == "utf-8-sig" else b""
                new = text.replace("\r\n", "\n").encode("utf-8")
                data = bom + (restore_line_endings(old[len(had):], new) if convert is None else new.replace(b"\n", b"\r\n") if convert == "crlf" else new)
            elif is_binary(old, "utf-16"):       # a wide text without a mark was read by a person's choice, which is not told here
                raise ApiError(415, "binary", f"{name} is not a text file: nothing was written")
            else:
                form = {"encoding": encoding or body.get("encoding"), "lineEnding": convert or body.get("lineEnding")}
                data = file_bytes(text, form)            # its bytes say nothing about the text that takes their place
            from . import history as serve_history
            keeps = serve_history.keep_before_save(self, path, name, old)
            with writing(name):
                self.write_bytes(path, data)
            return 200, {"path": name, "encoding": "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8", **line_ends(data),
                         "mtime": str(path.stat().st_mtime_ns), "hash": content_hash(data), "keeps": keeps}

    def create_file(self, query: dict, body: dict) -> tuple[int, dict]:
        path, name = self.resolve(body.get("path"))
        text = body.get("text", "")
        if not isinstance(text, str):
            raise ApiError(400, "text", "`text` must be a string")
        with self.lock:
            if path.exists():
                raise ApiError(409, "exists", f"{name} already exists (a new file never overwrites)")
            data = file_bytes(text, body)
            with writing(name):
                path.parent.mkdir(parents=True, exist_ok=True)
                self.write_bytes(path, data)
            return 201, {"path": name, "mtime": str(path.stat().st_mtime_ns), "hash": content_hash(data)}

    def update(self, query: dict, body: dict) -> tuple[int, dict]:
        """`GET /api/update`: the newer version that GitHub has a page for, and that page; nothing when there is none or no answer came. The page asks only
        while its setting is on. Nothing is fetched or installed."""
        from pdfmd_base import core
        from pdfmd_install.provenance import RELEASES, newer_release
        found = newer_release(core.config_options().get("version-check-cache-hours"))
        return 200, {"version": found, "page": RELEASES + found} if found else {}

    def remove_file(self, query: dict, body: dict) -> tuple[int, dict]:
        from .removal import remove
        return remove(self, body)

    def put_file_back(self, query: dict, body: dict) -> tuple[int, dict]:
        from .removal import put_back
        return put_back(self, body)

    # ---- builds -----------------------------------------------------------------------------------------------------------------

    def _name_of(self, path: object) -> str | None:
        try:
            return project_path(self.root, str(path))[1]
        except (ApiError, OSError, RuntimeError, ValueError):
            return None

    # What a window explains once to each person: the names of the explanations that were read. Which there are is the window's matter.
    def _hints(self) -> list[str]:
        if self.hints is None:
            return self.session_hints
        try:
            kept = json.loads(self.hints.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [name for name in kept if isinstance(name, str)] if isinstance(kept, list) else []

    def read_hints(self, query: dict, body: dict) -> tuple[int, dict]:
        """`GET /api/hints`: the first-time explanations this person has read."""
        return 200, {"seen": self._hints()}

    def see_hint(self, query: dict, body: dict) -> tuple[int, dict]:
        """`PUT /api/hints {seen}`: one more was read; null forgets them all, so that each is shown again."""
        name = body.get("seen")
        if "seen" not in body or not (name is None or isinstance(name, str) and HINT_NAME.fullmatch(name)):
            raise ApiError(400, "seen", "`seen` is the name of an explanation (letters, digits and hyphens), or null")
        with self.lock:
            seen = [] if name is None else list(dict.fromkeys([*self._hints(), name]))
            self.session_hints = seen
            if self.hints is not None:
                self.hints.parent.mkdir(parents=True, exist_ok=True)
                self.write_bytes(self.hints, json.dumps(seen).encode("utf-8"))
            return 200, {"seen": seen}

    def pdf_state(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import marks
        return marks.state(self, query, body)

    def pdf_save(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import marks
        return marks.save(self, query, body)

    def pdf_copy(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import marks
        return marks.copy(self, query, body)

    def attach(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import attach
        return attach.attach(self, query, body)

    def formats(self, query: dict, body: dict) -> tuple[int, dict]:
        """`GET /api/formats`: what Export As offers, in menu order. `pdfmd` holds the words each one is made with, `needs` the program it takes."""
        from .writers import catalogue
        return 200, {"formats": catalogue(self, export_formats())}

    def build_request(self, body: dict) -> tuple[Path, str, dict]:
        """The source, the engine and, for an export, its words and its output, all checked: what a request may ask of pdfmd is the name of an
        engine or of a format, never an option. An export writes no file that is there already unless `replace` says so, and never its source."""
        if not isinstance(body, dict) or body.keys() - {"file", "engine", "format", "output", "replace", "keep", "linked", "program"}:
            raise ApiError(400, "body", "a build takes `file` and an optional `engine`, or `format`, `output` and an optional `replace`")
        if "keep" in body and (body["keep"] is not False or "format" not in body or "output" in body or "replace" in body):
            raise ApiError(400, "body", "a preview takes a format and keep: false, without output or replace")
        source, name = self.resolve(body.get("file"))
        engine = body.get("engine", "")
        if not isinstance(engine, str) or not re.fullmatch(r"(?:[A-Za-z0-9][\w.+-]*)?", engine):      # a path would run a program of the folder
            raise ApiError(400, "body", "`engine` must be the name of an engine")
        if not source.is_file():
            raise ApiError(404, "no_file", f"{name} is not a file of this project")
        if "format" not in body:
            if body.keys() & {"output", "replace", "linked", "program"}:
                raise ApiError(400, "body", "`output`, `replace`, `linked` and `program` belong to an export: name its `format`")
            return source, engine, {}
        if engine:
            raise ApiError(400, "body", "a `format` names its engine itself (`pdf:typst`)")
        row = self.export_row(body, source)
        if "keep" in body:
            return source, "", {"preview": row}
        return source, "", {"words": tuple(row["pdfmd"]), "output": self.export_output(body, row, source)}

    def export_row(self, body: dict, source: Path) -> dict:
        """The format of an export, with the program and the choice for linked pictures that the request names."""
        row = next((row for row in export_formats() if row["id"] == body.get("format")), None)
        if row is None:
            raise ApiError(400, "format", "`format` must be an `id` of GET /api/formats")
        if not isinstance(body.get("linked", False), bool):
            raise ApiError(400, "body", "`linked` is true or false")
        if body.get("linked"):                  # the person pressed Include: pictures that an office file only links to
            row = {**row, "pdfmd": [*row["pdfmd"], "--include-linked"]}
        if not isinstance(body.get("replace", False), bool):
            raise ApiError(400, "body", "`replace` is true or false")
        if "program" in body:
            from .writers import choose
            row = choose(self, row, body["program"], source)
        return row

    def export_output(self, body: dict, row: dict, source: Path | None = None) -> Path:
        """Where an export goes, checked. `source`: the document, when it lies in the project."""
        output, shown = self.resolve(body.get("output"))
        if source is not None and (output == source or output.exists() and output.samefile(source)):
            raise ApiError(400, "output_is_source", f"{shown} is the document itself: choose another name")
        if output == self.root or output.is_dir():
            raise ApiError(400, "output", f"{shown} is a folder: name a file")
        pages = output.with_suffix("")          # a picture of several pages becomes a folder of that name
        there = shown if output.exists() else pages.relative_to(self.root).as_posix() + "/" if row["extension"] in PAGE_PICTURES and pages.is_dir() else None
        if there and not body.get("replace"):
            raise ApiError(409, "exists", f"{there} is there already", exists=there)
        return output

    def start_build(self, query: dict, body: dict) -> tuple[int, dict]:
        """`POST /api/build {file, engine?}` or `{file, format, output, replace?}`: starts pdfmd on a file of the project and answers at once with
        the job's id (202). One build at a time: a second one is refused (409) with the id of the one that runs."""
        if self.build_command is None:
            raise ApiError(501, "no_build", "this server cannot build")
        chapters = []
        if "chapters" in body:
            from .chapters import selected
            body = body.copy()
            chapters = selected(self, body, body.pop("chapters"))
        if "outside" in body:
            from . import outside, results
            source, row = outside.request(self, body)
            return self.start_job(lambda: results.begin(self, source, row, outside=True,
                                                        run=body.get("run", ""), chapters=chapters))
        source, engine, export = self.build_request(body)
        if chapters:
            export["words"] = ("--report", "--report-in-order", *export["words"])
        from . import history as serve_history
        from .jobs import Job

        def begin():
            if "preview" in export:
                from . import results
                return results.begin(self, source, export["preview"])
            keeps, built_version = serve_history.prepare_build(self, source)
            job = Job
            if export:
                from . import undo
                job = undo.export_job(self, export["output"], body.get("replace"))
            return job(
                [*self.build_command(source, engine, **export), *map(str, chapters)],
                self.root,
                self._name_of,
                keeps=keeps,
                on_end=lambda answer, elapsed: serve_history.record_failed_build(
                    self, source, answer, elapsed=elapsed, engine=engine, version_id=built_version, keeps=keeps,
                ),
            )

        status, answer = self.start_job(begin)
        return status, {**answer, "keeps": self.job.keeps}

    def start_job(self, begin: Callable) -> tuple[int, dict]:
        """`begin()` starts the job, unless one runs. A copy for sharing has a code of its own: a page goes on with a build that runs, never with a copy."""
        with self.lock:
            if self.closed:
                raise ApiError(503, "closing", "the server is ending")
            if self.job is not None and self.job.running:
                if self.job is self.shared:
                    raise ApiError(409, "share_running", "a copy for sharing is being made: wait for it or stop it", job=self.job.id)
                raise ApiError(409, "build_running", "a build is running: wait for it or stop it", job=self.job.id)
            self.job = begin()
            return 202, {"job": self.job.id}

    def word_start(self, query, body):
        from .word_page import reserve
        return reserve(self, body)

    def word_render(self, query, body):
        from .word_page import render
        return render(self, body.get("id"))

    def word_limit(self, query, body):
        from .word_cache import resize
        return resize(self, body.get("limit"))

    def word_clear(self, query, body):
        from .word_cache import resize
        return resize(self, 0)

    def word_cancel(self, query, body):
        from .word_page import cancel
        return cancel(self, query.get("id"))

    def pdf_trays(self, query, body):
        from . import trays
        return trays.arrange(self, body)

    def result_fetch(self, query, body):
        from . import results
        return results.fetch(self, query)

    def undo(self, query, body):
        from . import undo
        return undo.take_back(self, body)

    def paste_picture(self, query, body):
        from .pictures import paste
        with self.lock:
            return paste(self, query, body)

    def outside_take(self, query, body):
        from . import outside
        return outside.take(self, query, body)

    def outside_list(self, query, body):
        from . import outside
        return outside.listed(self, query, body)

    def outside_drop(self, query, body):
        from . import outside
        return outside.drop(self, query, body)

    def result_save(self, query, body):
        from . import results
        return results.save(self, body)

    def result_keep(self, query, body):
        from . import results
        return results.keep(self, body)

    def result_delete(self, query, body):
        from . import results
        return results.discard(self, query)

    def share_plan(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import share
        return share.plan(self, query, body)

    def share_start(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import share
        return share.start(self, query, body)

    def share_fetch(self, query: dict, body: dict) -> tuple[int, FilePart]:
        from . import share
        return share.fetch(self, query, body)

    def web_picture(self, query: dict, body: dict) -> tuple[int, FilePart]:
        from . import web_picture
        return web_picture.answer(self, body)

    def find_job(self, ident: str):
        job = self.job
        if job is None or job.id != ident:
            raise ApiError(404, "no_job", "no such build (only the last one is kept)")
        return job

    def job_state(self, query: dict, body: dict) -> tuple[int, dict]:
        return 200, self.find_job(query["id"]).state()

    def stop_job(self, query: dict, body: dict) -> tuple[int, dict]:
        job = self.find_job(query["id"])
        job.stop()
        return 200, {"job": job.id}

    def _view_started(self, process) -> None:
        views = self.views
        if views is not None:
            for ended in [one for one in views if one.poll() is not None]:
                views.discard(ended)
            views.add(process)
        if self.views is None:                      # the folder went in the meantime
            process.kill()

    def end_views(self) -> None:
        """Before the project's folder is taken away: the live view's Pandoc works in it, and Windows removes no folder that is a program's working one."""
        from pdfmd_base.process import end_process_tree

        from .jobs import STOP_GRACE_SECONDS
        views, self.views = self.views or (), None
        for process in list(views):
            if process.poll() is None:
                end_process_tree(process)           # with what it started: `pandoc` can be a small program that starts the real one
                try:
                    process.wait(STOP_GRACE_SECONDS)
                except subprocess.TimeoutExpired:
                    pass

    def programs_list(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.list_programs(self, query, body)

    def programs_found(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.found_programs(self, query, body)

    def programs_queue(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.queue_programs(self, query, body)

    def programs_start(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.start_programs(self, query, body)

    def programs_stop(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.stop_program(self, query, body)

    def programs_place(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.place_program(self, query, body)

    def programs_folder(self, query: dict, body: dict) -> tuple[int, dict]:
        from . import programs
        return programs.set_folder(self, query, body)

    def close(self) -> None:
        """The server ends: a build that still runs ends with it, and none starts any more."""
        program_jobs = None
        with self.lock:
            self.closed = True
            if self.word_page is not None:
                self.word_page.stop.set()
            if self.job is not None:
                self.job.stop()
            program_jobs = self.program_jobs
            self.results.clear()
            self.outside.clear()
            self.outside_links_allowed.clear()
            self.outside_link_files.clear()
            self.receipts.clear()
            self.remakes.clear()
            self.removed.clear()
            if self.share_home is not None:
                from .share import end
                end(self)
            if self.archive is not None:
                from .archive import server_ends
                server_ends(self)
        if program_jobs is not None:
            program_jobs.close()

    def document(self, query: dict, body: dict) -> tuple[int, dict]:
        """The document that a file is a part of (a file of `parts/`): what "build the whole document" means while it is open. None for a
        file that is no part, and for a part whose document lies outside the project."""
        path, name = self.resolve(query.get("path"))
        if not path.is_file():
            raise ApiError(404, "no_file", f"{name} is not a file of this project")
        with self.lock:
            document = self.document_of(path) if kind_of(name) == "markdown" else None
        return 200, {"path": name, "document": None if document is None else self._name_of(document)}

    def built(self, query: dict, body: dict) -> tuple[int, dict]:
        """`GET /api/built?path=NAME`: the PDF that a build of this file writes, whoever built it: `pdf` (null: there is none), `made` (when, in
        nanoseconds) and `older`: the text, or one of its parts, was saved after it."""
        path, name = self.resolve(query.get("path"))
        shown, pdf, texts = None, None, []
        if path.is_file() and is_document(path):
            with self.lock:
                pdf, texts = self.pdf_of(path) if kind_of(name) == "markdown" else (path.with_suffix(".pdf"), [path])
            shown = self._name_of(pdf) if pdf.is_file() else None
        if shown is None:
            return 200, {"path": name, "pdf": None, "made": None, "older": False}

        def saved(file: Path) -> int:
            try:
                return file.stat().st_mtime_ns
            except OSError:
                return 0

        made = saved(pdf)
        return 200, {"path": name, "pdf": shown, "made": str(made), "older": any(saved(text) > made for text in texts)}

    def outline(self, query: dict, body: dict) -> tuple[int, dict]:
        path, name = self.resolve(query.get("path"))
        if kind_of(name) != "markdown":
            return 200, {"path": name, "items": []}
        if not path.is_file():
            raise ApiError(404, "no_file", f"{name} is not a file of this project")
        self.check_size(path, name)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise ApiError(415, "not_text", f"{name} is not UTF-8 text") from None
        return 200, {"path": name, "items": headings(text.replace("\r\n", "\n"))}

    def render(self, query: dict, body: dict) -> tuple[int, dict]:
        """The live view: pandoc (CommonMark with source positions) on the text as it is now, in the folder of the file, with the
        metadata files that pdfmd finds there and the filters pdfmd runs on its own syntax (`filters`: the list a build writes, so CSV tables,
        calc, callouts and the rest show as they do in a build). What the CommonMark reader cannot read stays as typed: citations (`[@key]`:
        pandoc's `commonmark_x` has `sourcepos` but no `citations`, the markdown reader has the other way round) and the markdown reader's
        table captions (`: caption`), until the core renders them by another route (entry 3do)."""
        text = body.get("text")
        if not isinstance(text, str):
            raise ApiError(400, "text", "`text` (what to render) is needed")
        pandoc = self.which("pandoc")
        if not pandoc:
            raise ApiError(503, "no_pandoc", "the live view needs Pandoc, and it is not installed (pdfmd --check-dependencies)")
        if body.get("outside"):
            return self._render_outside(pandoc, text)
        folder, source, path = self.root, "", None
        if body.get("path"):
            path, source = self.resolve(body.get("path"))
            folder = path.parent if path.parent.is_dir() else self.root
        command = [pandoc, "-f", LIVE_READER, "-t", "html", "--mathml", "--wrap=none"]
        main = self._main()[0] if path is None else None
        metadata = []
        for item in self.discover(self.root, path or (self.root / main if main else None)):
            if item["role"] == "metadata" and not item.get("outside"):
                metadata.append(self.root / item["file"])
        for item in self.metadata_order(metadata):
            command += ["--metadata-file", str(item)]
        # what a build finds: a file named in the text (a CSV, a picture) is looked for beside the document and in the project's folder
        command += ["--resource-path", os.pathsep.join(dict.fromkeys([".", str(folder), str(self.root)]))]
        started = time.monotonic()
        try:
            with self.document_file(path, folder, text) as document, contextlib.ExitStack() as stack:
                # the filters pdfmd runs on a document's own syntax come from pdfmd, the same list as a build's (not a copy of it here);
                # what pdfmd has to say about them (a filter it did not run, and why) is a warning of this render, not a line on the server's console
                said = io.StringIO()
                warned = False

                def citation_path(candidate):
                    nonlocal warned
                    try:
                        return self.resolve(str(candidate))[0]
                    except ApiError as error:
                        if error.code != "outside":
                            raise
                        if not warned:
                            emit("warning", "live-citation-outside",
                                 "WARN  live view: a citation file is outside the project folder and was skipped", file=said)
                            warned = True
                        return None

                stack.callback(LIVE_CITATION_PATH.reset, LIVE_CITATION_PATH.set(citation_path))
                places = [*self.places(), *(self.linked(path) if path else ())]
                stack.callback(LIVE_PROJECT.reset, LIVE_PROJECT.set((self.root, folder, places)))
                with contextlib.redirect_stderr(said):
                    arguments = stack.enter_context(self.filters(document, metadata))
                    rendered_text, remap = self.render_text(document, metadata, text) if self.render_text else (text, None)
                    if self.title_options:
                        command += self.title_options(document, metadata, rendered_text)
                    if self.heading_ids:
                        rendered_text, heading_args = self.heading_ids(rendered_text, LIVE_READER)
                        command += heading_args
                warning_text = said.getvalue()
                if not body.get("path") or document != path:
                    original = path.name if body.get("path") else "document.md"
                    warning_text = warning_text.replace(str(document), original).replace(document.name, original)
                notes = [HIDDEN_COPY.sub("", line) for line in warning_text.splitlines() if line.strip()]
                command += [str(item) for item in (arguments or [])]
                scratch = stack.enter_context(tempfile.TemporaryDirectory(prefix="pdfmd-live-template-"))
                template = Path(scratch) / "live.html"
                template.write_text(LIVE_TEMPLATE, encoding="utf-8")
                # Pandoc 3.1.3 checks the standalone page title even for a fragment
                # template. This writer variable leaves the optional title block alone.
                command += ["--template", str(template), "--variable", "pagetitle=Studio preview"]
                # the filters open only what is inside the project (and pdfmd's own places): a name in the text is not a way out of it
                extra, environment = stack.enter_context(contained(self.root, command, places))
                done = pandoc_run(command + extra, input=rendered_text.encode("utf-8"), capture_output=True, cwd=str(folder),
                                      timeout=RENDER_TIMEOUT, env=environment, started=self._view_started)
        except subprocess.TimeoutExpired:
            raise ApiError(504, "timeout", f"pandoc did not answer in {RENDER_TIMEOUT} s") from None
        except OSError as error:
            raise ApiError(503, "no_pandoc", f"pandoc could not be started: {error}") from None
        seconds = round(time.monotonic() - started, 3)
        errors = done.stderr.decode("utf-8", "replace").strip()
        if done.returncode != 0:
            raise ApiError(422, "render_failed", errors.splitlines()[0] if errors else f"pandoc exited with {done.returncode}",
                           log=errors, seconds=seconds)
        html = place_items(strip_wrappers(done.stdout.decode("utf-8", "replace")))
        missing: list[str] = []
        html = self.preview_images(html, folder, self._pictures(path, missing) if self.archive is not None else None)
        notes += [f"NOTE  live view: {why}" for why in dict.fromkeys(missing)]
        html = POSITION.sub(lambda m: f'data-pos="{source}@{remap(one_position(m[1])) if remap else one_position(m[1])}"', html)
        # pandoc 3.13 prefers --math-method, older ones do not know it; pandoc 3.1.3 gives a list item two positions and warns about its own second one
        warnings = notes + [line for line in errors.splitlines() if not any(noise in line for noise in PANDOC_NOISE)]
        return 200, {"html": html, "seconds": seconds, "engine": "pandoc", "warnings": warnings}

    def _render_outside(self, pandoc: str, text: str) -> tuple[int, dict]:
        """Live view for a read-only Markdown file opened from outside an `.mdz`: no project metadata, no filters, no local pictures."""
        started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix="pdfmd-live-outside-") as scratch:
                scratch_dir = Path(scratch)
                template = scratch_dir / "live.html"
                template.write_text(LIVE_TEMPLATE, encoding="utf-8")
                import pdfmd_lua

                command = [pandoc, "-f", LIVE_READER, "-t", "html", "--mathml", "--wrap=none",
                           "--template", str(template), "--variable", "pagetitle=Studio preview"]
                with contained(scratch_dir, command, [*self.places(), Path(pdfmd_lua.__file__).resolve().parent]) as (extra, environment):
                    done = pandoc_run(command + extra, input=text.encode("utf-8"), capture_output=True, cwd=str(scratch_dir),
                                      timeout=RENDER_TIMEOUT, env=environment, started=self._view_started)
        except subprocess.TimeoutExpired:
            raise ApiError(504, "timeout", f"pandoc did not answer in {RENDER_TIMEOUT} s") from None
        except OSError as error:
            raise ApiError(503, "no_pandoc", f"pandoc could not be started: {error}") from None
        seconds = round(time.monotonic() - started, 3)
        errors = done.stderr.decode("utf-8", "replace").strip()
        if done.returncode != 0:
            raise ApiError(422, "render_failed", errors.splitlines()[0] if errors else f"pandoc exited with {done.returncode}",
                           log=errors, seconds=seconds)
        html = place_items(strip_wrappers(done.stdout.decode("utf-8", "replace")))
        html = self.preview_images(html, self.root, lambda src: None if (src.startswith("//") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", src)) else "/api/raw?missing")
        html = POSITION.sub(lambda m: f'data-pos="@{one_position(m[1])}"', html)
        warnings = [line for line in errors.splitlines() if not any(noise in line for noise in PANDOC_NOISE)]
        return 200, {"html": html, "seconds": seconds, "engine": "pandoc", "warnings": warnings}

    def _pictures(self, path: Path | None, missing: list[str]) -> Callable:
        """Which picture of the opened archive an address names. One that is not there gets an address without a file: the page must not show another."""
        from .archive import named
        find = named(self, path)

        def address(src: str) -> str | None:
            found, why, near = find(src)
            if found.kind == "url" or src.startswith("//"):
                return None
            if near:
                missing.append(why)
            return "/api/raw?" + (urlencode({"path": found.entry}) if found.entry else "missing")
        return address

    def preview_images(self, markup: str, folder: Path, pictures: Optional[Callable] = None) -> str:
        """Point local image sources at the contained project-file endpoint, preserving other markup. ``pictures(src)``: the new address, or None to leave it."""
        attributes = re.compile(r"(\s+)([^\s=/>]+)(\s*=\s*)(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.S)

        def image(tag: str) -> str:
            def attribute(match: re.Match) -> str:
                if match.group(2).lower() != "src":
                    return match.group(0)
                original = next(value for value in match.groups()[3:] if value is not None)
                if pictures is not None:
                    to = pictures(html_lib.unescape(original))
                    return match.group(0) if to is None else "".join(match.group(i) for i in (1, 2, 3)) + f'"{html_lib.escape(to, quote=True)}"'
                try:
                    url = urlsplit(html_lib.unescape(original))
                    if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                        return match.group(0)
                    target = (folder / unquote(url.path)).resolve()
                    name = target.relative_to(self.root).as_posix()
                    self.resolve(name)  # also excludes the repository's private .git directory
                    if not target.is_file() and folder != self.root:
                        try:
                            root_target = (self.root / unquote(url.path)).resolve()
                            root_name = root_target.relative_to(self.root).as_posix()
                            self.resolve(root_name)
                            if root_target.is_file():
                                target, name = root_target, root_name
                        except (ValueError, OSError, ApiError):
                            pass
                    if target.suffix.lower() not in RAW_TYPES:
                        return match.group(0)
                except (ValueError, OSError, ApiError):
                    return match.group(0)
                query = (url.query + "&" if url.query else "") + urlencode({"path": name})
                rewritten = "/api/raw?" + query + ("#" + url.fragment if url.fragment else "")
                return "".join(match.group(i) for i in (1, 2, 3)) + '"' + html_lib.escape(rewritten, quote=True) + '"'

            return attributes.sub(attribute, tag)

        offsets = [0]
        for line in markup.split("\n"):
            offsets.append(offsets[-1] + len(line) + 1)

        class Images(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=False)
                self.edits = []

            def handle_starttag(self, tag, attrs):
                if tag == "img":
                    raw = self.get_starttag_text()
                    line, column = self.getpos()
                    start = offsets[line - 1] + column
                    self.edits.append((start, start + len(raw), image(raw)))

            def handle_startendtag(self, tag, attrs):
                self.handle_starttag(tag, attrs)

        parser = Images()
        parser.feed(markup)
        parser.close()
        pieces, previous = [], 0
        for start, end, replacement in parser.edits:
            pieces.extend((markup[previous:start], replacement))
            previous = end
        return "".join([*pieces, markup[previous:]])

    # ---- helpers ----------------------------------------------------------------------------------------------------------------

    @staticmethod
    @contextlib.contextmanager
    def _no_filters(source: Path, metadata: list):
        yield []

    @contextlib.contextmanager
    def document_file(self, path: Optional[Path], folder: Path, text: str):
        """A file that holds ``text``, for what reads a document's own file to find out what it needs (pdfmd's filters and its settings
        read the document and the folders above it). The file itself when it already says this; otherwise a hidden copy beside it, gone
        when the render is done: the folder's own settings only apply to a file that sits in the folder."""
        if path is not None and path.is_file():
            try:
                if path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n") == text.replace("\r\n", "\n"):
                    yield path
                    return
            except (OSError, UnicodeDecodeError):
                pass
        copy = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, prefix=".pdfmd-live-",
                                             suffix=f"-{path.name if path is not None else 'document.md'}", delete=False) as handle:
                identity = os.fstat(handle.fileno())
                copy = Path(handle.name)
                handle.write(text)
        except OSError:
            if copy is not None:
                _remove_preview_copy(copy, identity)
            with tempfile.TemporaryDirectory(prefix="pdfmd-live-") as scratch:      # a folder that cannot be written to: its settings are lost
                copy = Path(scratch) / (path.name if path is not None else "document.md")
                copy.write_text(text, encoding="utf-8")
                yield copy
            return
        try:
            yield copy
        finally:
            _remove_preview_copy(copy, identity)

    @staticmethod
    def _write_bytes(path: Path, data: bytes) -> None:
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            with open(temporary, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            replace_file(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()


ROUTES: dict = {
    ("GET", "/api/project"): Core.project,
    ("PUT", "/api/project"): Core.choose_main,
    ("GET", "/api/file"): Core.read_file,
    ("PUT", "/api/file"): Core.put_file,
    ("POST", "/api/file"): Core.create_file,
    ("DELETE", "/api/file"): Core.remove_file,
    ("POST", "/api/file/back"): Core.put_file_back,
    ("GET", "/api/document"): Core.document,
    ("GET", "/api/built"): Core.built,
    ("GET", "/api/outline"): Core.outline,
    ("GET", "/api/formats"): Core.formats,
    ("GET", "/api/pdf"): Core.pdf_state,
    ("PUT", "/api/pdf"): Core.pdf_save,
    ("POST", "/api/pdf"): Core.pdf_copy,
    ("POST", "/api/attach"): Core.attach,
    ("GET", "/api/tabs"): Core.read_tabs,
    ("PUT", "/api/tabs"): Core.keep_tabs,
    ("DELETE", "/api/unsaved"): Core.drop_unsaved,
    ("GET", "/api/mdz"): Core.mdz_state,
    ("PUT", "/api/mdz"): Core.mdz_allow,
    ("POST", "/api/mdz"): Core.mdz_save,
    ("DELETE", "/api/mdz"): Core.mdz_close,
    ("GET", "/api/link"): Core.mdz_link,
    ("POST", "/api/link"): Core.mdz_link_open,
    ("GET", "/api/share"): Core.share_fetch,
    ("POST", "/api/share"): Core.share_start,
    ("POST", "/api/share/plan"): Core.share_plan,
    ("POST", "/api/picture"): Core.web_picture,
    ("GET", "/api/hints"): Core.read_hints,
    ("GET", "/api/update"): Core.update,
    ("PUT", "/api/hints"): Core.see_hint,
    ("POST", "/api/render"): Core.render,
    ("POST", "/api/build"): Core.start_build,
    ("GET", "/api/outside"): Core.outside_list,
    ("POST", "/api/paste-picture"): Core.paste_picture,
    ("POST", "/api/outside"): Core.outside_take,
    ("DELETE", "/api/outside"): Core.outside_drop,
    ("POST", "/api/word-page"): Core.word_start,
    ("PUT", "/api/word-page"): Core.word_render,
    ("PUT", "/api/word-cache"): Core.word_limit,
    ("DELETE", "/api/word-cache"): Core.word_clear,
    ("DELETE", "/api/word-page"): Core.word_cancel,
    ("POST", "/api/pdf-trays"): Core.pdf_trays,
    ("GET", "/api/result"): Core.result_fetch,
    ("POST", "/api/result"): Core.result_save,
    ("PUT", "/api/result"): Core.result_keep,
    ("POST", "/api/undo"): Core.undo,
    ("DELETE", "/api/result"): Core.result_delete,
    ("GET", "/api/programs"): Core.programs_list,
    ("GET", "/api/programs/found"): Core.programs_found,
    ("GET", "/api/programs/queue"): Core.programs_queue,
    ("POST", "/api/programs"): Core.programs_start,
    ("DELETE", "/api/programs"): Core.programs_stop,
    ("PUT", "/api/programs/place"): Core.programs_place,
    ("PUT", "/api/programs/folder"): Core.programs_folder,
}
PROGRAM_ROUTES = frozenset({
    ("GET", "/api/programs"),
    ("GET", "/api/programs/found"),
    ("GET", "/api/programs/queue"),
    ("POST", "/api/programs"),
    ("DELETE", "/api/programs"),
    ("PUT", "/api/programs/place"),
    ("PUT", "/api/programs/folder"),
})
HINT_NAME = re.compile(r"[a-z0-9-]{1,64}")
TAKES_BYTES = frozenset({("POST", "/api/outside"), ("POST", "/api/paste-picture")})      # the body is a file, not JSON
JOB_ROUTE = re.compile(r"/api/job/([0-9a-f]+)")      # `/events` below it is a stream, which only the HTTP shell can answer
JOB_METHODS = {"GET": Core.job_state, "DELETE": Core.stop_job}

EXCERPT_ROUTES = {
    ("GET", "/api/excerpts"): "list",
    ("POST", "/api/excerpts"): "create",
    ("PUT", "/api/excerpts"): "edit",
    ("DELETE", "/api/excerpts"): "remove",
    ("POST", "/api/excerpts/sources"): "add_source",
    ("GET", "/api/excerpts/check"): "check",
    ("GET", "/api/source"): "source",
}

HISTORY_ROUTES = {
    ("GET", "/api/history"): "list_versions",
    ("POST", "/api/history"): "keep_now",
    ("PUT", "/api/history/name"): "name_version",
    ("POST", "/api/history/git"): "use_git",
    ("GET", "/api/history/text"): "version_text",
}


def parse_body(raw: bytes) -> object:
    """The JSON body of a request: None for no body, ApiError for text that is not JSON."""
    if not raw.strip():
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ApiError(400, "json", "the body is not JSON") from None
