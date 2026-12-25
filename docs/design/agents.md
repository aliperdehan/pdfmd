# Design: pdfmd for agents and the one result format (draft 1, public-safe body)
True as of pdfmd 3.35.92 (2026-12-23, the open work checked against the code).
True as of pdfmd 3.35.20 (2026-12-13, report Lua diagnostics once per occurrence).
True as of pdfmd 3.35.17 (2026-12-13, preserve the build stream for newly named Lua warnings).
True as of pdfmd 3.35.16 (2026-12-13, report missing tools and restrict doctor repairs to listed installers).
True as of pdfmd 3.35.15 (2026-12-13, add a short agent help topic).
True as of pdfmd 3.35.14 (2026-12-13, explain diagnostic codes in text and JSON).
True as of pdfmd 3.35.13 (2026-12-13, wrap the JSON build receipt in the one-shot API).
True as of pdfmd 3.35.12 (2026-12-13, keep Lua diagnostic markers out of standalone output).
True as of pdfmd 3.35.11 (2026-12-13, preview named builds with --dry-run --json).
True as of pdfmd 3.34.562 (2026-12-06, agent defaults cap provenance).
True as of pdfmd 3.34.527 (2026-12-05, D224 additive build facts and notes).
True as of pdfmd 3.34.517 (2026-12-04; cache record checks for existing markers).
True as of pdfmd 3.34.474 (2026-12-04; build record cache confinement).
True as of pdfmd 3.34.473 (2026-12-04; profile output and engine checks).
True as of pdfmd 3.34.431 (2026-12-03; Apply the profile engine rule to converter and ODT routes).
Marks: [exists] found in the checkout by that script; [docs] documented (docs/agents.md, README, docs/reference.md, `--help`, the `--setup` registry); [entry] only in an old entry, never re-checked.
History: notes entries 3ff (two reviews by an outside agent), 3fk (a second hands-on review), 3dn (build time and record), 3dj item 5 + N146 (the chatter ladder), 3bh (`--show-config`/`--doctor --json`), 3do S3 (`--serve`/`--api`), 3dg (agent surfaces), D155/N157 (the Colophon API and plug-ins), D158 (assistant), N156, D139, D170, D171, D191, D207, D224.

## 1. Current truth (one screen)
- A failed build reports unchanged earlier outputs. Pictures are checked at their exact planned names and at the page filenames once rendering determines them.
- pdfmd is already driven by agents and scripts: they read exit codes and a few lines of output, have small context, misremember file names, and run on files someone else wrote. docs/agents.md ("pdfmd for an agent", about 450 lines) and `pdfmd --doc agents` are the agent-facing guide; `pdfmd --doc` lists the bundled documents. [exists; docs]
- What exists: `--check` (stable codes, `--check-ignore`), `--doctor` and `--show-config` with versioned `--json`, a build RECORD per document (commands, engine stderr, step timings, settings; `--last-build FILE [--failed]`, `build-log` modes, kept `last` and `last-failed`), build time on the `OK` line (`build-time`, `time-format`), the counted chatter flags (`-q` = warnings, `-qq` = result, `-qqq` = off; errors stay on stderr at `off`; `--log FILE` appends and records every diagnostic whatever the console level and refuses an unresolved home directory and collisions with input documents, metadata and the output; `--summary`: one count per run; `--mute ID`), `--dry-run`, `--which`, `--strict` (any WARN fails, output kept), `pdfmd -` for stdin, `--serve`/`--api METHOD PATH [JSON]` (one local JSON API, token-protected), `--newest`/`--all` and the ranking rules (equal tops: build the newest with a WARN naming them; `no-auto: lookup` switches fuzzy name guessing off). [exists; docs]
- The CLI has a versioned `--json` result, the opt-in agent profile, and the independent `--exit-degraded` switch.
  Open work (section 6) includes per-code `--strict`, `--verify` and an MCP front-end.
- Principle (D155, irspec's roadmap too): the command line is the ONE capability surface; the GUI invents nothing the CLI cannot do; a change a person makes by clicking must be a change an agent can make by typing.

The `build-log-max-size` cap includes the cut marker and has a minimum of 1 KiB.

The existing text report from `--show-config DOCUMENT` lists explicitly
selected metadata files even when the document disables automatic metadata discovery.

Citation validation in `--check` follows the build's bounded bibliography
search and uses the resolved targets of citation aliases.
The table, figure and main lint checks share the source analysis. A directive above a pipe-table
header also covers a `table-unparsed` warning on its separator. Code examples
and dollar-delimited display maths keep the directive literal.
The temporary figure-height build receives the command-line kit and
kit-stack selections and explicit tool paths.

## 2. One result record for every view
Decided: ONE structured result record per run, versioned and additive-only (never remove or change the meaning of a
field), from which the human line and the other views are rendered. The reason to start small: a field can be added
later but never taken back. `--json` prints that one object on stdout and nothing else; chatter goes to stderr.
`pdfmd --api POST /api/build` returns the same object. Later users of it: an MCP or tool-schema front-end, the Colophon
build, the assistant and irspec's `--json`.

As built, `--doctor --json` and `--show-config --json` print their own versioned shapes (`pdfmd-doctor` and
`pdfmd-config`), not the record. `--explain CODE --json` prints `id`, `cause` and `fix`. `--check --json`
(3.35.122) is the record of a build with the list `findings`: code, level, file, line, message and the fix that
`--explain` has. The check sends each finding through `result_event("finding", ...)`. `--json` is refused together with
`--split`, and one run checks one document.

Exit codes: 0 ok, 1 failed, 2 usage. A degraded success (a fallback engine, a substituted font) exits 3 only when asked
for (`--exit-degraded`), because scripts treat any non-zero status as failure. 3 has no standard meaning; it is the next
free number.

## 3. Findings of the outside reviews, mapped
Two outside reviews drove the pdfmd of 3.32.12 and 3.33.191 as an agent would. Status of their findings at 3.35.92:

| Finding | Status |
|---|---|
| Success hides a degraded result | `degraded` in the record; exit 3 with `--exit-degraded` |
| Bad TeX math builds with exit 0; only `--strict` catches it | open: "Degradations that are not reported yet" |
| `--strict` is all or nothing | open: "Per-code strictness" |
| A failed build leaves the old output | built: the file is kept and reported as stale, never deleted |
| Several `.md` files and no argument: newest picked | the profile needs one named file; the default is unchanged |
| An inexact name is guessed | the profile refuses it (exit 2); open: "Candidates on a refused name" |
| Output is human-shaped and noisy | `--json`, the chatter levels |
| Help is too big for a small model | `--help agent` built; open: "Help sized for a small context" |
| `--doctor` is prose and does not name the missing package | `--doctor --json` with a `missing` array and `--fix` |
| TeX's "Type X to quit" line reads like a waiting prompt | [entry], not re-checked |
| A missing image builds with exit 0 | open: "Degradations that are not reported yet" |
| A reproducibility manifest per build | partly: the build record; open: "Fonts and files in the build record" |
| An agent preset with a tiny fixed-shape output | `--profile agent` built; open: "Compact result lines" |
| Auto-discovery is uncertain in an untrusted folder | partly: the profile, `--no-auto`; security.md for the rest |

Output sizes, in bytes of stdout/stderr. The two columns are not like for like: the machine, the installed tools and the
test document differ.

| Command | Review at 3.32.12 | At 3.35.92 |
|---|---|---|
| `--version` | 13/0 | 14/0 |
| a successful one-page build | 606/245 | 165/0 (Typst) |
| the same with `--json` | | 1,297/166 |
| a failed build | 426/557 | 219/273 (LuaLaTeX, undefined command) |
| `--doctor` | 2,435/0 | 4,712/0 |
| `--doctor --json` | | 12,861/0 |
| `--help` | 2,263/0 | 2,427/0 |
| `--help output` | 15,452/0 | 31,943/0 |
| `--help all` | 83,557/0 (about 20,000 tokens) | 133,543/0 |
| `--help agent` | | 1,929/0 |

A command-line usage error also prints about 8 KB of usage text on stderr, with or without `--json`.

## 4. The author's answers and standing requirement (2026-11-07)
- The whole agent-friendliness list is WANTED but LOW PRIORITY: shipped when there is spare time, in no fixed order.
  Built since: the stale-output report, `--explain CODE`, `--help agent`, `--json`, `--profile agent`,
  `--doctor --json` and `--doctor --fix`. The rest is in section 6. The profile leaves the human output as it is;
  `--json` requests the fixed-shape output.
- STANDING REQUIREMENT, which matters more than any one flag: the pre-4.0 pass treats agents as users of pdfmd, not
  only people. An agent reads exit codes and output, has a small context (models of 4B to 9B with 8,000 to 32,000
  tokens), misremembers file names, sees no progress bar and builds files that someone else wrote. "The pre-4.0 pass
  and the model test" in section 6 says what that means for each part of the pass.
- The build stays deterministic and model-free. Model-backed helpers (image description in batchocr, an assistant) are
  opt-in and labelled as generated.

## 5. The JSON API and the agent surfaces that are built
Built: `--serve`, `--api METHOD PATH [JSON]`, the first slice of the JSON core that Colophon uses (lib/pdfmd_serve)
and the versioned JSON reports. The project, file, outline, render and excerpt routes are served over HTTP and through
`--api`. A build is one request through `--api` (`POST /api/build` waits and answers with the record) and a job over HTTP
(`lib/pdfmd_serve/jobs.py`, 3.35.98: 202 with an id, a stream of lines that ends with the record, `DELETE` to stop). With a `format`
and an `output` the same request exports (3.35.201); it names a row of `GET /api/formats` and can pass no option of pdfmd. Full parity for Colophon, the in-app panel and the assistant are in section 6.

The doctor shares its list of suggested commands between the text report,
the `missing` array and `--doctor --fix`. A repair checks both the check ID
and exact command before starting a built-in installer. Manual advice stays
in the report. A refusal or failed installer gives exit 1.

`--help agent` is a fixed guide of at most 40 lines. It owns no flags and
does not change which feature groups can be disabled.

`--explain CODE` looks up a cause and remedy in `pdfmd_result.explain`.
The catalogue includes the literal diagnostic inventory, check codes and aliases,
build errors and degradation IDs. Plain text and JSON share the same advice.

The naming pass retains message text and existing check codes.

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

The CLI preview (`--dry-run --json`) uses the build planner through output
protection and engine selection. It keeps generated kit metadata in memory,
skips conversion and reports planned inputs and destinations. It distinguishes
the first choice (`engine.chosen`) from actual use (`engine.used`).

## 6. Open work
Each item below is not built unless it says otherwise. The documentation items for agents (`--help` as JSON, a hosted
`llms.txt`, a task table, errors that name the fix) are in docs-and-4.0.md under "Surfaces for agents".

### Per-code strictness
Not built. `--strict` and `pdfmd-options.strict` are on or off (`--strict=math` is a usage error): any warning fails,
and the output is kept. The case to design against: a missing preferred font with a working substitute fails the build
exactly like a missing figure. Two shapes were proposed: severity classes (fatal missing resource, formatting
degradation, harmless substitution), each configurable; or codes, `--strict=math,missing-image,engine-fallback`,
following the pattern `--check-ignore CODE[,CODE]` already has. Which one is undecided (section 7). The default of
`--strict` and the exit codes do not change.

### Compact result lines
Not built. The proposal: about five lines on success and eight on failure instead of the human chatter, for example
`status=ok pages=2 engine=lualatex out=out.pdf`; on failure one line that says what, why and the literal fix command,
the cause first (`FAIL engine lualatex unavailable | cause: texlive-luatex missing | fix: apt install texlive-luatex`).
It belongs to the agent profile or an option, never to the default. `--json` already gives a fixed shape, at about
1.3 KB for a one-page build, and the profile leaves the human output as it is, so whether this is still wanted is a
question (section 7). The record has no page count today, and its `error.fix` is null for a failed build (see "errors
that name the fix" in docs-and-4.0.md).

### Candidates on a refused name
Not built. Under the agent profile an inexact name is a usage error (`agent-profile-usage`) that does not say which files
were there. The proposal was to list them (`candidates=...`), for an ambiguous tie as well as for a miss, at least when
the output is not a terminal.

### Tool schema and MCP front-end
Not built, and last in order: it is the `--api` layer in another form. Either a `pdfmd mcp` server or a function-calling
tool schema with `build(path, format)`, `check(path)` and `doctor()`, each returning a compact JSON object. Only the
build has a one-shot `--api` route today (PDF only). `check` has a JSON form (`--check --json`) and no route yet, and the
doctor's JSON is its own shape. The same server could expose Colophon's API
("JSON API parity for Colophon"). Where the server lives is in section 7.

### An identifier for every diagnostic
Partly built. The naming pass is done: `tests/unnamed_diagnostics.txt` has no entries left, and a new diagnostic without
an id fails `tests/test_diagnostic_ids.py`. Not built: forbidding `id: null` in the record. Two warnings that
pdfmd relays from Pandoc have one since 3.35.116 (`asset-skipped`, `math-not-converted`: lib/pdfmd_log/relayed.py), and
`--mute` takes it; the other relayed lines still arrive with `id: null`, and notes may carry null too. Forbidding it
needs an id for those lines first. Giving a warning an id only adds information, so it breaks no reader; until then
programs must not depend on a null id.

### Degradations that are not reported yet
Partly built. `status` is `degraded` only where pdfmd knows the result is worse than asked, and each case is added where
pdfmd can detect it. Built in 3.35.116, with the exit code and the printed text unchanged:
- An image left out (`asset-skipped`): Pandoc's "Could not fetch resource" on every route that relays it (PDF engines,
  Word, ODT, RTF, EPUB, self-contained HTML), also behind the LibreOffice PDF route, which prints nothing of it, and an
  image that inkmd could not read. Remote images that pdfmd fetches itself had it before.
- A formula that prints as text (`math-not-converted`): Pandoc's "Could not convert TeX math", the warnings of the
  WeasyPrint and e-book filters, and maths that the Word, ODT and e-book routes could not express.

Not built:
- `feature-lost` is emitted by the native renderer only; other routes and engines that drop a feature are to follow.
- A missing image that the output only links (HTML that is not self-contained, `.tex`, `.typ`, Markdown) is not looked
  for by a build; `--check` finds it. md2pdf and Calibre without Pandoc do not report an image they left out.

### Fonts and files in the build record
Partly built. The record holds the command with its filters, the Pandoc and engine versions, the TeX Live year, the
LaTeX packages with their versions, and the main and math font that pdfmd chose itself. Not built: a list of the fonts
the output actually uses and of the files the document reads (a local image of a probe build is not listed).

### `--verify`
Not built. Reopen the finished PDF and report the page count, whether text can be extracted and whether the fonts are
embedded. Which checks make it fail is undecided (section 7). `--dry-run --json`, proposed beside it, is built.

### Transcripts for check, split and PDF export
Partly built. `--check`, `--split` and the standalone PDF export (`pdfmd file.pdf -o page.png`) accept `--log FILE` but
write no file (measured at 3.35.92). `--summary` does count for check and split; for the PDF export it was not checked
(the run had nothing to count). What remains: the transcript for these early-return routes, with the same refusals as
elsewhere (an unresolved home directory, a path that collides with an input, metadata or the output), and the check of
the export's summary.

D207 #47 settles diagnostic ownership. Each watch rebuild owns its transcript and summary.
The Word check relays child output and collects structured counts once, with any requested summary
printed by the parent. Parallel batch workers return counts to the parent, which prints one summary.
Split and merge count their own diagnostics in the running invocation. PDF reading leaves
batchocr’s streams and exit status with batchocr. The pdfmd summary counts pdfmd’s own diagnostics.

### JSON API parity for Colophon
Partly built (section 5). Decided as a direction: every function a user can perform in Colophon is also reachable
through the JSON API, so that an agent drives the same operations as a person (open a folder, edit, build, read the
build record, change settings, export). Parity is the rule: a function without a JSON form is a gap to close. To build,
in order:
1. A design report first: an inventory of endpoints drawn from the GUI's command list (menus, editor actions,
   settings, builds, live preview).
2. The missing endpoints, and the native app's own actions going through the same core (pdfmd's logic stays in pdfmd,
   never in the GUI). An HTTP build returns the same result record.
3. A documented, versioned contract an agent can discover, with a machine-readable list of the endpoints.
4. A search over the documentation and the option inventory, for local and cloud agents.

The API is append-only: no removal and no changed meaning; deprecate by documenting. Versioning it independently of
pdfmd (api 1) has been suggested and not yet agreed. Authentication and what an agent may NOT do without the user's
prompt follow the trust design (security.md).

### In-app Claude panel
Not built. The decided direction is a panel inside Colophon, as Claude for Word and Excel have, driven through the API
above. Opt-in, with the user's own credentials. An API key kept in the Keychain is the plain way to sign in; whether a
third-party app may use a Claude subscription is NOT verified. An MCP server over the same API stays possible beside it,
for people who use Claude Desktop or Claude Code. Check the current plug-in and MCP mechanisms in their documentation
before designing.

### Local assistant
Not built. Decided: an opt-in assistant made by LoRA fine-tuning a model of about 4B, never bundled (an explicit
download), with the weights AND the training data published on Hugging Face. It comes after the documentation programme,
so that the data is not stale, and needs a stable, backward-compatible API. Its work: explain options, write
`pdfmd-options`, diagnose a build record, drive Colophon through the API. The build itself still calls no model.
Conditions proposed and not yet agreed:
- compare retrieval plus tool calls on an untuned small model first;
- take training data from public material only (documentation, tests, option inventory, synthetic cases), never from
  private notes;
- set aside an evaluation set of real tasks before training;
- check that the base model's licence allows publishing derived weights.

Whether the training fits on the intended machine is not measured. A hosted assistant through a vendor's API (opt-in,
the user's own key, with a prompt that says document text leaves the machine) is an idea, not a decision.
Another idea: a separate local-model tool, offered as a pdfmd kit that gives Colophon AI features (sources,
summaries, grammar, illustrations, audio).

### The pre-4.0 pass and the model test
Not built (a pass, not code). The pass as a whole is in docs-and-4.0.md, "The pre-4.0 pass as an agent"; the standing
requirement and the model test are here. Each part of the pass asks its own agent question:
- code review: what does a caller get wrong if it checks only the exit code or the first lines of output;
- edge cases: the same inputs through `--json` and the profile, with no terminal, with ambiguous names, with a stale
  output in place, with an untrusted document;
- documentation: a short agent page and help topics sized for a small context.

At the end the agent side is tested on real small models that drive pdfmd through the documented short guide or tool
schema. Tasks: build a document, fix a failing build, check, doctor, a wrong file name, an untrusted document. Re-measure
the sizes in section 3. Which models, and the exact test plan, are written then. The outside reviews did not try batch
and recursive builds, `file#section`, `--view`, PDF to Markdown with OCR, or whether the output is still noisy with a
working LaTeX: the pass covers these too.

### Help sized for a small context
Partly built: `--help agent` is under 2 KB. The other topics are not sized for a small model (`--help output` is about
32 KB and `--help all` about 134 KB). Candidates: shorter topics, and a line near the top of `--help all` that points to
`--help agent`.

### Removing old build records
Not built (a proposal only). Each document keeps its newest records and its last failure; the records of a document
that is never built again stay until `--clear-cache`. A setting such as `build-log-days` could remove them by age.

## 7. Decisions pending
1. Per-code strictness: severity classes or a list of codes?
2. Are the compact result lines still wanted now that `--json` is the fixed shape? Recommendation: not unless the model
   test shows that the receipt costs a small model too much.
3. `--verify`: which checks, and which of them fail the run?
4. `llms.txt`: provisionally accepted that `docs/agents.md` stays the one agent page and `llms.txt` is generated from it.
   Hosting is in docs-and-4.0.md.
5. Where an MCP server lives. The newer recommendation is a folder inside this repository first (not objected to, not
   explicitly confirmed); the older one was a thin repository of its own over the API.
6. How an agent connects to the running app: HTTP with the token, `--api`, or an MCP server; and whether the live app
   and a headless core share one session.
7. The assistant's conditions (section 6, "Local assistant").

## 8. Rules not to re-ask
Output for humans stays the default and `--json` requests the compact shape; `--strict` exit codes never change by default; the build never calls a model; every new flag or key goes into `lib/pdfmd_setup/inventory.py` (a `--setup` row or an `Omitted` entry with the reason) in the same commit; plain `pdfmd` with no argument never reads stdin.

## 9. Documentation coverage (3.35.92)
docs/agents.md mentions `--json`, `--doctor`, `--api`, `--serve`, `--summary`, `--log`, `--mute`, `--dry-run` and
`--build-log`; it does not mention `--check-ignore`, `--last-build` or `--which`. README and reference carry the same
flags more thinly. There is no document that says which source wins on disagreement.

## 10. Configuration isolation (D139)
`PDFMD_CONFIG=off` (also `none`; case-insensitive) switches the user config file off; an empty value means "unset"; messages and docs say so. This is the switch tests and agents use to get a clean, reproducible run.

The CLI keeps its environment changes visible to tools and worker processes during a command.
When an in-process command ends, including after interruption, it restores the caller’s environment.

## 11. The result record, version 1 (decided and built)
The field table is in docs/reference.md, "JSON build result"; `lib/pdfmd_result` implements it. Rules agreed for it:
- One object. `--json` prints it; `--api` returns `{"ok": true, "result": <record>}`.
- `warnings` are information only and never change `status`. A separate `degraded` list of `{id, message}` holds the
  places where pdfmd knows the result is worse than asked; `status` is `degraded` exactly when that list is not empty.
- The degradation ids only grow. A program treats an id it does not know as degraded. The first set: `engine-fallback`,
  `stale-output`, `font-substituted`, `step-failed:<step>`, `feature-lost`, `asset-skipped`, `code-not-run`,
  `diagram-failed`; added since: `math-not-converted`.
- `found` is a short closed list of kinds (a kind is only ever added); `defaults` is an open list of name and value
  pairs, and a program ignores names it does not know.
- Paths are absolute by default, because `~` is not expanded everywhere. One setting (`json-paths`: `absolute`, `home`,
  `typed`) changes that, and the record's `paths` field names the form used.
- A usage error (exit 2) also prints a record, with `status: failed` and an `error`.

Version 1 began small on purpose. D224 then added `notes` (ID and text), `exit_code`, `routes`, `engine_candidates`,
`auto`, `cache_hits`, `attachments`, `stale_outputs`, output byte counts and the build and step timings. Page counts,
a font list and hashes are still left out. Permission advice stays in diagnostic text. The separate text record holds
commands, environment details and tool output.

<!-- proposed: last-failed build-log-days -->


## 12. D207 (2026-12-03) — agent profile

Selection is opt-in via `--profile agent`, then `PDFMD_PROFILE=agent`, then top-level
`profile: agent` in the user config. `--profile off` overrides both lower layers.
The profile table lives in `lib/pdfmd_profile`. Setup and text-mode doctor show the
origin. A document or settings layer encountered during a build cannot select a
profile. A recognised profile name in document metadata or a folder config
produces `profile-ignored-in-document`. Other values can be ordinary metadata.

D207 #11–15 are built. One named Markdown file is checked before conversion
routing, including streaming and existing-PDF export. Streaming a named Markdown
file keeps its purpose in the profile. Configuration is isolated after profile selection, including per-install
and folder defaults. `--config` is a setup alias, so named settings come through
the document, `-y FILE` and Pandoc `--defaults FILE`. A defaults file cannot add an
input or change the destination or engine via Pandoc. Named and nested defaults
must resolve within the invocation folder and fit the per-file byte cap.
`--agent-defaults-max-kib` changes the 1024 KiB default for one run. The error
names the built-in agent profile or the command line as the source of the cap.
The validation accepts a suffixless name for a matching `.yaml` file when
there is no extensionless file of that name. Nested filenames are literal.
Disk build records require both `--build-log on|failed` and an explicit
`--cache-location`. Transcripts require `--log FILE`. `--json` writes to
stdout. Stamps, including the PDF Info provenance fields, backups, history
and the remembered Lua notice are suppressed. Feature and tool caches for
profile builds and doctor are temporary. The output follows normal build
chatter.
An unsafe cache link, including a marker pointing outside the cache boundary,
produces `build-log-cache-path`. The cache path checks, record write and
pruning are separate operations. A prune refusal can occur after the new
record has been written. A failed build removes its own temporary cache tree.
Reusable LaTeX exports can use an explicit `--cache-location` for generated
bibliographies or converted graphics. The build refuses to publish an
export that would refer to one of those files in a temporary cache.

Old-Pandoc and engine-card notice markers require enabled user configuration.
Outside the profile, PDF Info stamping and ordinary feature and tool caches
still follow their own settings with `PDFMD_CONFIG=off`. This retains the
ordinary meaning of that switch as configuration-file selection. A wider
no-write interpretation needs the author's approval.

The profile ignores project tool location pins and pager commands and accepts
tool flags from the caller. Document limits only tighten their baseline.

The profile fixes the output target before planning, from the command line
and the built-in PDF default. The profile ignores document `default-output`
and `presentation`. At `--stop-at tex`, the caller's `-p` selects Beamer.
LaTeX is the default.
An engine-backed build needs one explicit `-e` and has engine fallback off.
DOC and AZW3 bridges require `-e soffice` and `-e calibre`, respectively.
A non-Pandoc converter list must have one entry matching the caller's `-e`.
ODT requires choosing Pandoc or LibreOffice. An explicit Pandoc writer
setting is sufficient. A supplied `-e` uses the same single-engine check.
The existing `--rewrite` switch authorises replacing an existing explicit
`-o` or pages derived from it.
Derived picture page folders must be real directories. Each page is
published without replacing a file created during rendering unless the
caller passed `--rewrite`.
Python API callers pass that switch in `extra_args`.
The atomic-write change in v3.30.18 protects completed outputs during
replacement. The existing stale-output report identifies a preserved previous
file after failure.

D207 #16 adds `--exit-degraded` and `pdfmd-options.exit-degraded`. It recognises
a successful engine after an earlier named engine was missing or an attempted
engine failed, a preferred main or code font replaced by a stand-in, and a successful
missing-glyph retry with a different font. The font notices and the engine summary
already existed. Missing glyphs alone, native feature loss, post-processing warnings
and stale output do not trigger exit 3. A failed build, including via `--strict`,
keeps its existing exit status. The option is off by default with or without the profile.
`--view` and `-o -` write degraded output and propagate exit 3 unless an input
failed. The Python API returns the completed result with `check=True`.
Watch keeps monitoring after a child exits 3.
