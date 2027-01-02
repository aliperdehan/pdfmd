"""Per-format and per-engine option capabilities for Convert and CLI builds.

One canonical table naming which document-shaping options each Pandoc writer and
PDF engine honours. Read by `GET /api/formats` (`lib/pdfmd_serve/writers.py`) so
Colophon's Convert view only offers options that act on the chosen format/program,
and by `convert_one()` (`lib/pdfmd_build/__init__.py`) to emit one `NOTE`
(`option-ignored-by-writer`) when an explicit command-line option has no effect
for the chosen target or engine.

The core seam reads `CSS_CLI`, `PAGE_NUMBERS_CLI`, `PAPER_CLI`, `POLISH_CLI` and
`display_path`.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Sequence

from pdfmd_base import core
from pdfmd_log import emit


# Canonical display order of user-facing Convert / formatting options.
OPTION_ORDER: tuple[str, ...] = (
    "paper",
    "margins",
    "font",
    "fontsize",
    "toc",
    "number-sections",
    "css",
    "self-contained",
    "header",
    "footer",
    "page-numbers",
    "paragraph-spacing",
    "slides",
)

_OPTION_RANK = {name: index for index, name in enumerate(OPTION_ORDER)}

_LATEX_PDF = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "css", "header", "footer", "page-numbers", "paragraph-spacing", "slides",
})
_TYPST_PDF = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "css", "header", "footer", "page-numbers", "paragraph-spacing",
})
_HTML_PDF = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "css", "header", "footer",
})
_OFFICE_PDF = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "css", "header", "footer",
})
_CONTEXT_PDF = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "header", "footer",
})
_GROFF_PDF = frozenset({
    "paper", "toc", "number-sections", "header", "footer",
})
_INKMD_PDF = frozenset({
    "paper", "margins", "font", "fontsize", "header", "footer",
})
_MD2PDF_PDF = frozenset({
    "paper", "header", "footer",
})

PDF_ENGINE_OPTIONS: dict[str, frozenset[str]] = {
    "lualatex": _LATEX_PDF,
    "xelatex": _LATEX_PDF,
    "pdflatex": _LATEX_PDF,
    "latexmk": _LATEX_PDF,
    "tectonic": _LATEX_PDF,
    "tex": _LATEX_PDF,
    "typst": _TYPST_PDF,
    "weasyprint": _HTML_PDF,
    "wkhtmltopdf": _HTML_PDF,
    "pagedjs-cli": _HTML_PDF,
    "prince": _HTML_PDF,
    "chrome": _HTML_PDF,
    "chromium": _HTML_PDF,
    "edge": _HTML_PDF,
    "brave": _HTML_PDF,
    "html": _HTML_PDF,
    "browser": _HTML_PDF,
    "soffice": _OFFICE_PDF,
    "libreoffice": _OFFICE_PDF,
    "calibre": _HTML_PDF,
    "context": _CONTEXT_PDF,
    "groff": _GROFF_PDF,
    "pdfroff": _GROFF_PDF,
    "inkmd": _INKMD_PDF,
    "md2pdf": _MD2PDF_PDF,
}

_PDF_AUTO = frozenset().union(*PDF_ENGINE_OPTIONS.values())

_OFFICE_DOC = frozenset({"paper", "margins", "font", "fontsize", "toc", "number-sections", "css"})
_HTML_DOC = frozenset({"font", "fontsize", "toc", "number-sections", "css", "self-contained"})
_HTML_SLIDES = _HTML_DOC | frozenset({"slides"})
_EBOOK_DOC = frozenset({"font", "fontsize", "toc", "number-sections", "css"})
_LATEX_SRC = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "css", "page-numbers", "paragraph-spacing",
})
_BEAMER_SRC = _LATEX_SRC | frozenset({"slides"})
_TYPST_SRC = frozenset({
    "paper", "margins", "font", "fontsize", "toc", "number-sections",
    "css", "page-numbers", "paragraph-spacing",
})
_CONTEXT_SRC = frozenset({"paper", "margins", "font", "fontsize", "toc", "number-sections"})
_STRUCTURED = frozenset({"toc", "number-sections"})
_PLAIN_MARKDOWN = frozenset({"toc"})
_DATA_ONLY: frozenset[str] = frozenset()
_PAGE_PICTURES = frozenset({"png", "jpg", "jpeg", "tiff", "svg", "eps", "ps"})

WRITER_OPTIONS: dict[str, frozenset[str]] = {
    "docx": _OFFICE_DOC,
    "odt": _OFFICE_DOC,
    "opendocument": _OFFICE_DOC,
    "fodt": _OFFICE_DOC,
    "doc": _OFFICE_DOC,
    "rtf": _STRUCTURED,
    "pptx": _STRUCTURED | frozenset({"slides"}),
    "html": _HTML_DOC,
    "html4": _HTML_DOC,
    "html5": _HTML_DOC,
    "revealjs": _HTML_SLIDES,
    "slidy": _HTML_SLIDES,
    "slideous": _HTML_SLIDES,
    "s5": _HTML_SLIDES,
    "dzslides": _HTML_SLIDES,
    "epub": _EBOOK_DOC,
    "epub2": _EBOOK_DOC,
    "epub3": _EBOOK_DOC,
    "azw3": _EBOOK_DOC,
    "mobi": _EBOOK_DOC,
    "kepub": _EBOOK_DOC,
    "lit": _EBOOK_DOC,
    "lrf": _EBOOK_DOC,
    "pdb": _EBOOK_DOC,
    "rb": _EBOOK_DOC,
    "snb": _EBOOK_DOC,
    "tcr": _EBOOK_DOC,
    "pmlz": _EBOOK_DOC,
    "htmlz": _EBOOK_DOC,
    "fb2": _STRUCTURED,
    "txtz": _STRUCTURED,
    "latex": _LATEX_SRC,
    "beamer": _BEAMER_SRC,
    "typst": _TYPST_SRC,
    "context": _CONTEXT_SRC,
    "docbook": _STRUCTURED,
    "docbook4": _STRUCTURED,
    "docbook5": _STRUCTURED,
    "jats": _STRUCTURED,
    "tei": _STRUCTURED,
    "icml": _STRUCTURED,
    "texinfo": _STRUCTURED,
    "rst": _STRUCTURED,
    "org": _STRUCTURED,
    "asciidoc": _STRUCTURED,
    "asciidoctor": _STRUCTURED,
    "textile": _STRUCTURED,
    "mediawiki": _STRUCTURED,
    "dokuwiki": _STRUCTURED,
    "jira": _STRUCTURED,
    "xwiki": _STRUCTURED,
    "zimwiki": _STRUCTURED,
    "muse": _STRUCTURED,
    "man": _PLAIN_MARKDOWN,
    "ms": _PLAIN_MARKDOWN,
    "haddock": _STRUCTURED,
    "markua": _PLAIN_MARKDOWN,
    "t2t": _PLAIN_MARKDOWN,
    "vimdoc": _PLAIN_MARKDOWN,
    "bbcode": _PLAIN_MARKDOWN,
    "opml": _PLAIN_MARKDOWN,
    "markdown": _PLAIN_MARKDOWN,
    "markdown_strict": _PLAIN_MARKDOWN,
    "markdown_mmd": _PLAIN_MARKDOWN,
    "markdown_phpextra": _PLAIN_MARKDOWN,
    "gfm": _PLAIN_MARKDOWN,
    "gfm+raw": _PLAIN_MARKDOWN,
    "commonmark": _PLAIN_MARKDOWN,
    "commonmark_x": _PLAIN_MARKDOWN,
    "djot": _PLAIN_MARKDOWN,
    "txt": _PLAIN_MARKDOWN,
    "plain": _PLAIN_MARKDOWN,
    "ascii": _PLAIN_MARKDOWN,
    "ansi": _PLAIN_MARKDOWN,
    "json": _DATA_ONLY,
    "native": _DATA_ONLY,
    "csljson": _DATA_ONLY,
    "ipynb": _DATA_ONLY,
    "bibtex": _DATA_ONLY,
    "biblatex": _DATA_ONLY,
}

# Converter overrides for non-PDF targets where a specific bridge honours a subset.
CONVERTER_OPTIONS: dict[tuple[str, str], frozenset[str]] = {
    ("docx", "soffice"): _OFFICE_DOC,
    ("odt", "soffice"): _OFFICE_DOC,
    ("rtf", "soffice"): _STRUCTURED,
    ("doc", "soffice"): _OFFICE_DOC,
    ("fodt", "soffice"): _OFFICE_DOC,
}


def _ordered(names: frozenset[str]) -> tuple[str, ...]:
    return tuple(sorted(names, key=lambda item: _OPTION_RANK[item]))


def _normalise_target(target_format: str) -> str:
    """Strip Pandoc writer extensions (e.g. `gfm+tex_math_dollars` -> `gfm`, keeping `gfm+raw`)."""
    name = (target_format or "").strip().casefold()
    if name in WRITER_OPTIONS:
        return name
    base = name.split("+", 1)[0].split("-", 1)[0]
    return base if base in WRITER_OPTIONS else name


def supported_options(target_format: str, engine: str | None = None) -> tuple[str, ...] | None:
    """Return the canonical tuple of options honoured by `(target_format, engine)`, or None if unknown."""
    target = _normalise_target(target_format)
    program = (engine or "").strip().casefold() or None
    if target == "pdf" or target in _PAGE_PICTURES:
        if program is None or program == "pandoc":
            return _ordered(_PDF_AUTO)
        found = PDF_ENGINE_OPTIONS.get(program)
        return _ordered(found) if found is not None else None
    if program is not None and (target, program) in CONVERTER_OPTIONS:
        return _ordered(CONVERTER_OPTIONS[(target, program)])
    found = WRITER_OPTIONS.get(target)
    return _ordered(found) if found is not None else None


def format_options(pdfmd_words: Sequence[str]) -> tuple[str, ...]:
    """Return the supported options for a `formats.json` entry's `pdfmd` argument list."""
    words = list(pdfmd_words)
    if not words or words[0] != "-t" or len(words) < 2:
        return ()
    target = words[1]
    engine = None
    if "-e" in words:
        idx = words.index("-e")
        if idx + 1 < len(words):
            engine = words[idx + 1]
    supported = supported_options(target, engine)
    return supported if supported is not None else ()


def _variable_keys(variables: Sequence[str]) -> set[str]:
    keys: set[str] = set()
    for item in variables:
        text = str(item)
        key = text.split("=", 1)[0].split(":", 1)[0].strip().casefold()
        if key:
            keys.add(key)
    return keys


def ignored_cli_options(
    target_format: str,
    engine: str | None,
    *,
    font: str | None = None,
    slide_level: int | None = None,
    presentation: bool = False,
    self_contained: bool | None = None,
    variables: Sequence[str] = (),
    pandoc_options: Sequence[str] = (),
    paper_cli: str | None = None,
    css_cli: Sequence[str] = (),
    page_numbers_cli: bool | None = None,
    header_cli: bool = False,
    footer_cli: bool = False,
    paragraph_spacing_cli: bool = False,
) -> list[tuple[str, str]]:
    """Return `[(option_id, cli_spelling), ...]` for explicit CLI options ignored by `(target_format, engine)`."""
    supported = supported_options(target_format, engine)
    if supported is None:
        return []
    supported_set = set(supported)
    var_keys = _variable_keys(variables)
    opts = [str(item) for item in pandoc_options]
    opt_flags = {item.split("=", 1)[0] for item in opts}

    requested: list[tuple[str, str]] = []
    if paper_cli:
        requested.append(("paper", "--paper"))
    elif "papersize" in var_keys:
        requested.append(("paper", "-V papersize"))
    if var_keys & {"geometry", "margin-left", "margin-right", "margin-top", "margin-bottom", "margin"}:
        requested.append(("margins", "-V geometry"))
    if font:
        requested.append(("font", "--font"))
    elif "mainfont" in var_keys:
        requested.append(("font", "-V mainfont"))
    if "fontsize" in var_keys:
        requested.append(("fontsize", "-V fontsize"))
    if opt_flags & {"--toc", "--table-of-contents"}:
        requested.append(("toc", "--toc"))
    if opt_flags & {"--number-sections", "-N"}:
        requested.append(("number-sections", "--number-sections"))
    if css_cli or "--css" in opt_flags or "-c" in opt_flags:
        requested.append(("css", "--css"))
    if self_contained is True or bool(opt_flags & {"--self-contained", "--embed-resources"}):
        requested.append(("self-contained", "--self-contained"))
    elif self_contained is False:
        requested.append(("self-contained", "--no-self-contained"))
    if header_cli:
        requested.append(("header", "--header"))
    if footer_cli:
        requested.append(("footer", "--footer"))
    if page_numbers_cli is True:
        requested.append(("page-numbers", "--page-numbers"))
    elif page_numbers_cli is False:
        requested.append(("page-numbers", "--no-page-numbers"))
    if paragraph_spacing_cli:
        requested.append(("paragraph-spacing", "--paragraph-spacing"))
    if slide_level is not None:
        requested.append(("slides", "--slide-level"))
    elif presentation:
        requested.append(("slides", "-p"))

    return [(opt_id, flag) for opt_id, flag in requested if opt_id not in supported_set]


def report_ignored_options(
    source: Path,
    target_format: str,
    engine: str | None = None,
    *,
    font: str | None = None,
    slide_level: int | None = None,
    presentation: bool = False,
    self_contained: bool | None = None,
    variables: Sequence[str] = (),
    pandoc_options: Sequence[str] = (),
) -> list[str]:
    """Emit one `option-ignored-by-writer` NOTE when explicit CLI options have no effect on `(target_format, engine)`."""
    polish = core.POLISH_CLI
    ignored = ignored_cli_options(
        target_format,
        engine,
        font=font,
        slide_level=slide_level,
        presentation=bool(presentation and polish.get("presentation_cli")),
        self_contained=self_contained,
        variables=variables,
        pandoc_options=pandoc_options,
        paper_cli=core.PAPER_CLI,
        css_cli=core.CSS_CLI,
        page_numbers_cli=core.PAGE_NUMBERS_CLI,
        header_cli=bool(polish.get("header_cli")),
        footer_cli=bool(polish.get("footer_cli")),
        paragraph_spacing_cli=bool(os.environ.get("PDFMD_PARAGRAPH_SPACING")),
    )
    if not ignored:
        return []
    flags = [flag for _, flag in ignored]
    verb = "has" if len(flags) == 1 else "have"
    dest = f"{target_format} ({engine})" if engine and target_format == "pdf" else target_format
    emit(
        "note",
        "option-ignored-by-writer",
        f"NOTE  {core.display_path(source)}: {', '.join(flags)} {verb} no effect for {dest} output",
        file=sys.stderr,
        source=source,
    )
    return [opt_id for opt_id, _ in ignored]
