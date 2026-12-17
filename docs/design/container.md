# Design: the kit container (decision C): kinds, engine kits, the chemistry kit, GUI kits, presets and the first-run setup (draft 1, public-safe body)
True as of pdfmd 3.34.428 (2026-12-03; Keep profile state temporary and require a record location).
Marks: [exists] found in the checkout (by that script, or measured by hand on 2026-12-01 and stated with its number); [docs] documented in the repository; [entry] only in an old entry, never re-checked.
History: notes entries D151 (kits as the extension model), D161 (tiers), D162 (themes as data), D164 #4 (built, moved to a kit, or kept as is), D171-D175 (stale PDF, wordcraft-cli, decisions B and E), D173 (trust), N165 (engines as kits), N166 (Colophon as kits), N167 (setup window and presets); kits.md (what a kit is today), routes.md (engines), install.md (`--install`).
This file is the PLAN for the container that every moved feature needs. The author's words of 2026-12-01: "everything we want needs a container regardless, we need to build kits anyway".

Engine card lookup uses the original search path in the main process, batch workers and separate writer processes. Document tool pins do not add directories to that lookup.

## 1. Current truth (one screen; no proposals)
- A kit is a folder with a YAML `.kit` file. Template kits can carry a TeX package or class, modes, metadata, a Lua filter, a citation style and files. Format 2 also supports data-only engine cards, whose adapter runs the declared program. The `code` kind and unknown kinds are refused. [docs; see kits.md]
- `pdfmd --install KIND` installs optional pieces from one table with the columns kind, size, source, target and removal: template, csl, kit, tui, translit, ocr, fonts, emoji, math (about 150 MB), pandoc (about 35 MB), typst (about 15 MB) and others; pip extras `math`, `emoji`, `translit`, `pandoc`, `tui`, `yaml` exist; `pdfmd --setup` is the settings TUI. [exists: lib/pdfmd_install, pyproject.toml]
- The fallback chain: `PDF_ENGINES` holds 14 names (lualatex, xelatex, pdflatex, latexmk, tectonic, typst, weasyprint, wkhtmltopdf, pagedjs-cli, prince, context, groff, pdfroff, soffice); Calibre is the ebook bridge; direct routes (Typst, HTML, Office) exist; a built-in native renderer works without Pandoc or any engine. Hand-written lines on 2026-12-01: lib/pdfmd_engines 1,332, pdfmd_chain 372, pdfmd_bridge 780, pdfmd_direct 676, pdfmd_office 3,400, pdfmd_native 1,934, plus the GENERATED vendored lib/pdfmd_inkmd 18,891. [exists, measured]
  Card names ending in `.exe` can be selected literally. Built-in words and their executable spellings are reserved.
- Chemistry: lib/pdfmd_smiles 277 lines and lib/pdfmd_chem 1,166 lines: RDKit is a thin launcher; the chemfig/mol2chemfig and Indigo engines are NOT built; `mhchem` is a separate maths feature. [exists, measured]
- Colophon: `gui/mac/` about 11,000 lines of Swift (Mac only), `lib/pdfmd_web` about 1,500 hand-written lines plus a 0.55 MB bundled editor, `lib/pdfmd_serve` about 1,200 lines (the JSON core, D155). All tracked code in `lib/` is 7.2 MB; the weight of pdfmd is the engines, which are external programs it never ships. [exists, measured]
- The decisions in force: kits are the extension model and a code-running kind needs stricter trust (D151, D173 points 2-5); one trust design: a document can only tighten, trust lives in the user's config and `pdfmd --trust DIR`, nobody can answer means refuse with the fix (D173); chemistry (RDKit, chemfig, Indigo) is ONE kit and soffice, Calibre and wordcraft-cli are engine kits (D174); the core keeps the machinery, Pandoc driving, TeX and Typst; the bridges and the HTML printers/legacy engines become engine kits; the native renderer leans to an opt-in kit (D175); wordcraft-cli comes AFTER LibreOffice, adjustable (D172); the build order is: the container first, the moves after (D174).

## 2. What the container has to carry (requirements, each with its source)
1. KINDS: template (no program; today it may carry a Lua filter under the Lua trust rules, D151), filter (Lua only: today's trust rules), code (a program or Python: flagged, first-use prompt), engine (a PDF or conversion engine), theme (data, D162), gui (a studio or an app). [D151, D161, D162, N165, N166]
2. A MANIFEST that declares: name, kind, version, tier, the minimum pdfmd, what it REQUIRES (programs with their detection, Python packages, other kits), what it PROVIDES (engines, features, syntax), and how to INSTALL it (size, source, SHA-256, target, removal). The `--install` table is its seed. [N167, install.md]
3. THE CHAIN AS DATA: an engine kit says where it wants to sit; the user's list wins; the order stays predictable and `--doctor` can explain it; an engine that is absent ON PURPOSE is not an error. [D172, N165]
4. TRUST AND CHECKSUMS: a fetched kit is pinned by SHA-256 and gets the first-use prompt of D173 (refuse with the fix when nobody can answer); a path or a listed `kits:` entry stays trusted. [D173]
5. A PROMISE: the manifest format is additive-only (like the result record of decision A), so a kit written today still loads next year. [D170]
6. NO MIGRATION: a feature that moves is "a copy and a loader" (AGENTS.md rule: its own package, one narrow seam), tested by a compile-each-kit test. [AGENTS.md, D153 #4]
7. INSTALL EXPERIENCE: presets over the table, a first-run offer when a needed piece is missing, `Everything` as one click or one command, an Agent/CLI-only preset with no GUI, removal in one command. [N166, N167]

## 3. Proposal (written 2026-12-01; ALL EIGHT QUESTIONS OF SECTION 5 WERE ANSWERED 2026-12-02: P2 is decided by D176 (cards first), P1 by D178, P4 by D179, P5 by D180 (the Light preset is Pandoc and Typst; the native renderer stays in the wheel until 4.0, D183), P3 by D184; the soffice and Calibre glue stays in the core as a shared helper that their cards name, D176/D182)
P1. ONE MANIFEST: extend the existing `.kit` file (`kit-format: 2`): a `kind:` field (default `template`, so every kit written today loads unchanged), `requires:`, `provides:`, `install:` (size, source, sha256, target) and `tier:`.
P2. ENGINE KITS ARE DATA FIRST. An engine is a program pdfmd runs, so most engine kits need NO code, only a declaration: the program and how to detect it, a version probe, the command line as a template with `{in}` and `{out}`, the formats it takes and gives, the error patterns that mean "stop" or "try the next one", and a place in the chain. Example: wordcraft-cli takes the DOCX that Pandoc made and writes the PDF; LibreOffice, Calibre, weasyprint and the others are the same shape. Data-only kits are the safest kind (nothing to execute except a declared program), so they need the lightest trust: the first-use prompt at install and the pin.
P3. IN-PROCESS CODE only where an engine really needs Python (the chemistry kit's RDKit calls, a Quarto runner): a Python package that pdfmd discovers when installed (D151's leaning), declared in the same manifest, with the strict trust of D173. Not needed for the first moves.
P4. THE CHAIN (D189: there is no `engine-order:` key; the existing `-e`/`pdf-engine:` list is the user's list and a card's name is a word in it): the user's list wins; engine kits carry a default rank and a hint (`after: soffice`); the resolved order and the reason for each place are printed by `pdfmd --doctor`; a kit that is not installed is listed as "not installed" and skipped without a warning.
P5. PRESETS: `Everything` (preselected), `Light` (Pandoc, Typst), `Agent` (no GUI, no fonts, no native renderer), `Notes` (Pandoc, an HTML printer, the Obsidian flavour: pretty output without TeX), `Custom`; a preset is a named list of kits. First a terminal step over `pdfmd --install`, later a window (the first-run page of the studio kit or an installer screen). A first-run offer ("no Pandoc: install it now? about 35 MB") is what makes it safe to drop the native renderer from the wheel.
P6. GUI KITS: the JSON core stays in the core; the web studio is a `gui` kit (the assets `--serve` shows) and the native Mac app a `gui` kit fetched as a signed, checksummed download; an installer for people who never open a terminal is a separate design (signing, notarization, one per platform).
P7. THE ORDER OF BUILDING (each step proves the one before): (1) the manifest and the engine adapter, with a compile-each-kit style test; (2) wordcraft-cli as the PILOT engine kit (new, so no migration); (3) the chemistry kit (RDKit launcher, chemfig, Indigo); (4) the HTML printers and the legacy engines; (5) the soffice and Calibre bridges (the 3,400-line Office route is a bigger question: see section 5, item 6); (6) Quarto as a code kit, after `--trust` and `--security` exist (decision B); (7) the studio and native kits; (8) presets, the first-run offer, then the native renderer becomes opt-in; (9) the installer design.

## 4. What is NOT in the container
The kit container does not change what a TeX kit is, how a document selects a kit, or the `.pdfmd/` course layers (kits.md). It does not decide Colophon's name or the shared web-UI question (decision F), the release gate (decision G) or the flavour-syntax collisions (decision D).

## 5. Decisions: ALL ANSWERED 2026-12-02 (question, options, recommendation, then the answer)
1. ENGINE KITS AS DATA OR AS CODE? ANSWERED 2026-12-02 (D176): cards (data) first; `kind:` is the door to code kinds, built later; the soffice and Calibre glue stays in the core as a shared helper; wordcraft-cli is the first card. [was: (a) a declaration of a program (P2), (b) a Python plug-in for each engine; recommendation (a)]
2. THE MANIFEST: ANSWERED 2026-12-02 (D178): extend the existing `.kit` file (`kit-format: 2`; `kind:` defaults to `template`; new fields optional and additive-only). [was: extend or a new file; recommendation extend]
3. THE CHAIN ORDER: ANSWERED 2026-12-02 (D179): yes, as proposed (the user's `engine-order:` wins; kits give a rank and a hint; `--doctor` explains; an uninstalled engine kit is skipped without a warning). [was: recommendation yes]
4. THE PRESET NAMES AND CONTENTS: ANSWERED 2026-12-02 (D180): the five above, `Everything` preselected; a preset is a list of kits. [was: recommendation the five above]
5. WHERE THE SIZES AND CHECKSUMS LIVE: ANSWERED 2026-12-02 (D181): one index in the official kits repository, read when installing; a kit never vouches for its own checksum; a kit outside the index gets the D173 first-use prompt. [was: an index or inside each kit; recommendation an index]
6. THE OFFICE ROUTE: ANSWERED 2026-12-02 (D182): move only the engine bridge in step 5; study the 3,400-line Office route as its own small piece of work before touching it. [was: recommendation the same]
7. THE NATIVE RENDERER: ANSWERED 2026-12-02 (D183, not my recommendation): it leaves the wheel and becomes an opt-in kit AT THE 4.0 CHECKPOINT, together with all other irreversible changes. (My suggestion for the gate list, not a condition: the first-run offer exists and the install path was tried on a clean machine.) [was: after the first-run offer and a clean-machine trial]
8. IN-PROCESS PYTHON KITS (P3): ANSWERED 2026-12-02 (D184): decide when the chemistry kit or Quarto needs it. The author's rough direction: the `.kit` is the map of the kit and points to all its files (required files, pluggable code and so on); leans to a folder of files the card lists, over entry points. [was: recommendation not to decide yet]

ALL EIGHT QUESTIONS ARE ANSWERED (D176, D178-D184, 2026-12-02): decision C is CLOSED; what remains is building the container (section 7), after Track 1.

## 6. Rules not to re-ask
Nothing moves before the container; a move is a copy and a loader; the JSON core stays in the core; the manifest is additive-only; a kit never runs code without the trust of D173 (refuse with the fix when nobody can answer); "Everything at once" stays one click or one command; the TeX and Typst glue stays in the core.

## 7. Open work
BUILT 2026-12-02 (pdfmd 3.34.200-206; D186, D188, D189): `kit-format: 2` with `kind`, `requires`, `provides`, `install` and `tier`; the data-only engine card and its shell-free adapter; card names in `-e`/`pdf-engine:`; the bundled wordcraft-cli pilot after soffice; and the compile-each-kit test. Engine-card authoring is documented in the reference. Format-2 `resources:` is built (D193; see kits.md).

Open: the chemistry kit, engine bridge moves, `--security` and `--trust`, presets and the first-run offer, studio and native kits, and the installer design.

## Engine roles and converter lists

### Current routes (checked at 3.34.348)

PDF printing uses the existing `-e`/`pdf-engine:` list. A non-PDF card appears as a
converter card in `--doctor` and `--kits`. Naming it in the PDF list is refused.

| Output | Default | Other existing route |
| --- | --- | --- |
| DOCX and FB2 | Pandoc | `-e calibre`, from an EPUB |
| ODT | LibreOffice from Pandoc's DOCX. If LibreOffice is missing, use Pandoc's OpenDocument writer | An ODT/OTT reference selects Pandoc in auto, or set `odt.engine` |
| RTF, plain text and EPUB | Pandoc | `-e soffice` from DOCX or `-e calibre` from EPUB |
| DOC | LibreOffice from DOCX | |
| AZW3 and the other Calibre-only formats | Calibre from Pandoc's EPUB | |
| HTML | Pandoc | No separate HTML writer in the ordinary Pandoc route |

Pandoc 3.13 and 3.1.3 built DOCX, ODT, RTF, EPUB and HTML from the same small Markdown
file. With LibreOffice disabled, both used Pandoc for ODT. With Calibre explicitly
unavailable, AZW3 and explicitly requested Calibre DOCX both gave the missing-tool fix.
LibreOffice and Calibre were not run.

### Settled rules (D189 point 4 and D207 answers 20–22)

- The role is PDF printer, reader or converter. Lists are per output format. The
  reader and intermediate requirements still determine whether a converter can run.
- A newly available card is opt-in by name. It is shown at the end for each output
  and leaves the existing automatic chain in place. Doctor announces it once. The
  existing first-run notices use marker files under pdfmd's configuration root
  when user configuration is enabled.
- A list advances for a missing tool or a failure the converter declares retryable.
  A genuine failure stops with its message. A named converter stays in the user's
  list. A missing sole choice is an error with a fix. Passing over one choice in an
  ordered list produces a note.
  Lists have no entry count cap. In the default ODT route, an attempted DOCX
  build or conversion that fails stops the build.

### Built in 3.34.377

Config and metadata now accept `converters:`, and the command line takes
`--converter FORMAT=NAME[,NAME...]`. Doctor and the kit listing share the list
resolver. The built-in order is retained where the user supplies no list.
Non-PDF cards are listed by rank after the active list and are selected by name.
Direct lookup honours the same reserved engine words as registration,
including their `.exe` spellings.
Both lookups require the manifest to resolve inside its own card folder.
Card error regexes scan up to 64 KiB at each end of long stderr. The machine
setting `options.engine-error-scan-kib` changes the per-end byte budget.

### Setting design

Use `options: {converters: {docx: [pandoc, calibre]}}` in config and the same
`converters:` mapping in `pdfmd-options:` in front matter or linked metadata.
Use a repeatable `--converter FORMAT=NAME[,NAME...]` on the command line. The format
on the flag also works for builds with several outputs. Like `pdf-engine:`, each
value is an ordered list of names. A mapping fits the existing per-kind settings
and lets the usual option layers override a format at a time. An alternative is a
separate scalar key and flag for each format, such as `converter-docx:`.

The user's list replaces the default for that output. Unselected cards follow it in
the listing, ordered by card rank. The existing defaults retain their built-in order.
Doctor and the unqualified kit listing show the resolved lists and identify cards
that require naming. A named kit still shows its declared inputs and outputs.
The existing PDF list stays the way to name a PDF printer. The bundled wordcraft-cli
pilot keeps its existing PDF role.

Built in 3.34.378. Format 2 declares retryable exit statuses with
`engine.retryable: [EXIT, ...]`. The first matching `engine.errors` rule still
controls its matching failures. A missing program or declared retryable failure
advances the list. An undeclared failure stops with the converter's message.
ODT's default uses Pandoc after missing LibreOffice and stops on a real error.

Built in 3.34.379. New PDF and non-PDF cards appear after the active list, in
rank order among the choices that still need naming. The bundled wordcraft-cli
pilot retains its automatic position. Doctor announces each previously unnamed
card once, using a marker beside the existing first-run markers in the
configuration root. This includes the JSON doctor report.


## 9. Entries behind this file
D151, D161, D162, D164 #4, D170-D184, D186 (the first build), D188-D189 (the engine list: no `engine-order`), D193 (`resources:`), N165-N167, 3du, 3et.

<!-- proposed: engine-order -->
