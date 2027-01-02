# Design: kits, templates and themes (draft 1, public-safe body)
True as of pdfmd 3.35.90 (2026-12-23, the open work checked against the code).
True as of pdfmd 3.35.56 (2026-12-14, verify sweep of the kits open-work list: still open are settings, kit options, a kit that carries a Pandoc template, the fetched-kit prompt, Typst and HTML parts and `--kit new|check|pack`; partly built are the `requires:` hints and Word parts).
True as of pdfmd 3.35.47 (2026-12-14, offline Eisvogel installation).
True as of pdfmd 3.35.34 (2026-12-13, install folders).
True as of pdfmd 3.34.636 (2026-12-08, Office preamble copy validation).
True as of pdfmd 3.34.635 (2026-12-08, unstaged kit dependencies).
True as of pdfmd 3.34.632 (2026-12-08, Office preamble inspection and copying).
True as of pdfmd 3.34.624 (2026-12-08, bounded style reads and literal TeX lookup names).
True as of pdfmd 3.34.602 (2026-12-07, versioned kit resource shadow notes).
True as of pdfmd 3.34.593 (2026-12-07, Eisvogel cap and engine chain note).
True as of pdfmd 3.34.596 (2026-12-07, Office profile declaration compatibility).
True as of pdfmd 3.34.586 (2026-12-07, bounded Eisvogel preflight).
True as of pdfmd 3.34.581 (2026-12-06, kit preambles for Office profiles).
True as of pdfmd 3.34.571 (2026-12-06; Eisvogel engine fallback).
True as of pdfmd 3.34.570 (2026-12-06; shared template partials).
True as of pdfmd 3.34.553 (2026-12-06; package-key discovery shortcut).
True as of pdfmd 3.34.552 (2026-12-06; unreadable local Eisvogel).
True as of pdfmd 3.34.551 (2026-12-06; iterative template link preflight).
True as of pdfmd 3.34.516 (2026-12-04; PDF and kept-source restore budgets).
True as of pdfmd 3.34.495 (2026-12-04; decoded restore budgets and manifest validation).
True as of pdfmd 3.34.488 (2026-12-04; Eisvogel link policy before opening a local candidate).
True as of pdfmd 3.34.478 (2026-12-04; bundle collection and restore budgets).
True as of pdfmd 3.34.475 (2026-12-04; project template path and partial checks).
True as of pdfmd 3.34.420 (2026-12-03; Keep kit shadow advice accurate and advisory).
Marks: [exists] found in the checkout by that script; [docs] documented (README "Kits", docs/reference.md "Kits (--kit, --kits, --install kit:SOURCE)", the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3du (design and build log C1-C4), 3et (kits repository, Tectonic), 3dw (three levels), 3dk (Eisvogel), 3dl (template files), D151, D153 #4, D161, D162, D174, D175 and the public `pdfmd-kits` repository.

## 1. Current truth (one screen)
- A KIT is a named, versioned unit for a whole document pipeline, described by a `.kit` file (YAML, `kit-format: 1`): its LaTeX package or class, modes, default metadata, Lua filter, citation style, carried files, helper keys. A folder holding a `.kit` is a kit. pdfmd names no package and no course: the `.kit` is data. [docs]
- Template kits can run Lua filters under the existing trust rules. Format 2 adds `kind: engine`, the data-only manifest whose adapter runs its declared program. `kind: code` and unknown kinds are refused.
- Selection: `kit: name[:mode]` at any layer (global < preset < folder < document), `--kit` on the command line (replaces the lower layers unless `kit-stack` says otherwise), `kit: none` drops what is below; modes have course-code aliases; a folder layer's `kit:` selects by NAME only (never a path: folder options cannot name code). [exists: registry `kit`, `kit-stack`]
- The kit install folder used for discovery and engine registration follows
  `kits-dir`, then `data-dir/kits`, then the folder beside the config. Template
  and CSL pins follow the install settings in [install.md](install.md).
- A kit is found by path, by a `kits/` folder beside the document and up its parents, by the config's `kits:` list (a path or `{path:, aliases:}`), by the config folder's `kits/`, by the TeX tree (`kpsewhich NAME.sty`) with a cached location, or fetched with `pdfmd --install kit:SOURCE` (a folder, a git repository, or a bare name from the default repository). [docs]
- The kits repository (`pdfmd-kits`, public, GitHub topic `pdfmd-kit`, tag v0.1.0) ships apa7, achemso, acmart,
  elsarticle, ieeetran, llncs, mla, moderncv, revtex and a `csl` kit of citation styles, each with an example built
  over lualatex, xelatex and Tectonic (not Tectonic for mla and moderncv) and a provenance table (sources, licences,
  SHA-256). Upstream classes and styles are byte-identical copies; the pdfmd glue is in files of its own.
  nulabreport (public) ships `nulabreport.kit` with modes qca, orgchem, genchem, prelab, biochem. [entry]
- `.pdfmd/` COURSE LAYERS (a folder's `metadata.yaml` and `config.yaml`, nearest wins, `inherit: false` ends the walk) make a report as lean as `report.md` + `parts/`; verified pixel-identical to the old `metadata/` folder setup. [docs]

## 2. How a kit takes part in a build [exists: lib/pdfmd_kits; behaviour: docs/entries]
- Discovery by NORMALISED name (case folded; `-`, `_`, space, `.` ignored); two kits with one normalised name in the SAME location stop the build and list both; across locations the order decides. `--kits` lists; `--kits NAME-OR-PATH` shows and CHECKS one kit. `--no-auto kit` = no searching (a path and a registered `kits:` folder still count), `--no-auto kpsewhich` = no TeX tree.
- Layers of defaults, lowest to highest: pdfmd defaults, config, preset, KIT defaults, folder metadata, document, command line (the folder tunes the kit, the document wins). A kit's inline metadata and mode metadata become metadata files between the global file and the folders'. Course-staff material never lives in a kit.
- Package `latex-keys` read the same ordered metadata files as the build (including kit and inherited folder metadata), then the document, Pandoc defaults’ `metadata:` and `-M` in increasing priority. Values retain their LaTeX escapes.
- Office profiles read the generated kit header from the same builder as LaTeX, followed by the settled
  files. The kit wins mode conflicts, and compatible package options merge into its declaration.
  The Office copy preserves the original text of a rewritten declaration in a trailing comment.
  The smallest valid global `header-max-kib` bounds each settlement read. Office then
  streams oversized regular files to the profile copy, checking identity, size and
  timestamps on the handle it reads. A changed copy is discarded.
  A preamble used without a kit goes straight to the profile input.
  If settlement fails, the Office route keeps the discovered text alone. Size and clash each
  emit `office-kit-preamble-unsettled`. A discovered mode that yields emits
  `office-kit-preamble-mode-conflict`. Invalid UTF-8 encountered during settlement emits
  `office-kit-preamble-invalid-utf8` and leaves replacement text available to the profile.
  `--no-auto preamble` leaves just the kit header.
- The PREAMBLE: the kit writes its lines first (`\usepackage[<mode options>]{pkg}`, `\input{…}`), then the user's text, which is scanned in the BUILD COPY only: the same line is dropped (KIT-SAME; the C3 build log of 3du says it shows under verbose output: not re-verified); extra options are merged into the kit's one line (KIT-MERGE, verbose); a contradiction (another mode's option) makes an auto-discovered file yield with a WARN (KIT-YIELD) and an explicit source (`header-includes:`, `-H`) STOP the build naming both sides; anything else (fonts, `\labsetup`, macros) follows with no message. Only whole-line `\usepackage[..]{..}` (options may span lines) and `\input{..}` are rewritten; a package line of an odd shape stops, naming the line, while a non-whole-line `\input` is left alone (3du C3 log; lib/pdfmd_kits/preamble.py). Message IDs are fixed so a later chatter ladder only changes the sink.
- Carrying: `carry:` names files; a named FILE keeps its kit-relative path, a named FOLDER is carried flat beside the document (TeX looks there first). attach-source and bundle record the kit name/version/mode; a restored report gets no `kit:` selection of its own (its source says `kit: none`, so nothing is inherited); what the kit contributed is MATERIALISED (preamble in the source, defaults + Lua as embedded files), so a rebuild works without the kit; the package's helper blocks go along as `<package>-pdfmd.yaml` since 3.35.92, whether they stand in the `.kit` or in a helper file that `carry:` does not name. Verified pixel-identical with an empty config and TeX tree. The kit's Lua filter is not in `carry:` (the embedded one is what ran).
- A package's helper file (`<package>-pdfmd.yaml`) is looked for beside the `.sty` that wins, then in the selected
  kits that ship the package, then beside the installed copy `kpsewhich` finds (`--no-auto kit` and
  `--no-auto kpsewhich` drop those two). So a lone `.sty` copied beside a document keeps its `latex-keys:`. The
  installed copy is asked for from an empty temporary folder: from the document's folder `kpsewhich` answers with the
  lone copy. A lone old `.sty` with no installed package and no kit is not covered: the package must ship its file
  beside the `.sty`. A helper file found elsewhere keeps its own path, so the names under its `lua:` and `office:`
  resolve beside it.
- A path takes its mode from the mapping form; `--kit PATH:mode` is not part of the grammar (`--kit NAME:mode` is).
- A bare name given to `--install kit:` is looked for in `kit-sources` (default: the public kits repository).
  `kit-sources`, `kit-search-depth`, `kit-install-max-mb` and `kit-install-max-files` are config `options:` keys
  with no `--setup` row (they act at install time, not per document).
- TRAP for new kit code: nothing may import `pdfmd_kits` unless a kit is asked for (`tests/test_lua_missing.py` runs
  `pdfmd.py` alone, with the packages hidden).
- No `install.sh` needed: the kit folder goes on TEXINPUTS and BIBINPUTS (the kit folder plain, `carry:` folders recursive), the CSL resolved by path; plain `lualatex` runs outside pdfmd still need the installer. Tectonic ignores TEXINPUTS: kit folders reach it as `-Zsearch-path` (3.32.6; not recursive, so every subfolder holding files is listed).
- `no-auto:` in a `.kit` lets a kit take over pdfmd's automatic margin/mainfont/monofont/mathfont/font/tablewidth defaults (3.32.8; only kinds decided after kit selection; a document's `auto: {margin: on}` still beats the kit). `markup-off:` (3.33.68) switches markup kinds off for a kit.
- `package:` is optional (a class kit uses `documentclass:` in its defaults); a kit with a `package:` and no `version:` takes the version from the package's `\ProvidesPackage` line, so it cannot go stale.
- Trust: a kit named by a path, found in the search places or listed in `kits:` is trusted (no prompt: the exposure equals Lua filters pdfmd already includes from a document's folder). A first-use prompt for FETCHED kits is reserved and NOT built (a NOTE exists).
- Format-2 template resource folders (D193) follow the report's own folders in the bare-name search. Doctor and verbose builds show one `kit-resource-hidden` note per name when a report file wins, naming the winner, other report-local hiders and all hidden shelf copies. Remove or rename the report-local hiders to use the kit resource. For a link to another named hider, the note advises changing its target and lists the link separately. A failed advisory file probe gives a note and leaves the build running. The note gives `--mute kit-resource-hidden` for console output. The diagnostic inspects immediate entries in selected, contained folders and records its note in the build log.


For format 2 engine mappings, the adapter reads `program`, `command`, `takes`,
`gives`, `rank`, `after`, `timeout`, `errors` and optional `retryable`. The
latter lists non-zero integer process exit statuses (an empty list is the default).
The first matching `errors` rule takes priority. Unmatched, undeclared failures
stop. A new card needs to be named to run. Doctor announces it once and lists
it after the configured engine or converter choices for its outputs. See
`pdfmd --doc kits` for the manifest example and field details.

The resource scan also reports unreadable shelves, rejected entries and later kit
copies displaced by earlier ones. Ordinary resources follow the manifest's
search order.
The same mutable note covers declared package styles and filters. Each style path
includes its published date and version when present. Installed paths are looked
up away from the report directory and honour `--no-auto kpsewhich`.

Template kits declare TeX packages in `dependencies` (empty by default). A
`NAME: VERSION` pin at the root or in an individual mode is valid only for a
declared package. Kit keys cannot be reused as names. The resolver ranks local
copies, explicit TeX search paths and the installed copy by announcement date
and numeric version, with the installed copy winning a tie. Unknown values
sort below known values, and an unknown version never meets a pin. The first
declaring kit in the active stack supplies the pin. Each declaring kit supplies
its bundled copies. The chosen styles occupy a content-addressed directory at
the front of TEXINPUTS and Tectonic's search list. The resolver searches local
files. A missed pin warns and leaves the best
available copy in use. A report-local dependency is called a shadow only when
the resolver chooses it. TeX lookup ends option parsing before file names.
`kit-style-max-bytes` limits version and staging reads, including the shadow
report. A capped style has an unknown version. If a selected kit copy cannot
be read or staged, TeX also searches its original directory.

## 3. Templates (Pandoc template files) [exists: registry `template`, `attach-template`; behaviour: docs]
- The user setting `project-template-symlink: refuse` checks project aliases,
  partials and Office references through the shared policy in security.md. The
  partial link check and Typst cache copy walk iteratively and reuse shared partials
  within a walk. The link check continues with siblings after a load error.
- A Pandoc TEMPLATE is a whole-document skeleton named by the output format's extension (`default.latex`, `.beamer`, `.html5`, `.typst`, `.epub` …); pdfmd's `template` key discovers one beside the document, in the project root, its `templates/` folder and the config folder, for the output writer (project root first, then `templates/`). Discovery excludes build inputs and pdfmd-written files (3.34.107). `attach-template` is an attach-source kind, off by default.
- `pdfmd --init TEMPLATE NAME` makes STARTER projects (article, report, notes, slides, book); the word "template" means two things (starter vs Pandoc template): an ambiguous-names audit is a docs-programme item.
- D206 #49 ships pinned Eisvogel 3.5.1 with its BSD-3-Clause notice in `lib/pdfmd_config/templates/`.
  A project candidate named `eisvogel` passes the template-link policy before pdfmd opens it.
  `--template eisvogel` and `pdfmd-options.template` give readable local paths precedence.
  An unreadable or non-UTF-8 local Eisvogel falls back to the bundle for LaTeX
  with `eisvogel-local-unreadable`. A chain starting with Tectonic can use
  the bundle through a later compatible engine. This preflight also uses the
  bundle when `eisvogel-template-max-bytes` (8 MiB by default) caps the read.
  One `auxiliary-read-limit` note describes the engine chain change and names the override.
  The bundled name precedes an installed name and selects the LaTeX writer, with PDF
  engines restricted to pdflatex, xelatex and lualatex. `--install eisvogel` copies
  the bundle and notices into the templates destination. The marketplace route
  for newer versions remains open.
- `--install template:SOURCE` and `--install csl:SOURCE` take an index ID, a GitHub
  `owner/repo` or a direct link, and show source, revision and licence before
  accepting. First-use trust confirmation is open.

The user may refuse project template symlinks that leave the document directory.
The offline templates guide shows reuse through a kit or a pinned installation.

## 4. The `.pdfmd/` course layer and appending metadata [docs]
`.pdfmd/metadata.yaml` (Pandoc metadata) and `.pdfmd/config.yaml` (`options:`) in the document's folder or ANY folder above it, nearest first; `inherit: false` ends the walk. Winning order for metadata, lowest to highest: global, folder layers (farthest first), the document's `metadata/` or beside-document files, front matter; lists REPLACE. `key+:` appends (`author+: [B, C]` = inherited, then B, C) and `metadata-append: [author]` makes a key append by default. A `kit:` in a layer is by name. Carrying the layers in attach-source/bundle: `layers: {options}` in the manifest, restored into `.pdfmd/config.yaml` (an existing file is kept, a NOTE lists differences). Project `bundle-max-mb` caps the total of carried kit resources and project bundle files and follows the user ceiling. Kit files use the budget first.
The image manifest hashes pictures in chunks within the same size cap. It skips an
entry if the image would exceed the remaining hashing budget.
KNOWN: pdfmd RESOLVES symlinked document paths, so a build in a symlinked folder does not see the `.pdfmd/` of the folder that holds the link (seen again on
3.35.90; see section 7).
Restore checks decoded attachments, kept-source entries and embedded payloads before
creating scratch files. It checks chunk padding before expanding it.
It also uses `bundle-max-mb` for the total size it writes, including restored
settings and file aliases. Project collection skips links leaving its root.

## 5. Direction for kits (the direction is decided; of the new kinds only the data-only engine kit is built)
- D151: kits become the plugin/extension model: several KINDS; a template kit (TeX class, Lua, metadata, style) is the
  safest; a kind that can run code is flagged and has stricter trust (first-use prompt; folder options cannot name
  code). Candidates to move out of the core: excerpts, chemistry (the SMILES engines; `mhchem` is explicitly not decided),
  maybe Obsidian, calc. How a code-running
  kind is built is decided when the chemistry kit or Quarto needs it; the leaning is files listed by the `.kit` over
  Python entry points (D184, container.md). DESIGN RULE already in AGENTS.md: a new feature is a package with a narrow
  seam (few `core.NAME` reads, no reaching into other packages) so a later move is a copy plus a loader.
- D161: tiers: BUNDLED (ships in the wheel, on by default, can be switched off: "built-in kit"; calc could live here) /
  OFFICIAL (the `pdfmd-kits` repository: installed by name, own release cadence, pinned by hash) / LOCAL (a path, a
  `.kit` file, or found by a search the user STARTS: Spotlight `mdfind` on demand, never a whole-disk crawl) / COMMUNITY
  (an index later) / plus the plain-template tier. The difference between bundled and official is trust, cadence and
  size, not authorship. The aim is a small core plus a library ecosystem, as Python has: built-ins are the standard
  library, community kits are the package index, and rebuilding built-ins as bundled kits keeps the seam honest.
- D162: themes as DATA (colour/spacing tokens: one schema serves an AI prompt and a manual editor); a kit that changes
  layout is code and falls under D151's flag. What is asked of contributors: container.md, "Contribution guide".

## 6. Open work

### Named settings
Not built. A kit declares named settings, each with the line it writes, so a document sets a value instead of writing
raw LaTeX. Agreed shape: a `settings:` block; for example a setting `scheme` whose value `word` writes
`\LabScheme{word}` into the preamble.
- `settings` is already a reserved key in both kit formats, so adding it changes no format. Today it is accepted and
  ignored without a message.
- Until then such lines go in a mode's `latex:` or in a folder layer's `header-includes:`.
- `latex-keys:` only writes `\renewcommand{\Macro}{value}`, so it cannot call a class's setter commands; a kit's Lua
  filter writes those (as the apa7 kit does).
- Not agreed: the schema, where a document gives the value, and whether `--setup` shows it.

### Kit options
Not built. A kit-level `options:` list, so that an option such as `draft` needs no preamble.
- `options` is a reserved key, ignored today. A mode's `options:` (package options) is built.
- The mapping form of a selection keeps keys besides `mode:` (`Selection.options`, merged across layers); nothing reads
  them.
- Today a `\usepackage[draft]{pkg}` line in a preamble is merged into the kit's line (KIT-MERGE).
- Not agreed: what the list holds (the options offered, or the ones on by default) and how a document turns one on.

### A kit that carries a Pandoc template
Not built. The second tier of kit: a Pandoc template and little else (Eisvogel is the model), after the full-pipeline
kit, which is built. `template` stays the word for a Pandoc skeleton.
- Measured on 3.35.90: a plain `template:` in a kit's metadata has no effect and gives no message.
  `pdfmd-options: {template: t.html5}` there stops with "template 't.html5' does not exist", also when the file is in a
  declared `resources:` folder: the path is not looked up in the kit.
- To build: resolve a kit's template in the kit folder and its `resources:`, and try the natural variants (each writer,
  attach-source with `attach-template`, the template link policy).
- A kit's `defaults:` is a Pandoc metadata file, not a Pandoc defaults file.
- Not agreed: how a `.kit` spells it.
- Tried by hand on nine templates from the web that did not build as they came (2026-12-30, pdfmd 3.36.130, Pandoc 3.9): seven work once pdfmd's part is done for them. What they lacked: definitions that Pandoc's LaTeX
  uses today (pictures, tables without a caption, struck-out words, code colours), files that lie beside the template, and settings that only its own example names, such as `documentclass`.
- So a template on a list carries its settings, its files and its fields. "It built" is not enough to call it checked: one built and dropped half the text beside a table, without an error. The check compares
  the words of the text with those of the PDF, on the author's example and on a text with a table, a picture, code and a reference.

### A bare address in a template's `\url`
Fixed (3.36.171, pull request 79; hardened in 3.36.185 for GFM on Pandoc 3.1.3): when bare autolinks are active (`+autolink_bare_uris`, or `gfm` without `-autolink_bare_uris`), `lib/pdfmd_flavours/addresses.py` (`plain_addresses`) encodes the colon of a top-level single-line `http(s)://` front-matter value as `&#58;`, along with `www.` as `www&#46;` and `@` as `&#64;` inside that address, in the temporary copy Pandoc reads. Templates receive the plain address while explicit links, prose, literal blocks and body autolinks keep their meaning. External metadata files and nested YAML stay outside this change.

### A missing file that no TeX package has
Fixed (3.36.170, pull request 78): `tex_failure_cause()` (`lib/pdfmd_tex/__init__.py`) names `tlmgr install` only for styles in `TEX_PACKAGES`. For an unknown `.sty`, it names the missing file and suggests checking the template download (the file may belong beside the template) or installing the TeX package that provides it.

### Newer Eisvogel versions
Not built. The pinned 3.5.1 is bundled (`lib/pdfmd_config/templates/`, with licence and provenance) and
`--install eisvogel` copies that bundle; nothing fetches a newer one.
- Agreed (D206): the bundled copy stays the quick start and the fallback; newer versions come later through the
  template-kit tier from a marketplace. It needs the item above.
- Also agreed: watch upstream and vendor with a script that has a `--check` drift mode, like `scripts/vendor_inkmd.py`.
  No such script exists.
- Upstream facts (measured 2026-10-27): BSD-3-Clause; keep the notice with the file and do not use its authors' names
  to endorse pdfmd. Release tags are `vX.Y.Z`. `eisvogel.latex` is about 30 KB and `eisvogel.beamer` about 20 KB (not
  bundled). The release zip is about 30 MB only because of example PDFs: keep the template and LICENSE, nothing else.
  A raw download URL on `master` returned 404.
- It needs TeX packages footnotebackref, mdframed, sourcesans, xecjk, draftwatermark and more; an error should name a
  missing one (not tried with Eisvogel).
- A newer copy must work with the oldest Pandoc CI runs (3.1.3 then) or be refused politely: upstream's README uses
  `--syntax-highlighting idiomatic`, which older Pandoc spells `--listings`.

### First-use question for installed kits that start a program
Not built, agreed on 2026-12-29. A kit that the person installed and that starts another program asks once, before the first time; the answer is remembered for that kit.
It is the same question as for fetched kits (below), and a kit whose program changed is asked about again.
The question shows the program's full path and the whole command. Both answers are remembered with the program's and the command's SHA-256. After a no the build goes on with the next engine and says so. A document cannot
answer it, and where nobody can answer the program is not started.

### First-use prompt for fetched kits
Not built. Today `--install kit:SOURCE` runs nothing, names the kit's Lua files and an engine card's whole command in a
`kit-code` NOTE (cards since 3.35.91) and records source,
ref, commit and (GitHub only) the archive's SHA-256 in `.pdfmd-install.json`; after that the kit is trusted like a
local one.
- Agreed (D173, D181; security.md): a fetched kit is pinned by SHA-256. Sizes and checksums live in one index in the
  official kits repository, read at install time; a kit never vouches for its own checksum. A kit outside the index gets
  the first-use prompt, the same one Quarto will use; when nobody can answer, pdfmd refuses and names the fix.
- A kit named by a path, found in the search places or listed in `kits:` stays trusted.
- The index does not exist yet. Public kits are meant to carry Lua, so the prompt matters.

### Fetching a kit's dependencies
Not built. `dependencies:` and version pins choose among copies already on the machine (section 2); nothing is fetched.
A kit should also be able to name where a dependency comes from, for example a GitHub repository.
- Fetch when the kit is installed (`--install kit:...`), never during a build, so offline builds keep working.
- Pin the version and verify what is fetched; `--kits NAME` and `--which` report it. Fetched files land where the kit's
  other files are found.
- pdfmd names no package: one fetch mechanism serves whatever a kit declares, a TeX style or a tool.
- GitHub is asked only on an explicit command, never by default.
- Not agreed: how a `.kit` spells the source. Size, hash and target fields are in container.md (`install:`).

### Trust for styles promoted from outside the report folder
Not built. The kit a document chooses decides which TeX styles go to the front of the search path, and this is trusted
as much as choosing the kit, on purpose. The option: ask for the folder-trust rule before a style from outside the report
folder is promoted.

### Deep chains of template partials
Not built. In a long enough chain of Typst template partials Pandoc itself drops the last one. pdfmd keeps that
behaviour; add a diagnostic only once Pandoc gives a reliable sign of it.

### The same bare name in several folders
Not built, and only maybe wanted. The first folder wins, and a hidden copy is named. An opt-in search through all of
them, appending, may come back; it must be opt-in, because someone who meant the local file to replace a shared one
would be annoyed otherwise.

### Checking `requires:`
Not built. In format 2 `requires:` is a mapping that `--kits NAME` prints; nothing checks it (on 3.35.90 a kit asking
for a program that is not there builds without a word). In format 1 the key is reserved and ignored.
- To build: a check before the build and in `--doctor`. A missing class or package names `tlmgr install X`. It covers
  programs and how they are found, Python packages, other kits and the fonts a kit expects (fonts stay the user's
  install: `--install fonts`).
- Already there: a TeX run that fails on a missing `.sty` says what to install, and `dependencies:` resolves offline
  LaTeX packages. An engine card finds its program through its own `engine:` block.
- Not agreed: the key names inside the mapping.

### Typst, HTML and Word parts
Not built (planned as "kits 0.2"): `typst/`, `css/` and `office/` parts in a kit. No `typst/`, `css/` or reference
document of a kit is read. Word is partly there: the `office:` helper block can sit in a `.kit`, and an Office profile
reads the kit's header lines. Not agreed: keys and file names.

### `--kit new`, `check` and `pack`
Not built. Helpers for kit authors. Today `--kit` only selects, so `--kit new` looks for a kit called `new` and stops;
`--kits NAME-OR-PATH` already shows and checks one kit. Not agreed: what each does, its arguments, and a spelling that
cannot collide with a kit's name.

### Attaching a restored report a second time
Not built (a wish). A restored report selects no kit, so its local `.sty` is an ordinary file of the project. A second
`--attach-source` leaves it out unless `bundle-packages: true` is set (tried on 3.35.92: with it the second restore
builds and keeps the values). Without it the rebuild fails and names the missing `.sty`. Wanted: store the parts a
restore wrote, or a note when attaching.

### Kit guide and recipes
Not built. README and `docs/reference.md` describe kits; there is no guide for kit authors here and no recipe.
Agreed content: what a kit is, the `.kit` format, a tutorial that builds one, and a house-style package as the worked
case. The kits repository's `docs/WRITING-A-KIT.md` can be drawn on; it records the clashes between Pandoc's template
and document classes (geometry, babel against `lang:`, empty `\author{}` and `\date{}`, `\cite` against citeproc,
variable fonts without bold, abstract placement).

### New project from a kit
Not built. The graphical editor (colophon.md) offers a new project made from a kit.

### Room for themes in the kits repository
Built on 26 December 2026: the ten kits of `pdfmd-kits` lie under `templates/`, so that `themes/` has room beside them
([container.md](container.md), "Picture themes").
- Installing goes on working, because pdfmd looks for a kit in the folders of a repository down to `kit-search-depth` (3) levels.
  Tried after the move with pdfmd 3.34.643 from PyPI: all kits, and `apa7` alone, and a build with it.
- Kits that are installed stay, and installing one again replaces it. A clone named in `kits:` of the config has to be named with
  its `templates/` folder, because pdfmd looks one level deep there.

### Follow-ups in the kits repository
Not built.
- apa7: wanted is `pdfmd-options: {bibliography-indent: 0.5in}` in the kit's metadata. Its Lua filter already sets
  a 0.5 in hang by its own LaTeX lines (the `stu` and `man` modes); the key is not used.
- `rsc` was considered and is not a kit: the package is BibTeX styles only, with no layout. The RSC citation style
  is a mode of `csl`.
- mla (biblatex and biber versions disagree) and moderncv 2.6.1 (fontawesome6) do not build under Tectonic; pdflatex
  is untested with the kits.
- Class kits stop pdfmd's automatic margin with `geometry: " "`. Moving to `no-auto: [margin]` is a kits release that
  requires pdfmd 3.32.8 (an older pdfmd warns on the unknown key).
- Changes made after v0.1.0 are not tagged or released. The repository is tagged `vX.Y.Z` and each kit has its own
  `version:`.
- Only apa7 has been used in earnest, which found many bugs; the others need the same. Their examples are built by
  `scripts/check-examples.sh`. In this repository `tests/test_kit_cards.py` loads every `.kit` under `lib/` and
  `tests/`; it compiles no document.

## 7. Decisions pending
The container design (decision C) is closed: D176 and D178-D184, in container.md. It settles engine kits, the chemistry
kit, presets and the first-run offer, and moves the native renderer to an opt-in kit at the 4.0 checkpoint.
1. Which other built-ins become bundled kits, and when. An unconfirmed recommendation: nothing moves until a kit can
   carry Python, then heavy or optional ones first (chemistry engines, Quarto); calc, tables, excerpts and the Obsidian flavour stay in the core. D161 allows calc to move out as opt-out.
2. Where themes live (data in a kit, or a core setting).
3. What the marketplace route for newer Eisvogel versions looks like.
4. A physics house style: no single one exists to follow.
5. A document reached through a symlinked folder: should the `.pdfmd/` walk also look above the path as typed? Today
   the path is resolved first, so only the real folder's parents count.

## 8. Rules not to re-ask
Kits get no minor version of their own (3.31.x patches, then D153: no versioning change in v3); `--kit` replaces by default; a kit never carries course-staff material; a folder layer cannot name a path; nothing course-specific lives in pdfmd; `kits:` entries are trusted; the old `nulabreport-pdfmd.yaml` helper keeps working (the `.kit` generalises it); no `install.sh` for a pdfmd user once a kit is found by name.
pdfmd keeps no table of packages and their macros (removed in 3.28.37): the package or its kit ships the mapping.

## 9. Documentation coverage (2026-12-23)
README "Kits" and reference.md "Kits (--kit, --kits, --install kit:SOURCE; v3.31.34 on)" both exist. agents.md shows
`--kit` and what `--no-auto kit` covers; recipes.md mentions a selected kit only in passing; neither has a section on
kits. `kit-sources` and the install limits are in the README, not in reference.md. The author's guide is in section 6.
Not compared line by line for `markup-off`, `no-auto:` and the layer-carrying keys.

