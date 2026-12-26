# Design: tables (PILOT, third version)
True as of pdfmd 3.35.92 (2026-12-23, the open work checked against the code).
True as of pdfmd 3.35.24 (2026-12-13, Publish measured pictures without overwriting files).
True as of pdfmd 3.35.21 (2026-12-13, Windows Typst project drives).
True as of pdfmd 3.35.2 (2026-12-13, Windows Typst source paths).
True as of pdfmd 3.34.641 (2026-12-08, concise tables help).
True as of pdfmd 3.34.637 (2026-12-08, cell tags between code spans).
True as of pdfmd 3.34.632 (2026-12-08, skip prepared-source reads when shrink is off).
True as of pdfmd 3.34.606 (2026-12-07, D247 opt-in fitting of pinned cells).
True as of pdfmd 3.34.605 (2026-12-07, D247 pin mode in the five table writers).
True as of pdfmd 3.34.604 (2026-12-07, justified table cells).
True as of pdfmd 3.34.603a (2026-12-07, D247 design and writer probes).
True as of pdfmd 3.34.588 (2026-12-07, script carrier boundary checked).
True as of pdfmd 3.34.580 (2026-12-06; mixed-box note for a missing body divider).
True as of pdfmd 3.34.575a (2026-12-06; caption label emphasis limits).
True as of pdfmd 3.34.575 (2026-12-06; carrier scanning after HTML text elements).
True as of pdfmd 3.34.568 (2026-12-06; LibreOffice time limit in extraction verification).
True as of pdfmd 3.34.567 (2026-12-06, emphasised and literal ampersand caption labels).
True as of pdfmd 3.34.550 (2026-12-06; CSV extraction verification).
True as of pdfmd 3.34.547 (2026-12-05, D228 caption settings and entity labels).
True as of pdfmd 3.34.546 (2026-12-05, Office bridge scans prepared parts).
True as of pdfmd 3.34.545 (2026-12-05, raw box carriers and effective columns).
True as of pdfmd 3.34.539 (2026-12-05, D228 horizontal Unicode box rules).
True as of pdfmd 3.34.536 (2026-12-05, caption detection and settings).
True as of pdfmd 3.34.535 (2026-12-05, flattened rows and mixed line endings).
True as of pdfmd 3.34.534 (2026-12-05, reader-aware cell-tag preview).
True as of pdfmd 3.34.533 (2026-12-05, D227 imported box spans).
True as of pdfmd 3.34.526 (2026-12-05; table setup descriptions and reference coverage).
True as of pdfmd 3.34.525 (2026-12-05; imported spans preserve the cell-tag opt-out).
True as of pdfmd 3.34.524 (2026-12-05; wrapped lines in flattened box tables).
True as of pdfmd 3.34.523 (2026-12-05; captions in quotes and lists).
True as of pdfmd 3.34.522a (2026-12-05; table reference and executable examples).
True as of pdfmd 3.34.521 (2026-12-05; NotebookLM box tables and saved box repairs).
True as of pdfmd 3.34.520 (2026-12-05; cell-tag filter detection after table repair).
True as of pdfmd 3.34.519 (2026-12-04; cell tags and attribute lines inside blockquotes).
True as of pdfmd 3.34.497 (2026-12-04; raw GFM divs at the start of nested list items).
True as of pdfmd 3.34.491 (2026-12-04; a rejected measurement pass falls back to count).
True as of pdfmd 3.34.486 (2026-12-04; checked header copies in measurement).
True as of pdfmd 3.34.485 (2026-12-04; Pandoc spreadsheet path checks).
True as of pdfmd 3.34.463 (2026-12-04; missing measurement ordinal coverage).
Marks: [exists] = the named setting/file/test was found in the checkout by that script (says nothing about behaviour); [docs] = behaviour stated in README / docs/reference.md / the `--setup` registry; [entry] = only in an old entry, never re-checked (may be stale). An unmarked statement is from entries.

What this file is: the DESIGN of how pdfmd treats tables: the decisions, the reasons, the traps, what was measured and what was refused. It is NOT the user
manual. The reference documents the settings and worked examples. The README describes cell tags,
the attribute line, captions, foreign repair and CSV inputs. The `--setup` registry supplies the
setting defaults. Section 11 tracks coverage across those sources.
It replaces reading 3dj, 3dl, 3cf, 3ge, 3el, 3fa, 3ez (about 130 KB of entries) for anyone who is NOT retelling the story.
Rule: state what is true NOW. When tables change, update this file in the same commit and add the new entry id in section 10.

## 1. Current truth (stop here if you only need the picture)
- A table passes five stages: (1) TEXT PRE-PASSES that repair the Markdown source in memory (never the file); (2) Pandoc READS it (the reader changes what the dashes mean);
  (3) LUA FILTERS decide widths and cell layout; (4) the WRITER draws it; (5) optionally, for LaTeX and Typst, an engine MEASURING run replaces character counts by real widths.
- `--help tables` lists the option names and short examples within its 78-line limit at 80
  columns. The reference gives the writer support and fallback details.
- The three width modes stay (D207): `auto`, `keep` and `force` on `column-widths` (old name `table-widths`).
  Equal dashes leave a width to pdfmd or the writer. Unequal dashes express a deliberate choice. For explicit column
  sizes, use the attribute line, for example `col2.width=3cm` or `widths="25% 3cm * auto"` inside braces.
  A caption attribute such as `{widths=force}` selects a mode on Pandoc 3.8.2 or newer.
  Guards around a chosen width: word floor (never narrower than the longest word), word ceiling (never much wider than the content), outlier rule (one long cell does not size its column).
- Cell tags (`&mc&`, spans, vertical alignment, an attribute line) are a separate system layered on top; for some settings the table is then rebuilt as tabularray `longtblr`.
  The Lua carrier follows the source parser's row-only and table-wide height rules.
  The TeX dimension ceiling applies after resolving font-relative lengths.
- A saved engine measurement must be a regular file in the measurement cache.
  A link outside the cache falls back to character counts. Measured pictures
  use exclusive publication. A link or conflicting file triggers the same fallback.
- The width filter works in CHARACTERS unless `column-estimate: measure` is set. Characters per line are COMPUTED from paper, margins and font (0.45 em per character); 95 is only the fallback (`table-chars`).
- Remaining hardcoded guesses in `table_width.lua` (declared exception of the author; grep 2026-11-30 found FALLBACK_BUDGET 95 (= the `table-chars` default), PER_COLUMN_OVERHEAD 3, MATH_LENGTH_DIVISOR 3, SAMPLE 200; the search step sizes {1, 2, 4, 8} are in `table_width.lua`, in the width search), and the raw-TeX count kludge `column-count-raw-tex`. A true width estimator (now partly = measure mode) would replace them.
- Every behaviour number is a setting (rule of the author); a constant that stays must be told to the author.

The raw HTML carrier scan follows Pandoc Markdown's first matching script
closing tag, including scripts containing `<!-- <script>`. That boundary
also applies inside an explicitly fenced raw HTML block.

## 2. Stage 1: text pre-passes (lib/pdfmd_tables: prepass.py, ascii.py, scan.py, command.py) [exists; behaviour: docs/entries]
All work on an in-memory COPY of the assembled text, never the file; they skip code fences, indented code, comments, YAML, raw blocks, math and `.csv` div data; warnings cite the source line. A heading remains a block boundary inside nested list continuations and quotes. GFM masks named HTML blocks through the next blank line, or through the closing tag for raw-text elements.
A fresh quote or list item starts a new paragraph context for `<search>`.
- Colons: `table-colons: ignore|count` (default `ignore`; built 3.34.58). Pandoc counts every dash AND colon in a separator cell (`:-`=`--`=2). The usual `|:---|:---:|---:|` therefore counts 4:5:4 and would be read
  as a deliberate unequal choice (kept as 31/38/31 %) instead of "equal, balance me": TRAP. Under `ignore` the pre-pass rewrites the separator so only dashes decide, alignment kept. Per table `{table-colons=count}`.
  Encoding does not grow a naturally sized table past the reader's column limit (3.34.287). Invalid
  limits use 72 for the pre-pass, and defaults inheritance is traversed iteratively (3.34.319).
- Dash look-alikes in the pipe table's header separator (3.34.283; body cells retain their spelling) become what autocorrect made them from: en dash `--`, em dash `---`, U+2212/2010-2012 `-`, `===` `---` (count kept), `+` in a separator line `|`, `: - :` `:-:`.
  NOT when a `+---+` border sits above (that is a real grid table).
- Row-length mismatch: `table-repair: pandoc|header|widest` (built 3.34.60; default `pandoc` = Pandoc's silent drop/pad, byte for byte; `header` = the header's column count is truth; `widest` = the highest count wins, no data lost). EVERY repair WARNs. `--table-repair MODE` for one run. [docs: reference.md, pipe-table column widths]
  Inserted pipe rows (3.34.288) and multiline ASCII repairs (3.34.328) preserve the selected section boundaries of a part.
  ATX headings with pipes end ASCII and pipe table scans so their selected section cuts survive.
  Pipe scans recognise ATX headings relative to the list indent.
  Quoted repairs scan within a single blockquote depth and keep each row's original prefix (3.34.284).
  Facts behind it (Pandoc 3.12): header 3 / separator 2: gfm makes a paragraph, markdown gives 2 columns and DROPS the third header cell; shorter rows are padded, longer rows' extra cells dropped, all silently.
- "Looks like a table but was not read as one": a detector (>= 2 consecutive pipe lines, or a separator-like line) with the reason (header 3 / separator 2, a `+` separator, gfm does not read grid tables), also in `--check` (`table-unparsed`, `table-mismatch`), with inline check ignores respected. Silent failure was the author's complaint. [exists]
  `--check` honours a directive above a pipe-table header even when `table-unparsed` is reported on the separator (3.34.347). Code examples and Markdown-escaped openers keep directives literal.
  Quoted fences protect pipe rows throughout the fence, including across lines with extra literal quote markers.
  A fence spelling in a GFM raw HTML div stays literal through the next container-relative blank, even
  inside a list item's quote. When list padding makes the div indented code, the entire code block stays literal.
- ASCII "grid" tables with no inner `+` (what NotebookLM-style tools write) are repaired into pipe tables: `table-ascii: repair|note|off`, default `repair` with a WARN (3.31.47). Valid grid tables are left alone EXCEPT the MySQL-shaped case (a body line with an empty first cell protects the grid table from the MySQL exception, 3.31.48; re-audit 2026-12-02). Rows = cell lines joined with a space; first row = header; a differing cell count is fitted to the header with a warning. The pipe-row repair is separate. [exists]
- Unicode boxes with a single title above a rule that opens several columns become pipe tables with a spanning header.
  D228 restores multi-line boxes with horizontal Unicode rules and leading and interior Unicode dividers.
  A trailing divider is optional. These boxes keep the old header width, including its warning when a
  body row is wider than a one-cell title. The scan uses the same literal masks and list and quote
  prefixes as closed corner boxes. A closed box with a bare middle rule is left
  as written and reported as `table-ascii-mixed-box` when the scan is enabled,
  including a body row missing its final divider.
  The strict corner and rule scan accepts a flattened box with one rule per row, including the corresponding ASCII
  spelling. The rule fixes the column count, so paired outer bars can separate wrapped cell lines.
  Each segment between rules produces one row, even if both wrapped lines have text in the first cell.
  A rewritten box uses its opening line's ending and leaves endings outside the replacement intact.
  It works relative to quotes and lists, and ignores dividers inside code spans. Builds put the title into
  the existing cell-span carrier with a build token passed separately to the filter. With cell tags off,
  the filter only handles box spans carrying that token. A pasted box carrier stays visible as text,
  including in raw HTML blocks. HTML comments and the contents of `script`,
  `style`, `textarea` and `title` keep their text. The effective
  Pandoc column limit and the length before carrier insertion determine
  whether the imported table uses natural widths.
  `--fix-tables` saves the span as public cell
  tags. The repair follows `table-ascii` in both paths.
  The Unicode scanner counts source bytes per box, including the source prefixes and endings.
  Above `table-box-max-bytes` (16 MiB by default), it stops collecting cells, keeps the box
  literal and emits `table-box-limit` after validating its structure. The optional-read cap rules apply, including the
  smallest global value and the `--read-cap` override.
- `--extract-tables` (to `.csv` blocks), `--expand-tables`, `--fix-tables` (writes the normalised source, backup folder, `--dry-run` diff, VS Code task "pdfmd: fix tables"). [exists]
  Extraction verification and expansion share the workbook fallback time limit
  resolved for the report and current part.
- Cell tags have their own pre-pass (celltags.py), see section 6. Filter detection previews
  separator, pipe-row and ASCII repairs with the build's reader. The Office bridge scans its
  prepared main file and every prepared part with the same reader and document settings.
  Tags in repaired tables reach the writer. Two quoted blank lines leave a following attribute
  paragraph separate from the table.

**The spellings `table-ascii` reads** (the module docstring of `ascii.py` shows them): the loose ASCII borders above
(a border as short as `+-+`, rows without outer bars, middle borders left out), Unicode boxes, psql output (an optional
`(N rows)` footer is dropped), MySQL console output, Org tables (`|---+---|`) and a block of `|` lines with no
separator row. The rules are structural, so no number decides anything:
- A row is split on its bars, wherever they stand, because hand-drawn bars drift. The lines between two borders are one
  row. With no border inside the body, a line whose first cell is empty continues the row above. psql and MySQL rows are
  one line each; in psql output an empty first cell is a NULL, not a continuation.
- A valid pipe or grid table is never touched, except the MySQL console shape, which Pandoc would read as one row. That
  shape is taken conservatively: a body line with an empty first cell leaves the table alone.
- A block with no separator row needs outer bars on every line, at least two lines, two cells and equal counts.
- Org extras: a cookie row (`<l> <r10> <c>`) sets alignment and is dropped (the number is ignored). `#+CAPTION:` and
  `#+NAME: tbl:id` work above any table, valid pipe tables too; a name without `tbl:` is dropped. `#+ATTR_*` gives only
  `:align`, and a valid table's own separator row wins over it. `#+TBLFM:` is dropped and never evaluated. Each dropped
  option warns. A file with `#+CAPTION:` keeps the `markdown` reader, because gfm has no table captions.
- Traps for a pre-pass: unequal dashes mean a chosen width, so a written separator must use equal cells; Pandoc reads a
  line with no bar right under a table as one more row; a `|` in a code span or written `\|` does not split a cell in
  either Pandoc reader (the GFM specification differs, and pdfmd follows Pandoc).
- Limits: a literal `|` inside a cell must be written `\|`; a cell that needs several paragraphs needs a real grid table.
  The built-in renderer without Pandoc runs the pipe-row repair and the colon rule only: an ASCII table stays text
  (probed 3.35.92). Cell tags stay text there and the `linebreak` filter does not run (the built-in parser reads
  `<br>` itself).

**One line break for every writer** (`linebreak`; lib/pdfmd_lua/linebreak.lua). A table cell cannot hold `\par`, and
`<br>` is dropped by the LaTeX, Word and Typst writers. The filter reads `<br>`, `\newline`, `\linebreak`,
`#linebreak()`, a raw Word break and `\crlf`, and gives each writer a real line break. The setting mirrors `pagebreak`:
unset or `auto` = every family, inside table cells only; `true`/`all` = everywhere; a list = those families (html, tex,
typst, word, context) everywhere; `false` = none. `--linebreak [KIND ...]` and `--no-linebreak` do it for one run. It is
not a `--no-auto` kind. Markdown writers keep what was written. A break at the start or end of a run of text is
dropped, and a paragraph or cell that is only breaks is left as it is.

## 3. Stage 2: what Pandoc's READER does to widths (measured; the root of most surprises)
- The `markdown` reader reads dash widths only when a row LINE is longer than 72 columns; the `gfm` reader gives every column `ColWidthDefault`. pdfmd reads a file with no front matter and no linked metadata as gfm UNLESS Pandoc-only syntax is detected, which switches it to Pandoc Markdown (3eo, README; re-audit 2026-12-02), so the SAME table behaves
  differently depending on the machine: before 3.32.4 a global metadata file counted as "linked" and made EVERY file read as Pandoc markdown; since 3.32.4 it does not. [entry 3dj, 3eo build log]
- Pandoc then writes widths as fractions of 72 columns for grid tables; on the LaTeX path a grid table with equal columns counts as "no opinion"; other writers clear only exact 1/n shares, so a narrow grid table keeps its narrow widths there (probed 3.35.92 with Typst).
- Typst, HTML, Word, ODT and EPUB show equal thirds for a long-line `---|---` table unless something gives the choice back to the engine: the filter clears "no opinion" tables to `ColWidthDefault` for non-LaTeX writers. [docs: reference.md; entry 3dj item 1]
- Per-table attributes after a caption (`{widths=… word-floor=off …}`) need Pandoc 3.8.2+ (caption attributes land on `Table.attr`); the floor of pdfmd is Pandoc 3.1.3, so older Pandoc prints the braces in the caption.

## 4. Stage 3: the width filter (lib/pdfmd_lua/table_width.lua; LaTeX engines and Beamer; tests/test_table_widths.py) [exists]
The filter reads `pdfmd-options` as a Pandoc metadata map. Other metadata types leave settings outside that map in effect (3.34.345).
Pandoc merges metadata before the filter runs. A front-matter scalar such as `pdfmd-options: false` replaces the linked metadata map,
so it drops a linked `column-widths: keep` and the table uses the remaining width settings.
The note names the hidden settings and how to inherit them. An invalid layered
`table-chars`, `table-style` or `table-row-spacing` names the acceptable value and
keeps the existing fallback.
Order of decisions per table:
1. `--no-auto tablewidth` or `column-widths: keep`: the filter does nothing (keep also switches the floor off: "exactly as written"). A `.csv` table with `widths=` (marker `data-pdfmd-widths=fixed`) is untouched whatever the mode.
2. Equal or default dashes = "no opinion": if the sum of the longest cells + 3 per column fits the line budget the table is returned at natural width; otherwise widths are searched that give the FEWEST LINES (floor, longest-cell cap, steps 1/2/4/8, at most 200 sampled rows on a long table).
3. Unequal dashes = a choice: kept, then the guards below act; `force` ignores the dashes and balances every table.
The line budget: characters per line = available width / (0.45 x font size), rounded down, from the resolved paper, orientation, horizontal margins and font size; fallback `table-chars` (95) when the layout cannot be resolved (custom templates). [docs: reference.md, pipe-table column widths]
The mode per table is a caption attribute, `{widths=auto|keep|force}`, on Pandoc 3.8.2+; a `.csv` block takes it from
its caption too, on any Pandoc (its own filter reads the braces). The attribute line's `widths=` is a list of sizes and
rejects `force`. On a `.csv` div `widths="keep"`, and any other value that is not a list of numbers or percentages, is
ignored with `csv-widths-unread`, which names the caption form (3.35.121). More modes were rejected (decided 2026-12-03): no conditional
combinations (such as force only for long tables) and no second mode spelling for older Pandoc or `.csv` blocks.
Explicit per-column widths on the attribute line cover those cases.

Guards (all settings, all per table through `{…}` after the caption, all default ON unless noted):
- WORD FLOOR `column-word-floor` (+ `column-word-floor-limit`, default 16 characters: a longer word, such as a URL or a chemical name, is not protected). A chosen column narrower than its longest word is raised to it, the others give up room proportionally,
  none below its own floor; a table whose columns all fit is returned byte for byte. Motivating case: a 9:60:38 dash table made a long word break mid-word.
- WORD CEILING `column-word-ceil` + `column-ceil-margin` (default 25 % of the line; `0`/`off` disables): a chosen column wider than its longest CELL by more than the margin gives the excess to columns that need it (the "airy" table: a column of 4-15 character names given 38 %). It measures the longest cell, not the longest word (so "word-ceil" is a slight misnomer).
- OUTLIER `column-outlier` (ratio 2; 0 = off), `column-outlier-rows` (4), `column-outlier-length` (30): a cell more than 2x its column's second-longest, at least 30 characters, in a column of at least 4 nonempty cells, does not size the column (the cap is the next-longest cell); leftover room then goes to the outlier's column. The "fits on one line" test still uses the REAL longest cell. Rejected: a percentile (meaningless with six rows), a cost
  penalty for wasted space (needs a tuned weight), and a default ratio of 2.5 (a cell twice the next one is already too much).
  A hand-written line break in the long cell is the escape hatch.
- RAW-TeX COUNT KLUDGE `column-count-raw-tex` (default on, labelled KLUDGE in code/README/changelog): `pandoc.utils.stringify` counts raw TeX as ZERO characters, so `\SIrange{10}{20}{\minute}` looked 17 characters narrower than it prints. Rules: `\SI{a}{u}` = number + unit word, `\SIrange` = "a to b" + units, `\num{a}`, `\ce{…}` = its text without commands, any other raw inline = its characters outside command names; a unit counts 2 characters per command in it. Whether it is retired is pending (section 8b).
- `table-style: spaced` (3.34.83; default off; `table-row-spacing` default 1.4): `\arraystretch` on a LaTeX longtable only when the filter estimates at least one wrapping cell (gap bigger than the line spacing, no rules). Zebra and rules shipped in 3.34.376. A styled caption or CSV attribute can enable the LaTeX header merger. Style spellings in prose and code do not enable it. [docs: reference.md, pipe-table column widths]
- `table-style`, `table-row-spacing` and the `table-chars` fallback follow the shared option layers. Invalid values are skipped. Both Python and Lua require a positive decimal integer in digits for `table-chars` after YAML decoding.
An unquoted YAML `0x78` is accepted as 120; a quoted `"0x78"` is skipped. Folder and per-install configuration outrank global metadata.
Why LaTeX-only and why characters: nothing about the printed width is known before TeX runs; characters are a fast, "good enough" guess, wrong for bold/italic/code, inline math, raw LaTeX, chemistry, images, other fonts and non-A4 pages. That is exactly what measure mode (section 5) exists for.

### Row style design (D207)

`table-style` selects one of `off`, `spaced`, `zebra` or `rules`. A single value keeps the existing
scalar setting and allows one value to override another at each layer. Invalid values fall through
to the next layer. A table can use a caption attribute or a CSV div attribute to override the document.

Zebra uses alternating row backgrounds in the writer's named palette. LaTeX uses `lightgray` and
the colortbl row colouring for longtable or the tabularray row background for longtblr. Typst uses
`silver` in a per-row fill and HTML uses `lightgray` on alternating body rows. Rules add horizontal
row separators. LaTeX uses the standard array rule width or tabularray's `hlines` default. Typst uses
the default stroke thickness. HTML uses the CSS `thin` border in the text colour. Word and ODT keep
their table styles and report one note per build when a requested style is skipped.

Not built: a smaller table font (`\small`, so wrapped cells take fewer lines) was listed as another way to make long rows
legible. It was not taken up as a `table-style` value.

## 5. Stage 5: measured widths, `column-estimate: count|measure` (3.33.332-333; lib/pdfmd_tables/measure.py, pdfmd_lua/table_measure.lua; tests/test_table_measure.py) [exists][docs: reference.md, pipe-table column widths]
- Default `count` (today's fast mode). `measure` (opt-in; also per table `{column-estimate=measure}`): pdfmd runs Pandoc once more with the build's own arguments and a dump role of `table_width.lua` that writes one measuring macro per cell; the SAME engine compiles it
  (LaTeX: boxes, `\the\linewidth`, longest unbreakable word per cell, twice `\tabcolsep` per column; Typst: `measure` + `typst query` of labelled metadata, inset and gutter measured). The real build's filter then runs the same algorithm in POINTS.
- For Typst, `pdfmd_tables.measure.prepare` moves the measurement source beside the
  document when the system temporary folder is on another drive or share. If the
  image cache is on another drive, its content-named pictures live in that temporary
  project. The measurement JSON still lives in the cache.
- The measuring filter opens images by filesystem name and writes Typst paths relative to the drive or share root on Windows.
- The extra Pandoc pass uses the build's resolved heap cap (3.34.285).
- Measured cells are assigned to physical columns, including native Pandoc row and column spans (3.34.281).
- Probes stay inside lists, blockquotes and the landscape scopes generated by markup (3.34.280). Typst sizes its probe block to the enclosing width, including inside a list in a blockquote (3.34.331).
- Cache: the measurement by hash of generated source + engine identity + options; balanced widths per table in `column-widths` of pdfmd's cache folder. An unchanged table costs one extra Pandoc pass, no engine run. `--verbose` reports measured/cached, line width, padding/gaps.
- Auxiliary-cache LaTeX PDF builds measure with the engine being tried. A fallback engine gets its own measurement and LaTeX export (3.34.327).
- Fallbacks: exports that run no engine (`--to latex`, Word, ODT, HTML, EPUB) keep `count` with one NOTE; a failed measurement, including a rejected Pandoc pass, keeps `count` for that build with one `column-measure-failed` warning naming the cause. A missing cell array, a malformed row, or a mismatch in row or cell counts triggers the count fallback and note for the affected table. An empty or malformed measurement file, or one without a table map, also uses count and reports the mismatch. The cache hand-off uses a hash-named JSON file from pdfmd's own cache and rejects files above the fixed 16 MiB format ceiling. Every measured cell must contain valid numbers.
- A missing ordinal affects only its table. The regression covers a missing first record followed
  by a second table with valid measurements.
- A code span's word is split at the spaces where the writer breaks it (`code_breaks` in table_measure.lua). Measured
  as one word, a multiword code cell forces its column wide (fixed 3.34.54).
- `column-outlier-length` and `column-word-floor-limit` KEEP their character meaning (they decide which cells are judged); the floor's cap in points = limit x the column's measured points per character. (Settled 2026-11-17.)
- Not built: Word and ODT, and `measure` as the default (section 8).

## 6. Cell tags and the attribute line (3.31.31-3.32.33; lib/pdfmd_tables/celltags.py, pdfmd_lua/cellalign.lua; tests/test_celltags.py, 64 test methods) [exists]
- Syntax decided with the author over three rounds. Tag found ANYWHERE in the cell, cut out with one adjacent space. Tokens: horizontal `l r c j`, vertical `t m b`, merge `<<` `>>` `^^` `vv` = "this cell belongs to the neighbour in that direction" (the arrow points at the OWNER of the content; chains followed; the region must be a rectangle, else WARN and no merge; an empty cell is never merged on its own). Full words and spellings accepted (`merge-up`, `merge_up`, `mergeup`, case-insensitive).
  A lone `c` is horizontal only (as shipped 3.31.52); with one other letter it takes the free axis (`mc`, `cm`, `lc`); `cc` = centre both; two letters on one axis = WARN.
- Delimiters: `&…&` is the recommended form (takes anything: `&mc&`, `&<<&`, `&^^,t,c&`, `&merge-up,top&`); `<…>` accepted for the alignment letters/words and the safe full-name merge forms such as `<merge-up, top, centre>` (3ez; never arrows: `<<<>` is ambiguous; `<br> <tr> <tt>` stay HTML; `<b>`/`<center>` are tags only when the cell has no closing tag);
  bare `<<` `>>` `^^` `vv` accepted when they are the ONLY content; `{…}` and `«…»` are opt-in. `table-tag-brackets` (default `angle,amp`). Rejected for clashes: `[]`, `[[ ]]`, `%%`, `:x:` (emoji), `@ ~ ^ _ * $` backtick. A literal tag is written `\<mc>`.
  (Note: `&…&` is also the base of the proposed `&command&` flavour idea of N146: collision rule decided there: cell tags win inside table cells.)
- Cascade (most specific first): cell tag > row/column entries of the ATTRIBUTE LINE under the table (`{col2: r,m  width=3cm  row3: height=1.5cm}`) > the separator row's colons > `table-align`/`table-valign` of the table > `pdfmd-options` > `--setup`. `cell-align: off` switches every cell tag and the attribute line off.
- Traps found while building: (1) the carrier of a tag in the AST MUST BE SHORT: Pandoc turns a pipe table whose source line is longer than its column limit (72) into a full-width dash-proportional table; canonical tags are `<pc c2 r2 hc vm>`, and the attribute line travels in the FIRST HEADER CELL (a block between the table and its `Table:` caption cuts the caption tie).
  (2) Pandoc reads `<merge-up>` as RawInline in markdown/gfm but `<merge.up>` as plain text; `^^` can pair with a later `^` as superscript: so the Lua filter never reads what the user typed, a pre-pass rewrites every spelling into ONE canonical tag.
  (3) LaTeX vertical alignment: array's `m{}`/`b{}` does NOT work (one baseline per row); tabularray's `t`/`b` are BASELINE alignments, true top/middle/bottom are `h`/`m`/`f` and every cell must start as `h`; `ht` is a MINIMUM; a longtblr without `caption={},entry=none,label=none` prints an empty "Table N:".
  (4) `cellalign.lua` runs AFTER the width filter (merged cells do not widen columns). (5) Typst needs the native table cell alignment. Pandoc's AST only stores the horizontal axis.
- Choices SHIPPED AND DOCUMENTED (README) but never explicitly confirmed by the author; put them in the decision queue only if they matter: the Markdown writers write a cell tag back as `&c&`; `table-valign` set draws every table through tabularray; a column with no width in an explicit `widths=` list is `*`; a covered cell's text is appended with `<br>` and a WARN.
- What the writers do today (README): spans come from Pandoc's own table model for HTML, Typst and Word, `\multicolumn`/`\multirow` for LaTeX; vertical alignment and heights: LaTeX (as `longtblr`, needs the `tabularray` package or the letters are ignored with one NOTE), HTML (`vertical-align`, `height`), Typst, Word and ODT; a table rebuilt as `longtblr` is raw LaTeX to every later filter. Pandoc reads a pipe table with a source line over 72 characters as FIXED widths from the dashes, so pdfmd cuts the padding of rows it rewrites and, if a line would newly cross 72, tells the filters to give the natural widths (`<pt nw>`).
- Absolute widths (3.34.374, D207): HTML uses a table width and scoped CSS on Pandoc's colgroup. CSS supplies the
  flexible columns in a mixed table. Typst uses a scoped table show rule and a block width, with `1fr` and `auto`
  tracks. The Table remains in the AST for later filters. Word and ODT finish the native table properties and columns
  using a private comment in the first cell. Literal marker text leaves the Office XML unchanged. Word updates the grid and cell widths using the sum of the physical
  columns a cell spans. ODT writes column styles. Office treats percentages as shares of the chosen table width or
  of the available width and starts automatic columns from Pandoc's proportions.
- Vertical alignment and minimum heights (3.34.375, D207): Typst combines horizontal and vertical alignment on
  the native cell. A zero-width track with invisible boxes supplies the row minima so wrapped content can grow a row.
  The older Pandoc Typst writer generates placeholder cells at spanned positions. Word uses `w:vAlign` and
  `w:trHeight w:hRule="atLeast"`. ODT clones styles for the affected cells and rows, setting `style:vertical-align`
  and `style:min-row-height`. A row's height overrides the table height, which supplies the default minimum for each row.
- The source and carrier readers validate each dimension and scope. Absolute lengths fit TeX's 16383 pt range. The relative multiplier is at most 16383, and a width percentage is at most 100%.
- Not built: a tool that writes tags into the source (section 8).
- nulabreport side: its `render_row` now draws row spans with `\multirow` (read in its source 2026-12-23, not build-tested
  here). Because pdfmd's cell filter runs BEFORE `nulabreport.lua`, a valign/height table is still a raw longtblr that
  nulabreport never styles: under `tablestyle: grid` pdfmd draws hlines/vlines itself, without copying nulabreport's
  padding or caption position.

### D247 justification and row height design

**Justified cells (built in 3.34.604).** The horizontal tokens are `l r c j`.
`justify` is the long name. An angle tag in a quoted HTML attribute stays literal.
HTML-looking delimiters inside code or maths do not hide an angle tag between the spans.
The `cell-tags` note describes the existing tabularray fallback for sizes and vertical
alignment. `table-tabularray-unavailable` describes the fallback for justification.
Separator colons still express left, centre or right. Use a cell tag such as
`&j&`, an attribute-line entry such as `{col2.align=j}` or `{align=justify}`,
or `table-align: justify` in `pdfmd-options` or `--setup`. Markdown writers
write cell tags and the attribute line back. Use each writer's ordinary
paragraph justification. Its final line starts at the normal leading edge,
so a one-line cell behaves like a left-aligned cell in left-to-right text.

| Writer | Native justification | Last line / one line |
| --- | --- | --- |
| LaTeX | tabularray `halign=j` | LaTeX paragraph fill leaves the final line ragged |
| HTML | `text-align: justify` | CSS's default final-line alignment is `start` |
| Typst | `par(justify: true)` with start alignment | Typst leaves the final line ragged |
| Word | paragraph `w:jc w:val="both"` | Word uses ordinary justification without stretching the final line |
| ODT | paragraph `fo:text-align="justify"` | The ODF final-line default is `start` |

**Row heights (built in 3.34.605).** Keep `grow` as the default. An existing `height=1.5cm`
or `row3.height=1.5cm` is a minimum in this mode. An explicit `pin` gives
the height to the row track and keeps content from increasing it. Table
rules or outside borders are separate from that track. The height still
comes from the existing table or row length. A mode without a length leaves
the row automatic.

Use `{height=1.5cm height-mode=pin row3.height-mode=grow}` and
`{row3.height=1.5cm row3.height-mode=pin}`. The dotted spelling follows
the current attribute-line parser, which reads independent `key=value`
entries. Reject a bare `pin` because it cannot name its scope.
Reject `height=1.5cm,pin` because it combines a length with an inherited
mode and cannot reset the mode by itself. Reject `row3: height=1.5cm pin`
because the colon-scoped form in the earlier sketch is outside the
shipped parser. Column height modes would give conflicting instructions to
one row, so mode scopes are table and row.

A cell tag `&pin&` or `&grow&` selects the mode for its physical row.
It can be combined with other tokens, for example `&j,pin&`. If cells in
one row disagree, read in source order, use the last mode and report
`cell-tags`. The pre-pass normalises a cell's row instruction into the
table carrier, including when merging covers that cell. A Markdown export
can express it as a row attribute. Precedence is cell tag, row attribute,
table attribute, `pdfmd-options` and configuration (`--setup`), then
`grow`. Height and mode cascade independently. Row 1 is the header.
`cell-align: off` leaves the new syntax literal like other cell tags.

| Writer | Pin mechanism and probe | Taller content |
| --- | --- | --- |
| LaTeX | `ht` with `rowsep=0pt` alone grew in tabularray. An exact track uses a fixed-dimension box and trimclip with tabularray's strut suppressed. | Clips visually. PDF text extraction can still see clipped text. |
| HTML | A constrained inner box held its row in WeasyPrint. `height` or `overflow` on a table cell alone cannot constrain its intrinsic height. | Clip the inner box with `overflow: hidden`. Browser layout still determines borders and padding. |
| Typst | A native fixed row track with a sized, clipped inner block kept its size in Typst 0.15.1. | Clips the inner block. An unwrapped cell or percentage-height inner box did not clip in the design probe. |
| Word | The Pandoc DOCX package was inspected. The exact form is `w:trHeight w:hRule="exact"` instead of `atLeast`. | Word's exact rule requests clipping. Application rendering was outside the probe. |
| ODT | The Pandoc ODT package was inspected. The fixed row style uses `style:row-height` and disables `style:use-optimal-row-height`. | The reader decides how to display overflow. Application rendering was outside the probe. |

The document option and setup row are named `table-height-mode`.
The row instructions travel in the existing table carrier. In HTML, Typst and
LaTeX a cell spanning a pinned track gets a clipping allowance equal to the sum
of the declared heights it spans. Growing tracks can still grow for their own
cells. The tabularray pin macro is enabled only when the matching header was
prepared. If trimclip is unavailable, tabularray keeps the height as a minimum.
`table-height-pin-unavailable` records writers that cannot apply the requested
pin. `table-height-overflow` reports one ODT note when an inline object's
declared frame alone exceeds its pinned row. Guessed wrap counts are
insufficient evidence for an overflow note. `table-height-mode-invalid`
reports an invalid document mode and falls back to `grow`.

**Shrink-to-fit (built in 3.34.606).** `table-height-shrink` defaults to off.
The table and row attribute key is `height-shrink` (`on` or `off`).
`&shrink&` / `&no-shrink&` belongs to the owner cell alone, even for a span,
and overrides row, table, document and configuration. Shrink does not affect
grow mode or automatic heights. Spans use the existing sum of declared heights.
The Pandoc 3.1.3 Typst writer flattens spans, so a fitted cell uses one track.
`table-height-shrink-min` defaults to 50 and takes a whole percentage from
1 to 100. The table and row key is `height-shrink-min`. The floor is a scale
of the existing layout, which also scales line spacing and inline objects.
Width allocation still sees the original content. Both keys have setup rows.

| Writer | Capability and overflow at the floor |
| --- | --- |
| LaTeX and Beamer | Tabularray measures the finished paragraph box. Scale both axes with graphicx and retain the column width. Trimclip clips at the existing pin boundary once the floor is reached. Without tabularray and trimclip, use the existing pin fallback. |
| Typst | Measure content at its available width. Use a native scale transform for overflow, include descenders, and retain the fixed track and clip box. At the floor the box still clips. |
| HTML, HTML slides and EPUB | CSS keeps the clipped inner box. Static CSS has no automatic vertical text fit. |
| Word | Retain the exact row rule. `w:fitText` is a width fit. |
| ODT | Retain the fixed row style. There is no verified text-height fit in a Writer table, so pdfmd does not emit `style:shrink-to-fit`. |
| Markdown and other Pandoc writers | No shrink. Markdown writes the cell tags and attributes back. A GFM table that becomes HTML may need conversion to pipe syntax before it can be read back. Other writers use their existing pin fallback. |
| Native PDF | The source stays literal. No exact row heights or shrink. |

`table-height-shrink-unavailable` reports one note for an active request
on a writer without height fitting. `table-height-shrink-invalid` reports
an invalid document switch or floor and falls back to the default. Local
invalid values use the existing `cell-tags` diagnostics. Prepared inputs
are checked when source preparation finds shrink carriers, including those
introduced by note expansion, or when the document enables shrink. Builds
without a request skip the extra reads.

### What tags promise

The source pre-pass recognises pipe tables, including inside blockquotes. It keeps
their quote markers and skips quoted code fences (3.34.519). A table that starts a
list item keeps the list marker when its first row is edited (3.34.522). Grid tables use Pandoc's own syntax and span model, and the native
tier reads the pipe-table tags and the attribute line as ordinary source text. A pipe table with tags for
horizontal alignment and spans reaches later Lua filters as a Pandoc table with the spans already in its cells.
Per-cell horizontal alignment is also expressed in raw LaTeX where Pandoc's LaTeX writer needs it.

A pipe table rebuilt as tabularray `longtblr` reaches later filters as a raw LaTeX block. Beamer's writer
places the block inside its frame. A downstream `Table` handler, including the route that makes
nulabreport's `labtabular`, skips the block. pdfmd still forwards `tablekeep` metadata. The later filter
cannot apply it through a `Table` handler to that block. pdfmd draws the rebuilt table's rules itself when
`tablestyle: grid` is set.
The regression uses project-filter stand-ins to check the hand-off on both Pandoc versions.

Pandoc 3.1.3's Typst writer flattens spans. The newer writer can emit invalid Typst when a span covers an
entire row. Pandoc 3.13 was checked with a header span covering the next row, which emitted a stray comma
even without an attribute line.

## 7. Keeping a table on one page (`table-keep`, 3.30.2; tests/test_table_keep.py) and CSV tables
- `--table-keep N` / `table-keep` is ONLY a pass-through (`-M tablekeep=N`) to nulabreport's Lua filter (default 10 rows there; 0 = let every table break; per table `{.keep}`/`{.nokeep}`/`{keep=N}`, or `keep=N`, `.keep`, `.nokeep` on a `.csv` div). For any other document it does nothing. Caption attributes need Pandoc 3.8.2+; an older one prints the braces in the caption.
- Limits (grid tables, a row count and not a height, no Word effect) are in section 8. `tablekeep` also does not reach
  nulabreport's own `\chemicals`, `\prelabphysical` and `\prelabhazards` tables or a hand-written `labtable`.
- Not built: orphan and widow control, keeping by height, keeping grid tables whole (section 8).
- Spreadsheet expansion honours the document limit policy and any tighter enclosing build limit (3.34.362).
- In Pandoc builds, CSV and spreadsheet paths resolve within the document or a trusted
  folder by default. The tool-path permission allows outside paths. Only pdfmd's
  writer variable supplies the map of converted CSV files to the Lua filter.
  Extraction checks and live rendering use the same approval step. Extraction checks
  search the build's resource directories for direct CSVs and the source part's
  directory for workbook files. A standalone
  CSV input goes through Pandoc's CSV reader.
- Captions: `table-captions`, `table-caption-label`, `table-caption-need-label`, `table-caption-words` and
  `table-caption-colon-words` are listed in the reference. The caption filter consumes an adjacent single
  bold span and can take a short colon caption under GFM. Candidate detection follows list and quote
  prefixes (3.34.523). The scan considers both literal and entity-decoded spellings
  and allows emphasis around the whole label word. The AST rule requires
  a complete label word at the start, so emphasis splitting it across
  inline nodes leaves the paragraph alone when a label is required.
  A fractional YAML count is truncated towards zero and reports one
  `table-caption-colon-words-truncated` note. Validation happens before the scan
  and the `off` return, so malformed values that fail validation still stop a
  build without a caption candidate.
  `table-caption-words` and `table-caption-colon-words` are typographic settings with ordinary precedence,
  so a document or folder may raise them above the user's values (D228).
- The CSV display cap is independent from table repair. The default `ends` retains the first items and
  the last ⌊√cap⌋; caps below three and `head` keep the first items only.
- CSV tables (`::: {.csv file=… widths=…}` or `.tsv`, lib/pdfmd_lua/csv_table.lua; Pandoc turns a typed tab into spaces, so `inline_tabs` hands tabs over as a private character): auto width unless `widths="5,1,1"`/`30%,60%` or a second data row of unequal dashes; a `widths=` count that differs from the column count is repaired: the filter accepts `*` for a free column, fills unspecified widths and WARNS (lib/pdfmd_lua/csv_table.lua). A header shorter than the data keeps every column (the extra ones get an empty header) without a warning; a `widths=` list shorter than the columns is repaired with one (probed 3.35.92). A `widths=` word that is not a size is ignored without one.

## 8. Open work (nothing is promised)

### Orphan and widow control for tables
Not built. LaTeX only, for every table whatever its length: never leave one body row alone at the top or bottom of a
page (the first two body rows stay with the header, the last two stay together). The repeated header stays and breaks
fall between rows. It is opt-in (decided 2026-12-03); whether it becomes a default is looked at with the 4.0 list
(docs-and-4.0.md). No setting name is chosen.
- Nothing about the mechanics has been tried. Pandoc ends each row with `\\`, so a filter cannot write `\\*`. Turning the
  table into a RawBlock takes it away from project filters.
- Candidates to try in scratch first: a longtable patch in an auto header (a `\LTpost` or `\LT@sep` penalty, or a
  redefinition of `\\` inside the environment), a Table attribute read by a LaTeX-side hook, or a RawBlock wrapper only
  when no other filter has claimed the table.

### Keeping a table whole by its height
Not built (postponed). A row count does not measure height: ten rows of wrapped cells can be most of a page. The rule
would keep a table whole when its estimated height (the lines the width filter already computes per row, against the
lines per page from paper, margins and font size) is at most a share of the text height.
- Working setting name `table-keep-height`, a percentage, 0 = off. 25 % is a proposal (section 8b); 35-40 % was judged
  too much. `table-keep: N` stays as the explicit override in rows. A longer table gets only the orphan control above.
- pdfmd keeping short tables whole itself, for any document and not only by forwarding `tablekeep`, was answered "not
  now" (2026-11-16). It has the same mechanical problem as above, and a `\\*` run longer than a page gives an overfull
  page. Word has no effect from either.

### Keeping grid tables whole
Not built; the work is mostly in nulabreport's `labtabular`. `tablekeep` is silently ignored for `tablestyle: grid`.
- Cause: longtable adds its own break point (`\LT@sep`, a negative penalty and a skip) after every `\hline`, so `\\*` is
  not enough.
- Tried: `\\* \hline\noalign{\penalty10000}`; a four-row table still split 3 / 1.
- Needed: no break after an `\hline` while a keep flag is set, or a local redefinition of `\LT@sep`.

### A true width estimator
Not built. An estimate of the printed width of maths, raw HTML, markup, chemistry and raw TeX for the `count` mode,
which would replace the fixed guesses of `table_width.lua` and the raw-TeX count. `measure` already answers this for
LaTeX and Typst PDF builds, and `count` keeps its guesses on purpose as the fast, imperfect mode.

### Measured widths for Word and ODT
Not built. The idea is to measure through LibreOffice; no method has been worked out or tried. Today `measure` gives
these exports one `column-measure-unsupported` note, and pdfmd balances no Word or ODT table by content (it only clears
equal shares back to the writer). The algorithm needs, per cell, the natural width and the widest unbreakable word, and
the line width and column padding, in points (section 5).

### Measured widths as the default
Not built. Decided for 4.0, after validation (2026-12-03); the flip is listed in
[docs-and-4.0.md](docs-and-4.0.md), "Defaults to review at 4.0". Cases named for validation when the mode was designed:
uneven cells, a long note among short cells, bold, italic, code and maths, `\SI{}` and `\ce{}`, an image in a cell, A5
and landscape, every LaTeX engine and Typst, `count` output unchanged, and the time of a rebuild with a warm cache.

### A dash template line inside a `.csv` block
Not built. A line such as `---+--+------` under the header, read as another spelling of `widths=`. Today it becomes a
data row. The comma form (a second data row of dash cells) already works, as does `widths="3,2,6"`.

### A tool that writes cell tags into the source
Not built. No design exists beyond the wish. `--fix-tables` writes repaired tables and the `<<` tags of a box title,
nothing more.

### Stacked cards for a table too wide for its output
Not built; a proposal. A table that does not fit would be printed as one block per row of `Column: value` lines, as a
terminal reflows a narrow table. Meant for the txt, ascii and terminal writers, perhaps narrow HTML or PDF. Opt-in, and
the old output stays the default. Not designed: the setting, what counts as too wide, and which outputs take part.

### Markdown inside raw LaTeX: what is left
Not built. This is here because the feature grew out of cell contents. Built: `\md{...}` and `\begin{md}...\end{md}`
(3.32.0; README "Markdown inside raw LaTeX", `md-macro: on|off`, lib/pdfmd_lua/md_macro.lua, which runs before crossref
and citeproc). Left:
- nulabreport's macros taking `\md{}` (its repository; its citations filter notes that a later `\md` argument can hand
  its inlines to the same staging).
- The built-in renderer without Pandoc.
- The text pre-passes inside the macro, which work on the source before the filter parses the argument. Probed 3.35.92:
  inside `\begin{md}` an ASCII table is not repaired (it comes out as one column) and a cell tag prints as text, while
  Lua filters such as `linebreak` do act. Includes and embed blocks inside the macro are unchecked.
- Traps to keep: a `|` inside `\md{}` in a pipe cell is written `\|`; a lone brace in a code span needs `\begin{md}`; a
  file with no front matter that uses `\md` must be read by the `markdown` reader. An identity `.sty`, so that the source
  compiles without pdfmd, was rejected.

### Office sizing ranges
Not built. The Office table numbers have no limits: a 1 pt font, a very large row height and an enormous shrink floor are
all accepted. Kept so until measured: find what each writer does across the range, then make any limit a setting.

## 8b. Decisions pending (format: question / options / recommendation / what it blocks). Never mixed into "Current truth".
1. The default share of a page for keeping a table by height: 25 % (proposed), another share, or off until asked for.
   Recommendation: 25 %. Blocks: that feature only.
2. When `measure` becomes the default, the raw-TeX count (`column-count-raw-tex`): delete it, or keep
   it for `count` builds and the exports that cannot measure. The advice behind the 4.0 decision
   was to keep it for `count` mode and fallbacks; the accepted line does not mention it. Recommendation: keep it while
   such exports use `count`. Blocks: the 4.0 flip.
3. Should `linebreak` also be a `--no-auto` word? `--no-linebreak` already exists. Recommendation: no. Blocks: nothing.
4. The shipped choices of section 6 and the word-ceiling margin of 25 % of the line were never explicitly confirmed.
   Recommendation: leave them unless one bites. Blocks: nothing.

## 9. Rules and answers not to re-ask
- The `column-` family is the naming scheme; a whole table's width is `width=` on the attribute line, and a document-wide key,
  if ever wanted, would be `table-width`. `table-widths` stays accepted for ever (shipped in 3.25.0).
- Three width modes and explicit widths on the attribute line; no combined modes (decided 2026-12-03).
- Bare `pdfmd` with no argument never reads stdin (`pdfmd -` does). No `table-word-floor: off` in nulabreport: a report that came out wrong is traceable, because the stamp carries both versions.
- Never hardcode a behaviour number; the five declared guesses are the author's explicit exception. Long keys of the persona commands (`--border`, `--format`…) are accepted in plain pdfmd only when no downstream program has the key.
- `table-colons` default is `ignore`; `table-repair` default is `pandoc` (today's behaviour) and every repair WARNs; the source file is never rewritten except by `--fix-tables`.
- Push/release rules: D150 (pushes need the author's go; the old wait-for-the-tables-line rule is superseded).
- D247 (3.34.606) keeps shrink opt-in and preserves the existing pin fallback for
  writers without vertical fitting.

## 10. Entries behind this file (history; read only for the story)
3dj (plan 2026-10-26: 9 decisions), 3dl (word floor/ceiling/outlier, nine additions, raw-TeX kludge), 3cf (table-keep), 3ge (measure design, mechanical choices of 2026-11-17), 3el (ASCII repair), 3fa and 3ez (cell tags, prototype answers), 3dc (`\md{}` inside cells: Markdown in a raw TeX wrapper is parsed),
v3.34.512 (quoted cell tags), v3.34.381 (layered table and measurement notes), D207, v3.34.349 (absolute widths) and v3.34.350 (vertical layout), v3.34.350a (tag compatibility), v3.34.351 (zebra and rules), v3.34.351a (width modes), N145 (measured widths took a multiword inline-code cell as one word: fixed 3.34.54), N144 #10-13, D84 #4, D103 #5 (measure as opt-in, kludge kept as fast mode), D106 #1 (built overnight), D247 (justification and row-height modes), D228 (box tables restored, caption word limits), D254 (stacked cards).

## 11. Documentation coverage (2026-12-05)

The reference covers the table settings in the setup inventory, including the two width aliases,
pipe and foreign repair, cell tags and row-height modes, caption detection, filter-specific table keeping,
and CSV display and spreadsheet options. The recipes include a flattened box example. A docs consistency
test builds the marked examples in the reference and the box recipe with the checkout's pdfmd.
The Pandoc grid, simple and multiline forms share one example. The HTML measure example exercises
the documented count fallback. Engine measurement is covered by the table measurement tests.
