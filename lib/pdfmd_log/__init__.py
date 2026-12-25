"""Moved out of pdfmd.py in phase 2 of the split (SPLIT.md, `pdfmd_log`). pdfmd's own helpers, settings and
state are read as `core.X` when the code runs (`core` is pdfmd: lib/pdfmd_base), never imported."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_base import LIVE_PROJECT, result_event

from . import summary, transcript

CHATTER_LEVELS = ("off", "result", "warnings", "normal", "verbose", "debug")
_MINIMUM = {"result": "result", "warning": "warnings", "error": "warnings",
            "note": "normal", "normal": "normal", "verbose": "verbose", "debug": "debug"}
CHATTER = ContextVar("chatter", default=None)
MUTED = ContextVar("muted", default=frozenset())
WARNING_LINE_RE = re.compile(r"^\s*(?:WARN\b|\[WARNING\])")


def visible(level: str) -> bool:
    current = CHATTER.get()
    if current is None or (current == "off" and level == "error"):
        return True
    return CHATTER_LEVELS.index(current) >= CHATTER_LEVELS.index(_MINIMUM[level])


def emit(level: str, id: str | None, text: str, *, file=None, end="\n", flush=False, shown=True, counted=True, logged=True,
         source=None, line=None, degraded=None) -> None:
    """Send a diagnostic to the console at the selected level and keep it in the build record."""
    result_event("diagnostic", level, id, text, source, line)
    if degraded:
        result_event("degrade", degraded, text)
    muted = level not in ("error", "result") and is_muted(id)
    if logged:
        transcript.record(text, muted=muted)
    if muted:
        core.record_note(text)
        return
    if counted:
        summary.count(level)
    if shown and visible(level):
        if level == "error" and CHATTER.get() == "off":
            file = sys.stderr
        print(text, file=file, end=end, flush=flush)
    else:
        if shown and level == "warning":
            # The strict-build listener must see warnings even when the console does not.
            remember = getattr(sys.stdout if file is None else file, "remember_warning", None)
            if remember is not None:
                remember(text + (end if end is not None else "\n"))
        core.record_note(text)


LUA_WARNING_FILTERS = {"internal-key-ignored": "internal_metadata.lua", "cell-tag-length": "cellalign.lua",
                       "header-file-unreadable": "header_merge.lua", "box-carrier-ignored": "cellalign.lua",
                       "table-height-pin-unavailable": "cellalign.lua", "table-height-shrink-unavailable": "cellalign.lua"}
# A separate prefix carries the ID without inserting it into the displayed text.
LUA_WARNING_FILTERS.update({
    "alias-key-conflict": "citation_aliases.lua",
    "alias-target-missing": "citation_aliases.lua",
    "appendix-unsupported": "markup.lua",
    "ascii-helper": "ascii.lua",
    "calc-aggregate": "calc.lua",
    "calc-answer-format": "calc.lua",
    "calc-block": "calc.lua",
    "calc-greek-style": "calc.lua",
    "calc-hidden-rich": "calc.lua",
    "calc-inline": "calc.lua",
    "calc-line": "calc.lua",
    "calc-marker-split": "calc.lua",
    "calc-redefine": "calc.lua",
    "calc-source": "calc.lua",
    "calc-summary": "calc.lua",
    "calc-table": "calc.lua",
    "calc-typeset": "calc.lua",
    "caption-candidate": "table_caption.lua",
    "centre-unsupported": "markup.lua",
    "chem-client": "chem.lua",
    "chem-expression": "chem.lua",
    "chem-helper": "chem_client.lua",
    "comments-unsupported": "markup.lua",
    "cover-unsupported": "cover.lua",
    "csv-delimiter": "csv_table.lua",
    "csv-empty": "csv_table.lua",
    "csv-note-mode": "csv_table.lua",
    "csv-open": "csv_table.lua",
    "csv-preview": "csv_table.lua",
    "csv-sheet-open": "csv_table.lua",
    "csv-sheet-unconverted": "csv_table.lua",
    "csv-widths": "csv_table.lua",
    "csv-widths-unread": "csv_table.lua",
    "data-image": "cache_images.lua",
    "asset-skipped": "cache_images.lua",
    "diagram-cache-outside": "diagram.lua",
    "diagram-disabled": "diagram.lua",
    "diagram-draw": "diagram.lua",
    "diagram-timeout": "diagram.lua",
    "diagram-timeout-skip": "diagram.lua",
    "diagram-tool-missing": "diagram.lua",
    "ebook-math-text": "ebook.lua",
    "excerpt-id-absent": "excerpts.lua",
    "excerpt-key-absent": "excerpts.lua",
    "excerpt-key-conflict": "excerpts.lua",
    "excerpt-marker-key": "excerpts.lua",
    "excerpt-markers-unresolved": "excerpts.lua",
    "excerpt-remark-removed": "excerpts.lua",
    "flat-raw": "flat.lua",
    "flat-rich-table": "flat.lua",
    "fullcite-block-missing": "fullcite.lua",
    "fullcite-inline-missing": "fullcite.lua",
    "hidden-label": "hidden_mark.lua",
    "highlight-unsupported": "markup.lua",
    "indent-div-invalid": "indent.lua",
    "indent-invalid": "indent.lua",
    "indent-unsupported": "indent.lua",
    "keep-unsupported": "markup.lua",
    "landscape-unsupported": "markup.lua",
    "md-macro": "md_macro.lua",
    "office-chem-client": "office.lua",
    "office-profile-command": "office.lua",
    "office-profile-hook": "office.lua",
    "office-profile-message": "office.lua",
    "pagebreak-slides": "pagebreak.lua",
    "pagecite-ambiguous": "pagecite.lua",
    "pagecite-orphan": "pagecite.lua",
    "pdf-image-tool": "pdf_images.lua",
    "raw-block-image": "raw.lua",
    "raw-inline-image": "raw.lua",
    "raw-latex-cache": "raw.lua",
    "raw-latex-failed": "raw.lua",
    "raw-svg-tool": "raw.lua",
    "raw-text": "raw.lua",
    "raw-typst-cache": "raw.lua",
    "raw-typst-failed": "raw.lua",
    "svg-inner-picture": "cache_images.lua",
    "smiles-draw": "smiles.lua",
    "smiles-file": "smiles.lua",
    "smiles-helper": "smiles.lua",
    "title-missing": "title_note.lua",
    "typst-bibliography-snapshot": "typst_path.lua",
    "typst-resource-type": "typst_path.lua",
    "typst-drive-separators": "typst_path.lua",
    "typst-export-embedded": "typst_path.lua",
    "typst-export-picture": "typst.lua",
    "typst-anchor-missing": "typst.lua",
    "typst-label-duplicate": "typst.lua",
    "weasyprint-formula": "weasyprint.lua",
    "weasyprint-katex-failed": "weasyprint.lua",
    "weasyprint-katex-fallback": "weasyprint.lua",
    "weasyprint-math-text": "weasyprint.lua",
    "weasyprint-mathjax-failed": "weasyprint.lua",
    "weasyprint-mathjax-text": "weasyprint.lua",
})
# Before naming, ordinary filter messages travelled with the writer outcome.
# A build supplies its own output stream, redirected to stderr for JSON.
WRITER_STREAM = ContextVar("writer_stream", default=None)
STAGED_FILTERS = ContextVar("staged_filters", default=())
_LUA_PREFIX = re.compile(r"^\[pdfmd-lua:([a-z0-9_]+\.lua):([a-z0-9-]+)\] (.*)")
_LUA_WARNING = re.compile(r"^\[pdfmd-lua:([a-z0-9_]+\.lua)\] ((?:WARN|NOTE)  ([a-z0-9-]+): .*)")


def _lua_warning_scripts(command, cwd):
    from pdfmd_config.limits import read_budget
    from pdfmd_config.pandoc_defaults import defaults_option, option_arguments
    try:
        from pdfmd_lua import FILTERS
    except ImportError:
        return set()
    known = {FILTERS / name for name in LUA_WARNING_FILTERS.values()}
    known.discard(FILTERS / "office.lua")
    known.add(FILTERS.parent / "pdfmd_office" / "office.lua")
    known.update(STAGED_FILTERS.get())
    directory = Path(cwd or ".")
    paths = []

    def inspect(file, data):
        filters = data.get("filters")
        if isinstance(filters, list):
            for item in filters:
                if isinstance(item, dict) and item.get("type") == "lua":
                    item = item.get("path")
                if isinstance(item, str):
                    paths.append(item.replace("${.}", str(file.parent)))

    budget = None
    seen = set()
    for option, value in option_arguments(command):
        if option in ("--lua-filter", "-L") and value:
            paths.append(value)
        elif option in ("--defaults", "-d") and value:
            try:
                if budget is None:
                    budget = read_budget("pandoc-defaults-attribution")
                defaults_option(value, directory, command, seen, "filters", inspect=inspect, budget=budget)
            except (UsageError, OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                continue
    scripts = set()
    for value in paths:
        path = directory / value
        if path.name not in LUA_WARNING_FILTERS.values():
            continue
        try:
            resolved = path.resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            continue
        if resolved in known:
            scripts.add(resolved.name)
            if resolved.name in ("chem.lua", "office.lua"):
                scripts.add("chem_client.lua")  # loaded by these filters
    return scripts


def lua_warnings(result, command=(), *, cwd=None, prepass=False) -> None:
    """Record warnings carrying a shipped filter's identity and retain other writer output."""
    if not isinstance(result.stderr, (str, bytes)):
        return                                      # nothing was captured (stderr is None) or not text
    binary = isinstance(result.stderr, bytes)
    pending = []
    scripts = None
    for line in result.stderr.splitlines(keepends=True):
        text = line.decode("utf-8", errors="replace") if binary else line
        prefix = _LUA_PREFIX.match(text)
        legacy = None if prefix else _LUA_WARNING.match(text)
        if prefix:
            script, name, clean = prefix.groups()
        elif legacy:
            script, clean, name = legacy.groups()
        else:
            pending.append(line)
            continue
        if scripts is None:
            scripts = _lua_warning_scripts(command, cwd)
        if LUA_WARNING_FILTERS.get(name) != script or script not in scripts:
            pending.append(line)
            continue
        if prefix and LIVE_PROJECT.get() is not None:
            # Studio returns Pandoc's stderr in the preview response.
            size = prefix.start(3)
            pending.append(line[size:])
            continue
        # A successful preparatory run discards its writer output. The final
        # run owns these messages, including genuine repeats in the source.
        if prefix and prepass and result.returncode == 0:
            continue
        level = "note" if clean.startswith("NOTE ") else "warning"
        # Citation aliases already went to stderr via pdfmd_cite.aliases.show_warnings.
        stream = WRITER_STREAM.get() if prefix and script != "citation_aliases.lua" else None
        location = {}
        if script == "calc.lua":
            clean, source, number = core.load_package("pdfmd_calc.each").locate(clean)
            if source is not None:
                location = {"source": source, "line": number}
        emit(level, validated_id(name), clean.rstrip(), file=sys.stderr if stream is None else stream, **location)
        if name in {"diagram-tool-missing", "diagram-draw", "diagram-timeout", "diagram-timeout-skip"}:
            result_event("degrade", "diagram-failed", clean.removeprefix("WARN  ").strip())
        from .relayed import note_math
        note_math(name, clean.strip())
    result.stderr = result.stderr[:0].join(pending)


def output_setting(key: str, document: Path | None, metadata):
    if document is not None and document.suffix.lower() in (".md", ".markdown", ".mdown", ".mkd", ".qmd", ".pdf"):
        return core.first_pdfmd_option(document, metadata, key)
    return core.config_options(document).get(key)


def resolve_chatter(document: Path | None = None, metadata=()) -> str | None:
    if core.CHATTER_CLI is not None:
        return core.CHATTER_CLI
    given = output_setting("chatter", document, metadata)
    if given is None:
        return None
    # YAML 1.1 reads an unquoted 'off' as false.
    word = "off" if given is False else str(given).strip().casefold()
    if word in CHATTER_LEVELS:
        return word
    emit("warning", "chatter-invalid", f"WARN  chatter: {given!r} is not one of {', '.join(CHATTER_LEVELS)}; using normal",
         file=sys.stderr)
    return "normal"


def verbose_output(default=False) -> bool:
    level = CHATTER.get()
    return default if level is None else level in ("verbose", "debug")


def parse_mutes(value) -> frozenset[str]:
    if value is None or value is False:
        return frozenset()
    items = value if isinstance(value, (tuple, list)) else [value]
    return frozenset(word.strip().casefold() for item in items for word in str(item).split(",") if word.strip())


def validated_id(code: str) -> str:
    """Validate an ID from a registry before emitting a diagnostic."""
    if not isinstance(code, str) or parse_mutes(code) != {code}:
        raise ValueError(f"Invalid diagnostic ID: {code!r}")
    return code


def resolve_mutes(document: Path | None = None, metadata=()) -> frozenset[str]:
    if core.MUTE_CLI is not None:
        return core.MUTE_CLI
    return parse_mutes(output_setting("mute", document, metadata))


def is_muted(id: str | None) -> bool:
    muted = MUTED.get()
    name = id.casefold() if id is not None else None
    return name in muted or (name == "context-free-read-cap" and "auxiliary-read-limit" in muted)


def select_chatter(document: Path | None, metadata=()) -> bool:
    CHATTER.set(resolve_chatter(document, metadata))
    MUTED.set(resolve_mutes(document, metadata))
    core.VERBOSE_OUTPUT = verbose_output()
    return core.VERBOSE_OUTPUT


@contextmanager
def chatter_scope(level: str | None = None, muted: frozenset[str] | None = None):
    saved = core.VERBOSE_OUTPUT
    token = CHATTER.set(level)
    mute_token = MUTED.set(MUTED.get() if muted is None else muted)
    core.VERBOSE_OUTPUT = verbose_output(saved)
    try:
        yield
    finally:
        MUTED.reset(mute_token)
        CHATTER.reset(token)
        core.VERBOSE_OUTPUT = saved


def document_chatter(document: Path, metadata=()):
    return chatter_scope(resolve_chatter(document, metadata), resolve_mutes(document, metadata))


def emit_outcome(text: str, ok: bool, *, full_text: str | None = None) -> None:
    """Show an engine's returned diagnostic text at the appropriate level."""
    if not text:
        return
    if full_text is not None:
        transcript.record(full_text)
    if not ok or visible("normal"):
        emit("normal" if ok else "error", "build-outcome", text, counted=False, logged=full_text is None)
    else:
        for line in text.splitlines():
            if WARNING_LINE_RE.match(line):
                emit("warning", "writer-warning", line, counted=False, logged=full_text is None)
            elif full_text is None:
                transcript.record(line)


# v3.31.41 (entry 3ea): how a path is written in a message. `auto`: relative to the working folder (up to PATH_UP `..` steps above
# it), else `~/...` under the home folder, else absolute; `relative`: the same without `~`; `home`: `~/...` under the home
# folder, else absolute; `full`: absolute. --path-style / --path-up, `options: {path-style, path-up}` of the config and of a folder's
# settings (pdfmd --setup). -v/--verbose gives `full` unless --path-style is given.
PATH_STYLES = ("auto", "relative", "home", "full")


DISPLAY_ALIAS: dict[Path, Path] = {}


def path_style_settings(requested: str | None, requested_up: int | None = None, document: Path | None = None,
                        verbose: bool = False) -> tuple[str, int]:
    """(style, steps up) of this run: --path-style / --path-up, else `options.path-style` / `options.path-up` (the config, then the
    folder settings above ``document``, the nearest winning), else `auto` and 2. ``verbose`` (-v, --debug) makes the style `full`
    unless --path-style was given: the detail asked for is the whole path."""
    options = core.config_options(document)
    style = requested or ("full" if verbose else str(options.get("path-style") or "auto").strip().casefold())
    if style not in PATH_STYLES:
        raise UsageError(f"unknown path-style {style!r}. Valid: {', '.join(PATH_STYLES)}")
    up = requested_up if requested_up is not None else options.get("path-up", core.PATH_UP)
    try:
        up = int(up)
    except (TypeError, ValueError):
        up = -1
    if up < 0:
        raise UsageError(f"path-up must be a whole number of folders (0 or more), not {up if requested_up is not None else options.get('path-up')!r}")
    return style, up


def display_path(path: Path, up: int | None = None) -> str:
    """Format `path` for a user-facing AUTO/CMD message.

    Relative to the current working directory by default (SHOW_FULL_PATHS
    False, the default -- see --full-paths), which is what a caller
    actually invoking pdfmd from a project directory wants to read; falls
    back to the absolute path when `path` isn't under cwd at all (a system
    temp file, e.g.) since a relative path can't reach it, or when
    SHOW_FULL_PATHS is True (--full-paths, for a copy-pasteable absolute
    path -- e.g. to hand to another tool, or when cwd itself is ambiguous
    in a script's own log). Since v3.31.41 a folder above the working folder is written with `..` (up to PATH_UP steps, or ``up``)
    and a path under the home folder as ``~/...``, per PATH_STYLE.
    """
    if core.DISPLAY_ALIAS:                             # an ebook's Markdown in a scratch folder is shown as the book (v3.29.1)
        try:
            path = core.DISPLAY_ALIAS.get(path) or core.DISPLAY_ALIAS.get(path.resolve()) or path
        except (OSError, RuntimeError):                # RuntimeError: a symlink loop before Python 3.13
            pass
    if core.SHOW_FULL_PATHS or core.PATH_STYLE == "full":
        return str(path)
    # The folder is resolved, the file itself is not: a symlink (`metadata/metadata.yaml` pointing at
    # a shared house-style file) is shown where it sits, not where it leads. The working folder is resolved too:
    # on Windows it can be in 8.3 short form (`RUNNER~1`) while the file's resolves to the long one.
    try:
        here = Path.cwd().resolve()
    except (OSError, RuntimeError):
        here = Path.cwd()
    try:
        located = path.parent.resolve() / path.name
    except (OSError, RuntimeError):
        return str(path)
    candidates = [located]
    try:
        candidates.append(path.resolve())
    except (OSError, RuntimeError):                    # RuntimeError: a symlink loop before Python 3.13
        pass
    if core.PATH_STYLE != "home":
        for candidate in candidates:
            try:
                return str(candidate.relative_to(here))
            except ValueError:
                pass
        for candidate in candidates:
            try:
                relative = os.path.relpath(candidate, here)
            except ValueError:                        # another drive on Windows
                continue
            ups = 0
            for part in Path(relative).parts:
                if part != "..":
                    break
                ups += 1
            if ups <= (core.PATH_UP if up is None else up):
                return relative
    if core.PATH_STYLE != "relative":
        try:
            home = Path.home().resolve()
        except (OSError, RuntimeError):
            home = None
        if home is not None:
            for candidate in candidates:
                try:
                    return os.path.join("~", *candidate.relative_to(home).parts)
                except ValueError:
                    pass
    return str(path)


class AutoLog:
    """What pdfmd decided for the build in hand, shown in three lines (v3.28.16) rather than one a decision.

    ``FOUND`` is what it picked up from the folder (metadata files, a preamble, a Lua filter, the parts),
    ``DEFAULTS`` what it applied because nothing said otherwise (the global metadata of ``pdfmd --setup``, the
    margin, the fonts, the packages it adds), and ``AUTO: KINDS`` the decisions that have no short form. A line is
    cut at ``WIDTH`` characters ("+N more (--verbose)"): the screen is not for the catalogue. ``--verbose`` prints
    each decision with its reason, as it happens, as before. In a batch a line equal to the one before it is not
    printed again."""

    WIDTH = 110                          # the width of a line when the output is not a terminal
    HEADINGS = ("FOUND", "DEFAULTS")
    # A decision that is one of a kind per build (the later one replaces the earlier); the others are listed each
    ONE_OF = frozenset({"PARTS", "MARGIN", "MAINFONT", "MATHFONT", "MONOFONT"})
    # The order a line lists its items in, whichever was found first: the files, then the parts; the global
    # metadata, then margin, fonts, packages
    RANK = {"YAML": 0, "TEX": 1, "LUA": 2, "PARTS": 3, "GLOBAL": 0, "MARGIN": 1, "MAINFONT": 2, "MATHFONT": 2.5, "MONOFONT": 3,
            "TEXPACKAGES": 4, "TITLE": 5, "TABLEWIDTH": 6, "SETTINGS": 0.5}

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], tuple[int, str]] = {}
        self.other: list[str] = []
        self.shown: dict[str, str] = {}
        self.dedupe = False
        self.quiet = False
        self.said: set | None = None

    @contextmanager
    def once(self, already=()):
        """For a build that takes its decisions several times (the cache route writes the `.tex` again for the next engine):
        a decision already recorded inside is neither printed, listed nor counted again; a new one is. ``already``: (kind, detail) of those recorded before."""
        before, self.said = self.said, {(kind, str(detail)) for kind, detail in already}
        try:
            yield
        finally:
            self.said = before

    def repeated(self, kind: str, detail) -> bool:
        if self.said is None:
            return False
        known = (kind, str(detail)) in self.said
        self.said.add((kind, str(detail)))
        return known

    def snapshot(self) -> tuple[dict, list, dict]:
        return dict(self.items), list(self.other), dict(self.shown)

    def restore(self, saved: tuple[dict, list, dict]) -> None:
        self.items, self.other, self.shown = dict(saved[0]), list(saved[1]), dict(saved[2])

    def reset(self, dedupe: bool = False) -> None:
        self.items.clear()
        self.other.clear()
        self.shown.clear()
        self.dedupe = dedupe

    @staticmethod
    def classify(kind: str, detail: str) -> tuple[str, str] | None:
        """(heading, short text) of a decision that has a short form, from the words it was announced with."""
        if kind == "PARTS":
            found = re.search(r"(\d+) (more file|part)s?\b", detail)
            return (("FOUND", f"{found.group(1)} {found.group(2)}{'s' if found.group(1) != '1' else ''}") if found else None)
        if kind == "LUA":
            return "FOUND", Path(detail).name or detail
        if kind == "MARGIN":
            found = re.search(r"no geometry/margin set; using geometry:margin=(\S+)", detail)
            return ("DEFAULTS", f"margin {found.group(1)}") if found else None
        if kind == "MAINFONT":
            found = (re.search(r"no mainfont set; using (.+)$", detail)
                     or re.search(r": (.+?) instead of ", detail))
            return ("DEFAULTS", f"font {found.group(1)}") if found else None
        if kind == "MATHFONT":
            found = re.search(r"no mathfont set; using (.+?) to go with ", detail)
            return ("DEFAULTS", f"math in {found.group(1)}") if found else None
        if kind == "MONOFONT":
            found = re.search(r"no monofont set; using (.+?) on ", detail)
            return ("DEFAULTS", f"code in {found.group(1)}") if found else None
        if kind == "TEXPACKAGES":
            found = re.match(r"loads (.+?) unless the preamble does", detail)
            return ("DEFAULTS", f"packages {found.group(1)}") if found else None
        if kind == "TITLE":
            return "DEFAULTS", "title from heading"
        if kind == "TABLEWIDTH":
            found = re.search(r"(\d+) wide tables?", detail)
            count = int(found.group(1)) if found else 1
            return "DEFAULTS", f"balanced {count} wide table{'s' if count != 1 else ''}"
        return None

    def record(self, kind: str, detail: str, verbose: bool, heading: str | None = None,
               short: str | None = None) -> None:
        """One decision: printed at once with ``verbose``, else kept for ``flush``."""
        if self.repeated(kind, detail):
            return
        result_event("automatic", kind)
        emit("verbose", kind, f"AUTO {kind}  {detail}", shown=verbose)
        if heading is None:
            found = self.classify(kind, detail)
            heading, short = found if found else (None, None)
        if kind == "PARTS" and heading == "FOUND":
            result_event("discovery", "parts", int(short.split()[0]))
        elif kind == "LUA":
            result_event("discovery", "filter", Path(detail))
        elif heading == "DEFAULTS":
            value = short.removeprefix({"MARGIN": "margin ", "MAINFONT": "font ", "MATHFONT": "math in ",
                                        "MONOFONT": "code in ", "TEXPACKAGES": "packages "}.get(kind, ""))
            result_event("default", kind.lower(), value)
        if is_muted(kind) or ((verbose or not visible("normal")) and not transcript.recording()):
            return
        if heading is None:
            if kind not in self.other:
                self.other.append(kind)
            return
        self.items[(heading, kind if kind in self.ONE_OF else short)] = (self.RANK.get(kind, 9), short)

    @staticmethod
    def file_line(kind: str, path: Path) -> str:
        """The AUTO line of a file pdfmd picked up."""
        if kind == "YAML" and core.is_global_metadata(path):
            return (f"AUTO {kind}  {core.display_path(path)}  "
                    + ("(the global metadata of pdfmd --setup)" if core.preset_name(path) == "default"
                       else f"(the preset {core.preset_name(path)} of pdfmd --setup)"))
        return f"AUTO {kind}  {core.display_path(path)}"

    def record_file(self, kind: str, path: Path, verbose: bool) -> None:
        """A file pdfmd picked up (AUTO YAML / AUTO TEX): FOUND, but the global metadata is a default."""
        if self.repeated(kind, path):
            return
        result_event("automatic", kind)
        line = self.file_line(kind, path)
        emit("verbose", kind, line, shown=verbose)
        if kind == "YAML" and core.is_global_metadata(path):
            result_event("default", "global-metadata", path)
        elif kind in ("YAML", "TEX"):
            result_event("discovery", {"YAML": "metadata", "TEX": "preamble"}[kind], path)
        if is_muted(kind) or ((verbose or not visible("normal")) and not transcript.recording()):
            return
        if kind == "YAML" and core.is_global_metadata(path):
            self.items[("DEFAULTS", "global")] = (self.RANK["GLOBAL"], "global metadata" if core.preset_name(path) == "default"
                                                  else f"preset {core.preset_name(path)}")
        else:
            self.items[("FOUND", f"{kind} {path}")] = (self.RANK[kind], core.display_path(path))

    def width(self) -> int:
        """The line width: the terminal's own when stdout is one (v3.28.18), else ``WIDTH``."""
        try:
            if sys.stdout.isatty():
                return max(60, shutil.get_terminal_size((self.WIDTH, 24)).columns)
        except (OSError, ValueError, AttributeError):
            pass
        return self.WIDTH

    @staticmethod
    def grouped(parts: list[str]) -> list[str]:
        """``metadata/a.yaml``, ``metadata/b.tex`` -> ``metadata: a.yaml + b.tex`` (v3.28.18): files that share a folder
        are listed under it once, in the place of the first. A folder with one file keeps its path."""
        folders: dict[str, list[str]] = {}
        for part in parts:
            if re.search(r"[/\\]", part):
                folder, name = re.split(r"[/\\](?=[^/\\]*$)", part)
                folders.setdefault(folder, []).append(name)
        done: set[str] = set()
        result: list[str] = []
        for part in parts:
            if re.search(r"[/\\]", part):
                folder, _ = re.split(r"[/\\](?=[^/\\]*$)", part)
                if len(folders[folder]) > 1:
                    if folder not in done:
                        done.add(folder)
                        result.append(f"{folder}: " + " + ".join(folders[folder]))
                    continue
            result.append(part)
        return result

    def fit(self, heading: str, parts: list[str]) -> str:
        prefix = f"{heading:<10}"
        line = prefix + ", ".join(parts)
        width = self.width()
        if len(line) <= width:
            return line
        for count in range(len(parts) - 1, 0, -1):
            cut = prefix + ", ".join(parts[:count]) + f", +{len(parts) - count} more (--verbose)"
            if len(cut) <= width:
                return cut
        return prefix + parts[0] + f", +{len(parts) - 1} more (--verbose)"

    def flush(self, *, shown=True) -> None:
        """Print what was recorded since the last flush, FOUND, DEFAULTS, then the decisions without a short form."""
        shown = shown and not self.quiet
        if not shown and not transcript.recording():
            self.items.clear()
            self.other.clear()
            return
        for heading in self.HEADINGS:
            parts = [text for _, text in sorted((value for (group, _), value in self.items.items() if group == heading),
                                                key=lambda value: value[0])]
            if parts:
                if heading == "FOUND" and str(core.config_options().get("found-style", "group")).strip().casefold() != "path":
                    parts = self.grouped(parts)
                line = self.fit(heading, parts)
                if shown and not (self.dedupe and self.shown.get(heading) == line):
                    emit("normal", None, line)
                else:
                    transcript.record(line)
                if shown and visible("normal"):
                    self.shown[heading] = line
        if self.other:
            line = f"AUTO: {' '.join(self.other)}. Use --verbose to see in full"
            if shown and not (self.dedupe and self.shown.get("AUTO") == line):
                emit("normal", None, line)
            else:
                transcript.record(line)
            if shown and visible("normal"):
                self.shown["AUTO"] = line
        self.items.clear()
        self.other.clear()


AUTO_LOG = AutoLog()


def under_home(path: Path) -> str:
    """``path`` with the home folder written as ``~`` (a record path is printed, and pasted into reports)."""
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if text == home or text.startswith(home + os.sep) else text


def failure_text(error: BaseException) -> str:
    if isinstance(error, SystemExit):
        return str(error.code) if isinstance(error.code, str) else f"exit {error.code}"
    if isinstance(error, KeyboardInterrupt):
        return "interrupted"
    return f"{type(error).__name__}: {error}"


def open_file(path: Path) -> None:
    """Open a finished file with the platform's default viewer, for --open."""
    if sys.platform == "win32":
        try:
            os.startfile(path)  # Windows' own "open with default app"
        except OSError as error:
            emit("warning", "open-windows-failed", f"WARN  --open: could not open {path}: {error}", file=sys.stderr)
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open" if sys.platform.startswith("linux") else None
    if opener is None or not core.which(opener):
        emit("warning", "opener-missing", f"WARN  --open: no '{opener or 'file opener'}' found for this platform; "
              f"open {path} yourself", file=sys.stderr)
        return
    try:
        subprocess.run([opener, str(path)])
    except OSError as error:
        emit("warning", "open-command-failed", f"WARN  --open: could not open {path}: {error}", file=sys.stderr)


def cmd_part(text: str, quote: bool = True) -> str:
    """One word of the CMD line. The line is a command to run again, so a path is never written with `..` (it would mean
    something else from another folder): under the working folder it is relative, under the home folder ``~/...`` (v3.31.41,
    entry 3ea; the shell expands the tilde, so it stays outside the quotes), else absolute, per `path-style`. Words that are
    not absolute paths are untouched."""
    if not os.path.isabs(text):
        return shlex.quote(text) if quote else text
    shown = core.display_path(Path(text), up=0)
    if shown == "~" or shown.startswith(("~/", "~\\")):
        rest = shown[2:].replace(os.sep, "/")
        return "~" if shown == "~" else "~/" + (shlex.quote(rest) if quote else rest)
    return shlex.quote(shown) if quote else shown


def log_cmd(cmd: list, cwd: Path, verbose: bool) -> None:
    """Print the exact subprocess command about to run, under --verbose.

    Added 2026-09-16 after a real debugging session (the pdfmd.py table-
    width/nulabreport.lua interaction, see TABLE_WIDTH_LUA_FILTER's own
    comment) that would have taken a fraction of the time if --verbose had
    shown this from the start -- it previously only ever printed pdfmd's
    OWN "AUTO ..." decisions (which metadata/preamble/font it picked), never
    the actual command line those decisions built, so which lua-filters
    were passed and in what order was invisible without editing this file
    to find out by hand. shlex.quote so a copy-pasted line is directly
    re-runnable even when an argument has spaces (a metadata file path
    under a directory with one, for instance).
    """
    from pdfmd_engines.memory import command
    cmd = command(cmd)
    line = "CMD  " + " ".join(cmd_part(str(part)) for part in cmd) + f"  (cwd={cmd_part(str(cwd), quote=False)})"
    emit("verbose", None, line, shown=verbose, file=sys.stderr)
