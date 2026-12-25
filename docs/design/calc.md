# Design: the calculator and `\md{}` (draft 1, public-safe body)
True as of pdfmd 3.35.88 (2026-12-23, the open work in section 6 checked against the code).
True as of pdfmd 3.35.56 (2026-12-14, verify sweep: the 3gb and 3eg/D93 reproductions no longer fail on main).
True as of pdfmd 3.35.62 (2026-12-14, calculator updates).
Marks: [exists] found in the checkout by that script; [docs] documented (README "Calculations inside the text", docs/reference.md "Inline calculator", the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3bw, 3ci (3cg-3cs), 3cu, 3cw, 3da (memory note), 3dc, 3eg + D93, 3ez (`.calc` kind), D96/D97 (hide), N146 (`&command&` collision).

## 1. Current truth (one screen)
- The calculator is a Pandoc Lua filter (`lib/pdfmd_lua/calc.lua`) with its OWN small expression parser. It never calls `load`, a shell or R/Python, so nothing in a document is executed: no trust prompt, safe for untrusted files. [exists]
- Forms: the span `` `expr`{=} ``; `{ans}` (the result placeholder; `{ans:4sf}`, `{ans:2dp}` formats); names and assignments (`A = 4 - 2`, `A <- 4 - 2`, constants); a `::: calc` div (every line with `{ans}` is a calculation); statement blocks (```` ```{=calc} ````, ```` ```{=} ````, `::: {.calc .hide}`); calc tables. [docs]
- Names keep their FULL value and the digits they were defined with; scope is the whole document in reading order; later definitions below a use are allowed (spreadsheet-style); cycles WARN, and so does an assignment line
  that redefines a name (`calc-redefine`); other redefinitions are silent in a build and listed by `--check`. `{subs}` prints the expression with values substituted. [docs]
- Typesetting is a separate, OFF-by-default mode (`calc.typeset: inline|display`): the printed line becomes real maths (Pandoc math nodes, so every writer with maths gets it). [docs]
- `\md{...}` and `\begin{md}` parse Markdown inside raw LaTeX (citations, emphasis, maths, cross-references) before citeproc runs. [docs]
- Every number is a setting: `calc.digits`, `round`, `space`, `align`, `noindent`, `subs`, `exp`, `shorten`, `arrow`, `constants`, `export`, `enabled`, `typeset`, `typeset-upright`, `typeset-italic`. [exists: registry]

## 2. How the calculator reads a document
- Evaluation is a pass over the Pandoc AST: a `Code` immediately followed by a `Str` starting `{=}` (Pandoc does NOT parse `{=}` as an attribute; measured), so it is found on the AST, never by text search; code blocks and other code spans are safe.
- `::: calc` div: the text after the last `{ans}` is free text; several `{ans}` per line repeat the value in another format or start a new expression (`so round(n) = {ans:0dp}`); `{=3sf}` raw-inline formats; a line with no `{ans}` prints as written BY DESIGN (a constant assignment line is the one kind that also stores a name, item 3 under "Templates, aggregates and constant
  lines" below).
- Statement blocks: ```` ```{=calc} ```` is a native RawBlock; ```` ```{=} ```` is read by Pandoc as a paragraph with a code span, so calc re-reads the lines from the input files and matches them by text (stdin = WARN); trailing `#` comments allowed. A block of constants prints nothing.
- `calc.constants: file.csv` (columns name,value[,digits[,note]]) loads names first and carries through attach-source / keep-source / embed-metadata. `calc.export` writes the values back for other tools.
- Grammar: numbers, `+ - * / ^ **`, `% %% // %/%` (floored remainder/division), parentheses, `|x|`, Unicode `× · ÷ −`, `100%` as a label, the constants `pi`, `deg` and `Inf` (there is NO constant `e`: write `exp(1)`); functions: trig (radians by default; `sind/cosd/tand` and `asind/...`), `ln log exp sqrt abs round min max`, the statistics `sum mean median ss var stdev sd sem rsd ci gstat gcrit` (built; lib/pdfmd_lua/calc.lua), `qt pt qnorm pnorm` (AS241; `qt` by incomplete beta + bisection, checked against SciPy and R to about 1e-12; the source states about 3e-11 for `qt` near p = 1e-12). Reserved names: the maths functions and `Inf`; the statistics names are SOFT (a document may also use `mean = 2.5` as a variable beside `mean(a, b)`). `round` defaults to half-to-EVEN (R and Python), `half away` optional. [entry]
- Output: R-style 7 significant digits by default; `calc.digits` (`4sf`, `2dp`) per document; a name remembers the digits it was defined with; integer digits are never dropped (1049 at 3sf stays 1049).
- Failure: a span that cannot be evaluated keeps its code, the `{=}` marker is dropped and ONE WARN names the span; never silent.
- Partial builds (`doc#section`, `@10,40`): names of the parts left out are seeded so the numbers match the full build. The fix for NON-ADJACENT parts (D93: the skipped parts' calc statements enter the real build as hidden `::: {.calc .hide}` content at their real position, covering every form that defines names) is BUILT (3.33.297 replays the skipped definitions in document order; checked on 3.35.56 with `report#20+40`, `#20`, `#40` and `doc#procedure+discussion` over a `x = 2` part, a ```` ```{=calc} ```` `x = 3` part and two prose parts: every selection prints the full build's numbers, and `tests/test_calc.py` replays each definition form). `::: {.calc .hide}` prints nothing, `{ans}` lines included, and its names stay defined; per-part front matter defines nothing in a full build, so it is not part of that fix. The scaffold scan marker is separated from preceding prose even without a final newline.

### Templates, aggregates and constant lines

1. Built in `lib/pdfmd_calc/each.py`. The attribute form of `.calc-each` expands one calc div per CSV row before Pandoc, including the seed and name-check passes. `--expand-calc FILE` prints that source. `where="column=value"` tests a trimmed cell, `skip="value"` excludes rows containing that exact cell, and `map="alias=column,..."` aliases placeholders. The Python counterpart of csv_table.lua guesses delimiters. Decimal padding uses the full column. The expansion records template lines for warnings and checks. See the README for the grammar.
2. Built in calc.lua. A whole aggregate argument `ppm1..ppm9` expands to the names in order after registration. Lookup and `--check` stop at the first gap. `ss` sums squared deviations and remains available as a variable. `{exp}` or `calc.exp` (off by default) shows names then values. `{subs}` expands aggregates with numbers, retaining the previous substitution and warning (`calc-aggregate`) when adding working to an existing call. `calc.shorten` defaults on: the first two terms, an ellipsis and the last term are used only if shorter; reports can set it off. The evaluator always gets the full list.
3. Built in calc.lua (`assignment_line`). A line of a `::: calc` div with no `{ans}` that is `NAME = EXPRESSION UNIT` or `NAME <- EXPRESSION UNIT` stores the name; `=` prints the line as written (no second `= value`), `<-` prints nothing (the quiet form; with `= {ans}` it prints as before). The expression is the longest run of whitespace-separated words that parses, the rest must start with a letter or a non-ASCII character and stays text; an `=` line must start with a digit, a point, a sign or a parenthesis so prose stays prose (`Result = good`); a line with a `{=}` span, a marker or formatting inside the expression (`2*3 + 4*5` read as emphasis) is not touched; a line that cannot be evaluated gives `calc-line` and stays as written. Statements blocks and hidden divs keep their own rule (unit after `#`). The bare `x = expr` printing `= value` was REJECTED. The printed `<-` is U+2190 in every writer; `calc.arrow: false` keeps the typed `<-`. The default is ON again (3.35.61, D291); it was OFF in 3.35.54-3.35.60 because the text face of STIX Two has no U+2190 and pdfmd rebuilt the whole PDF in another font, with a WARN; typeset maths always drew `\leftarrow`. Built 3.35.60: the arrow (and any other glyph a filter writes that the text font lacks) is planned as a per-character font (3.35.62, D292: the document's math font first, its `mathfont:` or the partner of its main font in `MATH_COMPANIONS`, then the ranked symbol list; STIX Two Math for U+2190 in a STIX Two Text document), so the document's font stays (`extra_fallback_codes`, `pdfmd_calc.filter_characters`; LuaLaTeX and XeLaTeX; Typst, WeasyPrint and pdfLaTeX never rebuilt: Typst and WeasyPrint take STIX Two Math from the same plan, and without it fall back silently to Libertinus Serif and DejaVu Sans). Not built: a fallback for pdfLaTeX (it draws the arrow with Latin Modern's own glyph, silently). Redefinition (3.35.55): an assignment line that gives a name another value than the nearest definition above it (any earlier span, `{ans}` line or assignment line of the document or of an earlier part seeded into a part built alone; the constants file is a default and is not counted) is the build WARN `calc-redefine` (`--mute`able, reported by `--json`); it compares the numbers, falls back to the expression text when the earlier one cannot be evaluated, and does not compare units (they are text). The line still stores and prints as before; a `{=}` span, an `{ans}` line and a `{=calc}` block that redefine stay silent in a build (only `--check` notes them, `calc-redefined`).

## 3. Typeset mode (3.32.14-17) [docs]
- OFF by default (it changes every calc document). The author's reading of "before Pandoc": calc.lua already runs inside Pandoc, so it emits Pandoc math nodes, not raw LaTeX: LaTeX, Typst, Word (OMML), HTML (KaTeX/MathML) all draw it.
- Line split: a label prefix stays text; names up to the last `{ans}` become maths; the unit suffix stays text, joined by U+00A0; "break before `=`" chunks so TeX can break after a relation. `inline` or `display` (one centred block per line, label and unit inside as `\text`; a display formula does not wrap).
- Style defaults: `*` -> `\cdot`; a name splits at every `_` (`V_el` -> V_{el}; one-letter piece italic, longer upright); trailing digits of a base become subscripts; Greek names -> Greek letters; multi-letter bases `\mathrm`; e-notation `\times10^{}`; division stays `a/b` (no `\frac`; a length past which it stacked would be a setting,
  and none is planned).
- Overrides: lists `typeset-upright` / `typeset-italic` of PIECES (letters of a name or one word after `_`; digits never styled; a piece in both lists is an error) and per-line markers `{upright:s,V}` / `{italic:el,DNA}` (they win over the lists and are removed from the output).
- Known limits (README "Known limitations"): Greek names cannot be styled upright (why: "Upright or italic Greek names" under "Open work"). Since 3.35.56 a `{upright: ...}` / `{italic: ...}` marker or a `typeset-upright` / `typeset-italic` list that names a Greek piece (`alpha`, `Omega`, the names of the Greek table in calc.lua) gives the build WARN `calc-greek-style` (once per marker or list, `--mute`able, in the build record) when the build typesets (`calc.typeset` on and a writer with maths; otherwise no style has any effect), and the other pieces of the same marker still apply; a marker styles every occurrence of its piece in that line; spaces around the comma-separated pieces are allowed (a mark inside a name is under "Open work").

## 4. `\md{...}` (3.32.0; lib/pdfmd_lua/md_macro.lua; tests/test_md_macro.py) [exists]
- The filter scans raw TeX (`RawInline`/`RawBlock`) for balanced `\md{...}` (a backslash escapes the next character; `%` and `#` are Markdown, not TeX comment/parameter) and `\begin{md}…\end{md}`; the argument is parsed with `pandoc.read` (Markdown), so citations, cross-references and maths stay in ONE AST. It runs BEFORE pandoc-crossref and `--citeproc` (first of pdfmd's filters).
- Works at any depth (`\textbf{\md{x}}`, `\caption{\md{…}}`), inside a whole raw `tabular` (the raw block becomes a Plain of the pieces for the TeX writers), and `\begin{md}` makes real blocks for every writer. Several paragraphs in an inline `\md{}` are joined by a LineBreak.
- Setting `md-macro: on|off` (default on); loaded only when a source has `\md{` or `\begin{md}`; a document that defines `\md` itself keeps it (Pandoc applies the document's own `\newcommand`, so the filter is simply not loaded; one NOTE). The gfm reader has no raw TeX, so a file with `\md{` switches the reader to Pandoc's Markdown.
- What counts as code, where the macro is only shown, is decided by lib/pdfmd_filters/md_code.py: only what is certainly code (3.35.188), that is, what both GitHub's reader and Pandoc's Markdown read as code (3.35.190). Where they differ (a `~~~` fence right under a paragraph, a quote or indented under a list item's text) the macro counts, and a document without front matter is read with Pandoc's Markdown: a list or a heading without an empty line above it then runs into the paragraph.
- Citation detection also asks Pandoc about `\md` fragments, so `--citeproc` is added for a document whose only citations sit inside `\md{}`.
- Decided: the identity `.sty` (so the same .tex compiles without pdfmd) is DROPPED. Limits: Markdown sources through Pandoc only (not the native tier, not a .tex compiled directly); an unbalanced `\md{` is plain text for Pandoc, so the filter warns from a `Str` handler; in a pipe-table cell a `|` inside `\md{}` must be `\|`.
- Open: nulabreport's own macros taking `\md{}`; the native tier; text-level pre-passes (table-ascii, includes, embed blocks) INSIDE the macro: unchecked.

## 5. Hiding and comments (shared with the flavour design file)
- `hide`: read, not printed, in every writer; calc statements inside still define names; the attached source keeps hidden blocks (one-line WARN, strip-comments kind `hidden`, off by default); `show-hidden` prints them. A plain `.hidden` is an ordinary div (Quarto macro idiom); `::: {.calc .hide}`/`.hidden` is calc's own silent form.
- Built since: macro definitions inside `hide` (3.34.448) and a nest-safe `::: comment`. Making `hide` and `hidden` one
  word is only a possible later wish.

## 6. Open work

### `.qmd` spellings and the `all` mode
Not built.
- Recognise `` `{r} expr` `` and `` `{python} expr` `` (and `{lua}`), for compatibility with `.qmd` files, when `expr` is
  pure arithmetic, and evaluate it with the calculator's own grammar. `{lua}` is only a spelling: no R, Python or Lua
  runs, so no trust prompt.
- Anything outside the grammar is not touched: it stays for Quarto. Spans with variables or calls such as
  `round(first$x, 2)` still need a real R. Motivating spans: `{r} 2026 - 2006`, `{r} 2 * 20 / 10`, `{r} 245`.
- Agreed setting: the `calc` options take a list of spellings (`r`, `python`, `lua`), or `all` = every inline code span
  whose text is pure arithmetic. By default only `{=}` is evaluated. `calc: off` turns everything off.
- Check before promising the same value: `^` is not a power in Python, and integer `/` differs between languages.
- Trap: a list cannot be the value of `calc:` itself. Any non-mapping value is read as `enabled`, so `calc: [r]` stops
  the build today. It needs a sub-key; the name is not decided.
- Trap: the test that loads the filter (`CALC_SPAN_RE` in lib/pdfmd_calc) does not match `{r}`, so a document with only
  those spans would not load it.
- Today: a `.qmd` builds through Quarto, `{=}` spans are calculated there, and `{r}` / `{python}` spans are left to it.

### Calculator without Pandoc
Not built. The built-in renderer (`-e inkmd`) prints the calculator's source as typed, `{=}` and `{ans}` included. It
warns that fenced-div markers were removed, and says nothing about calculations. No design is agreed.

### Constants file included from the body
Not built. Not urgent.
- Wish: write the file where the calculations are, like `\input`, beside or instead of `calc: {constants: FILE}`. The
  front-matter key stays. The file format is the same (`name,value[,digits[,note]]`).
- Candidate spellings, none chosen: a `file=constants.csv` line inside the calc div; `::: {.calc file="constants.csv"}`;
  ```` ```{=calc} file=constants.csv ````.
- The file must travel with `--attach-source`, `--keep-source` and `--embed-metadata`, as the key's file does. An in-body
  path should be found by the existing path scan of the source: test it.
- Trap (measured): today `file=` is ignored without a word, on the div and on the fence. Pandoc reads the fence with
  `file=` as a paragraph with a code span, not as a raw block; calc still runs its statement lines.

### The `.calc` file kind
Not built.
- A calculation file of its own, a file kind like `.csv`, kit and `.hst`, so that a long calculation can live outside the
  document. `::: {.calc file=NAME.calc}` imports it as it is: it behaves like any other calc block, both ways.
- Needs: a reader for `file=`, `--embed-metadata` and `--merge` carrying the file, `--check` rows, and the syntax map and
  highlighter in Colophon.
- It uses the same attribute as the constants include above: decide the two together.

### Check mode for a typed number
Not built. `{ans=0.02027}` verifies a number typed by hand instead of replacing it. Today such a line is left as written
with a `calc-line` WARN ("a format goes after a colon").
- Measured on a real report: 65 of 72 typed results agreed with the calculator. All 7 differences came from expressions
  that show rounded inputs while the typed result was worked out from the unrounded ones (228.9 typed, 228.96 computed
  from the expression as written). Named values keep full precision, so they remove this kind of mismatch.
- The check must still say how close is close enough; that rule is not decided, and any tolerance is a setting.

### Significant-figure tracking
Not built. No design is agreed. Text that understands units was named in the first proposal only, with no design.

### Pretty spacing in printed expressions
Not built. An option so that `C=n/V={ans}` prints spaced. Typeset mode already spaces its formulae.

### Calculations inside `$...$`
Not built. The wish: `` $x = `{ans}`{=}$ ``. Today Pandoc hands the whole formula over as one Math node, so the filter
never sees the span: it goes to the writer as typed, with no warning (measured with `` $y = `2+3`{=}$ ``).

### Prose parsing
Not built. Evaluating lines of ordinary prose, outside `::: calc` and statement blocks, would be opt-in and off by
default.

### A note for an expression line with no `{ans}`
Not built (a proposal). In a `::: calc` div, `x = a * b` with names and no `{ans}` stays text without a word. A NOTE with
an id could say so. It must not fire on prose such as `Result = good`.

### Friendly header line for CSV templates
Not built. The attribute form (`.calc-each`, above) stays the canonical one. The wish is an added line of the shape
`each ... of FILE where ...:`, expanded as text before Pandoc.
- Required by the author before it is worth having, because a friendly line is hard to debug: an exact grammar; every
  miss a WARN naming line and column; a WARN when no row matches; an unknown `{column}` an error that lists the columns;
  `--expand-calc` showing the result.

### Styling one occurrence of a name piece
Not built. A marker styles every occurrence of its piece in the line. The wish was a mark inside the name (`V_[x]s`).
- Costs: three name lexers in calc.lua must learn it; `V_s` and `V_[x]s` become two spellings of one variable; Pandoc's
  Markdown reader eats or rewrites most punctuation in a calc line (`[]`, `~`, `^`, `'`, `$`, `@`).

### Upright or italic Greek names
Not built; a technical limit for now, warned as `calc-greek-style`. `\mathrm{\alpha}` falls into the text font and lacks
the glyph. Upright Greek needs unicode-math's `\upalpha`, which texmath and pdfLaTeX do not have, so it would need a
route per engine (or Typst and MathML only).

### Constants and constant lines typeset as maths
Not built. In typeset mode a constant assignment line stays text, and the constants file and export are not typeset. No
design is agreed.

### Data tables with computed cells
Not built. The direction is agreed (2026-11-18); the design comes before code. It is the third form beside `::: calc`
and files of named values (`calc.constants` covers much of the latter; comments or prose inside such a file are open).
- Any number of columns; a cell holds a title, text, a name, a value or a formula that prints only its value.
- Computed at every build, so values are not stale, unless the user freezes them.
- Names for columns, rows and cells beside spreadsheet references: row 1 is the header, `$B$2` keeps its meaning (`$`
  matters only when a formula is filled down), and `table!B2` reads another table.
- The header names a column; a note column is the row's label.
- Conversion from CSV and xlsx first; Markdown and code output (for example Python f-strings) later.

## 7. Decisions pending
1. (Answered 2026-12-03: the calculator stays in the core, as its own package `lib/pdfmd_calc` with a narrow seam.)
2. Only the attribute form of CSV templates is settled. Is the friendly header line wanted, and with what grammar?
3. Which spelling includes a constants file from the body (and a `.calc` file)?
4. Do `.qmd` files evaluate `r` and `python` spans by default, and what is the sub-key that lists spellings?
5. The order main font, maths font, ranked lists applies to characters a filter writes. Should characters typed in the
   source follow it too? Today they use the ranked list.

## 8. Rules not to re-ask
Nothing runs; every number is a setting; the explicit `` `expr`{=} `` span stays the robust form; plain `pdfmd` never evaluates prose lines outside `::: calc`/blocks (prose parsing stays opt-in and off); nulabreport's metadata carries `calc: {digits: 4sf, subs: true}` and needs no change for new calc keys unless asked.

## 9. Documentation coverage (2026-11-30)
README has "Calculations inside the text" and "Markdown inside raw LaTeX"; reference.md has "Inline calculator (v3.30.4, names and `::: calc` v3.30.6, {subs} v3.30.8)" and 21 mentions. Not re-compared line by line for the later keys (statement blocks, constants file, typeset, `typeset-upright/italic`, line markers): do it when the generated reference exists.

## 10. Old items awaiting reproduction on main (2026-11-30)
- 3gb (found 2026-11-17 on 3.33.191 and main): a top-level ```` ```{=calc} ```` block printed raw and defined nothing in HTML, LaTeX and Word although statement blocks had existed since 3.30.11 and `::: {.calc .hide}` worked; the README promised it. BUILT, checked on 3.35.56: a top-level ```` ```{=calc} ```` and ```` ```{=} ```` block stores silently, only its `{ans}` line prints, and a later `` `w`{=} `` span sees the name, in HTML, LaTeX and Word.
- 3eg/D93 (non-adjacent parts): see section 2.
