"""Documents that are already finished: a `.typ` file goes to Typst and an `.html` file to an HTML engine or a
browser, with no Pandoc between them (Pandoc would read them into its own model and write them out again, losing the
page size, the styles and the scripts on the way). pdfmd.py works without this package: the files then go through
Pandoc as before."""

from __future__ import annotations

from importlib import import_module

_MODULES = ("defaults", "html", "typst")
_EXPORTS = {
    "BROWSER_NAMES": ("html", "BROWSER_NAMES"),
    "HTML_ENGINES": ("html", "HTML_ENGINES"),
    "html_accepts_request": ("html", "accepts_request"),
    "find_browser": ("html", "find_browser"),
    "has_mathml": ("html", "has_mathml"),
    "has_scripts": ("html", "has_scripts"),
    "render_html": ("html", "render_html"),
    "html_attempts": ("html", "attempts"),
    "compile_typst": ("typst", "compile_typst"),
    "typst_accepts_request": ("typst", "accepts_request"),
}
__all__ = ["defaults", *_EXPORTS]


def __getattr__(name):
    if name in _MODULES:
        return import_module(f".{name}", __name__)
    if name in _EXPORTS:
        module, attribute = _EXPORTS[name]
        value = getattr(import_module(f".{module}", __name__), attribute)
        return globals().setdefault(name, value)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(_MODULES) | _EXPORTS.keys())
