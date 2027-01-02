"""Plan a set of PDF trays, then write new files beside the originals."""

import base64
import binascii
from collections import Counter
import hashlib
from io import BytesIO
import json
import re
import secrets
import shutil
from pathlib import Path
import tempfile

from .core import ApiError
from . import outside, results, share, undo


def arrange(studio, body):
    if "tool" in body:
        from .pdf_tools import transform
        return transform(studio, body)
    trays = body.get("trays")
    if (body.keys() - {"trays", "save", "checked", "chapters", "options"} or type(body.get("save", False)) is not bool
            or not isinstance(trays, list) or not trays or not all(isinstance(t, list) and t for t in trays)):
        raise ApiError(400, "trays", "Choose pages for each PDF.")
    try:
        from pdfmd_trays import compose, inspect
        from pdfmd_trays.geometry import valid
        from pdfmd_trays.layers import decode
        from pdfmd_trays.numbers import NumberFitError, valid as valid_numbers
        from pypdf.errors import PyPdfError
    except ImportError:
        raise ApiError(501, "pypdf", "PDF tools need pypdf.") from None

    sources, counts, planned, warnings = {}, {}, [], set()
    uploads = set()
    chapters = body.get("chapters", [None] * len(trays))
    if (not isinstance(chapters, list) or len(chapters) != len(trays)
            or any(title is not None and not isinstance(title, str) for title in chapters)):
        raise ApiError(400, "chapters", "Expected one chapter title per tray.")
    options = body.get("options", [{} for _ in trays])
    if not isinstance(options, list) or len(options) != len(trays):
        raise ApiError(400, "options", "Expected one set of options per tray.")
    decoded = []
    for option, tray in zip(options, trays):
        if (not isinstance(option, dict) or option.keys() - {"labels", "hide", "attachments", "geometry", "layers", "numbers"}
                or type(option.get("hide", False)) is not bool):
            raise ApiError(400, "options", "Choose PDF options.")
        if "numbers" in option and not valid_numbers(option["numbers"]):
            raise ApiError(400, "numbers", "Check the page number settings and prefix.")
        if "geometry" in option:
            geometry = option["geometry"]
            if (not isinstance(geometry, list) or len(geometry) != len(tray)
                    or not all(valid(item) for item in geometry)):
                raise ApiError(400, "geometry", "Choose a paper size or a crop inside each page.")
        payload = option.get("attachments", {})
        if not isinstance(payload, dict):
            raise ApiError(400, "attachments", "Expected named files.")
        files = {}
        for name, content in payload.items():
            if (not isinstance(name, str) or not name.strip(" .") or re.search(r"[\\/:\x00-\x1f]", name)
                    or not isinstance(content, str)):
                raise ApiError(400, "attachments", "Expected a filename without a path.")
            try:
                files[name] = base64.b64decode(content, validate=True)
            except (ValueError, binascii.Error):
                raise ApiError(400, "attachments", "Expected file contents.") from None
        try:
            layers = decode(option.get("layers", {}), len(tray))
        except (ValueError, binascii.Error):
            raise ApiError(400, "layers", "Choose a watermark or a letterhead.") from None
        decoded.append(dict(option, attachments=files, layers=layers))
        if "labels" in option:
            labels = option["labels"]
            if (not isinstance(labels, list) or len(labels) != len(tray)
                    or any(label is not None and (not isinstance(label, str) or not label) for label in labels)):
                raise ApiError(400, "labels", "Expected one label per page.")
    stamp = hashlib.sha256(json.dumps([trays, chapters, options]).encode())
    for tray in trays:
        pages = []
        for row in tray:
            if not isinstance(row, list) or len(row) != 3:
                raise ApiError(400, "page", "Expected a PDF, a page number and a turn.")
            name, number, turn = row
            if isinstance(name, dict) and name.keys() == {"upload"}:
                path = outside.find(studio, name["upload"]).path
                uploads.add(path)
            else:
                path, _ = studio.resolve(name)
            if path.suffix.lower() != ".pdf" or not path.is_file():
                raise ApiError(400, "pdf", "Choose a PDF in the folder.")
            if path not in sources:
                sources[path] = path.read_bytes()
                stamp.update(hashlib.sha256(sources[path]).digest())
                try:
                    counts[path], loss = inspect(BytesIO(sources[path]))
                except (PyPdfError, ValueError, TypeError, IndexError, KeyError, RecursionError):
                    raise ApiError(400, "pdf", "This PDF is damaged or locked.") from None
                warnings.update(loss)
            index = number["blank"] if isinstance(number, dict) and number.keys() == {"blank"} else number
            if type(index) is not int or not 0 <= index < counts[path] or type(turn) is not int or turn % 90:
                raise ApiError(400, "page", "Choose an existing page and a multiple of 90 degrees.")
            pages.append((path, number, turn))
        planned.append(pages)

    plan = {"warnings": sorted(warnings), "checked": stamp.hexdigest()}
    if not body.get("save"):
        return 200, plan
    if (warnings or "checked" in body) and body.get("checked") != plan["checked"]:
        raise ApiError(409, "check_pdf", "Review the PDF warnings before saving.", **plan)

    # Prepare every tray from the inspected bytes before publishing any of them.
    try:
        documents = [compose(pages, sources, **option) for pages, option in zip(planned, decoded)]
    except NumberFitError:
        raise ApiError(400, "number_fit", "Page numbers do not fit. Shorten the prefix or reduce the size or margin.") from None
    except (PyPdfError, ValueError, TypeError, IndexError, KeyError, RecursionError):
        raise ApiError(400, "pdf", "These PDF pages could not be combined.") from None
    outputs, receipts = [], []
    parents = [Counter(path for path, _, _ in pages).most_common(1)[0][0] for pages in planned]
    totals, numbers = Counter(parents), Counter()
    stems = []
    for source, title in zip(parents, chapters):
        if title is None:
            stems.append(None)
        else:
            numbers[source] += 1
            slug = re.sub(r"[\W_]+", "-", title.lower()).strip("-")[:48].rstrip("-") or "chapter"
            stems.append(f"{numbers[source]}-{slug}")
    numbers.clear()
    with studio.lock:
        if studio.reader_file is not None and (studio.shares is None or studio.shares.resolve().is_relative_to(studio.root)):
            raise ApiError(503, "no_preview", "No private folder is available outside the project.")
        if uploads or studio.reader_file is not None:
            return downloads(studio, documents, parents, totals, plan, uploads, stems)
        folders = {}
        for source, data, chapter in zip(parents, documents, stems):
            numbers[source] += 1
            stem = source.stem if totals[source] == 1 else f"{source.stem}-book-{numbers[source]}"
            try:
                if chapter and source not in folders:
                    folders[source] = chapter_folder(studio, source)
                output = store(studio, folders[source] if chapter else source.parent, chapter or stem, data)
            except (OSError, ApiError):
                if not outputs:
                    raise
                raise ApiError(500, "partial", "Only some PDFs could be saved.", outputs=outputs, undo=receipts) from None
            outputs.append(output.relative_to(studio.root).as_posix())
            receipt = {}
            undo.remember(studio, output, receipt)
            if "undo" in receipt:
                receipts.append(receipt["undo"])
    return 200, {**plan, "outputs": outputs, "undo": receipts}


def chapter_folder(studio, source):
    number = 1
    while True:
        folder = source.with_suffix("") if number == 1 else source.with_name(f"{source.stem}-{number}")
        if folder.exists() or folder.is_symlink():
            number += 1
            continue
        if studio.resolve(folder.relative_to(studio.root).as_posix())[0] != folder:
            raise ApiError(409, "path", "The folder has changed.")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            number += 1


def store(studio, folder, stem, data):
    if folder.resolve() != folder:
        raise ApiError(409, "path", "The folder has changed.")
    file = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temp = Path(file.name)
    try:
        with file:
            file.write(data)
        results.usual_rights(temp)
        number = 1
        while True:
            leaf = f"{stem}.pdf" if number == 1 else f"{stem}-{number}.pdf"
            path = folder / leaf
            number += 1
            if path.exists() or path.is_symlink():
                continue
            if studio.resolve(path.relative_to(studio.root).as_posix())[0] != path:
                raise ApiError(409, "path", "The folder has changed.")
            try:
                results.publish(temp, path)
                return path
            except FileExistsError:
                continue
    finally:
        temp.unlink(missing_ok=True)


def downloads(studio, documents, parents, totals, plan, uploads, stems):
    """If any page came from a browser file, keep the whole batch outside the project."""
    run = secrets.token_hex(16)
    items, numbers = [], Counter()
    home = share._home(studio).resolve()
    try:
        for source, data, chapter in zip(parents, documents, stems):
            numbers[source] += 1
            name = (f"{source.stem}-book-{numbers[source]}.pdf" if totals[source] > 1 else f"{source.stem}-2.pdf")
            if chapter:
                name = chapter + ".pdf"
            ident = secrets.token_hex(16)
            folder = home / ident
            folder.mkdir(mode=0o700)
            items.append({"id": ident, "name": name})
            if source in uploads:
                items[-1]["upload"] = source.parent.name
            output = folder / name
            output.write_bytes(data)
            studio.results[ident] = results.Result(output, source, "pdf", b"", outside=True, run=run)
        results.make_room(studio, studio.results[ident])
    except BaseException:
        for item in items:
            studio.results.pop(item["id"], None)
            shutil.rmtree(home / item["id"], ignore_errors=True)
        raise
    return 200, {**plan, "downloads": items, "outputs": [], "undo": []}
