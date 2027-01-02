# pdfmd recipes

The README says what pdfmd is; this is how to get things done with it. Each recipe is a problem, the commands, what
they do, and where the README explains more. Every command works from the folder that holds the file;
`pdfmd --doctor` shows what is installed, `pdfmd --help` is one short page and `pdfmd --help all` the whole list of
options (`pdfmd --help tables`, `source`, `history`, `output`, `modes`, `raw`, `view`, `fonts`, `setup`, `debug` one subject at a time).

**Contents**

1. [The basics](#1-the-basics): one document, the name, formats, opening, watching
2. [A project with a house style](#2-a-project-with-a-house-style): metadata, preamble, filters, defaults
3. [Long documents](#3-long-documents): a folder of chapters, one document in parts, sections, splitting
4. [Tables](#4-tables): CSV tables, extracting, choosing, ignoring
5. [Code, images and pieces that are not Markdown](#5-code-images-and-pieces-that-are-not-markdown)
6. [Other inputs](#6-other-inputs): LaTeX, Word, HTML, Typst, Quarto, text, PDF
7. [Other outputs](#7-other-outputs): Word, OpenDocument, HTML, Typst, slides, the editable PDF
8. [The PDF that carries its source](#8-the-pdf-that-carries-its-source)
9. [History, backups and build notes](#9-history-backups-and-build-notes)
10. [Fonts, scripts and emoji](#10-fonts-scripts-and-emoji)
11. [Finishing a PDF](#11-finishing-a-pdf): bookmarks, headers, metadata, attachments
12. [Speed](#12-speed): the cache, watching, parallel builds
13. [The tools around it](#13-the-tools-around-it): editor, VS Code, completion, setup, the config file
14. [When something looks wrong](#14-when-something-looks-wrong)
15. [Option reference by task](#15-option-reference-by-task)

---

## 1. The basics

### 1.1 Build the document of this folder

```sh
cd ~/notes/lecture        # a folder with one Markdown file in it
pdfmd                     # finds it, finds its metadata, preamble and filters, writes lecture.pdf beside it
```

With a single `.md` in the folder you never need the name. With several it stops and says so: name one
(`pdfmd lecture`), convert all separately (`-b`) or join them (`-r`).
Name several paths (`pdfmd a.md b.md`) to build them separately too; `pdfmd *` skips PDFs and other non-inputs in one `NOTE`.

### 1.2 Name a document loosely

```sh
pdfmd lecture             # lecture.md  (the .md is optional)
pdfmd lect                # a unique start of a name or title works, with a warning saying what it matched
pdfmd glyukoza            # finds Глюкоза.md: case, spaces, accents and script do not matter
pdfmd ~/notes/lecture.md -d      # build it, but put the PDF in the current folder (-d)
pdfmd lecture --no-auto lookup   # exact names only (the name goes first: --no-auto takes every word after it)
```

A name that fits two documents is an error, never a guess. Names in other scripts: see [10.4](#104-find-a-document-by-a-name-in-another-script).

### 1.3 Another format

The format comes from the extension of `-o`, or from `-t`:

```sh
pdfmd lecture -o lecture.docx
pdfmd lecture -o lecture.odt
pdfmd lecture -o lecture.html --self-contained       # one file, images and CSS inside
pdfmd lecture -t typst -o lecture.typ
pdfmd lecture -o lecture.tex                         # a complete .tex you can compile yourself
pdfmd lecture -o lecture.epub
pdfmd slides -p                                      # Beamer slides: each heading starts a slide
```

To make HTML the default for a document or a folder: `pdfmd-options: {default-output: html}`.

### 1.4 Choose the PDF engine

```sh
pdfmd lecture -e lualatex       # one engine; a failure is an error, not a fallback
pdfmd lecture -e typst
pdfmd lecture -e tex            # a family: only TeX engines, in order (lualatex, xelatex, pdflatex ...)
pdfmd lecture -e html           # only weasyprint, wkhtmltopdf, pagedjs-cli, prince
pdfmd lecture -e                # a bare -e: every installed engine, whatever the document asks
pdfmd --check-dependencies      # what is installed
```

Without `-e` pdfmd tries the engines in order and tells you why each one that failed did. A document can pin one:
`pdfmd-options: {pdf-engine: lualatex}` (a name or a family); the command line always wins.
`-e soffice` builds the Word file and lets LibreOffice make the PDF.

### 1.5 Open it, watch it

```sh
pdfmd lecture --open            # open the result when done
pdfmd lecture -w                # rebuild whenever the source (or its metadata) changes, until Ctrl-C
```

### 1.6 One section only

```sh
pdfmd lecture#results           # just the section "Results", written as lecture.results.pdf
pdfmd lecture##yield            # a level-2 heading;  lecture#results/yield: one under another
pdfmd lecture#results+methods   # several, always in document order
pdfmd lecture --list-parts      # what can be named
pdfmd lecture#fig:setup         # anything with a {#label}: a figure, an equation, a table
```

Heading names are matched like file names: case, spaces and spelling do not matter and a unique start works.

### 1.7 Pass options to Pandoc

Whatever pdfmd does not know goes to Pandoc unchanged:

```sh
pdfmd lecture --toc --number-sections
pdfmd lecture -V fontsize=12pt -V colorlinks=true
pdfmd lecture --citeproc --bibliography refs.bib
```

### 1.8 Start a new document

```sh
pdfmd --init                       # list the templates: article, report, notes, slides, book (and yours)
pdfmd --init article my-paper      # a folder with my-paper.md and refs.bib that builds as it is
pdfmd --init slides talk && pdfmd talk/talk -p
```

Yours go in a `templates/` folder of the config folder (a folder, or one `.md` file), or are named by path
(`pdfmd --init ~/templates/lab-sheet sheet-3`). `{{name}}`, `{{title}}`, `{{author}}`, `{{date}}` and `{{year}}` are
filled in; nothing that exists is overwritten ([README](reference.md#start-from-a-template)).

### 1.9 Turn the paragraph indent off (or on) for a stretch of text

A fenced div with `indent=` sets the first-line indent of the paragraphs inside it and puts the document's own back at
the closing `:::` (v3.30.0), so there is no "turn it back on" line to forget:

```markdown
Ordinary paragraph, indented as the document is.

::: {indent=false}
Titration 1: V = 20.60 - 0.00 = 20.60 mL.\
C = 0.4179 * 50.00 / (100.09 * 500.0 * 0.02060) = 0.02027 M
:::

Indented again.
```

`indent=false` (also `no`, `off`, `0`), `indent=true` (1.5em) or a length (`2em`, `12pt`, `5mm`; a bare number is em);
`::: noindent` and `::: {.noindent}` are the short forms of `indent=false`, `.indent` of `indent=true`. Divs nest, and the
div's `#id` stays. LaTeX and Beamer set `\parindent` in a group, Typst a `first-line-indent` rule, HTML (and EPUB) a
`text-indent` style on the div. Pandoc Markdown and GFM keep the div as written. Word and OpenDocument files get a paragraph
style for each length (`pdfmd-indent-0pt`, `pdfmd-indent-2em`; an em is 12 pt there) on the plain paragraphs of the div; its lists,
quotes, code and tables keep their own styles. The other formats have no per-block indent: the text stays, the setting is dropped,
with a NOTE. The document's own indent is Pandoc's
`indent: true` in the front matter (none is the default; a length such as `indent: 0.5in` or `pdfmd-options: {indent: 0.5in}` also works in LaTeX, Typst, Word and HTML): LaTeX indents the first line of each paragraph, and since 3.33.42
Typst does too (1.5em; Pandoc's Typst template has no such variable, so pdfmd sets it). LaTeX then drops the space between
paragraphs too, and since 3.33.58 so does Typst (its paragraph spacing is its line spacing).
HTML accepts a percentage for the document indent. Use an explicit length such as `1cm` for LaTeX and Beamer.

The line spacing is LaTeX's in Typst as well (3.33.73): `linestretch` x the class's line distance for the `fontsize` (12, 13.6
and 14.5 pt at 10, 11 and 12 pt, 1.2 x another size; Pandoc's Typst template's 11 pt when none is set), whatever the font.
Typst's line box is made the same for every font (`top-edge: 0.7em`, `bottom-edge: "baseline"`) and its leading is that
distance less the box, set at the top of the body; a raw `#set par(leading: ...)` further down still wins.
`pdfmd-options: {typst-line-spacing: pandoc}` opts into Pandoc’s own text edges, leading and paragraph spacing;
`latex` is the unchanged default. The key is also in `--setup`.

The space between paragraphs is `pdfmd-options: {paragraph-spacing: 6pt}` (or `--paragraph-spacing 6pt` for one run): what a
paragraph break adds to the line spacing, a length (pt, mm, cm, in, em), `0` for none, or `auto`, the default (each engine's
own, as above; in Typst, 0.55em more than a line). LaTeX gets `\setlength{\parskip}{6pt}` after its template's own paragraph
set-up, Typst `#set par(spacing: <leading> + 6pt)` (Typst measures it from the line's edge, so its leading comes first), so
the gap is the same in both. The HTML engines and `--to html` are not given it: a style sheet's `p { margin: ... }` sets theirs.

Pandoc reads `::: indent=3in` as a div whose one class is `indent=3in`; only the braced form carries attributes. So the
value is also understood in the class word, with the same values: `::: indent=3in`, `::: .indent=3in`, `::: indent-3in`,
`::: {.indent-3in}` and `::: {.indent=3in}` all mean `::: {indent=3in}`. A class that starts like these but is none of
them (`.indent3in`, `.noindent=2em`) is not an indent div: pdfmd says `WARN  indent: '.indent3in' is not an indent div`
and leaves it as it is. Classes of your own (`.indented`, `.indentation`, `.indent-block`) are not touched and not
reported.

---

### 1.10 Read a document in the terminal

```sh
pdfmd --view report                 # styled, tables drawn as grids, through a pager
cat notes.md | pdfmd --view         # or from a pipe
pdfmd --view --no-pager --width 80 report
```

`--view` builds the document as usual (metadata, filters, citations, math as text) and shows it instead of making a
file: bold, italic and code in colour, box-drawn tables wrapped to the window, lists, quotes, footnotes. The output stays
styled when piped into `less -R`; `NO_COLOR` or `--colour never` takes the styling away. `--to ansi` writes the same text to a
file (`report.ansi`), and `-o -` sends any format to standard output. Cells that span columns or rows are drawn across them,
fenced code in a known language is coloured (python, bash, json, yaml, c, cpp, java, javascript, rust, go), and a `$$..$$` formula
with a fraction, root, sum, product, integral or limit is stacked on several rows. The pager is `$PDFMD_PAGER`, else `$PAGER`, else
`options: {pager_command: "bat --paging=always"}` in the config, else `less -FRX`. With no Pandoc the built-in parser reads the Markdown; a pipe
table cannot span, but an HTML `<table>` with `colspan`/`rowspan` is drawn with its spans. README: "Read it in the terminal".

### 1.11 Compute the numbers of a calculation

README: "Calculations inside the text". Inline code followed at once by `{=}` is replaced by its value (v3.30.4), `{ans}` prints the
whole text with the value in and stores a name (v3.30.6), and a `::: calc` div does that for its lines without backticks:

```markdown
Since `2026 - 2006`{=} years have passed, the angle is `sin(30*deg)`{=}.

::: calc
Run 1: V = 20.60 - 0.00 = {ans:2dp} mL.\
C_EDTA = 0.4179 * 0.05000 / (100.09 * 0.5000 * V / 1000) = {ans:4sf} M
:::

The standardised molarity is `C_EDTA`{=} M.
```

gives "Since 20 years have passed, the angle is 0.5.", the two lines with 20.60 and 0.02027 in place of the placeholders, and
"The standardised molarity is 0.02027 M." (the full value is stored, so a later `` `C_EDTA * 2`{=} `` does not use the rounded one).

- `{ans:4sf}` four significant figures, `{ans:2dp}` two decimal places; a default for the whole document is
  `pdfmd-options: {calc: {digits: 4sf}}`. `` `1/3`{=3sf} `` formats a plain value.
- `` `A = 4 - 2`{=} `` only stores A (prints nothing). A name works anywhere, Results may cite what Calculations defines.
- Operators `+ - * / ^ ** % // |abs|`, constants `pi` and `deg`, and functions `sin cos tan ... sqrt log round min max` (the list is in
  the README) run in a parser of their own: nothing is executed. `round` sends an exact half to the even digit as R and Python do
  (`calc: {round: away}` for 2.5 is 3). Angles are radians unless the name ends in `d` (`sind(30)`), `asin(x) / deg` is degrees.
- `=` or `<-` assigns (`` `t18 <- 2.1009`{=} ``). A second `{ans}` repeats the value in another format (`= {ans:1dp}, so {ans:0dp}`) or
  calculates a new expression (`so round(n) = {ans:0dp}`). In a `::: calc` line whatever follows the last `{ans}` is copied as it is
  (`ppm \ce{Ca^2+}`), and a span inside the div sees the definition above it.
- `ppm = C * V = {subs} = {ans:2dp}` prints the expression with the numbers put in (`0.002039 * 34.41`), each in the digits its name
  was defined with; the computation keeps the full values. `calc: {subs: true}` does it before every `{ans}`, `{nosubs}` stops it on a line.
- For readings `ppm1` through `ppm9`, write `mean(ppm1..ppm9) = {exp} = {ans}` to show the working,
  names first and then values. Use `calc: {exp: true, shorten: false}` to print every term throughout
  a report. `ss(ppm1..ppm9)` gives the sum of squared deviations from the mean.
- A dozen definitions at once: a ```` ```{=calc} ```` block (or ```` ```{=} ````, or `::: {.calc .hide}`), one `name = value` per line, nothing
  printed for them; or `calc: {constants: tables/constants.csv}` with the columns `name,value[,digits[,note]]`
  (`calc: {export: tables/results.csv}` or `--calc-export FILE` writes the names after a build in that same format: the value of each
  name's last definition, sorted, a file `constants` can read back). `` `x`{=calc} `` is
  `` `x`{=} ``. `qt(0.975, 18)`, `qnorm`, `pt`, `pnorm` are built in, and so are `mean(a, b, c)`, `sd`, `rsd` (percent), `ci(0.95, ...)`,
  `gstat` and `gcrit(n, 0.05)` (3.30.20): `They are ~`R_E4 / mean(R_A, R_B2)`{=0dp} times lower`.
- The values of a few names as a table, for the results or an appendix: `::: calc-table`, a line `t# tinf`, and `:::` (`*` any run of
  characters, `?` one, `#` a run of digits are patterns). With a caption: a line `Table: Student's *t*` in the div; with a label to cite too:
  `::: {#tbl:t .calc-table}`; also `head="Symbol; Value"`, `labels="t1=$t_{1}$"`, `digits="3dp"` as attributes. The braces take only
  `.class`, `#id` and `key=value`, so `{.calc-table t*}` does not work.
- In a `::: calc` div the paragraphs that hold a calculation line have no first-line indent, even in a document that indents, and the
  prose between them keeps the document's (`calc: {noindent: lines}`, the default since 3.33.18). `calc: {noindent: true}` or
  `--calc-noindent` takes the indent off every paragraph of the div (the default before 3.33.18); `false` or `--no-calc-noindent`
  gives the whole div the document's own. `indent=2em` on the div wins, and a nested `::: indent` or `::: noindent` div sets the
  paragraphs inside it. Both classes together: `::: {.calc .noindent}`; `::: calc noindent` is not a div.
- A `::: calc` div has `0.75em` of room above and below it (LaTeX, Typst and HTML; `calc: {space: 6pt}`, `--calc-space off` for none) and
  its lines flush left (`calc: {align: centre}` or `--calc-align centre` centres them). The room joins the paragraph spacing around it
  instead of adding to it, so two calc divs in a row are not twice as far apart.
- `calc: {typeset: true}` (`--calc-typeset`) prints the calculation lines as formulas: `c_s` becomes c with a subscript s, `*` a centred dot, the
  label before the first name and the unit after the value stay text. LaTeX, Typst, HTML, Word and OpenDocument; the plain-text writers keep the text.
  `calc: {typeset: display}` (`--calc-typeset display`) makes each `::: calc` line a centred display formula with the label and unit inside it (no wrapping).
  A name's pieces are italic when one letter and upright when longer. Use `calc: {typeset-upright: [V], typeset-italic: [el]}`
  (`--calc-typeset-upright`, `--calc-typeset-italic`) to override that per piece. Put `{upright: s, V}` or `{italic: el}` in
  the text to override the style for that line only. Spaces around the pieces are optional, including non-breaking spaces.
- `--no-calc` turns it off for a run, `pdfmd-options: {calc: off}` for a document or a folder, `pdfmd --setup` for everything.
  A span it cannot calculate keeps its text and prints one `WARN  calc:` with the reason.

## 2. A project with a house style

pdfmd looks beside the document and in a `metadata/` folder beside it. These are the standard project file names:

| File | Used as |
|---|---|
| `metadata.yaml` | shared Pandoc metadata (fonts, bibliography, CSL ...) |
| `<name>.yaml`, `<name>.yml` | per-document metadata, on top of `metadata.yaml` |
| `report.yaml`, `book.yaml` | metadata of `-r` builds |
| `preamble.tex`, `latex-preamble.tex`, `<name>-preamble.tex`, `preamble-*.tex` | LaTeX added to the header |
| `<name>.lua` | a Pandoc Lua filter for that document |

If no standard metadata name matches, pdfmd can use a uniquely matching document-class YAML file or the sole
eligible YAML file. An unrelated `.tex` or `.lua` lying in the folder never changes a render. `-v` says which files were taken;
`-y FILE` names a metadata file explicitly (a bare `-y` turns discovery off).

A Lua filter can run any command, so the first build with a `<name>.lua` pdfmd has not run before, and the first build
after you edit it, print one `NOTE` (the filter still runs; nothing ever prompts). `pdfmd --trust DIR` marks the
folder you work in, and nothing under it is noted again; `--strict` skips a new or edited filter outside such a folder.
Read a downloaded folder's `.lua` before its first build: this is a notice, not a lock.

### 2.1 One style for a whole course folder

```text
labreports/
  metadata/
    metadata.yaml       # a symlink to your shared one works: a relative bibliography is found beside the real file
    preamble.tex
  LR1/report.md
  LR2/report.md
```

This layout works without flags: the default `metadata-parents: 1` finds `labreports/metadata/` one parent above each
report's folder. Put everything shared in its `metadata.yaml` (fonts, margins, bibliography, CSL, `pdfmd-options`) and
keep each document's own title or `% title` block beside its text. A `bibliography: refs.bib` resolves through that
metadata folder's usual resource lookup. Named `pdfmd-options` preambles and Lua filters stay relative to the file naming
them, and ordinary discovered preambles and document/package filters there keep their usual names and Lua trust checks.
A report's own `metadata/` overrides the parent layer; the command line and the document override both.

`metadata-parents` counts from the **scaffold's folder** when a report uses `parts/`, even for a part built by path;
otherwise from the document's folder. Set it in local metadata or the document, a `.pdfmd` layer, or the global config
(`pdfmd --setup`, Input; also available per folder). `0` turns parent discovery off, a positive whole number chooses
how many parent folders to check, `all` or any negative whole number climbs as far as the `.pdfmd` walk. An
`inherit: false` in `.pdfmd/config.yaml` stops above that folder; in the document's folder it stops all parent discovery.
A parent's own depth setting cannot extend the search that found it. `--no-auto metadata` or bare `-y` turns metadata
discovery off; explicit `-y FILE` keeps its existing scope. The default changes existing builds that have a parent's
`metadata/`; `pdfmd-options: {metadata-parents: 0}` keeps their previous local scope.

Metadata layers, strongest first: command line, document front matter or `% title`, local metadata, visible parents
nearest first, `.pdfmd/metadata.yaml` layers nearest first, kits, global metadata. `--metadata-precedence first` only
changes file order within each layer. `pdfmd LR1/report.md --verbose` names the files discovered;
`pdfmd LR1/report.md --show-config` lists the metadata sources without building. See the README's
[Project files](reference.md#project-files) for the YAML selection rule and the off switches.

### 2.2 Settings inside the document

```yaml
---
title: Lab report
pdfmd-options:
  pdf-engine: tex           # only TeX engines; never fall back to HTML ones
  no-auto: [margin, monofont]
  stamp: true
---
```

`pdfmd-options` takes the same keys in a document, in a metadata file and in the config file's `options:` block
(see [13.5](#135-your-own-defaults)); the document wins, then its metadata files, then the config file.

### 2.3 Switch the automatic behaviour off

```sh
pdfmd lecture --no-auto                     # everything off: close to plain pandoc
pdfmd lecture --no-auto margin mainfont     # just these
pdfmd lecture -v                            # shows each AUTO decision with its reason, and the Pandoc command
```

Kinds: `reader title margin mainfont monofont tablewidth unicode lookup yaml tex lua crossref citationengine
csvtable codewrap svg remoteimages pdfimages diagrams typstdirect htmldirect officeref officestyle officelatex ...`
(`pdfmd --help debug`).

### 2.4 Citations

```yaml
---
bibliography: refs.bib
csl: ieee.csl
---
```

`[@key]` and `@key` citations switch on `--citeproc` by themselves, and `@fig:`/`@tbl:` references the `pandoc-crossref`
filter, when it is installed. `--no-citeproc` stops the first for a run.

### 2.5 A LaTeX package that tells pdfmd about itself

Beside a package's `.sty`, a `<package>-pdfmd.yaml` maps layered metadata keys to macros (`latex-keys:`) and can carry the
package's Word support (reference document, `<package>-office.lua`, `<package>-office.yaml`). A document that loads
the package gets its defaults and reference document automatically. For a project package's Lua profile,
add `--allow-document-limits tool-paths` for the run. See *Word and OpenDocument output* in the README.

---

## 3. Long documents

### 3.1 A folder of chapters as one PDF

```sh
pdfmd book -r -o book.pdf          # every .md in the folder, in the order of their `chapter:` fields
pdfmd book -r -i appendix          # leave one out
pdfmd book -r --exclude-unnumbered # skip files without a chapter:
pdfmd notes -b                     # or: every file its own PDF, in parallel (-j N workers)
pdfmd notes -b --recursive -o out/ # include subfolders; collect the PDFs in out/
pdfmd -b a.md notes/               # mix explicit inputs and folders; build duplicates once
pdfmd a.md b.md                    # same as -b a.md b.md; -r still joins into one document
pdfmd -b *                        # skip non-input paths and earlier outputs verified against build records
```

Folders still supply only `.md` files; named files may use other Pandoc input formats. Single-file readers for PDFs,
Quarto and non-Pandoc ebooks are excluded; name those alone. A batch with no buildable inputs fails.
Use `-o out/` for an output folder; `-o one.pdf` and single-document options such as `--watch` are refused.
With exactly two paths, a skipped PDF beside a buildable input adds `to name the output, use -o NAME.pdf`.

### 3.2 One document in parts

For an article that grew too long to edit as one file: a scaffold with the front matter, the text in `parts/`.

```text
report.md                 front matter only (title, author ...)
parts/10-introduction.md
parts/20-methods.md
parts/30-discussion.md
```

```yaml
# metadata.yaml, shared by your documents: a document is a scaffold only if parts/ or sections/ exists
pdfmd-options:
  parts: auto
```

```sh
pdfmd report                          # the whole document
pdfmd report#methods                  # one part, report.methods.pdf
pdfmd parts/20-methods.md             # the same
pdfmd --whole parts/20-methods.md     # the whole document that this part belongs to
pdfmd report#discussion+appendix      # several
pdfmd report --list-parts
```

The parts are joined into one Pandoc run, so the result is the same as the text in one file: labels, citations and numbers
work across parts and paths are written relative to the scaffold's folder. A part built alone still shows the numbers of
the others: pdfmd has Pandoc write the LaTeX of the whole document once more (about a second), reads which headings,
captions, equations and labels it holds, and LaTeX replays them at the start of the part, so a reference to another
section, figure, table or equation (`\ref`, `\cref`, `[@fig:a]`) prints its number in the document's own style and the
part's own numbers continue from the parts before it. It is approximate for whatever the document defines itself (a
macro that opens a figure): that label stays `??`, and the build says so. The cache's `.aux` from the last full build is
exact and wins when there is one ([12.1](#121-faster-rebuilds)). Choose `auto`, `aux`, `scan`, `draft` or `off`
with `--seed-labels MODE` or `pdfmd-options: {seed-labels: MODE}`.
For HTML, EPUB, Word, OpenDocument, Typst and PDF through a non-LaTeX engine the whole document is numbered by
pandoc-crossref and only the part you asked for is kept, so its numbers are the whole document's and `[@sec:x]` to the
rest resolves (raw LaTeX `\ref` does not outside LaTeX). For LaTeX, `draft` runs LaTeX once over the whole document without output
(exact, about half a compile's cost each time); `off` gives the `??` back. The calculator's names (`` `mean_A`{=2dp} `` defined in
part 50, used in part 60, or used in part 20 and defined in part 50) are taken the same way, in document order: pdfmd evaluates the whole
document, nothing typeset, and says `NOTE  calc: 128 names taken from parts 10-50, 3 from parts 70-90 (defined below)`
(`--seed-calc off` gives it up, [1.11](#111-compute-the-numbers-of-a-calculation)).
In a selection with gaps (`report#20+40`), pdfmd evaluates the skipped calculator definitions at their original
positions without printing them. Selected parts and sections see the values they would in the full build.

### 3.3 Cut a single file into parts, or join parts back

```sh
pdfmd old-report.md --split new-folder                     # one file per level-1 heading
pdfmd old-report.md --split new-folder --split-depth 2     # ... and per level-2 heading
pdfmd report --assemble-only                               # report.assembled.md: the parts joined, to read or send
```

### 3.4 Look at what pdfmd builds from

```sh
pdfmd report --stop-at markdown          # the assembled Markdown (= --assemble-only)
pdfmd report --stop-at tex               # the .tex a LaTeX engine would get (= -t latex)
pdfmd report --merge                                 # one file with everything (data files and pictures too): builds alone
pdfmd report --assemble-only --embed-metadata        # one file that carries metadata, preamble, filters, .bib, .csl
pdfmd report.assembled.md --unpack                   # ... and the way back, into report.assembled.unpacked/
pdfmd report.assembled.md --unpack --slim            # strip what was unpacked from the file
```

An embedded Lua filter only runs if this machine's pdfmd embedded it (a filter can run any command);
`--trust-embedded` overrides.

### 3.5 Lists of figures and tables

Put Pandoc's variables in the front matter:

```yaml
---
lof: true
lot: true
toc: true
---
```

Give figures and tables captions (`![A figure caption](plot.png)` alone in a paragraph; a table's
`: A table caption` on the line after it, separated by a blank line). Then build normally, for example
`pdfmd report -e xelatex`, or `pdfmd report --to docx`.

- LaTeX (`pdflatex`, `xelatex`, `lualatex`, `tectonic`) prints separate lists of caption texts and page
  numbers before the body, with or without `toc: true`. That key also prints the contents; it is not
  needed for the lists through pdfmd, including pdfLaTeX and LuaLaTeX with Pandoc 3.13.
- Word with Pandoc 3.13 gets List of Figures and List of Tables fields. Update the fields in Word to
  fill in captions and page numbers; Pandoc does not fill them itself. Pandoc 3.1.3 ignores these keys
  for Word and writes no list fields.
- Typst with Pandoc 3.1.3 or 3.13 prints both lists after the contents, or where the contents would be
  without `toc`. Their titles follow `lang:`. Without `lof`/`lot`, no lists are added.

The front-matter keys work with both tested Pandocs. Pandoc 3.13 also accepts `--lof` / `--lot`, passed
through by pdfmd; 3.1.3 has neither option. These options alone do not cure 3.13's pdfLaTeX rerun issue.

---

## 4. Tables

### 4.1 A table from a CSV file

````markdown
::: {.csv file="tables/results.csv" caption="Results {#tbl:results}" align="lcr" widths="30%,40%,30%"}
:::

::: {.csv}
```
Quantity,Value
Mass,0.18
```
:::
````

The data comes from `file=` or from inside the block (with both, the file is used); data without any attribute may use the
bare `::: csv` (`file=` and `align=` need the braces; `::: csvfile` and `::: csv-x` are other classes); `.tsv` is a second name, for data with tabs; the delimiter is guessed
(`delimiter=";"` or `semicolon`, `tab` ...); `align="lcr"` and `widths` are optional; the first row is the header unless
`header="false"`. A large file is capped at 10 rows by 7 columns, and the PDF says so in a short note under the table
(*showing the first 7 and the last 3 of 15 rows*, only for what was cut; the build's warning says how to see more): `rows=all` or
`cols=20` raise the cap, `--csv-rows all` or `pdfmd-options: {csv: {rows: all, cols: 12}}` (also in `pdfmd --setup`) for every table;
`note=off` (`--csv-note off`, `csv: {note: off}`) leaves the note out and `note=full` makes it long again. Cells are Pandoc Markdown (`H~2~O`, `$x^2$`, `\ce{...}`, `[@key]`). A caption is `caption="..."` in the braces or the
line `: Caption {#tbl:id}` after the block. `pdfmd-options: {csv: off}` (or `--no-csv` for a run) leaves every `.csv` div as written, a
plain div with its text, for a document that shows CSV lines as text; `csv: {rows: 30}` as a mapping keeps the tables. This works for every output format. A table whose lines run long gets its
columns sized by content automatically (`--no-auto tablewidth` to stop).

For Pandoc builds and extraction checks, a `file=` outside the document folder
needs folder trust or `--allow-document-limits tool-paths`. The live preview uses
the served project folder and pdfmd's approved asset locations.

Use `&j&` in a pipe-table cell to justify wrapped text. The final line stays
ragged. To justify a whole column, put `{col2.align=j}` below the table or its caption.

Put `{row2.height=1.5cm row2.height-mode=pin}` below a pipe table to keep
its first body row at 1.5 cm. To pin every row to the same height, use
`{height=1.5cm height-mode=pin}`. Add `&grow&` inside any row that should
expand with its content. In LaTeX, HTML and Typst, taller content is clipped.
In LaTeX or Typst, put
`{row2.height=1.5cm row2.height-mode=pin row2.height-shrink=on}`
below the table to fit taller text in that row before clipping. Use
`&no-shrink&` in a cell that should keep its size. The default scale floor is
50 percent, adjustable with `row2.height-shrink-min=65`, for example.

### 4.2 Turn the tables you already have into CSV files

```sh
pdfmd --extract-tables report.md                   # every convertible table -> tables/<name>.csv + a .csv block
pdfmd --extract-tables report.md --dry-run         # show the change, write nothing
pdfmd --extract-tables report.md --table-numbers 2,4-5      # only these tables, by position (1 is the first)
pdfmd --extract-tables report.md --table-numbers 2 --table-names ir-bands   # and name that one
pdfmd --extract-tables report.md --tables-dir data           # another folder
pdfmd --extract-tables report.md --tables-inline             # data inside the block, no files
pdfmd --extract-inline-csv report.md                         # move the data of inline .csv blocks to files too
pdfmd --expand-tables report.md                              # the reverse: every .csv block becomes a pipe table
```

The file is backed up first, and before anything is written Pandoc reads the old and the new document: the tables must
come out the same, or nothing is changed. A table Pandoc cannot write as CSV (a list inside a cell, spanning cells, no
header) stays as it is, with the reason. Names come from the captions, else `table1`, `table2`; in a document in parts
they go to the report's `tables/` folder and an unnamed table is named after its part (`discussion-table1.csv`).
Name one part to do one part: `pdfmd --extract-tables parts/50-discussion.md --table-names ir-bands`.

### 4.3 Keep one table out of it

```markdown
<!-- pdfmd: ignore -->
| a | b |
|---|---|
| 1 | 2 |
: This one stays Markdown
```

The comment goes on the line above a table or `.csv` block, or under its caption. It survives comment stripping.

### 4.4 Wide tables

LaTeX balances a wide pipe table with plain `---` separators to minimise wrapping. Typst, HTML, EPUB, Word and ODT
use the writer's default sizing for equal dashes. Unequal dashes such as `|:--|----------|` express a width
choice when Pandoc's Markdown reader reads the widths. Use `pdfmd-options: {column-widths: keep}` to keep
the widths Pandoc read.

### 4.5 Measured column widths

When character counts misjudge a table's maths, formatting or wide letters, opt in to engine measurements:

```yaml
pdfmd-options:
  column-estimate: measure
```

Build with a LaTeX engine or Typst (`pdfmd report -e typst --verbose`). pdfmd measures the cells and words with
that engine, using the document's fonts and page setup, then balances columns in points. The verbose output says
whether measurements were made or cached and shows the available line width and column padding/gaps.
On Windows, leave room for temporary Typst sources beside the document when
`TEMP` is on another drive. pdfmd removes these files after the build.
Unchanged input reuses the measurements; an extra Pandoc pass is still needed. A failed measurement warns with
its cause and keeps the usual counts. Exports keep counts with a NOTE; `count` remains the default.

The setting is also in `--setup`. With Pandoc 3.8.2 or later a caption can carry `{column-estimate=measure}`
(or `{column-estimate=count}` to override the document). `column-widths: keep`, fixed CSV widths and
`--no-auto tablewidth` still win. See [the reference](reference.md) for the character-based limits.

### 4.6 A pasted NotebookLM table

Copy the whole box, including its corners. pdfmd also reads the box when the paste puts it on one line:

<!-- table example: box -->
```markdown
┌──────────────────┐ │ Results &amp; notes │ ├────┬────┤ │ Mass │ 0.18 │ └────┴────┘
```

The title spans both columns. To save the equivalent pipe table, preview the change with
`pdfmd --fix-tables report.md --dry-run`, then repeat without `--dry-run`.
A closed box with a bare middle rule stays literal and gets a note, including
when a body row is missing its final divider.
A Unicode box over 16 MiB also stays as written by default. To import a larger one, pass
`--read-cap table-box-max-bytes=COUNT` with the needed size in bytes.

---

## 5. Code, images and pieces that are not Markdown

### 5.1 Code blocks

Long lines wrap at the margin in a LaTeX build; line numbers are off unless asked.

```sh
pdfmd lecture --line-numbers          # number every line;  --line-numbers 5: every 5th
pdfmd lecture --no-code-wrap          # let long lines run on
```

Per block: `{.numberLines startFrom=10 step=5}`, `{.noNumberLines}`, `{wrap=false}`. A highlighting theme is Pandoc's
(`--highlight-style=tango`).

### 5.2 Images

```markdown
![A scheme](schemes/rxn.svg){width=8cm}
![From the web](https://example.org/figure.png)
![A drawing](plots/fig.pdf)
```

- an **SVG** in a LaTeX build is converted to a PDF (PNG with resvg) once (rsvg-convert, inkscape, cairosvg, svglib, LibreOffice, Typst or resvg,
  whichever is installed) and kept in the cache; `--no-auto svg` stops it;
- an image from the **web** is fetched once and kept for 7 days (`--no-auto remoteimages`); offline you get one warning and
  Pandoc's description text;
- a **PDF image in an HTML build** (a web page, an EPUB, a PDF through WeasyPrint) becomes an SVG (poppler's
  `pdftocairo`, `mutool`, `pdf2svg` or `inkscape`), so it stays vector; `--no-auto pdfimages` stops it;
- a raw `\includegraphics` also gets `graphicx` in a LaTeX build.

### 5.2b Keep images and the result small

```sh
pdfmd report --max-asset-mb 5 --max-output-mb 20       # warns about the big image, and when the PDF is over 20 MB
pdfmd report --check --max-asset-mb 5                  # only list the images over 5 MB
```

Or once for the document: `pdfmd-options: {max-asset-mb: 5, max-output-mb: 20}`. With `--strict` the warnings fail the
build ([README](reference.md#a-size-budget-for-images-and-output)).

A PDF is also made smaller by default: its last step rewrites it losslessly with object streams (qpdf, pikepdf or mutool,
whichever is installed; about a tenth smaller). `--no-shrink` or `pdfmd-options: {shrink: false}` leaves it as built
([README](reference.md#smaller-pdfs-losslessly-shrink)).

### 5.2a Diagrams as code

````markdown
```{.dot caption="The flow" width=60%}
digraph { sample -> reaction -> product }
```
````

`dot` (Graphviz), `d2` and `mermaid` blocks are drawn when the tool is installed (`brew install graphviz d2`,
`npm install -g @mermaid-js/mermaid-cli`) in the format of the output: PDF for LaTeX, SVG inside an HTML file, PNG in Word.
`--to gfm` links an SVG, but leaves a Mermaid block for GitHub to draw. No tool installed: the block stays as code with
one warning. `caption=`, `width=`, `engine=` (Graphviz), `theme=` (Mermaid), `layout=` (D2); `--no-auto diagrams` stops it
([README](reference.md#diagrams-written-as-code)).

### 5.3 Raw HTML, LaTeX, Typst and Word inside Markdown

Pandoc keeps raw pieces written in the format it writes and silently drops the others. Tell pdfmd which syntaxes take
part in which output family and the foreign ones are carried over:

```yaml
pdfmd-options:
  raw:
    tex:    [tex, html, typst]     # LaTeX builds
    typst:  [typst, html, tex]     # Typst builds
    html:   [html, tex, typst]     # HTML, EPUB, PDF through weasyprint (-e html)
    office: [office, html]         # Word and OpenDocument, PDF through soffice
```

```sh
pdfmd report --raw                          # everything for every family
pdfmd report --raw-for html=tex,typst       # one family, from the command line (repeatable)
pdfmd report --no-raw                       # off for this run
```

- **HTML** is read into the target's own elements: `<img>`, `<table>`, `<b>...</b>`, `<div>` around Markdown, even when
  the opening and the closing tag are separate pieces.
- **LaTeX**: in Word builds, and in HTML and Typst builds that take it, pdfmd's LaTeX route makes `\ce{}`, `\SI{}{}` and
  equations native and draws what is left (tikz, chemfig, a house style's macros) in your preamble as vector pictures
  (needs a `preamble.tex` that loads the packages, a LaTeX engine and poppler's `pdftocairo`).
- **Typst** is drawn by `typst compile` as a cropped vector picture (PDF; SVG for HTML).
- A **LaTeX picture** Pandoc's reader cannot read (`tikzpicture`, `circuitikz`, `pgfpicture`, `forest`, `\chemfig`) is drawn with
  the `standalone` class after your preamble and `header-includes`, for HTML, Typst and flat Markdown (`--to gfm`) builds;
  one that does not compile is reported with LaTeX's first error and left out.
- A syntax a family does not list is dropped, its own included; a family not mentioned is left to Pandoc. `raw: all`,
  a list, or a mapping with a `default:` key are accepted.

More in the README: [HTML, LaTeX, Typst and Word pieces inside Markdown](reference.md#html-latex-typst-and-word-pieces-inside-markdown).

---

## 6. Other inputs

```sh
pdfmd paper.tex                 # a LaTeX engine directly: reruns until references settle, bibtex/biber, no clutter (--keep-aux keeps)
pdfmd minutes.docx              # Word, PowerPoint, Excel, ODF to PDF: converted directly by LibreOffice
pdfmd minutes.docx -o out.html  # Word (.docx, .docm, .doc), .odt, .ott and .rtf to any other format (html, epub, md, tex, typ...): via Pandoc
pdfmd analysis.qmd              # handed to Quarto, so code chunks run
pdfmd page.html                 # WeasyPrint, or a browser if the page runs scripts: no Pandoc, the page's own CSS is kept
pdfmd note.typ                  # Typst itself: the page setup in the file is kept
pdfmd notes.rst                 # anything Pandoc reads (give the extension)
pdfmd notes.txt                 # plain text; --text-to-markdown guesses headings, lists and tables
```

A finished `.typ` or `.html` keeps its own typesetting settings. The resulting PDF is shrunk unless disabled.
`pdfmd page.html --apply-defaults` gives it the title, author, language, font, paper and margins of its `metadata.yaml`
ahead of its own settings (also in `--setup`). `--no-auto typstdirect htmldirect` is the old route through Pandoc.

### 6.1 A PDF back to Markdown

```sh
pdfmd paper.pdf                         # -> paper.md: the text layer in reading order, OCR for scanned pages
pdfmd scan.pdf --lang eng+rus --ocr tesseract --export-images
pdfmd paper.pdf --to txt                # plain text
pdfmd --install batchocr                # the reader, once; then Tesseract and Poppler for scanned pages
pdfmd --install ocr:rus,kaz             # OCR languages into pdfmd's own folder, no admin rights
```

A PDF that carries its own pdfmd source is restored instead ([8](#8-the-pdf-that-carries-its-source)); `--extract`
reads its pages anyway.

---

## 7. Other outputs

### 7.1 Word and OpenDocument that follow the PDF's page setup

```sh
pdfmd report -o report.docx             # papersize, margins, fonts, line spacing from the front matter
pdfmd report -o report.odt
pdfmd report.md --check-docx            # what becomes native, what is drawn as a picture, what is left out
pdfmd --init-reference                  # reference.docx with pdfmd's look, to restyle in Word (also odt, pptx)
```

A finished PDF can be cut to its ink: `pdfmd --crop figure.pdf` writes `figure-crop.pdf` (README, "Crop a PDF to what it draws").

```yaml
pdfmd-options:
  office:
    reference-doc: ../templates/house.dotx     # your template; pdfmd then changes only what is named here
    papersize: a4
    fonts: exact                               # keep STIX Two Text and friends as named (otherwise mapped to Times New Roman ...)
    style: plain                               # no pdfmd look
    styles: {Heading1: LRH1, BodyText: LRNormal}
    latex: auto                                # auto (Word default), images (draw everything), off
```

LaTeX in a Word build: `\ce`, `\si`, `\SI`, `\num`, equations, `\ref`/`\cref` numbers (from a PDF build's `.aux`), tikz and
chemfig as pictures. An `office.lua` profile can read the selected kit's package options and LaTeX lines, followed
by the text of any discovered preamble files. The README has the details.

### 7.2 A PDF that LibreOffice opens as an editable document

```sh
pdfmd report --hybrid                   # the PDF carries report.md as Original.odt; LibreOffice opens it as that document
pdfmd report --hybrid --attach-source   # ... and the Markdown source as well
```

The `.odt` is the Word route's rendering of the same Markdown, so what you edit in LibreOffice is the same document in
a different layout engine. `pdfmd-options: {hybrid: true}` or `--setup` makes it the default.

### 7.3 HTML

```sh
pdfmd lecture -o lecture.html --self-contained
```

```yaml
pdfmd-options:
  html: {self-contained: true, css: style.css, math: mathjax}      # math: mathml (default), mathjax, katex, webtex
  odt: {engine: auto}    # Pandoc if LibreOffice is missing. A failed build or conversion stops.
```

### 7.4 Typst and slides

```sh
pdfmd lecture -t typst -o lecture.typ ; typst compile lecture.typ
pdfmd slides -p --slide-level 2          # Beamer; level 2 headings start slides
```

Set `pdfmd-options: {presentation: true}` in the front matter, a metadata file or the kit mode's metadata
to build slides with just `pdfmd slides`. Use `options: {presentation: true}` in a folder's `.pdfmd/config.yaml`
or the global config (also available in `--setup`). Use `--no-presentation` to build an ordinary document for one run.

Speaker notes (`::: notes` under a slide) are left out of the PDF; `pdfmd-options: {slide-notes: show}` puts a notes page after
each slide, `only` gives the notes pages alone for printing (presentation mode with a LaTeX engine; the README's "Slides" has an example).

### 7.5 Plain Markdown that any viewer shows

```sh
pdfmd report --to gfm                 # report.gfm.md: title, numbers, captions, citations, tables, all in plain Markdown
pdfmd report --to gfm --gfm-scripts ascii -o report.txt.md      # H_2O, x^2, CO_3^(2-) for a viewer with no Unicode scripts
pdfmd report -o report.gfm.md        # the name alone asks for it (a plain -o report.md is Pandoc's Markdown)
pdfmd report --to gfm+raw             # Pandoc's own gfm writer (HTML left in) instead
```

`::: {.csv}` tables, included files, parts, raw HTML and LaTeX (`<b>x</b>`, `\textbf{x}`), citations and the
bibliography are all processed; a Typst piece or a PDF figure becomes an SVG in `report.gfm_files/`. The output sits beside
the source under another name; a Markdown writer never replaces its own source (`pdfmd doc.md --to markdown` stops with an
error unless `-o` names another file). Settings: `pdfmd-options: {gfm: {scripts: unicode, math: dollars, title: true}}`.

`--keep-source` ends the file with its whole source in an HTML comment, `--restore FILE.md` writes it back, so the flat
copy can go to a reader and the original is not lost: `pdfmd report --to gfm --keep-source`, then `pdfmd --restore
report.gfm.md` makes `report.gfm.restored/` with `report.md`, the parts, the CSV data, the preamble and the `.tex` files they
`\input` (the pictures with `--bundle`; details in the README).

The same build as text, for an e-mail, a chat or a terminal: `pdfmd report --to txt` (or `-o report.txt`) writes the title
and headings underlined, `Table 1. caption` above a table, `[Figure 1. caption]` for a figure, `words <https://link>` for a
link, and Unicode `H₂O`; `--columns=100` changes the wrapping. `--to plain` is Pandoc's own plain writer (no title, no
links).

And with not a byte above 127 (a terminal, an old mail gateway): `pdfmd report --to ascii` writes `report.ascii.txt`
(`Cafe`, `"quotes"`, `H_2O`, `x^2`, `5 degC`, `alpha`, `Privet`); `--to ascii:gfm` does it for flat Markdown, and
`-o report.ascii.txt` asks for the same by its name (so do `.ascii.gfm.md`, `.ascii.md`, `.ascii.rst`, `.ascii.org`, `.ascii.adoc`). A character nothing can spell is named in a `WARN` and written as `?`;
`--ascii-missing escape` writes `\u65e5`, `drop` nothing, `fail` stops before writing. `pdfmd --install translit` adds
Chinese and the other scripts.

---

## 8. The PDF that carries its source

```sh
pdfmd report --attach-source          # source, referenced data and LaTeX inputs go into report.pdf
pdfmd report --bundle                 # also attach the original referenced image files
pdfmd report --bundle all             # ... the whole folder except output and housekeeping
pdfmd --restore report.pdf --list     # what the PDF carries and what a rebuild needs; writes nothing
pdfmd --restore report.pdf            # report.restored/ with the layout back: report.md, metadata/, parts/, tables/ ...
pdfmd --restore report.pdf -o ~/work/again
```

```yaml
pdfmd-options:
  attach-source: true
  strip-comments: false               # a full copy: comments and the YAML files' own text come back byte for byte
  attach-bibliography: used           # or all
  bundle: true                        # or all; bundle-max-mb: 100
  bundle-packages: true               # your own LaTeX packages too
```

What the attachment is: the assembled Markdown with metadata, preamble, filters, the cited bibliography entries and CSL
folded in, a manifest of the original layout, and the build history file when present. A plain attachment also
carries referenced data and LaTeX inputs, including CSV data, `\input` files and listings. Restore can recover
images drawn in the PDF itself (a JPEG byte for byte, others as the same pixels, an SVG or PDF figure as a vector
PDF). Use `--bundle` to carry the original image files as well.

- **Comments.** A plain attachment strips comments by default. An explicit PDF bundle keeps comments and excerpt
  records. Use `--strip-comments` when you want to bundle files without those comments or records.
  `strip-comments: false`, or a per-kind setting
  (`[preamble, bibliography]`, `{markdown: false}`, `--keep-comments-in metadata`) keeps them; with the `metadata`
  kind kept the restored YAML files and front matter are the original text.
- **Safety.** `--restore` refuses a symbolic link as the destination folder. It also refuses any path that resolves
  outside the destination or would overwrite an existing file. Read restored Lua filters before building.
- **A report for a lab course:** put `attach-source: true` and `strip-comments: false` in the shared `metadata.yaml`;
  every PDF is then also a complete, editable copy of the report minus the photographs.

---

## 9. History, backups and build notes

### 9.1 Backups on every build

```sh
pdfmd report --backup                          # a copy in .backups/ after each successful build (skipped if unchanged)
pdfmd report --backup-format dashed            # report.md.bak.20261009-151826 (typed is the default: report.20261009-151826.md.bak; compact, dashed, stem, suffix, short, or a template)
pdfmd --init-backups report.md                 # backups + a history file for this document
pdfmd --init-backups --global --backup-folder ~/backups/reports
pdfmd --init-backups report.md --global        # for every document
```

```yaml
pdfmd-options:
  backup: {dir: .backups, format: dashed, keep: 30}
```

Set a shared backup folder in `--setup` or the user config. A document or
folder setting can choose a destination inside the document folder or a
user-configured backup folder. Review the folder before trusting it to choose
another destination. The smallest configured global count applies to each
of `backup.keep` and `backup.pdfs`. A `backup-retention-pruned` note identifies
the setting to raise if the smaller count caused extra pruning.

### 9.2 Look back, compare, restore

```sh
pdfmd --history report.md              # backups (any folder, any naming), git commits, recorded compiles: newest first
pdfmd --history report.md --history-all
pdfmd --history-diff 3 report.md       # what differs from version 3 (number, timestamp start, file name, commit, latest, previous)
pdfmd --history-restore previous report.md        # backs the file up first, keeps the build notes, adds a "Restored" entry
pdfmd --history-restore 20261003 report.md --dry-run
```

In a terminal `--history` is navigable: a number shows what differs, `d 3` the diff, `r 3` restores.

### 9.3 Build notes: in the document or in a file

```sh
pdfmd report --stamp                         # a BUILD NOTES comment at the end of the .md
pdfmd report --stamp --stamp-mode history    # ... with the list of past compiles
pdfmd report --stamp-packages nulabreport    # name a LaTeX package's version
pdfmd report --stamp-store file              # the compile goes to .backups/report.hst; the document is not edited
pdfmd report@60 --stamp-partial              # a draft build of one part is listed there too (parts built, parts changed)
pdfmd --history-to-file report.md            # move the whole pdfmd BUILD NOTES block into the .hst file
pdfmd --history-to-notes report.md           # and back
pdfmd --merge-history a.hst b.hst -o all.hst # join two history files, every entry once
```

A document may carry several BUILD NOTES blocks (yours, an AI agent's): pdfmd writes only into the one that holds its own
lines, and a line `pdfmd: ignore` in a block keeps it out. Every PDF also gets two hidden Info keys
(`PdfmdVersions`, `PdfmdBuildDate`; `--no-stamp-pdf-metadata` turns that off).

---

## 10. Fonts, scripts and emoji

### 10.1 A paper in several scripts

```sh
pdfmd paper                         # -v says which font each script got
pdfmd --check-fonts paper.md        # what would be used, and which characters no installed font draws
pdfmd --install fonts:cjk-sc,arabic # fetch a missing font (no admin rights); fonts:core, fonts:all
pdfmd --install emoji               # colour emoji pictures where no system font has them
```

Set `lang: ja` (or `zh`, `ko`) so Han characters get the right flavour. Choose what happens to a character the main
font lacks. `--fallback word` (the default) sets the whole word in another font. Choose `char` for just those
characters, `document` to use the font that draws most of the document as the main font, or `box`, `off` or
`error`. Use `--missing warn|box|error` for characters no font draws.
Per document: `pdfmd-options: {fallback: word}`.

### 10.2 Choose fonts

```yaml
mainfont: "STIX Two Text"
monofont: "Monaspace Neon"
mathfont: "STIX Two Math"
fontsize: 12pt
```

STIX Two Text and Monaspace Neon are the defaults when installed (falling back to JetBrains Mono with a note, or
Menlo with a warning, and to a serif that has the letters when the document is mostly in a script STIX Two Text
lacks). On Typst, `monofont` (or the default) is passed as `codefont` unless the document sets `codefont:` itself;
an older Pandoc (3.1.3) ignores `codefont`. When `typst fonts` cannot see STIX Two Text, the Typst PDF route uses
bundled Libertinus Serif. Set `TYPST_FONT_PATHS` or run `pdfmd --install fonts` for STIX. `-f FONT` sets a font to
fall back to.

### 10.3 Transliteration for names

```sh
pdfmd --translit greek,hangul tyche      # finds Τύχη.md
PDFMD_TRANSLIT=all pdfmd mingyun         # finds 命運.md (pdfmd --install translit for Chinese and the rest)
pdfmd --translit list                    # what is ready
```

### 10.4 Find a document by a name in another script

Cyrillic (Russian, Ukrainian, Belarusian, Kazakh) is always understood: `pdfmd glyukoza` opens `Глюкоза.md`. The
same spelling rules find a section by its heading (`pdfmd 'notes#tyche'`). To make packs permanent put
`translit: [greek, hangul]` in the config file.

---

## 11. Finishing a PDF

The bookmark, header, footer, link attachment and metadata options below are opt-in operations on the finished
PDF using pypdf. `--paper` sets the page size during the build.

```sh
pdfmd report --bookmarks                       # bookmarks from the headings, if the engine made none
pdfmd report --header "{title},,{date}" --footer ",Page {page} of {pages},{header}"
pdfmd report --attach-links                    # the local files the text links to travel inside the PDF
pdfmd report --pdf-title "Kinetics" --pdf-author "A. Writer" --pdf-keywords "rate, order" --pdf-subject "Lab 3"
pdfmd report --paper letter                    # build on Letter-sized pages
```

A template is `left,middle,right`; `{page} {pages} {header} {date} {title}` are filled per page; `\,` is a literal comma.

---

## 12. Speed

### 12.1 Faster rebuilds

```sh
pdfmd report --cache                  # keep LaTeX's .aux between builds: an unchanged document is typeset once, not 2-3 times
pdfmd report --cache-plots            # also nulabreport's plots as PDFs (nulabreport >= 1.26.0, LuaLaTeX)
pdfmd report --cache-location document          # keep the cache beside the document (.cache/pdfmd)
pdfmd report --no-cache               # off for one build
pdfmd report --clear-cache            # delete this document's cache;  pdfmd --clear-cache: all of it
pdfmd --cache-info                    # the cache's parts and their sizes, and what is stale (its document is gone)
pdfmd --clear-cache stale             # or builds (the build records), documents (every document's cache), all
```

`pdfmd --doctor` notes a cache larger than `cache.max-mb` (config `options: {cache: {max-mb: 1000}}`, the default; 0 never).

It never skips a build. With the cache a part built alone (`report#methods`) shows the real numbers of the parts left
out, exact where the scan of 3.3 is approximate. Per document: `pdfmd-options: {cache: {aux: true, plots: true, location: document}}`.

### 12.2 Parallel and watching

```sh
pdfmd notes -b -j 8        # eight workers
pdfmd report -w            # rebuild on every save
```

---

## 13. The tools around it

### 13.1 A small editor in the terminal (alpha)

```sh
pdfmd --install tui         # once: prompt_toolkit
pdfmd --edit lecture        # Ctrl-S save, Ctrl-B save and build, Ctrl-P open the PDF, Ctrl-W find, Ctrl-G line, Ctrl-X exit, F1 keys
pdfmd --edit lecture -e lualatex       # options given beside it are used for the build
```

### 13.2 VS Code

```sh
pdfmd --init-vscode         # .vscode/tasks.json: build, build and open, watch, check, extract tables (Cmd/Ctrl+Shift+B)
```

The `vscode/` folder of the repository is an extension over the same command line (build, build as ..., extract tables,
history, restore source of a PDF); see its README.

### 13.3 Tab completion

```sh
pdfmd --completion zsh > ~/.zfunc/_pdfmd        # bash and fish too; generated from the real command line
```

### 13.4 Install what is missing

```sh
pdfmd --doctor                       # one report: tools, fonts, OCR, config, cache, and the command that fixes each gap
pdfmd --install full                 # Pandoc, Typst and the default fonts, no admin rights
pdfmd --install pandoc               # choose one target, e.g. pandoc, typst, math, emoji, fonts, translit, ocr, batchocr or tui
pdfmd --install pikepdf --pikepdf-dir tools --dry-run  # preview pip for lossless shrinking
pdfmd --install mutool --dry-run     # preview the system command for MuPDF tools
pdfmd --uninstall fonts:NAME         # or ocr:LANG
```

No Pandoc at all? pdfmd falls back to a built-in renderer (the vendored inkmd); `pdfmd --install math` and `emoji` make it better.
An old Pandoc (3.1.3 or later) works; pdfmd says once what it does without.

### 13.5 Your own defaults

```sh
pdfmd --setup               # a numbered menu: every default pdfmd has, with its choices; o: what is not there and why
pdfmd --setup fancy         # the full-screen version (pdfmd --install tui)
pdfmd --setup pdf-engine=xelatex papersize=a4   # the same without the menu; pdf-engine= puts the default back
pdfmd --setup . fallback=char                   # for this folder alone
pdfmd --disabled --history  # use a feature switched off in setup (d) for one run
pdfmd --init-config         # a commented ~/.config/pdfmd/config.yaml
pdfmd --show-config         # where it is and what it sets
```

The config file's `options:` block takes the same keys as a document's `pdfmd-options:` and applies to every document, below
what the document or its metadata files say. `PDFMD_CONFIG=other.yaml` uses another user file.
An empty or unset `PDFMD_CONFIG` uses the usual user file.

### 13.6 From Python

```python
import pdfmd

pdfmd.convert_file("report.md", "docx")                         # -> Path("report.docx")
pdfmd.convert_file("report.md", "pdf", "out/report.pdf", extra_args=["--engine", "typst"])
html = pdfmd.convert_text("# Hi\n\nSome *text*.\n", "html")     # a str; bytes for pdf/docx/odt/pptx/epub
```

Each call runs the command-line tool, so a document builds exactly as `pdfmd` would build it; a failure raises
`pdfmd.PdfmdError`.

---

## 14. When something looks wrong

1. **`pdfmd doc -v`.** It prints every automatic decision with its reason and the exact Pandoc command. A PDF that does
   not look like the Markdown suggests is very often one of these decisions (a discovered metadata file, an auto-added
   preamble, the table-width filter).
2. **`pdfmd doc --no-auto`** switches every automatic behaviour off: close to plain Pandoc. If that fixes it, narrow it
   down: `--no-auto margin`, `--no-auto tablewidth` ...
3. **`pdfmd doc --debug`** prints the full output of every engine that failed, even one a later engine recovered from.
4. **`pdfmd --doctor`** says what is missing and how to install it; **`--doctor --deep`** also builds a small page with
   every installed engine, to find one that is installed but cannot make a PDF (a missing LaTeX package, a broken font).
5. **`pdfmd doc --stop-at tex`** (or `--assemble-only`) shows what is handed to the engine.
6. **`pdfmd --clear-cache`** starts over.
7. **`pdfmd doc --check`** reads the source without building and lists a missing image, a link or `#anchor` to nowhere,
   a duplicate `{#id}`, a `@fig:x` or `\ref{x}` nothing defines, a citation the bibliography lacks, a skipped heading
   level, a fence or `<!--` that is never closed ([README](reference.md#check-a-document-before-you-build-it)).
8. **A table or section will not be found?** `pdfmd doc --list-parts`.
9. **Which engine built it?** The closing line names it: `OK    doc.md  (typst; lualatex failed)` means LaTeX failed
   and Typst made the file. `pdfmd doc --strict` turns that, and any other warning (an image or citation that was not
   found, an undefined reference), into a failed build with exit code 1, for a script or CI; the output is kept.
   Use `--exit-degraded` for exit 3 when the build succeeded using a fallback engine or substitute font.
10. **A build changed after an update?** `pdfmd --history doc.md` and `--history-diff` compare the source; the
   CHANGELOG lists what each version changed.

| Symptom | Likely cause | Try |
|---|---|---|
| a raw `<img>` or `\ce` vanished | the output family does not take that syntax | `--raw` ([5.3](#53-raw-html-latex-typst-and-word-inside-markdown)) |
| a PDF figure missing from HTML | no `pdftocairo`/`mutool`/`pdf2svg`/`inkscape` | install poppler |
| `??` in a part built alone | a label the scan cannot count (the document's own macro), `\pageref`, or `--seed-labels off` | `--cache`, then one full build; `--seed-labels draft` |
| `--extract-tables` refuses | Pandoc would read the tables differently after the change | read the reason it prints; `<!-- pdfmd: ignore -->` that table |
| boxes instead of letters | no installed font draws them | `pdfmd --check-fonts doc.md`, `pdfmd --install fonts` |
| `H~2~O` or `x^2^` printed as typed | the chosen reader may lack the subscript or superscript extension. A plain file can use GFM, but features such as citations can select Pandoc Markdown and explicit reader settings override detection | check the reader with `--verbose`, or select Pandoc Markdown with `--from markdown` or `pdfmd-options: {reader: markdown}` |
| `! Undefined control sequence` and a LaTeX line number nobody has | LaTeX numbers its own generated file | the warning under it says `near line N of doc.md` |
| a figure, link or citation is missing in the PDF | the file name, `#anchor` or key does not match | `pdfmd doc --check` names the line |
| LaTeX fails, Typst output differs | the engine chain continued (the closing line names the failure). With `auto`, a failure classed as an engine problem can fall through. An unpinned build with no PDF yet or no known previous engine can also fall through after a document error | `-v`, `--debug`, `--strict`, `--engine-fallback missing`, or pin the engine |
| LaTeX fails and the build stops, the old PDF kept | With `engine-fallback auto`, an existing PDF and a known previous engine or pinned engine make a recognised document error stop the chain | fix the line it names, or use `--engine-fallback on` to allow another engine |

---

## 15. Option reference by task

| I want to ... | Options |
|---|---|
| choose the output | `-o FILE`, `-t FORMAT`, `-d`, `--self-contained`, `-p` (slides), `--open`, `--paper SIZE` |
| choose the engine | `-e ENGINE\|FAMILY`, `pdfmd-options.pdf-engine` |
| build many files | `-b`, `-r`, `-i`, `--exclude-unnumbered`, `--recursive`, `-j`, `--section`, `--split`, `--list-parts` |
| stop part-way | `--stop-at markdown\|tex`, `--assemble-only`, `--embed-metadata`, `--unpack`, `--slim` |
| carry the source | `--attach-source`, `--bundle`, `--bundle-packages`, `--restore`, `--list`, `--strip-comments`, `--keep-comments`, `--strip-comments-in`, `--keep-comments-in`, `--attach-bibliography` |
| editable PDF | `--hybrid` |
| tables | `--extract-tables`, `--expand-tables`, `--extract-inline-csv`, `--table-numbers`, `--table-names`, `--tables-dir`, `--tables-inline`, `--dry-run` |
| code | `--line-numbers`, `--no-code-wrap` |
| raw pieces | `--raw`, `--no-raw`, `--raw-for` |
| history | `--history`, `--history-all`, `--history-diff`, `--history-restore`, `--no-restored-note`, `--init-backups`, `--backup-folder`, `--global`, `--stamp`, `--stamp-mode`, `--stamp-store`, `--stamp-partial`, `--no-stamp-partial`, `--history-to-file`, `--history-to-notes`, `--merge-history`, `--backup`, `--backup-format` |
| fonts and scripts | `-f`, `--fallback`, `--missing`, `--check-fonts`, `--translit`, `--emoji-fallback` |
| PDF finishing | `--bookmarks`, `--header`, `--footer`, `--attach-links`, `--shrink`, `--no-shrink`, `--pdf-title`, `--pdf-author`, `--pdf-subject`, `--pdf-keywords` |
| cache | `--cache`, `--cache-location`, `--cache-plots`, `--no-cache`, `--clear-cache`, `--cache-info` |
| Word / direct builds | `--check-docx`, `--init-reference`, `--apply-defaults` |
| review missing tools before installing | `--doctor --json` lists advice. `--doctor --fix` runs built-in installers without prompting. |
| check the source | `--check`, `--explain CODE`, `--check-ignore`, `--strict`, `--max-asset-mb`, `--max-output-mb` |
| a new document | `--init` |
| crop a PDF to its ink, pictures | `--crop`, `--crop-pad`, `--crop-ignore-bottom`, `--crop-page`, `--page-numbers`, `--to png`, `--to jpg`, `--to tiff`, `--to eps`, `--to ps`, `--to svg`, `--to webp`, `--image-dpi`, `--image-quality`, `--image-background` |
| tools | `--edit`, `--init-vscode`, `--completion`, `--setup`, `--init-config`, `--show-config`, `--install`, `--uninstall`, `--doctor` (`--deep`), `--check-dependencies`, `--trust`, `--untrust`, `--trust-file`, `--trust-lua` |
| debugging | `-v`, `--debug`, `--no-auto`, `--full-paths`, `--keep-aux` |

`pdfmd --help all` is the authoritative list; `pdfmd --help TOPIC` shows one group of it.
