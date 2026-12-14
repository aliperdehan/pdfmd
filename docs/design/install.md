# Design: install, upgrade and distribution (draft 1, public-safe body)
True as of pdfmd 3.35.50 (2026-12-14, PDF tool installers).
True as of pdfmd 3.35.47 (2026-12-14, offline Eisvogel installation).
True as of pdfmd 3.35.46 (2026-12-14, per-file font previews).
True as of pdfmd 3.35.45 (2026-12-14, absolute install paths).
True as of pdfmd 3.35.37 (2026-12-13, individual install kinds).
True as of pdfmd 3.35.36 (2026-12-13, lookup after a move).
True as of pdfmd 3.35.35 (2026-12-13, Python install targets).
True as of pdfmd 3.35.34 (2026-12-13, downloaded assets).
True as of pdfmd 3.35.33 (2026-12-13, fonts and tools).
True as of pdfmd 3.35.32 (2026-12-13, install root).
True as of pdfmd 3.35.16 (2026-12-13, doctor repairs).
True as of pdfmd 3.34.613 (2026-12-07, generated reference in distribution).
True as of pdfmd 3.34.195 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
Marks: [exists] found in the checkout by that script; [docs] documented (README install sections, docs/reference.md, `--help`, the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3dk (install source, `--upgrade`), 3dx (lean install), 3ei (`--install` consistency), 3ed (distribution inside the repository), 3di (batchocr install and pin), 3db (CI coverage), D127/D128 (licence, DOI), N146 decisions q61 (upgrade), 3dt (tool-path keys), 3do (Colophon install names).

## 1. Current truth (one screen)
- pdfmd is one pure-Python wheel (`pdfmd-cli` on PyPI; command `pdfmd`) plus the pdfmd_* packages under `lib/`; a checkout runs through `pdfmd.py`/`scripts/pdfmd`; shipped forms: pip/pipx, Homebrew (the formula lives in this repository, `Formula/pdfmd.rb`, bumped by the release workflow), Scoop (`bucket/pdfmd.json`), a zipapp, Docker images (four variants, two architectures). [docs]
- The wheel and zipapp carry the Markdown used by `--doc`, including the generated
  reference index and its five pages.
- `pdfmd --install KIND` fetches tools into pdfmd's own folders with pinned versions and checked downloads (SHA-256), no admin rights: Pandoc, Typst, fonts, OCR languages, diagram tools (d2, Graphviz, resvg), Calibre, batchocr, math extras, kits and more. `full`/`core` = Pandoc + Typst + the default fonts; `core:tex`/`cortex` = Pandoc + Tectonic. A bare `--install` prints the table of every kind. [docs]
- `pdfmd --doctor` and `--check-dependencies` report what is present; the tool-path keys (`pandoc-path`, `typst-path`, `soffice-path`, `dot-path`, `mmdc-path`, `poppler-path`, `tesseract-path`, `chrome-path`) can pin a copy of a tool. [docs]
- `pdfmd --upgrade` is GUIDANCE-ONLY: it detects how this copy was installed (pipx, pip, Homebrew, Scoop, checkout), names the owning command, and never upgrades itself; a cached opt-in "newer version exists" notice on `--version` uses `version-check` and `version-check-cache-hours` (default 24 h, a setting; the notice itself is opt-in). [exists: lib/pdfmd_install, lib/pdfmd_args; tests/test_upgrade.py]
- Licence: MIT OR Apache-2.0 (dual; `LICENSE-MIT`, `LICENSE-APACHE`; pyproject license expression covers the vendored pieces); `CITATION.cff` exists. A Zenodo DOI is minted ONLY for 4.0, by publishing one GitHub Release by hand; no workflow may create GitHub Releases. [exists; entry D128]

The explicit `--doctor --fix` operation uses a fixed mapping of check IDs to
built-in installers in `pdfmd_doctor.fixes`. It checks the complete advice,
deduplicates installers and disables prompts. External commands are refused.

## 2. `--install` kinds and the rules behind them [docs; consistency decisions: entry]
- Interrupted template or CSL HTTP responses report an install error rather than a traceback. Sources of each kind: a pip package into pdfmd's folder (`--target` when the Python is PEP 668 managed), a pinned download of a release asset with a SHA-256 check, or the system package manager offered with a prompt. `core`/`full`/`cortex` ALSO install the default fonts (`fonts:core`: STIX Two, JetBrains Mono, Noto Serif, symbols; about 8 MB) (3ei option A). A bare `diagram` LISTS (an accidental install happened once); `diagram:d2`/`diagram:dot`/`diagram:resvg` install.
- Calibre: the prompt's default answer (the package manager when there is one, else the SHA-256-checked download); with no prompt (no terminal, `PDFMD_NO_PROMPT=1`) the default answer is taken and one line names the method that ran. A real install check (a venv with a narrow PATH) passed on 2026-11-17 and was cleaned up.
- batchocr: `pdfmd --install batchocr` pip-installs a pinned git tag; `BATCHOCR_TAG` in `lib/pdfmd_routing` is `v1.3.8` since 3.34.190, tagged and pushed (verified 2026-12-01); a fresh machine therefore reads `.txt` (needs 1.2.5+). A later tag is never picked up automatically: moving the pin is a manual step (an unpinned/latest-tag mode is an open idea).
- Known gap: `pdfmd --install math` pip-installs `pymd2pdf`, whose own `md2pdf` script can replace pdfmd's in the same bin folder. [entry]
- `--uninstall` covers only fonts, OCR languages and kits installed by pdfmd (`uninstall_kind`); the docs need a table of every install kind (size, removal, whether `--check-dependencies` reports it) decided together with the lean install.

<!-- Eisvogel v3.5.1, https://github.com/Wandmalfarbe/pandoc-latex-template/releases/tag/v3.5.1 -->
D206 #49. `--install eisvogel` copies the bundled LaTeX template, BSD-3-Clause
licence and provenance into a template pin. The dry run lists all three files.
Keep local then bundled then installed name precedence. An explicit path selects
the copy. A newer release through the kit tier remains open.

### PDF tools (3dv)

The explicit kinds `qpdf`, `mutool` (alias `mupdf`), `poppler` and `ghostscript`
use Homebrew or, on Windows, exact winget names and a separate Ghostscript
installer. pdfmd_install.pdf_tools shares the command with the offline preview.
System installs require confirmation or `--yes` and choose their own folders.
For Windows Ghostscript require a matching x86 or x64 Artifex release asset and
a verified SHA-256 before running the downloaded installer in a temporary folder.
The `pikepdf` kind uses the pip route below. Its `pikepdf-dir` override and
PEP 668 fallback also apply to the preview. None joins a group or doctor repair.

### Install folders (D268 #1, D269 #7)

The data root takes the command line, PDFMD_DATA_DIR, per-install options,
user options and the platform default in that order. A flag also keeps its
Pandoc meaning on builds (D229). Cache and config roots are independent.
Install settings use only these trusted sources. Executables and kit code can
run from these paths, so even folder trust cannot authorise a project to set
them. Front matter, folder settings and metadata give
`install-dir-untrusted-source`. Setup offers them only for this machine.
A specific destination wins over the root, even when the root comes from
a stronger layer. The fonts-dir and tools-dir settings replace the fonts and
bin subfolders, respectively. Tool pins and system PATH keep their priority.
The root also covers kits, template and CSL pins (including Office references),
KaTeX and MathJax, OCR languages, Graphviz and Calibre downloads. Each has its own
override in pdfmd_config.destinations. The math pair shares math-dir. Without
settings the config, cache and macOS Applications exceptions remain. The rolling
CSL cache, download receipts and system package managers stay independent.
A configured Python destination uses pip --target directly, keeping the existing
major.minor layout. A kind's override wins over python-dir and then data-dir.
Python searches these folders after its own environment and before the old
managed location. Unconfigured pip still follows its normal PEP 668 route.
Typst and diagram executables can override tools-dir. Shared node and Tectonic
stay in tools-dir. The emoji package can override fonts-dir, including in font
groups. The composite core, full and cortex installs follow their components.
The install table, lists, notes and doctor show absolute destination paths.
Keep the spelling of links and use the platform's path separators. The normal
shortening of paths in build messages does not apply to these destinations.
A bare install or a dry run lists targets. A write probe checks the chosen
folders before downloading, including the components of a group.

D274. A dry run for fonts:NAME or emoji reads the package catalogue and checks
each file in the chosen and original locations. The plan counts unpacked bytes,
skipping existing files in its missing total. A real refresh still replaces a
package as a unit. Remote styles and kits have no local catalogue of their files.

Read a managed asset from the chosen folder first, then the original default.
The first fallback in a command emits `install-dir-fallback`. Do not migrate files.
Installs, refreshes and removals use only the chosen destination. Tool pins,
PATH, project styles and explicit kit locations retain their own precedence.
Pandoc's --template and --csl are exact pass-through options, never shortened
forms of install flags. Further installer work remains in section 6.

## 3. Upgrade design (decided by the author in N146 decisions q61)
- B now: guidance-only `--upgrade` + the opt-in cached notice (built). Ownership of an upgrade is not derivable from pip metadata alone (Scoop installs with pip inside its own environment), so a copy whose owner cannot be determined (plain pip, Scoop, Homebrew copies with no record) gets NO automatic upgrade: pdfmd prints the owning command. An auto-upgrade is only for a positively identified, supported install.
- A later: pdfmd gets its own installer (`pdfmd --install pdfmd`?): a fresh pipx/uv environment plus a verified ownership record written at install by pdfmd's own routes, so `--upgrade` can upgrade recorded copies. A read-only DESIGN report (where the record lives, pipx vs uv, Windows, rollback, existing copies) was commissioned; its findings are in the notes' investigation DA (read; it needs the author's answers: four questions, postponed).
- The default cache lifetime of the notice is 24 h as a `pdfmd-options` key (mechanical choice by Claude; the author may change it).

## 4. Lean install (3dx; NOT built)
- Idea: a core distribution with only what every build needs, the optional packages as extras (`pip install "pdfmd-cli[full]"`, `[office]`, `[native]`, `[gui]`); `pdfmd-cli` itself stays the FULL default so nobody's install loses a feature; the lean one is opt-in. Same repository, several pyproject files, no repository split at first.
- Precondition (the real work): every call into an optional package survives its absence with ONE message ("feature X needs pip install …"), and CI gets a core-only leg (install the core, run the suite with optional tests skipped). The vendored inkmd (about 2.7 MB; the "no Pandoc" tier) is the first cut. The package boundary audit (which package is imported at module top, which lazily) comes first. The author approved the direction (N144 #17: "optimisation is something good"); a separate core distribution only if the CI leg shows a real saving.
- Startup: heavy imports are lazy (pypdf, urllib, ssl, importlib.metadata since 3.32.55); the module-count check (`import pdfmd` loads N modules) and a timed `--version` are standing checks; `scripts/pdfmd` launcher caches bytecode. A lone copy of `pdfmd.py` without `lib/` stops with a clear message (D5: needs `lib/`).

## 5. Distribution inside this repository and the other channels
- Homebrew: the tap moved into this repository (`Formula/`, release-bot bump, `brew tap OWNER/pdfmd <repo URL>`); the old separate tap repository is to be deleted BY THE AUTHOR after a verified real install (needs `gh auth refresh -s delete_repo`; the 2026-11-02 log records a successful real install, whether the old repository is deleted yet is unverified). Homebrew 7 refuses formulae of untrusted taps (`brew trust`).
- PyPI trusted publishing: `publish.yml` runs the three-OS tests and then, only if `PDFMD_VERSION` is not on PyPI, uploads and tags; the same run builds the container images; the release jobs commit Formula/bucket files back to `main` as a bot, so pull `--ff-only` before the next push. A push to `main` is a release and waits for the author's go (D150).
- VS Code: an extension exists in `vscode/` (0.1.0, publisher in the manifest; a `.vsix` is checked in); publishing needs a Marketplace token the author would create (not started). Obsidian plugin: decided INSIDE this repository, plain JavaScript, `isDesktopOnly`, `manifest.json` at the repository root, a release tagged with the BARE version, `pdfmd --install obsidian <vault>`; a thin launcher (about 150 lines) that needs a clean machine-readable result line from pdfmd; NOT started.
- Colophon: `pip install colophon` is impossible (the PyPI name is taken, as is `pdfmd`; a PEP 541 claim needs 12 months without activity: re-check on/after 2027-04-10); the name itself is unsettled (colophon.md). A cask in this repository (`Casks/…`) is possible; an ad-hoc signed, un-notarised app needs the quarantine flag removed unless the author buys an Apple Developer account.
- CI coverage (3db, queued 2026-10-26): Pandoc + TeX tests ran on Linux only; Windows and macOS had `native` jobs; `windows-latex` and `macos-latex` now exist as non-gating (`continue-on-error`) jobs; a fix of the macos-latex BasicTeX/tlmgr step is an idea; making them gating is undecided.

## 6. Open work
Lean install (section 4); `--upgrade` design A; newer Eisvogel releases through template kits (kits.md); `requires:` in kits; PDF tool advice through `--doctor`; (tool-path keys per document and as command-line flags are BUILT: `pandoc-path`, `typst-path`, `chrome-path`, `tesseract-path`, `soffice-path`, `dot-path`, `mmdc-path`, `poppler-path`, `ghostscript-path`, `mutool-path` are `pdfmd-options` keys and flags; docs/reference.md; audit 2026-12-01); (the table of install kinds is documented: a bare `pdfmd --install` prints every kind with size, source, target and removal; whether every size is complete is unchecked); deleting the old tap repository; VS Code publishing; Obsidian plugin; `--version` notice default wording; (the Windows guide, docs/windows.md, is already wired into `pdfmd --doc`: lib/pdfmd_docs/reader.py).

## 7. Decisions pending
1. `--upgrade` design A (own installer): needs the four postponed answers of investigation DA (where the record lives, pipx vs uv, Windows, rollback). Recommendation: after the lean-install boundary audit, because the installer's job changes with the package split.
2. Make `windows-latex`/`macos-latex` gating? Recommendation: fix macos-latex first (a BasicTeX/tlmgr step), then gate both.
3. A private off-machine home for release assets is not needed; but the Colophon cask and notarisation depend on the Colophon name and a paid account decision (colophon.md).
4. Zenodo at 4.0 only: confirmed (D128); the concept-DOI badge goes in the README and the DOI in `CITATION.cff`, after the release (D128).

## 8. Rules not to re-ask
Never delete with a wildcard; a release is a push to `main` and needs the author's go; nothing announced before 4.0 (D142); fetched files are checked (SHA-256) and shown with source/revision/licence before first use; `pdfmd` never upgrades a copy it did not install; tool downloads go to pdfmd's own folders, never system-wide without a prompt.

## 9. Documentation coverage (2026-11-30)
README install sections and `--help` cover `--install`; the table of install kinds, sizes and removal exists (bare `--install`; docs/reference.md) but its completeness is unchecked; `--upgrade`/`version-check` are documented only in help and registry rows (not compared line by line).
UPDATE 2026-12-01 (N167, D175): idea, not decided: presets over `--install` (Everything / Light / Agent / Notes / Custom) as a terminal step first, a setup window later; a first-run offer for a missing Pandoc; the native renderer leans to an opt-in kit. The `--install` kinds table (size, source, target, removal) is the seed of the kit manifest.
