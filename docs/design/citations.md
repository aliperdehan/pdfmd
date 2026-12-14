# Design: citations, bibliographies and excerpts (draft 1, public-safe body)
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
History: notes entries 3bo, 3fq, 3fr, 3fs, 3fp, D52/D53, D60-D61, D79-D83, D103, D107 (not re-read), Q74-Q75, Q82, N123 #3. The approved excerpts SPEC is queue/specs/3fq-excerpts.md in the notes (not re-read for this file).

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
- The build never prints a passage or a note from an excerpt record: markers become ordinary citations; passages stay in `excerpts.json` and in Colophon. [docs]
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

## 3. fullcite and pagecite
- `fullcite`: `[@KEY]{.fullcite}` / `::: fullcite` places one formatted reference from citeproc's refs div; the old `[[fullcite:KEY]]` stays accepted (reserved by the wikilink pass). `fullcite-list: rest` (default: placed entries leave the list) | `all` (keep the true References section) | `none` (the old filter behaviour). Hanging indent via `bibliography-indent`. An annotated-bibliography use case drove it. [docs; built 3.33.228-229]
  The LibreOffice PDF bridge scans both the scaffold and parts before and after citeproc.
  In the HTML family, the citation anchor stays with a retained list entry or moves to the first placed copy
  in document order. The placement pass preserves authored span and div attributes. [3.34.336]
- `pagecite`: a bare `[p. 569]` / `[pp. 567, 569--570]` after a citation in the same paragraph stands for that source. DEFAULT OFF (a default that rewrites existing "[p. 12]" text would be a silent behaviour change, D80 R2). Modes `auto | style | page | drop | off`: `auto` picks by the CSL's citation-format (author-date: page only "(p. 569)"; note styles: a real citation, `ibid`; numeric: a real citation with its locator per claim, "[1, p. 569]"); `drop` removes the markers for styles that print no pages. The collapsed numeric form (one citation moved to the end of a run) is NOT built (opt-in `pagecite-merge` idea). Runs before citeproc. [docs; tests/test_pagecite.py]
  Escape protection leaves link and image destinations for the reader to parse.

## 4. Excerpts (lib/pdfmd_excerpts; tests/test_excerpts.py) [exists; behaviour: docs/entries]
Purpose: bind a passage or a box in a source PDF to a place in a Markdown draft, print the locator as a normal citation, and check the prose against the record.
- File: ONE `excerpts.json` per project (beside the project's metadata or in `metadata/`), canonical writing (one record per line, sorted, fixed key order) for git; `next-id` stored so an id is never reused; a record has pieces (`parts`: page, boxes, text), a source (matched to a bibliography key by DOI, `file` field, name similarity, then by asking), a page MAP per source (cover pages, roman front matter, supplements: PDF page labels are wrong or absent in most real files), kind `text|area|pointer|remark`, notes, `quoting:`. Records can be valid with no text and no box (a pointer: "p. 87 biases"), or have no source (a remark). Coordinates: PDF default user space, points, `[x0,y0,x1,y1]`, page 1-based; no character ranges. The build never opens a source PDF.
  Automatic lookup includes the folder with `inherit: false` and ends there.
- Markers (decided D79/D80/Q74): `[@x:41]` (short) and `[@russell1987#41]` (long, readable: the key is checked against the record). The prefix `x` is `excerpt-prefix` (decided "fixed, no setting" by D80/Q74 but REVISED 2026-11-18 by D107: a SETTING with default `x`, both separators in both forms; the record and the code now agree). Merging: excerpts of one source in one bracket merge locators; a typed locator wins; a real key `x:41` wins with a WARN; pandoc-crossref prefixes (`@fig:x`) are never excerpt markers.
- Nothing verbatim leaves in any output: no hidden text, annotation, metadata or title attribute; `--bundle all` skips `excerpts.json`; build records and WARN lines carry ids and pages only; a canary-string test across every writer. ONE kind of build (no Colophon-only build); Colophon's render-pane jump uses a cache side file (which marker became which printed citation), never the output.
- Checks (`pdfmd --excerpts check`, also `--check`): unknown id, never cited, key missing from the bibliography, source hash changed (boxes may be wrong), typed locator differs, a quotation next to a marker whose words are not in the record (whitespace-insensitive; `...`/`[...]` are gaps; bracketed insertions skipped), key mismatch in the long marker, overlap (prose outside quotation marks sharing N words in a row with a cited excerpt: `excerpt-overlap-words`). Hash and box checks only in the explicit check command.
- Commands: `pdfmd --excerpts ACTION` (a flag, like `--serve`): `add`, `list`, `show`, `check`, `export` (review sheet), `detach` (markers -> plain citations; also what `--merge` and the attached source use), `import FILE.pdf --key KEY` (highlights saved in a PDF; Skim notes: `skim.py`). Deleting a cited record asks: detach / delete / cancel.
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
  record path to the restored copy, including when the PDF supplies recovered pictures. An existing\n  folder config that points at another record is preserved and the restored draft names its copy in front matter. Test fixtures are SYNTHETIC: no sentence of a graded paper or a copyrighted source is ever committed.

## 5. Open work
1. Colophon's SOURCE PANE (Source | Draft | Render, a narrow panel contract so pdf.js can replace PDFKit; hover cards, jumps, completion on `@x:`, PDF sidebar third mode "Excerpts"): see colophon.md; needs the editor's false-change dialog and server-restart fixes first.
2. Importers beyond Skim/PDF highlights (Zotero, BibDesk: neither installed here); coverage check (ordinary citations no excerpt backs); record-vs-PDF check (is the stored passage on that page: needs a text reader); annotated-bibliography skeleton; `add --find TEXT`; numbers check; `pagecite-merge`; wikilink/other forms of markers in the native tier.
3. Mixed-format parts and citations inside raw LaTeX captions: `\md{}` covers the latter (calc.md).
4. The remaining items of the report issue list (3fp 4-8) are built or covered (metadata walk-up, Typst figure overflow warning, `indent:` with a length, `lua-filter-before-citeproc`, no-title NOTE); not re-verified one by one [entry].

## 6. Decisions pending
1. (ANSWERED, D107, 2026-11-18: `excerpt-prefix` stays a setting, default `x`.)
2. Collapsed numeric `pagecite` form (a citation moved to the end of a run): opt-in key or never. Recommendation: opt-in later, after real use.
3. `pagecite` default at 4.0 (`auto` for everybody changes existing documents): part of the 4.0 defaults list (docs-and-4.0.md).

## 7. Rules and answers not to re-ask
The author's own projects are never edited (tests use a scratch copy or a fresh clone); passages never in outputs; `pagecite` off by default; one `excerpts.json` per project; `pdfmd --excerpts ACTION` is a flag (a bare `excerpts list` would be read as files); `fullcite-list` default `rest`; unknown-key bibliographies WARN, never replace silently; test fixtures synthetic.

## 8. Documentation coverage (2026-11-30)
README has "Cite a passage from local excerpt records" and the bibliography/CSL passages; reference.md documents `excerpt-prefix` and the layers. Not compared line by line for `pagecite` modes, `fullcite-list`, `citation-aliases` and `bibliography-line-spacing`; do it when the generated reference exists.

## 9. Old items awaiting reproduction on main (2026-11-30)
- 3gc (found 2026-11-17 by a real-document check against 3.33.191): a REGRESSION since 3.33.232 (the bibliography-layers commit): a Typst build with `--no-citeproc` whose bibliography comes from a metadata file passes an ABSOLUTE path, Typst reads an absolute path from its project root and the build fails ("file not found (searched at .../metadata/private/...)"); citeproc builds are not affected; the fix (give Typst a path it resolves, check natbib/biblatex too) was assigned to the 3.33-close batch B: built? [entry, unverified].
- Also from that check: with `metadata-parents: 1` (default since 3.33.231) a report finds a parent's `metadata.yaml` and changed from 2 to 4 pages: intended; `metadata-parents: 0` restores the old look.

<!-- proposed: pagecite-merge -->

Numbered-source detection also masks delimiter-based `\verb` examples as raw TeX.
