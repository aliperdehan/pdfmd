# pdfmd: working on the code

For every agent that develops pdfmd. (`docs/agents.md`, shown by `pdfmd --doc agents`, is the other kind of guide: for
programs and assistants that USE pdfmd.)

pdfmd converts Markdown and other Pandoc-readable formats to PDF or another output format. The feature reference is
`docs/reference.md` (`pdfmd --doc reference`); this file is the process. The author decides design, behaviour and
releases. An agent that works under a task brief also follows the last section.

Before working in an area, read TODO.md, the decisions behind it, the area's theme file in `docs/design/`, `docs/reference.md` and the area's tests. Search the
recorded decisions, the code and CHANGELOG.md before calling a feature missing. Undecided items (marked decide, discuss,
later, postponed, the author's call) are not built.

## The repository is public

No secrets, personal names, home paths or local-only details in any committed file, commit message, issue or PR; refer
to "the author". The one exception is the author's name in LICENSE* and CITATION.cff. In commands write `~/...` (`$HOME`
inside quotes, `Path.home()` in Python), never an absolute home path, and redact home paths in output you show. In PRs
and issues, put role names and placeholders in backticks rather than a bare `@name`. British spelling, plain prose.

Scratch goes under `$TMPDIR` (or the session's scratch folder), never inside a checkout. Real configuration, caches,
data, Downloads and documents are read, never written: checks and tests get scratch config/cache/data folders through
pdfmd's settings and the `XDG_*` variables (TeX and Matplotlib caches too), and a subprocess environment is
`{**os.environ, ...}`, never built from scratch. Real documents are tried on scratch copies. Never delete with a
wildcard: list the targets, delete by explicit names. No app, browser or pager windows unless asked (`git --no-pager`).
macOS tools are BSD: in-place edits with Python or `sed -i ''`; GNU tools carry a `g` prefix; `shellcheck -x` every
shell script written.

## TODO.md

TODO.md lists postponed open work only: one short line per item that ends with the design behind it, as a file of
`docs/design/` and its headings (`[routes.md: Mixed-format parts]`); work done in the session of its decision gets no
line. Every heading there that says "Not built", "Partly built" or the like is named by a line; what nobody has agreed
to yet is named in the last section and is not built (tests/test_docs_consistency.py checks both directions).

The commit that does the work carries the TODO.md change with its code, tests and changelog entry: a finished item's
line is deleted, a half-finished item's line loses the part that is done. If that was forgotten, a small commit
afterwards fixes it; nothing is reverted or amended for it. A commit that adds items, or changes the plan, is a commit
of its own without a changelog entry, and no changelog entry lists a TODO line; the author is told afterwards what it
contained. Design, measurements and long explanations belong in `docs/design/`.

## Design documents

`docs/design/INDEX.md` lists one file per theme (tables, kits, routes, security, agents and so on). Each says what is
true now, what is built and where, what is open, the decisions still pending and the rules not to re-ask; its second
line names the pdfmd version it was last checked against. Read the theme file before working in its area. A commit that
changes a feature updates that file in the same commit, and an idea that is not built stays marked as a proposal, never
as current truth. The history of how a decision was reached is the maintainer's, outside this repository.

## The documentation site (`docs/site/`)

`docs/site/` is the tree of the documentation programme: a pdfmd parts book (`site.md` plus `parts/`) that one writing agent
at a time fills under `docs/site/GEMINI.md`, which wins over this file for that work. Other agents do not edit it, stage
its files or rely on it yet: until a page there is marked `verified`, README.md, `docs/reference.md`, `docs/recipes.md`
and `docs/design/` stay the documents to keep true, and a commit that changes behaviour still updates them.

## Changing code

`git status` is clean before an edit, so the last commit is the exact pre-edit state; no `.bak` copies. The change, its
CHANGELOG.md entry and the `PDFMD_VERSION` bump go into one commit; the entry starts "Pre-edit state: commit `<parent>`."
(the changelog's numbering starts at 2.0.0; the 1.x entries are a reconstruction and not reliable). Wrap an entry by hand at about 90 columns; length is fine: the cause, the fix, the tests and what was not verified belong in it. `python3 scripts/wrap_changelog.py --write` wraps what is left long (tests/test_wrap_changelog.py fails when a paragraph or list item exceeds 100 columns).

Every new warning, note or other diagnostic carries an id, the name `--mute` accepts (the `id` argument of `emit()`), and the build record (`--json`) reports it. `tests/test_diagnostic_ids.py` fails on a new one without an id; the list of old unnamed ones in `tests/unnamed_diagnostics.txt` may only shrink.

Every code change gets regression coverage in its area's test module, and the docs, `--help` and the guide change with
the behaviour (tests/test_docs_consistency.py checks drift). The same commit keeps every document that states the
behaviour true: the README, `docs/reference.md`, `docs/recipes.md`, the area's file in `docs/design/` and TODO.md (the
line for a finished item is deleted, one that the change touches is edited). An agent that finds a statement in any of
them that is no longer true fixes it in the commit it is working on, or adds a TODO line when the fix is larger; it
never leaves it for the next reader. A feature is not done when its first example works: try the
natural variants (case, spacing, optional outer bars, valid and repaired input, every writer, lists and parts, the
setting off) and say which were tried and what is left uncovered.

A number that changes behaviour (a ratio, a limit, a minimum, a margin, a cap) is a setting: a `pdfmd-options` key, a
`--setup` row, per table where a table can carry it, its default documented. A constant stays only when the author says
so or the situation presses (a file-format fact, a speed limit, no sensible knob); the author is told and the reason is
recorded. Every new flag or `pdfmd-options` key goes into lib/pdfmd_setup/inventory.py in the same commit: a `--setup`
row in lib/pdfmd_setup/registry.py with its `UNSET` words, or an `Omitted` entry with the reason
(tests/test_setup.py `Completeness` fails until it is in one of them).

## Versions and attribution

One minor (`3.N.0`) opens a feature line, however large, and only when the author says so;
every commit after it in that line that changes code, a feature, a setting or behaviour is a patch (+0.0.1) with
its own entry and bump: one commit, one version, one entry, never grouped, never folded into an earlier entry, even
before a release. Kits, tables and smiles get no minor of their own: each commit is the current line's next patch,
its entry tagged `[kits]`, `[tables]` or `[smiles]`. Only a fix to a bug that the unreleased version itself
introduced goes into that version's entry.

A commit that changes documentation only (README, `docs/`, `docs/design/`, the generated reference pages, CLAUDE.md,
AGENTS.md, TODO.md) keeps `PDFMD_VERSION` and gets no changelog entry at all, not even a lettered one (the same rule as
nulabreport and irspec; the author, 2026-12-13). A commit that changes no shipped code but is not documentation (tests,
a workflow) keeps `PDFMD_VERSION` and gets a lettered heading under the current version: `## v3.33.285a — date`, then
`b`, `c`. The letter lives only in CHANGELOG.md (as a version it would be a PEP 440 pre-release); the tests that read
the changelog skip lettered headings. Tests-only commits keep their lettered entry and never bump the version (the author, 2026-12-14; the same rule in pdfmd, nulabreport and irspec).

Colophon is everything in `gui/`: the Mac app `gui/mac/`, the Windows shell `gui/win/` and the web page `gui/web/`. It has one
version, `0.4.N`, the same on every platform; its source is `appVersion` in `gui/mac/Sources/Settings/Settings.swift` (the author,
2026-12-17), and the page carries the same number in `gui/web/index.html`. A commit that changes `gui/` only keeps
`PDFMD_VERSION`, bumps Colophon's patch number and gets a lettered entry (`## v3.35.84c — date — Colophon 0.4.19`), also when it
changes the page, which pip installs (the author, 2026-12-24). A commit that also changes `pdfmd.py` or a package in `lib/`,
`lib/pdfmd_serve` included, bumps pdfmd as above and its heading carries the Colophon number too. The Colophon number sits at the
end of the heading, so `grep 'Colophon 0\.4\.5\b' CHANGELOG.md` finds the entry. Tests-only, workflow-only and docs-only commits
do not bump Colophon. A minor of the family (`0.5.0`) is the author's call, as for pdfmd.

The subject of a commit with a version starts with `v` and the number, as the changelog heading does: `v3.35.93: what
changed`, `v3.35.93a: ...` (the author, 2026-12-23); a commit without a version of its own names the file or area.
Commits use the repository's identity, never `--author` or a `git config` change. From 3.34.0, a commit written by one
agent and reviewed and landed by another carries the writer's trailer and then `Reviewed-by: <Agent> <Model> <address>`
for the reviewer, but only when that agent really read the work (a report on it and the hunks the report cites, or the
diff); a batch landed on a green mechanical check alone carries none. Commits before 3.34.0 stay as they are.

## Layout and the core

The `pdfmd_*` packages live in lib/, except the page `gui/web/`, which ships as `pdfmd_web`; pdfmd.py, tests/, scripts/ and the docs stay in the root. A checkout works because
pdfmd.py puts lib/ on `sys.path`; the wheel and the zipapp carry the packages. A new package goes into pyproject.toml
(`packages`, `package-dir`) and `PACKAGES` in scripts/build_zipapp.py (tests/test_packaging.py checks). A test that reads
a shipped file builds its path as `ROOT / "lib" / "pdfmd_x" / ...`.

Build each new feature so that it could leave the core: its own package, one narrow seam to pdfmd (few `core.NAME`
reads, listed in the package's docstring), no imports from other feature packages, its own test module. Kits may become
pdfmd's plugin or extension model, with a kit that runs code flagged as such; a feature that moves out later should be
a copy and a loader, not a migration like the one that filled the 3.33 line.

pdfmd.py is a launchpad (799 lines at 3.35.88): imports, the loading and binding machinery, the state that must stay a
module global, worker-state transfer, `main()` and the Python API. The split that made it so is done; SPLIT.md is its
record and keeps the method (callers first, hubs last, moves separate from fixes; `scripts/split_spec.py`,
`split_move.py`, `split_check.py`). New code goes into the package of its feature, even when the caller still sits in
pdfmd.py; a fix to code in pdfmd.py may stay in place. `wc -l pdfmd.py` before and after is part of every review, and a
commit that makes it longer says why in its entry.

A package that needs pdfmd's state uses `from pdfmd_base import core` and reads, writes or deletes `core.NAME` when it
runs; pdfmd.py binds that proxy to itself (`pdfmd_base.bind()`). A package never imports pdfmd: run as a script it is
`__main__`, and a second import is a second copy with its own state. Names that live in packages are served through the
names table (`names("pdfmd_x.role", "a b c")`, `pdfmd_base.names_into()`): pdfmd.py's `__getattr__` loads the package
on first read. A name is either a module global or a table entry, never both, never registered twice; tests patch the
pdfmd name, so calls to patchable names go through `core` even inside a package. `deferred()` remains for the nine
stand-ins whose pdfmd name differs from the package's (SPLIT.md lists them).

Load only what the run needs: a package is imported at start only when every run uses it; heavy standard-library modules
(`urllib.request`, `ssl`, `http.server`, `tarfile` ...) are imported inside the package that uses them. Check a change
with `python3 -c "import sys; sys.argv=['pdfmd','--version']; sys.path.insert(0,'.'); import pdfmd; print(sorted(sys.modules))"`
(194 modules at 3.35.88) and a timed `python3 scripts/pdfmd --version`. A move or refactor is proved by
`scripts/split_check.py` (SAME, with `--extra` builds that reach the changed code through its real call site).

## Verifying

Run the checkout (`python3 pdfmd.py` or `python3 scripts/pdfmd`); an installed pdfmd is a separate copy, and
`pdfmd --version` says which ran. scripts/pdfmd imports pdfmd.py so Python caches its bytecode (tests/test_launcher.py
covers it, with the `__main__` guard that `-b -j` workers need). External launchers and symlinks that point at the
checkout are not repository work: leave them alone.

When a document's output does not match what its source predicts, reach for `--verbose` first: it prints pdfmd's own
discovery decisions and the exact Pandoc/Quarto command (`log_cmd()`); discovered metadata, preambles and pdfmd's own
filters are often the cause. A fix that touches how pdfmd builds its Pandoc command is verified through pdfmd itself,
not through the Pandoc or LaTeX command it makes: the v2.0.0 table-width bug looked fixed in the generated `.tex` and
was not.

pdfmd is a shared dependency of unrelated pipelines: a fix for one document can break another. Check the case that
motivated it and a deliberately hostile one (the table-width fix: the natural-width table and an overflowing one).

Tests: the touched modules, plus test_setup and test_docs_consistency for a setting or help text and test_packaging for a
new package. The full suite before a push to `main` (a release) or when asked, not for every edit and not before a run
on `ci`, where GitHub runs it (the push alone starts nothing: `gh workflow run test.yml --ref ci`):
`python3 scripts/test_parallel.py [-j N] [--failed-only] [PATTERN ...]` runs modules in parallel, each with scratch
config, cache, data and temp folders (`--own-tex-cache` isolates TEXMFVAR); serially
(`python3 -m unittest discover -s tests`) it takes an hour or more. A test that fails only under load is a race in the
test or a bug: find out which before changing either. The end-to-end tests run pdfmd with an empty PATH, which is how
"no Pandoc" is tested. CI's native jobs run every test on Python 3.9 and later without Pandoc: a new test that needs a
tool skips without it, and uses no newer Python feature. A module that gets new tests is also run once with a
`PATH` without Pandoc (`PATH=/usr/bin:/bin PYTHON -m unittest tests.test_x`). Long jobs run in the background with their output and exit
status in a scratch log.

## Generated code and the native tier

lib/pdfmd_inkmd/ is a generated copy of the PyPI package inkmd (the built-in renderer used without Pandoc or a PDF
engine). Never edit it by hand: change scripts/vendor_inkmd.py and regenerate (`--version X.Y.Z`; `--check` reports
drift), then run `PDFMD_GOLDEN=1 python3 -m unittest discover -s tests` and read what changed in the output. The native
tier's rendering (`normalise_gfm()`, math as text, `convert_native()`, `math_lines()`, paper tables) is in
lib/pdfmd_native/; its selection (`native_possible()`, `NATIVE_ENGINES`, `native_run_note()`) and the lost-features
prompt in lib/pdfmd_engines/native.py; `NATIVE_LOST` is state in pdfmd.py. md2pdf (`pymd2pdf`) is optional, not vendored.

lib/pdfmd_yaml/ is a generated pure-Python copy of PyYAML with its MIT licence; it never shadows an installed `yaml`.
Never edit it by hand: change scripts/vendor_pyyaml.py and regenerate against the installed PyYAML (`--version X.Y.Z`;
`--check` reports drift). C extensions are omitted.

## Colophon and the web UI

Read gui/mac/README.md and gui/web/README.md before changing either. gui/mac/ is the Swift app, gui/web/ the web UI,
lib/pdfmd_serve/ the JSON core; pdfmd's logic stays in pdfmd, never in the GUI (the one accepted exception is the Mac equation popup, `Pop/`, which renders LaTeX itself for speed).

The syntax table (gui/web/syntax/syntaxes.json and cases.json) is shared by Python's reference test, JavaScript's
engine.js (node and the page) and Swift's Highlighter: use their common regex subset (no `\w`, `\d`, `\s`, `\b`, no
flags, named groups or cross-line matches; fixed-width lookbehind only). After an edit: `python3
gui/web/tools/sync_syntax_fixture.py`, test_syntax_table, the page selftest, and `gui/mac/build.sh` with
`pdfmdedit --smoke-syntax`. Menus and keys are gui/web/commands.json, for the page and the Mac alike: after an edit run the same
sync script, test_command_table and `pdfmdedit --menus`; a new key is chosen for the Mac and Windows at once. gui/mac/build.sh builds without launching; the headless `pdfmdedit --smoke-*` checks open no
window. `--install`, launching the app, `--live-pdf` and `--live-studio` only when the author asks. What was not checked
by hand on screen (windows, save panels, visual behaviour) is reported as "not verified by hand".

## Releases

A push to `main` is a release: .github/workflows/publish.yml runs the Windows/macOS/Linux tests and then, only if they
pass and `PDFMD_VERSION` is not on PyPI yet, builds, uploads `pdfmd-cli` and tags `vX.Y.Z`; without a version bump it
publishes nothing, so a release whose only news is Colophon's page (`gui/web/`, which the wheel carries) needs one bump of pdfmd. The same run builds the container images (docker.yml: four variants, two architectures,
smoke-tested; a change to docker/ is tried with the push off or with `docker/smoke.sh IMAGE`). Do not rename
publish.yml or the `pypi` environment: PyPI's trusted publisher is registered to them. The release jobs commit
Formula/pdfmd.rb and bucket/pdfmd.json back to `main` as a bot, so GitHub's `main` is then ahead: pull
(`--ff-only`, or `--rebase` with local commits) before the next push. `main` is pushed only on the author's go.

## Reporting

Report what happened, plainly: which tests ran and how many failed (quote the failure), what was skipped and why, what
was not verified. Never call something passing that was not run.

## Working under a task brief

This section is for an agent that was given a task brief (a delegated batch). The brief is the mandate: its items and
nothing else, and where it is stricter than this file, it wins. The orchestrating agent reviews and lands the work.

- Work only in the worktree and the scratch folder the brief names; never in another checkout or worktree.
- Commit only on your branch, one commit per item with the version and trailer the brief gives. No push, tag, merge,
  rebase, amend, reset, stash or branch switch.
- A choice that the brief, the recorded decisions and this file do not settle: stop that item, leave nothing of it in
  the tree, and report the options with a recommendation; go on with the items that do not depend on it.
- Expect a sandbox: what cannot run there (sockets, the real caches, GUI apps, the network) is listed in the report, not
  worked around.
- Keep a log in your scratch folder and end with a short report a reviewer with a small context can read: per item the
  hash, the version, one sentence, the tests (failing before, passing after), and anything skipped, with its options.
