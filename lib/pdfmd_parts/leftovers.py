"""Documents in a parts folder that `parts: auto` passes over because they are not `.md` files. The build names them once
(`parts-skipped`); nothing here converts them. Reads `core.display_path` and `core.metadata_cwd`."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from unicodedata import normalize
from urllib.parse import unquote

from pdfmd_base import core
from pdfmd_log import emit

from . import PARTS_SKIP_DIRS

# What a person writes a section in. Pictures, data (csv, bib, json, xlsx ...) and plain .txt notes are not parts.
DOCUMENT_SUFFIXES = frozenset({
    ".markdown", ".mdown", ".mkd", ".qmd", ".rmd", ".rst", ".org", ".adoc", ".asciidoc", ".textile", ".wiki",
    ".tex", ".latex", ".typ", ".typst", ".html", ".htm", ".xhtml", ".epub", ".ipynb", ".pdf",
    ".docx", ".doc", ".docm", ".odt", ".ott", ".rtf", ".pages", ".pptx", ".ppt", ".odp",
})


def documents(directory: Path) -> list[Path]:
    """Every document under ``directory`` that is not `.md`, walked and filtered like `collect_parts()`."""
    found: list[Path] = []
    for entry in sorted(directory.iterdir(), key=lambda item: core.natural_key(item.name)):
        if entry.name.startswith((".", "_", "~$")):                  # ~$: Word's lock file beside an open document
            continue
        if entry.suffix.lower() in DOCUMENT_SUFFIXES:
            if entry.is_file():
                found.append(entry)
        elif entry.is_dir() and entry.name.casefold() not in PARTS_SKIP_DIRS:
            found.extend(documents(entry))
    return found


def _mentions(text: str, file: Path) -> bool:
    """The text names the file (a link, a picture, an `include=`), or a LaTeX argument names it without its extension."""
    def name(value: str) -> str:
        return r"(?<![\w.-])" + re.escape(normalize("NFC", value).casefold()) + r"(?![\w-]|\.\w)"

    pattern = "|".join((name(file.name),
                        r"\{(?:[^{}\n]*/)?" + re.escape(normalize("NFC", file.stem).casefold()) + r"\}"))
    return re.search(pattern, text) is not None


def _spellings(text: str) -> str:
    """The text as it is, without the backslashes before punctuation, and that percent-decoded (`my\\_fig%201.pdf`)."""
    plain = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)
    return "\n".join(normalize("NFC", spelling).casefold() for spelling in dict.fromkeys((text, plain, unquote(plain))))


def included(sources: list[Path], parts: list[Path]) -> tuple[str, set[Path]]:
    """What the document and its parts take in from other files, and those files: the notes that an Obsidian document
    embeds, and the files that raw TeX reads with `\\input`. Each is followed by the function that follows it in a build."""
    from pdfmd_obsidian.notes import embedded_notes
    from pdfmd_tex.references import input_files

    scaffold, metadata = sources[0], sources[1:]
    folder = scaffold.parent
    cwd = core.metadata_cwd(metadata, folder)
    texts, read = [], set()
    for path in dict.fromkeys([scaffold, *parts]):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        text, notes = embedded_notes(text, path, metadata, folder)
        files = input_files(text, path, folder, cwd)
        texts += [_spellings(item) for item in (text, *files.values())]
        read.update(item.resolve() for item in (*notes, *files))
    return "\n".join(texts), read


def passed_over(directory: Path, parts: list[Path], sources: list[Path]) -> list[Path]:
    """The documents of the folder that this build leaves out: not one that a part, the scaffold or its metadata
    (``sources``) uses by name, and not an output of pdfmd's (named after a part or the scaffold, or in the build records)."""
    found = documents(directory)
    if not found:
        return []
    built = {(part.parent, part.stem.casefold()) for part in parts}
    whole = {source.stem.casefold() for source in sources[:1]}

    def output(file: Path) -> bool:
        name = file.name.casefold()
        dots = [index for index, character in enumerate(name) if character == "."]
        return any((file.parent, name[:end]) in built or name[:end] in whole for end in dots)

    found = [file for file in found if not output(file)]
    if not found:
        return []
    texts = []
    for path in dict.fromkeys([*sources, *parts]):
        try:
            texts.append(_spellings(path.read_text(encoding="utf-8-sig", errors="replace")))
        except OSError:
            continue
    text = "\n".join(texts)
    found = [file for file in found if not _mentions(text, file)]
    if found:
        text, read = included(sources, parts)
        found = [file for file in found if file.resolve() not in read and not _mentions(text, file)]
    written = core.load_package("pdfmd_buildinfo.build").written_outputs(found)
    return [file for file in found if file not in written]


def warn_passed_over(plan) -> None:
    """One warning for a whole build; a build of chosen sections says nothing about the others."""
    if plan.selected is not None:
        return
    found = passed_over(plan.directory, plan.parts, [plan.scaffold, *plan.metadata_files])
    if found:
        emit("warning", "parts-skipped", f"WARN  {core.display_path(plan.scaffold)}: left out of this build, because a part "
             f"is a Markdown (.md) file: {', '.join(core.display_path(file) for file in found)} (save it as .md to include "
             "it; a name that starts with _ is left out without this warning)", file=sys.stderr, source=plan.scaffold)
