# TODO

What is planned and not done. History lives in `CHANGELOG.md`; this file is only the
open work. Rules: one line per item, finished items are deleted in the commit that
finishes them (the changelog keeps the record), nothing here is a promise.

The brackets at the end of a line, `[routes.md: Mixed-format parts]`, name a file in
`docs/design/` and its headings: the design, the measured facts and what is still open.
Read them before starting. `grep 'routes.md' TODO.md` lists everything open in one theme.

Items marked **decide** wait for an answer before any code, items marked **later** are not
wanted yet, and the last section holds ideas that nobody has agreed to.

## First, from the queue of November

- [ ] Colophon: installed at a good checkpoint, the author uses it beside CotEditor and Skim; what they find comes first. Of the redesign, text notes are left [colophon.md: The redesign]
- [ ] 5b. Build Colophon's Source pane for excerpts, with hover cards, jumps, completion and the Excerpts sidebar [citations.md: Colophon's Source pane for excerpts; Jump from the built PDF back to a marker] [colophon.md: Colophon's Source pane for excerpts]
- [ ] 5c. Before Colophon, finish Obsidian inter-note link cases, properties and community-plugin support, and decide when to build the Obsidian plugin [flavour.md: Inter-note link cases; Obsidian property semantics; Community plugins] [install.md: Obsidian plugin]
- [ ] 6. Check Cmd-Q with an unsaved tab by hand, then the GUI decisions [colophon.md: Checks by hand; 8. Decisions pending]
- [ ] Colophon on Windows (`gui/win/`): the rest of the try on screen [colophon.md: Windows shell: what is left]
- [ ] Colophon: the Windows shell's own keys as rows beside the page's shortcuts; presets; a second look at the default keys once the author works in Colophon [colophon.md: Shortcuts as settings]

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
- [ ] Classify the user guide's Pandoc gaps and closed won't-fix requests as done, worth doing or refused [routes.md: Pandoc user-guide gap audit]
- [ ] A route for newer Eisvogel versions (`--install eisvogel` copies the bundled one) [kits.md: Newer Eisvogel versions]
- [ ] Term-paper gaps: decide the backend and dictionary for opt-in en-GB/en-US spelling [flavour.md: Spelling check]
- [ ] Add target PDF version selection; the header after shrinking is right with qpdf, not tried with pikepdf and mutool [routes.md: A target PDF version]
- [ ] Opt-in local assistant after the documentation programme and a stable API: fine-tuned model, public weights and training data; or a local-model tool as a kit for Colophon [agents.md: Local assistant]
- [ ] `![[file]]` for every kind of file (parsed, verbatim or raw), beside a div form and Quarto's include; the design is settled with the author before code [flavour.md: Links and embeds of other files]
- [ ] Several YAML blocks in one document: a later one applies to the text after it; which keys are local is settled with the author before code [flavour.md: Several YAML blocks in one document]
- [ ] Calculator: data tables with computed cells; the design comes before code [calc.md: Data tables with computed cells]
- [ ] Open a Word file as a project: floating shapes / text boxes in `pdfmd --import x.docx` (core CLI built in 3.36.186) [colophon.md: Opening a Word file as a project]
- [ ] Parts: pass chosen front-matter keys on as styled blocks, and order parts by a key such as a date [docs-and-4.0.md: Part metadata and part order]

## Tables

- [ ] Measured column widths beyond LaTeX and Typst (`column-estimate: measure`, 3.33.332-333): Word/ODT through LibreOffice, then measure as the default (4.0, after validation) and a decision on the raw-TeX count (`column-count-raw-tex`) [tables.md: Measured widths for Word and ODT; Measured widths as the default; 8b. Decisions pending]

## Kits

- [ ] Kits, later: the parts of the format that are missing, and what checks and prompts for them [kits.md: Named settings; Kit options; A kit that carries a Pandoc template; First-use prompt for fetched kits; Checking `requires:`; Typst, HTML and Word parts; `--kit new`, `check` and `pack`]
- [ ] Finish the kit extension model with code-running kinds, their trust and discovery rules, and the remaining core-to-kit decisions before 4.0 [container.md: Code-running kit kinds] [kits.md: 7. Decisions pending]
- [ ] Implement kit tier policies and data-only themes [container.md: Kit tiers; Data-only themes]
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

## Speed and tests

- [ ] Runtime: measure font probes and source scans, and whether caching tool probes across runs pays off; no Rust/Go rewrite [routes.md: Run time: probes and source scans]
- [ ] After the whole queue: pytest + pytest-xdist as an optional development extra (CI stays on unittest); `scripts/test_parallel.py` stays the runner unless it keeps failing in the waves [docs-and-4.0.md: pytest as an optional extra]

## Flavour and syntax

- [ ] Implement Obsidian YAML property semantics for `aliases`, `tags` and `cssclasses` [flavour.md: Obsidian property semantics]
- [ ] Extend `flavour` one syntax at a time with MyST, MkDocs/pymdown abbreviations and keys, CriticMarkup, Logseq/Roam, Quarto extras, MultiMarkdown and Djot, each opt-in with a collision rule and probe corpus [flavour.md: Other dialects, one preset at a time]
- [ ] Report the features that routes other than the native renderer drop, and a missing image that HTML or `.tex` only links, as `degraded` in the result record [agents.md: Degradations that are not reported yet]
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
- [ ] Colophon's installers go out with a release, after the Windows one: the Mac app with pdfmd and Python inside, a Homebrew cask [install.md: Shipping Colophon with a release]
- [ ] `pdfmd --install fonts:NAME` in a container, for a font that the image brings [install.md: Fonts inside a container]
- [ ] On Windows the time limit on the smaller helper programs ends only the first program [install.md: Time limits on helper programs on Windows]
- [ ] winget and Chocolatey for Colophon, and for pdfmd alone if it can be done; first a lasting address for the installer [install.md: winget and Chocolatey on Windows]
- [ ] Colophon beside pdfmd in the README's heading, designed with the author, after the work for the release [docs-and-4.0.md: Colophon in the README's heading]

## Before 4.0

- [ ] Coloured links on by default in LaTeX and Typst, with the other default flips; the `colorlinks` setup row is the opt-in until then [docs-and-4.0.md: Coloured links by default; Defaults to review at 4.0]
- [ ] The project site from `docs/site/` (paused until `4.0.0rc1`), published from `main` by Actions in two stages (pages, menu and sitemap, then search), with checked examples, a clean-machine beginner test, the agent pages and a test for names that collide [docs-and-4.0.md: Publishing the project site; Examples that are built and checked; Layered README; Surfaces for agents; Names that can be confused]
- [ ] The README, the guides, `--help` and messages say "document", not "report", for what parts belong to, with examples of other kinds [docs-and-4.0.md: "Report" where any document is meant]
- [ ] At `4.0.0rc1`, build the lean site (~12–15 topic guides + generated reference + executable doc tests); `docs/site/QUEUE.md` is paused until then [docs-and-4.0.md: Writing the knowledge base in `docs/site/`]
- [ ] **decide** The site checker, before any old document moves onto the site: it waits for the author's go [docs-and-4.0.md: The site checker, and moving the old documents onto the site]
- [ ] Narrow the 62 `except Exception` handlers that are left, each read by itself [docs-and-4.0.md: Broad error handlers]
- [ ] A troubleshooting section in the recipes [docs-and-4.0.md: Troubleshooting in the recipes]
- [ ] A small `pdfmd --doc` and an optional documentation pack (`pdfmd --install docs:NAME`); `CHANGELOG.md` becomes a devlog outside the wheel and a lean user-facing changelog replaces it around 4.0 [docs-and-4.0.md: A small `--doc` and a documentation pack; Changelog split: devlog and user changelog]
- [ ] Complete event-log transcripts and layered summaries for standalone PDF export, split and check [agents.md: Transcripts for check, split and PDF export]
- [ ] Lean install: extras that survive their absence with one message and a CI leg for the core only; a separate core distribution (`pdfmd-cli` staying the full default) only if that leg shows a real saving [install.md: Lean install]
- [ ] With the lean-install review, check every install catalogue size and document which kinds `--check-dependencies` reports [install.md: Install sizes and dependency report]
- [ ] The pre-4.0 pass (code review, edge cases, documentation) reads pdfmd as an agent would, not only as a human: exit codes, output size, non-TTY, name guessing, untrusted documents; then tested with the author's local models on real tasks [docs-and-4.0.md: The pre-4.0 pass as an agent] [agents.md: The pre-4.0 pass and the model test]
- [ ] 4.0 [docs-and-4.0.md: The 4.0 gate and release; Tests before 4.0]
- [ ] Prepare release candidates (`4.0.0rc1`): Homebrew, Scoop and the container `latest` skip them, and the newer-version notice and the version tests can read them [docs-and-4.0.md: Release candidates before 4.0.0]
- [ ] Publish the v4.0.0 GitHub Release by hand, then add the Zenodo concept-DOI badge and update `CITATION.cff` [install.md: Zenodo DOI at 4.0]

## Faults of pdfmd seen in passing

- [ ] Fix: Obsidian comments, tags and links in a block between two rules at the top that is no YAML stay as typed [flavour.md: Known faults of reading]
- [ ] Keep the old text that an output replaces in the history branch [routes.md: An output over a file of the project]
- [ ] Fix: tracebacks on odd values, and two untrue messages of `--share` and a failed build [routes.md: Known faults of the cache, folders and names]
- [ ] Fix: a restored copy lacks a picture from outside the document's folder, a filter with `embed: {lua: ref|off}` and the line of the second of two files with one name; files that an engine gives no list of [routes.md: Known faults of the cache, folders and names]
- [ ] Convert raw LaTeX for HTML as the Word route does, without `--raw` [routes.md: Raw LaTeX in HTML output]

## Colophon as one app, designed on 2026-12-31; handed out in issue 53 and mostly built, the rest starts on the author's word

- [ ] A person tries on the Mac and on Windows what came with pull requests 54 to 80 [colophon-one-app.md: Actions follow the file in front; PDF tools: merge, split and arrange]
- [ ] A start (**ask** for its look); on the Mac, results beside the original and single files without the sidebar [colophon-one-app.md: Single files without a project; Results beside the original]
- [ ] A Word file with its page, then the icon's menu and Merge with Colophon [colophon-one-app.md: A Word file and its page; From outside: the icon's menu and Merge]
- [ ] The rest of the PDF tools: page numbers, and what needs qpdf [colophon-one-app.md: PDF tools: the rest]
- [ ] Of the earlier designs: a format's options in Convert, programs on and off, settings exported and imported, the Kits page [colophon-one-app.md: Left of the earlier designs]
- [ ] **later** All files of a folder as pages [colophon-one-app.md: All files as pages]
- [ ] **later**, when the author says so: Android; telling pen and finger apart and pinching in the page can come before it [colophon-one-app.md: Android]

## Colophon for Windows, what is left of the installer, in this order

- [ ] Colophon's first window: a person tries it on Windows [colophon-setup.md: The first window]
- [ ] The Windows installer: a person tries it on Windows; then what goes with Colophon when it is removed, and the guide past SmartScreen [colophon-setup.md: The Windows installer]
- [ ] **later**, after the release: TinyTeX, LibreOffice and the rest under More; removal, then the Mac; the live view without Pandoc [colophon-setup.md: The programs under More; Removal and the Mac; The live view without Pandoc]

## Colophon, agreed on 2026-11-16, in this order

- [ ] Strict builds as a choice beside Build, not first [colophon.md: Strict builds]
- [ ] A bare `pdfmd` follows Colophon's pin, `--no-pin` turns it off; it passes over an empty file with a note [colophon.md: The main document stays]
- [ ] Colophon, from the author's first use: Mark Up in the PDF window, a file beside the text; linking a table's original file in the Windows shell [colophon.md: What the first use showed]
- [ ] Colophon: "Always Use Typst Here" in the strip of the Mac's text window too [colophon.md: Build and its problems]
- [ ] Colophon: Export a Clean Copy without the erased marks, with a hint once [colophon.md: A clean copy without the erased marks]
- [ ] The smaller faults of the Mac editor and the server (file reads on the main thread) [colophon.md: Known faults]
- [ ] Colophon: pdfmd's own texts (`--doc`, `--help`) in the Help menu [colophon.md: Menus and Help]
- [ ] PDF viewer: a breadcrumb of the section, the sidebar mode remembered per file [colophon.md: PDF viewer: links, layouts and Print]
- [ ] Web studio polish: where the native result pane goes [colophon.md: Web studio polish]
- [ ] Window checks: the result pane’s width on a small screen, Save As forcing an extension and the scroll place after a reload [colophon.md: Checks by hand]
- [ ] Colophon beside CotEditor on a real screen: the same file in both windows at one size, a picture of each state (and the PDF window beside Skim); with it the Settings tabs [colophon.md: Checks by hand]
- [ ] Colophon, small: a lone `.tex` or `.typ` as the main document, the name of a pasted picture, keeping the computer awake during a build [colophon.md: Small follow-ups from the redesign]
- [ ] The Mac's `--smoke-web`: two checks of the find bar count without the live view, and the page's self-test stops after Build in the hidden window [colophon.md: Checks by hand]
- [ ] "Convert with Colophon": the Mac's part, including pictures beside a Markdown file [colophon.md: Convert with Colophon in the right-click menu]
- [ ] **later** The whole page in Russian and Kazakh, as the reader and the print window are; the Mac's own windows after that [colophon.md: Languages of the reader and the print window]
- [ ] Paste pictures and files: inline data-URI mode, SVG/BMP/TIFF conversion and compression, paste mode setting, and Mac/Obsidian checks by hand [colophon.md: Pasting pictures and files]

## Investigate first, no commitment

- [ ] Engine speed: XeLaTeX built a document ~4.7x faster than LuaLaTeX in an outside review; measure warm (font cache), then decide whether pdfmd prefers a faster engine that built a comparable document before [routes.md: Engine speed]
- [ ] Extend Colophon’s local project Studio with live CLI-backed workflows and additional thin native shells when approved [colophon.md: Studio connected to the core; Studio window of panels]
- [ ] Decide whether Colophon should offer an optional Chromium window with `--install chromium` and a `--setup` toggle [colophon.md: Optional Chromium window]
- [ ] Connect Studio to checks, server settings schema and values. Keep Tauri postponed [colophon.md: Studio connected to the core; One settings schema and values file]
- [ ] Colophon: a Format popup in the Save As panel, so the export is noticed (an Export panel stays proposed) [colophon.md: Format popup in Save As]
- [ ] Colophon's page: our own PDF viewer in the result pane [colophon.md: PDF viewing and markup]
- [ ] Colophon: the live view reads CommonMark, a build reads Pandoc's Markdown, so citations, `: caption` lines and `\cref` show as typed; route (a) a line-preserving text pre-pass (caption to bold, citeproc text per cluster), route (b) a second reader aligned by block; postponed [colophon.md: Live view and render modes]
- [ ] Colophon and pdfmd: language runners (R, Python): a settings table extension to command and mode (one-shot `Rscript`/`python3`, or a file sent to a live session), after the terminal window; plugins only if the table is not enough [colophon.md: Language runners]
- [ ] Add dedicated calculator and kit syntaxes to Colophon’s shared JSON syntax table [colophon.md: Syntax table and syntax chooser]
- [ ] Add `.hst` entry and kit previews in Colophon, and decide whether YAML needs a diagram preview [colophon.md: Previews of `.hst` and kit files]
- [ ] Colophon: an inspector sidebar (document, outline, warnings), a syntax popup, a split editor with an outline popup in each pane [colophon.md: Inspector, syntax popup and split editor]
- [ ] Colophon: text notes in a PDF (Noto Sans by default, the font a setting) and a free choice of colour for every tool [colophon.md: PDF viewing and markup; PDF annotations]
- [ ] Source jump: a click in the render opens the source line (SyncTeX, Typst's `typst-ide` jump, our own block map for other engines); later [colophon.md: Source jump]
- [ ] Colophon: check that a login launch opens no untitled window (only a real login shows it); a non-activating equation popup (showing it may lift every editor window) [colophon.md: Equation popup; Checks by hand]
- [ ] A `.calc` file kind: `::: {.calc file=NAME.calc}` imports it as it is and it works with the document like any calc block; a syntax map in Colophon, carried by `--merge` and `--check` [calc.md: The `.calc` file kind]
- [ ] Add reader-aware Colophon previews for Pandoc text formats such as rst, Org and Textile, selected by extension, `--from` or a YAML key [colophon.md: Previews for other text formats]
- [ ] Audit opt-in dialect constructs across Pandoc writers, the native tier and `--check` before deciding which enter the `pdfmd` preset, including `rst-constructs` [flavour.md: Dialect audit before a construct joins the `pdfmd` preset]
- [ ] Colophon: a syntax chooser, rules for kits, HTML, Python and Typst, each fenced block, calc block and raw LaTeX in its own colours, CotEditor's rules for the rest, plain text when nothing fits [colophon.md: Syntax table and syntax chooser]
- [ ] Colophon: two full-screen plain-text windows side by side; check what happens when the left one minimises (CotEditor has a bug there) [colophon.md: Checks by hand]
- [ ] Investigate dedicated reveal.js and Quarto slide routes and what presentation support to add to the existing `.pptx` writer [routes.md: Slides beyond Beamer]
- [ ] Word output of raw LaTeX `multicols`: no columns today, and a table inside an unfenced environment is lost with a warning; decide what it should do [routes.md: Columns written as raw LaTeX in Word output]
- [ ] Decide where PDF-to-DOCX source reconstruction belongs, and review `html2qmd` integration after the Quarto pipeline exists [routes.md: PDF-to-Word reconstruction and `html2qmd`]
- [ ] Inventory Colophon commands and endpoints, then close the backward-compatible JSON API parity gaps and add documentation and option search [agents.md: JSON API parity for Colophon]
- [ ] Colophon: opt-in in-app Claude panel using the user's credentials; consider an MCP route [agents.md: In-app Claude panel]
- [ ] Colophon's page: judge layout and look in Firefox, Safari and Chrome by the pictures of the `page` job [colophon.md: Web studio on three engines]
- [ ] Colophon: settle CotEditor `.cotsyntax` compatibility [colophon.md: File icons and CotEditor compatibility]
- [ ] Colophon: the texts that Insert puts in can be set by the person [colophon.md: The texts that Insert puts in, set by the person]
- [ ] Colophon, Convert: take everything pdfmd can read (PDF, ebooks, web pages, LaTeX, sheets, slides), one kind at a time [colophon.md: Convert: everything pdfmd can read]
- [ ] Colophon, Convert: Undo on Linux [colophon.md: Convert: a result before it is saved, and Undo]
- [ ] **later** Fix: a Word file built with an old Pandoc (3.1.3) loses tables with wide signs and a paragraph beside an equation; `--stop-at markdown` with `-o` in another folder leaves the pictures behind [routes.md: Word, OpenDocument and Rich Text files into every format]
- [ ] **later** Sheets (`.xlsx`, `.xls`, `.ods`) into every format with pdfmd's own reader, each sheet a heading and a table [routes.md: Word, OpenDocument and Rich Text files into every format]
- [ ] **later** Slides (`.pptx`, `.ppt`, `.odp`) into every format, with a line that says what is lost [routes.md: Word, OpenDocument and Rich Text files into every format]
- [ ] Colophon: the preview at the space bar for the rest that pdfmd reads (`.rst`, `.org`, `.kitz` and so on), and in Windows' preview pane [colophon.md: Quick Look extension]
- [ ] Colophon: web pictures kept in the project, the chapter with the cursor for a long text, the live view's time limit as a setting [colophon.md: Live view: long texts and pictures from elsewhere]
- [ ] `.mdz`: "always allow in this folder", and three small faults [mdz.md: Follow-ups agreed on 2026-12-29]
- [ ] Colophon, later: a trusted `.mdz` in the Mac's own window, pictures from the web kept in the file [mdz.md: A trusted archive in the Mac's own window; Pictures from the web kept in the file]
- [ ] History, after it: a version before `-o` replaces a file, a new folder as the repository for a text in a cloud folder, the limit of the copies and git offered by the notice, permanent deletion, old PDFs, pictures and several files in the view, PDFs packed as `.tar.xz`; an unpacked document's names with a shared backup folder [colophon.md: History panel]
- [ ] Colophon: search the output PDF in the result pane beside the text and pair places with it; a match in a footnote counts once [colophon.md: Search in the live view]
- [ ] Colophon: every colour a variable, and one strip that folds, for page and reader [colophon.md: Colours as variables, and one strip]
- [ ] Colophon's PDF reader: try its new states on Windows by hand, bring them to the Mac, then the box of options [colophon.md: PDF reader: states, look and menu]
- [ ] A kit that starts a program asks once before the first time [kits.md: First-use question for installed kits that start a program]
- [ ] Colophon: a sentence between two lines of dashes is not coloured as a header, in all three readers of the syntax table [colophon.md: Text between two lines of dashes that is no header]
- [ ] Colophon for the Mac: a table put in inside bold goes below it, as in the page [colophon.md: A block put in inside bold, on the Mac]
- [ ] Colophon: the text and the pane beside it can change sides [colophon.md: Studio window of panels]
- [ ] Colophon standalone PDF reader: optimise process/WebView-per-tab memory usage on Windows, stream large-PDF Save As, add Mac parity and finish acceptance checks [colophon.md: Standalone PDF reader (Checkpoints 1 and 2)]
- [ ] Colophon's print window: a try on real printers, pages of mixed direction, the binding edge, saving ink, the Mac [colophon.md: Print preview and output (Checkpoint 3)]
- [ ] `.mdz`: a whole project in one file, a superset of MDZip's (reading, v1.2.2 fixtures, step 2 CLI trust prompt/memory, step 3a writing, step 3b save-for-sharing and step 5 core save-back backend are built), opened and saved by Colophon [mdz.md: Reading MDZip files as they are; Saving back into the file; Opening a foreign file safely; Order of the work]
- [ ] Colophon as a superset of the MDZip project: what its programs can do and Colophon cannot, in the order the author picks [mdz.md: What MDZip's programs can do and Colophon cannot]
- [ ] Colophon: a light ground under drawn diagrams in the dark live view, where their black lines are hard to see [colophon.md: Diagrams in a dark live view]
- [ ] Decide whether the three GUI plans share a server/UI codebase, and decide the Colophon name [colophon.md: 8. Decisions pending]

## Added 2026-12-05 (from the audit)

- [ ] Extend css-scope: all beyond the current @page and body CSS subset for non-HTML writers [routes.md: CSS for writers that do not read it: beyond the subset]
- [ ] Decide and build the `--verify` checks for PDF pages, extractable text and embedded fonts [agents.md: `--verify`]
- [ ] Extend excerpt import beyond PDF and Skim highlights to Zotero and BibDesk [citations.md: Excerpt import from Zotero, BibDesk and comment lines]
- [ ] Extend excerpt checks to flag citations without excerpt coverage and compare stored passages with their source PDF pages [citations.md: Excerpt coverage and record-against-PDF checks]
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
- [ ] On Windows, pdfmd installed in a folder with letters the code page lacks: Pandoc opens none of its filters there [install.md: Names beyond ASCII on Windows]
- [ ] Install and CI [install.md: Updating the tools `--install` put in place; Gating the Windows LaTeX job]
- [ ] Agents [agents.md: Candidates on a refused name; Fonts and files in the build record; Help sized for a small context; Removing old build records]
- [ ] Security [security.md: Writer-equivalent lookup for defaults files]
- [ ] Colophon [colophon.md: Markdown keys, commenting and inserts; Command line verbs; Installing and distribution; Encodings and line endings; Robustness ideas, not decided]
- [ ] Colophon 0.6: themes with pictures, after the important work [container.md: Picture themes]
- [ ] Checks of the documents and tests [docs-and-4.0.md: A check for the design files; Reusable regression tests]

## In other repositories

- [ ] Pandoc: report that text in superscript and subscript is read twice, after the author's yes [routes.md: Word, OpenDocument and Rich Text files into every format]
- [ ] inkmd: a quote right after a list is read as a paragraph; fix upstream, re-vendor [routes.md: A quote after a list in the built-in parser]
- [ ] kits: follow-ups for apa7, mla, moderncv and the class kits [kits.md: Follow-ups in the kits repository]
