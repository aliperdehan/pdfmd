r"""Images in a `.tex` that Pandoc wrote and pdfmd compiles (`--cache`): where LaTeX looks for them, and those it cannot find.

Pandoc looks an image up through its resource path only when it makes the PDF itself. `cache_images.lua` (`search_arguments()`)
therefore writes an image that Pandoc finds elsewhere than LaTeX with its folder.

When Pandoc makes the PDF itself, it replaces an image it cannot fetch with its description and warns. When it only writes the
`.tex`, `\includegraphics{gone.png}` reaches the engine, which stops at it. So after such a stop (and only then: LaTeX finds
`pic` as `pic.png`, and files of the TeX tree, where Pandoc finds nothing) the `.tex` is written once more, with
`missing_images.lua` putting the description in the place of every image that LaTeX would not find."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote

from pdfmd_base import RESULT_LISTENER, core

from .references import GRAPHIC_EXTENSIONS

NOT_FOUND = (re.compile(r"Error: File [`'\"]([^\n]+?)['\"] (?:not found|is missing)"),        # LuaLaTeX, pdfLaTeX, a name without extension; svg
             re.compile(r"Unable to load picture or PDF file ['\"]([^\n]+?)['\"]"))           # XeLaTeX, Tectonic
GRAPHICS_PATH = re.compile(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\})+)\s*\}")
COMMAND = re.compile(r"\\include(?:graphics|svg)\*?\s*")
UNREADABLE = frozenset("%#{}$&^~\\")        # in a file name, for TeX (`safe()` in cache_images.lua)
TRIED = (*GRAPHIC_EXTENSIONS, *(extension.upper() for extension in GRAPHIC_EXTENSIONS))


def closing(text: str, start: int, end: str) -> int:
    """Where the group opened at ``start`` closes with ``end`` outside braces; -1 when it does not."""
    depth, position = 0, start + 1
    while position < len(text):
        character = text[position]
        if character == "\\":
            position += 1
        elif character == end and depth == 0:
            return position
        elif character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
        position += 1
    return -1


def image_names(tex: str) -> list[str]:
    """The files that the text's image commands name, as TeX reads them."""
    names = {}
    for found in COMMAND.finditer(tex):
        position = found.end()
        if tex[position:position + 1] == "[":
            position = closing(tex, position, "]") + 1
            if not position:
                continue
            while tex[position:position + 1].isspace():
                position += 1
        if tex[position:position + 1] == "{" and (end := closing(tex, position, "}")) > 0:
            names[re.sub(r"\\([#%&_{}~^$ ])", r"\1", tex[position + 1:end]).strip()] = None
    return [name for name in names if name]


def named_missing(log: str, names: list[str]) -> set[str]:
    """The one of ``names`` that the engine's log says it could not find."""
    from . import tex_log_dewrap

    log = tex_log_dewrap(log)
    said = {match[1] for pattern in NOT_FOUND for match in pattern.finditer(log)}
    return {name for name in names if name in said}


def findable(name: str, tex: str, cwd: Path, env: dict | None, extensions=("", *TRIED)) -> bool:
    """Whether LaTeX finds the image ``name`` from ``cwd``: as it is or with one of ``extensions``, there, in the folders of
    TEXINPUTS and `\\graphicspath`, or in the TeX tree. TeX looks for a name that starts with `./` or `../` only from ``cwd``."""
    paths = GRAPHICS_PATH.findall(tex)
    prefixes = ["", *re.findall(r"\{([^{}]*)\}", paths[-1])] if paths else [""]
    folders = [cwd, *(cwd / folder.rstrip("/") for folder in ((env or os.environ).get("TEXINPUTS") or "").split(os.pathsep) if folder)]
    wanted = [prefix + name + extension for prefix in prefixes for extension in extensions]
    try:
        if any((folder / file).is_file() for file in wanted for folder in (folders[:1] if file.startswith(("./", "../")) else folders)):
            return True
    except (OSError, ValueError):
        return False
    kpsewhich = core.which("kpsewhich")
    done = core.run_probe([kpsewhich, *wanted], cwd=cwd, env=env) if kpsewhich else None
    return bool(done and done.stdout.strip())


def missing(log: str, tex: str, cwd: Path, env: dict | None) -> list[str]:
    """Every image of ``tex`` that LaTeX would not find, when ``log`` says that it stopped at one of them; else none. An image that
    the log names although the file is there (a picture the engine cannot read) is not missing: the engine's error stays."""
    names = image_names(tex)
    stopped = named_missing(log, names)
    return [name for name in names
            if not findable(name, tex, cwd, env, ("",) if name in stopped else ("", *TRIED))] if stopped else []


def search_arguments(folder: Path, document_directory: Path, pandoc_cwd: Path) -> list[str]:
    """Pandoc's arguments that make LaTeX find the images Pandoc finds. ``folder`` is the cache folder of the document."""
    import pdfmd_lua
    shipped = pdfmd_lua.path("cache_images")
    if shipped is None:
        return []
    if UNREADABLE & set(folder.absolute().as_posix()):      # `HW #1.md` has a cache folder of that name: the shared one for pictures
        shared = core.tex_export_cache("images", output_asset=True)
        with contextlib.suppress(OSError):
            shared.mkdir(parents=True, exist_ok=True)
            folder = shared
    latex = [] if document_directory == pandoc_cwd else [str(document_directory)]           # tex_search_env() puts it first
    given = {"folder": folder.absolute().as_posix(), "latex": [*latex, "."], "extensions": TRIED}
    return ["-V", "pdfmd-cache-images=" + json.dumps(given), "--lua-filter", str(shipped)]


def filter_arguments(names) -> list[str]:
    """Pandoc's arguments that replace the images ``names`` with their descriptions. Last of the filters, as Pandoc does it."""
    if not names:
        return []
    import pdfmd_lua
    return ["-V", "pdfmd-missing-images=" + json.dumps(sorted({unquote(name) for name in names})),
            "--lua-filter", str(pdfmd_lua.path("missing_images"))]


@contextlib.contextmanager
def said_already():
    """The second export takes the decisions of the first again: they are not printed, recorded or counted twice."""
    from pdfmd_log import WRITER_STREAM, summary, transcript

    record, log = core.BUILD.get("record"), core.AUTO_LOG.snapshot()
    core.BUILD["record"] = None
    tokens = [(variable, variable.set(None)) for variable in (RESULT_LISTENER, transcript.CURRENT, summary.CURRENT)]
    tokens.append((WRITER_STREAM, WRITER_STREAM.set(io.StringIO())))        # the filters' warnings go there
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            yield
    finally:
        for variable, token in tokens:
            variable.reset(token)
        core.BUILD["record"] = record
        core.AUTO_LOG.restore(log)


def warnings(names, before: str, after: str) -> list[str]:
    """A warning for each of ``names`` that the second `.tex` no longer has, in Pandoc's words for the same thing: pdfmd_log.relayed gives them its id."""
    return [f"[WARNING] Could not fetch resource {name}: replacing image with description"
            for name in image_names(before) if name in names and name not in image_names(after)]
