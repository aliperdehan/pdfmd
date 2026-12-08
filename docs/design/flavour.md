# Design: flavours and extra syntax (draft 1, public-safe body)
True as of pdfmd 3.34.642 (2026-12-08, defaults reuse across line endings).
True as of pdfmd 3.34.617 (2026-12-08, global metadata Lua reader path note).
True as of pdfmd 3.34.611 (2026-12-07, named flavour and Obsidian diagnostics).
True as of pdfmd 3.34.629 (2026-12-08, unchecked embed selectors).
True as of pdfmd 3.34.610 (2026-12-07, aggregate note expansion cap).
True as of pdfmd 3.34.609 (2026-12-07, comments in Obsidian callouts and embedded headings).
True as of pdfmd 3.34.600 (2026-12-07, external wikilinks honour the destination embed depth).
True as of pdfmd 3.34.599 (2026-12-07, authored heading IDs in the live preview).
True as of pdfmd 3.34.598 (2026-12-07, the default wikilink depth hint is a note).
True as of pdfmd 3.34.597 (2026-12-07, Pandoc defaults parse reuse).
True as of pdfmd 3.34.588 (2026-12-07, size budgets and absolute rst images).
True as of pdfmd 3.34.584 (2026-12-07, D242 rst defaults byte cap).
True as of pdfmd 3.34.577 (2026-12-06, bounded rst defaults reads).
True as of pdfmd 3.34.576 (2026-12-06, direct image refusal diagnostics).
True as of pdfmd 3.34.563 (2026-12-06, rst image roots from Pandoc defaults).
True as of pdfmd 3.34.558 (2026-12-06; sharing linked-note scans).
True as of pdfmd 3.34.555 (2026-12-06; named GFM HTML blocks).
True as of pdfmd 3.34.554 (2026-12-06; rst image alt continuations).
True as of pdfmd 3.34.544 (2026-12-05, vault containment diagnostics).
True as of pdfmd 3.34.542 (2026-12-05, explicit rst image resource roots).
True as of pdfmd 3.34.540 (2026-12-05, D228 optional read cap overrides).
True as of pdfmd 3.34.537 (2026-12-05, rst image resource order).
True as of pdfmd 3.34.531 (2026-12-05, D227 Obsidian read budgets).
True as of pdfmd 3.34.530 (2026-12-05, D224 Obsidian read budgets).
True as of pdfmd 3.34.528 (2026-12-05, D224 rst reader and resource rules).
True as of pdfmd 3.34.518 (2026-12-04; opt-in wikilink heading scan depth).
True as of pdfmd 3.34.496 (2026-12-04; consecutive lazy lines in hidden blocks).
True as of pdfmd 3.34.493 (2026-12-04; embedded notes, inert comments and MkDocs masks).
True as of pdfmd 3.34.490 (2026-12-04, authored heading IDs through hide).
True as of pdfmd 3.34.489 (2026-12-04, opt-in rst directives and roles).
True as of pdfmd 3.34.487 (2026-12-04; private page-break controls and marker validation).
True as of pdfmd 3.34.486 (2026-12-04; normalise CLI Lua reader paths before validation).
True as of pdfmd 3.34.469 (2026-12-04; user preset Lua reader paths).
True as of pdfmd 3.34.468 (2026-12-04; note embed limits).
True as of pdfmd 3.34.452 (2026-12-04).
True as of pdfmd 3.34.419 (2026-12-03; Respect literal comment delimiters in source scans).
True as of pdfmd 3.34.354 (2026-12-03; deep dialect fence masking).
True as of pdfmd 3.34.352 (2026-12-03; Obsidian code after fences).
True as of pdfmd 3.34.351 (2026-12-03; unclosed quoted hides).
True as of pdfmd 3.34.346 (2026-12-03; deep blockquote detection).
True as of pdfmd 3.34.335 (2026-12-03).
True as of pdfmd 3.34.334 (2026-12-03).
True as of pdfmd 3.34.338 (2026-12-03).
Updated for pdfmd 3.34.321 (2026-12-03; fact-parity audit at 3.34.195). Re-check before trusting: the maintainer's check script tests names, files and the version; it does NOT test behaviour.
Updated for pdfmd 3.34.320 (2026-12-03; fact-parity audit at 3.34.195). Re-check before trusting: the maintainer's check script tests names, files and the version; it does NOT test behaviour.
True as of pdfmd 3.34.317 (2026-12-03).
True as of pdfmd 3.34.316 (2026-12-03).
True as of pdfmd 3.34.315 (2026-12-03).
True as of pdfmd 3.34.307 (2026-12-03; patch report reader history checked). Re-check before trusting: the maintainer's check script tests names, files and the version; it does NOT test behaviour.
Updated for pdfmd 3.34.267 (2026-12-03; fact-parity audit at 3.34.195). Re-check before trusting: the maintainer's check script tests names, files and the version; it does NOT test behaviour.
Updated for pdfmd 3.34.263 (2026-12-03; fact-parity audit at 3.34.195). Re-check before trusting: the maintainer's check script tests names, files and the version; it does NOT test behaviour.
True as of pdfmd 3.34.249 (2026-12-03; hiding and source stripping updated). Re-check before trusting: the maintainer's check script tests names, files and the version; it does NOT test behaviour.
Marks: [exists] = the named setting/file/test was found in the checkout by that script (says nothing about behaviour); [docs] = behaviour stated in README / docs/reference.md / the `--setup` registry; [entry] = only in an old entry or in the read-only audit of 2026-11-29 ("the audit"), never re-checked (may be stale). An unmarked statement is from entries.
History: the maintainer's notes, entries 3ee, 3eo, 3ep, 3eq, 3er, 3es, 3ex, 3fh, D44, D98, Q79, N123, N143, N146 and the audit reports (aud1b section 3, I2 #99, I3 #5). Read them only for the story.

## 1. Current truth (stop here if you only need the picture)
- A FLAVOUR is a named bundle of reading choices: which Pandoc reader a Markdown file gets, and which syntax of pdfmd's own is read. One setting, `flavour` (also `flavor`, `reader`); one command-line flag `--flavour`; `--from` always wins. [docs: README "Flavours"]
- When a layer has both a top-level flavour spelling and one in `pdfmd-options`, the explicit block wins across `flavor` and `flavour` (D78). [docs]
- Presets: `pandoc` (strict Pandoc reader, none of pdfmd's syntax), `gfm`, `commonmark` (those readers as they stand), `pdfmd` (the default outside a vault: pdfmd's own pick of reader PLUS all of pdfmd's own syntax), `obsidian` (= `pdfmd` plus Obsidian's rules; chosen by `auto` inside a vault, a folder with `.obsidian/` above the document). `mkdocs` reads GFM with fenced divs and MkDocs admonitions. Custom names are resolved before any remaining value becomes a Pandoc reader spec (`gfm+smart`). [exists] lib/pdfmd_flavours/__init__.py
- Every preset field can be overridden one by one (`flavour-overrides`: reader, comments, embeds, wikilinks, gfm-extensions, markdown-extensions; since 3.34.76). The user config can define named presets with one built-in base plus overrides. Documents and folder settings can select them (D207 #38). [docs: reference.md "Flavour preset overrides"]
- The `pdfmd` preset is a DEFINED SET that grows (D167): new syntax comes in opt-in first with a written collision rule, and is switched on by default only after a probe corpus agrees (section 8). The hard limit: Pandoc rejects `gfm+citations`, so ONE reader with every extension on cannot exist; pdfmd chooses between readers per document instead (section 2).
- pdfmd's own syntax is a list of `markup` kinds plus the `pagebreak` families and a few separate settings (section 3); a kind is turned on by the preset and can be turned off by name.
- Obsidian support is a set of source transforms and bounded note reads in `lib/pdfmd_obsidian/` that run before Pandoc reads the note (section 4).
- Nothing in this theme is hardcoded: every choice is a setting; defaults are in the `--setup` registry.

## 2. How a file's reader is decided (lib/pdfmd_reader, READER_NEEDS) [exists; behaviour: docs/entries]
The CLI's `md` alias expands a complete Markdown reader specification such as `md+smart`. A name such as `md-reader.lua` is passed to Pandoc as a custom reader. [docs]
Project layers need the tool-path permission to select a custom Lua reader by
filename, including one beside the document. The named Lua trust check still
applies after the permission is granted.
Relative Lua paths in user presets start at the config file's folder. Global
metadata and its metadata presets use the build's working folder for a bare
Lua filename. `global-lua-reader-relative` reports a different settings-side
file if one exists. Select it with `--from` and its absolute path. Automatic
settings-file anchoring for these metadata sources remains a proposal.
An explicit Lua reader given to `--flavour` requires an absolute path.

1. YAML front matter (Pandoc's own rule: blank lines first allowed, `---` followed by a non-blank line, a closing `---` or `...`; a lone `---` thematic rule is NOT front matter), a `%` title block, or a metadata file BESIDE the document -> Pandoc's Markdown reader.
   A GLOBAL metadata file, the folder layers and presets do NOT count as "linked" (since 3.32.4); before that, on a machine with a global file every document was read as Pandoc markdown.
2. Otherwise the file is read as gfm, plus extensions a detector finds in the PROSE only (fenced code, inline code, math, HTML comments are stripped from the view): subscript, superscript, attributes + bracketed spans, fenced divs, definition lists, fancy lists (two consecutive lettered/roman markers: "I. Introduction" alone stays text), raw attribute.
3. Syntax that gfm cannot read switches the whole file to Pandoc's Markdown: citations (`@key`), inline notes `^[…]`, raw LaTeX (`\cmd{`), grid/simple/multiline tables, example lists `(@)`, org captions, `\md{}`, a title block. The `AUTO READER` line (`--verbose`) names the syntax that decided.
   Cost accepted: Pandoc's Markdown sizes pipe-table columns differently from gfm (see the tables design file).
4. `dialect-detect: basic|deep` (default `basic`): `deep` reads a front-matter document whose body uses GFM-style adjacency (a list, heading or table right after a text line, including within a blockquote) with the matching extensions. Fence spellings in display maths do not affect adjacent block detection. It reads a leading `+++` TOML block as metadata (Python 3.11+; older: a NOTE and the block dropped); `basic` WARNs about a leading TOML block. [docs]
   A blank quoted line already separates blocks. Adjacent pipe tables get a blank line in the build copy at the same quote depth as the table (3.34.346). Fenced code stays masked when a literal quote marker changes the apparent depth.
5. Both adaptive presets add `+smart+implicit_figures` to the gfm path and `+autolink_bare_uris+emoji` to the Pandoc path (3.32.23; before that a file without front matter lost curly quotes and figure captions).
6. REJECTED and measured: `lists_without_preceding_blankline` as a default: it turns "J. Smith in" + "2020. It was good:" into an ordered list starting at 2020. `hard_line_breaks` only through the Obsidian rule; `short_subsuperscripts` clashes with snake_case words; wikilinks as links are not a default (a dead link in a PDF).

Patch report history records the reader on the final Pandoc command, including changes for numbered references.

## 3. pdfmd's own syntax: inventory (the `pdfmd` and `obsidian` presets turn these on) [exists; behaviour: docs]
- `markup` kinds on by default: `callouts toc centre highlight underline spans keep landscape appendix fullcite pagecite excerpts` (`OWN_SYNTAX`). `space` stays OFF (a lone `<br>` is often just a blank line). `pagecite`'s shorthand needs `pagecite: auto` or a mode (default off, D80). `raw`, document-wide `linebreak` and `table-caption-colon-words` are separate settings, off by default.
  Spellings: `> [!note]` callouts, `[TOC]`/`[[_TOC_]]`/`<!-- toc -->`, `<center>`, `==x==`, `<u>x</u>`, `[x]{.wavy}` spans, `::: keep`, `::: landscape`, `\appendix`, `[@key]{.fullcite}`.
- The markup filter writes named span wrappers for wavy and dotted underlines in ODT, including on
  Pandoc 3.1.3. The ODT finisher supplies their style definitions.
- `pagebreak`: every family (comment, tex, html, div, typst, word) is recognised, with one normaliser for all writers.
  The opt-in `pagebreak-marker` uses that normaliser for Pandoc builds (D207 #40).
  The marker is a writer variable set from validated plain text, with a fixed
  1024-byte argument ceiling and NUL refusal.
- LaTeX and Beamer reject document-level percentage indents, including `0%`. HTML accepts them. [docs; 3.34.335]
- `numbered-references`: `[1]` / `[1]: URL` style numbered sources read as references (3.34.30); default ON in `pdfmd`/`obsidian`; an explicit strict flavour (`pandoc`, `gfm`, `commonmark`) leaves the lists alone by default. An explicit document or config setting overrides the preset, and `--numbered-references on|off` wins for one run (D207 #36).
- `markup` can be set to `false`/`none` (the way back for a document that uses these characters literally); `flavour: pandoc|gfm|commonmark` removes all of it. A behaviour change at 3.32.24: text that was literal (`==x==`, `> [!note]`, `[TOC]`) became markup.
- HIDE: a plain `::: hide` div and `[x]{.hide}` span (NOT plain `.hidden`: see below) are read but not printed in every writer (calc statements inside still define names; the attached source keeps them, with a one-line WARN and a strip-comments kind `hidden`); `show-hidden` prints them. A plain `.hidden` div or span is left alone (an ordinary div; Quarto's macro idiom works; docs/reference.md and tests/test_hidden.py say so); `.calc .hidden` stays calc's silent alias; `::: {.calc .hide}` is calc's silent statement form. Macro-only TeX blocks and formulae inside `hide` keep defining commands for later maths in Pandoc builds. The raw LaTeX pass keeps `\def`, `\newcommand`, `\renewcommand` and `\providecommand`. The native tier still has no TeX macro expansion. The built-in contents skips hidden headings, automatic heading IDs omit hidden spans, authored heading IDs stay intact, citeproc skips hidden-only citations, and HTML fold titles stay as inlines until the writer. Hidden source stripping recognises the optional colon run after a div opener's attributes and confines an unclosed quoted hide to its blockquote. Consecutive lazy lines stay in the quote, including an indented continuation and lines after a Setext underline. A quoted blank, ATX heading or fenced code block ends lazy continuation. Literal div closers in quoted tilde and backtick fences stay inside the code. An under-marked ATX heading, fence, thematic break or interrupting list item also ends it. ANSI without Pandoc uses the selected YAML when deciding whether to show hidden text.

- With `comment-blocks: true` (off by default, also in `--setup`), `::: comment` is blanked before
  Markdown detection or transformation, build routes, assembly, dependency scans and `--check`
  (D207 #37). List-relative openers use the same masking. End-of-source closures warn with
  `comment-block-unclosed`. `show-comments` and `show-hidden` leave it blank.
  Source attachments retain the original block for restore.

Four spaces of indentation after the quote prefix protect literal hide div markers and spans in
indented code. The same indentation continues an open paragraph, where hide spans stay active.
The source stripper preserves front matter with LF or CRLF line endings.
Deep dialect detection treats an escaped display-maths delimiter as literal, so it can still see a subsequent quoted fence.
A fresh GFM quote or list item also starts a new paragraph context for `<search>`.
Source stripping preserves escaped HTML comment openers, pdfmd's structural markers, and literal
comments in nested quoted fences, including with CRLF line endings.

D207 #52 carries authorship from Markdown source to the hide filter. The source
scan follows list and quote prefixes and marks explicit ATX and setext IDs with
a build-specific heading attribute. The hide filter trusts it only when it
matches the private writer variable. The filter removes the attribute after
parsing. Quarto receives the same preparation and a blank-terminated GFM
raw div keeps its literal text. Generated IDs still derive
from the visible heading. A leading heading with an explicit ID stays in the body.

## 4. The Obsidian layer (lib/pdfmd_obsidian: comments, embeds, wikilinks, links, properties, markup, vault) [exists]
Built, with the version that brought it:
- `%%comments%%` (3.32.20-21): hidden in every output; a `%%` on its own line opens a multi-line comment; literal in code, math, front matter and HTML comments; a later `%%` closes; an unclosed `%%`: hides to the end of the note in a vault (verified in the app), kept as text with a WARN in `pdfmd` (`unclosed-comment: hide|keep`); `show-comments` draws them as a labelled box. Fence spellings inside HTML comments do not affect following indented code. Six interleavings with HTML comments were checked against the app and agree.
  Indented code stays literal inside lists and block quotes. Only an ordered list starting at 1 can interrupt a paragraph. A fenced block ends the paragraph, so a later ordered item can start indented code immediately after the closing fence.
  Fences inside quote and list containers protect percent delimiters even when a code line starts with an extra quote marker.
  An odd run of backslashes escapes an HTML opener and leaves subsequent percent comments active.
- Image embeds `![[img.png|300]]` / `|300x200` (3.32.25): found by name (relative path, the document's folder, below it (unique name wins, nearest if several, WARN), in a vault the vault root plus `attachmentFolderPath`); a missing file gives a WARN and a placeholder box; `|N` is CSS pixels, 1 px = 0.75 pt (`embed-px-to-pt`), capped at the text width (`embed-fit: text-width|none`), `embed-search`. Works in the `pdfmd` flavour too (pdfmd's own image-embed syntax).
- Note embeds (D207 #39): `![[note]]` inserts the body without front matter, `#Heading` selects a section,
  and `#^block` selects a block. Obsidian alone enables them. Lookup shares the picture index and nearest
  ranking, and the excerpt API's resolved-root guard confines regular note files, nested
  picture lookups and linked heading reads to the document folder or vault. Embedded notes
  omit YAML metadata and TOML front matter and cannot extend an unclosed HTML comment into the host.
  `embed-depth` defaults to 3 and `embed-max-bytes` to 1048576 bytes per note. Both use the
  D206 #3 ceiling and permission rules. A failure keeps the
  marker and warns once with `note-embed-unresolved`.
  One expansion charges the selected UTF-8 note text from each occurrence against
  `embed-max-total-bytes` (64 MiB by default), before nested expansion. On refusal it
  keeps further resolved note paths as note links and emits `note-embed-total-limit` once.
  `note-embed-selector-unverified` names a heading or block left unchecked after exhaustion.
  An external heading lookup also honours the linked note's total cap.
- Wikilinks as text (3.32.26): `[[A|alias]]` -> alias, `[[A#H]]` -> "A > H", `[[#H]]` -> H; `![[x]]`, `[[_TOC_]]`, `[[fullcite:key]]`, `[[1]](url)` untouched. Resolution to real links of the same document or build (3.34.25, links.py) is gated by the flavour name.
  A target with an empty filename, such as `[[.]]`, follows the missing-note fallback.
  External heading scans use `wikilink-embed-depth` (D213). Its default of 0 reads only the linked note. Setup keeps the old depth if Python cannot convert the new number.
  A positive value searches note embeds using the linking document's byte limit per note and the build's
  existing project boundary. The target's own effective `embed-depth` also limits the scan. At
  that cutoff, an unresolved section link opens the note without a fragment and one
  `wikilink-target-embed-depth` note explains the fallback per target.
  Heading and block links share the linked note's bounded read
  and base parse. A changed embed-expanded body needs a separate parse. The build emits one
  `wikilink-embed-depth` note when an external heading is missing and depth 0 skipped a note embed.
  A linked note's explicitly named metadata may leave the vault through existing user or folder trust.
  `yaml: all` keeps outside discoveries and notes any unapproved path.
  A refusal emits `wikilink-metadata-outside` once per note and file.
- D224 caps optional linked-heading and block-ID reads with `wikilink-heading-max-files`
  and `wikilink-heading-max-bytes` per linking source. The vault settings lookup
  uses `obsidian-vault-max-files` and `obsidian-vault-max-bytes` per invocation
  or batch worker. Both default to 64 files and 1,048,576 bytes per file.
  Projects can tighten a cap. A trusted folder can also raise it, and
  `--read-cap NAME=COUNT` sets it for one run. A capped heading or block-ID read leaves the
  external note link without its fragment. The vault settings file and all image
  candidates must resolve inside the vault. `obsidian-vault-settings-outside`,
  `obsidian-attachment-folder-outside` and `obsidian-vault-image-outside`
  explain refusals. With `embed-search: none`, an outside path gets one
  `obsidian-vault-image-outside` note per distinct path and the missing-image
  placeholder. The usual flavour or eligible image lookup continues after a refusal.
- Single newline (3.32.27): `single-newline: hard|soft`; in a vault read from `.obsidian/app.json` `strictLineBreaks` (missing key = Obsidian's default = hard); `pdfmd` preset = soft (hard-wrapped sources). Built as Pandoc's `+hard_line_breaks`, not a text rewrite.
- Block identifiers and visible inline tags (3.34.28), callout folds (`> [!note]-` / `+`) and custom callout types, nonstandard task checkboxes (`- [/]`, `- [-]`, `- [?]`, `- [!]`) (3.34.29): all behind the flavour-name gate.
  With a reader that lacks bracketed spans, block identifiers remain literal and
  links to those blocks render their display text.
- Control characters in a source (U+0000-U+001F except tab/LF/CR) are dropped from the copy Pandoc reads with ONE WARN; vertical tab and form feed become a newline; an ANSI sequence is removed whole; `--strict` makes it an error. [BUILT 3.34.27: lib/pdfmd_reader/controls.py; docs/reference.md; audit 2026-12-01]
NOT built: YAML properties (`aliases`, `tags`, `cssclasses`) as data, the community-plugin report/adapters, the Obsidian plugin inside the repo (all in TODO "Obsidian flavour" and 5c).

The opt-in `pdfmd-options.properties` display block is separate from Obsidian's property semantics. Its Typst
fallback precedes header files so a header or a template can redefine `pdfmd-properties(body)`. LaTeX's guarded
`pdfmdproperties` environment leaves an existing definition in place. If the Typst defaults
probe fails or times out, pdfmd leaves the defaults to Pandoc. [docs; 3.34.334]
Obsidian has no headless mode: its CLI needs the running app; so "render through Obsidian" would always be opt-in and never in CI.

## 5. Dialects and ideas that exist only as proposals (nothing here is built unless marked)
MyST, MkDocs Material/pymdown abbreviations and keys (`*[ABBR]:`, `++keys++`), CriticMarkup, Logseq/Roam, Quarto extras, MultiMarkdown, Djot (Pandoc reads Djot and `markdown_mmd` already), text shorthands (`+/-`, `->`, `(c)`: D44, postponed by the author, never inside code/maths), underline/caps shorthands (`++x++`, `!!x!!`: the second set clashes with prose "Wow!!"), the `! ` attention bullet (a lazy continuation today), the `&command&` / `&& wrapped &&` syntax with kit commands and R-style masking (`&kit:name&`), `[x]{.caps}` style spans.
The Pandoc extension survey (what is OFF by default and could join the `pdfmd` flavour) lives in entry 3eo; the audit lists the same.

## 6. Collisions: the same characters, different meanings (condensed from the audit; how each is handled TODAY)
| Syntax | Competing readings | Today |
|---|---|---|
| `%% … %%`, a lone `%%` | Obsidian comment vs literal text/TeX comment | pair hidden; lone opener hides to EOF in a vault, kept as text + WARN elsewhere; protected in code/math/HTML comments |
| Custom `pagebreak-marker` | ordinary prose that matches the marker | only with the setting set, an exact case-sensitive match of the trimmed plain paragraph text read by Pandoc breaks, including in a list item. Table cells, code spans and fences, maths, raw blocks and front matter are protected. Adjacent markers collapse. |
| `::: comment` | a fenced div, or an example in code, maths, front matter or HTML comments | opt-in bare lowercase opener, nested divs balance; literals win in protected text, `\::: comment` escapes it; block masking precedes percent comments |
| `[[Note]]`, `[[x\|alias]]`, `![[img\|300]]` | pdfmd display text, Obsidian-resolved target, Pandoc's two pipe orders | display text by default; resolution gated by flavour; `|N` after an image is pixels (Pandoc would take it as alt text) |
| `![[Note#Heading]]`, `![[Note#^block]]` | picture embed, literal Markdown, examples in code, maths, front matter or comments | picture suffixes win; note transclusion is Obsidian-only; `\![[Note]]` escapes it and an unresolved note retains its marker |
| `[[_TOC_]]`, `[[fullcite:key]]`, `[[1]](url)`, `[1]`, `[1]: URL` | contents, full citation, ordinary links, numbered references | the first three are reserved by the wikilink pass; numbered references can reinterpret numeric links/definitions |
| `> [!NOTE]`, `> [!x]-`, `- [/]` | GFM alerts / plain quote vs pdfmd titles, folds, custom types, extra task states | pdfmd's own callouts win in `pdfmd`/`obsidian`; plain in strict flavours |
| `!!! kind`, `??? kind`, `???+ kind` | prose punctuation, and examples in code, maths, front matter and HTML comments | the opt-in `mkdocs` preset's callouts win with a valid opener and four-column body; protected examples, malformed openers and missing bodies stay literal; escape the first punctuation mark (`\!!!`, `\???`) |
| `==x==`, `<u>`, a lone `<br>` | Pandoc `+mark` vs pdfmd highlight; HTML underline; line break vs spacing | pdfmd's kinds; `space` off |
| `$\geq$3`, `$5 and $6` | maths followed by a digit vs prices | Pandoc's digit guard; older Pandoc/gfm differ (3.1.3 treated the first as maths + 3) |
| a single newline | space vs hard break | by flavour (section 4) |
| `#tag`, `^block-id`, `x^2^`, `snake_case` | prose vs tag/anchor; paired carets = superscript | tags/anchors only in the Obsidian layer; `short_subsuperscripts` NOT enabled |
| `Term` + `: Results`, `[Heading]`, a lone `![cap](x.png)` | definition vs table caption; implicit header link; figure | `table-caption-colon-words`; `implicit_figures` on both adaptive paths |
| leading `---`, `% title`, `+++`, `--`/`---`/`...` | YAML vs rule; title block; TOML; smart punctuation | Pandoc's real front-matter rule; `dialect-detect`; `smart` on |
| rst `.. note::`, `:ref:`, field lists, `Title` + `====`, `+---+`, simple-table rulers | rst vs Markdown prose, setext levels, tilde fences, grid/console-table repair | Opt-in stage 1: directives and roles. A case-insensitive known `.. name::` starts at column zero of a paragraph, including relative to a list or quote. The exact bare `.. comment` line is also reserved. Other two-period prose stays literal. Escape the first period or the role's opening colon. Code, maths, raw blocks, HTML comments and front matter win over rst. `.rst` files go to Pandoc's rst reader. |
| `&mc&` | table cell tag vs the proposed `&command&` | decided in the sketch: cell tags win inside table cells |
No precedence policy exists for "all dialects at once"; every collision above is settled one by one.

## 7. Open work and decisions pending (kept OUT of "Current truth")
Open work (TODO.md, "Obsidian flavour" and related): inter-note links, properties, community-plugin report, Obsidian plugin; other flavours one at a time; double/dashed underline spans then shorthands; the Typst-route inline-maths WARNs.

The Obsidian comment matrix covers strip and show settings in HTML with Pandoc 3.13
and 3.1.3. It checks callouts, direct note embeds and headings found through
external-note embeds, tables and code. Heading selection has a comment-free
title lookup. The external scan follows the destination's display setting for its
anchor. Shown multiline percent comments omit their container's quote prefixes.
The flavour warnings for missing notes and pictures and unclosed percent comments
carry IDs in build records and can be muted. The generated diagnostic reference
lists the IDs for these warnings and for invalid flavour and embed settings.
Decisions pending (question / options / recommendation / what it blocks):
1. rst toggler (D207 #34, audit I3 #5): stage 1 ships with `--rst-constructs`, `pdfmd-options.rst-constructs` and a setup row. The Markdown pre-pass reuses the existing callout Div and source masks. Every preset defaults off and the native tier leaves rst literal. Non-leading Pandoc YAML and blank-terminated GFM divs are protected. An image consumes its options, including adjacent deeper continuations of `:alt:`, and leaves the following prose in place. Local
   image targets resolve within the writer's resource folders. Later
   `--resource-path` flags and `--defaults` resource lists take precedence over
   earlier entries and automatic roots. Nested defaults see the data directory
   in effect before their containing file applies its own `data-dir`.
   The defaults pre-check follows the [optional read limits](security.md), with
   defaults of 64 files and 8 MiB per file.
   Its admitted defaults can reuse a parse after a fresh read confirms the same YAML
   text, treating CRLF and CR as LF. Read limits still count the bytes on disk.
   The refusal names `--resource-path=DIR`. A skipped defaults file cannot
   shadow an absolute target within the verified roots.
   The first existing candidate in the writer's resource order determines containment.
   A missing image can proceed to the ordinary figure check when a candidate is contained.
   Figure checks only use local rst images. Reader extensions explicitly disabled
   with `--from` leave dependent rst forms literal. Maths roles in pipe cells
   still convert. Stages 2+ would consider field lists, rst setext levels (`Title` + `====`), grid and simple tables, and resolving `:ref:`. Preset defaults remain open.
2. Wikilink resolution default (it can add missing-link warnings and `--strict` failures): resolve by default or only in the `obsidian` flavour? Recommendation: only in `obsidian` (today).
3. `&command&`, `! ` bullet, text shorthands, caps/underline shorthands: each needs its collision rule (section 6 style) and a probe corpus before code, and starts opt-in (section 8); the shorthands list is the author's to bring.

## 8. Rules and answers not to re-ask
- THE FRAME (D167, 2026-11-30): the `pdfmd` flavour is a DEFINED SET that grows, not "every dialect at once". A new piece of syntax (the `&command&` family, the `! ` bullet, shorthands, rst constructs, another dialect) comes in OPT-IN first, with a written collision rule in section 6 (what it collides with, who wins, how it is escaped) and a probe corpus of hostile documents (code, maths, front matter, other flavours, preset off); it goes ON by default in `pdfmd` only after the corpus agrees across Pandoc writers, the native tier and `--check`. Dialects as kits (option c) is revisited once kits can carry code.
- `flavour`, `flavor` and `reader` are ONE setting; `--from` wins; British spelling is canonical, the American spelling is accepted naturally (no notice).
- pdfmd's own syntax is ON by default in the `pdfmd` flavour; `pandoc` is STRICT. `space` stays off.
- An explicit `numbered-references: on` wins over a strict flavour (D207 #36).
- Only `hide` removes drawn content. Plain `.hidden` is ordinary and calc keeps its silent alias (D207 #37).
- Opt-in `::: comment` blocks are removed before filters and macros, independently of display switches (D207 #37).
- Only the user config defines presets. Project layers may select them. Built-in names cannot be replaced (D207 #38).
- MkDocs admonition syntax is gated by the `mkdocs` preset (D207 #33). The internal callout div also
  converts when the rst toggler is active (3.34.500).
  List-relative indented code stays literal, and titles are plain text. Abbreviations and keys are postponed.
- Note embeds stay in the Obsidian preset family and use the excerpt API's resolved-root containment (D207 #39).
- Unclosed `%%`: hide in an Obsidian vault, keep + WARN elsewhere (author-approved).
- pdfmd's `markup` highlight and callouts are kept instead of Pandoc's `mark`/`alerts` (they work in every writer and have more kinds).
- A flavour's behaviour is never decided by guessing the shape of a file (rejected: wrapped-width detection); a silent layout change is not acceptable.
- The build stays deterministic and model-free; community-plugin rendering through Obsidian is always opt-in.

## 9. Documentation coverage check (2026-11-30)
README has the "Flavours" section (presets table, overrides example, the five pieces built so far) and an auto-kinds table; docs/reference.md has "Flavour preset overrides" and the `dialect-detect` text. Gaps found by counting mentions: `embed-search`, `embed-fit`, `embed-px-to-pt` and `table-caption-colon-words` are in the registry and README (one line each) but not in reference.md; block identifiers, inline tags, callout folds and custom callouts, nonstandard task checkboxes (3.34.28-29) are barely mentioned (README: task states twice; reference: none; no test module named after them by those words); the Obsidian "not built" list is only in TODO.md. `pdfmd --help` coverage was not re-measured for this theme.

## 10. Entries behind this file (history)
3ee, 3eo (decisions of 2026-11-02/03 and the build logs 3.32.4-3.32.27), 3ep (spelling rule, Obsidian CLI facts), 3eq (spans), 3er (community plugins), 3es (control characters), 3ex (presets as data), 3fh (the accept-everything flavour, rst), D44 (shorthands, postponed), D84/D85 (answers), D98 + Q79 + N144 #8 (hide/comment), N123 #3 (numbered references), N143 (`! ` bullet), N146 (`&command&`), the audit reports aud1b section 3, I2 #99, I3 #5.

## 11. Old item awaiting reproduction (2026-11-30)
- 3ft (comments in HTML/EPUB): `<!-- -->` reaches HTML and EPUB output verbatim (Pandoc passes raw HTML to the HTML-family writers); `%%` comments do not unless `--show-comments` is given, which turns CLOSED percent comments into HTML comments (an unclosed delimiter outside a vault stays text; 3ft, README; re-audit 2026-12-02). DECIDED (D84 #10, D97): no default change; `strip-comments` / `--strip-comments` also drop `<!-- -->` from the build's own text (before they acted only on assembled or attached text), the README says all three facts; a strip-comments kind `hidden` strips plain `hide` blocks (off by default); a `--check` code `comment-in-html` is optional and was NOT built. Whether the build-own-text change shipped is [entry, unverified].

<!-- proposed: comment-in-html -->
