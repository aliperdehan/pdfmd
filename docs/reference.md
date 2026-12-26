# pdfmd reference

Convert Markdown documents to PDF (or other formats) with Pandoc.

`pdfmd --doc generated` opens this version's generated reference index with offline links to its pages.
Use `pdfmd --doc generated/options` for command-line flags, or choose
`generated/settings`, `generated/help-topics`, `generated/diagnostics` or
`generated/gaps` from the `--doc` list. These pages are available from a
checkout, wheel or zipapp. `--print` writes Markdown and `--path` gives the file path.

## Examples

```
pdfmd report
pdfmd slides -p
pdfmd /path/to/report.md -d
pdfmd Downloads -b -f "DejaVu Serif"
pdfmd Downloads -b --recursive
pdfmd book -r -o book.pdf
pdfmd report#methods            (parts mode: build one part; `@` does the same: report@methods)
pdfmd animp                     (a unique start of a name or title works, with a WARN)
pdfmd doc#onlyapart             (just the section "Only a Part"; also in parts mode)
pdfmd chapter.md -y metadata.yaml
pdfmd book -r -y
pdfmd notes.md -o notes.html
pdfmd notes.md --to typst -o notes.typ
pdfmd slides.qmd
```

## Input formats

Only .md is ever searched for automatically (bare-name lookup, -b/--batch,
-r/--report/--book). Any other format Pandoc can read -- .html, .tex,
.txt, .rst, .docx, etc. -- works too, but only when given as a full
filename with its real extension, e.g. `pdfmd notes.tex`. Pandoc infers
the reader from that extension on its own; --from overrides it for the
rare case Pandoc guesses wrong (no short flag: -f is already --font).
Use `--from md` (short for `--from markdown`) to read Markdown with any
extension, for example `pdfmd notes.tex --from md`.
The alias accepts Pandoc extension modifiers such as `md+smart`. A custom
Lua reader may have a filename such as `md-reader.lua`.

The value of a Pandoc option may stand after `=` or after a space, before or after the document
(`--resource-path .:figures x.md`).
Relative CLI paths passed to Pandoc, such as `--lua-filter "filters/fix [draft].lua"`,
are based at the starting folder when the literal path exists there.
`--epub-embed-font` also accepts a matching pattern. An absent input path
keeps its meaning relative to the build's working folder. A relative defaults
name in a short-option group such as `-sdsettings.yaml` also uses that folder.
An extensionless defaults name follows the selected Pandoc's `.yaml` lookup rule.
If Pandoc selects a local YAML sibling over a local extensionless file,
`pandoc-defaults-suffix` names the chosen file. Give the intended defaults file
an explicit extension and include it in the option to make the choice portable.
A path with an unresolved home directory such as `~someone` is passed to Pandoc as written.

.qmd (Quarto) is a special case: it's handed off to the `quarto` CLI
instead of Pandoc, since Pandoc can't execute Quarto's R/Python/Julia
code chunks and would silently drop figures and computed output.

pdfmd builds a complete .tex file directly with a LaTeX engine. This
preserves hand-written macros and environments such as chemfig and TikZ.
The -e/--engine fallback chain (or a document's
own `pdf-engine:`/`engine:` setting) still applies, restricted to its
LaTeX-family members (lualatex, xelatex, pdflatex, latexmk, tectonic --
not context, whose CLI and markup are unrelated to the other five).
lualatex/xelatex/pdflatex are rerun automatically, up to
MAX_TEX_DIRECT_PASSES times, whenever the engine's own .log asks for
another pass (the same "Rerun to get..."/"Label(s) may have changed"
signal latexmk itself watches for) -- covering both a bibliography
(`\bibliography{...}`/`\addbibresource{...}` triggers a bibtex/biber
pass between engine runs, chosen automatically) and any other multi-
pass need, such as a chemfig diagram whose arrow angles depend on a
label resolved in a previous pass. latexmk and tectonic already manage
all of this internally and are each given a single wrapped call instead.
Every engine writes into a scratch directory that is discarded once the
final PDF is copied out, so -- like tectonic itself -- the source
directory never ends up holding `.aux`/`.log`/`.out`/etc.; --keep-aux
turns this off and compiles in place instead, for inspecting a failing
or suspicious build's own .log by hand. None of pdfmd's own Pandoc-
side auto-discovery (metadata YAML, preambles, Lua filters, font/
margin defaults, PDF-metadata/BUILD-NOTES stamping) applies to this
path, since none of it goes through Pandoc -- a document that actually
needs pdfmd's own injection applied to raw LaTeX should keep going
through Pandoc instead, via `--no-auto texdirect` or an explicit
`--from` other than latex/tex.

A .tex fragment without its own document class or document environment
can use a project preamble. pdfmd places the preamble and fragment in a
temporary article for the LaTeX engine. A missing macro definition in a
fragment without a preamble prompts you to supply one.
For a Markdown document that consists of one multiline LaTeX command,
LaTeX output preserves its bracketed options and braced arguments across
line breaks.

`--crop` cuts a PDF build to the ink of each page. Set `pdfmd-options:
{crop: true}` in the source or metadata, or use a folder or global setting
or the `--setup` row. The default is off. `--no-crop` overrides the setting.
With an existing PDF input, `--crop` or an inherited `crop: true` writes
`NAME-crop.pdf` by default when the requested output is PDF.
Cropping and picture export from an existing PDF respect `--chatter`.
Use `--mute crop-empty-page` to hide the note about a blank page, or
`--mute crop-already-pdf` to hide the note about leaving the PDF unchanged while exporting another format.
A request for only the unchanged PDF reports an error.
Ghostscript or MuPDF measures the ink. If neither supplies bounding boxes,
pdfmd scans a transparent bitmap from pdftocairo or MuPDF at four pixels
per point. The last fallback, pdftoppm, detects non-white pixels.
pypdf sets the page boxes. Use
`--crop-pad PT` (default 2), `--crop-ignore-bottom PT` (default 0) and
`--crop-page N` (default all pages) to adjust one run. These settings and
`image-dpi` (300 for exported pages), `image-quality` (90 for JPEG and WebP) and
`page-folder` (on) use the same layers as `crop`. Command-line values win,
followed by front matter, metadata, folder settings and global configuration.
Each has a `--setup` row. Picture formats are drawn from the normal PDF
build, after any crop. The PDF is saved as an output when the request includes `pdf`.
Exports that use a temporary PDF and only keep its pictures skip source backups.

PNG export tries Ghostscript, pdftocairo, MuPDF, pdftoppm, sips on macOS,
then pypdfium2 with Pillow. SVG tries pdftocairo, MuPDF and versions of
Ghostscript with the SVG device. A failed converter passes the page on to
the next one. For SVG, this includes a converter that exits successfully
but writes malformed XML or a different document type.
See `--doctor` or `--check-dependencies` for the optional tools.
Set `ghostscript-path` and `mutool-path` to executables or their folders.
`poppler-path` selects a folder with the Poppler executables. In the raster fallback for crop and
PNG export, a pinned pdftoppm takes precedence when that folder has no pdftocairo. These keys follow
the tool-path layers and have matching flags and `--setup` rows.

`--to webp` or `-o NAME.webp` exports one WebP per page. pdfmd uses Pillow
with WebP support first, then ImageMagick. PNG and WebP preserve transparency.
JPEG and TIFF default to white. `--image-background COLOUR` paints a
background behind the exported page, outside the ink measurement. Use a
hex colour such as `'#ddeeff'`, a basic colour name like `white` or `navy`, or
`transparent` to restore the format default. Pillow recognises additional CSS
colours. `pdfmd-options.image-background` and `--setup` set the same default.
`--setup FOLDER` also offers default output formats, crop padding, bottom
exclusion, page selection, image quality and image background.

With cropping enabled, `--to docx` and `--to odt` also use the cropped PDF.
The crop setting can come from the same class-specific metadata file
selected for the source build.
Each retained page becomes a full-page picture in an Office page of the
same size. The file includes SVG when a vector converter succeeds and PNG
for readers without SVG support. This export works on an existing PDF and
on a source build. Its page contents are pictures. Use `--no-crop` for the
editable Word or OpenDocument writer from source.
When a cropped Office destination is an input or a file without a matching
build record, pdfmd keeps it and prints the numbered output name.

An office document (.docx, .doc, .odt, .ott, .rtf, .pptx, .ppt, .odp,
.xlsx, .xls, .ods) targeting PDF is a third special case, as of
v3.2.0: it converts straight to PDF via headless LibreOffice
(`soffice --convert-to pdf`), no Pandoc involved at all -- a default
change for .docx/.odt specifically, which Pandoc CAN also read as
input (lossily -- through the same kind of AST round-trip the .tex
case above exists to avoid, here losing the original document's own
layout instead of raw macros); .pptx/.xlsx/.ppt/.xls/etc. have no
Pandoc reader at all and could never reach a PDF through pdfmd before
this. Unlike `.tex`, there is no working "opt back into Pandoc" route
for any of these: --no-auto officedirect, an explicit --from, or a
non-PDF --to target all raise a clear error instead of the crash they
used to reach a few calls later, since Pandoc's own docx/odt reader
is a strictly worse outcome here anyway (loses the original
formatting soffice preserves) and every Pandoc-side auto-discovery
helper (front matter, citations, Lua filters, font/margin defaults)
assumes text input, which a binary office document never is.

The route is chosen by the extension. A Word file called `x.md`, a PDF called `x.txt`
or a text in another encoding than UTF-8 stops the run with `input-not-text`, which names
the file, says what it is and what to do (rename it, or save it as UTF-8), also with
`--from docx`. The same goes for a part or a metadata file pdfmd reads on the way.
In a batch only the document concerned fails: the others are built and the exit status is 1. A report is written
without the file, which is named, and the exit status is 1 too; `-i FILE` leaves it out on purpose.
The unread file is still a source: no output of that run replaces it.
A file that is no `.md` is kept from `-o FILE` only. `book.html`, the name pdfmd picks itself, is replaced, so
`pdfmd -r * --to html` can run again; its own output among the paths is passed over without a word.
The same goes for the log this run writes (`--log`) and, with `rewrite: false`, for the numbered copies of earlier runs
(`book (1).html`). That goes by the path as it is written. When `book.html` is a link, symbolic or hard, to another file given to `-r`,
nothing is written: that file would be overwritten.
With `--strict` (or `strict: true` in the settings) a report is not written without the file: nothing is
written, an existing output stays as it was, and the exit status is 1. `-b --strict` still builds the others.
Both hold for any path given to `-r` that cannot be a chapter (`report-file-unusable`): one that does not exist, a
link that leads nowhere, a file that cannot be opened, a file that is not `.md`, a folder called `x.md` without
Markdown files. In a folder given to `-r`, a file that cannot be opened counts too; a folder called
`x.md` and the lock link Emacs makes (`.#x.md`) do not. The ending `.md` counts in any letter case.
A folder given to `-r` that cannot be opened counts as well. One without a Markdown file gets the warning
`report-folder-empty` (exit status 0), and with `--strict` the report is not written; `-i FOLDER` leaves it out.
With `--recursive`, a folder further down that cannot be opened gets the warning `report-folder-closed`, with the same rules.
The folder of `-o` and the page folder of a picture format (`book/`) are the run's own and say nothing.
With `--json`, a path that does not exist is a usage error: nothing is built and the exit status is 2.

A file that pdfmd replaces is written whole beside it first, so a failure leaves the old
one as it was. Windows refuses the replacement while another program has the file open, a
virus scanner or a sync program for instance; pdfmd tries again for 2 seconds there before
it says so. `PDFMD_REPLACE_WAIT=SECONDS` changes that, 0 switches it off. A read-only file
is refused at once. Before a build starts, pdfmd asks whether the old output can be written
over: a PDF that another program holds stops the build with its name, and no other engine is tried.

A `.typ` (Typst) and an `.html` file are the fourth and fifth (v3.25.6; the package pdfmd_direct): they go
straight to their engine, with no Pandoc between them -- `typst compile` for the first, and for the second
WeasyPrint, or a browser (Chrome, Chromium, Edge, Brave: headless, printing the page) when the page runs scripts
or WeasyPrint fails, then wkhtmltopdf, Prince, pagedjs-cli and LibreOffice. Pandoc would read them into its own
model and write them out again, losing the page size, the styles and the scripts on the way. Like an office
file, such a document gets none of pdfmd's typesetting defaults (metadata.yaml, fonts, margins, the stamp).
The PDF still goes through lossless shrinking unless disabled. Set `shrink-timeout` in seconds.
Invalid or non-finite values use the 120-second default. A finite value of zero or less removes the limit.
`--apply-defaults` (or `pdfmd-options: {apply-defaults: true}` in the config, or --setup) gives it the title,
author, date, language, main font, font size, paper and margin of its metadata files -- ahead of its own
settings, so those win -- without Pandoc. `-e` naming an engine of another kind (`-e lualatex`), `--from`,
a target other than PDF, `--no-auto typstdirect|htmldirect`, or the engine not being installed keeps the old
route through Pandoc (with a WARN for the last). A `.tex` file that no LaTeX engine can compile is tried through
Pandoc after the engines fail, with a WARN.

## Older Pandoc, and no network (v3.25.11)

The oldest Pandoc pdfmd is tested with is PANDOC_MIN, 3.1.3 (the claude.ai sandbox's); the suite runs against it, with
a few tests skipped for what an older Pandoc lacks (PANDOC_FEATURES: Word equation tables, caption attributes, and Typst PDFs
with no main font: before Pandoc 3.8.3 the Typst template's default font list is empty, which Typst 0.15 and newer refuses
with "font fallback list must not be empty"; with the automatic font off (`--no-auto font`) and no `mainfont:` the build
fails, and the warning names that cause and the cure).
Typst pictures work with it since v3.27.10-11: pdfmd gives Typst PDF builds the document drive's root
(`--root=/` on POSIX) unless an explicit root is passed through --pdf-engine-opt, and pdfmd_lua/typst.lua
makes a picture's relative path absolute (that Pandoc runs Typst in its own working folder). The first compile with
an older Pandoc warns once (per version, a marker in the config folder), and --doctor lists what the one installed
does without. The Lua filters work without pandoc.Caption, pandoc.TableBody and
pandoc.log (Pandoc 3.2); a pandoc-crossref built for another Pandoc than the running one is not run (it would leave
?? for the numbers) and a WARN says which release to get. scripts/build_zipapp.py makes dist/pdfmd.pyz, pdfmd and
its packages with bundled pure-Python YAML and pypdf in one file for a machine with no network (it unpacks itself once into
~/.cache/pdfmd/pyz/), and a folder of wheels does the same with pip's --no-index --find-links.

## Packages a document's commands need (v3.27.16; auto kind `texpackages`)

A LaTeX build of a document that uses \ce/\cee/\cf (mhchem) or \SI/\si/\num/\qty/\unit (siunitx) without
loading the package stopped with "Undefined control sequence". tex_package_args adds a guarded load, after
everything else in the preamble: nothing when the package is loaded already (a house package's options win), when
the command is defined some other way, or when the package is not installed. It is a header file, last.

## Header files and header-includes (v3.27.18)

Pandoc puts --include-in-header files and `header-includes:` in one template variable, and the command line wins:
any header file pdfmd adds (the code-wrapping one for a document with code, graphicx for a raw \includegraphics,
the fonts header, preamble.tex, the packages above) dropped the document's own `header-includes` or, without
them, a metadata file's, and the first command from them stopped LaTeX. keep_header_includes runs on the finished
command and puts back what Pandoc would have kept: the document's own (the last input's, when there are several),
else the last metadata file's in Pandoc's order, as a header file of its own. A metadata file's go first (after
the code-wrapping header), where a shared preamble goes; the document's own last but for the packages header. An
--include-in-header or `-M header-includes` of your own replaces them, as in Pandoc.

Use `pdfmd-header-file-1`, `pdfmd-header-file-2` and further numbered keys in
front matter or linked metadata to add LaTeX headers. Relative paths start
beside the primary document. Project paths must resolve inside that folder
and cannot contain `..` or follow a link outside it. A refusal gives the
permission hint. The user config, `--allow-document-limits tool-paths` and
`pdfmd --trust DIR` use the same permissions as document tool paths. You can
also provide numbered headers directly with Pandoc's `-M` option.
pdfmd's LaTeX header merger only reads regular files. Set `header-max-kib`
(default 1024 KiB per file) under `pdfmd-options` or in `--setup`.
The smallest valid global value wins. Unreadable and oversized headers are
skipped with `header-file-unreadable`. For an oversized header, the message
names the settings layer and how to raise its limit.

## Inline calculator (v3.30.4, names and `::: calc` v3.30.6, {subs} v3.30.8)

inline code followed at once by a bare `{=}` becomes its value: `2026 - 2006`{=} is 20; `C = n / V = {ans:4sf}` inside
the span prints the text with the value put in and stores C (full precision, found anywhere in the document, parts
included); `A = 4 - 2` stores and prints nothing; `::: calc` calculates the lines that hold {ans} without backticks.
pdfmd_lua/calc.lua has its own small parser (+ - * / ^ ** % // %/%, parentheses, |abs|, a trailing % as a label, pi,
deg, sin cos tan cot sec csc and their inverses, hyperbolics, sind cosd tand asind acosd atand, exp ln log log10 log2
sqrt cbrt abs sign floor ceil trunc round min max hypot factorial qnorm pnorm qt pt, and sum mean median ss var sd stdev sem rsd ci
gstat gcrit of a few numbers) and runs nothing; a `::: {.calc-table names="t*"}` div lists names with their values as a table. What it cannot evaluate keeps its
text, with one WARN. `<-` assigns like `=` (a printed `<-` is shown as the arrow U+2190; `arrow: false` keeps it as typed); in a `::: calc` div a line with no {ans} that is `NAME = number [unit]` stores the name and prints as written, `NAME <- expression` stores and prints nothing; a second {ans} on a line repeats the value in another format
(`= {ans:1dp}, so {ans:0dp}`) or calculates a new expression (`so round(n) = {ans:0dp}`); whatever follows the last {ans}
of a `::: calc` line is copied as it is (`ppm Ca^2+^`); `x = a * b = {subs} = {ans}` prints the expression with the
names replaced by their values (the digits each was defined with; the computation keeps the full value), and
`calc: {subs: true}` does that before every {ans} ({nosubs} on a line turns it off). A ```{=calc} block (``` ```{=} ``` is read again
from the source), a `::: {.calc .hide}` div and `calc: {constants: file.csv}` hold statements, one per line, that print nothing
unless they carry an {ans}; both fence spellings work with or without YAML front matter and in every writer. `code`{=calc} is `code`{=}. In a `::: calc` div the paragraphs
that hold a calculation line have no first-line indent and its prose keeps the document's (`calc: {noindent: lines}`, the
default since 3.33.18; true takes it off every paragraph of the div, false gives the whole div the document's own; an `indent=`
on the div, or a nested `::: indent` / `::: noindent` div, wins). Added by
`calc_filter_args()` only for a document that has such a span or div. The settings are
`pdfmd-options: {calc: {enabled, digits: 4sf|2dp, round: even|away, subs, exp, shorten, arrow, typeset: true|display, noindent, space, align}}` (`calc: off` is the short form), --calc /
--no-calc, --calc-digits, --calc-round, --calc-subs / --no-calc-subs, --calc-typeset [inline|display] / --no-calc-typeset, --calc-typeset-upright, --calc-typeset-italic, --calc-noindent [lines|all] / --no-calc-noindent, --calc-space, --calc-align or --setup; round() sends an exact half to the
even digit (R, Python) unless away. A calculation can override its line's name styles with markers such as `{upright: s, V}`
or `{italic: el, DNA}`. Spaces around the pieces are optional. Needs Pandoc (the built-in renderer shows the source as written).
README "Calculations inside the text";
docs/recipes.md 1.11. Partial builds replay the skipped parts' defining calc statements as hidden content at their real
positions, including gaps in `report#20+40`. Each selected part sees the same nearest definition above, else first below,
as the full build; document-level constants retain their place before the text. `seed-calc: off` disables that context.
A part's own leading front matter remains discarded.

**Aggregates over a family of names.** `mean(ppm1..ppm9)` uses every name from
`ppm1` to `ppm9`, inclusive. Use the same case-sensitive prefix and ascending
integer suffixes without leading zeroes. Spaces around `..` are optional. The
range fills a whole argument, so `sum(1, ppm1..ppm9)` and `ci(0.95, ppm1..ppm9)`
work too. A missing name gives the usual warning. `--check` finds the first gap.
Use `ss(ppm1..ppm9)` for the sum of squared deviations from the mean.

With `ppm1`, `ppm2` and `ppm3` set to 2, 4 and 6, write
`mean(ppm1..ppm3) = {exp} = {ans}` in a calc div to print
`mean(ppm1..ppm3) = (ppm1 + ppm2 + ppm3) / 3 = (2 + 4 + 6) / 3 = 4`.
Set `calc: {exp: true}` to show these steps before each aggregate answer
(default off). `{subs}` alone shows the working with numbers. For older calls
such as `mean(a, b)`, the previous substitution stays alongside the added
working with a `calc-aggregate` warning. Use `{exp}` to request the steps explicitly.

`sum` and `mean` show the addition. Sample variance and standard deviation
use `ss`, as in `sqrt(ss(a, b, c) / 2)`. Other summaries show the argument list.
By default a long expansion shows the first two terms, `...` and the last term
when that saves terms. Set `calc: {shorten: false}` to show them all. The
calculation always uses every term at full precision.

**Repeat a calculation for each CSV row.** With columns `run,bottle,volume read,comment`
in `r/water.csv`, write

```markdown
::: {.calc-each data="r/water.csv" where="bottle=A" skip="scout" map="v=volume read"}
ppm{run} = {v} * 2 = {ans:2dp} ppm
:::
```

`pdfmd --expand-calc FILE` prints the Markdown before Pandoc reads it. Each matching
record makes one `::: calc` div in file order. The names, spans, `{ans}` and `{subs}`
work as if you had typed those lines. `calc: off` leaves the template alone.

- Put `.calc-each` first. Use space-separated, double-quoted attributes once each.
  Only `data` is required. Give a relative path inside the document folder, including
  for a part. Use UTF-8 CSV or TSV with a unique, non-empty header for each column.
  As for CSV tables, commas, semicolons, tabs and pipes are recognised outside quotes.
- `where="column=value"` keeps exact matches. `skip="value"` excludes a record if any
  cell equals that value. Both compare trimmed cells before formatting, case-sensitive.
  `map="alias=column,other=second column"` gives short names for placeholders only.
  Use letters, digits and underscores for aliases, starting with a letter or underscore.
- Write `{volume read}` or its alias `{v}`. Column names in braces start with a word
  character and can include spaces, dots and hyphens. Map other names to aliases.
  `ans`, `subs`, `nosubs` and `exp` are reserved. Numbers like `.17` print as `0.17`,
  padded to the widest decimal part in the whole column. Text becomes Markdown,
  with line breaks in quoted cells replaced by spaces. Empty cells insert nothing
  and warn. A missing column stops the build and lists the headers.
- A malformed header stays visible in the source. It warns, as do an unused template
  with no matching records and a repeated body without placeholders (`calc-each`).
  A template ends at the next closing `:::`. Use a separate template for each div.

## Office markup

Word carries `::: keep` (also `nobreak`, `keep-together`, a div with
`break-inside: avoid`, or `\begin{samepage}`) using Word's keep-lines and
keep-with-next properties within the block. Pandoc's OpenDocument writer
applies `PdfmdCenter` to centred paragraphs. `PdfmdHighlight` needs Pandoc 3.2
or later for OpenDocument. The named underline character styles work with
Pandoc 3.1.3 and later. OpenDocument starts landscape
applies `PdfmdCenter` to centred paragraphs. OpenDocument supports the named
underline character styles from Pandoc 3.1.3. `PdfmdHighlight` needs Pandoc 3.2
or later. Earlier versions keep the highlighted text and its emphasis.
OpenDocument starts landscape ranges on a landscape copy of the master page
selected by the body styles and switches back on the next block. These kinds
use the existing `markup:` setting, `--markup` and `--no-markup`.

## Named spans

Write `[text]{.caps}` for uppercase prose, `[text]{.wavy}` for a wavy underline or `[text]{.dotted}` for a dotted underline.
Emphasis and links within the span are kept. `.caps` capitalises ordinary text, including Unicode letters, and leaves code and
maths intact. It can be combined with either underline class, for example `[example]{.caps .dotted}`.

The `spans` kind of universal markup is enabled in the `pdfmd` and `obsidian` flavours. An explicit `markup` list must include
`spans`. `--markup spans` enables that kind for a run, and `--no-markup` disables it. A fixed reader must support Pandoc's
bracketed spans, for example `markdown` or `gfm+attributes+bracketed_spans`.

| Writer | `.caps` | `.wavy` | `.dotted` |
|---|---|---|---|
| HTML, HTML slides, EPUB | Uppercase text | Wavy CSS underline | Dotted CSS underline |
| LaTeX and Beamer | Uppercase text | Wavy with `ulem`, otherwise plain underline | Dotted with `ulem`, otherwise plain underline |
| Word (DOCX), OpenDocument (ODT) | Uppercase text | Wavy character style | Dotted character style |
| Typst | Uppercase text | Plain underline | Dotted underline |
| Pandoc Markdown, CommonMark X | Uppercase text and class kept | Span class kept | Span class kept |
| Other Pandoc writers | Uppercase text | Plain underline where supported, otherwise readable text | Plain underline where supported, otherwise readable text |
| Built-in renderer without Pandoc | Source span spelling | Source span spelling | Source span spelling |

The built-in renderer reports the number of spans whose styling it drops when the `spans` markup kind is enabled.

## Lists of figures and tables

Pandoc metadata `lof: true` and `lot: true` requests lists of captioned figures and tables.
LaTeX prints captions with page numbers, with or without `toc: true`. Typst prints the lists after the
contents (or where the contents would be), using the document language for the titles; without the keys
no lists are added. Both Pandoc 3.1.3 and 3.13 work. Pandoc 3.13's Word writer inserts fields to update in
Word; 3.1.3 inserts none. See docs/recipes.md 3.5 for a recipe and the Word limitation.

## Pandoc's memory cap

`pdfmd-options.pandoc-memory` (also config, metadata files, folder settings and `--setup`) is unset by default: no cap.
A positive whole size such as `512m` or `2g` (`k`, `m`, `g`, case insensitive) passes `+RTS -M<size> -RTS` to every
Pandoc invocation, including helper conversions and probes. Empty/null switches it off. Invalid sizes stop the build;
a heap overflow retains Pandoc's diagnostic and suggests raising or unsetting `pdfmd-options.pandoc-memory`.
This caps the Haskell heap, not external engines or total process memory. `pdfmd --help output` lists the key.

## A byline without a title

With Pandoc's default LaTeX, Typst and HTML templates, author/date are not printed without a title.
pdfmd emits one NOTE: “author/date not printed: no title (add `title:`)”.
Word, ODT and EPUB print them anyway. Custom templates, defaults files, kits and project filters are not diagnosed.

Document-level `indent:` in front matter, or `pdfmd-options: {indent: 0.5in}`, accepts a length
(`0.5in`, `3em`, `1cm`) in LaTeX, Typst, Word and HTML, using the indent div's length syntax.
LaTeX and Beamer reject percentage indents, including `0%`. HTML accepts them.
`true` keeps each writer's standard indent, as before lengths existed (LaTeX the class's own `\parindent`, Typst
1.5em, Word 0.25in, HTML none); false/unset keeps the writer's default. Invalid lengths stop the build.
A div can still override the document's indent for its stretch; Word keeps its first paragraph after a heading unindented.

## Paragraph indent for a stretch of text (v3.30.0)

a fenced div `::: {indent=false}` (also `indent=true`, `indent=2em`; `::: noindent`, `::: {.noindent}`, `.indent`;
the value may sit in the class word: `::: indent=3in`, `::: .indent=3in`, `::: indent-3in`, `::: {.indent-3in}`, and a
near miss such as `.indent3in` gets a WARN) sets the first-line indent of the paragraphs inside it and puts the document's own back at the closing `:::`
(pdfmd_lua/indent.lua, added by `indent_filter_args()` only for a document, or a part, that has such a div): LaTeX
and Beamer in a `\begingroup` ... `\endgroup`, Typst a `first-line-indent` rule, HTML a `text-indent` style; the
Markdown writers keep the div, the others drop the setting with a NOTE. docs/recipes.md 1.9.

## The space between paragraphs (v3.33.58)

`pdfmd-options.paragraph-spacing` (also the config and pdfmd --setup) or `--paragraph-spacing LENGTH`: what a paragraph
break adds to the line spacing, a length (pt, mm, cm, in, em), 0 or auto (the default: each engine's own). LaTeX and
Beamer get `\setlength{\parskip}` in a header file, Typst `#set par(spacing: <leading> + X)` (pdfmd_lua/typst.lua); with
`indent: true` Typst's spacing is its leading, as LaTeX drops parskip then. The HTML engines are not given it
(pdfmd_paragraph). docs/recipes.md 1.9.

## Hidden content

Plain `::: hide` / `::: {.hide}` divs and `[text]{.hide}` spans are removed after pdfmd's filters
read them, for every writer and the native tier. HTML drops the content from the file. Hidden headings are omitted
from the generated contents. Automatic heading IDs and their contents links omit hidden spans.
An authored Markdown heading ID such as `{#public-secret-99}` stays intact, including its links
in the live preview. Hidden-only
citations do not feed citeproc, and folded HTML callout titles omit hidden spans. Calc names defined inside remain
available outside (calculations require Pandoc). A TeX block or formula consisting only of macro definitions
can define commands for later maths. LaTeX receives `\def`, `\newcommand`, `\renewcommand` and
`\providecommand` without their enclosing formula. Hidden raw `\edef`, `\xdef` and `\gdef`
blocks are removed. Other writers expand the commands that Pandoc's Markdown reader supports. The built-in tier does not
expand TeX definitions. A referenced hidden label produces one WARN naming it, for links,
Pandoc cross-references and LaTeX reference commands. `--show-hidden`, `pdfmd-options.show-hidden` and its `--setup` row
print plain hidden content as ordinary content (default off), while `::: {.calc .hide}` and `.calc .hidden` remain
calc's silent statement forms. A quoted hide block includes consecutive lazy
continuation lines until its quote ends. Plain `.hidden` divs and spans are left alone because Quarto uses them for math macros (for example,
`$$ \def\RR{{\bf R}} $$` inside `::: {.hidden}`). The source attachment retains the original blocks and spans and
warns that the hidden content travels in it,
with `--strip-comments-in hidden` as the remedy. No warning with `show-hidden` on or the `hidden` kind stripped.

With `pdfmd-options: {comment-blocks: true}` or **Remove inert ::: comment blocks** in `--setup`,
a bare lowercase `::: comment` opens an inert block. A bare colon fence closes it after its nested divs
have closed. A list item can start with `- ::: comment`. Fenced code, maths,
front matter and HTML comments keep their literal markers, and `\::: comment`
escapes an opener. An unclosed block ends at its container boundary or at the end
of the source, where it emits `comment-block-unclosed`. Blanking keeps source line
numbers and feeds the reader, checks, `--stop-at markdown`, and searches for
bibliographies, images and referenced bundle files. `--show-comments` and
`--show-hidden` leave it blank. The setting is off by default. `--attach-source`
keeps the original comment block so that `--restore` can recover the source.


## Typst's line spacing (v3.33.73)

`pdfmd-options.typst-line-spacing: latex | pandoc` (also metadata files, folder settings, config and `--setup`) selects
LaTeX's line pitch (`latex`, the unchanged default) or Pandoc's own Typst spacing (`pandoc`, opt-in). With `pandoc`, pdfmd
adds no text-edge, leading or paragraph-spacing rules; the template controls them.

In the default `latex` mode, pdfmd_lua/typst.lua puts lines `linestretch` x LaTeX's \baselineskip for the `fontsize` apart in Typst, in any font
(`#set text(top-edge: 0.7em, bottom-edge: "baseline")` and `#set par(leading: ...)` at the top of the body); without
paragraph-spacing or `indent: true` a paragraph break adds Typst's own 0.55em. A CSL bibliography's `entry-spacing`
adds that many line pitches between entries, including fractions such as 2.5 and 0.5; zero adds no extra line.
Without that attribute, paragraph spacing is kept. docs/recipes.md 1.9.

Typst calls immediately followed by literal `(` or `[` are escaped for older Pandoc writers,
including calls introduced by citeproc (an italic volume followed by an issue). Writers that already
escape them keep their output unchanged. A Pandoc whose Typst writer wraps a long heading over several
source lines (3.1.3) gets `--wrap=none`, so the heading cannot spill into the following paragraph; Typst wraps it on the page.

`pdfmd-options.bibliography-line-spacing` (also in `--setup`) defaults to `off`, the output before v3.33.327.
Each writer keeps its own behaviour. Pandoc still writes `data-line-spacing` in HTML, and Word writers that already
honour CSL line spacing keep it. Set `style` to apply the CSL style's `line-spacing` in LaTeX, Typst, Word and HTML.
Set a positive factor such as `1.5` to override the style, or `1` for single spacing in all four writers.
The setting affects the combined reference list from citeproc. CSL `entry-spacing` still controls the space between entries.

`pdfmd-options.csl` accepts a path or a mapping such as `{file: apa.csl, spacing: style}`. Relative paths use the same
lookup as root `csl:`. The style comes from `--csl` or command-line `csl` metadata, then Pandoc defaults,
then `pdfmd-options.csl`, then root `csl:`. A second defaults file can add metadata without replacing
a CSL entry in the first. On Pandoc 3.1.3, if only the defaults enable
`citeproc: true`, Pandoc can keep their CSL style despite an explicit `--csl`.
Pass `--citeproc` alongside `--csl` to select the explicit style in that case.
When files differ,
one WARN names the choices. If `bibliography-line-spacing` and `csl.spacing` differ, one WARN names both and
`bibliography-line-spacing` wins.
For its own defaults lookup, pdfmd expands `${.}` to the defaults file's directory in top-level scalar paths such
as `csl: "${.}/style.csl"`. Both pdfmd and Pandoc leave `${.}` literal inside the `metadata:` mapping.

## Page breaks (v3.27.13, off unless asked since v3.27.15)

`pdfmd-options.pagebreak` (true, or a list of families: comment, tex, html, div, typst, word; also the config and
pdfmd --setup), `--pagebreak [KIND ...]` and `--no-pagebreak` add pdfmd_lua/pagebreak.lua to every Pandoc route,
before raw.lua. A block that is only a page break, in a chosen family's spelling (the comments
<!-- pagebreak|page-break|newpage|new-page --> and <!-- pdfmd: pagebreak -->; \newpage, \pagebreak[n],
\clearpage, \cleardoublepage; a CSS-break or class="pagebreak" div or hr; an empty `::: pagebreak`; a raw Typst
#pagebreak(); a raw Word break), becomes the target's own: LaTeX \newpage{}, Typst #pagebreak(weak: true), a CSS
break div for HTML/EPUB/WeasyPrint, a Word break, an OpenDocument paragraph in the Pagebreak style (added to the
reference pdfmd builds, pdfmd_office/odt.py), ConTeXt \page, ms .bp, a form feed in text, <!-- pagebreak --> in
GitHub Markdown. A spelling in the target's own language stays as written; slides drop it with a NOTE. Without
the option every writer keeps only its own spelling, as before. The built-in renderer always read the comment and
TeX spellings itself (PAGE_BREAK_RE, PAGE_BREAK_COMMENT_RE); tests/test_pagebreak.py holds the one list both are
checked against.

`pdfmd-options.pagebreak-marker` names a custom plain-text paragraph to turn into a page
break. It defaults to unset and is available in `--setup` under Universal markup. The
command-line `--pagebreak-marker TEXT` takes precedence. The marker must contain
non-blank text, fit in 1024 UTF-8 bytes after trimming and contain no NUL.
Set the marker through `pdfmd-options` or the command line.
Matching is case-sensitive on the whole paragraph text as read by Pandoc, after trimming.
A list item can contain a marker paragraph. Table cells, code, maths, raw blocks and
front matter keep it literal. Repeated adjacent marker paragraphs make one break.
Any matching ordinary prose paragraph also becomes a break. The custom marker is independent
of the family list, and `--no-pagebreak` disables it for the run. It uses the same Pandoc
writer filter and works with the writers listed above.

## Math in WeasyPrint (v3.27.12, v3.28.11, v3.28.46)

WeasyPrint does not draw MathML, Pandoc's default HTML math: each formula printed twice as flat text. For
`-e weasyprint` pdfmd gives Pandoc --math-method=plain (unless the command line chooses the math) and
pdfmd_lua/weasyprint.lua says once that the math is text. A direct .html page with MathML goes to a browser first.
With KaTeX (`pdfmd --install math:katex`: KaTeX's files, pinned and checked, and node's own release when there is
no node) the filter typesets the math instead: one node call (pdfmd_lua/katex.cjs) gives each formula as KaTeX's
HTML, the page links KaTeX's stylesheet and fonts, and WeasyPrint prints it as a browser does; a formula KaTeX
cannot read stays text, with one WARN. `--math-method=...` on the command line keeps Pandoc's math.
With MathJax 4 too (`pdfmd --install math:mathjax`: the npm packages, pinned and checked, and the STIX Two math font)
MathJax is asked first (pdfmd_lua/mathjax.cjs: CHTML and its stylesheet, with a few rules that undo WeasyPrint's
misplacing of stacked glyph boxes), KaTeX takes the formulas it cannot read, and the rest stays text.
`--no-auto mathjax` leaves the math to KaTeX.

## Tables in an HTML engine's PDF (v3.28.3)

Pandoc's own page style is for a screen: a table is a full-width block that scrolls sideways, and a word may
break anywhere. On paper Calibre cut a caption off at the width of a narrow table and WeasyPrint set it a syllable
a line. While that style is in (no --css of your own), a table is a table again, at its natural width and
centred as LaTeX sets it; Calibre's caption is up to 4in wide as in LaTeX. WeasyPrint has no max-content width:
its caption is as wide as the table, which is at least 4in, and breaks between words. A numbered equation (the
LaTeX filter's three-cell table) spans the line with its number at the margin, without a table's rules.
WeasyPrint's rules go into `header-includes`, so an --include-in-header of your own replaces them, as it
replaces the document's.

## A file's properties (v3.28.5)

A Word, OpenDocument or PowerPoint file carries none of pdfmd's own settings among its custom properties (Pandoc
writes every metadata key it does not know there, and pdfmd hands its filters folders of this machine that way:
`pdfmd-office-path`, `pdfmd-raw-cache`), and a Word or PowerPoint picture's description names a file of pdfmd's
cache, the temporary folder or the home folder by its name alone. When a house style's cover takes the title and
authors out of the metadata (nulabreport), the file's properties keep them: a Calibre, WeasyPrint, Typst (0.12 and
later) or LibreOffice PDF's Title and Author, a Word or OpenDocument file's Title and Author.
A title or authors with LaTeX in them (`\emph{trans}`) keep its words in every PDF's Title and Author, a LaTeX
engine's included (v3.28.6: Pandoc leaves raw LaTeX out of `title-meta`, hyperref's pdftitle).

## Print front-matter properties

Use `pdfmd-options.properties` to print properties from the document's own YAML
front matter in its output. Set it in front matter, metadata, folder settings or
either config file, or use the five `--setup` rows. A parts build uses the
scaffold's front matter.

```yaml
pdfmd-options:
  properties:
    show: [tags, reviewed, project.owner]
    hide: [reviewed]
    labels: {project.owner: Project owner}
    place: top
    style: table
```

- `show: false` (default) omits the block. `true` prints non-empty keys,
  leaving out pdfmd's settings, title-block fields, Pandoc layout and
  processing keys, the active kit's `latex-keys`, and Obsidian's `cssclasses`,
  `publish`, `permalink` and `position`. `all` includes them. A list selects
  keys in the given order. Otherwise the front-matter order applies.
- `hide` removes keys after selection. `labels` maps keys to display labels
  and defaults to the keys as written. A nested mapping uses dotted keys
  such as `project.owner`.
- `place: top` (default) puts the block just after the title block. Use
  `end` for the end of the document.
- `style: table` (default) uses two columns, label and value. `list` uses
  bullets. `inline` joins label–value pairs with middle dots and omits
  labels for tags and dates. Lists are comma-separated, and tags appear
  as space-separated `#tag` items. Dates and booleans retain their spelling.

The block uses Pandoc's writers. Style it via `.pdfmd-properties` in HTML,
the `pdfmdproperties` LaTeX environment (a kit can define it), or the
`Properties` Word paragraph style. In Typst, define `pdfmd-properties(body)`
in a header file or in a template after the header includes to override its default.
Slides such as Beamer, reveal.js and PowerPoint include the block only if
their own front matter sets `pdfmd-options.properties`.

## Links Typst would stop on (v3.27.11)

LaTeX and HTML only warn about a link to an anchor the document does not have; Typst stops the build. For Typst (a
PDF or a .typ file) pdfmd_lua/typst.lua runs last and makes such a link its text, with one WARN naming the anchors.
Pandoc's Typst writer labels headings, divs, spans, figures and tables; a link to another element's id is text too.

## Figures that fit the page

`pdfmd-options: {figure-fit: on}` is the default in LaTeX and Typst. When an image and its caption together are too
tall for the document's page body, pdfmd scales the image proportionally, keeps the caption at its original size on
the same page and warns with the figure's ID or the start of its caption. The fit also applies to explicitly sized
images and to figures with several images. If the caption alone cannot fit, pdfmd leaves the figure at its original
size and warns. In Typst, plain images are also capped at the body height.

Choose `figure-fit: off` in `pdfmd-options` or `--setup` to keep the writer's sizing. An attribute on a figure image,
`{fit=off}` or `{fit=on}`, overrides the document setting for that figure. Typst still warns once if the figure and
caption are too tall with fitting off. `--strict` counts that warning.

## Images LaTeX cannot read (v3.25.7; the package pdfmd_images)

LaTeX reads PDF, PNG and JPEG, not SVG. In a LaTeX build pdfmd converts each SVG a document names -- a Markdown
image, a raw `\includegraphics{a.svg}` or `\includesvg{a}` -- once, with the first working converter (rsvg-convert,
Inkscape, cairosvg, svglib, LibreOffice, Typst, resvg), keeps the PDF (a PNG from resvg) in ~/.cache/pdfmd/images by the file's content, and the
Lua filter pdfmd_lua/images.lua puts it where the document wrote the SVG. A cached PDF is reused immediately;
a cached PNG fallback is reused if there is no new vector converter to try or if the attempts fail.
Reusing a cached PNG does not require write access to its sidecar. A Markdown SVG is left to Pandoc when
rsvg-convert is installed (Pandoc converts it itself; with `--cache` pdfmd does it in the same way, except for an SVG
that Inkscape has already drawn into `svg-inkscape/` beside the document,
or into the folder that the document's own TeX gives as `inkscapepath=`; its special words, such as `svgdir`, are not read). With `--cache` a picture file that such an SVG links to is shown
when it lies in the SVG's folder or below it; one that is left out is named (`svg-inner-picture`). A raw `\includegraphics` also gets graphicx, which Pandoc
only loads for a Markdown image (a PNG in one failed with "undefined control sequence"). Word builds use the
same chain for PNG, leaving Pandoc’s own conversion in place when rsvg-convert is installed. Without any
converter there is one WARN naming the file and what to install. A remote image (http/https) in a Markdown image is fetched
once into ~/.cache/pdfmd/images/remote (PNG, JPEG, SVG, PDF; seven days; an older copy is kept if the fetch
fails), which is what makes it work with a Pandoc built without HTTP support (Homebrew's is) and for an SVG badge;
with no network there is one WARN and Pandoc leaves the description. `--no-auto svg` and `--no-auto remoteimages`
turn the two off.

## No Pandoc, or no PDF engine (v3.20.0)

pdfmd still turns a Markdown file into a plain PDF, with a pure-Python
renderer: inkmd, vendored in pdfmd_inkmd/ (stdlib only, offline,
deterministic), or md2pdf (PyPI `pymd2pdf`, ReportLab; footnotes,
bookmarks, math) when installed -- `pdfmd --install math` / `pip install
"pdfmd-cli[math]"`, and `--install emoji` for the colour emoji font.
It is picked automatically only when no Pandoc route exists (a failing
Pandoc build never falls back to it); -e inkmd / -e md2pdf / -e native or a
`pdf-engine:` setting asks for it. Every input is read as GitHub-flavoured
Markdown: Pandoc-only syntax is converted or stripped with one WARN per
kind, title/author/date become a title block and the PDF's own metadata,
other front-matter keys are listed as unused, with a key of `pdfmd-options`
that only Pandoc or a PDF engine reads as `pdfmd-options.KEY`. Not available there: filters,
preambles, citations, slides, parts/report mode, non-Markdown input.
The built-in inkmd renderer applies universal markup for centring, highlighting
and underlining. It keeps callout titles, including inline code, as plain quote
content. It keeps the text when it drops other universal styling and
lists the affected kinds in one warning. `--no-markup` switches off these
interpretations.
See normalise_gfm() in lib/pdfmd_native and the native renderer in lib/pdfmd_engines/native.py.

### Install folders

Use `--data-dir DIR` to choose the root for pdfmd's downloads. You can also set
`PDFMD_DATA_DIR` or use `--setup` to save `data-dir` under `options:`. The flag wins,
then the environment, per-install config and user config. The default is
`%LOCALAPPDATA%\pdfmd` on Windows, otherwise `$XDG_DATA_HOME/pdfmd` or
`~/.local/share/pdfmd`. This leaves the cache and config roots alone.

Paths expand `~` and environment variables. Relative paths start in the invocation
folder for flags and environment variables, or beside the config file. On builds,
Pandoc also receives an explicit `--data-dir` as before. Use the environment or config
to change only pdfmd's location. Documents, metadata and folder settings cannot
change install destinations, even in trusted folders. pdfmd warns with
`install-dir-untrusted-source` because installed tools can run code.

A specific folder wins over the root, even if the root came from the command
line. Use `--fonts-dir` for fonts including emoji (default `fonts` under the root)
and `--tools-dir` for downloaded executables and launchers (default `bin`).
Their config keys are `fonts-dir` and `tools-dir`. Their environment variables
are `PDFMD_FONTS_DIR` and `PDFMD_TOOLS_DIR`.

The other destinations follow the same rule. Each flag has a matching setup
row, a config key without the two leading dashes and an environment variable
such as `PDFMD_OCR_DATA_DIR` (upper case, dashes replaced by underscores).

| Flag | What goes there | Default with `data-dir` set |
| --- | --- | --- |
| `--typst-dir` | Typst executable (overrides `tools-dir`) | `bin` |
| `--diagram-dir` | D2, resvg and Graphviz launchers (overrides `tools-dir`) | `bin` |
| `--emoji-dir` | Emoji font package under `emoji` (overrides `fonts-dir`) | `fonts` |
| `--kits-dir` | Installed kits | `kits` |
| `--templates-dir` | Template pins under `installed` | `templates` |
| `--csl-dir` | CSL pins under `installed` | `csl` |
| `--math-dir` | The `katex` and `mathjax` folders | The root itself |
| `--ocr-data-dir` | Tesseract language files | `tessdata` |
| `--graphviz-dir` | Graphviz releases | `graphviz` |
| `--calibre-dir` | Downloads on Linux and macOS | `calibre` |

The groups `core`, `full` and `cortex` use each component's destination.
Tectonic and the shared node executable use `tools-dir`. The emoji override
also applies to `fonts:emoji` and groups that include it.

With no override, kits go beside the user config, template pins under the
config root and CSL pins under the cache root. Calibre downloads on macOS
go to `~/Applications`. Package managers including winget choose their own
locations. Other downloads use the same subfolders under the platform root.

For Python extras, set `--python-dir` or a more specific `--pandoc-dir`, `--pikepdf-dir`,
`--batchocr-dir`, `--tui-dir`, `--translit-dir` or `--math-dir`. Each holds
a subfolder per Python version, such as `3.14`. With only `data-dir` set this
is `python/3.14` under the root. With a destination set, pip uses `--target`
directly. Without one it uses the active Python environment, falling back to
pdfmd's versioned folder when the system manages that Python (PEP 668).
The active Python environment retains priority when importing packages.

When a managed asset is missing from the chosen folder, pdfmd also checks
its original default location. The first such hit gives `install-dir-fallback`.
Nothing is moved. Installs, refreshes and removals target the current folder.
Explicit tool pins, tools already on PATH and local style files keep their priority.

Run `pdfmd --install` to list destinations or `pdfmd --install typst --dry-run` to
preview one. Install destinations are always shown as absolute paths, even without
`--full-paths`. Installation creates missing folders and reports `install-dir-unwritable`
if a chosen destination fails the write check.

`--install core` (also `core:typst`, `full`) installs Pandoc, Typst and `fonts:core` for about 58 MB.
`--install core:tex` (also `cortex`) installs Pandoc, Tectonic and the same fonts for about 53 to 65 MB.
The fonts are STIX Two, JetBrains Mono, Noto Serif and symbols (about 8 MB). Tectonic fetches the TeX files a
document needs on first use and then caches them.

### Installing PDF tools

Run `pdfmd --install qpdf --dry-run` to see the command without contacting a
package source or writing to the destination. Replace `qpdf` with any kind below.

| Kind | What pdfmd uses | Installer |
| --- | --- | --- |
| `pikepdf` | Python bindings for lossless PDF shrinking | pip in the Python running pdfmd |
| `qpdf` | Lossless PDF shrinking | Homebrew or winget |
| `mutool` or `mupdf` | MuPDF tools for cropping, conversion and shrinking | Homebrew or winget |
| `poppler` | `pdftotext`, `pdftoppm` and `pdftocairo` | Homebrew or winget |
| `ghostscript` | Measuring page ink and converting pages to pictures | Homebrew or the Windows installer |

`pdfmd --install pikepdf` uses the [Python install folders](#install-folders).
Set `--pikepdf-dir`, `PDFMD_PIKEPDF_DIR` or the `pikepdf-dir` setup row to
override `python-dir` just for this package. Without a chosen folder the preview
also shows the conditional pip command for a system-managed Python.

For the system tools, pdfmd shows the command and asks before running it.
Use `--yes` to approve it without a prompt. The installer chooses its own
location and may ask for administrator rights. Neither `--tools-dir` nor
`--data-dir` redirects it. Outside Windows these commands need Homebrew.
On Windows, winget looks for an exact package name in its community source.
If your catalogue lacks a tool, install it separately and make it available
on PATH. For Poppler you can also set `poppler-path` to its binary folder.

On Windows, `--install ghostscript` selects the x86 or x64 installer from the
latest Artifex Ghostscript release on GitHub. The preview shows the command
in a temporary folder. After approval pdfmd prints the release URL and checks
the file against GitHub's SHA-256 digest before running it. A missing or
mismatched digest stops the install. Use `ghostscript-path` if pdfmd cannot
find `gswin64c.exe` or `gswin32c.exe` afterwards.

See `--explain pdf-tool-confirm` for an unapproved system install and
`--explain pdf-tool-install` for an installer or download failure.

## Finding a document by name

`pdfmd report` looks for report.md. When no file has exactly that name
(an existing path, a wildcard, any case, and the Latin spelling of a
Cyrillic name all still come first, silently), pdfmd goes on looking at
what a document is called inside, in this order, and the first step with
a hit decides:
1. an alias: `pdfmd-options: {alias: doc1}` (one name or a list; a
   bare `pdfmd-title: doc1` is accepted too) -- so `pdfmd doc1` builds
   that document whatever its file is called;
2. the file name, then 3. the title (`title:`, or a `% title` line),
   ignoring case, spaces, `_ - . :`, accents and script, so
   `pdfmd animportantdocument` or `pdfmd an_important_document` finds
   "An Important Document.md" and `pdfmd glyukoza` a document titled
   "Глюкоза";
4. the same with looser spelling (c/k/q, i/y/j, v/w, sh/ş/ш, ё/е, the
   Kazakh қ = q = k, ү/ұ/у = u, ы/і = i, ...): `pdfmd glukoza`;
5. the START of an alias, file name or title (`pdfmd animp`,
   `pdfmd glucose`), at least 3 characters, then the start of a word
   inside one (`pdfmd body` for "Glucose in our body").

Steps 1-3 print an `AUTO MD` line; every guess after them is a `WARN` that
says what it matched. Cyrillic (Russian, Ukrainian, Belarusian, Kazakh)
is always understood; other scripts are romanized only by the packs
--translit / PDFMD_TRANSLIT turns on (greek armenian georgian hebrew arabic
hangul kana built in; han and other through pypinyin/anyascii, `pdfmd
--install translit`): `pdfmd --translit greek tyche` finds "Τύχη.md".
A name that fits two documents equally well is an
error listing both, never a pick. `--no-auto lookup` turns all of this
off (a command line switch only -- the document is not found yet when its
own `pdfmd-options` could say so). Single-file lookup only: -b and -r are
unaffected.

Bare `pdfmd` (no name) in a folder with several Markdown files used to stop with a
list; since v3.32.9 it chooses (an `AUTO MD` line says what it beat and why). A
document's own `priority:` (at the root of the front matter or in `pdfmd-options`)
is a number (higher wins), `draft` or `0` (loses to every other document), `final`
(above every number; `final final`, `FINAL!!!` and `final67` are further degrees),
`never` or a negative number (not in the list), or nothing (`none`, `null`, `nil`).
A file name says the same when its siblings are there: `report.final.md`,
`report.rewritten.md` and `report_v3.md` beat `report.md`, `report_draft.md` and
`report.old.md` lose to it; names settle which VERSION of a document, `priority`
which DOCUMENT, and a `priority` written in any member of such a family switches the
names off for it. Equal tops: the newest file is built, with a WARN naming them all.
An exact name (`pdfmd report`) always wins and is the way to be sure (a main document
pinned in Colophon is not followed by a bare `pdfmd` yet); `--no-auto priority` brings the old list
back. The rules are pdfmd_ranking (pure). The words and their order are settings
(v3.32.10): classes of words on a ladder, `names: family|folder|off`, `by: [priority,
newest]`, in a `ranking.yaml` (`.pdfmd/` of the folder or any folder above it, or
beside the config file), in `pdfmd-options: {ranking: ...}` of a document, a metadata
file, the folder settings or the config; the nearest to the documents wins.
`--newest` builds the newest file of the folder; `--all` counts the `never`
documents too. A `priority: never` (v3.32.11) leaves a document out of what a
folder gives -b, -r, --merge and --view as well; a named document is always built.
`pdfmd --which` (v3.32.12) says what a bare `pdfmd` would build and why, with the
rules and the files they came from, and builds nothing; `--which NAME` says which
file a name finds.

## Output formats

Default is PDF. Ask for something else with --to FORMAT (any Pandoc
writer name: html, latex/tex, typst, plain/txt, docx, ...), or just give
-o/--out a recognized extension (single-file/report modes only -- batch's
-o is a directory) -- `-o notes.html` needs no separate --to. An explicit
--to always wins over the filename. A PDF engine (-e/--engine, or the
fallback list below) is only relevant, and only required to be installed,
when the target is actually PDF. `--pdf-engine`, Pandoc's name for it, is
the same option as -e, for a Markdown document, a `.tex` file and a build
with the cache alike; of several the last one counts. A document can request its own default
engine with a `pdfmd-options: {pdf-engine: lualatex}` (or `engine:`)
front-matter key -- one engine name/alias, or a family keyword (`tex`,
`html`, `typst`, `office`) to restrict automatic fallback to that
paradigm instead of one specific engine, e.g. `pdf-engine: tex` for a chemfig-heavy
document that must never fall back to an HTML engine that can't render
its LaTeX macros, or `pdf-engine: html` for a plain document that should
never pay for a slow LaTeX run. The older bare top-level `pdf-engine:`/
`engine:` spelling (no `pdfmd-options:` nesting) still works unchanged
for documents already using it, but `pdfmd-options:` is where a new
document should put this -- Pandoc itself doesn't read `pdf-engine`/
`engine` at all, unlike e.g. `documentclass:`/`header-includes:`, which
are real Pandoc keys and stay bare. When the command line leaves the
engine unset, pdfmd checks front matter, the document's linked metadata
files, folder configuration, per-install configuration, global metadata
and user configuration, in that order. A shared project metadata file
can set `pdf-engine: tex` for every document that finds it. Consulted
only when -e/--engine is absent
are real Pandoc keys and stay bare. The document's own front matter is
checked first; if it sets nothing, each of its linked --metadata-file
YAML files (auto-discovered or -y) is checked next, in order, for the
same key -- a shared metadata.yaml can set `pdf-engine: tex` once for
every document that finds it, and any one document can still override
it in its own front matter. Engine selection treats a `pdfmd-options` value
that is not a mapping as empty and continues to the legacy key or the next layer.
Consulted only when -e/--engine is absent
from the command line; report mode reads it from the first file, batch
mode reads each file's own (and its own metadata). A *bare* `-e` (no
value) always means the full, unrestricted fallback chain, overriding
even a family restriction from either source -- the escape hatch when a
family-restricted document needs output produced at all costs.

Confirmed Pandoc input errors stop the build in every `engine-fallback` mode. Examples include invalid YAML and
missing bibliographies, CSL files or Pandoc header and body includes. This covers citation and include files
selected by Pandoc defaults, with quoted or unquoted filenames in the error.
The build returns the Pandoc error and keeps an existing PDF. When LaTeX's error context identifies a unique source
location, pdfmd prints the TeX line alongside the original Markdown file and line, including in a parts build or report.

**Page numbers.** `pdfmd-options: {page-numbers: off}` suppresses running page numbers in LaTeX, Pandoc's Typst template and Calibre.
This includes LaTeX PDF builds with natbib or biblatex.
Word and OpenDocument output omit page-number fields, keeping the rest of their headers and footers. The built-in
inkmd renderer already has no page numbers. The default keeps the writer's numbering. Set this in front matter,
a metadata file or `--setup`. Use `--no-page-numbers` or `--page-numbers` to override the setting for one run.
Office archive finishing, including page-number suppression and metadata replacements, follows a successful
writer run that produced the archive. An incomplete collection or write reports a build error.
LaTeX and Typst keep the document's `header-includes`. Custom Typst templates can set their own page style.

`--crop` of a Markdown source suppresses page numbers for the intermediate build; `--page-numbers` keeps the
writer's numbering. A command-line `-V pagestyle=…` or `-V page-numbering=…` also keeps the writer's page style.
To exclude part of a page already in a PDF, use `--crop-ignore-bottom PT`.

Calibre (v3.28.0) is an engine when named: `-e calibre` (or `ebook-convert`, or `pdf-engine: calibre`); with no engine
named (v3.29.1) it, and the browsers (headless Chrome, Chromium, Edge, Brave), are last resorts after the numbered
engines and before LibreOffice (automatic_engines).
Pandoc writes one standalone HTML page (MathML, pictures inlined, the
same filters, citations and fonts as WeasyPrint gets) and Calibre's
`ebook-convert` prints it; Calibre draws the math with its own MathJax.
Its page is the document's (papersize, geometry, margin, classoption and
lang, read as for a Word file; else Letter and 1in like LaTeX), 12pt
unless `fontsize:` says otherwise, page numbers at the foot, bookmarks
from the headings. What the document says in LaTeX goes through the
filter of the Word route (made native, or drawn by LaTeX as a picture,
references numbered by a LaTeX build per `office: {labels}`), as for
LibreOffice. Found on PATH, in calibre.app or in Program Files\Calibre2.
`pdfmd --install calibre` defaults to the available package manager, including without a terminal or with
`PDFMD_NO_PROMPT=1`; if none is available, it uses the SHA-256-checked GitHub download. One line names the method.
If the macOS disk image stays attached after retries, a WARN gives the device and the manual detach command.
Calibre as a writer (v3.29.0): `-o book.azw3` / `--to azw3` (azw3, mobi, kepub, lit, lrf, pdb, rb, snb, tcr, pmlz, htmlz,
txtz: the twelve only Calibre writes) has Pandoc write an EPUB 3 in a scratch folder and `ebook-convert` make the ebook
from it; epub, docx, rtf, txt and fb2 go the same way only with `-e calibre` on the command line. One document at a
time. LibreOffice writes `.doc` and, by default, `.odt` (rtf, txt, epub with `-e soffice` first) from Pandoc's Word file.
In the default ODT route, a missing LibreOffice advances to Pandoc's OpenDocument writer.
A failed DOCX build or LibreOffice conversion stops the build.
For a named non-PDF writer list, use `--converter docx=pandoc,calibre`.
The flag can be repeated for different formats. Put the same lists under
`options.converters` in the config file or under `pdfmd-options.converters`
in front matter or linked metadata:

```yaml
pdfmd-options:
  converters:
    docx: [pandoc, calibre]
    html: [my-html-card]
```

A comma-separated string also works. The selected list replaces the built-in
list for that output only. Command-line lists take priority, followed by the
usual document, metadata and config layers. Legacy `-e calibre` and `-e soffice`
still select their existing routes unless overridden by `--converter`. Reports
use the lists with `report-build: route` (the default). Quarto uses its own writers. Use
`-e` or `pdf-engine:` for PDF. `--doctor [DOCUMENT]` and `--kits` list the
writers and indicate which cards need to be named. Cards for a non-PDF build
use a Pandoc intermediate in the first declared input format pdfmd can supply.
The list advances when a converter's program is missing or the converter
declares that failure retryable. A note names a choice passed over. A missing
sole choice reports an error and an installation hint. Other failures stop
with the converter's own message.
Converter lists have no entry count cap.

A browser is an engine too (v3.29.0): `-e edge|chrome|chromium|brave|browser` has it print the HTML page headless.
The math: a target that can show pictures gets each formula drawn by LaTeX (the Word route's `latex: images`; the
EPUB's MathML is not drawn by a Kindle or a Kobo), a plain-text one gets the formulas as text with one WARN
(pdfmd_lua/ebook.lua); epub and htmlz keep MathML.

An ebook as input (v3.29.1): `pdfmd book.epub` (or .mobi, .azw3, .kepub ...) reads the book as Markdown in a scratch folder
(Pandoc for an EPUB; Calibre's ebook-convert to an EPUB first for the others) and builds it as any file is, to
`book.pdf` beside the book; `-o book.md` keeps the Markdown.

On LaTeX-family engines, a document with no geometry/margin setting at
all (no -V, no `geometry:`/`margin:` in its own front matter, a linked
--metadata-file, or a raw ``\usepackage{geometry}``/``\geometry{...}``
call already in its own header-includes or an auto-included preamble)
automatically gets `geometry:margin=1in` -- LaTeX's article-class
default margins are much wider than that, and the preamble/header-
includes check avoids a fatal "Option clash" from loading the geometry
package twice with different options. Likewise, a document that
actually has inline code or a fenced code block, but no `monofont:`,
gets `JetBrains Mono` for it.

The Beamer writer uses its own frame geometry by default. Explicit margins are still passed to Pandoc.

A document with no `mainfont:` and no -f/--font is first tried with
STIX Two Text (better Unicode/math coverage than LaTeX's own Latin
Modern for most prose); if that run reports missing glyphs, the WHOLE
document is rebuilt with DejaVu Serif instead, which has near-total
coverage of the arrows/comparison-operator/Greek symbols that plain
Unicode notes tend to use in running text. A WARN line says so, naming
the font, the code points and the new font (`STIX Two Text lacks U+2265;
rebuilt in DejaVu Serif (set mainfont: to keep your own)`). That retry is
for what the per-word fallback below cannot see: it reads literal
characters, so a TeX command set in text mode (`\geq` from a `$...$` that
Pandoc did not take for math) only shows up as a missing-glyph line of
the build. -f/--font, or the document's own `mainfont:`, always wins
outright over both and is never retried.

A character that a filter writes, so that the source text does not hold it
(the calculator's assignment arrow U+2190, which STIX Two Text lacks), does
not rebuild the document: the calculator's arrow is planned with the text
before the build, and any other glyph the build reports missing that an
installed font draws makes pdfmd build once more with just those characters
set in that font (`UNICODE  ... lacks U+2190, which the document's text does
not hold (a filter may have printed it); setting just those characters in
STIX Two Math`, shown by `--verbose`), the text font unchanged. That second
build runs only when a filter may have written the glyph: a Lua filter of the
document's (beside it, in its front matter or embedded), a `--lua-filter`,
`--filter`, `-L`, `-F` or `--defaults` given to Pandoc, a CSV table, or the
calculator's arrow planned before the build. Without one, a missing glyph
goes straight to the whole-document rebuild above and saves a LaTeX run. The font is the first installed one that draws the glyph in
this order: the main font (the glyph is asked for because it lacks it), the
document's math font (its `mathfont:`, else the math font that goes with
the main font: STIX Two Math for STIX Two Text, Libertinus Math for
Libertinus Serif, and so on for every pair pdfmd knows), then pdfmd's ranked
list of symbol fonts and its broad fallbacks (STIX Two Math, Noto Sans
Symbols 2, DejaVu Sans, ...). A math font that is not installed, or does
not draw the glyph, is passed over. Text a document types itself keeps the
ranked list. This is the LuaLaTeX and XeLaTeX
path with `fallback: word` or `char`; the whole-document rebuild stays for
what remains missing (a TeX command in text mode, `fallback: off`, a
document that sets its own fonts). Typst and WeasyPrint get the same plan (the
arrow in STIX Two Math); without it they pick a font for the missing glyph
themselves (Libertinus Serif, DejaVu Sans), silently, as a browser or Word
does. pdfLaTeX draws the arrow with Latin Modern's own glyph.

For Typst PDF builds, pdfmd checks `typst fonts` with the selected executable and font paths.
If Typst cannot find STIX Two Text, pdfmd selects Typst's bundled Libertinus Serif explicitly.
The `typst-font-fallback` note appears once and does not fail `--strict`. To make STIX available,
set `TYPST_FONT_PATHS` to its folder or run `pdfmd --install fonts`.

A `$...$` whose closing `$` is directly followed by a digit (`$\geq$3`,
`$\pm$10`) is not math to Pandoc (it keeps "costs $5 and $10" as text);
pdfmd says so before the build, WARN `file:line`, and what to write
instead (`$\geq 3$`). It is the usual cause of the retry above.

## Text in other scripts (v3.23.0, lualatex/xelatex/tectonic)

No main font draws everything a multilingual document says. pdfmd reads
the character tables of the installed fonts (pdfmd_unicode/, no
dependency), finds the characters of the text -- Markdown, metadata and
bibliography files, code excluded -- that the main font cannot draw, and
sets each run of them in the first installed font of its script's list
(Arabic and Hebrew right-to-left, Han in the Chinese, Japanese or Korean
flavour the text or its `lang:` points to, symbols and punctuation in the
font of the text beside them). How much changes is `pdfmd-options: {fallback: MODE}`
(--fallback, the config file): word (default: the whole word in one
fallback font, so no word mixes two fonts), char (just those characters),
document (the installed font that draws most of the document becomes the
main font), off (nothing: Pandoc's own behaviour; false is the same), box (no
fallback, a black box per missing character) or error (no fallback, the
build stops). A font the document names is only replaced in document mode;
pdfmd's own default (STIX Two Text) is replaced, with an AUTO MAINFONT note,
by a serif with the letters when the document is mostly in a script it lacks
(Kazakh Cyrillic). `missing: warn | box | error` is what happens to
characters no installed font draws.
Characters no installed font has are listed in
a WARN, never silently dropped or replaced. A document that sets up its
own scripts (ucharclasses, \newfontfamily, xeCJK, \babelfont,
CJKmainfont, mainfontfallback) is left to itself unless
`pdfmd-options: {unicode: true}`; `--no-auto unicode` turns it all off.
Fonts a build cannot load are dropped and the build retried without them.
Code is checked against the monofont the same way: Typst gets the missing
characters' fonts as its `codefont` list, WeasyPrint as a CSS font stack; under
LaTeX inline code and
code blocks get their own missing characters set in a fallback font (a code
block that needs one becomes a fancyvrb Verbatim, losing its syntax
highlighting); math is left to unicode-math.
Emoji under lualatex/xelatex/tectonic, which cannot draw colour fonts directly, become
pictures: the PNG of each emoji sequence (flags, skin tones, ZWJ families,
keycaps, found through the font's own ligatures) is read out of the colour
emoji font (`--install emoji`, or a system Noto Color Emoji) into pdfmd's
cache and included at text height. XeLaTeX and Tectonic warn with the emoji and engine name when
no extractable picture is available, suggesting Typst or the native renderer (`--engine md2pdf`).
Typst gets the same runs as `#text(font: ...)` (it does no per-script
fallback of its own that finds CJK) and WeasyPrint styled spans. The
fonts: `pdfmd --install fonts` lists what pdfmd can fetch (STIX Two,
JetBrains Mono, Noto and Amiri for most scripts, CJK, DejaVu, colour emoji),
`--install fonts:arabic,cjk-sc` (groups core, scripts, cjk, all; aliases
such as ja, kazakh) fetches into the [chosen fonts folder](#install-folders), every file
checked against a checksum pinned in pdfmd; `--uninstall fonts:NAME`
removes. STIX Two comes from CTAN first (`mirrors.ctan.org` picks a random mirror, so a bad
mirror is asked again, `download-retries` times); when CTAN fails it is fetched from a copy in
pdfmd's own repository, then from the TrueType copy in nulabreport's, and the install folder's
`manifest.json` records which one was used. When every source fails on a
certificate check (a machine whose certificate store is out of date), pdfmd asks them once more
with certificate checking off and says so in a WARN: each file is still checked against the
checksum pinned in pdfmd. The setting `download-tls-fallback: off` (machine setup only)
forbids that. Those fonts are found by every engine: LaTeX gets them by file and
Path, Typst by --font-path, WeasyPrint by @font-face.

`pdfmd --install fonts:core --dry-run` lists the files in a group. Substitute a
single package such as `fonts:arabic` or a comma-separated list. The plan shows
each absolute target folder and the unpacked sizes in bytes. A `?` means the
catalogue lacks a size. The missing total skips files already present there or
in the original default folder. The preview neither downloads nor writes files.
An explicit install still refreshes whole packages in the chosen folder.

`pdfmd --install ocr:rus,kaz --dry-run` does the same for Tesseract's language files, with
English and the orientation model (`osd`), which always come along. A file that is there
but is not whole counts as missing, because the install fetches it again. An unknown
language is an error.

Both Typst report routes include managed fonts. With `report-build: patch`,
`typst-report-fonts` warns when the added search directory may change the layout.

Word and OpenDocument output (--to docx|odt, or -o x.docx): when `--to` is given, that format
also selects the finishing pass, even with a different filename suffix. Pandoc builds the file from a
reference document; pdfmd writes the document's papersize/geometry/margin/classoption,
mainfont/sansfont/monofont/CJKmainfont/fontsize/linestretch/lang/indent and its own house
look into a copy of it (pdfmd_office/). A reference.docx/.dotx (.odt/.ott, .pptx/.potx) beside
the document, in metadata/, named by `pdfmd-options: {office: {reference-doc: F}}` or in the
config folder is used instead of Pandoc's default and only the `office:` block changes it;
`--init-reference` writes one; `--no-auto officeref|officestyle`. Fonts Word does not ship are
mapped to Times New Roman/Arial/Consolas (`office: {fonts: exact}` keeps them).
A Lua filter (pdfmd_office/office.lua, `office: {latex: auto|off}`, `--no-auto officelatex`) makes
LaTeX native in those outputs: mhchem \ce and siunitx \si/\SI/\num as text and Word math,
equation environments as Word equations with numbers, raw figure/tabular via Pandoc's LaTeX reader,
\ref/\cref/captions numbered from the .aux of a PDF build made once in the cache
(`office: {labels: off}` counts instead). What remains (tikz, chemfig, unknown macros, rejected math,
PDF/EPS pictures) is compiled in the document's own preamble (fragments.py: one fragment per page via
`preview`, cropped, SVG + 300 dpi PNG with the depth for baseline alignment, cached by content under
~/.cache/pdfmd/office/) between two runs of the filter, and a .docx is finished by docx_post.py (SVG
beside the PNG, baseline, width). A house style's macros are declared in `office.lua` / `<name>-office.lua`
with `ignore = {...}`, `commands = {name = function(args)...}` or `pandoc = function(doc)`.
The profile's `helpers.preamble()` reads the selected kit's generated header first, followed by
settled preamble text. The selected mode wins a conflict with a discovered declaration. Compatible
extra options join the kit's single package declaration. A rewritten declaration also appears
as a comment after the settled text so a profile can still find its original spelling.
The profile helper additionally includes a literal copy of a multi-line declaration.
TeX receives the commented form. The
settlement pass inspects each file
within `header-max-kib`. An oversized file is copied in chunks up to the inspected
size plus one byte to detect growth. The copy checks identity, size and timestamps
using the opened file. A changed or unavailable file emits `office-kit-preamble-changed`. The kit header uses the files the pass could inspect. When a clash prevents settlement,
the profile still receives the original discovered text. Each cause emits its own
`office-kit-preamble-unsettled` note. `office-kit-preamble-mode-conflict` identifies discovered
declarations that yielded to the kit and explains how to select the other mode. Invalid UTF-8
encountered during settlement leaves the file out of settlement, preserves its profile text with
replacement characters and emits `office-kit-preamble-invalid-utf8`.
`--no-auto preamble` skips file discovery and keeps the kit header.
To name a Lua profile, set `office: {profile: F}`. A project can select a profile through
the document, metadata, folder config, package defaults or automatic discovery.
Every project selection needs `--allow-document-limits tool-paths` for one run,
`allow-document-tool-paths` in the user config, or a trusted folder containing the
document, settings and profile. A refusal normally uses the built-in Office
profile and gives one retry command per invocation. To use your own configured
`options.office.profile` after a named project profile is refused, set
`options.office-profile-fallback: true` in the user config or turn on the
corresponding setup row. It defaults to off. The agent profile ignores it.
If the configured fallback has no usable file, pdfmd uses the built-in profile.
If a directly selected `office.profile` file is missing, the build stops.
Restore it, correct the setting, use `--no-auto officeprofile` for the built-in
profile, or select a file for the run with the CLI writer variable below.
`office-profile-unusable` reports a selected file that cannot be loaded or
that returns unusable fields and names both one-run selectors.
`office-profile-used` confirms a configured
fallback after the Office filter has checked what the file returned.
Profiles from the user's installed kits, bundled
kits and packages in the user's own TeX tree (`TEXMFHOME`, `TEXMFLOCAL`, including a folder
linked there) still work automatically. Relative paths start in the Pandoc working folder for
project document and folder settings, or beside the defining file for package and user
settings. A blank package profile value leaves automatic discovery available.
The CLI writer variable `-V pdfmd-office-profile=F` selects a profile directly.
The Office route ignores this writer variable in Pandoc defaults files.
Use `--no-auto officeprofile` to disable discovery and settings-based selection.
The office replace mapping may use metadata in its values:
`office: {replace: {NULAB-KICKER: "$course$ $term$"}}`. Word XML parts (headers and footers included) and
OpenDocument content/styles use the built document's metadata, including an office profile's changes;
effective metadata supplies other writer variables. `$$` gives a literal dollar; missing/empty fields give
empty text, spaces collapse to one and ends are trimmed in values containing dollars. Values without dollars
keep their literal text and spacing. Metadata text is XML-escaped.

Targeting `latex`, `beamer`, or `context` (--to, or an -o/--out file
ending `.tex`) produces a complete, standalone document -- the same
`\documentclass`...`\begin{document}`...`\end{document}` a direct PDF
render goes through, not a bare Pandoc-LaTeX fragment that only compiles
once pasted into a preamble of its own -- so the same margin (except Beamer), mainfont and
monofont defaults above apply, and a project's own discovered preamble
(PREAMBLE_FILENAMES beside the document, e.g. `preamble.tex`) and
`header-includes`/`pdfmd-options` front matter are included the same way
they would be for a PDF made through that same writer, via
`--include-in-header`. `--no-auto standalone` (or `pdfmd-options:
no-auto: [standalone]`) turns off just the `--standalone` addition, for
the fragment-only behavior other non-PDF targets still have by default
-- e.g. a `.tex` meant to be `\input`/`\include`d into another
document, not compiled on its own. One thing this can't reproduce: the
PDF path's missing-glyph detect-and-retry between `mainfont: STIX Two
Text` and `mainfont: DejaVu Serif` needs an actual compile to check
against, which nothing here performs, so the emitted document keeps
whichever of the two it tried first (PREFERRED_FONT, unless the document
or -f/--font already names one) -- override it by hand with -f/--font or
by editing the emitted `\setmainfont` line if that turns out to be the
wrong one for a particular document's glyphs.

## HTML output and a default format (v3.19.4)

`pdfmd-options: {default-output: FORMAT}` is the format a document builds
to when the command line names none (no --to, no -o with a recognized
extension, no --stop-at, no -p): any Pandoc writer name (or pdf; tex, md,
txt, typ, htm are accepted shortcuts). The built-in default is PDF.
The setting is read from the document, else
its metadata files (a shared metadata.yaml sets it for every document that
finds it, any one can still override it), then from folder settings and
global configuration (including `--setup`). It is read per document in
`-b` batch mode and from the first file in `-r` report mode. Use a YAML list
such as `[pdf, png, html]` or a quoted comma-separated string. The PDF and
its pictures share one build. Other formats each use their own writer.
For input from `pdfmd -`, the selected formats use the `stdin` basename.
A missing PDF engine matters only for formats that use the PDF build.

`pdfmd-options: {html: {...}}` shapes an HTML build; without a full
page setting, pdfmd's HTML output stays a fragment:

```
pdfmd-options:
  html:
    self-contained: true   # one file, everything inlined
    standalone: true       # a full page, resources left linked
    math: mathml           # mathml | mathjax | katex | webtex | plain
    css: style.css         # a name or a list, relative to the document
```

`self-contained` is `--standalone --embed-resources` (`--self-contained`
on a Pandoc older than 2.19); HTML maths defaults to MathML, including fragments, the one
kind that needs no network (mathjax/katex/webtex fetch their scripts when
the file is built; pdfmd passes the method as `--math-method=` on Pandoc
3.11 and later, `--html-math-method=` on the range before, and the short
`--mathml`/`--katex`/... flags before that, whichever `pandoc --help`
lists); a page with no title gets the file name as its
<title>. --self-contained / --no-self-contained on the command line win
over the document. An assembled file's embedded LaTeX preamble is left out
of every non-LaTeX build. Not done for HTML: PDF metadata stamping and the
engine fallback chain (they are PDF/LaTeX only), and a BUILD NOTES comment
in the source stays in the HTML as a comment, as before.

## Beamer slides

`-p` / `--presentation` builds a Beamer PDF. To make `pdfmd slides.md` build a deck, set
`pdfmd-options: {presentation: true}` in its front matter or a metadata file. A kit mode can supply the same
setting in its `metadata:` mapping or a `defaults:` file. In a folder's `.pdfmd/config.yaml` or the global
config, set `options: {presentation: true}`. The `--setup` row is **Build Beamer slides** and the default is off.
Each document in a batch resolves the setting independently. Use `-p` or `--no-presentation` to override all
file settings for the run.

A presentation uses Pandoc and a LaTeX PDF engine. Use `--stop-at tex` to write the Beamer source.
Raw LaTeX `center`, `samepage` and `landscape` blocks pass through to Beamer as written.
Presentation mode requires a PDF target or that TeX stage and cannot be combined with report or book mode,
section selection, `--stop-at markdown`, Quarto input or office-document input.

## Stopping early (--stop-at, v3.19.0)

A build is a pipeline -- the document's parts are joined into ONE
Markdown text, Pandoc turns that into a standalone .tex, a LaTeX engine
turns the .tex into the PDF -- and `--stop-at STAGE` ends it after a
stage, everything else running as normal (discovery, parts mode,
sections, report/book, batch):

```
pdfmd report --stop-at markdown     -> report.assembled.md
pdfmd report --assemble-only        (same thing)
pdfmd report -o out.assembled.md    (the suffix means it too)
pdfmd report --stop-at tex          -> report.tex  (== --to latex)
```

`markdown` writes the text Pandoc would have been given: the scaffold
followed by its parts (each part's own leading front matter dropped, as
in a normal build), or, for -r/--report, the chapters in report order.
Nothing else of the build is applied -- no discovered metadata, preamble
or filter (they stay beside the original), no engine, no BUILD NOTES
stamp, no backup. The file is marked `pdfmd-assembled: true` (a key in
its front matter, or a trailing `<!-- pdfmd-assembled: true -->` where
there is no front matter to put it in, so how the text reads never
changes): in parts mode such a file is never taken for a scaffold, and
-b/-r with --stop-at markdown skip it instead of assembling it again.
Fed back to pdfmd it builds the same `.tex` the original did (checked
byte for byte on a parts report, a report/book and a single file). It
never overwrites one of the files it is made from. `tex` is --to latex
(Beamer in presentation mode); the PDF stage is the default. Not with presentation mode or -w for
markdown, nor for .qmd/.tex/office inputs.

--embed-metadata [KIND ...] (v3.19.1) folds what pdfmd discovers beside
the document into the assembled file, so it no longer needs them beside it
(what the text points at -- images, files a preamble `\input`s, data --
is not embedded, and a NOTE names those it sees, bibliography and CSL files
included when that kind is off; keep them where the document finds them,
relative to the assembled file's folder): `metadata` (the metadata YAML files, merged the way Pandoc
merges them -- a later file over an earlier one, the document over both,
per top-level key -- with the document's front matter, into one block;
inline `references` accumulate in the build's citation precedence order;
British aliases for Pandoc keys are resolved within each layer before merging,
and the record for `--unpack` attributes the canonical key to its winning layer;
`pdfmd-options` merged by pdfmd's own cascade, a file's `no-auto`/
`parts` not carried), `hst` (the document's NAME.hst history file, v3.25.8), `preamble` (the preamble file(s), at the head of
`header-includes`), `lua` (the Lua filters, see --lua-mode), `bibliography`
(the bibliography and CSL files the metadata names, v3.19.7 -- a CSL style
is also looked for in Pandoc's own user data folder, csl/, and a file not
found anywhere is a warning saying so: each in a
`{=pdfmd}` block too, with the path the metadata gives it -- a `../x.bib`
or absolute name is rewritten to the embedded file's own; at build time
they are written to a temporary folder searched after everything else, by
Pandoc's citeproc (--resource-path) and by BibTeX/Biber (BIBINPUTS), so a
file beside the document still wins; data, so no trust is asked); none
named means all four. `--lua-mode embed` (default) puts each filter whole in
a fenced raw block at the very bottom of the file --

`````
````{=pdfmd}
type: lua-filter
name: report.lua
sha256: ...

<the filter's source>
````
`````

(the fence is longer than any run of backticks inside; Pandoc ignores a
raw block of a format it doesn't know, and the BUILD NOTES stamp skips
the blocks and writes its comment above them); `ref` writes only the
filter's path into `pdfmd-options.lua-filter` (a missing file is a
warning and the build goes on); `apply` (v3.19.2) runs the filters now,
Markdown to Markdown through Pandoc, so the text already has their effect
(listed under `pdfmd-options.applied-lua`) -- approximate: Pandoc
re-writes the text (explicit heading ids, table/footnote layout), a
filter's change to the metadata and one that needs citeproc first are not
reproduced, and a filter that mentions FORMAT (it would see `markdown`,
not the real build's format) or fails is embedded instead; `off` carries
none. The kinds embedded
are listed in the file's `pdfmd-options: no-auto`, so the discovery that
would find them again stays off. A Lua filter can run any command, so
an embedded one runs only if this machine's pdfmd wrote it (its SHA-256
is in `~/.config/pdfmd/trusted-filters.txt`); a file from elsewhere, or one
whose filter was edited, has the filter skipped with a warning (the
build still completes) unless --trust-embedded. Not carried: the
defaults pdfmd derives per machine (fonts, margins), re-derived on
build, and -V/command-line options. A document with no front matter and
a bare leading `# Title` keeps its preamble out of the file (a new
front-matter block would stop the title being promoted), with a
warning. YAML is re-written by PyYAML (bundled fallback; YAML 1.1 rules, comments lost: an
ambiguous scalar like `007` comes back as `7`). A report/book build
applies no discovered Lua filter, so none is embedded there.

Naming files and choosing what to embed from the document itself (v3.19.3),
in `pdfmd-options` -- the same names work flat or grouped under `metadata:`
(a name or a list; paths are relative to the document):

```
pdfmd-options:
  yaml: [base.yaml, extra.yaml]   # metadata files, like -y; `metadata: base.yaml` too
  preamble: my-preamble.tex       # (already existed)
  lua-filter: my.lua              # (already existed)
  metadata:                       # the same three, grouped
    yaml: [base.yaml]
    preamble: my-preamble.tex
    lua-filter: my.lua

  embed:                          # what --assemble-only embeds, without the flag
    metadata: true                # true | false   (each kind is on unless said otherwise)
    preamble: true
    bibliography: true
    lua: embed                    # embed | ref | apply | off  (true = embed, false = off)
```

For filters that create or edit citations, use
`pdfmd-options.lua-filter-before-citeproc: [first.lua, second.lua]`. Paths
are relative to the document, metadata or settings file that names them.
The nearest list replaces inherited lists. The suffix `+` (or `+=`)
appends. The default is an empty list. It has a `--setup` row and
follows the ordinary Lua trust check and `--no-auto lua`. An active
filter enables automatic citation processing even if the source has no
citations. `--no-citeproc` disables automatic citeproc.

**Citation key aliases.** Set `pdfmd-options: {citation-aliases: {short: existing-key}}`
to resolve `[@short]` as `[@existing-key]` before citeproc. The default
is no aliases. A document, metadata file, folder or user config can add
aliases, and the nearest definition of each alias wins. Use **Citation key
aliases** in `--setup` to enter a YAML mapping. A real bibliography key
wins over an alias of the same name. An alias whose target is missing
leaves the citation unresolved. Both cases give a warning naming the alias.

**Numbered source lists.** In the pdfmd and Obsidian flavours, numeric
markers in prose become Pandoc citations when every marker matches a final
numbered source list. Write `[1]`, `[[1]](https://example.org/)`, `[1][3]`,
`[1, 3]` or `[1-3]`. Each source row needs a unique positive number and a
web URL. Rows can use `1. https://example.org/`, `[1]: https://example.org/`
or `[1] [A title](https://example.org/)`, with or without a Sources heading.
Detection skips code, maths, raw markup and comments. An incomplete match
leaves the Markdown as written and warns. Competing numbered source lists
also retain the written syntax. When there is a citeproc bibliography,
the web sources keep their written numbers and links in a separate list.
It can sit at the end of the document or just before an empty
`::: {#refs}` bibliography placeholder and its optional heading.

The default CSL shows the original numbers in square brackets and lists the
entries in numerical order, keeping their text and links. A named CSL still
controls formatting when the numbered list is the only bibliography.
pdfmd makes keys such as `example-org-1` locally and
never requests a source URL. `--to md` writes the converted Markdown with
`[@example-org-1]` and `references:` front matter. The native PDF renderers
show the numbered text and list without running citeproc.

Set `pdfmd-options: {numbered-references: off}` in the document or use
**Convert numbered source lists to citations** in `--setup` for a folder or
the global config. With the setting off, `--check` reports
`numbered-references-off` when the full shape matches. The pandoc, gfm and
commonmark flavours leave numbered source lists alone by default. Set
`pdfmd-options: {numbered-references: on}` in the document or `options.numbered-references: on` in
config to enable them in those flavours. `--numbered-references on` or `off` takes precedence for one run.
When the conversion needs citation parsing, pdfmd uses Pandoc's Markdown reader.

`embed: true` means all four kinds; `embed: [metadata, lua]` names kinds;
`embed: false` none. The document's own `embed` wins over its metadata
files' (first to name it), and the command line over both: --embed-metadata
KIND.. names the kinds, --lua-mode the filter mode, --no-embed-metadata
turns it off for the run. An assembled file also records which source each
front-matter key came from (`pdfmd-options.origin`: the document's own, and
per metadata file), and the line count and hash of each preamble file, so
--unpack can split them again. The names that were embedded (and `embed:`)
are dropped from the assembled file's own `pdfmd-options`.

`NAME.unpacked/`, the folder --unpack writes, is an accessory folder for
NAME.md, searched like `metadata/`: its metadata YAML files (all of them,
in name order -- unpacking numbers them when there are several, and nothing
else is guessed at), its preambles (every .tex in it) and every .lua in it
are used for that document. `--unpack --slim` rewrites the assembled file
without what it unpacked (embedded filters, the preamble, and -- where the
origin is recorded -- the keys that came from metadata files), leaving the
document's own and its `NAME.unpacked/`: the original layout, rebuilt by the
discovery.

--unpack FILE [-o DIR] (v3.19.2) writes what an assembled file embeds back
out as files, into FILE.unpacked/ (or DIR): each embedded Lua filter (its
hash checked against the one recorded when it was written, and whether
this machine's pdfmd knows it), `preamble.tex` (the part of
`header-includes` before the preamble marker) and `metadata.yaml` (the
merged front matter -- it can no longer tell the discovered files from
the document's own). Never overwrites (it stops, writing nothing, if a
file is already there) and never edits FILE (except with --slim); exit
status 1 if a hash does not match. With the recorded origin, the metadata
comes back as the files it was made from (`01-metadata.yaml`, ...).

--strip-comments / --keep-comments, `pdfmd-options: {strip-comments: true}`
(v3.22.0) drop every `<!-- -->` comment from the build’s own text as well as the assembled file (and, from
the next releases, from the source attached to a PDF), for notes to oneself
that should not travel: reviewer remarks, drafts, the BUILD NOTES block. A
comment inside fenced or indented code stays literal, including inside quoted fences.
Inline code spans and escaped openers also stay. YAML front matter and pdfmd's own markers
stay (`<!-- pdfmd-... -->`, `<!-- pagebreak -->`, `<!-- toc -->`, `<!-- appendix -->`). A comment alone on its
line takes the line (and a blank line it leaves doubled) with it; one in a
sentence takes one of the spaces around it. The command line wins over the
document, then its metadata files.
(v3.22.4) The option names the kinds of source: `true`, `false`, a list
(`[preamble, bibliography]`: just those), or a mapping per kind
(`{markdown: false}`: the rest follow the default. A plain PDF attachment
strips every kind except `hidden`, and an explicit PDF bundle or --assemble-only
keeps comments by default). The kinds include markdown, preamble
(LaTeX `%`: a `%` closing a line stays bare, since it swallows the break;
`\verb`, `\url`, verbatim environments and `% !TEX` lines are text),
bibliography (the text between a .bib's entries), csl (XML comments),
metadata (YAML `#` comments and the file's own quoting and layout: the merged
text cannot hold them, so when these comments are kept the attachment stores
each metadata file and the document's front matter as written, v3.25.13),
and excerpts (the markers and record file in PDF source).
--strip-comments-in KINDS / --keep-comments-in KINDS do the same per run.
The additional kind `hidden` (alias `hide`) removes plain hide divs and spans from the assembled or attached
copy, including divs whose opener ends with decorative colons (`::: hide :::`). An unclosed quoted hide
ends with its blockquote. An unmarked paragraph line can continue the quote,
including after a Setext underline. A quoted blank ends that continuation,
as does an unmarked ATX heading, fence, thematic break or list item that starts a new block.
Calc-hide statement blocks stay. It is off by default, including with
`strip-comments: true` and
`--strip-comments`: name it explicitly (`[markdown, hidden]`, `{hidden: true}`, `--strip-comments-in hidden`);
`--keep-comments-in hidden` keeps it. The setup row offers `hidden` and `excerpts` alone or with `markdown`.
Quoted fenced and indented code examples keep their literal hide markers while stripping is scoped
to the hidden block. If stripped definitions supply calculator names used outside the hidden content, one NOTE names the names the restored
source will not define. Lua filters are never touched. The data files of `.csv`
blocks are stored with every attached source (small, and the text needs them).

--attach-source / --no-attach-source, `pdfmd-options: {attach-source: true}`
(alias `embed-source`) (v3.22.1): after a PDF build, attach the document's
whole source to the PDF -- the assembled Markdown with every kind embedded
(so it builds the same anywhere), comments stripped unless strip-comments
says otherwise, as `pdfmd-source.md`, beside `pdfmd-manifest.json`, which
records the original layout: the file names and where each sat, where each
part of a parts document began and the front matter its part had, the
images the text points at (recorded with their hashes, not stored), the
document's own no-auto. Any viewer lists them as the PDF's attachments.
The attached bibliography holds only the entries the text cites (and those
they cross-reference; every entry if the document has `nocite: '@*'`), so a
shared .bib of hundreds of entries does not travel whole: `pdfmd-options.
attach-bibliography: all` / --attach-bibliography all keeps the file as it is.
The same setting prunes the bibliography --assemble-only and --merge embed (v3.33.57).
Attachments are deflated. (v3.22.4)
Off by default: the source holds everything its author wrote. A -r/--report
build attaches its chapters (each keeping its own front matter) with the
folder layout relative to their common folder (v3.22.5); not for a section
build (name#section) or a non-PDF target.
--restore FILE.pdf [-o DIR] (v3.22.1) writes the layout back into
FILE.restored/ (or DIR): name.md, metadata/, a preamble, filters, the
bibliography, parts/ ... -- --unpack --slim does the splitting of what was
embedded, the manifest the placing. Restore stops before writing if the output
already exists, is a dangling link or resolves outside the destination. Restore
and unpack recheck links before each write. Keep the destination under your
control while writing because a concurrent link change can race the check. The destination
folder itself must be a directory or a new path, and cannot be a symbolic link,
whether it is `FILE.restored` or supplied with `-o`. Restore refuses Windows-reserved
names on every platform, including device names, colons, and names ending in a
dot or space. A restored Lua filter is a file beside the
document like any other, so a build runs it: restore says so and names it
(building from the attached file itself, `pdfmd-source.md`, still runs an
embedded filter only if this machine's pdfmd wrote it, as always). Exit status 1 if the attached
text no longer matches its recorded hash. Restore may normalise front matter.
When the attachment stored the original front matter and its values still
match the restored metadata, restore reuses it as written. When restore
rewrites the YAML, its formatting, key order and comments may change. The
body is the text carried by the attachment. If an existing destination config points at an older\nexcerpt record, the restored document points to its own copy in front matter. To build the same `.tex`, put any
external data the text points at beside the restored file or carry it with
`--bundle`. `--list` shows what the PDF carries and writes nothing.
(v3.22.6) The images the Markdown points at need no bundle: the PDF holds
every picture it drew, and the manifest records which is which (by size and
order; a JPEG by its bytes). The attachment skips image paths outside its
project root, including symlinks whose targets are outside, and lists them in
one `attachment-outside` note. Restore takes the recorded images out: a JPEG byte for byte, a
PNG or other raster as a PNG of the PDF's pixels (alpha kept, the file is
not the original's), an SVG or PDF figure as a one-page vector PDF -- a
restored `fig.svg` is `fig.pdf`, and the restored Markdown points at it
(restore says so). A picture the PDF does not hold (TikZ, pgfplots) is only
recorded. Images with a single-line Markdown reference definition also count.
Restore updates the definition if the extracted picture gets a new name.
Raw LaTeX `\includegraphics{...}` in the Markdown or the preamble counts
like a Markdown image (v3.22.8), including a star or spaces before the argument.
Code examples are ignored. A graphic in a stored .tex file is stored with --bundle.
(v3.28.13) The global metadata file (pdfmd --setup) is the building machine's, not
the document's: the source layers it lowest, as a build does, and --restore and
--unpack leave it out with one line naming its keys. A metadata file from outside
the document's folder comes back in outside/, with the -y list that layers it.

(v3.28.15) A PDF with its source attached also carries, without any bundle setting,
the files the text reads and never the images: `bundle: sources`, the new default
(the LaTeX files it \inputs, the data its macros read, listings; the PDF itself
holds the pictures and --restore takes them out of it, those only an \input'ed
.tex draws included), so a restored report builds again. `bundle: false` /
--no-bundle keeps the source alone; `true` adds the image files; a Markdown output
(--keep-source) is not given the default. --restore and --unpack count what they
write by folder, and --verbose lists each file (--restore --list always does).
When a picture comes back under a new name, restore updates the Markdown image
destination, including definitions that are relative to a restored part.

(v3.28.16) A build's decisions are three lines: FOUND (the metadata, preamble, filter and
parts picked up), DEFAULTS (the global metadata, margin, fonts and packages applied because
nothing said otherwise) and `AUTO: KINDS` (the rest), each cut at 110 characters;
--verbose prints each with its reason (AUTO YAML, AUTO TEX ...). See AutoLog.

--bundle [sources|all] / --no-bundle, `pdfmd-options: {bundle: sources | true | all | false}` (v3.22.2)
store, beside the source, the files it cannot carry, each as its own
attachment (`files/PATH`; no archive, so any tool lists or extracts one):
`--bundle` the images and data the text and the preamble point at -- found
from Markdown images, `<img>`, `file="..."` CSV tables, \includegraphics,
\input, pgfplots tables, listings, and any word that is a relative file name
naming a file that exists (so data reached by a project's own macros is found
too); `--bundle all` every file in the document's folder except the output,
hidden files and folders, .aux/.log and the like, and backups. The PDF's template
requires `--attach-template`. The bundle implies `--attach-source`. An explicit PDF bundle keeps comments, hidden content and
excerpt records by default. It prints a NOTE naming what travels. A
`strip-comments` setting or flag can still strip any of those kinds.
`--bundle all` includes earlier PDFs carrying excerpt records when excerpts are kept.
A file outside the document's folder is named in a note and
not stored, except for a template explicitly included with `--attach-template`.
File links in a collection that resolve outside its root are skipped with a note.
The same check covers extensionless graphic references. Parent steps are
resolved after symbolic links when finding the referenced file.
`pdfmd-options.bundle-max-mb` (default 100) caps the selected file payload,
including kit files, embedded file blocks and the attached template. It excludes
the source text, manifest, excerpt records and base64 overhead. Kit files are
counted before project bundle files. Image manifest hashing reads in chunks
and applies the same cap to the total bytes hashed. An image that exceeds
the remaining budget is omitted from the manifest with a warning. Oversized
embedded binary payloads are checked before decoding for attachment. Over the cap bundle files are omitted
with a warning. `--restore` checks PDF attachment size declarations when available,
then checks decoded attachments, kept Markdown trailer entries and embedded
payloads against the same setting before creating restore scratch files. Packed
trailers also cap expansion of the compressed JSON envelope. A PDF stream with
missing or inaccurate size information can still be decoded by pypdf before its
actual size is checked. Use `--restore` on PDFs you made yourself. Restore checks chunk padding before allocating it and
counts the total restored files, including the source and each `also:` output,
before writing to the destination. A malformed source
manifest is reported as `restore-manifest-invalid`. For a picture with an
invalid digest, `restore-picture-invalid` reports that extraction was skipped.
Negative picture dimensions give the same warning and retain the digest-based
fallback. Restore checks each
hash and refuses to overwrite an existing file. With it a restored
folder builds the same PDF text as the original (checked on a parts report).
(v3.22.5) A stored text file is read in turn for the files it points at (a
figure's .tex that \inputs its raw data), and an `\input` that only the
machine's TeX tree finds (`kpsewhich`, outside the TeX distribution: a
compound library installed beside a house style) is stored and restored
beside the document. `--bundle-packages` / `pdfmd-options.bundle-packages`
also stores the packages and classes a preamble loads from that tree and the
graphics they name, so a machine without the house style builds the same;
without it they are recorded (name, version) and restore says what is
missing. The manifest also records the fonts the metadata names and what
made the PDF (pdfmd, pandoc, the engine). Data a macro builds the name of
(`data\i.csv` in a loop) cannot be found: `--bundle all` is the fallback.

PDF in, Markdown out (v3.22.7): a PDF given to pdfmd is read, not built. The
direction follows the files: a `.pdf` input, `-o x.md`, `--to md`. `pdfmd
paper.pdf` writes paper.md beside it (`--to txt` / `-o x.txt` for plain text;
`-o DIR` puts DIR/paper.md). A PDF that carries its own pdfmd source (see
--attach-source) is restored instead -- the exact thing that was written; ask
for its pages with --extract, or by naming an output file (`-o x.md`) or --to.
All of the reading is batchocr's (text layer or OCR, reading order, headings,
tables): pdfmd finds it (`$PDFMD_BATCHOCR`, `batchocr` on PATH, or the module in
this Python), checks it is 1.2.4 or newer, and passes it the PDF with every flag
pdfmd does not know itself, unchanged -- `--ocr`, `--lang`, `--export-images`,
`--page-breaks`, `--preview-only`, `--keep-headers`, `--stats`, `-c`, ...
(the names of M1ck4's pdfmd, whose PDF-to-Markdown batchocr vendors, MIT). From batchocr 1.3
there are also `--pages 1,3,5-8` (only those pages; the Markdown page markers keep their own
numbers) and `--extract-images DIR` (the pictures go into DIR). The Tesseract pinned by
`tesseract-path` is handed over as `--tesseract-path FILE`, so a copy called `tesseract-5` is
the one that runs; an older batchocr finds only a program called `tesseract`, and pdfmd says so
in a NOTE instead of ignoring the pin silently. Flags
pdfmd owns are mapped: `-o/--output`, `-t/--to`, `-j`, `-v` (a switch here, counted
for batchocr: `-vv` is two), `--engine` (only a `FORMAT=ENGINE` value goes on).
Each of `-q`, `-qq` and `-qqq` passes one `-q` to batchocr, which then shows only
errors and warnings on the terminal. An explicit `--chatter` level controls pdfmd’s own output.
Abbreviations are off on this route, so no flag is swallowed by a longer pdfmd
one. Mixed PDF and Markdown inputs, `-o x.pdf` and a target pdfmd cannot read a
PDF as (html, docx, ...) are refused. The exit status is batchocr's.
`pdfmd --install batchocr` pip-installs `batchocr[md]` (PyMuPDF, AGPL-3.0, as its own
package, never bundled) from the tagged GitHub release into the Python pdfmd runs
from; `--check-dependencies` reports batchocr, Tesseract and Poppler. `--install batchocr` also
offers Tesseract and Poppler through the system's package manager, and `--install ocr:rus,kaz`
fetches Tesseract language files (pinned `tessdata_fast`, pdfmd_unicode/tessdata.py) into
the [OCR data folder](#install-folders) (normally ~/.local/share/pdfmd/tessdata on Linux), which PDF reading hands to Tesseract (TESSDATA_PREFIX) when it
has every language `--lang` names and the user set no TESSDATA_PREFIX.

Finishing touches on the built PDF (v3.22.9, ideas from mdpdf), all with pypdf, so
they work with every engine and are off unless asked for: --bookmarks adds PDF
bookmarks from the Markdown headings when the engine made none (headings are
found again in the PDF's own text, in order; a contents page is not mistaken for
the chapters); --header/--footer "LEFT,MIDDLE,RIGHT" print a running header and
footer in Helvetica, with {page} {pages} {header} (the current top-level heading;
{heading} is the same) {date} {title} (a comma inside a field is written \,;
characters Helvetica cannot draw are reduced to their base letter or `?`);
--attach-links attaches the local files the document links to
(`linked/PATH`) with a paperclip in the margin beside the link; --pdf-title,
--pdf-subject, --pdf-author and --pdf-keywords set the PDF's properties without
touching the document; --paper SIZE is `-V papersize=SIZE` and also sets the
## built-in renderers' page. The built-in renderer's own options are flags too

--family helvetica|times, --no-autolinks, --no-html, --allow-unsafe-urls,
--allow-remote-images, --emoji-fallback name|drop. Two more commands answer to
the keys of the tools these came from: `mdpdf` (mdpdf's -o -h -f -t -s -a -k -p
and long names, with bookmarks and attached links on, several inputs combined into
one PDF) and `inkmd` (inkmd's -o, --page-size and the flags above, `-e inkmd`
unless an engine is named; it reads standard input when no file is given and writes
the PDF to standard output for `-o -`, or when standard output is not a terminal
and no -o is given). Their page-size default is pdfmd's own, not Letter. `batchmd`
is `pdfmd -b` on one folder, the current one when none is named.

Plain `pdfmd` accepts these long compatibility aliases. `--input FILE` names
an input. Repeat it or mix it with positional files and folders in command-line
order. `--workers N` means `--jobs N`, and `--as-html` means `--to html`.
When both target switches are present, the last one wins for the whole run.
`--stylesheet FILE`, `--style FILE` and `--css-file FILE` add to
the style sheets in command-line order and select an HTML PDF engine if no
engine was named. `--format SIZE` and `--page-size SIZE` mean `--paper SIZE`.
`--orientation portrait|landscape` sets that paper's orientation.
`--border LENGTH` supplies `geometry:margin` and `--border-top`,
`--border-left`, `--border-bottom` and `--border-right` supply the matching
geometry sides (CSS pixels are converted to points). `--document-title TEXT`
sets Pandoc title metadata like `-M title=TEXT`, overriding the source title.
Without the flag, put `title:` in the source or its metadata defaults. The title
reaches PDF properties, the HTML `<title>` and Word and OpenDocument properties.
The flag makes HTML a full page. For HTML output, `--body-class CLASS` makes
a full page and appends to the body element’s classes, including for
`--self-contained`. Repeat it or pass a space-separated list. Other outputs
leave the classes out with a note. `--pdf-title`, `--subject`, `--author` and
`--keywords` set the corresponding PDF properties. The `mdpdf` command's automatic bookmarks, linked attachments
and report mode belong to that command.

With `--css-scope all`, Word and Typst take colour, font size, family,
weight and style from `h1`–`h6` rules. A Word reference document keeps
its heading styles. Typst's template can override the CSS rules.

Batch mode (-b) and report/book mode (-r) only look in the given directory
by default; add --recursive to also include subdirectories.

Batch mode also handles several named paths without `-b`. It skips readable files whose current contents and file
identity match an output in a retained build record. It looks in the global build records and in document caches in
the working folder and folders represented in the batch. Replacing a file or removing its record releases the path
for use as an input. Keep build records enabled for rebuilds so each new output has a current fingerprint.
Records made before output verification lack the file fingerprint.
A bare `pdfmd`, `pdfmd '#section'`, `--which` and the folders of `-r` leave such an output out only when a file it was
made from is a candidate of the same run; so does the document that Colophon and `--serve` propose for a folder. A
document converted from elsewhere is built like any other; a bare `pdfmd` that picks one says so in the note
`input-written`. A file named without `-b` always builds.

When inputs share any planned output destination, including a secondary picture export, the batch builds one.
It prefers Markdown, other text markup, HTML,
then office or ebook formats, with name order breaking ties. The batch names the skipped inputs and uses a
numbered destination if writing over the ordinary name would replace another selected source file. Filename
reservations follow the case rules of the output directory.
With `--no-rewrite`, a kept PDF and its same-stem companion exports skip
stems whose PDF or companion filenames already exist.
Batch outputs for an EPUB go beside the original book by default, including when the formats use separate writers.

Auto-discovered metadata YAML, preambles, and Lua filters (see "Suppressing
pdfmd's own defaults" below for what each of these is) are looked for beside
the document itself -- the original convention -- and, if present, inside a
`metadata/` subdirectory beside it as well, so a report's own top-level
folder can hold nothing but its .md source and rendered output while
metadata.yaml, a shared .bib/.csl, preamble.tex, and Lua filters live out of
sight together in `metadata/`. Both locations are always searched; nothing
needs to opt in. Whichever directory a document's --metadata-file (explicit
or auto-discovered) ends up in also becomes the working directory Pandoc
itself runs in, so a preamble's own raw LaTeX `\input{...}` and a
metadata.yaml's own relative `bibliography:`/`csl:` paths can live in that
same `metadata/` folder and still resolve -- pdfmd adds `--resource-path`
pointing back at the document's own directory in that case, so the
document's own relative image paths keep resolving too.
When a build reads a local TeX file through `\input`, it first looks beside
that file for literal paths in commands such as `\includegraphics`,
`\input` and `\lstinputlisting`. It then looks beside the main document.
If both folders have a match, pdfmd uses the one beside the included file
and warns once, naming both paths.
The resolver skips raw TeX examples inside HTML comments.
A path read by a macro of your own (`\labplot{uvvis.csv}` defined as a wrapper around
`\pgfplotstableread`, called inside an `\input`-ed file) is out of the resolver's sight, and TeX
searches it in the main document's folder only. `tex-resources` names the extra folders:

```yaml
pdfmd-options:
  tex-resources: [parts, "my data"]    # tex-resources+: [more] appends to a lower list
```

pdfmd puts them on TeX's input search path (`TEXINPUTS`; Tectonic's `-Zsearch-path`) after the
document's own folder and after TeX's default path, so a file that resolves without the list
resolves to the same file with it. The list is read like `preamble`: the document, its metadata
files, the folder settings and the user's setup, the nearest list replaces, `tex-resources+:`
appends, and a relative entry starts beside the file that names it. An entry from the document or a
project layer must stay beside or below that file (no absolute path, no `..`, no link out; the rule
of `pdfmd-header-file-N`) unless `--allow-document-limits tool-paths`, `allow-document-tool-paths` or
a trusted folder allows it; the user's own setup may name any folder. A refused entry is the WARN
`tex-resources-path`; a folder that does not exist is the WARN `tex-resources-missing` (both leave
the entry out, both accept `--mute`). Default: empty, nothing changes. `--setup` has the row
"Extra folders on TeX's search path". The build's `--json` result lists the folders in force under
`defaults` (`tex-resources`), and `--verbose` prints a `TEX-RESOURCES` line. It reaches the LaTeX
engines (a Markdown document, a `.tex` file, the table measurement run); Typst and HTML builds have no
TeX search path to extend.
For duplicate citation keys from explicitly selected `-y` files, `--metadata-precedence`
applies to their selected order, including folder metadata named on the command line.

With `--no-citeproc`, native Typst omits the bibliography block and heading when there are no citations, unless
`nocite` or `full-bibliography: true` explicitly requests uncited entries. The native writer skips copies of both
the bibliography and its CSL style when it omits the list. Cited lists keep Typst's automatic title
("Bibliography" in English); `reference-section-title` names the citeproc list. Bibliography and CSL names are resolved
through that resource path and written literally. The PDF build's `--root=/` also reaches bibliography files from parent
layers and cached copies holding clash winners. Citeproc and LaTeX's natbib/biblatex paths keep their existing behaviour. A standalone `--to typst`
export keeps absolute resource names; compile it with `typst compile --root=/ file.typ file.pdf`. Direct `.typ` inputs
keep Typst's own project root. On Windows, absolute names in Typst source start with `/` at the root of the
drive or network share and use forward slashes. Run Typst on the same drive or share.

A `csl:` style for a native Typst bibliography needs Pandoc 3.1.10 or later: an older Pandoc (3.1.3 is the oldest
pdfmd supports) prints the bibliography lines but no `#set bibliography(style: ...)`, so Typst falls back to its own
style without a word. When the document cites, selects a style (`csl:`, `--csl`) and has no template of its own,
pdfmd writes the WARN `typst-csl-old-pandoc` (`--mute` accepts it) naming the Pandoc version. Upgrade Pandoc, or use
citeproc (the default: drop `--no-citeproc`), which formats the list itself, or the LaTeX route.

A standalone export keeps a relative picture name when it still selects the same
file from the export directory. If it would pick a different file or miss the
picture, pdfmd writes the selected absolute path and warns with
`typst-export-picture`. Files on another drive use the copies described below.
On every platform an embedded resource extracted for this build needs a lasting
copy beside the export. `typst-export-embedded` names the copy to keep.

Windows Typst PDF builds use the document drive for temporary sources, even if
`TEMP` is on another drive. This covers measured tables and their pictures.
If Pandoc runs on another drive, pdfmd names the document drive or share in the default root.
pdfmd copies resources on other drives or shares, including native bibliographies
and CSL files, into the temporary project. It removes these copies after the build.
For a standalone `--to typst` export the output drive determines the project.
Copies stay private until the writer succeeds. A failed Pandoc run leaves
existing copies alone and publishes no new ones.
Keep the content-named `pdfmd-` copies next to the export, as the source refers
to them. This applies to paths pdfmd writes. Paths inside handwritten Typst code
must already work under the chosen root.

The `typst-resource-copy` warning names a failed check or copy and how to correct it.
Under `refuse`, Windows builds check native bibliography paths after document
filters, including links and files on the same drive. Typst reads a checked
copy so a subsequent change to the original cannot redirect it. For same-drive
copies pdfmd warns with `typst-bibliography-snapshot`. Keep these copies beside
a standalone export.
The existing bibliography and template refusal settings still apply. Where an
asset budget is set, a cross-drive copy over that budget is refused. Global
asset budgets apply to every input format, including reStructuredText. Raise
`--max-asset-mb` or put the resource on the project drive.

**Local excerpt records** (`--excerpts`). Keep source passages, page pointers,
area selections and private notes in one `excerpts.json` per project. These commands
work without Pandoc or Colophon. Source PDFs are never written or read by a build.

```sh
pdfmd --excerpts add --key glass --page 41 --text "An invented passage."
pdfmd --excerpts add --key glass --page iv --label abstract
pdfmd --excerpts add --remark "Check this inference."
pdfmd --excerpts list
pdfmd --excerpts list --key glass --json
pdfmd --excerpts show 1
pdfmd --excerpts edit 1 --note "Compare the second table."
pdfmd --excerpts where 1
pdfmd --excerpts list --unused
pdfmd --excerpts detach --all draft.md
pdfmd --excerpts remove 1 --force
pdfmd --excerpts sources add glass sources/glass.pdf --pages '[[2,"41"]]'
pdfmd --excerpts sources match sources/
pdfmd --excerpts import sources/glass.pdf --key glass --dry-run
pdfmd --excerpts export -o review.md
pdfmd --excerpts check --json
pdfmd --excerpts reanchor glass
pdfmd --excerpts renumber
pdfmd --excerpts rekey glass glasswork
```

`--excerpts` takes the rest of the command line. Every action accepts `--json`,
`--in PATH` (document or folder; default the working folder) and `--verbose`.
Use `pdfmd --excerpts ACTION --help` for its options. Success exits 0, a problem
or file failure 1, invalid usage 2. JSON answers are arrays for `list`, `where`,
`sources`, `detach`, `import` and matching proposals, a record for `show`/`edit`, `{id, markers}` for
`add`, `{removed}` for `remove`, `{markdown}` for `export`, and `{error}` on failure.
Plain `list` prints a table with one row per record, showing id, key, page and
kind, plus locator, label, supplement and creation date when present. It
shortens long values with `…` to fit the terminal (80 columns in a pipe).
`--key` and `--unused` filter the table. Use `--json` for the complete records.
Plain `add` prints the id and canonical forms `[@x:ID]`, `[@KEY#ID]` (a remark has only the short
form). Plain `export` prints Markdown. The remaining actions print indented JSON.

Discovery uses `pdfmd-options: {excerpts: PATH}` first, relative to the file
that names it (document, metadata, folder config, global config in that order).
`excerpts: off` disables it. Otherwise the nearest `excerpts.json` beside the
document wins, then `metadata/excerpts.json`, then parent and `.pdfmd` layers,
using the existing `metadata-parents` depth (default 1) and folder inheritance
boundaries. Files never accumulate. `--verbose` names further files ignored.
The path key is a document/project setting, deliberately omitted from `--setup`;
`--excerpts` is omitted as a one-off command. A missing file is created by `add`
or `sources add`; `sources match` can propose matches before a file exists.

`add` and `edit` accept `--key`, `--page` (including an empty string for no page),
`--locator` (a complete locator, e.g. `ch. 3`), `--label`, `--kind text|area`,
`--note`, `--quoting` (secondary quotation) and repeated `--text`. A record with
no parts is a valid pointer. To place pieces, start each with `--pdf-page N`,
then repeat `--box x0,y0,x1,y1` for its lines or area and add `--text` if wanted.
Coordinates are points in PDF default user space, not crop-relative or rotated;
PDF pages are 1-based. Each further `--text` starts another part if the current
part already has text. Command-entered text is marked `typed`; line breaks become
spaces. `edit` keeps unspecified fields; supplying parts replaces the parts list.
`--remark TEXT` makes a source-free note. `--file si` selects a supplement named
in the source’s `more` mapping; a second file is named there by hand in this phase.

`where` scans project Markdown and QMD files recursively and checks their
discovered metadata files, preserving source line
numbers, excluding hidden folders, code, comments, math, raw blocks and other
record-file namespaces. It recognises `@x:ID`, `@x#ID`, `@KEY#ID` and `@KEY:ID`
in bracketed, narrative, author-suppressed and mixed citations. It splits at
the final separator followed by digits and tries the short prefix first.
An actual bibliography key wins over a marker of the same spelling. Each
location includes a `marker` field in canonical form.

`pdfmd-options: {excerpt-prefix: x}` sets the short prefix. Set it in the
document, metadata, folder settings or global config, or use the `--setup` row.
The default is `x`. Use one word of letters, digits, hyphens or underscores.
The cross-reference prefixes `fig`, `tbl`, `eq`, `sec` and `lst` are reserved.

A cited record can be removed with `--detach` to rewrite its Markdown citations, or with
`--force` to leave its markers. Edit citations in external metadata before using
`--detach`. `list --problems` shows records with warnings or errors. `export` groups records by source, with notes and citing places.
It deliberately contains passages: keep this local review sheet private.

**Excerpt citations.** In the pdfmd and Obsidian flavours, a build with an
`excerpts.json` resolves a marker to its source key and locator before
cross-references and bibliography processing. A bibliography key that matches
the whole marker wins. pdfmd warns when the same spelling also names an excerpt,
when a marker cannot be resolved, or when its resolved source is missing from
the bibliography. `--strict` counts these warnings. `--no-auto excerpts`,
`--no-markup`, a markup list without `excerpts`, or an explicitly named Pandoc
reader disables resolution.

A typed locator wins. Otherwise the record's locator or page is inserted before
any typed suffix. `pdfmd-options: {excerpt-page-terms: [p., pp.]}` sets the
singular and plural terms at any layer, or through `--setup`. Adjacent markers
in the same bracket for the same source and citation mode, with no extra text
or whole locator, produce one citation when their page numbers can be ordered
together.
Remark markers disappear. This also applies to `nocite` and other citation-bearing
metadata. Code, raw blocks, maths and comments keep their text.

`pdfmd --excerpts detach ID ... FILE.md ...` or
`pdfmd --excerpts detach --all FILE.md ...` writes plain citations atomically
and reports the changed files and marker counts. Assembled Markdown, shared
source attachments, embedded metadata and the native renderer also use plain
citations. A default source attachment omits the excerpt record.

An explicit PDF bundle keeps excerpt markers as written and stores the active
record, including passages and notes, as a separate `excerpts.json` attachment.
To keep excerpts in a plain PDF attachment, use `--keep-comments-in excerpts`,
`--keep-comments` or `pdfmd-options: {strip-comments: {excerpts: false}}`.
`--attach-source private` and `attach-source: private` are shortcuts that also
turn on attachment. An explicit strip setting for excerpts overrides the shortcut.
`--bundle --strip-comments` strips comments and detaches the markers to plain
citations. `--strip-comments-in excerpts` selects just excerpts in a bundle.
With excerpts stripped, the bundle skips record files under any filename and PDFs that hold them,
including files already embedded in assembled Markdown.
When excerpt records travel, the build notes this and pdfmd restores the record
where it can find it again. The PDF's rendered pages and other output formats
use the usual citation-only view.

`sources` lists file hints and hash states (`ok`, `changed`, `missing`, `unknown`).
`sources add KEY FILE` records the relative file hint, SHA-256 and size; `--pages`
is a JSON list of `[PDF-page, "printed"]` anchors, or `labels`. Anchors count up
in arabic, roman (retaining case) or a trailing number such as `S1`; pages before
the first anchor are covers with no printed number. `labels` requires the
optional pypdf dependency and rejects trivial 1, 2, 3 labels. A page map only fills
an omitted `--page` on a new record; it never overwrites a typed page or an edit.
Without a map the page is typed. `sources match [DIR]` reads local PDFs (pypdf)
and proposes keys by bibliography file fields, DOI, title, then filename likeness,
plus a map when the bibliography’s page range and page count agree (one extra
PDF page is a cover). `--apply` writes unique matches by file, DOI, title or exact
name; ambiguous or merely similar names need a choice with `sources add`.
Existing different source files are never silently replaced.

`import FILE.pdf --key KEY` adds saved highlights, underlines, strikeouts and
squiggles as text excerpts, and square and free-text annotations as areas. It
uses the registered source's page map and saves the PDF page and boxes. PDF
annotation contents become the note. The file and key must already be
registered together with `sources add` or as a supplement. The command uses
pypdf to read the annotations and Poppler's `pdftotext` to extract text in the
marked regions. On macOS it also reads Skim's archived notes attribute.

An annotation whose PDF page and boxes are already recorded for that source
is skipped. `--dry-run` prints the records that would be added with provisional
IDs. Use `--json` to get the array of previewed or newly created records.

If Skim's archive is missing or unreadable, import lists the page heading and
text of each note from Skim's plain-text attribute as “not imported: no position”.
This also applies to `--dry-run`. When there are plain-text notes to list,
`--json` returns an object with a `records` array and a separate
`not-imported` array. Each entry in `not-imported` has `heading`, `text`
and `status`. The command exits 0 when these notes are the only finding.

**Local excerpts API.** `--serve FOLDER` serves the folder's active record to
authenticated clients. `GET /api/excerpts` returns `record`, `locations` (citing
places with record IDs) and `problems`. `GET /api/excerpts/check` returns the
same `problems` array. Citing and check paths are relative to the served folder.
Live preview skips excerpt records and bibliography files outside that folder and warns when it does.
In every JSON response, the top-level `api` field is the API version.

`POST /api/excerpts` takes excerpt fields as JSON and returns the new ID and
markers. `PUT /api/excerpts?id=ID` updates the supplied fields and returns the
record. Parts use the same structure as the record file. For a remark, send
`{"kind":"remark","note":"..."}`. `DELETE /api/excerpts?id=ID` returns the
removed ID. A cited record requires `{"detach":true}` to rewrite its Markdown
citations or `{"force":true}` to keep the markers. Edit citations in external
metadata before detaching. `POST /api/excerpts/sources` takes
`key`, a project-relative `file` and optional `pages` (anchors or `labels`).
Source registration returns the source entry. The API refuses paths outside
the project, including symlinks that point outside it.

`GET /api/source?key=KEY` serves the primary file registered for that key when
it starts with `%PDF-`. HTTP supports a single byte range in the `Range`
header, including open-ended and suffix ranges. `--api METHOD PATH [JSON]`
uses the same handlers from the working folder. It prints JSON answers and
errors. A request target that cannot be parsed returns `request-target` (HTTP 400).
The HTTP server checks the parsed scheme and authority of a supplied Origin.
An unparseable Origin, a scheme other than HTTP or an authority outside the
server’s local list returns `origin` (HTTP 403). A successful `--api GET '/api/source?key=KEY'` writes the full PDF to
standard output.

`pdfmd FILE.md --check` checks excerpt references and prose. It reports
`excerpt-unknown`, `excerpt-key-mismatch` and `excerpt-file` as errors, and
`excerpt-bib`, `excerpt-locator-differs`, `excerpt-quote`, `excerpt-overlap`
and `excerpt-remark-narrative` as warnings. Quotations may contain ellipses
and bracketed insertions. A quotation found only in an uncited record, or
one that cannot be verified against OCR text, gets a note. Messages can name
the marker or record but never repeat a passage or note.

Set `excerpt-quote-min-words` (default 3) and `excerpt-overlap-words`
(default 6) in `pdfmd-options` or `--setup`. Overlap is for unquoted words.
Set its threshold to 0 to switch it off. Both checks normalise Unicode,
quotes and dashes. They ignore case, whitespace, and soft and line-end hyphens.

`--excerpts check` checks the project and also reports `excerpt-unused`,
`excerpt-source-missing`, `excerpt-source-changed` and `excerpt-box`.
The command exits 1 for warnings or errors. With `--json` it returns the
finding's code, severity, file, line and message.
`--excerpts reanchor KEY` uses pypdf and Poppler's `pdftotext` to find text
and boxes in a changed PDF, trying the old page first. It moves areas when
all anchored text parts for that file move by the same number of pages.
If any part needs review, it reports the proposed moves and leaves that
file's anchors and hash as they were. Printed locators and page maps stay
as written.
`--excerpts renumber` assigns fresh IDs to colliding records and updates long
markers that identify a unique source. Ambiguous references need clarification
before anything is written. `--excerpts rekey OLD NEW` follows a bibliography
key rename in the record and in long markers. Short markers keep their IDs.
Repairs stop if a marker to change is in shared or outside metadata.

The record format is version 1: top-level `pdfmd-excerpts: 1`, `next-id`, `sources`
and `excerpts`. Records have `id`, `key`, `page`, `kind`, `parts` and optional
`locator`, `label`, `file`, `quoting`, `note`, `created` (UTC). Remarks need no key,
page or parts. Parts carry optional `pdf-page`, `boxes`, `text`, `text-from`
(`pdf`, `ocr`, `typed`); empty parts are valid. Source entries hold `file`,
`sha256`, `size`, `pages` and optional `more` supplements. Unknown fields survive
rewriting. A higher format version warns and can be read but never written.
Canonical writes use UTF-8, LF, literal non-ASCII, a final newline, sources sorted
by key and records by id, one source/record per line, fixed field order and boxes
rounded to 0.1 point. A stable sibling `.lock` file serialises atomic writes;
records are reread inside the lock. `next-id` only rises, even after deletion.

`pdfmd-options: {excerpt-repeat: page}` uses a literal locator for a repeated
excerpt source in the same paragraph or plain block when `pagecite: page`, or
`pagecite: auto` with a page-style result, is active. For example, a second
citation can print as `(42, Table 4)`. Narrative citations and groups with
multiple remaining citations keep their ordinary form. The default is `full`.
Set it in document, metadata, folder or user settings, or through `--setup`.
Detach writes literal locators where the Markdown scanner can identify the
scope and local citation style. It keeps plain citations where it cannot.

**Page markers after citations** (`markup: pagecite`). Off by default. With
`pdfmd-options: {pagecite: auto}`, `Claim [@alpha, p. 2]. Next [p. 5].` uses the last
source in that paragraph for the second claim. `--pagecite MODE` wins over the
document, its metadata files, folder settings and global `--setup` settings.
`pagecite: off | auto | style | page | drop` means leave the marker, choose by CSL,
a real citation with its locator, just the typed page words in the CSL citation
brackets (round brackets if unavailable), or remove the marker and its preceding
space. `bare` and `full` are aliases for `page` and `style`.
Page markers and merged citation metadata support Windows cache folders with
spaces and non-ASCII names.

In `auto`, author-date and author styles use `page`; note styles use `style`
(so the CSL can print ibid.). Numeric and label styles keep a real citation with
its locator at each claim; if their citation never uses a locator, the marker is
dropped with one NOTE. There is no merged citation at the end of a run. Without a
named CSL, Pandoc’s default author-date style uses `page`; an unreadable CSL or
natbib/biblatex uses `style`.

`pdfmd-options: {pagecite-terms: [p., pp., S.]}` replaces the default `[p., pp.]`;
`--setup` has a row for each setting. An unlinked `[TERM ...]` containing a digit
or roman numeral is a marker. `\[p. 5]`, code and links stay literal; `--` in a
page range becomes an en dash. Each paragraph or plain block (list item, table
cell) has its own source, and a footnote has its own scope. Cross-references and
comments between a citation and a marker do not change the source. A multi-source
citation uses its last source with a WARN; no earlier citation gives a WARN and
leaves the marker. The native tier leaves markers as written and includes
`pagecite` in its markup warning.

The `pagecite` markup kind is available in the pdfmd and obsidian flavours;
a named Pandoc reader needs `markup: [pagecite]` too. `--no-auto pagecite`,
`--no-markup` or a markup list without `pagecite` switches it off. The built-in
filter runs before citeproc and project filters, including a project’s own
`pagecite.lua`; with the built-in off, the project filter keeps its behaviour.

## Reader selection for a Markdown source

A document with no `---` YAML front matter at all -- ordinary
GitHub-Flavored Markdown, not written with Pandoc's own stricter rules
in mind -- is read as `gfm` instead of Pandoc's default `markdown`.
This matters beyond blank-line tolerance around headings/lists: Pandoc's
default reader also forces every pipe-table column to an equal width
fraction, which can bloat a table-heavy document across many extra
pages; `gfm` sizes columns to their content instead. `+definition_lists`
is restored automatically when a document uses that syntax (`Term\n:
definition`), which `gfm` alone can't parse, and `+raw_attribute` when it
has raw content (`` `x`{=html} `` or a fenced `{=latex}` block); a document using
`@citation` syntax instead falls back to the plain `markdown` reader
entirely, since Pandoc has no way to add citation parsing onto `gfm`.
So does one with line blocks (two or more lines that begin with `| ` and
have no other bar), raw LaTeX or inline notes outside code.
Front matter opens with `---` and closes with `---` or `...`. Blank lines may
stand before it; a blank line straight after the first `---` makes that line a
horizontal rule and the text below it prose. What is not `key: value` lines (a
sentence, a number or a list between two rules) is text too, as in Pandoc.
A block whose YAML does not parse stops a build with Pandoc's error when it opens the document. At the top
of a part, a later chapter or an embedded note it is left out, with the warning `front-matter-left-out`,
which names the file, the line and the mistake and makes `--strict` fail.

A document that already has front matter is assumed to already target
Pandoc and is left on the default reader -- as is anything given
explicitly via --from. Report mode decides this once, from the first
file, same as its documentclass/pdf-engine front matter; batch and
single-file modes decide it per file.
The verbose reader diagnostic includes the resolved flavour extension overrides and single-newline setting.

Set `pdfmd-options: {dialect-detect: deep}` or choose **Markdown dialect detection** in `--setup` to read
lists, ATX headings, blockquotes and pipe tables immediately after prose in a Markdown document with front matter.
This applies within blockquotes too. A line with only quote markers already separates blocks. Quote
markers inside fenced code stay literal.
`--verbose` names the lines that caused the reader to change. `basic` (the default) keeps the usual reader selection.
A leading Hugo-style `+++` block with TOML assignments stays in the text in basic mode and produces one warning.
Deep mode reads it as document metadata on Python 3.11 or later. On older Python versions it drops the block with a note.
An explicit reader still controls reader selection.

With file history enabled (`--stamp --stamp-store file`, or `both`), each successful full build records its effective
Pandoc reader as the optional `reader=` field in NAME.hst. If it differs from the latest compiled entry's reader,
one WARN names both readers and the reason when known. In a patch report, numbered references can select Pandoc's
Markdown even when the chapters have no YAML front matter.
The rendered output is unchanged. First builds and old entries without a reader are silent; failed builds, including
`--strict` failures, and partial builds do not update the reader baseline. With history off there is no warning.
An explicit `--from`, `pdfmd-options: {reader: ...}` or fixed flavour, or `--no-auto reader`, also suppresses it.

A document with no front matter whose very first line is a bare `#
Title` also gets that heading promoted into real Pandoc title metadata
(rendered as an actual title page/`<title>`, instead of an extra,
numbered top-level section), with the rest of its headings shifted up a
level to match. This happens only when it is the document's one top-level
heading: with several (`# ` or underlined with `===`, outside code and
comments, those of embedded notes included) they all stay headings and the
document has no title until it is given one (`title:` in front matter). A
`# ` inside a quote or a list item does not count.

In the Obsidian flavour, `[[#Heading]]` links to a heading in the note. `[[Note]]`, `[[Note#Heading]]` and
`[[Note|text]]` link to a part of the same build or the same-format output beside the note's Markdown source.
A missing note leaves the display text and produces one `wikilink-note-missing` warning,
which fails a `--strict` build unless muted. So does a name that several notes share
(`wikilink-note-ambiguous`, which lists them; write the path to choose one) and a heading or
block that the note does not have (`wikilink-heading-missing`), and a link to a heading or block of a note
that cannot be read (`wikilink-note-unread`, once per note, with the reason: it is outside the vault or the
document's folder, or it is not UTF-8 text). A link to such a note without a heading works.
Both warnings also count a link inside a hidden div, although the link is not printed.
A name that is no note but a file, such as `[[paper.pdf]]` or `[[paper.pdf#page=3|page 3]]`, links to that file.
An external heading scan uses `wikilink-embed-depth`, which defaults to 0 (read the linked note alone).
Use `--wikilink-embed-depth 1` to include its direct note embeds, or 2 to include their embeds as well.
The scan uses the linking document's `embed-max-bytes` limit for each embedded note and keeps note reads inside
the same project boundary. The linked note's effective `embed-depth` also caps the scan.
For `embed-max-total-bytes`, the smaller effective cap of the linking and linked notes wins.
If that cap prevents the scan from finding a heading, the link opens the note without a fragment.
When note expansion runs out of budget before checking an embedded heading or block,
`note-embed-selector-unverified` identifies the unchecked selector and keeps the link fallback.
Heading names can be written without their comments. The fragment follows the anchor
produced with the linked note's effective comment display setting.
If that target cap stops the scan before it finds a heading, the link opens the note without a
fragment and pdfmd emits one `wikilink-target-embed-depth` note per target.
When a heading is unresolved at depth 0 and the linked note contains an unexpanded note embed, pdfmd
emits the `wikilink-embed-depth` note once per build with the command-line option. It does not fail a
`--strict` build.
For a linked heading or block scan, a note's `yaml` or `preset` can name metadata inside the vault
or document folder. For outside paths, pdfmd uses the existing user configuration and folder
trust rules. It skips an unapproved file and emits `wikilink-metadata-outside` with the shared
folder that the user can review and trust. Discovery with `yaml: all` retains outside
files and reports unapproved paths with `wikilink-metadata-discovery-outside`.
The pdfmd flavour continues to render wikilinks as display text.

End a paragraph with `^block-id` to give it an anchor. Link to it with `[[#^block-id]]` or `[[Note#^block-id]]`.
Inline `#tag` and `#parent/child` stay visible, with a `tag` span in writers that support spans. Heading lines, code
and URL fragments keep their usual meaning. YAML properties such as `tags`, `aliases` and `cssclasses` remain document
metadata alongside `title` and `pdfmd-options`. See [Obsidian note embeds](#obsidian-note-embeds) for `![[Note]]`.
When the reader lacks bracketed spans, including with `markdown_strict` or `-bracketed_spans`, tags and block IDs keep their source spelling and links that depend
on generated anchors display their link text. Callout and extra task styling also requires span support.

In the Obsidian flavour, `> [!note]-` starts closed in HTML and `> [!note]+` starts open. Printed and other
outputs show the full callout. Custom types use the note style with the supplied title or the type name.
Task markers such as `- [/]`, `- [-]`, `- [>]`, `- [<]`, `- [?]` and `- [!]` draw the status in a box
in HTML, LaTeX and Typst. Other writers keep the character beside a plain checkbox. Use `--no-markup`
to keep the original callout and task syntax.

The Obsidian and pdfmd flavours hide `%%comments%%` in single documents, report and book chapters, and split-document
parts. `--show-comments` displays them as HTML comments or as the writer's comment boxes. Heading listings, section
selection and citation detection ignore their contents. This includes section embeds and external links that search
embedded headings. Quote continuation markers stay outside the displayed body of a multiline comment.
In an Obsidian build that requests both switches, `--strip-comments` removes the comments before display.
Percent delimiters in indented and fenced code stay literal,
including inside a quote. An escaped HTML comment opener leaves subsequent percent comments active.
For comments and excerpt scans, a bullet or an ordered list starting at 1 can interrupt a paragraph.
An ordered marker such as `20.` immediately after paragraph text stays in the prose.

Before Pandoc reads a text source, pdfmd repairs characters U+0000–U+001F in its working text. It keeps tabs and
line endings, turns vertical tabs and form feeds into newlines, removes ANSI colour sequences whole, and drops the
other controls. One warning per affected source lists its original line numbers, code points and repairs.
`--strict` reports the build as failed. The repair leaves the source file untouched.
TeX repairs also count under `--strict`, including in parallel batches and reports. A
startup TeX cache repair counts for builds made with a LaTeX-family engine.

### Flavour preset overrides

Set `pdfmd-options.flavour-overrides` in a document, metadata file, folder settings or config, or set **Flavour preset overrides**
in `--setup`. The selected `flavour` supplies the defaults. Each field uses its highest-priority value across the usual option layers.

| Field | Override |
|---|---|
| `reader` | `auto` for pdfmd's adaptive reader, `default` for Pandoc's file default with its usual newline handling, or a reader specification such as `gfm+smart`. `--from` and an explicit reader specification in `flavour` or `reader` take precedence. |
| `comments` | Recognise Obsidian `%%comments%%` with `true`, or leave them in the source text with `false`. |
| `embeds` | Recognise Obsidian picture embeds with `true` or leave them as text with `false`. |
| `wikilinks` | Recognise `[[Note]]` with `true` or leave it as text with `false`. The Obsidian preset resolves links. The other presets display the link text when enabled. |
| `gfm-extensions`, `markdown-extensions` | Replace the additions for the respective adaptive reader. For example, `[smart, -implicit_figures]` enables `smart` and disables `implicit_figures`. `[]` clears the preset additions. Pandoc's reader defaults and pdfmd's syntax detection still apply. |

The other preset fields already have individual settings. `markup` and `pagebreak` replace the preset lists, including with `[]` or `false`.
`single-newline`, `unclosed-comment` and `numbered-references` override their corresponding defaults. The `--setup` override row
accepts a YAML mapping such as `{comments: false, gfm-extensions: [smart]}`.

Project layers need permission to select a Lua reader through `flavour`, `reader`
or `flavour-overrides.reader`, even for a bare filename beside the document.
Use `allow-document-tool-paths` in the user config, `--allow-document-limits tool-paths`
for one run or `--trust DIR` for a project. A permitted reader uses the same trust
check as discovered Lua filters. A new or edited reader is noted on first use. In `--strict`, pdfmd skips it unless the script is known
or trusted with `--trust DIR` or `--trust-lua FILE`.

#### User-defined flavour presets

Define preset names at the top level of your user config (see `--show-config`):

```yaml
flavour-presets:
  house:
    base: pdfmd
    overrides:
      comments: false
      gfm-extensions: [smart]
```

Choose `--flavour house`, use `flavour: house` in front matter, or set
`options.flavour: house` in the folder or user config. A name is case-insensitive and
inherits one built-in preset, including the base's syntax. The optional `overrides`
mapping accepts the fields above. Ordinary `flavour-overrides` settings take precedence
field by field. `--from` still wins for the reader. The built-in names and `auto` are
reserved, and a preset cannot use another custom preset as its base. Documents and folder
settings can select presets. Definitions belong in the user config.
Relative Lua reader paths in a preset start at the folder containing the user
config file. A Lua reader path given directly to `--flavour` must be absolute
after trimming surrounding whitespace.
`--from` also accepts a relative path. A bare Lua filename selected from global
metadata uses the build working folder. If a different file exists beside the
global metadata, `global-lua-reader-relative` names both paths and shows how to
select the settings-side file with an absolute `--from` argument.

#### MkDocs admonitions

Choose `--flavour mkdocs` or `flavour: mkdocs` for GFM with fenced divs and MkDocs
admonitions. Indent the body four columns, including each nested admonition's body.

```markdown
!!! note "Custom title"
    Body text.

    ???+ tip
        This nested callout starts open in HTML.
```

Omit the quoted title for the kind's default title. Use `""` to suppress the title.
`???` starts closed in HTML, and `???+` starts open. Other writers draw regular
callouts, and the built-in tier uses plain block quotes. Invalid markers, a marker
without an indented body and literal examples stay as written. Escape the first
punctuation mark to keep a literal opener, for example `\!!! note`.
`markup: false` leaves the MkDocs spelling in the source Pandoc reads.

#### reStructuredText constructs in Markdown

`--rst-constructs`, `pdfmd-options: {rst-constructs: true}` or the
**Read reStructuredText constructs in Markdown** setup row enables this subset
for Pandoc-backed Markdown builds. All flavours default to off.
`--no-rst-constructs` overrides a saved setting. An extension explicitly disabled
with `--from`, such as `markdown-tex_math_dollars`, leaves the rst forms that
need it literal. The native tier leaves these constructs literal. Pandoc's rst reader handles `.rst` files.

```markdown
.. note:: Optional title

  The indented body can contain several paragraphs.

Use :kbd:`Enter` when :math:`x^2` is ready.
```

A directive starts a paragraph at column zero relative to its list or block quote.
Names are case-insensitive. The first nonblank body line sets the indentation and
a nonblank line with less indentation ends the body. Admonitions support
`note`, `warning`, `tip`, `important`, `caution`, `danger`, `hint`,
`attention`, `error` and `seealso`, using the same callouts as Obsidian.
`math` makes a display formula. `code-block` and `code` take a language and an
indented body and issue a note for ignored options such as `:linenos:`.
`image` takes a path and accepts `:alt:`, with adjacent, deeper-indented continuation
lines joined with spaces. A blank line or a return to the option's indentation
ends the alt value. The indented option lines are
consumed and the following prose is kept. Local rst images use the
writer's search order. Later `--resource-path` flags and `--defaults` resource
lists take precedence over earlier ones and the automatic document and metadata
folders. Nested defaults expand `${USERDATA}` before the containing file
applies its own `data-dir` setting. The first existing image determines
containment. For a missing image, any contained
candidate allows the normal missing-image check. Targets outside the resource
folders stay literal, as do remote targets during figure checks. The refusal
names `--resource-path=DIR` and suggests a local copy for a remote image.
An existing relative image or any absolute target resolving outside the
resource roots produces a
`rst-image-outside-resources` note.
The suffix advisory checks any extensionless sibling against the same roots.
The image pre-check reads local defaults within the document folder, the writer's
working folder or a Pandoc data folder selected through the usual user data
location or a `--data-dir` argument. The agent profile uses its invocation
folder. A file outside those roots produces a `rst-defaults-outside` note.
The `rst-defaults-max-files` and `rst-defaults-max-bytes` settings bound the
pre-check to 64 files and 8,388,608 bytes (8 MiB) per file by default. If a skipped file could take precedence over the first verified
image, the directive stays literal. Absolute targets can still use the
verified resource roots, with containment checked before testing whether the
target is a file. A later `--resource-path=DIR` can supply
the image directly. Pandoc still loads its own defaults for the build.

A bare `.. comment` drops its
indented body. A body-required directive without one stays literal and issues a note.

Inline roles support `math`, `code`, `kbd`, `sub` and `sup`.
`ref`, `doc` and `class` stay literal and issue one note listing the unresolved
roles. Escape the opener with a backslash to show a supported directive or role
as written. Code, maths, raw blocks, HTML comments and Pandoc metadata blocks
are protected.

Roles are read inside pipe-table cells too: a `:math:` role in a cell is real
maths, as in prose, and no setting keeps a role literal in cells only. Escape the
opener with a backslash for one literal role. A bar inside a role is written `\|`,
as in any pipe-table cell.

#### Obsidian note embeds

In the Obsidian flavour, `![[Note]]` inserts another Markdown note without its
front matter. `![[Note#Heading]]` inserts the text below that heading up to the next
heading of the same or higher level. `![[Note#^block]]` inserts the identified block.
The search checks the path beside the current note and the document, then the vault
root when applicable. For a recursive search it prefers the nearest matching note
and refuses a tie. `embed-search: folder` limits the recursive search to the document
folder, and `none` disables broad name lookup. A candidate must resolve inside the
document's folder tree or its vault and be a regular file. Picture lookups
and linked-heading reads from an embedded note stay within the same boundary.
The boundary covers pdfmd's own lookups: `![[picture]]` embeds and wikilinks. A
picture written as an ordinary Markdown link (`![alt](path)`) inside an embedded
note is not rewritten or checked: the path stays as written and Pandoc reads it
for the host document, relative to the host's folder and its resource path (not
the note's folder), and a path that leaves the vault is read if Pandoc can read
it. Write such a picture as `![[picture]]`, or give a path that is right for the host.
YAML metadata blocks and leading TOML front matter are removed from inserted
notes. An unclosed HTML comment in a note ends at that note's boundary.

Set `embed-depth` (default 3, or 0 to decline note embeds) and `embed-max-bytes`
(default 1048576, 1 MiB per note) under `pdfmd-options`, or use their `--setup` rows.
Document settings can lower these limits. Raising them requires the corresponding
permission under Document limits.
A cycle, missing or ambiguous target, missing section or block, or exceeded depth or per-note limit
leaves the marker visible and reports `note-embed-unresolved` with the reason.
In a document in parts, only an embed in a part that is built is reported.
`embed-max-total-bytes` caps the selected UTF-8 note text admitted by one expansion,
including repeated and nested occurrences. The default is 67,108,864 bytes (64 MiB).
Source is charged after front matter and section or block selection, before recursive insertion.
At the first refusal, further valid embeds become ordinary note links. A single
`note-embed-total-limit` note identifies the active ceiling and how to raise it.
Zero declines all note expansion in favour of links. To change the cap for one run,
use `--read-cap embed-max-total-bytes=COUNT`.
Picture extensions still select the picture-embed syntax. A backslash before `!`
escapes an embed. Code, maths, front matter and comments keep literal examples.

## CSV/TSV table inclusion

The spreadsheet reader for `.csv` blocks uses the configured
`soffice-timeout` when it falls back to LibreOffice. A zero timeout or
`PDFMD_NO_SOFFICE=1` disables that fallback and suppresses LibreOffice version probes.
For Pandoc builds and extraction checks, direct CSV and spreadsheet paths must resolve inside the
document folder or a trusted folder containing the document. This also applies to
files found on the resource path and through symbolic links. Extraction checks
search the same resource directories as a build for CSVs and look beside the
source part for workbook files. Verification honours the report and part's
LibreOffice time limits, including zero. Use
`--allow-document-limits tool-paths` to allow an outside file for one run, or
`--trust-file FILE DOCUMENT` to allow this file for this document at every build.
An assembled document can also use its own embedded CSV. The live view checks
against the served project and the asset locations supplied by pdfmd. A refused
direct CSV emits `csv-path-refused` and the table is omitted. pdfmd checks the
cached map of converted sheets and regenerates invalid maps.
`--expand-tables` uses the tightest LibreOffice limit from the source, its report and their configuration.

A fenced Div with class `csv` --

```
::: {.csv file="data.csv"}
:::
```

-- is replaced with an actual table read from that file, instead of a
hand-transcribed pipe table (`contains_csv_table()`,
pdfmd_lua/csv_table.lua; v3.24.18: cells are Pandoc Markdown (`reader="gfm"` for
plain GFM), a `: Caption {#tbl:id}` or `Table: Caption` paragraph right after
the block, or `caption="..."` among its attributes, is the table's caption,
and a relative `file=` is found beside the document, not only in Pandoc's
working folder). Delimiter is auto-detected (v3.27.5: the one of , ; tab |
that splits the first 20 records evenly, parsed as CSV, the extension's own -- tab for .tsv,
else comma -- on a tie; a WARN when it is not the extension's), or set
with a `delimiter="..."` attribute or `csv: {delimiter: ...}`. `.tsv` is a second name
of `.csv` (3.35.222): the same block, whose data written inside is expected to have tabs.
Typed tabs work under both names. With `cut="ends"` (the default),
the table keeps the first entries and the last ⌊√cap⌋, with an ellipsis between them.
A cap below three keeps only the first entries. `cut="head"` or `csv: {cut: head}` keeps only the
first entries for any cap. For example, a cap of seven keeps five from the start and two from the end.

the first row is treated as a header
unless `header="false"`. Capped at 10 rows and 7 columns by default (for every
table: --csv-rows/--csv-cols, `pdfmd-options: {csv: {rows, cols, header, reader}}`
or --setup, v3.27.2) --
`rows`/`cols` attributes override either (a number, or `all` for no
cap) -- so an accidentally-huge CSV doesn't produce a many-page table
nobody intended; a truncated table gets both a one-line `WARN` (naming
how many of how many rows/columns were kept) and a note printed
directly under the table itself, in the rendered output, not just on
the compiling terminal. The note accepts `short` (default), `full` (adds advice), or `off`
through `note=`, `--csv-note` or `csv: {note: ...}`. `--setup` covers the display caps, delimiter,
cut and note. Set `header` and `reader` in metadata or on a div. A `.csv` div with neither `file=` nor data, or one
naming a file that can't be opened, gets a `WARN` and is left empty
rather than failing the whole compile. Inline data may sit in the bare
`::: csv` (no braces; `file=` and `align=` need them); `pdfmd-options: {csv: off}` (the short
form of `csv: {enabled: false}`), --no-csv or --setup leaves every `.csv` div as written, a
plain div with its text, and no WARN (--csv, PDFMD_CSV for -j workers; a mapping such as
`csv: {rows: 30}` keeps the tables on).

v3.25.1: the data may be written inside the div, in a fenced code block
(read verbatim: nothing in it is Markdown) or as plain lines; `file=` wins
when both are there. The delimiter is a character or its name (`comma`,
`semicolon`, `tab`, `pipe`, `space`, `colon`), else the extension's, else
guessed from the first records. Alignment: `align="lcr"` or
`align="left,centre,right"`, or a second row of `---`, `:--`, `:-:`, `--:` (a
separator row, as in a pipe table; the attribute wins; `separator="none"`
keeps such a row as data). `widths="5,1,1"` gives relative column widths,
and `widths="30%,60%"` gives shares of the text width. Any other value, such as
`3cm` or `keep`, is ignored with the warning `csv-widths-unread`: a mode goes at the
end of the caption, `caption="Results {widths=keep}"`. A wrong count emits
one warning per table. Surplus entries are ignored and omitted widths act
as `*`. A free column gets a weight from its longest field, including its
header. With percentages, free columns divide the space left. If the
percentages use all the space, the numbers and free weights are treated as
relative widths. Every field fits into the table's column layout, with
empty cells where a record is short. The existing row and column display
caps still apply. A separator row's unequal dashes are also widths, counted
as Pandoc counts them. Quoted fields may hold line breaks. The native tier
reads the same forms except `widths=`. Works for any output format
(not LaTeX-specific, unlike the table-width filter above) -- Markdown/
Pandoc input, single-file/batch/report modes, and the soffice PDF-
engine fallback all support it; a real .tex or office-document INPUT
does not (there is no Pandoc AST -- and so no Div -- on either of
those paths). `--no-auto csvtable` turns it off.

A fenced Div, not a new raw-text sigil/key scanned over the Markdown
source before Pandoc ever sees it, deliberately: Pandoc has already
told code blocks/spans apart from real content by the time a Lua
filter's own Div() callback fires, so `::: {.csv ...} :::` typed
inside a fenced code block as a literal example is never mistaken for
the real thing -- a raw-text approach keyed on some other character
would not have that guarantee.

A `.csv` div can also read a sheet from `.xlsx`, `.xlsm`, `.xls` or `.ods`. Reader availability
depends on the installed spreadsheet libraries and the LibreOffice fallback. Omit `sheet` to use
the first sheet, give a name with `sheet="Run 2"`, or count from 1 with `sheet=2`. LibreOffice's
fallback accepts sheet numbers. The converter reads cell values.

<!-- table example: csv -->
````markdown
::: {.csv delimiter="semicolon" widths="30%,*" align="lr" caption="Results"}
```
Sample;Reading
A;3.8
B;
```
:::
````

Use the same div with `file=` to read these fields from disk. The spreadsheet example expects
a workbook named `results.xlsx` with a sheet called `Run 2`.

<!-- table example: spreadsheet -->
```markdown
::: {.csv file="results.xlsx" sheet="Run 2" caption="Second run"}
:::
```

## Code blocks and inline code (v3.25.3; pdfmd_lua/code.lua, LaTeX engines)

Long code lines wrap at the margin (fvextra's breaklines, breaking anywhere when there is no space; a block with
no language, which Pandoc makes `verbatim`, becomes a fancyvrb `Verbatim` so it wraps too) instead of running
past it; a TeX without fvextra still builds, without the wrapping. `--no-code-wrap`, `pdfmd-options: {code-wrap:
false}` or `--no-auto codewrap` turn it off, `{wrap=false}` does for one block. Lines can be numbered: Pandoc's
own `{.numberLines startFrom=10}` for a block, `--line-numbers [STEP]` / `pdfmd-options: {line-numbers: true,
line-number-step: 5}` / --setup for all of them (`{.noNumberLines}` exempts one), `step=5` and `numbersep=8pt` for
one block. Typst, WeasyPrint and HTML wrap code by themselves. (The header that loads fvextra,
pdfmd_lua/code_wrap.tex, goes in with --include-in-header, and only for a document that has code: a header
set from the Lua filter is lost whenever pdfmd passes its own, since Pandoc lets --include-in-header win
over `header-includes`.) Inline code in backticks gets emergency break points after `/`, `.`, `_`, `-`, `\\`, `:`,
`=`, `&`, `?` and `#`, with no printed hyphen. Their penalty of 9999 makes TeX use them only to avoid an overflow;
code that fits keeps its layout. Headings keep unsplit code so PDF bookmarks keep their original text. This
penalty is fixed by the layout-stability requirement, rather than a tuning setting. The document switches above turn inline wrapping off too; other writers are unchanged.

## Tables to CSV and back (v3.25.2; the package pdfmd_tables)

`pdfmd --extract-tables doc.md` rewrites the document so that each table -- pipe, simple, multiline or grid;
not the ones inside code -- is a `.csv` block reading `tables/<name>.csv` (`--tables-dir`; `--tables-inline`
writes the data inside the block instead), with the caption as `caption="..."` (a caption with quotes stays a
`: caption` line under the block), the alignments as `align="lcr"`, the widths the document chose as `widths=`
(only a pipe table with a line over Pandoc's 72 columns has any; a grid table's are percentages of the line),
`rows=all`/`cols=all` when the table is over the 10 x 7 cap and `separator=none` when its first data row is
all dashes. The files are named from the captions, else `table1`, `table2`... by position (`--table-names a,b,c`
names them all; the count must match, or it is an error); a file that exists with other content is never
overwritten. Use `--table-numbers 2,4-5` to select tables by position, counting from 1.
`--extract-inline-csv` also moves inline CSV data out to files. A `<!-- pdfmd: ignore -->` immediately
above a table or div, or under its caption, excludes it from conversion. Before anything is written Pandoc reads the old and the new document (the CSV filter applied) and
the two must give the same tables; the old document is copied to the backup folder first (see below). Tables
Pandoc cannot write as CSV (several lines of block content in a cell, spans, no header row) are left with the
reason. `pdfmd --expand-tables doc.md` is the reverse: every `.csv` block, all its rows, becomes a pipe table
with `caption=` under it as a `: caption` line; the CSV files stay where they are. `--dry-run` shows the diff
and writes nothing. A document in parts has every part done.

## A long document in parts (parts mode)

A document too long to edit comfortably as one file can be a scaffold
(`report.md`: front matter only) plus a `parts/` or `sections/` folder
of ordinary Markdown files, each starting with its own heading:

```
report.md
parts/10-introduction.md  20-methods.md  30-discussion.md
```

Turn it on once, in a shared metadata.yaml (or the scaffold's front
matter), so the content files carry no typesetting at all:

```
pdfmd-options:
  parts: auto
```

`auto` makes a document a scaffold only if one of those folders exists
beside it, so every other document is untouched; `parts: <folder>` names
another folder, `parts: false` opts one document out, and --no-auto
parts does it for one run. `pdfmd report` then joins the scaffold and the
parts in filename order (digit runs compare as numbers; a subfolder is a
part made of several files; names starting with `.` or `_` and backup
folders are skipped; a document there that is not `.md`, such as a `.docx` or
`.tex` that no part uses, is left out with a warning) into ONE Pandoc run, exactly as if they were one
file: labels, citations and numbering work across parts, and the output
is byte-for-byte the LaTeX the single file would have produced. Paths
stay relative to the scaffold's folder, whichever part they are written
in. Enabled picture embeds and wikilinks are also read in parts.
When the scaffold uses adaptive GFM reader selection, syntax in the parts can enable its extensions or select Pandoc Markdown.
A leading YAML block or `% title` block in a part is removed before
Pandoc sees it (Pandoc would otherwise let a later file's `title:`
replace the document's).

Build part of it with --section NAME (a part's file name, with or
without its numeric prefix, a folder, or its number, or a range of numbers `45-60`; several joined with
`+` or `,`, or repeated), the `pdfmd report#NAME` shorthand
(`report#discussion+appendix`), or by naming a part file:
`pdfmd parts/20-methods.md`. With --whole a part file stands for its document
instead: `pdfmd --whole parts/20-methods.md` is `pdfmd report`, so an editor
that has a part open can build either without knowing which document it is of
(any other file builds as it would without it). Whatever the order typed, the parts build in
report order and each at most once (`purpose+intro` is just the intro
folder); the output is named in that order. A name that matches parts in
two different top-level folders is an error (`discussion/yield` names it
exactly, `a+b` joins two on purpose). Any depth works: cut the document
finer (`--split-depth 2`) and a subsection is a part of its own, built
without its parent heading. A partial build keeps the scaffold's title
page and settings, is written as `report.NAME.pdf` beside the scaffold
(never over `report.pdf`), writes no BUILD NOTES stamp, and sets
`pdfmd-partial: true` in the document metadata so a Lua filter can adapt;
references to parts left out print as ??. --list-parts shows the order.
Not supported: natbib/biblatex citation engines, the soffice fallback.

A name that is no part's is looked up as a heading inside the parts
(below), so `report#sampling` builds the Sampling section of whichever
part has one, and a name starting with `#` (`report##sampling`) means a
heading from the start. Naming a part whole beats naming a section of it.

## One section of any document (`pdfmd doc#NAME`)

Without parts mode, `pdfmd doc#onlyapart` builds just the section whose
heading is "Only a Part": from that heading to the next heading of the same
or a higher level (its subsections come with it). Headings are written
either way -- `## Title` or a line underlined with `===`/`---` -- and are
named like files are found (see "Finding a document by name"): case,
spaces, `_`, accents and script do not matter (`onlyapart`, `only_a_part`,
`Only a Part`), a unique start works with a WARN (`doc#only`), and so does
the heading's own `{#id}` (`doc#sec:methods`). Beyond that:
```
doc##name        a level-2 heading (the number of # is the level)
doc#parent/name  a heading under another (`doc#results/yield`)
doc#a+b, a,b     several, built in document order, each once
#name            no document name: the folder's only Markdown file
```

A name that fits two headings equally well is an error that lists both.
Anything that carries a Pandoc `{#label}` can be named too, not only a
heading: a figure (`doc#fig:setup`), an equation (`$$..$$ {#eq:energy}`), a
table (its `: caption {#tbl:values}` line, written above or below it), a
fenced `::: {#note}` div, a `{#lst:code}` code block, a `[span]{#id}`, or a
paragraph or list with one in it. Such an element is built alone, with the
document's front matter (title page included) but without the text before
the first heading; the output is `doc.fig-setup.pdf`. A figure inside a
section also answers to `doc#section/fig:setup`. Its number restarts at 1
(`pandoc-crossref` numbers what it is given).
`--list-parts` prints every heading and `{#id}` a document can be cut at,
and `--section NAME` is the same as `#NAME`. The build is a partial one, as
in parts mode: the document's front matter, settings and the text before
its first heading are kept, the output is `doc.NAME.pdf` (never over
`doc.pdf`), no BUILD NOTES stamp is written and `pdfmd-partial: true` is set.
A leading `# Title` that pdfmd promotes to the document title (the only `# ` of the document) is not a
section. Heading, figure and table numbers restart and references to other
sections print as ??, unless the cache is on (below) and the document was
built whole before: then they are filled in from that build. Needs Pandoc (not the built-in renderers or the
soffice fallback); `--no-auto lookup` leaves only the exact name, ignoring
case and spaces. `--split` cuts at the same headings, setext ones included. Its progress follows the
document’s chatter, including settings from selected YAML metadata.

## The global config file (v3.23.6)

~/.config/pdfmd/config.yaml ($XDG_CONFIG_HOME, %APPDATA%\pdfmd; PDFMD_CONFIG
names another user file and an empty value uses the usual location). Set
`PDFMD_CONFIG=off` or `none` to skip the user file. These words are case-insensitive
and surrounding spaces are ignored. A whitespace-only value also skips it. The per-install
file at `sys.prefix/etc/pdfmd/config.yaml` uses the same format and wins over
the user file. Command-line options, document front matter, metadata files
and folder settings keep their existing precedence above both files.
`options:` holds `pdfmd-options` defaults and `translit:` the
romanization packs of the lookup (below --translit and PDFMD_TRANSLIT).
--init-config writes a commented user template. `--show-config` shows both
sources when present, and `--which` names the per-install file when present.
The text report for a document lists metadata sources, including files
named with `-y` when automatic metadata discovery is off.
`pdfmd --setup` edits it from a menu (v3.23.6; v3.27.0: every flag and every
pdfmd-options key is either one of its rows or in its list of what it leaves
out on purpose, with the reason -- `o` shows that list; pdfmd_setup/inventory.py
is the table, and a test keeps it complete). `disabled:` (v3.27.8; setup's d)
switches whole --help topics off: hidden from help, completion and setup,
refused on the command line unless --disabled is given.
What pdfmd itself remembers (trusted-filters.txt, the dismissed native-renderer
offer) lives beside it, not in the cache that --clear-cache empties.

### Agent profile

Select the opt-in profile with `--profile agent`, `PDFMD_PROFILE=agent`, or top-level
`profile: agent` in the user config. The command line wins over the environment, which wins
over the user config. Use `--profile off` to override both lower layers for one run.
An unknown profile name exits 2 and lists the known names. `--setup` and the text
form of `--doctor` show where the active profile was selected. Document front matter,
folder settings, kits and Pandoc defaults cannot select a profile. The
`profile-ignored-in-document` warning requires a known profile name, such
as `agent`. Ordinary metadata can still use the field.

`pdfmd --doctor DOCUMENT` reads the document's own selections whatever the
profile: the `pdf-engine` and `converters` lists (in the engine order and the
converter lines) and the `kit` it names (in the kit checks), and a name that is not
installed is a `pdf-engine-skip` check ("Requested PDF engine ... was not found").
The doctor builds nothing, so it describes what the document asks for, not what
a profile build would run: the profile build ignores a document's engine
(it needs one explicit `-e ENGINE`). A tool location pin in the document is
ignored with the same warning as in a build.

The profile builds one existing Markdown file by path, including with `--view`
or `-o -`. Stdin, directory input, existing-PDF exports, batch, report, watch
and documents in parts need `--profile off`. The build uses built-in defaults, the named
document, explicit `-y FILE` metadata and Pandoc `--defaults FILE`. It skips user and
per-install config defaults, folder settings and automatic metadata selection.
Named and nested Pandoc defaults must resolve inside the invocation folder.
Each defaults file is capped at 1024 KiB. Set a different positive cap for the
run with `--agent-defaults-max-kib KIB`. A refusal identifies whether the
built-in agent profile or the command line set the limit. Local defaults can use an implicit
`.yaml` suffix when there is no extensionless file of that name. Use literal
paths in nested defaults. A missing, invalid or oversized defaults file is a
usage error. These restrictions apply to the defaults YAML. Pandoc can still
read the data and metadata locations that YAML names. See the
[defaults-file boundary](#files-named-by-pandoc-defaults) for the route-specific checks.
`--config` is another spelling of `--setup`.
Document and metadata tool location pins are ignored with `document-tool-path`,
including bare executable names. Use the command-line tool flags. A document
can tighten resource limits under the profile. Folder trust and
`--allow-document-limits` cannot let it raise them.

The output format is selected before planning from `--to` or the suffix of
`-o`, with PDF as the default. The profile ignores document `default-output`
and `presentation`; add `-p` explicitly to select Beamer.
A PDF needs one explicit `-e ENGINE`, for example `-e inkmd`. An engine failure
ends the build. Writers such as HTML and DOCX that need no engine can omit `-e`.
DOC and AZW3 require one explicit `-e soffice` or `-e calibre`, respectively.
A configured converter list using a bridge must contain one entry matching
`-e`. For ODT, use `-e pandoc` or `-e soffice` to choose a route. An explicit
Pandoc writer setting, including `converters.odt: [pandoc]`, also selects the
engine-free ODT route. If you supply `-e` for ODT, give one engine name once.
A trailing comma in `--to odt,` still selects a single ODT output.
Numbered picture files derived from an explicit `-o` also require `--rewrite`.
The agent profile refuses linked page folders and protects picture files
that appear during rendering unless the caller passed `--rewrite`.
An existing explicit `-o` destination requires `--rewrite`, including when the
document already asks for rewriting. Python API callers pass `--rewrite` in
`extra_args` to replace an existing destination. A refused request exits 2. When a failed
build preserves an older output, pdfmd identifies it in the diagnostics.

Use `--log FILE` for a transcript or `--json` for a result on stdout. Use
`--build-log on|failed --cache-location global|document` to save a build
record at the chosen destination. Profile builds and doctor use temporary
feature and tool caches. A LaTeX export that needs generated bibliography or
graphic files also requires an explicit `--cache-location` to keep those
files readable after the export. Profile builds skip history, backups and stamps,
including pdfmd's PDF Info fields. The old-Pandoc and new-card notice markers
are disabled under the profile and with `PDFMD_CONFIG=off`.

### Trusted folders

`pdfmd --trust DIR` records the existing directory's resolved absolute path
once in `trusted-folders.txt` under the user config directory. A missing
argument or an invalid directory exits with status 2. The list applies to
discovered or named Lua filters and Lua readers selected through settings.
Entries in the older `trusted-lua-folders.txt` still apply. `--trust-lua` is
an alias for folders and can still trust individual Lua files at their current
contents. `pdfmd --untrust DIR` removes that folder from both lists and reports
if it was absent. It also accepts a path to a folder that has been removed.
Relative paths are anchored to the invocation's working directory. A deleted
alias can leave its canonical folder listed, so use the canonical path to remove it.

`pdfmd --trust-file FILE DOCUMENT` lets one document read one table file (`.csv`,
`.xlsx` and the others a `.csv` block takes) outside its folder, at every build and in
the live view. For a part of a longer document it does the same for that document.
The list is kept in pdfmd's data folder, not in the document, which cannot allow
itself anything. It names the real file: a link that leads elsewhere later is refused
again, and so is a document that was moved. `--untrust FILE` takes the file off every
list, `--show-config` shows them, and the agent profile ignores them.

Known and separately trusted Lua files still use their recorded digests.
Folder trust is configured only through the user's lists. `--show-config`
reports each entry with the file that supplies it.

### Outside-project bibliographies

In the user config, set `options.outside-project-bibliography` to `allow`
(the default) or `refuse`. pdfmd compares each resolved bibliography file to
the primary document's directory, so a link to an outside file counts as outside.
The default permits shared bibliographies, including BibTeX and CSL JSON or
YAML. An outside BibTeX `@preamble` emits `outside-bibliography-raw-tex`
because it can carry raw TeX. `refuse` skips outside bibliography files in
pdfmd's merge, excerpts and `--check` readers. When pdfmd resolves a bibliography named
in local Pandoc defaults outside the project, the conversion stops before Pandoc's
independent defaults processing. Both paths emit `outside-bibliography-refused`.
The refusal and raw TeX warnings appear once per resolved path in each build,
so `--strict` counts them for every affected document in a batch.
Local files and inline references still participate in citation resolution.
If the resource search misses a relative name, the merger ignores a namesake
in the invocation folder and warns with `bibliography-lookup`.

After a citation clash, pdfmd checks the cached bibliography against the
winning entries. A conflicting file or symbolic link stops the build with
`bibliography-cache-conflict`. Check the named file before rebuilding.

### Files named by Pandoc defaults

Pandoc uses `data-dir`, `metadata-files` and `resource-path` from defaults
to find data, metadata and resources, including paths outside the invocation
folder under the agent profile. The agent profile checks the defaults YAML
itself. The rst image pre-check separately checks the local image lookups it
can resolve. Bibliography refusal uses pdfmd's lookup, which can differ from
Pandoc's, including for paths in defaults lists. The opt-in project template
link policy covers templates including `ms` and partials when pdfmd resolves
their paths locally. Pandoc's data-file fallback and later file opens are
separate. A Typst root set in defaults is passed to the engine by Pandoc
without a pdfmd containment check. pdfmd can also add its usual `--root=/`
because it only checks command arguments for a root. It recognises `--root`,
`--root=PATH` and those same values after `--pdf-engine-opt=`. A file name
containing `--root` keeps the default root. See the
[security design](design/security.md#files-and-paths-named-in-pandoc-defaults-d255)
for the tested cases.

### Document limits

For a limit covered by this policy, the user config, global metadata and any
corresponding command-line value set the ceiling. Store lasting ceilings in the
user config or per-install config. A project can omit or replace global metadata.
Front matter, project metadata
and folder settings can tighten it. An ignored increase emits
`document-limit-clamped`. In the user's config under `options:`, turn on
`allow-document-NAME` for the individual limit, or use
`--allow-document-limits NAME[,NAME]` for the current command. Replace dots in
setup permission names with hyphens. Each permission defaults to off. Project
files that try to set a permission emit `document-limit-permission`.
An out-of-range or non-finite limit emits `document-limit-invalid` and yields
to a valid lower layer or the setting default.

Four optional readers have a file-count limit and a byte limit per file.
Each defaults to 64 distinct files. The default per-file cap is 8,388,608 bytes
(8 MiB) for rst defaults and 1,048,576 bytes (1 MiB) for the other three.
The agent profile separately caps each Pandoc defaults file at 1,024 KiB by
default, adjustable with `--agent-defaults-max-kib`. The smallest
valid value across the global layers wins, including for warning attribution
without a document. If a cap skips a defaults file during attribution without
a document, one `context-free-read-cap` note per command or independent
build scope names the first cap hit and its source. Later attribution passes
in that scope share the note, even if they hit a different cap.
Either `context-free-read-cap` or `auxiliary-read-limit` mutes this note.
Set the caps in `--setup` or
under `options:` in the user config. Front matter, project metadata and folder
settings can tighten them. A settings file and document within the same
folder trusted with `pdfmd --trust DIR` can also raise them.
`trusted-read-cap-raised` names the previous cap and the source of the new one.
Under the agent
profile, project settings can only tighten the caps.

For one invocation, `--read-cap NAME=COUNT` sets any of the caps below
above all file settings. Repeat the flag to set several caps. The last value
for a name wins. For example, `--read-cap obsidian-vault-max-files=128` raises
the file count from its built-in default. A zero file limit disables that
optional read. Switching off or replacing global metadata from a project
keeps any tighter cap from the configured global file in the global layers.
`global-metadata-read-cap` reports when that file sets the effective cap.
The optional read of an omitted global file has its own
`retained-global-metadata-max-bytes` cap, 1,048,576 bytes by default. Set it
in the global config or `--setup`. The lowest configured value wins.
Oversized files emit `auxiliary-read-limit`, unreadable files emit
`retained-global-metadata-unreadable`, invalid UTF-8 emits
`document-limit-invalid` and invalid YAML (including invalid dates and nesting
that exceeds the parser's recursion limit) produces one
`retained-global-metadata-invalid-yaml` note. The refusal keeps the tighter
of the remaining global cap and the built-in default, even in a trusted
folder. Projects can still tighten it and the command line can override it.
`auxiliary-read-limit` identifies the layer and explains how to raise it.
Pandoc's own `--read FORMAT` (the input format, like `--from`) is not an
abbreviation of `--read-cap`: pdfmd names it, so `--read FORMAT` and
`--read=FORMAT` reach Pandoc as written, as `--bibliography` does.
A repeated read of an admitted path uses the same file slot and checks its size again.

| Settings | Scope and fallback |
| --- | --- |
| `pandoc-defaults-attribution-max-files`, `pandoc-defaults-attribution-max-bytes` | Defaults files, including locally resolved nested defaults, per Lua warning attribution pass. A skipped file's warnings keep their original Pandoc text. Pandoc still loads its own defaults. |
| `rst-defaults-max-files`, `rst-defaults-max-bytes` | Defaults files, including locally resolved nested defaults, per rst image pre-check. A capped read emits an `auxiliary-read-limit` note. An image that depends on the skipped file stays literal. |
| `eisvogel-template-max-bytes` | Local Eisvogel template preflight when Tectonic precedes a compatible LaTeX engine. The default is 8,388,608 bytes (8 MiB). A capped read emits `auxiliary-read-limit` with the change to the engine chain and selects the bundled template. |
| `kit-style-max-bytes` | Each kit dependency or shadow style inspection and dependency staging read. The default is 1,048,576 bytes (1 MiB). A capped style has an unknown version. If selected, it stays on the TeX search path, including its original kit directory. |
| `wikilink-heading-max-files`, `wikilink-heading-max-bytes` | External note reads for headings and block IDs per linking source. A skipped anchor falls back to the unanchored link. |
| `obsidian-vault-max-files`, `obsidian-vault-max-bytes` | Distinct vault `app.json` files per pdfmd invocation or batch worker. The settings file and all image candidates must resolve inside the vault. On refusal pdfmd uses the ordinary flavour or image-search defaults. |

`obsidian-vault-settings-outside`, `obsidian-attachment-folder-outside` and
`obsidian-vault-image-outside` identify paths that resolve outside the vault and
explain how to keep the files inside it. With `embed-search: none`, a refused
image leaves its missing-image placeholder and gets one containment note per
distinct path.

An explicit entry in `trusted-folders.txt` permits increases from files in that
folder for its documents. Review the narrowest shared folder before trusting
it. The older Lua-only trust list still applies to Lua.
The same permissions handle executable paths and Lua readers. Use
`--allow-document-limits tool-paths` or `options.allow-document-tool-paths`.
Project files can still use bare executable names from PATH.

pdfmd reserves the top-level metadata that carries its Lua helpers' executable
and file paths, cache locations and related controls. Front matter and linked
metadata that set a reserved key emit `internal-key-ignored`. Use the documented
`pdfmd-options` settings for diagrams, raw content and SMILES, the output flags
for flat Markdown and ASCII, and an Office profile selected by normal discovery
or the user config.

- `pandoc-memory` compares heap sizes across k, m and g units. An empty
  document value can only remove a finite cap with permission.
- `diagram-timeout` counts seconds, with zero disabling drawing and a negative
  value requesting an unlimited run.
  Set the limit through `pdfmd-options.diagram-timeout`.
- `embed-depth` caps nested Obsidian note embeds. Zero disables note expansion.
- `embed-max-bytes` caps the size of each embedded Obsidian note in bytes.
- `embed-max-total-bytes` caps the selected bytes across one Obsidian expansion. The smallest
  configured global value wins. Set it in `--setup`, the user config or with `--read-cap`.
  Untrusted projects can lower the cap. Permit a higher project value through folder trust,
  `allow-document-embed-max-total-bytes` in the user config, or `--allow-document-limits embed-max-total-bytes`.
- `wikilink-embed-depth` caps note nesting during external Obsidian heading scans. Set the ceiling with
  `--wikilink-embed-depth N`, the `--setup` row or `options.wikilink-embed-depth` in the user config.
  Documents can lower it with `pdfmd-options.wikilink-embed-depth`. Permit higher project values with
  `--allow-document-limits wikilink-embed-depth`, user permission or explicit folder trust.
- `header-max-kib` caps each file read by the LaTeX header merger and each file inspected
  when settling discovered preambles for an Office profile. The smallest valid global value
  wins, and the existing document-limit permissions apply to project requests to raise it.
  Office profile text is a separate output. Oversized regular preambles bypass settlement
  and are copied in chunks after checking the opened file against the inspection. Without a kit,
  discovered preambles go straight to the profile input.
- `shrink-timeout` counts seconds, up to 2,147,483.647 seconds.
  Zero and negative values request an unlimited shrink run.
- `soffice-timeout` counts seconds, up to 2,147,483.647 seconds. Zero disables
  LibreOffice and a negative value requests an unlimited run. Both process
  timeout ceilings come from the signed 32-bit millisecond wait limit.
- `max-asset-mb` limits the size of an image or data file before a warning. Explicit CLI zero turns the budget off.
- `max-output-mb` limits output size before a warning. Explicit CLI zero turns the budget off.
- `bundle-max-mb` caps attached resources during assembly and total output
  during restore. Give a
  positive size, up to the largest whole MiB fitting in a platform-sized byte
  count (`sys.maxsize // 1048576`). The default is 100 MB.
- `image-dpi` takes a positive resolution up to 2400 dpi for rasterised SVGs,
  diagrams and exported pages. Invalid settings yield to a valid lower layer.
- `build-log-keep` caps the number of ordinary build records retained per document.
- `build-log-max-size` caps individual build records in KiB, including the cut marker. The minimum is 1 KiB.
- `backup.keep` caps source snapshots. Negative values and `all` request unlimited retention.
- `backup.pdfs` caps PDF snapshots when the user sets a value. With the user setting unset, projects can opt in to PDF copies.
  Both retention counts use the smallest valid global value. A negative value ranks as unlimited.

### Installation source and updates

`pdfmd --upgrade` reads the installation receipts for the running copy and prints guidance. It shows the owning
manager's command for pip, pipx, Homebrew or Scoop, or lists the commands when the owner is unknown,
including when the installation metadata cannot be read.
For system-wide pipx installs, it includes `--global`. For a source
checkout or editable install it tells you to update the source. The result and this copy's version are recorded
under `install-sources/` in the global cache when writable.

`pdfmd --version` prints the installed version on standard output. To also check PyPI for a newer release, set
`version-check: on` under `options:` in the global or per-install config, or use `pdfmd --setup`.
This setting is off by default. A newer release notice goes to standard error. A successful response is cached
globally for 24 hours by default. Set `version-check-cache-hours` to a positive whole number under `options:`
or in `--setup` to change the lifetime. Both `pdfmd-options` keys are read only from the config for this machine.
If the check fails, `--version` still prints the installed version.

### JSON build result

Run `pdfmd --help agent` for a short guide to unattended builds and reading the receipt.

Run `pdfmd --api POST /api/build '{"file":"report.md","engine":"inkmd"}'`
from the project folder for a PDF build. The file must exist inside the project.
The engine is optional. The command runs a normal build with prompts disabled,
so use it only with sources you trust. It is available through the CLI only.
Success returns `{"ok":true,"result":...}` with the full `--json` receipt,
including `result.api`. Failure returns `ok: false` and `error` with exit 1.
When a build ran, its receipt remains in `result` with its own `exit_code`.
For another format send `{"file":"report.md","format":"docx","output":"report.docx"}`
with an `id` of `GET /api/formats`, which also names the pdfmd options of each
format. An output that exists is refused with `exists` until the request has
`"replace":true`; the source is never overwritten.

`pdfmd FILE --json` writes one JSON object on stdout and sends chatter to
stderr. This also works for one combined report (`--report`) from source
documents. Use separate invocations for PDF inputs, batch files or unrelated
writers. The command needs a file destination.

`pdfmd FILE --dry-run` says what a build of the document would read and write, which engine
it tries first and what it found beside it, and writes nothing (one document, or one report
with `-r`). A command that writes and has no preview, such as `--split` or `--init`, refuses
the option.

With `--json` the preview is the whole plan. The result
includes `dry_run: true`, the ordered `inputs` in the selected path form,
the planned `outputs` with null byte counts and the first available engine
in `engine.chosen` (null for an engine-free writer). `engine.used` stays null.
`found` and `defaults` describe decisions available before conversion, including
metadata, preambles, candidate Lua filters and the default margin where applicable.
The preview cannot predict retries, changes made by filters or the final page count.
It writes no outputs, logs, backups or cache entries. Input conversions from
PDF, ebooks, stdin and text through batchocr need a separate real run.

Add `--check` to check one document in place of building it. The result is the same record
with the list `findings`; `outputs` is empty and `record` is null. Its warnings and notes stand in
`warnings` and `notes` too, and the first error in `error`. With `--strict` and warnings
only, `error` has the ID `check-strict`. The exit status is that of `--check`.

`--json-paths absolute|home|typed` formats the structured path fields
`outputs[].path`, `stale_outputs[]`, `attachments[].path`, `found[].path`,
`warnings[].source`, `findings[].file`, `record` and `defaults[].value` when the default is a path. URLs keep their spelling.
Notes, warnings, degradations and error messages keep their text and may still contain
absolute paths.

- `absolute` (default) uses absolute file paths.
- `home` uses `~/` for paths under the home folder and absolute paths elsewhere.
  Expand the leading `~/` before opening a path.
- `typed` keeps the command-line spelling for paths it can match. It writes
  other paths relative to the invocation's working folder where possible, or
  as absolute paths, for example on another Windows drive. Resolve relative
  paths against that working folder.

For a build, the command line wins over the usual settings cascade.
Set `pdfmd-options: {json-paths: typed}` in the document or its metadata, or
`options.json-paths` in folder settings or through `--setup`. Combined reports
resolve the setting from the first source and the report metadata.
PDF OCR and standalone text-to-Markdown (for example,
`pdfmd notes.txt --text-to-markdown -o notes.md --json`) finish before
document, metadata and folder settings for this key are applied. Those
routes use the command line, then the per-install and user configuration,
then the default. If text-to-Markdown feeds a build, the generated Markdown
and the build's metadata and folder settings enter the usual cascade.

| Field | Meaning |
| --- | --- |
| `api` | Schema version, currently `1`. The schema is additive-only. Existing fields retain their names and meaning. Ignore fields added by later versions. |
| `status` | `ok`, `degraded` or `failed`. The status is `degraded` exactly when the `degraded` list contains an entry. |
| `exit_code` | Process exit status, including opt-in exit 3 and interrupt status 130. |
| `paths` | The active path form, `absolute`, `home` or `typed`. |
| `findings` | Only with `--check`: every finding in the order printed, with `code`, `level` (`error`, `warning` or `note`), `file` (in the selected path form), `line` (null for the file as a whole), `message` and `fix` (the advice of `--explain CODE`, or null). An empty list with a null `error` means no problems. Findings that are ignored or muted are left out, as on the console. |
| `outputs` | Entries with `path`, `format` and `bytes` (null if the size cannot be read) for files written, including files retained by `--strict`. A stale destination appears here with a corresponding `stale-output` entry in `degraded`. |
| `stale_outputs` | Paths to earlier files retained after a failure. |
| `routes` | Distinct build routes in encounter order. A build can visit several, such as `report-route` then `pandoc`. An empty list means no instrumented route ran. |
| `engine_candidates` | Resolved PDF engine candidates before build-specific fallback rules, or an empty list if unavailable. |
| `engine` | `requested` is the explicit engine, family or ordered list, or null for automatic selection. `used` is the engine that ran successfully, or null when there is none. |
| `fallbacks` | Entries with `from`, `to` and `why`. They identify an unavailable (`engine-missing`) or unsuccessful (`engine-failed`) alternative and the final engine. |
| `found` | Entries with `kind` and `path` for `metadata`, `preamble`, `filter`, `kit` and `csl`. A `parts` entry gives `count` in place of `path`. Kinds may be added in later versions. |
| `defaults` | Entries with `name` and `value`, such as the default margin or font. Ignore names you do not recognise. |
| `warnings` | Diagnostic entries with `id`, `message`, `source` and `line`. Unknown IDs, paths and line numbers are null. Warnings are informational in this record. The existing `--strict` option still applies its own failure rules during the build. |
| `notes` | Distinct informational diagnostics with `id` (possibly null) and `text`, including notes suppressed on the console. |
| `auto` | Distinct automatic decision kinds from the discovery summary, in encounter order. |
| `cache_hits` | Counts by cache kind for reused auxiliary labels, table measurements, CSL and kit lookups when recorded. |
| `attachments` | Successful PDF source attachments with destination `path`, embedded file `count`, `source_lines`, `extra_files` and `extra_bytes`. |
| `degraded` | Entries with `id` and `message` when pdfmd detected a worse result. Treat a new ID as degradation too. |
| `error` | Null when the command succeeded. A failure gives `id`, `message`, `fix` and `summary`. The fix is null when pdfmd has no separate command to suggest. The summary is one sentence of the message for a status line, without the folders of the inputs, for example `Undefined control sequence: \foo`. |
| `notice` | What is worth a look in a build that made its output, or null. Set when another engine made it because the first one failed (not when the first one is only missing): `id` (`engine-fallback`), a `summary` of one sentence, and `source` and `line` of the error where LaTeX named a place, otherwise null. |
| `timings` | `total_s` is elapsed command time. `build_s` is the timed build portion or null. `steps` lists timed steps with `name`, nesting `depth` (zero for a top-level step) and `seconds`. |
| `record` | Path to the separate text build log. Null when there is no saved log, including on a usage error. |

Diagnostic IDs use the spelling accepted by `--mute`. If an ID is missing or
cannot identify one diagnostic, notes and warnings use null, degradations use `unknown`
and errors use `build-failed`. Two warnings that pdfmd passes on from Pandoc have an ID too:
`asset-skipped` ("Could not fetch resource") and `math-not-converted` ("Could not convert TeX math").

The degradation IDs describe existing decisions and failures in the build.

- `engine-fallback` means another engine produced the output.
- `stale-output` means a failed build left an earlier destination unchanged. This includes
  exact-name picture destinations and numbered pages once their output paths are known.
- `font-substituted` means pdfmd detected a replacement font or a glyph it could not draw as requested.
- `step-failed:<step>` identifies a failed finishing step. The step is `polish`, `shrink`,
  `attach-source`, `stamp` or `backups`.
- `feature-lost` means the renderer dropped a feature it identified, currently through the native renderer.
- `asset-skipped` means pdfmd detected an asset it left out, such as an unavailable remote image, or Pandoc or the
  built-in renderer said that it could not read an image. An image that an HTML or LaTeX file only links is not checked.
- `math-not-converted` means a formula prints as text or as TeX because the writer could not convert it.
- `code-not-run` means pdfmd detected code it could not run, such as a page script left unrun by WeasyPrint.
- `diagram-failed` means pdfmd detected a diagram it could not draw.

A completed build can exit 0 with `status: degraded`. With `--exit-degraded` or
`pdfmd-options: {exit-degraded: true}`, exit 3 marks a successful build that used
a fallback engine or substituted a font. The result still reports the successful
output and uses null for `error`.
A failed build exits 1, including when `stale-output` makes its status degraded.
Usage errors exit 2 and print a result with `status: failed`. Its error has
ID `usage-error`, the message printed on stderr, and `pdfmd --help` as the fix.
This includes missing inputs and invalid requests found after parsing, including
requests rejected by Pandoc. Run `--help` and `--version` separately.

### JSON reports

`pdfmd --show-config --json [DOCUMENT]` and `pdfmd --doctor --json` each write
one object to stdout. Both include `format`, `version` (schema version 1) and
`pdfmd` (the running pdfmd version). Diagnostics go to stderr. The historical
abbreviation `--jso` is also accepted as an alias for `--json`.
Usage errors use the same `usage-error` record and exit status 2 as builds.

- `pdfmd-config` has a `layers` array in increasing priority. Each item has
  `name`, `path` (a file path or null), `active` (boolean) and `reason` (null
  for active layers). It includes built-in defaults, user and per-install
  configuration, folder configuration for this location and environment
  overrides. Use a directory or document to select the folder, or omit it
  to use the current folder.
- Its `settings` object maps dotted configuration keys such as
  `options.cache.location` to `value`, `layer` and `path` (null for defaults and
  environment values). A built-in value may be null where the setting has
  no fixed configured value. Environment values are the strings supplied.
  The report describes configuration before a build resolves command-line,
  document and metadata-file options or chooses a writer and engine.
- Its top-level `trusted_folders` array lists `folder` and `file` paths.
  A folder listed in both trust files has an entry for each source.
- `pdfmd-doctor` has `checks` with an `id`, `status` (`ok`, `warn`, `fail` or
  `info`) and a human-readable `message`. Its `tools` entries have `name`,
  `found` (boolean), `path`, `version` and `source` (for example `PATH`, a
  setting name, `managed` or `bundled`). Unknown or inapplicable fields are
  null. Versions are included for tools the report queries for a version.
  When given a document, `--doctor` honours its metadata discovery settings and `--no-auto metadata`.
  It also reads the document's own engine, converter and kit selections, under the agent profile too.
  Its kit resource scan honours the same preamble discovery settings as a build, including `--no-auto preamble`.
  Invalid discovery settings and errors finding named metadata or scanning kit resources
  appear as checks in the report.
  Add `--deep` to include smoke-test checks.
- The doctor report also contains `missing`, one entry per failed check with
  advice. Each entry carries `need` (check ID), `why` (reason) and `cmd`
  (the same suggestion as the text report). Several entries can share a command.
  Some commands need manual review, including system package manager commands.

`pdfmd --doctor --fix` can download and install software without asking.
Review the report first. It runs each distinct built-in `pdfmd --install`
command listed for its matching check once, using the running copy of pdfmd.
It refuses other advice and never evaluates command text in a shell.
Exit 1 indicates any refusal or failed installation. Other eligible installs
can still succeed. With `--json`, the report describes the checks before the
repairs and installation output goes to stderr. Rerun the doctor to verify.

## The cache (`pdfmd-options: {cache: {aux: true}}`, or --cache)

Pandoc normally makes a .tex in a throwaway folder, runs the engine two
or three times, and deletes everything, so every build starts with no
cross-reference file and needs a second pass just to learn the numbers.
With the cache on, pdfmd has Pandoc write the very same standalone .tex
(what `--to latex` makes) into a per-document folder under the user's
cache directory (~/.cache/pdfmd, $XDG_CACHE_HOME, %LOCALAPPDATA%) and
runs the engine itself, rerunning only while the log asks for it (the
rule latexmk uses). LaTeX's .aux survives between builds, so a document
whose numbers did not move settles in ONE pass: a 29-page report went
from 80 s to 28 s, byte-identical text. A failed build wipes that
document's LaTeX files and retries once from clean, so a bad cache can
never trap you; deleting the folder is always safe. Off unless asked for.
--no-cache overrides the setting for one build.
An image that LaTeX cannot find is replaced by its description, with Pandoc's
warning (`asset-skipped`), as without the cache: the engine stops at it, pdfmd
has the .tex written once more without every such image, and runs the engine
again. An image that raw LaTeX names is not replaced.
An image that Pandoc finds through its resource path (`--resource-path`, also in
a `--defaults` file) is found with the cache too, in the same order of folders.
A picture given as a `data:` address is shown as well when it is PNG, JPEG, PDF
or SVG (SVG needs rsvg-convert); of another type its description is printed
(`data-image`). The files pdfmd makes for this lie in the document's cache
folder, or in the cache's shared `images` folder (`tex-safe-cache-dir` when set)
when the document's name has a character that TeX cannot read in a file name
(one of `# % & $ ^ { }`, as in `HW #1.md`).

An image named without its extension: `![Cap](pic)` shows `pic.png` in every
output that shows pictures, and in the live view, when no file is called `pic`
and exactly one picture of that name is there that the output can show (PDF,
PNG and JPEG in a PDF made with LaTeX; PNG, JPEG, GIF, SVG and WebP elsewhere).
A folder called `pic` does not count. With `pic.png` and `pic.jpg` side by side
the name stays as written. `--to latex` and the cache leave the choice to LaTeX,
which tries the extensions itself. `--attach-source` and the asset budget know
the picture too (when there are several of that name, all of them).

Cross-references of a part built alone (v3.26.0; `pdfmd-options: {seed-labels: ...}`, --seed-labels):
a part (`report#methods`) or a section (`doc#results`) is typeset without the rest, and its references to the
rest used to print `??` unless the cache held a full build's .aux. Now, for LaTeX engines, pdfmd has Pandoc write
the LaTeX of the WHOLE document once more (no images, no engine; about a second), pdfmd_labels reads which
headings, captions, equations and labels it holds, and LaTeX replays them at the start of the part (counting
done by LaTeX, so the document's number style and cleveref apply; a part's own numbers continue from the parts
before it). Order: the part's own labels, the last full build's .aux (exact; cache on), the scan. Approximate for
whatever the document defines itself; \pageref stays `??`. auto (default) | aux | scan | draft | off.

Flat Markdown (v3.26.3; `--to gfm`, `pdfmd-options: {gfm: {scripts, math, title}}`, --gfm-scripts, --gfm-math):
plain GitHub-flavoured Markdown that any viewer shows as it is. The build is the one of any other target
(includes, parts, `.csv` tables, pandoc-crossref, citeproc, the raw option's `md` family, the document's filters);
pdfmd_lua/flat.lua runs last and writes the title block, captions as `**Table 1.** text`, Unicode sub/superscripts,
GitHub anchors, section numbers in the headings, and counts what no Markdown can carry. The output is
`<name>.gfm.md` beside its source; `--to gfm+raw` is Pandoc's own gfm writer. A Markdown writer never replaces its
own source. `--keep-source [packed|readable]` ends a Markdown output with its source in one HTML comment
(v3.26.4; pdfmd_flat/keep.py), `pdfmd --restore FILE.md` writes it back. `--to txt` (v3.26.7; also `-o x.txt`) is the
same build written by Pandoc's plain writer: the title and the headings underlined, `text <url>` for a link,
`[Figure 1. Caption]` for a figure, no raw piece left; `--to plain` is Pandoc's own plain writer. `--to ascii` and
`--to ascii:FORMAT` (v3.26.8; pdfmd_flat/asciify.py, pdfmd_lua/ascii.lua; `-o x.ascii.txt`, --ascii-missing) build a
text format with no byte above 127: the words are mapped before the writer, the written file once more.

The closing line names the engine that made a PDF (v3.26.10): `OK    report.md  (lualatex)`, or
`(typst; lualatex, xelatex failed)` when the build fell back. `--strict` (or `pdfmd-options: {strict: true}`;
`--no-strict` overrides) turns a build that printed a WARN line, or about which Pandoc warned (a missing image or
citation, a LaTeX undefined reference), into a failed file: the output is kept, the exit code is 1.
A report (`-r`) that would lack a file it cannot use is not written at all under `--strict`;
without it, the report is written without that file and the exit code is 1.
Successive in-process CLI invocations each start with the caller's environment.
Command-specific exports and tool and cache paths are scoped to the invocation and the children it starts.
`--exit-degraded` and the `exit-degraded` row in `--setup` opt in to exit 3 for a successful engine
fallback or font substitution. The document or its metadata can set `pdfmd-options: {exit-degraded: true}`.
`--no-exit-degraded` overrides that setting. With a batch or a stream, failures take precedence over degraded successes.
`--view` and `-o -` include the completed output and return 3 for a degraded success.
The Python API returns its result with `check=True`. Watch keeps monitoring after a degraded build.
The agent profile leaves the choice to the caller.
When a build exits with a failure and its destination still has the same modification time and size
as before the build, pdfmd leaves the earlier file in place. A `NOTE` on stderr names the file,
gives its modification time in local time, and says it is out of date. This also appears with `-q`.
In a batch, each failed document is checked against its own destinations.

`--chatter LEVEL` sets how much a build prints. `off` keeps errors on stderr. `result` prints only the final
`OK  source > output` line. `warnings` also prints warnings and errors. `normal` is the default. `verbose` shows the
same discovery and commands as `-v`, and `debug` adds engine failure diagnostics. The level leaves the exit status
unchanged, including `--strict` failures. Set `options.chatter` in `--setup` or `pdfmd-options: {chatter: LEVEL}` in
the document. The command line wins, then the document, its metadata, folder settings and global settings.
Assembly, embedding, source attachments, backups, PDF finishing, splitting and watching show progress at
`normal` and above. Citation alias warnings and check lookup errors count towards `--summary`.
Use `-q` for `warnings`, `-qq` for `result` or `-qqq` for `off`. Repeated `-q` flags add up
to a maximum of three. An explicit `--chatter LEVEL` wins over `-q` for pdfmd. Combining `-q` with
`-v`/`--verbose` or `--debug` is a usage error (exit 2).

Use `pdfmd --explain table-mismatch` to see the cause and remedy for a diagnostic
without building a document. This also accepts check codes and degradation IDs.
With `--json` the answer has `id`, `cause` and `fix`. An unknown code exits 1
and suggests close names on stderr. Its JSON answer has `id`, `error` and
`suggestions`, an array that can be empty.

For the complete list of literal diagnostic names see `--doc generated/diagnostics`.

Examples of diagnostic IDs include

- assembly, attachments and builds — `ansi-raw-skipped`, `fallback-engine-generated`
- checks, citations and editing — `check-calc-no-pandoc`, `skim-archive`
- filters, history and backups — `cover-missing`, `hybrid-attachment`
- configuration, kits and output — `kit-install-warning`, `polish-failed`
- selection, reports and routing — `ranking-scope`, `partial-numbered`
- tables, TeX and fonts — `serve-parent-invalid`, `figure-fit`
- Lua filters — `ascii-helper`, `office-profile-command`

For an invalid indent div, the console still shows `WARN  indent:`.
The JSON warning carries `indent-div-invalid` even with `--mute indent-div-invalid`.
Calculator warnings follow the ordinary build output on stdout. With `--json`
they go to stderr and the receipt retains their IDs.
Citation alias warnings always go to stderr when shown. Preliminary passes
for Office fragments, calculator names, labels and column widths leave
the final writer to report each occurrence of these messages.

`--mute ID[,ID]` accepts named warnings, notes and automatic discovery messages. For example,
`--mute table-mismatch,table-unparsed,YAML` accepts table cell-count differences, tables the reader cannot parse,
and metadata discovery messages. These warnings are exempt from `--strict`. Other warnings still count, and
errors still fail the run. Use a comma-separated value in `--setup` or a list such as
`pdfmd-options: {mute: [table-mismatch, YAML]}` in the document. The precedence is the same as for `chatter`. Standalone PDF crop and picture exports also read these settings
from the PDF’s selected YAML metadata.

`--log FILE` appends the build's diagnostics in UTF-8, including the discovery lines and diagnostics hidden
by chatter. Accepted diagnostics have a `(muted)` tag. Each build starts with a line giving the pdfmd version,
ISO time, input and output. The file is created if needed, and its parent folder must already exist.
Use `pdfmd-options: {log: FILE}` or the `options.log` row in `--setup` to set the path for a document.
The precedence is the same as for `chatter`. Relative paths from settings are based at the document's
folder. With `--log`, they are based at the current folder. An unresolved home directory is a log error.
Batch workers can append to the same file.
Report builds also check the same-stem companion names before opening the log.
The log must be separate from the selected documents, metadata files and build output, including hard links to them.
With logging enabled, each watch rebuild appends its own transcript.
If writing the transcript fails after rendering, pdfmd finishes the output
bookkeeping and reports the `--log` error.

`--summary` prints one line after the last build result, such as `2 warnings, 1 note`. It counts unmuted
diagnostics, including those hidden by chatter and those from all workers in a batch. Zero counts are
omitted. Chatter `off` suppresses the line. Set `options.summary` in `--setup` or
`pdfmd-options: {summary: true}` for a document. If any document in a batch requests a summary, the line
counts the whole batch. It is hidden when every document has chatter `off`.
Each watch rebuild has its own summary. `--check-docx` reports one total across
its child checks. When reading PDFs, batchocr owns its streams and exit status.
The pdfmd summary counts diagnostics issued by pdfmd itself.

The closing line says how long the build took (v3.31.4): `OK    report.md > report.pdf  in 3:07  (lualatex)`, also for
a file that failed. `--verbose` adds a TIME line for every step. `build-time: on|off` (`--build-time` / `--no-build-time`)
and `time-format: auto|clock|seconds|words|TEMPLATE` (`--time-format`; tokens {d} {h} {hh} {m} {mm} {s} {ss} {s1} {s2}
{ms}) are `pdfmd-options` keys and `--setup` rows; the history file records the seconds as `took=`.

By default, builds outside the agent profile leave a record (v3.31.5): a plain-text file in the cache (`cache: location`: ~/.cache/pdfmd/builds/, or
.cache/pdfmd/builds/ beside the document) with the command line, the settings and versions, every command run, what pdfmd
printed whatever --verbose said, what the engines answered, the steps and their times. A build that failed prints
`full record: PATH`; `pdfmd --last-build FILE [--failed]` shows the newest. `build-log: on|failed|off` (--build-log MODE),
`build-log-keep` (5; the newest failed record stays besides) and `build-log-max-size` (KB, 512) are `pdfmd-options` keys
and `--setup` rows. Document-local records are kept per source filename, including its extension. The home folder is
written as `~` in the file. If the build record path resolves outside the
cache root's resolved parent, pdfmd skips the record and reports
`build-log-cache-path`. pdfmd rechecks marker paths even when the marker exists,
and rechecks paths before
writing records and deleting old records. The check, write and prune sequence
is non-atomic. Pruning can refuse after the new record has been written.
Fix the cache links or choose another `--cache-location`.
Direct Typst and HTML builds, Quarto, and both report routes also leave records. Quarto sources can set the build-log options
in their front matter. A report's record is filed under its
first source. For LaTeX, the record includes the TeX Live year and the dates and versions of the packages reported by
the engine, where available. Quarto is listed when a render is attempted, including on failure. It supplies package
versions when it retains a TeX log beside the source.
For Calibre and LibreOffice conversions through an intermediate document, the record includes the converter
command and identifies the final output on success.

A Lua filter pdfmd finds by itself is noted (v3.26.11): a NOTE the first time this machine runs it and the first
time after it changed; it runs either way, and nothing prompts. `--trust DIR` marks a folder as yours;
only `--strict` skips a new or edited filter outside a trusted folder.

`pdfmd FILE --check` (v3.26.15) reads a Markdown document (a scaffold and its parts as one) and reports
a missing image or csv file, a link or #anchor to nowhere, a duplicate {#id}, an undefined @fig:x or
\ref, a citation the bibliography lacks, a footnote without text, a skipped heading level, a fence or comment
never closed, front matter that does not parse. The reading is in the pdfmd_check package; the exit code is 1 on an
error (a warning too with `--strict`); `--check-ignore`, `pdfmd-options.check-ignore` and
`<!-- pdfmd-check: ignore CODE -->` turn checks off. An escaped opener is literal. Code spans and fenced or indented code blocks
keep directives literal, as does display maths between dollar delimiters.
A `<!-- pdfmd-check: ignore table-unparsed -->` directly above a pipe-table header covers its separator too.

Citation checks use the build's local bibliography discovery and resolve
citation aliases when citeproc is enabled, including with an explicit `--citeproc` alongside
`--no-citeproc`. `--no-auto bib` limits the check to declared citation sources.

`attr-stray` warns when an attribute block such as `{.class}`, `{#id}` or `{key="value"}` is alone after a blank
line or at the start of the body and would print as text. `pdfmd --help debug` lists the check codes and severities.
`emphasis-empty` warns about empty emphasis markers such as `****`, `__` or `**  **` in prose. The check skips
thematic breaks, code, maths and raw blocks.
`duplicate-heading` gives a note at each repeat of the same heading text at the same level, with the first heading's
ID and the repeat's ID. Repeating a heading can be intentional, for example when each part has its own Results
section. Ignore settings also accept the earlier code `heading-repeated`.
`heading-only` warns when the next heading is at the same or a higher level and there is no body between them.
It also warns about a part that contains only its heading, including the last part in a scaffold.
Ignore settings also accept the earlier code `section-empty`.
`bib-uncited` lists uncited keys in one note when a document cites entries or declares a bibliography file.
It takes citations from all parts and honours entries explicitly included by `nocite`. A note alone passes
`--strict`. Ignore settings also accept the earlier code `citation-unused`.
Bare HTML `<pre>…</pre>` blocks are literal examples. Their contents are skipped by the
attribute, heading and empty-emphasis checks and do not count as citations for `bib-uncited`.
A `<pre>` block still counts as body content for the section that contains it.

For a part's local file references, `--check` looks in the part's folder, then
the scaffold's folder, then the accessory folders.

`figure-too-tall` compares a figure and its caption to the body of the page at their original sizes. It names the
figure, gives the source line when available, and says whether the build shrinks it or keeps its original size.
The check uses a temporary PDF with the selected LaTeX or Typst engine, command-line kits and tool paths.
It measures opted-out figures too.

A bare `pdfmd --install` prints every install kind with its approximate size, what it fetches and from where,
its target folder and removal command. It fetches nothing. Bare `--install diagram` lists the tools;
`--install diagram:d2`, `diagram:dot` and `diagram:resvg` install one each, and `--install diagram:all`
installs all three (like the `fonts:all` group). Python packages are removed with the Python environment's
`python -m pip uninstall`; `--uninstall` handles managed fonts, OCR languages and kits. For downloaded tools,
the table names the file or folder to delete; shared node can stay.

`pdfmd --install diagram:all` fetches D2, Graphviz and resvg; `--install diagram:resvg` fetches only resvg
(about 3 MB). Its release executable for this OS/architecture is checked against GitHub’s SHA-256
and kept in pdfmd’s tools folder; delete that executable to remove it (as for D2).

A fenced ```mermaid, ```d2 or ```dot block (v3.26.16) is drawn by mmdc, d2 or dot when installed and replaced by the
picture in the format the output takes (pdfmd_lua/diagram.lua); `--no-auto diagrams` leaves the code.
D2 and SVG-only Graphviz use the same converter chain as SVG images for PDF/PNG (LaTeX/Word/OpenDocument):
rsvg-convert, Inkscape, cairosvg, svglib, LibreOffice, Typst, resvg, in that order, falling through on failure.
Typst makes a vector PDF for LaTeX on a page the SVG’s own size with no margin, or PNG for Word. It uses
pdfmd’s fonts folder, a root containing the SVG, and the Typst on PATH (else the managed tools folder).
resvg makes PNG for either target when earlier converters are missing or fail. `image-dpi` in `pdfmd-options`,
`--image-dpi N` or `--setup` controls raster SVG conversion and Graphviz PNGs (192 by default, preserving
existing output); exported pages keep their default 300. It also participates in raster cache keys.
A missing converter leaves the diagram as code with a warning naming the conversion, Typst and resvg among
the choices; an installed converter’s failure is reported separately. `--doctor` lists the chain and all
converters found. Existing rsvg-convert/Inkscape output is unchanged at the default resolution.
Each warning uses that diagram's own error, never another tool's success message. A tool run may take
`diagram-timeout` seconds (v3.32.1; default 120, 0 = draw nothing, negative = no limit): pdfmd_lua/limited_run.py stops a
run that takes longer with the processes it started, and the diagram stays as code with a warning. The LibreOffice SVG adapter for diagrams uses the diagram timeout.

`pdfmd-options: {slide-notes: off | show | only}` (v3.32.2) makes a deck in presentation mode show its `::: notes` blocks (Beamer's
`show notes` / `show only notes`, as a header, so the deck's own `classoption` is kept; `off` is the default).

A fenced ```smiles block, ```{.smiles caption="..."} or `::: smiles` div (v3.31.42) is a chemical structure written as text:
one SMILES per line (a name after it is written under it), or a molfile, SD file, Tripos mol2 or InChI, or `file="x.mol"`
beside the document. It is drawn with RDKit (pdfmd_smiles; one call per document, pictures kept by content, engine and
settings) as a PDF for LaTeX, an SVG for HTML and Typst, a PNG for Word and OpenDocument (`office-format: svg` for SVG), an
SVG beside flat Markdown, a figure when it has a caption (`{#fig:id}` works with pandoc-crossref). The settings are
`pdfmd-options.smiles` (engine, format, office-format, palette (`colour` or `bw`), cell-width, cell-height, per-row, bond-length, dpi), each also an
attribute of the block; `--no-auto smiles` leaves the blocks as code. Chemfig and Indigo as engines are to follow.

`pdfmd --init [TEMPLATE] [NAME]` (v3.26.17) starts a document from a template (pdfmd_templates: article, report, notes,
slides, book, and your own in the config folder's templates/); nothing that exists is overwritten.

Size budgets (v3.26.18): `--max-asset-mb` / `--max-output-mb` (or `pdfmd-options: {max-asset-mb, max-output-mb}`) make a
build warn about an image (`asset-large`) or output (`output-large`) over the budget.
`--check` lists the images. Both budgets are off unless set.
The smallest enabled global value applies to each budget by default. In builds, the
containment check covers Markdown reference definitions. The budget scan checks them
against the document folder before probing their files. Outside targets are reported and skipped
by the scan. The writer still receives the original image reference. The budget also limits
new cross-drive resource copies for Windows Typst projects as described above.

Where it lives (v3.23.12): `cache: {location: global | document}`, --cache-location,
the config file's `options:`. global (default) is ~/.cache/pdfmd; each folder
records its document (.pdfmd-source.json: path, stem, folder name, SHA-256),
and a document with no cache under its path takes over a cache whose recorded
original is gone (a move): same stem and same content, else same stem and the
same folder name when only one fits; a copy never takes the original's. document
is a `.cache/pdfmd` folder beside the document (CACHEDIR.TAG, .gitignore) that
travels with it. Plot-cache entries record the folders they were made in and
are re-pointed at the new ones after a move. --clear-cache clears both.
HTML output has no cache: a bad location warns even when `--cache` or metadata requests caching.
The same location words work in metadata, config and `--cache-location`: global (also root, user, home, central),
document (also local, folder, here, doc, self-contained). Case and surrounding spaces are ignored.

Set `options.tex-safe-cache-dir` in the user config to an absolute writable
directory for generated LaTeX headers, cached bibliography copies and converted
or downloaded graphics that LaTeX exports reference. Choose a path without characters such as `%` or
`#`. Keep the directory available while reusing an export. Leaving the setting
unset uses the usual cache. The dedicated directory sits outside the cache
managed by `--cache-info` and `--clear-cache`. Its `tex/`, `bibliography/` and
`images/` directories must resolve within it. The same containment check
applies to the selected child when falling back to the usual cache.
pdfmd treats all headers under
the configured directory as its own when deciding how to add LaTeX markup. If a required child
path is a file or an unwritable directory, pdfmd emits
`tex-cache-child-fallback` and uses the usual cache for that asset.

`pdfmd --cache-info` (v3.33.74, lib/pdfmd_cache/manage.py) shows each part's size and the stale part (a
document cache or build records whose recorded document is gone); `--clear-cache builds|documents|stale|all`
clears one part, never following a link; `--doctor` notes a cache over `cache.max-mb` (config, default 1000).

In parts mode the cache also lets a part built alone see the rest: its
labels (\ref/\cref to a table in a part left out) are taken from the last
full build's .aux instead of printing ??, and at the start of every
selected part LaTeX's counters (section, figure, table, equation,
footnote, reaction) jump to what they were there in that build, so
`report#discussion+appendix` shows "V. DISCUSSION" and "VIII. APPENDIX"
as the full report does. Each part of a cache build starts with a raw
`\pdfmdpart{key}` line that records or restores the counters. The numbers
are those of the LAST full build: stale if figures or tables were added
or moved there since (pdfmd says so). A part's own labels are never
overridden.

A section or element of an ordinary document (`pdfmd doc#NAME`) gets the
labels half of this: with the cache on and the whole document built before,
its `\ref`s to the rest of the document read the last full build's numbers
instead of printing ??. Its own headings, figures, tables and equations
are still numbered from its first (there is no counter marker in a document
that is not in parts mode), and a label the section defines itself is its
own. pandoc-crossref leaves `\ref{..}` in LaTeX output, which is what makes
this work; for HTML or DOCX it reports undefined cross-references itself.
Nothing is read when the section is written over the full document's own
output name (`-o doc.pdf`).

What the cache does NOT do: it never skips a build or reuses a rendered
page. Pandoc runs and LaTeX typesets the whole document, from the current
sources, package and Lua filter, every time; only LaTeX's own cross-
reference files carry over. A change to the package, the preamble or the
text therefore shows in the very next build (and LaTeX asks for the extra
pass itself if a number moved). Build with --no-cache, or `pdfmd DOC
--clear-cache` first, when verifying a change to the package itself.

Picture cache (`cache: {plots: true}`, --cache-plots; LuaLaTeX; a package opts in by mentioning `pdfmdCacheDir`
in its style file, the protocol is described above CACHE_HANDSHAKE; nulabreport >= 1.26.0 is the first): the
package's whole pictures (plots, chemical schemes) are stored as PDFs in the
document's cache folder after the build that first typesets them, and the
next build (a part built alone too, unless its preamble differs by more
than the title) includes them at their exact size
instead of drawing them again -- the expensive part of a report full of
spectra. A plot not stored yet is simply typeset inline, so a build never
depends on this having worked. Staleness is closed off three ways: the
folder is keyed by a hash of nulabreport.sty, the document's whole
preamble, the engine version and TeX Live's package database (any change,
a `tlmgr update` too, starts a new folder; old ones are pruned); each
entry records the files its standalone job really read (LaTeX's
-recorder) under the report's folders and the user's own TeX trees, with
their SHA-1, and is dropped when one changes, so editing a CSV redraws
exactly the plots that use it; and the entry's key covers the call, its
arguments, the layout it read and the colours set by the call's own keys.
On a real 29-page report: 98 s plain, 55 s with the aux cache, 35-45 s
with both; pages identical to the uncached build to 0.05 bp in every
word. `pdfmd --clear-cache` deletes the folder (a document's, or
everything), always safe.

The cache route is also what makes `citation-engine: natbib`/`biblatex`
work with parts (the Pandoc-run bibliography path takes one input file);
it runs bibtex/biber between passes. Limits: it does not retry a
document that needs the DejaVu glyph fallback (name `mainfont:`), and
natbib/biblatex still can't express a table caption's citation through
a Lua filter that rebuilds captions (nulabreport.lua does).

On the line directly below a pipe-table header, pdfmd normalises separator spellings in memory and warns with
the source line number. En dashes become two hyphens and em dashes three. Minus signs, figure dashes, Unicode
hyphens and non-breaking hyphens become single hyphens. `=` becomes `-`, `+` becomes `|` and `: - :` becomes
`:-:`. Grid tables, code (including fences inside lists and quotes), comments, YAML, raw blocks, maths and `.csv` div
data are left alone. GFM treats HTML div blocks as raw up to a blank line in their list or quote.
List padding that makes the div indented code protects the whole code block. A literal fence marker in a raw
div leaves table repair active after the block ends. The Markdown reader can parse
tables inside a div, so separator normalisation applies to those tables.
Builds and `--check` warn with `table-unparsed` when the source resembles a table the reader cannot read as
written. The warning identifies problems such as a missing separator, a mismatched header and separator, or
a grid table under GFM. A single pipe line without a separator is left alone.

`table-repair: pandoc` in `pdfmd-options` keeps Pandoc's usual handling of pipe-table row lengths. Use
`table-repair: header` to pad short rows and separators or cut long ones to the header's column count.
`table-repair: widest` pads to the highest count in the header, separator or body and keeps every cell.
Both repair modes make outer pipes consistent, insert a `---` separator after the first of two or more
equal-length pipe rows if needed, and add an empty header before a separator-first table. Quoted tables
keep their blockquote prefixes, including on inserted rows. An ATX heading ends the repair scan, even
when the heading contains a pipe or starts at the indentation of a continued list item.
The GFM source mask shields named HTML blocks such as `<section>` up to a
blank line, and `pre`, `script`, `style` and `textarea` through their closing tags.
A `<search>` block also starts at a paragraph boundary, including a fresh
quote or list item. Selected sections of a part keep their original boundaries through
pipe and ASCII repairs. Repairs warn with
the original line number. Set the default with `--setup` or override it for a run with `--table-repair MODE`.

<!-- table example: repair -->
```markdown
---
pdfmd-options: {table-repair: widest}
---

| Name | Value |
| --- | --- |
| Sample | 7 | Retained |
```

`pdfmd --fix-tables FILE` saves these separator and row repairs to the named file with a backup. Add `--dry-run`
to see the diff. Use `--table-repair header` or `--table-repair widest` to save row repairs. Alignment colons
and dash counts in the saved source continue to express the original proportions for the reader.
`--init-vscode` includes a **pdfmd: fix tables** task for the active file.

`table-ascii: repair` (the default) also reads closed box-drawing tables, including heavy, double and
rounded boxes. A multi-line box can also use horizontal Unicode rules without corners and start each
row with a Unicode divider such as `│`. Use the same dividers between cells. The final divider is optional.
A box with closed corners and a bare middle rule stays literal and emits
`table-ascii-mixed-box` in repair and note modes, including when a body row
lacks its final divider.
For a closed corner box with a single title over a rule that opens several columns, the title becomes
a spanning header. A complete box pasted on one line can use Unicode box drawing or `+---+` rules and
`|` dividers. The flattened form needs a rule between rows and matching column counts. A wrapped
cell keeps its text when the paste retains each line’s opening and closing bar. Cell text keeps Markdown escapes and entities
for the reader. List and blockquote prefixes and literal code are preserved. A repaired box uses the opening line's ending,
and untouched lines keep their original endings in a file with mixed LF and CRLF.

`table-ascii: note` reports the box and leaves it as written. `table-ascii: off` skips the scan.
`table-box-max-bytes` limits each Unicode box to 16,777,216 UTF-8 bytes (16 MiB) by default,
including the lines' prefixes and endings as seen by the scanner. An oversized box stays
literal and emits one `table-box-limit` note after its structure is recognised. Set the cap in `--setup` or the user config.
A document or project can lower it, and a trusted project can raise it. The lowest
configured global value wins. Use `--read-cap table-box-max-bytes=COUNT` to set it for
one run above the file settings. The limit also applies to `--fix-tables`.
In a build, `table-ascii` controls the original box's structure even when `cell-align` is off.
`--fix-tables` uses `table-ascii` and saves a pipe table with regular `<<` tags for a spanning title.
Those saved tags follow the ordinary `cell-align` setting on subsequent builds.
Pasted internal box carriers stay visible as text and emit
`box-carrier-ignored`, including inside raw HTML blocks. HTML comments keep
their original text, as do the contents of `script`, `style`, `textarea`
and `title` through each element's closing tag. The carrier scan uses the
first matching `</script>`, as Pandoc's Markdown reader does, including
when the script contains `<!-- <script>`. The imported carriers preserve Pandoc's natural-width
decision using the header length before carrier insertion and the effective
`--columns`.
Use the public cell tags for spans in a pipe table.

The same setting covers loose ASCII borders, psql and MySQL output, Org tables, and equal-length
`|` rows with outer bars and a missing separator. With `#+CAPTION:` and `#+NAME: tbl:id` above an
Org table, Pandoc Markdown reads the resulting caption. Org alignment cookies such as `<r10>`
or an `#+ATTR_HTML: :align lr` set alignment. Spreadsheet formulas in `#+TBLFM:` are dropped
with a warning because the rendered cells already hold their values. These foreign-table
repairs fit rows to the header with a warning for each mismatch. The `table-repair` setting
governs the separate pipe-row repair.

### Pandoc Markdown table forms

Use `--from markdown` to choose Pandoc's reader for grid, simple and multiline tables. A
grid table can express spans and blocks inside cells. Alignment and widths come from each
form's own syntax.

<!-- table example: pandoc -->
```markdown
+--------+-------+
| Grid   | Value |
+========+=======+
| Full-width     |
+--------+-------+

Simple    Value
--------  -----
Plain     3

----------------
Multiline Value
--------- ------
First     Red

Second    Blue
----------------
```

Pipe-table column widths (v3.25.0): a `---|---` separator says nothing about the columns, so a table whose
lines run long is laid out by pdfmd_lua/table_width.lua -- the widths that give the fewest lines within the text
width, each column at least as wide as its longest word -- and a table that fits is left at its natural width.
Unequal dashes (`--|-----`) are a choice and kept, but only under Pandoc's own Markdown reader (front matter, or a
linked metadata file): the `gfm` reader of a plain file gives the dashes no width. By default, `table-colons: ignore`
in `pdfmd-options` makes the dash counts alone decide whether the columns are equal and what their proportions are.
`table-colons: count` uses Pandoc's dash-plus-colon counts. Both modes preserve alignment. Set the mode with `--setup`
or override it on one table with `{table-colons=count}` after its caption. The encoding preserves natural sizing
when a longer separator would cross Pandoc's reader column limit. Its pre-pass uses 72 columns
when it cannot resolve a positive integer limit from the selected Pandoc options.
v3.31.0: a chosen column too narrow for its longest word (a word of up to 16 characters) is widened to it and the
other columns give up the room (`column-word-floor: off` for a table where breaking a word is meant).
`table-word-floor` is an alias. Set the protected word length with `column-word-floor-limit`.
With `column-word-ceil: on` (the default), a chosen column wider than its longest cell plus `column-ceil-margin`
gives the excess room to columns with cells that need it. The default margin is `25%` of the line. Use a percentage
or a fraction from 0 to 1. `0`, `off` or `column-word-ceil: off` disables the ceiling. Use `{word-ceil=off}` or
`{column-ceil-margin=40%}` after a table's caption (Pandoc 3.8.2 or newer) to override it for that table.
A cell more than `column-outlier` times as long as the next longest cell (default 2) does not set the
column's target width. The column needs at least `column-outlier-rows` nonempty cells (default 4), and the
outlier needs at least `column-outlier-length` characters (default 30). Set `column-outlier: 0` to switch
off the rule. Set these options in `--setup` or as caption attributes with Pandoc 3.8.2 or newer.
Explicit widths and heights must fit the writer's range. Absolute sizes are capped
at 16383 pt after resolving relative lengths, and percentage widths at 100%.
The table filter checks relative lengths against the document font size. In
LaTeX the final dimension also has to fit at the point where it is used.

The three width modes stay: `auto`, `keep` and `force`. Set `column-widths` in `pdfmd-options`,
the config or `--setup`. The older name `table-widths` is also accepted.
- `auto` (default) preserves deliberate unequal dash widths, subject to the width guards where pdfmd
  balances columns. Equal dashes leave sizing to pdfmd or the writer.
- `keep` preserves the widths Pandoc read and skips the width guards.
- `force` balances columns regardless of the dashes in LaTeX and when measured balancing is active
  in Typst. In the other writer paths it uses the same width handling as `auto`.
Pandoc 3.8.2 and newer can read a mode override such as `{widths=keep}` after a caption. Set explicit
column sizes with a separate attribute line below the pipe table or its caption. Use `col2.width=3cm`
for one column or `widths="25% 3cm * auto"` for a list inside the braces. This also works with older
Pandoc. The width filter ignores a non-mapping `pdfmd-options` block and uses the remaining width
settings. `--no-auto tablewidth` switches the filter off.
Pandoc merges metadata first, so front matter with `pdfmd-options: false` replaces the
`pdfmd-options` map from linked metadata, including any `column-widths: keep` in that map.

Typst, HTML, EPUB, Word and ODT use their default sizing when Pandoc's Markdown reader gives a pipe table equal
full-width columns. Unequal widths, fixed CSV widths and explicit percentages from the table attribute line still
apply. For LaTeX, Typst, HTML, Word and ODT, the attribute line also accepts lengths for the table and its columns,
as in `{width=12cm col2.width=3cm}`. A `widths="25% 3cm * auto"` list can mix percentage, fixed and flexible
columns. See [the table attribute line](../README.md#a-tables-attribute-line-widths-heights-alignment) for the
writer details. The Word and OpenDocument office filter can size default columns to their contents. Typst PDF
builds can opt in to measured balancing below.

### Cell tags and the attribute line

In a pipe table, `l`, `r`, `c` and `j` align a cell horizontally. `t`, `m` and `b` align it
vertically. An arrow `<<`, `>>`, `^^` or `vv` points to the owner of a merged cell. Chains
must form a rectangle. Text in a covered cell is added to the owner with a warning.
Write tags as `&mc&`, `&merge-up,top&`, or `<merge-up, top>`. A cell containing only an
arrow needs no brackets. `table-tag-brackets` defaults to `[angle, amp]`. Add `brace` for
`{...}` or `guillemet` for `«...»`. Escaping the opening delimiter keeps the tag literal.
Code, maths and angle spellings inside quoted HTML attributes keep their contents.
An angle tag between code spans still applies when the spans contain HTML delimiters. Use `&j&` or `&justify&` for justified
text, `col2.align=j` or `align=j` in the attribute line, or
`table-align: justify` (`j` also works) for the document default. The
separator colons have no justification spelling. LaTeX, HTML, Typst, Word
and ODT leave the final line ragged. A single line starts at the leading edge.
Markdown outputs write the tags and attribute line back.

The cascade starts with the cell tag, then the table attribute line's row and column
settings, then the separator's colons. Table-wide `align=` and `valign=` on that line
supply the next defaults. `table-align` and `table-valign` set the document defaults.
`cell-align: off` leaves tags and the attribute line as text. These keys have `--setup`
rows. Grid tables use Pandoc's own syntax, and the no-Pandoc renderer leaves pipe tags
and the attribute line as text.

<!-- table example: tags-and-widths -->
```markdown
| Sample | Result | << |
|:-------|-------:|---:|
| &mc& A | 7      | 8  |

{width=80% widths="3cm * 25%" col3.width=2cm row2.height=1.5cm}
```

The first row has a spanning header. LaTeX uses tabularray for vertical alignment, absolute
sizes and row minima when the package is available. HTML, Typst, Word and ODT express those
settings in their native table layout. Row 1 is the header, and a taller cell can grow a row
past its minimum. Setting `table-valign` supplies a vertical default for every table. In the
LaTeX route tabularray tables reach later filters as raw LaTeX. Spans in the Markdown output
are written back as tags. The Pandoc 3.1.3 Typst writer flattens spans.

### Exact row heights

`table-height-mode` is a `pdfmd-options` key and a `--setup` row. The default
`grow` treats `height=1.5cm` as a minimum and allows the row to grow.
With `pin`, the height fixes the row track before outside borders or rules.
A row without a declared height stays automatic.

Use `{height=1.5cm height-mode=pin row3.height-mode=grow}` to pin the table
and let row 3 grow. A row's `row3.height=` overrides the table's `height=`
independently of its mode. A cell tag such as `&pin&`, `&grow&` or `&j,pin&`
sets the mode for its physical row. The last conflicting tag in that row wins
and emits `cell-tags`. The mode cascade is cell tag, row attribute, table
attribute, document option, configuration, then `grow`. Column height modes
are invalid. With `cell-align: off`, both the attribute line and tags stay literal.

LaTeX uses tabularray and trimclip, HTML uses a bounded inner box, and Typst
uses a fixed track with clipped cell content. All three clip visible excess.
Word writes an exact row height and delegates clipping to Word. ODT stores a
fixed height with optimal sizing off, and its reader controls how excess is
displayed. A known overflow from an inline object in a pinned ODT row reports
`table-height-overflow`. A writer that reads the table but lacks a pin
mechanism reports `table-height-pin-unavailable`. An invalid document mode
reports `table-height-mode-invalid` and uses `grow`. For Markdown exports,
cell modes are written back as row attributes on the attribute line.
Pandoc Markdown exports keep these tables in pipe syntax so pdfmd can read
the modes again. GFM can fall back to an HTML table for multi-line cells.

### Shrink content in pinned cells

`table-height-shrink: on` in `pdfmd-options` or `--setup` asks the writer to fit
content inside the declared height of pinned cells. The default is `off`.
For one table or row, add `height-shrink=on` or `row3.height-shrink=on` to its
attribute line. An explicit `off` overrides an inherited `on`. The cell tags
`&shrink&` and `&no-shrink&` override the row, table and document settings for
that cell. They combine with other tags, as in `&j,pin,shrink&`. Growing rows and
rows without a height never shrink. With `cell-align: off` the tags and the
attribute line stay literal.

`table-height-shrink-min` is a whole percentage from 1 to 100, with a default
of 50. Enter it in `pdfmd-options` or `--setup`. Use `height-shrink-min=65` or
`row3.height-shrink-min=65` for a table or row override. The percentage limits
how far the writer can scale the cell's laid-out content. At the floor, the
row stays pinned and any remaining excess is clipped. Content that already
fits keeps its original size. A merged cell takes its shrink settings from
its owner and uses the existing pin allowance across the rows it spans.
Pandoc 3.1.3 flattens spans in Typst, so the emitted cell fits within one track.

| Writer | Shrink support |
| --- | --- |
| LaTeX and Beamer with tabularray and trimclip | Measures the paragraph box at the column width and scales the box only when needed. |
| Typst | Measures at the cell width and scales the laid-out content only when needed. |
| HTML, HTML slides, EPUB and HTML-based PDF | Keeps the existing pinned box and clips as before. Static CSS has no vertical text-to-box shrink. |
| Word | Keeps the exact row rule. Word's `w:fitText` targets width. |
| ODT | Keeps the fixed row style. Height fitting for text tables is unverified. |
| Markdown, other Pandoc writers and the native PDF tier | No height fitting. Markdown exports preserve the instructions where they can use pipe tables. |

An active request in a writer without height fitting records one
`table-height-shrink-unavailable` note. The writer keeps its existing behaviour
for pinning. An invalid document shrink setting records
`table-height-shrink-invalid` and uses the setting's default.

### Captions and labels

Pandoc Markdown reads `: Caption` or `Table: Caption` next to a table. With
`table-captions: on`, pdfmd can also take a paragraph consisting of one bold span (`**` or `__`)
directly above or below an uncaptioned table, including inside a list or quote. The default `note` reports a candidate.
`off` disables detection. `table-caption-label: strip` (default) removes a typed
label and number. `keep` preserves them. `table-caption-need-label: on` (default)
requires a label such as Table or the equivalent in the document language. `off`
allows any adjacent bold paragraph. Add labels with `table-caption-words`.
The whole label word can be emphasised within the bold span, as in
`__*Table* 1: Results__`. Emphasis that splits the word, as in
`__T*ab*le 1: Results__`, leaves the line as a paragraph when a label is required.
The label can use character references that Pandoc decodes.
A custom label can contain a literal ampersand.
For GFM, set `table-caption-colon-words` to accept a `: Caption` paragraph up to that
word count. The default is zero. A fractional YAML number is truncated towards zero
and reports one `table-caption-colon-words-truncated` note. Caption settings are
validated before candidate scanning and before honouring `table-captions: off`.
Values that fail validation still stop a build even when it has no caption
candidate. These keys have `--setup` rows.
`table-caption-words` and `table-caption-colon-words` are typographic settings with ordinary
precedence, so a document or folder may raise them above the user's values.

<!-- table example: caption -->
```markdown
---
pdfmd-options: {table-captions: on}
---

**Table 1: Readings by sample** {#tbl:readings}

| Sample | Reading |
| --- | --- |
| A | 7 |
```

The bold caption's trailing identifier is carried to the table. Pandoc Markdown
caption attributes such as `{widths=keep}` need Pandoc 3.8.2 or newer.

### Keeping short tables together

`--table-keep N` sets Pandoc's `tablekeep` metadata for a filter that reads it, such as
nulabreport. The command line takes precedence over `pdfmd-options: {table-keep: N}`
or its `--setup` setting, then over any existing `tablekeep` metadata. In the absence
of a value, nulabreport's default is ten body rows. Its value zero allows page breaks.
It can read `{.keep}`, `{.nokeep}` or `{keep=N}` for an individual table from a
caption attribute or a CSV div. A caption's attributes take precedence.
Nulabreport's grid style leaves its usual page breaks in place. The row count is
a filter setting and has no Word pagination effect.

<!-- table example: keep -->
```markdown
---
pdfmd-options: {table-keep: 4}
---

| Trial | Result |
| --- | --- |
| 1 | Complete |
```

### Counting and measuring column widths

`pdfmd-options: {column-estimate: count}` is the default. For LaTeX, pdfmd estimates the characters per
line from the resolved paper and orientation, horizontal margins and font size. It divides the available
width by 0.45 times the font size, rounding down. This assumes an average character width of 0.45 em.
If pdfmd cannot resolve a width or a font size, it uses 95 characters. Set a different positive whole-number
fallback with `table-chars` in `pdfmd-options`, the config or `--setup`. Write the fallback value in
decimal digits, for example `120` or `"120"`. Validation follows YAML decoding. YAML decodes
unquoted `0x78` to 120, so pdfmd accepts it. A quoted `"0x78"` is a string and is skipped.
For one table, put
`{table-chars=120}` after the caption (Pandoc 3.8.2 or newer) or use `table-chars=120` on its `.csv` div.
Custom templates (including those selected by Pandoc defaults) and horizontal geometry that pdfmd cannot resolve use
the fallback. Local widths inside
lists or columns, font metrics and adjustments made by TeX can differ from the estimate.

Opt in to `measure` for PDF builds with pdflatex, xelatex, lualatex, tectonic or Typst, globally in the config or
`--setup`, in the document, or per table with `{column-estimate=measure}` after its caption (Pandoc 3.8.2+).
If a measurement table entry is missing or has the wrong shape, pdfmd counts
characters for that table and reports `table-measure-shape`. Set
`column-estimate: count` to select counting explicitly. A scalar front-matter
`pdfmd-options` that replaces linked width settings emits `table-options-scalar`.
Use a mapping to set those values, or remove the scalar to inherit them.
An invalid layered `table-chars`, `table-style` or `table-row-spacing` emits
`table-option-invalid` and yields to the next valid value or the default.

<!-- table example: measure -->
```markdown
---
pdfmd-options: {column-estimate: measure}
---

| Term | Text |
| --- | --- |
| $x^2+y^2$ | Wide letters 漢字 and `inline code with spaces` |
```

An HTML export uses counts for this example. Build a PDF with LaTeX or Typst to measure the cells.

An extra Pandoc pass uses the build's template, fonts, headers, preambles, filters and `pandoc-memory` cap. For LaTeX, the selected engine
measures each formatted cell, its unbreakable words, the line width and twice `\tabcolsep` per column.
Probes keep their list, blockquote and landscape layout so the engine sees the local line width.
Typst uses contextual `measure` calls and labelled metadata read by `typst query`, with the same template,
fonts and page setup. It measures the table's inset and column gutter; column percentages include their inset
and leave the measured gutters free. Relative cell images use content-addressed copies in the measurement cache.
A symbolic link or different contents at a picture's cache name leave the file
untouched. The build warns with `column-measure-failed` and uses counts.
Word measurements split inline code at spaces in LaTeX's `\texttt` and Typst's inline raw text. The full-cell
measurement includes the entire phrase.
The existing balancing algorithm then works in points. `column-outlier-length` and `column-word-floor-limit`
still mean characters: the former qualifies the longest measured cell before the outlier ratio is judged;
the latter caps a chosen column's word floor at its limit times that column's measured points per character
(total cell widths divided by total counted cell lengths). `column-count-raw-tex` affects these character
checks; engine measurements include raw TeX regardless. `column-widths: keep`, fixed CSV widths and
`--no-auto tablewidth` still take precedence.
Measurements are cached in pdfmd's cache by generated source, engine executable identity and engine options.
Balanced widths are cached per table in `column-widths` under pdfmd's cache folder. Changing the table,
width settings or layout (paper, margins, font or preamble) makes a fresh entry.
`--verbose` reports whether widths were measured or cached, the line width and per-column padding/gaps in points.
Unchanged tables cost one extra Pandoc pass but no extra engine run. LaTeX PDF builds using the auxiliary cache
measure with the engine being tried in the resolved LaTeX chain, re-exporting the LaTeX on fallback. Exports (`--to latex`, `--to typst`, Word,
ODT, HTML, EPUB and other formats) run no measuring engine and keep count with one NOTE when measure was requested.
A failed measurement, including a rejected Pandoc measurement pass, keeps count for that build
with one `column-measure-failed` warning naming the cause. The normal build continues.
If a measurement record is missing its cell array or does not match its table’s rows and cells,
that table uses count and pdfmd reports the mismatch. An empty or malformed measurement file,
or one without a `tables` map, produces the same diagnostic for affected tables.

`table-style` takes one value in `pdfmd-options`, the config or `--setup`.

- `off` (default) uses the writer's table styling.
- `spaced` adds space between rows of a LaTeX longtable when the width filter estimates that a cell
  will wrap. It changes the row strut with `\arraystretch` and keeps the line spacing inside a cell.
  Set `table-row-spacing` to a decimal of at least 1 to adjust the stretch factor (default 1.4).
  Tables rebuilt as `longtblr` by the cell-tag filter use tabularray's own spacing.
- `zebra` adds alternating row backgrounds in LaTeX, Typst and HTML. The styles use the named palette
  colours `lightgray` in LaTeX and HTML and `silver` in Typst.
- `rules` adds horizontal row separators in LaTeX, Typst and HTML. The style uses the standard LaTeX
  array rule width or tabularray's default, the Typst default stroke width, and the CSS `thin` border
  in the text colour.

Word and ODT keep their table styling when asked for `zebra` or `rules` and emit one `table-style-office`
note. Override the style after a table caption with `{table-style=zebra}` (Pandoc 3.8.2 or newer),
or put the attribute on a `.csv` div. `--no-auto tablewidth` disables these styles. pdfmd skips invalid
`table-style`, `table-row-spacing` and `table-chars` values when resolving option layers.

<!-- table example: style -->
````markdown
---
pdfmd-options: {table-style: zebra}
---

| Sample | Value |
| --- | --- |
| A | 7 |
| B | 8 |

::: {.csv table-style=rules}
```
Sample,Value
C,9
D,10
```
:::
````

## Project templates, CSL and CSS

For a Pandoc build, use `--template SOURCE`, a Pandoc defaults file with a template, or
`pdfmd-options: {template: SOURCE}` to select a template explicitly. A path in
`pdfmd-options.template` is relative to the document. Otherwise pdfmd looks for
`<name>.<writer>` and `template.<writer>`, where `<name>` is the document stem
and `<writer>` is the Pandoc output writer. HTML5 also accepts `.html`.
Use `<name>.html5` when exporting to `<name>.html`, so the template and output have different paths.
A file found this way is a template only if it, or a partial it calls, says `$body$`, the place where Pandoc
puts the text. An older export of the document (`<name>.html`) does not, and is passed over (`--verbose` says so:
`template-finished-page`); for a file called `template.<writer>` a warning says it (`template-without-body`). A template
that you name is used as it is.
For a PDF, the engine determines the writer, for example `.latex`, `.beamer`,
`.context`, `.typst` or `.html5`. Groff and pdfroff use `.ms`. Office formats use reference documents.

The project root is searched first, followed by its `templates/` directory and
the user config directory (including its `templates/`). In each directory
the document-specific name takes precedence. CSS can also fall back to the
`metadata/` and `<name>.unpacked/` accessory directories.
A report uses the first chapter's location and name.
Automatic discovery skips selected inputs and files that match retained
build records. This also applies to automatically discovered LaTeX preambles.
Explicit template, CSL, CSS and preamble paths are still used.
When `--css-scope all` reads a relative CSS path from Pandoc defaults,
it resolves that path from Pandoc's working directory.

When citeproc needs a style, `<name>.csl` or `csl.csl` fills in an otherwise unset
`csl`. CSS discovery checks `<name>.css` and `pdfmd.css` when no explicit style
sheet is set, including through Pandoc command-line `css` metadata. The `FOUND`
summary names the discovered file and `--verbose`
shows it on an `AUTO TEMPLATE`, `AUTO CSL` or `AUTO CSS` line.
Use `--no-auto template`, `--no-auto csl` or `--no-auto css` to disable the
corresponding search. The same kinds are available in `--setup` and
`pdfmd-options.auto`.

The user config setting `options.project-template-symlink` is `allow` by
default. Set it to `refuse` to reject a template reached through a project
link whose target is outside the document directory, for every writer.
The rule includes Office reference documents and Pandoc template partials.
During preflight, shared partials are read once per walk. If the defaults
lookup times out during Office preflight, `office-defaults-timeout` recommends a
local defaults file. Optional preflights keep their fallback. A timeout that
prevents checking the reference document stops the build.
Project directory aliases, including differently cased spellings on a
case-insensitive disk, follow the same policy. An unresolvable link is refused.
Automatic discovery reports the refusal and continues. An explicit selection
through metadata, `--template` or Pandoc defaults stops the build. Under `allow`,
an automatically selected `ms` template reached through an outside link emits
`ms-template-link-outside` and still renders.
See `pdfmd --doc templates` for sharing a template with a kit or `--install`.

Use `--template eisvogel` or `pdfmd-options: {template: eisvogel}` for the bundled
Eisvogel 3.5.1 template. A readable local file wins, then the bundled name, then
an installed name. LaTeX template selection uses the bundle with
`eisvogel-local-unreadable` when a local file cannot be read as UTF-8. In a chain
such as `-e tectonic,xelatex`, the bundle uses the compatible XeLaTeX engine.
The local template preflight in that chain reads up to `eisvogel-template-max-bytes`
(8 MiB by default). A file above the cap selects the bundle with an
`auxiliary-read-limit` note naming the original chain and the engines that can
try the bundle. Set the cap in `--setup` or override it for one
run with `--read-cap eisvogel-template-max-bytes=COUNT`.

For a separate copy of [Eisvogel v3.5.1](https://github.com/Wandmalfarbe/pandoc-latex-template/releases/tag/v3.5.1),
run `pdfmd --install eisvogel`. This copies the bundled template, licence and
provenance into the [templates destination](#install-folders) offline.
Use `--dry-run` to preview the files. The short name still selects the bundle
after any local file. Give `--template` the printed path to select the copy explicitly.
Use an explicit path with the writer's extension for a local template if your
Pandoc version adds a suffix to extensionless paths.
Eisvogel works with LaTeX output and restricts PDF builds to pdflatex, xelatex
and lualatex. For other writers, remove the template selection. A minimal PDF needs
KOMA-Script, the Source Sans and Source Code Pro fonts, and packages including
`footnotebackref`, `caption` and `mdframed`. The document's features can require
further packages.

When attaching source to a PDF, add `--attach-template` or
`pdfmd-options: {attach-template: true}` to include the local template the
build used. The default is off, including when bundling the source.
`--no-attach-template` overrides the setting for one build. An attached
template from outside the project is restored below `templates/`, with a numbered
name if the original name would collide with a project file.

### Installing a pinned template or citation style

Use `--install template:SOURCE` for a pandoc-templates.org index ID, a GitHub
`owner/repo` or a direct HTTP(S) asset link. Use `--install csl:SOURCE` for a
name from the Citation Style Language styles repository, a GitHub repository
or a style link (including Zotero). A repository selector accepts `@REVISION`
and needs `#ASSET-PATH` when several assets match. Quote selectors containing
`#` in the shell. Raw GitHub links also accept `refs/heads/BRANCH` and
`refs/tags/TAG`; use `owner/repo@REVISION#ASSET-PATH` if the revision contains
a slash that the URL leaves unescaped.

pdfmd shows the source, revision and licence before accepting the asset.
A GitHub asset is fetched at its resolved commit. For other URLs the content
SHA-256 identifies the downloaded version. The file or repository must
declare a licence. Use `--yes` to approve from a non-interactive session.
The installer fetches the selected file. When Pandoc is available, it checks
the text template before saving and keeps an existing pin if compilation fails.
Supply any additional template files the writer needs separately.

Use the same SOURCE in `--template SOURCE`, `pdfmd-options.template`, `--csl SOURCE`
or `csl: SOURCE`. For a pinned Office reference document, use `--reference-doc SOURCE`
with the matching writer. You can also pass the local file reported by the installer. The
normal build reads the pinned file without contacting the source. Repeat
`--install` to request a refresh. Existing local paths take precedence.
In citeproc builds, an explicit `--csl` overrides a style supplied by a Pandoc defaults file,
including a style under its `metadata` key.
By default, templates are kept in the config's `templates/installed/` folder.
CSL pins in the default `csl/` cache directory are removed by `--clear-cache`.
See [Install folders](#install-folders) to put these pins elsewhere.
A `csl:` URL used without an explicit install keeps the regular 30-day
refresh and offline fallback.

## Suppressing pdfmd's own defaults, and the `pdfmd-options:` front-matter block

Known pdfmd settings with no Pandoc or Quarto metadata clash can also appear at the top level.
Within one layer, an explicit `pdfmd-options` entry wins over the top-level key even if the keys
use different British and American spellings, such as `flavour` and `flavor`.

--no-auto turns off the reader/title/margin/mainfont/monofont/tablewidth/
standalone defaults documented above, plus pdfmd's own file-discovery
(auto-attached metadata YAML, LaTeX preambles, Lua filters) -- bare
--no-auto disables all of it; --no-auto KIND [KIND ...] disables only
those. KIND is one of: reader, title, margin, mainfont, monofont, font
(mainfont+monofont), tablewidth, standalone (the --to latex/beamer/
context --standalone default), metadata/yaml (the auto-discovered
--metadata-file), preamble/tex (auto-included preamble.tex etc.), lua
(auto-included <stem>.lua/nulabreport.lua), template, csl, css, files (metadata+preamble+
lua), texdirect (the v3.1.0 direct-.tex-compile path under "Input
formats" above -- disabling it routes a .tex input back through Pandoc
the old way), officedirect (the direct office-document-to-PDF path,
also under "Input formats" -- disabling it on a .docx/.odt is an
error in this version, not a route back through Pandoc; see that
section for why), typstdirect and htmldirect (the same for a .typ and an
.html file: off, they go through Pandoc), svg and remoteimages (see "Images LaTeX cannot read" above), pdfimages (PDF images in HTML builds become SVG), diagrams (fenced mermaid/d2/dot blocks drawn by mmdc/d2/dot), smiles (smiles blocks drawn as chemical structures), crossref (the auto-detected `--filter pandoc-
crossref` for `@fig:`/`@eq:`/`@tbl:`/`@sec:`/`@lst:` syntax or a
`{#fig:...}`-style attribute -- see crossref_filter_args()),
pagecite (bare page markers after citations), excerpts (local excerpt citations), citationengine (a document's own `pdfmd-options.citation-engine`
setting -- see "Output formats" below; disabling this KIND always
means plain `--citeproc`, regardless of what the document's own front
matter or metadata file requests), csvtable (the `.csv`-div table
inclusion under "CSV/TSV table inclusion" above), lookup (finding a
document by alias, title, the start of its name or a looser spelling --
see "Finding a document by name"; CLI only). An explicit
-y/-H/-f/-V/--from still always wins over --no-auto metadata/preamble
regardless of this flag -- it only stops pdfmd from filling in or
discovering what's otherwise unset.

A document can ask for the same thing itself, without the caller having
to remember a flag, via a `pdfmd-options:` front-matter block -- the
namespace for settings that are entirely pdfmd's own invention and mean
nothing to Pandoc itself (unlike e.g. `documentclass:`/`chapter:`/
`header-includes:`, which are real Pandoc/report-assembly keys and stay
bare at the top level):

```
---
pdfmd-options:
  no-auto: [monofont, margin]
  pdf-engine: lualatex
---
```

Four keys live there today: `no-auto` (same KIND names as --no-auto
above, plus `true`/`all` for everything or a single bare name --
additive with a CLI --no-auto, whichever source disables a given kind
wins for that kind), `pdf-engine`/`engine` (same values as
-e/--engine; see frontmatter_engine()'s docstring for why this one in
particular moved here rather than staying a bare top-level key -- the
older bare spelling still works for documents already using it),
`preamble` (a bare string or a YAML list -- one or more LaTeX preamble
files to `--include-in-header`, read through every option layer relative
to the file naming them; added to whatever
PREAMBLE_FILENAMES auto-discovery already finds beside it, and subject
to the same `--no-auto preamble` gate -- see
frontmatter_extra_preambles()'s own docstring for why an explicit `-H`
on the command line is the escape hatch when a preamble must survive
even that), and `citation-engine`: `citeproc` (the default -- a document
only needs this key at all to opt into something else), `natbib`, or
`biblatex`.
The last one routes a LaTeX-family PDF target's (or `--to latex`/
`beamer`/`context`'s) bibliography through Pandoc's own `--natbib`/
`--biblatex` flags -- native biber/bibtex processing via the engine's
own tooling, using the document's existing `bibliography:` field --
instead of `--citeproc` (which renders citations directly into the
LaTeX Pandoc generates, via a CSL style, without touching biber/bibtex
at all). A local bibliography whose path contains TeX syntax such as
`%` is passed to the LaTeX writer through a copy in pdfmd's bibliography
cache. For a PDF target specifically, this compiles by generating a
complete standalone `.tex` via Pandoc first, then handing it to the
same direct-compile engine+rerun+bibtex/biber loop `.tex` input uses
above (`compile_tex_direct()`) -- necessary because confirmed
empirically that Pandoc's own PDF-making pipeline never runs bibtex/
biber itself when it calls a LaTeX engine directly (only `--pdf-
engine=latexmk` manages that on its own); this way `natbib`/`biblatex`
work with any LaTeX-family engine, not just latexmk. Meaningless (and
silently ignored) for a non-LaTeX target -- HTML, typst, docx, an
office document, or the soffice PDF-engine fallback -- same as e.g.
LaTeX-only geometry/monofont defaults already are; a document that
sets it but ends up on a fallback chain with no LaTeX-family engine
available at all gets one clear WARN and `--citeproc` instead. All
three keys require YAML support and a document that already has a `---`
block; silently ignored (not an error) if the YAML installation is broken.

The history file (v3.25.8; the package pdfmd_history). In `pdfmd-options` the setting is `stamp:`, and `history:` is an alias for it (v3.30.24; where
both give a field, `stamp` wins):
`--stamp-store file` (or `pdfmd-options: {stamp: {store: file}}`) writes each compile to NAME.hst, in the
document's backup folder (see Backups), instead of into the document's BUILD NOTES: the document is not edited by
a build. `both` does both. A .hst is one entry per line, newest first -- `WHEN | KIND | TEXT | key=value ...`,
KIND being compiled, restored, partial or note, the key=value words holding the hash of the source at that moment (`sha`) and
the output (`out`) and the effective Pandoc reader (`reader`, when known) -- so two files join with `cat`, diff cleanly, and `--merge-history A.hst B.hst [-o OUT]` keeps
every entry once. `--history-to-file FILE` moves the whole BUILD NOTES block(s) pdfmd owns (the "Compiled ..." line, the "Compile
History:" list, and any text written by hand inside, as one `note` entry with `block=1`) into the .hst, and
`--history-to-notes FILE` builds the block again from it;
both back the document up first, `--dry-run` only shows. A document may carry several BUILD NOTES blocks (the
author's, an AI agent's): pdfmd writes into the one that already holds its lines, else the only block there is
(the hand-kept convention it automates), else -- several, none its own -- into a block of its own; everything else
in any block is left as it is, and a block with a line `pdfmd: ignore` is never touched. The .hst is the
`hst` embed kind: `--embed-metadata` folds it into the assembled file (`type: hst`), `--unpack` writes it out,
`--attach-source` stores it in the PDF and `--restore` puts it back beside the backups.
A build of some parts or sections (`pdfmd @60`) writes no BUILD NOTES line; `--stamp-partial` (or `stamp: {partial: true}`,
off by default, `--no-stamp-partial` over a document that set it) makes it leave a `partial` entry in the .hst (store file
or both): the parts it built (`parts=`), those whose text differs from the last entry that saw them (`changed=`), and those
no entry has seen (`new=`); a full build in parts mode records every part's hash (`shas=`) to compare with.

## The hybrid PDF and single files that carry their data (v3.25.10)

`--hybrid` (or `pdfmd-options: {hybrid: true}`, or --setup) makes the PDF a LibreOffice "hybrid PDF": it carries an
OpenDocument copy of the document as an attachment named Original.odt (.odp, .ods), described as "Embedded original
document of this PDF file", and LibreOffice then opens the PDF as that editable document, not the pages in Draw
(checked: LibreOffice goes by the attachment, not by what the pages show, so any engine's PDF can carry one). An
Office file is converted by LibreOffice (.docx to .odt, .pptx to .odp, .xlsx to .ods; an ODF file is taken as it is);
anything else is built to .odt by pdfmd itself with the same metadata, so what LibreOffice shows is the Word-route
rendering of the source, not the LaTeX pages. `pdfmd --restore FILE.pdf` writes the ODF file back (with the source
too, when `--attach-source` was also on). `--embed-metadata files` (or `all`, or `embed: {files: true}`) adds the
`files` kind to an assembled file: the images, CSV data and included files the text and preamble point at, as
`type: file` blocks (text as it is, anything else base64), written to a scratch folder for a build and searched like
the document's own folder (resource path, TEXINPUTS), and written back byte for byte by `--unpack`. It is not in the
default kinds because it can be big (`pdfmd-options.bundle-max-mb`, 100 by default, caps it).

## Versions: --history, --history-diff, --history-restore, --init-backups (v3.25.9)

`pdfmd --history FILE` lists the versions of a file, newest first, as one numbered list: its backups -- in the
configured folder and in every folder of the spellings pdfmd and its author have used beside it (`.backups`,
`backup`, `backups`, `.backup`, `_backups`), whichever naming form each file has (`report.20261003-110005.md.bak`,
`report.md.bak.20261003110005`, `report_20261003-110005.md`, ...) -- the git commits that changed it (the
repository may be above the document's folder), and the compiles and restores recorded in its .hst or BUILD NOTES that
no backup holds. A backup shows what was compiled when it was taken (read from its own BUILD NOTES, else matched by
hash in the .hst). The newest 15 are shown; --history-all lists the rest. In a terminal the list is navigable
(a number: what differs, `d N`: the diff, `r N`: restore, `a`: all, `q`). `--history-diff REF` prints the diff
between the file and a version; `--history-restore REF` puts it back. REF is a number of the list, a backup's
timestamp (any prefix: 20261003), a file name, a commit hash (4 digits or more), `latest`, or `previous` (the newest
version that is not the file as it is). A restore first backs the file up (the state it was in is never lost),
keeps the BUILD NOTES and history of the file as it is (an old version has the notes of its own day), and adds a
"Restored version ID (NAME) -- WHEN" entry to the history -- the .hst when the document keeps one, else its
BUILD NOTES -- unless `pdfmd-options: {stamp: {restored-note: false}}` or --no-restored-note says not to, or the
document has never been stamped. --dry-run shows the difference without writing.
`pdfmd --init-backups FILE` (v3.25.9) sets `backup` and `stamp: {store: file}` in the file's front matter (or its
metadata.yaml) after an `# AUTO GENERATED` comment, without touching what is there, makes the folder (--backup-folder
DIR, default .backups), backs the file up once and starts its .hst. A document with neither front matter nor a
metadata file is not given one (that would change how pdfmd reads it); `--init-backups --global` sets the same in
the config for every document.

## Build-provenance stamping (--stamp)

Off by default. On a successful compile, appends or updates a
`<!-- ===... BUILD NOTES ...=== -->` HTML comment near the end of the
.md source recording what compiled it and when -- invisible in the
rendered output (every writer pdfmd targets drops a raw HTML comment),
visible to anyone reading the source later. This automates a convention
already kept by hand in real reports; anything else already written
inside that same BUILD NOTES comment (by hand, for unrelated notes) is
never touched.

--stamp-mode controls repeats: `replace` (default) overwrites the
current stamp line in place. `history` keeps exactly one live stamp
line at the top (right under BUILD NOTES, so the latest compile is
always the first thing read) and demotes whatever was there before
into a "Compile History:" list of bullets at the END of the comment,
just before its closing `===...-->`, newest-demoted-first -- so hand-
written notes in between never get pushed further down with each
compile the way a plain top-of-block history would. Switching back to
`replace` afterward freezes that history list rather than deleting it,
which prints a WARN so it isn't silently forgotten about.

--stamp-packages NAME [NAME ...] names LaTeX packages (e.g.
`nulabreport`) whose version to include, found via `kpsewhich
NAME.sty` and that file's own `\ProvidesPackage` line -- a named
package is silently left off the line if this document doesn't
actually load it, or its version can't be determined. --stamp-scope
decides which compiles write a stamp at all: `always` (default),
`report` (only as part of a -r/--report build, not a standalone/batch
one), or `standalone` (the opposite). --stamp-output names the
rendered output file in the stamp line even outside report mode (a
report/book chapter's stamp always names the shared output, "Compiled
as part of `book.pdf` with ...", regardless of this flag).

PDF metadata is a separate concern from all of the above, and ON by
default (--no-stamp-pdf-metadata turns it off): after every successful
compile that actually produces a PDF, pdfmd writes the same package/
pdfmd version info directly into the rendered PDF's own Info dictionary,
as two custom keys (`PdfmdVersions`, `PdfmdBuildDate`) -- invisible on
the rendered page and in a normal "Document Properties" panel, but
readable with `exiftool`/`pdfinfo -meta`, and additive (merged with the
engine's own existing Info dictionary -- pdftitle/pdfauthor/etc. are
never overwritten). Unlike `enabled` (which edits the visible .md
source and stays off until asked), this has no visible effect on
anything a reader or a "Get Info" panel would normally show, so it
defaults to on rather than needing --stamp/pdfmd-options.stamp.enabled
first -- the two are otherwise independent switches: PDF metadata with
the .md stamp off, the .md stamp with PDF metadata explicitly turned
off, or both, are all valid combinations.

As of v3.7.0 (2026-09-21) this is a post-hoc edit of the finished PDF
(via the optional `pypdf` dependency -- silently skipped with a WARN if
it isn't installed), not something baked into the LaTeX source before
the engine runs. Two reasons for the change, not just a refactor:
it now works on every engine that produces a PDF (weasyprint, typst,
soffice, ... -- previously silently skipped on anything outside
LATEX_ENGINES, which had no equivalent injection point this reached at
all); and the old \hypersetup-injection approach (a second
--include-in-header file) could silently discard a *different*
--include-in-header/header-includes source entirely -- confirmed
directly: an external --metadata-file's own `header-includes:` (not the
.md document's own front matter, which pdfmd already protects via
document_header_file/wrap_latex_header_includes) shares pandoc's single
`header-includes` template slot with --include-in-header, and
--include-in-header wins outright, not merges -- so a metadata file's
entire package load could vanish with no error at that point, surfacing
later as a confusing "Undefined control sequence" the first time the
document used one of that package's macros. A post-hoc PDF edit cannot
collide with a document's preamble at all, closing this whole class of
bug rather than one instance of it.

Same settings via a document's own front matter or a --metadata-file's,
nested under `pdfmd-options: stamp:` -- same precedence as
`pdf-engine`/`engine` above (document wins over metadata file; either
lets a shared metadata.yaml turn stamping on for every report that
finds it). Accepts a bare `true`/`false`, a package name or list of
names (shorthand for `{packages: [...]}`), or the full form:

```
---
pdfmd-options:
  stamp:
    packages: [nulabreport]
    mode: history
    scope: report
---
```

An explicit --stamp/--no-stamp/--stamp-mode/--stamp-packages/
--stamp-scope/--stamp-output on the command line always wins over
front matter, field by field.

## Automatic source backups (--backup, v3.8.0; formats v3.9.0)

Off by default. After a successful compile (single-file, batch,
report/book chapter, .qmd, direct .tex, office), copies the source into
`.backups/` beside it (v3.25.2: a hidden folder; an existing `backup/`, `backups/` or
`.backup/` is kept using; the first time, a note says where the copies are). Runs after the BUILD NOTES stamp, and writes
nothing when the newest existing snapshot already matches (ignoring the
stamp's own lines). --no-backup forces it off for one run. Same front-
matter/metadata-file cascade as `stamp:` above, as a bare `true`/
`false`, a directory name, or the full form:

```
---
pdfmd-options:
  backup:
    dir: backup      # relative to the document; default `.backups`
    format: dashed   # see below; default `typed`
    keep: 30         # newest N plain snapshots; 0 = none, negative = all (the default)
    pdfs: 5          # newest N built PDFs; 0 = none (the default), negative = all (v3.32.42)
---
```

`format:` (or --backup-format for one run) is a preset or a template:

```
typed    report.20260924-091500.md.bak     (default since 3.35.219)
compact  report.md.bak.20260924091500      (the default before)
dashed   report.md.bak.20260924-091500
stem     report_20260924-091500.md         (opens in its own app)
suffix   report.md.20260924-091500.bak
short    report.md.09-24_09-15-00.bak
custom   any mix of {name} {stem} {ext} and strftime codes,
         e.g. "{stem}-v%Y%m%d-%H%M%S{ext}"
```

For a document or folder setting, the destination must resolve inside the
document folder or a user-configured backup folder. A refused `backup.dir`
uses `.backups/` beside the document when it resolves inside an allowed folder.
The same check applies to discovered default and legacy backup directories.
Global `backup: ""` enables backups with ordinary discovery. To approve a
shared destination, give its path explicitly in the user config.
If it also resolves outside, pdfmd skips the snapshot. An edit such as
`--fix-tables` requires a snapshot before saving. A refused `backup.format`
uses the default snapshot name. The `backup-path-ignored` note names the setting and
how to allow it through the user config, `--setup`, an applicable command-line
option or folder trust. This also applies to the snapshot before `--fix-tables`.

Switching format never orphans older snapshots: every one of those
shapes (plus pdfmd's own `.bak-YYYYMMDD[letter]` and hand-tagged names
like `report.md.pre-irstack.20260923-211848.bak`) counts as a snapshot
of that file for the "unchanged since" check, ordered by the date in
its name (mtime when there isn't one). `keep:` only prunes plain-
timestamp snapshots; a tagged name (`.pre-...`, `.before-...`, any
extra label) is a deliberate milestone and is never deleted. When a smaller
global source or PDF retention count causes extra pruning,
`backup-retention-pruned` names the setting and the file where it can be raised. A .qmd
only reads its own front matter (no metadata.yaml, same as the rest
of the Quarto path).

The built PDF is kept too (v3.32.42): a rebuilt source cannot give an old PDF back, because pdfmd, a package or a kit may
have changed since. After each successful PDF build the file is copied into the same folder as `report_20260924-091500.pdf`
(the stamp of the source copy of that run, so the two pair up; a collision gets `-2`), unless the newest copy is the very
same file. `pdfs: N` sets how many: the newest N; `0` none (the default: off unless asked for); a negative number every
one. Existing PDF copies are pruned only after a distinct copy is written. Zero skips writing
and leaves existing copies in place. (`keep:` counts the source copies the same way; before v3.32.43 its 0 meant all.) A partial build's PDF
(`report.results.pdf`) is kept under its own name. A PDF with another name (`report_submitted_...pdf`) is a milestone: never
counted, never removed. `--setup` has the row ("Built PDFs kept per document").

## Kits (--kit, --kits, --install kit:SOURCE; v3.31.34 on)

A kit is a folder with a `.kit` (or `NAME.kit`) file that packs a pipeline: a LaTeX class or package, its Lua filter,
default metadata, a citation style. `--kit NAME[:MODE]` or `pdfmd-options: {kit: ...}` chooses one; its folder is on
TEXINPUTS (for Tectonic, -Zsearch-path, v3.32.6), so nothing is installed into TeX. `pdfmd --install kit:owner/repo`
fetches the kits of any repository (v3.32.7; nothing in it is run), `--kits` lists them. A kit may switch off pdfmd's own
margin, font or table-width defaults with `no-auto:` (v3.32.8), and a kind of universal markup with `markup-off:`
(v3.33.68). The README's Kits section is the full description.

pdfmd also reads `kit-format: 2`. Its `kind:` defaults to `template`. The
reader recognises `engine` and refuses the reserved `code`, `filter`, `theme`
and `gui` kinds. Optional `requires:`, `provides:` and `install:` mappings
and the `tier:` string are descriptive and appear in `--kits`. Unknown keys
produce a warning and are ignored in both manifest formats.

A format-2 template kit may declare `resources: [package/library, package/metadata, package/assets]`.
The entries are existing folders relative to the `.kit` file. An empty name, an
absolute path, a `..` component or a symlink that leaves the kit is an error.
Only the manifest can add these folders. Format 1 and engine cards treat the
key as unknown.

For bare names, pdfmd searches the report's folders first, then the kit folder,
then the resource folders in the order listed. This covers bibliographies, CSL
styles, named metadata and Lua filters, and package helpers. pdfmd refuses a
file whose resolved path leaves the folder where it was found. Pandoc also
gets the folders on its `--resource-path` for its own lookups, including images.
Those reads follow Pandoc's rules. A renderer-wide containment policy is
tracked under the future `--security` option (decision D126).

`pdfmd --kits NAME` lists the folders and notes duplicate bare names. It warns
if it cannot read a resource folder or check an entry and continues listing.
`pdfmd --doctor FILE` names the resource folder for files it discovers in kits
selected during metadata discovery. Its package lookup honours `--no-auto kpsewhich`.
Doctor and verbose builds report one `kit-resource-hidden` note per bare name when a report-local
file takes precedence over a declared kit resource, such as a package style or Lua filter.
The note names the winning report file, other report files hiding the resource, the kit copies
and the copy that `kpsewhich` finds. It includes dates and versions from `\ProvidesPackage` where known.
Remove or rename the named report files to use the kit resource. When a report
search path is a symbolic link to another named report file, the note names
the target to remove or rename.
Verbose builds and Doctor also report kit copies shadowed by earlier kit
files (`kit-resource-shadowed`) and shelves or entries the scan could not check
(`kit-resource-scan`). The notes name the order, file or access to change.
Normal builds keep the notes in the build record. `--mute` accepts these IDs.
The resource scan reads generated kit preambles in memory.
Attached and kept source carry selected resource files by their bare
names, so `--restore` puts them beside the document. Report-local files take
precedence, and the usual bibliography pruning still applies.
`--restore` refuses a file path that resolves outside the destination folder.

### Template kit dependencies

A format-1 or format-2 template kit can declare TeX package names in
`dependencies`. A key of the same name at the kit root pins that dependency for
all modes. The same key in a mode supplies that mode's pin. `pdfmd --kits NAME`
displays the dependencies and pins. A declaration selects the file TeX finds
when it loads the package.

```yaml
kit-format: 2
dependencies: [fakepkg]
fakepkg: 0.6.5
modes:
  advanced:
    fakepkg: 0.10.0
```

By default the dependency list is empty and packages have no pin. A pin key has
meaning only for a declared package. A dependency name cannot coincide with a
kit or mode key, such as `name`, `resources` or `options`.

For each declared `NAME`, pdfmd considers the kit's `NAME.sty` at its root or
in its declared `resources` and `carry` paths, including nested carried folders.
It also considers the report's search path, user directories named through
`TEXINPUTS` and the installed copy from `kpsewhich`. It compares the
`\ProvidesPackage` date first and then the
numeric version, so `0.10.0` is newer than `0.6.5` on the same date. Missing date
or version information sorts below known information in that comparison. The
installed copy wins a tie. Otherwise, tied copies keep search order. In a kit
stack the first kit declaring the dependency supplies its pin. All declaring
kits contribute copies.

The newest copy matching the pin wins. A copy without a version cannot satisfy
a pin. An optional `v` prefix is accepted in a pin. Quote a version such as
`"2.10"` to preserve its spelling when YAML would read it as a number.
If none matches, `kit-dependency-pin-missing` reports the requested
version and what was found, and pdfmd uses the best available copy. Selected
styles go on a build-cache search path before the ordinary TeX paths. Tectonic
gets the same directory through its search-path option. This lookup makes no
network requests. `--no-auto kpsewhich` skips installed-tree discovery.
`kit-dependency-unreadable` reports a selected style that cannot be read or
staged. `kit-style-max-bytes` caps each read for version inspection and staging
(default 1,048,576 bytes). A capped file has an unknown version. When a selected
kit copy cannot be read or staged, both TeX search paths include its original directory. `auxiliary-read-limit` names the
effective limit and how to raise it. Doctor and verbose builds
use `kit-resource-hidden` when the resolver chooses a report-local copy over
other candidates.

### Engine cards and package discovery

An engine card declares a program on PATH and an argument list with input and
output path placeholders. The adapter starts it directly. Separate writers and
batch workers use the same card search path as the main process, before document
tool pins add directories. The card's timeout
is a positive number of seconds. If omitted, the default is 300 seconds.
Set `engine-card-timeout` under `options:` in the global config to change
that default. A document, its metadata or a folder can lower that limit
with `engine-card-timeout` in its options, never raise it above the configured one.
`pdfmd --install kit:SOURCE` runs nothing. When it installs an engine card, the
`kit-code` note prints the whole command the card runs, and its version command,
which `--doctor` runs for every installed card. `pdfmd --kits NAME` shows both again.

For a package found by `kpsewhich`, pdfmd checks beside its `.sty`, then in `pdfmd/`, then in `.pdfmd/`.
The first folder with a kit wins. Within it, pdfmd uses `.kit` if present, otherwise the first `*.kit` in filename order.
Paths such as `lua:` and `defaults:` are relative to the folder containing the kit
file. Bare names in a kit with `resources:` follow the search order above.

For package helpers, pdfmd checks sidecars in order, starting with `<package>-pdfmd.yaml` beside the `.sty`, then
`pdfmd/<package>-pdfmd.yaml`, `pdfmd/pdfmd.yaml`, `.pdfmd/<package>-pdfmd.yaml`, then `.pdfmd/pdfmd.yaml`.
A package can fold `latex-keys`, `picture-cache`, `draft-skip`, `office` and `lua` into its kit by naming the package
with `package:`. A standalone sidecar takes precedence for package helper lookup. `pdfmd --kits PACKAGE` shows the
chosen kit and helper source, warns about kits shadowed in other folders and reports when a sidecar supersedes the kit's helper blocks.
Values for `latex-keys` follow the build’s metadata layers. From weakest to strongest,
pdfmd reads the ordered metadata files (including kit and inherited folder metadata),
the document, Pandoc defaults’ `metadata:`, and command-line `-M` values. Package
values enter the LaTeX macro as raw TeX under the same trust rule as
`header-includes`. Escape special characters
such as `\&` and `\%` in any layer. A winning null or empty string suppresses
the lower layer's definition.

Raw HTML `<img src=... width=...>` stays opt-in for LaTeX, Typst and Word: these writers drop it by default,
with one WARN per build. Use `--raw` or `pdfmd-options: {raw: {tex: [html], typst: [html], office: [html]}}`
to carry it through Pandoc's HTML reader (local and remote sources, with or without width).

When a remote Markdown image cannot be fetched, pdfmd removes its image reference before the writer runs,
leaves the description as text and warns with the URL. This includes SVG and PNG: a missing download cannot
make the LaTeX engine try a missing converted file. `--no-auto remoteimages` disables this handling.

Plain `--doctor` checks discovery and reports the engine order. Run `pdfmd --doctor --deep` to test-compile
a page with each engine and check whether the installed engines can actually build.

The Tool locations section of `--setup` also works for a folder. The keys `pandoc-path`, `typst-path`, `chrome-path`,
`tesseract-path`, `soffice-path`, `dot-path`, `mmdc-path`, `poppler-path`, `ghostscript-path` and `mutool-path`
are also `pdfmd-options` keys and flags (for example `--pandoc-path PATH`). Flags have priority over document, metadata,
folder, per-install and user defaults. In project files, use a bare program name from PATH.
Selecting a Lua reader from project settings requires the tool-paths permission even for a bare Lua filename.

To use a path, put it in the user config or pass it on the command line. A path may name a program file or its directory
(the directory holding the Poppler programs for `poppler-path`). Relative paths, `~` and environment variables work.
An ignored project path emits `document-tool-path`. Permit project paths with
`--allow-document-limits tool-paths` for one run, set `allow-document-tool-paths: true` under `options:` in the user
config, or use `pdfmd --trust DIR` for the resolved folder holding the document and its settings. The permission is off
by default. Ebook input uses its source folder's pins during unpacking and conversion. A Typst pin can name a renamed
executable. `pdfmd --doctor FILE` shows the source of an effective pin. `tool-pin-missing` names the setting and flag
when a selected location holds no usable tool. On Windows, if PATH lookup returns a file without a runnable
suffix, pdfmd reports `tool-path-unusable` once and looks for an executable in PATH order.

### Engine card authoring

Give the card a folder with a `.kit` manifest in format 2 and set `kind: engine`.
Use a single engine word for `name`. Register the folder in the global
config's `kits:` list or put it inside the `kits/` folder beside that
config. During card discovery, a linked manifest must resolve within its
card folder. pdfmd also registers its bundled cards. A document or folder may
select a registered engine. A kit discovered beside a document cannot
register an engine.

Use the name in the existing PDF engine list, for example
`pdfmd report.md -e example-convert` or `-e typst,example-convert`.
`pdf-engine` or `engine` in front matter, a metadata file or the config
accepts the same names. A named list tries its entries in order. An
unavailable entry gives a note when another can run, or an error if none
can. Names ending in `.exe` are matched literally when a card has that name.
Built-in engine words and their `.exe` spellings are reserved in both PDF
engine lists and other output converter lists.
A card whose program is missing from PATH is “not installed”.

The optional `version`, `description` and `tier` describe the kit.
`--kits` shows the `requires`, `provides` and `install` mappings.
Set `install.hint` to one line of instructions to show when a named card's
program is missing.

```yaml
kit-format: 2
kind: engine
name: example-convert
description: A sample DOCX-to-PDF converter
tier: local
engine:
  program:
    name: example-convert
    version-probe: [--version]
    version-regex: 'example-convert ([0-9.]+)'
  command: [convert, '{in}', '{out}']
  takes: [docx]
  gives: [pdf]
  errors:
    - exit: 3
      action: stop
      message: a character or picture could not be drawn
    - stderr: '^Cannot open'
      action: next
  retryable: [7]
  timeout: 60
  rank: 20
  after: soffice
```

- `program` can be the executable name on PATH or a mapping like the example.
  If you supply a version probe, give its argument list and a regular expression.
  The adapter reads the first capture group, or the full match if there are no
  groups. The executable must be on PATH even when no probe is supplied.
- `command` is a list of arguments after the executable. Use `{in}` and
  `{out}` for the two file paths. The adapter passes the arguments directly
  to the program and never runs a shell. `takes` and `gives` each accept a
  format name or a list of names. A PDF engine card takes `docx` from the
  Pandoc bridge and gives `pdf`. If `gives` omits `pdf`, `--kits` and
  `--doctor` show a converter card. The PDF engine list refuses its name
  and says which formats it converts.
- `errors` is optional. On a non-zero exit, the first rule that matches an
  exact exit status or a regular expression on stderr supplies the action.
  Long stderr is matched in two separate excerpts, the first and last 64 KiB
  each. Shorter stderr is matched in full. Set a positive integer in the user
  config's `options.engine-error-scan-kib` or in `--setup` to change each
  excerpt's size. The full text remains available for diagnostics.
  A rule can include a one-line `message` to explain the error. Rules are
  tested in order. The first matching rule takes precedence over `retryable`.
- `retryable` is optional and takes a list of non-zero integer exit statuses.
  If no error rule matches, a declared status permits the next converter.
  Other failures, including a timeout or missing output, stop the build.
- `timeout` is optional. Use positive seconds, or omit it to use the
  `engine-card-timeout` setting.
- An engine card must be named in the output's list before it can convert.
  Doctor and the kit listing show other cards at the end, ordered by
  ascending `rank` and then by name. Cards already named stay in the
  selected order. The bundled PDF pilot retains its established automatic
  position after LibreOffice using its `after` hint.
- `--doctor` and `--doctor --json` show unavailable card programs. With
  configuration enabled, they announce each newly registered, unnamed card
  once and save the marker in pdfmd's configuration directory.

Run `pdfmd --kits ./example-convert/.kit` to validate the manifest. The
bundled `wordcraft-cli` card uses the DOCX bridge after LibreOffice in the
automatic order. A build that uses it prints a note identifying it as an
alpha engine.

## Licence

pdfmd is available under your choice of the MIT License or the Apache License 2.0. The licence texts are in
`LICENSE-MIT` and `LICENSE-APACHE` in the source distribution. Vendored components carry their own licences.

### Bundled third-party files

Eisvogel 3.5.1 is distributed under the BSD 3-Clause License. The [full licence and
copyright notice](../lib/pdfmd_config/templates/EISVOGEL-LICENSE) is shipped as
`pdfmd_config/templates/EISVOGEL-LICENSE` along with the template and its provenance.

The page of `pdfmd --serve` carries CodeMirror 6 (MIT) and Mozilla's pdf.js (Apache License 2.0; it
shows a PDF and writes the marks in it). Their notices are `LICENSES.txt` in `pdfmd_web/vendor/cm/` and
`pdfmd_web/vendor/pdfjs/`.
