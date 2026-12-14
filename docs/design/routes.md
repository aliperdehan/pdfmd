# Design: output routes, engines and pictures (draft 1, public-safe body)
True as of pdfmd 3.35.63 (2026-12-14, the second glyph build only for filters).
True as of pdfmd 3.35.57 (2026-12-14, verify sweep of the 3gd and 3fg reproductions).
True as of pdfmd 3.35.50 (2026-12-14, PDF tool installers).
True as of pdfmd 3.35.44 (2026-12-14, Keep embedded resources beside Typst exports).
True as of pdfmd 3.35.43 (2026-12-14, Skip special files during Typst resource lookup).
True as of pdfmd 3.35.40 (2026-12-14, Pin checked bibliography reads and Windows Typst copies).
True as of pdfmd 3.35.31 (2026-12-13, Keep the selected picture in standalone Typst exports).
True as of pdfmd 3.35.30 (2026-12-13, Publish Typst export resources after writer success).
True as of pdfmd 3.35.29 (2026-12-13, Skip unused native Typst bibliography copies).
True as of pdfmd 3.35.28 (2026-12-13, Pass managed Typst fonts to patch reports).
True as of pdfmd 3.35.27 (2026-12-13, Apply global Typst copy limits to every input format).
True as of pdfmd 3.35.26 (2026-12-13, Check late native bibliographies on the project drive).
True as of pdfmd 3.35.21 (2026-12-13, Windows Typst project drives).
True as of pdfmd 3.35.3 (2026-12-13, Typst font discovery).
True as of pdfmd 3.35.1 (2026-12-13, Windows executable lookup).
True as of pdfmd 3.35.0 (2026-12-13, Windows Typst templates).
True as of pdfmd 3.34.639 (2026-12-08, Office defaults preflight timeouts).
True as of pdfmd 3.34.636 (2026-12-08, Office preamble copy validation).
True as of pdfmd 3.34.632 (2026-12-08, Office preamble inspection and copying).
True as of pdfmd 3.34.593 (2026-12-07, Eisvogel cap and engine chain note).
True as of pdfmd 3.34.596 (2026-12-07, Office profile declaration compatibility).
True as of pdfmd 3.34.590 (2026-12-07, output budget ID and absolute rst image probes).
True as of pdfmd 3.34.588 (2026-12-07, size budgets and absolute rst images).
True as of pdfmd 3.34.586 (2026-12-07, bounded Eisvogel preflight).
True as of pdfmd 3.34.585 (2026-12-07, Pandoc defaults suffix note).
True as of pdfmd 3.34.581 (2026-12-06, kit preambles for Office profiles).
True as of pdfmd 3.34.573 (2026-12-06; grouped and extensionless Pandoc defaults).
True as of pdfmd 3.34.571 (2026-12-06; Eisvogel engine fallback).
True as of pdfmd 3.34.569 (2026-12-06; part-relative picture restores).
True as of pdfmd 3.34.564 (2026-12-06, Office profile recovery selectors).
True as of pdfmd 3.34.538 (2026-12-05, Office profile validation).
True as of pdfmd 3.34.515 (2026-12-04; Office profile selection and Pandoc defaults).
True as of pdfmd 3.34.484 (2026-12-04; permission for named Office profiles).
True as of pdfmd 3.34.473 (2026-12-04; profile output and engine checks).
True as of pdfmd 3.34.431 (2026-12-03; Apply the profile engine rule to converter and ODT routes).
True as of pdfmd 3.34.333 (2026-12-03).
True as of pdfmd 3.34.277 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
True as of pdfmd 3.34.276 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
True as of pdfmd 3.34.274 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
True as of pdfmd 3.34.273 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
True as of pdfmd 3.34.270 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
Updated for pdfmd 3.34.322 (2026-12-03; fact-parity audit at 3.34.195). Re-check: names, files and versions against the checkout (the maintainer's script).
Updated for pdfmd 3.34.268 (2026-12-03; fact-parity audit at 3.34.195). Re-check: names, files and versions against the checkout (the maintainer's script).
Updated for pdfmd 3.34.266 (2026-12-03; fact-parity audit at 3.34.195). Re-check: names, files and versions against the checkout (the maintainer's script).
Updated for pdfmd 3.34.265 (2026-12-03; fact-parity audit at 3.34.195). Re-check: names, files and versions against the checkout (the maintainer's script).
Updated for pdfmd 3.34.264 (2026-12-03; fact-parity audit at 3.34.195). Re-check: names, files and versions against the checkout (the maintainer's script).
Updated for pdfmd 3.34.262 (2026-12-03; fact-parity audit at 3.34.195). Re-check: names, files and versions against the checkout (the maintainer's script).
True as of pdfmd 3.34.260 (2026-12-03; strict TeX repairs checked).
Marks: [exists] found in the checkout by that script; [docs] documented (README, docs/reference.md, `--help`, the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3ac-3bg (3.28-3.29 releases), D15/D25/D27 (Typst parity, engine fallback), D96 (line pitch), D101 (SVG chain), 3bs/3bt/3bu/3bv/3bn (Quarto, slides), 3dv (crop and pictures), 3dm (terminal images), 3en (diagram limit, slide notes), 3di (paper), 3do (HTML routing question), 3fj/3fk (speed), the memory notes "Stage 6: Calibre plan" and "CSS scope + router designs" (history).

## 1. Current truth (one screen)
- An unreadable local Eisvogel lets a chain starting with Tectonic use the bundled
  template through a later compatible LaTeX engine. Its optional preflight
  also selects the bundle when the local template exceeds `eisvogel-template-max-bytes`.
  One `auxiliary-read-limit` note names the engines that can try the bundle and the one-run override.
- Office profiles selected by projects, including package defaults and discovery,
  use the tool-paths permission. Refusals use the default profile and print one
  retry hint per command, retaining the original flags. Blank package settings
  leave discovery available. The Office route applies its own selection after
  Pandoc defaults, including when the CLI supplied an explicit writer variable.
  A directly selected missing profile stops the build. An unusable profile falls
  back to the built-in one and names the one-run selectors in its note.
- Compatibility (D207 #40): `--document-title` overrides source title metadata on the CLI,
  makes HTML standalone and reaches PDF, HTML, Word and OpenDocument titles.
  `--body-class` appends classes in standalone or self-contained HTML and is ignored with a note elsewhere.
- Default ODT conversion uses Pandoc for OpenDocument when LibreOffice is missing.
  A failing DOCX build or LibreOffice conversion stops the route.
  Under the agent profile, ODT requires selecting one of the two writers and
  a supplied `-e` must name one engine once. The profile fixes the target before
  planning and checks numbered picture files derived from an explicit output.
- pdfmd turns a source into an output by a ROUTE: input reader (Pandoc for text formats, Calibre for e-books, batchocr for PDFs, the attached source for a pdfmd PDF), output writer (Pandoc writers; direct routes for HTML/Typst/`.qmd`; Office through LibreOffice; Calibre for e-book targets), and for PDFs an ENGINE chain. [docs]
- PDF engines: the TeX family (lualatex, xelatex, pdflatex, latexmk, tectonic), Typst, HTML engines (WeasyPrint, wkhtmltopdf, Prince, pagedjs-cli, browsers: Chrome/Chromium/Edge/Brave), LibreOffice, Calibre, ConTeXt, groff/pdfroff, the built-in inkmd (no Pandoc needed: the native tier) and the optional md2pdf library. `pdf-engine` takes an ORDERED list; the first that works wins; every failure is noted; `engine-fallback`, `fallback`, `missing` choose what happens next. [exists: registry] A named engine means that engine only.
  A Typst tool pin may name a renamed executable. For Pandoc PDF builds, pdfmd gives it a temporary canonical name.
  Groff and pdfroff discover templates for the Pandoc `ms` writer. An automatically
  selected outside project link reports `ms-template-link-outside` under the default
  link policy.
- The `OK` line names the engine and any fallback; `--strict` fails on WARNs; `--keep-aux`, `--dry-run`, `--verbose` (the exact Pandoc/engine command). [docs]
- Assembled Markdown with embedded metadata resolves Pandoc key aliases in each layer before merging (D78). For `--unpack`, `pdfmd-options.origin` records where the winning canonical key came from. [docs]
- The CLI accepts named `--input` and positional files and folders together in command-line order. A later positional run must reach the batch planner as inputs while preserving arguments already forwarded with Pandoc options. [docs]
- A relative Pandoc CLI input path uses the starting folder when its literal name exists there. Only `--epub-embed-font` also checks for a pattern match. Otherwise the build keeps its working-folder lookup. A forwarded path whose home cannot be resolved is passed to Pandoc as written. An unresolved transcript home is a pdfmd log error. [docs]
- Typst resource lookup probes regular-file status without opening candidates.
  A FIFO cannot block this lookup.
- Standalone Typst exports keep a relative picture path if it names the
  selected file beside the export. Otherwise use the selected absolute path
  and warn with `typst-export-picture`. Foreign drives still require copies.
  Extracted resources also need lasting copies on every platform. Only the
  active temporary extraction folder qualifies, never the unpacked folder.
- Windows Typst projects (`pdfmd_build.typst`) keep generated sources, managed
  font copies and foreign resources on the project drive. The child environment
  redirects temporary files for Pandoc, including the Office collection pass.
  Standalone exports stage copies privately until the final writer succeeds.
  Check all destinations before publishing. Never remove an already published
  copy, which another export may use.
  An uncited native list that the writer omits needs no bibliography or CSL copy.
  Under refusal it snapshots native bibliographies even on the same drive.
  Copies use the existing asset budget. Global ceilings also apply to inputs
  without Markdown front matter. A failed copy emits `typst-resource-copy`
  with advice. The direct compiler still uses the input's own project.
- Both report routes pass the managed font directory to Typst before project
  staging. The patch route warns with `typst-report-fonts` when it adds the directory.
- Missing glyphs (3.35.60, D291): the per-character font plan (pdfmd_unicode) is made from the source text, so a glyph a filter writes was invisible to it and the build's missing-glyph line rebuilt the WHOLE document in DejaVu Serif. Now the calculator's arrow is added to the planned text before the build (`pdfmd_calc.filter_characters`), and any other code point the first LuaLaTeX/XeLaTeX run reports missing that an installed font draws is added (`UNICODE_EXTRA`) for one more build (`extra_fallback_codes`, `fallback: word|char`, no document font of its own); the whole-document retry stays for what is still missing. Candidate order for such a glyph (3.35.62, D292; `plan_text(prefer=, prefer_codes=)`, `math_font_names`): the main font (it is asked for only because it lacks the glyph), the document's math font (its `mathfont:`, else every spelling of the partner in `MATH_COMPANIONS`, any pair of the table, nothing named for STIX in code), then the ranked `SYMBOLS` list and `BROAD`; the first INSTALLED font that draws the glyph wins, so a math font that is missing or lacks the glyph is passed over; the `--verbose` note names the font. Glyphs typed in the source keep the ranked list (not changed: open question whether they should try the math font first too). Raw TeX in text mode (`\geq`) cannot be wrapped, so it goes straight to the old whole-document retry (3.35.63, D291 (a)): the second build runs only when `filters_may_write` says a filter may have written the glyph (a document's own Lua filter, a `--lua-filter`/`--filter`/`-L`/`-F`/`--defaults` option, a CSV table, or the calculator arrow planned before the build). Not built: pdfLaTeX (Latin Modern draws the arrow itself). Typst and WeasyPrint use the same plan; without it they fall back silently (Libertinus Serif, DejaVu Sans). The note reads "lacks U+2265, which the document's text does not hold (a filter may have printed it); setting just those characters in <font>". Other pdfmd filters that print text the source does not hold (excerpts from another file) are not on the list, so a missing glyph there takes the whole-document retry, as before 3.35.60 (open: add them if it shows). `UNICODE_EXTRA` is cleared at the start of every conversion and after the retries, so a batch or a report build in the same process does not inherit a glyph.
- Typst PDF builds probe `typst fonts` once per executable and search configuration for the automatic main font (D270). If STIX Two Text is unavailable, select bundled Libertinus Serif and emit `typst-font-fallback` once as a note. Other engines keep their system checks and warnings.
- Windows PATH lookup skips unlaunchable bare files with `tool-path-unusable`, checking the same folder for an executable before moving on.
- Pandoc template and partial text uses LF before editing, so the Typst page-number override also matches Windows CRLF output.
- Typst vs LaTeX parity is a standing goal: Typst takes LaTeX's line pitch by default (3.33.73; `typst-line-spacing: latex|pandoc`, default latex); tables, indent, page numbers, margins and metadata are mirrored where possible. [exists]
- Standard input uses the same default-output selection as a file. The
  selected formats use the `stdin` basename when `-o` is omitted.
- A relative defaults path in a short-option group uses Pandoc's working
  directory. Shared defaults lookups follow the selected Pandoc's suffix rule.
  A YAML sibling chosen over the extensionless file produces one
  `pandoc-defaults-suffix` note naming the selected file.
- CSS translation with `--css-scope all` resolves stylesheet paths
  from Pandoc defaults against Pandoc's working directory.
- Pictures: `--crop` and `--to png|svg|jpg|tiff|eps|ps` (several formats in one run `--to png,pdf`), cropped to the page ink (Ghostscript bbox + pypdf boxes; the PDF stays vector), a folder `NAME/001.png` for several pages (`page-folder`), `image-dpi`, `image-quality` (1–100 in both setup editors), `image-background`. [exists: lib/pdfmd_crop; docs]
  An explicit target list for an existing PDF still goes through standalone
  export when normalisation leaves one target. An unchanged PDF-only export
  reports `crop-already-pdf` as an error.

The rst image pre-check resolves an absolute target into the verified resource
folders before testing whether it is a file. The size-budget pass reports an
oversized output as `output-large`.

## 2. Engine chain and fallback [exists; behaviour: docs/entries]
- The default PDF engine follows the shared option layers: front matter, linked metadata, folder configuration, per-install configuration, global metadata, user configuration. Document and metadata layers still accept the legacy bare engine keys.
- Engine selection treats a non-mapping `pdfmd-options` value in linked metadata as empty. A legacy top-level engine key or a lower layer still supplies its usual default. [docs]
- TeX repairs count under `--strict` in both report routes and in batch workers. A startup cache repair counts only for output made by a LaTeX-family engine.
- Typst version probes are cached by the absolute path of the active executable, including when a document's tool paths change which one is found.
- The native Markdown renderer removes the callout marker and keeps the
  title as quote text, including leading inline code.
- Default order and mirroring: the chain mirrors an earlier successful engine recorded in the build record or in the PDF's Producer/Creator; document errors are classed by TeX cause (missing package, unusable TeX, file-line error, Typst source error); an engine-independent error (missing bibliography, bad YAML, unknown CSL) should stop the chain at once instead of trying eight engines (N123: owed). `engine-fallback on|missing|off|auto` (default auto). A `.tex` build that stops no longer retries through Pandoc. Five choices of the fallback agent were approved as built (D25): mirroring moves the engine to the front; an unrecognised failure counts as the engine's and falls through; all matching records failed -> nothing mirrored; under `off` a too-old Typst is still skipped; no mtime check on a stale record.
- An unrecognisable HTML saved from a website renders badly in WeasyPrint WITHOUT failing, so no fallback happens; proposed (not built): more signals that pick a browser first (a saved-page signature, remote stylesheets, CSS grid/custom properties, fixed/sticky, `@media screen` only), each a setting, plus `--html-kind document|site|auto`. [entry 3do]
- Slow-engine facts (measured): XeLaTeX built one chemistry document about 4.7 times faster than LuaLaTeX in an outside review, but a first LuaLaTeX run builds the font cache (measure warm first). TODO "Engine speed": measure warm, decide on numbers. Skipping engines that would fail for the same cause saves whole passes (needs the cause classifier: built 3.30.31).
- Paper: `papersize`/`--paper` words (`a4,landscape`, `letter`) are translated per engine (LaTeX class options only a4 a5 b5 letter legal executive, others via `geometry`; Typst `flipped: true`; WeasyPrint `@page size`); Calibre, Typst and WeasyPrint used to ignore or mishandle it (fixed 3.30.42). `--no-auto papersize` switches the logic off.

## 3. Office, Calibre, e-books, slides

A Pandoc defaults lookup timeout in Office preflight emits
`office-defaults-timeout` and recommends a local defaults file. A suffix probe
or other optional check keeps its fallback. A timeout that prevents the reference
document check still stops the build.

The Office filter validates profile fields inside the protected load and reports
the result through its build report. An unusable file leaves the built-in profile
in effect. A configured fallback is announced after the filter validates it.
An empty Lua error still means the load failed. A directly configured
missing profile stops the build with ways to correct or bypass its selection.
- The Office filter receives the generated kit header before discovered preamble text (D241).
  The Office route uses the LaTeX kit header builder to settle the discovered text.
  A trailing comment retains a rewritten declaration's original spelling. The profile helper
  also includes exact multi-line spellings for literal matches.
  Each settlement read follows `header-max-kib`, using the smallest valid global limit.
  This ceiling governs inspection. Discovered files used without a kit go straight to the
  profile input.
  Above the limit, the profile copies the original regular file in chunks bounded by
  the inspected size plus one byte in total. The copy checks identity and timestamps
  on the opened file and discards changed text with `office-kit-preamble-changed`. A clash that stops settlement
  leaves all discovered text in place. Each cause emits its own `office-kit-preamble-unsettled` note. The Office copy
  reports a superseded mode as `office-kit-preamble-mode-conflict` and invalid UTF-8
  encountered during settlement as `office-kit-preamble-invalid-utf8`.
  `--no-auto preamble` skips discovery and keeps the selected kit's header.
- Cropped Word and ODT exports use the build's resolved metadata for crop
  and output planning, including metadata selected by the document class.
- Batch metadata lookup caches each resolved source path with its case
  preserved, so case-distinct files can select different presentation styles.
- Archive finishing requires a successful final writer that produced the archive. A failed or incomplete collect pass leaves an earlier Office archive alone.
- Non-PDF writer lists are per output, via `converters:` or `--converter`.
  The list replaces that format's default. Registered converter cards are opt-in
  and can use Pandoc intermediates. Lists advance for a missing tool or a declared
  retryable failure. The automatic OpenDocument route also stops on a real error.
  New engine cards are opt-in for PDF and non-PDF outputs, with a once-only
  doctor note. The bundled wordcraft-cli PDF route keeps its existing place.
  See container.md for the engine roles.
  and can use Pandoc intermediates. See container.md for the engine roles.
- Office (docx/odt/pptx through Pandoc, with reference documents discovered or named; LibreOffice for PDFs and conversions): `soffice-timeout` (300 s; 0 = never run soffice; negative requests no limit; project values are bounded by the user ceiling), `soffice-path`, `odt.engine`; LibreOffice crashes under the Codex sandbox, so pdfmd treats it as not installed there (the test/night config). A Word running head from metadata (D59/D100) is built; metadata interpolated into XML replacements escapes both attribute quote characters as well as XML markup. Real LibreOffice checks are gate-only (outside the sandbox).
- The DOCX-to-PDF bridge forwards Pandoc options to its DOCX writer. Explicit citeproc runs between
  the citation filters, at the same point as automatically selected citeproc.
- Calibre (`-e calibre`, e-book targets azw3/mobi/kepub/…): Pandoc stays the Markdown reader (math, citations, filters) and writes EPUB/HTML; Calibre makes what Pandoc cannot; Calibre reads `.md` itself only when there is no Pandoc (no math). fb2 stays Pandoc. `--install calibre` (system package manager default, else a checked download). A Calibre 9.16 outline fix and its CI workflow exist. [entry]
- Slides: `-p` = Beamer; `slide-notes: off|show|only` (maps to Beamer's `notes=` through a header, NEVER `-V classoption=notes=`, which REPLACES a deck's own classoption); reveal.js route, pptx slides and Quarto's slide formats are a LOW-PRIORITY INVESTIGATE-FIRST group (spike with measured facts, then the author decides). reveal.js would be an alternative writer for the same Markdown (`--to revealjs`, `--install revealjs`, PDF via a browser's print route). [entry]

## 4. Diagrams, SVG, images

PDF restore rewrites renamed picture destinations relative to each Markdown
part, including reference definitions. Build budget scans apply folder containment
to reference definitions before checking image sizes. The smallest enabled
global limit supplies each budget by default.
- Diagram fences (mermaid, d2, dot, graphviz, plus `smiles` blocks) are drawn by the tool that reads the language; tools run under `diagram-timeout` (120 s default; 0 draws nothing; negative = no limit when permitted by the user ceiling; a stopped tool leaves the fence as code with a WARN naming the setting and is not tried again in the build; the Word/ODT route runs Pandoc twice, so a hung tool costs the limit twice). PlantUML: NOT now (a second Java). [exists; entry 3en] The LibreOffice SVG adapter for diagrams uses the diagram timeout.
- ONE SVG chain for diagrams and SVG images (D101): the existing converters first (rsvg-convert, inkscape, cairosvg), then Typst (vector PDF for LaTeX, PNG for Word), then resvg (fetched by `pdfmd --install diagram:resvg`, SHA-256 checked); `--doctor` lists the chain and a WARN names what would draw a diagram when nothing can. [entry]
  A cached PNG remains usable when its sidecar cannot be updated.
- Chemistry pictures: SMILES blocks (RDKit engine built; chemfig/mol2chemfig and Indigo engines NOT built; `cache.smiles` off by default; palette colour|bw). See the roadmap decision "built, moved or kept" (D151 lists chemistry as a move-out candidate).
  The SMILES interpreter and working directory, the PDF-image cache and the Office profile path are passed as writer variables. Use the documented route options in the document.
- Terminal view (`--view`, `--to ansi`): a pager and ANSI writer with linear maths; limits: spanning table cells, stacked maths (levels b/c), code highlighting, the vendored inkmd parser's quote-after-list bug (fix upstream then re-vendor; never edit `lib/pdfmd_inkmd` by hand). Images in the terminal via the kitty graphics protocol: decided "yes, after the queue", but FIRST a spike of Unicode placeholders in Ghostty (they survive a pager); if they fail, no pager for documents with drawn images. [entry 3dm/D84]

## 5. Pictures and the derivatives step (3dv)
- Direct Typst, HTML and Quarto PDFs use the shared shrink step after any crop and before export.
- `--as-html` and `--to` select the same setting. The last switch decides the targets, and each writer subprocess receives its assigned target. [docs]
- When keeping the PDF, `--no-rewrite` chooses a stem free of existing PDF and same-stem companion names.
- Both report routes check the PDF and its same-stem companions before opening a transcript.
- Built (3.31.20-28, 3.34.20+): `pdfmd --crop FILE.pdf` and `--crop` on a Markdown build (builds the PDF, crops it, converts); `--to a,b` for picture formats from one PDF build; `--to png,docx,tex` (a run per non-picture format); `NAME/001.png` folders (`--no-page-folder` for `NAME-001.png`); `crop` is also a setting (`crop`, `crop-pad`, `crop-page`, `crop-ignore-bottom`), exports cropped Word/OpenDocument pages (3.34.89), `--crop` is refused for targets that are not PDF, a picture format (png, jpg, tiff, eps, ps, svg, webp) or, cropped, Word/OpenDocument pages (a crop is a PDF page box; `PICTURE_FORMATS` in lib/pdfmd_output; audit 2026-12-02 slice 3dv). pypdf and a measurement renderer are needed; a failed PNG decode lets the next renderer try. [exists; docs]
- NOT built: layouts `long` (pages stacked into one tall page, any engine: pypdf stacking; a seamless tall page via Typst `height: auto` or LaTeX to 16383 pt) and `grid` (fewest cols*W + rows*H), with gap/background, with and without `--crop`; a fallback chain for picture tools (gs -> mutool -> pdftocairo -> pdftoppm -> sips) with a tool-path setting; (BUILT since: `--image-background COLOUR` for any format, WebP, and `page-numbers`/`--page-numbers`/`--no-page-numbers` for a Markdown crop; CHANGELOG, docs/reference.md; audit 2026-12-01); (BUILT: bottom-strip ignoring as `crop-ignore-bottom` / `--crop-ignore-bottom PT`).
- [PDF tool installers](install.md#pdf-tools-3dv) cover Ghostscript, MuPDF, Poppler, qpdf and pikepdf.

## 6. Quarto (NOT built beyond the whole-file route)
- Today a `.qmd` is handed WHOLE to the Quarto CLI (an explicit route). Designed (3bs) with the trust model of 3bt, still UNBUILT (3bs itself lists decisions still needed; D173 now decides the trust side): Quarto ISLANDS and STREAMS: Pandoc finds `{=quarto}` / `{=quarto-NAME}` raw blocks and inlines; one synthetic `.qmd` per stream, sentinel paragraphs between blocks, executed with `quarto render --to markdown`, results spliced back by a Lua filter; `.qmd` files auto-wrap their chunks; tiers of compatibility (front-matter lift first, cell styling, cross-references `@fig-x`, callouts, shortcodes, content-visible; projects, websites, revealjs, publish are NOT supported). Quarto stays OPTIONAL (`pdfmd --install quarto`, pinned, no admin; it bundles its own Pandoc/Typst/Deno but not R/Python/Jupyter; pdfmd must use its own Pandoc for stage 2). The author's own `html2qmd` tool is to be embedded once the pipeline exists.
- Safety (APPROVED model, see security.md): execution is opt-in and loud; `quarto: ask|on|off` only in the USER's config, trusted folders, neutral placeholders where nothing ran, `--no-execute`.

## 7. Open work
Engine speed policy (measure warm); stop the chain for engine-independent errors; more HTML-saved-page signals; Typst parity leftovers (font fallback, title pitch, spacing; missing optional Lua filters fall back with a warning), CSS `@page`/body translation for non-HTML writers (`css-scope: all`, partly built: `css-scope`, `css` keys exist; v1 subset), MathJax for non-STIX fonts (tall brackets), reveal.js/pptx investigation, kitty images, Quarto, derivatives layouts (section 5), chemistry engines, `pdfmd --install` for PDF tools, mixed-format parts (docx/tex/odt/html/pdf parts inside one `parts: auto` build: `parts-formats:` list, WARN per lossy conversion; motivating case a ten-author term paper), a `--to ansi` code highlighter.

## 8. Decisions pending
1. Quarto: build inside the core, build as a code-running kit, or do not build (decision E; the trust design B comes first). Recommendation: do not start until security.md is settled; if built, as a kit.
2. Chemistry engines: ANSWERED 2026-12-01 (D174): RDKit, chemfig and Indigo ALL move to one chemistry kit once the kit container exists (RDKit is only a thin launcher today); nothing moved yet.
3. reveal.js/pptx/Quarto slide formats: investigate-first group; recommendation: one measured spike (reveal.js print-to-PDF through a browser engine) before any code.
4. The derivatives step vs today's per-option crop: whether `layout: long|grid` is wanted at all. Recommendation: build `long` only if the author uses it.
5. Making `measure` the default width estimator at 4.0 (tables.md).
6. wordcraft-cli (D171/D172, 2026-12-01): ANSWERED in principle: a fallback engine like Calibre, AFTER LibreOffice and adjustable; direct md is a loud fallback only when Pandoc is missing; its other formats may be conversion engines; measured (D171 RESULTS; 223 MB, 0.3 s against 5.5 s); alpha. OPEN IDEA N165: move the fallback chain and its engines (soffice, calibre, wordcraft) into engine kits, since each needs its own dependencies and not every user wants every output (only TeX, only Typst, only HTML); a design question for decisions C and E.
7. N164 (idea, 2026-12-01): route stdin `-` and http(s) URLs to batchocr 1.3.8 (it reads both; pdfmd needs a PDF path today): after Track 1; four questions in the entry.

## 9. Rules not to re-ask
An explicit engine word means that engine only (`-e calibre`); defaults that change existing output wait for 4.0 (coloured links, line-pitch flips); Rust/Go rewrites are not planned (build time is Pandoc and TeX; the orchestrator costs about 0.2 s start plus 0.4 s of its own work); no PlantUML now; fb2 stays Pandoc; no Colophon-only build; `pdfmd` never runs a document's code without the trust design.

## 10. Documentation coverage (2026-11-30)
Routes are spread over README (install, engines, Office, Calibre), reference.md (HTML engine tables, `--to` forms, crop) and `--help` topics (16 topics, `--help all` is about 20,000 tokens: too big for a small model). A one-page "which route do I get" table does not exist (docs-and-4.0.md).

## 11. Old items awaiting reproduction on main, and other entries behind this file (2026-11-30)
- 3gd: with Pandoc 3.1.3 (the supported floor) and Typst 0.15 a cited citeproc Typst PDF fails ("expected function, found content" at `#emph[378](6552)`); locally `test_engine_filters` has 3 failures and 1 error with 3.1.3 (defaults `${.}`, bibliography pitch, Typst font fallback, title pitch) while CI's 3.1.3 job passes them. NOT regressions. CHECKED 2026-12-14 on 3.35.56 (Pandoc 3.1.3, Typst 0.15.1): the cited citeproc Typst PDF builds (3.33.312 escapes the delimiter after an inline call), and `test_engine_filters` has one failure left, `CommandLine.test_export_keeps_relative_names_for_the_same_file` (added in 3.35.31, which says Pandoc 3.1.3 was unverified): 3.1.3's Typst writer leaves `my%20logo.png` as written, so the standalone `.typ` export names a file that does not exist (the PDF build is fine). This was a REGRESSION of 3.35.31 on the supported floor, FIXED in 3.35.57: `typst_path.lua` asks the Typst writer in use once whether it decodes `%XX` in a picture name (3.13 does, 3.1.3 does not) and, for an export, decodes the name itself when the writer does not, so both Pandocs write the same name. The `linux-pandoc` 3.1.3 CI job installs no Typst, so the Typst test classes skip there; the two tests added with the fix (`TypstExport.test_export_names_come_out_decoded_with_every_pandoc`, `...keeps_a_literal_percent_in_an_absolute_name`) need only Pandoc.
- 3fg (2026-11-08, recorded "not coded", built since): raw-TeX inputs (a path inside an `\input`-ed .tex must resolve relative to THAT file: only the main document's folder is on TEXINPUTS; add the folder of every `\input` target or a `texresources:` list), `pdfmd file.tex` for a fragment that needs the project preamble (wrap it in the discovered preamble or give a clear message; never end in a raw LaTeX error), `--from md` meaning "treat as Markdown whatever the extension", `--crop` as a build MODE (built 3.34.20), and a bug where a `.md` consisting of one multi-line raw `\labplot` command failed "Paragraph ended before ... was complete". The rule from the author: all of it must WORK, not error. CHECKED 2026-12-14 on 3.35.56: built are the fragment with the project preamble and its message (3.34.19), `--from md` on a `.tex` (3.34.19), the multi-line raw command (3.34.19; a three-line `\labplot{..}{..}{..}` builds), `--crop` as a mode (3.34.20, README) and the folder of an `\input`-ed file for the commands pdfmd recognises (3.34.37, D125: `\input`, `\includegraphics`, `\pgfplotstableread`, `csvreader` and others, searched before the main folder). BUILT 3.35.59 (D291, the author chose the list over a TEXINPUTS append): a path read by a macro of the author's own (`\\labplot{uvvis.csv}` as a wrapper around `\\pgfplotstableread`, in a `parts/fig.tex` that is `\\input`-ed) is found through `pdfmd-options.tex-resources`, a list of folders put on TEXINPUTS (Tectonic: `-Zsearch-path`) AFTER the document's folder and TeX's default path, so nothing that resolves today changes and there is no order clash with D125 (the recognised commands keep the included file's folder first). Code: `tex_resource_folders`, `register_tex_resources` (called by `convert_one`), `tex_search_env` and `tex_resources_env` (the `.tex` route) in lib/pdfmd_tex/inputs.py. The list is read like `preamble` (`pdfmd_assemble.named`: nearest list replaces, `+` appends, relative entries start beside the naming file); a document or project entry must stay inside its file's folder unless the tool-paths permission or folder trust allows it (the rule of `pdfmd-header-file-N`, security.md), WARN `tex-resources-path`; a missing folder is the WARN `tex-resources-missing`; the `--json` result reports the folders under `defaults`. Not done: a `--check` finding for a macro path that no folder reaches.
- D33 (multi-path builds): when two inputs would write the SAME output, ONE is built chosen by source-likeness (Markdown > other text markup > HTML > office/e-book), the rest are skipped and named in a NOTE (never refuse). The whole skipping logic (non-inputs, earlier outputs, same-output clashes) is heuristic; D84 #2 says: replace the guesses by a RECORD of what pdfmd wrote when the build record is worked on (no TODO line).
- D51 (shrinking and metadata, 2026-11-12): lossless PDF shrinking is ON by default (`shrink: true`, object streams + recompression; `shrink-timeout` 120 s); project options only tighten the user ceiling by default; invalid or non-finite values use the default; pikepdf runs its rewrite and page-count checks in a process under that timeout and marks its count line separately from provider output; the measured `%PDF-1.3` header after pypdf was FIXED later (finding F2, CHANGELOG: all five finishing paths copy the reader's header); the optional target PDF version that cuts features beyond it (off by default) is still only a wish; bibliography autofind and a shared Lua filter named in a metadata file's `pdfmd-options` are in citations.md / kits.md.
- 3cl (mixed-format parts): see section 7 (a `parts-formats:` list, WARN per lossy conversion, a docx/tex/odt/html/pdf part converted at build time and spliced in filename order).
- 3am/3ao (HTML math through WeasyPrint): MathJax is PRIMARY (a CSS fix: `mjx-c{margin-top:-0.29em}`, overflow-hidden stretchy bars and under-structures, the vertical rule dropped by 3ao; measured against Chromium and LaTeX within 0.5 pt), KaTeX per-formula fallback, then plain text. Open: the non-STIX fonts' tall brackets (TODO "CSS: MathJax for the non-STIX fonts").

<!-- proposed: html-kind no-execute parts-formats -->

A direct TeX fragment reports an unreadable project or explicit header as a build failure.
Nested TeX references prefer the included file's folder, then the document and build folders. Under a path
containing `%`, the resolver keeps a working relative lookup or stages the selected project-local file
under a temporary TeX-safe path when it must rewrite the reference. [3.34.295]
The natbib and biblatex PDF route uses the same resolved page-number policy as other LaTeX builds
when writing its intermediate source. [3.34.296]
The nested TeX resolver recognises closed Markdown raw TeX fences with a matching delimiter at least
as long as the opening fence. Ordinary code, HTML comments and unclosed fences stay masked. [3.34.333]
Watch pins a chosen document for section selectors without rewriting option values.
