# Design: pdfmd for agents and the one result format (draft 1, public-safe body)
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
History: notes entries 3ff (two reviews by an outside agent), 3fk (a second hands-on review), 3dn (build time and record), 3dj item 5 + N146 (the chatter ladder), 3bh (`--show-config`/`--doctor --json`), 3do S3 (`--serve`/`--api`), 3dg (agent surfaces), D155/N157 (the Colophon API and plug-ins), D158 (assistant), N156.

## 1. Current truth (one screen)
- A failed build reports unchanged earlier outputs. Pictures are checked at their exact planned names and at the page filenames once rendering determines them.
- pdfmd is already driven by agents and scripts: they read exit codes and a few lines of output, have small context, misremember file names, and run on files someone else wrote. docs/agents.md ("pdfmd for an agent", about 320 lines) and `pdfmd --doc agents` are the agent-facing guide; `pdfmd --doc` lists the bundled documents. [exists; docs]
- What exists: `--check` (stable codes, `--check-ignore`), `--doctor` and `--show-config` with versioned `--json`, a build RECORD per document (commands, engine stderr, step timings, settings; `--last-build FILE [--failed]`, `build-log` modes, kept `last` and `last-failed`), build time on the `OK` line (`build-time`, `time-format`), the counted chatter flags (`-q` = warnings, `-qq` = result, `-qqq` = off; errors stay on stderr at `off`; `--log FILE` appends and records every diagnostic whatever the console level and refuses an unresolved home directory and collisions with input documents, metadata and the output; `--summary`: one count per run; `--mute ID`), `--dry-run`, `--which`, `--strict` (any WARN fails, output kept), `pdfmd -` for stdin, `--serve`/`--api METHOD PATH [JSON]` (one local JSON API, token-protected), `--newest`/`--all` and the ranking rules (equal tops: build the newest with a WARN naming them; `no-auto: lookup` switches fuzzy name guessing off). [exists; docs]
- The CLI has a versioned `--json` result, the opt-in agent profile, and the independent `--exit-degraded` switch.
  Open work includes `--verify` and an MCP front-end.
- Principle (D155, irspec's roadmap too): the command line is the ONE capability surface; the GUI invents nothing the CLI cannot do; a change a person makes by clicking must be a change an agent can make by typing.

The `build-log-max-size` cap includes the cut marker and has a minimum of 1 KiB.

## 2. The proposal that six entries share (decision A of the roadmap)
The existing text report from `--show-config DOCUMENT` lists explicitly
selected metadata files even when the document disables automatic metadata discovery.

Citation validation in `--check` follows the build's bounded bibliography
search and uses the resolved targets of citation aliases.
The table, figure and main lint checks share the source analysis. A directive above a pipe-table
header also covers a `table-unparsed` warning on its separator. Code examples
and dollar-delimited display maths keep the directive literal.
The temporary figure-height build receives the command-line kit and
kit-stack selections and explicit tool paths.

ONE structured RESULT RECORD per run, versioned and additive-only (never remove or change the meaning of a field), from which the human line and every other view are RENDERED. Today about 215 print sites write their own sentences, so each feature re-invents the wording (the drift the author noticed). The same record would serve: `--json` for a build, `--api` build results (Colophon S3), `--doctor --json`, `--check --json`, `--explain CODE`, the build record, an MCP/tool-schema front-end (N157), the assistant's tools (D158) and irspec's `--json` (its schema doc says `kind` from the start).
Proposed fields (not decided): `status` (ok | degraded | failed), `output` paths, `engine_requested`/`engine_used`, `fallbacks`, `pages`, `fonts`, `warnings` with stable codes and source line, `record` path, timings, `api` version. `--json` prints ONE object on stdout and nothing else; chatter goes to stderr.
Exit codes: today 0 ok / 1 failed (and 2 usage); a "degraded" success (a fallback engine, a substituted font) hides behind an `OK` line and exit 0. The outside reviewer proposed exit 3; scripts treat any non-zero as failure, so it can only be OPT-IN (a separate setting). The question is ANSWERED by D170 (2026-12-01): exit 3 = degraded is opt-in only (N144 #10-13 stay open for the other items).

## 3. Findings of the outside reviews, mapped (checked against 3.32.12; 3.33.191 for the second) [entry]
1. Success hides a degraded result (all LaTeX engines failed, a fallback printed `OK`, exit 0): partly addressed (the `OK` line names the engine and fallbacks); no exit code. 2. Bad TeX math builds exit 0 with Pandoc's message buried: only `--strict` catches it. 3. `--strict` is all-or-nothing (a missing preferred font with a working substitute fails like a missing figure): wanted severity classes (fatal resource / formatting degradation / harmless substitution) or per-code `--strict=a,b`. 4. A failed forced-engine build left the OLD PDF on disk and the record listed it as output: the one plain bug-shaped item, no compatibility cost; check what the 3.30.18 atomic write covers. 5. Three .md files and no argument pick the newest with a WARN: dangerous for an agent: unnamed selection can still pick the newest tied file (fuzzy lookup is separate; `no-auto: lookup`). 6. Output is human-shaped and noisy (progress bars, AUTO/DEFAULTS lines, Pandoc warnings mixed on stdout/stderr); no result summary (pages, engine, fonts, size). 7. `--help` has 16 topics, `--help all` about 83 KB (about 20,000 tokens; one topic about 4,000): too big for a 4B-9B model. 8. `--doctor` is prose with fix commands at the end and does not name `lmodern`/`texlive-luatex` as the cause. 9. TeX's "Type X to quit or <RETURN> to proceed" leaks through and reads like a prompt. 10. Missing image builds with exit 0 (Pandoc writes alt text; `--check` catches it). 11. A reproducibility manifest per build (engine, fonts, Pandoc version, filters, file dependencies): = the build record, still missing package versions + the TeX year (the author said YES, N144 #15). 12. An agent/CI preset: deterministic, no prompts, no guessing, no fallback, tiny fixed-shape output (`status=ok pages=2 engine=lualatex out=out.pdf`; a failure line "what / why / fix" with a literal command, the cause first). 13. Auto-discovery of metadata, preambles and Lua filters is uncertain for an agent in an unfamiliar or untrusted folder (`--verbose`, `--which`, `--no-auto`, an empty `PDFMD_CONFIG` help).
Context cost measured (bytes, stdout/stderr): `--version` 13/0; a successful build 606/245; a failed build 426/557; `--doctor` 2,435; `--help` 2,263; `--help output` 15,452; `--help all` 83,557.

## 4. The author's answers and standing requirement (2026-11-07)
- The whole agent-friendliness list is WANTED but LOW PRIORITY: shipped when there is spare usage; no order fixed (the cheap order suggested: stale-output fix -> `--explain CODE` and `--help agent` (about 40 lines) -> `--json` result shared with `--api` -> `--profile agent` over existing switches (`no-auto: lookup`, a no-fallback key, per-code strict) -> `--doctor --json` and `--fix` -> `--security` including raw TeX -> an MCP/tool-schema front-end last (it is the `--api` layer in another coat)). The current decision leaves the human output in the profile. `--json` requests the fixed-shape output.
- STANDING REQUIREMENT: the grand pre-4.0 pass (code review, edge-case hunt, documentation programme) reads pdfmd as an AGENT would: exit codes, output size, non-TTY, name guessing, stale outputs, untrusted documents; documentation gets a short agent page and help topics sized for a small context; at the end the agent side is TESTED on the author's real local small models with the 3ff byte counts re-measured; a test plan (models, tasks: build, fix a failing build, check, doctor, wrong file name, untrusted document) is written then.
- The build stays deterministic and model-free; model-backed helpers (image description in batchocr, an assistant) are opt-in and labelled as generated.

## 5. The Colophon API, the plug-in routes and the assistant (directions; what is built: `--serve`, `--api METHOD PATH`, the Colophon JSON core's first slice (lib/pdfmd_serve) and the versioned JSON reports; the rest is not built)
- D155: every function a user can perform in Colophon is also reachable through a JSON API (parity is the rule: a function without a JSON form is a gap to close). The API is APPEND-ONLY in practice (no removal, no changed meaning; deprecate by documenting) and, as Claude's SUGGESTION not yet agreed by the author (D155, 2026-11-29), versioned independently of pdfmd (api v1). It will include a search over the documentation and the option inventory for local and cloud agents. Authentication and what an agent may NOT do without the user's prompt follow the trust design (security.md). The API core exists in part (`pdfmd --serve`, `--api`, the `/api/...` endpoints of the web page).
- N157 (in-app Claude panel, opt-in, the user's own credentials; sign-in method unverified) and an MCP server over the same API: N157 records the author's 2026-11-29 decision that the in-app Claude panel is the one wanted (direction; nothing built; sign-in method unverified); D158 (a LoRA fine-tuned small model as an opt-in assistant: the author's YES of 2026-11-29, after the documentation programme; D158 DECIDED: opt-in, weights AND training data published on Hugging Face, after the documentation programme, the API backward compatible; Claude's CONDITIONS, still to be agreed: compare retrieval + tool calls first, never train on private notes, check the base model's licence) and a hosted assistant through a vendor API (opt-in, the user's key, say that text leaves the machine) are IDEAS on top of it; the in-app panel and D158 are decided directions, not ideas.

The doctor shares its list of suggested commands between the text report,
the `missing` array and `--doctor --fix`. A repair checks both the check ID
and exact command before starting a built-in installer. Manual advice stays
in the report. A refusal or failed installer gives exit 1.

`--help agent` is a fixed guide of at most 40 lines. It owns no flags and
does not change which feature groups can be disabled.

`--explain CODE` looks up a cause and remedy in `pdfmd_result.explain`.
The catalogue includes the literal diagnostic inventory, check codes and aliases,
build errors and degradation IDs. Plain text and JSON share the same advice.

The naming pass retains message text and existing check codes. The result still accepts null IDs.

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
Other help topics sized for small contexts; a stale-output fix; per-code `--strict`; `--verify` (reopen the PDF: pages, extractable text, fonts embedded); hosted `llms.txt` and an agent page; (package versions and the TeX year, and the .qmd/direct/report builds, ARE in the build record already: README, CHANGELOG 3.33.x; audit 2026-12-01); the event log behind it all (`emit`: the print sites move, a static test asserts no raw `print(f"WARN` is left: built? partly, see below).
`emit` status: the chatter ladder, `--log`, `--summary` and `--mute` are built (3.34.x); early-return transcript work for standalone PDF export, split and check remains in TODO "Before 4.0".

D207 #47 settles diagnostic ownership. Each watch rebuild owns its transcript and summary.
The Word check relays child output and collects structured counts once, with any requested summary
printed by the parent. Parallel batch workers return counts to the parent, which prints one summary.
Split and merge count their own diagnostics in the running invocation. PDF reading leaves
batchocr’s streams and exit status with batchocr. The pdfmd summary counts pdfmd’s own diagnostics.

## 7. Decisions pending
1. Decision A: ANSWERED 2026-12-01 (D170): option (1) one schema for everything, additive-only, starting small; exit 3 = degraded is OPT-IN only (a separate setting). [was: options (1) one schema (recommended), (2) a shape per feature, (3) wait for 4.0; exit 3 opt-in or never]
2. D191 settled the shared result. The CLI handles `POST /api/build` with the planned
   file and engine fields. A child runs the normal JSON build. Its entire receipt goes
   in `result`, including on a failed build. Request errors have no receipt.
3. Are `AGENTS.md`/`llms.txt` hosted files wanted in the public repo (whose CLAUDE.md is process-only)? Recommendation: `docs/agents.md` stays the one agent page; `llms.txt` is generated from it on the docs site.
4. Whether an MCP server lives in pdfmd or in its own repository. Recommendation: its own thin repository over the API.

## 8. Rules not to re-ask
Output for humans stays the default and `--json` requests the compact shape; `--strict` exit codes never change by default; the build never calls a model; every new flag or key goes into `lib/pdfmd_setup/inventory.py` (a `--setup` row or an `Omitted` entry with the reason) in the same commit; plain `pdfmd` with no argument never reads stdin.

## 9. Documentation coverage (2026-11-30)
docs/agents.md mentions `--json` (6), `--doctor` (6), `--api`, `--serve`, `--summary`, `--log`, `--mute`, `--dry-run`; it does not mention `--check-ignore`, `--last-build`, `--build-log`, `--which`. README and reference carry the same flags more thinly. There is no document that says which source wins on disagreement.

## 10. Configuration isolation (D139)
`PDFMD_CONFIG=off` (also `none`; case-insensitive) switches the user config file off; an empty value means "unset"; messages and docs say so. This is the switch tests and agents use to get a clean, reproducible run.

The CLI keeps its environment changes visible to tools and worker processes during a command.
When an in-process command ends, including after interruption, it restores the caller’s environment.

## 11. DECIDED 2026-12-02 (D191: all five questions answered; CLI result shipped separately): the result record, version 1. The shape below is the PROPOSAL; D191 changes it: ADD `found` (closed kinds) and `defaults` (open name/value), a `degraded` list (status degraded iff non-empty; warnings never change it; starting ids engine-fallback, stale-output, font-substituted, step-failed:<step>, feature-lost, asset-skipped, code-not-run, diagram-failed), absolute paths by default with a setting absolute|home|typed and a `paths` field, `id: null` allowed for now (new diagnostics must carry an id; legacy naming complete), and ONE object for `--json` and `--api`
The CLI result in `lib/pdfmd_result` and the reference describe the shipped schema.
D224 adds `notes` (ID and text), `exit_code`, `routes`, `engine_candidates`,
`auto`, `cache_hits`, `attachments`, `stale_outputs`, output byte counts and
the build and step timings. Permission advice stays in diagnostic text.
The separate text record holds commands, environment details and tool output.
The text below records the earlier design discussion. Decision A (D170) agreed the principle (one versioned, additive-only record, started small) and a rough field list; it did not fix NAMES or SHAPES, and those become a permanent promise once released. So no code is written until the author has answered the questions below.
Smallest useful record (one JSON object on stdout, nothing else; chatter stays on stderr):
```
{ "api": 1,
  "status": "ok" | "degraded" | "failed",
  "outputs": [ { "path": "/abs/out.pdf", "format": "pdf" } ],
  "engine": { "requested": "lualatex" | null, "used": "typst" },
  "fallbacks": [ { "from": "lualatex", "to": "typst", "why": "engine-failed" } ],
  "warnings": [ { "id": "table-mismatch", "message": "...", "source": "a.md", "line": 12 } ],
  "error": null | { "id": "...", "message": "...", "fix": "pdfmd --doctor" },
  "timings": { "total_s": 3.2 },
  "record": "/abs/path/to/the/build/record" }
```
Why this small: `pages`, `fonts`, file sizes, hashes and a per-step timing list are left OUT on purpose (each could be added later; none could be removed). `status: degraded` is defined narrowly: the engine used is not the engine requested (a fallback), or the PDF on disk is an older one kept after a failed build (D171). A warning does NOT make a build degraded until severity classes exist (agents.md section 3 item 3 is still open). Warning ids reuse the names `--mute` already accepts (not every diagnostic has one yet: an unnamed one would carry `id: null`, which the author may prefer to forbid until all have names). Paths are absolute. A usage error (exit 2) also prints a record, with `status: failed` and an `error`.
Exit codes: unchanged (0 ok, 1 failed, 2 usage); 3 for degraded only when opted in (D170).
`--api`: wraps the same object, `{"ok": true, "result": <record>}`.
QUESTIONS FOR THE AUTHOR, in this order: (1) are these field NAMES and this small set acceptable? (2) `degraded` = fallback or stale output only: yes/no? (3) absolute paths, or as typed? (4) may an unnamed warning appear with `id: null`, or must every diagnostic get an id first? (5) `--json` and `--api` share one object (recommended)?
Waits on these answers: `--json`, `--dry-run --json`, `--doctor --json`/`--fix`, `--explain CODE`, `--profile agent`, the `--strict=codes` question.

<!-- proposed: last-failed no-fallback -->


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
