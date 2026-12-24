"""What `pdfmd -` says when standard input is not text. Reads nothing of pdfmd's."""

from __future__ import annotations

import re

from pdfmd_base import UsageError

# (the first bytes, what it is, an example name); a zip archive is looked into, see _zipped()
SIGNATURES = (
    (b"%PDF-", "a PDF", "paper.pdf"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "an old Office file (.doc, .xls or .ppt)", "paper.doc"),
)
PDF_OBJECT = re.compile(rb"(?:^|[\r\n])[ \t]*[0-9]+ [0-9]+ obj\b")      # `1 0 obj`: every PDF has one, also an all-ASCII file
ZIPPED = (("word/", "a Word file (.docx)", "paper.docx"), ("xl/", "an Excel file (.xlsx)", "table.xlsx"),
          ("ppt/", "a PowerPoint file (.pptx)", "slides.pptx"))
MIMETYPES = (("application/vnd.oasis.opendocument.text", "an OpenDocument text (.odt)", "paper.odt"),
             ("application/vnd.oasis.opendocument.spreadsheet", "an OpenDocument spreadsheet (.ods)", "table.ods"),
             ("application/vnd.oasis.opendocument.presentation", "an OpenDocument presentation (.odp)", "slides.odp"),
             ("application/epub+zip", "an EPUB", "book.epub"))
OTHER_ZIP = ("a zip archive (Word, Excel, PowerPoint and OpenDocument files are such)", "paper.docx")


def _zipped(data: bytes) -> tuple[str, str]:
    from io import BytesIO
    from zipfile import ZipFile
    try:
        with ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
            if "mimetype" in names:
                with archive.open("mimetype") as entry:
                    mimetype = entry.read(100).decode("ascii", errors="replace")      # longer than any of the four
                for start, kind, example in MIMETYPES:
                    if mimetype.startswith(start):
                        return kind, example
            for start, kind, example in ZIPPED:
                if any(name.startswith(start) for name in names):
                    return kind, example
    except Exception:  # noqa: BLE001 -- a cut or damaged archive is still an archive
        pass
    return OTHER_ZIP


def _utf8_error(data: bytes) -> UnicodeDecodeError | None:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as error:
        return error
    return None


def require_text(data: bytes) -> None:
    """Refuse standard input that no build can read as text, before a codec error does."""
    error = _utf8_error(data)
    found = next(((kind, example) for start, kind, example in SIGNATURES if data.startswith(start)), None)
    if data.startswith(b"%PDF-") and error is None and not PDF_OBJECT.search(data):
        found = None                                         # a text whose first words are `%PDF-`
    if found is None and data.startswith(b"PK\x03\x04"):
        found = _zipped(data)
    if found is not None:
        kind, example = found
        raise UsageError(f"Standard input must be text, and this is {kind}. Save it to a file and name the file: pdfmd {example}")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise UsageError("Standard input must be UTF-8 text, and this looks like UTF-16. Save it as UTF-8 first.")
    if error is not None:
        raise UsageError(f"Standard input must be UTF-8 text, and this is not (byte 0x{data[error.start]:02x} at position "
                         f"{error.start}). Save text as UTF-8; save any other file under its own name and name it: pdfmd FILE")
