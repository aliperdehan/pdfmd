# Design: kits, templates and themes (draft 1, public-safe body)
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
History: notes entries 3du (design and build log C1-C4), 3et (kits repository, Tectonic), 3dw (three levels), 3dk (Eisvogel), 3dl (template files), D151, D153 #4, D161, D162 and the repository `~/dev/tex/kits` (published as pdfmd-kits).

## 1. Current truth (one screen)
- A KIT is a named, versioned unit for a whole document pipeline, described by a `.kit` file (YAML, `kit-format: 1`): its LaTeX package or class, modes, default metadata, Lua filter, citation style, carried files, helper keys. A folder holding a `.kit` is a kit. pdfmd names no package and no course: the `.kit` is data. [docs]
- Template kits can run Lua filters under the existing trust rules. Format 2 adds `kind: engine`, the data-only manifest whose adapter runs its declared program. `kind: code` and unknown kinds are refused.
- Selection: `kit: name[:mode]` at any layer (global < preset < folder < document), `--kit` on the command line (replaces the lower layers unless `kit-stack` says otherwise), `kit: none` drops what is below; modes have course-code aliases; a folder layer's `kit:` selects by NAME only (never a path: folder options cannot name code). [exists: registry `kit`, `kit-stack`]
- The kit install folder used for discovery and engine registration follows
  `kits-dir`, then `data-dir/kits`, then the folder beside the config. Template
  and CSL pins follow the install settings in [install.md](install.md).
- A kit is found by path, by a `kits/` folder beside the document and up its parents, by the config's `kits:` list (a path or `{path:, aliases:}`), by the config folder's `kits/`, by the TeX tree (`kpsewhich NAME.sty`) with a cached location, or fetched with `pdfmd --install kit:SOURCE` (a folder, a git repository, or a bare name from the default repository). [docs]
- The kits repository (`pdfmd-kits`, public, tag v0.1.0) ships apa7, achemso, acmart, elsarticle, ieeetran, llncs, mla, moderncv, revtex and a `csl` kit of citation styles, each with an example built over lualatex, xelatex and Tectonic and a provenance table (sources, licences, SHA-256). nulabreport (private) ships `nulabreport.kit` with modes qca, orgchem, genchem, prelab, biochem. [entry]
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
- Carrying: `carry:` names files; a named FILE keeps its kit-relative path, a named FOLDER is carried flat beside the document (TeX looks there first). attach-source and bundle record the kit name/version/mode; a restored report gets no `kit:` selection of its own (the 3.31.38 log says the embedded source gets `kit: none` so nothing is inherited; not re-verified), everything the kit contributed is MATERIALISED (preamble in the source, defaults + Lua as embedded files), so a rebuild works without the kit. Verified pixel-identical with an empty config and TeX tree. The kit's Lua filter is not in `carry:` (the embedded one is what ran).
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

## 4. The `.pdfmd/` course layer and appending metadata [docs]
`.pdfmd/metadata.yaml` (Pandoc metadata) and `.pdfmd/config.yaml` (`options:`) in the document's folder or ANY folder above it, nearest first; `inherit: false` ends the walk. Winning order for metadata, lowest to highest: global, folder layers (farthest first), the document's `metadata/` or beside-document files, front matter; lists REPLACE. `key+:` appends (`author+: [B, C]` = inherited, then B, C) and `metadata-append: [author]` makes a key append by default. A `kit:` in a layer is by name. Carrying the layers in attach-source/bundle: `layers: {options}` in the manifest, restored into `.pdfmd/config.yaml` (an existing file is kept, a NOTE lists differences). Project `bundle-max-mb` caps the total of carried kit resources and project bundle files and follows the user ceiling. Kit files use the budget first.
The image manifest hashes pictures in chunks within the same size cap. It skips an
entry if the image would exceed the remaining hashing budget.
KNOWN: pdfmd RESOLVES symlinked document paths, so a build in a symlinked `done/LR*` folder does not see the parent's `.pdfmd/` (observed; unresolved) [entry].
Restore checks decoded attachments, kept-source entries and embedded payloads before
creating scratch files. It checks chunk padding before expanding it.
It also uses `bundle-max-mb` for the total size it writes, including restored
settings and file aliases. Project collection skips links leaving its root.

## 5. Direction for kits (decided as DIRECTION, nothing built)
- D151: kits become the plugin/extension model: several KINDS; a template kit (TeX class, Lua, metadata, style) is the safest; a kind that can run code is flagged and has stricter trust (first-use prompt; folder options cannot name code). Candidates to move out of the core: excerpts, chemistry (SMILES, mhchem), maybe Obsidian, calc. The mechanism for code-running kinds is OPEN (leaning: separate PyPI packages pdfmd discovers when installed). DESIGN RULE already in AGENTS.md: a new feature is a package with a narrow seam (few `core.NAME` reads, no reaching into other packages) so a later move is a copy plus a loader.
- D161: tiers: BUNDLED (ships in the wheel, on by default, can be switched off: "built-in kit"; calc could live here) / OFFICIAL (the `pdfmd-kits` repository: installed by name, own release cadence, pinned by hash) / LOCAL (a path, a `.kit` file, or found by a search the user STARTS: Spotlight `mdfind` on demand, never a whole-disk crawl) / COMMUNITY (an index later) / plus the plain-template tier. The difference between bundled and official is trust, cadence and size, not authorship. The author's picture: pdfmd as "a decent core plus a library ecosystem, like Python itself": built-ins are the standard library, community kits are PyPI; rebuilding built-ins as bundled kits keeps the seam honest.
- D162: themes as DATA (colour/spacing tokens: one schema serves an AI prompt and a manual editor); a kit that changes layout is code and falls under D151's flag. CONTRIBUTING: free forking, AI use allowed, tests + gates + some human review; pull requests sparingly, for the core; contributors pointed to kits; DCO and an AI-disclosure line undecided; the Linus Torvalds quotation is NOT verified (search when the file is written).

## 6. Open work
`settings:` (named settings with a line template) and a kit `options:` list (so `draft` needs no preamble); a Pandoc-template kit after an Eisvogel spike (not built: Eisvogel ships bundled, `--install eisvogel` and `--install template:SOURCE` exist since 3.34.463 and 3.35.47, but a kit's `template:` in its metadata is read relative to the document, so a probe kit with its own `t.html5` failed with "template 't.html5' does not exist"); first-use trust prompt for fetched kits; `requires:` (descriptive only today: `--kits` shows it; a check before the build and in `--doctor` is not built, while a TeX run that fails on a missing `.sty` already says "install it (tlmgr install X)" and `dependencies:` resolves offline packages); Typst, HTML and Word parts (kits 0.2: `typst/`, `css/`, `office/`; the `office:` helper block folds into a `.kit` and a template kit carries `resources:` folders, but no `typst/`, `css/` or reference-document part of a kit is read); `--kit new|check|pack` (not built: `--kit new` is read as a kit named `new`; `--kits NAME-OR-PATH` shows and checks one kit); did-you-mean polish; the kit guide and docs (recipes and agents guides have nothing on kits); the GUI's "new project from a kit"; kits switching from `geometry: " "` to `no-auto` (needs a kits release requiring pdfmd 3.32.8); per-kit tags (a kits-repository CHANGELOG exists per the 3et log; that repository was not re-read); compile-each-kit tests (only apa7 was tested well and it found many bugs); the default `kit-sources` repository; a physics house style undecided (no single one exists).

## 7. Decisions pending
THE CONTAINER DESIGN (decision C) now has its own file: container.md (2026-12-01). The items below that it settles are marked there.
D174 (2026-12-01): the author: everything we want needs a container regardless, so kits must be built anyway: the container (decision C) is the next major piece of work; chemistry (RDKit, chemfig, Indigo) and the bridge engines (soffice, Calibre, wordcraft-cli) move into kits after it; Quarto too.
00. D175 (2026-12-01): decision E ANSWERED (engine split agreed; native renderer leans opt-in). The container design (C) now has to carry: engine kits (N165), the chemistry kit (D174), GUI kits (N166), presets and a first-run setup (N167), Quarto, fetched templates.
0. N165 (D171): should engines (soffice, calibre, wordcraft, maybe the TeX engines) become KITS, so a user installs only the outputs they want? Part of the kit-kind model (decision C) and of E (built / moved / kept). Decided in part by D174/D175 (2026-12-01): soffice, Calibre and wordcraft-cli are engine kits; TeX and Typst stay in the core; the container design is decision C (container.md).
1. The kit-kind model (decision C of the roadmap): which kinds exist (template, code-running, theme, dialect) and which tier each lives in. Recommendation: define three kinds now (template = no code; filter = Lua only, today's trust rules; code = flagged, stricter), build NOTHING for `code` until the trust design (security.md) is settled.
2. Eisvogel updates and distribution through the template-kit tier, including the marketplace route.
3. Which built-ins become bundled kits and when (D164 #4: "built, moved to a kit, or kept as is" per feature): recommendation: do nothing until the kit mechanism can carry Python; then move heavy or optional ones first (chemistry engines, Quarto), keep calc/tables/excerpts/Obsidian flavour in the core.
4. Where themes live (data in a kit vs a core setting) and the CONTRIBUTING details (DCO, disclosure).

## 8. Rules not to re-ask
Kits get no minor version of their own (3.31.x patches, then D153: no versioning change in v3); `--kit` replaces by default; a kit never carries course-staff material; a folder layer cannot name a path; nothing course-specific lives in pdfmd; `kits:` entries are trusted; the old `nulabreport-pdfmd.yaml` helper keeps working (the `.kit` generalises it); no `install.sh` for a pdfmd user once a kit is found by name.

## 9. Documentation coverage (2026-11-30)
README "Kits" and reference.md "Kits (--kit, --kits, --install kit:SOURCE; v3.31.34 on)" both exist; the guide for kit authors is a docs-programme item; recipes.md and agents.md do not mention kits. Not compared line by line for `markup-off`, `no-auto:` and the layer-carrying keys.

The user may refuse project template symlinks that leave the document directory.
The offline templates guide shows reuse through a kit or a pinned installation.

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
