"""The source a build carries: what `--attach-source` attaches to a PDF and `--keep-source` puts at the end of a Markdown output
(`attach_source_after_success`, `keep_source_after_success`, `source_attachments`, `attached_source`, `attachment_manifest`), the
files a bundle stores beside it (`bundle_files`, `bundle_reach`, `attached_bundle_mode`, `resolve_bundle_packages`, the images the
text points at: `referenced_images`), the user's own TeX tree a rebuild needs (`tex_tree_dependencies`, `find_in_tex_tree`,
`tex_tree_graphics`, `package_companions`, `attachment_requirements`), the text files kept as blocks of the source
(`inline_candidates`, `inline_blocks`, `drop_blocks`, `csv_block_files`), the bibliography and citation style it takes along
(`resolve_bibliography_pruning`, `resolve_csl_attach`), the folder settings in force (`folder_options_in_force`), and the PDF's
attachments themselves (`write_pdf_attachments`, `read_pdf_attachments`, `add_deflated_attachment`). `held_comments_note` (v3.33.48)
names the kinds of source whose comments were stripped that the attached text holds.

Attachment settings and shared helpers now live in `pdfmd_attach.options` (v3.33.255).

Moved out of `pdfmd.py` unchanged (v3.33.37, SPLIT.md), with the constants only this code reads (`ATTACH_FORMAT_PLAIN`,
`GLOBAL_LAYOUT_PATH`, `RAW_REFERENCE_RES`, `BUNDLE_SKIP_SUFFIXES`, `PATH_TOKEN_RE`, `REFERENCE_EXTENSIONS`, `SCANNED_SUFFIXES`,
`PACKAGE_RE`, `CLASS_RE`, `TEX_INPUT_RE`, `PROVIDES_RE`, `GRAPHIC_SUFFIXES`, `BUNDLE_IMAGE_SUFFIXES`, `TEX_SOURCE_SUFFIXES`,
`TEX_TREE_SCAN_LIMIT`, `GRAPHIC_ARGUMENT_RE`, `MACRO_VALUE_RE`, `FONT_KEYS` and the three `INLINE_*`). `core` is the `pdfmd`
module, bound by `pdfmd.py` when it loads (the first binding wins); the pdfmd names the code uses are read as `core.X` when it
runs: `ACCESSORY_DIRNAME`, `ATTACH_FORMAT`, `ATTACH_MANIFEST`, `ATTACH_SOURCE`, `BIB_ATTACH_CLI`, `BUNDLE_CLI`, `bundle_limit_bytes`,
`BUNDLE_PACKAGES_CLI`, `BUNDLE_SKIP_DIRS`, `CSL_ATTACH_CLI`, `EMBED_BLOCK_RE`, `EMBED_KINDS`, `EmbedRequest`, `GRAPHIC_RE`,
`IMAGE_REF_RE`, `PDFMD_VERSION`, `RESTORED_SUFFIX`, `UNPACKED_SUFFIX`, `active_kits`, `add_calc_constants`,
`assemble_markdown_text`, `atomic_write_bytes`, `atomic_write_pdf`, `comments_note`, `display_path`, `document_preambles`, `drop_calc_export`,
`extra_key`, `first_block_start`, `first_pdfmd_option`, `folder_layer_files`, `folder_options_safe`, `front_matter_dict`,
`frontmatter_no_auto`, `header_includes_text`, `is_crlf_text`, `is_global_metadata`, `kit_carried_files`,
`kit_embedded_preambles`, `make_embed_plan`, `match_images_to_pdf`, `merge_options`, `option_flag`, `option_flag_number`,
`package_places`, `pandoc_version`, `parse_embedded_blocks`, `parts_setting`, `pypdf`, `relative_posix`, `render_embedded_file`,
`requirement_lines`, `resolve_bundle`, `resolve_strip_comments`, `sha256_text`, `strip_location_markers`,
`strip_markdown_comments`, `strip_part_front_matter`, `strip_tex_comments`, `vprint`, `which`, `with_location_markers` and `yaml`.
`BIB_ATTACH_CLI`, `BUNDLE_CLI`, `BUNDLE_PACKAGES_CLI` and `CSL_ATTACH_CLI` stay in `pdfmd.py`, rebound with `global` in `main`;
`pandoc_version` and `which` are patched by tests as `pdfmd.X`. pypdf is `core.pypdf`, a lazy loader there, so it is never
imported at the top here (only the annotations name it); the `from pypdf.generic import ...` line and the imports of
`pdfmd_tables`, `pdfmd_flat.keep` and `pdfmd_flat.asciify` stay inside the functions, as they were. `attach_source_after_success`
is decorated with `@timed` from `pdfmd_base` (since v3.33.210; while `timed` was defined in `pdfmd.py`, below the place where the
package loads, a copy here, `_timed`, looked `core.timed` up at each call).
"""

from __future__ import annotations

import functools
import contextlib
import hashlib
import io
import json
import logging
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.parse
import warnings
import zlib
from datetime import datetime
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:     # only the annotations name it; the code reads core.pypdf
    import pypdf

from pdfmd_base import result_event
from pdfmd_base import core
from pdfmd_base.markdown import FRONT_MATTER_RE
from pdfmd_base import timed
from pdfmd_log import emit


def limits_scope():
    """``pdfmd_config.limits.scope()`` as a decorator that imports the limits code when the
    function runs, so a run that never bundles (``--version``) does not load it."""
    def decorate(function):
        @functools.wraps(function)
        def wrapper(*args, **kwargs):
            from pdfmd_config.limits import scope
            with scope():
                return function(*args, **kwargs)
        return wrapper
    return decorate


def folder_options_in_force(md_path: Path) -> dict:
    """The `options:` of the folder settings (`.pdfmd/config.yaml`) above ``md_path``, nearest layer winning, as one mapping: what an
    attached source takes along so a restored report builds with the same settings. Left out: `kit` and `kit-stack` (what a kit
    wrote is in the source itself), and what a folder cannot set anyway."""
    try:
        layers = core.folder_layer_files(str(md_path.resolve().parent))
    except OSError:
        return {}
    merged: dict = {}
    for path, options in reversed(layers):
        merged = core.merge_options(merged, core.folder_options_safe(path, options))
    return {key: value for key, value in merged.items() if key not in ("kit", "kit-stack")}


INLINE_SUFFIXES = (".tex", ".csv", ".tsv", ".dat", ".txt")
INLINE_LIMIT = 1024 * 1024
INLINE_ORDER = (".tex",)                  # in this order, then the rest by name


def block_places(block: dict) -> list[str]:
    """Every path a `type: file` block stands for: its own and the `also:` ones."""
    return [block["path"] or block["name"], *block.get("also", [])]


def drop_blocks(text: str, doomed) -> str:
    """``text`` without the `{=pdfmd}` blocks ``doomed(fields)`` says yes to (``fields``: the block's header lines as a
    dict), and the line end and blank line each brought."""
    out, last = [], 0
    for match in core.EMBED_BLOCK_RE.finditer(text):
        head = match.group("body").partition("\n\n")[0]
        fields = {key.strip(): value.strip() for key, _, value in (line.partition(":") for line in head.splitlines())}
        if doomed(fields):
            out.append(text[last:match.start()])
            last = match.end() + (1 if text[match.end():match.end() + 1] == "\n" else 0)
            if text[last:last + 1] == "\n" and (not out[-1] or out[-1].endswith("\n\n")):
                last += 1                                  # the blank line that parted it from the next
    out.append(text[last:])
    return "".join(out)


def drop_duplicate_blocks(text: str) -> str:
    """``text`` with the second block of one kind and name (a style or bibliography embedded again by a build of an edited
    single file) taken out; the first stays."""
    seen: set[tuple[str, str]] = set()

    def again(fields: dict) -> bool:
        if fields.get("type") not in ("bibliography", "csl"):
            return False
        key = (fields["type"], fields.get("path") or fields.get("name", ""))
        if key in seen:
            return True
        seen.add(key)
        return False
    return drop_blocks(text, again)


def inline_candidates(extras: dict[str, bytes]) -> dict[str, bytes]:
    """The stored files that go into the text instead: text files within the document's folder or in a folder above it
    (`../schemes/x.tex`: only `..` first, then names), not too big, readable as UTF-8 with Unix line ends and no ``` in them."""
    found: dict[str, bytes] = {}
    for name, data in extras.items():
        below = name.split("/")
        while below and below[0] == "..":
            below.pop(0)
        if (name.lower().endswith(INLINE_SUFFIXES) and below and ".." not in below and "" not in below
                and len(data) <= INLINE_LIMIT and (b"\r" not in data or core.is_crlf_text(data)) and b"\x00" not in data
                and b"```" not in data):
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if not data or data.endswith(b"\n"):
                found[name] = data
    return found


def inline_blocks(files: dict[str, bytes]) -> str:
    """The `type: file` blocks of ``files``: .tex first, then the others, each group by name; the files with one content
    are one block that lists the other paths as `also:`."""
    by_content: dict[bytes, list[str]] = {}
    for name in sorted(files, key=lambda item: (next((index for index, suffix in enumerate(INLINE_ORDER)
                                                      if item.lower().endswith(suffix)), len(INLINE_ORDER)), item)):
        by_content.setdefault(files[name], []).append(name)
    out = ""
    for data, names in by_content.items():
        block = core.render_embedded_file(PurePosixPath(names[0]).name, names[0], data)
        if len(names) > 1:
            block = block.replace("\nsha256:", "".join(f"\nalso: {item}" for item in names[1:]) + "\nsha256:", 1)
        out += "\n" + block
    return out


ATTACH_FORMAT_PLAIN = 2
# How an attached source's manifest names pdfmd's global metadata file (v3.28.13; marked "global": true)
GLOBAL_LAYOUT_PATH = "../pdfmd/metadata.yaml"
RAW_REFERENCE_RES = (
    re.compile(r"\\(?:input|include)\{([^}]+)\}"),
    re.compile(r"""\bfile=["']([^"']+)["']"""),
    # data a LaTeX macro reads: pgfplots tables, listings, verbatim files, included PDFs
    re.compile(r"\\addplot\+?(?:\[[^\]]*\])?\s*table\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"),
    re.compile(r"\\(?:pgfplotstableread|pgfplotstabletypeset|lstinputlisting|verbatiminput|includepdf|csvreader)"
               r"(?:\[[^\]]*\])?\s*\{([^}]+)\}"),
)
BUNDLE_SKIP_SUFFIXES = (".aux", ".log", ".out", ".toc", ".bbl", ".blg", ".fls", ".fdb_latexmk",
                        ".synctex.gz", ".assembled.md")
# Any word that looks like a relative file name and names a file that exists: how data
# reached through a project's own macros (`\\irpanel{ir/plain/x.csv}`) is found.
PATH_TOKEN_RE = re.compile(r"(?<![\w/.\\:-])((?:[\w.-]+/)*[\w.-]+\.[A-Za-z0-9]{1,5})(?![\w/-])")
REFERENCE_EXTENSIONS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".svg", ".tex", ".csv")
# What a stored file is read for in turn (the files it points at): LaTeX, Markdown, data lists.
SCANNED_SUFFIXES = (".tex", ".sty", ".cls", ".def", ".cfg", ".md", ".markdown", ".csv", ".tsv", ".txt", ".dat", ".lua")


def attached_bundle_mode(md_path: Path, metadata_files: list[Path], is_pdf: bool) -> str | None:
    """The bundle a source is attached with. Said (--bundle, --no-bundle, pdfmd-options.bundle): that. Not
    said: "sources" (v3.28.15: a restored report builds again, which needed `bundle: referenced` before and the
    images with it), for a PDF and, since v3.33.64, for a Markdown output (--keep-source) as well, which had none:
    the files the text and its preamble `\\input` come back with it. ``is_pdf`` no longer changes the answer; the
    pictures do differ: a PDF holds them, a Markdown file stores them only with a bundle that takes them (`referenced`,
    `all`)."""
    if core.BUNDLE_CLI is not None or core.first_pdfmd_option(md_path, metadata_files, "bundle") is not None:
        return core.resolve_bundle(md_path, metadata_files)
    return "sources"


def layout_path(base: Path, item: Path) -> str:
    """Where ``item`` (a metadata file, preamble or filter pdfmd found) sits
    relative to the document's folder ``base``. Discovery may hand back the file
    a symlink points to, outside the folder; then the name it has in the folder
    itself (beside the document or in `metadata/`) is the layout."""
    inside = core.relative_posix(base, item)
    if not inside.startswith(".."):
        return inside
    for folder in (base, base / core.ACCESSORY_DIRNAME):
        candidate = folder / item.name
        try:
            if candidate.exists() and candidate.resolve() == item.resolve():
                return core.relative_posix(base, candidate)
        except OSError:
            pass
    return inside


def reference_path(base: Path, name: str) -> Path | None:
    """Follow a written reference before collapsing parent steps."""
    written = base / name
    try:
        if not written.is_file():
            return None
        normalised = Path(os.path.abspath(written))
        if ".." in written.parts:
            actual = written.resolve(strict=True)
            if actual != normalised.resolve():
                folder = base.resolve()
                return base / actual.relative_to(folder) if actual.is_relative_to(folder) else actual
        return normalised
    except (OSError, RuntimeError, ValueError):
        return None


def referenced_images(text: str, base: Path, latex: bool = False, *, allow_reference=None) -> list[Path]:
    """Files the text points at as images (local, existing), in order: Markdown
    `![](...)` and `<img>`, and raw LaTeX `\\includegraphics{...}` (in a Markdown file's
    raw blocks, or in ``latex`` text such as a preamble)."""
    from pdfmd_tex.references import markdown_tex

    visible = core.strip_tex_comments(text) if latex else markdown_tex(text)
    return _referenced_images(visible, base, latex, allow_reference=allow_reference)


def _referenced_images(visible: str, base: Path, latex: bool, *, allow_reference=None) -> list[Path]:
    from pdfmd_base.markdown import image_reference_targets
    from pdfmd_images.extension import pictures_named

    found: list[Path] = []
    targets = []
    if not latex:
        targets = [(match.start(), match.group(1) or match.group(2) or "", False)
                   for match in core.IMAGE_REF_RE.finditer(visible)]
        targets.extend((position, target, True) for position, _, _, target in image_reference_targets(visible))
    for _, target, definition in sorted(targets):
        target = target.split("#")[0].split("?")[0]
        if not target or "://" in target or target.startswith(("data:", "mailto:")):
            continue
        target = urllib.parse.unquote(target)
        if definition and allow_reference is not None and not allow_reference(base / target):
            continue
        path = reference_path(base, target)
        if path is not None:
            paths = [path]
        elif target.endswith(("/", "\\")):         # a folder, as in image_extension.lua
            paths = []
        else:                            # `![b](pic)` for pic.png
            paths = [reference_path(base, os.path.relpath(picture, base)) for picture in pictures_named(base / target)
                     if not definition or allow_reference is None or allow_reference(picture)]
        found.extend(dict.fromkeys(item for item in paths if item is not None and item not in found))
    for match in core.GRAPHIC_RE.finditer(visible):
        target = urllib.parse.unquote(match.group(1).strip())
        if not target or "://" in target or "\\" in target:
            continue
        for extension in ("", ".png", ".jpg", ".jpeg", ".pdf", ".svg"):
            path = reference_path(base, target + extension)
            if path is not None:
                if path not in found:
                    found.append(path)
                break
    return found


# LaTeX files that live in the user's own TeX tree (texmf-home, texmf-local), not in the
# TeX distribution: what `\input{chemicals}` or `\usepackage{mystyle}` finds anywhere on the
# machine and nowhere else. The distribution's packages need no carrying; these are what a
# rebuild on another machine misses.
PACKAGE_RE = re.compile(r"\\(?:usepackage|RequirePackage(?:WithOptions)?)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
CLASS_RE = re.compile(r"\\(?:documentclass|LoadClass(?:WithOptions)?)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
TEX_INPUT_RE = re.compile(r"\\(?:input|include|InputIfFileExists)\s*\{([^}]+)\}")
PROVIDES_RE = re.compile(r"\\Provides(?:Package|Class|File)\s*\{[^}]*\}\s*\[([^\]]*)\]")
GRAPHIC_SUFFIXES = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg")
# Files "sources" mode (v3.28.15) never stores: the PDF holds the pictures, and --restore takes them out of it
BUNDLE_IMAGE_SUFFIXES = GRAPHIC_SUFFIXES + (".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".avif")
TEX_SOURCE_SUFFIXES = (".tex", ".sty", ".cls", ".def", ".cfg", ".clo", ".ltx", ".bbx", ".cbx")
TEX_TREE_SCAN_LIMIT = 200


@lru_cache(maxsize=None)
def tex_distribution_roots() -> tuple[Path, ...]:
    kpsewhich = core.which("kpsewhich")
    roots: list[Path] = []
    if kpsewhich:
        for variable in ("TEXMFDIST", "TEXMFMAIN", "TEXMFSYSVAR", "TEXMFSYSCONFIG"):
            try:
                value = subprocess.run([kpsewhich, "-var-value", variable], capture_output=True, encoding="utf-8", errors="replace",
                                       timeout=30).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                continue
            roots.extend(Path(item).resolve() for item in value.split(os.pathsep) if item)
    return tuple(roots)


GRAPHIC_ARGUMENT_RE = re.compile(r"\\(?:includegraphics|includepdf)\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")
MACRO_VALUE_RE = re.compile(r"\\(?:(?:re|provide)?newcommand\*?\s*\{\\([A-Za-z@]+)\}|def\\([A-Za-z@]+))\s*(?:\[\d\])?\s*\{([A-Za-z0-9][\w.-]{1,60})\}")


def graphic_names_in(text: str) -> list[str]:
    """The file names a package's text hands to \\includegraphics through a macro: the values the macros that sit in an
    \\includegraphics argument are given by `\\(re)newcommand{\\LogoFile}{nu-logo}` (v3.28.38; before, any braced word of
    the text that was also the name of a graphic on the TeX tree counted: a `titlepage` option was a `titlepage.pdf`)."""
    macros = {name for argument in GRAPHIC_ARGUMENT_RE.findall(text) for name in re.findall(r"\\([A-Za-z@]+)", argument)}
    values: dict[str, None] = {}
    for first, second, value in MACRO_VALUE_RE.findall(text):
        if (first or second) in macros and "." not in value:
            values[value] = None
    return list(values)


def graphics_named_in(text: str, folders: tuple[Path, ...] = ()) -> tuple[Path, ...]:
    """Graphics of the user's own TeX tree that a package's text names without `\\includegraphics`
    next to the name (`\\newcommand{\\LogoFile}{nu-logo}` ... `\\includegraphics{\\LogoFile}`): the names
    graphic_names_in finds, looked up with a graphic's extension, in ``folders`` (where a stored package sits, in a
    restored source) and in one kpsewhich call."""
    words = sorted(graphic_names_in(text))[:3000]
    local = [(folder / (word + suffix)).resolve() for folder in folders for word in words for suffix in GRAPHIC_SUFFIXES
             if (folder / (word + suffix)).is_file()]
    return tuple(dict.fromkeys([*local, *tex_tree_graphics(tuple(words))]))


@lru_cache(maxsize=None)
def tex_tree_graphics(words: tuple[str, ...]) -> tuple[Path, ...]:
    kpsewhich = core.which("kpsewhich")
    if not kpsewhich or not words:
        return ()
    names = [word + suffix for word in words for suffix in GRAPHIC_SUFFIXES]
    try:
        out = subprocess.run([kpsewhich, *names], capture_output=True, encoding="utf-8", errors="replace", timeout=60,
                             cwd=tempfile.gettempdir()).stdout.split("\n")
    except (OSError, subprocess.SubprocessError):
        return ()
    found = []
    for line in out:
        path = Path(line.strip()).resolve() if line.strip() else None
        if path and path.is_file() and not any(path.is_relative_to(root) for root in tex_distribution_roots()):
            found.append(path)
    return tuple(dict.fromkeys(found))


@lru_cache(maxsize=None)
def find_in_tex_tree(name: str) -> Path | None:
    """The file ``name`` as kpsewhich finds it in a TeX tree of the user's own (not the
    distribution's, not the current folder), or None."""
    kpsewhich = core.which("kpsewhich")
    if not kpsewhich:
        return None
    try:
        found = subprocess.run([kpsewhich, name], capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                               cwd=tempfile.gettempdir()).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not found:
        return None
    path = Path(found).resolve()
    if not path.is_file() or any(path.is_relative_to(root) for root in tex_distribution_roots()):
        return None
    return path


def tex_names(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """(kind, kpsewhich candidates) for each package, class and \\input a LaTeX text names."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for regex, kind, suffix in ((PACKAGE_RE, "package", ".sty"), (CLASS_RE, "class", ".cls")):
        for match in regex.finditer(text):
            for name in match.group(1).split(","):
                name = name.strip()
                if name:
                    found.append((kind, (name if name.endswith(suffix) else name + suffix,)))
    for match in TEX_INPUT_RE.finditer(text):
        name = match.group(1).strip()
        if name and "\\" not in name:
            found.append(("input", (name, name + ".tex") if not Path(name).suffix else (name,)))
    for match in core.GRAPHIC_RE.finditer(text):
        name = match.group(1).strip()
        if name and "\\" not in name and "://" not in name:
            found.append(("graphic", (name,) if name.lower().endswith(GRAPHIC_SUFFIXES)
                          else tuple(name + suffix for suffix in GRAPHIC_SUFFIXES)))
    return found


def referenced_kit_resources(document, parts, metadata_files, preambles, header, kits, *, exclude=None):
    """The resource files named by the source and its literal TeX dependencies."""
    from pdfmd_images import find_references
    from pdfmd_tex.references import REFERENCE, markdown_tex

    pending = [(item, False) for item in (document, *parts)] + [(item, True) for item in preambles]
    names = []
    seen = set()
    selected = {}

    def tex_files(text):
        names.extend(candidates for _, candidates in tex_names(text))
        names.extend((match["name"].strip(),) for match in REFERENCE.finditer(text)
                     if match["command"] and match["command"] not in ("input", "InputIfFileExists", "includegraphics",
                                                                      "includegraphics*"))

    tex_files(core.strip_tex_comments(header))
    while pending or names:
        while pending:
            path, latex = pending.pop()
            if path in seen or (exclude is not None and exclude(path)):
                continue
            seen.add(path)
            text = core.read_text_best_effort(path)
            if not latex:
                text = core.block_comment_source(text, path, metadata_files)
                names.extend((urllib.parse.unquote(reference.path.split("#", 1)[0].split("?", 1)[0]),)
                             for reference in find_references(text) if reference.kind == "markdown")
                names.extend((urllib.parse.unquote(match.group(2).split("#", 1)[0].split("?", 1)[0]),)
                             for match in core.IMAGE_REF_RE.finditer(core.strip_markdown_comments(text))
                             if match.group(2))
            tex_files(core.strip_tex_comments(text) if latex else markdown_tex(text))
        for variants in dict.fromkeys(names):
            if not all(len(Path(name).parts) == 1 and not Path(name).is_absolute() and name != ".."
                       and not name.startswith(("data:", "mailto:")) for name in variants):
                continue
            path = core.deferred("pdfmd_kitset", "find_resource")(document, variants, metadata_files, kits=kits)
            if path is None or (exclude is not None and exclude(path)):
                continue
            owner = core.deferred("pdfmd_kitset", "resource_shelf")(path, kits)
            if owner is not None:
                selected.setdefault(path, owner[0])
            if path not in seen and path.suffix.lower() in TEX_SOURCE_SUFFIXES:
                pending.append((path, True))
        names.clear()
    return [(owner, path) for path, owner in selected.items()]


def tex_tree_dependencies(sources: list[Path], extra_texts: list[str], base: Path,
                          include_local: bool = False, *, provided=()) -> list[dict]:
    """The files of the user's own TeX tree that the LaTeX ``sources`` (and ``extra_texts``,
    e.g. a front matter header-includes) pull in, and those they pull in, as
    {name, kind, path, version, sha256}: `name` is the file name a rebuild looks for. ``include_local``: a package or class
    that sits in the document's own folder counts too ("local": True, `name` its path from ``base``): a source that was
    restored with its package must keep it when it is attached again (v3.28.38)."""
    deps: list[dict] = []
    seen: set[Path] = set()
    queue: list[tuple[Path | None, str]] = []
    for source in sources:
        try:
            queue.append((source, source.read_text(encoding="utf-8-sig", errors="replace")))
        except OSError:
            continue
    queue.extend((None, text) for text in extra_texts)
    scanned = 0
    while queue and scanned < TEX_TREE_SCAN_LIMIT:
        origin, text = queue.pop(0)
        scanned += 1
        for kind, candidates in tex_names(text):
            if any(candidate in provided for candidate in candidates):
                continue
            local = next(((folder / candidate) for candidate in candidates
                          for folder in ([origin.parent] if origin else []) + [base] if (folder / candidate).is_file()), None)
            if local is not None and not (include_local and kind in ("package", "class", "input")):
                continue                                   # in the document's own folders: the folder's business
            hit = (Path(os.path.abspath(local)) if local is not None else
                   next((found for found in (find_in_tex_tree(candidate) for candidate in candidates) if found), None))
            if hit is None or hit in seen:
                continue
            if local is not None and hit.is_relative_to(base) and not bundle_member_allowed(hit, base):
                continue
            seen.add(hit)
            try:
                content = hit.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            provides = PROVIDES_RE.search(content[:20000])
            is_local = local is not None
            deps.append({"name": core.relative_posix(base, hit) if is_local else hit.name, "kind": kind, "path": hit,
                         "version": " ".join(provides.group(1).split()) if provides else None,
                         "sha256": hashlib.sha256(hit.read_bytes()).hexdigest(), **({"local": True} if is_local else {})})
            if hit.suffix.lower() in TEX_SOURCE_SUFFIXES:
                queue.append((hit, content))
                if kind in ("package", "class"):
                    for graphic in graphics_named_in(content, (hit.parent,) if is_local else ()):
                        if is_local and graphic.is_relative_to(base) and not bundle_member_allowed(graphic, base):
                            continue
                        if graphic not in seen:
                            seen.add(graphic)
                            graphic_local = is_local and graphic.is_relative_to(base)
                            deps.append({"name": core.relative_posix(base, graphic) if graphic_local else graphic.name,
                                         "kind": "graphic", "path": graphic, "version": None,
                                         "sha256": hashlib.sha256(graphic.read_bytes()).hexdigest(),
                                         **({"local": True} if graphic_local else {})})
    return deps


def package_companions(deps: list[dict], base: Path) -> list[dict]:
    """The file that belongs beside a stored package and tells pdfmd about it (v3.28.38): `<package>-pdfmd.yaml` (its
    title-page keys, picture-cache names ...), as a dep of kind "companion". Without it a rebuilt source loses what the
    package asks pdfmd for. Its Lua filter is not stored here: one the build applied is embedded in the source already, and
    one it did not apply (a pre-lab does not) must not start to be applied by a rebuild. Its Word profile is for another
    output."""
    found: list[dict] = []
    for dep in deps:
        if dep["kind"] not in ("package", "class"):
            continue
        folder, stem = dep["path"].parent if dep.get("local") else dep["path"].resolve().parent, dep["path"].stem
        for place in core.package_places(folder):
            for name in (f"{stem}-pdfmd.yaml",):
                candidate = place / name
                local = Path(os.path.abspath(candidate)).is_relative_to(Path(os.path.abspath(base)))
                stored = core.relative_posix(base, candidate) if local else name
                if (candidate.is_file() and candidate.stat().st_size <= 2 * 1024 * 1024
                        and (not local or bundle_member_allowed(candidate, base))
                        and not any(item["name"] == stored for item in found)):
                    found.append({"name": stored, "kind": "companion", "path": candidate, "version": None,
                                  "sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
                                  **({"local": True} if local else {})})
    return found


def bundle_reach(base: Path) -> Path | None:
    """How far above the document's folder a source may keep files (v3.28.38): two folders up at most, never the home folder
    or a folder above it (a pre-lab's `../schemes/x.tex`, `../ir/x.csv` are siblings of its folder; --restore puts the folder
    back under the same sibling layout). None when there is no such folder."""
    home = Path.home().resolve()
    reach = None
    for parent in list(base.parents)[:2]:
        if len(parent.parts) < 3 or parent.resolve() == home or home.is_relative_to(parent.resolve()):
            break
        reach = parent
    return reach


def bundle_member_allowed(path: Path, root: Path) -> bool:
    """Compare the actual target to the local collection root before reading."""
    try:
        if path.resolve(strict=True).is_relative_to(root.resolve(strict=True)):
            return True
        reason = "resolves outside the collection folder"
    except (OSError, RuntimeError, ValueError):
        reason = "could not be resolved inside the collection folder"
    from pdfmd_config.limits import _first_report

    if _first_report(root, "bundle-link", str(path.absolute())):
        emit("note", "bundle-link-outside",
             f"NOTE  bundle: {core.display_path(path)} {reason} and was skipped.",
             file=sys.stderr, source=path)
    return False


def _attachment_contains(root: Path, path: Path) -> bool:
    """Keep both the recorded path and its referent within the attachment root."""
    try:
        return path.is_relative_to(root) and path.resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


@limits_scope()
def bundle_files(md_path: Path, parts: list[Path], preamble_files: list[Path] | None, mode: str,
                 represented: set[Path], output: Path, data_names: list[str],
                 base: Path | None = None, pictures: list[Path] | None = None,
                 reach: Path | None = None, metadata_files=()) -> tuple[list[Path], list[str]]:
    """The files to store beside the source (the source carries the Markdown,
    metadata, preamble, filters, bibliography and CSL itself): the images and data
    the text and the preamble point at, and what the text files among them point at
    in turn ("referenced"), the same without the images ("sources": the PDF holds
    those; the ones inside the folder go to ``pictures``), or every file in the
    document's folder that is not output or housekeeping ("all"). Returns (files
    inside the folder, names of referenced files outside it)."""
    base = Path(os.path.abspath(base or md_path.parent))
    found: list[Path] = []
    outside: list[str] = []
    outside_images: set[Path] = set()
    from pdfmd_excerpts.discovery import private_paths
    from pdfmd_tex.references import markdown_tex
    private = private_paths([md_path, *parts], metadata_files)

    def add(path: Path) -> bool:
        path = Path(os.path.abspath(path))
        if path in represented or path == Path(os.path.abspath(output)) or path in found:
            return False
        root = base if path.is_relative_to(base) else reach if reach is not None and path.is_relative_to(reach) else None
        if (root is not None and not bundle_member_allowed(path, root)) or private.contains(path):
            return False
        root = base if path.is_relative_to(base) else reach
        if path in outside_images or root is None or not _attachment_contains(root, path):
            outside.append(str(path))
            return False
        if mode == "sources" and path.suffix.lower() in BUNDLE_IMAGE_SUFFIXES:
            if pictures is not None and path not in pictures and path.is_relative_to(base):
                pictures.append(path)
            return False
        if path.name in data_names and path.suffix.lower() in (".bib", ".csl", ".bibtex"):
            return False                                 # already embedded in the source
        found.append(path)
        return True

    if mode == "all":
        for folder, directories, names in os.walk(base):
            directories[:] = sorted(item for item in directories
                                    if not item.startswith(".") and item not in core.BUNDLE_SKIP_DIRS
                                    and not item.endswith((core.RESTORED_SUFFIX, core.UNPACKED_SUFFIX)))
            for name in sorted(names):
                full = Path(folder) / name
                if (name.startswith(".") or name.lower().endswith(BUNDLE_SKIP_SUFFIXES)
                        or full.is_symlink() and not full.exists()):
                    continue
                add(full)
        return found, outside
    # Each file taken is read in turn for the files it points at: a figure's .tex that
    # \inputs its raw data, a CSV a macro opens (to a depth no document needs).
    queue: list[Path] = [md_path, *parts, *(preamble_files or [])]
    scanned: set[Path] = set()
    while queue and len(scanned) < 400:
        source = queue.pop(0)
        if Path(os.path.abspath(source)) in scanned:
            continue
        scanned.add(Path(os.path.abspath(source)))
        deeper = source not in (md_path, *parts, *(preamble_files or []))
        if deeper and (source.suffix.lower() not in SCANNED_SUFFIXES or source.stat().st_size > 2 * 1024 * 1024):
            continue
        try:
            text = source.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        suffix = source.suffix.lower()
        latex = suffix in TEX_SOURCE_SUFFIXES
        if suffix in core.MARKDOWN_LIKE_SUFFIXES:
            text = core.block_comment_source(text, source, metadata_files)
            visible = markdown_tex(text)
        else:
            visible = core.strip_tex_comments(text) if latex else text
        hits: list[Path] = []
        for image in _referenced_images(visible, source.parent, latex):
            if not _attachment_contains(base, image):
                outside_images.add(image)
            hits.append(image)
        for token in dict.fromkeys(PATH_TOKEN_RE.findall(visible)):
            for folder in (source.parent, base):
                if (candidate := reference_path(folder, token)) is not None:
                    hits.append(candidate)
                    break
        graphic = core.GRAPHIC_RE
        for pattern in (graphic, *RAW_REFERENCE_RES):
            for match in pattern.finditer(visible):
                target = urllib.parse.unquote(match.group(1).strip())
                if not target or "://" in target:
                    continue
                for folder in (source.parent, base):
                    hit = next((candidate
                                for extension in REFERENCE_EXTENSIONS
                                if (candidate := reference_path(folder, target + extension)) is not None), None)
                    if hit is not None:
                        if pattern is graphic and not _attachment_contains(base, hit):
                            outside_images.add(hit)
                        hits.append(hit)
                        break
        for hit in dict.fromkeys(hits):
            if add(hit):
                queue.append(hit)
    return found, outside


class _ImageManifest:
    """Hash each recorded picture once, within the bundle size limit."""

    def __init__(self, limit: int):
        self.entries: list[dict] = []
        self.seen: set[str] = set()
        self.remaining = limit

    def add(self, image: Path, base: Path) -> None:
        name = core.relative_posix(base, image)
        if name in self.seen:
            return
        self.seen.add(name)
        with image.open("rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            if size > self.remaining:
                emit("warning", "bundle-size",
                     f"WARN  bundle: {name} exceeds the remaining bundle-max-mb image budget; "
                     "its manifest entry was omitted", file=sys.stderr)
                return
            digest = hashlib.sha256()
            remaining = size
            while remaining:
                chunk = handle.read(min(remaining, 64 * 1024))
                if not chunk:
                    break
                digest.update(chunk)
                remaining -= len(chunk)
                self.remaining -= len(chunk)
        self.entries.append({"path": name, "sha256": digest.hexdigest(), "size": size - remaining})


def attachment_manifest(md_path: Path, parts: list[Path], plan: "core.EmbedPlan | None",
                        merged: str, stripped: frozenset[str], chunks: list[dict],
                        base: Path | None = None, report: bool = False, excerpt_state=None, *,
                        images: _ImageManifest | None = None) -> dict:
    base = Path(os.path.abspath(base or md_path.parent))
    layout: list[dict] = []
    kits = core.deferred("pdfmd_kitset", "resource_kits")(md_path, plan.metadata_files, plan.no_auto) if plan else []

    def path_for(item):
        return (item.name if kits and core.deferred("pdfmd_kitset", "resource_shelf")(item, kits)
                else layout_path(base, item))

    if plan is not None:
        for kind, paths in (("metadata", plan.metadata_files), ("preamble", plan.preamble_files),
                            ("lua", plan.lua_filters)):
            if kind in plan.kinds:
                # global: pdfmd's global metadata (pdfmd --setup), which --restore leaves to the machine (v3.28.13).
                # Its path relative to the document told how deep the folder was, and from outside the home
                # folder it held the user's name: a neutral one now (`..`, so no restore writes it anywhere)
                layout.extend({"kind": kind, "path": GLOBAL_LAYOUT_PATH, "global": True}
                              if kind == "metadata" and core.is_global_metadata(item)
                              else {"kind": kind, "path": path_for(item)}
                              for item in paths)
        if "hst" in plan.kinds and plan.hst_file is not None:
            layout.append({"kind": "hst", "path": core.relative_posix(base, plan.hst_file)})
    if images is None:
        images = _ImageManifest(core.bundle_limit_bytes(md_path, plan.metadata_files if plan else []))
    outside = set()
    for source, latex in [(item, False) for item in (md_path, *parts)] + [
            (item, True) for item in (plan.preamble_files if plan else [])]:
        text = source.read_text(encoding="utf-8-sig")
        if not latex:
            text = core.block_comment_source(text, source, plan.metadata_files if plan else ())
        for image in referenced_images(text, source.parent if not latex else base, latex):
            if not _attachment_contains(base, image):
                outside.add(image.name)
                continue
            if not bundle_member_allowed(image, base):
                continue
            images.add(image, base)
    metadata_texts: dict[str, str] = {}
    if plan is not None and "metadata" in plan.kinds and "metadata" not in stripped:
        for item in plan.metadata_files:
            if core.is_global_metadata(item):
                continue
            try:
                text = item.read_text(encoding="utf-8-sig")
                if excerpt_state is not None:
                    from pdfmd_excerpts.detach import rewrite_metadata
                    text = rewrite_metadata(text, md_path, plan.metadata_files, excerpt_state)
                metadata_texts[path_for(item)] = text
            except (OSError, UnicodeDecodeError):
                pass
    front_text = None
    if "metadata" not in stripped:             # the document's own front matter, as written (comments, quoting)
        try:
            found_front = FRONT_MATTER_RE.match(md_path.read_text(encoding="utf-8-sig"))
            front_text = found_front.group(0) if found_front else None
            if front_text and excerpt_state is not None:
                from pdfmd_excerpts.detach import rewrite
                front_text = rewrite(front_text, md_path, list(plan.metadata_files) if plan else [], excerpt_state)[0]
        except (OSError, UnicodeDecodeError):
            pass
    return {"format": ATTACH_FORMAT_PLAIN, "pdfmd": core.PDFMD_VERSION, "kind": "source",
            "mode": "report" if report else "document",
            "parts": (core.parts_setting(md_path, list(plan.metadata_files) if plan else []) if parts and not report else None),
            "name": core.relative_posix(base, md_path), "source": core.ATTACH_SOURCE, "sha256": core.sha256_text(merged),
            "comments_stripped": sorted(stripped), "no_auto": core.frontmatter_no_auto(md_path), "chunks": chunks,
            "bibliography": list(plan.bib_report) if plan else [],
            **({"csl_left": list(plan.csl_left)} if plan is not None and plan.csl_left else {}),
            **({"resource_data": dict.fromkeys(plan.resource_data, True)} if plan is not None and plan.resource_data else {}),
            "layout": layout, "data_files": [block["path"] or block["name"] for block in
                                             core.parse_embedded_blocks(merged, kinds={"bibliography", "csl"})],
            "images": images.entries, **({"outside": sorted(outside)} if outside else {}),
            **({"metadata_texts": metadata_texts} if metadata_texts else {}),
            **({"front_matter_text": front_text} if front_text else {})}


def held_comments_note(manifest: dict, merged: str, *, parsed_blocks=None) -> str:
    """`comments_note` for the kinds of source the attached text holds (v3.33.48). The manifest's `comments_stripped` is the
    policy, every kind for --strip-comments; the note names only what is there: the Markdown always, the metadata when there is
    front matter or a metadata file, a preamble file, and the bibliography and CSL the text carries as blocks."""
    stripped = manifest.get("comments_stripped")
    if not isinstance(stripped, list):
        return core.comments_note(manifest)
    layout = {item.get("kind") for item in manifest.get("layout") or []}
    if parsed_blocks is None:
        parsed_blocks = core.parse_embedded_blocks(merged, kinds={"bibliography", "csl"})
    blocks = {block["type"] for block in parsed_blocks}
    held = {"markdown", *(kind for kind in ("bibliography", "csl") if kind in blocks)}
    if "metadata" in layout or any(chunk.get("front_matter") for chunk in manifest.get("chunks") or []):
        held.add("metadata")
    if "preamble" in layout:
        held.add("preamble")
    return core.comments_note({**manifest, "comments_stripped": [kind for kind in stripped if kind in held]})


def attached_source(md_path: Path, parts: list[Path], metadata_files: list[Path],
                    preamble_files: list[Path] | None, no_auto: list[str] | None,
                    strip: frozenset[str], prune_bibliography: bool = True,
                    report: bool = False, base: Path | None = None, with_csl: bool = False,
                    named_reader=None, pandoc_options=(), *, keep_excerpt_markers=False,
                    images: _ImageManifest | None = None) -> tuple[str, dict]:
    """The text to attach (the assembled file with everything embedded) and its manifest.
    ``report``: the files are the chapters of a -r/--report build, each keeping its own front matter."""
    plan = core.make_embed_plan(md_path, metadata_files, preamble_files, no_auto,
                           core.EmbedRequest(frozenset(core.EMBED_KINDS + (("csl",) if with_csl else ())), None, False))
    plan.bib_prune = prune_bibliography
    plan.resource_data = []
    plan.resource_arguments = pandoc_options
    base = base or md_path.parent
    chunks: list[dict] = []
    from pdfmd_excerpts.detach import rewrite
    from pdfmd_excerpts.resolution import prepare
    excerpt_state = prepare([md_path, *parts], metadata_files, pandoc_options, no_auto, named_reader=named_reader)
    for index, source in enumerate([md_path, *parts]):
        raw = core.strip_location_markers(source.read_text(encoding="utf-8-sig"))
        text = core.strip_part_front_matter(raw) if index and not report else raw
        head = raw[:len(raw) - len(text)] if index and raw.endswith(text) else ""
        if "hidden" in strip:
            text = core.deferred("pdfmd_filters.hidden", "strip_hidden")(text)
        if "markdown" in strip:
            text = core.strip_markdown_comments(text)
        if excerpt_state is not None and not keep_excerpt_markers:
            text = rewrite(text, md_path, metadata_files, excerpt_state)[0]
            head = rewrite(head, md_path, metadata_files, excerpt_state)[0]
        chunk = text.rstrip("\n") + "\n"
        front = FRONT_MATTER_RE.match(chunk) if not index else None
        body = chunk[front.end():] if front else chunk
        # The assembled text normalises the blank lines at a boundary, so a chunk
        # is found again by its content: how many blank lines led it, then its lines.
        content = body.lstrip("\n")
        chunks.append({"path": core.relative_posix(base, source), "head": head,
                       "lead": len(body) - len(content), "lines": len(content.splitlines()),
                       "sha256": core.sha256_text(content), "front_matter": bool(front)})
    merged = core.assemble_markdown_text([md_path, *parts], bool(parts) and not report, plan, False, strip,
                                        excerpt_state, metadata_files, keep_excerpt_markers=keep_excerpt_markers)
    return merged, attachment_manifest(md_path, parts, plan, merged, strip, chunks, base, report,
                                       None if keep_excerpt_markers else excerpt_state, images=images)


def resolve_bibliography_pruning(md_path: Path, metadata_files: list[Path]) -> bool:
    """Whether the attached bibliography keeps only the entries the text cites: the command line
    (--attach-bibliography used|all), else `pdfmd-options.attach-bibliography`, else yes."""
    value = core.BIB_ATTACH_CLI or core.first_pdfmd_option(md_path, metadata_files, "attach-bibliography", "attach-bib")
    return str(value).strip().casefold() not in {"all", "false", "no", "off", "whole", "full"}


def resolve_csl_attach(md_path: Path, metadata_files: list[Path]) -> bool:
    """Whether the attached source carries the citation style the metadata names: the command line (--attach-csl), else
    `pdfmd-options.attach-csl`, else no (v3.28.36: a style is 10-90 KB, and the global metadata sets one for every document)."""
    if core.CSL_ATTACH_CLI is not None:
        return core.CSL_ATTACH_CLI
    return bool(core.option_flag(core.first_pdfmd_option(md_path, metadata_files, "attach-csl")))


def add_deflated_attachment(writer: "pypdf.PdfWriter", name: str, data: bytes):
    """Embed ``data`` as ``name`` and return its stream; deflated, as any other stream in the PDF."""
    from pypdf.generic import DictionaryObject, NameObject, NumberObject
    embedded = writer.add_attachment(name, data)._embedded_file
    if len(data) > 256:
        embedded.set_data(zlib.compress(data, 9))
        embedded[NameObject("/Filter")] = NameObject("/FlateDecode")
        embedded[NameObject("/Params")] = DictionaryObject({NameObject("/Size"): NumberObject(len(data))})
    return embedded


def write_pdf_attachments(pdf_path: Path, files: dict[str, bytes]) -> None:
    """Add ``files`` to ``pdf_path`` as attachments, in place (written beside it,
    then moved over it, so a failure leaves the PDF as it was)."""
    pypdf_logger = logging.getLogger("pypdf")
    previous_level = pypdf_logger.level
    pypdf_logger.setLevel(logging.ERROR)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            writer = core.deferred("pdfmd_polish.info", "clone_pdf")(pdf_path)      # the whole document: properties, bookmarks, files
            for name, data in files.items():
                add_deflated_attachment(writer, name, data)
            core.atomic_write_pdf(writer, pdf_path)
    finally:
        pypdf_logger.setLevel(previous_level)


def read_pdf_attachments(pdf_path: Path, *, check_bytes=None, check_sizes=None) -> dict[str, bytes]:
    pypdf_logger = logging.getLogger("pypdf")
    previous_level = pypdf_logger.level
    pypdf_logger.setLevel(logging.ERROR)
    try:
        with warnings.catch_warnings(), pdf_path.open("rb") as stream:
            warnings.simplefilter("ignore")
            reader = core.pypdf.PdfReader(stream)
            if check_sizes is not None:
                check_sizes(entry.size for entry in getattr(reader, "attachment_list", ()))
            files = {}
            for name, items in reader.attachments.items():
                if items:
                    if check_bytes is not None:
                        check_bytes(items)
                    files[name] = b"".join(items) if len(items) > 1 else items[0]
            return files
    finally:
        pypdf_logger.setLevel(previous_level)


def pdf_carries_excerpts(source: Path | io.BytesIO) -> bool:
    """Check attachment names, following PDFs carried inside previous bundles."""
    if core.pypdf is None:
        return False
    from .options import ATTACH_EXCERPTS

    try:
        attachments = core.pypdf.PdfReader(source).attachments
        if any(PurePosixPath(name).name.casefold() == ATTACH_EXCERPTS for name in attachments):
            return True
        return any(pdf_carries_excerpts(io.BytesIO(data)) for name in attachments if name.lower().endswith(".pdf")
                   for data in attachments[name])
    except Exception:  # noqa: BLE001 -- unrecognised or unreadable PDFs may still be ordinary bundle files
        return False


FONT_KEYS = ("mainfont", "sansfont", "monofont", "mathfont", "CJKmainfont", "CJKsansfont", "CJKmonofont")


def resolve_bundle_packages(md_path: Path, metadata_files: list[Path]) -> bool:
    """Whether the TeX packages and classes of the user's own tree that a preamble loads are
    stored too: --bundle-packages, else `pdfmd-options.bundle-packages`."""
    if core.BUNDLE_PACKAGES_CLI is not None:
        return core.BUNDLE_PACKAGES_CLI
    return bool(core.option_flag(core.first_pdfmd_option(md_path, metadata_files, "bundle-packages")))


def attachment_requirements(merged: str, deps: list[dict], stored: set[str], pdf_path: Path | None) -> dict:
    """What a rebuild needs that the PDF does not carry: the user's own TeX files (name,
    version, whether stored), the fonts the metadata names, the tools that made it."""
    front = core.front_matter_dict(merged)
    producer = None
    try:
        info = core.pypdf.PdfReader(pdf_path).metadata if pdf_path is not None and core.pypdf is not None else None
        producer = str(info.get("/Producer") or info.get("/Creator") or "") or None if info else None
    except Exception:  # noqa: BLE001 -- a hint only
        pass
    fonts = []
    for key in FONT_KEYS:
        value = front.get(key)
        if isinstance(value, str) and value not in fonts:
            fonts.append(value)
    texlive = None
    if core.which("kpsewhich"):
        try:
            texlive = subprocess.run(["kpsewhich", "--version"], capture_output=True, encoding="utf-8", errors="replace",
                                     timeout=30).stdout.splitlines()[0].strip() or None
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
    return {"pdfmd": core.PDFMD_VERSION, "pandoc": ".".join(map(str, core.pandoc_version())) or None,
            "producer": producer, "texlive": texlive,
            "created": datetime.now().astimezone().isoformat(timespec="seconds"),
            "platform": f"{platform.system()} {platform.machine()}", "fonts": fonts,
            "tex": [{"name": dep["name"], "kind": dep["kind"], "version": dep["version"],
                     "sha256": dep["sha256"], "stored": dep["name"] in stored} for dep in deps]}


def csv_block_files(merged: str, base: Path, exclude) -> dict[str, bytes]:
    """The files the `.csv` blocks of the attached text read (`file="tables/x.csv"`), as {path relative to the
    document's folder: bytes}: the ones that exist inside the folder and are small."""
    try:
        import pdfmd_tables
    except ImportError:
        return {}
    found: dict[str, bytes] = {}
    for block in pdfmd_tables.find_csv_blocks(merged):
        name = block.attributes.get("file")
        if not name or "://" in name or Path(name).is_absolute():
            continue
        path = Path(os.path.abspath(base / name))
        try:
            path.relative_to(Path(os.path.abspath(base)))
        except ValueError:
            continue
        if path.is_file() and bundle_member_allowed(path, base) and path.stat().st_size <= 5 * 1024 * 1024 and not exclude(path):
            found[core.relative_posix(base, path)] = path.read_bytes()
    return found


def strip_bundled_file(name: str, data: bytes, strip: frozenset[str], detach_markers) -> bytes:
    """Apply the bundle's policy to additional files of known comment kinds."""
    suffix = Path(name).suffix.lower()
    if suffix in (".md", ".markdown", ".qmd"):
        kinds = strip & {"markdown", "hidden", "excerpts"}
    elif suffix in TEX_SOURCE_SUFFIXES:
        kinds = strip & {"preamble"}
    elif suffix in (".bib", ".bibtex"):
        kinds = strip & {"bibliography"}
    elif suffix == ".csl":
        kinds = strip & {"csl"}
    else:
        return data
    if not kinds:
        return data
    try:
        original = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data
    if "preamble" in kinds:
        text = core.strip_tex_comments(original)
    elif "bibliography" in kinds:
        text = core.filter_bibliography(original, None, True)[0]
    elif "csl" in kinds:
        text = core.strip_xml_comments(original)
    else:
        text = original
        if "hidden" in kinds:
            text = core.deferred("pdfmd_filters.hidden", "strip_hidden")(text)
        if "markdown" in kinds:
            text = core.strip_markdown_comments(text)
        if "excerpts" in kinds:
            text = detach_markers(text)
    return text.encode("utf-8") if text != original else data


@limits_scope()
def source_attachments(md_path: Path, output: Path, parts: list[Path], metadata_files: list[Path],
                       preamble_files: list[Path] | None, no_auto: list[str] | None,
                       report: bool = False, base: Path | None = None, named_reader=None,
                       pandoc_options=(), *, template: Path | None = None) -> tuple[dict[str, bytes], str, dict]:
    """The files a build's source is kept as -- the assembled Markdown, a manifest of the layout, the data and
    bundled files -- as {name: bytes}, with the merged text and the manifest. They go into a PDF (--attach-source)
    or after a Markdown output (--keep-source); ``output`` is the file they will belong to."""
    base = Path(os.path.abspath(base or md_path.parent))
    is_pdf = output.suffix.lower() == ".pdf"
    if template is not None:
        template = template.resolve()
    from .options import private_attach
    bundled = is_pdf and core.resolve_bundle(md_path, metadata_files) is not None
    shortcut = frozenset({"excerpts"}) if is_pdf and private_attach(md_path, metadata_files) else frozenset()
    strip = core.resolve_strip_comments(md_path, metadata_files, default=not bundled, default_keep=shortcut)
    keep_markers = is_pdf and "excerpts" not in strip
    # The record has its own manifest entry. Keep the comment list of existing plain attachments unchanged.
    comment_kinds = strip - {"excerpts"}
    limit = core.bundle_limit_bytes(md_path, metadata_files)
    images = _ImageManifest(limit)
    with contextlib.redirect_stdout(io.StringIO()):       # the embed notes are for --assemble-only
        merged, manifest = attached_source(md_path, parts, metadata_files, preamble_files, no_auto,
                                           comment_kinds,
                                           resolve_bibliography_pruning(md_path, metadata_files),
                                           report=report, base=base, with_csl=resolve_csl_attach(md_path, metadata_files),
                                           named_reader=named_reader, pandoc_options=pandoc_options,
                                           keep_excerpt_markers=keep_markers, images=images)
    from pdfmd_excerpts.discovery import private_paths
    from pdfmd_excerpts.record import is_record
    private = private_paths([md_path, *parts], metadata_files)
    strip_bundle_excerpts = bundled and not keep_markers

    def exclude(path: Path) -> bool:
        return private.contains(path) or (strip_bundle_excerpts and path.suffix.lower() == ".pdf"
                                          and pdf_carries_excerpts(path))

    attach_template = False
    if is_pdf and template is not None:
        attach_template = core.TEMPLATE_ATTACH_CLI
        if attach_template is None:
            attach_template = core.option_flag(core.first_pdfmd_option(md_path, metadata_files, "attach-template"))
        attach_template = attach_template and not exclude(template)

    extras: dict[str, bytes] = {}
    origins: dict[str, str] = {}
    # A chosen kit's parts (its package, the library it inputs, its logos: the `carry:` list) are stored whether or not the
    # folder is bundled: the source holds the LaTeX the kit wrote, and a rebuild with no kit on the machine needs the files.
    kits_here = core.active_kits(md_path, metadata_files, no_auto)
    kit_record: list[dict] = []
    selected = []
    header_text = core.header_includes_text(core.front_matter_dict(merged).get("header-includes"))
    attachment_preambles = core.kit_embedded_preambles(md_path, metadata_files, preamble_files, no_auto=no_auto)
    if kits_here:
        selected = (referenced_kit_resources(md_path, parts, metadata_files, attachment_preambles, header_text, kits_here,
                                             exclude=exclude)
                    if any(item.kit.resources for item in kits_here) else ())
        carried, kit_record, kit_notes = core.kit_carried_files(kits_here, base, limit, selected)
        for line in kit_notes:
            if line.startswith("WARN"):
                emit("warning", "bundle-size", line, file=sys.stderr)
            else:
                emit("note", "source-bundle-notice", line, file=sys.stderr)
        for name, path in carried.items():
            if name not in extras and not exclude(path):
                extras[name] = path.read_bytes()
                origins[name] = "kit"
        for item, stored in zip(kits_here, kit_record):
            helper = core.deferred("pdfmd_kitset", "stored_package_helper")(item, base, carried, md_path, no_auto)
            if helper and helper[0] not in extras:
                extras[helper[0]], origins[helper[0]] = helper[1], "kit"
                stored["carried"] = sorted([*stored["carried"], helper[0]])
    mode = attached_bundle_mode(md_path, metadata_files, is_pdf)
    packages = resolve_bundle_packages(md_path, metadata_files)
    deps = tex_tree_dependencies(attachment_preambles,
                                 [header_text] if header_text else [], base, packages,
                                 provided={path.name for _, path in selected})
    if mode:
        represented = {Path(os.path.abspath(base / item["path"]))
                       for item in [*manifest["chunks"], *manifest["layout"]]}
        pictures: list[Path] = []
        reach = bundle_reach(base)
        found, outside = bundle_files(md_path, parts, preamble_files, mode, represented, output,
                                      manifest["data_files"], base, pictures, reach, metadata_files)
        core.add_calc_constants(md_path, metadata_files, base, represented, found, outside)
        found = [path for path in found if bundle_member_allowed(path, base if path.is_relative_to(base) else reach or base)]
        core.drop_calc_export(md_path, [md_path, *parts], metadata_files, found, outside)
        if template is not None:
            found = [path for path in found if path.resolve() != template]
        if strip_bundle_excerpts:
            found = [path for path in found if not exclude(path)]
        up = next((count for count in (1, 2) if all(item.is_relative_to(base.parents[count - 1])
                                                    for item in found if not item.is_relative_to(base))), 0) \
            if any(not item.is_relative_to(base) for item in found) else 0
        if up:
            # the folder comes back under the same sibling layout: its path from the folder `up` levels above
            manifest["chain"] = list(base.relative_to(base.parents[up - 1]).parts)
        # A picture only an \input'ed .tex draws is recorded like the text's own, so --restore can take it out of the PDF
        for picture in pictures:
            images.add(picture, base)
        from_tree = [dep for dep in deps if (dep["kind"] == "input" or packages)
                     and (dep.get("local") or not (base / dep["name"]).exists()) and not private.contains(dep["path"])]
        if packages:
            from_tree += [dep for dep in package_companions(from_tree, base)
                          if (dep.get("local") or not (base / dep["name"]).exists()) and not private.contains(dep["path"])]
        total = (sum(len(data) for data in extras.values()) + sum(item.stat().st_size for item in found)
                 + sum(dep["path"].stat().st_size for dep in from_tree if dep["name"] not in extras))
        if attach_template:
            total += template.stat().st_size
        if total > limit:
            attach_template = False
            emit("warning", "bundle-size", f"WARN  bundle: {total / 1048576:g} MB including kit files is over the "
                 f"{limit / 1048576:g} MB limit (pdfmd-options.bundle-max-mb); project bundle files were omitted",
                 file=sys.stderr)
        else:
            stripping = "markdown" in comment_kinds
            for item in found:
                if private.contains(item):
                    continue
                data = item.read_bytes()
                if strip_bundle_excerpts and is_record(data):
                    continue
                if (not bundled and (stripping or "hidden" in comment_kinds)
                        and item.suffix.lower() in (".md", ".markdown")):
                    try:
                        text = data.decode("utf-8-sig")
                        if "hidden" in manifest["comments_stripped"]:
                            text = core.deferred("pdfmd_filters.hidden", "strip_hidden")(text)
                        data = (core.strip_markdown_comments(text) if stripping else text).encode("utf-8")
                    except UnicodeDecodeError:
                        pass
                extras[core.relative_posix(base, item)] = data
            for dep in from_tree:
                if dep["name"] not in extras:
                    extras[dep["name"]] = dep["path"].read_bytes()
                    if not dep.get("local"):
                        origins[dep["name"]] = "tex-tree"
            manifest["bundle"] = mode
            manifest["outside"] = sorted(set(manifest.get("outside", ())) | {Path(name).name for name in outside})
    # The data a `.csv` block names is part of the source (the merged text cannot build without it), and
    # small: it is stored even when the rest of the folder is not bundled.
    for name, data in csv_block_files(merged, base, exclude).items():
        if name not in extras:
            extras[name] = data
    # A source that was edited as one file (--edit) already holds its files as blocks, and its embedded data again: a file
    # found now replaces its block, one not found now (no copy beside the document) is carried on as the block it is
    private_blocks: set[str] = set()
    file_blocks = core.parse_embedded_blocks(merged, kinds={"file"}, file_budget=limit)
    oversized = any("skipped_size" in block for block in file_blocks)
    for block in file_blocks:
        if "skipped_size" in block:
            continue
        places = block_places(block)
        data = block["bytes"]
        if strip_bundle_excerpts and (
            any(PurePosixPath(place).name in private.names for place in places)
            or is_record(data)
            or (data.startswith(b"%PDF-") and pdf_carries_excerpts(io.BytesIO(data)))
        ):
            private_blocks.add(places[0])
            continue
        for place in places:
            if place not in extras and place in inline_candidates({place: data}):
                extras[place] = data
    if template is not None:
        resolved_base = base.resolve()
        if template.is_relative_to(resolved_base):
            name = template.relative_to(resolved_base).as_posix()
            extras.pop(name, None)
            origins.pop(name, None)
        else:
            name = f"templates/{template.name}"
        if attach_template:
            if not template.is_relative_to(resolved_base):
                reserved = {path.casefold() for path in extras}
                reserved.update(item["path"].casefold() for item in [*manifest["chunks"], *manifest["layout"]])
                counter = 1
                while name.casefold() in reserved or os.path.lexists(base / name):
                    name = f"templates/{template.stem} ({counter}){template.suffix}"
                    counter += 1
            extras[name] = template.read_bytes()
            origins[name] = "template"
    if bundled and strip:
        def detach_markers(text):
            from pdfmd_excerpts.detach import rewrite
            from pdfmd_excerpts.resolution import prepare

            state = prepare([md_path, *parts], metadata_files, pandoc_options, no_auto,
                            text=text, named_reader=named_reader)
            return rewrite(text, md_path, metadata_files, state)[0] if state is not None else text

        for name, data in extras.items():
            extras[name] = strip_bundled_file(name, data, strip, detach_markers)
    elif "hidden" in manifest["comments_stripped"]:
        # Include source files already embedded in an edited/assembled input.
        for name, data in extras.items():
            if Path(name).suffix.lower() in (".md", ".markdown", ".qmd"):
                try:
                    extras[name] = core.deferred("pdfmd_filters.hidden", "strip_hidden")(data.decode("utf-8-sig")).encode("utf-8")
                except UnicodeDecodeError:
                    pass
    inline = inline_candidates(extras)
    replaced = inline.keys() | private_blocks
    existing = [(block_places(block)[0], block["skipped_size"] if "skipped_size" in block else len(block["bytes"]))
                for block in file_blocks if block_places(block)[0] not in replaced]
    total = sum(len(data) for data in extras.values()) + sum(size for _, size in existing)
    if oversized or total > limit:
        emit("warning", "bundle-size", f"WARN  bundle: file payload including embedded files is over the "
             f"{limit / 1048576:g} MB limit (pdfmd-options.bundle-max-mb); bundle files were omitted", file=sys.stderr)
        replaced |= {name for name, _ in existing}
        extras.clear()
        inline.clear()
        manifest.pop("bundle", None)
        for kit in kit_record:
            kit["carried"] = []
    merged = drop_blocks(merged, lambda fields: fields.get("type") == "file"
                         and (fields.get("path") or fields.get("name") or "filter.lua") in replaced)
    merged = drop_duplicate_blocks(merged)
    if inline:
        cut = core.first_block_start(merged)
        merged = merged[:cut].rstrip("\n") + "\n" + inline_blocks(inline) + ("\n" if cut < len(merged) else "") + merged[cut:]
    merged = core.with_location_markers(merged)
    manifest["sha256"] = core.sha256_text(merged)
    if extras:
        manifest["extras"] = [{"path": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
                               **({"from": origins[name]} if name in origins else {}),
                               **({"inline": True} if name in inline else {})}
                              for name, data in extras.items()]
    if is_pdf:
        core.match_images_to_pdf(output, [image for image in manifest["images"] if image["path"] not in extras], base)
    manifest["requirements"] = attachment_requirements(merged, deps, set(extras), output if is_pdf else None)
    if kit_record:
        manifest["kits"] = kit_record
    layers = folder_options_in_force(md_path) if core.yaml is not None else {}
    if layers:
        manifest["layers"] = {"options": layers}
        manifest["format"] = core.ATTACH_FORMAT
    record = excerpt_attachment(md_path, metadata_files, manifest) if keep_markers else {}
    attachments = {
        core.ATTACH_SOURCE: merged.encode("utf-8"),
        core.ATTACH_MANIFEST: json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8"),
        **{core.extra_key(name): data for name, data in extras.items() if name not in inline},
        **record}
    if manifest.get("outside"):
        emit("note", "attachment-outside",
             f"NOTE  not stored, outside the document's folder: {', '.join(manifest['outside'])}", source=md_path)
    return attachments, merged, manifest


def excerpt_attachment(document, metadata, manifest):
    from pdfmd_config import is_setup_layer
    from pdfmd_excerpts.discovery import discover
    from pdfmd_excerpts.record import RecordError
    from .options import ATTACH_EXCERPTS

    try:
        data = discover(document, metadata).read_bytes()
    except (FileNotFoundError, RecordError):
        return {}
    where = next((where for where, options in core.option_sources(document, metadata) if "excerpts" in options), None)
    redirect = ("folder" if is_setup_layer(where) else "source") if where else None
    manifest["private_excerpts"] = {"sha256": hashlib.sha256(data).hexdigest(), "redirect": redirect}
    return {ATTACH_EXCERPTS: data}


@timed("attach source")
def attach_source_after_success(md_path: Path, pdf_path: Path, parts: list[Path],
                                metadata_files: list[Path], preamble_files: list[Path] | None,
                                no_auto: list[str] | None, verbose: bool,
                                report: bool = False, base: Path | None = None,
                                named_reader=None, pandoc_options=(), *, template: Path | None = None) -> None:
    """--attach-source: put the document's source into the PDF just built. ``report``: the
    files are the chapters of a -r/--report build; ``base`` the folder their layout is relative to."""
    if pdf_path.suffix.lower() != ".pdf" or not pdf_path.is_file():
        return
    if core.pypdf is None:
        emit("warning", "attach-source-pypdf", "WARN  attach-source: pypdf is not installed (pip install pypdf); nothing was attached",
              file=sys.stderr, source=md_path, degraded="step-failed:attach-source")
        return
    base = Path(os.path.abspath(base or md_path.parent))
    try:
        attachments, merged, manifest = source_attachments(md_path, pdf_path, parts, metadata_files, preamble_files, no_auto,
                                                           report, base, named_reader, pandoc_options, template=template)
        write_pdf_attachments(pdf_path, attachments)
    except Exception as error:  # noqa: BLE001 -- the PDF itself is fine; say so and carry on
        emit("warning", "attach-source-failed", f"WARN  attach-source: could not attach the source to {core.display_path(pdf_path)} ({error}); "
              "the PDF itself was built", file=sys.stderr, source=md_path, degraded="step-failed:attach-source")
        return
    core.deferred("pdfmd_filters.hidden", "attachment_warning")([md_path, *parts], metadata_files,
                                                                manifest["comments_stripped"])
    note = held_comments_note(manifest, merged)
    bundled = core.resolve_bundle(md_path, metadata_files) is not None
    if bundled or "private_excerpts" in manifest:
        if "private_excerpts" in manifest:
            records = "excerpt records (passages and notes) travel inside the PDF"
        elif any(pdf_carries_excerpts(io.BytesIO(data)) for name, data in attachments.items()
                 if name.lower().endswith(".pdf")):
            records = "excerpt records travel inside bundled PDFs"
        else:
            records = "no excerpt records travel inside the PDF"
        emit("note", "source-bundle-details", f"NOTE  {'source bundle' if bundled else 'attached source'}: {note}. {records}")
    kept = manifest.get("extras") or []
    extra_bytes = sum(item["size"] for item in kept)
    source_lines = len(merged.splitlines())
    result_event("attached", pdf_path, len(attachments), source_lines, len(kept), extra_bytes)
    emit("normal", None, f"ATTACHED  {core.display_path(pdf_path)}: source of {core.display_path(md_path)}"
         + (f" and {len(parts)} more" if report and parts else "")
         + f" ({source_lines} lines, {note}"
         + (f", plus {len(kept)} file{'s' if len(kept) != 1 else ''}, "
            f"{extra_bytes / 1048576:.1f} MB" if kept else "")
         + "); `pdfmd --restore` writes it back")
    stored = {item["path"] for item in kept}
    unstored = [image["path"] for image in manifest["images"] if image["path"] not in stored]
    if unstored:
        emit("note", "source-images-linked", f"NOTE  images the text points at are recorded, not stored (the PDF holds them; "
              f"`--bundle referenced` stores the files): {', '.join(unstored)}", shown=verbose)
    for line in core.requirement_lines(manifest):
        if line.startswith("NEEDS") and "not stored" in line:
            emit("note", "source-detail", "NOTE  " + line[10:])
        else:
            core.vprint(verbose, line)


def keep_source_after_success(md_path: Path, output: Path, parts: list[Path], metadata_files: list[Path],
                              preamble_files: list[Path] | None, no_auto: list[str] | None, mode: str,
                              verbose: bool, ascii_only: bool = False, pandoc_options: list[str] | None = None,
                              named_reader=None) -> None:
    """--keep-source: end the Markdown just written with its source. For an ASCII build the trailer is ASCII too: the
    packed form, with the source's name spelt in ASCII (the readable form would carry the Unicode source as it is).

    The preambles are found here when the build had none (v3.33.64): a Markdown build does not look for them (they are
    LaTeX's), so the kept source had no `preamble.tex`, nor the files it `\\input`s, where a PDF's attached one has both.
    Found as a PDF build finds them (`document_preambles`, with the run's Pandoc options: an `--include-in-header` still
    stops the search), for the kept source only: the Markdown written is as before."""
    if not preamble_files:
        preamble_files = core.document_preambles(md_path, list(pandoc_options or []), no_auto, metadata_files)
    try:
        import pdfmd_flat.keep as keep
    except ImportError:
        emit("warning", "keep-source-package", "WARN  keep-source: needs the pdfmd_flat package (install pdfmd-cli); the source was not kept",
              file=sys.stderr)
        return
    if not output.is_file():
        return
    try:
        entries, merged, manifest = source_attachments(md_path, output, parts, metadata_files, preamble_files, no_auto,
                                                       named_reader=named_reader, pandoc_options=pandoc_options or ())
        written = output.read_bytes().decode("utf-8")
        body, old = keep.split(written)        # a file written by this run never has one; a stale one would be replaced
        label = md_path.name
        if ascii_only:
            if mode == "readable":
                emit("note", "keep-source-packed", "NOTE  keep-source: an ASCII file keeps its source packed (the readable form would be Unicode)",
                      file=sys.stderr)
                mode = "packed"
            import pdfmd_flat.asciify as asciify
            label = asciify.Asciifier().text(label)
        trailer = keep.pack(entries, body, mode, label, core.PDFMD_VERSION)
        core.atomic_write_bytes(output, keep.append(body, trailer).encode("utf-8"))
    except Exception as error:  # noqa: BLE001 -- the Markdown itself is fine; say so and carry on
        emit("warning", "keep-source-failed", f"WARN  keep-source: could not keep the source in {core.display_path(output)} ({error}); "
              "the Markdown itself was written", file=sys.stderr)
        return
    kept = manifest.get("extras") or []
    emit("normal", None, f"KEPT      {core.display_path(output)}: source of {core.display_path(md_path)}"
         + (f" and {len(parts)} more" if parts else "")
         + f" ({len(merged.splitlines())} lines, {held_comments_note(manifest, merged)}"
         + (f", plus {len(kept)} file{'s' if len(kept) != 1 else ''}" if kept else "")
         + f"; {mode}, {len(trailer) / 1024:.0f} KB); `pdfmd --restore {output.name}` writes it back")
    if len(trailer.encode("utf-8")) > keep.WARN_BYTES:
        emit("warning", "keep-source-large", f"WARN  keep-source: the kept source is {len(trailer) / 1048576:.1f} MB; GitHub and some editors stop "
              "showing a Markdown file this large (--no-keep-source, or --attach-source on a PDF, keeps it out)",
              file=sys.stderr)
