---
title: Installing Pandoc, Typst, Tectonic and TeX engines
type: reference
summary: How to install Pandoc, Typst, Tectonic and the composite core packs, and how pdfmd discovers TeX Live and MiKTeX.
covers:
  - install:pandoc
  - install:typst
  - install:core
  - install:core:typst
  - install:core:tex
  - install:cortex
  - install:full
  - install-typst-checksum
status: verified
code:
  - lib/pdfmd_install/__init__.py:52-199@841904dfc80e
  - lib/pdfmd_install/__init__.py:979-1035@841904dfc80e
  - lib/pdfmd_install/__init__.py:1245-1321@841904dfc80e
  - lib/pdfmd_install/catalogue.py:43-140@841904dfc80e
  - lib/pdfmd_engines/native.py:23-65@841904dfc80e
  - lib/pdfmd_engines/tools.py:32-58@841904dfc80e
  - lib/pdfmd_engines/tools.py:269-360@841904dfc80e
  - lib/pdfmd_engines/tools.py:511-589@841904dfc80e
  - lib/pdfmd_doctor/tools.py:12-40@841904dfc80e
---
# Installing Pandoc, Typst, Tectonic and TeX engines {#install-engines}

`pdfmd` drives Pandoc and an installed PDF engine for full document builds. Without them, it falls back to a built-in renderer (see [Built-in fallback without Pandoc](#install-native)). This page covers every engine-related `pdfmd --install` kind, as well as TeX Live and MiKTeX discovery.

## `pandoc`

- **What it is:** Installs `pypandoc_binary` from PyPI via `pip` so `pdfmd` has a working `pandoc` executable without a system package manager.
- **When to use it:** On machines without Pandoc, or when your installed Pandoc is older than 3.1.3 (the oldest version `pdfmd` is tested with).
- **What it needs:** Python 3.9+, `pip`, and PyPI access.
- **What it installs and where:** Downloads about 35 MB into the Python environment running `pdfmd`. If that Python is system-managed (PEP 668, `externally-managed-environment` on Homebrew or Debian), `pdfmd` installs into its own versioned folder (`python/<major.minor>` under data root) and emits `install-managed-python`. Override the target with `--pandoc-dir` or `--python-dir` (see [Install folders](#install-folders)).
- **Removal:** Run `python -m pip uninstall pypandoc_binary` using the Python that runs `pdfmd`, or delete the package from your `--pandoc-dir` target.
- **Platform differences and failures:** A `pandoc` already on `PATH` takes precedence over `pypandoc_binary`. If Pandoc is missing, builds use the native renderer (`native-selected`). If Pandoc is older than 3.1.3, the first build emits `pandoc-old` once. If `pip` fails, `pdfmd` prints `pip failed. Install by hand: pip install "pdfmd-cli[pandoc]"`.

```text
$ python3 scripts/pdfmd --install pandoc --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
pandoc | about 35 MB download | pip: pypandoc_binary (PyPI) | Python environment running pdfmd | pip uninstall pypandoc_binary
```

## `typst`

- **What it is:** Downloads the latest `typst` release binary from `github.com/typst/typst`.
- **When to use it:** When you want a fast standalone PDF engine without installing TeX.
- **What it needs:** Network access to GitHub on Linux (`x86_64`, `aarch64`), macOS (`x86_64`, `aarch64`), or Windows (`x86_64`, `aarch64`).
- **What it installs and where:** Downloads about 15 MB (`typst-<target>.tar.xz`, or `.zip` on Windows). When GitHub's API returns a SHA-256 digest, `pdfmd` verifies it and emits `install-typst-checksum`. It extracts `typst` (or `typst.exe`) into `--typst-dir` if set, otherwise `tools-dir` (`bin` under data root), then runs `typst --version`.
- **Removal:** Delete `typst` (or `typst.exe`) from that tools folder.
- **Platform differences and failures:** If GitHub's API is unreachable or rate-limited, `pdfmd` falls back to `releases/latest/download/...` without a checksum and emits a note. `pdfmd` requires Typst 0.12 or newer; an older Typst is treated as missing (`-e typst` stops with upgrade advice, engine lists skip it, and automatic chains log `SKIP`).

```text
$ python3 scripts/pdfmd --install typst --dry-run
NOTE  the TeX user tree (font names, formats) cannot be written (a read-only home?): this run uses a temporary folder instead, removed when it ends; the first build is slower and nothing else differs
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
typst | about 15 MB download | download: typst/typst GitHub release | /var/folders/35/5xz8j5md0gz5y_7s0nk562sw0000gn/T/site.lI6zG2/data/pdfmd/bin | delete typst in tools folder

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## `core`, `core:typst` and `full`

- **What they are:** Composite installs that run `pandoc`, `typst`, and `fonts:core` (STIX Two, JetBrains Mono, Noto Serif and symbols) in one command. `core` and `core:typst` are aliases for `full`.
- **When to use them:** On a fresh machine when you want the complete Pandoc + Typst pipeline in one command without admin rights.
- **What they need:** Same requirements as `pandoc`, `typst`, and `fonts:core`.
- **What they install and where:** About 58 MB total download (Pandoc 35 MB, Typst 15 MB, fonts 8 MB). Each component goes to its own target (`pandoc` Python folder, `typst` tools folder, and `fonts-dir`).
- **Removal:** Remove each piece individually: `python -m pip uninstall pypandoc_binary`, delete `typst` in the tools folder, and run `pdfmd --uninstall fonts:core`.
- **Platform differences and failures:** Stops at the first component that fails. Follows each component's platform rules.

```text
$ python3 scripts/pdfmd --install full --dry-run
NOTE  the TeX user tree (font names, formats) cannot be written (a read-only home?): this run uses a temporary folder instead, removed when it ends; the first build is slower and nothing else differs
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
full | Pandoc 35 MB, Typst 15 MB and fonts 8 MB (about 58 MB download) | pip: pypandoc_binary; download: typst/typst GitHub release and fonts:core | Python environment running pdfmd + /var/folders/35/5xz8j5md0gz5y_7s0nk562sw0000gn/T/site.lI6zG2/data/pdfmd/bin + /var/folders/35/5xz8j5md0gz5y_7s0nk562sw0000gn/T/site.lI6zG2/data/pdfmd/fonts | pip uninstall pypandoc_binary; delete typst in tools folder; --uninstall fonts:core

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## `core:tex` and `cortex` (Tectonic)

- **What they are:** Composite installs of `pandoc`, the standalone `tectonic` XeTeX-based engine (`github.com/tectonic-typesetting/tectonic`), and `fonts:core`. `cortex` is an alias for `core:tex`. There is no standalone `--install tectonic` kind; passing `tectonic` is rejected as an invalid `--install` choice.
- **When to use them:** When you need LaTeX output on a machine without TeX Live or MacTeX. On its first run for a document, Tectonic fetches the TeX packages that document uses (about 100 MB over time) and caches them locally.
- **What they need:** Network access to GitHub on Linux (`x86_64`, `aarch64`), macOS (`x86_64`, `aarch64`), or Windows (`x86_64` only; Windows ARM64 has no listed Tectonic target).
- **What it installs and where:** About 53 to 65 MB total download (Pandoc 35 MB, Tectonic 10 to 22 MB, fonts 8 MB). `tectonic` (or `tectonic.exe`) is placed in `tools-dir` (`bin` under data root; `--typst-dir` does not apply).
- **Removal:** Run `python -m pip uninstall pypandoc_binary`, delete `tectonic` in the tools folder, and run `pdfmd --uninstall fonts:core`.
- **Platform differences and failures:** Unlike `typst`, `install_tectonic` refuses to download if GitHub returns no release asset with a SHA-256 digest (for example when offline or rate-limited), advising `brew install tectonic` or `tectonic-typesetting.github.io`.

```text
$ python3 scripts/pdfmd --install core:tex --dry-run
NOTE  the TeX user tree (font names, formats) cannot be written (a read-only home?): this run uses a temporary folder instead, removed when it ends; the first build is slower and nothing else differs
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
core:tex | Pandoc 35 MB, Tectonic 10 to 22 MB and fonts 8 MB (about 53 to 65 MB download) | pip: pypandoc_binary; download: tectonic-typesetting/tectonic GitHub release and fonts:core | Python environment running pdfmd + /var/folders/35/5xz8j5md0gz5y_7s0nk562sw0000gn/T/site.lI6zG2/data/pdfmd/bin + /var/folders/35/5xz8j5md0gz5y_7s0nk562sw0000gn/T/site.lI6zG2/data/pdfmd/fonts | pip uninstall pypandoc_binary; delete tectonic in tools folder; --uninstall fonts:core

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## TeX Live and MiKTeX

`pdfmd` does not install TeX Live, MacTeX, or MiKTeX. Install them with your system package manager or distribution installer (`brew install --cask mactex-no-gui`, `sudo apt install texlive-xetex`, `sudo dnf install texlive-xetex`, `sudo pacman -S texlive`, or the TeX Live / MiKTeX installer on Windows).

When no TeX engine (`lualatex`, `xelatex`, `pdflatex`, `latexmk`) is on `PATH`, `pdfmd` searches standard install locations for its own runs, newest year first:

- **Linux and macOS:** `/usr/local/texlive/*/bin/*`, `~/texlive/*/bin/*`, `/Library/TeX/texbin`, `/usr/texbin`.
- **Windows:** `%SystemDrive%\texlive\*\bin\*`, `texlive\*\bin\*` under `%ProgramFiles%`, `%ProgramW6432%`, `%ProgramFiles(x86)%` and `%USERPROFILE%`, plus MiKTeX under `%LOCALAPPDATA%\Programs\MiKTeX\miktex\bin\x64` and `%ProgramFiles%\MiKTeX*\miktex\bin\x64`.

If TeX is installed somewhere else and not on `PATH`, set `PDFMD_TEX_BIN` to its bin folder (`PDFMD_TEX_BIN` is checked only when no TeX engine is on `PATH`, and falls back to the standard locations if empty or missing).

## How pdfmd finds engines and Windows notes

`pdfmd` searches for engines in this order:

1. **Config or CLI pins:** `pandoc-path` (`--pandoc-path`) and `typst-path` (`--typst-path`). A pin pointing to nothing emits `tool-pin-missing` once and falls back to `PATH`.
2. **`PATH`:** System-installed `pandoc`, `typst`, and TeX engines on `PATH` always win over `pdfmd`'s managed copies.
3. **Managed folders:** `destination("typst")`, `tools-dir`, and `pypandoc_binary`'s `files/` directory are appended behind `PATH`.
4. **Windows probes:** If still not found on Windows, `pdfmd` checks usual installer folders (`%ProgramFiles%\Pandoc`, `%LOCALAPPDATA%\Pandoc`, `%LOCALAPPDATA%\Microsoft\WinGet\Links`, `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Typst.Typst_*\typst-*`) and the Windows `App Paths` registry, appending found folders behind `PATH`.

Run `pdfmd --check-dependencies` or `pdfmd --doctor` to see where each engine was found (`PATH`, `options.*`, `managed`, `bundled`, `PDFMD_TEX_BIN`, or `installation`):

```text
$ python3 scripts/pdfmd --check-dependencies
OK    pandoc  (/opt/homebrew/bin/pandoc)
OK    1. lualatex  (/Library/TeX/texbin/lualatex)
...
OK    5. tectonic  (/opt/homebrew/bin/tectonic)
OK    6. typst  (/opt/homebrew/bin/typst)
```

## Related

- [Install pdfmd and its tools](#install-guide)
- [Built-in fallback without Pandoc](#install-native)
- [Install folders, checksums, `--uninstall` and `--upgrade`](#install-folders)
- [PDF engines, fallback chain and math in WeasyPrint](#routes-pdf-engines)
