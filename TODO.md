# TODO

What is planned and not done. History lives in `CHANGELOG.md`; this file is only the
open work. Rules: one line per item, finished items are deleted in the commit that
finishes them (the changelog keeps the record), nothing here is a promise.

The brackets at the end of a line, `[routes.md: Mixed-format parts]`, name a file in
`docs/design/` and its headings: the design, the measured facts and what is still open.
Read them before starting. `grep 'routes.md' TODO.md` lists everything open in one theme.

Items marked **decide** wait for an answer before any code, items marked **later** are not
wanted yet, and the last section holds ideas that nobody has agreed to.

## First, in this order (the queue paused on 2026-11-12)

- [ ] Colophon's redesign, one design for the page and the native windows, in ten steps; it comes before the items below [colophon.md: The redesign]
- [ ] 5b. Build Colophon's Source pane for excerpts, with hover cards, jumps, completion and the Excerpts sidebar [citations.md: Colophon's Source pane for excerpts; Jump from the built PDF back to a marker] [colophon.md: Colophon's Source pane for excerpts]
- [ ] 5c. Before Colophon, finish Obsidian inter-note link cases, properties and community-plugin support, and decide when to build the Obsidian plugin [flavour.md: Inter-note link cases; Obsidian property semantics; Community plugins] [install.md: Obsidian plugin]
- [ ] 6. Check Cmd-Q with an unsaved tab by hand and verify the first main-branch gui.yml run, then finish the ordered Colophon review and GUI decisions [colophon.md: Checks by hand; 8. Decisions pending]
- [ ] Colophon on Windows (`gui/win/`): try it by hand on screen, and run `gui-win.yml` once on GitHub when it is on `main` [colophon.md: Windows shell: what is left]
- [ ] Decide whether `lib/pdfmd_serve` and the page `lib/pdfmd_web` are core or belong with the shells (`gui/core`), at the pre-v4 split; until then both stay in `lib/` and ship in the wheel [colophon.md: 8. Decisions pending]
- [ ] Colophon: every key binding of the page, the Mac menus and the Windows shell as a row of the settings table, matched by key position so a Russian or Greek layout works; long work, postponed by the author on 2026-12-17 [colophon.md: Shortcuts as settings]

## Decide first

- [ ] **decide** the list: text shorthands such as `+/-` -> ±, beside the `--`/`---` dashes; opt-in, never inside code or maths [flavour.md: Text shorthands]
- [ ] **later** PlantUML as a diagram language next to mermaid, d2 and dot: not now (author, 2026-11-02: no second Java for it); pick up if asked [routes.md: PlantUML]

## Features, agreed

- [ ] Images and display math in `--view` through the kitty graphics protocol, after the queue: first a spike of Unicode placeholders in Ghostty (they survive the pager), else no pager when images are drawn [routes.md: Images and display maths in `--view`]
- [ ] `\md{...}`: nulabreport's macros taking `\md{}`; native tier; text-level pre-passes inside the macro (ASCII tables and cell tags do not act there; includes and embed blocks unchecked) [tables.md: Markdown inside raw LaTeX: what is left]
- [ ] Mixed-format parts: docx, tex, odt, html parts inside a `parts: auto` build [routes.md: Mixed-format parts]
- [ ] CSS: MathJax for the non-STIX fonts (tall brackets) [routes.md: MathJax with other math fonts]
- [ ] Calculator: `.qmd` spellings and the `all` mode, native tier, constants file included from the body, check mode, significant-figure tracking [calc.md: `.qmd` spellings and the `all` mode; Calculator without Pandoc; Constants file included from the body; Check mode for a typed number; Significant-figure tracking]
- [ ] Calculator typeset styling: styling one occurrence of a piece in a line (the in-name `V_[x]s`); Greek upright/italic stays a technical limit (texmath, pdflatex), only warned since 3.35.56 [calc.md: Styling one occurrence of a name piece; Upright or italic Greek names]
- [ ] `table-keep` limits: grid tables, an opt-in orphan control, and a height-based rule (postponed) [tables.md: Keeping grid tables whole; Orphan and widow control for tables; Keeping a table whole by its height]
- [ ] Quarto islands and streams, the trust model, `pdfmd --install quarto`, then the tiers [routes.md: Quarto islands and streams] [container.md: Quarto kit]
- [ ] Agent-friendly pdfmd, low priority — add per-code --strict, a compact result format, and a tool schema or MCP front-end last [agents.md: Per-code strictness; Compact result lines; Tool schema and MCP front-end]
- [ ] Give the HTTP server and the studio a build handler that returns the result record (`--api POST /api/build` has one) [agents.md: JSON API parity for Colophon]
- [ ] Give the warnings pdfmd relays from its tools an id, then forbid id: null in the result record [agents.md: An identifier for every diagnostic]
- [ ] Classify the user guide's Pandoc gaps and closed won't-fix requests as done, worth doing or refused [routes.md: Pandoc user-guide gap audit]
- [ ] A route for newer Eisvogel versions (`--install eisvogel` copies the bundled one) [kits.md: Newer Eisvogel versions]
- [ ] Term-paper gaps: decide the backend and dictionary for opt-in en-GB/en-US spelling [flavour.md: Spelling check]
- [ ] Fix: bare `pdfmd` and `-r` take a Markdown file that pdfmd wrote itself as a source; use the record of written outputs there too, as batch runs do [routes.md: Written outputs outside batch runs]
- [ ] Add target PDF version selection; the header after shrinking is right with qpdf, not tried with pikepdf and mutool [routes.md: A target PDF version]
- [ ] Fix: a PDF piped into `pdfmd -` stops with a raw codec error instead of a message [routes.md: Standard input and URLs through batchocr]
- [ ] Fix: `-e native` warns that `pdfmd-options` was not used although a key in it was applied [routes.md: The built-in renderer and `pdfmd-options`]
- [ ] Fix: a file in `parts/` that is not `.md` is left out of the build without a message [routes.md: Mixed-format parts]
- [ ] Opt-in local assistant after the documentation programme and a stable API: fine-tuned model, public weights and training data; or a local-model tool as a kit for Colophon [agents.md: Local assistant]
- [ ] `![[file]]` for every kind of file (parsed, verbatim or raw), beside a div form and Quarto's include; the design is settled with the author before code [flavour.md: Links and embeds of other files]
- [ ] Several YAML blocks in one document: a later one applies to the text after it; which keys are local is settled with the author before code [flavour.md: Several YAML blocks in one document]
- [ ] Calculator: data tables with computed cells; the design comes before code [calc.md: Data tables with computed cells]
- [ ] Open a Word file as a project: `pdfmd --import x.docx` [colophon.md: Opening a Word file as a project]
- [ ] Parts: pass chosen front-matter keys on as styled blocks, and order parts by a key such as a date [docs-and-4.0.md: Part metadata and part order]
- [ ] `--check --json`: the same versioned record as a build [agents.md: `--check --json`]
- [ ] `--install ocr:LANG --dry-run` lists the files and their sizes [install.md: Per-file dry run for OCR languages]
- [ ] `--doctor` names `pdfmd --install` in its advice for the PDF tools [install.md: PDF tool advice in `--doctor`]

## Tables

- [ ] Measured column widths beyond LaTeX and Typst (`column-estimate: measure`, 3.33.332-333): Word/ODT through LibreOffice, then measure as the default (4.0, after validation) and a decision on the raw-TeX count (`column-count-raw-tex`) [tables.md: Measured widths for Word and ODT; Measured widths as the default; 8b. Decisions pending]

## Kits

- [ ] Kits, later: the parts of the format that are missing, and what checks and prompts for them [kits.md: Named settings; Kit options; A kit that carries a Pandoc template; First-use prompt for fetched kits; Checking `requires:`; Typst, HTML and Word parts; `--kit new`, `check` and `pack`]
- [ ] Finish the kit extension model with code-running kinds, their trust and discovery rules, and the remaining core-to-kit decisions before 4.0 [container.md: Code-running kit kinds] [kits.md: 7. Decisions pending]
- [ ] Implement kit tier policies and data-only themes, and settle the CONTRIBUTING policy [container.md: Kit tiers; Data-only themes; Contribution guide]
- [ ] Fetch kit dependencies [kits.md: Fetching a kit's dependencies]
- [ ] Kit container: move chemistry and the engine bridges into kits, add the Quarto and GUI kits, then the kit index, presets, the first-run offer and the installer design [container.md: Chemistry kit; HTML printers and legacy engines as engine cards; LibreOffice and Calibre bridges as engine cards; Quarto kit; GUI kits; Install presets and the first-run offer; Installer for people without a terminal; Kit index and first-use prompt for engine cards] [install.md: Install presets]
- [ ] Move the native renderer to an opt-in kit at the 4.0 checkpoint [container.md: Native renderer as an opt-in kit]
- [ ] wordcraft-cli: direct-Markdown fallback with a warning when Pandoc is missing; consider other formats as conversion engines [container.md: wordcraft-cli: direct Markdown without Pandoc; wordcraft-cli and other formats as conversion engines]
- [ ] A guide for kit authors, with recipes [kits.md: Kit guide and recipes]
- [ ] **later** A test that builds a small document with each kit [container.md: A build test for each kit]

## Pictures and crop

- [ ] Layouts `long` (pages stacked into one tall page, any engine; a seamless tall page via Typst `height: auto`, LaTeX to 16383 pt) and `grid` (fewest columns*width + rows*height), with gap and background, with and without `--crop` [routes.md: Layouts `long` and `grid`]
- [ ] Try `--install qpdf|mutool|poppler|ghostscript` on Windows (winget, the Ghostscript installer); built in 3.35.50, never run there [install.md: PDF tools]
- [ ] The equation popup (Colophon `Pop/`, once eqpop) calls `pdfmd --crop` when it can; its own AppKit crop stays as the fallback [colophon.md: Equation popup]

## Chemical structures

- [ ] Add SMILES `name=` labels, chemfig via mol2chemfig with an opt-in `cache: {smiles}`, then inline `smiles` and `engine=indigo` [routes.md: SMILES: chemfig and Indigo engines, names, inline SMILES]

## Distribution

- [ ] Obsidian plugin (plain JS, `manifest.json` at the root, `pdfmd --install obsidian`); VS Code extension published from publish.yml if a token exists, its `license` field corrected first [install.md: Obsidian plugin; VS Code publishing]
- [ ] pdfmd's own installer, so that `--upgrade` can upgrade the copies it made; agreed only as a direction [install.md: pdfmd's own installer]
- [ ] Fix: `PDFMD_TEX_BIN` is ignored while another TeX is on PATH, without a word; and two small slips in an `--install` note and a `--doctor` hint [install.md: Small faults in the installer and `--doctor`]

## Speed and tests

- [ ] Runtime: measure font probes and source scans, and whether caching tool probes across runs pays off; no Rust/Go rewrite [routes.md: Run time: probes and source scans]
- [ ] After the whole queue: pytest + pytest-xdist as an optional development extra (CI stays on unittest); `scripts/test_parallel.py` stays the runner unless it keeps failing in the waves [docs-and-4.0.md: pytest as an optional extra]

## Flavour and syntax

- [ ] Implement Obsidian YAML property semantics for `aliases`, `tags` and `cssclasses` [flavour.md: Obsidian property semantics]
- [ ] Extend `flavour` one syntax at a time with MyST, MkDocs/pymdown abbreviations and keys, CriticMarkup, Logseq/Roam, Quarto extras, MultiMarkdown and Djot, each opt-in with a collision rule and probe corpus [flavour.md: Other dialects, one preset at a time]
- [ ] Fix: text between two `---` rules at the top of a file without front matter is read as settings by several lookups; one helper for all [flavour.md: One front-matter rule for every setting lookup]
- [ ] Fix: a wikilink whose note name is shared, or whose heading does not exist, turns into plain text without a warning; `[[paper.pdf]]` is reported as a missing note [flavour.md: Inter-note link cases]
- [ ] Fix: line blocks (`| line`) and a fenced `{=latex}` block do not select Pandoc's reader, and raw LaTeX inside indented code does [flavour.md: Gaps in the reader detector] [routes.md: A raw LaTeX fence alone does not pick Pandoc's reader]
- [ ] Fix: a missing local image or unconvertible maths still gives `status: ok` in the result record [agents.md: Degradations that are not reported yet]
- [ ] Fix: `widths="keep"` on a `.csv` block is ignored without a warning [tables.md: 4. Stage 3: the width filter]
- [ ] Double and dashed underline spans, then the shorthand (`++x++`, `!!x!!`, `??x??`) as opt-in `markup` kinds; CriticMarkup and abbreviations later [flavour.md: Double and dashed underline spans; Shorthand for spans]
- [ ] Community plugins: a vault report from `.obsidian/community-plugins.json`, adapters for plain-text plugin formats, rendering through Obsidian for the rest (never headless: the CLI needs the running app); unknown stays as code with one note; the other tiers settled when built [flavour.md: Community plugins]
- [ ] Opt-in `&command&` and `&& wrapped &&` syntax with kit commands and R-style masking; collision rule and probe corpus; what a command does is still open [flavour.md: `&command&` and `&& wrapped &&`]
- [ ] **decide** The `! ` attention bullet in the pdfmd flavour: build it as an opt-in, or keep it as an idea [flavour.md: The attention bullet]
- [ ] Wikilinks as links in the `pdfmd` flavour, once they have a collision rule and pass the corpus [flavour.md: Wikilinks as links in the `pdfmd` flavour]

## Other tools' command lines

Answer the keys of the other `pdfmd`, `mdpdf` and `md2pdf` tools under their own command names, check their behaviour, take
what pdfmd lacks. Plain `pdfmd` keeps its own meanings (`-p` is slides, `-s`, `-h`...); a PDF read as Markdown is
batchocr's, so what is listed for it lands in batchocr. Never delegate to a copy of another tool. The quick ones first; the rest
is low priority.

- [ ] Define and enforce `--security basic|default|strict` by renderer, including raw TeX and front-matter `pdfmd-options`, with first-use prompts; then a page, a `--doctor` hint and a `--check` pass for documents somebody else wrote [security.md: Levels and what each one blocks; Run-code levels, first-use prompt and placeholders; Untrusted-input page, `--doctor` hint and `--check` pass]
- [ ] Check and add front-matter Jinja context for `.md.j2` and Go `mdpdf` theme files and `--dump-theme` [routes.md: Other tools' command lines: what is left]

## Before 4.0

- [ ] Coloured links on by default in LaTeX and Typst, with the other default flips; the `colorlinks` setup row is the opt-in until then [docs-and-4.0.md: Coloured links by default; Defaults to review at 4.0]
- [ ] The project site from `docs/site/`, published from `main` by Actions in two stages (pages, menu and sitemap, then search), with checked examples, a layered README, the agent pages and a test for names that collide [docs-and-4.0.md: Publishing the project site; Examples that are built and checked; Layered README; Surfaces for agents; Names that can be confused]
- [ ] Write the pages of `docs/site/`; their order is in `docs/site/QUEUE.md` [docs-and-4.0.md: Writing the knowledge base in `docs/site/`]
- [ ] **decide** The site checker, before any old document moves onto the site: it waits for the author's go [docs-and-4.0.md: The site checker, and moving the old documents onto the site]
- [ ] A troubleshooting section in the recipes [docs-and-4.0.md: Troubleshooting in the recipes]
- [ ] A small `pdfmd --doc` and an optional documentation pack (`pdfmd --install docs:NAME`); `CHANGELOG.md` becomes a devlog outside the wheel and a lean user-facing changelog replaces it around 4.0 [docs-and-4.0.md: A small `--doc` and a documentation pack; Changelog split: devlog and user changelog]
- [ ] Complete event-log transcripts and layered summaries for standalone PDF export, split and check [agents.md: Transcripts for check, split and PDF export]
- [ ] Lean install: extras that survive their absence with one message and a CI leg for the core only; a separate core distribution (`pdfmd-cli` staying the full default) only if that leg shows a real saving [install.md: Lean install]
- [ ] With the lean-install review, check every install catalogue size and document which kinds `--check-dependencies` reports [install.md: Install sizes and dependency report]
- [ ] The pre-4.0 pass (code review, edge cases, documentation) reads pdfmd as an agent would, not only as a human: exit codes, output size, non-TTY, name guessing, untrusted documents; then tested with the author's local models on real tasks [docs-and-4.0.md: The pre-4.0 pass as an agent] [agents.md: The pre-4.0 pass and the model test]
- [ ] 4.0 [docs-and-4.0.md: The 4.0 gate and release; Tests before 4.0]
- [ ] Prepare release candidates (`4.0.0rc1`): Homebrew, Scoop and the container `latest` skip them, and the newer-version notice and the version tests can read them [docs-and-4.0.md: Release candidates before 4.0.0]
- [ ] Publish the v4.0.0 GitHub Release by hand, then add the Zenodo concept-DOI badge and update `CITATION.cff` [install.md: Zenodo DOI at 4.0]

## Colophon, agreed on 2026-11-16, in this order

- [ ] Fix: a file opened in the studio gets a wrong path when the project folder's path occurs twice in it [colophon.md: Known faults]
- [ ] Fix: the Mac editor types a bare LF into a CRLF file, and Control-K does nothing at the end of a CRLF line [colophon.md: Known faults]
- [ ] Fix: the server's save-conflict check compares only file times, so two quick writes can look the same; compare the content [colophon.md: Known faults]
- [ ] Fix: `pdfmd --serve` lists a project by walking the whole folder with no limit, and reads files of any size [colophon.md: Known faults]
- [ ] The studio page never saves by itself, so a crash loses unsaved text [colophon.md: Known faults]
- [ ] The smaller faults of the Mac editor and the server (YAML not at line 1, observers, file reads on the main thread, tool version) [colophon.md: Known faults]
- [ ] Check whether typing two spaces inserts ". " in a real editor window [colophon.md: Checks by hand]
- [ ] Match CotEditor’s typing: spike TextKit 2 layout first, then add 1.3 line height, hanging wraps, tab width and spaces, Return indent, Shift Left/Right, Go to Line and font-size keys, then selection, word and grapheme counts [colophon.md: Typing like CotEditor]
- [ ] Find and Replace with regular expressions (Find All, Replace All) [colophon.md: Find and Replace]
- [ ] Add searchable Help, tailor the View menu to each window kind and fill the remaining Mac command gaps [colophon.md: Menus and Help]
- [ ] PDF viewer: add Back and Forward after links, menu commands for page layouts and Print [colophon.md: PDF viewer: links, layouts and Print]
- [ ] Web studio polish: no second menu row in the Mac window, the toolbar’s wrap and one icon set [colophon.md: Web studio polish]
- [ ] Window checks: the preview pane’s width on a small screen, Save As forcing an extension, a second window exactly over the first and the scroll place after a reload [colophon.md: Checks by hand]
- [ ] Colophon beside CotEditor on a real screen: the same file in both windows at one size, a picture of each state (and the PDF window beside Skim); with it the checks that need a window (the studio's line-number gutter, the Settings tabs, the status bar in dark mode) [colophon.md: Checks by hand]
- [ ] PDF viewer: Skim's background (the system under-page colour, resolved once per appearance), a colour setting; the sidebar collapses when dragged past its minimum; Horizontal Continuous [colophon.md: PDF viewer: background, sidebar and horizontal scrolling]
- [ ] Paste pictures and files, as an attachment by default [colophon.md: Pasting pictures and files]

## Investigate first, no commitment

- [ ] Engine speed: XeLaTeX built a document ~4.7x faster than LuaLaTeX in an outside review; measure warm (font cache), then decide whether pdfmd prefers a faster engine that built a comparable document before [routes.md: Engine speed]
- [ ] Extend Colophon’s local project Studio with live CLI-backed workflows and additional thin native shells when approved [colophon.md: Studio connected to the core; Studio window of panels]
- [ ] Decide whether Colophon should offer an optional Chromium window with `--install chromium` and a `--setup` toggle [colophon.md: Optional Chromium window]
- [ ] Connect Studio to builds with job events, checks, formats, server settings schema and values, history and search. Keep Tauri postponed [colophon.md: Studio connected to the core; One settings schema and values file]
- [ ] Colophon: a Format popup in the Save As panel, so the export is noticed (an Export panel stays proposed) [colophon.md: Format popup in Save As]
- [ ] Connect Colophon History to read-only git log and diffs and to `.hst` and build records first. Then add restore, opt-in `git init` including in new folders, and a separate PDF archive that keeps the newest N PDFs loose [colophon.md: History panel]
- [ ] Colophon: the live view reads CommonMark, a build reads Pandoc's Markdown, so citations, `: caption` lines and `\cref` show as typed; route (a) a line-preserving text pre-pass (caption to bold, citeproc text per cluster), route (b) a second reader aligned by block; postponed [colophon.md: Live view and render modes]
- [ ] Colophon and pdfmd: language runners (R, Python): a settings table extension to command and mode (one-shot `Rscript`/`python3`, or a file sent to a live session), after the terminal window; plugins only if the table is not enough [colophon.md: Language runners]
- [ ] Add dedicated calculator and kit syntaxes to Colophon’s shared JSON syntax table [colophon.md: Syntax table and syntax chooser]
- [ ] Add `.hst` entry and kit previews in Colophon, and decide whether YAML needs a diagram preview [colophon.md: Previews of `.hst` and kit files]
- [ ] Colophon: an inspector sidebar (document, outline, warnings), a syntax popup, a split editor with an outline popup in each pane [colophon.md: Inspector, syntax popup and split editor]
- [ ] Colophon: the PDF viewer's own annotations (PDFKit); better than Skim's, which the author finds poor [colophon.md: PDF annotations]
- [ ] Source jump: a click in the render opens the source line (SyncTeX, Typst's `typst-ide` jump, our own block map for other engines); later [colophon.md: Source jump]
- [ ] Colophon: check that a login launch opens no untitled window (only a real login shows it); a non-activating equation popup (showing it may lift every editor window) [colophon.md: Equation popup; Checks by hand]
- [ ] A `.calc` file kind: `::: {.calc file=NAME.calc}` imports it as it is and it works with the document like any calc block; a syntax map in Colophon, carried by `--merge` and `--check` [calc.md: The `.calc` file kind]
- [ ] Add reader-aware Colophon previews for Pandoc text formats such as rst, Org and Textile, selected by extension, `--from` or a YAML key [colophon.md: Previews for other text formats]
- [ ] Audit opt-in dialect constructs across Pandoc writers, the native tier and `--check` before deciding which enter the `pdfmd` preset, including `rst-constructs` [flavour.md: Dialect audit before a construct joins the `pdfmd` preset]
- [ ] Colophon: a syntax chooser button like CotEditor's, reading CotEditor's syntax files and the JSON table [colophon.md: Syntax table and syntax chooser]
- [ ] Colophon: two full-screen plain-text windows side by side; check what happens when the left one minimises (CotEditor has a bug there) [colophon.md: Checks by hand]
- [ ] Check whether Colophon’s plain-text status bar stays white in dark mode or after switching appearance, and fix it if reproduced [colophon.md: Checks by hand]
- [ ] Investigate dedicated reveal.js and Quarto slide routes and what presentation support to add to the existing `.pptx` writer [routes.md: Slides beyond Beamer]
- [ ] Word output of raw LaTeX `multicols`: no columns today, and a table inside an unfenced environment is lost with a warning; decide what it should do [routes.md: Columns written as raw LaTeX in Word output]
- [ ] Decide where PDF-to-DOCX source reconstruction belongs, and review `html2qmd` integration after the Quarto pipeline exists [routes.md: PDF-to-Word reconstruction and `html2qmd`]
- [ ] Inventory Colophon commands and endpoints, then close the backward-compatible JSON API parity gaps and add documentation and option search [agents.md: JSON API parity for Colophon]
- [ ] Colophon: opt-in in-app Claude panel using the user's credentials; consider an MCP route [agents.md: In-app Claude panel]
- [ ] Test the Colophon web studio on WebKit, Chromium and Gecko [colophon.md: Web studio on three engines]
- [ ] Investigate per-file-type Finder icons and settle CotEditor `.cotsyntax` compatibility [colophon.md: File icons and CotEditor compatibility]
- [ ] Colophon: a Convert view for installed Pandoc with pdfmd features [colophon.md: Convert view]
- [ ] MDZip interchange bundle and history/builds archive shape [colophon.md: MDZip bundle]
- [ ] Decide whether the three GUI plans share a server/UI codebase, and decide the Colophon name [colophon.md: 8. Decisions pending]

## Added 2026-12-05 (from the audit)

- [ ] Extend css-scope: all beyond the current @page and body CSS subset for non-HTML writers [routes.md: CSS for writers that do not read it: beyond the subset]
- [ ] Decide and build the `--verify` checks for PDF pages, extractable text and embedded fonts [agents.md: `--verify`]
- [ ] Extend excerpt import beyond PDF and Skim highlights to Zotero and BibDesk [citations.md: Excerpt import from Zotero, BibDesk and comment lines]
- [ ] Extend excerpt checks to flag citations without excerpt coverage and compare stored passages with their source PDF pages [citations.md: Excerpt coverage and record-against-PDF checks]
- [ ] Rewrite the README opening as a short readable pitch drawn from the design files, with kits, the calculator, the routes and the PDF round trip first [docs-and-4.0.md: Layered README]
- [ ] At the v4 transition, review which opt-in toggles become defaults, so the v3 line stays unchanged [docs-and-4.0.md: Defaults to review at 4.0]
- [ ] v4 candidates, nothing removed before v4: stay in core the read-cap provenance and path policy; move out the Obsidian transforms (a dialect kit) and the Office bridge (an engine kit) once their fallbacks can travel; later fix runs add their lines here [docs-and-4.0.md: Candidates to remove or move out at 4.0]

## Added 2026-12-08 (postponed when 3.34 was closed)

- [ ] Stack a pipe table that is too wide for its output (txt, ascii, terminal; maybe narrow HTML or PDF) as `Column: value` cards; opt-in, old output unchanged; design in `docs/design/tables.md` first [tables.md: Stacked cards for a table too wide for its output]
- [ ] Design the directory-relative atomic write and recovery model once for restore, unpack, kits, picture output reservations and prune ordering [security.md: One write and recovery model]
- [ ] Installed cards: allow a directory link only when separately registered; compatibility decision first [security.md: Links to installed card folders]
- [ ] Installed cards: a restricted regex syntax or an isolated match with a deadline; compatibility decision first [security.md: Patterns in engine cards]
- [ ] An independent, measured ceiling for PDF decoding and scratch allocation, with a remedy; the restore output budget stays; postponed by the author [security.md: PDF decoding ceiling]
- [ ] Measure Office sizing ranges (font size, row height, shrink floor) per writer before any limit [tables.md: Office sizing ranges]
- [ ] Decide the reusable fallback and link rules for cache paths under a folder name with a percent sign in agent exports [security.md: Exports under a folder with TeX-special characters]
- [ ] Choose a policy for a transcluded note's picture links outside the vault (the boundary is documented) [flavour.md: A transcluded note's picture links outside the vault]
- [ ] Stream or bound the ranking input read if ranking and assembly detection keep parity [colophon.md: Bounded ranking input]
- [ ] Fancy-list heading IDs: an alias for the generated `fancy-authored-fancy` before any remap; decide duplicate authored IDs [flavour.md: Heading IDs inside fancy lists]
- [ ] Typst partial chains past a depth lose the leaf in Pandoc itself: a diagnostic once a reliable signal exists [kits.md: Deep chains of template partials]
- [ ] Kit dependency promotion: optionally require the folder-trust rule for styles promoted from outside the report folder [kits.md: Trust for styles promoted from outside the report folder]
- [ ] Probe the Colophon/Swift edge cases never tested: touching selection ranges in LF-only text, a failed preview-cache removal never retried, lone-CR editing, the handoff, discovery and callback paths [colophon.md: Untested edge cases in the Swift code]
- [ ] Stale bytecode after a same-second, same-size edit can make `pdfmd --version` report an old version: a launcher check or hash-based pycs; decide with the author [install.md: Stale bytecode after a quick edit]
- [ ] v4: look again at the defaults-attribution cap (the smallest cap plus a skip note, since 3.34.578) together with the incompatible changes [docs-and-4.0.md: Defaults to review at 4.0]

## Added 2026-12-13 (the Windows audit)

- [ ] Portable stand-ins for the 154 POSIX-only test mechanisms (shell stand-ins for pandoc, node, soffice and ebook-convert, shebangs, FIFOs): a Python script behind a `.cmd` or `.exe` shim, so the Windows runs execute them instead of skipping [install.md: Portable stand-ins for POSIX-only tests]

## Ideas and wishes: nothing here is agreed, ask the author before building

- [ ] Excerpts and page markers [citations.md: Collapsed numeric page markers; Later excerpt ideas]
- [ ] Calculator [calc.md: Pretty spacing in printed expressions; Calculations inside `$...$`; Prose parsing; A note for an expression line with no `{ans}`; Friendly header line for CSV templates; Constants and constant lines typeset as maths]
- [ ] Tables [tables.md: A true width estimator; A dash template line inside a `.csv` block; A tool that writes cell tags into the source]
- [ ] Flavours [flavour.md: Vault notes with front matter; rst constructs, stages 2 and later; A check code for source comments in HTML]
- [ ] Input, engines and routes [routes.md: Standard input and URLs through batchocr; Saved web pages and `--html-kind`; `tex-resources` in `--check`; Glyph fallback leftovers; Firefox as a browser engine]
- [ ] Kits [kits.md: The same bare name in several folders; Attaching a restored report a second time; New project from a kit]
- [ ] Install and CI [install.md: Updating the tools `--install` put in place; Gating the Windows and macOS LaTeX jobs]
- [ ] Agents [agents.md: Candidates on a refused name; Fonts and files in the build record; Help sized for a small context; Removing old build records]
- [ ] Security [security.md: Writer-equivalent lookup for defaults files]
- [ ] Colophon [colophon.md: Markdown keys, commenting and inserts; Quick Look extension; Command line verbs; Installing and distribution; Encodings and line endings; Robustness ideas, not decided]
- [ ] Checks of the documents and tests [docs-and-4.0.md: A check for the design files; Reusable regression tests]

## In other repositories

- [ ] inkmd: a quote right after a list is read as a paragraph; fix upstream, re-vendor [routes.md: A quote after a list in the built-in parser]
- [ ] kits: follow-ups for apa7, mla, moderncv and the class kits [kits.md: Follow-ups in the kits repository]
