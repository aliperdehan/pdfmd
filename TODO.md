# TODO

What is planned and not done. History lives in `CHANGELOG.md`; this file is only the
open work. Rules: one line per item, finished items are deleted in the commit that
finishes them (the changelog keeps the record), nothing here is a promise.

The number in brackets, `[3dc]`, is the entry in the maintainer's working notes that
holds the agreed details (design, decisions, measured facts). Items marked **decide**
wait for an answer before any code.

## The queue, paused after the 3.33.191 release (2026-11-12): resume in this order

- [ ] 5b. Build Colophon's Source pane for excerpts, with hover cards, jumps, completion and the Excerpts sidebar [3fq 3fr 3fs D79 D80 Q74]
- [ ] 5c. Before Colophon, finish Obsidian inter-note link cases, properties and community-plugin support, and decide when to build the Obsidian plugin [3ee 3er D85]
- [ ] 6. Check Cmd-Q with an unsaved tab by hand and verify the first main-branch gui.yml run, then finish the ordered Colophon review and GUI decisions [D59 D60 D81]
- [ ] Colophon on Windows (`gui/win/`, landed from PR #38 as 3.35.66 to 3.35.70, audit fixes and the move to .NET 10 as 3.35.71 to 3.35.79): try it by hand on screen (open a folder, edit, save, Ctrl+B, the close prompt, light and dark, a non-Latin layout); run `gui-win.yml` once on GitHub (it has never run; it can only be started by hand once it is on `main`) [D119 D268]
- [ ] Decide whether `lib/pdfmd_serve` and the page `lib/pdfmd_web` are core or belong with the shells (`gui/core`), at the pre-v4 split; until then both stay in `lib/` and ship in the wheel [D306]
- [ ] Colophon: make the page's own key bindings (Mod+S, Mod+Enter, Mod+R, Mod+B and the rest, written in `lib/pdfmd_web/js/app.js`) rows of the settings table, matched by key position (`e.code`) so a Russian or Greek layout works, with a capture field and a warning on a clash; shared by the Mac app and the Windows shell, whose Open Folder key (`OpenFolderKey`) is already a setting. After it, move the Windows shell's own `settings.json` rows into the shared table. Long work, postponed by the author on 2026-12-17; nothing may stay hard-coded

## Decide first

- [ ] **decide** the list: text shorthands such as `+/-` -> ±, beside the `--`/`---` dashes; opt-in, never inside code or maths [D44 N144]
- [ ] **later** PlantUML as a diagram language next to mermaid, d2 and dot: not now (author, 2026-11-02: no second Java for it); pick up if asked [3en]

## Features, agreed

- [ ] Images and display math in `--view` through the kitty graphics protocol, after the queue: first a spike of Unicode placeholders in Ghostty (they survive the pager), else no pager when images are drawn [3dm D84]
- [ ] `\md{...}`: nulabreport's macros taking `\md{}`; native tier; text-level pre-passes inside the macro (ASCII tables and cell tags do not act there; includes and embed blocks unchecked) [3dc]
- [ ] Mixed-format parts: docx, tex, odt, html parts inside a `parts: auto` build [3cl]
- [ ] CSS: MathJax for the non-STIX fonts (tall brackets) [3am, 3ao]
- [ ] Calculator: `.qmd` spellings and the `all` mode, native tier, constants file included from the body, check mode, significant-figure tracking [3bw, 3cu]
- [ ] Calculator typeset styling: styling one occurrence of a piece in a line (the in-name `V_[x]s`); Greek upright/italic stays a technical limit (texmath, pdflatex), only warned since 3.35.56 [3cw]
- [ ] `table-keep` limits: grid tables, an opt-in orphan control, and a height-based rule (postponed) [3cf 3dl D84]
- [ ] Quarto islands and streams, the trust model, `pdfmd --install quarto`, then the tiers [3bs, 3bt, 3bn]
- [ ] Agent-friendly pdfmd, low priority — add per-code --strict, a compact result format, and a tool schema or MCP front-end last [3ff, 3fk]
- [ ] Give the HTTP server and the studio a build handler that returns the result record (`--api POST /api/build` has one) [D170 D191]
- [ ] Give the warnings pdfmd relays from its tools an id, then forbid id: null in the result record [D191]
- [ ] Classify the user guide's Pandoc gaps and closed won't-fix requests as done, worth doing or refused [3dk]
- [ ] Add --install eisvogel and a marketplace route for newer Eisvogel versions [3dk D206]
- [ ] Term-paper gaps: decide the backend and dictionary for opt-in en-GB/en-US spelling [N123]
- [ ] Fix: bare `pdfmd` and `-r` take a Markdown file that pdfmd wrote itself as a source; use the record of written outputs there too, as batch runs do [docs/design/routes.md, "Written outputs outside batch runs"]
- [ ] Add target PDF version selection and verify truthful PDF headers after shrinking [D51]
- [ ] Route stdin and HTTP(S) URLs to batchocr [N164]
- [ ] Fix: a PDF piped into `pdfmd -` stops with a raw codec error instead of a message [docs/design/routes.md, "Standard input and URLs through batchocr"]
- [ ] Fix: `-e native` warns that `pdfmd-options` was not used although a key in it was applied [docs/design/routes.md, "The built-in renderer and `pdfmd-options`"]
- [ ] Fix: a file in `parts/` that is not `.md` is left out of the build without a message [docs/design/routes.md, "Mixed-format parts"]
- [ ] Opt-in local assistant after the documentation programme and a stable API: fine-tuned model, public weights and training data [D158 N156]

## Tables line, one feature line (3.31.0, full suite) [3dj]

- [ ] Measured column widths beyond LaTeX and Typst (`column-estimate: measure`, 3.33.332-333): Word/ODT through LibreOffice, then measure as the default (4.0, after validation) and a decision on the raw-TeX count (`column-count-raw-tex`) [3dl 3ge]

## Kits, carried inside 3.31 (no minor of its own); a report without a `metadata/` folder; started [3du]

- [ ] Kits, later — add settings, kit options, a Pandoc-template kit, fetched-kit trust, missing-package checks and install hints for requires, Typst/HTML/Word parts and --kit new/check/pack [3du, 3dg, 3et]
- [ ] Finish the kit extension model with code-running kinds, their trust and discovery rules, and the remaining core-to-kit decisions before 4.0 [D151]
- [ ] Implement kit tier policies and data-only themes, and settle the CONTRIBUTING policy [D161 D162]
- [ ] Fetch kit dependencies [D135]
- [ ] Kit container: move chemistry and engine bridges into kits, add the Quarto and GUI kits, then build presets, the first-run offer and installer design [D174 D175 D176 D180 D182 N165 N166 N167]
- [ ] Move the native renderer to an opt-in kit at the 4.0 checkpoint [D183]
- [ ] wordcraft-cli: direct-Markdown fallback with a warning when Pandoc is missing; consider other formats as conversion engines [D172]

## Pictures and crop, carried inside 3.31 [3dv]

- [ ] Layouts `long` (pages stacked into one tall page, any engine; a seamless tall page via Typst `height: auto`, LaTeX to 16383 pt) and `grid` (fewest columns*width + rows*height), with gap and background, with and without `--crop`
- [ ] Try `--install qpdf|mutool|poppler|ghostscript` on Windows (winget, the Ghostscript installer); built in 3.35.50, never run there [3dv]
- [ ] The equation popup (Colophon `Pop/`, once eqpop) calls `pdfmd --crop` when it can; its own AppKit crop stays as the fallback

## Chemical structures, carried inside 3.31 [smiles] [3ec]

- [ ] Add SMILES `name=` labels, chemfig via mol2chemfig with an opt-in `cache: {smiles}`, then inline `smiles` and `engine=indigo` [3ec]

## Distribution inside this repository, carried inside 3.31 [3ed]

- [ ] Obsidian plugin (plain JS, `manifest.json` at the root, `pdfmd --install obsidian`); VS Code extension published from publish.yml if a token exists [3ed D128]

## Making the main `pdfmd.py` main code more manageable [3fi]

- [ ] Runtime: measure font probes and source scans, and whether caching tool probes across runs pays off; no Rust/Go rewrite [3fj]
- [ ] After the whole queue: pytest + pytest-xdist as an optional development extra (CI stays on unittest); `scripts/test_parallel.py` stays the runner unless it keeps failing in the waves [3fi D62]

## Obsidian flavour, 3.32.x patches (no minor bump yet) [3ee]

- [ ] Implement Obsidian YAML property semantics for `aliases`, `tags` and `cssclasses` [3ee]
- [ ] Extend `flavour` one syntax at a time with MyST, MkDocs/pymdown abbreviations and keys, CriticMarkup, Logseq/Roam, Quarto extras, MultiMarkdown and Djot, each opt-in with a collision rule and probe corpus [3eo D167]
- [ ] Fix: text between two `---` rules at the top of a file without front matter is read as settings by several lookups; one helper for all [docs/design/flavour.md, "One front-matter rule for every setting lookup"]
- [ ] Fix: a wikilink whose note name is shared, or whose heading does not exist, turns into plain text without a warning; `[[paper.pdf]]` is reported as a missing note [docs/design/flavour.md, "Inter-note link cases"]
- [ ] Fix: line blocks (`| line`) and a fenced `{=latex}` block do not select Pandoc's reader, and raw LaTeX inside indented code does [docs/design/flavour.md, "Gaps in the reader detector"]
- [ ] Fix: a missing local image or unconvertible maths still gives `status: ok` in the result record [docs/design/agents.md, "Degradations that are not reported yet"]
- [ ] Fix: `widths="keep"` on a `.csv` block is ignored without a warning [docs/design/tables.md, section 4]
- [ ] Double and dashed underline spans, then the shorthand (`++x++`, `!!x!!`, `??x??`) as opt-in `markup` kinds; CriticMarkup and abbreviations later [3eq]
- [ ] Community plugins: a vault report from `.obsidian/community-plugins.json`, adapters for plain-text plugin formats, rendering through Obsidian for the rest (never headless: the CLI needs the running app); unknown stays as code with one note; the other tiers settled when built [3er D85]
- [ ] Opt-in `&command&` and `&& wrapped &&` syntax with kit commands and R-style masking; collision rule and probe corpus [N146 D167]
- [ ] The `! ` attention bullet in the pdfmd flavour [N143 D167]

## Other tools' command lines

Answer the keys of the other `pdfmd`, `mdpdf` and `md2pdf` tools under their own command names, check their behaviour, take
what pdfmd lacks. Plain `pdfmd` keeps its own meanings (`-p` is slides, `-s`, `-h`...); a PDF read as Markdown is
batchocr's, so what is listed for it lands in batchocr. Never delegate to a copy of another tool. The quick ones first; the rest
is low priority. [3di]

- [ ] Define and enforce `--security basic|default|strict` by renderer, including raw TeX and front-matter `pdfmd-options`, and add first-use prompts [D126 3di 3en D173]
- [ ] Check and add front-matter Jinja context for `.md.j2` and Go `mdpdf` theme files and `--dump-theme`

## Before 4.0

- [ ] Coloured links on by default in LaTeX and Typst, with the other default flips; the `colorlinks` setup row is the opt-in until then [3fl D84]
- [ ] Publish the two-stage `docs/site/` project site from `main` via Actions (pages, menu and sitemap, then search) [D200 D201], add CI-checked examples with added/fixed/last-tested versions, fold recipes into a beginner-tested layered README, publish the agent task table, JSON help and hosted `llms.txt`, and test names and aliases for collisions [3dg]
- [ ] A small `pdfmd --doc` and an optional documentation pack (`pdfmd --install docs:NAME`); `CHANGELOG.md` becomes a devlog outside the wheel and a lean user-facing changelog replaces it around 4.0 [D200 D201 D63]
- [ ] Complete event-log transcripts and layered summaries for standalone PDF export, split and check [3fi] [3bh] [D207 #47]
- [ ] Lean install: extras that survive their absence with one message and a CI leg for the core only; a separate core distribution (`pdfmd-cli` staying the full default) only if that leg shows a real saving [3dx N144]
- [ ] With the lean-install review, check every install catalogue size and document which kinds `--check-dependencies` reports [3ei, 3dg, 3dx]
- [ ] The pre-4.0 pass (code review, edge cases, documentation) reads pdfmd as an agent would, not only as a human: exit codes, output size, non-TTY, name guessing, untrusted documents; then tested with the author's local models on real tasks [3ff, 3dg]
- [ ] 4.0
- [ ] Prepare release candidates (`4.0.0rc1`): Homebrew, Scoop and the container `latest` skip them, and the newer-version notice and the version tests can read them [docs/design/docs-and-4.0.md, "Release candidates before 4.0.0"]
- [ ] Publish the v4.0.0 GitHub Release by hand, then add the Zenodo concept-DOI badge and update `CITATION.cff` [D128]

## Colophon after the review of 2026-11-16, agreed, in this order [3fu 3fw D81]

- [ ] Fix: a file opened in the studio gets a wrong path when the project folder's path occurs twice in it [docs/design/colophon.md, "Known faults"]
- [ ] Fix: the Mac editor types a bare LF into a CRLF file, and Control-K does nothing at the end of a CRLF line [docs/design/colophon.md, "Known faults"]
- [ ] Fix: the server's save-conflict check compares only file times, so two quick writes can look the same; compare the content [docs/design/colophon.md, "Known faults"]
- [ ] Fix: `pdfmd --serve` lists a project by walking the whole folder with no limit, and reads files of any size [docs/design/colophon.md, "Known faults"]
- [ ] The studio page never saves by itself, so a crash loses unsaved text [docs/design/colophon.md, "Known faults"]
- [ ] The smaller faults of the Mac editor and the server (YAML not at line 1, observers, file reads on the main thread, tool version) [docs/design/colophon.md, "Known faults"]
- [ ] Check whether typing two spaces inserts ". " in a real editor window [3fw L2]
- [ ] Match CotEditor’s typing: spike TextKit 2 layout first, then add 1.3 line height, hanging wraps, tab width and spaces, Return indent, Shift Left/Right, Go to Line and font-size keys, then selection, word and grapheme counts [3fu B, 3fw D]
- [ ] Find and Replace with regular expressions (Find All, Replace All) [3fu B]
- [ ] Add searchable Help, tailor the View menu to each window kind and fill the remaining Mac command gaps [3fu C]
- [ ] PDF viewer: add Back and Forward after links, menu commands for page layouts and Print [3fu C]
- [ ] Web studio polish: no second menu row in the Mac window, the toolbar’s wrap and one icon set [3fu C]
- [ ] Window checks: the preview pane’s width on a small screen, Save As forcing an extension, a second window exactly over the first and the scroll place after a reload [3fu, 3fw]
- [ ] Colophon beside CotEditor on a real screen: the same file in both windows at one size, a picture of each state (and the PDF window beside Skim); with it the checks that need a window (the studio's line-number gutter, the Settings tabs, the status bar in dark mode) [3fu G, 3fw, 3fh]
- [ ] PDF viewer: Skim's background (the system under-page colour, resolved once per appearance), a colour setting; the sidebar collapses when dragged past its minimum; Horizontal Continuous [D129]

## Investigate first, no commitment

- [ ] Engine speed: XeLaTeX built a document ~4.7x faster than LuaLaTeX in an outside review; measure warm (font cache), then decide whether pdfmd prefers a faster engine that built a comparable document before [3fk]
- [ ] Extend Colophon’s local project Studio with live CLI-backed workflows and additional thin native shells when approved [3do]
- [ ] Decide whether Colophon should offer an optional Chromium window with `--install chromium` and a `--setup` toggle [3do]
- [ ] Connect Studio to builds with job events, checks, formats, server settings schema and values, history and search. Keep Tauri postponed [3do]
- [ ] Colophon: a Format popup in the Save As panel, so the export is noticed (an Export panel stays proposed) [3do]
- [ ] Connect Colophon History to read-only git log and diffs and to `.hst` and build records first. Then add restore, opt-in `git init` including in new folders, and a separate PDF archive that keeps the newest N PDFs loose [3do N144]
- [ ] Colophon: the live view reads CommonMark, a build reads Pandoc's Markdown, so citations, `: caption` lines and `\cref` show as typed; route (a) a line-preserving text pre-pass (caption to bold, citeproc text per cluster), route (b) a second reader aligned by block; postponed [3do]
- [ ] Colophon and pdfmd: language runners (R, Python): a settings table extension to command and mode (one-shot `Rscript`/`python3`, or a file sent to a live session), after the terminal window; plugins only if the table is not enough [3do]
- [ ] Add dedicated calculator and kit syntaxes to Colophon’s shared JSON syntax table [3do]
- [ ] Add `.hst` entry and kit previews in Colophon, and decide whether YAML needs a diagram preview [3do]
- [ ] Colophon: an inspector sidebar (document, outline, warnings), a syntax popup, a split editor with an outline popup in each pane [3do]
- [ ] Colophon: the PDF viewer's own annotations (PDFKit); better than Skim's, which the author finds poor [3do]
- [ ] Source jump: a click in the render opens the source line (SyncTeX, Typst's `typst-ide` jump, our own block map for other engines); later [3do]
- [ ] Colophon: check that a login launch opens no untitled window (only a real login shows it); a non-activating equation popup (showing it may lift every editor window) [3do]
- [ ] A `.calc` file kind: `::: {.calc file=NAME.calc}` imports it as it is and it works with the document like any calc block; a syntax map in Colophon, carried by `--merge` and `--check` [3ez]
- [ ] Add reader-aware Colophon previews for Pandoc text formats such as rst, Org and Textile, selected by extension, `--from` or a YAML key [3do]
- [ ] Audit opt-in dialect constructs across Pandoc writers, the native tier and `--check` before deciding which enter the `pdfmd` preset, including `rst-constructs` [3fh, 3ex D207 #34]
- [ ] Colophon: a syntax chooser button like CotEditor's, reading CotEditor's syntax files and the JSON table [3fh, 3do]
- [ ] Colophon: two full-screen plain-text windows side by side; check what happens when the left one minimises (CotEditor has a bug there) [3fh]
- [ ] Check whether Colophon’s plain-text status bar stays white in dark mode or after switching appearance, and fix it if reproduced [3fh]
- [ ] Investigate dedicated reveal.js and Quarto slide routes and what presentation support to add to the existing `.pptx` writer [3bu, 3bv]
- [ ] Word output of raw LaTeX `multicols`: no columns today, and a table inside an unfenced environment is lost with a warning; decide what it should do [docs/design/routes.md, "Columns written as raw LaTeX in Word output"]
- [ ] Decide where PDF-to-DOCX source reconstruction belongs, and review `html2qmd` integration after the Quarto pipeline exists [3dg, 3bn]
- [ ] Inventory Colophon commands and endpoints, then close the backward-compatible JSON API parity gaps and add documentation and option search [D155]
- [ ] Colophon: opt-in in-app Claude panel using the user's credentials; consider an MCP route [N157]
- [ ] Test the Colophon web studio on WebKit, Chromium and Gecko [D160]
- [ ] Investigate per-file-type Finder icons and settle CotEditor `.cotsyntax` compatibility [N163 I3]
- [ ] Colophon: a Convert view for installed Pandoc with pdfmd features [N140]
- [ ] MDZip interchange bundle and history/builds archive shape [N141]
- [ ] Decide whether the three GUI plans share a server/UI codebase, and decide the Colophon name [3do D155 irspec]

## Added 2026-12-05 (the audit's missing follow-ups, and what the sessions left open)

- [ ] Extend css-scope: all beyond the current @page and body CSS subset for non-HTML writers [CSS scope + router designs]
- [ ] Decide and build the `--verify` checks for PDF pages, extractable text and embedded fonts [3ff 3fk D170 D191]
- [ ] Extend excerpt import beyond PDF and Skim highlights to Zotero and BibDesk [D79 D80 Q74]
- [ ] Extend excerpt checks to flag citations without excerpt coverage and compare stored passages with their source PDF pages [D79 D80 Q74]
- [ ] Rewrite the README opening as a short readable pitch drawn from the design files, with kits, the calculator, the routes and the PDF round trip first [D225]
- [ ] At the v4 transition, review which opt-in toggles become defaults, so the v3 line stays unchanged [D224 #5]
- [ ] v4 candidates, nothing removed before v4: stay in core the read-cap provenance and path policy; move out the Obsidian transforms (a dialect kit) and the Office bridge (an engine kit) once their fallbacks can travel; later fix runs add their lines here [D229 D224 #5]


## Added 2026-12-08 (closing 3.34: what the owed-item pass decided to keep and postpone)

- [ ] Stack a pipe table that is too wide for its output (txt, ascii, terminal; maybe narrow HTML or PDF) as `Column: value` cards; opt-in, old output unchanged; design in `docs/design/tables.md` first [D254]
- [ ] Design the directory-relative atomic write and recovery model once for restore, unpack, kits, picture output reservations and prune ordering; a check-then-write gap remains [D255]
- [ ] Installed cards: allow a directory link only when separately registered; compatibility decision first [D255]
- [ ] Installed cards: a restricted regex syntax or an isolated match with a deadline; compatibility decision first [D255]
- [ ] Q2: an independent, measured ceiling for PDF decoding and scratch allocation, with a remedy; the restore output budget stays; postponed by the author [D245 D255]
- [ ] Q3: the verified-open race fix; postponed by the author [D245]
- [ ] Measure Office sizing ranges (font size, row height, shrink floor) per writer before any limit [D257]
- [ ] Decide the reusable fallback and link rules for cache paths under a folder name with a percent sign in agent exports [D257]
- [ ] Choose a policy for a transcluded note's picture links outside the vault (the boundary is documented) [D257]
- [ ] Stream or bound the ranking input read if ranking and assembly detection keep parity [D257]
- [ ] Fancy-list heading IDs: an alias for the generated `fancy-authored-fancy` before any remap; decide duplicate authored IDs [D257]
- [ ] Typst partial chains past a depth lose the leaf in Pandoc itself: a diagnostic once a reliable signal exists [D257]
- [ ] Kit dependency promotion: optionally require the folder-trust rule for styles promoted from outside the report folder [D257]
- [ ] Probe the Colophon/Swift edge cases never tested: touching selection ranges in LF-only text, a failed preview-cache removal never retried, lone-CR editing, the handoff, discovery and callback paths [D255]
- [ ] Stale bytecode after a same-second, same-size edit can make `pdfmd --version` report an old version: a launcher check or hash-based pycs; decide with the author [D234]
- [ ] v4: look again at the defaults-attribution cap (the smallest cap plus a skip note, since 3.34.578) together with the incompatible changes [D236]

## Added 2026-12-13 (the Windows audit)

- [ ] Portable stand-ins for the 154 POSIX-only test mechanisms (shell stand-ins for pandoc, node, soffice and ebook-convert, shebangs, FIFOs): a Python script behind a `.cmd` or `.exe` shim, so the Windows runs execute them instead of skipping [D268]

## In other repositories

- [ ] inkmd: a quote right after a list is read as a paragraph; fix upstream, re-vendor [3ci]
