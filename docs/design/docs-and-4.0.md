# Design: the documentation programme and the road to 4.0 (draft 1, public-safe body)
True as of pdfmd 3.35.90 (2026-12-23, the open work checked against the code).
True as of pdfmd 3.34.638 (2026-12-08, rendered index freshness).
True as of pdfmd 3.34.630 (2026-12-08, offline links from the rendered index).
True as of pdfmd 3.34.528a (2026-12-05, D224 Git listing cap).
True as of pdfmd 3.34.508a (2026-12-04; contain generated reference source reads).
True as of pdfmd 3.34.488 (2026-12-04; generated reference reads and destinations).
True as of pdfmd 3.34.463 (2026-12-04; first generated reference).

Marks: [exists] found in the checkout; [docs] documented in the repository; [entry] only in an old entry, never
re-checked.
History: notes entries 3dg (programme), 3di and 3dl (the documentation wishes and the ambiguous-names rule), N152 (a
searchable wiki), D142 (no debut before 4.0), D153 (order of work), D63 (the changelog's future), D128 (DOI), D69/D84
(default flips), 3ff (the agent reading), 3dx (lean install), D62 (pytest), N144 (what "TODO cleared" means), D164
(built, moved to a kit, or kept as is), N154 (reusable tests), D166 (design documents), D199-D201 (hosting and
generator), D229 (only add before 4.0), D294-D297 (the knowledge base in `docs/site/`).

## 1. Current truth (one screen)
- The documents today, in lines: `README.md` about 4,500 (pitch, quick start, reference and changelog at once; a first
  reader's reaction was that nothing was clear), `docs/reference.md` about 4,400 (also bundled for
  `pdfmd --doc reference`), `docs/recipes.md` about 1,100 (outdated: nobody keeps it current), `docs/agents.md` about
  450 (agent guide), `docs/windows.md` about 200 (environment problems on Windows, 16 numbered sections, bundled for
  `pdfmd --doc windows`), `docs/templates.md` about 60, `--help` (19 topics; `--help all` about 134 KB),
  `CHANGELOG.md` (one entry per commit, 1,876 version headings, about 34,800 lines), `TODO.md`, `AGENTS.md`/`CLAUDE.md`
  (process). [exists]
- A new knowledge base is being written in `docs/site/` (section 4): 7 pages so far, 1 marked verified. [exists]
- GitHub Pages was NOT enabled when last checked (the API answered 404 on 2026-11-30); nothing is indexed by search
  engines.
- The three-way split is the main rot: for one topic the README, reference.md and the `--setup` registry each hold a
  part and no test makes them agree (see the coverage sections of every design file). `tests/test_docs_consistency.py`
  checks drift of certain lists only.
- The gate for any public debut, announcement, forum answer, listing or promotion is 4.0 shipped with TODO cleared,
  thorough testing, the GitHub Pages documentation and a gentler README (D142). Releases to PyPI and Homebrew continue
  as usual meanwhile; a push to `main` still needs the author's go (D150).
- No versioning change in the v3 line: the one-commit-one-version rule stands (D153). After 4.0 a dev/rc scheme such as
  `4.x.0.devN` with an "Unreleased" changelog section is a candidate; `4.1-1` is not (PEP 440 reads it as a
  post-release).

## 2. The programme (3dg, N152)
GOAL: a wiki-style reference for every feature, searchable by people and AI agents, with many examples, exact outputs
and screenshots. It replaces `docs/recipes.md`, drives a README reorganisation and is hosted from the repository
(GitHub Pages, indexable), bundled for `pdfmd --doc`. It is the reference for the author too: pdfmd has grown past a few
commands. A new user should not hit a problem on the first install, so publicity waits for this and for edge-case
testing.

Design rules (the open work below says how far each is built):
1. The REFERENCE IS GENERATED from the code's own registries (`lib/pdfmd_setup/inventory.py` and registry, argparse,
   help topics) so it cannot rot; only guides and explanations are hand-written. A mechanical script maps each option
   to where it appears in `--help`, the docs, the inventory and the tests (`tests/test_docs_consistency.py` is the
   base). This is preferred to comments per feature, which rot.
2. Every example is a real file that CI builds and checks, so the docs are tests (a proposal as far as the test suite
   producing the examples goes; see "Decisions pending" 3).
3. The site is built by pdfmd itself from the repository.
4. A page per feature says the version it appeared in, the versions that fixed its bugs and the latest version tested;
   a periodic re-test pass.
5. A layered README.
6. A beginner test on a clean machine.
7. Every confusion point found while writing a page gets a fix or an accepted spelling with a test.
8. Surfaces for agents.
9. A table of EVERY install kind (size, removal, `--check-dependencies`): see install.md.
10. An audit of ambiguous names.

The themed DESIGN documents (`docs/design/`) are the internal counterpart: they hold what is built, the traps and the
open work. The knowledge base is comprehensive (features, syntax, every option, commands, recipes, worked examples) and
folds the design files in as one of its sources; it does not cut them down to "why and traps" (decided 2026-12-14,
replacing an earlier split in which design files held why and pages only how). The generated reference holds WHAT
exists.

Not now (D153): swarms of small agents for an audit; per-feature code comments; an inventory of packages (lines, tests,
docs mentions, importers) with core-versus-kit decisions, and a compile-every-kit test (both follow the coding queue).

## 3. Built
- `python3 scripts/gen_reference.py --write` generates the [reference index](../generated/README.md)
  and its pages from the argument parser, setup and option inventories, help topics and named
  diagnostic calls. `--check` compares page bytes and runs in `tests/test_gen_reference.py`.
  Developer-side reads use a fixed 8 MiB per-file ceiling. The Git tracked-file
  listing is streamed and defaults to 50,000 entries. Pass `--max-tracked-files N`
  to raise the cap. The generator ignores Git
  environment overrides, confines source reads to the checkout and refuses
  symlinked output folders and pages. Malformed Python diagnostics name the
  source in the generator's error.
- Coverage counts exact words in the working copies of Git-tracked guides, design files and test
  files. Stage a new source file before regenerating. The gaps page shows options without a guide
  or design mention and keys without a test mention. Remove resolved gaps from
  `tests/generated_gaps.txt`. The test rejects new gaps.
- The checkout, wheel and zipapp expose the six generated pages offline. `--doc generated`
  reads the index and `--doc generated/options` reads the option inventory. The document
  list and search include all six pages. The rendered index links to the five generated
  HTML pages in the versioned cache. A newly rendered sibling invalidates the
  cached index so the next visit can update its link. Hosting is later work.
- `docs/windows.md` is wired into `pdfmd --doc` (`lib/pdfmd_docs/reader.py`).
- The `examples` CI job builds `examples/` on Windows, macOS and Linux (`.github/workflows/test.yml`).
- `docs/site/` exists: a parts book (`site.md` plus `parts/`) with its rules, queue, outline and page templates. Build
  a scratch copy with `pdfmd docs/site/site.md`.

## 4. Open work

### The 4.0 gate and release
Not built. 4.0 is a checkpoint, not a feature. It is also the one place for incompatible changes. What must be true:
1. "TODO cleared": every line is built, moved to a kit on purpose, or kept as is on purpose (a recorded decision).
   Each feature gets that question when it is planned; more may move to kits than those named so far.
   Months are acceptable. User-facing gate items are done first, so that an earlier debut stays possible.
2. The changes under "Defaults to review at 4.0" and "Candidates to remove or move out at 4.0" happen together.
3. The pre-4.0 pass as an agent.
4. Lean install: optional packages survive their absence with one message and a core-only CI leg exists (install.md).
5. Tests before 4.0.
6. The changelog split.
7. Release list: ONE GitHub Release of pdfmd 4, published by hand (Zenodo mints a DOI only on a published Release; no
   workflow may create Releases; no Release for any earlier tag; a later one only if it is wanted then). It is the
   version the DOI pins, so it has to be the most polished one: exactly `4.0.0`, after its release candidates (below). The Obsidian plugin's files go on the same Release, under
   a bare tag. Then the concept-DOI badge in the README and the DOI in `CITATION.cff` (which exists; licence MIT OR
   Apache-2.0). Steps: install.md, "Zenodo DOI at 4.0" and "Obsidian plugin". `SPLIT.md` is archived with its tools, or deleted.
8. Colophon (the author's route to a possible audience) is not part of the gate unless the author says so.

### Release candidates before 4.0.0
Not built. Decided (2026-12-23): 4.0.0 is held back until its code has proved itself. A late 3.x version cannot stand in
for it, because the v3 line breaks nothing and version 4 does.
- `4.0.0rc1` is the first complete version 4, the irreversible changes included. Each shipped commit after it is the next
  candidate (`rc2`, `rc3` ...), so one commit stays one version. A candidate is used for real documents on macOS and
  Windows.
- When a candidate has run for about four weeks without a serious bug, the same code becomes `4.0.0`; the GitHub Release
  is published by hand that day.
- PyPI takes the spelling `4.0.0rc1` (PEP 440). pip installs a candidate only when asked (`--pre`, or the exact version),
  so everybody else stays on 3.x. The tag is `v4.0.0rc1`; a tag makes no DOI.
- To change first (read at 3.35.92):
  - `publish.yml` would point the Homebrew formula, the Scoop manifest and the container tag `latest` (and the bare
    variant tags) at a candidate. Those steps must skip one.
  - `version_key()` in lib/pdfmd_install/provenance.py knows only `N.N.N`. A candidate would compare as older than every
    release, and its `--version` notice would recommend the last 3.x.
  - Tests that accept only `N.N.N`: the header and changelog checks in tests/test_docs_consistency.py and the heading
    pattern in tests/test_packaging.py.
- Open: an urgent fix for 3.x users while `main` holds candidates needs a branch of its own, and `publish.yml` publishes
  from `main` only.

### Writing the knowledge base in `docs/site/`
Not built: most pages are still to be written. At 3.35.90 the queue has 60 rows, 8 done; 7 pages, 1 marked verified and
6 draft.
- `docs/site/GEMINI.md` is the rule file for that work (page format, front matter, pins, ownership, findings, commits);
  `QUEUE.md` is the order, `OUTLINE.md` the tree of pages, `SOURCES.tsv` the headings of the old documents. Other agents
  do not edit the tree.
- Until a page is marked `verified`, the README, `docs/reference.md`, `docs/recipes.md` and the design files stay the
  documents to keep true.
- The old documents shrink step by step: a section becomes a one-line link stub only when the page that takes it over is
  `verified`; nothing that ships is removed before 4.0.
- The programme no longer waits for the coding queue (that order was changed on 2026-12-14).
- What the writer finds in the code or the old documents is filed outside the repository (an unfixed security note must
  not be public); the writer never edits code.

### The site checker, and moving the old documents onto the site
Not built (`scripts/site_check.py` and `tests/test_site.py` do not exist). The scaffold was approved; the code batch for
the checker still needs the author's go.
- FIRST point the existing machinery at the site, before any content moves, or the first moved section turns tests red:
  `tests/test_docs_consistency.py`, the coverage count of `gen_reference` (words in tracked guides),
  `tests/generated_gaps.txt`, `pdfmd --doc reference` (bundles `docs/reference.md`), the AGENTS.md rule that names the
  documents to update, and the `examples` CI job (it must build the site's examples too).
- Ownership: every option, key, command and diagnostic id of the inventories is in the `covers` of exactly one
  `reference` page. A baseline of unowned names may only shrink (the pattern of `generated_gaps.txt`): day one all are
  unowned, a new unowned name fails. Defaults and option tables stay generated; a page links or includes them and never
  retypes them.
- Checks: front matter valid; links resolve; no page over the size cap (about 300 lines; make it a setting); every
  example file exists and a command block that quotes one equals the file; pins resolve.
- Drift (a warning, not a failure): a page is stale when `git diff -U0 <commit> HEAD -- <path>` has a hunk that overlaps
  its pinned `path:first-last@commit`. Whole-file hashes were rejected: they would mark every page stale.
- A migration map: every heading of the old documents has a destination page or "dropped: reason"; a source section goes
  only when its row says moved and the page is verified.
- A backstop that lists commits with the writer's trailer touching paths outside its allowlist (a local hook can be
  skipped).
- Three counts show completeness: old headings that have a place in the outline; library lines covered by pins and the
  review ledger (not the vendored `lib/pdfmd_inkmd` and `lib/pdfmd_yaml`); names that have an owning page.
- Once the pages exist, `pdfmd --doc` reads them (bundle and packaging test).

### Publishing the project site
Not built: there is no `lib/pdfmd_site/`, no Pages workflow, no sitemap or search.
- Host: GitHub Pages as a PROJECT site (`OWNER.github.io/pdfmd`, source in the pdfmd repository); links are relative or
  start with `/pdfmd/`. A custom domain can come later. A user site was rejected (it would serve the whole account).
- Not GitHub's Wiki: GitHub's documentation says search engines do not index wiki contents; a wiki has a soft limit of
  5,000 files; and it is a separate git repository (not re-checked), so a feature commit could not update its page.
- Publishing: a GitHub Actions workflow that deploys from `main` only; the CI branch may build the site to test it.
  There is no `gh-pages` branch. Publishing a branch's `docs/` folder is wrong here: it would publish the design files.
  Upload only the folder pdfmd generated. The Markdown in `docs/site/` is committed; the built HTML is not.
  `docs/design/` is public on GitHub already, but it is not published as indexed user pages.
- Generator: built IN pdfmd, its own package (`lib/pdfmd_site/`, able to leave the core) with its own tests, in two
  stages. Stage 1: pages, a menu, link rewriting (`.md` to `.html`), `sitemap.xml`, `robots.txt`, a title and a
  description per page. Stage 2: search (a JSON index and a small script of pdfmd's own). A ready-made generator
  (MkDocs, Quarto) is only the fallback if stage 1 drags on. A Search Console property afterwards.
- One source for both outputs: `parts/` with `.pdfmd/` settings builds the PDF and the site; a `website/` folder in the
  tree would set the looks and templates of the whole site, filled by pdfmd (idea, design open).
- Measured 2026-12-14: Pandoc's `chunkedhtml` writer exists in 3.1.3 and 3.13;
  `pandoc report.md parts/*.md --to chunkedhtml --split-level 1 -s -o out.zip` gives `sitemap.json`, `index.html` and
  one page per level-1 heading, named from the heading ids (explicit `{#id}` keeps the names stable). So the
  multi-page site may be a route, its settings and the sitemap, robots and titles, more than a generator. Folder paths
  through `--chunk-template` were not tried. Parts mode already joins the parts into one Pandoc run.
- Suggested, not decided: version the site with the release tags.
- A wish on top: one self-contained HTML file as the only thing hosted, which anyone can download and open, also inside
  Colophon (design open).

### Part metadata and part order
Not built (pdfmd code, wanted whether or not the site uses it).
- Today parts are joined in natural filename order (digit runs compare as numbers: `v3.35.63` comes after `v3.33.333`,
  `0059` before `0059a`), with the front-matter `chapter:` value going first (always-first, first, numbers, letters,
  unnumbered, last, always-last). A part's front matter is stripped before Pandoc.
- To build (1): a setting lists the front-matter keys of a part that are READ and passed to the PDF and the site as
  styled custom blocks (last edit, review, fix history, tags and the like).
- To build (2): order parts by a metadata key (date, version), ascending or descending (newest first). Without it a
  newest-first book needs a negative `chapter:` on every file.
- Related gap: there is no heading-level shift by folder depth; every file carries its own level.

### Changelog split: devlog and user changelog
Not built. Today one `CHANGELOG.md` (about 2.1 MB) ships in the wheel and the zipapp; long lines are wrapped at 90
columns by `scripts/wrap_changelog.py` (built).
- Around 4.0 the per-commit changelog becomes the devlog (`DEVLOG.md`) and leaves the wheel; a lean user-facing
  `CHANGELOG.md` replaces it for users and for `--doc changelog`.
- One file per entry under the site tree; the devlog is GENERATED from them, with pdfmd itself
  (`--stop-at markdown`, short form `--assemble-only`, writes `NAME.assembled.md`, also with `--section`).
- One user-facing changelog per feature line (conventional style, not long or technical, what changed for the user),
  written ONCE when the line is finished and about to be pushed and tagged, so a half-written one is not rewritten over
  and over. The repository's `CHANGELOG.md` is assembled from these.
- Every old entry is classified (tags, kind, batch); the "Pre-edit state" hash and the tags move into front matter (a
  script can move the hash). On 2026-12-14 only 228 of 1,838 entries carried a `[kits]`, `[tables]` or `[smiles]` tag.
- The changelog is its own PDF book but part of the same HTML site; it must also build alone
  (`pdfmd site#changelog --to md|pdf|html`). Authoring rules and tests for it are to be written.
- Proposed conditions: keep a generated file equal to the joined entries, with a `--check`, while its readers depend on
  it (`setup.py`, `scripts/build_zipapp.py`, `MANIFEST.in`, the URL in `pyproject.toml`, `lib/pdfmd_docs/reader.py`,
  several tests, `scripts/wrap_changelog.py`, AGENTS.md); split when no branch is open.
- Trap, measured 2026-12-14: the whole changelog as 1,838 part files builds HTML in 91 s (2.5 MB, one page), but the
  PDF took 11 minutes and only through Typst, after lualatex, xelatex and pdflatex all failed: dollar signs and
  backslashes in entries are read as maths, `[05]` and `[2x]` as citations. Try the book with maths and citations off.
- Folder shape is open. By version ranges (for example `v3/v3.34/700-799/`), by delegated batch (the 3.34 line's 818
  commits fall into 88 bursts separated by 40 minutes, median 6, largest 74), or flat (floods `ls`). Folders by theme
  were advised against: themes can be views generated from tags and links.

### A small `--doc` and a documentation pack
Not built. `--doc` bundles 13 files today (7 documents and 6 generated pages, about 3.3 MB, of which the changelog is
2.1 MB); the list is `DOCUMENTS` in `scripts/build_zipapp.py` (the same as `setup.py`'s).
- `pdfmd --doc` becomes small or adjustable, so that the wheel does not carry many files unasked.
- The full documentation is an optional pack, `pdfmd --install docs:NAME`: the same install machinery and SHA-256
  pinning as the other kinds. Its design (names, contents, where the files live) is open.

### Examples that are built and checked
Not built for the documentation: only `examples/` is built by CI.
- Site examples are small input files and expected outputs in `docs/site/examples/<page-id>/`; a command block on a
  page is a command that was run, with its real output. The CI job should build them.
- Rule 4's "added, fixed and last tested" versions: the site's front matter has only an optional `since` and code
  pins. Either add the two fields or drop them from the TODO line; mining a changelog of about 34,800 lines for them
  is costly.

### Layered README
Not built.
- Top screen: a one-sentence promise, the install command, `pdfmd report.md` and a picture of the result. Then about six
  recipes of three lines each with their output (a report, slides, a thesis with citations, a Word file, a
  table-heavy document). Everything else is a link. `docs/recipes.md` is replaced by the site.
- Beginner test: a clean machine, only the README and a stopwatch, ideally a Windows user who has never seen pdfmd.
  Every stuck point becomes a fix in the docs or in a `--doctor` message.
- The opening can be rewritten before the site exists (D225): a short readable pitch in prose (what pdfmd grew from, its
  main capability areas, hard figures), not a feature list. Lead with what the present opening buries: kits, the
  calculator and `\md{}`, the routes and the PDF round trip. The design files are the true source; the feature sections
  stay. Never quote PyPI download totals as users: they are release-day spikes, CI and bots.

### Surfaces for agents
Not built in full. There today: `--help agent` (unattended builds, the JSON receipt, exit codes), `--explain CODE` (also
with `--json`), `--json` results, `docs/agents.md` with a task-to-command table, and the generated lists of options and
settings. To build, in order of payoff:
1. keep the task-to-command table complete ("make slides from this Markdown": the exact command and expected result);
2. one verified example per feature, built in CI;
3. machine-readable surfaces: `--help` as JSON (today `--help` refuses `--json`), every option and `pdfmd-options` key,
   stable exit codes;
4. errors that name the fix ("missing package X, run `pdfmd --install Y`");
5. a hosted `llms.txt` at the site root, a short index meant for models, so that crawlers can pick it up. Keep it
   versioned and current: a crawled copy outlives the release it described.

### Names that can be confused
Not built. One test exists: every `table-*`, `column-*` and `cell-align` key, aliases included, must be named in
`docs/reference.md` (`tests/test_docs_consistency.py`). It does not look for collisions. Audit the ambiguous names
(`table-widths`/`column-widths`; `template` as a starter versus a Pandoc template; `style`/`css`/`theme`; `profile`)
with a test that fails when names collide or any documented alias is missing. Cases that are naturally ambiguous
should be accepted and just work.

### "Report" where any document is meant
Not built. The README, the guides, `--help` and some messages say "report" for the whole that parts belong to, because
the first documents in parts were reports. Parts work for any document (`thesis.md` with `sections/`), so the texts
should say "document" and use more than one kind of example. Colophon says so since 0.4.33. The option `-r/--report`,
which joins several documents into one output, is another thing and keeps its name here; whether it is well named is a
separate question. Best done with the README and the pages of `docs/site/`, not before them.

### A check for the design files
Not built in the repository (no script or test reads `docs/design/` for drift; `gen_reference` only counts words in it).
It becomes a test or CI step:
- every hyphenated setting-like name and `--flag` in backticks exists in the code or documents, except names listed as
  proposed in an HTML comment (and a proposed name that now exists fails);
- every backticked `tests/`, `lib/` or `scripts/` path exists;
- the "True as of" line is not too many patch versions behind `PDFMD_VERSION` (the distance is a setting).
It proves names and files, not behaviour. `docs/design/` stays out of the package.

### The pre-4.0 pass as an agent
Not built (a pass, not code). Code review, edge-case hunt and documentation read pdfmd as an agent would, not only as a
human: exit codes, output size, non-TTY, name guessing, stale outputs, untrusted documents; a short agent page and help
topics small enough for a small model; then tests with the author's local models on real tasks. The standing
requirement is in agents.md. If features are audited one by one (not line by line): a sentence of specification, an
example and an edge-case matrix per feature, each finding checked by a stronger model.

### Tests before 4.0
Not built (a checkpoint). The full suite (`scripts/test_parallel.py -j N`, never with `PDFMD_NO_SOFFICE=1`) and the CI
matrix green; the web studio tried on three browser engines (WebKit, Chromium, Gecko; colophon.md).

### Reusable regression tests
Not built (a review, not urgent). Some delegated work wrote its checks only in a scratch folder; whether
reusable tests followed has not been checked. The landing gate reports whether a commit touches a test, not whether
that test is reusable. Per feature: (a) is there a regression test in the area's test module that fails without the
change; (b) which checks ran only in scratch folders and never became tests; (c) which features have only a smoke
assertion. Method: a script maps each changelog entry to its commit's test diff, and the thin ones are read. Output: a
list of gaps, each a small work item.

### pytest as an optional extra
Not built (`pyproject.toml` has no development extra). After the whole queue: pytest and pytest-xdist as an OPTIONAL
development extra. CI stays on unittest; `scripts/test_parallel.py` stays the runner unless it keeps failing in
full-suite runs. xdist would run the unittest suite unchanged, but alone it does not solve the contention of the
Colophon and `swiftc` tests or the tests that need real folders (a `conftest` would), nor stop a test's lualatex
children on Ctrl-C.

### Coloured links by default
Not built (decided; waits for 4.0 because it changes every existing PDF). Today the `colorlinks` setup row is unset,
which means off; the row or `colorlinks: true` in metadata is the opt-in. Pandoc's LaTeX template uses `hidelinks`
unless `colorlinks` is set, so links can be invisible.
- At 4.0: on at pdfmd's lowest layer for LaTeX and Typst, with Pandoc's own colours (internal links Maroon, URLs and
  citations Blue).
- Any value from a document, kit, layer, setup row or command line wins (`colorlinks`, `linkcolor`, `urlcolor`,
  `citecolor`, `toccolor`, `hidelinks` and the like). The row's unset meaning becomes "on", and the docs say so.
- nulabreport's house style must come out unchanged (check its own `hypersetup`). Word and HTML already show links.
  The Typst route has not been looked at. Check the result by eye.
- Rejected: keep Pandoc's default and only document the row; colour only URLs and citations.

### Defaults to review at 4.0
Not built. The v3 line's defaults stay. Changes that alter existing output are collected in this 4.0 defaults list so
that they flip once; each further one is decided case by case.
- Coloured links (above; decided).
- The native renderer leaves the wheel and becomes an opt-in kit, irreversibly (decided; container.md). A first-run
  offer and an install trial on a clean machine first would be wise, but are not a condition.
- `column-estimate: measure` as the default (decided, after validation). Whether the raw-TeX count then goes is a pending
  question in tables.md.
- `pagecite: auto` as the default: a suggestion only; it was made off on purpose (citations.md).
- Typeset calculations (`calc.typeset`): off in the core, on in kits or setup; flipping it is on the list.
- Off-by-default toggles in general (rst and others): review which become defaults.
- Orphan and widow control for every table: opt-in when it is built (decided); whether it becomes a default is looked at
  here (tables.md).
- The defaults-attribution cap: the smallest valid global cap, with a note for a skipped file, is built (3.34.578).
  It changed behaviour and is marked for a second look here.
- NOT on the list: Typst's line pitch (it has followed LaTeX's since 3.33.73; `typst-line-spacing` is a setting); a
  `pdfmd_cli` package with a shim (dropped: the layout stays, `pdfmd.py` is a launchpad of 799 lines).

### Candidates to remove or move out at 4.0
Not built (a list only). Until 4.0 pdfmd only adds (D229): accepted input keeps working; a fix that would refuse it
keeps the old result and warns with an id; refusals by security policy are not removals. Whatever looks better removed
or moved out gets one line here, "stay" or "move out" with the reason; delegated runs report such candidates.
- Stay in the core: the read-cap provenance and path policy.
- Move out: the Obsidian transforms (a dialect kit) and the Office bridge (an engine kit), once their fallbacks can
  travel.
- Move out, decided: the native renderer (above).
Other moves to kits before 4.0 are planned in kits.md and container.md; each moved feature gets a "moved to kit X" line
in its design file.

### Troubleshooting in the recipes
Not built. A troubleshooting section, so that `pdfmd --doc search lmodern` and similar searches find the fix. Today the
`lmodern` case is described in README.md only.

## 5. Decisions pending
1. Does hosting still wait for a final product name? It was made a condition on 2026-12-02. On 2026-12-14 the site was
   treated as pdfmd's own documentation and Colophon's name as a separate question; that reading is not confirmed.
2. Which pages need screenshots (needs the GUI and the author's machine) and how to produce them reproducibly.
3. Does the test suite itself produce the examples (recommendation: yes), and is the job gating at first? It is heavy
   (Quarto and R excluded, LaTeX included). Recommendation: not gating until it is stable.
4. Comments per feature in the code: recommendation against; the mechanical map of rule 1 instead.
5. When the checker batch runs.
6. The changelog folders: version ranges, batches or flat; and what an entry of the user changelog holds and who
   writes it.
7. `--plan`: print pdfmd's decisions and the exact Pandoc command as JSON, then exit. A decision for 4.0, not now.
   Partly there: `--which`, the command shown by `--verbose`, `--dry-run` for some operations. Discovery runs pre-passes
   (filters, kits, conversions) before the command exists.
8. Settled: the page is Colophon's (`gui/web`), the server `lib/pdfmd_serve` is core (colophon.md).
9. Outside pull requests: does the merge-commit rule still hold for the next one, and who bumps the version?
   `CHANGELOG.md` and `PDFMD_VERSION` always clash. Either the contributor does not bump and the maintainer's merge
   commit carries the bump and one entry naming the request and the version it was forked at, or the contributor
   rebases onto the current `main` first.

## 6. Rules not to re-ask
No announcements before 4.0; open and free (no monetisation); British spelling, plain prose in public files; the
repository is public: no names, home paths or private quotes; every new flag or key gets a `--setup` row or an `Omitted`
entry with the reason in `lib/pdfmd_setup/inventory.py` in the same commit; a change that affects docs updates them in
the same commit (`tests/test_docs_consistency.py`); the full suite only before a push or a release or when asked.
Outside pull requests are merged with GitHub's "Create a merge commit", which keeps every hash and so every "Pre-edit
state" line (squash and rebase rewrite hashes; a cherry-pick shows the request as rejected, so it is only for a change
that overlaps ours); how a pull request's version bump works was left to be decided when one arrived. The outside
request that did arrive (PR #38, 3.35.66 to 3.35.70) got no merge commit: its commits are in the linear history of
`main` under the contributor's name, each with its own version, and the request is to be closed by hand.

## 7. Documentation coverage
This file IS the plan for fixing the coverage gaps listed at the end of each design file; the tables, flavour and agents
files already contain the first measured gap lists.

## 8. Entries behind this file
3fl and D69 (link colours), 3dg, N152, D142, D153, D63, D128, D62, D84, D164, D166, D199, D200, D201, N154, and D294 to
D297 for the knowledge base.
