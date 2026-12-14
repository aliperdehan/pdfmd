---
title: Install pdfmd and its tools
type: guide
summary: The short path to install pdfmd, add Pandoc, Typst and default fonts, and check your setup.
covers: []
status: draft
code:
  - lib/pdfmd_install/__init__.py:1222-1251@3ffbf127c56d
  - lib/pdfmd_doctor/fixes.py:15-55@3ffbf127c56d
---
# Install pdfmd and its tools {#install-guide}

This guide is the short path to install `pdfmd`, add Pandoc, Typst and the default fonts, and check that your machine can build PDFs.

## Before you start

`pdfmd` requires Python 3.9 or newer. YAML parsing is bundled as pure Python, and `pypdf` is the only required runtime dependency. For faster YAML parsing on large files, `pip install "pdfmd-cli[yaml]"` adds PyYAML (which may need a C compiler if no wheel is available for your Python).

## Steps

### 1. Install pdfmd

Choose one method for your platform:

- **pipx (Linux and macOS):**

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

  If Python's `Scripts` folder is not on `PATH`, run `py -m pdfmd` and add it through `--setup` (Windows user PATH) or `py -m pdfmd --user-path add "C:\path\to\Python\Scripts"`, then reopen the terminal.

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

- **Docker (includes Pandoc, Typst, Tectonic and default fonts):**

  ```sh
  docker run --rm -v "$PWD":/work ghcr.io/aliperdehan/pdfmd report.md
  ```

  On Linux, add `--user "$(id -u):$(id -g)"` so output files keep your ownership.

- **Source checkout:** clone the repository and run `python3 ~/pdfmd/pdfmd.py` (with `lib/` beside `pdfmd.py`).

### 2. Add Pandoc, Typst and default fonts

Without Pandoc or a PDF engine, `pdfmd` falls back to its built-in renderer (see [Built-in fallback without Pandoc](#install-native)). For the full pipeline without admin rights, run:

```sh
pdfmd --install full
```

`full` (alias `core`, `core:typst`) installs Pandoc, Typst and the default fonts (`fonts:core`). Use `core:tex` (alias `cortex`) for Pandoc, Tectonic and `fonts:core`.

Run `pdfmd --install` with no argument to print every optional install kind, its size, source, target folder and removal command. Each family has its own reference page:

- [Engines, Pandoc and Typst](#install-engines)
- [Fonts and emoji](#install-fonts)
- [Diagram tools](#install-diagrams)
- [Math renderers for WeasyPrint](#install-math)
- [PDF tools (`pikepdf`, `qpdf`, `mutool`, `poppler`, `ghostscript`)](#install-pdf-tools)
- [Calibre](#install-calibre)
- [OCR languages and `batchocr`](#install-ocr)
- [Templates, CSL styles and kits](#install-templates-csl-kits)
- [Terminal UI and transliteration](#install-tui-translit)
- [Install folders, checksums, `--uninstall` and `--upgrade`](#install-folders)

## Check the result

Verify the installation and check which tools, fonts and engines `pdfmd` finds:

```sh
pdfmd --version
pdfmd --doctor
```

To let `pdfmd` run its built-in installers for supported missing items without prompting, review `pdfmd --doctor --json` and run `pdfmd --doctor --fix` (unsupported advice is refused with `doctor-fix-refused`).

## Where to go next

- [Built-in fallback without Pandoc](#install-native)
- [Built-in docs and tab completion](#install-docs-completion)
- [Troubleshooting and `--doctor`](#tools-troubleshooting)
