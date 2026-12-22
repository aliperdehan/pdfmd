---
title: Math renderers for WeasyPrint
type: reference
summary: "How to install the math extras: md2pdf with offline math for the built-in renderer, and KaTeX and MathJax for math in WeasyPrint's PDFs."
covers:
  - install:math
  - install:math:katex
  - install:math:mathjax
status: draft
code:
  - lib/pdfmd_install/__init__.py:52-58@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:202-203@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:279-360@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:362-495@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:1036-1052@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:1187-1219@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:1245-1321@2ea71887cbe0
  - lib/pdfmd_install/catalogue.py:43-126@2ea71887cbe0
  - lib/pdfmd_install/destinations.py:13-71@2ea71887cbe0
  - lib/pdfmd_config/destinations.py:19-19@2ea71887cbe0
  - lib/pdfmd_config/destinations.py:84-87@2ea71887cbe0
  - lib/pdfmd_config/destinations.py:163-170@2ea71887cbe0
  - lib/pdfmd_html/__init__.py:17-105@2ea71887cbe0
  - lib/pdfmd_html/__init__.py:108-108@2ea71887cbe0
  - lib/pdfmd_html/__init__.py:135-162@2ea71887cbe0
  - lib/pdfmd_html/__init__.py:163-202@2ea71887cbe0
  - lib/pdfmd_html/__init__.py:240-262@2ea71887cbe0
  - lib/pdfmd_lua/weasyprint.lua:1-16@2ea71887cbe0
  - lib/pdfmd_lua/weasyprint.lua:175-275@2ea71887cbe0
  - lib/pdfmd_lua/mathjax.cjs:3-34@2ea71887cbe0
  - lib/pdfmd_lua/katex.cjs:4-27@2ea71887cbe0
  - lib/pdfmd_engines/native.py:14-40@2ea71887cbe0
  - lib/pdfmd_engines/native.py:85-98@2ea71887cbe0
  - lib/pdfmd_engines/native.py:150-154@2ea71887cbe0
  - lib/pdfmd_engines/native.py:227-233@2ea71887cbe0
  - lib/pdfmd_engines/__init__.py:394-410@2ea71887cbe0
  - lib/pdfmd_doctor/__init__.py:315-333@2ea71887cbe0
  - lib/pdfmd_doctor/fixes.py:10-35@2ea71887cbe0
  - lib/pdfmd_native/__init__.py:114-128@2ea71887cbe0
  - lib/pdfmd_native/__init__.py:816-840@2ea71887cbe0
  - lib/pdfmd_native/__init__.py:1585-1600@2ea71887cbe0
  - lib/pdfmd_base/__init__.py:230-245@2ea71887cbe0
  - lib/pdfmd_args/__init__.py:730-752@2ea71887cbe0
  - lib/pdfmd_args/__init__.py:1284-1323@2ea71887cbe0
  - lib/pdfmd_config/auto.py:25-63@2ea71887cbe0
  - lib/pdfmd_config/auto.py:139-152@2ea71887cbe0
  - lib/pdfmd_result/explain.py:247-249@2ea71887cbe0
  - lib/pdfmd_result/explain.py:270-273@2ea71887cbe0
  - lib/pdfmd_log/__init__.py:150-160@2ea71887cbe0
  - lib/pdfmd_help/__init__.py:70-74@2ea71887cbe0
---
# Math renderers for WeasyPrint {#install-math}

`pdfmd` has three math install kinds, and they serve two different renderers. `math` installs the Python packages behind the built-in `md2pdf` renderer, so documents built without Pandoc get real formulas. `math:katex` and `math:mathjax` install the renderers that typeset the math of a PDF made by WeasyPrint, which does not draw math itself. This page covers each kind in the program's own listing: what it is, what it needs, what it installs and where, how to remove it, and what happens when it is missing or fails.

Run `pdfmd --install` with no argument to see every kind, its size, source, target folder and removal command. The three math rows read:

```text
$ pdfmd --install
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
...
math | about 150 MB | pip: pymd2pdf, matplotlib (PyPI) | Python environment running pdfmd | pip uninstall pymd2pdf matplotlib
math:katex | about 1.5 MB, plus node if needed | download: KaTeX npm package; nodejs.org if needed | $S/data/pdfmd/katex + $S/data/pdfmd/bin | delete data/katex (shared node may be kept)
math:mathjax | about 12 MB, plus node if needed | download: MathJax npm packages, STIX Two font; nodejs.org if needed | $S/data/pdfmd/mathjax + $S/data/pdfmd/bin | delete data/mathjax (shared node may be kept)
...

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

In the example outputs on this page, `$S` is a scratch folder used as `XDG_DATA_HOME`. By default the Target column uses `~/.local/share/pdfmd` on Linux and macOS (Windows: `%LOCALAPPDATA%\pdfmd`).

## `math`

- **What it is:** pip-installs `pymd2pdf>=0.6,<0.7` and `matplotlib` from PyPI into the Python environment that runs `pdfmd`. `pymd2pdf` is the ReportLab-based renderer `pdfmd` uses when Pandoc is not available; `matplotlib` lets it render formulas offline.
- **When to use it:** when you build documents without Pandoc and want the built-in `md2pdf` renderer with real math, footnotes, bookmarks and syntax-highlighted code. It is the pip route for the built-in renderer only; it does nothing for WeasyPrint's PDFs.
- **What it needs:** Python 3.11 or newer. On an older Python, `pdfmd --install math` prints `pymd2pdf needs Python 3.11 or newer; this is X. Install pdfmd with a newer Python (pipx install pdfmd-cli).` and stops.
- **What it installs and where:** about 150 MB into the Python environment running `pdfmd` (or under `--math-dir` / `--python-dir` if set). When that Python is managed by the system (PEP 668, `externally-managed-environment` on Homebrew or Debian), `pdfmd` installs into its own versioned folder instead, `~/.local/share/pdfmd/python/<major.minor>` (one per Python version, for example `python/3.14`), and emits the note `install-managed-python`. Nothing is installed into the system's Python. The command it prints is `INSTALL  math (about 150 MB): <python> -m pip install pymd2pdf>=0.6,<0.7 matplotlib`.
- **Removal:** `pip uninstall pymd2pdf matplotlib` with the Python that runs `pdfmd` (`python -m pip uninstall pymd2pdf matplotlib`). `--uninstall` does not accept `math`; only fonts, OCR languages and kits can be uninstalled that way.
- **Platform differences and failures:** `pymd2pdf` owns the same console-script name `md2pdf` as `pdfmd-cli`, so its install can replace `pdfmd`'s own `md2pdf` script in the same bin folder. `pdfmd` saves the bytes and mode of its installed `md2pdf` (and `md2pdf.exe`, `md2pdf-script.py`) and restores them after pip, even when pip fails, so the launcher `pdfmd` ships keeps working. If pip fails, `pdfmd` prints `pip failed. Install by hand: pip install "pdfmd-cli[math]"`.
- **What happens when it is missing:** the built-in renderer falls back to `inkmd`, which cannot typeset math at all: every formula is set as readable text (Greek as Unicode, `x^2` as superscripts and subscripts, `\frac{a}{b}` as a/b, display math centred). `pdfmd` says so once, for example `N math expression(s) set as plain text (Unicode, sub/superscripts, display math centred); inkmd cannot typeset math -- `pdfmd --install math` does`. With `md2pdf` but no `matplotlib`, formulas that need the network (Kroki) are left untouched and `pdfmd` says `N math expression(s) need matplotlib or network access (Kroki) -- `pdfmd --install math` installs matplotlib`. With `md2pdf` and `matplotlib`, only the formulas matplotlib's mathtext cannot read become text, and `pdfmd` says `N formula(e) matplotlib cannot read set as plain text`.

```text
$ pdfmd --install math --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
math | about 150 MB | pip: pymd2pdf, matplotlib (PyPI) | Python environment running pdfmd | pip uninstall pymd2pdf matplotlib

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## `math:katex`

- **What it is:** downloads KaTeX 0.18.9 from the npm registry (`https://registry.npmjs.org/katex/-/katex-0.18.9.tgz`), checks it against the SHA-256 pinned in `pdfmd`, and unpacks only `katex.min.js`, `katex.min.css`, `contrib/mhchem.min.js` (for `\ce` reactions), the `fonts/` folder and the licence. The archive is unpacked into a staging folder and moved into place atomically; an incomplete archive is refused with `does not have KaTeX's script, stylesheet and fonts`.
- **When to use it:** when you build PDFs with WeasyPrint (`-e weasyprint`, or a document that falls back to it) and want its math typeset. KaTeX alone typesets all of it; with MathJax installed, KaTeX takes the formulas MathJax cannot read.
- **What it needs:** node. When no node is on `PATH`, `pdfmd` emits the note `katex-node` (`KaTeX runs with node, which is not on PATH: pdfmd fetches node's own release (a package manager would do too: <hint>)`, where `<hint>` is `brew install node` on macOS, `winget install OpenJS.NodeJS.LTS` on Windows or `sudo apt install nodejs (or your package manager)` on Linux) and downloads node's newest long-term-support release for this machine from nodejs.org, about 30 MB download and 120 MB on disk, checked against nodejs.org's SHA-256 lists, into pdfmd's tools folder.
- **What it installs and where:** about 1.5 MB into `~/.local/share/pdfmd/katex/0.18.9` (the `math-dir` setting moves the parent). After unpacking, `pdfmd` runs node on `pdfmd_lua/katex.cjs` with the test formula `x^2` (a 60-second timeout) and checks the answer contains KaTeX's HTML.
- **Removal:** delete the `~/.local/share/pdfmd/katex` folder. The node `pdfmd` fetched may be kept: other tools use it too.
- **Platform differences and failures:** the download is checked against a pinned SHA-256, so a changed or corrupted archive is refused (`SHA-256 mismatch for ...`). If node cannot typeset with the installed KaTeX, `pdfmd` prints `KaTeX was installed in <folder> but node (<node>) could not typeset with it: <problem>` and the install fails. The success line reads `Installed KaTeX 0.18.9 in <folder> (delete the folder to remove it): a PDF made by WeasyPrint now typesets its math, with node <node>.`
- **What happens when it is missing:** WeasyPrint prints the math as text: simple formulas in Unicode, the others as their TeX, with one `WARN` (`weasyprint-math-text`). A formula KaTeX cannot read stays text, with one `WARN` for all of them (`weasyprint-formula`); if KaTeX fails to run, a `WARN` (`weasyprint-katex-failed`) says so.

```text
$ pdfmd --install math:katex --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
math:katex | about 1.5 MB, plus node if needed | download: KaTeX npm package; nodejs.org if needed | $S/data/pdfmd/katex + $S/data/pdfmd/bin | delete data/katex (shared node may be kept)

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```


## `math:mathjax`

- **What it is:** downloads MathJax 4.1.3 and the STIX Two math font from the npm registry (`https://registry.npmjs.org/@mathjax`), checks each package against the SHA-256 pinned in `pdfmd`, and unpacks only what `pdfmd` needs: the TeX input, the CHTML output and the bundle that loads them (not the sources, the other outputs, the accessibility and speech code, nor the other input languages), plus the font's CHTML script and its woff2 files.
- **When to use it:** when you build PDFs with WeasyPrint and want the widest math coverage. MathJax is asked first; KaTeX, when installed, takes the formulas MathJax cannot read.
- **What it needs:** node, fetched the same way as for KaTeX (the note is `diagram-node` here). The install prints `INSTALL  MathJax 4.1.3 and the math fonts stix2 (downloads: 7.5 MB and stix2 4.8 MB; about 1 MB on disk for MathJax and 1 MB per font): https://registry.npmjs.org/@mathjax`.
- **What it installs and where:** about 12 MB to download and about 2 MB on disk into `~/.local/share/pdfmd/mathjax/4.1.3` (the `math-dir` setting moves the parent). After unpacking, `pdfmd` runs node on `pdfmd_lua/mathjax.cjs` with the test formula `\hat{x}^2` (a 120-second timeout) and checks the answer contains MathJax's `mjx-container`.
- **Removal:** delete the `~/.local/share/pdfmd/mathjax` folder. The node `pdfmd` fetched may be kept.
- **Platform differences and failures:** each package is pinned and SHA-256 checked. A font an earlier install already put in the folder is skipped, and an earlier install's other fonts stay. If node cannot typeset with the installed MathJax, `pdfmd` prints `MathJax was installed in <folder> but node (<node>) could not typeset with it: <problem>` and the install fails. The success line reads `Installed MathJax 4.1.3 in <folder> (delete the folder to remove it): a PDF made by WeasyPrint now has its math typeset by MathJax (KaTeX, when installed, takes what MathJax cannot read), with node <node>.`
- **What happens when it is missing:** the math is typeset by KaTeX when that is installed, or printed as text when neither is. MathJax's other math fonts (New Computer Modern, TeX Gyre Termes, Pagella and DejaVu) are not offered yet: their tall delimiters built from pieces came out broken in WeasyPrint.

```text
$ pdfmd --install math:mathjax --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
math:mathjax | about 12 MB, plus node if needed | download: MathJax npm packages, STIX Two font; nodejs.org if needed | $S/data/pdfmd/mathjax + $S/data/pdfmd/bin | delete data/mathjax (shared node may be kept)

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## How the pieces work together

WeasyPrint does not draw MathML, Pandoc's default HTML math: each formula would be printed twice as flat text. For `-e weasyprint`, `pdfmd` gives Pandoc `--math-method=plain` (or `--html-math-method=plain` on middle 3.x Pandoc; nothing on older Pandoc where plain is the default) so simple formulas appear in Unicode and the others as their TeX, unless the command line chooses the math itself, and `pdfmd_lua/weasyprint.lua` says once that the math is text.

With the renderers installed, the filter typesets the math before WeasyPrint prints it. `pdfmd` passes the folders and node as Pandoc variables (`pdfmd-katex`, `pdfmd-katex-url`, `pdfmd-katex-node`, `pdfmd-katex-scale` when the body font's x-height is known, `pdfmd-mathjax`, `pdfmd-mathjax-font`, `pdfmd-mathjax-node`, and `pdfmd-body-xheight` when the body font is not the one the math font is made for). MathJax is asked first, in one node call; KaTeX takes the rest in a second call when it is there. The page links the renderer's stylesheet and fonts, and `pdfmd`'s own style rules undo the places where WeasyPrint draws MathJax's output a little off (an accent three points over its letter, a fraction's denominator too low, a bar that ran past its letter). The math font that goes with the body font is chosen from a table (STIX Two Text gets STIX Two's); a body font that is not there gets STIX Two's, sized to the body font's x-height.

- **MathJax and KaTeX both:** a formula MathJax cannot read goes to KaTeX, and a `NOTE` (`weasyprint-katex-fallback`) says how many. A formula neither reads stays text, with one `WARN` (`weasyprint-formula`).
- **MathJax only:** a formula it cannot read stays text, with one `WARN` (`weasyprint-mathjax-text`).
- **KaTeX only:** a formula it cannot read stays text, with one `WARN` (`weasyprint-formula`).
- **MathJax could not run:** a `WARN` (`weasyprint-mathjax-failed`) says whether KaTeX typesets the formulas or they are printed as text.
- **KaTeX could not run:** a `WARN` (`weasyprint-katex-failed`) says how many formulas are printed as text.
- **Neither installed:** the math is Pandoc's plain math, with one `WARN` (`weasyprint-math-text`) that names `-e typst` and the two install kinds.

`--no-auto mathjax` leaves the math to KaTeX (or to text when KaTeX is not there). The same name works in a document's `pdfmd-options.no-auto` front matter; an unknown kind there is a usage error. A math option of your own (`--mathml`, `--math-method=...`) is kept and wins over the filter.

## Options and keys

- `--math-dir` (in the `setup` help group): the parent of the `katex` and `mathjax` folders and of the versioned Python math packages. It overrides the data root for both renderers. The environment variable `PDFMD_MATH_DIR` does the same.
- `--no-auto mathjax`: turns off MathJax for WeasyPrint's PDFs, leaving the math to KaTeX or to text.
- `pdfmd-options.no-auto` (document front matter): the same names, per document.

The type and default of each setting are in the generated reference; this page does not repeat them.

## What `--doctor` says

`pdfmd --doctor` checks `weasyprint-math` when WeasyPrint is on `PATH` and reports what it finds:

- both renderers: `typeset by MathJax <version> (fonts <fonts>), KaTeX <version> for what MathJax cannot read (node <node>)`;
- MathJax only: `typeset by MathJax <version> (fonts <fonts>; node <node>), a formula it cannot read is printed as text`;
- KaTeX only: `typeset by KaTeX <version> (node <node>); MathJax typesets more of it (pdfmd --install math:mathjax)`;
- neither: `printed as text, no MathJax or KaTeX`.

The fix hint is `pdfmd --install math:mathjax`, or `pdfmd --install math:katex` when only KaTeX is missing. `pdfmd --doctor --fix` maps the check to `math:mathjax` (so it installs MathJax when missing, and refuses the `math:katex` suggestion when MathJax is already present). The `--check-dependencies` output names the same two renderers (when WeasyPrint is on `PATH`) and the `md2pdf` and `matplotlib` packages, each with the install command that adds it.

## Pitfalls

- `math` and the two WeasyPrint renderers are unrelated: installing `math` does nothing for WeasyPrint's PDFs, and installing `math:katex` or `math:mathjax` does nothing for the built-in renderer.
- `math:katex` and `math:mathjax` need node. When there is none on `PATH`, `pdfmd` fetches node's own release (about 30 MB download, 120 MB on disk); a package manager would do too, and the note names the command for your system.
- `--uninstall` does not accept any math kind. Remove `math` with pip, and the two renderers by deleting their folders.
- A formula neither renderer reads (a macro from your LaTeX preamble, say) stays text, with one `WARN` for all of them. Typst or a LaTeX engine typesets it.
- The math fonts other than STIX Two are not offered yet for MathJax; their tall delimiters came out broken in WeasyPrint.

## Related

- [Install pdfmd and its tools](#install-guide)
- [Built-in fallback without Pandoc](#install-native)
- [Install folders, checksums, `--uninstall` and `--upgrade`](#install-folders)
- [PDF engines, fallback chain and math in WeasyPrint](#routes-pdf-engines)