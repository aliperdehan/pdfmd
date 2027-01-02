"""A cancellable LibreOffice preview, independent of builds and saved results."""

import base64
from dataclasses import dataclass, field
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import threading
import time

from pdfmd_base.process import end_process_tree
from pdfmd_routing import linked
from pdfmd_routing.office import PANDOC_OFFICE_EXTENSIONS
from .core import ApiError


@dataclass
class Page:
    path: Path
    program: str
    ident: str = field(default_factory=lambda: secrets.token_hex(16))
    stop: threading.Event = field(default_factory=threading.Event)
    running: bool = False


def reserve(studio, body):
    from pdfmd_engines.tools import resolve_soffice

    path, _ = studio.resolve(body.get("file"))
    if path.suffix.lower() not in PANDOC_OFFICE_EXTENSIONS or not path.is_file():
        raise ApiError(400, "word", "Choose a Word file.")
    program = resolve_soffice()
    if not program:
        raise ApiError(501, "office", "Showing the page needs LibreOffice.")
    with studio.lock:
        if studio.closed:
            raise ApiError(409, "closed", "This window has closed.")
        if studio.word_page:
            studio.word_page.stop.set()
        studio.word_page = Page(path, program)
        return 200, {"id": studio.word_page.ident}


def cancel(studio, ident):
    with studio.lock:
        if studio.word_page and studio.word_page.ident == ident:
            studio.word_page.stop.set()
            studio.word_page = None
    return 200, {}


def render(studio, ident):
    with studio.lock:
        page = studio.word_page
        if not page or page.ident != ident or page.running:
            raise ApiError(409, "cancelled", "This preview is no longer current.")
        page.running = True
    try:
        if not page.path.is_file() or page.path.resolve() != page.path:
            raise ApiError(400, "word_changed", "The Word file moved. Open it again.")
        with tempfile.TemporaryDirectory() as folder:
            return 200, _convert(page, Path(folder).resolve())
    finally:
        cancel(studio, ident)


def _convert(page, scratch):
    from pdfmd_engines.tools import soffice_limit

    profile = scratch / "profile"
    (profile / "user").mkdir(parents=True)
    (profile / "user/registrymodifications.xcu").write_text(linked.BLOCK, encoding="utf-8")
    given = scratch / ("document" + page.path.suffix.lower())
    given.write_bytes(page.path.read_bytes())
    clean = scratch / "closed"
    clean.mkdir()
    try:
        source, left = linked.closed(given, clean)
    except Exception:
        raise ApiError(400, "word", "Could not check the document for linked pictures.") from None
    command = [page.program, "--headless", "--norestore", "-env:UserInstallation=" + profile.as_uri(),
               "--convert-to", "pdf", "--outdir", str(scratch), str(source)]
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    limit = soffice_limit()
    if page.stop.is_set() or not limit:
        raise ApiError(409, "cancelled", "The preview stopped.")
    start = time.monotonic()
    with subprocess.Popen(linked.walled(command, scratch), cwd=scratch, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags) as process:
        while process.poll() is None:
            if page.stop.wait(0.1) or (limit > 0 and time.monotonic() - start > limit):
                end_process_tree(process)
                if page.stop.is_set():
                    raise ApiError(409, "cancelled", "The preview stopped.")
                raise ApiError(504, "timeout", "LibreOffice took too long to show the page.")
    output = scratch / "document.pdf"
    if process.returncode or not output.is_file():
        raise ApiError(422, "word", "LibreOffice could not show this page.")
    if output.stat().st_size > 64 * 1024 * 1024:
        raise ApiError(413, "word", "This preview is too large. Save as PDF instead.")
    return {"pdf": base64.b64encode(output.read_bytes()).decode("ascii"), "omitted": bool(left)}
