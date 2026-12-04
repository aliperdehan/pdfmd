# Design: trust and security (draft 1, public-safe body)
True as of pdfmd 3.34.487 (2026-12-04; private Pandoc metadata guard).
True as of pdfmd 3.34.486 (2026-12-04; checked header copies in the measurement prepass).
True as of pdfmd 3.34.485 (2026-12-04; Pandoc spreadsheet path checks).
True as of pdfmd 3.34.484 (2026-12-04; permission for named Office profiles).
True as of pdfmd 3.34.478 (2026-12-04; restore budget and bundle links).
True as of pdfmd 3.34.475 (2026-12-04; template path and partial checks).
True as of pdfmd 3.34.474 (2026-12-04; build record cache confinement).
True as of pdfmd 3.34.472 (2026-12-04; shared bounded numeric readers).
True as of pdfmd 3.34.471 (2026-12-04; bounded LaTeX header reads).
True as of pdfmd 3.34.470 (2026-12-04; Lua warning attribution).
True as of pdfmd 3.34.469 (2026-12-04; user preset Lua reader paths).
True as of pdfmd 3.34.468 (2026-12-04; note embed limits).
True as of pdfmd 3.34.444 (2026-12-03; raw internal metadata, file boundaries and Lua reader permissions).
True as of pdfmd 3.34.412 (2026-12-03; restore confinement checks the atomic writer's link target).
True as of pdfmd 3.34.371 (2026-12-03; backup.pdfs ceiling).
Marks: [exists] found in the checkout by that script; [docs] documented (README, docs/reference.md, `--help`, the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3bt/3bu (Quarto trust model), 3du point 8 and 18 (kit trust, folder options), D126 + 3di + 3en (`--security`), 3ff + 3fk (untrusted documents for agents), D151 (code-running kits), 3dl (fetched templates), the audit reports R-series (security findings: fixed by lane f).

## 1. Current truth (one screen)
- pdfmd builds documents someone else may have written; what it will believe is governed by a handful of SEPARATE switches and rules, not one policy. There is NO `--security` flag yet (D126 decided it will be ONE common policy that every renderer enforces; default = today's behaviour). [exists: no `--security` in code]
- What is already guarded: remote files and images and raw HTML on the NATIVE renderer only (`--allow-remote-images`, `--allow-unsafe-urls` and `--no-html` set the native renderer's options; on the Pandoc routes pdfmd has `--no-auto remoteimages` for its own SVG fetch and nothing general; survey 2026-12-02), embedded Lua filters (trusted by hash: `--trust-embedded`, `trusted-filters.txt` in the config folder), discovered and named Lua filters (`--trust-lua FOLDER|FILE`, `known-lua.txt`, `trusted-lua-folders.txt`: a NOTE when a filter is new or edited, it ALWAYS runs, `--strict` skips it), folder-level options (`folder_options_safe` removes ONE code-naming key, `office.profile`, with a warning in both the generic and Office settings readers; document limit grants are also rejected, so "a folder layer can never name code" holds only for that key; survey 2026-12-02), the local server (`--serve`: 127.0.0.1 only, port 0, token cookie, Host and Origin checks, paths contained in the project, body cap `serve-max-request-mb`, a CSP). The live view checks the project boundary before its Python citation passes read excerpt records or bibliographies. [exists; docs]
- The calculator runs no code (its own parser), `\md{}` runs none; diagrams run EXTERNAL tools under a time limit ONLY when the timeout runner and Python are found (otherwise a note says the limit is not applied; 3.32.3); the whole-file `.qmd` route (Quarto) BUILT and runs code chunks (README; docs/reference.md), while Quarto islands/streams and their trust prompt are not built (TODO; routes.md); kits today contain a Lua filter at most; a code-running kit kind does not exist.
- Reading policy of an agent's own: pdfmd is called by non-interactive agents on files of any origin; a question to the user is not possible there, so the defaults must be safe without one.

## 2. The approved trust model (3bt, applies to anything that runs code; NOT built as approved: today only `--trust-lua` marks filters the user owns and discovered Lua filters run without a prompt; D173 refines the model)
- A document cannot authorise itself: `quarto: on` (or any "run code" setting) in a file or a folder's `metadata.yaml` is comfort, NOT a security boundary (same rule as 3.29.33: a folder cannot loosen what finds code). The decision lives in the USER's config only (`--setup`), plus a list of TRUSTED FOLDERS (`pdfmd --trust DIR`, `--untrust`, shown by `--show-config`; never stored in a document or a folder file).
- Levels for execution: `ask` (default out of the box), `on`, `off`. `ask` on a terminal prints which code would run (languages, number of chunks, first lines) and offers `[y] once / [a] always for this folder / [n] no`; with NO terminal (pipe, batch worker, CI, agent) it does NOT run: a placeholder build plus a message naming the exact fix (`pdfmd --trust DIR` or a per-run flag). Per-run overrides (`--quarto`, `--no-execute`) stay; a document or folder may only turn execution OFF.
- A sha-256 of the code may remember a `y` for that exact code (optional, later): right for downloaded code, wrong for the author's own files which are edited all the time.
- NEUTRAL PLACEHOLDER where code did not run: a short visible note (`[Computed content not generated: the code in this block was not run.]`, inline `[not computed]`), a stderr WARN naming cause and fix, the closing line counts the blocks (`3 Quarto blocks not run`), `--strict` turns it into FAIL; it never vanishes silently and never prints the code unless asked (`--no-execute` shows a listing).
- For FETCHED kits the same first-use prompt is reserved (not built); a kit named by a path, found in the search places or listed in `kits:` is trusted.

## 3. `--security basic|default|strict` (decided shape; NOT built)
- D126: ONE common policy enforced by EVERY renderer (HTML, remote files, scripts, raw TeX), not a switch composing the existing switches; default = today's behaviour; a wkhtmltopdf / untrusted-input warning stays in the docs and `--doctor`. Which renderer honours which level is not designed.
- Inputs to the design (all recorded; the policies below are not built; the whole-file `.qmd` execution is the one code-running surface that exists): the markdown-convert tool's levels (basic: inline HTML free, remote only https images/fonts; default: no inline HTML, local files only inside the base folder; strict: no JS, no remote, no inline HTML); wkhtmltopdf's SSRF problem (Pandoc's manual warns; CVE-2022-35583; the old Qt WebKit, unmaintained); untrusted documents for AGENTS (3ff: the surface is in-document `pdfmd-options`, Lua filters, raw LaTeX, raw HTML; `--safe`-like mode ignoring all three; "the natural home is `--security`"); remote CSS/fonts in HTML routes; raw TeX under `--strict`.
- Pandoc memory cap: the `pandoc-memory` key (an optional GHC heap cap, `+RTS -M<n> -RTS`, default OFF; approved D84 #6; the report cited Pandoc at about 20 GB in a Quarto issue); Project values obey the user ceiling, including attempts to unset it [tests/test_pandoc_memory.py]. `--max-asset-mb` and `--max-output-mb` exist as size limits, not process caps.
- Diagram and soffice time limits (`diagram-timeout` 120 s, `soffice-timeout` 300 s) and the Pandoc/engine process-tree kill are process-level guards. The diagram timeout follows the user ceiling.

### Document resource limits (D206 #3, 2026-12-03)

Each adopting reader retains its numeric syntax and supplies an ordering for
unlimited values. The user's ceiling applies by default, and the tightest
project value wins. Lasting ceilings belong in the user or per-install config.
Project metadata discovery can omit or replace the global metadata. Each limit has an independent `allow-document-NAME` user
setup switch, default off. `--allow-document-limits NAME[,NAME]` applies for
one invocation. An explicit `--trust DIR` permits increases from files inside
that resolved tree for documents inside it. The clamp warning names the
narrowest shared folder and asks the user to review before trusting it. The legacy Lua-only list still
applies to Lua. Project attempts to grant permission or exceed the ceiling
have their own mute IDs.
Under the agent profile, project layers may only tighten the baseline even
with an explicit permission or folder trust.
An out-of-range or non-finite limit emits `document-limit-invalid` and yields
to a valid lower layer or the setting default. Individual adopting readers are listed in the
reference under Document limits, including Obsidian's note depth and per-note size.
Diagram limits, raw rendering and SMILES configuration, flat and ASCII output
settings, Office inputs and outputs, table-cache controls, page citation
configuration and calculator seed paths travel through Pandoc writer variables
set by pdfmd. Reserved keys in a document or linked metadata emit
`internal-key-ignored` and are removed.
The generated metadata merge also uses a writer variable to select its YAML
file, so document metadata cannot substitute a different merge.

Bundle size, shrink and LibreOffice timeouts, and SVG and page DPI use one
parser. Bundle bytes must fit in a platform-sized integer, process waits are
limited to signed 32-bit milliseconds and scan resolution is capped at 2400
dpi. Invalid values report `document-limit-invalid` and yield to lower settings
layers. Oversized YAML integers reach the resolver without discarding
neighbouring settings.
The bundle cap measures selected file payload. Source text, manifest, excerpt
records and base64 overhead are outside it. The attachment pass checks
embedded binary file sizes before decoding them. It omits out-of-root image references before
hashing, including symlinks, and reports skipped names in one `attachment-outside` note.
embedded binary file sizes before decoding them.
The restore cap uses the same setting and measures all restored output bytes,
including the source and each additional destination named by `also:`.
Restore checks the intermediate unpack plan before materialising its payload.
Project bundle collection checks where file links resolve before reading them.

The table measurement reader checks the same confined regular-file rule in
Python and in the Lua filter's readback. Invalid entries fall back to character
counts. Table dimensions are bounded in points after relative lengths resolve.
The stderr bridge checks the leading marker of a named Lua warning against the
shipped filter paths supplied to that invocation. Text containing a marker
mid-line remains ordinary Pandoc stderr.

Restore, unpack and kit extraction recheck destination links after creating
parent folders, before writing. Dangling final links are refused even when
their referent would be inside. This check and the write are separate operations.
Build record writes and retention are confined to the resolved parent of the
selected cache root. A cache link that leaves that parent emits
`build-log-cache-path` and the record is skipped.

PDF backup retention prunes only when writing a distinct copy. A zero cap
turns off new copies and leaves existing backups in place.
### Executable pins (D207 #4)

Tool location keys and engine selections in project layers take bare names
by default. The tool location keys resolve names through PATH. A project Lua
reader requires permission even when its filename is bare, and then uses the
Lua trust checks. Paths can come from the user
config or the command line. The shared permission `allow-document-tool-paths`
allows paths from project layers, as do `--allow-document-limits tool-paths`
and explicit folder trust for the document and settings file.
A relative Lua reader in a user preset is anchored to the config file's folder.
Under D212, a named Office Lua profile in a document or linked metadata uses
the same permission. Folder trust also covers the resolved profile. Refusal
uses the default profile and gives the same one-run command as the Lua reader
hint. A relative profile in user settings starts beside those settings.
Pandoc spreadsheet conversion confines input paths to the document folder
unless the tool-path permission or folder trust allows them. The converted
CSV map is a writer variable and the private metadata guard removes source maps.
The agent profile ignores project tool pins even if they name a bare
executable or the project would otherwise have permission. CLI pins remain available.

### Numbered LaTeX headers (D210 #1)

Project metadata can supply `pdfmd-header-file-N`. pdfmd resolves and checks
paths beside the primary document. Without the tool-path permission, relative
parent components and paths resolving outside that folder are refused. The
header merger receives private copies of approved, regular header files.
`header-max-kib` limits each file to 1024 KiB by default and follows D206 #3.
An unreadable or oversized file emits `header-file-unreadable` and is skipped.
The table measurement run uses the same checked copies. The Lua diagnostic
bridge finds the shipped filter only in a Lua-filter option's actual value.

### Private Pandoc metadata

The metadata guard drops private top-level `pdfmd-*` keys from document and
folder metadata. Public document keys still reach the build. Private metadata
supplied by the build's command arguments and the header snapshot are kept
for their filters. The custom page-break marker and converted image map use
writer variables.

### Outside-project bibliographies (D207 #5)

The bibliography merge resolves paths before comparing them to the primary
document's folder. The user setting `outside-project-bibliography` defaults
to `allow`. An outside BibTeX `@preamble` warns that it is raw TeX. `refuse`
skips outside bibliography sources in the merger, excerpts and check readers,
with a warning naming the setting. A conversion whose local Pandoc defaults
name an outside bibliography stops before Pandoc's independent reader runs.

### Reusable LaTeX exports (D207 #6)

`tex-safe-cache-dir` in the user config gives generated headers, bibliography
copies and graphics a stable directory that TeX can read. A configured directory must
be absolute and writable, and its resolved path must avoid TeX-special
characters such as percent and hash. When unset the usual cache is used.
Its `tex/`, `bibliography/` and `images/` directories must resolve below the
configured root. All headers below the root count as pdfmd's own.
The agent profile requires the caller to choose `--cache-location` when a
LaTeX export names generated bibliography or graphic assets.

### Project template links (D207 #7, D208 #7)

One helper applies `project-template-symlink: allow|refuse` to project
templates for all writers, including Office reference documents and Pandoc's
template partials. The user config defaults to `allow`. A refused link
in automatic discovery yields to the next candidate. A refused explicit
selection stops with the setting named. The containment check follows directory
aliases and compares directory identity before deciding whether a template
was reached through the project. Resolution errors refuse the path.
The offline templates guide describes sharing a template through a kit or a
pinned installation.

### Naming ignored settings and resources (D206 #2)

The bounded audit covered kit-resource scans and precedence, layered table
settings, missing measurement entries, missing tool pins, folder Office
profiles and LaTeX bibliography cache-copy failures. Their diagnostics identify
the affected setting or path and say how to use a different input.

## 4. Gaps, known and measured
- SURVEY 2026-12-02 (Terra, read-only; notes/design/audit/reports-2026-12-02/security-survey.md): a PARTIAL per-route inventory; most engine cells are STILL UNKNOWN, so a `strict` level cannot yet be promised per route. Verified gaps: the native renderer's local image loader joins relative paths to the base folder without a containment check (an image `../outside.png` is read); direct `.tex` and direct Office routes skip the Pandoc Lua checks; the whole-file `.qmd` route runs Quarto with none of pdfmd's trust machinery; diagram timeouts apply only when the runner and Python are found. Suggested design starting point: refuse a route when pdfmd cannot VERIFY the requested restriction, naming the fix.
- A document can ask for raw LaTeX; pdfmd's TeX route runs with Pandoc's defaults (no shell escape is enabled by pdfmd; not re-verified); the safety of an `--install` fetch is SHA-256 pinning, not a signature.
- The audit findings of the read-only reviews R1-R8c (97 items; many security/data-safety ones) are being fixed by lane f (batches fr8a-fr8h; landed so far: fr8a, fr8b as fr8br, fr8d, fr8e); the remaining ones are listed in the notes' investigation reports. [entry]
- `pdfmd --serve` is a local API: a request body is read before the token is checked (by design, for keep-alive); two projects served at once in ONE browser overwrite each other's token cookie (fix: name the cookie after the port; TODO Colophon line); a server that dies is not noticed by the Mac app.

## 5. Open work
`--security` (design which renderer honours which level, then build); the Quarto first-use prompt and placeholders; kit first-use prompt for fetched kits; raw TeX and front-matter `pdfmd-options` under strict; a `--check` pass for untrusted input; docs: an untrusted-input page and the `--doctor` hint; agent profile that refuses guessing and discovery (agents.md).

## 6. Decisions pending
DECISION B ANSWERED 2026-12-01 (D173), so items 1-3 below are DECIDED (their old "whether" and "recommendation" wording is kept as the record): yes to all five points (levels, document can only tighten, refuse with the fix, one mechanism with `--trust`, raw TeX and `pdfmd-options` under `--security`, same first-use prompt for fetched kits). What is left is the DESIGN: the per-renderer table of what each level blocks.
1. The levels (decision B): recommendation: three levels `basic` (today's behaviour with the checks that already exist), `default` (today's default; the name is kept for compatibility), `strict` (no remote, no raw HTML, no discovered or embedded Lua, no raw TeX, no `pdfmd-options` from the document that can change engines/tools) — to be reduced to what every renderer can really enforce; and trust only in the user config; refuse with a fix message when nobody can answer.
2. Whether trusted-folder trust (`--trust`) replaces `--trust-lua` for filters too (one mechanism). Recommendation: yes, with `--trust-lua` kept as an alias.
3. Whether raw LaTeX and in-document `pdfmd-options` are inside `--security` (the existing TODO line does not name them). Recommendation: yes.
4. The first-use prompt for fetched kits and templates: same prompt as Quarto's.

## 7. Rules not to re-ask
Execution is OPT-IN and loud; a document or folder may only tighten, never loosen; nothing is dropped silently (a placeholder and a WARN instead); no prompt when nobody can answer: refuse with the fix; the defaults of today do not change before 4.0; a discovered Lua filter of the author's own runs without a prompt (the author edits `nulabreport.lua` often): the NOTE is the guard.

## 8. Documentation coverage (2026-11-30)
`--trust-embedded`/`--trust-lua` are in README and reference; `--allow-remote-images`, `--allow-unsafe-urls`, `--no-html` only in reference/help; `folder_options_safe` and the server's security checks are only in code and the audit; no single "untrusted input" page exists.

<!-- proposed: no-execute -->
