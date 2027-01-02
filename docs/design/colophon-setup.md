# Design: Colophon's installer, first window and programs (draft 1, public-safe body)
True as of pdfmd 3.36.89 and Colophon 0.6.58 (2026-12-29: checked Pandoc download, mandatory checksums, `programs.json` with git, the downloads as jobs, the first window on Windows and the installer built; their trial on Windows and the Mac's first window remain open).
Words, sizes and drawings are the maintainer's; what counts for the code is here. What is a proposal says so.

## 1. Current truth (one screen)
- The installer for Windows is on GitHub's Releases page since pdfmd 3.36.133; there is none for the Mac yet (install.md, "Shipping Colophon with a release"). An earlier one carried Pandoc and Typst inside; it never went out and is dropped (2026-12-29), its reader-only variant with it.
- **The new one only copies** Colophon, pdfmd and a Python of their own. Every choice stands in Colophon's first window, the same drawing for Windows and the Mac, so nobody gets a program without having ticked it.
- What exists to build on: `pdfmd --install` (lib/pdfmd_install) with its folders (`tools-dir`), the program settings `pandoc-path`, `typst-path` and so on (lib/pdfmd_engines/tools.py), `--doctor`, and the
  server's jobs (lib/pdfmd_serve/jobs.py).
- What stands in the way: the checks pass on Windows, but no person has tried it there, and the Mac has neither the window nor an app that holds pdfmd and Python.
- Nothing may cost money: no signature on Windows until 4.0, no store.

## 2. Order of work
Out with 3.36.133: the checked Pandoc, the list, the jobs, the first window, the installer. The live view without Pandoc, the programs under More, removal and the Mac come next.
Nobody outside tries Colophon on Windows with the installer before it is built; then contributors do.

### Pandoc as a checked download
Built (3.36.85, `lib/pdfmd_install/__init__.py` and `lib/pdfmd_install/programs.json`). Pandoc (31 to 47 MB) comes from `jgm/pandoc`'s latest GitHub release into pdfmd's tools folder (`destination("pandoc")`, overridden by `pandoc-dir`), as Typst does, for Windows (x86_64, also used on Windows ARM), macOS (arm64 and x86_64) and Linux (amd64 and arm64), with the SHA-256 that GitHub lists and no `pip` call.
- **No download without a checksum.** `download_file()` refuses any missing or malformed SHA-256, and every program installer (Pandoc, Typst, Tectonic, D2, resvg, Node, Calibre, Windows Ghostscript) resolves its asset through `checked_asset()` and stops with `install-no-checksum` when no SHA-256 can be verified.
- **Pinned-release fallback.** `lib/pdfmd_install/pins.py` (refreshed by `scripts/pin_programs.py [--check|--write]`) holds pinned versions, asset names and SHA-256 digests for Pandoc, Typst and Tectonic. When GitHub's release list cannot be read (403, 429, offline API), is unusable (empty/null assets, error object, or a new release missing this machine's file yet), or omits a digest, the pinned file is fetched from its fixed release URL and verified against the pinned SHA-256, emitting `install-pinned-release` — unless a working copy of the same or newer version is already in pdfmd's own folder, which is kept as-is.
- **Slow networks.** On an interactive terminal, downloads rewrite one progress line (`N of M MB`) at most twice a second (silent on non-TTY, quiet runs and `--json`); `download_file()` also takes an optional `progress(received, total)` callback for the upcoming job runner. Each socket read carries the `open_url()` timeout (120 s) and reports how far it came; `IncompleteRead` or fewer bytes than `Content-Length` is classified as `offline` (`broke off after N of M MB`), never `damaged`.
- **Search order and legacy copies.** Tool lookup keeps `*-path` settings, `PATH`, pdfmd's own copy, then usual install folders (`use_managed_tools()` runs before `use_tex_install()` and `use_found_tools()`). `--install pandoc` and its groups (`core`, `core:typst`, `full`, `core:tex`, `cortex`) use the checked download; existing `pypandoc_binary` copies remain usable (including under an earlier `pandoc-dir/<major.minor>/`).
- `extract_executable()` extracts only the single regular executable (importing `lzma` lazily so a Python without `_lzma` still starts and unpacks non-`.tar.xz` archives; refusing damaged/truncated archives, links, and oversized or deceptive bombs above `install-max-mb`, default 512 MB), stages it beside the destination, starts it once with `--version` via `probe_executable()` under `install-probe-timeout` (default 60 s, 0 = no limit, machine setup only) before atomically replacing an existing copy, and classifies failures with `ProgramInstallError.reason` (`damaged`, `broken`, `no-room` including `EDQUOT`, `blocked`, `offline`, `no-checksum`) without advising to switch protections off (suggesting `GITHUB_TOKEN` only on HTTP 403/429). Temporary cleanup swallows `OSError` so locked files never fail a good install or mask an error.
- Left to verify: real runs on Windows (including replacing a running `pandoc.exe`) and Linux.

### One list of programs
Built (3.36.87, `lib/pdfmd_install/programs.json` and `lib/pdfmd_install/programs.py`, shipped in both the wheel and zipapp). One list read by `--install` sizes and catalogue rows, `--doctor`'s tool report, and Colophon's upcoming first window and Kits page.
- Each row holds `id`, `goal`, `name`, `way` (`download`, `python`, `installer`, `system`, `link`), `install`, `probe`, `minimum`, `path`, `needs`, `licence`, `start` (`ticked`, `shown`, `no`), per-system `sizes` in bytes, platform overrides (`mac`/`windows`/`linux`), and (for pinned downloads) `pin` (`repository`, `tag`, `version`, per-platform `file`/`sha256`/`size`). No prose for people.
- **Pins moved here:** the pinned digests from `pins.py` now live in `programs.json` (read by `programs.pinned_asset()`, refreshed by `scripts/pin_programs.py [--check|--write]` without touching any other field of a row).
- **17 rows:** `pandoc` (`base`, `ticked`), `git` (`base`, `shown`), `typst` (`pdf`, `ticked`), `tectonic` (`pdf`, `shown`), plus `tesseract`, `soffice`, `calibre`, `dot`, `mmdc`, `d2`, `resvg`, `node`, `poppler`, `ghostscript`, `qpdf`, `mutool`, `chrome` (`start: no`).
- **git:** `--install git` fetches MinGit (`MinGit-*-64-bit.zip` / `-arm64.zip`, rejecting busybox and 32-bit) on Windows via `extract_tree()` (validating names, links, case collisions, `install-tree-max-mb` default 512 and `install-tree-max-files` default 10000 before writing; staging beside `TOOLS/git/`, probing `cmd/git.exe --version`, swapping with rollback and cleaning own leftovers) and adds `TOOLS/git/cmd` to `managed_tool_directories()`. On macOS, `xcode-select -p` guards every probe and `which("git")` so `/usr/bin/git` and `xcrun` are never invoked before CLT is installed; `--install git` starts `xcode-select --install` only after confirmation or `--yes` when tools are absent. On Linux it names the system package manager.
- **Machine-only tool pins:** `git-path` (`--git-path`, `PDFMD_GIT_PATH`) and `tectonic-path` (`--tectonic-path`, `PDFMD_TECTONIC_PATH`) are read from this machine's settings only and rejected in documents and project folders. All pdfmd git callers (`pdfmd_history.git`, `pdfmd_kits.install`, `pdfmd_templates.git_user_name`) resolve git via `which("git")`.
- `TOOLS/git` is replaced only when pdfmd made it (`.pdfmd-program` stands in it), by one install at a time (`program_folder()`); otherwise the reason is `occupied`.
- The sizes on the disk are known for ZIP archives only. Left to verify: real Windows and Linux runs.

### Downloads as jobs
Built (3.36.88, `lib/pdfmd_install/__init__.py` `fetch_program()` and `lib/pdfmd_serve/programs.py`, wired in `lib/pdfmd_serve/core.py`).
- **One download path:** `fetch_program(program_id, *, progress, stop, folder=None, ...)` runs silently (no stdout, no `emit()`, no prompts) with resumable HTTP `Range`/`If-Range` caching under `<cache>/downloads/<SHA>.part`, per-SHA locking, stale-part cleanup (`install-part-days`, default 7), `install-chunk-kib` (default 64) and `install-read-timeout` (default 120; all machine setup only). `--install pandoc|git|typst|core:tex` wrap `fetch_program()` so CLI and server share one download, probe, pin-fallback and keep-newer path.
- **Endpoints:** `GET /api/programs` (instant, no subprocesses; `size` for this machine, `fetchable` true only for pinned `pandoc`/`typst`/`tectonic` and Windows `git`), `GET /api/programs/found` (concurrent probes, macOS `/usr/bin/git` stub safe), `POST /api/programs` (`{"get": [...]}` -> 202 with queue; pre-flight checks `needs` 409, `occupied` 409, combined cache+target disk `no-room` 507), `GET /api/programs/queue`, `DELETE /api/programs?id=X` (returns updated `{"queue": [...]}`; stops within about a second, also before the server has answered, and keeps what has arrived in the cache, the whole archive when it stops at unpacking or the first start), `PUT /api/programs/place` (probes in an empty temp folder without a shell, verifies identity and minimum, writes `-path` preserving comments and order only on `yours`, 409 `no-path-setting` if the program has none, `path: null` clears), and `PUT /api/programs/folder` (absolute only, no file, outside project, write+delete probe, updates `tools-dir` preserving comments and order without moving existing tools).
- Restricted PDF readers get 403 `reader` on all 7 routes; protected `.mdz` archives are allowed. One background worker runs queued programs sequentially in `programs.json` order (Pandoc first), refreshes tool search after each success without restart, continues past a single failure, and stops cleanly on `Core.close()` leaving `.part` intact.
- **Waiting for the network** happens in a thread of its own; the job only takes the pieces and looks whether Stop was pressed. A short time limit on the socket is no way to do that: Python reads nothing more from a socket after its
  first timeout, so every pause of half a second ended a download.
- **`config.yaml`** is changed at the places that the YAML parser names, never by looking at the lines; afterwards everything else in it has to mean what it meant before, or nothing is written (409 `config`).
- **Somebody's own program:** in pdfmd's own folder a download replaces what is there; in a folder that a person has chosen only what pdfmd put there (`.pandoc.pdfmd-program` holds the checksum), else 409 `occupied`. `--install` on the
  command line replaces as before. After a change of the folder the window looks again what is in it.
- Two servers at once (Colophon on Windows has two): the second waits for the first, for the archive and for git's folder.
- `POST` over `--api` answers `needs_server`: that process would end with its download.
- Left to verify: real runs on Windows and Linux.

### The first window
Partly built. The window itself is in the page (`gui/web/js/setup.js`, its words in `gui/web/words/en.json`, shown by `index.html?setup=1`; tests/test_web_setup.py), and the server's answers it relies
on are there (`/api/programs*`, 3.36.88). Open: the Mac, and its rows under File > Kits…. On Windows the shell opens it at the first start without a file, picks files for it and says in its bar how far
a download is that goes on afterwards (`SetupWindow`, `FirstStart` in `gui/win/`; `--selftest` passes on Windows, `--smoke-setup` too, 2026-12-29; not looked at by a person). "Start Writing" leads to a new, empty
text (3.36.89; [colophon.md: What the first use showed]). It comes once, when Colophon starts without a file for the first time; File > Kits… has the same rows later.
- One column: Pandoc (ticked), git (not ticked), for PDFs Typst (ticked) and Tectonic (not ticked). TinyTeX, LibreOffice and the lines under More follow when they can be fetched: **a row stands there only when
  Colophon can fetch that program.**
- Without Pandoc the rows that need it lose their box and say so. Programs that are there already show a tick and their version; one that is too old is offered again.
- One folder for all downloads, always in sight with its free space; Change… picks another. TeX fails in a path with letters outside English or with spaces, so the choice avoids one.
- "I Have It Already…" for each program: a file or folder is picked, started with `--version` and kept as the program's `-path` setting. TeX, Calibre and qpdf have no such setting yet (`git-path` and `tectonic-path` added in 3.36.87).
  What a person showed is never changed, updated or removed.
- A program that the system refuses to start is said to be blocked, with what still works. Nothing advises switching a protection off.
- As long as the live view needs Pandoc, the window does not say otherwise.

### The Windows installer
Built (Colophon 0.6.57, repaired in 0.6.58, `gui/win/installer/`; README.md there says what it does). On GitHub's Windows machine it is built, installed, updated and removed without a fault (2026-12-29);
no person has seen its page yet, nor a PC without WebView2. Inno Setup, one page, no choice of folder, no page at the end: Colophon opens by itself. For the person
who runs it, without an administrator.
- The packed Python is closed to every other one on the PC (its `._pth` file names all its folders); archives are taken only with the SHA-256 written down for them, Microsoft's WebView2 bootstrapper, whose bytes
  change at the same address, only with Microsoft's valid signature; pdfmd is packed from a commit, not from the working tree.
- Open With for the file types that are ticked, never the default program. Only `.mdz` opens by a double click, and only where no other program has the type. The list is Inno's own list of tasks, always open: the drawn
  groups that fold would be a page of script. A type that is not ticked any more is taken back.
- An open Colophon has to be closed first: Setup looks when it starts and again before it copies, and closes nothing itself. So the question about unsaved text is Colophon's own.
- Signing out of Windows waits for the same question (Colophon 0.6.58).
- An update asks nothing again; it shows one sentence.
- On removal two unchecked boxes offer to remove settings and verified fetched programs. Silent removal keeps both. The default program folder alone is checked. Modified files, other documents, recovery data and old folders without an inventory stay. A pdfmd on PATH keeps the programs. Open: Russian words. The guide past SmartScreen stands on the release's page.

### The programs under More
Not built, after the release: TinyTeX (somebody has to run `tlmgr install` for a missing package; pdfmd names the command), LibreOffice and Calibre by their own installers, the Python packages (pip run from its
own wheel, since the packed Python has none), Mermaid inside the page. First the fault that `--doctor` sees RDKit in pdfmd's own Python folder and a build does not.

### Removal and the Mac
Not built, after the release. Removing leaves texts always and settings unless ticked; downloaded programs go unless a pdfmd in the terminal uses them, and shown ones stay. On the Mac, Python and pdfmd have to be
inside the app first; then a disk image with the steps for opening an unsigned app.

### The live view without Pandoc
Not built, after the release, and before search and long texts in the live view, which change the same place. The page's own reader (`gui/web/preview`) draws the live view and a plain PDF when Pandoc is missing. It
lacks the title block, jumping between text and view, and print styles. Nothing new may need the built-in renderer, which leaves the wheel at 4.0.

## 3. Work that contributors do by themselves
On Windows, one pull request for each piece, without version numbers and changelog entries: memory with many PDF tabs; the reader's states and dark look; the print window (colophon.md: "PDF reader: states,
look and menu", "Standalone PDF reader", "Print preview and output"). None of it holds up a release. Left alone by them: the reader's box of tool options and the pens at the side until the colour picker is
there, everything of this file, the live view, History, and editing Markdown in the rendered view (not before 0.7).
Those three are merged. The next list is issue 53 (2026-12-31), which hands out the colour picker, the box of options and the pens as well; colophon-one-app.md, section 4, says what stays with the maintainers.

## 4. Rules not to re-ask
The installer carries no Pandoc and no Typst. No download without a checksum. No signature that costs money. In the installer no Kazakh and Russian words for now; those of the PDF reader and the print window stay (2026-12-30).
