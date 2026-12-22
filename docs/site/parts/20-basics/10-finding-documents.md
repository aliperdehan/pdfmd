---
title: Finding documents and priority
type: reference
summary: How pdfmd finds a document by name, and how it chooses one when a folder holds several Markdown files.
covers:
  - --which
  - --newest
  - --all
  - --include-never
  - --translit
  - --no-auto:lookup
  - --no-auto:priority
  - options.ranking
  - options.auto
  - priority
  - lookup-fuzzy
  - priority-duplicate
  - priority-never
  - ranking-choice
  - ranking-generated
  - ranking-invalid
  - ranking-scope
  - ranking-selection
status: draft
code:
  - lib/pdfmd_lookup/__init__.py:147-166@2ea71887cbe0
  - lib/pdfmd_lookup/__init__.py:199-247@2ea71887cbe0
  - lib/pdfmd_lookup/__init__.py:251-289@2ea71887cbe0
  - lib/pdfmd_lookup/__init__.py:292-314@2ea71887cbe0
  - lib/pdfmd_lookup/find.py:17-124@2ea71887cbe0
  - lib/pdfmd_lookup/find.py:144-199@2ea71887cbe0
  - lib/pdfmd_unicode/document.py:312-322@2ea71887cbe0
  - lib/pdfmd_ranking/rules.py:21-41@2ea71887cbe0
  - lib/pdfmd_ranking/rules.py:374-417@2ea71887cbe0
  - lib/pdfmd_ranking/choose.py:102-259@2ea71887cbe0
  - lib/pdfmd_ranking/choice.py:26-157@2ea71887cbe0
  - lib/pdfmd_ranking/choice.py:160-230@2ea71887cbe0
  - lib/pdfmd_run/__init__.py:468-482@2ea71887cbe0
  - lib/pdfmd_run/__init__.py:886-910@2ea71887cbe0
  - lib/pdfmd_args/__init__.py:754-759@2ea71887cbe0
  - lib/pdfmd_args/__init__.py:1284-1341@2ea71887cbe0
  - lib/pdfmd_metadata/__init__.py:630-635@2ea71887cbe0
---
# Finding documents and priority {#basics-finding}

When you run `pdfmd` with a name, pdfmd has to turn that name into a file. When you run it with no name in a folder that
holds several Markdown files, it has to choose one. This page covers both: how a name is matched to a file, and how a
folder of files is ranked and picked.

## Finding a document by name

`pdfmd report` looks for a file called `report.md`. It does not need the extension: `pdfmd lecture` finds `lecture.md`
just as well. The name may be a path to an existing file, a wildcard (`pdfmd '*.md'`), or a plain name. pdfmd tries the
exact forms first and silently; only a guess prints a warning.

The lookup order, from the strictest to the loosest:

1. **Alias.** A document can declare one or more names in its front matter:
   `pdfmd-options: {alias: doc1}` (or `aliases:`, a single name or a list). A bare `pdfmd-title: doc1` line is also read as an alias.
2. **File name.** The stem of the file, without its extension.
3. **Title.** The `title:` front matter field, or a `% title` line when there is no front matter. Titles are matched
   ignoring case, spaces, `_ - . :`, accents and script.
4. **Looser spelling.** Exact matches (alias, then file name, then title) are retried with a looser key that merges
   common variants: `c`/`k`/`q`, `i`/`y`/`j`, `v`/`w`, `sh`/`ş`/`ш`, `ё`/`е`, Kazakh `қ`=`q`=`k`, `ү`/`ұ`/`у`=`u`,
   `ы`/`і`=`i`. Strict Cyrillic matching already runs in steps 1 to 3.
5. **Start of a name or word.** A query of at least three characters may match the start of an alias or file name,
   then a title (strict, then looser spelling), and then the start of a word inside any of them (strict, then looser
   spelling). `pdfmd lect` finds `lecture.md`.

The first tier that produces a hit decides. If more than one document matches in the same tier, pdfmd stops with an
error listing them; it never picks between them.

Steps 1 to 3 print the `AUTO MD` line and build (an exact file path, wildcard, or stem matched directly returns
silently). Every looser guess prints a `WARN` saying what it matched, so you can see that pdfmd did not find the exact
name:

```text
$ pdfmd lect --to html -o out.html
WARN  'lect' is not a file name; using lecture.md (the start of its alias or file name: file name). Name it exactly, or pass --no-auto lookup, to stop pdfmd guessing.
AUTO: READER. Use --verbose to see in full
OK    lecture.md > out.html  in 0.53 s
```

### Scripts and romanization

Cyrillic names (Russian, Ukrainian, Belarusian, Kazakh) are always understood: pdfmd maps Latin spellings to Cyrillic
and back without any setting. Other scripts are found by typing them in Latin letters only when a romanization pack is
turned on, with `--translit PACKS` or the `PDFMD_TRANSLIT` environment variable. The built-in packs are `greek`,
`armenian`, `georgian`, `hebrew`, `arabic`, `hangul` and `kana`. The `han` pack needs `pypinyin` or `anyascii`, and
`other` (every other script) needs `anyascii`; install them with `pdfmd --install translit`.

```text
$ pdfmd --translit list
Romanization packs (names in other scripts, found by typing them in Latin letters):
  cyrillic   always on: Russian, Ukrainian, Belarusian, Kazakh (built in)
  greek      ready                                        Greek
  armenian   ready                                        Armenian
  georgian   ready                                        Georgian
  hebrew     ready                                        Hebrew
  arabic     ready                                        Arabic
  hangul     ready                                        Hangul
  kana       ready                                        Hiragana, Katakana
  han        needs pip install pypinyin (or anyascii)     Han
  other      needs pip install anyascii                   all the rest
Turn them on with --translit greek,hangul (or all), or PDFMD_TRANSLIT=greek,hangul.
```

With a pack on, a Latin query finds a name in that script:

```text
$ pdfmd --translit greek --which tyche
AUTO MD    Τύχη.md  ('tyche' = its file name, ignoring case, spaces and punctuation)
tyche  ->  Τύχη.md
```

The same rule finds a section by heading (`pdfmd 'notes#tyche'`). To make a pack permanent, put it in your config file:
`translit: [greek, hangul]`.

### Turning the lookup off

`--no-auto lookup` turns off fuzzy and partial-name guessing: alias, title, prefix and word matches are skipped. Exact
Latin↔Cyrillic spelling candidates (and the legacy `Пробный ` prefix) still run unless `--translit none` is also passed.
It is a command-line switch only; a document's own `pdfmd-options: no-auto` cannot turn it off, because the lookup is
still busy finding that very document. With it on, a partial name is never found:

```text
$ pdfmd --no-auto lookup --to html lect -o out.html
Could not find Markdown file for 'lect'. Available: lecture, notes, report, report.final, report_draft, τύχη, глюкоза
```

An exact name still works with the lookup off (`pdfmd report --no-auto lookup` builds `report.md`). The lookup is a
single-file lookup: `-b` and `-r` are unaffected by it.

## Choosing one of several documents

A bare `pdfmd` in a folder with several Markdown files chooses one and prints the `AUTO MD` line:

```text
$ pdfmd --to html -o out.html
WARN  2 Markdown files tie (priority: 2): report.final.md, report.md; using report.md, the newest (2026-12-22 04:32). Give one a `priority:`, or set `ranking: {by: [priority]}` to make a tie an error.
AUTO MD    report.md  (over lecture.md [no priority], notes.md [priority: never], report.final.md [tie, not the newest], report_draft.md [priority: draft], Τύχη.md [no priority], Глюкоза.md [no priority])
AUTO: READER. Use --verbose to see in full
OK    report.md > out.html  in 0.56 s
```

`never` documents leave the list first. Next, a family whose members set no priority collapses by **name** (`names:
family`, the default). Everything left is ranked by **priority**, and equal tops are settled by `by` (default:
**age**, newest first). Priority is written in the front matter, either at the root (`priority: 2`) or inside
`pdfmd-options` (`pdfmd-options: {priority: 2}`). The words and numbers pdfmd understands are:

- **final / last / max** (and degrees such as `FINAL!!!` or `final67`) rank above every number.
- **A number** ranks by value; a higher number wins.
- **draft / wip / old / backup / copy / tmp / test / 0** rank below every other candidate document. A draft builds when
  it is alone.
- **never / ignore / skip / exclude / negative** leave the document out of the list. A bare `pdfmd` skips it, but
  `pdfmd NAME` still builds it.
- **none / null / nil / nill / `~` / empty** count as nothing written (the `unset` class).

A priority written in any member of a family switches names off for that family. Equal tops are settled by the newest
file, with a warning; identical modification times stop with the list. An invalid priority value prints a warning and
counts as if it were not set. An exact name always overrides the choice.

### Names settle versions

Names rank which *version* of a document wins: `final`, `rewritten` or `v3` beats a bare name, while `draft`, `wip`,
`old`, `backup` or `copy` loses. Names are only consulted when both documents are there; `lab2` is never a version of
`lab`. A name is a trailing word of the file stem that a ranking class recognises.

### Ties and the `ranking` setting

When two documents have the same priority, the `ranking` setting decides. Its two main keys are `classes` (named groups
of words) and `ladder` (the order of the classes, low to high). The default ladder is
`[never, draft, unset, revised, numbers, final]`. A class is a list of words (`[final, last, max]`) or a mapping with
`words`, `ordered`, `degrees`, `exclude`, `names`, `above` and `below`. `{n}` stands for a number (`v{n}`). The keys
`names` (`family`, `folder` or `off`) controls whether trailing version words collapse families or rank unprioritised
files across the folder; `by` (criteria from `priority`, `newest`, `oldest`, `name`; for example `[priority, newest]`,
`[priority, oldest]`, `[priority]`, `[newest]`) controls how ties are broken. `by: [priority]` makes a tie an error;
`by: [newest]` ignores priority.

Settings are read only when there is a choice, and the nearest place wins: the document's own front matter and any
metadata file named after that document (`pdfmd-options: {ranking}`, classes and ladder only), then folder by folder
upward (`.pdfmd/ranking.yaml`, shared local metadata in the document folder, the folder's `metadata.yaml`, the folder's
settings), then the per-install config, the user's `ranking.yaml` and the user config. A nearer ladder, `names` or
`by` replaces a farther one; classes merge by name. `inherit: false` stops the climb. Two documents defining the same
class or ladder differently print a warning and the newer wins.

### Flags that change the choice

- `--newest` builds the most recently changed file whatever the priorities say (only `never` keeps a document out).
- `--all` (or `--include-never`) counts the `never` documents too, as if they had written nothing.
- `-b`, `-r`, `--merge` and `--view` leave the `never` documents out as well; `--all` (or `--include-never`) brings
  them in.
- `pdfmd -w` keeps the chosen document when it watches a folder.

## Turning the choice off

`--no-auto priority` brings back the list-and-stop behaviour: a bare `pdfmd` stops with the list of Markdown files and
builds none of them. The same can be set in a folder's `.pdfmd/config.yaml`:

```yaml
options:
  auto:
    priority: off
```

or `options: {no-auto: [priority]}`. With it on, a bare `pdfmd` stops:

```text
$ pdfmd --to html -o out.html
Multiple Markdown files found: lecture.md, notes.md, report.final.md, report.md, report_draft.md, Τύχη.md, Глюкоза.md
Specify one file, use -b to convert all separately, or use -r to combine them.
```

## `--which`: see what pdfmd would do

`pdfmd --which` shows every Markdown file in the folder with its priority, name suffix, verdict and modification time,
then the rules in force and the files they came from. It builds nothing.

```text
$ pdfmd --which
WARN  2 Markdown files tie (priority: 2): report.final.md, report.md; using report.md, the newest (2026-12-22 04:32). Give one a `priority:`, or set `ranking: {by: [priority]}` to make a tie an error.
WHICH  bare pdfmd in . builds report.md
       lecture.md       left: no priority          nothing set                   2026-12-22 04:14
       notes.md         left: priority: never      priority: never               2026-12-22 03:56
       report.final.md  left: tie, not the newest  priority: 2; name: final      2026-12-22 03:56
       report.md        BUILT                      priority: 2                   2026-12-22 04:32
       report_draft.md  left: priority: draft      priority: draft; name: draft  2026-12-22 03:56
       Τύχη.md          left: no priority          nothing set                   2026-12-22 03:58
       Глюкоза.md       left: no priority          nothing set                   2026-12-22 03:58
RULES  from the built-in default
       names: family   by: priority, newest
       never    never = ignore = skip = exclude  (leaves the list)
       draft    draft = wip = old = backup = copy = tmp = test = 0
       unset    no priority written (none = null = nil = nill = ~)
       revised  new = updated = rewrite = rewritten = revised = v{n} = rev{n} = version {n}
       numbers  0, 1, 2 ... by value; a negative number is the same as never
       final    final = last = max  (degrees: repeats and a glued number count)
```

`--newest`, `--all` and `--no-auto priority` act in `--which` as they would in a build. With a name, `--which` says
which file each name finds:

```text
$ pdfmd --which report
report  ->  report.md
```

## What is never a candidate

pdfmd's own output is never a candidate: `report.assembled.md`, `report.gfm.md`, `report.ascii.md` and
`report.ascii.gfm.md` beside `report.md`, any file carrying the `pdfmd-assembled` mark, and hidden files (all files are
kept if that leaves none). A `never` written in a file *name* (`report_ignore.md` beside `report.md`, with no
`priority:` on either) hides it from a bare `pdfmd` only.

## Pitfalls

- `--no-auto` takes a list of kinds, so it swallows the word that follows it. `pdfmd --no-auto lookup lect` fails with
  `Unknown --no-auto kind(s): lect`. Put the flag before another option (`pdfmd --no-auto lookup --to html NAME`) or
  after the name (`pdfmd NAME --no-auto lookup`), and remember that with the lookup off a partial name is never found.
- A `never` document is still built when you name it (`pdfmd notes`), so a `never` in a name does not protect it from a
  direct build.
- Two documents of equal priority with the same modification time stop with the list; give one a `priority:` or set
  `ranking: {by: [priority, newest, name]}`.

## Related

- [Output filenames and `--no-rewrite`](#basics-output-names)