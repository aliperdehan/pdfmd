# Pages written by the local model

Some pages under `docs/site/parts/` were first written by a local model, Qwen4-35B-A3B (a 2-bit quantisation, run offline on the
author's laptop), instead of by a hosted agent. You can tell them by the trailer of their commit:

```
Co-authored-by: Qwen4-35B-A3B (local, UD-IQ2_XXS) <noreply@localhost>
```

`git log --grep 'Qwen4'` lists them. This note says what that means for a reader or an agent that works on such a page. The writer
was retired on 22 December 2026: no new pages come from it, and its scripts survive only in the author's own version history. The
model files, the run logs and the full measurements are kept by the author outside this repository; ask the author for them.

## How such a page was made

The model works alone in a clone of this repository, in a sandbox without network access, on one row of `docs/site/QUEUE.md`
and under the rules of `docs/site/GEMINI.md` (plus a short file of its own). Three stages: investigate, write, check and commit.
It may only commit under `docs/site/` (and a few named documents), with a subject ending `(docs only, no version bump)`; a commit hook
refuses anything else. Its commits are landed here as patches, with the repository's identity as author. A run takes two to four hours.

## What was checked, and what was not

- A mechanical review of each page: front matter, pins that exist and are narrow, links, the ledgers, every fenced command re-run in a
  sandbox and compared with the page, the commit's trailer and paths.
- A hand check of 11 to 15 factual claims per page against the code. Over four pages: 48 of 50 exact, one loosely attributed, one wrong
  (corrected).
- **2026-12-22**: an independent audit read every claim of all four pages (`basics-finding`, `install-diagrams`, `install-math`,
  `tables-widths`) against the code and dry-run output, re-pinned every range at `2ea71887cbe0`, and made 37 corrections (11, 10, 7
  and 9). Real `--install` / `--uninstall` commands without `--dry-run` were not re-run.

## Known weak spots

The facts were mostly right; the bookkeeping was not. Check these first on a page written this way:

- front matter values that contain a colon without quotes (the YAML does not parse);
- a pin or a `reviewed.tsv` row with several line ranges (the rule is one `first-last` range);
- links to ids that no page or queue row has, and `covers` names the program does not know;
- findings filed for things that are only progress notes;
- pins that end past the end of the file;
- examples that print a placeholder (`{data}`) or need files that the page does not show.

`--install KIND` without `--dry-run` really installs: use `--dry-run` and scratch `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and `XDG_DATA_HOME`.
