# Design: citations, bibliographies and excerpts (draft 1, public-safe body)
True as of pdfmd 3.35.88 (2026-12-23, open work checked against the code; sections 1 to 4 not all re-checked).
True as of pdfmd 3.35.58 (2026-12-14, CSL style dropped by Pandoc before 3.1.10 warns).
True as of pdfmd 3.35.49 (2026-12-14, Scope outside bibliography warnings to one build).
True as of pdfmd 3.35.48 (2026-12-14, Convert inline references only for native LaTeX).
True as of pdfmd 3.35.42 (2026-12-14, Verify LaTeX-safe bibliography copies).
True as of pdfmd 3.35.40 (2026-12-14, Pin checked bibliography reads and Windows Typst copies).
True as of pdfmd 3.35.39 (2026-12-14, Strip the Windows Typst root only once).
True as of pdfmd 3.35.29 (2026-12-13, Skip unused native Typst bibliography copies).
True as of pdfmd 3.35.26 (2026-12-13, Check late native bibliographies on the project drive).
True as of pdfmd 3.35.25 (2026-12-13, Verify cached bibliography winners before admission).
True as of pdfmd 3.35.23 (2026-12-13, Read the checked bibliography path).
True as of pdfmd 3.35.21 (2026-12-13, Windows Typst project drives).
True as of pdfmd 3.35.2 (2026-12-13, Windows Typst source paths).
True as of pdfmd 3.34.643 (2026-12-08, Windows Lua cache path fallback).
True as of pdfmd 3.34.616 (2026-12-08, LaTeX cache child fallback).
True as of pdfmd 3.34.411 (2026-12-03; command-line CSL override of Pandoc defaults).
True as of pdfmd 3.34.347 (2026-12-03; defaults path expansion checked with Pandoc 3.13 and 3.1.3).
True as of pdfmd 3.34.336 (2026-12-03).
True as of pdfmd 3.34.278 (2026-12-01; fact-parity audit that day). Re-check: names, files and versions against the checkout (the maintainer's script).
Marks: [exists] found in the checkout by that script; [docs] documented (README, docs/reference.md, the `--setup` registry); [entry] only in an old entry, never re-checked.
History: the maintainer's notes (ids 3bo, 3fq, 3fr, 3fs, 3fp, 3gc, D52/D53, D60/D61, D79 to D83, D103, D107, D290,
Q74/Q75, Q82, N123 #3). The excerpts design that is not built yet is written out in section 5; the built part is in the code,
sections 1 to 4, README.md and docs/reference.md.

## 1. Current truth (one screen)
- On Windows the native Typst filter stages files on another drive or share after
  lookup. The build retains the names and digests of admitted cache files so a late filter
  cannot reintroduce a refused outside bibliography, even on the same drive. Under refusal Typst reads a snapshot of the verified
  file. PDF copies are temporary.
  Standalone exports need persistent copies alongside the output.
- The native filter decides whether to keep the bibliography after visiting
  citations and before resolving or staging either the bibliography or CSL.
- LaTeX-safe bibliography copies preserve the original bytes and reject links or
  conflicting contents at the cache name.
- The native Typst filter converts bibliography and CSL names after lookup. Repeated separators after a drive letter collapse before checking. Windows paths lose exactly one drive or UNC share and use forward slashes. Citeproc, BibTeX and Biber still receive filesystem paths.
- Citations are Pandoc's: citeproc with a CSL style; pdfmd adds layers around it: where bibliographies come from (`bibliography`/`references` ADD UP across layers, clashes WARN), an automatic `.bib` search, key aliases, a shorthand for page-only citations (`pagecite`), formatted full entries in place (`fullcite`), and `excerpts` (records of passages in source PDFs, cited by marker). [docs]
- CSL discovery respects the metadata keys retained across Pandoc defaults files and their parent defaults.
  pdfmd's defaults lookup expands `${.}` in top-level scalar paths. Both Pandoc and pdfmd retain the literal text in the `metadata:` mapping.
  When an explicit `--csl` replaces a defaults-file style, pdfmd applies the selected path to the Pandoc document before citeproc.
- Everything that rewrites a citation runs BEFORE citeproc: a pdfmd-owned filter slot exists for that (`lua-filter-before-citeproc`, a layered list key). [exists]
- The build never prints a passage or a note from an excerpt record: markers become ordinary citations; passages stay in `excerpts.json`. [docs]
- Settings (defaults in the registry): `bibliography-indent` (1.5em; 0 none; the apa kit sets 0.5in), `bibliography-line-spacing` (default `off`: each writer keeps its own spacing; `style` applies the CSL style's `line-spacing`; if it and `csl.spacing` differ, one WARN names both and the setting wins), `csl-fallback`, `attach-bibliography`, `attach-csl`, `metadata-parents` (default 1), `citation-aliases`, `fullcite-list: rest|all|none`, `pagecite` + `pagecite-terms`, `excerpt-prefix` (default `x`), `excerpt-repeat`, `excerpt-page-terms`, `excerpt-quote-min-words` (3), `excerpt-overlap-words` (6), `numbered-references`. [exists: registry]

## 2. Bibliography sources and layers [exists; behaviour: docs/entries]
- Assembled and attached source accumulate inline references from the metadata
  they fold in, using the build's ordering and duplicate-key resolution.
- Builds publish merged metadata to the shared cache atomically so parallel citeproc runs see whole YAML files.
  On Windows, if Lua cannot open a merged YAML or pagecite JSON cache path, Pandoc
  temporarily enters the cache directory and Lua opens the ASCII hash filename.
- Pandoc merges `bibliography:` and `references:` inside one layer (a key in both: `references:` wins silently). pdfmd passes layers as separate metadata files, so before D61 a nearer layer's `bibliography:` REPLACED a farther one and a layer's `.bib` was dropped silently. Now every layer's sources ADD UP. Precedence on a clashing key, highest first: command-line bibliography flags > explicitly selected `-y` files (including a folder's `.pdfmd/metadata.yaml`) > the document's front-matter `references:` > its `bibliography:` > the document's metadata files (`references:` then `bibliography:`) > down the layers (document's `metadata/`, parents' `metadata/` per `metadata-parents`, folder layers, the global setup). Explicit `-y` files compete in their selected order under `--metadata-precedence`, regardless of metadata class. EVERY clash WARNs (key, winner, loser). `-V references=` is not a citation source.
- Automatic `.bib` search (auto kind `bib`; `--no-auto bib`): runs when no `bibliography:`/`references:` is set and the text cites, and ALSO when some cited keys are in none of the given files (then the candidates are searched for the MISSING keys and the files that hold them are added; one search per build, a key in no file stays missing = Pandoc's own warning). Candidates: BibTeX-family files directly in the document's, accessory and metadata folders only (D83: the rule is fine as built; revisit only when a real document shows a pitfall). [entry]
- Key aliases (`citation-aliases: {short: existing-key}`, built; entry 3bo asked for it): a pre-citeproc step rewrites citation ids so `@crc` resolves to `crc97` without renaming keys. No `.bib`-level alias works with citeproc (`ids={}` is ignored, `@alias` entries print "n.d."). [exists: lib/pdfmd_cite/aliases.py]
- Discovery and merging anchor unresolved bibliography names to the first resource
  folder. A namesake in the invocation folder cannot supply clash winners.
- The user config can refuse bibliography files resolved outside the primary document folder.
  The default allows them and warns about raw TeX in outside BibTeX preambles. [D207 #5]
  Repeated uses of the same path share a warning within one build. Each document
  in a batch gets its own warning even when a worker handles several documents.
- Only the native LaTeX route converts inline references to a cached `.bib` for
  BibTeX or Biber. Other routes keep the entries in Pandoc metadata even when
  the document selects `citation-engine: natbib` or `biblatex`.
- Native LaTeX bibliography paths keep literal underscores. A resolved path containing TeX syntax such as `%`
  is represented by a byte-for-byte copy in the bibliography cache, which survives a standalone LaTeX export.
  Unresolved names retain Pandoc's escaping. The user can set `tex-safe-cache-dir` for these cached copies.
  If its `bibliography/` child cannot serve as a folder, the copy uses the usual cache with a note.
  The outside-bibliography policy applies to excerpt and check readers as well as builds.
  On Pandoc 3.1.3 an explicit CSL override needs a literal citeproc flag in the
  command when the defaults supply both citeproc and a style.
  [docs; 3.34.292, 3.34.385]
- `--bibliography` and other Pandoc long options that are a unique prefix of one of pdfmd's own flags are registered as exact pass-throughs (D82: keeps argparse abbreviations, forwards to Pandoc); a guard test fails when a new pdfmd flag swallows a Pandoc option. `--bibliography-indent` returned after this. [entry]
- LIMIT of old Pandoc (D290, built 3.35.58): Pandoc before 3.1.10 (changelog: "Typst template: Support csl (#9186)"; its 3.1.3 template has only `bibliographystyle`) writes a native Typst bibliography (`--no-citeproc`) with no `#set bibliography(style: ...)`, so a `csl:` style is dropped silently by Pandoc. pdfmd cannot add the line, so `warn_csl_dropped` (lib/pdfmd_bibliography; called from `typst_filter_args`) writes the WARN `typst-csl-old-pandoc` once per build and style when the Pandoc in use is older than `CSL_TYPST_PANDOC`, no `--citeproc` and no `--template` is in the command, the document cites and a style is selected. The boundary is from Pandoc's changelog and the two local Pandocs (3.1.3 writes no line, 3.13 does); 3.1.4 to 3.1.9 were not run. A template given by a defaults file is not seen, and citations that appear only through `nocite` do not trigger it. [exists: test_bibliography_layers CslOldPandoc]
- CSL: remote styles are cached (30-day refresh); a pinned/attached style travels with `attach-csl`; the CSL `line-spacing` can be applied to the bibliography in LaTeX, Typst, Word and HTML (built 3.33.327, then the DEFAULT was reversed to `off`; `bibliography-line-spacing: style` opts in). [docs]
- Builds and source checks discover bibliographies for alias targets when citeproc is explicitly requested, even with automatic citeproc off.
- A native Typst build with `--no-citeproc` resolves bibliography paths from metadata files and parent layers (3.33.296;
  tests/test_bibliography_layers.py).
- Numbered-source detection also masks delimiter-based `\verb` examples as raw TeX.

## 3. fullcite and pagecite
- `fullcite`: `[@KEY]{.fullcite}` / `::: fullcite` places one formatted reference from citeproc's refs div; the old `[[fullcite:KEY]]` stays accepted (reserved by the wikilink pass). `fullcite-list: rest` (default: placed entries leave the list) | `all` (keep the true References section) | `none` (the old filter behaviour). Hanging indent via `bibliography-indent`. An annotated-bibliography use case drove it. [docs; built 3.33.228-229]
  The LibreOffice PDF bridge scans both the scaffold and parts before and after citeproc.
  In the HTML family, the citation anchor stays with a retained list entry or moves to the first placed copy
  in document order. The placement pass preserves authored span and div attributes. [3.34.336]
- `pagecite`: a bare `[p. 569]` / `[pp. 567, 569--570]` after a citation in the same paragraph stands for that source. DEFAULT OFF (a default that rewrites existing "[p. 12]" text would be a silent behaviour change, D80 R2). Modes `auto | style | page | drop | off`: `auto` picks by the CSL's citation-format (author-date: page only "(p. 569)"; note styles: a real citation, `ibid`; numeric: a real citation with its locator per claim, "[1, p. 569]"); `drop` removes the markers for styles that print no pages. The collapsed numeric form (one citation moved to the end of a run) is NOT built (opt-in `pagecite-merge` idea). Runs before citeproc. [docs; tests/test_pagecite.py]
  Escape protection leaves link and image destinations for the reader to parse.

## 4. Excerpts (lib/pdfmd_excerpts; tests/test_excerpts.py) [exists; behaviour: docs/entries]
Purpose: bind a passage or a box in a source PDF to a place in a Markdown draft, print the locator as a normal citation, and check the prose against the record.
- File: ONE `excerpts.json` per project (beside the project's metadata or in `metadata/`), canonical writing (one record per line, sorted, fixed key order) for git; `next-id` stored so an id is never reused; a record has pieces (`parts`: page, boxes, text), a source (matched to a bibliography key by DOI, `file` field, name similarity, then by asking), a page MAP per source (cover pages, roman front matter, supplements: PDF page labels are wrong or absent in most real files), kind `text|area|remark`, notes, `quoting:`. Records can be valid with no text and no box (a pointer: a page and a word), or have no source (a remark). Coordinates: PDF default user space, points, `[x0,y0,x1,y1]`, page 1-based; no character ranges. The build never opens a source PDF.
  Automatic lookup includes the folder with `inherit: false` and ends there.
- Markers: short `[@x:41]` and long `[@smith2020#41]` (readable: the key is checked against the record). Both `:` and
  `#` are read in both forms; pdfmd writes these two. The prefix `x` is the setting `excerpt-prefix` (one word of
  letters, digits, `-` or `_`; not a cross-reference prefix `fig`, `tbl`, `eq`, `sec`, `lst`). A key the bibliography
  really holds (`smith:2019`, `x:41`) is that source and wins, with a WARN when the excerpt reading is also possible.
  Merging: excerpts of one source in one bracket merge locators; a typed locator wins; pandoc-crossref prefixes
  (`@fig:x`) are never excerpt markers.
- Nothing verbatim leaves in any output: no hidden text, annotation, metadata or title attribute; `--bundle all` skips `excerpts.json`; build records and WARN lines carry ids and pages only; a canary-string test across every writer. ONE kind of build (no Colophon-only build). A jump from the render pane needs a cache side file, which is not built
  (section 5).
- Checks (`pdfmd --excerpts check`, also `--check`): unknown id, never cited, key missing from the bibliography, source hash changed (boxes may be wrong), typed locator differs, a quotation next to a marker whose words are not in the record (whitespace-insensitive; `...`/`[...]` are gaps; bracketed insertions skipped), key mismatch in the long marker, overlap (prose outside quotation marks sharing N words in a row with a cited excerpt: `excerpt-overlap-words`). Hash and box checks only in the explicit check command.
- Commands: `pdfmd --excerpts ACTION` (a flag, like `--serve`): `add`, `list`, `show`, `check`, `export` (review sheet), `detach` (markers -> plain citations; also what `--merge` and the attached source use), `import FILE.pdf --key KEY` (highlights saved in a PDF; Skim notes: `skim.py`). `remove` refuses a cited record without `--detach` or `--force`; so does the API.
  Location and removal scans include discovered metadata. Detachment during removal requires
  the author to edit external metadata citations first, since those files can be shared.
  Removal with detachment saves the record last under the record lock and restores any
  Markdown replacements if a write fails.
  The text scanner protects fenced code inside block quotes and list items during
  location scans, repairs and detachment. An ordered list must start at 1 to interrupt a paragraph.
  Detachment quotes changed front-matter scalars as YAML and keeps surrounding
  comments, anchors and structural metadata.
- Attach/bundle: an explicit PDF bundle keeps markers and stores `excerpts.json` separately; `--attach-source private` or `--keep-comments-in excerpts` lets passages travel (a NOTE says so); `--strip-comments` strips them. Stripped bundles identify inactive records by
  their JSON format marker regardless of the filename, and omit private record files and PDFs
  that carry them from assembled Markdown's embedded file blocks. Restore redirects an explicit folder
  record path to the restored copy, including when the PDF supplies recovered pictures. An existing
  folder config that points at another record is preserved and the restored draft names its copy in front matter. Test fixtures are SYNTHETIC: no sentence of a graded paper or a copyrighted source is ever committed.

## 5. Open work

### Colophon's Source pane for excerpts

Not built. The pdfmd side is built (sections 1 to 4, `docs/reference.md`): the record file, markers, checks, the
`--excerpts` commands, the import of saved PDF highlights and the local API. Nothing in `gui/` or the web page shows
excerpts yet. The aim: the source PDF beside the draft, so that a passage or a box is picked, recorded and cited in place.

Rules.

- pdfmd owns the file, the markers, the checks and the commands. Colophon shows panes and calls pdfmd. It reads
  `excerpts.json` for hover and lists, watches it and never writes it. Everything keeps working without Colophon.
- Talk to one `pdfmd --serve` per project: a pdfmd start costs about a second, the server answers in milliseconds.
- Source PDFs are never written: highlights are drawn from the records. An annotation saved into a PDF changes its hash.
- One kind of build: the PDF made in Colophon has the same bytes as one made without it.

Where and layout.

- The native Mac studio window first, as a third pane in its split: Source | Draft | Render, in reading order. A pdf.js
  pane comes later and is what would bring it to the page and the Windows shell.
- The pane is a panel with a narrow contract (`open(key)`, `show(records)`, `jump(id)`, `selectionMade(parts)`), so a
  later panel shell or the pdf.js pane can take it unchanged.
- Each pane has a least width, a setting (`studioMinEditorWidth` and `studioMinPaneWidth` exist;
  `studioMinSourceWidth` is new). Panes that are switched on show while they fit. A very wide screen shows three. When
  three do not fit, Source and Render share the side slot and one key swaps them. Widths are remembered.
- View menu: Show Source, Show Render, Swap Side Pane. Pane header: the source (a menu of bibliography entries that have
  a file, with a search field), the printed page with the PDF page beside it ("p. 384 · 4 of 17"), zoom, find,
  back and forward (a jump must not lose the reading place).

Making a record.

- Select text and press Return: the record is made and the marker goes in at the draft's caret, inside a bracket the
  caret is in or just after, else as a new `[...]` with a space before it. Focus returns to the draft. The long form is
  inserted by default (setting `excerptMarkerForm`). With no caret in a draft, the marker is copied. Option-Return makes
  the record only (reading first, citing later).
- Several pieces: Command-drag adds a selection to the waiting pieces (tinted `excerptColorPending`); Return takes them
  all as the parts of one record; Escape drops them.
- Areas (figures, tables) are a tool, not a modifier: a toolbar switch, R for the area tool, T back to text. A drag draws
  a box, Command-drag another. Text for an area is typed, or read by OCR (macOS Vision on the box at `excerptOCRScale`,
  languages `excerptOCRLanguages`) and stored as `ocr`.
- A card by the selection, not modal: id, source, printed page, text, label, note. The page is editable and shown as a
  guess until confirmed once per source; a correction sets the source's page map. The text is editable; when it has fewer
  spaces than one per `excerptGluedLetters` letters, the card offers to read it by OCR. Return in the note saves.
- Keyboard only: Find, extend the match by words with Shift-arrows, Return. Excerpt > New Excerpt is a typed form (key,
  page, text, note), also for a printed book.

Records on the source.

- Drawn from their boxes: cited (`excerptColorCited`), not cited (`excerptColorUncited`, with an outline), a problem
  (`excerptColorProblem`, with a badge). A click opens the card; Command-click shows the first citation in the draft,
  again the next one.
- A file whose hash differs from the record: a bar saying this is not the file the excerpts were made on, with Re-anchor.
- A source with no file, or whose file is gone: its records are still listed; Locate File asks once. A PDF that matches
  no source asks for its key once.

The draft.

- No chips or pills (they would need attachments or folding in a monospace source). Markers are tinted by one rule in
  `lib/pdfmd_web/syntax/syntaxes.json` (role `excerpt`, with cases in `cases.json`).
- Hover, after `excerptHoverDelayMs`: source, printed page, the passage (parts joined with " … "), the note, and for an
  area a picture of the box drawn from the PDF (not stored). The status bar names the excerpt under the caret.
- Command-click, or Excerpt > Show in Source: the Source pane opens that source at the box and flashes it
  (`excerptFlashMs`), keeping a soft highlight; on a narrow window it takes the side slot.
- Typing `@x:` or `@KEY#` offers a completion list of excerpts (of that key), filtered by words of the text and note.
- Undo removes a marker as text; the record stays and is listed as not cited.

Lists and deletion.

- The PDF sidebar gains a third mode beside Pages and Contents: Excerpts, by page (page, first words, note mark, times
  cited).
- Excerpt > All Excerpts, the project list: grouped by source; filters (not cited, with notes, problems); a search over
  texts and notes; Return inserts the marker, Space shows the card.
- Delete on a cited record asks: Detach (markers become plain citations; the default), Delete Anyway, Cancel. Undo in
  the Source pane takes back the record just made or deleted.

Settings. Only the long marker as the inserted form was agreed. No default was agreed for the other new settings named
here (widths, colours, delays, OCR scale and languages, the glued-text ratio): each needs a settings-table row with a
documented default.

Accessibility and windows.

- Lists, cards and forms are standard controls with labels; a highlight has an accessibility title (id, page, first
  words). State is never colour alone. Colours are settings with a light and a dark value; the page stays paper-white,
  so highlight colours are chosen for white.
- Several windows of one project watch the one file; every write goes through pdfmd, under its lock.
- `colophon excerpts ...` hands its arguments to `pdfmd --excerpts` unchanged.

Gaps in pdfmd that the pane will meet (checked in the code at 3.35.88).

- The API has no route for re-anchoring, matching PDFs to keys (`sources match`) or import; only the command has them.
  The pane's step for a PDF that matches no source needs matching.
- A key that has a file cannot be pointed at another path: `sources add`, `POST /api/excerpts/sources` and
  `sources match --apply` all refuse, so Locate File needs a new operation.
- `GET /api/source` serves the primary file only, not a supplement under `more`. The API refuses a PDF outside the served
  folder.
- `POST /api/excerpts` refuses `id` and `created`, so undoing a deletion cannot bring back the same number.
- There is no `filter-args` action. The web studio's preview resolves markers with the text resolver
  (lib/pdfmd_serve). The Mac editor's own preview pane runs Pandoc without pdfmd, so markers show there as `x:41?`; it
  needs pdfmd's resolver (for example `pdfmd --excerpts filter-args DOC` naming the filter and table).

Measured facts and traps.

- PDF page labels cannot be trusted. Of 18 real source PDFs, 9 had none, 7 had plain 1, 2, 3 labels (wrong for 4 of
  those) and 2 carried the printed page. PDFKit's `PDFPage.label` answers 1, 2, 3 also where there are none. Cover pages,
  roman front matter, a single scanned page and a cut from a book all occur. Use the page map.
- PDFKit's text of a page can have no spaces, so `findString` fails and a selection's string can come out glued. Every
  search and comparison must ignore whitespace.
- Text in a rectangle (`page.selection(for:)`) comes in column order, with a scan's own OCR errors: good for locating,
  poor as a quotation.
- Vision (accurate level) on a scanned page drawn at 3x gave 258 lines in 2.7 s with confidence 1.00, but read "±" as
  "+": OCR'd numbers need a human eye.
- A selection joined from two pages does report its pages, bounds per page and line selections.

Spike before the pane (one throwaway window; copies or synthetic PDFs: a scan with its own OCR layer, text without
spaces, a media box that starts below zero plus a cover page, a page that is only a picture). Answer each with a
screenshot. None of S1 to S8 is proven yet; the facts above were measured without a window.

- S1: can Command-drag keep earlier selections (stashed, shown through `highlightedSelections`) while `PDFView` makes a
  new one, and does `PDFView` itself act on Command or Option?
- S2: a marquee: view points to page space and back at several zooms, scrolled, on a rotated page and on the shifted
  media box. A stored box must be drawn again on the same pixels.
- S3: drawing 200 stored boxes without writing the file (in-memory annotations, `pageOverlayViewProvider`, or a page
  subclass); which survives the viewer's reload, which uses two `PDFView`s.
- S4: which record a click hits.
- S5: a selection's string against Vision on the same box, on the text without spaces; the rule for offering OCR.
- S6: Vision on a table and on the scan: time, the "±" misread, languages.
- S7: extending a match by words from the keyboard (`extend(atEnd:)`).
- S8: jump to a box and flash it.

Order: the spike; the pane showing records, with jump from the draft, hover and tint; making text records, the card and
pieces; areas and OCR; lists, deletion and page-map confirmation; then completion and the jump from the render pane.

Tests: a headless `--smoke-excerpts` (the pane built without a window, records drawn, a selection turned into the call
pdfmd receives), synthetic fixtures, and every check that needs a screen listed as not verified by hand.

The two faults once named as prerequisites (a false "changed by another program" sheet and a lost server process) are
fixed in code (colophon.md section 2); typing through an autosave is still to be checked by hand.

### Jump from the built PDF back to a marker

Not built: no build writes the file this needs. A click on a citation in the render pane selects its marker in the draft
(Option-click: shows it in the Source pane).

- A build writes a trace into pdfmd's cache beside the build record: in document order, each marker's id or ids, its
  source line and the text the citation was printed as. A filter after citeproc collects it; the spans it needs are added
  and removed inside the run. Nothing of it reaches the output.
- The click finds the n-th printed citation in the PDF by its text, in order.
- The trace holds ids and printed citations, never a passage or a note; the canary test must search it too.
- Rejected: a Colophon-only build that puts the id on the citation as a link. The PDF made in Colophon is the one that
  gets submitted.

### Excerpt import from Zotero, BibDesk and comment lines

Not built. `pdfmd --excerpts import FILE.pdf --key KEY` reads highlights saved in a PDF and Skim notes
(lib/pdfmd_excerpts/import_pdf.py, skim.py).

- Add Zotero and BibDesk as further sources. Neither was installed when the design was written, so nothing about their
  storage has been looked at.
- A further, best-effort importer: hand-kept HTML comments about sources in a draft become records without boxes. It
  works on a copy of the draft. The simplest shape is `key page "quotation"`. Shapes seen in real use, with invented
  examples:
  - several entries in one comment, split by `/`: `<!-- smith 381 abstract / 384 Table 4: 47.1 against 52.0 -->`;
  - a page and a word with no quotation (a pointer), a page range, a supplement page (`SI p. 11`);
  - a reading taken off a table or figure; an `NB` note on an entry (it becomes the record's note);
  - a secondary quotation: `<!-- jones 86, quoting Brown 2007, 236: "quotation" -->` (the `quoting` field);
  - the first word is often a short name, not the bibliography key.
  Remarks on the prose, to-do notes and claim-status notes stay comments.
- Behave like the PDF importer: ordinary records, a `--dry-run`, skip what is already recorded, list what cannot be
  placed instead of guessing, and never write into the source.

### Excerpt coverage and record-against-PDF checks

Not built. Both belong to the explicit check commands, never to a build.

- Coverage: ordinary citations (key and page) that no excerpt backs.
- Record against the PDF: whether each stored passage is really on its stated page. It catches typing slips and invented
  quotations. It needs a text reader, and the comparison must ignore whitespace. The quotation check already normalises
  NFKC, case, whitespace, hyphenation, quotes and dashes, and treats `...` and `[...]` as gaps (checks.py).

### Collapsed numeric page markers

Not built, and whether to build it is open (section 6). For numeric styles, one citation moved to the end of a run of
claims, with every page in it (`claim 1. claim 2. claim 3 [1, pp. 4, 9, 12]`), behind an opt-in key such as
`pagecite-merge`. Left out of the first version because it moves a citation across sentences and drops which page backs
which claim. Today each claim keeps its own citation with its locator.

### Later excerpt ideas

Not built. Proposals only, with no TODO line:

- `add --find TEXT`: pdfmd locates the passage in the source itself, for command-line and agent use.
- A numbers check: figures in a sentence against the cited excerpt.
- An annotated-bibliography skeleton made from the records.
- Annotated copies of the sources, for reading elsewhere (never the originals).
- Wikilink or other forms of markers in the native tier.
- Hidden or unused citations: records kept but not printed, design later.
- Keeping the OCR text and boxes of picture pages with a record, so that it survives without a second OCR.

Mixed-format parts (docx, tex, odt, html parts in one build) are open work in routes.md (3cl). Citations inside raw
LaTeX captions are covered by `\md{}` (calc.md).

## 6. Decisions pending
1. The two check defaults, `excerpt-quote-min-words` 3 and `excerpt-overlap-words` 6: the checks are built with them, and
   the author was to confirm them once the checks existed. No confirmation is recorded.
2. Collapsed numeric `pagecite` form: opt-in key or never. Recommendation: opt-in later, after real use.
3. `pagecite` default at 4.0 (`auto` for everybody changes existing documents): part of the 4.0 defaults list
   (docs-and-4.0.md).

## 7. Rules and answers not to re-ask
The author's own projects are never edited (tests use a scratch copy or a fresh clone); passages never in outputs;
`pagecite` off by default; one `excerpts.json` per project; `pdfmd --excerpts ACTION` is a flag (a bare `excerpts list`
would be read as files); `fullcite-list` default `rest`; unknown-key bibliographies WARN, never replace silently; test
fixtures synthetic (no sentence of graded work, no passage of a paper).

Rejected for excerpts:

- Anything verbatim embedded in an output, also as hover text or a hidden annotation.
- Writing into source PDFs.
- A git merge driver for `excerpts.json` (`--excerpts renumber` repairs clashing ids).
- Excerpt records shared across projects (ids are per file); excerpts adding up across layers.
- Hypothesis as a store.
- A marker of its own such as `&41&`: not a Pandoc citation, so no narrative or parenthetical form, it needs a
  pre-parser, and `&` starts HTML entities.
- Character ranges as positions: each PDF engine counts characters its own way.

## 8. Documentation coverage (2026-11-30)
README has "Cite a passage from local excerpt records" and the bibliography/CSL passages; reference.md documents `excerpt-prefix` and the layers. Not compared line by line for `pagecite` modes, `fullcite-list`, `citation-aliases` and `bibliography-line-spacing`; do it when the generated reference exists.

<!-- proposed: pagecite-merge filter-args smoke-excerpts -->
