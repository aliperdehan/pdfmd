# Design: the calculator and `\md{}` (draft 1, public-safe body)
True as of pdfmd 3.34.195 (2026-12-01; fact-parity audit against the code that day). Re-check: names, files and versions against the checkout (the maintainer's script).
Marks: [exists] found in the checkout by that script; [docs] documented (README "Calculations inside the text", docs/reference.md "Inline calculator", the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3bw, 3ci (3cg-3cs), 3cu, 3cw, 3da (memory note), 3dc, 3eg + D93, 3ez (`.calc` kind), D96/D97 (hide), N146 (`&command&` collision).

## 1. Current truth (one screen)
- The calculator is a Pandoc Lua filter (`lib/pdfmd_lua/calc.lua`) with its OWN small expression parser. It never calls `load`, a shell or R/Python, so nothing in a document is executed: no trust prompt, safe for untrusted files. [exists]
- Forms: the span `` `expr`{=} ``; `{ans}` (the result placeholder; `{ans:4sf}`, `{ans:2dp}` formats); names and assignments (`A = 4 - 2`, `A <- 4 - 2`, constants); a `::: calc` div (every line with `{ans}` is a calculation); statement blocks (```` ```{=calc} ````, ```` ```{=} ````, `::: {.calc .hide}`); calc tables. [docs]
- Names keep their FULL value and the digits they were defined with; scope is the whole document in reading order; later definitions below a use are allowed (spreadsheet-style); redefinitions and cycles WARN. `{subs}` prints the expression with values substituted. [docs]
- Typesetting is a separate, OFF-by-default mode (`calc.typeset: inline|display`): the printed line becomes real maths (Pandoc math nodes, so every writer with maths gets it). [docs]
- `\md{...}` and `\begin{md}` parse Markdown inside raw LaTeX (citations, emphasis, maths, cross-references) before citeproc runs. [docs]
- Every number is a setting: `calc.digits`, `round`, `space`, `align`, `noindent`, `subs`, `constants`, `export`, `enabled`, `typeset`, `typeset-upright`, `typeset-italic`. [exists: registry]

## 2. How the calculator reads a document
- Evaluation is a pass over the Pandoc AST: a `Code` immediately followed by a `Str` starting `{=}` (Pandoc does NOT parse `{=}` as an attribute; measured), so it is found on the AST, never by text search; code blocks and other code spans are safe.
- `::: calc` div: the text after the last `{ans}` is free text; several `{ans}` per line repeat the value in another format or start a new expression (`so round(n) = {ans:0dp}`); `{=3sf}` raw-inline formats; a line with no `{ans}` prints as written BY DESIGN.
- Statement blocks: ```` ```{=calc} ```` is a native RawBlock; ```` ```{=} ```` is read by Pandoc as a paragraph with a code span, so calc re-reads the lines from the input files and matches them by text (stdin = WARN); trailing `#` comments allowed. A block of constants prints nothing.
- `calc.constants: file.csv` (columns name,value[,digits[,note]]) loads names first and carries through attach-source / keep-source / embed-metadata. `calc.export` writes the values back for other tools.
- Grammar: numbers, `+ - * / ^ **`, `% %% // %/%` (floored remainder/division), parentheses, `|x|`, Unicode `× · ÷ −`, `100%` as a label, the constants `pi`, `deg` and `Inf` (there is NO constant `e`: write `exp(1)`); functions: trig (radians by default; `sind/cosd/tand` and `asind/...`), `ln log exp sqrt abs round min max`, the statistics `sum mean median var stdev sd sem rsd ci gstat gcrit` (built; lib/pdfmd_lua/calc.lua), `qt pt qnorm pnorm` (AS241; `qt` by incomplete beta + bisection, checked against SciPy and R to about 1e-12; the source states about 3e-11 for `qt` near p = 1e-12). Reserved names: the maths functions and `Inf`; the statistics names are SOFT (a document may also use `mean = 2.5` as a variable beside `mean(a, b)`). `round` defaults to half-to-EVEN (R and Python), `half away` optional. [entry]
- Output: R-style 7 significant digits by default; `calc.digits` (`4sf`, `2dp`) per document; a name remembers the digits it was defined with; integer digits are never dropped (1049 at 3sf stays 1049).
- Failure: a span that cannot be evaluated keeps its code, the `{=}` marker is dropped and ONE WARN names the span; never silent.
- Partial builds (`doc#section`, `@10,40`): names of the parts left out are seeded so the numbers match the full build. The fix for NON-ADJACENT parts (D93: the skipped parts' calc statements enter the real build as hidden `::: {.calc .hide}` content at their real position, covering every form that defines names) is recorded as decided; whether it is fully built is [entry, unverified]. `::: {.calc .hide}` prints nothing, `{ans}` lines included, and its names stay defined; per-part front matter defines nothing in a full build, so it is not part of that fix. The scaffold scan marker is separated from preceding prose even without a final newline.

## 3. Typeset mode (3.32.14-17) [docs]
- OFF by default (it changes every calc document). The author's reading of "before Pandoc": calc.lua already runs inside Pandoc, so it emits Pandoc math nodes, not raw LaTeX: LaTeX, Typst, Word (OMML), HTML (KaTeX/MathML) all draw it.
- Line split: a label prefix stays text; names up to the last `{ans}` become maths; the unit suffix stays text, joined by U+00A0; "break before `=`" chunks so TeX can break after a relation. `inline` or `display` (one centred block per line, label and unit inside as `\text`; a display formula does not wrap).
- Style defaults: `*` -> `\cdot`; a name splits at every `_` (`V_el` -> V_{el}; one-letter piece italic, longer upright); trailing digits of a base become subscripts; Greek names -> Greek letters; multi-letter bases `\mathrm`; e-notation `\times10^{}`.
- Overrides: lists `typeset-upright` / `typeset-italic` of PIECES (letters of a name or one word after `_`; digits never styled; a piece in both lists is an error) and per-line markers `{upright:s,V}` / `{italic:el,DNA}` (no spaces inside; win over the lists; removed from the output).
- Known limits (README "Known limitations"): Greek names cannot be styled upright (`\mathrm{\alpha}` falls into the text font; upright Greek needs unicode-math `\upalpha`, which texmath and pdflatex lack); a marker styles every occurrence of its piece in that line (an in-name mark `V_[x]s` is NOT built: three lexers, `V_s` vs `V_[x]s` would be two spellings of one variable, Pandoc rewrites punctuation in a calc line); no spaces inside marker braces.

## 4. `\md{...}` (3.32.0; lib/pdfmd_lua/md_macro.lua; tests/test_md_macro.py) [exists]
- The filter scans raw TeX (`RawInline`/`RawBlock`) for balanced `\md{...}` (a backslash escapes the next character; `%` and `#` are Markdown, not TeX comment/parameter) and `\begin{md}…\end{md}`; the argument is parsed with `pandoc.read` (Markdown), so citations, cross-references and maths stay in ONE AST. It runs BEFORE pandoc-crossref and `--citeproc` (first of pdfmd's filters).
- Works at any depth (`\textbf{\md{x}}`, `\caption{\md{…}}`), inside a whole raw `tabular` (the raw block becomes a Plain of the pieces for the TeX writers), and `\begin{md}` makes real blocks for every writer. Several paragraphs in an inline `\md{}` are joined by a LineBreak.
- Setting `md-macro: on|off` (default on); loaded only when a source has `\md{` or `\begin{md}`; a document that defines `\md` itself keeps it (Pandoc applies the document's own `\newcommand`, so the filter is simply not loaded; one NOTE). The gfm reader has no raw TeX, so a file with `\md{` switches the reader to Pandoc's Markdown.
- Citation detection also asks Pandoc about `\md` fragments, so `--citeproc` is added for a document whose only citations sit inside `\md{}`.
- Decided: the identity `.sty` (so the same .tex compiles without pdfmd) is DROPPED. Limits: Markdown sources through Pandoc only (not the native tier, not a .tex compiled directly); an unbalanced `\md{` is plain text for Pandoc, so the filter warns from a `Str` handler; in a pipe-table cell a `|` inside `\md{}` must be `\|`.
- Open: nulabreport's own macros taking `\md{}`; the native tier; text-level pre-passes (table-ascii, includes, embed blocks) INSIDE the macro: unchecked.

## 5. Hiding and comments (shared with the flavour design file)
- `hide`: read, not printed, in every writer; calc statements inside still define names; the attached source keeps hidden blocks (one-line WARN, strip-comments kind `hidden`, off by default); `show-hidden` prints them. A plain `.hidden` is an ordinary div (Quarto macro idiom); `::: {.calc .hide}`/`.hidden` is calc's own silent form.
- Open: definitions inside `hide`, unifying `hide`/`hidden`, a nest-safe `::: comment` (see flavour.md, pending decision 5).

## 6. Open work (TODO "Calculator" lines and the 3da design; nothing is promised)
1. `calc-each` over a CSV: a source-level template, one expansion per row (`{column}` placeholders, `ppm{run}` names, `where`, `skip`, `map`), expanded as TEXT in Python before Pandoc (line map for errors), canonical form the attribute `{.calc-each data= where=}`; the friendly `each ... of FILE where ...:` header line only with an exact grammar, WARN with line and column for every miss, a "matched 0 rows" WARN, an error listing columns for an unknown `{column}`, and `--expand-calc` to SEE the expansion. NOT built [exists: no `calc-each` in code]. Reuse the reader of `csv_table.lua`; CSV numbers print as people read them (`.17` -> `0.17`, each column with the decimals of its widest entry).
2. Aggregates over name families: `mean(a, b, c)` itself is BUILT; the proposal is `mean(ppm1..ppm9)` (a name family) shown expanded (`{exp}`: names first, then values; an option `calc.exp`); `{subs}` expands aggregates too; `ss()` (sum of squared deviations) so `sd` need not expand to the full formula; shortening long expansions is an option with a default that the author turns off in his own reports; NO `meane`/`sde` function copies. The name-family range and the expansion display are NOT built [exists: no `{exp}` in code].
3. Constant assignment in a `::: calc` div: `M_Ca = 40.078 g/mol` stores AND prints the line as written (no second `= value`); `x <- expr` stores hidden. The proposal "bare `x = expr` prints `= value`" was REJECTED. Printed `<-` becomes U+2190 (STIX Two has it), with tests. [entry; built? unverified]
4. A `.calc` FILE kind: `::: {.calc file=NAME.calc}` imports a file as it is; needs the syntax map, `--merge`/`--check` carrying it. NOT built.
5. Constants included from the body (`file=` spelling, like `\input`) beside the front-matter key; check mode `{ans=0.02027}` (verify a typed number); significant-figure tracking; pretty-spacing option (`C=n/V={ans}` printed spaced); `.qmd` spellings (`{r}`, `{python}`) and the `all` mode; evaluation in the native (no-Pandoc) tier; a NOTE for a `name = expr` line with no `{ans}`.
6. Typeset leftovers (section 3) and the typeset display of the constants/export.

## 7. Decisions pending
1. Is the calculator a core feature or a bundled kit (D151/D164 #4)? It has no heavy dependency and runs no code; recommendation: stay in the core, packaged as it is (`lib/pdfmd_calc`) with its narrow seam.
2. `calc-each` spelling: attribute form only first, or also the friendly header line? Recommendation: attribute form first (exact, testable), the header line after the `--expand-calc` view exists.
3. Default for shortening long expansions and for `calc.exp` in ordinary documents (recommendation: shorten ON, `exp` OFF).

## 8. Rules not to re-ask
Nothing runs; every number is a setting; the explicit `` `expr`{=} `` span stays the robust form; plain `pdfmd` never evaluates prose lines outside `::: calc`/blocks (prose parsing stays opt-in and off); nulabreport's metadata carries `calc: {digits: 4sf, subs: true}` and needs no change for new calc keys unless asked.

## 9. Documentation coverage (2026-11-30)
README has "Calculations inside the text" and "Markdown inside raw LaTeX"; reference.md has "Inline calculator (v3.30.4, names and `::: calc` v3.30.6, {subs} v3.30.8)" and 21 mentions. Not re-compared line by line for the later keys (statement blocks, constants file, typeset, `typeset-upright/italic`, line markers): do it when the generated reference exists.

## 10. Old items awaiting reproduction on main (2026-11-30)
- 3gb (found 2026-11-17 on 3.33.191 and main): a top-level ```` ```{=calc} ```` block printed raw and defined nothing in HTML, LaTeX and Word although statement blocks had existed since 3.30.11 and `::: {.calc .hide}` worked; the README promised it. Whether the 3.33 close fixed it is [entry, unverified]: it goes into the Codex "reproduce on main" run.
- 3eg/D93 (non-adjacent parts): see section 2.

<!-- proposed: calc-each expand-calc -->
