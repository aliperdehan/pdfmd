"""What to say when a file pdfmd reads as text is not UTF-8 text: a Word file called x.md, or text in an older encoding.

`message(error)` finds the file behind a UnicodeDecodeError in the frames of its traceback, since the error itself holds only
the bytes, and says what the file is and what to do; `cause_message` takes the UsageError made from one as well. None when no file was being read: such an error is pdfmd's own fault, and
its traceback is needed. The core seam reads `display_path` and `OFFICE_INPUT_EXTENSIONS`."""

from __future__ import annotations

import zipfile
from pathlib import Path

from pdfmd_base import core

# a folder or file inside the ZIP container -> (what the file is, its extension)
CONTAINERS = (("word/", "a Word file", "docx"), ("ppt/", "a PowerPoint file", "pptx"), ("xl/", "an Excel file", "xlsx"),
              ("META-INF/container.xml", "an EPUB", "epub"))
OPEN_DOCUMENT = {"text": "odt", "presentation": "odp", "spreadsheet": "ods"}


def file_of(error: UnicodeDecodeError) -> Path | None:
    """The file whose `Path.read_text()` raised the error."""
    found, frame = None, error.__traceback__
    while frame is not None:
        code = frame.tb_frame.f_code
        owner = frame.tb_frame.f_locals.get("self")
        if code.co_name == "read_text" and isinstance(owner, Path):
            found = owner
        frame = frame.tb_next
    return found


def binary_kind(path: Path, start: bytes) -> tuple[str, str] | None:
    """(what the file is, the extension it should have) for the usual document files that are not text."""
    if start.startswith(b"%PDF"):
        return "a PDF", "pdf"
    if start.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "an older Office file (.doc, .xls or .ppt)", ""
    if start.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                if "mimetype" in names:
                    kind = archive.read("mimetype")[:200].decode("ascii", "replace").partition("opendocument.")[2].strip()
                    if kind in OPEN_DOCUMENT:
                        return "an OpenDocument file", OPEN_DOCUMENT[kind]
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):
            names = []
        for name, what, extension in CONTAINERS:
            if any(entry.startswith(name) for entry in names):
                return what, extension
        return "a ZIP archive, perhaps an Office file", ""
    return None


def cause_message(error: BaseException) -> str | None:
    """`message` for the error, or for the one it was raised from."""
    cause = error if isinstance(error, UnicodeDecodeError) else error.__cause__
    return message(cause) if isinstance(cause, UnicodeDecodeError) else None


def message(error: UnicodeDecodeError) -> str | None:
    path = file_of(error)
    if path is None:
        return None
    shown = core.display_path(path)
    try:
        data = path.read_bytes()
    except OSError:
        return None
    kind = binary_kind(path, data)
    if kind is not None:
        what, extension = kind
        name = f"to {path.stem}.{extension}" if extension else "with its own extension"
        office = not extension or "." + extension in core.OFFICE_INPUT_EXTENSIONS
        only = " (an Office file can only become a PDF, and takes no --from)" if office else ""
        return f"{shown} is {what}, not text. pdfmd goes by the extension: rename it {name} and run that{only}."
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return f"{shown} is UTF-16 text. pdfmd reads UTF-8: save the file as UTF-8 and run it again."
    try:
        data.decode("utf-8")
        return None                                      # changed since: nothing true to say about it
    except UnicodeDecodeError as fresh:
        line = data.count(b"\n", 0, fresh.start) + 1
        return (f"{shown} is not UTF-8 text (line {line}, byte 0x{data[fresh.start]:02x}). Save the file as UTF-8 "
                "and run it again.")
