# Design: the kit container (decision C): kinds, engine kits, the chemistry kit, GUI kits, presets and the first-run setup (draft 1, public-safe body)
True as of pdfmd 3.35.90 (2026-12-23, the open work checked against the code).
True as of pdfmd 3.34.428 (2026-12-03; Keep profile state temporary and require a record location).
Marks: [exists] found in the checkout (by that script, or measured by hand on 2026-12-01 and stated with its number); [docs] documented in the repository; [entry] only in an old entry, never re-checked.
History: notes entries D151 (kits as the extension model), D161 (tiers), D162 (themes as data), D164 #4 (built, moved to a kit, or kept as is), D171-D175 (stale PDF, wordcraft-cli, decisions B and E), D173 (trust), N165 (engines as kits), N166 (Colophon as kits), N167 (setup window and presets); kits.md (what a kit is today), routes.md (engines), install.md (`--install`).
This file is the PLAN for the container that every moved feature needs. Moving features out of the core waits for it.

Engine card lookup uses the original search path in the main process, batch workers and separate writer processes.
Document tool pins do not add directories to that lookup.

## 1. Current truth (one screen; no proposals)
- A kit is a folder with a YAML `.kit` file. Template kits can carry a TeX package or class, modes, metadata, a Lua
  filter, a citation style and files. Format 2 also supports data-only engine cards, whose adapter runs the declared
  program. The kinds `code`, `filter`, `theme` and `gui` and unknown kinds are refused. [docs; see kits.md]
- `pdfmd --install KIND` installs optional pieces from one table with the columns kind, size, source, target and
  removal: template, csl, kit, tui, translit, ocr, fonts, emoji, math (about 150 MB), pandoc (about 35 MB), typst
  (about 15 MB) and others; pip extras `math`, `emoji`, `translit`, `pandoc`, `tui`, `yaml` exist; `pdfmd --setup` is
  the settings TUI. [exists: lib/pdfmd_install, pyproject.toml]
- The fallback chain: `PDF_ENGINES` holds 14 names (lualatex, xelatex, pdflatex, latexmk, tectonic, typst, weasyprint,
  wkhtmltopdf, pagedjs-cli, prince, context, groff, pdfroff, soffice); Calibre is the ebook bridge; direct routes
  (Typst, HTML, Office) exist; a built-in native renderer works without Pandoc or any engine. Hand-written lines on
  2026-12-01: lib/pdfmd_engines 1,332, pdfmd_chain 372, pdfmd_bridge 780, pdfmd_direct 676, pdfmd_office 3,400,
  pdfmd_native 1,934, plus the GENERATED vendored lib/pdfmd_inkmd 18,891. [exists, measured]
  Card names ending in `.exe` can be selected literally. Built-in words and their executable spellings are reserved.
- Chemistry pictures: lib/pdfmd_smiles (277 lines) with lib/pdfmd_lua/smiles.lua. RDKit is a thin launcher; the
  chemfig/mol2chemfig and Indigo engines are NOT built. lib/pdfmd_chem (1,166 lines) and lib/pdfmd_mhchem are
  something else: `mhchem` and `siunitx` text for outputs LaTeX does not make. [exists, measured]
- Colophon: `gui/mac/` about 11,000 lines of Swift, `gui/web` about 1,500 hand-written lines plus a 0.55 MB
  bundled editor, `lib/pdfmd_serve` about 1,200 lines (the JSON core, D155); `gui/win/` holds the Windows shell. All
  tracked code in `lib/` was 7.2 MB; the weight of pdfmd is the engines, which are external programs it never ships.
  [exists; sizes measured 2026-12-01]
- Trust: `--trust DIR` and `--untrust` keep the user's list of trusted folders (Lua filters and readers, document
  limits and more). There is no `--security` flag. [exists; security.md]
- The decisions in force: kits are the extension model and a code-running kind needs stricter trust (D151, D173 points
  2-5); one trust design: a document can only tighten, trust lives in the user's config and `pdfmd --trust DIR`,
  nobody can answer means refuse with the fix (D173); chemistry (RDKit, chemfig, Indigo) is ONE kit and soffice,
  Calibre and wordcraft-cli are engine kits (D174); the core keeps the machinery, Pandoc driving, TeX and Typst; the
  bridges and the HTML printers/legacy engines become engine kits (D175); the native renderer becomes an opt-in kit at
  4.0 (D183); wordcraft-cli comes AFTER LibreOffice, adjustable (D172); the build order is: the container first, the
  moves after (D174).

## 2. What the container has to carry (requirements, each with its source)
1. KINDS: template (no program; today it may carry a Lua filter under the Lua trust rules, D151), filter (Lua only:
   today's trust rules), code (a program or Python: flagged, first-use prompt), engine (a PDF or conversion engine),
   theme (data, D162), gui (a studio or an app). [D151, D161, D162, N165, N166]
2. A MANIFEST that declares: name, kind, version, tier, the minimum pdfmd, what it REQUIRES (programs with their
   detection, Python packages, other kits), what it PROVIDES (engines, features, syntax), and how to INSTALL it (size,
   source, SHA-256, target, removal). The `--install` table is its seed. [N167, install.md]
3. THE CHAIN AS DATA: an engine kit says where it wants to sit; the user's list wins; the order stays predictable and
   `--doctor` can explain it; an engine that is absent ON PURPOSE is not an error. [D172, N165]
4. TRUST AND CHECKSUMS: a fetched kit is pinned by SHA-256 and gets the first-use prompt of D173 (refuse with the fix
   when nobody can answer); a path or a listed `kits:` entry stays trusted. [D173]
5. A PROMISE: the manifest format is additive-only (like the result record of decision A), so a kit written today
   still loads next year. [D170]
6. NO MIGRATION: a feature that moves is "a copy and a loader" (AGENTS.md rule: its own package, one narrow seam),
   tested by a build with each kit (section 7, not built). [AGENTS.md, D153 #4]
7. INSTALL EXPERIENCE: presets over the table, a first-run offer when a needed piece is missing, `Everything` as one
   click or one command, an Agent/CLI-only preset with no GUI, removal in one command. [N166, N167]

## 3. How the parts fit (decided 2026-12-02)
- ONE MANIFEST (D178): the existing `.kit` file, `kit-format: 2`. `kind:` defaults to `template`, so every older kit
  loads unchanged. `requires:`, `provides:`, `install:` (size, source, sha256, target) and `tier:` are optional.
  Built.
- ENGINE KITS ARE DATA FIRST (D176): most engines need no code, only a declaration: the program, a version probe, the
  command with `{in}` and `{out}`, the formats it takes and gives, the errors that stop or try the next one, and a
  place in the chain. wordcraft-cli is the first: Pandoc makes the DOCX and it writes the PDF. Built. A card
  runs a program, so data-only does not mean harmless: only the bundled cards and the kit folders of the user's own
  configuration can register one, never a kit beside a document (tried on 3.35.90).
- THE CHAIN (D189): there is no `engine-order:` key. A card's name is a word in the existing `-e`/`pdf-engine:` list,
  and that list wins. `--doctor` lists a card whose program is missing as not installed. A build says nothing about it
  unless the user named it: a named one that is passed over gives a note, and an error with the fix when nothing named
  can run, listing each name and why. `--doctor` prints the resolved order with the reason for each place. Built. Only
  the bundled wordcraft-cli card has a place in the automatic chain (from `rank:` and `after:`); for other cards
  `rank:` orders the listing.
- THE ORDER OF BUILDING (each step proves the one before): (1) the manifest and the engine adapter; (2) wordcraft-cli
  as the pilot engine kit; (3) the chemistry kit; (4) the HTML printers and the legacy engines; (5) the soffice and
  Calibre bridges; (6) Quarto as a code kit, after `--security` exists; (7) the studio and native kits; (8) presets
  and the first-run offer, then the native renderer; (9) the installer. Steps 1 and 2 are built.

## 4. What is NOT in the container
The kit container does not change what a TeX kit is, how a document selects a kit, or the `.pdfmd/` course layers
(kits.md). It does not decide Colophon's name or the shared web-UI question (decision F), the release gate (decision
G) or the flavour-syntax collisions (decision D).

## 5. Decisions taken for decision C (all eight questions, 2026-12-02)
1. Engine kits are data cards first; code kinds come later; the soffice and Calibre glue stays in the core as a shared
   helper that their cards name (D176). Rejected for now: a Python plug-in for each engine.
2. The manifest is the existing `.kit` file (D178). Rejected: a new manifest file.
3. The user's list wins the chain order; kits give a rank and a hint; `--doctor` explains (D179, its `engine-order:`
   key and silent skip replaced by D189, section 3).
4. Five install presets: `Everything` (preselected), `Light`, `Agent`, `Notes`, `Custom`; a preset is a list of kits
   (D180).
5. Sizes and checksums live in one index in the official kits repository (D181). Rejected: each kit stating its own.
6. Only the LibreOffice engine bridge moves; the Office route is studied first (D182).
7. The native renderer leaves the wheel at the 4.0 checkpoint and not before (D183).
8. How a kit's Python is found is decided when the chemistry kit or Quarto needs it (D184).

## 6. Rules not to re-ask
Nothing moves before the container; a move is a copy and a loader; the JSON core stays in the core; the manifest is
additive-only; a kit never runs code without the trust of D173 (refuse with the fix when nobody can answer);
"Everything at once" stays one click or one command; the TeX and Typst glue stays in the core.

## 7. Open work
BUILT 2026-12-02 (pdfmd 3.34.200-206; D186, D188, D189): `kit-format: 2` with `kind`, `requires`, `provides`,
`install` and `tier`; the data-only engine card and its shell-free adapter; card names in `-e`/`pdf-engine:`; the
bundled wordcraft-cli pilot after soffice; and a test that loads every shipped `.kit` (tests/test_kit_cards.py; it
compiles no document). Engine-card authoring is documented in the reference. Format-2 `resources:` is built (D193; see
kits.md). Of the manifest mappings, `--kits` prints `requires`, `provides` and `install`, and only `install.hint`
changes a build's message.

### Code-running kit kinds
Not built. `kind: code`, `filter`, `theme` and `gui` are refused.
- A kind that runs code is flagged and uses the one trust mechanism of D173, the same as Lua filters and `--trust DIR`
  (security.md section 2). Never a second mechanism.
- How pdfmd finds a kit's Python is not chosen. The leaning: the `.kit` file is the map of the kit and lists its files
  (required files, code), so a folder of files rather than Python entry points.
- Other shapes weighed: separate PyPI packages found when installed; extras of the same wheel (little maintenance
  gain); a Lua-filter kit (fits wikilinks, not block ids or callout folds).
- The reason to move a feature out is its maintenance, tests and documentation, not start-up weight: packages already
  load only when used.
- Which features are candidates: kits.md section 5.

### Kit tiers
Not built beyond the field: `tier:` is a string that `--kits` prints. No setting switches a bundled kit off, there is
no community index and no search for a lost kit.
- The tiers and what separates them: kits.md section 5. A bundled kit is on by default and can be switched off.
- A search for lost kits starts only when the user asks, is labelled slow and not recommended, can be cancelled and
  uses the system index (`mdfind`). A walk of the whole disk was refused: slow, macOS asks permission folder by
  folder, and it reads private places.

### Data-only themes
Not built. The shape is in kits.md section 5: themes are data (colour and spacing tokens, one schema).
- Wanted around it: a theme picker (light, dark, explore) with themes from the maintainers and the community; a
  "create your own" route with a ready prompt for AI agents that points at the documentation; and, for people who use
  no AI, a way to build a theme by hand (dragging, colouring).
- The web page already takes its colours from CSS variables (gui/web/css/app.css).
- Colophon's themes belong here too: the text's colours are theme files in CotEditor's format (gui/web/themes/), which the Mac window
  and the page both read, and the windows use the system's colours. So a theme kit can carry one without any code.
- A kit that changes the layout is code, not a theme, and needs the code-kind trust.

### Picture themes
Not built. A wish for Colophon 0.6, if it is taken up: after the important work and the repairs.
- A theme may carry pictures as well as colours. The first one would be made of pictures from image models (working name
  `tiny-diffusion`) and live in the public `pdfmd-kits` repository, under `themes/`. No picture is chosen yet; a set may be
  made for it. The repository has room for it (kits.md, "Room for themes in the kits repository").
- A theme file in CotEditor's format holds colours only, so pictures need a place of their own in the theme kit and a
  setting in Colophon.
- A proposal, not decided: pictures in the empty window and around the PDF; behind the text only as an option that is off,
  since text on a picture is hard to read. Each picture says which model made it and from which words.

### Contribution guide
Not built: there is no `CONTRIBUTING.md`. What it should say is in kits.md section 5; its open points are in kits.md
section 7.

### Chemistry kit
Not built.
- One kit holds every SMILES engine: RDKit, chemfig through mol2chemfig, and Indigo. `mhchem` is not part of this.
- What moves is lib/pdfmd_smiles with lib/pdfmd_lua/smiles.lua and the `pdfmd-options.smiles` settings. lib/pdfmd_chem
  and lib/pdfmd_mhchem are not part of this kit; whether they ever move is open (section 8).
- RDKit is Python, so the kit needs a code kind (above).
- The engines not built yet are designed in routes.md, "SMILES: chemfig and Indigo engines, names, inline SMILES".
- A bundled kit keeps today's behaviour. Taking it out of the wheel is a removal and follows install.md section 7.

### HTML printers and legacy engines as engine cards
Not built. The only bundled card is wordcraft-cli.
- To move: weasyprint, wkhtmltopdf, pagedjs-cli, prince, context, groff and pdfroff. The core keeps Pandoc driving,
  detection, chain order, pins, error classification, the build record, `--doctor`, and TeX and Typst with their glue.
- What the card route cannot do yet (read in the code at 3.35.90):
  - The PDF route hands a card DOCX only (`takes: docx`). These engines take HTML or a Pandoc writer's own output.
  - Their names are reserved engine words, so a card with such a name is never registered.
  - Only the bundled wordcraft-cli card gets an automatic place; the test is hard-coded (`automatic_pdf_card()` in
    lib/pdfmd_kits/engine.py). A moved engine must keep its place.
  - The family words (`html`, `tex` and the others) come from a fixed table (`ENGINE_GROUPS`); `context` is in `tex`.
    A moved engine must stay in its family.

### LibreOffice and Calibre bridges as engine cards
Not built.
- Only the engine bridge moves. The shared helper stays in the core (a crash counts as absent, the profile folder,
  timeouts, options; about 780 lines on 2026-12-01) and moves only when the container is proven. The card format has
  no key that names a helper yet.
- The Office route (lib/pdfmd_office: reading, tables, images, checks; about 3,400 lines) is not touched until it has
  been studied as its own piece of work. Its split is decided after that study.
- The reserved names and the automatic place (above) apply here too.

### Quarto kit
Not built. Today the core hands a whole `.qmd` to the Quarto CLI. A Quarto code kit comes after `--security` exists
(`--trust` already does). What it runs: routes.md section 6. Trust: security.md section 2.

### GUI kits
Not built. A direction, to be confirmed when the graphical programme is designed (colophon.md).
- The JSON core (lib/pdfmd_serve, about 0.06 MB) stays in the core: agents and every GUI use it.
- The web studio (gui/web, what `--serve` shows; about 0.9 MB, 0.55 MB of it the bundled editor) becomes
  the default GUI kit on every platform.
- The native Mac editor and the native PDF viewer are opt-in kits, fetched as signed, checksummed downloads, not
  through pip.
- Agents and servers get no GUI (the `Agent` preset).

### Install presets and the first-run offer
Not built. The five names are what people will type, so keep them; their contents may change.
- `Everything`: preselected; all kits, the GUI and the native renderer included. `Light`: Pandoc and Typst. `Agent`:
  no GUI, fonts or native renderer. `Notes`: Pandoc, an HTML printer and the Obsidian flavour (good output without
  TeX). `Custom`: the user ticks kits.
- First a terminal step over `pdfmd --install`, later a window (the studio's first-run page or the installer's
  screen). `Everything` stays one click or one command; removal stays one command per piece.
- Trap: `--preset NAME` and the `preset` option already choose a global metadata file, so that spelling is taken.
- Installed sizes on one Mac (2026-12-01), for the choice of presets: LibreOffice 800 MB, Calibre 1.1 GB, Pandoc 276
  MB, Typst 43 MB, a full TeX distribution 9.7 GB, wordcraft-cli 223 MB (apparently embedded fonts, not confirmed).
- The first-run offer: "no Pandoc: install it now? about 35 MB" (a download size). Today pdfmd offers it only after a
  native build lost something, in an interactive terminal (`offer_native_upgrade`).

### Kit index and first-use prompt for engine cards
Not built. The prompt and the trusted cases are in kits.md, "First-use prompt for fetched kits".
- One index in the official kits repository holds each kit's size and SHA-256 and is read at install time. A kit never
  vouches for its own checksum, so its `install.sha256` proves nothing. `--doctor` and the setup window can show sizes
  before a download. A kit outside the index gets the prompt, or the user pins it.
- The prompt covers engine cards as well as Lua files. Until it exists, the install note is the only warning: a card can
  name any program on PATH, a shell included, and a document may then name the card. Since 3.35.91 the note prints the
  whole command, and the version command, which `--doctor` runs for every installed card without its being named.
- `--install` fetches no card's program today (section 8). For wordcraft-cli that would be its release archive, with
  its checksum and signature checked.

### Installer for people without a terminal
Not built; a design of its own. A signed installer per platform (a Mac disk image, a Windows installer) that carries
Python and pdfmd and opens the setup screen. It needs signing, notarisation and packaging for each platform. It is not
"pdfmd's own installer" of install.md, which installs and upgrades from a terminal.
- Exists for Windows (`gui/win/installer`, not published): one file with Colophon, its .NET, Python, pdfmd, Pandoc and Typst, the last two as tick boxes; about 470 MB installed.
- Proposed (2026-12-26, a direction, not settled): one lean installer instead of editions. It carries Colophon and pdfmd, which work offline at once with the built-in renderer; it looks for
  Pandoc, Typst and TeX on the PC and says what it found; the rest is ticked with its size and fetched. The fetching is `pdfmd --install`, which has the addresses and checksums, so that
  the same list serves Colophon's later "add a program" page. For a big one (a full TeX) it shows the free space of each drive and offers the roomier one; pdfmd does not look at free space today.

### Native renderer as an opt-in kit
Not built. Decided: it leaves the wheel at the 4.0 checkpoint, together with the other irreversible changes, and not
before.
- What moves: lib/pdfmd_native (about 0.1 MB) and the generated lib/pdfmd_inkmd (about 1.75 MB), about 1.85 of 7.2 MB
  tracked in `lib/` (2026-12-01).
- A clean machine without Pandoc or TeX must get an offer to install Pandoc (about 35 MB) or a loud message, never
  nothing. Suggested for the 4.0 gate, not decided: the first-run offer exists and the install was tried on a clean
  machine.
- The distribution side is install.md, "Lean install".

### wordcraft-cli: direct Markdown without Pandoc
Not built.
- As with Calibre: used only when Pandoc is missing, as a poor fallback, and it says so loudly (a warning with a
  diagnostic id). The normal route stays Pandoc's DOCX to wordcraft-cli.
- Measured with 0.19.1: it reads plain Markdown only. YAML front matter is printed as text, `[^1]` and `$E = mc^2$`
  stay literal (attributes are not read either), the picture is dropped and a raw `openxml` block is printed.
- Calibre's route without Pandoc is in lib/pdfmd_engines/native.py (`NATIVE_ENGINES`, `native_request()`).
- Not agreed: its place among the other renderers that need no Pandoc.

### wordcraft-cli and other formats as conversion engines
Not built; to be considered. Its other conversions (docx, odt, rtf, html, md, tex, txt, png) may serve other outputs.
- Converter lists exist (below), so it could be offered for other outputs as a card. A card gets only a file that
  pdfmd wrote; it cannot read the user's own file.
- Measured with 0.19.1 against LibreOffice, on one machine: 223 MB against 800 MB; 0.3 s against 5.5 s for one
  document of 46 to 48 pages; same text, a narrower table and a sans default font. A broken DOCX gives exit 1, a
  message and no file, where LibreOffice exits 0.
- Not tried: `--strict` exit 3, headers and footers, tables across pages, tracked changes, fields, contents, CJK and
  right-to-left text, large pictures, ODT, HTML and TeX input. It is alpha.

### A build test for each kit
Not built. tests/test_kit_cards.py only loads the manifests. Wanted: a test that builds a small document with each
kit, the kits repository's included. Not urgent.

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
- A newly available card is opt-in by name (the built behaviour; see section 8, question 6). It is shown at the end
  for each output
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

## 8. Decisions pending
1. Do Chrome and the other browsers that print the direct HTML route go into a kit with the HTML printers? The code
   has four of them (`chrome`, `chromium`, `edge`, `brave`) as late steps of the automatic chain.
2. Does `mhchem` ever move to a kit? Not decided.
3. A kit's Python: files listed by the `.kit` (the leaning) or installed packages found by entry points? Decide when
   the chemistry kit or Quarto needs it.
4. Should `--install` fetch an engine card's program?
5. How is an install preset spelled, `--preset` being taken?
6. A new engine card: the last answer was to append it at the end of the list automatically and say so once, naming
   how to reorder or remove it. Built (3.34.379): it is listed there and announced once, but runs only when named.
   Which stands?
7. Do readers (a card that reads the user's own file) get a role and a list of their own?

## 9. Entries behind this file
D151, D161, D162, D164 #4, D170-D184, D186 (the first build), D188-D189 (the engine list: no `engine-order`), D193 and
D196 (`resources:`), D206 #25 (GUI direction), D207-D208 (converter lists, new cards), N165-N167, 3du, 3et.

<!-- proposed: engine-order converter-docx -->
