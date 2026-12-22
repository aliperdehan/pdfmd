---
title: Markdown tables and column widths
type: reference
summary: How pdfmd reads Markdown tables, decides column widths, counts or measures cells, styles and captions tables, and repairs broken ones.
covers: [column-widths, table-widths, --no-auto tablewidth, column-estimate, table-chars, column-word-floor, column-word-floor-limit, column-word-ceil, column-ceil-margin, column-outlier, column-outlier-rows, column-outlier-length, column-count-raw-tex, table-colons, table-repair, --table-repair, --fix-tables, table-ascii, table-box-max-bytes, --read-cap, table-style, table-row-spacing, table-captions, table-caption-label, table-caption-need-label, table-caption-words, table-caption-colon-words, table-keep, --table-keep, tablekeep, table-unparsed, table-mismatch, table-ascii-mixed-box, table-box-limit, table-measure-shape, column-measure-failed, column-measure-unsupported, table-style-office, table-caption-colon-words-truncated]
status: draft
code:
  - lib/pdfmd_lua/table_width.lua:1-22@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:34-68@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:161-183@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:410-484@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:493-507@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:553-595@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:602-680@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:700-728@2ea71887cbe0
  - lib/pdfmd_lua/table_width.lua:757-834@2ea71887cbe0
  - lib/pdfmd_tables/settings.py:125-165@2ea71887cbe0
  - lib/pdfmd_tables/settings.py:272-386@2ea71887cbe0
  - lib/pdfmd_tables/settings.py:388-419@2ea71887cbe0
  - lib/pdfmd_tables/settings.py:511-553@2ea71887cbe0
  - lib/pdfmd_tables/settings.py:1005-1127@2ea71887cbe0
  - lib/pdfmd_tables/prepass.py:19-30@2ea71887cbe0
  - lib/pdfmd_tables/prepass.py:176-230@2ea71887cbe0
  - lib/pdfmd_tables/prepass.py:238-369@2ea71887cbe0
  - lib/pdfmd_tables/measure.py:26-77@2ea71887cbe0
  - lib/pdfmd_tables/measure.py:149-166@2ea71887cbe0
  - lib/pdfmd_tables/measure.py:188-300@2ea71887cbe0
  - lib/pdfmd_tables/captions.py:9-26@2ea71887cbe0
  - lib/pdfmd_lua/table_caption.lua:7-19@2ea71887cbe0
  - lib/pdfmd_lua/table_caption.lua:111-201@2ea71887cbe0
  - lib/pdfmd_tables/command.py:83-95@2ea71887cbe0
  - lib/pdfmd_tables/command.py:268-282@2ea71887cbe0
  - lib/pdfmd_tables/command.py:302-423@2ea71887cbe0
  - lib/pdfmd_tables/ascii.py:75-90@2ea71887cbe0
  - lib/pdfmd_tables/ascii.py:212-276@2ea71887cbe0
  - lib/pdfmd_bridge/__init__.py:185-189@2ea71887cbe0
  - lib/pdfmd_lua/weasyprint.lua:21-43@2ea71887cbe0
---
# Markdown tables and column widths {#tables-widths}

pdfmd reads tables written in Markdown and decides how wide each column should be on the page. This page covers the
table forms the reader accepts, how column widths are chosen, how cells are counted or measured, table styling,
captions, keeping small tables on one page, and the repairs pdfmd makes to broken tables. Cell tags (`{width=...}`
inside a cell) are on [Cell tags](#tables-cell-tags); `.csv` blocks are on [CSV tables](#tables-csv).

## The five stages a table passes through

A table in your source file passes through five stages before it appears in the PDF:

1. **Text pre-passes** repair Markdown in memory. They never touch the file on disk. They skip code fences, comments,
   YAML front matter, raw blocks, maths and `.csv` div data; warnings cite the source line.
2. **Pandoc reads it** and produces the document tree.
3. **Lua filters** decide widths and cell layout. `table_width.lua` balances columns; `table_caption.lua` turns bold
   lines into captions.
4. **The writer draws** the table for the output format (LaTeX, Typst, HTML, Word, ODT, EPUB).
5. **An optional measuring run** (LaTeX or Typst only) measures formatted cells so widths can be set from real
   rendered sizes. This is `column-estimate: measure`; see [Counting versus measuring](#counting-versus-measuring).

## Table forms the reader accepts

With `--from markdown` (Pandoc's Markdown reader), pdfmd accepts all four Pandoc table forms:

- **Pipe tables** — the `| a | b |` form with a `---|---` separator row.
- **Grid tables** — `+---+---+` borders. These can express cell spans and blocks inside cells.
- **Simple tables** — aligned columns with a header rule.
- **Multiline tables** — cells that wrap over several lines.

With the default `gfm` reader, only pipe tables are read. A grid table under `gfm` triggers the `table-unparsed`
warning.

## How the reader treats dash widths

The number of dashes in a pipe-table separator row tells Pandoc something about column widths — but only under
conditions:

- The Markdown reader reads dash widths **only when the table's source line is longer than 72 columns**. A short
  separator line gives every column `ColWidthDefault` (no opinion).
- The `gfm` reader gives every column `ColWidthDefault`, regardless of dash counts.
- pdfmd reads a file with no front matter and no linked metadata as `gfm`, **unless** it detects Pandoc-only syntax
  and switches to the Pandoc Markdown reader. Since 3.32.4 a global metadata file no longer counts as "linked".
- Grid tables: Pandoc writes widths as fractions of 72 columns. An equal-column grid table is "no opinion" for the
  width filter.
- Non-LaTeX writers (Typst, HTML, Word, ODT, EPUB) show equal thirds for a long-line `---|---` separator unless the
  filter clears the widths to `ColWidthDefault`.

## How column widths are chosen

The width filter (`lib/pdfmd_lua/table_width.lua`) runs after Pandoc has read the table. Its decision order:

1. **`--no-auto tablewidth` or `column-widths: keep`** — the filter does nothing. `keep` also switches the
   measurement floor off. A `.csv` table with `widths=` is untouched whatever the mode.
2. **Equal or default dashes ("no opinion")** — if the sum of the longest cell plus 3 characters per column fits the
   line budget, the table gets its natural width. Otherwise the filter searches for widths that give the **fewest
   lines**, subject to guards (word floor, word ceiling, outlier rule), sampling up to 200 rows.
3. **Unequal dashes ("the author's choice")** — the widths are kept, but the guards still act. `force` ignores the
   dashes entirely.

### The line budget

pdfmd (`lib/pdfmd_tables/settings.py`) works out how many characters fit on one line and hands the number to the filter:

```
chars per line = available width / (0.45 × font size), floored
```

The available width comes from the paper size, orientation, margins and font size. When the layout cannot be
resolved (custom template, context writer, two-column), `table-chars` (default 95) is used instead.

### Guards

All guards are on by default. They stop the balancing from producing columns that look wrong:

- **Word floor** (`column-word-floor`, default on; `column-word-floor-limit`, default 16 characters): for
  author-chosen (unequal-dash) widths, a column narrower than its longest word is raised to that word, with the
  minimum capped at the limit so a very long word such as a URL is not protected from breaking. (For balanced tables,
  the floor is the column's longest word up to its cap, with no limit.)
- **Word ceiling** (`column-word-ceil`, default on; `column-ceil-margin`, default 25% of the line): for
  author-chosen (unequal-dash) widths, a column wider than its longest cell plus the margin gives its excess back to
  columns that need it. Set `column-word-ceil: off` or `column-ceil-margin: 0` to disable.
- **Outlier rule** (`column-outlier`, default ratio 2; `column-outlier-rows`, default 4; `column-outlier-length`,
  default 30 characters): for each column with at least `column-outlier-rows` non-empty cells, if its longest cell is
  at least `column-outlier-length` characters and more than `column-outlier` times longer than its second-longest
  cell, that column is capped at its second-longest cell while balancing (leftover room after other columns unwrap
  still goes back to it). Set `column-outlier: 0` to disable.
- **Raw TeX count** (`column-count-raw-tex`, default on, labelled KLUDGE): cells containing raw TeX commands like
  `\SI`, `\SIrange`, `\num`, `\ce` are counted by what they print, not by their source length.

### Hardcoded guesses

The author declares these as guesses, not settings:

- `FALLBACK_BUDGET = 95` characters per line when the layout is unknown.
- `PER_COLUMN_OVERHEAD = 3` characters added per column for padding.
- `MATH_LENGTH_DIVISOR = 3` — inline math source length is divided by 3 when counting.
- `SAMPLE = 200` rows — long tables are judged on an even sample.
- Search steps `{1, 2, 4, 8}` — the balancing search tries these step sizes.

## Width modes: `column-widths`

The setting `column-widths` (older name `table-widths`, still read) controls how the filter treats dash widths:

- **`auto`** (default) — preserves deliberate unequal dash widths, subject to the guards. Equal or default dashes
  get the balancing treatment described above.
- **`keep`** — preserves whatever widths Pandoc read, skips the guards. Use this when you have set widths by hand
  and want them exactly.
- **`force`** — balances all columns regardless of dash widths.

You can set this globally (config file, `--setup`, front matter `pdfmd-options`) or per table with a caption
attribute (Pandoc 3.8.2 or newer):

```markdown
| Name | Value |
|------|-------|

: Caption {widths=force}
```

A separate attribute line below the table or its caption can also use `col2.width=3cm` or `widths="25% 3cm * auto"`.

`--no-auto tablewidth` switches the filter off entirely. In front matter, `pdfmd-options: false` replaces the
linked metadata map.

## `table-colons`: ignore or count

By default (`table-colons: ignore`), the filter ignores alignment colons in the separator row when computing
proportions. With `table-colons: count`, colons are included in the dash-count ratio, which can shift widths.

## Counting versus measuring

The setting `column-estimate` decides how the filter knows how wide a cell's content is:

- **`count`** (default) — estimates characters per line from paper size, orientation, margins and font size. The
  formula is `available width / (0.45 × font size)`, floored. When the layout is unresolvable, falls back to
  `table-chars` (default 95).
- **`measure`** — opt-in for PDF builds with a real engine (`pdflatex`, `xelatex`, `lualatex`, `tectonic`, or
  Typst). The engine measures each formatted cell and reports the line width, padding and gaps.

### `table-chars`

`table-chars` is a positive whole number in decimal digits. It is the fallback characters-per-line budget when the
layout cannot be resolved. YAML hex scalars are accepted: `0x78` is read as 120. A quoted string `"0x78"` is
skipped. You can set it per table with `{table-chars=120}` (Pandoc 3.8.2+) or on a `.csv` div; a resolved layout
budget still wins over a per-table `{table-chars=...}`.

### Measure mode

To use `measure`, set `column-estimate: measure` globally (config, `--setup`, front matter) or per table with
`{column-estimate=measure}`. pdfmd then:

1. Runs a **dump pass** with the same engine and options, asking the Lua filter to report table dimensions.
2. Compiles the document to get the measurement.
3. Caches the result by generated source, engine identity and options.
4. Feeds the measurements back to the width filter via `-V pdfmd-column-measurements=<cache-name>`.

For **LaTeX**, the engine measures each formatted cell, unbreakable words, line width, and `2×\tabcolsep` per
column. Probes keep list, quote and landscape layout.

For **Typst**, contextual measure calls plus labelled metadata via `typst query`. Measures inset and column gutter.

If measurement is missing or has the wrong shape, pdfmd falls back to count and emits a `table-measure-shape`
note. If measurement fails, it falls back to count and emits a `column-measure-failed` warning.

Exports (`--to latex`, `--to typst`, `--to docx`, `--to odt`, `--to html`, `--to epub`) run no engine: they keep
count mode and emit one `column-measure-unsupported` note.

With `--verbose`, pdfmd reports measured or cached widths, line width, padding and gaps per table.

### Cache

Measurements are cached by generated source, engine identity and options. Balanced widths per table are stored
under the `column-widths` folder in the cache directory. A cache hit skips the measuring run.

## Table style: `table-style`

The setting `table-style` controls visual styling:

- **`off`** (default) — no extra styling.
- **`spaced`** — adds space between rows in wrapping LaTeX longtables, using `\arraystretch` with
  `table-row-spacing` (default 1.4).
- **`zebra`** — alternating row colours. In LaTeX, adds `\usepackage{colortbl}` and `\rowcolors`. In Typst, fills
  alternate rows. In HTML, adds a class and a `<style>` block.
- **`rules`** — horizontal rules between rows. Same writers as `zebra`.

Word and ODT keep the style setting but skip zebra and rules, emitting a `table-style-office` note. You can set
the style per table with `{table-style=zebra}` or on a `.csv` div. `--no-auto tablewidth` disables styles.

`table-row-spacing` (default 1.4) controls the `\arraystretch` value for `spaced` style. It is a decimal of at
least 1.

## Table captions

pdfmd can turn a bold line next to a table into a caption. The setting `table-captions` controls this:

- **`note`** (default) — changes nothing, but says once how many lines would have been captions.
- **`on`** — makes the caption.
- **`off`** — silent, no captions, no note.

A caption candidate is a paragraph that is entirely one bold span starting with a label word (like "Table" or
"Tabelle"), optionally followed by a number and punctuation. It must stand immediately above or immediately below
an uncaptioned table. The label and number are cut off by default (`table-caption-label: strip`); set
`table-caption-label: keep` to leave them.

A trailing `{#tbl:id}` becomes the table's identifier.

Related settings:

- `table-caption-need-label` (default `on`): when `on`, the bold line must start with a label word. When `off`,
  any bold span qualifies.
- `table-caption-words`: extra label words beyond English and the document language.
- `table-caption-colon-words` (default 0, GFM): when greater than 0, a short paragraph starting with `: ` counts as a
  caption under GFM.

Label words are built from English first, then the document language, then any extras. The filter sorts them
longest first so "Tableau" is tried before "Table".

## Keeping a table on one page: `table-keep`

`--table-keep N` sets the Pandoc metadata `tablekeep=N` for a Lua filter that reads it (the `nulabreport` filter
keeps a table of up to N body rows on one page, defaulting to 10 there when unset; `0` lets every table break).

Priority: CLI flag > `pdfmd-options` > `--setup` > existing metadata. Per table, you can use `{.keep}`,
`{.nokeep}` or `{keep=N}` in the caption or on a `.csv` div. Caption attributes win over div attributes.

`tablekeep` is only a pass-through to a Lua filter. For any document that does not use `nulabreport`, it does
nothing. There is no effect on Word output.

## Repairing broken tables

### Separator normalisation

Before Pandoc reads the file, pdfmd normalises suspect separator rows:

- En dashes become 2 hyphens; em dashes become 3; minus, figure and unicode hyphens become 1.
- `=` becomes `-`; `+` becomes `|`.
- `": - :"` becomes `":-:"`.

Grid tables, code blocks, comments, YAML, raw blocks, maths and `.csv` div data are left alone. GFM masks HTML div
blocks.

### `table-repair`

When a pipe table has a mismatched header or separator, `table-repair` decides how to fix it:

- **`pandoc`** (default) — leaves the bytes as received but notes the mismatch.
- **`header`** — pads or cuts rows to match the header's column count.
- **`widest`** — pads to the highest column count found.

Both `header` and `widest` make outer pipes consistent, insert a `---` separator if missing (when all rows have the
same column count), and add an empty header if a table has a separator at the top and at least one body row. Quoted
tables keep their prefixes. An ATX heading ends the scan. GFM masks named HTML blocks. Notices print under
`WARN  table-repair:` with the original line number (diagnostic IDs `table-repair` and `table-mismatch`).

Set the mode with `--table-repair MODE` or in `pdfmd-options`.

### `table-unparsed`

When a block looks like a table but Pandoc did not read it as one, pdfmd emits `table-unparsed`. Reasons include:
no separator row, no header row, header/separator count mismatch, `+` separator, non-standard separator spelling,
pipe tables disabled, or gfm does not read grid tables.

### `--fix-tables`

`--fix-tables FILE` saves normalised pipe and box-drawing tables with a backup. `--dry-run` shows the diff without
writing. `--table-repair header` or `--table-repair widest` saves row repairs too.

### `table-ascii`

Box-drawing tables (from NotebookLM, psql, MySQL, Org-mode) are repaired by `table-ascii`:

- **`repair`** (default) — reads closed box-drawing tables (heavy, double, rounded), multi-line boxes with
  horizontal Unicode rules, psql output, MySQL output, and Org-mode tables. Emits a WARN per table.
- **`note`** — reports and leaves the table as-is.
- **`off`** — skips entirely.

Six spellings are repaired: ASCII without inner `+`, box-drawing, psql, MySQL, Org-mode, and pipe lines with no
separator. A mixed box (closed corners plus bare rules) emits `table-ascii-mixed-box`. A title over a rule opens a
spanning header. `table-box-max-bytes` (default 16 MiB) caps the box size; `--read-cap table-box-max-bytes=COUNT`
overrides it.

Org tables: `#+CAPTION` becomes the caption and `#+NAME` becomes the id when it matches `tbl:...`; alignment cookies
set alignment; `#+TBLFM` is dropped with a warning.

## HTML-engine PDF tables

When building PDF through Calibre or WeasyPrint, tables behave differently from the LaTeX path:

- The table is drawn at its natural width, centred as LaTeX sets it.
- Calibre captions are up to 4 inches wide.
- WeasyPrint captions are as wide as the table (at least 4 inches) and break between words.
- WeasyPrint rules go into header-includes; `--include-in-header` replaces them.

## Keeping one table out

To keep a table as Markdown (not convert it), put `<!-- pdfmd: ignore -->` on the line above the table or `.csv`
block.

## NotebookLM box tables

NotebookLM exports tables as box-drawing characters. pdfmd's `table-ascii` repair handles them. To preview what
would change, run:

```sh
pdfmd --fix-tables report.md --dry-run
```

For very large boxes, `table-box-max-bytes` (default 16 MiB) prevents runaway memory use. Override with
`--read-cap table-box-max-bytes=COUNT`.

## Related

- [Cell tags](#tables-cell-tags) — `{width=...}`, `{height=...}`, alignment inside a cell.
- [CSV tables](#tables-csv) — `.csv` blocks and their conversion commands.