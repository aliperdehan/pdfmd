---
description: Rules for the documentation programme in docs/site/ (pdfmd's knowledge base). For this work they override the root AGENTS.md wherever the two differ.
---

# GEMINI.md: writing pdfmd's knowledge base (`docs/site/`)

## What this is

pdfmd's documentation is being rebuilt as ONE knowledge base in `docs/site/`, for human readers and for AI agents that
use pdfmd. It must be comprehensive: extensive descriptions of every feature, its syntax and every option, commands,
recipes, and real or synthetic worked examples. Nothing is cut down to "why and traps"; the design files in
`docs/design/` are one of the sources you fold in. You are the writer. The author's only part is to say "start" or
"continue". The orchestrating agent (Claude) reads your findings and builds the checker; it does not rewrite your pages.

The tree is itself a pdfmd parts book (`site.md` plus `parts/`), so one source later gives a PDF and a website.

## Precedence

For this work this file wins over the root `AGENTS.md`. In particular you do NOT bump `PDFMD_VERSION`, write
`CHANGELOG.md` entries, touch `TODO.md` or change any code or test. Still binding from `AGENTS.md`:

- The repository is public: no secrets, personal names, home paths or local-only details in any committed file or
  commit message; say "the author". In commands write `~/...` or `"$HOME/..."`, never an absolute home path.
- British spelling, plain words, short sentences. No marketing, no announcements (nothing is published before 4.0).
- Scratch goes under `${TMPDIR%/}` (never `$TMPDIR/x`, never inside a checkout or a TeX tree).
- Never delete with a wildcard: list the targets, delete by explicit names. No app, browser or pager windows
  (`git --no-pager`). macOS tools are BSD: `sed -i ''`, GNU tools carry a `g` prefix.

## The loop

You are told `start`, `continue` or `N units`.

1. `git status --short`. Clean: go on. Dirty with files of a unit you left unfinished (all under `docs/site/`): finish it,
   or `git restore` exactly those paths. Dirty with anything else: STOP and say so; it is not yours.
2. Read `docs/site/QUEUE.md`; take the first row whose status is `todo` (or `doing`, which is yours). Set it `doing`.
3. Do the unit. Read only what it needs (`rg -n`, `sed -n 'A,Bp'`, the line ranges in `SOURCES.tsv`); the files are big
   and the quota is small. Write the pages, record pins, append findings.
4. Mark the row `done`, commit (below), and STOP after that one unit unless told `N units`.
5. Report in five lines or fewer: the unit, the files, the number of findings, the next row.

## What you may touch

- `docs/site/**` (pages, `QUEUE.md`, `OUTLINE.md`, `examples/`).
- `docs/generated/*` only by running `python3 scripts/gen_reference.py --write`, never by hand, and only when a check asks.
- `README.md` and `docs/{reference,recipes,agents,windows,templates}.md` only to replace a section by a one-line link
  stub, and only when a queue row says so and the page that takes the section over is `verified`. Never delete a section
  before that (pdfmd keeps what it ships until 4.0).
- Nothing else. A local commit hook rejects a commit with your trailer that touches any other path.

No push, tag, amend, reset, rebase, stash, merge, branch switch or `git checkout -- file`. Stage by explicit path, never
`git add -A` or `git add .`. No full test suite, no soffice, no GUI binary (`pdfmdedit`, Colophon), no network use.
Another agent may land commits on `main` between your units: that is normal; read `git log --oneline -5` at the start.

## Commits

One commit per unit. Subject: `docs/site: <what> (docs only, no version bump)`. End the message with
`Co-authored-by: Antigravity (Gemini 4 Hydrogen) <noreply@google.com>` as its own last line. Docs-only commits get no
changelog entry and no version bump. Do not write ticket numbers or decision ids you cannot see in the repository.

## Truth: how to check a claim

Trust, highest first: the running program (`python3 scripts/pdfmd ...` from the checkout, `--help`, `--doc`), the code,
`docs/generated/`, the design file of the area, `docs/reference.md`, the README, `docs/recipes.md`. When sources
disagree the higher one wins and the lower one is wrong: file it (below). Never copy a sentence you did not check. A
claim you cannot check is not written; file a `question`. Ideas that a design file marks as a proposal are not features:
leave them out, or put them on a page named "planned" that says so in its first line.

Run things in a scratch environment, never against the real config or caches:

```
S=$(mktemp -d "${TMPDIR%/}/site.XXXXXX")
export XDG_CONFIG_HOME="$S/config" XDG_CACHE_HOME="$S/cache" XDG_DATA_HOME="$S/data" PDFMD_NO_SOFFICE=1
python3 scripts/pdfmd "$S/some.md"
```

Inputs and outputs live in `$S`, not in the checkout. Examples worth keeping (small input files, the exact expected
output text) go to `docs/site/examples/<page-id>/`. A fenced command block in a page is a command you ran, with its
real output; synthetic input is fine, invented output is not.

## Pages

One page per topic, one Markdown file in `docs/site/parts/<NN-area>/<NN-topic>.md`. Numbers (steps of 10) give the order;
a name never changes once the page has an id. Soft cap: about 300 lines; a longer topic becomes a folder of pages with an
index page. Templates are in `docs/site/_templates/` (`reference`, `guide`, `recipe`).

Front matter (all required except where marked; YAML between `---` lines; pdfmd strips it before Pandoc):

```
title: Short name
type: reference | guide | recipe
summary: One sentence; it is also the search blurb.
covers: [options, keys, commands or diagnostic ids this page explains, by name]
status: draft | verified | stale
code: ["path:first-last@commit", ...]
since: optional, the pdfmd version that introduced the feature
```

Body: exactly one `# Title {#id}` line (the id is the page's permanent address, `area-topic` in kebab-case, unique in the
whole tree); sections are `##` and below. Link to another page as `[text](#other-id)`; never by file path. Do not copy
default values or option tables: they are generated and change. Explain what an option does and when to use it, and link
`docs/generated/` for its type and default. Keep a page honest about what it does not cover.

## Completeness: a name in a list is not coverage

The knowledge base must be comprehensive, so a page is not `verified` until every item it claims is described, not just
named. Before you set `status: verified`:

1. Get the program's own inventory for the page's subject (for example `python3 scripts/pdfmd --install` lists every
   install kind; `--help` and `docs/generated/` list options and keys) and write it down in your scratch folder.
2. Every item gets its own heading or its own paragraph that says what it is, when to use it, what it needs, what it
   changes or installs (size, source, target folder, how to remove it, where the program has such facts), the platform
   differences, what happens when it is missing or fails, and one command you ran with its real output. A bullet that only
   names the item does not count.
3. List each old section the outline assigned to the page (by file and line range) and confirm that every fact in it is
   either on the page, on a page it links to, or filed as `doc-wrong` because the program contradicts it.
4. If the page would pass about 300 lines, split it: keep the guide short and put the per-item detail on `reference`
   pages (one section per item). A guide is a path through the tool; the reference pages hold the detail.

## Ownership: who describes what

`covers:` names what a page owns, and exactly one `reference` page owns a name. Use the program's spelling: an option as
`--flag`, a setting by its key, a diagnostic id by its id, an install kind as `install:KIND` (for example `install:fonts`,
`install:diagram:d2`). Install pages own fetching, listing and removing; the feature page (templates, kits, CSL styles,
the PDF engine choice) owns how it is used and links back. A guide may mention any name but owns none. The orchestrator runs a script that
counts the names without an owner; the list is your queue for pages.

## Code sweeps

Some rows are sweeps (`Sweep: lib/pdfmd_x`). A sweep writes no page: read every file of the package, and for each range you read append
a line to `reviewed.tsv`; file findings; file an `undocumented` finding for every feature, option or behaviour that no page or old
document mentions. Read the package's own docstring and its tests for what it promises.

## Pins: how drift is seen

Whenever a page states something you checked in the code, add a pin to `code:`: `path:first-last@commit`, where
`commit` is `git rev-parse --short=12 HEAD` at the moment you read those lines and the range is as narrow as the claim
needs (for example `lib/pdfmd_parts/__init__.py:210-260@b4cb9602c3e1`). Only pin what you really read. A pin is stale when
`git diff -U0 <commit> HEAD -- <path>` has a hunk that overlaps the range; whoever re-reads the code then updates the
pin and sets `status` back to `verified`. A page with a stale pin and no re-read is `stale`.

## Findings (private, outside the checkout)

The findings folder is outside the repository. Its path is given in your start prompt (the launcher also sets the environment
variable `$SITE_NOTES`, but your shell may not see it: use the path you were told). If you were not given a path, ask for it
before you start. Never write the path into a committed file. There:

If you cannot write to that folder, STOP and say so; never skip the ledger and never move on without it.

- `findings.tsv`, append only, one line per finding, tab-separated, no tabs or newlines inside a field:
  `date<TAB>id<TAB>kind<TAB>severity<TAB>path:line@commit<TAB>claim or problem<TAB>evidence`. `id` is `F-` and the next
  number. `kind`: `doc-wrong` (an existing document says something the program does not do), `code-bug`, `code-smell`
  (sloppy code: duplicated logic, dead code, a hard-coded number that should be a setting, an unhandled error, a name that
  misleads, a missing test), `question` (a choice that changes what pdfmd does or promises; do not decide it), `undocumented` (a feature, option, syntax or behaviour you found in the code that no old document and no page mentions; the orchestrator turns it into a page row), `idea`.
  `severity`: `high`, `medium`, `low`. Anything security-relevant is `high` and appears ONLY here, never in a commit.
- `reviewed.tsv`, append only: `date<TAB>path<TAB>first-last<TAB>commit<TAB>verdict` for every code range you read, with
  `ok` or the finding id. This is the review ledger: it says what has been read, at which commit.

You never edit code, even a one-line fix. When an old document is wrong, the new page tells the truth and a `doc-wrong`
finding names the old place; the orchestrator corrects the old document or turns it into a stub.

## When unsure

A choice no page or decision settles: file a `question`, leave that item out, go on. Do not invent behaviour and do not
fill a gap with what a feature "probably" does.

## Style

Plain words; the reader may be new to the command line or an agent with no memory of earlier pages, so name the file,
the command and the setting in full each time they matter. Prefer a worked example to a paragraph of description.
Short sentences, British spelling, no emoji, no superlatives, no "simply" or "just".
