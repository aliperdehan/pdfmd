"""Read-only catalogue for a bare --install; installation stays in the existing dispatch."""

from __future__ import annotations

import sys

from pdfmd_base import core
from pdfmd_config.destinations import destination, python_folder, python_setting


def table(request: str = "") -> str:
    tools = core.display_path(core.tools_directory())
    fonts = core.display_path(core.fonts_directory())

    def show(kind):
        folder = destination(kind)
        return core.display_path(folder) if folder else "disabled by PDFMD_CONFIG"

    def python_target(kind):
        if python_setting(kind):
            return core.display_path(python_folder(kind))
        return "Python environment running pdfmd"

    diagram = show("diagram")
    diagram_and_node = " + ".join(dict.fromkeys((diagram, tools)))
    calibre = (core.display_path(destination("calibre-app") / "calibre.app") if sys.platform == "darwin"
               else show("calibre") + " (Windows: winget)")
    rows = {
        "pandoc": ("pip: pypandoc_binary (PyPI)", python_target("pandoc"), "pip uninstall pypandoc_binary"),
        "typst": ("download: typst/typst GitHub release", show("typst"), "delete typst in tools folder"),
        "core:tex": ("pip: pypandoc_binary; download: tectonic-typesetting/tectonic GitHub release and fonts:core",
                     f"{python_target('pandoc')} + {tools} + {fonts}",
                     "pip uninstall pypandoc_binary; delete tectonic in tools folder; --uninstall fonts:core"),
        "full": ("pip: pypandoc_binary; download: typst/typst GitHub release and fonts:core",
                 f"{python_target('pandoc')} + {show('typst')} + {fonts}",
                 "pip uninstall pypandoc_binary; delete typst in tools folder; --uninstall fonts:core"),
        "math": ("pip: pymd2pdf, matplotlib (PyPI)", python_target("math"), "pip uninstall pymd2pdf matplotlib"),
        "math:katex": ("download: KaTeX GitHub release; nodejs.org if needed", show("katex") + " + " + tools, "delete data/katex (shared node may be kept)"),
        "math:mathjax": ("download: MathJax npm packages, STIX Two font; nodejs.org if needed", show("mathjax") + " + " + tools,
                         "delete data/mathjax (shared node may be kept)"),
        "diagram:d2": ("download: terrastruct/d2 GitHub release", diagram, "delete d2 in tools folder"),
        "diagram:dot": ("download: @hpcc-js/wasm-graphviz (npm); nodejs.org if needed", show("graphviz") + " + " + diagram_and_node,
                        "delete graphviz folder and dot launcher (shared node may be kept)"),
        "diagram:resvg": ("download: linebender/resvg GitHub release", diagram, "delete resvg in tools folder"),
        "diagram": ("download: D2/resvg GitHub releases, Graphviz npm; nodejs.org if needed", show("graphviz") + " + " + diagram_and_node,
                    "delete graphviz folder and d2, dot, resvg in tools folder"),
        "calibre": ("package manager, or download: kovidgoyal/calibre GitHub release",
                    calibre,
                    "remove with package manager, or delete downloaded Calibre"),
        "fonts": ("list; fonts:NAME downloads font releases (GitHub)", fonts, "--uninstall fonts:NAME"),
        "emoji": ("download: Noto colour emoji font (GitHub)", show("emoji"), "--uninstall fonts:emoji"),
        "ocr": ("list; ocr:LANG downloads tessdata_fast (GitHub)", show("ocr-data"), "--uninstall ocr:LANG"),
        "template": ("pandoc-templates.org, GitHub or a URL", core.display_path(destination("templates") / "installed"), "delete the named install folder"),
        "csl": ("the CSL styles repository or a URL", core.display_path(destination("csl") / "installed"), "delete the named install folder"),
        "kit": ("list; kit:SOURCE copies a local folder or downloads a git repository", show("kits"), "--uninstall kit:NAME"),
        "translit": ("pip: pypinyin, anyascii (PyPI)", python_target("translit"), "pip uninstall pypinyin anyascii"),
        "tui": ("pip: prompt_toolkit (PyPI)", python_target("tui"), "pip uninstall prompt_toolkit"),
        "batchocr": ("pip: batchocr[md] (GitHub release), including PyMuPDF", python_target("batchocr"), "pip uninstall batchocr"),
    }
    for alias, original in (("core", "full"), ("core:typst", "full"), ("cortex", "core:tex"), ("diagram:all", "diagram")):
        rows[alias] = rows[original]
    lines = ["Optional pieces (bare group names list choices; nothing is fetched by this table):", "",
             "Kind | Size | Fetch / source | Target | Removal"]
    selected = request if request in rows else request.partition(":")[0]
    for kind, size in core.INSTALL_SIZES.items():
        if selected and kind != selected:
            continue
        source, target, removal = rows[kind]
        if kind == "fonts" and show("emoji") != fonts:
            from pdfmd_unicode.install import resolve, UnknownPackage
            try:
                keys = resolve(request.partition(":")[2].split(","))
            except UnknownPackage:
                keys = []
            if "emoji" in keys:
                target = show("emoji") if len(keys) == 1 else fonts + " + " + show("emoji")
        if (kind in ("tui", "batchocr", "pandoc", "translit", "math") and python_setting(kind)
                or kind in ("core", "full", "core:typst", "core:tex", "cortex") and python_setting("pandoc")):
            removal = removal.replace(removal.partition(";")[0], "remove only the named packages from the target")
        lines.append(f"{kind} | {size} | {source} | {target} | {removal}")
    lines += ["", "Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).",
              "Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay."]
    return "\n".join(lines)
