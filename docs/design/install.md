# Design: install, upgrade and distribution (draft 1, public-safe body)
True as of pdfmd 3.35.90 (2026-12-23, the open work checked against the code).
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
History: notes entries 3dk (install source, `--upgrade`), 3dx (lean install), 3ei (`--install` consistency), 3ed (distribution inside the repository), 3di (batchocr install and pin), 3db (CI coverage), D127/D128 (licence, DOI), N146 decisions q61 (upgrade), 3dt (tool-path keys), 3do (Colophon install names), D5 (`lib/`), D268/D269 (install folders), D274 (dry-run plan).

## 1. Current truth (one screen)
- pdfmd is one pure-Python wheel (`pdfmd-cli` on PyPI; command `pdfmd`) plus the pdfmd_* packages under `lib/`; a checkout runs through `pdfmd.py`/`scripts/pdfmd`; shipped forms: pip/pipx, Homebrew (the formula lives in this repository, `Formula/pdfmd.rb`, bumped by the release workflow), Scoop (`bucket/pdfmd.json`), a zipapp, Docker images (four variants, two architectures). [docs]
- The wheel and zipapp carry the Markdown used by `--doc`, including the generated
  reference index and its five pages.
- `pdfmd --install KIND` fetches tools into pdfmd's own folders, no admin rights. Fonts, Graphviz and batchocr come at a pinned version; Typst, Tectonic, D2 and resvg at their latest release. Downloads are checked against the SHA-256 the source lists; for Typst, when GitHub's list cannot be reached, a note says that nothing was checked. The kinds: Pandoc, Typst, fonts, OCR languages, diagram tools (d2, Graphviz, resvg), Calibre, batchocr, math extras, kits and more. `full`/`core` = Pandoc + Typst + the default fonts; `core:tex`/`cortex` = Pandoc + Tectonic. A bare `--install` prints the table of every kind. [docs]
- `pdfmd --doctor` and `--check-dependencies` report what is present; the tool-path keys (`pandoc-path`, `typst-path`, `soffice-path`, `dot-path`, `mmdc-path`, `poppler-path`, `tesseract-path`, `chrome-path`, `ghostscript-path`, `mutool-path`) are `pdfmd-options` keys and flags and can pin a copy of a tool (a project file may name only a bare program unless it has the `tool-paths` permission). [docs]
- `pdfmd --upgrade` is GUIDANCE-ONLY: it detects how this copy was installed (pipx, pip, Homebrew, Scoop, checkout), names the owning command, and never upgrades itself; a cached opt-in "newer version exists" notice on `--version` uses `version-check` and `version-check-cache-hours` (default 24 h, a setting; the notice itself is opt-in). [exists: lib/pdfmd_install, lib/pdfmd_args; tests/test_upgrade.py]
- Licence: MIT OR Apache-2.0 (dual; `LICENSE-MIT`, `LICENSE-APACHE`; pyproject license expression covers the vendored pieces); `CITATION.cff` exists. A Zenodo DOI is minted ONLY for 4.0, by publishing one GitHub Release by hand; no workflow may create GitHub Releases. [exists; entry D128]
- Heavy imports are lazy (pypdf, urllib, ssl, importlib.metadata). Standing checks: the module count after `import pdfmd`
  and a timed `--version`; the `scripts/pdfmd` launcher caches bytecode. A lone copy of `pdfmd.py` without `lib/`
  stops with a clear message.

The explicit `--doctor --fix` operation uses a fixed mapping of check IDs to
built-in installers in `pdfmd_doctor.fixes`. It checks the complete advice,
deduplicates installers and disables prompts. External commands are refused.

## 2. `--install` kinds and the rules behind them [docs; consistency decisions: entry]
- Interrupted template or CSL HTTP responses report an install error rather than a traceback. Sources of each kind: a pip package into pdfmd's folder (`--target` when the Python is PEP 668 managed), a pinned download of a release asset with a SHA-256 check, or the system package manager offered with a prompt. `core`/`full`/`cortex` ALSO install the default fonts (`fonts:core`: STIX Two, JetBrains Mono, Noto Serif, symbols; about 8 MB) (3ei option A). A bare `diagram` LISTS (an accidental install happened once); `diagram:d2`/`diagram:dot`/`diagram:resvg` install.
- Calibre: the prompt's default answer (the package manager when there is one, else the SHA-256-checked download); with no prompt (no terminal, `PDFMD_NO_PROMPT=1`) the default answer is taken and one line names the method that ran. A real install check (a venv with a narrow PATH) passed on 2026-11-17 and was cleaned up.
- batchocr: `pdfmd --install batchocr` pip-installs a pinned git tag; `BATCHOCR_TAG` in `lib/pdfmd_routing` is `v1.3.14` since 3.35.94, tagged and pushed (a fresh install tried on macOS, 2026-12-23); a fresh machine therefore reads `.txt` (needs 1.2.5+) and does not garble Russian or Kazakh, on Windows (needs 1.3.11+) or in a PDF read with the default `--lang` (needs 1.3.14+). A later tag is never picked up automatically: moving the pin is a manual step (an unpinned/latest-tag mode is an open idea).
- batchocr's tags: only a version that `BATCHOCR_TAG` moves to gets one, and it must be on GitHub before pdfmd raises
  the pin. A published pdfmd installs from its own tag for ever, so v1.2.4 (pdfmd 3.23.17 to 3.33.191), v1.2.6
  (3.33.333) and v1.3.8 (3.34.643) are never deleted, nor the current one. The full rule is in batchocr's CLAUDE.md.
- A font download that fails at every source on a certificate check is tried once more without the check, with a WARN;
  each file must still match its pinned checksum. `download-tls-fallback: off` (machine setup only) forbids it.
- `pymd2pdf` owns the command name `md2pdf` too. `pdfmd --install math` puts pdfmd's own `md2pdf` launcher back after
  pip (`preserve_md2pdf_launcher`); a direct `pip install "pdfmd-cli[math]"` does not pass through that step.
- `--uninstall` covers only fonts, OCR languages and kits installed by pdfmd (`uninstall_kind`). The bare `--install`
  table names a removal route for every kind.

<!-- Eisvogel v3.5.1, https://github.com/Wandmalfarbe/pandoc-latex-template/releases/tag/v3.5.1 -->
D206 #49. `--install eisvogel` copies the bundled LaTeX template, BSD-3-Clause
licence and provenance into a template pin. The dry run lists all three files.
Keep local then bundled then installed name precedence. An explicit path selects
the copy. A newer release through the kit tier remains open (kits.md).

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
forms of install flags. Further installer work is in section 5.

## 3. Upgrade design (decided by the author in N146 decisions q61)
- B now: guidance-only `--upgrade` + the opt-in cached notice (built). Ownership of an upgrade is not derivable from pip metadata alone (Scoop installs with pip inside its own environment), so a copy whose owner cannot be determined (plain pip, Scoop, Homebrew copies with no record) gets NO automatic upgrade: pdfmd prints the owning command. An auto-upgrade is only for a positively identified, supported install.
- A later: pdfmd's own installer with a verified ownership record (section 5, "pdfmd's own installer"; not built).
- What `--upgrade` writes under the cache (`install-sources/`) notes the detected source. It is not an ownership record.
- The default cache lifetime of the notice is 24 h as a `pdfmd-options` key (mechanical choice by Claude; the author may change it).

## 4. Distribution inside this repository and the other channels
- Homebrew: the tap moved into this repository (`Formula/`, release-bot bump, `brew tap OWNER/pdfmd <repo URL>`). Homebrew 7 refuses formulae of untrusted taps (`brew trust`).
  The release job changes only the formula's own `url` and `sha256` (`scripts/bump_formula.py`); its pypdf and PyYAML
  resources are pinned by hand and need touching when pdfmd's dependencies do.
- PyPI trusted publishing: `publish.yml` runs the three-OS tests and then, only if `PDFMD_VERSION` is not on PyPI, uploads and tags; the same run builds the container images; the release jobs commit Formula/bucket files back to `main` as a bot, so pull `--ff-only` before the next push. A push to `main` is a release and waits for the author's go (D150).
- VS Code: an extension lives in `vscode/` (0.1.0); it is not published (section 5).
- Obsidian plugin: not built (section 5).
- Colophon: `pip install colophon` is impossible (the PyPI name is taken, as is `pdfmd`; a PEP 541 claim needs 12 months without activity: re-check on/after 2027-04-10); the name itself is unsettled (colophon.md). A cask in this repository (`Casks/…`) is possible; an ad-hoc signed, un-notarised app needs the quarantine flag removed unless the author buys an Apple Developer account.
- CI: `linux-pandoc` (the whole suite with Pandoc 3.1.3 and latest, plus TeX) gates a release. `windows-latex` and
  `macos-latex` exist and do not gate (`continue-on-error`).

## 5. Open work

### Lean install
Not built. An opt-in install of the core only, so that pdfmd can be a plain Pandoc wrapper. `pdfmd-cli` stays the FULL
install, so nobody's `pip install pdfmd-cli` loses a feature.
- pip cannot install less of one distribution, and extras only add. The shape is therefore several distributions: a core
  one (working name `pdfmd-cli-core` or `pdfmd-lean`) with `pdfmd.py` and the packages every build needs, and further
  ones for the optional packages, pulled by extras (`[full]`, or per feature `[office]`, `[native]`, `[gui]`; none of
  these exists). Same repository, several pyproject files over one source tree, no repository split at first.
- Order of work: (1) audit the package boundaries: which package is imported at module top, which lazily; (2) every call
  into an optional package survives its absence with ONE message ("feature X needs pip install ..."); (3) a CI leg that
  installs the core only and runs the suite with the optional tests skipped; (4) a separate core distribution ONLY if
  that leg shows a real saving.
- A kit that needs a package the lean install lacks says so through the same message. The lean install is not a kit.
- The split it waited for is done: the packages are flat under `lib/`, loaded through pdfmd's names table.
- Size at 3.35.90 (tracked files): `lib/` about 8.0 MB, of which the vendored inkmd is 1.75 MB and the web UI 0.9 MB.
  The vendored inkmd (the "no Pandoc" tier) is the obvious first cut.
- Decided for the 4.0 checkpoint (container.md): the native renderer (`lib/pdfmd_native` with `lib/pdfmd_inkmd`) leaves
  the wheel as an opt-in kit, not before, because of the only-add rule (section 7). Wise first, but not a condition: a
  first-run offer, so that a clean machine is not left with nothing ("no Pandoc: install it now? about 35 MB"). Today's
  prompt (`offer_native_upgrade`) comes only after a native build lost something, in an interactive terminal.

### Install sizes and dependency report
Not built (a review, best done together with the lean install, whose core and extras split changes the table).
- Check every size in `INSTALL_SIZES` (`lib/pdfmd_engines/native.py`, hand-written strings; the rows are printed by
  `catalogue.table()` in `lib/pdfmd_install`).
- Document which kinds `--check-dependencies` reports. It is `dependency_report()` in `lib/pdfmd_engines`, a shorter
  report than `--doctor`. At 3.35.90:

| Install kind | Row in `--check-dependencies` |
|---|---|
| `pandoc` | `pandoc` |
| `typst`; `core:tex`, `cortex` (Tectonic) | the engine rows `typst`, `tectonic` |
| `full`, `core`, `core:typst` | no row of their own |
| `math` | `md2pdf`, `matplotlib` |
| `math:katex`, `math:mathjax` | `KaTeX`, `MathJax`, only when WeasyPrint is found |
| `calibre` | the engine row `calibre` |
| `emoji` | `colour emoji font for inkmd` |
| `batchocr`, `poppler` | `batchocr`; `pdftotext`, `pdftoppm` (also converter rows `pdftocairo`, `pdftoppm`) |
| `qpdf`, `pikepdf`, `mutool` | the "Smaller PDFs" rows; `mutool` also a converter row |
| `ghostscript` | converter row |
| `diagram*`, `fonts`, `ocr`, `translit`, `tui`, `eisvogel`, `template`, `csl`, `kit` | none |

### pdfmd's own installer
Not built. Agreed only this far: after guidance-only `--upgrade`, pdfmd gets an install route of its own that writes a
verified ownership record, so that `--upgrade` can upgrade such copies. Everything below is the proposal of a read-only
design study, not a decision (open questions in section 6).
- Commands: `pdfmd --install self` (first adapter: an already installed pipx, a private per-user environment); bare
  `--upgrade` stays guidance; `--upgrade --apply` changes a verified copy; `--upgrade --rollback` reselects a retained
  environment and works offline; `--uninstall self`; one-run slot and exact-version selectors; `--yes` for runs without
  a terminal. Show the path, version and source before asking.
- Settings, read from the user configuration or the command line only (never from document or project metadata):
  `self-install-backend` (`pipx`), `self-install-python` (the compatible bootstrap interpreter), `self-install-slot`
  (`pdfmd`), `self-install-bin-dir` (a private per-user bin folder), `self-install-keep-previous` (`1`). They get
  `--setup` rows; command-only flags get inventory omissions.
- Record: a private registry under `data_root()/self-installs/`, one folder per named install, a fresh ID per generation,
  each with its own pipx home and bin folder; the venv is built at its final path, because launchers embed it. It holds:
  schema version, install and generation IDs, canonical root and filesystem identity, owner, interpreter and base
  interpreter, manager path and version, package and version, wheel origins and hashes, installed-file fingerprints,
  entry points, extras, time. A matching marker sits inside the environment; one atomic state file names the active and
  previous generations.
- Before writing: the running interpreter prefix and loaded package must match the recorded ACTIVE generation; check
  marker, root identity, owner and permissions, fingerprints, the manager's targets and the public launcher; refuse path
  escapes and unexpected links. This guards against accident and drift; a process of the same user can forge it.
- A moved or recreated copy fails these checks and gets guidance. Existing pip, pipx, uv, Homebrew, Scoop, checkout and
  portable copies keep their owners. Such a copy may run `--install self` to make a sibling; on a launcher collision
  report the exact path and offer another name or folder.
- Transaction: lock; resolve and verify wheels; stage the generation; smoke-run interpreter, version and the real
  launcher; replay environment-local extras (Pandoc, for example) and block promotion if one cannot be reproduced; shared
  fonts, kits and downloaded engines stay outside. A stable launcher reads the active ID: a small dispatcher that
  `exec`s on POSIX; on Windows first prototype a stable console `.exe` with its own launcher environment, and gate Windows
  support on that test. Move the pointer only after verification, keep a journal, keep the old copy active on any
  failure, defer cleanup while files are in use. Rollback is callable from the bootstrap copy; if the base interpreter is
  gone, say that the environment must be rebuilt.
- Sources: a stable `pdfmd-cli` release and its dependencies from PyPI, with exact versions, URLs and SHA-256 frozen per
  transaction, installed from a private wheelhouse. No source builds, Git URLs, extra indexes or implicit Python or
  manager downloads (prove that pipx's own bootstrap obeys this). A PyPI hash checks the served bytes, not the
  publisher. Call the manager by absolute path with argument lists, without user-site or project imports and without
  overrides that redirect resolution. No privilege elevation, no automatic PATH edit.
- Rejected as the first route: `pip --user` (shared site, launcher collisions, unclear ownership); the zipapp (no managed
  interpreter; possible as a bootstrap); an installer script (one more artefact and trust decision; a thin one may later
  call the same code); `uv tool` (a second adapter, with its Python downloads switched off).
- Reuse: the bare `--install` catalogue and consent conventions, the checksum helper (digests mandatory), the provenance
  records of fonts and kits, `--doctor` for status and PATH, the atomic write of `pdfmd_base` with added checks against
  symlinks and reparse points.
- Trap: the study predates `data-dir`. A registry under `data_root()` is lost from view when the user moves that root;
  fix its place or search both.
- Size estimate: 600 to 1,000 lines, one backend, launcher, recovery and three platforms. Test through the CLI:
  side-by-side installs, path collisions, moved and recreated environments, extra replay, interrupted writes, offline
  rollback, Windows file locking.

### Obsidian plugin
Not built. A thin launcher inside this repository (no separate repository); pdfmd stays Python.
- Files: `manifest.json` at the repository root (id `pdfmd`, name, version, minAppVersion, description, author,
  `isDesktopOnly: true`; optionally `versions.json`); `main.js` in CommonJS (`module.exports = class extends Plugin`),
  plain JavaScript, no TypeScript build. About 150 lines.
- Commands through `addCommand`: export this note to PDF, HTML, Word or report; ribbon icon and file-menu entry optional.
  Save the note first, then `child_process.spawn("pdfmd", [absolute path from the vault adapter's getFullPath, "--to",
  ...])`. Show warnings as Obsidian notices and open the PDF on success. `--json` already gives one machine-readable
  result with `outputs`, `status`, `warnings` and `notes`.
- Settings tab: the path to the `pdfmd` command (REQUIRED: Obsidian started from the Dock does not get the shell's PATH),
  the default target, extra arguments.
- `pdfmd --install obsidian <vault>` copies the files into `.obsidian/plugins/pdfmd/`. Trap: `--install` takes one value
  today, so the vault argument needs parsing; a new kind also needs `INSTALL_KINDS`, `INSTALL_SIZES` and a catalogue row.
- Cannot: bundle Python, Pandoc or TeX (the plugin says so when the command is missing); run on mobile (no
  `child_process`; accepted); make Obsidian draw pdfmd-only syntax (`::: landscape`, `[TOC]`, `\appendix` stay raw in
  reading view; a markdown post-processor could come later).
- Before calling it done, someone who did not write it installs it and reports back, so both the plugin and
  `--install obsidian` must be easy to follow.
- Other plugins: ids and commands are namespaced `pdfmd`. SMILES plugins drawing ```` ```smiles ```` do not conflict with
  pdfmd drawing the same block in the PDF. Dataview, Templater and other code-block or `<% %>` plugins are NOT expanded
  by pdfmd and stay as code.
- Community listing: not before 4.0, and served by the one pdfmd 4 Release (next items); no workflow creates Releases.
  Checked in Obsidian's developer documentation (2026-12-23): Obsidian reads `manifest.json` at the head of the default
  branch, then downloads `main.js` and `manifest.json` from the GitHub Release whose tag EQUALS the manifest's version
  (`x.y.z`, no `v`). So that Release needs a bare tag (`4.0.0`, beside pdfmd's own `v4.0.0`) and both files attached,
  and `manifest.json` keeps that version while pdfmd moves on to 4.0.1 and later.
- A listed plugin must not install or update itself or its dependencies (their policy); Obsidian offers an update only
  when a new Release exists. A thin launcher needs few: pdfmd itself is updated by pip or Homebrew. Keep every feature in
  pdfmd, not in `main.js`.
- Trap: corrections asked for by their automatic review need a new Release with a higher version. Test the plugin
  through `--install obsidian` first. The listing must disclose that the plugin runs an external program.
- Without a listing, `pdfmd --install obsidian <vault>` is enough and needs no Release.
- Tests: Obsidian cannot run in CI. Keep the pure parts (argument list, warning parsing) in functions that a Node test
  loads with a stub `obsidian` module; a packaging test checks the file set.

### VS Code publishing
Not built. The extension exists (`vscode/`, 0.1.0, with `test/smoke.js`); its `.vsix` is packed by hand and ignored by
git. To publish: a job in `publish.yml` with its own GitHub environment, after PyPI, using a Marketplace token
(`VSCE_PAT`) that the author would create; wanted only if that is possible. Before publishing, `vscode/package.json`
still says `"license": "MIT"` and should follow the dual licence.

### Gating the Windows and macOS LaTeX jobs
Not built: both jobs exist and neither gates. `windows-latex` runs the whole suite (MiKTeX, Pandoc from Chocolatey);
`macos-latex` runs `test_sections`, `test_slide_notes` and `test_tex_cause` (BasicTeX).
- Cost: the Windows suite measured 6,619 s (5,170 tests, 523 skipped, 3.35.56e), and CI time per push is already a
  concern. Ideas: a marked subset, or split the Linux suite into two or three parallel jobs to pay for it.
- Traps: BasicTeX is older than the package repository, so the job runs `tlmgr update --self` first; Chocolatey can
  report success after installing nothing, so check for the executable; failures in an install step before any test
  (BasicTeX, MiKTeX, Poppler) have been runner or package-feed outages: re-run them.
- A green workflow run says nothing about these two jobs (`continue-on-error`): read the job.

### Portable stand-ins for POSIX-only tests
Not built. About 154 test mechanisms (count of 2026-12-13) work on POSIX only: shell stand-ins for pandoc, node, soffice
and ebook-convert, shebangs, FIFOs. Write each stand-in as a Python script behind a `.cmd` or `.exe` shim, so that the
Windows runs execute these tests instead of skipping them.
- Traps already met on Windows: `text=True` or `read_text()` without `encoding="utf-8"`; `.exe` suffixes in regexes;
  symlinks need a privilege (use the shared probe); quoted file names are invalid; file times tick at about 15 ms; an
  empty PATH does not mean "no Pandoc" (`hidden_tools()` in `tests/env_support.py`); Lua's `os.getenv` answers in the
  ANSI code page. Check a CRLF and an LF checkout.

### Zenodo DOI at 4.0
Not built (release steps at 4.0, no code; docs-and-4.0.md has the release list). Zenodo's GitHub integration is on and
mints a DOI only when a GitHub Release is published; a tag alone does nothing, and `publish.yml` pushes bare tags only.
At 4.0 the author publishes ONE Release by hand, with the Obsidian plugin's files attached if it is built, then adds the
concept-DOI badge (always the latest version) to README.md and the DOI to `CITATION.cff`. Never add a workflow step that
creates Releases; no Release for an earlier tag. A draft is safe; do not rely on a pre-release (reports differ on whether
Zenodo archives it). One DOI per patch was rejected: records cannot be deleted. The Release is made on the day a release
candidate becomes `4.0.0` (docs-and-4.0.md, "Release candidates before 4.0.0"). Suggested: switch Zenodo's connection off
after it, so that a later Release makes no second DOI by accident.

### PDF tool advice in `--doctor`
Not built. `--doctor` lists Ghostscript, mutool and the other converters without advice, and the shrinker line suggests
brew, scoop, apt or pip. Name `pdfmd --install qpdf|mutool|poppler|ghostscript` in that advice. Advice only: these kinds
install system-wide with confirmation and stay out of `--doctor --fix`.

### Per-file dry run for OCR languages
Not built. The agreed per-file plan (D274) also covers other kinds that can list their files, where cheap. Today fonts,
emoji and Eisvogel have it. `lib/pdfmd_unicode/_tessdata_catalog.py` holds the size of every language file, so
`--install ocr:LANG --dry-run` can use `file_plan()`; `eng` and `osd` are always added.

### Install presets
Not built. Decided (2026-12-02): five presets over the `--install` table, `Everything`, `Light`, `Agent`, `Notes` and
`Custom`. Their contents, the first-run offer and the open question of the spelling are in container.md.

Related open items kept elsewhere: newer Eisvogel releases through template kits and the `requires:` check (kits.md).

### Stale bytecode after a quick edit
Not built. Python trusts a `.pyc` when the source's size and modification time (whole seconds) match the recorded ones.
An edit of the same size within a second of a compile, such as a version bump, leaves `pdfmd --version` and the tests
reporting the old version until the `.pyc` is deleted. Options, to decide with the author: the launcher compares
`PDFMD_VERSION` in the source with the cached module, or `pdfmd.py` gets a hash-based `.pyc` (`CHECKED_HASH`). Either
touches the launcher and tests/test_launcher.py.

### Small faults in the installer and `--doctor`
Not fixed; read in the code, minor.
- `PDFMD_TEX_BIN` is ignored when any TeX engine is on PATH, and a folder without an engine is passed over without a
  word (`use_tex_install()`, lib/pdfmd_engines/tools.py). A user who names a folder expects it to win, or a note.
- `--install typst`: the note for a verified download has no `NOTE` in front, the one for an unverified download has.
- `--doctor`: the hint `pdfmd --install math:katex` can never be shown. A line prints its hint only when its check fails,
  and that check fails only when MathJax is missing too, which gives the other hint.

### Updating the tools `--install` put in place
Not built. Kits record their source and commit, and `--upgrade` knows where pdfmd itself came from; no release record
was found for the other tools. The idea: note which release each tool is, so that running `--install` again updates it.
Today `--install typst` downloads the latest release on every run; what a second run does for the other kinds was not
checked.

## 6. Decisions pending
1. pdfmd's own installer: must Windows ship in the first release (with macOS and Linux)? Is pipx a prerequisite, or does
   pdfmd later bootstrap a manager? Publish only `pdfmd` and `pdfmd-cli`, or all the compatibility command names?
   Require independent publisher verification from day one, or start with verified wheels from PyPI? Recommendation on
   timing: after the lean-install boundary audit, because the installer's job changes with the package split.
2. Make `windows-latex`/`macos-latex` gating? Recommendation: confirm that the macOS job passes, then decide on the
   Windows cost (section 5).
3. Obsidian plugin: when to build it (to be decided after the inter-note link cases, properties and community-plugin
   support of flavour.md are finished).
4. A private off-machine home for release assets is not needed; but the Colophon cask and notarisation depend on the Colophon name and a paid account decision (colophon.md).

## 7. Rules not to re-ask
Never delete with a wildcard; a release is a push to `main` and needs the author's go; nothing announced before 4.0 (D142); fetched files are checked (SHA-256) and shown with source/revision/licence before first use; `pdfmd` never upgrades a copy it did not install; tool downloads go to pdfmd's own folders, never system-wide without a prompt.
Everything ships from this repository (formula, manifest, editor plugins): no separate repositories. Before version 4
pdfmd only adds: an accepted install kind, flag or folder keeps working. No workflow creates GitHub Releases.

## 8. Documentation coverage
README install sections and `--help` cover `--install`; the table of install kinds, sizes and removal exists (bare `--install`; docs/reference.md) but its completeness is unchecked. `--upgrade` is in the README and docs/reference.md (not compared line by line with the code).
