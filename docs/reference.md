# pdfmd reference

Convert Markdown documents to PDF (or other formats) with Pandoc.

`pdfmd --doc generated` opens this version's generated reference index with offline links to its pages.
Use `pdfmd --doc generated/options` for command-line flags, or choose
`generated/settings`, `generated/help-topics`, `generated/diagnostics`,
`generated/install` or `generated/gaps` from the `--doc` list. These pages are available from a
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

An office document (.docx, .doc, .docm, .odt, .ott, .rtf, .pptx, .ppt,
.odp, .xlsx, .xls, .ods) targeting PDF (or a format derived from a PDF,
such as PNG or cropped output) is a third special case, as of v3.2.0:
it converts straight to PDF via headless LibreOffice (`soffice --convert-to
pdf`), with no Pandoc involved, preserving the original document's layout.
Disabling that direct PDF path with `--no-auto officedirect` or passing
`--from` for a PDF target is refused.

For non-PDF targets (`-o report.html`, `--to epub`, `-t markdown`, `-t
latex`, `-t typst`, and every other Pandoc target), `.docx`, `.docm`,
`.doc`, `.odt`, `.ott` and `.rtf` inputs are read and cleaned by Pandoc in a scratch folder (with their
embedded pictures) and then run through the normal build
(v3.36.98). Text stays text: nothing written in the file becomes a
setting, a command, a raw block or pdfmd's own syntax; comments
(`office-comments-left-out` when a Word file carries any) and
deleted text of tracked changes are left out, insertions are kept; only `title`,
`subtitle`, `author`, `date` and `abstract` metadata carry over; a
single top heading stays a heading; pictures are embedded where the
target supports it or copied into `media/` beside the output, under a
name that holds a part of the picture's hash, so that two Word files
never share one; and the file's own format (`report.docx -o
copy.docx`) is refused. Project `metadata.yaml`, reference documents
and user configuration apply as to a Markdown file in that folder, and
`-b` takes such files by name (`-b *.docx`); a folder gives its `.md`
files only, as before.

An old `.doc` becomes a `.docx` in the scratch folder first, so it needs
LibreOffice and takes a second or two longer (v3.36.100). A `.doc` that is
really Rich Text is read as that; one that is no Word file is refused.

A Word, OpenDocument or Rich Text file into `.docx`, `.odt`, `.rtf`,
`.doc` or `.fodt` is written by LibreOffice alone, which keeps fonts,
colours and page layout (v3.36.101). Pandoc does it, with a warning
(`office-look-lost`), when LibreOffice is missing or when an option of the
command line shapes the document (`--toc`, `-V`, `--css` ...).
`--converter odt=pandoc`, `converters:` in the settings, `-e pandoc` and
`--no-auto officedirect` ask for Pandoc.

To open a Word (`.docx`, `.docm`, `.doc`), OpenDocument (`.odt`, `.ott`)
or Rich Text (`.rtf`) document as an editable pdfmd project folder instead
of converting it once, run `pdfmd --import FILE` (or `-o DIR`, v3.36.186).
It creates `NAME/` beside the file (refusing symbolic links and non-empty
folders), extracts `NAME.md` with Word comments and tracked changes kept
(`--track-changes=all`), saves embedded pictures in `media/`, keeps the
original `.docx`/`.odt` (or LibreOffice-converted `.doc`, never a
macro-enabled `.docm`) as `reference.docx` / `reference.odt`, and writes a
`metadata.yaml` setting `pdf-engine: soffice` so builds preview through
DOCX and LibreOffice.

An office file can link to a picture on a disk or in the web instead of
holding it. Such a picture is left out of every format, PDF too, and the
run names it (`office-links-left-out`), because a file from somebody else
could name any picture of your computer. `--include-linked` takes it in
for one run, `options.include-linked: true` in your own config for every
run (a project cannot set it), and Colophon's Convert has a button for it.
LibreOffice (PDF and office formats) then loads whatever the file names,
and in `.docx`, `.odt`, `.doc` and `.fodt` it stays a link. For the other
formats pdfmd takes in pictures only, and names those that it cannot find
(`office-linked-missing`). For a PDF or an office format LibreOffice does
not say what it cannot find.
Other office formats (`.pptx`, `.ppt`, `.odp`, `.xlsx`, `.xls`, `.ods`)
remain direct-PDF-only via LibreOffice.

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
| `--pandoc-dir` | Pandoc executable (overrides `tools-dir`; earlier `pypandoc_binary` copies under it remain readable) | `bin` |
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

For Python extras, set `--python-dir` or a more specific `--pikepdf-dir`,
`--batchocr-dir`, `--tui-dir`, `--translit-dir` or `--math-dir`. Each holds
a subfolder per Python version, such as `3.14`. With only `data-dir` set this
is `python/3.14` under the root. With a destination set, pip uses `--target`
directly. Without one it uses the active Python environment, falling back to
pdfmd's versioned folder when the system manages that Python (PEP 668).
The active Python environment retains priority when importing packages.

Every program pdfmd downloads (Pandoc, Typst, Tectonic, D2, resvg, node,
Calibre and Windows Ghostscript) requires a valid SHA-256 checksum from its
release source; without one (offline, GitHub's hourly rate limit or a release
without a digest), Pandoc, Typst and Tectonic fall back to their pinned release
and SHA-256 (`install-pinned-release`, keeping an equal or newer copy already
installed in pdfmd's own folder), and any unpinned program stops with
`install-no-checksum` and downloads nothing. Single-binary extraction enforces `install-max-mb` (default 512 MB, `0` for no
limit, machine setup only) against oversized or deceptive archives, multi-file
program folder extraction (such as MinGit on Windows via `--install git`)
enforces `install-tree-max-mb` (default 512 MB) and `install-tree-max-files`
(default 10000, both machine setup only). It replaces only a folder that pdfmd
made itself: a `git` folder of yours in `tools-dir` stays as it is and nothing is
downloaded. Unpacked executables are checked
with `--version` under `install-probe-timeout` (default 60 s, `0` for no limit,
machine setup only) before replacing an existing copy. Checked downloads for
Pandoc, Git (Windows MinGit), Typst and Tectonic share `fetch_program()` and
cache unfinished parts under `<cache>/downloads/<SHA>.part` with HTTP `Range` /
`If-Range` resumption, per-file locking and stale-part expiry (`install-part-days`
default 7, `install-chunk-kib` default 64, `install-read-timeout` default 120;
all machine setup only). A stop at any point keeps what has arrived for the next
try. Beside a program of one file stands a mark with its checksum
(`.pandoc.pdfmd-program`): Colophon's downloads never replace a program that you
put into the tools folder yourself. The shared catalogue of
programs and pinned releases lives in `lib/pdfmd_install/programs.json`. On
macOS, `pdfmd` checks `xcode-select -p` before calling `/usr/bin/git` or
`xcrun` so probes never trigger Apple's Command Line Tools popup, and
`--install git` runs `xcode-select --install` only after confirmation or
`--yes` when the tools are missing.

When a managed asset is missing from the chosen folder, pdfmd also checks
its original default location. The first such hit gives `install-dir-fallback`.
Nothing is moved. Installs, refreshes and removals target the current folder.
Explicit tool pins, tools already on PATH and local style files keep their priority.

Run `pdfmd --install` to list destinations or `pdfmd --install typst --dry-run` to
preview one. Install destinations are always shown as absolute paths, even without
`--full-paths`. Installation creates missing folders and reports `install-dir-unwritable`
if a chosen destination fails the write check.

`--install core` (also `core:typst`, `full`) installs Pandoc, Typst and `fonts:core` for about 53 to 77 MB.
`--install core:tex` (also `cortex`) installs Pandoc, Tectonic and the same fonts for about 49 to 77 MB.
The fonts are STIX Two, Monaspace Neon, Noto Serif and symbols (about 8 MB). Tectonic fetches the TeX files a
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

An `.mdz` is found as well (v3.36.121), where no Markdown file answers. Bare `pdfmd` in a
folder without Markdown files builds its `.mdz`; several are ranked by their names and
then by age, as above, and `--no-auto priority` stops with the list. `pdfmd report` takes
report.mdz when no Markdown file is called exactly report.md; for an archive only the exact
name counts, in any case, never a guess. An `AUTO MDZ` line says what a bare run took.

## Output formats

Default is PDF. Ask for something else with --to FORMAT (any Pandoc
writer name: html, latex/tex, typst, plain/txt, docx, ...), or just give
-o/--out a recognized extension (single-file/report modes only -- batch's
-o is a directory) -- `-o notes.html` needs no separate --to. Without --to,
an output ending that neither pdfmd nor Pandoc knows is an error naming the
nearest known one instead of falling back to HTML. An explicit
--to always wins over the filename and accepts any output ending (including
`-t pdf` and custom Lua writers). A PDF engine (-e/--engine, or the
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
When a Typst error's failing line matches a unique place in the document, its parts, report chapters, embedded notes or
included files, pdfmd names that file and line instead of Pandoc's temporary `.typ` file (keeping Typst's original
message in the full build record); ambiguous or unmapped errors keep Typst's own words.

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

An `.mdz` as input (v3.36.0): a ZIP of a whole project, after MDZip's specification 1.2.2. One at a time, not with `-b`
or `-r`. It is unpacked into a scratch folder and its first file is built as any file is, to `project.pdf` beside the archive.

- The first file: `entryPoint` of `manifest.json`; else `index.md` at the top; else the only Markdown file there, with
  README, AGENTS, LICENSE, CHANGELOG and CONTRIBUTING set aside; else pdfmd lists them and stops. `--entry NAME` names one.
  In an archive that pdfmd wrote the main document it recorded comes first, unless another program has named another
  `entryPoint` since. Colophon goes by the same rules.
- From the manifest, as the lowest layer of metadata: `title`, `author.name`, `language`, `description`, `keywords`, and
  mdzip-pandoc's `pandoc: {bibliography, csl, referenceDoc}` for files in the archive. The project's own metadata wins.
- The flavour is `mdzip`, unless the manifest has a `pdfmd` field or the project names a flavour.
- Not run without trust (v3.36.9; also in `pdfmd/used/` and `pdfmd/tex/` since v3.36.21, and in a packed kit): Lua filters and readers, Word profiles, `.qmd` entries, and files that a tool of the
  build would run by itself (`.latexmkrc`, `.puppeteerrc*`, `puppeteer.config.*`, `.git/config` and hooks (v3.36.16), Windows programs
  and scripts), which are left out of the
  build. Archives saved locally by pdfmd (`mdz-saved.txt`, checked by SHA-256 and never by `manifest.json`) run without
  prompting unless marked by the OS (`com.apple.quarantine` on macOS, `Zone.Identifier` with `ZoneId >= 3` on Windows).
  A foreign archive with code prompts on an interactive terminal (`[y] once / [a] always for this file / [n] no`, remembering
  exact code hashes per file path in `trusted-mdz.json`). The question names every file that the archive's texts, settings and
  kits name as a filter or profile, whatever its ending (v3.36.39), and the answer is for the files it showed, as they were: any
  other code of the archive stays held, a filter embedded in a text too (`--trust-embedded` runs all). Without a terminal or with `PDFMD_NO_PROMPT`, code stays held and
  the message names `--trust-embedded`. A lasting permission for tool paths and a trusted folder do not count for an archive.
  A yes, for once or always, is for the code files that were shown (v3.36.43): the archive still names no program by its path and no file
  outside of it, a filter, reader or Word profile outside of it runs only when your own settings name it (`mdz-code-outside`, v3.36.44), git is not asked about a repository in it, and "always" for a `.qmd` lasts as long as the whole archive stays the same.
  `--trust-embedded` and `--allow-document-limits tool-paths` allow more.
  Such an archive is built from the files that came in it. A picture, a table, a style, a setting, raw HTML or raw LaTeX that names another file of this computer
  is left out, and the run names it (`mdz-outside-file`): put the file into the archive, or unpack it and build there. What your own settings name is still used, and so is a kit that you have installed, and
  `--trust-embedded` ends the rule too.
- LaTeX that came in such an archive waits for the same yes as its filters (v3.36.166), and so do Typst and groff, since all three can read files of this computer. Until then what is known to be harmless still counts:
  formulas, `\ce`, `\SI`, text, spacing, page breaks, tables and boxes, pictures of the archive, well-known packages, and macros that the document makes of these. Everything
  else is left out, in the text, in formulas, in settings (`header-includes`, `geometry`, fonts …), in preambles and templates, and of a packed kit: TikZ drawings, `\input`,
  packages that came along, the commands of the kit. The result says "[LaTeX left out]" in that place, and the run names it (`mdz-latex-held`). TeX takes no class, package or Lua file of the archive either. An archive whose first
  file is a `.tex` is not built. The question names these files with the filters, one yes covers both, and a changed command is asked about again, other words in the text are not.
  After a yes, LaTeX can read files of this computer, so give it only when you trust who sent the archive. What you saved here yourself is built as ever. Tectonic and MiKTeX look for files beside the document whatever
  they are told: with a `.sty`, `.cls` or `.lua` there they do not start before the yes.
- `--list`, `--check` and `--unpack` (to `project/` or `-o FOLDER`, never over a folder with something in it) write no document.
  For third-party archives, `--unpack` writes every file, the code too; for pdfmd-written archives, it skips the `pdfmd/`
  sidecar folder and any generated table-of-contents file whose SHA-256 still matches `pdfmd.generated` (if edited, it is
  unpacked).
- Writing an `.mdz` (v3.36.7): `pdfmd report.md -o report.mdz` or `pdfmd report.md --to mdz` (also in multi-target runs such as
  `--to pdf,mdz`) packs the project folder byte-for-byte (including `.pdfmd/` and `.backups/*.hst`), skips `.DS_Store`,
  `Thumbs.db`, `desktop.ini`, `.git/`, `node_modules/`, `__pycache__/`, LaTeX leftovers and the target `.mdz` itself, stores
  already-compressed media/archives uncompressed (`ZIP_STORED`), resolves symlinks (recording targets in `pdfmd.symlinks` and
  warning with `mdz-dead-link` on broken links), lifts the root up to two levels for referenced sibling folders (`bundle_reach`),
  generates `index.md` (or `contents.md`) for multi-part projects and non-Markdown main files, and keeps host/ancestor settings
  in `pdfmd/above/`, external bibliography/CSL/reference-doc files in `pdfmd/used/`, and requested personal TeX packages in
  `pdfmd/tex/`. Writes go to a sibling `.part` temp file, are read back and verified, preserve extended attributes on macOS
  (written before restoring file mode; `mdz-save-quarantine` warns if `com.apple.quarantine` cannot be restored, and conflict copies keep the opened archive's marks)
  (such as Finder tags and `com.apple.quarantine`), then replace the destination atomically.
- The manifest of a new `.mdz` names the program (`producer`) and has a title: that of the metadata, else the text's first
  heading, else the file's name (none for an empty text). A copy of an opened `.mdz` (Save as, Save for Sharing, `--to mdz`,
  `--share`) keeps what its manifest says: `mode`, `author`, `version`, `license`, `created` and the fields that pdfmd doesn't
  know. Only `producer` is new in each copy, and `cover` goes when its file stays out.
- A folder that is a symbolic link goes in with its files, as if they lay there. One that leads back to a folder it lies in is
  left out (`mdz-link-loop`). A Markdown file that is not UTF-8 goes in as it is, and `mdz-not-utf8` names it.
- On read of a pdfmd-written archive, `pdfmd/above/global.yaml` and `pdfmd/above/<N>/` layer beneath the project's own `.pdfmd/`,
  `pdfmd/used/` resolves `pandoc` entries, `pdfmd/tex/` is appended to `TEXINPUTS` after the project folder, and `pdfmd.main` is
  built unless `--entry` is given.
- Saving back into an `.mdz` (v3.36.10): `pdfmd_mdz.save` unpacks into an empty working folder with sibling
  `.<name>.mdz-record.json` and `.<name>.mdz-preserved.zip` sidecars (never inside the folder), writes edits back byte-for-byte
  (keeping `manifest.json`, `pdfmd/` sidecar entries, unmodified generated TOCs and OS-refused names), merges manifest updates
  recursively while keeping unknown fields, skips new junk (what a new `.mdz` leaves out too; build history and backups go in,
  v3.36.15) while keeping previously tracked files, keeps the folder at closing when it holds a git repository (`mdz-git-kept`), handles existing symlinks via
  `keep` (`mdz-save-symlinks`), `remove` or `regular`, and detects external edits by SHA-256 to write a sibling conflict copy
  (`mdz-save-conflict`). An archive that was foreign when it was opened stays foreign when it is saved here (v3.36.14): only
  that the person edits it is remembered (`mdz-edited.txt`, by its SHA-256), never that its code may run.
  What a run packs again out of a foreign archive (`--to mdz`, `--share`) stays foreign too, and a `.qmd` in the working folder of an
  archive whose code is held is not run (v3.36.17).
- Save for sharing (v3.36.8): `pdfmd report.md --share [shared.mdz]` writes a shared `.mdz` omitting default-excluded paths
  (`options.mdz-share-exclude`, defaulting to `.backups`, `*.hst`, `*.bak`, `.claude`, `.gemini`, `.cursor`, `.codex`,
  `.windsurf`, `.aider`, `.aider*`, `CLAUDE.md`, `GEMINI.md`, `AGENTS.md`). `--share-list` (with optional `--json`) prints
  the row table (`pictures`, `./` for the files beside the document, project folders, `outside:...`, `package:...` with licence lines, `history`, `backups`,
  `newest-pdf`, `parts`, `comments`), sizes, total bytes and `mdz-share-used-excluded` warnings without writing an archive;
  a folder's row names in `left_out` those of its `files` that stay out (v3.36.22), and `./` in `always` the document itself, which
  cannot be left out (v3.36.25). A page of contents that only the copy has (`index.md` for a document with parts) is a file of `./` too, named in
  `made`; it never takes the name of a file that is left out (v3.36.28). `parts` counts what goes in, with `left_out`, and a folder of
  parts has a row of its own when something in it is chosen otherwise. `.backups/` has no row of its own: its files are those of `history` and `backups`, and
  `--share-with .backups` means both.
  `--share-with NAME` and `--share-without NAME` toggle rows, folders, individual files, outside files, packages or modes
  (`pictures=used`, `parts=joined`). A folder or file whose name is one of these words is chosen as `outside/` or `./pictures=used`,
  as the rows show it. A folder, `history` or `backups` that is named ends what was remembered of single files in it, and a file named in the same
  command counts on top of its folder (v3.36.28). `--share-whole` starts from everything instead, for a copy of your own (v3.36.54): it holds
  what `-o FILE.mdz` writes, history, backups, assistant folders and the remembered choices included, `--share-without backups` or
  `--share-with pictures=used` leaves something out, and nothing is built as a check. `--share-keep` saves only differences from defaults under `share:` in `.pdfmd/config.yaml`
  and changes no other line of it; a file that cannot be read, refers to itself or is read-only stays as it is, and `mdz-share-not-kept` says why (v3.36.24, v3.36.27); the copy is made.
  **The kit goes along** (v3.36.161): when the document's kit lies outside its folder, the copy has it in `pdfmd/kits/NAME/` (row `kit:NAME`, `in` at
  first; `--share-without kit:NAME` leaves it out) with the licence and notice files above it in its repository (`pdfmd/licences/NAME/`) and the packages
  of your TeX tree that it loads (`pdfmd/tex/`). `mdz-share-kit` says what went in. Of a kit in a git repository the tracked files go in, without
  those marked `export-ignore` in `.gitattributes`; of one that `--install` fetched, all of its folder; of any other, the files that the `.kit` names.
  `mdz-share-kit-state` names changes that are not committed, files that git does not track (they stay out) and files that hold the path of your home
  folder. `-o FILE.mdz` and `--share-whole` only name the kit.
  The archived `.pdfmd/config.yaml` always strips `share:` (and is omitted if `share:` was its only key). A settings file in the
  project (`.pdfmd/config.yaml`, `.pdfmd/metadata.yaml`, `metadata.yaml`, `metadata.yml`, or a named metadata file) that cannot be
  read (invalid YAML, duplicate keys, not UTF-8, not a mapping, or unreadable) is left out of the shared copy with `mdz-share-settings-unreadable`
  unless explicitly requested with `--share-with`; metadata files that Pandoc reads (unknown tags such as `!expr`, multiple YAML documents) stay in,
  and the isolated build check names any file left out of both builds. An unreadable ancestor `.pdfmd/config.yaml` beside a valid ancestor metadata file is also skipped. After writing and
  read-back verification, pdfmd runs an isolated build check with empty scratch `XDG_*`, `PDFMD_CONFIG`, `PDFMD_KITS_DIR`,
  `TEXMFHOME` and `PANDOC_DATA_DIR`, and without your `TEXINPUTS`, `BIBINPUTS` and `BSTINPUTS` (v3.36.23), comparing page count
  and normalised text via `pypdf` (or `pdftotext`); mismatches or failures emit `mdz-share-check-failed`, with the reason (for a text, the first place where the two differ, v3.36.167), and
  exit 1 while leaving the `.mdz` on disk for inspection. It is compared with a build of the same bytes in a scratch folder,
  whatever was saved meanwhile, so the project is only read (v3.36.26); the PDF beside the document stands in for that build only
  when it is newer than every file of the copy and no code goes in. The check also fails, naming it, when the copy lacks a picture
  or another file that the document's build found, or a file that pdfmd's collection missed and a build says is not there although it
  lies where the document names it (v3.36.29). When both builds match but lost the same (such as an engine fallback, a missing
  picture, or dropped LaTeX reported by `office-latex-unsupported`, `*-unsupported` or `raw-latex-left-out`), the check line names
  what both builds lost (v3.36.59), except a default font of pdfmd's that this computer lacks (v3.36.73). A file outside the project that a macro asks for without a word when it is missing
  (`\IfFileExists`) is not noticed. It never runs code that is not allowed to run: of the files that a build runs
  (`code` in `--share-list --json`, `mdz-share-code` after writing) only those run in the copy that the document's own build ran
  just before, by its record (`code` in the JSON build result). The others, held in an opened archive, switched off in your settings
  or used by nothing, are named in the result as not part of the check; so is code that another file loads itself (`dofile`), which no build reports.
  Programs that settings name by their path start only with the permission `allow-document-tool-paths`, or when every settings file of the copy lies in a folder that you trust (v3.36.29).
  A package that came in the opened archive goes in again unless you leave it out, and a package that the build uses and that
  stays out is named like any other used file.
- A kit that came in the archive (v3.36.161) is used when you have none of its name; its filters run only after you allow them, and until then the run says
  that tables and other parts may look different. Its defaults stand above the sender's own global metadata, as at the sender's (v3.36.167). When you have the kit, yours is used, nothing of the packed one is asked about, and `mdz-kit-own` says so if the two are
  not the same. `--mdz-kits packed` uses the packed one for a run, `mdz-kits: packed` in the `options:` of your user config for every archive (it counts nowhere else).
- `--mdz-lenient` opens an archive whose manifest cannot be read, as if it had none, and leaves out files whose names are not
  allowed (`..`, a slash at the start, `\ : * ? " < > |`, the same name twice). Each is named. Links in the archive are never
  followed; a name that this system cannot hold stays inside and is named.
- Limits, in the user's own config or `--setup`, 0 for none: `mdz-max-files` 100000 (the folders that the names make are counted by themselves, up to the same number), `mdz-max-file-mb` 1024,
  `mdz-max-total-mb` 4096, `mdz-max-ratio` 1000 for files over `mdz-ratio-from-mb` 1, `mdz-max-manifest-mb` 16.
- An HTML page is self-contained. LaTeX, Typst and Markdown output names pictures that stay in the archive (a NOTE says so).
- `--history`, `--watch`, `--split`, `--edit` and other commands that write into a document ask for it to be unpacked first.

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
gets `Monaspace Neon` for it (falling back to `JetBrains Mono` with a
`mono-font-fallback` note, or `Menlo` / another installed monospace font
with a warning). On LaTeX engines, whenever the code font is Monaspace Neon
(by default or named explicitly) and neither the document, its metadata files,
a kit nor `-V` sets `monofontoptions:`, pdfmd adds `Scale=0.87` and
`StylisticSet={1,2,3,6,9}` so bold keywords keep the same column width as
regular text and programming ligatures work; when JetBrains Mono is also
installed (and per-character Unicode fallback is active), box-drawing
characters (`U+2500`--`U+257F`) in code are taken from JetBrains Mono at
`Scale=0.899` so vertical lines touch without gaps at the exact same column
width. On Typst, pdfmd passes
`codefont` from the document's `monofont:` or the default (first in the
list, before any per-script fallback families) unless `codefont:` is set
itself, and adds `#show raw: set text(stylistic-set: (1, 2, 3, 6, 9))`
when the code font is Monaspace Neon and the installed Typst accepts a list
there; an old Pandoc (3.1.3) ignores `codefont`.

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
font of the text beside them). Scripts whose letters join or change places
(Bangla, Hindi, Tamil, Khmer ...) are shaped by HarfBuzz in lualatex, as
xelatex always does, in a main, sans or code font of your own too. How much changes is `pdfmd-options: {fallback: MODE}`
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
Monaspace Neon, JetBrains Mono, Noto and Amiri for most scripts, CJK, DejaVu, colour emoji),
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
build still completes) unless --trust-embedded, which also runs the code and the LaTeX that came in an `.mdz`. Not carried: the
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
every picture it drew, and the manifest records which is which: a JPEG by its
bytes, a PDF figure by what it draws, any other by its size. Where several
pictures have one size, that does not say which is which, so their files are
stored as well (v3.35.225; before, one could come back under another's name);
with `bundle: false` an `attachment-pictures` note names them. The attachment skips image paths outside its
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
.tex draws included), so a restored report builds again. Since v3.35.226 LaTeX,
Tectonic and Typst are asked which files they opened, so a picture that a macro
places (`\fig{one}` for `figs/one.pdf`) and a table that a macro reads by itself
come along too; a picture that the PDF cannot give back is stored as a file. What
lies outside the document's folder is named in the `attachment-outside` note. The
other engines have no such list: there, only what the text names is found. `bundle: false` /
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
which names the file, the line and the mistake and makes `--strict` fail. A value that begins with braces
(`title: {{title}}`) is such a mistake: it needs quotes.
Pandoc also refuses a block that gives one key twice. Where Pandoc does not get the block (a part, a later
chapter, an embedded note, a build without Pandoc, `--embed-metadata`) the last one counts, and the warning
`front-matter-duplicate` names the key and both lines; `config-duplicate` does so for pdfmd's settings files.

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

#### MDZip

`--flavour mdzip` (v3.36.0) is Pandoc's Markdown with the habits of CommonMark, which MDZip's tools read: a list, a heading or a
quotation may follow a paragraph without an empty line, bare addresses are links, `:name:` is an emoji, headings have
GitHub's anchors, and callouts work. An `.mdz` that pdfmd did not write is read so.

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
`pdfmd --setup pdf-engine=xelatex` changes a setting at once (v3.36.164), and
`pdfmd --setup` edits the file from a menu (v3.23.6; v3.27.0: every flag and every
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
- `backup.keep` caps source snapshots. Negative values and `all` request unlimited retention. A version with a name stays whatever the limit is and is not counted.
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

Colophon's studio says in its status bar when GitHub has a page for a newer version, and links to it; nothing is fetched or
installed. It asks GitHub (`GET /api/update`) when a window opens, and after an answer not again for `version-check-cache-hours`. This is on;
"Say when there is a newer version" in its settings turns it off. `version-check` concerns `--version` only.

### JSON build result

Run `pdfmd --help agent` for a short guide to unattended builds and reading the receipt.

Run `pdfmd --api POST /api/build '{"file":"report.md","engine":"inkmd"}'`
from the project folder for a PDF build. The file must exist inside the project.
The engine is optional. The command runs a normal build with prompts disabled,
so use it only with sources you trust. It is available through the CLI only.
Success returns `{"ok":true,"result":...}` with the full `--json` receipt,
including `result.api`, and `keeps`, what the document's history keeps of it. Failure returns `ok: false` and `error` with exit 1.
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
| `code` | The code that the build ran: `kind` (`filter`, `reader` for a Lua reader, or `quarto`), `path` and `sha256` of each file. A filter that was refused or switched off is not listed, nor what a filter loads itself or what a tool finds without pdfmd (v3.36.26). |
| `defaults` | Entries with `name` and `value`, such as the default margin or font. Ignore names you do not recognise. |
| `warnings` | Diagnostic entries with `id`, `message`, `source` and `line`. Unknown paths and line numbers are null; `id` is never null. Warnings are informational in this record. The existing `--strict` option still applies its own failure rules during the build. |
| `notes` | Distinct informational diagnostics with `id` and `text`, including notes suppressed on the console. |
| `auto` | Distinct automatic decision kinds from the discovery summary, in encounter order. |
| `cache_hits` | Counts by cache kind for reused auxiliary labels, table measurements, CSL and kit lookups when recorded. |
| `attachments` | Successful PDF source attachments with destination `path`, embedded file `count`, `source_lines`, `extra_files` and `extra_bytes`. |
| `degraded` | Entries with `id` and `message` when pdfmd detected a worse result. Treat a new ID as degradation too. |
| `error` | Null when the command succeeded. A failure gives `id`, `message`, `fix` and `summary`. The fix is null when pdfmd has no separate command to suggest. The summary is one sentence of the message for a status line, without the folders of the inputs, for example `Undefined control sequence: \foo`. |
| `notice` | What is worth a look in a build that made its output, or null. Set when another engine made it because the first one failed (not when the first one is only missing): `id` (`engine-fallback`), a `summary` of one sentence, and `source` and `line` of the error where LaTeX named a place, otherwise null. |
| `timings` | `total_s` is elapsed command time. `build_s` is the timed build portion or null. `steps` lists timed steps with `name`, nesting `depth` (zero for a top-level step) and `seconds`. |
| `record` | Path to the separate text build log. Null when there is no saved log, including on a usage error. |

Diagnostic IDs use the spelling accepted by `--mute` and are never null. If an ID is
missing or cannot identify one diagnostic, warnings, notes and degradations use `unknown`
and errors use `build-failed`. Warnings that pdfmd passes on from Pandoc or another tool
carry an ID too: `asset-skipped` ("Could not fetch resource"), `math-not-converted`
("Could not convert TeX math"), and `writer-warning` for any other relayed warning.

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

`pdfmd --show-config --json [DOCUMENT]`, `pdfmd --doctor --json` and
`pdfmd --history FILE --json` each write
one object to stdout. Each includes `format`, `version` (schema version 1) and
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
- `pdfmd-history` (`pdfmd --history FILE --json`, with optional `--history-all`)
  has `path` (relative file name; never an absolute path), `versions` (newest
  first, capped at 15 unless `--history-all` is passed), `keeps` (`copies`,
  `keep`, `git`, `minutes`, `beforeBuild`, `automatic`, `failed`), and `more` (boolean). Each version has `id` (stable across
  calls, never a list number), `when` (ISO 8601 with offset), `source` (`copy`,
  `commit` or `build`), `title` (a custom version name from `.hst`, else a commit message, else null), `text` (whether
  the text can be read as UTF-8), `build` (null, or `{ok, engine, pdf}` for a successful build from
  what `.hst` knows, or `{ok: false, engine, pdf: null, when, seconds, error, version, line}` for a recorded failed studio build; null for unknown fields) and `change` (null when the
  version has no readable text, else `{what, heading}` where `what` is `added`,
  `deleted`, `changed`, `title`, `first` or `same`). Commit author names and
  addresses are omitted. A plain copy whose text matches the preceding version
  is omitted unless it carries a build or a name; commits stay in the list.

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
columns. See [the table attribute line](#a-tables-attribute-line-widths-heights-alignment) for the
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
also under "Input formats" -- PDF output from office files always uses
LibreOffice directly, so disabling it is an error; for non-PDF targets
from Word, OpenDocument and .rtf files, choose the target with --to or -o), typstdirect and htmldirect (the same for a .typ and an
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
every entry once. Version names (`# pdfmd-name ...`) and studio failed builds (`# pdfmd-failed ...`) are stored in the same `.hst` as `#` lines so older pdfmd versions read the file without error and keep them verbatim when rewriting; updates lock the file so concurrent writers lose no line (waiting up to `history-lock-seconds`, 5 by default, 0 = do not wait, negative = wait as long as it takes, read from the user's setup only; a damaged `.hst` or one whose lock times out is never overwritten, and a warning with an id says nothing was recorded and why). `--history-to-file FILE` moves the whole BUILD NOTES block(s) pdfmd owns (the "Compiled ..." line, the "Compile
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
repository may be above the document's folder), the versions Colophon kept on the git branch `pdfmd/history` ("kept"), and the compiles and restores recorded in its .hst or BUILD NOTES that
no backup holds. A backup shows what was compiled when it was taken (read from its own BUILD NOTES, else matched by
hash in the .hst). The newest 15 are shown; --history-all lists the rest. Add `--json` for the structured
`pdfmd-history` report (see JSON reports; `--history-all` and the 15-version limit hold there too). Git is started only
when a repository exists, without prompts or a pager, with a per-call timeout (`history-git-timeout`, 20 seconds by
default; 0 disables git for history, negative removes the limit), never on a Mac without Apple's Command Line Tools,
and never in a stranger's opened `.mdz`. In a terminal the list is navigable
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
its name (mtime when there isn't one). `keep:` only prunes unnamed plain-
timestamp snapshots; a tagged name (`.pre-...`, `.before-...`, any
extra label) is a deliberate milestone and is never deleted, and a version
with a name in the history stays whatever `keep:` is set to and is not
counted. When a smaller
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
fetches the kits of any repository (v3.32.7; nothing in it is run) with the licence files that lie above them there (v3.36.161), `--kits` lists them. A kit may switch off pdfmd's own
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
are also `pdfmd-options` keys and flags (for example `--pandoc-path PATH`). `git-path` (`--git-path`, `PDFMD_GIT_PATH`)
and `tectonic-path` (`--tectonic-path`, `PDFMD_TECTONIC_PATH`) are read from this machine's user config, environment or
command line only and are ignored in documents and project folders. Flags have priority over document, metadata,
folder, per-install and user defaults. In project files, use a bare program name from PATH: one of the tool's own, with a
version behind it if you like (`pandoc-3.5`). Any other name needs the permission below (v3.36.43).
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

## Why

`FOUND` is what pdfmd picked up from the folder, `DEFAULTS` what it applied because nothing said otherwise
(the global metadata of `pdfmd --setup`, the title taken from a leading `# ` heading when it is the only one, a wide table whose columns it
balanced), and the `AUTO:` line the other decisions it made. Files of one folder are listed under it once
(`metadata: metadata.yaml + preamble.tex`; `--setup` can list each with its path instead). Each line is cut at the
width of the terminal (110 characters when the output is piped): `+3 more (--verbose)`. `--verbose` prints every
decision with its reason. The closing line names the file the build made, `OK    lecture.md > lecture.pdf`; `--setup`
sets what stands between the two.

**How a path is written** (3.31.41). Relative to the folder you ran pdfmd from, also when the file sits above it
(`../.pdfmd` for a course folder's settings, up to 2 steps: `path-up`); further away `~/...` under your home folder (any
system), else in full. `--path-style auto|relative|home|full` and `--path-up N` for one run, `options: {path-style: home, path-up: 3}` in the
config or in a folder's settings (`--setup`, under Messages); `--full-paths` is `full`. `--verbose` writes full paths too
(unless `--path-style` is given).

With several Markdown files, pdfmd ranks them by document priority and filename. It normally breaks a tie by choosing the newest and warns which files tied.
To be sure which one is built, name it: `pdfmd report`. A main document pinned in Colophon counts there only, not for a bare `pdfmd` yet.
Plain `pandoc lecture.md -o lecture.pdf` stops on non-ASCII characters such as `Δ` under `pdflatex`, uses wide default margins, and treats a leading `# Title` as an ordinary heading instead of a title.

Pandoc can do nearly anything, but its defaults assume you pass the right flags every time: in practice a long command
copied from an old shell history, or a Makefile in every folder. `pdfmd` turns that knowledge into defaults.

- **It decides per document.** A file with no YAML front matter is ordinary GitHub-flavoured Markdown; one with front
  matter is written for Pandoc and is left alone. Front matter is what Pandoc itself reads as a metadata block (`---`,
  then a line that is not blank, then a closing `---` or `...`), so a file that opens with a horizontal rule is not
  one. Your own global metadata (`pdfmd --setup`) is the machine's, not the document's: it changes nothing here,
  while a `metadata.yaml` beside the document does mean Pandoc's Markdown. A file that uses Pandoc syntax gfm cannot read
  (raw LaTeX, `^[inline footnotes]`, grid tables, `@citations`) is read as Pandoc's Markdown too, and one that uses
  syntax gfm can take (`H~2~O`, `x^2^`, `{#id}`, `:::` divs, definition lists) gets it added to gfm.
- **It finds your project files.** A `metadata.yaml`, `preamble.tex` or `<name>.lua` beside the document (or in a
  `metadata/` folder next to it) is used without a flag. It also finds a shared `metadata/` one parent folder above
  the document (or its parts scaffold), controlled by [`metadata-parents`](#project-files).
- **It can try another engine.** By default it tries the next engine if one cannot run. If it knows which engine
  made the existing PDF, or you selected the engine explicitly, a document error stops the build and keeps that PDF.
  `--engine-fallback on` allows another engine after an engine failure.
- **It writes real Word files** that follow the page setup, fonts and LaTeX of the PDF (see [Word and OpenDocument
  output](#word-and-opendocument-output)), and EPUB, HTML, Typst, e-book and plain-text files.
- **It handles every script and emoji**, installs missing fonts without admin rights (see [Other scripts](#other-scripts)),
  and finds `Глюкоза.md` when you type `pdfmd glyukoza`.
- **It reads PDFs too**: a PDF's own embedded source, or OCR (see [PDF to Markdown](#pdf-to-markdown)).
- **Tables can be data**: a `::: {.csv}` block takes a CSV file or lines in the document (see [Tables straight from a
  CSV file](#tables-straight-from-a-csv-file)), and on the LaTeX route wide tables get their columns sized by content.
- **It keeps the history**: `pdfmd --history` lists backups, commits and compiles, `--history-restore` puts a version
  back (see [Build stamps, history and snapshots](#build-stamps-history-and-snapshots)).
- **It shows what it did.** Every automatic decision prints an `AUTO` line, `--verbose` shows the exact Pandoc command,
  and every default can be switched off.

## Install

```sh
pipx install pdfmd-cli
```

That installs the `pdfmd` and `pdfmd-cli` commands in their own isolated environment.
The default installation needs no C/C++ compiler or Windows Build Tools on any supported Python:
YAML parsing is bundled as pure Python, and `pypdf` is the only required dependency.
Python 3.9+ is supported; the tested versions are listed in the [CI matrix](../.github/workflows/test.yml).
`pip install "pdfmd-cli[yaml]"` optionally adds installed PyYAML for its LibYAML speed-up;
that extra may need a compiler when PyYAML has no wheel for your Python.

With pip on Windows:

```powershell
py -m pip install pdfmd-cli
py -m pdfmd --setup
```

Pip installs both commands into Python's `Scripts` folder, which is often absent from Windows PATH;
`py -m pip` warns when it is. Until that folder is on PATH, use `py -m pdfmd`.
In `--setup`, choose **Windows user PATH** and add the `Scripts` folder named by pip's warning,
or run `py -m pdfmd --user-path add "C:\path\to\Python\Scripts"`. Reopen the terminal afterwards.

The same installation with uv:

```sh
uv tool install pdfmd-cli        # install; update with: uv tool upgrade pdfmd-cli
uvx --from pdfmd-cli pdfmd file.md   # or run once without installing
```

On macOS, Homebrew installs it together with Pandoc and Typst, so nothing else
is needed for a first PDF:

```sh
brew tap aliperdehan/pdfmd https://github.com/aliperdehan/pdfmd
brew trust aliperdehan/pdfmd       # Homebrew 7 and later load no formula of a tap you have not trusted
brew install aliperdehan/pdfmd/pdfmd
```

(The formula, `Formula/pdfmd.rb`, lives in this repository; the first command is needed because the repository is not
named `homebrew-...`. The release workflow keeps it on the newest PyPI release.)

On Windows, Scoop installs it together with Python, Pandoc and Typst:

```powershell
scoop bucket add pdfmd https://github.com/aliperdehan/pdfmd
scoop install pdfmd/pdfmd
```

(The manifest, `bucket/pdfmd.json`, lives in this repository; pdfmd sits in its own virtual environment, which `scoop reinstall
pdfmd` rebuilds after Scoop updates Python. The release workflow keeps the manifest on the newest PyPI release and installs
it with Scoop on a Windows runner first. For a LaTeX engine: `scoop install tectonic`.)

In a container, with nothing installed on the host but Docker (Pandoc, Typst, Tectonic and pdfmd's default fonts are inside):

```sh
docker run --rm -v "$PWD":/work ghcr.io/aliperdehan/pdfmd report.md
```

The PDF is written next to the source. On Linux add `--user "$(id -u):$(id -g)"`, so the files belong to you and not to root.
The tags, for both amd64 and arm64, each as `latest`/`tex`/`office`/`full` and as `X.Y.Z`/`X.Y.Z-tex`/`X.Y.Z-office`/`X.Y.Z-full`
for one release (sizes unpacked, measured on arm64):

| tag | adds | size |
|---|---|---|
| `latest` | Pandoc, Typst, Tectonic (its files are fetched at build time, so a run needs no network), the default fonts | 0.8 GB |
| `tex` | TeX Live's LuaTeX and XeTeX: for documents that set `engine: lualatex` | about 1.7 GB |
| `office` | Calibre and LibreOffice: Word, ODT and EPUB output, Office files and SVG pictures | 3.4 GB |
| `full` | both | 4.4 GB |

Colophon, the editor in the browser, is in every one of them (3.36.123):

```sh
docker run --rm -it -p 127.0.0.1:8765:8765 -v "$PWD":/work ghcr.io/aliperdehan/pdfmd --serve
```

Open the address that it prints, on the same computer; Ctrl-C ends it. Keep `127.0.0.1:` in front: without it Docker opens the port to your whole network,
where only the secret in the address protects the folder. For another port name it three times, `-p 127.0.0.1:9000:9000 -e PDFMD_SERVE_PORT=9000`, because
the page answers only to the address that it printed. Texts, results and History's copies are in your folder; the setup, the pinned main
document and programs that you added go with the container.

TeX Live is optional everywhere: without it pdfmd uses Tectonic (XeTeX) or Typst, which cover most documents.
`docker/Dockerfile` is one file for all four (`--build-arg TEX=1 OFFICE=1`).

Run `pdfmd --upgrade` to see the update command for this copy, such as `pipx upgrade pdfmd-cli`.
For a system-wide pipx install it includes `--global`.
It prints guidance only. In `pdfmd --setup`, turn on **Check PyPI for a newer pdfmd release** if you want
`pdfmd --version` to tell you when a newer release is available. The check is off by default and its result
is cached for 24 hours by default.

(The package is named `pdfmd-cli` because `pdfmd` on PyPI is an unrelated PDF-to-Markdown tool.
The command is still `pdfmd`. For the latest unreleased code, use `pipx
install git+https://github.com/aliperdehan/pdfmd`.)

For the full pipeline, `pdfmd` drives programs that pip can't install, so you
also need (without them it still makes a plain PDF; see
[No Pandoc?](#no-pandoc-the-built-in-fallback) below). The quickest way, with no
admin rights, is `pdfmd --install full`, which installs Pandoc, Typst and the default fonts.
You can also install the tools through your system:

- **[Pandoc](https://pandoc.org/installing.html)**
- **at least one PDF engine**. [Typst](https://typst.app) is the quickest
  start; a TeX distribution (MacTeX, TeX Live) gives the best results and
  is what you need for LaTeX packages and math-heavy documents.
  A TeX Live or MiKTeX that is installed but not on `PATH` (Windows: `C:\texlive\2026\bin\windows`) is found in its usual
  places and used for pdfmd's own runs; `PDFMD_TEX_BIN` names the folder of the TeX to use, for an install somewhere else or to
  choose one of several (it wins over the TeX on `PATH`), and `pdfmd --doctor` says where it found one.
  **Windows:** the installers of Pandoc, Typst, Tesseract, LibreOffice, Graphviz and Poppler, and `npm install -g` for Mermaid, often leave
  their folder off `PATH`. pdfmd looks in the usual install folders (and the registry's App Paths) and uses what it finds, and
  `pdfmd --doctor` says so. For an install somewhere else, name it in `pdfmd --setup` (section "Tool locations") or in the
  config's `options:`: `pandoc-path`, `git-path`, `typst-path`, `tectonic-path`, `chrome-path`, `tesseract-path`,
  `soffice-path`, `dot-path`, `mmdc-path` (a program or its folder) and `poppler-path` (a folder). `git-path` and
  `tectonic-path` belong to this machine's setup only (also `PDFMD_GIT_PATH` and `PDFMD_TECTONIC_PATH`). Folder setup
  and `pdfmd-options` accept bare names for the other tool keys by default. Use a flag such as
  `--pandoc-path PATH` to pin a path for one run, or allow paths from project files with the
  [tool-path permission](#document-limits).
  `pdfmd --doctor FILE` reports where the document's chosen paths came from.
  **LibreOffice time limit:** Office, spreadsheet and standalone SVG conversions may take `soffice-timeout` seconds
  (default 300, maximum 2,147,483.647). A run that takes longer is stopped with its child processes and reports the setting. Zero disables
  LibreOffice, and a negative value removes the limit. Set it in `pdfmd-options`, the config or `pdfmd --setup`
  (Checks and limits). `PDFMD_NO_SOFFICE=1` disables LibreOffice for the process. Project limits may only tighten by default.
  The LibreOffice diagram converter follows `diagram-timeout`.
  **Diagram time limit:** every run of `mmdc`, `dot` or `d2` (and of each converter that turns their SVG into a PDF or
  PNG) may take `diagram-timeout` seconds, 120 by default. A run that takes longer is stopped together with the processes it started
  (Mermaid starts a browser), the diagram stays as code with a warning that names the setting (`--strict` makes it an error), and that
  tool is not tried again in the build, so a browser that cannot start costs the limit once and not once per diagram (the Word and
  OpenDocument route runs Pandoc twice, so there it costs it twice). `0` draws no diagram, a negative number (`-1`) removes the limit.
  It is a `pdfmd-options` key (one document), a config key and a row of `pdfmd --setup` ("Checks and limits").

```sh
brew install pipx pandoc typst              # macOS, the quick start
brew install --cask mactex-no-gui           # optional: full LaTeX (large)
```

```sh
sudo apt install pipx pandoc texlive-xetex  # Debian/Ubuntu
sudo dnf install pipx pandoc texlive-xetex  # Fedora (add Typst with `pdfmd --install typst`)
sudo pacman -S python-pipx pandoc-cli typst texlive   # Arch
```

On any Linux, `pdfmd --install full` (Pandoc, Typst and the default fonts) needs no package manager and no root.

A bare `pdfmd --install` prints every install kind with its approximate size, what it fetches and from where,
its target folder and removal command. It fetches nothing. Bare `--install diagram` lists the tools;
`--install diagram:d2`, `diagram:dot` and `diagram:resvg` install one each, and `--install diagram:all`
installs all three (like the `fonts:all` group). Python packages are removed with the Python environment's
`python -m pip uninstall`; `--uninstall` handles managed fonts, OCR languages and kits. For downloaded tools,
the table names the file or folder to delete; shared node can stay.

Choose [install folders](#install-folders) with `--setup` or
`--data-dir DIR`. Preview a target with `pdfmd --install core --dry-run`. A configured
Python destination uses pip's `--target` directly.

By default, the extras that are Python packages (`pdfmd --install math`, `tui`, `translit`, `batchocr` ...) go into the Python pdfmd runs
from; when that Python is managed by the system (Homebrew's, Debian's: "externally-managed-environment", PEP 668) pdfmd puts
them in its own folder instead, `~/.local/share/pdfmd/python/3.14` (one per Python version), which it adds to the end of
the module path when it starts. Nothing is installed into the system's Python.

```powershell
py -m pip install --user pipx; py -m pipx ensurepath          # Windows
winget install --id JohnMacFarlane.Pandoc; winget install --id Typst.Typst
```

Pushes to `main` run tests on Windows, macOS and Linux through the
[Test and publish workflow](https://github.com/aliperdehan/pdfmd/actions/workflows/publish.yml).
The test workflow also runs on pull requests and can be started manually. The Windows MiKTeX job runs the
suite with LaTeX, and its result does not gate release.

Optional extras: [Quarto](https://quarto.org) for `.qmd` files,
`pandoc-crossref` for `@fig:`/`@tbl:` references, and LibreOffice for
Office files.

<details>
<summary>Without pipx</summary>

`pdfmd.py` needs Python 3.9+ and runs straight from a clone, with the `lib/` folder beside it (the `pdfmd_*` packages
it is split into; a copy of `pdfmd.py` without them stops and says so). It also runs
directly: YAML support is bundled, with installed `pyyaml` preferred when available.
`pypdf` is optional for a checkout (PDF stamping is skipped with a warning without it):

```sh
git clone https://github.com/aliperdehan/pdfmd.git ~/pdfmd
echo 'alias pdfmd="python3 ~/pdfmd/pdfmd.py"' >> ~/.zshrc   # or ~/.bashrc
```

macOS's built-in `/usr/bin/python3` is 3.9 (3.9.6), which runs pdfmd; a Python older than 3.9 is refused: pdfmd says
so and exits.
</details>

Check what `pdfmd` can find on your system:

```console
$ pdfmd --check-dependencies
OK    pandoc  (/opt/homebrew/bin/pandoc)
OK    1. lualatex  (/Library/TeX/texbin/lualatex)
OK    2. xelatex  (/Library/TeX/texbin/xelatex)
OK    3. pdflatex  (/Library/TeX/texbin/pdflatex)
OK    4. latexmk  (/Library/TeX/texbin/latexmk)
OK    5. tectonic  (/opt/homebrew/bin/tectonic)
OK    6. typst  (/opt/homebrew/bin/typst)
OK    7. weasyprint  (/opt/homebrew/bin/weasyprint)
MISS  8. wkhtmltopdf
...
OK    14. soffice  (/Applications/LibreOffice.app/Contents/MacOS/soffice)
OK    calibre (only when named: -e calibre)  (/opt/homebrew/bin/ebook-convert)
OK    quarto (only needed for .qmd files)  (/usr/local/bin/quarto)
```

The numbers are the fallback order, and also shortcuts: `-e 6` means
`-e typst`.

**An order of your own.** `-e` takes a comma list, tried in the order written and nothing else:
`-e typst,calibre,lualatex` tries Typst, then Calibre, then LuaLaTeX. A word is an engine (or its alias), a family
(`tex`, `html`, `typst`: its installed members, in place) or `pandoc` (every engine Pandoc drives; never Calibre). A word
whose engine is not installed is passed over with a NOTE while another one of the list can run, and the build stops only
when none can. `pdf-engine:` in `pdfmd-options`, the front matter, a metadata file or the config takes the same list
(`pdf-engine: [typst, lualatex]`). Without `-e` the chain is the numbered one above, unchanged.
A Typst older than 0.12 counts as not installed: `-e typst` stops with a line that says so and where a newer one comes
from, a list goes on to its next engine, and the numbered chain passes it over (SKIP).

**When an engine fails: `engine-fallback`** (v3.33.71; `--engine-fallback MODE`, `pdfmd-options: {engine-fallback: MODE}`, a
`--setup` row). Falling back is pdfmd's main trick, but a fallen-back PDF is a degraded one (a Typst PDF where a LaTeX error in
the document stopped LuaLaTeX), and it used to replace the good PDF already there with exit 0. The modes:

- `auto` (the default): when the PDF does not exist yet, as `on` (there is nothing good to lose). When it does, pdfmd looks up
  the engine that made it, first in its own build record of the document (the newest record of a build that wrote this file
  and did not fall back: a Typst PDF made after LaTeX failed is not followed, or a degraded build would lock itself in), else
  in the PDF's Producer and Creator (Typst, LuaTeX, XeTeX/xdvipdfmx, pdfTeX, WeasyPrint, Prince, a browser's Skia, LibreOffice,
  Calibre, groff). The chain then **mirrors** it: it starts with that engine, or with the first engine of the chain of the same
  family when that one is not in it (LuaTeX: lualatex, context; XeTeX: xelatex, tectonic; pdfTeX: pdflatex, latexmk; the
  browsers are one family), and the other engines follow in their usual order; and the build behaves as `missing`. No engine
  found (no record, a PDF of another program): as `on`.
- `on`: try the next engine after an engine failure.
- `missing`: only an engine that cannot run here falls through, with a NOTE that says so (not installed, a Typst too old, an
  engine that stopped without an error about the document, a broken TeX installation or one that may not write). An engine that
  ran and reported an error in the document (TeX: a `!` error line such as `! Undefined control sequence`, a missing `.sty` or
  `.cls`; Typst: an `error:` with its place in the source) stops the build: exit 1, the engine's message and its cause as
  always, and the PDF already there is left byte for byte as it was (an engine writes the output only when it succeeded).
  A failure pdfmd does not recognise as the document's counts as the engine's.
- `off`: the first engine that fails stops the build, whatever the cause.

Confirmed Pandoc input errors such as invalid YAML and missing bibliography or CSL files stop the build in every mode.
When LaTeX's error context identifies one source location, pdfmd gives the original file and line, including the part
in a scaffold or report.

An engine you pin is never reordered: `-e ENGINE`, `-e A,B`, `pdf-engine:` in the document, a metadata file, a folder or the
config. `engine-fallback` still decides what a failure does, so `auto` with a pinned engine is `missing` when the PDF exists and
`on` when it does not. A bare `-e` pins nothing. The closing line of a stopped build names the mode and the way back:
`FAIL  report.md  (lualatex failed; engine-fallback auto stopped the build, report.pdf kept; --engine-fallback on tries the next
engine)`; `--verbose` says which mode is in force and where the chain starts (`ENGINE  engine-fallback auto: report.pdf was made
by lualatex (build record 2026-11-10 09:03); starting with lualatex`). `-b` decides per document, `-r` and `-p` per output.
Outputs other than PDF (Word, HTML, EPUB ...), `.typ` and `.html` inputs built by their own engine, and the built-in renderers
(no Pandoc) have no engine chain of this kind and are not affected.

**A broken TeX installation: `tex-repair`** (v3.33.218; `pdfmd-options: {tex-repair: auto|off}`, a `--setup` row, `auto` by
default). A sandbox, a container or a fresh server often has a TeX Live that lacks a piece, and the same few breakages come
back. Under `auto` pdfmd works around each one **for this run only**: it skips an engine, puts a stand-in `.sty` on the
engine's search path, or gives it a scratch cache folder, and prints one `NOTE` that names what it did and why. The TeX
installation, the user's TeX caches and every file outside the run's own temporary folders are never changed, and `--strict`
counts a repaired build as a warning, including in parallel batches and reports. `off` keeps the old behaviour: the engine fails and pdfmd names the cause. The
setting is read per document (its `pdfmd-options`, its metadata files, its folders, then the config). What is missing is asked
of `kpsewhich` once per run; when it cannot answer (not installed, MiKTeX, which installs a package when it is needed) pdfmd
assumes the file is there and mends nothing. The cases, one by one as they were added:

- **luaotfload missing** (v3.33.218): LuaTeX's font loader is not installed, so `lualatex` would fail on every document
  (`module 'luaotfload-main' not found`, then a font that is `not loadable`). pdfmd skips `lualatex` before it runs, so the
  next engine of the chain is tried first and no run is wasted: `NOTE  report.md: tex-repair: luaotfload (LuaTeX's font
  loader) is not installed, so lualatex is skipped and xelatex is tried first`. An engine that is the only one of the chain
  (`-e lualatex`) is never skipped.
- **`lmodern.sty` missing** (v3.33.219): Pandoc's LaTeX template loads it for every engine, so every PDF build fails
  (`File 'lmodern.sty' not found`), although the fonts of xelatex and lualatex come from fontspec. They get an empty
  stand-in package from a temporary folder (searched after the real ones, so an installed file always wins), and `pdflatex`,
  which needs the real fonts, is skipped while another engine is left. A `.tex` file of your own is compiled as it is.
- **`soul.sty` missing, and the text is struck out** (v3.33.220): Pandoc's template loads soul for `~~struck~~` text (and
  underline) on every engine except LuaLaTeX, which uses lua-ul; without it those documents fail. `lualatex` goes first when
  the chain is pdfmd's own (a pinned `-e` list, or the engine that made the PDF, keeps its order), and `xelatex` and
  `pdflatex` get a stand-in `soul.sty` that draws the line with ulem's `\sout` (`\uline` for underline); with no ulem either
  the text is printed plain, with a WARN.
- **A TeX cache that cannot be written** (v3.33.221): LuaTeX stops at once (`no writeable cache path`) when no folder for its
  font cache can be written (a read-only home, a sandbox). When `TEXMFVAR`, the TeX user tree or `TEXMFCACHE` point at such a
  place, the run keeps them in a temporary folder instead (the first LuaTeX build indexes the fonts again, and is slow). This
  one is done when pdfmd starts, before any document is read, so only the `tex-repair` of the config file decides it.
- **A corrupt LuaTeX font database** (v3.33.222): the files LuaTeX keeps in the TeX cache hold garbage, and every `lualatex`
  run stops (`luaotfload-database.lua ... unexpected symbol`; Pandoc shows only `Fatal error occurred`). The run is repeated
  once with an empty cache in a temporary folder, the rest of the run keeps using it, and the NOTE says that the first run
  was slow because the fonts were indexed again. Your own cache is not touched: `luaotfload-tool --update --force` repairs it
  for good. When the repeat fails too, the failure is reported as before, with its cause.
- **Biber's stale cache** (v3.33.223): Biber, which biblatex needs (`.tex` files and `--biblatex`), is a packed Perl program that
  unpacks itself into the temporary folder once and trusts that copy afterwards. macOS deletes files there that were not
  used for about three days, and a copy with holes makes Biber stop without a word, so the citations stay `?`. When Biber
  fails and its copy is under the temporary folder, it is run once more with a fresh unpack folder of this run (about 20
  seconds the first time); the old copy is left as it is (delete its folder to make Biber unpack itself again for good).
  Not done when you set `PAR_GLOBAL_TEMP` or `PAR_TEMP` yourself. Pandoc's `--citeproc` does not use Biber.

`-e calibre` prints the document with [Calibre](https://calibre-ebook.com)'s `ebook-convert`
instead: Pandoc writes one HTML page (math as MathML, which Calibre draws with its own
MathJax) and Calibre turns it into a PDF with the document's paper, margins, `fontsize:` and
language, page numbers, and bookmarks from the headings. LaTeX in the document is made native
or drawn as a picture, as for a Word file. Calibre is not in the numbered chain: it comes first when you
name it (`-e calibre`, or `pdf-engine: calibre` in `pdfmd-options:`), and (v3.29.1) it and the browsers
(`-e edge`, `chrome`, `chromium`, `brave`: Pandoc's HTML page, printed headless) are tried last when no engine is named
and LaTeX, Typst and the HTML engines have all failed, ahead of LibreOffice; `--doctor` lists them as last resorts.
A comma list of your own never adds them (`-e pandoc` is every engine Pandoc drives, not these).

With no Pandoc at all, Calibre reads the Markdown itself (v3.29): its own Markdown reader (tables, footnotes, fenced code, lists)
prints it, before the rough built-in renderers, with the document's paper and margins. It has no math (formulas are text) and
none of Pandoc's syntax, and says so (`NOTE`, `WARN`). `-e calibre` or `-e native` without Pandoc picks it; with Pandoc,
`-e calibre` is the HTML route above.

The built-in renderers set the paper from `papersize:` (or `--paper`): `a0`-`a6`, `b4`-`b6`, `c4`, `c5`, `letter`, `legal`,
`tabloid`, `executive`, `folio`, with `landscape` from `papersize: a4,landscape`, `classoption: [landscape]` or `geometry:`.
A name they do not know is a `NOTE` and A4 (md2pdf has no `executive`, `folio` or `tabloid` either, and says so).

`pdfmd --install calibre` (v3.29) gets Calibre when it is missing (190 to 360 MB). In a terminal on a Mac or Windows it offers
`brew install --cask calibre` or `winget install --id calibre.calibre -e` first (default Y). With no terminal or with
`PDFMD_NO_PROMPT=1`, it takes that same package-manager default, including its failure result. Without a package manager
(or on answering `d`), pdfmd downloads the
release file for your machine and checks it against the SHA-256 GitHub lists for it, and refuses a download whose checksum is not
listed: on macOS it opens the disk image read-only and copies `calibre.app` into `~/Applications`, on Linux (x86-64, ARM)
it unpacks the archive into pdfmd's data folder (no root, no desktop entries), and either way runs `ebook-convert --version`
to check. One line names the method being run. Windows: `winget`, or the installer from calibre-ebook.com. Calibre is a program pdfmd runs, never one it contains.

A browser prints a Markdown document too (v3.29): `-e edge`, `-e chrome`, `-e chromium` or `-e brave` (or `-e browser` for the
first one installed) has Pandoc write one self-contained HTML page and the browser, headless, print it with the document's
paper and margins (`papersize`, `geometry`, `margin`: as `@page`) and 12pt text. The math is MathML, which the browser draws
itself; LaTeX in the document is made native or drawn as a picture, as for a Word file. Like Calibre, a browser comes first when you
name it and last when you do not (see above); an `.html` file already goes to one first when it has scripts or MathML.

Calibre also writes ebooks (v3.29): `pdfmd book.md -o book.azw3` (or `--to azw3`) has Pandoc write an EPUB 3 (chapters,
contents, the metadata, the math as MathML) and Calibre turn it into the target, `book.azw3` beside the document. The
twelve targets only Calibre writes are `azw3`, `mobi`, `kepub`, `lit`, `lrf`, `pdb`, `rb`, `snb`, `tcr`, `pmlz`, `htmlz`
and `txtz`; each was converted back to text to check that its words, list and table are there. (Before v3.29 `-o
book.azw3` wrote a PDF under that name.) `epub`, `docx`, `rtf`, `txt` and `fb2` Pandoc writes itself, with more of its own
features (styles, tables, footnotes); they go through Calibre only when `-e calibre` is on the command line (a
`pdf-engine: calibre` is a PDF setting), with a NOTE. `-e calibre` with another target (`.tex`, `.html`, `.md`) stops and
lists what Calibre writes. One document at a time, not `-b` or `-r`.

The math of an ebook: a Kindle or a Kobo does not draw MathML, and a MOBI has no place for it. `azw3`, `mobi`, `kepub`, `lit`
and `lrf` (and `docx` through Calibre) get each formula drawn by LaTeX as a picture, in the document's own preamble and with
its `\ce` and siunitx, as a Word file's pictures are (needs a LaTeX engine and Poppler's `pdftocairo`); the plain formats
(`pdb`, `rb`, `snb`, `tcr`, `pmlz`, `txtz`, `rtf`, `txt`, `fb2`) get the formulas as text, the simple ones with their
superscripts and the rest as TeX, with one `WARN` that counts them, and so does a picture target on a machine with no LaTeX.
`epub` and `htmlz` keep the MathML. A `--mathml` or `--math-method` of your own is kept.

A whole project in one file, an `.mdz` ([MDZip](https://github.com/mdzip-project/mdzip-spec): a ZIP with Markdown files, their
pictures and an optional `manifest.json`), can be the input (v3.36):

```bash
pdfmd report.md -o report.mdz         # pack the project into report.mdz
pdfmd report.md --to mdz              # same, beside report.md (works in --to pdf,mdz too)
pdfmd project.mdz                     # project.pdf beside it, from the file that opens first
pdfmd project.mdz --entry notes.md    # another file of it
pdfmd project.mdz --list              # what is in it, and which file opens first
pdfmd --check project.mdz             # what is not as the specification asks
pdfmd --unpack project.mdz            # its folder, as project/ (or -o FOLDER)
```

Which file is first is what the archive says, never a guess: with several and no word about it, pdfmd lists them and stops. The
archive itself is never changed. Code that came in it (Lua filters, a Word profile, a Quarto file, settings that LaTeX's or
Mermaid's tools would run) is not run unasked for a foreign archive (one with an OS download mark or not recorded locally in
`mdz-saved.txt`): on a terminal pdfmd prompts `[y] once / [a] always for this file / [n] no` (remembering exact code hashes in
`trusted-mdz.json`); without a terminal it holds the code, names it, and points to `--unpack` and `--trust-embedded`. LaTeX that
can do more than set text, formulas and tables waits for the same yes, and the result shows where it was left out. Such an
archive is also built from its own files only: what names another file of this computer is left out, with a warning. An archive that would unpack to very
much, or whose names lead out of its folder, is refused with the reason and the way past it. The Markdown is read as other MDZip
programs do (the flavour `mdzip`), unless the project says otherwise. Writing packs the folder byte-for-byte with `pdfmd/above/`,
`pdfmd/used/` and `pdfmd/tex/` beside it (and the kit in a copy for sharing), and verifies the archive by reading it back before replacing the destination.

An ebook can be the input too (v3.29): `pdfmd book.epub` builds `book.pdf` beside it, `pdfmd book.mobi -o book.md` writes its
Markdown (with its pictures in `media/`) for you to edit, `pdfmd book.azw3 --to docx` a Word file. An EPUB is read by Pandoc;
`mobi`, `azw`, `azw3`, `azw4`, `kepub`, `lit`, `lrf`, `pdb`, `prc`, `chm`, `snb`, `tcr`, `rb`, `pmlz`, `htmlz` and `txtz` first go
through Calibre's `ebook-convert` into an EPUB (Calibre is needed for those, not for an EPUB). The closing line names the
book. One book at a time, not with other files, `-b` or `-r`; a book with DRM, and an ebook of nothing but pictures (a comic),
cannot be read. A formula a MOBI holds as a picture stays a picture. Calibre's own scaffolding in the converted book (an
anchor for every file it split the book into, its page-break divs and classes) is dropped from the Markdown; with
`-o book.md` the pictures are copied to a `media/` folder beside it.

LibreOffice writes what Pandoc cannot too (v3.29): `pdfmd letter.md -o letter.doc` (Word 97) has Pandoc write the Word file (the
same one `-o letter.docx` writes: your reference document, native equations and tables, pictures for what LaTeX alone can draw)
and headless LibreOffice turn it into `.doc`. `.odt` uses that same Word route by default (see `odt.engine` below).
`rtf`, `txt` and `epub` go through LibreOffice only with `-e soffice` (or
`-e libreoffice`, `-e office`) first on the command line, with a NOTE; without it Pandoc writes them from the document itself,
which is the better file. `-e soffice` with another target (`.tex`, `.md`) lists what it writes.

For scripts, `pdfmd report.md --dry-run --json` previews the inputs, engine and
destinations without writing. Remove `--dry-run` to build and read the
[JSON result](#json-build-result).

Review the `missing` list in `pdfmd --doctor --json` before using
`pdfmd --doctor --fix`. It runs the listed built-in installers without
prompting and refuses other commands. Check the report again afterwards.

For everything at once, `pdfmd --doctor` is one page on the Markdown-to-PDF tools, fonts
and emoji, PDF reading (batchocr, Tesseract, Poppler, OCR languages), your config file and
the cache (and, when another program answers one of pdfmd's command names such as `mdpdf` or `md2pdf`, which), ending with the command that fixes each missing piece:

```console
$ pdfmd --doctor
...
Reading PDFs (PDF to Markdown):
OK    batchocr 1.2.5
MISS  tesseract: not found
MISS  poppler: not found

1 thing(s) to fix:
  1. tesseract (scanned PDFs) and poppler (scanned PDFs)
       brew install tesseract poppler
```

"Installed" is not "works": a LaTeX engine can be on the PATH and still fail on a missing package or font.
`pdfmd --doctor --deep` also builds a small page (maths, code, a table) with every engine it found, by running pdfmd
itself in a scratch folder, and says which one built it and how long that took, or why it could not:

```console
$ pdfmd --doctor --deep
...
Smoke test (a small page with maths, code and a table, built with each engine):
OK    lualatex: built a PDF in 8.7 s
MISS  xelatex: could not build it (! LaTeX Error: File `stix2.sty' not found.)
OK    typst: built a PDF in 1.1 s
```

The last resorts are tried too (v3.29): an installed browser (`edge: built a PDF in 6.1 s`) and Calibre, which also writes a small
ebook (`calibre:azw3: built an AZW3 ebook in 18.0 s`), so a missing Qt library shows here and not in the middle of a book.
It takes a few seconds per engine (a minute or more if TeX has to fetch packages); without `--deep` nothing is built.

### The documents of your version: `pdfmd --doc`

`pdfmd --doc` lists the documents that came with the pdfmd you have, offline: `readme` (the manual), `recipes` (worked
examples), `agents` (a short guide for a program or an AI assistant that runs pdfmd), `changelog` and `reference`
(the full reference for formats, settings and rendering). `pdfmd --doc readme`
opens a web page of one in your browser (made once per version by Pandoc, kept in the cache); when the output is not a
terminal, or with `--print`, it prints the Markdown instead, which is what a script or an assistant wants. `--doc readme 3`
shows the third `##` section of it, `--doc reference completion` the
first section whose title has that word, and `--path` says where the file is. `--doc search WORDS` lists the headings and
lines that have every word, one per line as `document: Heading > Subheading (line N): the line` (the first 40 of them);
`pdfmd --doc search PDFMD_NO_PROMPT` lists every line that names that variable, the agent guide's line about it among them.
Use `pdfmd --doc windows` for the Windows troubleshooting guide.
Use `pdfmd --doc generated` for the generated reference index, whose rendered links open offline,
or `pdfmd --doc generated/options`
for the command-line inventory. The list also includes generated settings, help topics,
diagnostic IDs and coverage gaps.
The documents are those of this version, copied into the package when it is built; a checkout reads the originals, and a
zipapp (`scripts/build_zipapp.py`) carries them too.

### Tab completion

`pdfmd --completion bash|zsh|fish` prints a completion script, generated from the command
line itself so it never goes out of date:

```sh
pdfmd --completion zsh > ~/.zfunc/_pdfmd                              # ~/.zfunc in $fpath, then compinit
pdfmd --completion bash > ~/.local/share/bash-completion/completions/pdfmd
pdfmd --completion fish > ~/.config/fish/completions/pdfmd.fish
```

### An older Pandoc, and a machine with no network

The oldest Pandoc `pdfmd` is tested with is **3.1.3** (what the claude.ai sandbox has); the whole test suite runs against
it. An older one may work, and the first build with it says so once; `pdfmd --doctor` lists what a given Pandoc does
without. With 3.1.3: a numbered equation in a Word file
sits in a plain table instead of a borderless one (before 3.4), and `--extract-tables` leaves a table whose caption has
a `{#tbl:id}` (before 3.8.2: Pandoc reads that as words, so the change could not be checked). A Typst PDF with no main font
set (`--no-auto font` turns the automatic one off) fails before Pandoc 3.8.3: its Typst template writes an empty font list,
which Typst 0.15 and newer refuses; the failed build says so, and `mainfont:` in the metadata cures it. A `pandoc-crossref` must be
the release built for the Pandoc you run; one built for another is not run, with a warning, because it would put `??` where
the numbers go.

Where `pip install pdfmd-cli` cannot reach the network (a sandbox with no DNS that only takes an upload), two ways:

```sh
python3 scripts/build_zipapp.py          # on a machine with pdfmd's source: dist/pdfmd.pyz, bundled pure-Python YAML and pypdf inside
python3 pdfmd.pyz report.md              # on the other: needs Python 3.9+, Pandoc and a PDF engine; unpacks itself once
                                         # into ~/.cache/pdfmd/pyz/ because Pandoc has to open the Lua filters as files

pip download pdfmd-cli -d wheelhouse     # or: a folder of wheels, carried over
pip install --no-index --find-links wheelhouse pdfmd-cli
```

### No Pandoc? The built-in fallback

For a plain Markdown-to-PDF build without Pandoc, pdfmd tries Calibre's Markdown reader first if Calibre is
available. Otherwise it can build a plain PDF with `md2pdf` or the bundled `inkmd`. Those Python renderers
are also available when Pandoc is installed but no PDF engine is available. Slides, report builds and watch
mode require Pandoc.

```console
$ pdfmd notes.md
NOTE  Pandoc was not found: building with the built-in renderer (inkmd). The output is plain ...
NATIVE  notes.md via inkmd
WARN  native (inkmd): notes.md: 2 math expression(s) set as plain text (Unicode, sub/superscripts, display math centred); ...
OK    notes.md > notes.pdf
```

- **[inkmd](https://github.com/eagredev/inkmd)**, written by Dylan Moir (MIT
  licence), is built in (a copy is vendored in `lib/pdfmd_inkmd/`, about 2 MB,
  standard library only, works offline, same input gives the same bytes). It reads
  GitHub-flavoured Markdown: headings, emphasis, lists, task lists, tables,
  code blocks, quotes, links, images, and PNG/JPEG. It cannot typeset math,
  so formulas are set as readable text instead: Greek letters and operators
  as Unicode, `x^2` and `x_i` as super/subscripts, `\frac{a}{b}` as `a/b`,
  and display math (`$$...$$`, `\begin{equation}`, `aligned`) as its own
  centred lines. No bookmarks, no page numbers.
- **md2pdf** ([pymd2pdf](https://pypi.org/project/pymd2pdf/), ReportLab based) is
  used when installed, for documents with footnotes, math or a title:
  `pdfmd --install math` (same as `pip install "pdfmd-cli[math]"`; about
  150 MB, Python 3.11+, installs matplotlib so formulas render offline, centred,
  as real math; the few matplotlib cannot read are set as text like inkmd's).
  Footnotes, bookmarks and syntax-highlighted code come with it.
- `pdfmd --install emoji` (about 11 MB; `pdfmd-cli[emoji]` is the pip way for the
  built-in renderer only) puts the colour emoji font in pdfmd's own fonts folder,
  where the built-in renderer and every engine that can draw colour emoji
  (Typst) find it; without it emoji print as `[rocket]`-style labels in the
  built-in renderer.
- `pdfmd --install math:mathjax` (MathJax 4 and its STIX Two math font, about 12 MB to download, about 2 MB on
  disk) and `pdfmd --install math:katex` (KaTeX, about 1.5 MB) are for WeasyPrint's PDFs, not the built-in
  renderer: they typeset its math (see "WeasyPrint does not typeset math itself" below).
- `pdfmd --install core:tex` (also `cortex`) installs **Pandoc, Tectonic and the default fonts** for about 49 to 77 MB.
  Tectonic is a self-contained LaTeX engine from GitHub whose download is checked against the release's SHA-256.
  It fetches the TeX files a document needs on first use, then works from its cache. `pan-tec` runs pdfmd on it.
- `pdfmd --install full` leaves the fallback behind: it installs **Pandoc** (Pandoc's
  own release from GitHub `jgm/pandoc`, 31 to 47 MB, also `--install pandoc`,
  checked against the release's SHA-256 into pdfmd's tools folder; an existing
  `pypandoc_binary` installation stays usable) and **Typst** (Typst's own release
  from GitHub, 14 to 22 MB, also `--install typst`, checked against the release's
  SHA-256). When GitHub's release list cannot be read or lists no checksum, Pandoc,
  Typst and Tectonic can fall back to their pinned release and SHA-256 (`install-pinned-release`).
  It also installs `fonts:core` (STIX Two, Monaspace Neon, Noto Serif and symbols, about 8 MB),
  for about 53 to 77 MB altogether. `core` and `core:typst` are aliases. Tool search order is
  `*-path` settings, `PATH`, pdfmd's own copy, then usual install folders. To remove the installed components, delete the managed `pandoc` and
  `typst` files, and run `pdfmd --uninstall fonts:core`.

Every input is treated as GitHub-flavoured Markdown. Pandoc-only syntax is
converted where possible (`\newpage` and `<!-- pagebreak -->` become a page
break, as they do through Pandoc with `pagebreak:`, see *Page breaks in every
format*; footnotes become endnotes for inkmd, `$` prices are not mistaken for math)
and removed otherwise (heading and image attributes, `:::` divs, raw LaTeX,
`<!-- comments -->`), with one warning per kind. CSV tables
(`::: {.csv file="data.csv"}`) work as they do with Pandoc. The title, author and date in the
front matter become a title block and the PDF's own title and author; other
front-matter keys (`documentclass`, `header-includes`) are listed as not used, and so is
a key of `pdfmd-options` that only Pandoc or a PDF engine reads (`pdfmd-options.preamble`). There are no filters, preambles, citations, slides, parts or
report mode, and only Markdown input: for any of those, `pdfmd --install full`
(or `brew install pandoc typst`, `winget install JohnMacFarlane.Pandoc Typst.Typst`).

The built-in renderer is chosen automatically only when there is no Pandoc
route; a Pandoc build that fails never falls back to it. Ask for it with
`-e inkmd`, `-e md2pdf` or `-e native`, or `pdf-engine: inkmd` in `pdfmd-options`.
When it runs on a terminal and had to leave something out, `pdfmd` offers the
upgrades above (set `PDFMD_NO_PROMPT=1` to silence that; choosing "don't ask
again" remembers it).

## Usage

Every command below can be run from inside [`examples/`](https://github.com/aliperdehan/pdfmd/tree/main/examples/).

### One document

```sh
pdfmd lecture                 # finds lecture.md, writes lecture.pdf beside it
pdfmd lecture.md --open       # ...and opens it when done
pdfmd ~/notes/lecture.md -d   # write the PDF into the current directory instead
pdfmd lecture -w              # watch: rebuild on every save, until Ctrl+C
pdfmd a.md b.md               # several input paths: build each separately, like -b
pdfmd *                      # build inputs separately; skip PDFs and pictures in one NOTE
```

A bare name is looked up as `<name>.md`. The name can contain dots:
`pdfmd notes-v1.2` builds `notes-v1.2.md`.

If no file has exactly that name, pdfmd also looks at what each document is
called inside: its title, and any `pdfmd-options: {alias: ...}`. Case, spaces,
`_`, `-`, accents and script don't matter (`pdfmd animportantdocument` finds
`An Important Document.md`; `pdfmd glyukoza` finds a document titled
`Глюкоза`), and a unique *start* of a name or title works too, with a warning
saying what it matched (`pdfmd animp`, `pdfmd glucose`). A name that fits two
documents is an error, never a guess; `--no-auto lookup` switches the guessing
off. An exact file name always wins.

**Names in other scripts.** Russian, Ukrainian, Belarusian and Kazakh Cyrillic are
always understood. Other scripts are off until you ask, one pack per script, so
nobody carries tables they don't use: `--translit greek,hangul` (or
`PDFMD_TRANSLIT=greek,hangul`) makes `pdfmd tyche` find `Τύχη.md` and
`pdfmd unmyeong` find `운명.md`. Built in: `greek`, `armenian`, `georgian`,
`hebrew`, `arabic` (consonants only, as the scripts write them), `hangul`
(Revised Romanization) and `kana` (Hepburn). `han` gives pinyin without tones
(`pdfmd mingyun` finds `命運.md`) and `other` covers every remaining script;
they use [pypinyin](https://pypi.org/project/pypinyin/) (MIT) and
[anyascii](https://pypi.org/project/anyascii/) (ISC), installed with
`pdfmd --install translit` (`pip install "pdfmd-cli[translit]"`; about 3 MB).
`--translit all` turns every pack on, `--translit none` even Cyrillic off,
`--translit list` shows what is ready. These are for *finding* a name: plain
letters, no tones, vowels left out where the script leaves them out. Names that
romanize alike (homophones) are listed as ambiguous, never picked between. The
same spelling rules find a section by its heading (`doc#tyche`).

### Several documents in a folder: `priority`

Bare `pdfmd` builds *the* document of the folder. With more than one Markdown file there it used to stop with the list; now it
chooses, and the `AUTO MD` line says what it beat and why:

```console
$ ls
report.md  report.final.md  report_draft.md
$ pdfmd
AUTO MD    report.final.md  (over report.md [name: bare name], report_draft.md [name: draft])
```

Two things decide, in this order. **Names** settle which *version* of a document: a name that is another name plus words like
`final`, `rewritten`, `v3` (`report.final`, `report_v3`) beats the bare one, and one with `draft`, `wip`, `old`, `backup`, `copy`
(`report_draft`) loses to it. They only count when both are there: `report_draft.md` beside `notes.md` is just another document, and
`lab2` is never a version of `lab`. **Priority** settles which *document*, and is written by the document itself, at the root of its
front matter or in `pdfmd-options`:

```yaml
---
title: Report
priority: 2            # or pdfmd-options: {priority: 2}
---
```

| `priority:` | means |
|---|---|
| `final`, `last`, `max` | above every number. Degrees count: `final final`, `FINAL!!!` and `final67` each beat the one before |
| `1`, `2`, `3`, `0.5` | higher wins |
| nothing (`none`, `null`, `nil`, `nill`, empty) | normal: above `draft`, below `1` |
| `draft`, `wip`, `0` | loses to every other document, builds when it is alone |
| `never`, `ignore`, `skip`, a negative number | not in the list (bare `pdfmd` skips it; `pdfmd NAME` still builds it) |

A `priority` written in any member of a family (`report`, `report.final`...) switches the names off for that family: you said what
you meant. Equal tops are settled by the **newest file**, with a warning that names them all and what raised each; if their
modification times are identical too, the choice stops with that list. A value that is neither a number nor a word is a warning and
counts as nothing. An exact name is always the override: `pdfmd report` builds `report.md` whatever else is there.
`--no-auto priority` brings back the old list-and-stop; so does `no-auto: [priority]` (or `auto: {priority: off}`) under
`options` in a folder's `.pdfmd/config.yaml` or `metadata.yaml` or in the config file. What pdfmd wrote itself is never a candidate:
`report.assembled.md`, `report.gfm.md`, `report.ascii.md`, `report.ascii.gfm.md` beside `report.md`, any file that carries the
`pdfmd-assembled` mark, hidden files, and an unchanged output that the build records say was made from another document of the
folder (a `--to gfm` copy under another name), so a second bare `pdfmd` builds the same source as the first. A document converted
from elsewhere (`paper.md` made from `Paper.html`) is a candidate, and a note says that pdfmd wrote it. `pdfmd -w` keeps the
document it chose: a rebuild never chooses again.

**`--newest`, `--all`, and the lists.** `pdfmd --newest` builds the most recently changed file of the folder, whatever priorities
and names say (only `never` still keeps a document out). `pdfmd --all` (or `--include-never`) counts the `never` documents too:
`-b`, `-r` and `--view` include them, and a bare `pdfmd` ranks them as if they had written nothing. The `never` words keep a
document out of what a *folder* gives: `-b DIR`, `-r DIR`, `--view` and a bare `pdfmd`; a document you name (`pdfmd NAME`,
`-r a.md b.md`) is always built. A `never` in a file name (`report_ignore.md` beside `report.md`) hides it from a bare `pdfmd` only.

**Why this one?** `pdfmd --which` shows it without building anything: every Markdown file of the folder with what it says (its
priority, its name's suffix), what happened to it (`BUILT`, `left: name: draft`, `left: priority: never`, `tied`) and when it last
changed, then the rules in force with the files they came from. `--newest`, `--all` and `--no-auto priority` act in it as they
would in a build. `pdfmd --which NAME ...` says which file each name finds (`report  ->  report.md`).

```console
$ pdfmd --which
WHICH  bare pdfmd in . builds report.final.md
       report.final.md  BUILT                  name: final          2026-11-02 09:00
       report.md        left: name: bare name  nothing set          2026-11-01 09:00
       notes.md         left: priority: never  priority: never      2026-11-03 08:00
RULES  from the built-in default
       names: family   by: priority, newest
       never    never = ignore = skip = exclude  (leaves the list)
       ...
```

**Your own words, and their order: `ranking`.** The table is the default setting. A *class* is a named group of words; the *ladder*
puts the classes in order, low to high, with two reserved members, `unset` (no priority written) and `numbers`. The default is
`ladder: [never, draft, unset, revised, numbers, final]`, with `final: [final, last, max]`, `draft: [draft, wip, old, backup, copy, tmp,
test, 0]` and so on. The same classes read a `priority:` value and a word in a file name (`report.banana.md` beats `report.md` once
`banana` is above `unset`). To have `banana` beat `cherry`, every fruit beat every number, and still lose to `final`:

```yaml
# .pdfmd/ranking.yaml  (or pdfmd-options: {ranking: ...} anywhere below)
classes:
  fruit: {words: [cherry, banana], above: numbers}     # a list is low -> high; [apple, [banana, cherry]]: the last two are equal
```

A class is `[words]` or `{words: [...], ordered: false | degrees: true | exclude: true | names: false | above: CLASS | below: CLASS}`:
`ordered: false` puts all its words on one level, `degrees` lets repeats and a glued number raise the rank (like `final`), `exclude`
takes the documents out of the list (like `never`), `names: false` keeps its words out of file names, and `above`/`below` put the class
next to another on the ladder without restating it (two classes with the same place share a level and do not beat each other). A word
may hold `{n}` for a number (`v{n}`, `version {n}`: the higher wins). Or write the whole `ladder:` again, a nested list being one level.
Other keys: `names: family | folder | off` (default `family`: names only rank versions of one document; `folder` lets `report.final`
beat every document of the folder; `off` reads no names) and `by: [priority, newest]` (what settles equal priority, in order:
`newest`, `oldest`, `name` (the last by natural order); `by: [priority]` makes a tie an error again; `by: [newest]` ignores
priority). `names` and `by` are rows of `pdfmd --setup`.

The settings are read **only when there is a choice to make**, from the nearest place to the documents: their own front matter
(`pdfmd-options: {ranking: ...}`, classes and ladder only; a metadata file named after the document too), then, folder by folder
from theirs upward, `.pdfmd/ranking.yaml`, the folder's `metadata.yaml` and the folder settings (`.pdfmd/config.yaml`, `options:
{ranking: ...}`), then the global `ranking.yaml` beside the config file and the config's own `options: {ranking: ...}`. A nearer
`ladder`, `names` or `by` replaces a farther one; classes merge by name. In one folder the order is `ranking.yaml`, then
`metadata.yaml`, then the settings. `inherit: false` in a `ranking.yaml` (or the folder settings) stops the climb. Two documents that
define a class differently are a warning, and the newer one's definition is used. A class that is on no ladder, or a word that is in
two classes, is reported with the file that defined it.

### Keep the old file: `--no-rewrite`

A build replaces an older `lecture.pdf`. With `--no-rewrite` it writes `lecture (1).pdf` instead (the first free number) and
leaves the old file as it was; the OK line names the copy. A first build has no number.
When keeping a PDF with picture exports, pdfmd also checks the companion filenames
that use the same stem, such as `lecture.png` and `lecture (1).png`.

```sh
pdfmd lecture --no-rewrite           # lecture.pdf, then lecture (1).pdf, lecture (2).pdf ...
pdfmd lecture --rewrite              # one run replaces it again, whatever the document or the setup says
```

Every output counts, the `-o` name and each file of a `-b` batch on its own (`pdfmd -` builds `stdin.pdf` the same way). It is
also a document setting, `pdfmd-options: {rewrite: false}`, a folder's or your own default (`pdfmd --setup`, "Replace an older
output of the same name"). The name is a template, `rewrite-name`, with `{n}`, `{stem}`, `{ext}` (with its dot) and `{date}`:
`{stem}-{n}{ext}` gives `lecture-1.pdf`, `{stem}_{date}-{n}{ext}` gives `lecture_20261026-1.pdf`. The template needs `{n}` and no
folder, otherwise the default is used with a warning. A numbered Pandoc output uses the template as written, so
`{stem}-{n}` produces a name without a suffix in both single and batch builds.
A watch (`-w`) always rewrites, or every save would make a copy.

### An output over a file that is not pdfmd's

An output never replaces a file of the project: `pdfmd notes.md -o metadata.yaml` stops before anything is written, and so does an
output over a preamble, bibliography, style, template, filter or part that the build reads. `--allow-overwrite` writes over it in
this one run; a copy is kept all the same.

Over any other file but a PDF that pdfmd did not write (`pdfmd lat.rst --to gfm` beside a `lat.md` of your own, or a `report.docx` that
you corrected in Word since the last build) the output is written, and the old file is first copied to the backup folder of [`--backup`](#automatic-source-backups---backup-v380-formats-v390), `.backups/` beside it. The warning `output-kept` names the copy.
pdfmd knows its own outputs by the build records (`build-log`): a second build over its own output says nothing. With
`build-log: off` or `failed`, or when the output was edited or its record is gone, it cannot know, and keeps a copy. These copies
are not pruned (kept PDFs carry `.kept` before `.pdf`, so `backup: {pdfs: N}` pruning leaves them alone in every naming format; only a document itself named `NAME.kept.md` would share the name). A PDF with marks (annotations other than links, form fields, or pdfmd's own `--attach-links` paperclips that nobody wrote on), Skim notes (`net_sourceforge_skim-app_*` extended
attributes on macOS, checked even when the PDF bytes match the build record and copied onto the backup), or a PDF that cannot be read
to check for marks (including encrypted PDFs or when `pypdf` is unavailable) is copied to the backup folder first with the warning
`output-pdf-marked`. A PDF without marks gets no copy. Set `keep-marked-pdf: false` (under `pdfmd-options:`, in `.pdfmd/config.yaml`,
or in `--setup`) to replace marked PDFs without keeping a copy; inside an `.mdz` archive this setting is ignored (only your own settings or command-line metadata outside the archive count). `--share` follows the same rules.

### Check a document before you build it

```sh
pdfmd report --check                  # check report.md and its parts without saving a PDF
pdfmd a.md b.md --check               # several files, one report each
pdfmd report --check --strict         # warnings fail too (exit 1), for CI
pdfmd report --check --check-ignore heading-jump,link-missing
pdfmd --explain heading-jump
```

`--check` reads the source and prints compiler-style lines
(`report.md:12: error: image not found: figs/a.png  [image-missing]`) that an editor can jump to, then
`CHECK  report.md: 1 error(s), 2 warning(s)`. It exits 1 on an error, and on a warning too with `--strict` (a `note` never fails it). It finds:

| check | |
|---|---|
| `image-missing`, `file-missing`, `link-missing` | an image (`![](..)`, `<img>`, `\includegraphics`), a `file=` of a `.csv` div or a link to a local file that is not there |
| `figure-too-tall` | a figure and its caption exceed the page body. The warning names the figure and says whether the build shrinks it or keeps the original size |
| `anchor-missing` | `[x](#methods)` with no heading or `{#id}` of that name (the ids Pandoc and GitHub make from a heading count) |
| `id-duplicate`, `crossref-missing`, `ref-missing` | the same `{#id}` twice; a `@fig:x`, `@tbl:x`, `@eq:x`, `@sec:x`, `@lst:x` or `\ref{x}` nothing defines |
| `cite-missing`, `cite-no-bibliography`, `bibliography-missing` | a `@key` the `.bib`, CSL JSON or `references:` lacks (with a "did you mean"), citations with no bibliography set, a bibliography file that is missing |
| `bib-uncited` | a note listing uncited keys in the declared bibliography, allowing entries requested with `nocite` (`citation-unused` is an ignore alias) |
| `excerpt-unknown`, `excerpt-key-mismatch`, `excerpt-file` | an unknown excerpt ID, a long marker that names a different source, or an unreadable or invalid record file |
| `excerpt-bib`, `excerpt-locator-differs`, `excerpt-quote`, `excerpt-overlap`, `excerpt-remark-narrative` | problems with an excerpt's bibliography key, locator, use in prose or narrative remark marker |
| `math-digit` | `$\geq$3`, `$\pm$10`: Pandoc reads `$...$` as math only when the closing `$` is not followed by a digit, so this is text with the dollars printed (a build says the same as a WARN, and a `\geq` left in text mode rebuilds the document in another font); write `$\geq 3$` |
| `footnote-missing`, `footnote-unused` | `[^1]` with no text, a `[^1]:` nobody uses |
| `numbered-references-off` | the markers match a trailing numbered source list and numbered reference conversion is off |
| `heading-jump`, `heading-space`, `heading-empty` | `#` then `###`; `#Heading` (a paragraph); a heading with no text |
| `duplicate-heading` | a note for each repeat of heading text at the same level, across parts too, with both heading IDs (`heading-repeated` is an ignore alias) |
| `heading-only` | a warning when a heading has no body before the next heading at the same or a higher level, or a part has only a heading (`section-empty` is an ignore alias) |
| `fence-open`, `comment-open`, `div-open`, `div-stray`, `math-open` | a code fence, `<!--`, `:::` div or `$$` that is never closed, or a stray `:::` |
| `table-unparsed` | a pipe or grid table the selected reader cannot read as written |
| `attr-stray` | an attribute block alone at the start of the body or after a blank line, which prints as text |
| `emphasis-empty` | empty emphasis markers in prose, such as `****`, `__` or `**  **` |
| `front-matter`, `front-matter-duplicate` | YAML that does not parse (with its line) or never closes; a key set twice |
| `calc-undefined`, `calc-redefined` | a calculator span, `::: calc` line or `{ans}` that uses a name no span, line or constants file defines (one line per statement, with its line and part, in document order); a name defined more than once: a note listing where, and which definition a use below them sees (`--check` only; a normal build says nothing for a `{=}` span or an `{ans}` line, because redefining a name on purpose is how a report reuses `V`: only an assignment line warns, see `calc-redefine`) |
| `calc-redefine` | a build WARN: an assignment line (`V = 30 mL`, `V <- 30`) gives a name another value than the nearest definition above it (a span, an `{ans}` line or another assignment line); the same value again, and a name the constants file supplies, are silent. The line still stores the value and a use below sees it; units are text and are not compared. `--mute calc-redefine` silences it |

The attribute, heading, empty-emphasis and citation-use checks treat the contents of an HTML
`<pre>…</pre>` block as literal text. The block itself counts as section body content.

Figure heights come from a temporary PDF built with the selected LaTeX or Typst engine. Calculator names are read by
Pandoc's calculator filter without evaluating them. If the required tools are unavailable, a note identifies the check
that could not run.

Code, comments, math and URLs are not read, so `@decorator` in a code block or `me@x.org` is not a citation. A
document in parts is checked as one: a link to `#methods` in the scaffold is found in a part. A file with no front
matter is taken for a fragment and its citations are not held against a missing bibliography, and neither are those of
a document with a Lua filter or `citation-engine` (something else may do the citing). A part checked on its own cannot
see the other parts' labels, so check the scaffold, not a part, to judge links across parts.
Leave a check out for the project with `pdfmd-options: {check-ignore: [heading-jump]}` (a document, a metadata file or
the config), or on one line with `<!-- pdfmd-check: ignore image-missing -->` on it or on the line above.
A directive inside a code example is literal. Above a pipe-table header,
`<!-- pdfmd-check: ignore table-unparsed -->` also covers the separator. `pdfmd --check`
is for Markdown; the build's own `WARN` and `--strict` still catch what only a build can see.

### Crop a PDF to what it draws

```sh
pdfmd --crop formula.pdf                          # formula-crop.pdf: every page cut to its ink, 2 pt of room
pdfmd --crop formula.pdf -o tight.pdf --crop-pad 0
pdfmd --crop a.pdf b.pdf -o cropped/              # several: -o is a folder
pdfmd formula.md --crop                          # a Markdown source is built first: formula.pdf, cropped
pdfmd formula.md --crop --to png --crop-page 1    # formula.png, the cropped first page, transparent, 300 dpi
pdfmd formula.pdf --crop --to svg                 # formula.svg
pdfmd report.pdf --to png                         # no --crop: the whole page(s) as pictures
```

Set `pdfmd-options: {crop: true}` in the document or its metadata to crop
as part of the normal PDF build. Folder settings, the configuration file
and `pdfmd --setup` can also set the default. The default is off, and
`--no-crop` overrides an inherited setting. With no filename,
`pdfmd --crop` uses the normal source lookup.

Ghostscript, MuPDF or a bitmap scan measures the page ink. pypdf sets the page boxes and the PDF stays vector.
A rotated page is handled. A page that draws nothing keeps its page boxes and prints a note.

- `--crop-pad PT` sets the room around the ink (default 2); `--crop-ignore-bottom PT` leaves the foot of each page out of the
  measurement (for example, a page number already in a PDF). `--crop-page N` keeps page N alone.
  Markdown sources are built with page numbers suppressed for cropping. Give `--page-numbers` to keep the writer's numbering.
- **Several at once.** With `--to pdf,png,docx`, pdfmd draws the pictures from the same PDF that it saves
  and builds the Word document separately. Each result sits beside the others. Use a directory for `-o`.
  Set `pdfmd-options: {default-output: [pdf, png]}` to choose a list when the command line names no format.
- **Targets.** `--to pdf` (the default), `png`, `jpg` (`jpeg`), `tiff` (`tif`), `eps`, `ps`, `svg` or `webp`. `-o x.png` picks the format by its suffix.
  PNG and WebP preserve alpha and JPEG and TIFF default to white. Set `--image-background '#ddeeff'`
  to paint a background. Use `--image-dpi` (default 300) for raster export and
  `--image-quality` (default 90) for JPEG or WebP.
  TIFF and PostScript hold all pages in one file. EPS uses one file per page with an ink bounding box.
  PNG and SVG use the first working converter listed in `--doctor` and draw the whole page when cropping is off.
- **Pages.** A PDF keeps all its pages, each cut to its own ink. A picture format is one picture per page (`tiff` and `ps` keep all pages in one file): `NAME.png` beside the
  document for a one-page result, a folder `NAME/` with `001.png`, `002.png` ... for several (with a NOTE); `--crop-page 1` gives
  the plain name. `-o a.png` with several pages gives the folder `a/`. `--no-page-folder` (or `pdfmd-options: {page-folder: false}`,
  or the `--setup` row) writes `NAME-001.png` ... beside the document instead.
- **Names.** A normal PDF build writes its cropped result to the usual output
  path. When an existing PDF is the source, the default output is `NAME-crop.pdf`.
  A picture-only export uses the normal PDF build with a temporary output and suppresses the stamp and backup.
- **Office pages.** `--crop --to docx` or `--crop --to odt` embeds one picture per cropped
  PDF page in a Word or OpenDocument file. Each page uses its cropped size, with
  SVG where available and PNG for compatibility. Use `--no-crop` for the usual
  editable Office export from source.
- **Many files.** Name them (`pdfmd *.tex --crop -o out/`, a PDF, Markdown or anything pdfmd builds), or use `-b` on a folder
  (`pdfmd notes -b --crop -o out/ -j 4`: its `*.md`, `--recursive` for subfolders; `-j` files at a time). `-r` makes one result
  of a report folder, named after the folder; `-p` draws a picture per slide.

`crop-pad`, `crop-ignore-bottom`, `crop-page`, `image-dpi`, `image-quality`, `image-background` and `page-folder` are also
`pdfmd-options` keys in front matter or metadata. Folder settings, global configuration and `--setup`
provide defaults. Command-line values take precedence.
Preview a [PDF tool installation](#installing-pdf-tools) with
`pdfmd --install ghostscript --dry-run`. Other choices are `mutool` (also `mupdf`),
`poppler`, `qpdf` and `pikepdf`. The last uses pip and accepts `--pikepdf-dir DIR`.
The system tools use Homebrew, winget or the Windows Ghostscript installer.
They ask for confirmation and choose their own locations.

Use the `ghostscript-path`, `mutool-path` and `poppler-path` rows in `--setup` to choose installed converters.

### A small editor

```sh
pdfmd --install tui           # once: prompt_toolkit, about 1 MB
pdfmd --edit lecture          # nano-like full screen; Ctrl-B saves and builds, Ctrl-P opens the PDF
```

`pdfmd --edit` (alpha) opens the Markdown file in a plain full-screen editor with the build one key away: Ctrl-S
saves (preserving UTF-8 BOM, symlinks and per-line CRLF/LF endings, refusing read-only files and asking before
overwriting a file changed on disk by another program; the stamp of `stamp: true` is no such change), Ctrl-B saves and builds (what pdfmd said stays at the bottom),
Ctrl-P opens the result, Ctrl-W / F3 find,
Ctrl-G go to a line, Ctrl-K / Ctrl-U cut and paste a line, Ctrl-Z / Ctrl-Y undo and redo, Ctrl-X leaves (asking once
when there are unsaved changes); F1 lists them. Options given beside it (`pdfmd --edit lecture -e lualatex`) are used
for the build, and a name that does not exist yet starts a new file. It is deliberately rough: a base for what comes later.

**Edit a PDF in place.** A PDF that carries its source (`--attach-source`; `pdfmd --check-source` says which do) can be
edited and rebuilt where it lies:

```sh
pdfmd --edit report.pdf                          # the built-in editor, on the source as one file in a temporary folder
pdfmd --edit report.pdf --editor "code --wait"   # your own: the folder is watched and rebuilt on every save
```

A document is edited as the ONE file its source is: the text with its metadata, preamble, bibliography and style, and the `.tex`
and CSV files it reads, as blocks after the text (`<!-- pdfmd-at: ... -->` comments say on which line each one is); only what
is not text (your package, pictures, files in sibling folders) is beside it. A read-only PDF is refused before any editor
opens. You edit that file; Ctrl-B (or each save with
`--editor`) builds it, and when you leave, `report.pdf` is replaced by the rebuilt one, which carries the source again, and
the old one is kept in `.backups/` beside it (with its original modification time and Skim notes). A text saved while a build
runs is built once more; one saved after the last build has read it is kept as `report.edited/`. Before it is replaced pdfmd checks that the rebuilt PDF still carries its source
and everything the old one carried; a PDF without its source is refused (yours stays as it was), and what is missing is named.
The temporary folder is removed when you leave without changes or after the PDF (or `report.edited.pdf`, `report.edited-2.pdf` when there is one) is written; whenever
any file in the restored folder changed and the PDF was not replaced (failed build, lost source, write error or Ctrl-C), the
edited source is kept beside the PDF as `report.edited/` (`report.edited-2/`, never overwriting), or left in the temporary
folder if that folder cannot be written. For the files it was made from, `pdfmd --restore report.pdf` (or `--unpack`). Nothing
changes when you leave without editing. The options of the first build are the
ones the document and its metadata record; the command-line ones are the ones you give now, and the global metadata of
`pdfmd --setup` is this machine's (a rebuild on another one can differ). A book built with `-r` is edited as a book: your editor gets every
chapter file and each save rebuilds all of them in the order the book was built (the built-in editor opens the first chapter and names the
others). `--editor CMD` also works on a Markdown file
(a watch that rebuilds on every save, until the editor closes), and `pdfmd --setup` keeps a default editor.

### In VS Code

`pdfmd --init-vscode` writes a `.vscode/tasks.json` here (build, build and open, watch, check, extract tables, fix tables; Terminal > Run
Build Task). The [`vscode/`](https://github.com/aliperdehan/pdfmd/tree/main/vscode) folder of the repository is a small
extension over the same command line: build (`Cmd/Ctrl+Alt+B`), build and open, build as Word/HTML/Typst/slides, extract
tables (all, or chosen ones), file history, compare and restore, restore the source a PDF carries (right-click it). Every
command it runs is written to the *pdfmd* output panel. Install it with `npx @vscode/vsce package` and
`code --install-extension pdfmd-vscode-*.vsix`.

### A size budget for images and output

```sh
pdfmd report --max-asset-mb 5 --max-output-mb 20     # warn about an image over 5 MB and an output over 20 MB
pdfmd report --check --max-asset-mb 5                # include images over 5 MB (asset-large) in the check
```

```yaml
pdfmd-options:
  max-asset-mb: 5        # one image or data file
  max-output-mb: 20      # the file that is made (a mail server's limit, a course site's upload limit)
```

There is no budget unless one is set. With one, a build says which image is over it before it starts
(`WARN  report.md: figs/scan.png is 14.2 MB, over the 5 MB asset budget`) and, when the file made is over the output
budget, names it and the three largest images behind it. The warnings are
`asset-large` and `output-large`. `--strict` fails the build when it sees them. `--max-asset-mb 0`
switches a document's budget off for one run. Each budget uses the smallest enabled
global value by default. For Markdown reference definitions, the budget scan checks
containment in the document folder and reports outside targets before probing their size.
For every input format, Windows Typst builds refuse cross-drive copies over the asset budget and report
`typst-resource-copy` with advice.

### Smaller PDFs, losslessly: `shrink`

```sh
pdfmd report.md                  # the PDF is shrunk as its last step (qpdf, pikepdf or mutool, whichever is installed first)
pdfmd report.md --no-shrink      # as the engine and pdfmd wrote it (also `pdfmd-options: {shrink: false}`)
pdfmd report.md --verbose        # SHRINK  report.pdf: 381 KB -> 331 KB (qpdf)
```

```yaml
pdfmd-options:
  shrink: true           # the default: object streams and Flate streams deflated again. fast: object streams only. false: off
  shrink-timeout: 120    # seconds one run of the tool may take; 0 or negative: request no limit
```

Every PDF pdfmd writes is a PDF without object streams, because pdfmd's own pass that stamps the build into the file
rewrites it with pypdf, which cannot write them. The last step of a build rewrites it with them, through the first of
`qpdf`, `pikepdf` (`pip install pikepdf`; wheels for Windows, macOS and Linux) and `mutool` that is installed: about a tenth
smaller on a LaTeX report, a fifth on a small Typst one, in a fraction of a second. It is lossless: no image is resampled, no
font touched; the page count, the text, the Info dictionary, the XMP and the attachments are those the build wrote, and the
file is replaced only when the tool succeeded, the page count is the same and the file is smaller (any other outcome leaves
it as built, and the build still succeeds). `shrink-timeout` applies to every provider. Project values only tighten the user ceiling by default. Invalid or non-finite values use the 120-second default. Direct Typst, HTML and Quarto PDFs also use this step.
The file becomes PDF 1.5, which every reader since 2003 opens; a PDF/A-1 file
(PDF 1.4) gets no object streams, only the recompression. Without any of the three tools nothing happens, and `--verbose`,
`--check-dependencies` and `--doctor` say so. `--max-output-mb` judges the size after the shrink. `pdfmd --setup` has the rows.

### Start from a template

```sh
pdfmd --init                          # the templates: article, report, notes, slides, book, and yours
pdfmd --init article my-paper         # my-paper/my-paper.md + refs.bib, title, author and date filled in
pdfmd --init report .                 # into this folder, if none of its files exist yet
pdfmd --init notes week3 -V author="A. Author" -V title="Week 3"
```

Each template builds as it is (they are checked with `--check --strict` and built in the tests): an `article` with an
abstract, an equation, a table and a citation with its `.bib`; a `report` with a contents page, numbered sections and a
table read from a CSV file; `notes` (headings, math, a code block); `slides` (build with `-p`); and a `book`, a scaffold
with its chapters in `parts/`. The title comes from the name, the author from `-V author=` or `git config user.name`.
Nothing that exists is overwritten: pdfmd names the files in the way and writes nothing. Your own templates are a
folder (or a single `.md` file) in the `templates/` folder of pdfmd's config folder (`pdfmd --init` shows where), or any
folder or `.md` file named by its path. In their files and file names `{{name}}`, `{{title}}`, `{{author}}`, `{{date}}`
and `{{year}}` are replaced (`__name__.md` becomes `my-paper.md`); any other `{{...}}` stays as written. A
`description.txt` (one line, for the list) and a `next.txt` (what to type next) in a template folder are not copied.

### One section

`pdfmd doc#onlyapart` builds just the section whose heading is "Only a Part"
(down to the next heading of the same or a higher level), written as
`doc.only-a-part.pdf` beside the document. Headings are named the way files
are: case, spaces and spelling don't matter, a unique start works (with a
warning), and so does a `{#label}`. `doc##yield` asks for a level-2 heading,
`doc#results/yield` for one under another, `doc#a+b` for several (`doc@45-60` for every part numbered from 45 to 60), and
`pdfmd '#yield'` uses the folder's only Markdown file. `@` does the same as `#` (`doc@yield`, `doc@@yield`, `pdfmd @yield`), for the shells that read
`#` as a comment. `pdfmd doc --list-parts`
shows what can be named. In a document split into parts the same names work
for headings inside the parts.

Anything with a `{#label}` can be named too: `pdfmd doc#fig:setup` builds just
that figure, `doc#eq:energy` that equation, and likewise a table, a fenced div,
a code block or a span (the figure's number restarts at 1).

### Other output formats

The format is taken from `-o`'s extension, or given explicitly with `--to`:

```sh
pdfmd lecture -o lecture.html
pdfmd lecture -o lecture.docx
pdfmd lecture --to typst -o lecture.typ
pdfmd lecture -o lecture.tex      # a complete, compilable .tex, not a fragment
```

### Plain Markdown: `--to gfm`

```sh
pdfmd report --to gfm                # report.gfm.md, beside report.md, never over it
pdfmd report --to gfm -o README.md
pdfmd report --to gfm+raw            # Pandoc's own gfm writer, with its HTML, as it was
```

`--to gfm` writes Markdown for viewers such as GitHub, VS Code and Obsidian. It strips `{#id .class}` braces and
flattens Pandoc-only syntax, using HTML for tables that Markdown cannot represent. pdfmd runs everything it runs
for any other target first (includes, parts,
`::: {.csv}` tables, pandoc-crossref, citations, your filters), then flattens what is left:

- the title block is written (`# Title`, an `*Author, Author — date*` line, the abstract), since the front matter is not;
- a table caption becomes `**Table 1.** text` above the table, a figure caption the same below the figure (the label
  is split at the number pandoc-crossref wrote, in any language); `{#tbl:x}` and `{#fig:x}` are gone;
- `<div>`, `<span>`, `<figure>` and the bibliography's wrappers are unwrapped; section numbers (`number-sections`) are
  written into the headings; a link to a heading points at the anchor GitHub gives it, a link to a vanished id is text;
- subscripts and superscripts are Unicode where every character has one (`H₂O`, `x²`, `CO₃²⁻`) and `_(..)` / `^(..)`
  where not (`--gfm-scripts unicode`, the default; `html` keeps `<sub>`, `drop` writes the plain text, `ascii` always
  writes `_2`, `^(q+z)`); math stays `$..$` and `$$..$$` (`--gfm-math fenced` writes ```` ```math ````);
- raw HTML and raw LaTeX are read into Markdown (`<b>x</b>` becomes `**x**`, `\textbf{x}` too); a raw Typst piece, a LaTeX
  picture (`tikzpicture`, `\chemfig`, drawn with your preamble), a PDF image and an `<img src="x.pdf">` become SVG files in
  `<name>_files/` beside the output, linked relatively;
- definition lists become a bold term and a paragraph; a table Markdown cannot hold (spans, several header rows, block
  cells) is written as an HTML table and counted in a `NOTE`;
- what no Markdown can carry (Word XML, a LaTeX macro nothing read) is left out, and a `WARN` counts it and shows the
  first.

```yaml
pdfmd-options:
  gfm: {scripts: unicode, math: dollars, title: true}
```

`-o notes.gfm.md` is `--to gfm` (it is also the name a flat file gets by default from `notes.md`); `-o notes.md` alone still means Pandoc's Markdown, so name the target (`--to gfm -o notes.md`) to get the flat one under that name. The paragraphs are single lines (`--wrap=none`; pass `--wrap=auto` to Pandoc to change it). Image links stay as the document wrote them, relative to the document's folder (a `NOTE` says so when the output is written elsewhere). The result is meant to be
final: what the flattening removes (ids, cross-reference numbers become text, citations become text) is not recoverable
from it.

#### The flat file that carries its source: `--keep-source`

Flattening cannot be undone (ids, cross-reference numbers, citations and scripts are text now). So a Markdown output
can end with its whole source in one HTML comment (the assembled Markdown, a manifest of the layout, the `.csv` data), and
`--restore` writes them back. It carries what `--attach-source` puts into a PDF for the same bundle setting: the
`preamble.tex` (found as a PDF build finds it, though the Markdown build itself does not read it) and, by default (`sources`),
the `.tex` files the text and the preamble `\input`. Pictures stay out of the kept source by default; add them with
`--bundle` / `pdfmd-options: {bundle: true}` (or `--bundle all` / `pdfmd-options: {bundle: all}` for the whole folder).
`--no-bundle` keeps the source and the preamble alone:

```sh
pdfmd report --to gfm --keep-source            # report.gfm.md ends with the source, compressed (packed)
pdfmd report --to gfm --keep-source readable   # the same, as escaped text you can read and diff
pdfmd --restore report.gfm.md --list           # what it carries
pdfmd --restore report.gfm.md                  # writes report.gfm.restored/ (never overwrites anything)
```

```yaml
pdfmd-options:
  keep-source: true        # or readable; --no-keep-source turns it off for a run
```

Nothing in the source can close the comment early: `packed` is base64 of the compressed source (no `-`, `<` or `>`
in it), `readable` escapes every `>` (so no `-->` or `--!>`), a backslash, a carriage return and a line-initial `<` or `=`,
and undoes it exactly. A source with `<!-- a <!-- b --> c -->`, `-->` in a code block, CRLF line endings or the marker
itself comes back byte for byte. The comment also stores a hash of the Markdown above it, so `--restore` can tell
you the file was edited since. Comments are stripped from the kept copy unless `strip-comments` says otherwise (as for
`--attach-source`); a whole build keeps its source, a part or a section built alone does not; a kept source over 1 MB
gets a warning, since GitHub stops showing a Markdown file that large. It works for every Markdown output: `--to gfm`,
`gfm+raw`, `markdown`, `commonmark`.

### Plain text: `--to txt`

```sh
pdfmd report --to txt                # report.txt; the same as -o report.txt
pdfmd report --to txt --columns=100  # Pandoc's wrapping, 72 columns unless you say otherwise
pdfmd report --to plain              # Pandoc's own plain writer, as it was
```

`--to txt` is the flat build of `--to gfm` written by Pandoc's plain writer: includes, parts, `::: {.csv}` tables,
pandoc-crossref, citations, raw HTML and LaTeX and your filters all run first. What a text file shows: the title, the
author line and the abstract, then headings underlined with `=` (level 1) and `-` (level 2) and numbered when the
document numbers its sections; `Table 1. caption` above a table and `[Figure 1. caption]` for a figure; a link as
`words <https://address>` (just the words when they are the address, or the link points into the document); no `**` or
`_`; Unicode sub/superscripts (`H₂O`, `x²`, else `_(..)` / `^(..)`; `--gfm-scripts drop` or `ascii` change that, `html`
means `unicode` here); math as Pandoc's plain writer sets it (`E = mc²`). A picture cannot be shown: its caption stands
for it, and a Typst or LaTeX picture piece is left out with a `WARN`. `pdfmd-options: {txt: {scripts: unicode, title:
true}}` holds the settings. Until 3.26.7 `--to txt` and `-o x.txt` meant Pandoc's own plain writer; that is `--to plain`.

### Calculations inside the text: `{=}`, `{ans}` and `::: calc`

pdfmd can compute the numbers of a lab report (or any document) for you, so a result is never typed by hand and a changed input
changes every place that uses it (3.30.4 to 3.30.8; needs Pandoc, the built-in renderer shows the source as written). It has its
own small arithmetic parser and **runs nothing** (no R, no Python, no `load`), so it is safe on a file from anybody.

**1. Inline code followed at once by `{=}` is replaced by its value**

```markdown
Since `2026 - 2006`{=} years have passed, the angle is `sin(30*deg)`{=} and `round(4/3 * pi * 2.5^3, 1)`{=} cm3.
```

gives "Since 20 years have passed, the angle is 0.5 and 65.4 cm3." Inline code without `{=}` and code blocks are never touched.

**2. `{ans}` inside the span prints the whole text with the value put in** (the text is kept exactly as typed)

| You write | The document says |
|---|---|
| `` `2 - 4 = {ans}`{=} `` | 2 - 4 = -2 |
| `` `V = 20.60 - 0.00 = {ans:2dp} mL`{=} `` | V = 20.60 - 0.00 = 20.60 mL |
| `` `C = n / V = {ans:4sf} M`{=} `` | C = (the text) = 0.02027 M, and C is stored |
| `` `A = 4 - 2`{=} `` | nothing: A is only stored |
| `` `A`{=} ``, `` `A * 2`{=} `` | the value of A, of A * 2 |

The expression is what stands between the last `=` before `{ans}` and that `= {ans}`; everything before it is a label. A name is
stored when it is a plain identifier (letters, digits, `_`: `C_EDTA`, `ppm1`) standing alone, or the word after a `:` `;` or `,`
(`Run 1: V = ...` stores `V`), and it is followed by `=` or by `<-` (R's assignment: `` `t18 <- 2.10092204`{=} ``,
`ppm1 <- C_dil * V = {ans:2dp}`; the `{ans}` still goes after the last `=`). Text between the expression and the `=` breaks it
(`so 2 + 2 = {ans}` is an error: `so` is not a number), and units go after `{ans}`, never inside an expression.

**Constants typed as lines of a `::: calc` div** (3.35.53). In a `::: calc` div a line with no `{ans}` that is a name, `=` and a
number (or any expression that begins with a digit, a point, a sign or a parenthesis) stores the name and prints as written, with no
second `= value`; a unit after the expression stays text:

```markdown
::: calc
M_Ca = 40.078 g/mol
T <- 273.15 + 25
n = m / M_Ca = {ans:3sf} mol
:::
```

`M_Ca = 40.078 g/mol` prints as it is and `M_Ca` is 40.078 from then on (anywhere in the document, like any name). `T <- 273.15 + 25`
stores `T` and the line is not printed at all (a `<-` line is the quiet form; a line with an answer, `T <- 273.15 + 25 = {ans}`, prints
as usual). The expression is the longest run of words that reads as one, and what follows it has to start with a letter or a symbol
(`g/mol`, `°C`, `µL`); a line that does not read this way is prose and stays as it is, so `Result = good` or `1 mol = 6.022e23
particles` define nothing. A `<-` line that cannot be evaluated, or an `=` line whose expression names something undefined, gives the
usual warning (`calc-line`) and stays as written. `x = a * b` with names and no `{ans}` is still just text: add `= {ans}` to calculate
it. Since every such line defines a name, `pdfmd --check` lists redefinitions of a name typed this way too. A hidden
`::: {.calc .hide}` div and a statements block keep their own rule (the unit goes after a `#`).

A printed `<-` is the arrow U+2190 (`x <- a * b = {ans}` prints `x ← a * b = 6`, in every writer; typeset maths draws an arrow
too). `calc: {arrow: false}` keeps the typed `<-` (`x <- a * b = 6`). The text face of STIX Two, pdfmd's default font, has no
U+2190: a LaTeX PDF (LuaLaTeX, XeLaTeX) draws just that character from another font (STIX Two Math) and keeps the document's
font; Typst and WeasyPrint draw it from STIX Two Math as well, and a browser or Word picks a font for it itself.

**More than one `{ans}` in a span or a line** (3.30.8). After text that does not end in `=`, a second `{ans}` prints the value just
shown in its own format: `n = t^2 * R^2 / e^2 = {ans:1dp}, so {ans:0dp}` gives "... = 94.1, so 94". After text that ends in `=`
it is a new calculation, and its expression is the longest tail of that text that reads as one, so the words before it are prose:
`n = 9.7 * 9.7 = {ans:1dp}, so round(n) = {ans:0dp}` gives "... = 94.1, so round(n) = 94", and `so k = round(n) = {ans:0dp}` stores `k`.

**3. Names (variables) keep the full value**, not the rounded one: `C_Ca = n_Ca / V = {ans:4sf}` shows 0.02039 but stores 0.020386...,
so `` `C_Ca * 2`{=} `` uses the full number and the numbers on the page cannot drift from one another. A name is found
anywhere in the document, parts included (Results in `45-results.md` may cite what `50-calculations.md` defines). It means the nearest
definition above the place that uses it, else the first one below; defining a name again is allowed (`Run 2: V = ...`) and
the later uses see the later value. A name remembers the digits it was defined with, so `` `C_Ca`{=} `` prints 4 significant figures too.
A name that is a function or constant (`pi`, `sqrt`, `deg`) is refused.

**4. A `::: calc` div does the same for its lines without any backticks**

```markdown
::: calc
Run 1: V = 20.60 - 0.00 = {ans:2dp} mL.\
C_EDTA = 0.4179 * 0.05000 / (100.09 * 0.5000 * V / 1000) = {ans:4sf} M

Run 2: V = 41.11 - 20.60 = {ans:2dp} mL.
:::
```

Only a line that holds `{ans}` is calculated; every other line, and the rest of the document, is plain text. `::: calc` and
`::: {.calc}` are the same (as in Pandoc); `{#id .calc}` keeps its id. Up to the last `{ans}` a line has to be plain text; a
line with bold, a link or math there is left as written with a WARN. **What follows the last `{ans}` is copied as it is**:
`y = 2 + 2 = {ans:1dp} ppm \ce{Ca^2+}`, `... {ans} mol L^-1^`, `... {ans} **M**`, `$..$` all print as typed. A `` `...`{=} `` span
works inside the div too (`a = 1 + 1 = {ans:1dp}, so `a * 10`{=0dp}`), read in the order of the text, so it sees the definition of
`a` above it and not a later one; the div's names are the document's names.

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

**5. The numbers put in: `{subs}`** (3.30.8). A lab report shows a calculation twice, with the names and with the numbers. Put
`{subs}` between two `=` signs and pdfmd writes the expression with each name replaced by its value:

```markdown
ppm1 = C_dil * V / 100.0 * 40.078 * 1000 = {subs} = {ans:2dp} ppm
```

prints `ppm1 = C_dil * V / 100.0 * 40.078 * 1000 = 0.002039 * 34.41 / 100.0 * 40.078 * 1000 = 28.12 ppm`. Each number is written in
the digits its name was defined with (`{ans:4sf}` gives 0.002039, `{ans:2dp}` gives 34.41; a name defined by a hidden span uses
`calc: {digits}`), but **the computation always uses the full values**, so the printed numbers may add up to a result that differs
in the last digit from the printed one (a report says so once: "values are kept unrounded in the computation and rounded only for
display"). Literals, operators, functions, `pi` and `deg` stay as typed; a negative value gets parentheses unless nothing
before it could be taken for a sign (`(-0.5)^2`). It works in a span and in a `::: calc` line.

To have it everywhere, set `calc: {subs: true}`: every `{ans}` that follows an expression holding names gets the substituted copy
in front of it, without typing `{subs}`. An expression with no names (nothing to put in), a lone name, and a second `{ans}` that
only repeats a value get no copy. For one line, `{subs}` forces it and `{nosubs}` (or `{subs:off}`) stops it.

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

**Typeset, not typed: `calc: {typeset: true}`** (3.32.14, off by default). A calculation line prints as a formula instead of the text it was
typed as: `Total DNA: m = c_s * V_el = {subs} = {ans:2dp} ng` becomes *Total DNA:* m = c<sub>s</sub> · V<sub>el</sub> = 28.07 · 75 = 2105.25 ng, with
real subscripts and a centred dot, in the maths font of the document. The line is split in three: the label before the first name (`Total DNA:`,
`Run 1:`) stays text, the formula (from the first name to the value) becomes maths, and what follows (the unit) stays text, tied to the value by a
no-break space. It applies to `{=}` spans that print a calculation, the lines of a `::: calc` div and the lines of a ```` ```{=calc} ```` block; a
value on its own (`` `c_s`{=} ``, `` `2 + 2`{=} ``) stays a plain number in the sentence, and a table's cells are not touched.
The rules: a name splits at its `_`: `V_el` is V with an upright *el* below, `c_s` is c with an italic *s* (one letter is an index, a longer
word a label; several words after the base share one subscript, `k_DNA_x`), and digits after the letters are a subscript too: `A260_s` is A with *260, s*; `C_EDTA` is C<sub>EDTA</sub>; a name that is a Greek word
(`rho`, `mu`, `Delta`, `pi`) is the letter; any other word (`ppm`) is upright. `*` is a centred dot, `^` a superscript (`x^(n+1)` loses its
brackets), `|a - b|` bars, `sqrt` `cbrt` `abs` `floor` `ceil` `factorial` their signs, `sin` `ln` `log` `exp` the usual operator names, other functions
(`round`, `mean`, `qt`) upright, `1.2e-5` is 1.2 × 10<sup>-5</sup>, `Inf` is ∞. Each `=` starts its own piece of maths with a space before it, so a
long line breaks in front of an `=`. It is the document's own maths (LaTeX, Typst, HTML, Word and OpenDocument typeset it); Markdown, GitHub
Markdown and the plain-text writers have no maths and keep the text as typed. A formula that cannot be typeset prints as text, with one `WARN  calc:`.
Only what the document shows changes: the values, `calc: {export: ...}` and `--check` are the same either way.

**Display mode: `calc: {typeset: display}`** (3.32.15). The line above keeps its label and unit as ordinary text around the maths. With
`display` each line of a `::: calc` div or a `{=calc}` block is one centred display formula instead, `\[ ... \]` (`$$ ... $$` in Markdown
terms), and the label and the unit go inside it as `\text{...}`: *Total DNA: m = c<sub>s</sub> · V<sub>el</sub> = 2105.25 ng*, centred, set in
the maths font. A unit that is itself maths (`ng/$\mu$L`) is taken in too. A `{=}` span inside a sentence stays inline: a display formula
would split the sentence. The price: a display formula does not wrap, so a very long line runs past the margin where inline mode would
break it in front of an `=`; use `{subs}` sparingly there, or keep `typeset: true`. A line with anything but text and maths after its last
`{ans}` (emphasis, a link) is typeset inline instead. `--calc-typeset display` and `PDFMD_CALC_TYPESET=display` do the same for one run.

**Upright or italic, your choice: `typeset-upright` and `typeset-italic`** (3.32.16). The default is by length: a one-letter piece of a name is a
variable (italic), a longer one is a word (upright). A *piece* is the letters of a name's base or one word after an underscore: `V_el` has the pieces
`V` and `el`, `A260_s` has `A` and `s` (digits are never styled). To go against the default, list the pieces:

```yaml
pdfmd-options:
  calc:
    typeset: display
    typeset-upright: [V, s]    # V_el: an upright V; c_s: an upright s
    typeset-italic: [el, DNA]  # V_el, k_DNA: the word in italic
```

An upright piece is `\mathrm{...}`, which sets the letters in the roman face of the maths font, as one word and without the spaces TeX puts
between variables (spaces inside the braces are ignored); an italic word of several letters is `\mathit{...}`, a real italic word (the bare letters
`DNA` would be three variables, D N A). It applies wherever the piece stands, in every name and every line of the document. A list or a
comma-separated string; `--calc-typeset-upright V,s` / `--calc-typeset-italic el,DNA` and `PDFMD_CALC_TYPESET_UPRIGHT` / `_ITALIC` do the same for a run. A piece in both
lists, or one that is not letters (`V_el`, `A260`), is an error. Greek names are not styled: LaTeX's `\mathrm` does not make a Greek letter upright. A list or marker that names a Greek piece (`{upright: alpha}`) says so in a build that typesets, with the warning `calc-greek-style` (`--mute calc-greek-style` accepts it); the formula keeps the writer's default style.

For one line only, write the same thing in its text (3.32.17): `{upright: s, V}` or `{italic: el, DNA}` anywhere in a `::: calc` line, a ```` ```{=calc} ````
line or a `{=}` span: `Total: m = c_s * V_el = {ans} ng {upright:s}` sets the *s* of `c_s` upright in that line and nowhere else (every
`s` of the line, not one of them: a piece looks one way in a line). The marker is taken out of the output with its space. It beats the document's lists; the same
piece in both markers of a line is an error. Spaces around the comma-separated pieces are allowed.

*Known limitations of the styling (open, listed in `TODO.md`):* Greek names (warned about since 3.35.56, not styled) (`\alpha`, `V_\mu`) cannot be set upright or italic, because `\mathrm` does not
reach Greek letters in LaTeX (the glyph is missing) and the upright Greek commands of unicode-math are not shared by texmath and pdflatex. A marker styles every
occurrence of its piece in the line.

**6. Many definitions at once, and constants from a file** (3.30.11). Hidden `` `name = value`{=} `` spans work for a few values; for
a dozen use a block of statements, one per line, each as the text of a span (`=` or `<-` stores and prints nothing, a line with `{ans}`
prints, blank lines are skipped, and a `#` starts a comment, a whole line or the end of one):

````markdown
```{=calc}
t13 = 2.160369       # qt(0.975, 13)
t18 = 2.100922
C_dil = C_EDTA * 50.00 / 500.0 = {ans:4sf} M
```
````

Only the last line is printed. ```` ```{=} ```` (an empty format) means the same: Pandoc does not read it as a block, so pdfmd reads
the lines again from your file (a document read from standard input has no file: write `{=calc}` there). The span spelling
`` `x = 2`{=calc} `` is the same as `` `x = 2`{=} ``. A `::: {.calc .hide}` div (or `.hidden`) holds statements in the same way and
prints nothing; its lines are read as Markdown, so the raw block is safer when an expression has `*` or `_` in it. Not the same
thing: ```` ```{.calc} ```` is a code block with a class, shown as code and never calculated, which is how to show calc source.

Plain `::: hide` / `::: {.hide}` blocks and `[text]{.hide}` spans are read by pdfmd's filters,
then removed from every output, including HTML's file contents and the built-in renderer. Calc definitions inside still
work in later calculations (calc needs Pandoc). A TeX block or formula consisting only of macro definitions
can define commands for later maths in a Pandoc build. Hidden headings stay out of the generated
contents. Automatic heading IDs omit hidden spans. Authored Markdown heading IDs stay intact.
Hidden-only citations stay out of the citeproc bibliography, and folded HTML
callout titles omit hidden spans. A reference to a hidden label warns. `--show-hidden` or
`pdfmd-options: {show-hidden: true}` prints them as ordinary content (default off; also in `--setup`), so the same source
can make a student copy and an answer key. Plain `.hidden` divs and spans are left alone because Quarto uses them
for math macros (for example, `$$ \def\RR{{\bf R}} $$` inside `::: {.hidden}`). Calc's `::: {.calc .hide}`
and its `.calc .hidden` alias remain silent. The attached source keeps the blocks and warns that the hidden answers travel with it. Choose
`strip-comments: [markdown, hidden]` or `{hidden: true}` (`--strip-comments-in hidden`, also in `--setup`) to remove them
from the attached or assembled copy. `strip-comments: true` keeps hidden content; the `hidden` kind (alias `hide`) is opt-in and acts only on `.hide`.
`--keep-comments-in hidden` keeps it for a run. Calc-hide statement blocks stay. No warning with `show-hidden` on or
`hidden` stripped. If stripping loses calculator names used outside, a NOTE names them: the restored source will not
define them.

Set `pdfmd-options: {comment-blocks: true}` to make `::: comment` blocks inert. They are
blanked before the reader, calculator, filters, dependency discovery and
`--check`. Nested divs and fences may occur inside them. `--show-comments` and
`--show-hidden` leave these blocks blank. `--attach-source` keeps their text for
restore. The setting is off by default and is available in `--setup`.


To keep the values in one citable file, `calc: {constants: tables/constants.csv}` (or `--calc-constants FILE`) loads a CSV before the
document is read, with the columns `name,value[,digits[,note]]` (a header row is fine; comma, semicolon or tab; `#` lines are skipped):

```csv
name,value,digits,note
t18,2.100922,4sf,"R qt(0.975, 18)"
stock,0.1000,,stock concentration
```

The text then writes `` `t18`{=} `` or `` `x = t18 * stock = {ans}`{=} ``. `digits` is the format `{subs}` and a bare `` `t18`{=} `` show
for that name. The file is looked for beside the document, then beside its metadata files, then in the current folder. With `--attach-source` (or `--keep-source`, or `--embed-metadata files`) the file travels with the
source, even when only a metadata file names it, and `pdfmd --restore` puts it back. A document that
defines the same name again gets the usual WARN. Statistics: `qt(0.975, 18)` is also built in (see the functions below), so a
constant that a function gives needs no file.

The mirror of that file is the export: `calc: {export: tables/results.csv}` (or `--calc-export FILE`, `PDFMD_CALC_EXPORT` for `-j` workers)
writes the names of the calculator after a build that evaluated some, one row per name with the value of its **last** definition at
full precision (`%.17g`) and its digits (`4sf`, `2dp`, or empty), sorted by name:

```csv
name,value,digits
V,11.82,2dp
n,0.86749999999999972,3sf
```

It is read back by `constants` as it is (that is the format), so the results of one report can be the inputs of the next. It is an
output, written beside the document unless the path is absolute, replaced whole (never half-written), and it does not travel with
`--attach-source`; a value that is not a finite number is left out. A part built alone writes it only with the names from the parts
above it in (`seed-calc`, see below); otherwise a NOTE says it was not written.

**Digits.** `{ans:4sf}` four significant figures (trailing zeros kept: 20.60, 0.02027; the digits before the point are never
dropped, 1049 at 3sf is 1049), `{ans:2dp}` two decimal places (digits after the point: burette volumes). After a span a format
works as well: `` `1/3`{=3sf} `` is 0.333. Without any format a value prints as R does: up to 7 figures, `20` and not `20.0`.
The default for a whole document is `pdfmd-options: {calc: {digits: 4sf}}`.

**Operators:** `+ - * /`, `^` and `**` (right to left, so `-2^2` is -4), `%` and `%%` (remainder, `-7 % 3` is 2), `//` and `%/%` (floor
division, `7 // 2` is 3), parentheses, `|a - b|` (absolute value), and a `%` with no number after it is a percent sign, a label:
`0.5 / 4 * 100%` is 12.5. `×`, `·`, `÷` and `−` work. **Numbers:** `12`, `.5`, `6.022e23`. **Constants:** `pi`, `deg` (= pi/180), `Inf`.
**Functions:** `sin cos tan cot sec csc` and `asin acos atan acot` (radians; `atan(y, x)` for two arguments),
`sinh cosh tanh asinh acosh atanh`, `sind cosd tand` (degrees in) and `asind acosd atand` (degrees out), `exp ln log` (`log(x, base)`),
`log10 log2 sqrt cbrt abs sign floor ceil trunc`, `round(x, digits)`, `min max` (any number), `hypot factorial`. **Statistics** (3.30.10, lower tail, as in R): `qnorm(p)` and `pnorm(z)` for the normal
distribution, `qt(p, df)` and `pt(t, df)` for Student's t. `df` may be a fraction (a Welch value such as 13.947) or `Inf`, so
`t = qt(0.975, 18) = {ans:4sf}` prints 2.101 and `qt(0.975, df_w)` takes a name; `qt` is good to about 1e-12 and agrees with
R's to the 12 figures it prints. **Summaries of a few numbers** (3.30.20; the numbers are written out or names, `mean(R_A, R_B2)`):
`sum mean median ss`, `var sd stdev sem` (the sample ones, n - 1), `rsd` (the relative standard deviation **in percent**: `rsd(10, 12, 11)` is
9.09), `ci(0.95, x1, x2, ...)` (the half-width of the confidence interval, t * s / sqrt(n)), `gstat(x1, x2, ...)` (Grubbs' G, the largest
|x - mean| / s) and `gcrit(n, 0.05)` (its two-sided critical value, as SciPy and the usual tables give it). `They are
~`R_E4 / mean(R_A, R_B2)`{=0dp} times lower` works as written. These names may still be used for variables (`mean = 5`
and `mean(1, 3)` side by side); the older function names stay reserved. Angles are in radians
unless the name ends in `d`: `sin(30*deg)` and `sind(30)` are both 0.5. A trig result closer to 0 than 1e-15 is 0 (`sin(pi)`).

**`round` goes to the even digit on an exact half, as R and Python do** (`round(2.5)` is 2, `round(3.5)` is 4, `round(0.125, 2)` is
0.12). For half away from zero (2.5 is 3) set `calc: {round: away}`.

**Settings.** Under `pdfmd-options:` (a document, a folder's `metadata.yaml`, the config file; `pdfmd --setup` has the same rows):

```yaml
pdfmd-options:
  calc:
    enabled: true     # false (or `calc: off`) leaves every {=} and ::: calc as written
    digits: 4sf       # the default format: 4sf, 2dp; empty = as R prints
    round: even       # or away
    exp: false        # expand aggregates with names, then values
    shorten: true     # shorten long expansions with an ellipsis
    arrow: true       # false keeps the typed `<-` instead of the arrow (U+2190) in a printed calculation line
    subs: false       # true puts the numbers into every calculation, see 5
    typeset: false    # true: each calculation as inline maths (names with subscripts, a centred dot); display: a centred formula per line
    typeset-upright: []   # pieces of names a typeset calculation sets upright, e.g. [V, s]
    typeset-italic: []    # pieces it sets italic, e.g. [el, DNA]
    noindent: lines   # the calculation lines of a ::: calc div have no first-line indent, its prose keeps the document's;
                      # true: no paragraph of the div is indented; false: the whole div gets the document's
    space: 0.75em     # room above and below a ::: calc div (pt, mm, cm, in, em); off for none
    align: left       # or centre: the lines of a ::: calc div centred
    constants:        # a CSV of named values (name,value[,digits[,note]]), see 6
    export:           # a CSV the names are written to after a build (name,value,digits), the mirror of constants
```

On the command line: `--calc` / `--no-calc`, `--calc-digits 4sf`, `--calc-round away`, `--calc-subs` / `--no-calc-subs`, `--calc-typeset [inline|display]` / `--no-calc-typeset`, `--calc-typeset-upright V,s`, `--calc-typeset-italic el,DNA`, `--calc-noindent [lines|all]` / `--no-calc-noindent`, `--calc-space 0.75em|off`, `--calc-align left|center`, `--calc-constants FILE`, `--calc-export FILE` (the command
line wins over the document).

**When it cannot calculate** (an unknown name, `1/0`, `asin(2)`, a name that depends on itself, `{ans}` without an `=` before it, a
wrong format) the text is kept as written and pdfmd prints one `WARN  calc: ...` naming it and the reason; nothing is dropped
silently. Not done yet: calculating plain prose without `{=}` or a div, `$..$` math, statistics on a column of a table, a mode that
checks a number you typed, spacing the operators for you (`C=n/V` printed as `C = n / V`),
`.qmd` spellings. [docs/recipes.md](recipes.md) 1.11 has the same in recipe form.

**A part built alone sees the names of the whole document, in document order** (3.30.19 for the parts above it, 3.31.44 for the parts
below it). `pdfmd report#60` builds the Discussion without the Calculations, so a `` `mean_A`{=2dp} `` there has nothing to find; pdfmd
therefore has Pandoc read the whole document (the scaffold, then every part, the ones built marked) with the calculator only, nothing
typeset (about a second), and the build starts from the names that came out. The rule is the full build's: a use sees the nearest
definition above it, else the first one below it, and each value is the one the full build computes at that place, at full precision
and with the digits it was defined with. Take an introduction that defines `x = 2`; a procedure that prints `x` and `y`; calculations that
define `y = x * 2` and then `x = 3`; a discussion that prints both. Built alone, the procedure prints 2 and 4 (`y` is not defined yet
there, so it is the first definition below, computed while `x` was still 2), and the discussion prints 3 and 4, as the full build does.
A name the part defines itself always wins over the other parts. The same holds for a section of an ordinary document (`doc#procedure`),
with the sections above and below. Nothing is stored between builds, so editing part 50 and building part 60 shows the new number at
once. The build says `NOTE  calc: 128 names taken from parts 10-50, 3 from parts 70-90 (defined below) (evaluated, not typeset)`.
`pdfmd-options: {seed-calc: off}` or `--seed-calc off` gives both up (a name defined in a part left out is then undefined, with the WARN
above); `auto` (the default) and `scan` are the same. Non-adjacent selections (`report#20+40`) replay skipped
parts' defining calc statements as hidden content at their original positions. Part 20 therefore sees `x = 2`, and part 40
sees `x = 3`, just as in a full build. Skipped prose, tables and answers print nothing. Document-level `calc:` constants
keep their usual place before the text; a part's own leading front matter is discarded, as in a full build.

**A table of names** (3.30.20). The shortest form is a div that holds the names: `::: calc-table`, a line `t# tinf`, and `:::`. It makes a real
table of the names (`*` any run of characters, `?` one character, `#` a run of digits, so `t#` is t1, t2, t10 and not `t_welch`; a pattern
lists its names in natural order, t2 before t10; a plain name stands where it is written), each with its value in the digits it was defined with, or `digits="3dp"` for all.
`labels="t1=$t_{1}$; V=Volume, mL"` replaces the name in the first column (Markdown and math work; without `name=` the labels go to the rows
in order); `head="none"` leaves the header out; a caption is a line inside the div, `Table: Student's *t*, 95%` (or `: Student's *t*, 95%` after a blank line, or `caption="..."`); something to
cite needs the braces, `::: {#tbl:t .calc-table}`, with the names and the caption in the div as before (`names="t# tinf"` also works, and then the
other classes and attributes of the div go to the table). `head="Symbol; Value"` and `labels` are attributes too. A name counts as defined at the place of the div, as it does for a span there, so a table in an appendix shows the last value and one
before the definitions shows the first. The braces take only `.class`, `#id` and `key=value`: `{.calc-table t*}` is not a div for Pandoc, and
pdfmd says so with one WARN that gives the spelling. Anything that cannot be listed (a name that is not defined, a pattern
that matches nothing, a value that cannot be computed) gives one WARN naming it and is shown as `?` or left out; a div without names prints
its own code where it stands.

### Read it in the terminal: `--view` and `--to ansi`

```sh
pdfmd --view report                  # styled text in the window, through a pager when it is longer
cat notes.md | pdfmd --view          # a pipe is read as Markdown (also: pdfmd --view -)
pdfmd --view a.md b.md               # one stream, a dim rule with each file's name above it
pdfmd --view                         # the Markdown files here; with none, type or paste and press Ctrl-D
pdfmd report --to ansi               # report.ansi, the same text with its escape codes (also -o report.ansi)
pdfmd report --to ansi -o - | less -R   # -o - is standard output, for any format
```

What the window shows: headings, **bold**, *italic*, `code`, ~~strike~~, links, lists with their numbers, block quotes, code
blocks, rules, footnotes at the end, and every table as a box grid (a rule between rows, a bold header, columns as wide as
their widest cell, right- and centre-aligned as the table says, cells wrapped to the window when it is narrower, wide
characters counted as two; a cell that spans columns or rows is drawn across them, its text wrapped to the merged width, the
borders inside it left out, and the crossings drawn as the neighbours ask: `┬ ┴ ┼ ├ ┤`; with no Pandoc a Markdown pipe table cannot
span, and an HTML `<table>` with `colspan`/`rowspan` is how a span reaches the built-in parser). The text is wrapped to the window's
width (`--width N` for another; 120 when there is no window). Fenced code with a language (`python`, `bash`/`sh`, `json`,
`yaml`, `c`, `cpp`, `java`, `javascript`, `rust`, `go`) has its keywords, strings, comments and numbers in colour; any other
language, and every block when colour is off, stays as it was.
Math is text: `$\Delta G = -RT\ln K$` becomes `ΔG = − RT ln K` with the variables in italic, `Mg^{2+}` becomes `Mg²⁺`, a
fraction `(a+b)/(c+d)`. A formula on its own line (`$$..$$`) is centred and **stacked** where it can be: `\frac{a}{b}` on three
rows with a bar as wide as the wider part, `\sqrt{x}` with an overbar (`\sqrt[3]{x}` with its index), `\sum`, `\prod`, `\int`
and `\lim` with their limits above and below; everything else in the formula is set as the linear form sets it, and a formula
with something that cannot be stacked (an `aligned` block, a script on a fraction) stays linear whole. Inline math stays linear.
A picture is `[image: alt] (path)`.

It is a build like any other, so discovery, metadata files, filters, citations and `\ce{...}` apply first (pdfmd reads
Pandoc's AST; `--to ansi` writes the result to a file, `--view` to the screen). `--view` is `--to ansi -o -` plus a pager:
`$PDFMD_PAGER`, else `$PAGER`, else the pager command you set (`pdfmd-options: {pager_command: "bat --paging=always"}`, in the
config, or a row in `pdfmd --setup`; since v3.36.43 in a document or its folder only with the permission `tool-paths`, since it is a command that is
started; the environment variables win over it), else `less -FRX`
(it quits at once when the text fits the screen); `--no-pager`, `pdfmd-options: {pager: false}` or a row in `pdfmd --setup` turns
the pager off. The styling is kept when the output is piped
(`pdfmd --view x.md | less -R`) and removed by `--colour never` or the `NO_COLOR` variable; `-o -` into a pipe is plain unless
`--colour always`. A link is `words (address)`, or a clickable link in a terminal that draws them (iTerm2, WezTerm, Ghostty,
VS Code) when the text is not paged. The notes of the build (`OK`, `DEFAULTS`) stay off the screen unless it failed or you
gave `--verbose`; everything else a build prints goes to standard error, so standard output is the document and nothing
else. `--view -o x.ansi` saves the file and shows nothing; `--view` with another `--to` is refused.

`pdfmd -` is the same idea for an ordinary build: the Markdown on standard input is built like a file, and the result is
`stdin.pdf` in the current folder by default. Other formats selected by `--to` or `pdfmd-options.default-output`
use the same `stdin` basename unless `-o` gives a name. The text sits in a
hidden file in the folder while the build runs, so a relative picture or include resolves there, and the OK line calls it
`stdin.md`. It must be UTF-8 text: a PDF, an Office file or an e-book piped in is refused by name (save it and name the file). Plain `pdfmd` never reads standard input, a pipe included (a script's inherited pipe looks the same, so it builds the Markdown files of the folder, or says there are none and names `pdfmd -`); name the `-` when the pipe is the document.

```
echo '# Hi' | pdfmd -                 # stdin.pdf
cat notes.md | pdfmd - --to docx -o notes.docx
```

Limits: a formula of anything but fractions, roots, sums, products, integrals and limits stays linear (no tall brackets, no
matrices); raw LaTeX, HTML and Word pieces are left out (`--verbose` counts them); code is coloured by a small tokenizer, not a
parser (keywords, strings, comments and numbers, nothing finer). Without Pandoc the built-in parser reads the Markdown, so no filters, citations, footnotes or metadata files.

### ASCII only: `--to ascii`

```sh
pdfmd report --to ascii               # report.ascii.txt: no byte above 127
pdfmd report --to ascii:gfm           # report.ascii.gfm.md (also ascii:markdown, commonmark, rst, org, asciidoc, plain)
pdfmd report -o notes.ascii.txt       # the name asks for it, as notes.gfm.md asks for --to gfm
pdfmd report -o notes.ascii.rst       # any text ending after .ascii: .gfm.md, .md, .rst, .org, .adoc
pdfmd report --to ascii --ascii-missing escape    # what has no ASCII form: \u65e5 instead of ?
```

For a terminal, an old mail gateway, a legacy system. The build is that of the format after the colon (`txt` when there
is none), with the words mapped to ASCII before the writer sees them, so the writer escapes what the new spelling needs:
a `−` at the start of a line that becomes `-` is written `\-`, not taken for a list; a table's columns are measured on the
ASCII text. What is mapped, in this order: punctuation and spaces (curly quotes, `—` as `--`, `…` as `...`, no-break
spaces, soft hyphens), symbols (`≤` `<=`, `±` `+/-`, `→` `->`, `°` `deg`, `½` `1/2`, `©` `(c)`), Greek letters by name
(`α` `alpha`, `Δ` `Delta`, `μm` `um`; a Greek word is spelt: `Σοφία` `Sophia`), Cyrillic with its case (`Привет`
`Privet`), accents (`é` `e`, `ß` `ss`, `ł` `l`), subscripts and superscripts (`H_2O`, `x^2`, `CO_3^(2-)`; `--gfm-scripts
drop` writes `H2O`), then the romanization packs for Hebrew, Arabic, Armenian, Georgian, Korean and Japanese kana, and
Chinese and the rest when `pypinyin` or `anyascii` is installed (`pdfmd --install translit`). Math stays TeX, with macros
(`$\alpha \geq 2$`); a link's address is percent-encoded (`%C3%A9`), not spelt. A character with no ASCII form is
counted and named in a `WARN`, and written as `?` (`--ascii-missing question`, the default), as `\uXXXX` (`escape`), as
nothing (`drop`), or the file is not written at all (`fail`); `pdfmd-options: {ascii: {missing: escape}}` sets it per
document. `--keep-source` on an ASCII file keeps the source packed (the readable form would be Unicode). It applies to text
formats only: `--to ascii:docx` is refused.

### Word and OpenDocument output

Plain Pandoc ignores `papersize`, `geometry`, `mainfont` and `fontsize` when it writes `.docx`
or `.odt`: you get a Letter page in the default fonts. pdfmd writes them into the *reference
document* Pandoc builds the file from, so the page and the text follow the same front matter as the PDF:

| Front matter | In the Word file |
|---|---|
| `papersize: a4` (also `letter`, `legal`, `a5`, `b5`..., `classoption: [a4paper, landscape]`) | page size and orientation |
| `geometry:` (a list, `margin=2cm`, `top=1in,left=...`, `paperwidth=...`) or `margin:` | page margins |
| `mainfont`, `sansfont`, `monofont`, `CJKmainfont`, `fontsize`, `linestretch`, `lang`, `indent` | body, heading and code fonts, sizes, line spacing, language, first-line indent |

A `.docx` carries font *names*, not fonts, and the person opening it has Times New Roman, not
STIX Two Text. So well-known fonts Word does not ship are mapped to the closest one it does (STIX
Two Text, Libertinus, Latin Modern to Times New Roman; Helvetica Neue, Inter to Arial; Monaspace
Neon, JetBrains Mono, Menlo, Fira Code to Consolas), with an `AUTO OFFICE` note; `office: {fonts: exact}` keeps
your names. Without any of these keys pdfmd's own look applies: black bold headings sized like a LaTeX
article, a centred title block, booktabs-style table rules, Times New Roman and Consolas.

**Your own template.** A reference document decides the page and fonts itself, and pdfmd then
changes only what the document's `office:` block names. It is found, in order, as
`office: {reference-doc: FILE}`, `<name>-reference.docx` or `reference.docx` (`.dotx` works too,
`.odt`/`.ott` for ODT, `.pptx`/`.potx` for slides) beside the document, in its `metadata/` folder or
beside its metadata files, and finally in `~/.config/pdfmd/`. Pandoc's own `--reference-doc` is left
alone. Only builds whose output is `.docx`/`.odt`/`.pptx` look for one. `pdfmd --init-reference`
writes `reference.docx` (also `odt`, `pptx`): Pandoc's styles with pdfmd's look, to restyle in Word.

A template keeps its own style names. `office: {styles: {Heading1: LRH1, BodyText: LRNormal, Table: TableGrid}}`
makes the Heading 1, Body Text and table Pandoc writes look like the template's own `LR H1`, `LR Normal` and
`Table Grid` (a missing Pandoc style is created from the source); `office: {replace: {NULAB-KICKER: "Course
wording"}}` rewrites text in the template's headers and footers; `office: {title-page: true}` gives the first
page a page of its own, without header or footer.

Replacement values may name metadata: `office: {replace: {NULAB-KICKER: "$course$ $term$"}}` fills the running
head from the built document, including front matter, metadata files and values set by the office profile's
`pandoc` hook. `$$` writes a literal dollar. Missing or empty fields give empty text; values containing dollars
have their spaces collapsed and ends trimmed. Values without dollars keep their literal text and spacing.
Metadata text is XML-escaped. Metadata replacements also work in Word's other XML parts and in OpenDocument
headers and footers (including the Pandoc ODT route).

**A LaTeX package can tell pdfmd about itself.** Beside a package's `.sty` (or in an `office/` or `pdfmd/` folder there)
pdfmd looks for `<package>-pdfmd.yaml`, and for its Word support: `<package>-reference.docx`/`.dotx`,
`<package>-office.lua` (the profile above) and `<package>-office.yaml` (the `office:` defaults, with `by-option:`
entries for what an option of `\usepackage[opt]{package}` adds). A document that loads the package gets its
defaults and reference document automatically. Lua profiles from project packages need the tool-path permission.

`<package>-pdfmd.yaml` holds `latex-keys:`, the metadata keys the package's macros are filled from
(`experiment: LabExperiment` turns `experiment: Titration` into `\renewcommand{\LabExperiment}{Titration}` after the
preamble). The values are raw TeX, like the contents of `header-includes`.
A package can also put its `office:` section here to keep those settings in one file:

```yaml
latex-keys:
  experiment: LabExperiment
  group: LabGroup
office:
  reference-doc: house.dotx
```

The same file can list `lua:` (Lua filters beside the document besides `<package>.lua`, which a document that loads the
package gets by name anyway), `draft-skip:` (`commands:` that take one argument and `spans:` of a start macro up to its stop
macro, which the label scan's draft pass need not draw, as it skips `chemfig`) and `picture-cache:` (the macro names and the
request-file suffix a package used for the picture cache before the protocol had neutral names, see "For a package author").
pdfmd names no package: all of this is found by reading the packages a document loads, in its preamble files or its
`header-includes:`.

```yaml
pdfmd-options:
  office:
    reference-doc: ../templates/house.dotx   # or leave it to be found
    papersize: a4                            # change just this on top of the template
    fonts: exact                             # keep STIX Two Text and friends as named
    style: plain                             # no pdfmd look (headings, title block, table rules)
```

`--no-auto officeref` turns the search off, `--no-auto officestyle` leaves Pandoc's default alone.

**LaTeX in the document.** Pandoc turns `$x^2$` into a Word equation and drops everything else of
LaTeX. For `.docx` and `.odt` pdfmd adds a filter that makes it native where it can:

- `\ce{Ag+(aq) + Cl-(aq) -> AgCl(s)}` (mhchem) and `\si{\gram\per\mole}`, `\qty{5}{\mL}`,
  `\num{1.5e-3}` (siunitx) become formatted text with real subscripts, charges and units, and, inside
  math, Word equation pieces. `\ce` is read by a port of mhchem's own parser, so it comes out as LaTeX sets it;
  siunitx follows your `\sisetup`, `\DeclareSIUnit`s and unit shortcuts, those of your own packages too. A
  formula with words over its arrow is an equation;
  the same in an HTML, EPUB, Markdown, text or Typst file and a PowerPoint deck, whose writers would drop them;
- `\begin{equation}`, `align`, `reaction`... become Word equations with their number at the right;
- raw `figure`, `tabular`, lists, `\emph`, `\newpage`... are read by Pandoc's own LaTeX reader;
- `\ref`, `\eqref`, `\cref`, `\Cref`, `\pageref` and the "Figure 3." in front of a caption use the numbers
  LaTeX itself gave (pdfmd builds the PDF once, in its cache, and reads the `.aux`; reused while the sources
  are older), with the caption separator (`labelsep=`) and `\crefname`s of your preamble. Each reference is a link
  to what it names. A `\label` in a caption, in a block drawn as a picture or on any line of an equation becomes a
  bookmark there. In OpenDocument a labelled table, figure or div, and a citation's entry in the references, get one
  too, since its writer bookmarks none of them;
- **what is left is drawn by LaTeX**: tikz, chemfig, a house style's own macros, math Pandoc cannot convert are compiled in
  *your document's own preamble* (the same fonts, packages and macros as the PDF, one fragment to a page), and the
  pages go into the Word file as vector pictures: an SVG with a 300 dpi PNG fallback (Word 2016 and later draw the SVG,
  LibreOffice and older readers the PNG). An inline fragment sits on the text's baseline, a wide one is scaled to the
  text width, a figure's caption stays text with its number. `\includegraphics{plot.pdf}` and `![](plot.pdf)` (Word cannot
  show a PDF) are converted the same way. Pictures are cached by content, so a rebuild draws only what changed
  (`pdfmd --clear-cache` empties it). A fragment that will not compile is named in a warning and left out; the rest of
  the document is built. Needs `pdftocairo` (Poppler) and a LaTeX engine; without them the fragments are reported only.
- **a house style's own macros** can be told to pdfmd: `office.lua` (or `<name>-office.lua`) beside the document, in its
  `metadata/` folder or in `~/.config/pdfmd/`, is a small Lua file. Project selections, including automatic
  discovery and `office: {profile: FILE}`, need the tool-path permission. To allow one for a run, add
  `--allow-document-limits tool-paths`. Set `options.office-profile-fallback: true`
  in the user config to use your own configured profile after a named project
  profile is refused. It defaults to off.
  `return {ignore = {"\\LabCaptionBegin"}, commands = {prelab = function(args) return {pandoc.Strong{pandoc.Str("[pre-lab " .. args[1] .. "]")}} end}}`
  says which macros to drop and what the others mean in a Word file (a command may return text, or blocks such as a
  native table); an optional `pandoc = function(doc, helpers)` hook may restructure the whole document. The helpers
  include `inlines(tex)`/`blocks(tex)` (LaTeX read with the filter's own math, `\ce` and `\si` applied),
  `read_file(name)` (a file the document's `\input` would find), `number_caption(table, "table")`, `labels()`,
  `preamble()`, `meta()`, `warn(text)`; a profile can thus build a house table from the package's own data, as nulabreport
  does for `\chemicals`.
- what cannot be done at all is named in a warning (`-v` lists it).

`pdfmd report.md --check-docx` says what a Word build would make native and what it would draw as pictures.
`--summary` reports one combined count across the checked documents. The check names the
environment or macro behind each (`the tikzpicture environment`, `the macro \irspectrum`), without drawing or writing anything: a
quick way to see what is left to give a recipe (see the profile below).

`pdfmd-options: {office: {latex: auto}}` is the default; `latex: images` draws everything LaTeX says as a picture
(formulas, `\ce` and units too, instead of making them native); `latex: off` or `--no-auto officelatex` skips all of it
(Pandoc's own behaviour). `office: {labels: off}` skips the PDF build (numbers are then counted).

The same filter serves the other outputs when LaTeX is the problem: **the soffice fallback** (the Word file above, then LibreOffice: `pdfmd -e soffice report.md` is the `.docx` as LibreOffice draws it) now
keeps the page size, margins and fonts, shows equations and draws what LaTeX can. A **Typst or WeasyPrint PDF** (named
with `-e`, or after LaTeX failed) gets what the document says in LaTeX as native text or pictures instead of nothing,
whenever it has LaTeX they would drop; `raw: {typst: [typst]}` (or `office: {latex: off}`) keeps Pandoc's own behaviour.
HTML and Typst *files* (`-o x.html`, `--to typst`) do it on request (`pdfmd-options: {office: {latex: auto}}`).

### Stopping part-way

`--stop-at` ends the build after a stage; everything before it runs as normal:

```sh
pdfmd report --stop-at markdown   # report.assembled.md: the parts joined into one file
pdfmd report --assemble-only      # the same, shorter
pdfmd report --stop-at tex        # the standalone .tex a LaTeX engine would get (= --to latex)
```

The assembled file holds just the document text (and is marked
`pdfmd-assembled: true`), so pdfmd never joins its parts a second time.

By default it holds just the text. `--embed-metadata` also folds in what pdfmd
finds beside the document (metadata, preamble, Lua filters, and the
bibliography and CSL files the metadata names), so the file no longer needs
them beside it. Inline `references` from the document and its folded metadata
accumulate in the build's citation precedence order. What the text points at otherwise (images, files a preamble
`\input`s) is not embedded: keep it where the document finds it, relative to
the assembled file.

When embedding metadata, pdfmd resolves British aliases for Pandoc keys within each layer before merging the
layers. The assembled file uses Pandoc's spelling and records which layer supplied the value for `--unpack`.

```sh
pdfmd report --merge                                           # everything: one file that builds alone, anywhere
pdfmd report --assemble-only --embed-metadata                  # metadata.yaml, preamble.tex, Lua filters, .bib/.csl
pdfmd report --assemble-only --embed-metadata metadata preamble   # only those
pdfmd report --assemble-only --embed-metadata --lua-mode ref   # name the filter instead of copying it
```

An embedded bibliography keeps only the entries the text cites, as an attached source does
(`--attach-bibliography all`, or `pdfmd-options.attach-bibliography: all`, embeds the whole file); the `.bib`
itself is left as it is.

An embedded Lua filter sits in a `{=pdfmd}` block at the end of the file. A
Lua filter can run any command, so one only runs if this machine's pdfmd
embedded it (otherwise it is skipped with a warning, unless you pass
`--trust-embedded`).

`--lua-mode apply` runs the filters at assembly time instead, so the text
already has their effect (approximate: Pandoc re-writes the text, and a filter
that looks at `FORMAT` is embedded instead). `--unpack` goes the other way:

```sh
pdfmd report.assembled.md --unpack     # filters, preamble and metadata back into report.assembled.unpacked/
```

`pdfmd` finds `report.assembled.unpacked/` beside `report.assembled.md` by
itself (its metadata, preambles and Lua filters), and `--unpack --slim` strips
the unpacked parts out of the assembled file, leaving the lean document plus
that folder.

A document can name its own files and set what to embed, in `pdfmd-options`:

```yaml
pdfmd-options:
  yaml: [base.yaml]        # metadata files (like -y); also `metadata:`, or grouped:
  metadata:
    preamble: my-preamble.tex
    lua-filter: my.lua
  embed: {lua: ref}        # what --assemble-only embeds without the flag
```

Named `pdfmd-options.lua-filter` and `preamble` files are read from the document,
its metadata files, folder layers and the global setup. Each path is relative to
the file that names it. The nearest list replaces lower lists; `lua-filter+:`
and `preamble+:` append instead (`key+=:` is also accepted). Missing effective
files are errors, and the ordinary Lua trust check applies. `--setup` has rows
for both lists; unset, neither adds a named file. Discovered files still precede
the named files, and `--no-auto lua` / `--no-auto preamble` suppress them.

`pdfmd-options.tex-resources` lists extra folders for TeX's input search path, for a file that
a macro of your own reads inside an `\input`-ed file (`\labplot{uvvis.csv}` in `parts/fig.tex`,
the CSV beside it). pdfmd searches the folders of `\input`-ed files for the commands it knows,
but cannot see through your macro, and TeX looks in the main document's folder only. The
folders go after the document's own folder and TeX's default path, so nothing that resolves
today changes. Layers and `tex-resources+:` work as for `preamble`; a relative entry starts
beside the file that names it; an entry of a document or project must stay inside that folder
unless the tool-paths permission or folder trust allows it (WARN `tex-resources-path`), and a
folder that is not there is left out with the WARN `tex-resources-missing`. Empty by default; a
`--setup` row sets it for every document; `--json` reports the folders under `defaults`.

Use `pdfmd-options.lua-filter-before-citeproc` for Lua filters that create or
edit citations before Pandoc resolves them. It follows the same path, layer and
trust rules as `lua-filter`. Use `lua-filter-before-citeproc+:` to append.
The list is empty by default. A filter in this list enables automatic citation
processing even when the source contains no citations. `--no-citeproc` still
disables automatic citeproc.

Plain HTML output is a fragment with MathML maths by default; an explicit
`html.math`, Pandoc maths flag or passed defaults file chooses the method. For a finished page, or one file with
everything (images, CSS) inlined, ask for it, on the command line or in the
document:

```sh
pdfmd lecture -o lecture.html --self-contained
```

```yaml
pdfmd-options:
  default-output: html     # build to HTML when no format is given
  html: {self-contained: true, css: style.css}
```

OpenDocument output uses `pdfmd-options: {odt: {engine: auto}}` by default: the same complete Word build as `.docx`, then
LibreOffice converts it to `.odt`. If LibreOffice is missing, Pandoc writes the `.odt` with one warning:
raw Word blocks such as a cover or form and the Word route's extras are lost; install LibreOffice to keep them.
If the DOCX build or LibreOffice conversion fails, the build stops.
`odt.engine: soffice` requires LibreOffice and errors on failure; `odt.engine: pandoc` uses Pandoc silently.
`-e soffice` / `-e pandoc` on the command line wins over the key. In auto, an `.odt`/`.ott` reference document, named or
discovered beside the source, selects Pandoc's styling with a NOTE. `--setup` offers the same OpenDocument writer choice.

### Cite a passage from local excerpt records

`pdfmd --excerpts add --key glass --page 41` creates a record and prints citation
markers such as `[@x:1]` and `[@glass#1]`. With the project’s `excerpts.json`,
pdfmd uses the record’s source and page in citations. The record's passages
and notes stay local by default. Run `pdfmd --excerpts detach --all draft.md` to replace
the markers with plain citations when sharing the Markdown.

An explicit PDF bundle keeps the markers and stores `excerpts.json` separately
by default. For a plain source attachment, use `--keep-comments-in excerpts`
or the shortcut `--attach-source private` (also available in `--setup`). A NOTE
says when passages and notes travel in the PDF. Giving that PDF to pdfmd restores
the record beside the source. `--strip-comments` strips both comments and excerpts
from a bundle and skips excerpt records under any filename, as well as other PDFs
that carry them.

### The PDF carries its own source

A PDF can hold the document it was built from, so the file you send is also the
file you can edit again. Ask for it, on the command line or in the document:

```sh
pdfmd report --attach-source     # the source goes into report.pdf as an attachment
pdfmd report --bundle            # ... and the image files too (the data and LaTeX inputs are carried anyway)
pdfmd --restore report.pdf       # restore a PDF you made into report.restored/
pdfmd --check-source             # which PDFs in this folder carry their source (a file or folder works too)
```

```console
$ pdfmd --check-source
NONE      WA1.pdf  no WA1.md beside it
SOURCE    WA3.pdf  WA3.md, 52 lines, pdfmd 3.28.22
NONE      WA5.pdf  WA5.md is beside it: pdfmd WA5.md --attach-source
CHECK     3 PDFs: 1 with the source, 2 without
```

`--check-source` (alias `--sources`) only reads the attachment list, so it is quick on a whole folder; it notes a
Markdown file beside the PDF that is newer than the build, and exits 1 when a PDF has no source.

```yaml
pdfmd-options:
  attach-source: true            # alias: embed-source
  bundle: sources                # the default: the files the text reads, no images
                                 # `true`: and the images · `all`: the whole folder · `false`: the source alone
  bundle-packages: true          # also your own LaTeX packages (or a list/comma string of names; see below)
  strip-comments: true           # the default for the attached copy; see "Comments"
  attach-bibliography: used      # or `all`
  attach-csl: false              # the default: the citation style is named, not attached (see below)
```

Put these in the shared metadata file and every document that finds it carries
its source. The attachment is the assembled Markdown with the metadata,
preamble, Lua filters and bibliography folded in, and the CSL style too when `attach-csl: true` (the file
`--assemble-only --embed-metadata` writes), plus a manifest of the original
layout, so `--restore` gives back `report.md`, `metadata/`, `parts/` and the rest
where they were, each as a standalone file (a symlinked metadata file or
bibliography comes back as a copy). Any PDF viewer lists the attachments, and
`pdfmd --restore report.pdf --list` shows them and what a rebuild needs. A
restored folder builds the same document: checked on lab reports with a house
style, a compound library, a shared bibliography and parts.

- **Images come out of the PDF itself.** The PDF holds every picture it drew, so
  a plain attach needs no bundle for them: a JPEG comes back byte for byte, a PNG
  as the same pixels (alpha kept), and an SVG or PDF figure as a vector PDF
  (`fig.svg` becomes `fig.pdf`, and the restored Markdown follows).
- **The files the text reads travel with it.** CSV data, LaTeX included with `\input`, listings: stored as
  separate attachments (`files/...`), found from the text, the preamble and, in turn, from the files found;
  also those only your own TeX tree resolves (`\input{library}` from `texmf-home`). A restored report builds
  again; only images are left out (the PDF has them). Over 100 MB (`bundle-max-mb`) only the source is
  attached. Restore applies the cap to all the files it writes. Bundle collection skips
  links that resolve outside its root. `bundle: false` (or `--no-bundle`) keeps the source alone; `--bundle` (`bundle: true`) stores the
  image files too, `--bundle all` the whole folder except output and housekeeping. The PDF's template needs
  `--attach-template`. An explicit PDF bundle
  keeps comments and excerpt records by default. Data whose file name a
  macro builds cannot be found: use `all`. A Markdown output (`--keep-source`) keeps the same files, but has no PDF to
  take pictures from: they come with `--bundle`.
- **`--restore` and `--unpack` stay short.** They count what they write by folder; `--verbose` lists every
  file, and `--restore --list` always does.
- **Your own LaTeX packages** (a house style in `texmf-home`) are recorded with
  their version, and `--restore` tells you what is missing; `--bundle-packages`
  stores them too: the style file, the `<package>-pdfmd.yaml` beside it (what the package tells pdfmd: its
  title-page keys, its picture-cache names), what it `\input`s and the graphics it hands to `\includegraphics`
  (a logo named by `\newcommand{\LogoFile}{logo}`, not every word that happens to be a file's name). A package that sits
  in the document's own folder, as it does in a restored source, is kept when the source is attached again. Together
  with `attach-csl` a report that sets both in its shared metadata rebuilds on a machine with nothing of yours
  installed (checked in an empty home folder). The TeX distribution's own packages, fonts and Pandoc are not carried.
- **The text files are in the source's text.** The `.tex` files a document reads and its CSV data are blocks of the
  attached `pdfmd-source.md`, after the text (`.tex` first, then the data) and before the bibliography and style at the
  very end, so one file holds everything you edit; the pictures and your package stay separate attachments (and a file
  that is not text, or too big, or whose line ends are mixed). `<!-- pdfmd-at: ... -->` comments say on which line each block is (an index after the front matter and one
  before each part of the text that names a file); pdfmd writes them whenever it writes the source and removes them
  wherever it reads one, so they never reach a build and a restore gives back your text as it was.
- **Files in sibling folders** (`\input{../schemes/x.tex}`, a CSV in `../ir/`) are stored too, up to two folders above
  the document's (never the home folder or above), as blocks of the text like the rest (their path starts with `..`),
  and `--restore` puts the folder back in the same layout: the document in `<folder>/<its folder's name>/`, the siblings
  beside it. A file with Windows line ends (CRLF all through) is a block with an `eol: crlf` line and comes back byte for
  byte. `pdfmd --edit report.pdf` writes those files where the document reads them before every build, so editing a
  block is editing the file, and a change you make in the file itself goes into its block (when both were changed the
  edited source is kept beside the PDF, with a warning); a build of the source file alone (no `--edit`) never writes outside its own folder and
  says so when a file it reads from there is missing. A bibliography the metadata names by the real
  folder of a symlinked metadata file (a shared `nulab.bib`) is embedded, pruned to the entries the text cites.
- **A newer source is refused, not half restored.** The manifest has a format number (2 since v3.28.45, when the chain of
  folders, the text files as blocks and the `..` files came in). A pdfmd that reads up to 1 stops with `was made by a
  newer pdfmd (...); upgrade pdfmd to restore it`, and this one restores both 1 and 2.
- **Comments.** A plain source attachment strips its
  `<!-- -->` comments, the LaTeX preamble's `%` comments, the text between a
  `.bib`'s entries, a CSL file's XML comments and the `#` comments of YAML
  files. An explicit PDF bundle keeps them by default. Choose per kind with
  `strip-comments: [preamble, bibliography]` or
  `{markdown: false}` (`--strip-comments-in`, `--keep-comments-in`). Code
  blocks, `\verb`, `\url` and verbatim environments are never touched, and a
  `%` that closes a line keeps a bare `%`, because it swallows the line break.
  With `strip-comments: false` (or `metadata` kept) the attached source gives
  back your metadata files and the document's front matter byte for byte,
  comments and quoting included; `--restore` of such a PDF is a full source
  copy. When the comments go, the document's front matter still comes back as it
  was typed, quoting and order included, only without its `#` comments; the metadata
  files are written anew. The data files of `.csv` blocks (`tables/*.csv`) are always stored
  with the source.
- **Your global metadata (`pdfmd --setup`) stays yours.** It counts in the
  source below the document's own files, as in a build, but `--restore` does
  not write it back. It names its keys instead, and a build of the restored
  folder uses the global metadata of the machine it runs on.
- **Only the bibliography entries you cite** are attached (and what they
  cross-reference), not a shared file of hundreds; `attach-bibliography: all`
  keeps it whole, and `nocite: '@*'` keeps every entry.
- **The citation style is not attached unless you ask** (`--attach-csl`, `attach-csl: true`, `--embed-metadata csl` for an
  assembled file). A style is 10-90 KB (apa.csl 86 KB, nu-labreport.csl 72 KB, ieee.csl 18 KB) and the global metadata sets
  one for every document, cited or not. A style is only ever attached when the document cites something. Without it the
  manifest records the name and `--restore` says that a build needs a style of that name (Pandoc's own `csl/` folder, or
  beside the document); a house style that exists nowhere else should travel, so set `attach-csl: true` for it.
- **It is opt-in, and it is everything you wrote.** An attached source includes
  what the author would not send in an email; check `--list` before sharing.
- `--restore` never overwrites a file and never writes a path outside its folder.
  Use a directory or a new path for the destination itself. Restore refuses a symbolic link there.
  A restored Lua filter is code that
  pdfmd runs beside the document, so restore names it: read it first if the PDF is not from you.
- `-r/--report` builds attach their chapters too. A section build (`doc#section`)
  attaches nothing.

### PDF to Markdown

The direction follows the files you give it:

```sh
pdfmd paper.pdf                  # -> paper.md, beside it
pdfmd paper.pdf -o notes/p.md    # an exact file; -o notes/ puts notes/paper.md
pdfmd paper.pdf --to txt         # plain text
pdfmd scan.pdf --lang eng+rus --ocr tesseract --export-images
```

A PDF that carries its own pdfmd source (above) is restored instead; `--extract`
(or naming an output file) reads its pages. Everything else is read by
[batchocr](https://github.com/aliperdehan/batchocr): the text layer in reading
order, OCR for scanned pages, headings, lists, tables, running headers removed,
`<!-- Page N -->` markers (`--no-page-markers`, `--page-breaks`, `--keep-headers`).
pdfmd only routes: any flag it does not know goes to batchocr unchanged, so the
options of [M1ck4's pdfmd](https://github.com/M1ck4/pdfmd) (`--ocr`, `--lang`,
`--export-images`, `--page-breaks`, `--preview-only`, `--stats`, `--output`)
work as they did (`-o -` writes the Markdown to standard output). With batchocr 1.3 or newer,
`--pages 1,3,5-8` reads only those pages (the page markers keep their own numbers) and
`--extract-images DIR` writes the pictures into `DIR`; a Tesseract pinned with `--tesseract-path`
is handed over as that exact file, whatever it is called. Each of `-q`, `-qq`
and `-qqq` passes one `-q` to batchocr, leaving its errors and warnings on the terminal.
Install the reader once:

```sh
pdfmd --install batchocr         # pip install batchocr[md] from its GitHub release,
                                 # then offers the system programs below
```

Scanned pages also need **Tesseract** (OCR) and **Poppler** (`pdftotext`, `pdftoppm`).
Those are separate programs with their own builds for every platform, so pdfmd does not
bundle them; `--install batchocr` finds your package manager (Homebrew, apt, dnf, pacman,
zypper, apk, scoop, Chocolatey or winget), shows the exact command and, on an interactive
terminal, runs it if you say yes (`PDFMD_NO_PROMPT=1` only prints it). By hand:

```sh
brew install tesseract poppler                       # macOS (and Linuxbrew)
sudo apt install tesseract-ocr poppler-utils         # Debian/Ubuntu; dnf: tesseract poppler-utils
scoop install tesseract poppler                      # Windows (or choco install ...)
```

OCR languages are packs of their own. `pdfmd --install ocr` lists the Tesseract languages
pdfmd can fetch, and `pdfmd --install ocr:rus,kaz` (or `ru`, `kazakh`, `zh`, `ja`...) downloads
them into pdfmd's own folder, with no admin rights and each file checked against a checksum
pinned in pdfmd (the compact `tessdata_fast` models, Apache-2.0; English and the orientation
model come along). `pdfmd scan.pdf --lang rus` then uses that folder whenever it has every
language you asked for, and Tesseract's own languages otherwise (a `TESSDATA_PREFIX` you set
always wins). `pdfmd --uninstall ocr:rus` removes one. The package managers have them too:
`brew install tesseract-lang`, `apt install tesseract-ocr-rus`, `dnf install
tesseract-langpack-rus`. `pdfmd --check-dependencies` reports batchocr, Tesseract and Poppler.

Credits and licences: batchocr's Markdown structure stages are M1ck4's
(MIT; that project is archived) and are vendored inside batchocr with their
licence. PyMuPDF, which they use, is AGPL-3.0: it is installed as its own
package by batchocr's `md` extra and is never part of pdfmd. The command name
`pdfmd` is also used by that project and by an unrelated PyPI package of the same
name; this one installs as `pdfmd-cli` (and `pdfmd`), so if two are installed use
`pdfmd-cli` to be sure which one runs.

### Bookmarks, header and footer, linked files

Ideas from [mdpdf](https://github.com/normanlorrain/mdpdf) (MIT), done on the
finished PDF with pypdf, so they work with every engine. All off unless you ask:

```sh
pdfmd report.md --bookmarks                    # PDF bookmarks from the headings, if the engine made none
pdfmd report.md --header "{title},,{date}" --footer ",Page {page} of {pages},{header}"
pdfmd report.md --attach-links                 # the local files the text links to travel inside the PDF
pdfmd report.md --pdf-author "A. Writer" --pdf-keywords "kinetics, rate"  --paper letter
```

A template is `left,middle,right`; `{page} {pages} {header} {date} {title}` are
filled in per page (`{header}` is the current top-level heading; write `\,` for a
comma inside a field). The text is Helvetica, so letters outside Latin-1 become
their base letter or `?`. `--attach-links` stores each linked file as
`linked/PATH` and puts a paperclip in the margin beside the link.

### Use it from Python

```python
import pdfmd

pdfmd.convert_file("report.md", "docx")                      # -> Path("report.docx")
pdfmd.convert_file("report.md", "pdf", "out/report.pdf", variables={"geometry": "margin=2cm"},
                   extra_args=["--engine", "typst"])
html = pdfmd.convert_text("# Hi\n\nSome *text*.\n", "html")   # str for text formats, bytes for pdf/docx/odt/pptx/epub
rst = pdfmd.convert_text(open("notes.rst").read(), "docx", format="rst")
```

Each call runs the command-line tool (as `pypandoc` runs Pandoc), so a document builds exactly as `pdfmd` would build it,
with all the auto-discovery of the document's folder, and nothing in the caller's process is touched. The source is not
stamped or backed up unless you ask (`stamp=True`, `backup=True`). A failure raises `pdfmd.PdfmdError` (with
`returncode`, `stdout` and `stderr`); `check=False` returns the path anyway. `metadata=` takes metadata files,
`variables=` a dict of Pandoc variables, `extra_args=` anything else the command line takes, `cwd=` the folder it runs
in and `timeout=` seconds.

### A local server for the web UI and for your own tools: `--serve` and `--api`

`pdfmd --serve [FOLDER]` starts a small server for one project folder (the working folder by default) and prints one JSON line:
`{"api": 1, "url": "http://127.0.0.1:PORT/?t=TOKEN", "port": ..., "token": ..., "root": ...}`. Open the `url`: it shows the project in
the browser (a file tree, a Markdown editor, a live view rendered by Pandoc), from pages that ship inside pdfmd; nothing else is installed
and nothing is fetched from the network unasked. An empty folder can start with a new
Markdown file. When the ranking leaves a tie, the browser can pick a main file for
the running server session. Ctrl-C stops it. The Mac app's web window uses the same page.

The server is meant to be safe on a shared machine: it listens on 127.0.0.1 only, on a random port (the environment variables `PDFMD_SERVE_ADDRESS`, an IPv4
address, and `PDFMD_SERVE_PORT` name others, for a container; no setting does, so that no project can open the server to a network. The page is still
answered under 127.0.0.1 and localhost with that port alone); every request needs the token (the
printed URL trades it for a cookie named for that port, and a script sends `Authorization: Bearer TOKEN`).
The handler checks the token before processing the body. The HTTP layer can buffer bytes or
send `100 Continue` while it handles the headers. The server refuses an unexpected `Host` with 403.
A supplied `Origin` must parse as a URL with the HTTP scheme and an expected local
authority, or the server returns 403. An unparseable request target returns 400.
Files are reached only below the project folder
(`..`, absolute paths and links out of the folder are refused) and the page is sent with a policy that stops a script in a document's raw
HTML from running. No CORS header is sent, so no other site can read an answer. A request body over `serve-max-request-mb` (in the setup's options, 100 MB by default; 0 = request bodies switched off, so the studio is read-only and every save, new file or render is refused (403);
a negative number = no limit) is refused (413)
before processing. A project is listed up to `serve-max-files` files and folders (5000; level by level from the top, and the page says when more were left out),
and a text over `serve-max-file-mb` (50 MB) is not opened (413); for both, 0 = none and a negative number = no limit. A picture from the web in a text is shown only
after Show Pictures in the live view: the page asks `POST /api/picture {"url": "https://..."}` (v3.36.55), and the server fetches it, without saying who asks and never from this
computer or its own network, up to `serve-picture-mb` (20) and within `serve-picture-seconds` (15); for both, 0 = none is fetched and a negative number = no limit. Nothing is
kept on the disk, and a proxy that the environment names is not used. The settings of the
project's folders (`.pdfmd/`) are read again when they are older than `serve-settings-seconds` (2; 0 = for every request, a negative number = once, when the server starts). `GET /api/history?path=NAME[&limit=N][&before=ID]` lists versions of one project file in pages of `serve-history-page` (50 by default; 0 = none, negative = all) and caches version metadata and `change` summaries in memory only; `GET /api/history/text?path=NAME&id=ID` returns `{"text"}` (404 for an unknown id, 410 when no readable text exists); `POST /api/history {"path": NAME}` keeps the file as it lies on disk now as a version (a commit of the git branch below, else a copy in `.backups/`) and answers with `{"path", "kept", "version", "keeps"}` (`kept: false` with the newest version when nothing differs); `PUT /api/history/name {"path": NAME, "id": ID, "name": TEXT}` names any version (copy, commit of either kind, or build) or clears the name when `name` is empty, returning `{"path", "version"}` as the list has it (`id: "now"` keeps the file on disk first as `POST /api/history` does and names that version). A version name is one line, trimmed, in any script, with control characters refused (400 `name`); names are stored in the document's `.hst` (in `# pdfmd-name ...` lines that older pdfmd versions read without fault and preserve when rewriting, preserving every unrelated hand-written line verbatim, following a link only to another `.hst` inside the project (any other link is refused and nothing is written), seeding from `NAME.unpacked/NAME.hst` when `.backups/NAME.hst` does not exist yet while leaving the unpacked file untouched, with per-file locking waiting up to `history-lock-seconds` — 5 by default, 0 = do not wait, negative = wait as long as it takes — so concurrent writers lose no line without blocking saves, and with the document's permissions). A name whose version is gone does no harm and is not shown; renaming a document or moving it alone leaves old copies and `.hst` names behind under the old stem or folder (moving the whole project folder together keeps relative copy IDs working, including in shared backup folders). The studio server also keeps `.backups/` copies automatically: before `PUT /api/file` overwrites a text when the newest version is older than `history-minutes` (15 by default; 0 = none by time, negative = at every save; first save of a file with no version keeps one too) and the file on disk differs, and before `POST /api/build` starts for the document and its parts when `history-before-build` is on (default on) and the file differs. In a git repository these versions, and those of `POST /api/history`, are commits of a branch of their own, `pdfmd/history` (`pdfmd-history` where a branch `pdfmd` exists), with the document's parts, its settings files and the pictures they name; the person's branch, index, files and hooks are not touched, and no such commit is ever cleared. `history-git: off` turns that off; `history-picture-mb` (10; 0 = no picture, negative = every one) keeps larger pictures out, which is said once. They have `source: "history"` in the list, `keeps.branch` is the branch new versions go to (null: copies), and `git push --all` sends it along. `POST /api/history/git {"path": NAME}` starts a repository in the project's folder and keeps the text there as its first version, only when a client asks for it; `keeps.offerGit` says whether it can (not in the home folder, at the top of a disk, in a cloud program's folder, or where a repository is). Everywhere else, and whenever git does not take a text (an ignored file, the branch checked out somewhere), the version is a copy. These copies are called `NAME.DATE-TIME.auto.bak` whatever `backup.format` says (with eight letters behind NAME in a backup folder that does not stand beside the text, where two texts may have one name) and have the text's permissions; one kept by `POST /api/history` is named by `backup.format` and counts as made by you. The newest `history-keep` of a text stay (50; 0 = none are made, negative = all stay) and the oldest goes with a new one; copies you made, named copies, and those of `backup:` are never cleared or counted by it, nor are named versions or automatic copies by `backup.keep`. When `history-warn-percent` of the limit is left (20, so at 40 of 50; 0 or less = never), the answer to that one save or build says so once: `keeps.warning` (`{file, count, limit, message}`, with `kind: "branch"` for the first version in git and `kind: "picture"` for a picture that is too large, else null); `keeps.automatic` in `GET /api/history` has `{count, limit, near}` at any time (counting unnamed automatic copies only). Git leaves the automatic copies out by a `.gitignore` in the backup folder; one that exists is not touched. Failed studio builds (`POST /api/build` over HTTP or `--api`) are recorded in the document's `.hst` (`# pdfmd-failed ...` lines, scoped per document and filename so two texts sharing a stem such as `a.md` and `a.tex` or a shared backup folder stay separate) with when, duration in seconds, the first error's sentence, engine, error line when known, and the version kept before that build, and appear in `GET /api/history` and `--history --json` (`build.ok: false`); builds stopped by the user are not recorded, and `pdfmd FILE` in a terminal goes on as it does. The newest `history-keep-failed` unnamed failed builds stay (20 by default; 0 = none recorded, negative = all stay); a named failed build stays, is not counted, and keeps its id when an older unnamed one goes. All these settings are read from the person's own setup only and apply to the studio server (`history-lock-seconds` applies to every `.hst` writer), not to `pdfmd FILE` in a terminal (which follows `backup:`; when `backup:` is also on during a studio build, one build keeps one copy, not two). A copy or `.hst` update that fails (disk full, permission denied, read-only `.hst`, a held `.hst` lock whose time ran out, a `.hst` that is a folder or damaged non-UTF-8, a wrong `backup` setting, a backup path that is a file, a link leaving the project) never stops the save or the build and is reported as `keeps.failed` (`{code, message}`, null when it works again) in the save, build and `GET /api/history` answers (and refuses `PUT /api/history/name` cleanly without overwriting a damaged `.hst`). Nothing is kept, named or recorded in the PDF reader window, in a protected `.mdz`, outside the project, or in an unsaved text folder (with the same error codes as `POST /api/history`); in an `.mdz` opened for editing, copies and `.hst` lie in its unpacked `.backups/` folder, go into the archive on ordinary save, and stay out of shared copies by default. On macOS and Linux a server that is told which process to watch, by the environment variable `PDFMD_SERVE_PARENT` (the Mac
app sets it to its own process id), stops by itself when that process is gone (the app crashed), instead of idling on its port. A server
started from a terminal, under `nohup` or by a script is not watched.

`pdfmd --serve-new` does the same on a new text that has no place yet: `untitled.md` in a folder of its own in pdfmd's data folder
(`studio/unsaved/`), which the JSON line names (`folder`). From that folder `pdfmd --api POST /api/unsaved '{"file": "/full/path/report.md"}'`
copies the text to its place with the pictures, tables and other texts put in beside it, but not what a build made of it. A file that is there is
never written over (`"replace": true` does it for the text itself): a picture whose name is taken gets a number, also in the text. The server refuses
this request over HTTP, because it writes outside the project. `DELETE /api/unsaved` takes the folder away.

`pdfmd --serve report.mdz` (v3.36.18) opens a whole project in one file: it is unpacked into a folder of its own in pdfmd's data folder
(`studio/mdz/`) and served as any project; the JSON line names the `archive`. `GET /api/project` then has an `mdz` object, which
`GET /api/mdz` gives alone: `{file, place, protected, why, code: {state, files}, changed, outside, gone, recovered, links}`.

- An archive that this computer did not save is `protected`: every request that writes or builds is refused (403 `protected`) until
  `PUT /api/mdz {"editing": true}`. Its code is a question of its own: `code.state` is `none`, `own`, `held`, `once` or `always`, and
  `PUT /api/mdz {"code": "once"}` or `"always"` lets it run.
- A saved file stays in the folder. `POST /api/mdz` writes the archive: `saved` is its name, and `conflict` the name of the one that
  another program changed meanwhile, which is left alone (the save is then a copy beside it). `repacked` are the files that were
  packed by a method an `.mdz` may not use (bzip2, LZMA) and that this save has put right; the window names them. An archive with symbolic links answers 409
  `links` once: send `{"links": "keep"}`, `"remove"` or `"regular"`.
- `main` in `GET /api/project` is the file that the archive opens first. Where it names none, or one that is not in it, `main` is null, `mainWhy` says
  why and `mainCandidates` are its Markdown files. `PUT /api/project {"main": NAME}` chooses another Markdown file, and the next save writes it as
  `entryPoint`. A save that would leave the archive without a first file answers 409 `first` with the `candidates`: send `{"main": NAME}`.
- `GET /api/link?from=NAME&to=LINK` says where a link of the text NAME leads, by MDZip's rule: `{path, place}`, or `{path: null, why}` for one that
  leads out of the archive or names no file of it. When a link leads out of an archive that is still where it was opened to an ordinary file of a
  viewable kind (Markdown, plain text, picture or PDF; not a folder or another `.mdz`), the answer also carries `target` (the full path relative to
  the archive's own folder, with symbolic links followed) and `allowed` (whether the person already said Open Anyway during this opening).
  `POST /api/link {"from": NAME, "to": LINK, "target": TARGET}` (allowed while protected too) re-resolves the link on the server, refuses if the
  target changed (409 `target_changed`), is missing (404 `no_file`) or is not a viewable kind (415 `unsupported_type`), and returns read-only text or
  a session `id` streamed by `GET /api/link?id=TOKEN`. Allowances last only while this `.mdz` is open and are never stored; the file is never
  written, run or included in saves, and pictures (`POST /api/render`), includes and builds stay confined to the archive even after a yes. In an
  archive that pdfmd wrote, what a part of a document names counts from the document's folder as well, as in its build.
- `changed` is what is not in the archive yet: `""`, `"results"` (only what builds left, by their records) or `"text"`. `DELETE /api/mdz` closes it, saves mere
  results by itself and refuses, unless `{"discard": true}`, to lose text (409 `changed`) or the folder of an archive that was moved or
  deleted meanwhile (409 `gone`), which may be the last copy. In a protected archive any change is `"text"`: another program made it.
- A program that ends without closing leaves the folder when it holds unsaved text or its archive is gone: opening the same file again goes
  on with it (`recovered`), and `pdfmd --api GET /api/mdz/left` lists what waits (`left`) and the archives a program still has `open`. A file that is open already is refused (exit status 2).

A copy of the project for other people (v3.36.22) is `--share` over HTTP, for a folder and an `.mdz` alike:

- `POST /api/share/plan {"file": "report.md", "with": [...], "without": [...]}` answers what `--share-list --json` prints, with the names that
  `--share-with` and `--share-without` take, and writes nothing. `name` is what the copy will be called: the name of the document's folder, or the
  archive's. `folder` is that folder when it lies below the project's, else ""; `source` and the rows name files within it (v3.36.25).
- Both take `"whole": true` for `--share-whole` (v3.36.54); its answer has no `check`.
- `POST /api/share` with the same names, and `"keep": true` for `--share-keep`, makes the copy as a job like a build (202 with its `job`; the same
  `/api/job/ID`, `/events` and `DELETE`). Its answer is `{ok, name, size, check: {ok, skipped, says}, code, not_kept, error}`; `code` says which files a build runs (v3.36.23), `not_kept` why `keep` was not possible (v3.36.24). A copy that did not build by itself
  has `ok: false` and a `name`: it is kept, and `check.says` is the reason.
- `GET /api/share` sends the last copy as a download (404 when there is none). It waits in pdfmd's data folder (`studio/shared/`), never in the
  project, and no request names a path for it; the next copy and the end of the server take it away. What a killed server left goes at the next share.
- A text without a place answers 409 `unsaved`, a protected archive 403. `pdfmd --api` has the plan only: use `pdfmd FILE.md --share` there.

The JSON is a public contract for other programs too, and `pdfmd --api METHOD PATH [JSON]` answers one request on stdout without a server
(`JSON` may be `-` to read it from standard input; the exit status is 1 for an error answer):

```
pdfmd --api POST /api/build '{"file":"report.md","engine":"inkmd"}'   # CLI build receipt
pdfmd --api GET /api/formats                       # what an export can write: {id, title, extension, menu, pdfmd, needs} for each format
pdfmd --api POST /api/build '{"file":"report.md","format":"docx","output":"report.docx"}'   # an export; "replace": true writes over a file
pdfmd --api GET /api/project                       # the folder: main document and why, discovered files, tree
pdfmd --api GET '/api/pdf?path=paper.pdf'         # {size, hash, madeFrom}: madeFrom is the Markdown file whose build replaces this PDF
pdfmd --api POST /api/pdf '{"path": "report.pdf"}'      # report-marked.pdf, a copy that no build replaces
pdfmd --api PUT /api/hints '{"seen": null}'    # show Colophon's first-time explanations again
pdfmd --api PUT /api/project '{"main": "report.md"}'    # pin the main document for `--serve` and `--api` (null = no pin); a bare `pdfmd` keeps its own rule
pdfmd --api GET '/api/file?path=report.md'         # {text, encoding, lineEnding, mixedLineEndings, mtime, hash}
pdfmd --api PUT /api/file '{"path": "report.md", "text": "...", "hash": "..."}'     # each line keeps its end; "convertLineEnding": "lf" or "crlf" gives all of them that one
pdfmd --api GET '/api/file?path=old.md&encoding=windows-1251'     # a file that is not UTF-8 (415 without the encoding); to write it: PUT its text back with "convertEncoding": "utf-8" ("utf-8-sig" = with a BOM)
pdfmd --api POST /api/file '{"path": "notes.md", "text": ""}'      # a new file; never overwrites
pdfmd --api GET '/api/document?path=parts/20-methods.md'   # {document}: the one this part belongs to, null for any other file
pdfmd --api GET '/api/outline?path=report.md'     # the headings
pdfmd --api GET '/api/history?path=report.md'     # {path, versions, keeps, more}: copies, commits and .hst builds (optional &limit=N&before=ID)
pdfmd --api POST /api/history '{"path": "report.md"}'  # keep a snapshot of the file on disk now
pdfmd --api PUT /api/history/name '{"path": "report.md", "id": "now", "name": "Before submission"}'  # name a version (empty clears)
pdfmd --api GET '/api/history/text?path=report.md&id=ID'  # {text} of one version (404 unknown id, 410 no readable text)
pdfmd --api POST /api/render '{"path": "report.md", "text": "# Hi"}'   # Pandoc's HTML with source positions
pdfmd --api GET /api/programs                      # program catalogue, tools folder, drives, and active download queue (no subprocesses)
pdfmd --api GET /api/programs/found                # probes installed programs concurrently: state, version, path, from
pdfmd --api PUT /api/programs/place '{"id": "typst", "path": "/path/to/typst"}'   # verifies and stores a `-path` setting (or null to clear; 409 if none)
pdfmd --api PUT /api/programs/folder '{"path": "/path/to/tools"}'   # verifies writability outside the project and sets `tools-dir`
pdfmd --api GET '/api/source?key=glass'                # the excerpt source PDF, as bytes on stdout
# GET /api/raw?path=photos/a.png                       # a picture or PDF as bytes over --serve only
# POST /api/programs {"get": ["pandoc", "typst"]}      # downloads in the background, over --serve only (202; 409 needs/occupied, 507 no-room); here `pdfmd --install NAME` does it
# GET /api/programs/queue                              # those downloads: state, done, total, reason, need, free, version
# DELETE /api/programs?id=typst                        # stops one, waiting or running; what has arrived stays in the cache
```

In the studio, each format from `GET /api/formats` lists its honoured formatting `options` and its built-in `programs`. Each program entry gives a `name`, a display
`title`, a `found` flag and its own honoured `options` (`paper`, `margins`, `font`, `fontsize`, `toc`, `number-sections`, `css`, `self-contained`, `header`, `footer`, `page-numbers`, `paragraph-spacing`, `slides`). On the command line, passing an explicit formatting option that the chosen output format or PDF engine ignores emits one `NOTE` (`option-ignored-by-writer`). A PDF row also has `office`, the programs for a Word, OpenDocument or other office file. To request one program, include its name in `POST /api/build`, for example
`{"file":"report.md","format":"txt","program":"pandoc","keep":false}`. An unlisted name returns HTTP 400.
An unavailable choice returns HTTP 409 (`converter-missing`). Omit `program` for automatic selection.
Colophon remembers the choice per format in its own settings. Terminal builds keep their usual defaults.

In the studio, `POST /api/build` with `{"file":"report.md","format":"txt","keep":false}` and no output makes a private preview.
The job returns a result with an id, suggested name, extension and size in bytes. `GET /api/result?id=ID` gives its bytes, or the list
of page pictures (add `&file=NAME` for one). `POST /api/result` with `{"id":"ID","output":"report.txt"}` saves without replacing a file.
The answer of a job names in `linked` what an office file only links to and what was left out; the same request with
`"linked":true` takes it in, also for an export with `output`.
A changed source needs another preview. This checks the main file only, not its includes. `DELETE /api/result?id=ID` releases a preview.
The setup setting `serve-results` keeps the last eight previews by default, oldest out first, at least one; a negative number keeps all. Closing the server clears them.

Files from outside the project (v3.36.108): `POST /api/outside?name=NAME` with the file's bytes as the body gives back `{id, name, size, pictures}` (201).
With `&pictures=1` a Markdown upload also returns `wanted`, the relative picture names found by Pandoc (`<img src>` too), or an empty list when it cannot read the
text within `serve-outside-seconds` (10; 0 = the names are not looked for, a negative number = no limit).
The server does not open these names. The desktop app checks each one against the folder of the selected file.
It takes Markdown (`.md`, `.markdown`, `.mdown`, `.mkd`, `.mkdn`, `.mdwn`), MDZip (`.mdz`), Word, OpenDocument and Rich Text.
For an archive, the server uses the MDZip reader and its limits to select the main Markdown document. It keeps that text and only pictures named beside or below it inside the archive, by their exact names. Its members are stored or deflated, as MDZip asks.
The upload name stays visible. The size counts the retained text, with pictures counted separately. Code and settings files are ignored; the text's own front matter goes by the rules for any Markdown file from outside.
Other archive members are listed under `left_out.archive` after conversion. Extra picture uploads for an archive are refused.
The same request with
`&id=ID` adds a picture to a Markdown file, by the name that the text calls it (`img/a.png`); a picture of the right last name is found too when it is
the only one. `GET /api/outside` lists the files held, `DELETE /api/outside?id=ID` lets one go. Closing the server clears them.
`{"outside":"ID","format":"docx","keep":false}` to `POST /api/build` converts one, with `program` and `linked` as for a file of the project. Its result is
downloaded with `GET /api/result`, or saved into the project with `POST /api/result`. A result with pictures beside it or several pages carries
`"zip":true`: `GET /api/result?id=ID&zip=1` gives all of it in one ZIP. A web page (`html`, `html4`, `html5`) holds its pictures itself.
Such a file counts as a stranger's. A Markdown file is read by Pandoc without access to the disk (`--sandbox`), and what is built is made anew from the text,
tables, code, formulas and pictures that were found: no filter, setting, bibliography or other file that it names is used, and nothing is fetched. Raw HTML and
LaTeX tables, equations and emphasis are read as such; other raw code is left out. A formula goes on when it uses only commands of mathematics that are known here and Pandoc reads it (`\ce{...}` too), otherwise it stands as
code; one that defines a command does not go on. A drawing loses the styles that name another file. The front matter keeps `title`, `subtitle`, `author`, `date`, `abstract`, `keywords`, `subject`, `description`, `lang`, `papersize`, `fontsize`, `toc`,
`toc-depth` and `numbersections`. pdfmd's own syntax (`calc`, `csv` blocks, diagrams, embeds) stands as written. The answer of the job says in `left_out` what is not in the result, by kind:
`missing` and `web` (pictures), `drawings` (those that lost a part that loads a file), `latex`, `html`, `formulas`, `citations`, `settings`, each a list; the log says it as `outside-left-out`.
Conversions that carry the same `"run":"NAME"` (1 to 64 letters, digits and hyphens) count as one for `serve-results`, however many files they are, and
apart from the previews, so nothing of the running conversion goes. The answer of the job says in `kept` how it stands: `count`, `limit` (null: all stay), `gone` (the ids that had to go)
and `few`, true when no more than `serve-results-warn-percent` (20; 0 or a negative number: never) of the places are left. `PUT /api/result` with `{"keep":N}` takes another number at once and writes it
into the person's own setup (-1: all).
`serve-outside-files` (500, pictures counted) and `serve-outside-mb` (500, together) bound what is held; for both, 0 = none is taken in and a negative
number = no limit.

`DELETE /api/file` with `{"path":"notes.md"}` deletes an empty file; one with something in it answers 409 `sure` with its `hash` and `size`, and goes to
the bin when the same request comes with `"sure":HASH`. Without a bin it stays (`no_bin`, before anything is asked). The answer holds `bin` and `back`, an id for
`POST /api/file/back` with `{"id":ID}`: until the server ends, that puts the file back where it was, never over another one (409 `exists`).
Only `--serve` does this, not a single `--api` call.

A new export or saved preview can carry an `undo` id for this server session. Send these as `{"ids":[...]}` to `POST /api/undo`.
For a saved Word preview, the id covers newly created pictures too. They are checked after the document moves.
Existing pictures and those reused by another saved preview stay in place.
Only unchanged files with matching identity, size and SHA-256 can go to the Windows Recycle Bin or the Mac's Trash. Without a bin no
`undo` id is given. An edited file, a replacement or
a file without a bin stays. The answer lists `moved` names and `left` entries with `file` and `why`. A replace request gets no id.

Over HTTP (`--serve`) a build is a job: `POST /api/build` with the same body answers 202 and `{"job": ID}` at once, `GET /api/job/ID/events` streams
pdfmd's lines as server-sent events (`line`) and ends with one `end` event, `GET /api/job/ID` gives the same as one object, and `DELETE /api/job/ID` stops
the build with everything it started. The `end` event holds `ok`, `result` (the build receipt), `error`, `pdf` (the PDF's name in the project, for
`/api/raw`), `outputs` (the project names of all files it made) and `place` (`{file, line}` of an error, when pdfmd knows it). `engine` is a name, not a path.
An export names a `format` of `GET /api/formats` and an `output` in the project; pdfmd's options cannot be passed. An `output` that is there already is refused
(409 `exists`, with its name) until `replace` is true, and so is the folder that the pages of a picture would go into; the source itself is always refused (400). One build runs at a time (409 `build_running` with
the `job` that runs), the last one is kept, and a server that is told to end stops its build and starts no other (503 `closing`).

`GET /api/source?key=KEY` also serves the source PDF over HTTP. Every answer carries an API version when it is JSON (`"api": 1`; additions keep the number); the command-line build returns `ok` and the JSON build receipt in `result`, with the version in `result.api`. An error is `{"api": 1, "error": ..., "code": ...}` with an HTTP-like
status. A save sends the `hash` it read and gets **409** when the content on disk changed meanwhile (a client that sends only the `mtime` is judged by the time), so an editor and a build never overwrite
each other; it keeps the file's line endings (CRLF or LF) and byte-order mark. The live view's render runs the same filters a build does on pdfmd's own syntax (CSV tables, calc, callouts, page breaks and
the rest: one list in `lib/pdfmd_filters/__init__.py`, `document_filter_args`, used by every writer and by this), so a `::: {.csv file=...}` block is a table there
as in a build. A document's own references (images, includes, CSV, raw-LaTeX inputs, fetches and cache folders) stay inside the project,
excluding its private `.git` folder; paths through `..`, absolute paths and symlinks are checked against that boundary. pdfmd's
generated assets and filter helpers may use the cache, filter and temporary folders named by pdfmd itself.
Project filters are trusted code: they can run programs and reach any file, as can the Pandoc functions they call, including
native filesystem and loader APIs. The live view does not use Pandoc's user data folder. what only the Markdown reader reads does not show yet (citations `[@key]` and `: caption` lines under tables stay as typed:
Pandoc's CommonMark reader gives block positions but not those). The HTTP server has no build, checks, history or settings endpoint.

In Colophon, choose **View > Inline Editing** to write Markdown in the same pane as
the live result. Click a paragraph to edit its source. In a list, one item opens at a
time. A table, code block or equation opens as a whole. The equation result appears
below its source. Find reveals the matching source blocks.

Under **Settings > Live view > Markdown shown in Inline Editing**, choose **Whole
paragraph** (the default) or **Only around the cursor**. The layout is remembered.
**Editor and Result** remains the initial layout. Switch layouts without changing
the Markdown file. Inline Editing requires CodeMirror and follows the live view's
rendering limits.

### Other command names: `mdpdf`, `md2pdf`, `inkmd`, `batchmd` and `pan-tec`

pdfmd also installs `mdpdf`, `md2pdf`, `inkmd`, `batchmd` and `pan-tec` commands that take those tools' own keys
and do what they did, with pdfmd behind them:

```sh
mdpdf -o out.pdf -f ",,{page}" -a "Name" -p A4 chapter1.md chapter2.md
inkmd notes.md -o notes.pdf --page-size a4 --family times
cat notes.md | inkmd > notes.pdf            # standard input and output, like inkmd
inkmd notes.md -e lualatex                   # naming another engine uses it instead
batchmd ~/notes                              # every .md in the folder, as pdfmd -b ~/notes
batchmd -e inkmd                             # the current folder, with the built-in renderer
```

`md2pdf` answers the three tools that use that name: `md2pdf -i notes.md -o notes.pdf -c style.css` (jmaupetit's),
`md2pdf notes.md --stylesheet style.css` (`md-to-pdf`'s) and `md2pdf notes.md --theme my.css` (kxxoling's). A file alone is
`pdfmd notes.md`. A style sheet is read by the HTML engines only, so `-e html` is added when one is given and no engine is named.
What pdfmd has no counterpart for (Markdown extensions `-e pymdownx...`, `-C`, `--pdf-options`, `--config-file`, a built-in
`--theme github`) is named on standard error and left out. If another `md2pdf` is installed too, whichever was installed
last owns the command name.

`pan-tec` is the first version of pdfmd, a shell function around `pandoc "$@" --pdf-engine=tectonic --pdf-engine-opt=--chatter=minimal`
(v3.29): `pan-tec test.md -o ex.pdf` is `pdfmd -e tectonic test.md -o ex.pdf --pdf-engine-opt=--chatter=minimal`, with everything else
pdfmd does. Name another engine (`-e typst`) or a chatter level of your own and that is used instead.

`batchmd` is `pdfmd -b`: each Markdown file in the folder becomes its own PDF beside it.
It takes the current folder when you name none (`pdfmd -b` alone refuses), and every
other option is pdfmd's.

`mdpdf` turns bookmarks and attached links on and combines several inputs into one
PDF; like the Go `mdpdf` it also takes the output as a second name (`mdpdf notes.md notes.pdf`).
The npm `mdpdf` has other keys under the same name, and `mdpdf` answers those too: `--style FILE` (and the `MDPDF_STYLES`
variable) is a style sheet, `--format A4|Letter` the paper, `--orientation landscape` a turned page, and
`--border`, `--border-top|-left|-bottom|-right` the margins (`mm`, `cm`, `in`, `px`). A style sheet is read by the HTML engines
only, so `-e html` is added unless an engine is named. `--header`/`--footer` are told apart by their value: a `.html` or `.hbs`
file is the npm one's (Puppeteer markup, which pdfmd cannot use, so it is named on standard error and left out, with `--h-height`,
`--f-height`, `--no-emoji`, `--gh-style` and `--debug`); anything else is the PyPI one's `"left,middle,right"` template. `inkmd` is `pdfmd -e inkmd`; like inkmd it writes the PDF to standard output
when you give `-o -`, or no `-o` while output is piped (at a terminal it writes
`notes.pdf` beside the file instead). The default page is pdfmd's, not Letter: pass
`-p letter` / `--page-size letter`. If the original `mdpdf` or `inkmd` package is
installed too, whichever was installed last owns the command name; both accept the
original's keys.

Plain `pdfmd` also takes `--input FILE`, `--workers N`, and `--as-html` (HTML output).
Repeat `--input` or mix it with positional files and folders in command-line order.
`--stylesheet FILE`, `--style FILE`, and `--css-file FILE` add a style sheet and
select an HTML PDF engine when you leave the engine unspecified.
`--format SIZE` and `--page-size SIZE` are paper sizes. `--orientation portrait|landscape`
sets the orientation, and `--border` and its four side forms set the margins.
`--document-title TEXT` sets title metadata for PDF, HTML, Word and OpenDocument.
On the command line it overrides the source title and makes HTML a full page.
`--body-class CLASS` adds classes to the HTML body and makes it a full page too.
Repeat the option or give a space-separated list. Other outputs leave it out with a note.
`--pdf-title`, `--subject`, `--author` and `--keywords` set PDF properties.
Plain `pdfmd` keeps its existing meanings for `-h`, `-s`, `-c`, `-e`, `--css`,
and `--header`.

### Slides

```sh
pdfmd slides -p                   # Beamer slides; each heading starts a slide
```

Set `pdfmd-options: {presentation: true}` in the front matter, a metadata file or a kit mode's metadata to make
`pdfmd slides` build a deck. In folder and global configuration, use `options: {presentation: true}`. The
`--setup` menu also offers this setting. Use `--no-presentation` for an ordinary build when a file enables slides.

**Speaker notes** (v3.32.2). A `::: notes` block under a slide is dropped from the PDF unless you ask for it with `slide-notes` in
`pdfmd-options` (or the config and the `pdfmd --setup` row "Speaker notes"): `show` puts a notes page after each slide, `only` makes
the PDF the notes pages alone (to print), `off` (the default) leaves them out. It adds Beamer's `show notes` / `show only notes`
as a header, so the deck's own `classoption` (`aspectratio=169`) stays; `-V classoption=notes=show` would replace it. It acts in
presentation mode with a LaTeX engine.

```markdown
---
title: Talk
pdfmd-options:
  presentation: true
  slide-notes: show
---

# Results

The yield doubled.

::: notes
Mention the control run before the numbers.
:::
```

<p align="center">
  <img src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/slides.png" width="380" alt="A Beamer slide from examples/slides.md">
</p>

### A whole folder

```console
$ pdfmd notes -b
DEFAULTS  margin 1in, font STIX Two Text, code in Monaspace Neon, title from heading
AUTO: READER. Use --verbose to see in full
OK    notes/lecture.md > lecture.pdf
OK    notes/week1.md > week1.pdf
OK    notes/week2.md > week2.pdf
```

`-b` accepts files, folders or a mixture: `pdfmd -b a.md b.md`, `pdfmd -b a.md notes/` or `pdfmd -b *`.
Each folder supplies its `.md` files as before; explicit files can also use other Pandoc input formats.
Several paths without `-b` do the same (`pdfmd a.md b.md` or `pdfmd *`); `-r` still joins them into one document,
and a single path keeps single-file mode. Resolved duplicates are built once. Non-input paths, including PDFs,
pictures and folders without Markdown, are skipped in one `NOTE`; if nothing remains, the command fails.
Special single-file readers such as PDF-to-Markdown, Calibre ebook input and Quarto are excluded from batches;
Pandoc-readable EPUB files are accepted. With two paths, a skipped PDF beside a selected input also gives the hint
`to name the output, use -o NAME.pdf`. To build just that PDF as an input, name it alone.

Batch builds skip earlier outputs verified against retained build records, including exports given a custom name
with `-o`. Replacing or editing an output, clearing its record or letting the record expire makes the file eligible
as a source again. If several inputs would write the same destination, Markdown wins over other text markup, then
HTML, then office and ebook formats, with name order breaking ties. If the chosen build would replace a selected
source file, it uses a numbered name instead.

Each build produces its own output. `-j N` sets the number of workers over the whole list.
`-o DIR` collects the results in a folder; `-o FILE.pdf` is refused (an existing directory with that name is allowed).
Single-document options such as `--watch` and `--section` are refused as in folder batches.
`--bopen SPEC` opens some of the finished files when
the batch is done: `f5` the first five, `l5` the last five, `fl10` the first five and the last five, `e3` the third, sixth, ninth ... file, `s3` the first, fourth, seventh ... (Python's `[::3]`),
`f2,l3` a mix, or none for all (any number works; the files open in the order the batch lists them). Add `--recursive` to include
subfolders, and `-o DIR` to collect the PDFs somewhere else. A document with `priority: never` is left out of the batch (one `NOTE`
names it); `--all` includes it. An explicitly named file is built even with `priority: never`.
`draft` and the numbers do not matter here: they only choose one document.

### A book or report from several files

```console
$ pdfmd book -r -o book.pdf
OK    book/01-intro.md
OK    book/02-methods.md
DEFAULTS  margin 1in, font STIX Two Text
OK    REPORT  book.pdf
```

`-r` (also spelled `--report` or `--book`) joins every `.md` in the folder
into a single PDF, in the order of each file's `chapter:` front-matter
field. Pass `--report-in-order` with explicit Markdown files to keep the
order given on the command line instead of sorting by `chapter:` (refuses
missing, repeated or excluded files). An output that pdfmd made from one of these files (the last `-o book.md`, say) is left out with a note; name it to include it.
See [`examples/book/`](https://github.com/aliperdehan/pdfmd/tree/main/examples/book/). `-i FILE` leaves one file
out, and `--exclude-unnumbered` skips files without a `chapter:`.

**How it is built.** A report is built by the build of one document: the first file is the document and the others are
joined after it, so a report gets everything a single document gets (the document and math fonts, `-f/--font`, the retry
with another font when a glyph is missing, the engine chain, `citation-engine`, the cache, the style sheets, the budgets
and `--strict`), and prints the same `DEFAULTS` line. The first file's front matter is the book's; the front matter of
the later files is not merged (a `NOTE` names the keys one of them sets that the report does not use). Set
`pdfmd-options: {report-build: patch}` (or the `--setup` row) for the older build, one Pandoc command over the list of
files; it has the document and math fonts and the titles below, and not the font retry, the cache route or the other
single-document steps.

**Chapters.** A report is chapters: unless the files or a metadata file name a `documentclass:`, a PDF or LaTeX report uses the
`report` class and each level-1 heading is a `\chapter` (a new page, a large title). `documentclass: book` is kept, and so is
`article`, where a level-1 heading stays a section (a `NOTE` says so).

**Titles.** Pandoc merges the front matter of several files and the later `title:` replaces the earlier, so a report of
ten chapters was titled by its last chapter. With two or more files that have a `title:`, each title is now a chapter
heading (level 1), the file's own headings go one level down, its `subtitle:` is a line under the heading, and so are its
`author:` and `date:` when they differ from the book's (the first file's, else a metadata file's). The book then has
no title page of its own unless a metadata file sets a `title:`. A single title is the book's, as before.
`pdfmd-options: {report-titles: first|last}` keeps the first or the last title as the book's instead (no headings are added).

### One long document in several files

For an article-style document that has grown too long to edit as one file
(and unlike `-r`, one that should read as a single document, not a
sequence of chapters), keep a *scaffold* with the front matter, and the
text in a `parts/` folder beside it, one file per section, each starting with
its own heading:

```
report.md                    front matter only (title, author, ...)
parts/10-introduction.md
parts/20-methods.md
parts/30-discussion.md
```

Switch it on once, in a `metadata.yaml` shared by your documents, so the
content files carry no typesetting:

```yaml
pdfmd-options:
  parts: auto        # a document is a scaffold only if parts/ or sections/ exists
```

```console
$ pdfmd report                  # the whole document, report.pdf
$ pdfmd report#methods          # just that part, report.methods.pdf
$ pdfmd report#discussion+appendix      # several: always in report order
$ pdfmd report#introduction     # 05-introduction.md and 10-introduction.md both, if both exist
$ pdfmd parts/20-methods.md     # same as report#methods
$ pdfmd --whole parts/20-methods.md     # the whole document that this part belongs to
$ pdfmd report --list-parts
$ pdfmd old-report.md --split new-folder   # cut an existing single file into parts
$ pdfmd old-report.md --split new-folder --split-depth 2   # ...and subsections too
```

The parts are joined in filename order into one Pandoc run, so the result is
identical to the same text in a single file: labels, citations and numbering
work across parts, and paths are written relative to the scaffold's folder
whichever part they are in. A part rebuilt alone is much faster to compile
and still shows the numbers of the others: before it is typeset, pdfmd has
Pandoc write the LaTeX of the whole document once more (about a second, no
images, no engine), reads which headings, captions, equations and labels it
holds, and has LaTeX replay them at the start of the part. A reference to a
section, figure, table or equation outside the part then prints its number
(`Section 2`, `Equation (3)`, a `\cref` too), in the document's own number style
(Roman sections, numbers per chapter), as a link that leads nowhere; the part's
own sections, figures and equations continue from the parts before it. What the
scan cannot count is whatever the document defines itself (a macro that opens
a figure, say): that label stays `??`, and the build says the numbers are
approximate. So does a label after a caption in an environment the document
defines itself (a table wrapper of a house style): it prints `??`, never the
number of the heading before it, and the build says how many there were.
`\pageref` is always `??`. The last full build's `.aux` (cache on,
below) is exact and is used first; the scan fills in what it does not know.
`pdfmd-options: {seed-labels: auto|aux|scan|draft|off}` or `--seed-labels` picks
the source (`draft` runs LaTeX once over the whole document without output and
without drawing its pictures, TikZ, pgfplots, chemfig and images, for exact
numbers at a fraction of a compile, though a page reference into what was left out
prints `??`; `--no-auto draftpictures` draws them); `off` brings back the `??`. A section of an ordinary document
(`doc#results`) gets the same for the references it makes, but keeps numbering
its own headings from 1.

For HTML, EPUB, Word, OpenDocument, Typst and PDF through an engine that is not LaTeX the
same idea works differently: pdfmd hands Pandoc the whole document with each part in a
marked div, lets pandoc-crossref number and resolve everything, and then keeps only the
part you asked for (`select.lua`). Its headings, figures, tables and equations keep the
full document's numbers, and `[@sec:x]`, `[@fig:y]` to the rest resolve (as links that
lead nowhere). Raw LaTeX `\ref{..}` is a LaTeX-only reference: use pandoc-crossref's
syntax for those writers. See
[`examples/parts/`](https://github.com/aliperdehan/pdfmd/tree/main/examples/parts/).

#### Faster rebuilds: the cache

```yaml
pdfmd-options:
  cache: {aux: true}      # or: pdfmd report --cache
```

keeps LaTeX's cross-reference files between builds (in `~/.cache/pdfmd`), so
an unchanged document is typeset once instead of two or three times, and a
part built on its own shows the exact numbers of the parts left out (taken
from the last full build; without the cache they are counted from the
sources, above). It never skips a build: Pandoc and
LaTeX still process the whole document from the current sources and package
every time, so a change shows in the next build. `cache: {plots: true}` (or
`--cache-plots`; LuaLaTeX) additionally stores each whole picture of a package that takes part
(nulabreport's plots and chemical schemes do) as a
PDF in the document's cache folder and reuses it (a part built alone uses the whole
document's, unless its preamble differs by more than the title) until the package,
the preamble, the engine, TeX Live's packages (a `tlmgr update`) or a file the plot
read changes (its data file, a file of the package's own: checked by
SHA-1 of the contents before every build). Off by default; `--no-cache` for one build; `pdfmd --clear-cache`
(or deleting the folder) is always safe.

*For a package author:* the protocol names no package. A style file that mentions `pdfmdCacheDir` takes part; pdfmd then
defines `\pdfmdCacheDir` (the folder, with a trailing slash) and `\pdfmdCacheVersion` (3: the markers below are version 3) before the document. The package looks
a picture up by its own key as `<folder>/<key>.pdf` with its size in `<key>.dim` (`\pdfmdCacheWd`, `Ht`, `Dp`), typesets
inline on a miss, and appends `<key>@@|@@<macro>@@|@@<arguments>@@|@@<context>` to `<job>.pdfmdreq`. After the build pdfmd
runs each request in a standalone job with the same preamble (`\pdfmdCacheRender` defined, so there is no lookup): the
context, then `\setbox0\hbox{<macro><arguments>}`; that box is the page. A context may hold `@@plain@@` (what follows is read
with ordinary catcodes, not expl3's: settings with spaces in their names), `@@runs=2@@` (typeset twice, for a picture
whose arrows point at its own nodes) and `@@margin=56pt@@` (the page is the box plus that on every side, `\pdfmdCacheMargin` in
the `.dim`: for ink that overflows its box, which you include shifted back). If the job defines `\pdfmdCachePost` after the
box, its text comes back as `\pdfmdCachePostStored` in the `.dim`, for you to run on a hit (a global the picture changes). nulabreport's first names (`\LabPlotCacheDir`, `.plotreq`, `\Lab@pc@wd`) still work as
aliases.

**Where the cache lives.** By default in `~/.cache/pdfmd`, one folder per document.
Folders get moved (a lab report from Downloads into OneDrive), and a cache keyed by
the old path would be lost: so each cache folder records which document it is, and a
document with no cache under its new path takes over the one of the same document
that has lost its original: the same content (SHA-256), or, if you edited it before
moving it, the same name in a folder of the same name, when only one fits. A copy
(the original still there) never takes the original's cache, and plot entries find
their data files again under the new folders. Or keep the cache with the document:

```yaml
pdfmd-options:
  cache: {aux: true, location: document}   # or: --cache-location document
```

puts it in a `.cache/pdfmd` folder beside the document (with a `CACHEDIR.TAG`, so
backup tools skip it, and a `.gitignore`), which travels with the folder. It is
yours to choose per document, in the config file for everything, or with
`--cache-location`. Every level accepts the same aliases: root/user/home/central for global;
local/folder/here/doc/self-contained for document, ignoring case and surrounding spaces. `--clear-cache` clears both places. (The colour-emoji pictures
LaTeX uses are in the same cache.) A word other than `global` or `document` stops a build
that uses the cache; with the cache off it is a warning. HTML output has no cache, so a bad location warns even with `--cache`.

When the usual cache path contains TeX-special characters, set
`options.tex-safe-cache-dir` in the user config to an absolute writable directory
for generated headers, bibliography copies and converted or downloaded graphics used by LaTeX exports.
If a required child is a file or an unwritable directory, pdfmd names it and uses the usual cache for that asset.
The configured children and any selected fallback child must resolve within their respective cache roots.

`pdfmd --cache-info` shows the cache folder and the size of each part: the documents' own caches (`<hash>-<name>/`), the
build records (`builds/`), the folders every document shares (`tex/`, `office/`, `images/`, ...) and the loose files, and how
much is stale: a document cache or a document's build records whose document is gone (each records its document: the cache
in `.pdfmd-source.json`, a build record in its `document:` line; one that records none is counted as unrecorded, not stale).
`pdfmd --clear-cache WHAT` clears one part of it: `builds`, `documents`, `stale` or `all` (the cache folder and the
`.cache/pdfmd` of the folder you are in, as a bare `--clear-cache` without a document); each folder removed is printed with
its size. A bare `--clear-cache` keeps its meaning (with a document its cache, without one all of it). Nothing outside the
cache is touched: a symbolic link in it is removed as a link, never followed, and a cache folder that is itself a link is not
cleared by `all`. `pdfmd --doctor` adds a NOTE when the cache is larger than `cache.max-mb` (the config file's
`options: {cache: {max-mb: 1000}}`, the default, 1 GB; `0` never; `pdfmd --setup`, Cache).

### Tables straight from a CSV file

```markdown
Measured values:

::: {.csv file="data.csv"}
:::
```

<p align="center">
  <img src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/results.png" width="480" alt="A CSV file rendered as a table">
</p>

Or write the data in the document itself, in a code block so that nothing in it is read as Markdown:

````markdown
::: {.csv align="lrr"}
```
Compound,Mass (g),Price
Water,18.015,1.20
"Ethanol, dry",46.07,3.45
```
:::

: Masses and prices {#tbl:m}
````

- Data without attributes may use the bare `::: csv` (no braces): `::: csv` with the lines inside builds the same table as
  `::: {.csv}`. `file=`, `align=` and the other attributes need the braces. `::: csvfile` and `::: csv-x` are other classes.
- `.tsv` is a second name of `.csv`, for data with tabs between the cells: `::: {.tsv file="data.tsv"}`, or `::: tsv` with the lines inside.
  `--extract-inline-csv` moves a bare block's data to a file (the block then has braces, for the `file=`), `--expand-tables`
  turns it into a pipe table, and `--check` reads it as it reads the braced one.
- To show CSV lines as text in a document that has `.csv` divs, switch the table off: `pdfmd-options: {csv: off}` (the
  short form of `csv: {enabled: false}`; a mapping such as `csv: {rows: 30}` leaves the tables on), `--no-csv` for a run
  (`--csv` turns them back on), or the row in `pdfmd --setup`. The filter is then not added and the div stays as written, a
  plain div with its text, without a warning.
- Cells are read as Pandoc Markdown (`H~2~O`, `$x^2$`, `\ce{...}`, `[@key]`); `reader="gfm"` makes them plain GFM.
- A caption is the line after the block (`: Caption {#tbl:id}`, or `Table: Caption`), or `caption="Caption"` inside the
  braces, with the identifier as `#tbl:id` there too. A caption in the attributes wins over a line after the block.
- A relative `file=` is found beside the document (and along the resource path), wherever Pandoc runs. With both
  `file=` and data inside the block, the file is used.
- The delimiter is `delimiter=";"` or its name (`semicolon`, `tab`, `pipe`, `space`, `colon`, `comma`), or
  `pdfmd-options: {csv: {delimiter: semicolon}}` for every table; without one it is guessed: whichever of `,` `;` tab `|`
  splits the first lines into the same number of fields (the extension's own, comma or tab for `.tsv`, on a tie). When
  the guess is not what the file's name says (a `;` file named `.csv`), the build warns and says how to name it.
- Columns are aligned with `align="lcr"` (or `align="left,centre,right"`), or by a second row in the data made of
  `---`, `:--`, `:-:`, `--:` as in a pipe table; `align=` wins. If such a row is really data, say `separator="none"`.
  `widths="5,1,1"` sets relative widths, and a second row with unequal dashes does too. Use `*` in `widths=` to size a
  column by its content. A wrong count gives one warning, ignores surplus widths and sizes the omitted columns by
  content. Fields beyond a short header get columns of their own. Without explicit widths, pdfmd picks
  widths that suit the contents.
- **A spreadsheet** (v3.29) works as the file: `::: {.csv file="results.xlsx" sheet="Run 2"}` (`.xlsx`, `.xlsm`, `.xls`, `.ods`;
  `sheet=` is a name or a number counted from 1, the first sheet when it is left out). The sheet is read by `openpyxl` (xlsx and
  xlsm: the values the file stores, so a cell shown as `1.50` is `1.5`, a date is `2026-01-02`), else by `pandas`, else by
  LibreOffice (the sheet by number); none of them is a `WARN` that says what to install (`pip install openpyxl`). The converted
  CSV is kept in pdfmd's cache by the file's content, the attached source carries the spreadsheet itself, and
  `--expand-tables` reads it too. In Pandoc builds and extraction checks, an outside CSV or spreadsheet needs a trusted folder
  or the tool-path permission (`--allow-document-limits tool-paths` for one run).
- The first row is the header unless you add `header="false"`.
- Large files are capped at 10 rows × 7 columns, so a huge CSV can't
  silently fill 40 pages. A cut table keeps both ends: the first 7 rows, a row
  of `…`, the last 3, and the first 5 columns, a `…` column, the last 2 (about
  any cap keeps its last ⌊√cap⌋: 16 + 4 of 20, 25 + 5 of 30; `cut="head"` or `csv: {cut: head}` keeps the first
  ones only). `rows=all` or `cols=20` raise the cap. When a table is cut, the
  build warns (once per table, with how to show more) and the document shows a short note under the table, only for what was
  cut: *(showing the first 7 and the last 3 of 15 rows)*. `note=off` on the div (or `--csv-note off`, or `csv: {note: off}`)
  leaves the note out, the `…` row still marks the cut, and `note=full` (`--csv-note full`) adds the advice to the note as
  earlier versions did. For every table of a document: `--csv-rows N|all` / `--csv-cols N|all`, or
  `pdfmd-options: {csv: {rows: all, cols: 12, cut: ends, note: short, delimiter: auto, header: false, reader: gfm}}`
  (in the front matter, a metadata file, or the config, where `pdfmd --setup`
  sets rows, columns, the cut, the note and the delimiter); a div's own attributes still win.

**Keeping a short table on one page.** A Lua filter can read the metadata key `tablekeep` (the one in
nulabreport, a lab-report package, keeps a Markdown table of up to that many body rows
whole: it moves to the next page instead of splitting). pdfmd sets it for a run without touching the metadata file:
`--table-keep N` (0 lets every table break), or `pdfmd-options: {table-keep: N}` in the front matter, a metadata file or the
config (also in `pdfmd --setup`). The command line wins over `pdfmd-options`, which wins over a `tablekeep:` in the
metadata. Without any of them nothing is passed, and the filter uses its own default. A filter that does not read
`tablekeep` ignores it. One table can say it for itself in its caption (`Table: Raw data {.keep}`, `{.nokeep}`, `{keep=4}`; several
attribute words are fine: `{#tbl:raw keep=4}`), and a `.csv` block can say it on the div, `::: {.csv file="x.csv" keep=4}` or
`::: {.csv .nokeep}`; the caption's own attributes win over the div's.

This works for every output format.

#### A caption typed by hand

Many documents caption a table with a bold line next to it, `**Table 1: Results**` or `__Table 1: Results__`. gfm has no table caption at all, and in
Pandoc Markdown only `: Results` (or `Table: Results`) is one, so the engine numbers the table itself and the typed label is lost
or printed twice. pdfmd can read such a line as the table's caption. It does so for any reader (the filter works on the parsed
document), and only for a paragraph that is *entirely one bold span*, that starts with a label word (`Table`, and the word of
the document's `lang:`: `Tabelle`, `Таблица`, `Tablo` ... ; more in `table-caption-words`), and stands right above a table that
has no caption, or else right below one. This works within a list item or blockquote as well. Blank lines between them do not matter; a paragraph or a heading between them does, and
a pipe table must start its own block (Pandoc reads a table that touches the line above as text). The label and its number are
cut off, because the engine numbers the table (`table-caption-label: keep` leaves them); the rest keeps its markup, and a
trailing `{#tbl:id}` becomes the table's id, so `@tbl:id` finds it.

It is off until you ask, because it changes documents that already have such lines: by default pdfmd changes nothing and says
once `NOTE  table-captions: 2 lines next to a table read like captions (first: "Table 1: Results")`.

```yaml
pdfmd-options:
  table-captions: on          # note (default: only say), on, off
  table-caption-need-label: off   # on (default); off: ANY line that is one bold span next to a table is its caption
  table-caption-colon-words: 2    # 0 (default, off); gfm: a paragraph `: Results` of at most 2 words is a caption too
  table-caption-words: [Tbl.]     # more label words
```

Every key is also a `--setup` row, at the config and folder levels.

See the [table reference](#pandoc-markdown-table-forms) for worked examples
of the table forms, width modes and guards, measured widths, and row styles.

#### Text tables Pandoc cannot read

Asked for "a table in plain text", chat models (NotebookLM, among others) write something like this:

```
+----------------------------------------------+
| Model Name          | Origin                 |
+----------------------------------------------+
| Replacement Model   | Africa;                |
| (Out of Africa II)  | ~200-100 ka            |
+----------------------------------------------+
```

It is not a Pandoc grid table: the borders have no `+` where the columns meet, the header has no `+===+` line under it, and the
`|` bars drift by a character here and there. Pandoc reads it as a table of one column without a header, and the text runs off
the page. pdfmd reads it as a pipe table instead. Six spellings are repaired:

- **ASCII tables without the inner `+`**, the lazy forms too: a border as short as `+-+`, rows without outer bars (`1 | 2`), middle
  borders left out. The table must be bordered at both ends and have a line with two cells, so a one-column grid table is not touched.
- **Box-drawing tables** (`┌─┬─┐ │ ├─┼─┤ └─┴─┘`; double, rounded and heavy lines): what a terminal, Rich, pandas or tabulate prints.
  Multi-line boxes can use horizontal Unicode rules without corners and leading and interior Unicode dividers such as `│`.
  A closed box with a bare middle rule stays literal with a note, even if a body row lacks its final divider.
  A rule with `═` or `━` under the first row is the header rule. When a closed corner box has a single title cell above a rule that
  opens several columns, the title becomes a header spanning those columns. Complete boxes pasted onto one line work
  too, including wrapped cell lines and the equivalent `+---+` shape with `|` dividers. Boxes can sit in a list or blockquote.
- **psql output**: `id | name`, a rule `----+------`, the rows, and the `(2 rows)` line, which goes with the table.
- **MySQL console output**: a real grid table (`+----+------+`) with no header rule and three rules only. Pandoc reads its body
  lines as one row, so pdfmd takes each line as a row. A body line with an empty first cell (a wrapped line of a real grid table)
  stops this, and the table is left alone.
- **Org-mode tables** (Emacs's outliner markup): `| a | b |`, a rule `|---+---|` (or just `|-`) under the header, more rules between
  row groups. Pandoc's `markdown` reader reads the `+` rule, `gfm` does not; pdfmd rewrites it either way. The rows above the first rule
  are the header, the later rules only group rows and are dropped. A row of alignment cookies (`| <l> | <r> | <c> |`, with a width
  `<r10>` or `<10>`) is dropped and sets the alignment of the columns (a width alone sets none). `#+CAPTION: text` right above the
  table becomes its caption (several lines are joined; any case), and `#+NAME: tbl:id` its identifier; a plain name is dropped.
  This works above any pipe table, one that needed no repair too (`| a | b |` or `a | b` with its `:-|-:` row). `#+ATTR_*:` lines
  above are taken: `:align lcr` sets the alignment (a cookie row wins; a pipe table's own separator row wins over it), every
  other option is dropped with a WARN. `#+TBLFM:` lines below (Emacs's spreadsheet formulas, the cells already hold the result) are
  dropped with a WARN, and never calculated. Other `#+` lines stay as written. A caption needs Pandoc's `markdown` reader, so a
  file with no front matter that has a `#+CAPTION:` line is read with it instead of `gfm`.
- **`|` lines with no separator row**: every line starts and ends with `|`, has two cells or more, the same number on each line, and
  no line is a separator (`|---|---|`). Pandoc makes a paragraph or a line block of it; the first row becomes the header. A real pipe table
  is never touched.

The bars are not trusted to line up: a row is split on its bars, and the first row is the header (every row above a header rule,
when there is one). The lines between two borders are one row (the lines of a wrapped cell are joined with a space). When the body
has no border between its lines, a line whose first cell is empty continues the row above, and any other line starts a row.
pdfmd works on a temporary copy, so the file is never changed, and says
`WARN  table-ascii: report.md, line 12: an ASCII table without a `+` at its column boundaries was read as a pipe table (4 columns, 4 rows)`
for each table. A row with another number of cells than the header is padded or cut, with a WARN of its own. A real grid table
(`+---+---+`) and anything inside code, a comment or the front matter are left alone. A literal `|` inside a cell must be written
`\|`; a cell with several paragraphs or a list needs a real grid table. The parts of a document in parts are read the same way;
the no-Pandoc native renderer does not do it (yet).

```yaml
pdfmd-options:
  table-ascii: repair         # repair (default), note (leave it, say so), off
```

Also a `--setup` row, at the config and folder levels. Use `--fix-tables FILE --dry-run` to preview a saved box repair.
Without `--dry-run` it backs up the source and writes the pipe table. A saved spanning title uses the `<<` cell tags below.
Unicode boxes over `table-box-max-bytes` (16 MiB per box by default) stay literal and emit a
`table-box-limit` note. Use `--read-cap table-box-max-bytes=COUNT` to change it for one run.

#### Cell tags: one cell's alignment, and merged cells

A pipe table sets the alignment of a whole column in its separator row, and cannot merge cells at all. A **tag** in a cell does both for
that cell. The tag can sit anywhere in the cell and is removed with one adjacent space. Tags and the attribute line
also work in pipe tables inside blockquotes and lists, including a table that starts a list item.

```markdown
| Name   | Scores       | << |
|:-------|-------------:|---:|
| vv     | A            | B  |
| x      | 1            | 2  |
| Total  | &c& 12       | << |
| ^^     | y            | z  |
```

Here `Scores` spans two columns (the `<<` cell next to it belongs to the cell on its left), `x` and `Total` span two rows (`vv` and `^^`
point at the cell they belong to), and `12` is centred over two columns.

A tag points at the cell that owns the text: `<<` in a cell means "I belong to the cell on my left", so `Scores &<<&` would merge
`Scores` into `Name`. The text of a covered cell is not lost: it is added to the owner's, on a new line, with a warning.

**What a tag says**

| tag | meaning |
|---|---|
| `l` `r` `c` `j` | horizontal alignment: left, right, centre, justify |
| `t` `m` `b` | vertical alignment: top, middle, bottom of the row (see below) |
| `<<` `>>` `^^` `vv` | merge: this cell belongs to the neighbour on the left, right, above, below. The arrow points at the cell that holds the content; a chain of arrows is followed |

Letters can be written in any order and case, with a comma, a space or nothing between them: `&tl&`, `&T,L&`, `&top left&`. A lone `c` is
horizontal (as it always was); with one other letter it takes the free axis (`mc`, `cm`, `ct` and `lc` read as you would expect), and `cc`
is the centre both ways, the same as `mc`. A lone `m` is vertical. Full words work too: `top middle bottom left right center centre justify`
and `merge-left merge-right merge-up merge-down` (matched in lower case, ignoring `-`, `_` and `.`, so `merge_up` and `mergeup` are
the same word). Use up and down for merging, because top and bottom are the vertical alignment.

**Three spellings, one meaning**

- `&...&` is the one to use: it takes anything, arrows included (`&mc&`, `&<<&`, `&^^,t,c&`, `&merge-up,top&`), and nothing else in Markdown
  or LaTeX means that. It must stand apart: at the start or end of the cell, or with whitespace around it (`AT&T` and `R&D` are text).
- `<...>` takes the letters and words (`<c>`, `<mc>`, `<merge-up, top>`), never a symbolic arrow. `<br>`, `<tr>` and `<tt>` stay HTML (write
  bottom right as `<rb>` or `<b,r>`, top right as `<rt>`), and `<b>` and `<center>` are tags only when the cell has no closing `</b>` or
  `</center>`. The full-name form with commas is the safest.
- A cell that is nothing but `<<`, `>>`, `^^` or `vv` needs no brackets.
- `{...}` and `«...»` are off by default (`K_{c}` and `\textbf{b}` look like tags); `table-tag-brackets: [angle, amp, brace]` turns them on.

Code spans and math keep their contents. Angle tags between code spans still apply when the spans
contain HTML delimiters. Angle tags inside quoted HTML attributes
and tags escaped with a backslash (`\<c>`, `\&c&`) stay literal.

**Vertical alignment**

In LaTeX a row has one baseline, so a cell cannot be centred or put at the bottom by itself; a table that has a `t`, `m` or `b` cell is
therefore drawn as a `longtblr` (the `tabularray` package, which pdfmd adds to the preamble), built from the same table: its columns and
widths, header rows (repeated on every page, without tabularray's "Continued" texts), spans, caption and label. All cells of such a table
start at the top of their row, so `m` and `b` mean the middle and the bottom of the row. A table with no vertical letter stays the
ordinary Pandoc table. HTML gets a `vertical-align` style. Typst combines vertical alignment with the cell's horizontal
alignment. Word and ODT store the alignment in the cell properties. Without `tabularray` (`kpsewhich` cannot find it)
the vertical letters are ignored in a LaTeX build, with one NOTE. A table drawn this way is raw LaTeX to every filter
that runs after pdfmd's cell filter. A later filter's table handler sees a pipe table with spans and horizontal alignment,
but receives no table node for a `longtblr`. This also applies to nulabreport's `labtabular` and `table-keep`.
Beamer exports the rebuilt table as `longtblr` inside its frame.
Cross-references (`@tbl:id`) and citations in the caption are resolved before the table is rebuilt, so they work.

With `tablestyle: grid` in the metadata (the key nulabreport and its kits use) a rebuilt table has every rule drawn (`hlines`, `vlines`)
and its outer padding, instead of the booktabs rules. The style's own look (its cell padding, its caption below the table) is not
copied: a rebuilt table is raw LaTeX to the style's filter.

**Merging**

- The merged region must be a rectangle. If it is not, pdfmd says so (`WARN  cell-tags: ...`) and merges nothing there.
- An empty cell is never merged by itself; only an arrow merges.
- A covered cell that holds text is not dropped: its text is added to the merged cell on a new line, with a WARN.
- A cell of the header can span rows: the body rows it reaches become header rows (a pipe table has one header row).
- A merge arrow that points outside the table is reported and ignored.
- The column widths are worked out for the table as written, before the merge; a merged cell does not widen its columns.

HTML, Typst and Word get the spans from Pandoc's own table model; LaTeX gets `\multicolumn` and `\multirow` (and raw TeX around a one-column
cell with its own alignment, because Pandoc's LaTeX writer ignores that). The Markdown writers write the tags back as `&...&`, which
pdfmd reads again. Pandoc's grid tables merge cells already (a cell that spans lines of `+` borders); this is the short way for pipe tables.
The native (no-Pandoc) renderer does not read the tags.

```yaml
pdfmd-options:
  cell-align: on              # on (default), off: switches every cell tag off
  table-tag-brackets: [angle, amp]   # which spellings are read: angle, amp, brace, guillemet
```

Use `&j&` to justify one cell or `col2.align=j` to justify a column. LaTeX,
HTML, Typst, Word and ODT justify the wrapped lines and leave the last line
ragged. A single line starts at the leading edge. Markdown exports keep the tag
and attribute line.

Both are also `--setup` rows.

#### A table's attribute line: widths, heights, alignment

A pipe table has no way to say how wide a column is, how tall a row is, or how the cells sit in them. A line in braces right under
the table (or under its `Table:` caption) does:

```markdown
| Name   | Description                             | Qty |
|:-------|:----------------------------------------|----:|
| apples | a long description that wraps and wraps |   3 |
| pears  | short                                   |  12 |

{widths="3cm * 15%" row2.height=1.8cm col2.align=l,m valign=m}

Table: Sized {#tbl:sized}
```

| setting | meaning |
|---|---|
| `widths="3cm * 15%"` | the width of every column: a length (`cm mm in pt em`), a percentage of the text width, `*` (a share of what the others leave) or `auto` (the text's own width). A column left out of an explicit list is `*` |
| `col2.width=3cm`, `width=80%` | one column's width; the whole table's width |
| `row3.height=1.5cm`, `height=1cm` | the height of one row or of every row. Row 1 is the header |
| `row3.height-mode=pin`, `height-mode=pin` | use exact heights for one row or the whole table. The default `grow` uses heights as minima |
| `row3.height-shrink=on`, `height-shrink=on` | let tall content in pinned cells shrink in LaTeX and Typst. The default is off |
| `row3.height-shrink-min=65`, `height-shrink-min=65` | smallest scale as a whole percentage. The default is 50 |
| `align=c`, `col2.align=r,m`, `row1.align=c` | the alignment of every cell, of a column's, of a row's: the words of a cell tag |
| `valign=m`, `col1.valign=bottom` | the vertical alignment: top, middle or bottom |

**Which setting wins**, for a cell, from the most specific: its own tag, its row, its column, the column's `:--:` in the separator
row, the table's `align=` / `valign=`, then `table-align` and `table-valign` of `pdfmd-options` (for every table of the document).

A line with no `key=value` in it (`{#tbl:x}`) is not an attribute line. Something that is wrong in one (`col9.width` in a table with
three columns, a width that is not a length) is a `WARN  cell-tags` and is left out; the rest is used.

LaTeX draws a table with a width, a height or a vertical alignment as a `longtblr` (see above). HTML, Typst, Word and ODT
also accept lengths for the whole table and its columns. In these four writers a percentage column refers to the table width
when a width is given. HTML uses CSS table sizing for flexible columns. Typst uses a fractional track for `*` and a content-sized
track for `auto`. Word and ODT start automatic columns from Pandoc's proportions and let the application adjust them.
LaTeX, HTML, Typst, Word and ODT accept row heights. To pin a single row, add
`{row3.height=1.5cm row3.height-mode=pin}` below the table. To set the mode from a
cell, use `&pin&` or `&grow&`. The tag sets the mode for its row and overrides the
row, table and document settings. A row without a height stays automatic.
In pin mode, LaTeX (with tabularray and trimclip), HTML and Typst clip taller content.
Word stores an exact row rule, and ODT leaves the display of overflow to its reader.
Use `&shrink&` or `&no-shrink&` to override shrinking in one cell. LaTeX and
Typst scale taller content as needed and clip any excess at the configured
minimum. Content that fits stays at its original size. Other writers keep
their usual row-height behaviour and report `table-height-shrink-unavailable`.
Markdown writers keep the attribute line, including row modes set by cell tags.
The native (no-Pandoc) renderer ignores the attribute line.

```yaml
pdfmd-options:
  table-align: right          # left, centre, right, justify: every cell with nothing more specific (default: the column's own)
  table-valign: middle        # top, middle, bottom: setting it draws every table of a LaTeX build as a longtblr
  table-height-mode: grow     # grow (default) or pin: applies to rows with a declared height
  table-height-shrink: off    # opt in to fitting taller content in pinned cells
  table-height-shrink-min: 50 # smallest scale as a percentage of the original
```

These are also `--setup` rows. With `cell-align: off`, the attribute line remains an ordinary paragraph and the cell tags stay as text.

Use `pdfmd-options: {table-style: zebra}` for alternating row backgrounds or `table-style: rules` for horizontal
row separators in LaTeX, Typst and HTML. Choose one style. The default is `off`. The `spaced` style adds space to
wrapping LaTeX longtables, using `table-row-spacing` (default 1.4). Set the style in `--setup` or override it for
one table in a CSV div or as a caption attribute with Pandoc 3.8.2 or newer. Word and ODT skip `zebra` and `rules`
with a `table-style-office` note.

**Natural widths stay natural.** Pandoc reads a pipe table with a source line longer than 72 characters as a table of fixed widths taken
from the dashes of the separator row. Tags make lines longer, so pdfmd cuts the padding of the rows it rewrites and, if a line would still
cross 72 that was under it before, tells the filters to give the table the widths it would have had (`<pt nw>`).

#### A line break inside a table cell

A cell cannot hold a blank line or `\par`, and a raw `<br>` is dropped by every writer but HTML (`one<br>two` printed `onetwo` in
LaTeX, in a table or out of it). pdfmd reads every spelling of a line break and gives the target its own, as it does for page
breaks:

| written as | kind |
|---|---|
| `<br>`, `<br/>`, `<br />` (any case) | raw HTML |
| `\newline`, `\linebreak`, `\linebreak[2]` | raw TeX (Pandoc Markdown, not gfm) |
| `#linebreak()` | raw Typst (a ```` ```{=typst} ```` block or span) |
| `<w:r><w:br/></w:r>` | raw Word (```` ```{=openxml} ````) |
| `\crlf` | raw ConTeXt |

Each becomes the writer's line break: LaTeX `\\` (in a table cell a box of lines), Typst `\`, Word a break run, HTML `<br />`. A
spelling already in the target's own language stays exactly as written (`\newline` for LaTeX, `<br>` for HTML). The Markdown
writers keep everything, except pdfmd's flat Markdown (`--to gfm`), which has no raw HTML and so gets a hard break. A paragraph
or cell that is nothing but breaks is left alone (the `space` markup kind reads a lone `<br>`), and a break at the very start
or end of a run of text is dropped. A backslash at the end of a line and two spaces at the end of a line are line breaks
Pandoc reads itself.

It differs from page breaks in one thing, the default. Page breaks are off until you ask; line breaks are `auto`: every
spelling is carried **inside table cells**, where there was no other way to get a second line, and text outside a table keeps
what each format makes of it (a `<br>` in a LaTeX paragraph is still dropped). Ask for more with the families:

```yaml
pdfmd-options:
  linebreak: true             # auto (the default: every family, table cells only), true / all (every family, everywhere),
                              # false, or a list of families, everywhere: [html, tex, typst, word, context]
```

`--linebreak [KIND ...]` (bare: all, everywhere) and `--no-linebreak` do the same for one run.

Also a `--setup` row, at the config and folder levels.

#### Turning tables into CSV blocks, and back

```
pdfmd --extract-tables report.md      # every table becomes a .csv block reading tables/<name>.csv
pdfmd --expand-tables report.md       # and back to ordinary tables
```

`--extract-tables` rewrites the document in place, after copying the old one to the backup folder, and says so. Pipe,
simple, multiline and grid tables are all read (the ones inside code blocks are not tables). The files are named after
the captions (`Masses and prices` gives `tables/masses-and-prices.csv`), or `table1`, `table2` by position;
`--table-names a,b,c` names them, and a list that does not match the number of tables is an error that changes nothing.
`--table-numbers 1,3-4` extracts just those tables (by position in the document) and leaves the rest; the names then go to
the chosen ones. In a document in parts the data goes to the report's `tables/` folder and an unnamed table is named after
its part (`discussion-table1.csv`).
The caption, the alignment and the widths the document chose stay as attributes of the block, and before anything is
written Pandoc reads the old and the new document and the tables must come out the same. A table Pandoc cannot write
as CSV (a list inside a cell, a cell spanning rows, no header row) is left as it is, with the reason; so is every
`.csv` block already in the document, and if the check fails the whole document is left untouched and the command exits
with an error. A document with no front matter is built as `gfm`, which reads pipe tables only, so only those are
touched there. `--tables-inline` puts the data
inside the document (in a fenced block) instead of in files, `--tables-dir DIR` picks the folder, and `--dry-run` shows
the change without making it. `--expand-tables` is the reverse, every row included. It honours the tightest
configured `soffice-timeout` when a spreadsheet requires LibreOffice.

A `.csv` block that holds its data inside the document stays as it is, unless you pass `--extract-inline-csv`, which moves
that data to a file as well. To keep one table or block as it is whatever you run, put `<!-- pdfmd: ignore -->` on the
line above it (or under its caption); the comment survives comment stripping, because pdfmd's own comments are kept.
A comment between a table and its caption would stop Pandoc from reading the caption as one, so there is no such
position.

### Project Pandoc templates and citation styles

Use `--template SOURCE` or `pdfmd-options: {template: SOURCE}` to set a Pandoc template.
Try `pdfmd report.md --template eisvogel -e pdflatex` for the bundled Eisvogel 3.5.1
layout. It needs TeX packages and also works with XeLaTeX and LuaLaTeX.
For a separate copy, run `pdfmd --install eisvogel` and use the printed path with `--template`.
In a chain such as `-e tectonic,xelatex`, pdfmd uses the bundled template
if the local Eisvogel preflight exceeds `eisvogel-template-max-bytes` (8 MiB
by default). One note names the engines that can try the bundle and gives the
`--read-cap eisvogel-template-max-bytes=COUNT` override.
With no explicit template, pdfmd checks `<name>.<writer>` and `template.<writer>`
in the project root, `templates/` and user config.
A PDF uses the writer of its engine, for example `template.latex`,
`template.typst` or `template.html5`. Citeproc looks for `<name>.csl` or
`csl.csl` in the same places if the build does not name a style.
A style in Pandoc defaults takes precedence over `pdfmd-options.csl`.
`--verbose` shows the winner. Use `--no-auto template` or `--no-auto csl` to
disable either search. With `--attach-source`, opt in to carrying the local
template with `--attach-template` or `pdfmd-options: {attach-template: true}`.
An external template restores under `templates/`, with a numbered name if a
project file already uses its name. A bundled template counts towards `bundle-max-mb`.

Use `--install template:SOURCE` for a pandoc-templates.org name, a GitHub
repository or an asset URL, and `--install csl:SOURCE` for a CSL name or link.
Give `#ASSET-PATH` for a repository with several matches. After reviewing the
source, revision and licence, use that same SOURCE with `--template` or
`--csl`, or use `--reference-doc` for a pinned Office reference document.
Repeat the install command to refresh the pinned copy. When available,
Pandoc checks the downloaded text template before it replaces the pin.

### One style sheet for the page: `--css`, `pdfmd.css`, `css-scope`

A `.css` file styles HTML, EPUB and PDFs made by an HTML engine. Explicit `css:` metadata (including `-M css:FILE`),
`pdfmd-options: {css: file.css}` (a name or list) and repeatable `--css FILE` sheets keep
their cascade. With no explicit sheet, pdfmd takes the first `<name>.css` or `pdfmd.css`
from the project root, `templates/`, user config or the accessory folders, in that order.
`--no-auto css` switches the search off.

```css
@page { size: A4; margin: 2cm 2.5cm }                 /* paper and margins */
body  { font-family: "STIX Two Text"; font-size: 11pt; line-height: 1.3; text-indent: 1.2em }
a     { color: #0645AD }                              /* links */
code, pre { font-family: "JetBrains Mono" }
```

With `css-scope: all` (`pdfmd-options`, or `--css-scope all`; the default is `html`) the sheet is read for the other writers
too: those four rules become the paper, margins, font, size, line spacing, indent, link colour and code font that LaTeX,
Typst and Word take, **below** what the document, its metadata and the command line set (`--verbose` says
"body font-size 11pt -> fontsize=11pt" for each one it used, and names what it did not: tables, anything else).
Only rules that say it plainly count: `@page`, `html`/`body`/`:root`, `a`, `code`/`pre`, `h1`-`h5`; the last one wins. A media
query is read as a browser prints (v3.29): `print` and `all` apply, `screen` and the other media types do not, a comma is "or",
`only` and `not` count, `(orientation: landscape)` is read against the sheet's own `@page` size, and a feature of the screen or of
a width (`(min-width: 600px)`) is not for a printed page and is named. A body size LaTeX has no class for (anything but 10, 11
and 12 pt) is named, not used. It is a small reader on purpose: a CSS cascade has no counterpart in LaTeX.

Word and Typst also take `h1`–`h6` rules for colour, font size, family,
weight and style. A Word reference document keeps its own styles. Typst
applies the sheet's rules before the template's own rules, so a template
can override them.

pdfmd shows its own options in British spelling. Use `--colour`, `--flavour`, `markup: centre` and
`smiles: {palette: colour}`, or their American spellings `--color`, `--flavor`, `center` and `color`.

Pandoc's own variable names accept British spellings too: `colourlinks`, `linkcolour`, `urlcolour`, `citecolour`,
`fontcolour`, `backgroundcolour` and the other `colour` variants, plus `centre`, `licence` and `organisation`.
Use them in front matter, metadata files, kits, folder or global metadata, and `-V`/`--variable` or `-M`/`--metadata`.
pdfmd passes Pandoc its own spelling; when both spellings occur in one place, Pandoc's wins and a NOTE names the ignored alias.

Headings (v3.29): `h1`-`h5` with a `color`, `font-size` (`em`, `%`, `pt`, `px`: of the body's size), `font-family`,
`font-weight` or `font-style` are set for LaTeX too, as titlesec's starred formats (the numbering and the spacing stay the
class's; `h1` is `\section`, `h2` `\subsection` ... `h5` `\subparagraph`; `h6` has no LaTeX level). It is done only for the plain
article class, and never over a document that formats its headings itself: a `titlesec`, `sectsty`, KOMA or memoir command, or a
`\section` of its own, in the preamble, the `header-includes` or a metadata file, is named in a `CSS` note and nothing is added
(and when `titlesec` is not installed, one LaTeX warning says so). A family needs XeLaTeX or LuaLaTeX.

### A cover: `cover`

`pdfmd-options: {cover: true}` puts the title block (title, subtitle, author, date) on a page of its own and starts the text
on the next (v3.29): LaTeX's `titlepage` class option (for the article, report and book classes and KOMA's; another class is
left alone), and a page break after the title block of an HTML-family PDF (WeasyPrint, a browser, Calibre) or an HTML page.
`cover: picture.png` (relative to the document) puts that picture on the first page of such a PDF, before the title, and is the
cover of an EPUB, so of the Kindle book Calibre makes from it (Pandoc's own `cover-image:` does the same for an EPUB). A
Word, OpenDocument or Typst file says once that the key was not applied. Off by default: the title block stays on page 1.

### Code: wrapping and line numbers

With a LaTeX engine and the `fvextra` package, long lines in code blocks wrap at the margin. Blocks build without
this wrapping if `fvextra` is missing. Use `{wrap=false}` on one block, `--no-code-wrap` or `code-wrap: false`
in `pdfmd-options` to turn it off. Inline code in backticks can break after `/`, `.`, `_`, `-`, `\\`, `:`, `=`, `&`, `?`
and `#`, without a printed hyphen, only to avoid an overflow; code that fits keeps its layout. Headings keep unsplit code for PDF bookmarks. `--no-code-wrap`,
`code-wrap: false` or `--no-auto codewrap` turns off both inline and block wrapping. Line numbers are off until you ask for them:

````markdown
``` {.python .numberLines startFrom=10}
def f(x):
    return x * 2
```
````

`--line-numbers` (or `pdfmd-options: {line-numbers: true}`, or the setting in `pdfmd --setup`) numbers every code block,
`--line-numbers 5` numbers every fifth line, `{.noNumberLines}` leaves one block out, and `step=5` and `numbersep=8pt`
adjust a single block.

### Images: SVG and remote ones

LaTeX reads PDF, PNG and JPEG. In a LaTeX or Word build, pdfmd leaves Markdown SVG images to Pandoc when
`rsvg-convert` is installed. For other SVGs it handles, including raw `\includegraphics{figure.svg}` and
`\includesvg{figure}`, pdfmd tries the same chain as diagrams: `rsvg-convert`, Inkscape, `cairosvg`,
`svglib`, LibreOffice, Typst, then resvg. Typst can make a vector PDF on a page the size of the SVG with no margin.
Resvg makes a PNG. pdfmd caches its conversions by the SVG's content. When a PDF is wanted, pdfmd tries newly
available vector converters before reusing a cached PNG fallback. A raw `\includegraphics` also gets `graphicx` loaded,
which Pandoc only does for a Markdown image (a PNG in one used to stop the build with "undefined control sequence").
A Markdown image from the web is cached for a week, so an SVG badge or a build with a Pandoc that lacks HTTP
support can use a local copy. If fetching a fresh copy fails, pdfmd keeps the older cached image. When the network
is unavailable and there is no cached copy, pdfmd warns and the image's description stays. `--no-auto svg` and `--no-auto remoteimages` turn the two off, and
`pdfmd --doctor` lists the chain and every converter found. Typst on PATH wins over the one
`--install typst` or `--install full` puts in pdfmd’s tools folder; conversion uses pdfmd’s fonts folder.
The `image-dpi` option (`pdfmd-options: {image-dpi: 192}`, `--image-dpi N`, or `--setup`) controls raster SVG
conversion and Graphviz PNGs; default 192, preserving the existing diagrams. Exported pages (`--to png|jpg|tiff`)
keep their default 300. The maximum resolution is 2400 dpi. Vector PDFs keep their size.

### Diagrams written as code

`pdfmd --install diagram:all` fetches D2, Graphviz and resvg; `--install diagram:resvg` fetches only resvg
(about 3 MB), checked against GitHub’s SHA-256, into pdfmd’s tools folder. Delete its `resvg` executable
(`resvg.exe` on Windows) there to remove it, as for D2.

````markdown
```mermaid
graph LR; Sample --> Reaction --> Product
```

```{.dot #fig:flow caption="The *flow* of the experiment" width=60% engine=neato}
digraph { sample -> reaction -> product }
```

```d2
sample -> reaction -> product
```
````

A fenced block whose class is `mermaid`, `d2`, `dot` or `graphviz` is drawn by the tool that reads that language and the
picture takes its place: [Graphviz](https://graphviz.org) (`dot`), [D2](https://d2lang.com) (`d2`) and
[Mermaid](https://github.com/mermaid-js/mermaid-cli) (`mmdc`). pdfmd asks each for the format the output takes: a PDF
for LaTeX, an SVG for HTML (inside the file, so it can be sent on its own) and Typst (a PNG for Mermaid, whose SVG
Typst cannot show), a PNG for Word and OpenDocument, and for flat Markdown (`--to gfm`) an SVG in the `_files/` folder
beside the output, except a Mermaid block, which stays as it is because GitHub draws it. A text output keeps the source.
Drawings are kept in the cache by their content, so a rebuild does not draw them again. `caption="..."` makes a figure
(`{#fig:id}` with pandoc-crossref numbers it), `width=` sizes it, `engine=` picks the Graphviz layout (`dot`, `neato`,
`fdp`, `sfdp`, `circo`, `twopi`, `osage`, `patchwork`), `theme=` the Mermaid theme, `layout=` the D2 layout (`dagre`,
`elk`). A tool that is
not installed leaves the block as code with one warning (`--strict` makes it an error) and says how to install it;
a diagram the tool cannot parse stays as code too, and the warning gives the tool's own words, and so does one whose tool does not
finish in `diagram-timeout` seconds (120 by default, with project values limited by the user's ceiling; see "Diagram time limit" above). `pdfmd --install diagram:d2`
puts D2's release binary (17 MB, checked against the SHA-256 GitHub lists) in pdfmd's tools folder, and `--install
diagram:dot` Graphviz built to WebAssembly (2 MB, run by node, which pdfmd fetches when there is none): it writes only SVG,
which pdfmd converts for a PDF or Word picture with the shared SVG chain (D2 needs the same), and it sizes labels
by Graphviz's own estimate of the font, a couple of percent off the real tool's. A tool of your own on PATH is always the one
that runs. SVG conversion uses the same chain as images, ending with Typst and resvg; Typst produces vector PDF
for LaTeX and PNG for Word, while resvg is a PNG fallback for either. Without a working converter the diagram
stays as code; the warning names the missing tools (including Typst and resvg) or the failed converters.
`pdfmd --doctor` shows the shared chain and which converters are found, and
`--no-auto diagrams` turns the whole thing off. The attributes need Pandoc's Markdown (a file with front matter); a file
read as gfm takes the plain ```` ```dot ```` form. Mermaid needs Chrome (mermaid-cli downloads one); in a sandbox
`PDFMD_MMDC_CONFIG=puppeteer.json` is handed to `mmdc -p`.

### Editable in LibreOffice, and one file that carries its data

`--hybrid` makes the PDF a LibreOffice *hybrid PDF*: besides its pages it carries an OpenDocument copy of the document
(`Original.odt`, or `.odp`, `.ods`), and when LibreOffice opens the PDF it opens that copy as a document you can edit,
instead of the pages in Draw. For `pdfmd minutes.docx --hybrid`, LibreOffice converts the document to `.odt`
for the attachment. Matching OpenDocument inputs (`.odt`, `.odp`, `.ods`) are attached as they are. A Markdown
file gets an `.odt` built by pdfmd with its metadata, so what LibreOffice shows is the
Word-route rendering of the source (not the LaTeX pages). `pdfmd --restore report.pdf` writes the ODF file back out.
`pdfmd-options: {hybrid: true}` or `pdfmd --setup` makes it the default.

A single Markdown file can carry its data too: `pdfmd report.md --assemble-only --embed-metadata files -o report.one.md`
folds in the images, CSV tables and included files the text points at (text as it is, anything else as base64), and the
file builds on its own, in an empty folder; `pdfmd --unpack` writes them back byte for byte. It is left out of the default
kinds because it can be big (`bundle-max-mb` caps it); for a PDF, `--bundle` stores the same files beside the source.

### HTML, LaTeX, Typst and Word pieces inside Markdown

Markdown can carry raw pieces: `<img>`, `<table>`, `<b>` and `<div>` (HTML), `\ce{...}` or a tikz picture (LaTeX), a
`` ```{=typst} `` block, Word or OpenDocument XML. Pandoc keeps the ones written in the format it is writing and drops
every other, silently, so a document that mixes them loses pieces in every build. `pdfmd-options.raw` (or `--raw`) says
which syntaxes take part in each output family, and carries the foreign ones over:

```yaml
pdfmd-options:
  raw:
    tex:    [tex, html, typst]   # LaTeX builds: PDF through lualatex, xelatex ...
    typst:  [typst, html, tex]   # Typst builds
    html:   [html, tex, typst]   # HTML, EPUB, PDF through weasyprint and the other HTML engines (-e html)
    office: [office, html]       # Word and OpenDocument, and PDF through soffice
```

```sh
pdfmd report --raw               # everything for every family
pdfmd report --raw-for html=tex,typst --raw-for tex=html      # or per family, on the command line
```

A family takes the syntaxes it lists, in this way: its own syntax stays as written; **HTML** is read by Pandoc's HTML
reader, so an `<img>` becomes the target's image (an SVG then goes through the image conversion below), a `<table>` a
real table, `<b>...</b>` bold text and a `<div>` around Markdown a division, even when the opening and the closing tag
sit in separate pieces; **LaTeX** is read by Pandoc's LaTeX reader (what it does not know, a custom macro, stays LaTeX
and is lost outside LaTeX; Word builds keep their own LaTeX route, see
[Word and OpenDocument output](#word-and-opendocument-output)); **Typst** is drawn by `typst compile` as a cropped
vector picture, a PDF for LaTeX, Typst and Word, an SVG for HTML. A syntax a family does not list is dropped, its own
included, which is odd but a clear way to say "this output has no HTML in it". A family not mentioned is left to Pandoc
as it always was, `raw: all` lists everything, and `--no-raw` turns it off for a run. Pictures are kept in pdfmd's cache by
their content. (An HTML file that is not self-contained points at the cache; use `--self-contained` to carry them.)
A LaTeX picture Pandoc cannot read (a `tikzpicture`, `circuitikz`, `pgfpicture`, `forest`, `\chemfig`...) is drawn by a LaTeX
engine with the `standalone` class, after the document's own preamble and `header-includes`, and placed as a vector picture
in HTML, Typst and flat Markdown builds (an SVG for HTML and Markdown; a piece that does not compile is reported and left
out). Not yet: HTML drawn as a picture, Word XML as
anything but Word XML.

Without `raw`, HTML, Typst, EPUB, HTML slides and PowerPoint leave raw LaTeX out, as Pandoc does. The warning `raw-latex-left-out` says how
many pieces there are and where the first one is. Formulas, definitions (`\newcommand`) and commands that only arrange a
printed page (`\vspace`, `\newpage`, `\label`) are not counted.

**Page breaks in every format.** Each output understands one way of writing a page break and drops the others: LaTeX
takes `\newpage`, WeasyPrint a CSS-break `<div>`, Word only its own XML, Typst none of them. Ask for it and every
spelling of the families you name becomes the output's own (LaTeX `\newpage`, Typst `#pagebreak`, a CSS break for HTML,
EPUB and WeasyPrint, a Word or OpenDocument page break, a form feed in `--to txt`, `<!-- pagebreak -->` in `--to gfm`):

```yaml
pdfmd-options:
  pagebreak: true              # every family; or a list of them:
  # pagebreak: [comment, tex]
```

| family | spellings |
|---|---|
| `comment` | `<!-- pagebreak -->`, `<!-- page-break -->`, `<!-- newpage -->`, `<!-- new-page -->`, `<!-- pdfmd: pagebreak -->` |
| `tex` | `\newpage`, `\pagebreak`, `\pagebreak[3]`, `\clearpage`, `\cleardoublepage` (an odd page) |
| `html` | `<div style="page-break-after: always"></div>` (or `break-before: page`), `<div class="pagebreak"></div>`, `<hr class="pagebreak">` |
| `div` | an empty `::: pagebreak` (or `newpage`) |
| `typst` | a raw `` ```{=typst} `` `#pagebreak()` |
| `word` | a raw `` ```{=openxml} `` page-break paragraph |

It is on, every family, in the `pdfmd` and `obsidian` flavours (v3.32.24; before, off unless asked) and off with `flavour: pandoc`, `gfm`
or `commonmark`; `pagebreak:` in the document, a metadata file, or `pdfmd --setup` under *Universal markup* names the families (or
`false`) instead; `--pagebreak [KIND ...]` and `--no-pagebreak` decide for one run. A spelling already in the output's own language stays as written,
and slides leave a break out with a note. The built-in renderer (no Pandoc) reads the comment and TeX spellings anyway.

For Pandoc builds, set `pdfmd-options.pagebreak-marker` or pass `--pagebreak-marker TEXT`
to make a matching plain-text paragraph a page break. The default is unset.
A matching prose paragraph also breaks, so choose a marker that you use only at page boundaries.
The trimmed marker can use up to 1024 UTF-8 bytes.

**Callouts in every format** (v3.29, the first kind of *universal markup* after page breaks). GitHub's and Obsidian's
`> [!NOTE]`, a fenced `::: note` and Quarto's `::: callout-tip` are a block quote or a div to Pandoc, and print as plain text.
Ask for them and each becomes a box of the writer's own: LaTeX a `tcolorbox` (a plain indented quote when that package is not
installed), Typst a tinted block, HTML, EPUB and the HTML engines' PDFs a `div.callout` with its style, every other writer
(Word, OpenDocument, Markdown ...) a block quote with a bold title:

```yaml
pdfmd-options:
  markup: callouts             # or: markup: true (every kind there is)
```

```markdown
> [!warning] Mind the gap
> The title is the rest of the first line, the body the lines after it.

::: {.tip title="Another way"}
A fenced div takes `note`, `tip`, `important`, `warning` or `caution` as its class, `title=` for the title.
:::
```

The five kinds are GitHub's (`note`, `tip`, `important`, `warning`, `caution`); Obsidian's others map to them (`info`, `todo`,
`example`, `abstract` to note; `success`, `check`, `hint` to tip; `question`, `help`, `faq` to important; `failure`, `danger`,
`error`, `bug` to caution; `attention` to warning), and an unknown name is a note titled with it. In the Obsidian
flavour, HTML callouts with `[!tip]-` start folded and those with `[!tip]+` start open. Other outputs and flavours
drop the fold marker. On, every kind but `space`, in the `pdfmd` and `obsidian` flavours (v3.32.24; before, off unless asked), and off with `flavour: pandoc`,
`gfm` or `commonmark`; `markup:` in the document, a metadata file, or `pdfmd --setup` under *Universal markup* names the kinds (or
`false`) instead; `--markup [KIND ...]` and `--no-markup` decide for one run. The built-in renderer
keeps the callout as a plain quote, including inline code in its title. Word uses its block quote style.

**A table of contents where you put it** (v3.29, `markup: toc`). `[TOC]`, `[[_TOC_]]` and `<!-- toc -->` alone in a paragraph, or
a raw `\tableofcontents` for a writer that is not LaTeX, become the contents at that place: LaTeX's `\tableofcontents` (filled in
one build, with the page numbers), Typst's `#outline()`, a Word TOC field (Word offers to update it when the file is opened) and,
for every other writer (HTML, EPUB, Markdown, OpenDocument ...), a nested list of links to the headings down to level 3, with a
bold "Contents" above it. `markup: [callouts, toc]` or `markup: true` for both; `--markup toc` for one run. A marker inside a
sentence is text.

**Centred text** (v3.29, `markup: centre`). `<center>` ... `</center>` around blocks (the closing tag in its own paragraph),
`<div align="center">`, `<div style="text-align: center">`, a fenced `::: centre` and, for writers that are not LaTeX, a raw
`\begin{center}` ... `\end{center}` all centre what they hold: LaTeX's `center` environment, Typst's `#align(center)[...]`, a
`text-align` div in HTML, EPUB and the HTML engines' PDFs, and in Word and OpenDocument the paragraph style `PdfmdCenter` (a style of that name in your own
reference document keeps its own look). PowerPoint keeps the text and says so once. `markup: [callouts, toc, centre]` or `true` for all; `--markup centre` for one run.

The built-in inkmd renderer also centres blocks, highlights text and draws
underlines. Its markup warning lists the other universal styling it dropped,
and the text is kept. These interpretations respect `--no-markup`.

**Highlighted text** (v3.29, `markup: highlight`). `==marked text==` (across several words, with emphasis inside, over a line
break) is highlighted: LaTeX with `soul`'s `\hl` in a pale yellow (LuaLaTeX: `lua-ul`'s `\highLight`, with the `luacolor` it needs, when both are
installed; plain text when `soul` is not installed either), Typst with
`#highlight[...]`, HTML, EPUB and `--to gfm` with `<mark>`, Word and OpenDocument with the character style `PdfmdHighlight` (yellow shading).
OpenDocument highlights need Pandoc 3.2 or later. Earlier versions keep the text and its emphasis.
Pandoc's own Markdown output keeps `==...==`. A lone `==` or one inside code stays as written; a closing `==` followed by
punctuation (`==end==.`) works. `markup: [callouts, toc, centre, highlight]` or `true` for all; `--markup highlight` for one run.

**Underlined text** (v3.32.26, `markup: underline`). `<u>text</u>` and `<ins>text</ins>`, which a Markdown reader keeps as raw HTML that
LaTeX, Typst and Word drop, become Pandoc's own underline: LaTeX `\ul` (`soul`, or `lua-ul` under LuaTeX), Typst `#underline[...]`,
Word and OpenDocument an underlined run, HTML `<u>`; the Markdown family keeps the tags. Both tags must be in the same paragraph.

**Blocks kept on one page** (v3.29, `markup: keep`). A fenced `::: keep` (also `nobreak`, `keep-together`), a div with
`style="break-inside: avoid"` and, for writers that are not LaTeX, a raw `\begin{samepage}` ... `\end{samepage}` hold what they
contain on one page where it fits: LaTeX's `samepage` environment, Typst's `#block(breakable: false)[...]`, a `break-inside:
avoid` div in HTML, EPUB and the HTML engines' PDFs, and Word paragraph properties that keep each paragraph intact and link it
to the next paragraph within the block. Pandoc's OpenDocument writer and PowerPoint keep the text and say once that it is not held.
`--markup keep` for one run.

**The paper** (v3.30.42). `--paper a4,landscape`, `papersize: a4,landscape`, `geometry: landscape` and `classoption: landscape` turn
the page on every engine: LaTeX (the size as a class option, the turn through `geometry`), Typst (`flipped`), WeasyPrint (`@page`
size, which it ignored before: a `papersize: letter` printed A4), Calibre, the browsers, Word and the built-in renderers. Other
spellings work too: `a4paper`, `us-letter`, `A4`, and `a3`, `a2`... (LaTeX classes have no `a3`; pdfmd gives it to `geometry`).
`--paper landscape` alone turns whatever paper the settings name. `--no-auto papersize` leaves all of it to Pandoc.

**Landscape pages** (v3.29, `markup: landscape`). A fenced `::: landscape`, a div with `style="page: landscape"` and, for writers
that are not LaTeX, a raw `\begin{landscape}` ... `\end{landscape}` put what they hold on pages turned sideways, the document
going back to portrait after it: LaTeX with `pdflscape` (the page is rotated in the PDF; `lscape`, or no turning, when it is not
installed; a `landscape` environment that a kit's package, the class or your `preamble.tex` defines is used instead, and
pdflscape is not loaded, v3.33.67), Typst with `#page(flipped: true)[...]`, WeasyPrint and the browsers with a named page (`@page landscape`: the browsers
get the document's paper turned; WeasyPrint's is its own A4 unless your own `@page landscape` says otherwise), Word with two
section breaks (the file's own paper and margins, headers and footers, turned for the block; a block at the very start or end, or two
in a row, make no empty page). OpenDocument switches between the document's page layout and a landscape copy using master pages.
Calibre and PowerPoint keep the text and say once that no landscape page was made. `--markup landscape` for one run.

**Where the appendix starts** (v3.29, `markup: appendix`). A raw `\appendix`, `<!-- appendix -->` or a heading with the class
`{.appendix}` marks the start: the sections after it are lettered (A, B, A.1) in LaTeX (`\appendix`) and Typst (a heading
numbering of letters and a counter reset). It matters for a document that numbers its sections (`--number-sections`); without
numbers Typst gets nothing and LaTeX's `\appendix` changes nothing visible. Other writers keep their own numbering and say once
that the lettering is not made.

**The full reference in place** (`markup: fullcite`). `[@trinkaus1984]{.fullcite}` prints the formatted reference of that source where it
stands, instead of only the one combined list at the end, as an annotated bibliography wants it. Alone in its paragraph it is the
entry as a block, with the hanging indent of the bibliography; inside a sentence it is the text of the entry. `::: fullcite` with one
`@key` a line places several, and the older `[[fullcite:key]]` (alone in its paragraph) is read in every flavour, Obsidian's
included. The key is a real citation, so citeproc loads it without `nocite`, and without pdfmd the span is an ordinary citation. A
key with no reference is `WARN  doc.md: fullcite: no reference for 'key'` (counted by `--strict`), and the citation stays. Backslash
the brackets of the span (`\[@key\]{.fullcite}`) or put any spelling in code to print it as written (the old spelling cannot be
backslashed: Pandoc reads the escaped brackets as the same text). The entry takes its indent from the style (citeproc's
`hanging-indent`): `\hangindent` in LaTeX, `#par(hanging-indent:)` in Typst (whose writer ignores that class), a margin and a negative
`text-indent` in HTML and EPUB, the *Bibliography* style in Word and OpenDocument, the entry as it is in the other writers. With
`citation-engine: biblatex` / `natbib` it is `\fullcite{key}` / `\bibentry{key}` (and `fullcite-list` does not apply: those packages print their own list). In the native tier (no Pandoc) the citation is left as
written, as every citation is.

`fullcite-list: rest | all | none` (`pdfmd-options`, the document, its metadata files, a folder's `.pdfmd`, the global setup in
`pdfmd --setup`; `--fullcite-list` for one run, which wins) says what becomes of the combined list: `rest` (the default) takes the
placed entries out of it and, when none is left, the list and the heading right before it; `all` keeps it whole (a report that opens
with an annotated bibliography); `none` has no combined list. One entry or one block overrides it: `[@key]{.fullcite list=keep}` /
`list=drop`, `::: {.fullcite list=keep}`. HTML-family outputs keep citation links pointing to the first placed copy
when the entry leaves the list. The word `fullcite` is in `markup:`, so it is on in the `pdfmd` and `obsidian` flavours and
off in `pandoc`, `gfm` and `commonmark`, and `markup: [callouts]` or `--no-markup` switches it off. The indent width is `bibliography-indent` (1.5em, Pandoc's own, when it is not set).

**Local excerpt records** (`--excerpts`, P1b). Keep source passages, page pointers,
area selections and private notes in one `excerpts.json` per project. These commands
work without Pandoc or Colophon. Since v3.34.7, Pandoc builds use the records
to resolve excerpt markers before citation processing. Source PDFs are never written.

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
pdfmd --excerpts remove 1 --force
pdfmd --excerpts sources add glass sources/glass.pdf --pages '[[2,"41"]]'
pdfmd --excerpts sources match sources/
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
`sources` and matching proposals, a record for `show`/`edit`, `{id, markers}` for
`add`, `{removed}` for `remove`, `{markdown}` for `export`, and `{error}` on failure.
Plain `list` prints a table with one row per record, showing id, key, page and
kind, plus locator, label, supplement and creation date when present. It
shortens long values with `…` to fit the terminal (80 columns in a pipe).
`--key` and `--unused` filter the table. Use `--json` for the complete records.
Plain `add` prints the id and `[@x:ID]`, `[@KEY#ID]` (a remark has only the short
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
numbers and excluding hidden folders, code, comments, math, raw blocks and other
record-file namespaces. It accepts both marker separators in bracketed, narrative,
author-suppressed and mixed citations. Real bibliography keys take precedence
over markers of the same spelling. The short marker prefix defaults to `x`;
set `excerpt-prefix` to change it. A cited record can be removed with
`remove --detach`, which replaces markers in the Markdown, or `remove --force`,
which leaves them. Edit citations in external metadata before detaching.
`list --problems` shows records with warnings or errors. `export` groups records by source, with notes and citing places.
It deliberately contains passages: keep this local review sheet private.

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

**Vertical space** (v3.29, `markup: space`). A line of its own that is `\vspace{1cm}` (or `\vspace*`), `\smallskip`, `\medskip`,
`\bigskip` (3, 6 and 12 pt, as in LaTeX), one or more `<br>` (an em each) or a raw `#v(1cm)` becomes space in every format:
`\vspace{..}` in LaTeX, `#v(..)` in Typst, an empty `div` of that height in HTML, EPUB and the HTML engines' PDFs, and a few empty
paragraphs (about one per 12 pt) in Word and OpenDocument; the Markdown family keeps what was written. A `<br>` inside a line
of text is a line break as before.

**Showing the comments of the text** (v3.29, `show-comments`). `%% a private note %%` is hidden in every output,
also with the gfm reader; an unclosed `%%` is kept as text with a WARN in the pdfmd flavour (Obsidian’s default hides the rest).
An `<!-- HTML comment -->` is invisible on the page but reaches the HTML/EPUB source unless
`strip-comments: true` or `--strip-comments` is on. Stripping also applies to the build’s own text, before comments are drawn;
code examples and pdfmd’s marker comments survive. `--show-comments` turns `%%` into `<!-- -->`. With
`pdfmd-options: {show-comments: true}` (or `--show-comments` for one run, `--no-show-comments` to switch it off; also a row in
`pdfmd --setup`) each one is shown: a box labelled *Comment* in LaTeX, Typst, HTML, EPUB and the HTML engines' PDFs, a real Word
comment in a `.docx` (anchored on the paragraph after it, so Word's review pane lists them), `[comment: ...]` in italics for one
inside a paragraph. The Markdown family (`--to gfm`, `markdown`) keeps the comment as it is; OpenDocument and PowerPoint drop
it, with a note once. pdfmd's own markers stay invisible (`<!-- pdfmd: ... -->`, `<!-- pagebreak -->`, `<!-- toc -->`,
`<!-- appendix -->`), and so does an empty comment. It is off unless asked and is not one of the kinds `markup: true` turns on.

**PDF images in HTML.** A browser does not show a PDF in `<img>`, an SVG it does. For an HTML build (a web page, an
EPUB, a PDF through WeasyPrint) every image that is a PDF, `![fig](plot.pdf)` or `<img src="plot.pdf">`, is converted to
an SVG with poppler's `pdftocairo` (or `mutool`, `pdf2svg`, `inkscape`) and stays vector; the first page is used and the
SVG is kept by the PDF's content. It is on by default, since it only changes what would not have shown; `--no-auto
pdfimages` turns it off. LaTeX and Typst read PDFs themselves, and Word has its own route.

#### Markdown inside raw LaTeX: `\md{...}`

Raw LaTeX in a Markdown file is passed to LaTeX untouched, so `*emphasis*`, `$x^2$` and `[@smith2020]` inside a `\textbf{...}`,
a `\caption{...}` or a hand-written `tabular` stay as typed. Wrap them in `\md{...}` and pdfmd reads them as Markdown:

```latex
See \textbf{\md{**bold**, $x^2$ and a citation [@smith2020]}}.

\begin{tabular}{ll}
one & \md{*it*, 50\% and [@smith2020]} \\
\end{tabular}

\begin{md}
A block with a list, a table, a citation [@smith2020]:

- first *item*
- second item
\end{md}
```

What the argument holds is part of the one document: citations are resolved by `--citeproc` (and listed in the bibliography),
`@fig:x` by pandoc-crossref, math is typeset. `\md{...}` works in a paragraph, a heading, a list, a table cell and inside another
raw command (`\textbf{\md{x}}`), and in a raw block such as a `tabular` or a `figure` for LaTeX, Beamer and ConTeXt (the other
writers drop that raw block, as they always did). `\begin{md}...\end{md}` holds blocks (paragraphs, lists, tables) and works for
every writer. The braces of the argument must balance: write a literal one as `\{` or `\}` (a backslash escapes the next
character); `%` and `#` are Markdown there, not a TeX comment or parameter; a `|` inside a pipe-table cell is written `\|`; a
code span with a lone brace goes into `\begin{md}`, which counts no braces. Several paragraphs in `\md{...}` are joined with a line break. A command
that merely starts with the letters (`\mdseries`) is not touched. A document that defines `\md` itself (`\newcommand{\md}`,
`\def\md`, `\newenvironment{md}`) keeps its definition, and pdfmd says so once. An unbalanced `\md{` is left as it was, with a
WARN.

```yaml
pdfmd-options:
  md-macro: on                # on (default), off
```

Also a `--setup` row. Only Markdown sources read by Pandoc: the native (no-Pandoc) renderer and a `.tex` source compiled
directly do not read it. A file with no front matter that uses `\md{...}` is read with Pandoc's `markdown` reader instead of
`gfm` (which has no raw LaTeX), the same way `@citations` already switch it.

### Flavours: `flavour`

A flavour is a name for a set of reading choices: which Pandoc reader the file gets and which syntax of its own pdfmd reads. It is
one setting, `flavour` (spelt `flavor` or `reader` as well): `pdfmd-options: {flavour: obsidian}` in a document, a metadata file, a
folder's settings or the config file, `--flavour obsidian` (`--flavor`) for one run, or a row in `pdfmd --setup`.

| Flavour | Reads the file as | pdfmd's own syntax |
|---|---|---|
| `auto` (the default) | `obsidian` inside an Obsidian vault (a folder with `.obsidian/` in it, the document's own or any above it), `pdfmd` everywhere else | |
| `obsidian` | pdfmd's own pick of reader (see *What it does automatically*) | `%%comments%%` hidden, more of Obsidian's syntax in each release |
| `pdfmd` | pdfmd's own pick of reader | `%%comments%%` hidden |
| `pandoc` | Pandoc's own default reader for the file, as `pandoc` would | none: strict Pandoc |
| `gfm`, `commonmark` | that reader, as it stands | none |
| `mdzip` | Pandoc's Markdown with CommonMark's habits: a list, a heading or a quotation needs no empty line before it. What an `.mdz` by another program is read as | GitHub's and Obsidian's callouts |
| `mkdocs` | GFM with fenced divs | MkDocs `!!!`, `???` and `???+` admonitions |

A name in the user config's `flavour-presets` selects a preset built from one of the presets above.
Relative Lua reader paths in a user preset start at the folder containing that config file.
Any other value is a Pandoc reader, with `+`/`-` extensions (`markdown`, `gfm+smart`, `commonmark_x`): that reader is used for the
file (it is `--from` for one document) and the flavour stays `auto`. `--from` on the command line wins over the setting.

Use `flavour-overrides` beside `flavour` under `pdfmd-options`, or choose **Flavour preset overrides** in `--setup`.
For example, keep the `pdfmd` preset, leave percent comments visible as source text, and add only `smart` to the GFM reader:

```yaml
pdfmd-options:
  flavour: pdfmd
  flavour-overrides:
    comments: false
    gfm-extensions: [smart]
```

An explicit `numbered-references: on` in the document or config enables numbered sources in strict flavours too.
Use `--numbered-references on` or `off` to override the setting for one run.

See [Flavour preset overrides](#flavour-preset-overrides) for the fields and how they combine across settings.

For a document with front matter, `pdfmd-options: {dialect-detect: deep}` (also in `--setup`) reads GFM-style
blocks that follow prose without a blank line. It also reads a leading `+++` TOML block as metadata on Python 3.11
or later. On older Python it drops the block with a note. The default `basic` retains the usual reader and warns
if a leading TOML block will be printed as text.

Use `--rst-constructs` or `pdfmd-options: {rst-constructs: true}` for selected
reStructuredText directives and roles in Markdown, including `.. note::` callouts
and `:math:` roles. Every flavour defaults to off. The native tier leaves the
constructs literal. The image pre-check bounds its local reads of Pandoc defaults
to 64 files and 8 MiB per file by default. Set `rst-defaults-max-files` and
`rst-defaults-max-bytes` to adjust those limits. An absolute image target
can still use a verified resource folder if a defaults file was skipped.
The pre-check tests for an absolute image file only inside those folders. See the
[reference](#restructuredtext-constructs-in-markdown).

What the flavours read so far (the rest of Obsidian's syntax, and pdfmd's own, arrives piece by piece):

- **Note embeds** (Obsidian flavour). `![[Note]]` inserts another note without its
  front matter. `![[Note#Heading]]` selects a section and `![[Note#^block]]` selects one
  block. Notes must resolve inside the document folder or vault. An unresolved or
  refused marker stays visible and gives a warning.
- **`%%comments%%`** (v3.32.20, in `obsidian` and `pdfmd`). Obsidian hides them in its reading view, and so does pdfmd, in every
  output: `A %%a note%% b` prints `A  b`, and a `%%` on a line of its own opens a comment of many lines (paragraphs, headings and
  lists included) up to the next `%%`. Percent delimiters stay literal in fenced and indented code, inline code, math, front matter
  and HTML comments. A `%%` with no closing `%%` is a warning naming the line, since it is usually a
  forgotten closer. In an Obsidian vault it hides the rest of the note, as it does in Obsidian's reading view (checked there); in the
  `pdfmd` flavour, outside a vault, it stays text (a lone `%%` can be TeX or plain text). `pdfmd-options: {unclosed-comment: hide}`
  or `keep` (`--unclosed-comment`, also a row in `pdfmd --setup`) chooses either way. A later `%%` closes the earlier one, and an
  `<!-- HTML comment -->` hides the same way. With `show-comments` (`--show-comments`) they are drawn like HTML comments, as a box
  labelled *Comment*. What is in a comment decides nothing: a `\ref{x}` or an `@key` inside one does not switch the reader or turn
  on citations. The same rules apply in report and book chapters and in split-document parts. Section selection and heading
  listings ignore commented-out headings.

- **Typography, figures, bare links and emoji** (v3.32.23, in `obsidian` and `pdfmd`). The gfm that pdfmd picks for a file with no
  front matter also reads `+smart` (curly quotes, `--` and `---` as dashes, `...` as an ellipsis) and `+implicit_figures` (a picture
  alone in its paragraph is a figure, its alt text the caption). Pandoc's Markdown, which pdfmd picks for a file with front matter
  or a Pandoc-only syntax, also reads `+autolink_bare_uris` (`https://example.org` is a link) and `+emoji` (`:smile:`). Since 3.32.4
  a file without front matter had read as gfm with none of these; `flavour: gfm` or `pandoc` gives the strict readers back.

- **pdfmd's own syntax on** (v3.32.24, in `obsidian` and `pdfmd`, for a Markdown file). `markup` is on for callouts, `toc`, `centre`,
  `highlight`, `underline`, `spans`, `keep`, `landscape`, `appendix` and `fullcite` (`> [!note]`, `[TOC]`, `<center>`, `==text==`, `<u>text</u>`, `[text]{.wavy}`, `::: keep`, `::: landscape`,
  `\appendix`, `[@key]{.fullcite}`), and `pagebreak` for every family, with no setting. The `pagecite` kind is available too,
  but its shorthand stays off until `pagecite: auto` or another mode is set. `space` stays off (a lone `<br>` is often just a blank line), and
  so do `linebreak` and `raw`: name them (`markup: [space]`, `linebreak: true`, `raw: true`) to turn them on. A `markup:` or
  `pagebreak:` setting of any kind, `false` included, replaces the flavour's list; `--markup` and `--no-markup` decide for one run.

  Use `[text]{.caps}` for uppercase prose and `[text]{.wavy}` or `[text]{.dotted}` for styled underlines. See
  [Named spans](#named-spans) for writer support and fallbacks. The built-in renderer keeps the source spelling
  and reports the loss of styling.

- **A single newline: `single-newline`** (v3.32.27). Markdown's rule is that one newline inside a paragraph is a space; Obsidian shows it as
  a line break unless its "Strict line breaks" option is on. In the `obsidian` flavour inside a vault pdfmd does what that vault does: it
  reads `strictLineBreaks` from `.obsidian/app.json` (no key: Obsidian's default, a break). Every other flavour, `pdfmd` included, keeps
  the Markdown rule, so a source wrapped at 80 columns stays one paragraph. `pdfmd-options: {single-newline: hard}` (or `soft`;
  also a row in `pdfmd --setup`) decides for a document, a folder or every document, and beats the vault. A blank line is always a new
  paragraph, and two spaces or a backslash at the end of a line is a break whatever the setting. For one run
  `--flavour gfm+hard_line_breaks` does it.

- **Links between notes: `[[Note]]`** (v3.32.26, in `obsidian` and `pdfmd`). In `obsidian`, wikilinks target the heading or part in the current build, or the note’s built file beside its source
  in the same output format. A missing note or heading, or a name that several notes share, shows its text and produces one warning. `[[paper.pdf]]` links to the file. In `pdfmd`, the link is shown as text: `[[Note|an alias]]` is `an alias`, `[[Note]]` is `Note`, `[[Note#Heading]]` is `Note > Heading`
  and `[[#Heading]]`, a link inside the note, is `Heading`; `[[Note\|alias]]` works in a table. A name with `_` or `*` in it is kept as text.
  A target containing `:` (before any `|` alias or `#`/`^` anchor), such as `[[name:key]]`, is kept exactly as text in every
  flavour (`[[fullcite:key]]` is read by the built-in `fullcite`, below, in the flavours that have it); the same rule applies to `![[...]]` embeds. An alias may contain `:`, so `[[Note|Time: 10]]` still shows `Time: 10`.
  Note transclusions (`![[note]]`) use the Obsidian flavour. Use `--wikilink-embed-depth 1` to look in the linked note's
  direct embeds for a heading. By default the heading scan reads just the linked note. Set the ceiling for future builds
  in `--setup`, or see [Document limits](#document-limits) to authorise a project to raise it.
  The default-depth hint is a note and does not fail `--strict`.
  If the target's own embed-depth limit prevents the scan from finding the heading, the link opens
  the target note without a fragment and pdfmd explains the fallback once per target.
  Use the heading's visible title in a section embed or link, even when the source title contains comments.
  Repeated note embeds share `embed-max-total-bytes` (64 MiB by default). Further embeds become links
  when the cap is reached. `note-embed-selector-unverified` names any heading or block that
  could not be checked before the fallback. Adjust the cap in `--setup` or with
  `--read-cap embed-max-total-bytes=COUNT`.
  `[[_TOC_]]` is a contents marker and `[[1]](url)` is an ordinary link whose text is `[1]`.
- **Block links and tags** (Obsidian). Finish a paragraph with `^block-id`, then use `[[#^block-id]]` or
  `[[Note#^block-id]]` to link to it. Inline `#tag` stays visible and carries a `tag` span in supporting writers.
  A reader without bracketed spans leaves the block ID as written and displays the link text.
  YAML `tags`, `aliases` and `cssclasses` are document properties and coexist with pdfmd settings.
- **Foldable callouts and task statuses** (Obsidian). `> [!note]-` and `> [!note]+` start closed and open in HTML.
  Both print open. A custom callout gets the note style with its own title. Extra task statuses such as `[/]`
  and `[?]` keep their character in a box or beside a plain checkbox, depending on the writer.
- **Pictures by name: `![[picture.png|300]]`** (v3.32.25, in `obsidian` and `pdfmd`). Obsidian's wikilink names a file, not a path: the
  vault finds it wherever it lies, so a picture can move without breaking the note, and every pasted picture is `![[Pasted image
  2026....png]]`. pdfmd reads the same spelling outside a vault as its own image embed. `|300` is the width in pixels, `|300x200` a
  width and a height, and any other text after the bar is the alt text (the caption of a picture alone in its paragraph:
  `![[chart.png|Yields by solvent|400]]`). A pixel is `0.75` pt (`embed-px-to-pt`: one CSS pixel), and a sized picture stays within the
  text width in a LaTeX or HTML build (`embed-fit: text-width`, the default; `none` keeps the size given; a picture with no size is
  fitted by Pandoc anyway; Word scales to the page). The name is looked for as written (beside the document, or from the vault's top),
  in the vault's attachment folder (`attachmentFolderPath` of `.obsidian/app.json`), then by name anywhere below the vault, or outside
  a vault anywhere below the document's folder; the nearest wins when several share a name, with a note (`embed-search: vault|folder|none`
  narrows it). A name that is not found is a warning and a visible `[missing image: name]` in the output. PDFs and other files
  (`![[doc.pdf]]`) and anything in code, math, the front matter or an HTML comment are left as they are for now; notes
  (`![[note]]`) are read in the Obsidian flavour, as described above. All three settings are rows of `pdfmd --setup`.

`flavour: pandoc` (or `gfm`, `commonmark`) turns all of this off. Pandoc reads the markup and page-break spellings, and `%%`
stays literal.

### Not just Markdown

```sh
pdfmd paper.tex          # compiled directly with a LaTeX engine: reruns until
                         # references settle, runs bibtex/biber, and leaves
                         # no .aux/.log clutter (--keep-aux keeps them)
pdfmd minutes.docx       # Word/PowerPoint/Excel/ODF: converted by LibreOffice
pdfmd analysis.qmd       # handed to Quarto, so code chunks actually run
pdfmd page.html          # built by WeasyPrint, or a browser if the page runs scripts or has MathML: no Pandoc
pdfmd note.typ           # compiled by Typst itself: the page setup in the file is kept
pdfmd notes.rst          # anything else Pandoc can read (give the extension)
```

A finished `.typ` or `.html` file goes straight to its own engine, because Pandoc would read it into its own model
and write it out again, and the page size, the styles and the scripts would not survive the trip. For a page that is
WeasyPrint first (it is quiet and needs no browser); a page with `<script>` or MathML (`<math>`, which WeasyPrint prints
as flat text) goes to Chrome, Chromium, Edge or Brave (headless, printing the page), as does one WeasyPrint cannot draw,
and wkhtmltopdf, Prince, pagedjs-cli and LibreOffice come after. `-e edge` (or `weasyprint`, `chromium`...) picks one. As with an Office file, such a document gets none of
pdfmd's defaults, since it is finished; `--apply-defaults` (also in `pdfmd --setup`) gives it the title, author, date,
language, font, font size, paper and margin of its `metadata.yaml`, ahead of its own settings so those win. A `.tex`
file that no LaTeX engine can compile is tried through Pandoc, with a warning.
A .tex fragment can use a discovered project preamble or `--include-in-header FILE`.
pdfmd compiles both together in a temporary article.

The reader comes from the file's extension, as in Pandoc, and a bare name is looked up as `<name>.md`, so give the
extension for anything else. The automatic decisions about Markdown (`READER`, `TITLE`, `citeproc`, `crossref` below)
apply to Markdown files only.
Use `--from md` to read Markdown from a file with any extension.

**A plain-text file as Markdown (opt-in).** `pdfmd notes.txt --text-to-markdown` reads a `.txt` file the way a person typed it
and guesses its structure: headings (capitals, `1.2 Title`, `====` underlines), bullet and numbered lists, tables from
columns separated by runs of spaces, indented blocks as code, hard-wrapped lines joined into paragraphs. The words never
change (the letters and digits of the result are the input's), and a text that measures as garbled (symbol soup, OCR
noise, replacement characters) gets paragraphs only, with the rule that fired printed. `MODE` is `auto` (default),
`force` (guess even in a garbled text) or `paragraphs`. It needs batchocr 1.2.5 (`pdfmd --install batchocr`), writes `notes.md`
beside the text (never over a file that is there) and builds from it; with `-o x.md` the conversion is all it does.
Off unless asked: `--text-to-markdown`, or `options: {text-to-markdown: auto}` in the config file (or `pdfmd --setup`).

## What it does automatically

Most of these print an `AUTO` line, and each can be switched off individually.

| `AUTO` kind | When | What happens |
|---|---|---|
| `READER` | a Markdown file with no YAML front matter (and no `metadata.yaml` beside it; the global metadata of `--setup` does not count) | reads the file as GitHub-flavoured Markdown (content-sized table columns, relaxed blank-line rules). What gfm can take as an extension is added to it when the file uses it (`+subscript` for `H~2~O`, `+superscript`, `+attributes` and `+bracketed_spans` for `{#id .class}`, `+fenced_divs`, `+definition_lists`, `+fancy_lists` for `a.` `b.` lists, `+raw_attribute` for `` `x`{=html} `` and a fenced `{=latex}` block). What gfm cannot read at all (`^[inline footnotes]`, raw LaTeX such as `\textbf{..}` or `\begin{..}`, grid and simple tables, `(@)` example lists, line blocks (`| line`, two lines or more), `@citations`) switches the file to Pandoc's Markdown. Code blocks (fenced or indented), inline code, math and HTML comments are not looked at, so an example of the syntax in one changes nothing. `--verbose` says which syntax decided; `--from markdown`, a front-matter block, or `flavour:` (alias `reader:`) below changes it |
| `TITLE` | a Markdown file with no front matter, first line is `# Title` | that heading becomes the document title, and the remaining headings move up one level |
| `MARGIN` | no margin or geometry set anywhere | 1-inch margins instead of LaTeX's wide defaults |
| `MAINFONT` | no `mainfont:` and no `-f` | STIX Two Text (Typst uses its bundled Libertinus Serif if it cannot find STIX, other engines try Times New Roman), or a serif that has the letters when the document is mostly in a script STIX Two Text lacks (Kazakh Cyrillic, say). If the main font lacks a character, `fallback: word` sets the affected word in a font that can draw it. `fallback: document` can replace the main font for the whole document, including a font you named |
| `MATHFONT` | pdfmd chose the main font itself (no `-f`, no `mainfont:`/`mathfont:` in the document or its metadata), the engine is LuaLaTeX, XeLaTeX, Tectonic or Typst (Pandoc 3.12+), and the companion is installed | the math font that goes with the text font: STIX Two Math for STIX Two Text, DejaVu Math TeX Gyre for DejaVu Serif, Libertinus Math, New Computer Modern Math, TeX Gyre Termes/Pagella Math; without it formulas are set in Latin Modern Math (Typst: New Computer Modern Math). `--no-auto mathfont` (or `font`) stops it |
| `UNICODE` | text the main font cannot draw (Arabic, Han, Greek with accents, rare symbols...) | sets each run in an installed font for its script (see *Other scripts*), instead of printing boxes |
| `MONOFONT` | the document contains code | Monaspace Neon for code (on LaTeX with `Scale=0.87` and `StylisticSet={1,2,3,6,9}` when no `monofontoptions` is set; on Typst passed as `codefont` with `#show raw: set text(stylistic-set: (1, 2, 3, 6, 9))` where supported, though an old Pandoc 3.1.3 ignores `codefont`). Falls back to JetBrains Mono with a `mono-font-fallback` note, or Menlo / another installed monospace font with a warning |
| `tablewidth` | a pipe table with plain `---` separators and long lines | picks the column widths that give the fewest lines within the text width (a column never narrower than its longest word), and gives a table that fits its natural width back; unequal dashes (`--|-----`) are kept, but only where Pandoc's own Markdown reader runs (a document with front matter or a linked metadata file, the global one of `pdfmd --setup` included); the `gfm` reader of a plain file gives the dashes no width. By default pdfmd compares dash counts alone, preserving alignment. `table-colons: count` includes alignment colons. A chosen column too narrow for its longest word is widened to it and the others give up the room (`column-word-floor: off` stops that where breaking a word is meant, chemical names say; `column-word-floor-limit`, 16, is the longest word protected). `column-widths: keep` in `pdfmd-options` leaves every table as written, `column-widths: force` ignores the dashes and balances every table (`table-widths` and `table-word-floor` are the older names, still read). A cell more than `column-outlier` (2) times longer than the next one in its column, in a column of `column-outlier-rows` (4) rows or more and at least `column-outlier-length` (30) characters, does not size the column but wraps (`column-outlier: 0` switches that off). Raw TeX in a cell (`\SI`, `\SIrange`, `\num`, `\ce`) used to count as nothing; it now counts as about what it prints, a stopgap until a real width estimator exists (`column-count-raw-tex: off` for the old behaviour). In count mode the LaTeX line budget comes from paper, margins and font size (`table-chars` sets the fallback, 95). Every number is a setting in the config and `--setup`; one table says so after its caption, `{widths=force word-floor=off column-outlier=3 column-outlier-rows=6 column-outlier-length=40 column-word-floor-limit=24 count-raw-tex=off}` (Pandoc 3.8.2 or newer). LaTeX balances widths in count mode. Typst, WeasyPrint, HTML, EPUB, Word and OpenDocument use default sizing for equal separator widths from the Markdown reader. `column-widths: keep` preserves Pandoc's widths |
| `svg`, `remoteimages` | an SVG, or an image from the web, in a LaTeX/Word build | the SVG is converted to a PDF (PNG for Word or with resvg), the remote image is fetched and kept (`--no-auto svg`, `--no-auto remoteimages`) |
| `typstdirect`, `htmldirect` | a `.typ` or `.html` file | built by Typst / WeasyPrint or a browser, not through Pandoc (`--no-auto typstdirect` for the old route) |
| `codewrap` | code blocks or inline code in a LaTeX build | blocks wrap at the margin when `fvextra` is installed. Inline code can break at punctuation to avoid overflow (`--no-code-wrap` or `--no-auto codewrap` turns both off) |
| `YAML` / `TEX` / `LUA` | project files found | attaches `metadata.yaml`, `preamble.tex`, `<name>.lua` (see below) |
| `citeproc` | `@key` / `[@key, p. 90]` citations (as Pandoc reads them: `@key` in a code span or an e-mail address is none) | adds `--citeproc`, so citations and the reference list render from your `bibliography:` without any flag (`--no-citeproc` turns it off) |
| `remotecsl` | `csl: https://.../ieee.csl` in the front matter or a metadata file | fetches the style once and keeps it (again after 30 days), so a Pandoc built without HTTP support and a build with no network still work: offline it takes that copy, else a style of the same name in Pandoc's own `csl/` folder, with a WARN, else Pandoc's default style with a WARN (`pdfmd-options: {csl-fallback: error}` stops instead) |
| `crossref` | `@fig:`/`@tbl:` references or `{#fig:...}` labels | adds the `pandoc-crossref` filter, ahead of citeproc |
| `papersize` | `pagesize: a4` (a common typo) | converts it to Pandoc's real `papersize:` |
| `texpackages` | `\ce{H2O}` (mhchem) or `\SI{25}{\celsius}`, `\num`, `\qty` (siunitx) in a LaTeX build whose preamble does not load the package | loads it, last in the preamble, unless it is loaded already (your options win), the command is defined some other way, or the package is not installed |
| `draftpictures` | a part (or section) built alone with `seed-labels: draft` | the draft pass over the whole document does not draw TikZ pictures (pgfplots too), `\chemfig`, chemfig schemes or images: they step no counter. A page reference into what was left out prints `??`; a picture that ends inside a macro makes pdfmd run the pass again with the pictures |
| `priority` | bare `pdfmd` in a folder with several Markdown files | picks one (see *Several documents in a folder*) instead of stopping with the list; `--no-auto priority` brings the list back |
| `kit`, `kpsewhich` | a package's `.sty` beside the document (or in a kit) with no `<package>-pdfmd.yaml` next to it | the helper file is read from the next place that has it: a selected kit that ships the package, then the installed copy TeX finds; `--no-auto kit` / `--no-auto kpsewhich` take one place off, a bare `--no-auto` both (a lone copy of the `.sty` then loses the package's front-matter keys, such as the experiment number) |

`-v` explains each decision and prints the exact command it runs:

```console
$ pdfmd lecture -v
CMD  pandoc lecture.md -o lecture.pdf --pdf-engine=lualatex -f gfm -V 'mainfont=STIX Two Text' -V geometry:margin=1in -V 'monofont=Monaspace Neon' -V monofontoptions=Scale=0.87 -V 'monofontoptions=StylisticSet={1,2,3,6,9}' --shift-heading-level-by=-1 --lua-filter .../pdfmd-tablewidth.lua
CMD  pandoc lecture.md -o lecture.pdf --pdf-engine=lualatex -f gfm -V 'mainfont=DejaVu Serif' ...
AUTO READER  lecture.md: no YAML front matter; reading as gfm
AUTO TITLE  lecture.md: promoted leading '# ' heading to Pandoc title metadata
AUTO MARGIN  lecture.md: no geometry/margin set; using geometry:margin=1in on LaTeX-family engines
AUTO MONOFONT  lecture.md: has code but no monofont set; using Monaspace Neon on LaTeX-family engines
OK    lecture.md > lecture.pdf  (lualatex)
```

The second `CMD` line is the font fallback at work: STIX Two Text was
missing a glyph, so the document was rebuilt with DejaVu Serif; a `WARN` line before it names the
glyphs (`lecture.md: STIX Two Text lacks U+2265; rebuilt in DejaVu Serif (set mainfont: to keep your own)`).
(Temporary file paths are shortened here.)

With `.hst` history on (`--stamp --stamp-store file` or `both`), a successful full build records its effective
Pandoc reader as `reader=...`. When the next build chooses a different reader, one WARN names the old and new
readers and the reason when known, such as YAML front matter selecting Pandoc's Markdown. The output is unchanged.
First builds and old history entries without a reader are silent. Failed and partial builds leave the reader baseline alone.
With history off, or an explicit `--from`, `reader:`/fixed `flavour:` setting or `--no-auto reader`, there is no warning.

**When a PDF doesn't look the way the Markdown suggests, run `-v` first.**
The cause is usually one of these automatic decisions, and `-v` names it.

The closing line also names the engine that made the PDF. If an earlier one failed, the line says so, so a
build that quietly fell back to Typst does not look like one that did not:

```console
$ pdfmd paper
WARN  paper.md: lualatex failed (! Undefined control sequence.); trying xelatex...
WARN  paper.md: xelatex failed (! Undefined control sequence.); trying typst...
OK    paper.md > paper.pdf  in 41.3 s  (typst; lualatex, xelatex failed)
```

**How long it took.** The closing line says how long the build ran (`in 41.3 s`), also for a build that failed. `-v` adds a `TIME`
line for every step (the engine, the history, the backup, ...) and what no step covers. The time is `auto`: `0.42 s` under a
second, `12.4 s` under a minute, `3:07`, `1:02:03` and from a day `1 d 02:03:04`. `time-format` changes it: `clock`
(`03:07`, hours never wrap into days: `30:00:00`), `seconds` (`187.0 s`), `words` (`3 min 7 s`), or a template with `{d}` days,
`{h}`/`{hh}` hours, `{m}`/`{mm}` minutes, `{s}`/`{ss}` seconds, `{s1}`/`{s2}` seconds with one or two decimals and `{ms}`:
`{h}:{mm}:{ss}`, `{s} s`. A unit with a larger one in the template wraps (minutes at 60 beside `{h}`); the largest counts everything
(`{s} s` is `187 s` for 3 min 7 s). `build-time: off` (or `--no-build-time`) leaves the time off the line. Both settings are
`pdfmd-options` keys, `--setup` rows and flags (`--build-time` / `--no-build-time`, `--time-format STYLE`); the history file
(`NAME.hst`) records each build's seconds as `took=`.

**The record of a build.** By default, pdfmd writes what happened to a plain-text file.
An agent-profile build saves a record only with `--build-log on|failed --cache-location global|document`.
The record holds the command line, the versions of pdfmd, Pandoc and the engines, every command
that ran, everything pdfmd printed (also the lines only `-v` shows on the console), what each engine answered, the steps
and their times. A build that failed ends with `full record: ~/.cache/pdfmd/builds/paper-1a2b3c4d/20261029-140533-failed.log`;
`pdfmd --last-build paper.md` prints the newest record of a document and `--last-build --failed paper.md` the newest failed one
(a good build after a bad one does not erase it). The records sit in the cache, where `cache: location` says (`global`: `~/.cache/pdfmd/builds`;
`document`: `.cache/pdfmd/builds` beside the file, which then travels with the folder). `build-log: on|failed|off`
(`--build-log MODE`), `build-log-keep` (the newest N stay, 5, and the newest failed one) and `build-log-max-size` (KB; a longer record keeps its start
and its end; 512) are `pdfmd-options` keys and `--setup` rows. The home folder is written as `~` in the file, so a record can be pasted into a bug report.
`pdfmd --clear-cache` removes them with the rest of the cache. A record that cannot be written never fails a build.
Quarto, direct Typst and HTML builds, and reports and books also leave records. When the TeX engine supplies the
information, the record lists the TeX Live year and loaded LaTeX packages with their dates and versions.

When LaTeX itself stops, the warning also says where: Pandoc reports a line of the LaTeX it wrote, so pdfmd finds those
words in your Markdown and prints `near line 9 of paper.md: ...has \badmacro`.

WeasyPrint does not typeset math itself. With MathJax in place, `pdfmd --install math:mathjax` (MathJax 4.1's TeX input
and HTML output and the STIX Two math font, which goes with pdfmd's default body font: about 12 MB to download, about 2 MB
on disk in `~/.local/share/pdfmd/mathjax`, each package pinned and checked against its SHA-256; and node, when there is
none on your PATH: node's own release from nodejs.org, about 30 MB, checked the same way, into pdfmd's tools folder), a
Markdown document built with `-e weasyprint` (or one that falls back to it) has its math typeset by MathJax before
WeasyPrint prints it: fractions, roots, matrices, accents, limits, stretchy arrows and braces, `\ce` reactions, in the
STIX Two Math, sized to the body font's x-height when the body is not STIX Two Text. (MathJax's other math fonts, New
Computer Modern, TeX Gyre Termes and Pagella and DejaVu, are not offered yet: their tall delimiters built from pieces came
out broken in WeasyPrint.) WeasyPrint draws some of MathJax's output a little off (an accent three points over its letter, a
fraction's denominator too low, a bar that ran past its letter); pdfmd's own style rules put that right. A formula MathJax cannot read goes to KaTeX when `pdfmd --install math:katex` has put it in place (a `NOTE` says
how many), and a formula neither reads (a macro from your LaTeX preamble, say) stays text, with one `WARN` for all of
them. KaTeX alone, without MathJax, does what it did: `--no-auto mathjax` asks for that. Without either, the math is
Pandoc's plain math, simple formulas in Unicode (`αᵢ ≤ β`) and the others as their TeX, with one `WARN`; Typst or a
LaTeX engine typesets them. A math option of your own (`--mathml`, `--math-method=...`) is kept, and `--doctor` says
which of them you get.

A link to an anchor the document does not have (`[see 13.5](#135-your-own-defaults)` quoted from another document) is
only a warning for LaTeX and HTML, but Typst stops on it. For Typst, PDF or `.typ`, such a link becomes its text, and
one `WARN` names the anchors.

`--strict` (or `pdfmd-options: {strict: true}` in the document; `--no-strict` overrides it) makes that, and every other
warning, an error for scripts and CI: a file whose build printed a `WARN` line, or about which Pandoc warned (an image
or citation it could not find, a LaTeX reference left undefined), is reported `FAIL` with the first warnings listed and
the exit code is 1. The output file is kept. In a batch only that file fails.

Use `--profile agent` for an isolated build of one Markdown file by path. Give one `-e ENGINE`
for PDF and add `--rewrite` to replace an existing explicit destination or its numbered picture pages. See `pdfmd --doc agents`
for the selection layers and diagnostics. Independently, `--exit-degraded` or
`pdfmd-options: {exit-degraded: true}` makes an otherwise successful build exit 3 if it used a
fallback engine or substituted a font.

### Other scripts

<p align="center">
  <img src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/scripts.png" width="560" alt="examples/scripts.md: Kazakh, Greek, Arabic, Hebrew, Chinese, Japanese, Korean, Hindi and Bangla text, and emoji, in one PDF">
</p>

(That is [`examples/scripts.md`](https://github.com/aliperdehan/pdfmd/blob/main/examples/scripts.md), built with no configuration.)

A document that mixes scripts needs more than one font. With lualatex or
xelatex, `pdfmd` reads the character tables of your installed fonts, finds
the characters the main font cannot draw and sets each run of them in a font
that can: Arabic and Hebrew right to left, Chinese/Japanese/Korean in the
flavour the text (kana, hangul) or `lang:` points to, punctuation and marks in
the font of the text beside them. Characters that no installed font has are
named in a warning, never dropped or swapped for something else. `-v` shows
which font each script got.

In Bangla, Hindi and the other scripts of India, in Sinhala, Khmer, Myanmar, Lao, Thai, Tibetan and Mongolian, letters join,
stack or change places: `ক্ষ` is three characters and one shape. xelatex does that by itself. lualatex needs HarfBuzz for it,
and pdfmd asks for it (`Renderer=HarfBuzz`, v3.36.163) in the fallback fonts and in a `mainfont`, `sansfont` or `monofont`
that draws such text, with the `Script` it is in. An option of your own stays: name a `Renderer` or a `Script` in
`mainfontoptions` and pdfmd leaves it as it is. A `mainfontfallback` you write yourself needs it in each entry
(`"Noto Serif Bengali:mode=harf;script=bng2"`).

**How much changes is up to you** (`pdfmd-options: {fallback: MODE}`, `--fallback MODE`,
or the config file's `options:`):

| `fallback:` | What happens to a character the main font lacks |
|---|---|
| `word` (default) | the whole word goes in one fallback font that draws all of it, so no word mixes two fonts; your main font stays for every other word, even if the document names `DejaVu Serif` |
| `char` | just that character is set in another installed font |
| `document` | the installed font that draws most of the document replaces the main font (the old retry-with-DejaVu idea, chosen by coverage) |
| `off` (or `false`) | nothing: what Pandoc and TeX do without pdfmd (a missing glyph vanishes or prints a box, and they warn) |
| `box` | no fallback; each missing character is drawn as a black box, so it cannot be overlooked |
| `error` | no fallback; the build stops, naming the missing characters |

`pdfmd --check-fonts doc.md` shows what would happen without building: the main font (and
why it was changed, if it was), which scripts get which fallback font, the characters no
installed font draws and the `--install fonts:...` that would fix it; it exits 1 when
something can't be drawn.

Code is held to the same standard: a character the monofont lacks (an arrow, a CJK
comment) in inline code or a code block is set in a fallback font under LaTeX (a code
block that needs one is typeset as plain verbatim, without syntax highlighting), and
through Typst's `codefont` list or a CSS font stack on Typst and WeasyPrint. Math is
left to its own font.

`missing: warn | box | error` (`--missing`) says what happens to a character that *no* installed
font draws, after the fallback (`box` and `error` as a fallback mode imply it). `char`,
`word` and `document` also turn emoji into pictures under LaTeX; `off`, `box` and
`error` leave them alone.

Emoji are set as pictures with lualatex and xelatex (which cannot draw colour
fonts): each emoji, flag, skin tone, family or keycap is looked up in the colour
emoji font (`pdfmd --install emoji`, a system Noto Color Emoji, or else Apple Color Emoji on
a Mac), its picture taken out of the font file and included at the height of the text, in
inline code and code blocks too. Apple's font is read through its glyph names (the same
way for single emoji, skin tones, flags, keycaps and the joined emoji it has a glyph for,
such as a woman scientist); the few it composes in tables pdfmd does not read (a family of
four, say) are reported as undrawable (install Noto for those). The pictures
are kept in pdfmd's cache folder; a `.tex` written with `--to latex` points
there.

The same fallback works with Typst (`-e typst`: `#text(font: ...)` runs, and
the fonts folder handed to Typst) and WeasyPrint (styled spans). WeasyPrint draws
Noto Color Emoji's bitmaps badly, so emoji are left to the system's own emoji font
there; Typst draws them well.

**Getting fonts.** Anything installed on the machine is used. For the rest,
`pdfmd --install fonts` lists what pdfmd can fetch and
`pdfmd --install fonts:arabic,cjk-sc` (or `fonts:core`, `fonts:scripts`,
`fonts:all`; also `fonts:ja`, `fonts:kazakh`...) fetches it into pdfmd's own
folder (`~/.local/share/pdfmd/fonts`, `%LOCALAPPDATA%\pdfmd\fonts`; no admin
rights, nothing system-wide). Every file is checked against a checksum pinned in
pdfmd before it is kept, and each package keeps its licence beside it (all SIL OFL,
except DejaVu's own free licence). The list: STIX Two (pdfmd's default main font),
Monaspace Neon (its default code font), JetBrains Mono, Noto Serif, Amiri and Noto Naskh Arabic,
Hebrew, Armenian, Georgian, the Indic and Southeast Asian scripts, Syriac,
Thaana, Cherokee, Oriya, Mongolian, Coptic, Gothic, Runic, Tifinagh, N'Ko,
Canadian syllabics, Urdu Nastaliq (used for `lang: ur`), sans-serif Indic faces,
symbols, Noto Serif for Chinese (simplified/traditional), Japanese and Korean (one
weight each, bold is synthesised) and the Noto Sans CJK ones (`cjk-sans`), DejaVu,
and colour emoji. When a document needs a script no installed font has, the warning names
the package to install. `pdfmd --uninstall fonts:NAME` removes some.

It stays out of the way of a document that has set up its own fonts per
script (`ucharclasses`, `\newfontfamily`, `xeCJK`, `\babelfont`,
`CJKmainfont`, `mainfontfallback`): `pdfmd-options: {unicode: true}` adds
pdfmd's anyway, and `--no-auto unicode` turns it off.

### Switching defaults off

```sh
pdfmd lecture --no-auto                  # everything off: close to plain pandoc
pdfmd lecture --no-auto margin mainfont  # only these (kinds: reader title margin mainfont monofont tablewidth
                                           #  unicode lookup yaml tex lua ...; `pdfmd --help` lists them)
```

**Three states, not two** (v3.29). Each kind is `on`, `off` or, for the kinds that have a file to name, `explicit-only`: pdfmd looks
for no `lua` filter, `preamble` or `metadata` file beside the document, but uses the ones the document names (`pdfmd-options:
{lua-filter: x.lua}`, `preamble:`, `yaml:`, `-y`). `off` is what `--no-auto` always was: it also ignores a file the document names.
A setting says it with `no-auto: [lua]` (off; `true`: everything off) or `auto: {lua: explicit-only, margin: on}` (an `auto` entry wins
over `no-auto` in the same layer), in the document's `pdfmd-options:`, in a folder's `.pdfmd/config.yaml`, or in the config. The layers,
strongest first: the command line (`--no-auto`, which only switches off), the document, the folders (the nearest first), the config;
**the first layer that names a kind decides it** (until 3.29.30 the layers were added up, so a kind switched off anywhere stayed off:
a folder can now switch back on what the config switched off, `auto: {margin: on}`). **What finds code is the exception:** for `lua` and
`preamble` (and `files` and `tex`, which cover them) a folder only ever tightens. Its `on` is ignored with a `WARN`, and the strictest
state of the config's and of every folder's stands; only the document's own `pdfmd-options` (or the command line) can loosen what your
config switched off. So `auto: {lua: explicit-only}` in the config keeps a folder you did not write from running its own filter while
you can still name one. `explicit-only` for `metadata` looks for no metadata file beside the document or in visible parent
`metadata/` folders; the folders' `.pdfmd/metadata.yaml`
and your global `metadata.yaml` still apply (`off` drops them all, as it always did). A metadata file's own `no-auto`
is not read (it would have to be read to know whether metadata files are read). `pdfmd --setup` has the rows *Automatic behaviour to switch
off* and *Look for nothing, use only what the document names*, and in a folder's setup *Switch back on*.

### Passing options to Pandoc

Any option `pdfmd` doesn't recognise is passed straight to Pandoc:

```sh
pdfmd lecture --toc --number-sections
pdfmd lecture -V fontsize=12pt
```

Relative paths passed to Pandoc on the command line, such as `--lua-filter doc/f.lua`, are based on the folder where pdfmd
was started when the file is there, even when a discovered metadata file changes the build's working folder. This also
applies to resource paths, local CSL/bibliography files, includes, templates and defaults files. A path that is not found
from the start folder keeps its older meaning: relative to the build's working folder (the metadata folder, else the
document's own folder), so `pdfmd notes/a.md notes2/b.md --lua-filter f.lua` uses each document's own `f.lua`.
The start-folder check looks for the literal name, including brackets. It also looks for pattern matches for
`--epub-embed-font`. If a home directory such as `~someone` cannot be resolved, Pandoc receives the original path.
Output paths (`--extract-media`, `--log`) count from the start folder, like `-o`. An unresolved home directory for
`--log` is a pdfmd log error. Bare data-file and built-in style names keep
Pandoc's lookup; paths written inside front matter, metadata or defaults files keep their existing rules.

Set `options.project-template-symlink: refuse` in the user config to refuse
template links leaving the project. The default is `allow`. The same setting
applies to every writer, template partials and Office reference documents. An automatically
selected `ms` template reached through an outside link reports `ms-template-link-outside`.
Use `pdfmd --doc templates` for sharing or installing a template.

### Settings inside the document

Put settings in the document itself, so nobody has to remember the flag. The recommended form is an explicit
`pdfmd-options:` block:

```yaml
---
title: Lab report
pdfmd-options:
  no-auto: [margin, monofont]
  pdf-engine: tex        # only TeX engines; never fall back to HTML ones
---
```

A known pdfmd option may also sit at the top level (`engine: typst`, `flavour: pandoc`) when its name does not clash with
a Pandoc template variable, documented metadata key or citeproc key. The same file's explicit `pdfmd-options:` wins for
each key, even across British and American spellings or with a false or null value. Document, metadata, kit and folder
layers keep their normal precedence.
Top-level keys stay in the metadata for custom templates. `--verbose` prints an `OPTIONS` line naming each key read this
way and its source. For `.qmd` and R Markdown front matter, Quarto's schema keys are reserved too (`engine: jupyter`,
`editor: visual`, `format`, `execute`, `output`, and others); if no reliable Quarto schema was available when the key data
was generated, top-level reading is disabled for those inputs. Explicit blocks continue to work.
The shipped clash lists are generated locally by `python3 scripts/pandoc_keys.py`; `--check` reports drift against the
installed Pandoc templates/manual and, when available, Quarto schema. This adds no setting or flag to pdfmd.

`flavour:` (also spelt `flavor:` or `reader:`: one setting) fixes the reader of a Markdown file: a flavour word (`pandoc`, `gfm`,
`commonmark`; see *Flavours*) or a Pandoc reader (`markdown`, `gfm+smart`, `commonmark_x`, ...); `auto` is the default choice
described under *What it does automatically*. It is `--from` for one document, or for a whole folder or all your documents when it
sits in `metadata.yaml` or the config file's `options:`.

`pdf-engine:` takes an engine name (`lualatex`, `typst`, ...) or a family:
`tex`, `typst`, `html` or `office`. A family limits the fallback chain to
that kind of engine. For example, a document full of chemical structures
can require TeX, and a plain memo can skip the slow LaTeX run. `-e` on the
command line always wins, and a bare `-e` means "try every engine".
When no engine is named on the command line, the document's front matter
and linked metadata take priority, followed by folder configuration,
per-install configuration, global metadata and user configuration.

Document-level `indent:` in front matter, or `pdfmd-options: {indent: 0.5in}`, accepts a length
(`0.5in`, `3em`, `1cm`) in LaTeX, Typst, Word and HTML, using the indent div's length syntax.
LaTeX and Beamer reject percentage indents, including `0%`. HTML accepts them.
`true` keeps each writer's standard indent, as before lengths existed (LaTeX the class's own `\parindent`, Typst
1.5em, Word 0.25in, HTML none); false/unset keeps the writer's default. Invalid lengths stop the build.
A div can still override the document's indent for its stretch; Word keeps its first paragraph after a heading unindented.

`paragraph-spacing:` is the space between paragraphs, added to the line spacing: a length (`6pt`, `1em`, `2mm`; pt, mm, cm,
in, em), `0` for none, or `auto`, the default, each engine's own (LaTeX's half line, Typst's 0.55em more than a line; none
with `indent: true`, in Typst too since 3.33.58). It is for LaTeX and Typst, the same gap in both; `--paragraph-spacing 6pt`
sets it for one run. The HTML engines (WeasyPrint, Calibre, a browser) and `--to html` take it from a style sheet (`p { margin:
... }`).

`bibliography-indent:` is how far the lines of a reference after its first are set in, in the combined reference list and in the
entries that `fullcite` places in the text, so the two match: a length (`0.5in`, `1.5em`, `2cm`; pt, mm, cm, in, em), `0` for none, or
`auto`, the default. Only a style that asks for a hanging indent (citeproc's `hanging-indent`; APA and Chicago do, a numbered style does
not) has one. Unset, each writer keeps the list it had (LaTeX 1.5em, HTML's style sheet, Word 0.5 in) and Typst, whose writer
ignores the style's hanging indent, now gets Pandoc's 1.5em; set, the value is the same in every writer (`\cslhangindent` in LaTeX,
`#set par(hanging-indent:)` in Typst, a style on each entry in HTML, a paragraph style per length in Word and OpenDocument).
`bibliography-indent: 0` turns it off, in Typst too. `--bibliography-indent 0.5in` sets it for one run; it is also a row in `pdfmd --setup`
and a kit's metadata file may carry it (APA wants `0.5in`). Pandoc's own `--bibliography FILE` (or `--bibliography=FILE`) still goes to
Pandoc as written: pdfmd names it as an option of its own, so it is never read as a shortened `--bibliography-indent`; `--bib`
alone is now ambiguous and stops the run.

`linestretch:` and `fontsize:` give Typst the line spacing LaTeX has (since 3.33.73): lines `linestretch` x the LaTeX class's
line distance apart (12, 13.6 and 14.5 pt at 10, 11 and 12 pt; 1.2 x any other size), in any font, so a page holds as many
lines in both. Pandoc's own Typst template puts them closer (23.5 pt at `linestretch: 2`, 12 pt, where LaTeX has 28.9).
`pdfmd-options: {typst-line-spacing: latex}` is the default and keeps this output unchanged. Set it to `pandoc` to keep
Pandoc's own Typst text edges, leading and paragraph spacing, without pdfmd's line rules (including `paragraph-spacing`).
The same key works in metadata files, folder settings, the config and `--setup`.
A CSL bibliography's `entry-spacing` adds that many line pitches between entries, including 2.5 and 0.5; zero adds no
extra line. Without the attribute, the entries keep the document's paragraph spacing.

`pdfmd-options.bibliography-line-spacing` (also in `--setup`) defaults to `off`, the output before v3.33.327.
Each writer keeps its own behaviour. Pandoc still writes `data-line-spacing` in HTML, and Word writers that already
honour CSL line spacing keep it. Set `style` to apply the CSL style's `line-spacing` in LaTeX, Typst, Word and HTML.
Set a positive factor such as `1.5` to override the style, or `1` for single spacing in all four writers.
The setting affects the combined reference list from citeproc. CSL `entry-spacing` still controls the space between entries.

`pdfmd-options.csl` accepts a path or a mapping such as `{file: apa.csl, spacing: style}`. Relative paths use the same
lookup as root `csl:`. The file comes from `--csl`, then `pdfmd-options.csl`, then root `csl:`. When files differ,
one WARN names the choices. If `bibliography-line-spacing` and `csl.spacing` differ, one WARN names both and
`bibliography-line-spacing` wins.

### Your own defaults: the config file

`pdfmd --init-config` writes a commented `~/.config/pdfmd/config.yaml`
(`$XDG_CONFIG_HOME`; `%APPDATA%\pdfmd` on Windows), `pdfmd --show-config` says
where it is and what it sets. Its `options:` block takes the same keys as a
document's `pdfmd-options:` and applies to every document, below anything the
document or its metadata files say (the command line beats all of them);
`translit:` is the romanization packs of the name lookup. `PDFMD_CONFIG=other.yaml`
uses another user file. An empty or unset `PDFMD_CONFIG` uses the usual user file.
`PDFMD_CONFIG=off` or `none` skips the user file, regardless of case or surrounding spaces.
The optional per-install config at `sys.prefix/etc/pdfmd/config.yaml` uses the
same format and takes precedence over the user config. `--show-config` and
`--which` name the per-install file when it is present.

**Settings for a folder** (v3.29): a `.pdfmd/config.yaml` in a document's folder, or in any folder above it, has the same
`options:` for everything under it, and a `.pdfmd/metadata.yaml` the metadata (author, language, paper, fonts ...: what the global
`metadata.yaml` of `--setup` holds). The order, strongest first: the command line, the document's `pdfmd-options`, its metadata
files, the folder settings (the nearest folder first, then the ones above it), the per-install config, your global `config.yaml` and `metadata.yaml`,
pdfmd's own defaults. **`pdfmd --setup FOLDER`** (`.` for this one) writes the two files from the same numbered screen as the
global setup (or takes `KEY=VALUE` after the folder): it offers the metadata rows and the options a build reads from a folder, leaves out what only the global setup
reaches (the `o` key lists them: the page header and footer, the HTML, Markdown and text output tables, the editor ...) and
the two path rows (`bibliography`, `csl`), adds a row *Also use the settings of the folders above* (`inherit`), and removes
the files, and the folder, when everything is back to the default. A row the folder has no value for shows where its value comes
from, `9  (global)` or `3  (folder ~/proj)`, or `(default)`. A name that is `plain` or `fancy` is the screen, not a folder:
write `./plain`.
`inherit: false` in a folder's file stops the walk upward there, including visible parent
`metadata/` discovery ([`metadata-parents`](#project-files)). A folder cannot set what belongs to this computer (`translit`,
`setup-ui`, `disabled`): they are ignored with a `WARN`. A mapping such as `stamp:` or `backup:` in a folder's file stays off
until it says `enabled: true`, as in the global file. A build lists the folder files it used on its `FOUND` line
(`--verbose`: `AUTO SETTINGS`). A folder's options cannot name code (a Lua filter or a preamble is read from the document's own
front matter only, and a folder's `office: {profile: ...}`, a Lua file, is ignored with a `WARN`), a `.pdfmd/config.yaml` owned by another user (a shared `/tmp`) is not read, and a path in it (`css: house.css`)
is relative to the document, as everywhere, not to the folder file (Pandoc takes a path in the folder's `metadata.yaml` from the
`.pdfmd` folder, so the setup does not offer those). An attached source carries the `options:` of the folder settings a build
used (the nearest layer winning, flattened into one mapping, without `kit` and `kit-stack`: what a kit wrote is in the source
itself), and `pdfmd --restore` writes them to `.pdfmd/config.yaml` of the restored folder; a `.pdfmd/config.yaml` that is already
there stays as it is and a NOTE lists what the build used besides. The folders' `.pdfmd/metadata.yaml` files travel as the
metadata files they are. Such a manifest is attachment format 3 (every other stays 2, so an older pdfmd still reads it).

```yaml
translit: [greek, hangul]
options:
  fallback: word
  pdf-engine: lualatex
```

**`pdfmd --setup`** (or `pdfmd --config`) changes the same defaults from a menu, without editing the files: a numbered list (nothing to
install, works over ssh), each setting with its choices and what they mean. It covers what a document would otherwise
say in `pdfmd-options:` or its front matter, for every document:

**On one line** (v3.36.164), without the menu:

```sh
pdfmd --setup pdf-engine=xelatex                    # one setting
pdfmd --setup papersize=a4 "author=A. Name"         # several; the metadata rows go to metadata.yaml as usual
pdfmd --setup no-auto=margin,title markup=none      # a list: commas, or all, or none
pdfmd --setup pdf-engine=                           # back to the default (pdf-engine=- as well)
pdfmd --setup . fallback=char                       # this folder's own settings, and everything under it
pdfmd --setup papersize=a5 --preset lab             # a preset's
pdfmd --setup toc=on --dry-run                      # say what would change, write nothing
```

Every row of the menu that keeps a value can be given like this, with its name from the config file (`options.` in front may
stay or go); the [settings reference](generated/settings.md) has the line for each (`pdfmd --doc generated/settings`). Values go
through the menu's own checks: when one is wrong, pdfmd says what the setting takes, or which name is nearest, and saves nothing
of that line. It prints what each setting was and the file it wrote, and it works in a script, without a terminal. Only the
changed entries of the file are touched, so your comments stay where they are; where the file's layout doesn't allow that, it is
written anew and the old one kept as `.bak`, as the menu does. Put the settings straight after `--setup`, or after its folder. A
word that begins with the name of a setting is a setting: write `./lang=ru` for a folder of that name.

- *global metadata* (a `metadata.yaml` beside the config file, below anything a document's own folder says): author, language,
  paper size, font size, page geometry, main and code font, line spacing, coloured links, table of contents, and for
  citations the bibliography file, the CSL style and linked citations;
  The global metadata can be switched off (`--no-global-metadata`, `pdfmd-options: {global-metadata: false}`, or
  the *Use the global metadata* row; `--global-metadata` turns it back on for one run) and replaced by a **preset**: another
  file, `presets/NAME.yaml` beside the config file. `--preset lab` (or `lab.yaml`, or a path), `pdfmd-options: {preset: lab}`
  in a document or a folder's metadata, or the *Which set of global metadata* row chooses it; `--preset none` takes no global
  metadata, `default` is `metadata.yaml`. `pdfmd --setup --preset lab` edits that preset's rows (it makes the file), and
  `pdfmd --presets` lists them and marks the one a build here would use. The command line wins, then the document, then the
  folder's metadata, then the config. A project that switches off or replaces global metadata still obeys any tighter
  optional-read limits from the configured global file in its global settings. A trusted folder can
  raise optional-read limits for its files. An unreadable or invalid omitted global file keeps the tighter
  ceiling even in a trusted folder.
  Set a limit for a single run with `--read-cap NAME=COUNT`
  (see `--help debug` for the names).
- characters a font lacks or none draws, fonts for other scripts, romanization packs;
- the citation engine; output (the PDF engine, the default output format, defaults for `.typ` and `.html` files);
  HTML (full page, one file, style sheet, math method); tables (the rows, columns, cut and delimiter of `.csv` tables,
  pipe-table widths); code (wrapping, line numbers); Word and OpenDocument (LaTeX in them, reference numbers, the
  template);
- plain Markdown, text and ASCII output (`--to gfm`, `txt`, `ascii`: scripts, math, title block, the source carried at
  the end);
- PDF finishing (header, footer, bookmarks, attached links, a hybrid PDF); the build history (the "Compiled with..."
  stamp and its details); backups (their folder, names and how many are kept); the source inside the PDF (attaching
  the source, its files and its LaTeX packages, comment stripping);
- the cache (reference numbers, plots, a part built alone); input (the Markdown reader, reading `.txt` as Markdown, raw
  pieces);
- checks and limits (`--strict`, the size budgets, the codes `--check` leaves out), and which of pdfmd's automatic
  behaviours (`--no-auto` kinds) are off.

Every flag and every `pdfmd-options` key is either one of these rows or left out on purpose: `o` lists the rest (commands,
what is about one run or one document, trust, what pdfmd writes for itself) with the reason, and a test keeps that
complete. Choosing 0 (for a text, `-`) gives a setting its built-in default back; `s` saves, `q` quits.

**Switching whole features off.** `d` in `--setup` (or `disabled: [history, tables]` in `config.yaml`) switches off
features you never use: modes, source, tables, history, code, raw, markdown, fonts, builtin, office, cache (the topics
of `--help`; output, setup and debug stay on). Their options leave `--help`, shell completion (regenerate it with
`--completion`) and the setup screen, and the command line refuses them; `pdfmd --disabled --history doc` uses one for a
single run and `pdfmd --disabled --help all` shows them. A document's own `pdfmd-options` still apply, so a document
from someone else builds the same. In the full-screen setup, `r` resets a row (it used to be `d`).
Choosing no markup or page-break families stores an explicit empty list, disabling those families; reset to the flavour
default with `-` in the plain list editor or `r` on the full-screen row. The menu rewrites the files without your
comments (the old one is kept as `.bak`). The same keys can be written by hand under `options:` of `config.yaml`. A
full-screen version is optional: `pdfmd --install tui` (prompt_toolkit, about 1 MB), then `pdfmd --setup fancy`, or set
"This setup screen" to fancy to make it the one `pdfmd --setup` opens. The first time pdfmd finishes a build in a terminal
with no config file yet, it prints one `TIP` line about `--setup` (never in a pipe, in CI, or from the Python API;
`PDFMD_NO_PROMPT=1` silences it).

The decisions pdfmd remembers for you (the Lua filters it trusts, an offer you
dismissed) live in the same folder, not in `~/.cache/pdfmd`, so cleaning the cache
(`--clear-cache`) cannot lose them; files from an older version are moved there
the first time they are needed.

## Project files

`pdfmd` looks next to the document, and in a `metadata/` folder beside it,
for:

| File | Used as |
|---|---|
| `metadata.yaml` | shared Pandoc metadata (fonts, bibliography, CSL, ...) |
| `<name>.yaml` | per-document metadata, layered on top of `metadata.yaml` |
| `report.yaml` / `book.yaml` | metadata for `-r` builds |
| `preamble.tex`, `latex-preamble.tex`, `<name>-preamble.tex`, `preamble-*.tex` | LaTeX added to the header, generic files first |
| `<name>.lua` | a Pandoc Lua filter for that document |

**Only these names are picked up automatically.** An unrelated `.lua` or
`.tex` file lying in the folder never changes a render. When several YAML
files could apply and none is clearly meant, `pdfmd` stops and asks you to
choose with `-y FILE`, rather than guessing. `-y` alone turns discovery
off.

**Shared metadata above the document: `metadata-parents`.** By default pdfmd also looks for a visible `metadata/`
folder **one parent folder above** the document's folder. For example:

```text
project/
  metadata/metadata.yaml
  metadata/refs.bib          # named by bibliography: refs.bib in metadata.yaml
  SR/SR.md
  SR/parts/01-introduction.md
```

`pdfmd project/SR/SR.md` uses `project/metadata/metadata.yaml`; its own front matter or Pandoc `% title` still wins.
If `SR.md` is a parts scaffold, the depth is counted from **the scaffold's folder**, including when you build a part
by path. Otherwise it is counted from the document's folder. Empty intermediate folders count too. Only the visible
`metadata/` folders above it are searched, not loose YAML files beside those folders.

This is a **changed default** for a document with a parent `metadata/`. To keep only its local visible metadata, write
`pdfmd-options: {metadata-parents: 0}`. A positive whole number looks that many parent folders up; `all` or any negative
whole number walks as far as the `.pdfmd` settings walk, to the filesystem root unless stopped. `inherit: false` in
`.pdfmd/config.yaml` includes that folder but stops above it; in the document's folder it prevents all parent discovery.
The key can be set in the document, its local metadata, `.pdfmd` settings or the global configuration, and has an Input row
in `pdfmd --setup` (also `pdfmd --setup FOLDER`). Its value is read before looking for parent metadata; a newly found parent
cannot extend the search itself. Explicit `-y FILE` keeps its existing scope; `-y` alone or `--no-auto metadata` switches
metadata discovery off.

Each parent folder uses the same YAML choice as a local `metadata/`: shared `metadata.yaml`, document-named YAML over it,
`report.yaml`/`book.yaml` for `-r`, otherwise an unambiguous candidate. The priority, strongest first, is the command line
(`-M`, `-V`, `-y FILE`), the document's front matter or `% title`, its own local metadata, visible parents nearest first,
`.pdfmd/metadata.yaml` layers nearest first, kits, then global metadata. A parent supplies keys left unset by a stronger
layer. `--metadata-precedence first` changes file order within each layer; it keeps nearer parent layers stronger.

Relative bibliography and CSL paths use the existing metadata-folder resource lookup. Named preambles and Lua filters
resolve relative to the file that names them. A discovered parent metadata folder also supplies intentionally named
preambles and document/package Lua filters under the usual rules below: an unrelated `.lua` never runs automatically,
and the existing trust notice and `--strict` checks apply. Use `--verbose` to see every discovered YAML file and
`pdfmd project/SR/SR.md --show-config` to list its metadata sources without building.

**When two metadata files set the same key, the later one wins**, as in Pandoc:
`<name>.yaml` over `metadata.yaml`, `report.yaml` over `metadata.yaml`, and the
second of `-y base.yaml -y extra.yaml`. This holds for Pandoc's keys and for
pdfmd's own (`pdfmd-options:`, `margin:`), key by key: the earlier file still
gives whatever the later one leaves out. The document's own front matter beats
every file. `--metadata-precedence first` (or `metadata-precedence: first` in
`pdfmd --setup`, under Input) turns this round so that the first file wins.
Until 3.27.22, pdfmd's own keys followed that `first` rule while Pandoc's followed
the later file.

**Bibliography sources add up across layers.** Every selected layer's `bibliography:` files and `references:` entries
contribute, including the global and kit defaults, folder and visible parent metadata, local metadata and document front
matter. This changes the earlier behaviour, where a nearer bibliography replaced the farther one; there is no switch to
restore that replacement. Remove an unwanted source from the contributing layer or stop inheriting that layer.

On a duplicate citation key, the command line (`--bibliography FILE`, `-M bibliography=FILE`, or an explicit `-y` metadata file)
wins, then the document, then the metadata layers in their existing priority order. Explicit files compete in
the selected order according to `--metadata-precedence`, including explicitly selected folder metadata. Within each layer, `references:` wins over
`bibliography:`; within a list or file, the last entry wins as in Pandoc. `bibliography+` and `references+` still add sources.
Each clashing key produces one warning naming the winning source and every losing source, even for identical entries;
`--strict` counts these warnings. Naming the same file twice uses it once. `-V references=...` is a template variable and
`-M references=...` is a string; neither supplies citation entries. BibTeX/BibLaTeX, CSL JSON and CSL YAML sources retain their
unique entries. Citeproc, `--biblatex` and `--natbib` use the same winners; inline references become a bibliography resource
for BibTeX/Biber. The built-in renderer still leaves citations as written and reports that citation processing needs Pandoc.

With `--no-citeproc`, Typst reads bibliography and CSL files itself. An uncited document has no bibliography block or
heading, unless `nocite` or `full-bibliography: true` explicitly requests uncited entries. The writer skips copies of the
bibliography and CSL files when it omits the list. Cited lists keep Typst's
automatic title ("Bibliography" in English); `reference-section-title` names the citeproc list. pdfmd resolves resource
names through the resource path and gives Pandoc's Typst PDF builds `--root=/`, so metadata, parent-layer and cached
bibliography files remain reachable. An explicit root in `--pdf-engine-opt` is kept. A standalone `--to typst` export keeps absolute resource
names: compile it with `typst compile --root=/ file.typ file.pdf`. A direct `.typ` input keeps Typst's own project root.
An export keeps a relative picture path only if it still names the selected file
from the output directory. Otherwise pdfmd warns and writes the selected path.
On Windows, pdfmd copies resources from other drives or shares to the Typst project drive.
If Pandoc runs on another drive, the default root names the document drive explicitly.
After a successful standalone export, keep the `pdfmd-` files beside the exported source.

Use `outside-project-bibliography: refuse` under `options:` in the user config
to skip bibliographies outside the document's directory. The default allows them
and warns when an outside BibTeX file contains an `@preamble` carrying raw TeX.

**Finding missing bibliography entries.** The `bib` auto kind is on by default. If cited keys are absent from all the
sources above, pdfmd searches a finite list of local `.bib`, `.bibtex` and `.biblatex` files once per build, even when
`bibliography:` or `references:` already supplies some keys. Candidates are files directly in the document's accessory
folders (its own folder, `metadata/`, and `NAME.unpacked/`) and its existing metadata resource folders, including parent
metadata and symlink targets. There is no recursive or network search. Every file holding a missing key is added below
all declared sources; candidates follow folder order and natural filename order, with the last entry winning among those
automatic sources and the usual clash warnings. Unrelated files are not added. Code, comments, maths, URLs and figure/
section references do not trigger discovery. A key found nowhere stays unresolved for Pandoc; `--strict` counts Pandoc's
missing-citation warning. `--verbose` names each added file as `AUTO BIB`; the ordinary summary lists the files found.

Use `--no-auto bib`, `pdfmd-options: {no-auto: bib}` or `auto: {bib: off}` to stop the search; `auto: {bib: explicit-only}`
also stops discovery. Both retain declared bibliography sources and layer accumulation. The existing `--setup` automatic
behaviour rows include `bib`. The native tier still leaves citations as written rather than discovering or processing them.

**Adding to a value instead of replacing it** (3.31.40). The layers, lowest first, are: the global `metadata.yaml`
(`pdfmd --setup`), a kit's defaults, the `.pdfmd/metadata.yaml` of the folders above the document (the farthest first),
visible parent `metadata/` layers (also farthest first), the document folder's own metadata files, then the document's front
matter. A key set higher up replaces the value below it,
lists too. To add instead, write the key with a plus: `author+: [B. Partner]` is the value the layers below hold, then
`B. Partner`. It works in any layer (a course folder's `author+` adds to the global author), a single value counts as a list
of one, nothing below means just the names written, and `author:` and `author+:` in one place are taken in that order.
The command line is the top layer: `-M author+=Charlie` (also `--metadata author+:Charlie`) appends, while
`-M author=Charlie` replaces. The
setting `pdfmd-options: {metadata-append: [author]}` (a name or a list; the document, a metadata file, `.pdfmd/config.yaml`
or `pdfmd --setup`) makes the document's own `author:` add as well, which suits a course that rotates its lab partners.
Only a plain value or a list can be added to (a mapping stops with a message), and `header-includes` is left out because
pdfmd lifts it into header files itself. Pandoc has no such rule, so pdfmd merges the layers and
`lib/pdfmd_lua/metadata_append.lua`, which runs before every other filter, puts the finished value in. The built-in renderer
(no Pandoc) reads the layers as Pandoc does, without adding. An attached or assembled source holds the finished value and
`metadata-append: []`, so a restored report rebuilds with the same names, once.

A `header-includes:` stays when a preamble file joins it: the document's own, or
else the one of the metadata file that wins (above). The same holds
for the header files pdfmd adds itself, such as the code-wrapping header of a
document with code. A metadata file's lines go before `preamble.tex`, and the
document's own go after everything. An `--include-in-header` you pass yourself
replaces them all, as it does in Pandoc. The global `metadata.yaml` that
`pdfmd --setup` writes is the lowest of all metadata files.

With a `metadata/` folder, a report's own folder can hold nothing but
`report.md` and `report.pdf`. Relative paths inside the metadata (such as
`bibliography: refs.bib`) resolve from `metadata/`, and image paths in the
document still resolve from the document's own folder.

**A Lua filter can run any command**, so pdfmd tells you about the ones it picks up by itself. The first build with a
`<name>.lua` (or `nulabreport.lua`) it has not run before prints one `NOTE`, and so does the first build after the file
changed; the filter runs all the same, and there is never a prompt, so a filter you edit every day, `-j`, `-w`, CI and the
Python API are not held up. `pdfmd --trust DIR` records a folder you work in, so filters under it run without a
trust note. `--untrust DIR` removes its entries from both user trust lists, and `--show-config` shows the remaining
entries and their sources. `--trust-file FILE DOCUMENT` lets one document read one table file outside its folder. `--trust-lua` is an alias for folders and also accepts individual files.
Only `--strict` skips a new or edited filter outside such a folder. pdfmd remembers
each filter's path and SHA-256 in `known-lua.txt` beside its config. This is a notice, not a lock: it does not protect
the first build of a folder you have just downloaded, so read its `.lua` first.
The same check applies to a Lua reader selected through `flavour`, `reader` or `flavour-overrides` in the settings.

One shared metadata file can also be **symlinked** into many folders. A
relative `bibliography: refs.bib` inside it then finds the `refs.bib`
next to the file's real copy, so you never need an absolute path.

## Kits

A **kit** is a named, versioned unit for a whole document pipeline: a LaTeX package, its Lua filter, default metadata, the
citation style and the library files it needs. A kit is a folder that holds a YAML file named `.kit` (or `NAME.kit`); pdfmd
names no package and no course, the file is the data.

The one real kit is [nulabreport](https://github.com/aliperdehan/nulabreport), the
Nazarbayev University lab-report house style (its README has a
[gallery](https://github.com/aliperdehan/nulabreport#gallery) of reports built with it).

```yaml
kit-format: 1                  # required; a larger number stops with "needs a newer pdfmd"
name: nulabreport              # defaults to the folder's name
version: 1.30.0                # optional: left out, the version the package's `\ProvidesPackage` line announces
package: nulabreport           # the LaTeX package the kit ships
default-mode: genchem          # the mode used when none is asked for
modes:                         # one named variant of the kit
  qca:
    aliases: [220, "chem 220"] # other names, matched ignoring case, - _ . and spaces
    options: [qca]             # package options
    defaults: qca.yaml         # a metadata file, relative to the kit's folder
    metadata: {course: "CHEM 220L"}   # default front-matter keys of this mode
latex: ['\input{chemicals}']   # lines written after the package line
lua: [nulabreport.lua]         # Lua filters the kit adds to the build
defaults: metadata.yaml        # metadata file(s) every mode gets
latex-keys: {experiment: LabExperiment}   # the blocks of `<package>-pdfmd.yaml`, same meaning
carry: [nulabreport.sty, assets/]         # what an attached source or a bundle takes along
no-auto: [margin]              # pdfmd defaults the kit takes over (v3.32.8), see below
markup-off: [landscape]        # kinds of universal markup the kit switches off (v3.33.68), see below
```

Every path stays inside the kit's folder. In format 1, `settings:`, `requires:` and `options:` are reserved.
In format 2, `requires:` is descriptive metadata shown by `--kits`. pdfmd does not enforce those requirements.
Unknown keys produce a warning. Several faults are listed together.

**Resource folders for a template kit.** To organise a kit's library, metadata
and assets in separate folders, declare them in the format-2 manifest.

```yaml
kit-format: 2
kind: template
resources: [package/library, package/metadata, package/assets]
defaults: report-defaults.yaml
```

Create the folders inside the kit. Use paths relative to the `.kit` file,
without empty names, `..` components or symlinks that leave the kit. Use bare
file names in `defaults:`, in mode defaults and `lua:`, and for bibliography
and CSL files. A kit metadata file can name additional YAML using
`pdfmd-options: {yaml: extra.yaml}`. pdfmd tries the report's folders first,
then the kit folder, then the listed resource folders in order. Only the
manifest can declare resource folders. pdfmd checks that each file it resolves
stays inside the folder where it found it, following symlinks for the check.
Pandoc receives the folders on `--resource-path` and applies its own rules
when reading images and other files. The future `--security` policy (D126)
tracks containment for renderer reads.

`--kits NAME` shows the order and notes duplicate file names across resource
folders. `--doctor FILE` shows the folder of each resource it discovers.
Attached or kept source records the selected resources so `--restore` writes
them beside the document by their bare names. A report-local file of the same
name takes precedence. Doctor and verbose builds name all report files hiding kit resources or
installed copies, including declared package styles and Lua filters. Style paths include their
`\ProvidesPackage` dates and versions where available. Remove or rename those report files to
use the shared resource. Use `--mute kit-resource-hidden` to hide the note.

A template kit may declare TeX packages in `dependencies: [NAME]` and pin a
package with `NAME: VERSION` at the kit root or inside a mode. The newest
matching local or installed copy wins, with the installed copy winning a tie.
See [Template kit dependencies](#template-kit-dependencies)
for the search order and unmatched pins.

**A kit that sets its own page** (v3.32.8). A class has its own margins, and pdfmd's automatic margin (`geometry:margin=...`) would
clash with them. `no-auto: [margin]` in the `.kit` switches that default off for documents that use the kit, where a kit
that only wanted this had to write `geometry: " "` into its metadata. It may name `margin`, `mainfont`, `monofont`, `mathfont`,
`font` (the three fonts) and `tablewidth`; any other kind is a warning, because a kit is chosen after pdfmd has looked
for files, so it cannot take that search over. The kit's switch is weaker than the command line, the document and the folders'
files, which can turn a kind back on (`pdfmd-options: {auto: {margin: on}}`), and stronger than the config file's. An older pdfmd
ignores the key with a warning. `pdfmd --kits NAME` shows it.

**A kit that does a markup's job itself** (v3.33.68). `markup-off: [landscape]` in the `.kit` takes those kinds of universal markup
(the kinds `markup:` names) out of the list for documents that use the kit, so a house style with its own landscape pages
need not list every other kind. It may name any kind of `markup:` (`callouts`, `toc`, `centre`, `highlight`, `underline`, `keep`,
`landscape`, `appendix`, `fullcite`, `pagecite`, `space`; a list or one string with commas); any other word, `comments` among them (that is
`show-comments`), is a warning naming the kit file. Like `no-auto:`, the kit's switch is weaker than `--markup` and `--no-markup`,
the document, its own metadata files and the folders' files: a `markup:` set there is used as it is. It is stronger than the
config file's, a preset's, the global metadata's, the kit's own metadata and the flavour's default list. An older pdfmd ignores the
key with a warning. `pdfmd --kits NAME` shows it, `--verbose` says what it took out.

**Finding a kit.** By name, ignoring case and `- _ .` and spaces (`Nu-Lab-Report` is `nulabreport`): the folder's name, the
`NAME.kit` file's name or the `name:` it declares. The places, in order: a `kits/` folder beside the document and above it; the
`kits:` of the config file (a folder that is a kit or one that holds kits; `- {path: ~/kits/x, aliases: {qca: [analytical]}}`
adds mode names without editing the kit; the *Folders of kits* row of `--setup`); a `kits/` folder beside the config file;
then the TeX tree. Two different kits of one name in a project or config location stop the search and name both.
Between locations the order decides. `--no-auto kit` takes the searching off (the config's `kits:` and a path stay),
`--no-auto kpsewhich` the TeX tree only. `pdfmd --kits` lists the kits, `pdfmd --kits NAME-OR-PATH` shows one in full and
checks it. Searching is not selecting: a document that only says `\usepackage{nulabreport}` is not switched to the kit.

**A kit in the TeX tree.** For the `NAME.sty` found by `kpsewhich`, pdfmd checks the folder that contains it, then
`pdfmd/`, then `.pdfmd/`. The first folder with a kit wins. Within that folder, pdfmd takes `.kit` if present,
otherwise the first `*.kit` in filename order. Paths in the kit such as `lua:` and `defaults:` are relative to the
kit file's own folder, with the resource search above for bare names. The cache remembers successful lookups in
`kits.json`. A hit checks the remembered kit's
size and modification time and rechecks the three folders. `pdfmd --kits NAME` shows the kit's file and warns if
another kit was found in a later folder.

**Package sidecars.** If you ship a separate sidecar, pdfmd checks the following paths in order. Each is relative to
the folder containing `NAME.sty`.

1. `NAME-pdfmd.yaml`
2. `pdfmd/NAME-pdfmd.yaml`
3. `pdfmd/pdfmd.yaml`
4. `.pdfmd/NAME-pdfmd.yaml`
5. `.pdfmd/pdfmd.yaml`

You can fold the sidecar into the kit by putting `latex-keys:`, `picture-cache:`, `draft-skip:`, `office:` and
`lua:` at the top level of the kit and naming the package with `package:`. For package helper lookup, the first
sidecar file takes precedence over the kit's blocks. `pdfmd --kits NAME` shows where the helper came from and
reports if it ignored the kit's helper blocks in favour of a sidecar.

**Choosing a kit.** `pdfmd-options: {kit: nulabreport:qca}` in a document, a metadata file, a folder's `.pdfmd/` files, a preset or
the config's `options:`, or `--kit nulabreport:qca` for one run. The same choice can be written `nulabreport`, `nulabreport[qca]`
(quote it in a shell), `"[qca]nulabreport"` (quote it in YAML), `{nulabreport: qca}`, or a list for the order; a value with `/`,
`\` or a leading `~` or `.` is a path to the kit's folder or `.kit` file; `none` (or `off`, `no`, `false`) means no kit. A mode is
matched by name or alias (`nulabreport:220`). The layers stack, lowest first: the config, a preset, the folders' files
(`.pdfmd/`), the document. The same kit named higher up changes only the keys it names (the mode); different kits are added in
order; `none` drops what is below. A folder's `kit:` names a kit (searched in `kits:` of the config, the config folder's `kits/` and
the TeX tree), never a path and never the project's `kits/` folder.

`--kit NAME` builds with a kit, `pdfmd --kits NAME` describes it (and builds nothing); with `--verbose` a kit that `--kit` chose
is named on one line with its file and that command (``KIT  apa7 1.0 mode stu (chosen in the command line) from ~/kits/apa7/.kit;
`pdfmd --kits apa7` describes it``, v3.33.72); a normal run says nothing more.
`--kit` replaces every `kit:` setting; give it several times to stack them; `--kit none` (or a bare `--kit` before another
option) uses no kit. `kit-stack` (`pdfmd-options`, `--kit-stack`, a `--setup` row) makes `--kit` stack on the layers instead: `all`,
or a list of `global`, `preset`, `folder`, `document`; so `--kit-stack all --kit nulabreport:orgchem` changes only the mode for one
run.

A chosen kit's `defaults`, `metadata` and its mode's are metadata files between the global metadata and the folders' own, so a
folder tunes the kit and the document wins; its `lua` filters run; its folder is on Pandoc's resource path, so its `csl:` and
`bibliography:` are found by name; `pdfmd --verbose` prints what it chose.

**The preamble a kit writes.** For LaTeX output the kit's lines (`\usepackage[<mode options>]{package}`, then its `latex:` lines and its
mode's) are one header file that comes before every other: your `preamble.tex`, `header-includes:` and `--include-in-header` files
follow it, so a setting that needs the package finds it loaded. If your text says what the kit says, pdfmd settles it in the build
copy (your files are never edited): the same `\usepackage` or `\input` line is dropped; extra options (`[qca,draft]` where the kit
loads `[qca]`) are merged into the kit's line, because LaTeX stops with "Option clash" on two different lines; an option of another
mode of the same kit is a contradiction, where a `preamble.tex` found in the folder yields to the kit with a warning
(`KIT-YIELD`) and `header-includes:`, `--include-in-header` or a named preamble stop the build naming both sides; anything else
stays after the kit's lines. Only a whole line is rewritten: the package inside a list or behind a macro stops the build and names
the line. `--verbose` shows the quiet outcomes (`KIT-SAME`, `KIT-MERGE`).

An Office profile also reads the generated kit header, followed by discovered preamble text.
The kit takes precedence over conflicting modes, and compatible extra package options join its
single declaration. `header-max-kib` caps each kit settlement inspection. The smallest
valid global value applies. The Office profile still receives oversized regular files
through a separate chunked copy.
The Office profile can find the original declaration text after the settled preamble,
including the exact line breaks of a multi-line declaration.
`office-kit-preamble-unsettled` explains a clash that prevents settlement or a cap that leaves
a file's original text in the profile input, with a separate note for each cause.
`office-kit-preamble-changed` reports an oversized file that changed or became
unavailable before copying.
`office-kit-preamble-mode-conflict` explains which discovered declaration yielded to the kit.
`office-kit-preamble-invalid-utf8` identifies files that could be read only with replacement
characters during settlement. `--no-auto preamble` skips discovery and keeps the kit header.

**A kit needs no install.** A chosen kit's folder is put on `TEXINPUTS` and `BIBINPUTS` of the LaTeX run (after the folder
itself, before TeX's own path; the folders its `resources:` name as well, and those its `carry:` names, searched recursively, so a logo is found by its bare name),
so its `.sty` and the library it `\input`s are found without linking anything into the TeX tree. Tectonic reads no `TEXINPUTS`: with `-e tectonic`
(v3.32.6) each of those folders, and every folder under a `carry:` one, goes to it as `--pdf-engine-opt=-Zsearch-path=DIR` (the option names one
folder, not a tree), so the class a kit ships is the one that is loaded, not the copy in Tectonic's own bundle. A kit is then one folder: clone it,
name it under `kits:` of the config (or `--kit PATH`), and select it.

**Getting a kit.** A kit is a folder, so a repository that holds one (a `.kit` or `NAME.kit` file in its root, like a package's
own repository) or many (one per folder, like a collection) is a source of kits, and `pdfmd --install kit:SOURCE` takes them from any
of them (v3.32.7):

```sh
pdfmd --install kit:owner/repo                 # every kit of a GitHub repository (its default branch)
pdfmd --install kit:owner/repo@v1.2#apa7       # one kit of it, at a tag, a branch or a commit
pdfmd --install kit:https://host/x/y.git       # any git URL (https or ssh); @REF and #NAME work the same
pdfmd --install kit:~/work/kits                # a folder on this machine (copied as it is)
pdfmd --install kit:apa7                       # no slash: a kit of that name in the repositories of `kit-sources`
pdfmd --install kit                            # lists what is installed; pdfmd --uninstall kit:apa7 removes one
```

The repository is fetched as a snapshot (a GitHub repository as its tarball over https, so no git is needed; any other URL with
`git clone --depth 1`, https, ssh and local transports only) into a temporary folder and searched: a folder with a kit file is a
kit, the root first, then every folder below it down to `kit-search-depth` levels (hidden folders are skipped), and what is inside a
kit belongs to it. Each kit found is checked, then copied whole to the [kit install folder](#install-folders)
(by default `kits/NAME/` beside the config file) with `.pdfmd-install.json` saying where it came from (`pdfmd --kits NAME` shows it); installing it again updates it.
A kit that is there and was not installed by pdfmd is never replaced, and one from another source needs `--yes`. **Nothing is run
at install**, not a script of the repository nor a kit's Lua filter; the archive is data (no name may leave the folder, links and
special files are dropped) and capped by `kit-install-max-mb` (200) and `kit-install-max-files` (5000). A kit's Lua filter and its
`latex:` lines are code that runs when a document selects the kit, so the install says which kits carry one: read it first, as with
any filter. An engine card makes pdfmd run a program, so the install prints its whole command as well. These settings go under `options:` in the config file: `kit-search-depth` (3), `kit-install-max-mb`,
`kit-install-max-files` and `kit-sources` (a list of `owner/repo` or URLs, the repositories a bare name is looked for in; the author's
collection by default).

**A kit travels with the source.** `--attach-source`, `--keep-source` and `--bundle` hold what the kit wrote (`--embed-metadata`, its
preamble only): its preamble goes into the source first (with what your own LaTeX said twice settled in it, as in the build), its defaults and Lua
filter go in as the metadata and filter files they already are, and the files its `carry:` list names are stored beside the
document: a named file keeps its path, a named folder is carried by its files, which land beside the document (TeX looks there
first, so a package that finds its logo by a bare name finds it again). A file the document's folder already holds is left to the
folder, and kit parts count towards the combined `bundle-max-mb` (100) before project bundle files. The manifest records each kit (name,
version, mode, package, the parts); `pdfmd --restore` says so and writes the parts back. A restored report needs no kit:
the source says `kit: none` in its own `pdfmd-options` (it replaces a `kit:` chosen anywhere below it, in the document, a folder or the
config), so a rebuild uses the stored copies and neither fails on a machine without the kit nor applies the kit twice on one that has
it; delete that line to choose a kit again. What a kit tells pdfmd about its package (`latex-keys:`, `office:`, `draft-skip:`,
`picture-cache:`) is stored too, as `<package>-pdfmd.yaml`, unless `carry:` already takes that file or the `.kit` along. A kit's Lua filter is better not carried as a file: a `<package>.lua` beside a
document is applied by name, and the filter the build ran is already in the source.

## Build stamps, history and snapshots

Source stamps, history files and backups are off by default. PDF metadata stamping is on by default.

- **`--stamp`** keeps a `BUILD NOTES` HTML comment at the end of the `.md`
  up to date. It records when the document was compiled and with which
  `pdfmd` version, plus the versions of any LaTeX packages you name with
  `--stamp-packages`. The comment is invisible in the PDF. `--stamp-mode history` also keeps a list of past compiles.
- **`--backup`** saves a timestamped copy of the source into `.backups/` (a hidden folder; an existing `backup/` is kept
  using, and pdfmd says where the first copy went)
  after every successful build. A copy is skipped when nothing changed,
  and `keep: 30` limits how many unnamed copies are kept (a version with a name stays whatever the limit is and is not counted). With `pdfs: 5` the built PDF is copied beside it too (`report_20260924-091500.pdf`,
  the same stamp), because a rebuilt source cannot give an old PDF back: the newest five are kept, `pdfs: -1` keeps every one,
  and `pdfs: 0` (the default) writes none. A lower cap prunes existing PDFs after the next distinct copy.
  The smallest configured global value for each retention count wins. If that count
  prunes snapshots that a larger configured count would keep, a note names the
  setting and where to raise it.
  `pdfmd --setup` has the rows.

Both can be turned on for a whole folder from `metadata.yaml`:

```yaml
pdfmd-options:
  stamp: true
  backup: { dir: .backups, keep: 30 }
```

Use the user config or `--setup` to choose a shared backup folder outside the document's folder.
Project settings can use that configured folder or a path inside the document's folder. Explicit folder trust also permits
outside destinations.
When both a project destination and its `.backups/` fallback resolve outside the allowed folders, pdfmd skips the snapshot.

**History in a file instead of in the document.** `--stamp-store file` (or `stamp: {store: file}`; `history:` is the same setting under another name, 3.30.24, so `history: {store: file, partial: true}` works as well) writes each compile
to `NAME.hst` in the backup folder, and the document itself is not edited by a build. The file is one line per entry,
newest first, so it reads in any editor, two of them join with `cat`, and `pdfmd --merge-history a.hst b.hst -o all.hst`
keeps every entry once:

```
# pdfmd history of report.md -- one entry per line, newest first: WHEN | KIND | TEXT [| key=value ...]
2026-10-09 11:22:01 | compiled | with nulabreport v1.27.7, pdfmd v3.25.7 | sha=3fa91c0d4b21 out=report.pdf
```

**Draft builds in the history (3.30.23).** A build of some parts or sections (`pdfmd @60`, `report#discussion`) is not the report, so it
never writes the `BUILD NOTES` line. With `stamp: {partial: true}` (or `--stamp-partial`; `--no-stamp-partial` turns it off over a
document that set it; `pdfmd --setup` has a row) and the history in a file, it leaves a `partial` entry instead, saying which parts
it built and which of them changed:

```
2026-10-25 00:58:25 | partial | parts 50-calculations, 60-discussion; changed: 50-calculations; with nulabreport v1.28.20, pdfmd v3.30.23 | parts=50-calculations,60-discussion changed=50-calculations shas=50-calculations:8fec630b,60-discussion:78a4c87e out=report.calculations+discussion.pdf
```

"Changed" compares each part's text with the last entry that saw it (a full build in parts mode records every part's `shas`, a partial
one the parts it built); a part no entry has seen is `first seen`, not changed. It is off unless set, because it adds lines to a
history that held full builds only; a project that wants it (nulabreport does) sets it in its metadata file. With the history in
`BUILD NOTES` (`store: notes`) nothing is written for a partial build.

`pdfmd --history-to-file report.md` moves the whole `BUILD NOTES` block that pdfmd owns into that file (the compiles as
entries, anything written by hand inside it as one `note` entry), and `--history-to-notes` builds the block again (both
back the document up first, `--dry-run` shows). A document may carry several
`BUILD NOTES` blocks (yours, an AI agent's): pdfmd writes only into the one that already holds its own lines, or the
only one there is, or starts one of its own when there are several and none is its; the rest is never touched, and a
line `pdfmd: ignore` in a block keeps pdfmd out of it. The file travels with the document: `--embed-metadata` folds it
in (`hst`), `--unpack` writes it out, and `--attach-source` stores it in the PDF for `--restore`.

**Going back.** `pdfmd --history report.md` lists every version it can find, newest first: the backups (in `.backups`,
and in an older `backup/`, `backups/`... beside the document, whatever naming each file has), the git commits that
changed the file (the repository may be a folder above), and the compiles recorded in its history. In a terminal the
list is navigable: a number shows what differs, `d 3` the diff, `r 3` restores. Without one, `--history-diff` and
`--history-restore` take a number, a backup's timestamp (any start of it: `20261003`), a file name, a commit hash,
`latest`, or `previous` (the newest that is not the file as it is). A restore backs the file up first, so nothing is
ever lost; it keeps the build notes and history of the file as it is now, and adds a `Restored version ...` entry
(`stamp: {restored-note: false}` or `--no-restored-note` leave it out; `--dry-run` shows what would change).
`pdfmd --init-backups report.md` turns all of this on for a document: backups and a history file, set in its front
matter under an `AUTO GENERATED` comment (`--global` for every document), and a first copy.

When `pypdf` is installed, pdfmd writes `PdfmdVersions` and `PdfmdBuildDate` into the built PDF's Info dictionary.
Read them with Poppler's `pdfinfo -custom FILE.pdf`. Turn this off with `--no-stamp-pdf-metadata`.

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
