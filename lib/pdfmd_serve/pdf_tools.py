"""Whole-file actions in Convert. Only fixed switches reach qpdf."""

from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

from . import outside, trays, undo
from .core import ApiError

_ACTIONS = {
    "compress": ["--compress-streams=y", "--recompress-flate", "--compression-level=9", "--object-streams=generate"],
    "repair": [],
    "linearize": ["--linearize"],
    "flatten": ["--flatten-annotations=all"],
    "add": [],
    "remove": ["--decrypt"],
}


def _run(program, folder, args, repair=False):
    # One argument per line. Never include the input or diagnostic streams in an error.
    try:
        result = subprocess.run([program, "@-"], cwd=folder, input=("\n".join(args) + "\n").encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        raise ApiError(503, "qpdf", "Could not run qpdf.") from None
    if result.returncode and not (repair and result.returncode == 3):
        raise ApiError(400, "qpdf", "Check the PDF and its password. A damaged file may need Repair.")
    return result.stdout


def _options(body):
    action = body.get("tool")
    fields = {"add": {"password", "owner"}, "remove": {"password"}}
    if not isinstance(action, str) or action not in _ACTIONS or body.keys() != {"tool", "source"} | fields.get(action, set()):
        raise ApiError(400, "tool", "Choose a PDF tool and one original PDF.")
    for key in fields.get(action, ()):
        value = body[key]
        if (not isinstance(value, str) or not value or not value.isprintable()
                or len(value.encode()) > 127):
            raise ApiError(400, "password", "Use a single-line password of at most 127 UTF-8 bytes.")
    if action == "add":
        if body["password"] == body["owner"]:
            raise ApiError(400, "password", "Use different passwords for reading and ownership.")
        return ["--encrypt", "--user-password=" + body["password"], "--owner-password=" + body["owner"],
                "--bits=256", "--"]
    return _ACTIONS[action]


def _check_notes(path):
    # qpdf can discard pop-up text and notes without a normal appearance.
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        reader = PdfReader(path)
        for page in reader.pages:
            for ref in page["/Annots"] if "/Annots" in page else ():
                note = ref.get_object()
                if note.get("/Subtype") == "/Link":
                    continue
                if (any(key in note for key in ("/Contents", "/RC", "/Popup", "/V", "/FS", "/IRT"))
                        or note.get("/Subtype") not in ("/Ink", "/Stamp", "/Highlight", "/Underline",
                                                        "/StrikeOut", "/Squiggly", "/Square", "/Circle", "/Line")
                        or "/AP" not in note or "/N" not in note["/AP"] or int(note.get("/F", 0)) & 3):
                    raise ApiError(400, "note_text", "Flattening could lose a comment, form or note. Keep the original.")
    except (PyPdfError, AttributeError, KeyError, ValueError, TypeError):
        raise ApiError(400, "notes", "Could not check all notes safely.") from None


def transform(studio, body):
    from pdfmd_engines.tools import which
    program = which("qpdf")
    if body == {"tool": "available"}:
        return 200, {"qpdf": bool(program)}
    options = _options(body)
    if not program:
        raise ApiError(501, "qpdf", "These PDF tools need qpdf.")
    source = body["source"]
    upload = isinstance(source, dict) and source.keys() == {"upload"}
    path = outside.find(studio, source["upload"]).path if upload else studio.resolve(source)[0]
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise ApiError(400, "pdf", "Choose a PDF.")
    action = body["tool"]
    opening = ["--password=" + body["password"]] if action == "remove" else []
    repair = action == "repair"
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        # Inspect and transform the same snapshot, even if the original changes.
        (folder / "source.pdf").write_bytes(path.read_bytes())
        report = _run(program, folder, opening + ["--json", "--json-key=encrypt", "source.pdf"], repair)
        try:
            info = json.loads(report)["encrypt"]
            allowed = (info["encrypted"] is True and info["ownerpasswordmatched"] is True
                       if action == "remove" else info["encrypted"] is False)
        except (KeyError, TypeError, ValueError):
            allowed = False
        if not allowed:
            raise ApiError(400, "owner", "Remove Password needs the owner password. Other tools need an unlocked PDF.")
        if action == "flatten":
            _check_notes(folder / "source.pdf")
        _run(program, folder, opening + ["source.pdf", *options, "result.pdf"], repair)
        if action != "add":
            _run(program, folder, ["--check", "result.pdf"])
        data = (folder / "result.pdf").read_bytes()
    with studio.lock:
        if upload or studio.reader_file is not None:
            if studio.shares is None or studio.shares.resolve().is_relative_to(studio.root):
                raise ApiError(503, "no_preview", "No private folder is available outside the project.")
            return trays.downloads(studio, [data], [path], Counter([path]), {}, {path} if upload else set(), [None])
        output = trays.store(studio, path.parent, path.stem, data)
        receipt = {}
        undo.remember(studio, output, receipt)
        return 200, {"outputs": [output.relative_to(studio.root).as_posix()],
                     "undo": [receipt["undo"]] if "undo" in receipt else []}
