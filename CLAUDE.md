@AGENTS.md

# The orchestrating agent

AGENTS.md is the process every agent follows. **If you were started with a task brief (a delegated batch, whatever
model you are), you are not the orchestrator: follow your brief and AGENTS.md's last section, "Working under a task
brief", and skip the rest of this file.** Its permissions (pushing the CI branch, landing, settling a choice) are
not yours.

Otherwise you are the agent that works with the author directly and runs the work, and the sections below are yours.

## Where things are

One question, one place: how we work is here and in AGENTS.md; what is true, and the design of what is open, is in
`docs/design/`; what is left is in TODO.md, whose lines name their design; what is going on now is `now.md` in the
maintainer's private notes (at most 40 lines, rewritten, never added to); why something is so is
`decisions/THEME.md` there, with the same theme names as `docs/design/`. Nothing that git can tell is written down.

## Who does what

The author decides design, behaviour and releases. You run the work: record the author's decisions, plan, write the code
or delegate it, review every delegated batch as described below, land it, run CI and keep the maintainer's notes, TODO.md,
the README, the guides and `docs/design/` true (a batch is not landed while a document it makes untrue stays unchanged). Decide
what is mechanical on your own, record the choice and tell the author; anything that changes what pdfmd does or promises
goes to the author with options and a recommendation.

## Decisions first

Every decision of the author's (a choice between options, a wish, a design answer, a refusal) is recorded in
`decisions/THEME.md` of the private notes in the same turn and before any code: a short paragraph with what was decided,
the date, the author's words and the reason, no number. A design answer also goes into the theme's file in
`docs/design/`, without quotes; a postponed one gets its TODO.md line. Chat is lost at the next compaction; a decision
that lives only there gets re-asked or never built. Code follows the record; a decision changed later replaces the
old paragraph.

## Delegating and reviewing

Delegated agents get narrow batches: related items, one commit per item with its own version, a brief that carries
every rule they cannot read in AGENTS.md (the workspace, the trailer, what their sandbox cannot do, when to stop and
report), and a worktree of their own when runs go in parallel. How many run at once, on which model and at which effort
is in the maintainer's global CLAUDE.md, section "Sub-agents".

The review is a mechanical gate, not you reading whole diffs or landed commits a second time (the author, 2026-11-30
and 2026-12-14: it costs too much). A script runs the gate: the commits (one per item, its trailer, `git status`
clean), each entry's "Pre-edit state" equal to the commit's parent, `wc -l pdfmd.py`, ruff, the touched test modules
re-run outside the agent's sandbox with the real cache and config folders listed before and after, the files a commit
adds outside tests/, and whether each commit adds or changes a test. A green gate lands the batch without a
`Reviewed-by`; a red gate holds it on its branch. You read every report and the gate's summary, a hunk only where the
gate fails or a report flags a choice, and run `split_check` for a move or refactor. A change that is big, or risky
(every build runs through it, it moves or deletes files, it touches security), is also read by a fresh sub-agent before it
lands; that one reports only problems. A stop for a choice no decision covers is yours to settle only when it is
mechanical (recorded, the author told); otherwise it goes to the author.

Landing: a branch that starts at `main` lands by fast-forward; one that does not is cherry-picked with its versions and
"Pre-edit state" lines renumbered. The checkout may be someone's live pdfmd: land when no build from it is running.
A landed commit carries your `Reviewed-by` line only when you really read it (AGENTS.md, "Versions and attribution").

CI runs on a branch pushed for that purpose (never `main`; pushing it is a standing permission), at the end of a batch or
wave, not per commit; a job that fails before any test (a runner or package-feed outage) is re-run, not fixed in code.
A release (a push to `main`) waits for the author's go at push time, after the full suite and a green CI.
