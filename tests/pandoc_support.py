"""Which Pandoc the tests run against, and the decorators that skip a test for a Pandoc too old to have its feature.

The oldest Pandoc pdfmd is tested with is 3.1.3 (what the claude.ai sandbox has); PANDOC_FEATURES in pdfmd.py lists what
older versions do without.
"""

from __future__ import annotations

import atexit
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree


def _version() -> tuple[int, ...]:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        return (0,)
    try:
        first = subprocess.run([pandoc, "--version"], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()[0]
        return tuple(int(part) for part in re.search(r"(\d+(?:\.\d+)+)", first).group(1).split("."))
    except (OSError, IndexError, AttributeError, ValueError):
        return (0,)


PANDOC_VERSION = _version()


def tex_tree_env(tree) -> dict:
    """The variables that make kpsewhich (TeX Live and MiKTeX) look in a TeX tree of the test's own: TEXMFHOME, and TEXINPUTS with the
    platform's separator (a `:` would cut a Windows drive letter in two; a trailing separator keeps the default search path)."""
    return {"TEXMFHOME": str(tree), "TEXINPUTS": f"{tree}//{os.pathsep}"}


def discard_path(suffix: str) -> str:
    """A file for a Pandoc output a test does not read. The null device will not do: Pandoc's binary writers (odt, docx) cannot open
    `NUL` on Windows ("NUL: withBinaryFile: does not exist")."""
    directory = tempfile.mkdtemp(prefix="pdfmd-discard-")
    atexit.register(shutil.rmtree, directory, True)
    return os.path.join(directory, "out" + suffix)


def _crossref_usable() -> bool:
    """pandoc-crossref is installed and built for this Pandoc: pdfmd runs it only then (crossref_filter_args)."""
    crossref = shutil.which("pandoc-crossref")
    if not crossref or PANDOC_VERSION == (0,):
        return False
    try:
        done = subprocess.run([crossref, "--version"], capture_output=True, text=True, encoding="utf-8", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    found = re.search(r"built with Pandoc v(\d+(?:\.\d+)+)", done.stdout + done.stderr)
    return not found or tuple(int(part) for part in found.group(1).split("."))[:2] == PANDOC_VERSION[:2]


CROSSREF_USABLE = _crossref_usable()


def needs_pandoc(*version: int, why: str = ""):
    """Skip the test unless Pandoc is at least `version`."""
    wanted = ".".join(map(str, version))
    return unittest.skipIf(PANDOC_VERSION < tuple(version), f"needs Pandoc {wanted}" + (f" ({why})" if why else ""))


def needs_typst_pdf(test):
    """Skip the test unless Pandoc's Typst template and a current Typst can build a PDF together: before Pandoc 3.8.3 the
    template's default font list is empty (`font: ()`), which Typst 0.15 rejects ("font fallback list must not be empty"),
    unless the document sets a main font. Tests that name no font and build a PDF with `-e typst` fail whatever pdfmd does."""
    return needs_pandoc(3, 8, 3, why="its Typst template has an empty default font list before that, which a current Typst rejects")(test)


def needs_crossref(test):
    """Skip the test unless pdfmd would run pandoc-crossref (installed, and built for this Pandoc)."""
    return unittest.skipUnless(CROSSREF_USABLE, "needs a pandoc-crossref built for this Pandoc")(test)


def office_markup(folder: str, source: str, writer: str, *options: str, output_name: str | None = None):
    """Build an Office file through pdfmd and return its document and styles XML."""
    root = Path(folder)
    document, output = root / "source.md", root / (output_name or "output." + writer)
    document.write_text("---\npdfmd-options: {office: {latex: off}}\n---\n\n" + source, encoding="utf-8")
    launcher = Path(__file__).resolve().parent.parent / "scripts" / "pdfmd"
    route = ["-e", "pandoc"] if writer == "odt" else []
    if output_name is not None:
        route += ["--to", writer]
    result = subprocess.run([sys.executable, str(launcher), str(document), "-o", str(output), "--no-stamp",
                             *route, *options], cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60,
                            env={**os.environ, "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"})
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    with zipfile.ZipFile(output) as archive:
        names = ("content.xml", "styles.xml") if writer == "odt" else ("word/document.xml", "word/styles.xml")
        return tuple(ElementTree.fromstring(archive.read(name)) for name in names)


ODF = {name: f"urn:oasis:names:tc:opendocument:xmlns:{namespace}:1.0" for name, namespace in {
    "office": "office", "fo": "xsl-fo-compatible", "style": "style", "table": "table", "text": "text",
}.items()}
WORD = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def odt_italic_text(document: ElementTree.Element, styles: ElementTree.Element) -> list[str]:
    """Read italics through the text style, including styles defined in content.xml."""
    italic_styles = {
        style.get(f"{{{ODF['style']}}}name")
        for tree in (document, styles)
        for style in tree.findall(".//style:style[@style:family='text']", ODF)
        if style.find("style:text-properties[@fo:font-style='italic']", ODF) is not None
    }
    return [
        "".join(span.itertext())
        for span in document.findall(".//text:span[@text:style-name]", ODF)
        if span.get(f"{{{ODF['text']}}}style-name") in italic_styles
    ]
