---
title: Install pdfmd and its tools
type: guide
summary: How to install pdfmd, add optional PDF engines and tools, choose install folders and check for updates.
covers:
  - --install
  - --uninstall
  - --dry-run
  - --yes
  - --upgrade
  - --version
  - --doctor
  - --data-dir
  - --tools-dir
  - --fonts-dir
  - --emoji-dir
  - --typst-dir
  - --diagram-dir
  - --kits-dir
  - --templates-dir
  - --csl-dir
  - --math-dir
  - --ocr-data-dir
  - --graphviz-dir
  - --calibre-dir
  - --python-dir
  - --pikepdf-dir
  - --pandoc-dir
  - --translit-dir
  - --batchocr-dir
  - --tui-dir
  - version-check
  - version-check-cache-hours
status: verified
code:
  - lib/pdfmd_install/__init__.py:1037-1059@3ffbf127c56d
  - lib/pdfmd_install/__init__.py:1187-1260@3ffbf127c56d
  - lib/pdfmd_install/destinations.py:12-71@3ffbf127c56d
  - lib/pdfmd_install/pdf_tools.py:17-91@3ffbf127c56d
  - lib/pdfmd_install/provenance.py:16-188@3ffbf127c56d
  - lib/pdfmd_config/destinations.py:10-116@3ffbf127c56d
  - lib/pdfmd_doctor/fixes.py:15-55@3ffbf127c56d
---
# Install pdfmd and its tools {#install-guide}

This guide covers installing `pdfmd`, adding Pandoc, PDF engines and optional tools into `pdfmd`'s own folders, overriding install folders, and checking for newer releases.

## Before you start

`pdfmd` requires Python 3.9 or newer. YAML parsing is bundled as pure Python, and `pypdf` is the only required runtime dependency. For a speed-up on large YAML files, `pip install "pdfmd-cli[yaml]"` adds PyYAML (which may need a C compiler if no wheel exists for your Python).

## Steps

### 1. Install pdfmd

Choose one method for your platform:

- **pipx (recommended on Linux and macOS):**

  ```sh
  pipx install pdfmd-cli
  ```

- **uv:**

  ```sh
  uv tool install pdfmd-cli
  ```

- **pip on Windows:**

  ```powershell
  py -m pip install pdfmd-cli
  py -m pdfmd --setup
  ```

  If Python's `Scripts` folder is not on `PATH`, run `py -m pdfmd` and add it via `--setup` (Windows user PATH) or `py -m pdfmd --user-path add "C:\path\to\Python\Scripts"`, then reopen the terminal.

- **Homebrew (macOS, includes Pandoc and Typst):**

  ```sh
  brew tap aliperdehan/pdfmd https://github.com/aliperdehan/pdfmd
  brew trust aliperdehan/pdfmd
  brew install aliperdehan/pdfmd/pdfmd
  ```

- **Scoop (Windows, includes Python, Pandoc and Typst):**

  ```powershell
  scoop bucket add pdfmd https://github.com/aliperdehan/pdfmd
  scoop install pdfmd/pdfmd
  ```

- **Docker (Pandoc, Typst, Tectonic and default fonts included):**

  ```sh
  docker run --rm -v "$PWD":/work ghcr.io/aliperdehan/pdfmd report.md
  ```

  Add `--user "$(id -u):$(id -g)"` on Linux so output files keep your ownership.

- **From a source checkout:** clone the repository and run `python3 ~/pdfmd/pdfmd.py` (the `lib/` folder must sit beside `pdfmd.py`).

### 2. Install Pandoc, PDF engines and extras

Without Pandoc or a PDF engine, `pdfmd` still builds a plain PDF using its built-in renderer (see [Built-in fallback without Pandoc](#install-native)). For the full pipeline, run:

```sh
pdfmd --install full
```

`full` (alias `core`, `core:typst`) installs Pandoc (`pypandoc_binary`), Typst and `fonts:core` without admin rights. Use `core:tex` (alias `cortex`) for Pandoc, Tectonic and `fonts:core`.

Run `pdfmd --install` with no argument to list every install kind, its size, source, target folder and removal command without fetching anything. Common kinds:

- `pandoc`, `typst` — core Pandoc or Typst binary.
- `fonts:NAME[,NAME...]` and `emoji` — font packs (such as `fonts:core`, `fonts:cjk-sc`, `fonts:arabic`).
- `diagram:d2`, `diagram:dot`, `diagram:resvg`, `diagram:all` — diagram renderers (bare `diagram` lists choices).
- `math:katex`, `math:mathjax`, `math` — WeasyPrint math renderers (`math` installs `pymd2pdf` and `matplotlib` via pip, preserving `pdfmd`'s `md2pdf` launcher).
- `calibre` — `ebook-convert` via Homebrew/winget or a SHA-256-checked release download.
- `ocr:LANG[,LANG...]`, `batchocr`, `translit`, `tui` — OCR languages, scanned-PDF reading, transliteration and interactive setup.
- `eisvogel`, `template:SOURCE`, `csl:SOURCE`, `kit:SOURCE` — templates, citation styles and kits.

Use `--dry-run` before installing to preview the target paths and byte counts (for example `pdfmd --install typst --dry-run`).

To remove `pdfmd`-managed fonts, OCR languages or kits, run `pdfmd --uninstall fonts:NAME`, `ocr:LANG` or `kit:NAME`. Downloaded binaries and pip extras are removed by deleting the named tool or running `python -m pip uninstall`.

### 3. Choose install folders

By default, downloads go under `$XDG_DATA_HOME/pdfmd` (`~/.local/share/pdfmd` on Linux/macOS, `%LOCALAPPDATA%\pdfmd` on Windows), with kits, templates, CSL pins and macOS Calibre keeping their standard roots unless `data-dir` is set.

Override the root with `--data-dir DIR`, `PDFMD_DATA_DIR`, or `data-dir` in `--setup` / machine config. Specific overrides (`--tools-dir`, `--fonts-dir`, `--emoji-dir`, `--typst-dir`, `--diagram-dir`, `--kits-dir`, `--templates-dir`, `--csl-dir`, `--math-dir`, `--ocr-data-dir`, `--graphviz-dir`, `--calibre-dir`, `--python-dir`, `--pikepdf-dir`, `--pandoc-dir`, `--translit-dir`, `--batchocr-dir`, `--tui-dir`) beat `data-dir`. Every destination flag has a matching `PDFMD_*` environment variable and `--setup` row; see `docs/generated/options.md` and `docs/generated/settings.md` for the full list.

Because installed tools and kits can run code, document front matter and folder settings cannot change install folders (they emit `install-dir-untrusted-source`). `pdfmd` checks write access before downloading (`install-dir-unwritable`) and still reads previously installed assets from the original default folder (`install-dir-fallback`).

### 4. Install PDF tools

`qpdf`, `mutool` (alias `mupdf`), `poppler` and `ghostscript` are installed through Homebrew or winget (on Windows, `ghostscript` fetches the SHA-256-checked Artifex installer). `pikepdf` uses pip into the Python environment or `--pikepdf-dir`. Preview any of them with `--dry-run`, and pass `--yes` to skip the confirmation prompt in non-interactive runs (`pdf-tool-confirm`). Destination flags do not redirect system package managers.

### 5. Check for updates

Run `pdfmd --upgrade` to print the update command for your installation method (pipx, pip, Homebrew, Scoop or checkout). For example, from a checkout:

```text
$ python3 scripts/pdfmd --upgrade
Install source: checkout
Update the source checkout you run pdfmd from.
```

`pdfmd --upgrade` never modifies `pdfmd` itself. To show an opt-in notice on `pdfmd --version` when PyPI has a newer release, enable `version-check` in `--setup` or machine config (`version-check-cache-hours` controls how long the result is cached; see `docs/generated/settings.md`).

## Check the result

Run `pdfmd --version` to verify the command works, and `pdfmd --doctor` to check installed tools, fonts, config and cache:

```sh
pdfmd --version
pdfmd --doctor
```

To let `pdfmd` run its built-in installers for supported missing items without prompting, review `pdfmd --doctor --json` and run `pdfmd --doctor --fix` (unsupported advice is refused with `doctor-fix-refused`).

## Where to go next

- [Built-in fallback without Pandoc](#install-native)
- [Built-in docs and tab completion](#install-docs-completion)
- [Troubleshooting and `--doctor`](#tools-troubleshooting)
