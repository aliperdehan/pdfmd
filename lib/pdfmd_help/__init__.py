"""`pdfmd --help` in tiers (v3.25.14).

`pdfmd --help` is one short page: what to type for the usual jobs and the dozen options people reach for. `--help all`
is argparse's complete list; `--help TOPIC` is that list cut to one subject (`pdfmd --help tables`). Every option
belongs to a topic below (a test checks it); one that is left out still shows under "other" and in `--help all`.

Without this package argparse keeps its single long page. Since 3.33.0 that is not a shipped case: pdfmd.py stops at start
when its lib/ folder is missing.
"""

from __future__ import annotations

import argparse
import sys

from pdfmd_base import RESULT_LISTENER

# topic -> (what it covers, option strings; a short form or any alias of an option names it)
TOPICS: dict[str, tuple[str, tuple[str, ...]]] = {
    "agent": ("unattended builds and the JSON receipt", ()),
    "output": ("where the result goes, in what format, with which engine. "
               "Style and preamble discovery skip selected inputs and recorded outputs.", (
        "-o", "-d", "--rewrite", "--no-rewrite", "--allow-overwrite", "-e", "--converter", "--engine-fallback", "-t", "--from", "--flavour", "--wikilink-embed-depth", "--rst-constructs", "--no-rst-constructs", "--numbered-references", "--unclosed-comment", "--edit", "--init-vscode", "-f", "--editor", "-y", "--metadata-precedence", "--preset", "--presets", "--kit", "--kit-stack", "--kits", "--global-metadata", "-V", "--css", "--css-scope", "--open", "--bopen", "-w", "--keep-aux", "--self-contained",
        "--no-self-contained", "--paper", "--paragraph-spacing", "--pdf-title", "--pdf-subject", "--pdf-author", "--pdf-keywords",
        "--bookmarks", "--header", "--footer", "--page-numbers", "--no-page-numbers", "--attach-links", "--shrink", "--no-shrink", "--no-citeproc", "--pagecite", "--fullcite-list", "--bibliography-indent", "--bibliography", "--template", "--csl", "--extract", "--text-to-markdown",
        "--stylesheet", "--style", "--css-file", "--format", "--page-size", "--orientation", "--border",
        "--border-top", "--border-left", "--border-bottom", "--border-right", "--as-html",
        "--document-title", "--body-class", "--subject", "--author", "--keywords", "--input", "--workers")),
    "modes": ("several files, one report, slides, a long document in parts", (
        "-p", "--no-presentation", "--slide-level", "-b", "-r", "--report-in-order", "--recursive", "-j", "-i", "--exclude-unnumbered", "--section", "--whole",
        "--split", "--split-depth", "--list-parts", "--newest", "--all", "--include-never", "--which")),
    "source": ("a PDF that carries its source, an assembled single file, comments", (
        "--stop-at", "--assemble-only", "--merge", "--embed-metadata", "--no-embed-metadata", "--lua-mode", "--strip-comments",
        "--keep-comments", "--strip-comments-in", "--keep-comments-in", "--attach-bibliography", "--attach-csl", "--attach-source",
        "--no-attach-source", "--no-attach-csl", "--attach-template", "--no-attach-template", "--bundle", "--bundle-packages", "--no-bundle", "--restore", "--list", "--unpack",
        "--slim", "--trust-embedded", "--entry", "--mdz-lenient", "--mdz-kits", "--share", "--share-list",
        "--share-with", "--share-without", "--share-whole", "--share-keep", "--hybrid", "--check-source")),
    "tables": ("CSV, widths and spacing", (
        "--extract-tables", "--extract-inline-csv", "--expand-tables", "--csv", "--no-csv", "--csv-rows", "--csv-cols", "--csv-note", "--table-keep", "--table-numbers", "--table-names",
        "--tables-dir", "--tables-inline", "--table-repair", "--fix-tables", "--dry-run")),
    "history": ("build notes, backups, versions of a document", (
        "--stamp", "--no-stamp", "--stamp-mode", "--stamp-store", "--stamp-packages", "--stamp-scope",
        "--stamp-partial", "--no-stamp-partial", "--stamp-output", "--no-stamp-output", "--stamp-pdf-metadata", "--no-stamp-pdf-metadata", "--backup",
        "--no-backup", "--backup-format", "--history-to-file", "--history-to-notes", "--history", "--history-all",
        "--history-diff", "--history-restore", "--no-restored-note", "--init-backups", "--backup-folder",
        "--global", "--merge-history", "--dry-run")),
    "code": ("code blocks and inline code", ("--line-numbers", "--no-code-wrap")),
    "raw": ("raw HTML, LaTeX, Typst and Word pieces inside Markdown, page breaks", (
        "--raw", "--no-raw", "--raw-for", "--pagebreak", "--no-pagebreak", "--pagebreak-marker", "--linebreak", "--no-linebreak", "--markup", "--no-markup", "--show-hidden", "--show-comments", "--no-show-comments", "--calc", "--no-calc", "--expand-calc", "--calc-digits", "--calc-round", "--calc-subs", "--no-calc-subs", "--calc-typeset", "--no-calc-typeset", "--calc-typeset-upright", "--calc-typeset-italic", "--calc-noindent", "--no-calc-noindent", "--calc-space", "--calc-align", "--calc-constants", "--calc-export")),
    "markdown": ("plain Markdown, text and ASCII output (--to gfm, txt, ascii), and Markdown that carries its source", (
        "--gfm-scripts", "--gfm-math", "--ascii-missing", "--keep-source", "--no-keep-source", "--restore", "--list")),
    "view": ("reading a document in the terminal: styled text, tables, math as text (--view, --to ansi)", (
        "--view", "--pager", "--colour", "--width")),
    "fonts": ("scripts, fonts, emoji, transliteration", (
        "--fallback", "--missing", "--check-fonts", "--translit", "--emoji-fallback", "-f")),
    "builtin": ("the built-in renderer used when there is no Pandoc or PDF engine", (
        "--family", "--no-autolinks", "--no-html", "--allow-unsafe-urls", "--allow-remote-images",
        "--emoji-fallback", "--paper")),
    "office": ("Word / OpenDocument output and direct .typ / .html builds. "
               "CSV and spreadsheet files outside the project need tool-paths permission or folder trust. Spreadsheet fallback follows soffice-timeout and PDFMD_NO_SOFFICE. Project timeouts only tighten by default.", (
        "--check-docx", "--include-linked", "--init-reference", "--import", "--apply-defaults", "--no-apply-defaults", "--hybrid")),
    "crop": ("cutting and exporting PDF pages. Cropped Office exports use numbered names to protect existing files. "
             "For an existing PDF, set chatter and mute in its YAML metadata or use --chatter and "
             "--mute crop-empty-page,crop-already-pdf to hide notes about blank pages and PDFs left unchanged during a picture export",
             ("--crop", "--no-crop", "--crop-pad", "--crop-ignore-bottom", "--crop-page", "--image-dpi", "--image-quality",
              "--image-background", "--page-numbers", "--no-page-numbers", "--page-folder", "--no-page-folder")),
    "excerpts": ("local source records, citation resolution and detachment", ("--excerpts",)),
    "serve": ("the local server and JSON API behind the web UI (for the Mac app, a browser, or your own tools)", ("--serve", "--serve-new", "--api")),
    "cache": ("faster rebuilds", ("--cache", "--cache-location", "--cache-plots", "--clear-cache", "--cache-info", "--no-cache", "--seed-labels", "--seed-calc")),
    "setup": ("installing, configuring and checking pdfmd itself", (
        "--typst-dir", "--diagram-dir", "--emoji-dir",
        "--python-dir", "--pandoc-dir", "--pikepdf-dir", "--translit-dir", "--batchocr-dir", "--tui-dir",
        "--kits-dir", "--templates-dir", "--csl-dir", "--math-dir", "--ocr-data-dir", "--graphviz-dir", "--calibre-dir",
        "--data-dir", "--fonts-dir", "--tools-dir", "--setup", "--profile", "--agent-defaults-max-kib", "--disabled", "--init-config", "--show-config", "--install", "--uninstall", "--completion", "--doctor", "--fix", "--json", "--json-paths",
        "--check-dependencies", "--version", "--upgrade", "--allow-document-limits", "--trust", "--untrust", "--trust-file", "--trust-lua",
        "--deep", "--init", "--doc", "--print", "--path",
        "--user-path", "--add-to-path", "--remove-from-path", "--show-user-path", "--yes",
        "--pandoc-path", "--git-path", "--typst-path", "--tectonic-path", "--chrome-path", "--tesseract-path", "--soffice-path", "--dot-path",
        "--mmdc-path", "--poppler-path", "--ghostscript-path", "--mutool-path")),
    "debug": ("seeing what pdfmd decided, and turning decisions off. Project diagram-timeout values only tighten by default. "
              "Use pdfmd-options.diagram-timeout in front matter. Private Lua helper paths and controls in metadata emit internal-key-ignored", (
        "-v", "-q", "--no-auto", "--full-paths", "--path-style", "--path-up", "--debug", "--keep-aux", "--strict", "--exit-degraded", "--chatter", "--mute", "--log", "--summary", "--check", "--check-ignore", "--explain",
        "--json", "--json-paths", "--max-asset-mb", "--max-output-mb", "--read", "--read-cap", "--build-time", "--no-build-time", "--time-format", "--build-log", "--last-build", "--failed")),
}

COMMON = {
    "-o": "output file (a folder with -b), the extension picks the format",
    "-t": "output format: docx, odt, html, typst, epub, latex ...",
    "-e": "PDF engine, or a family: tex, html, typst, office",
    "-d": "save the PDF in the current folder, not beside the source",
    "-y": "metadata YAML file(s); a bare -y turns discovery off",
    "-b": "every Markdown file in the folder, one result each",
    "-r": "all of them joined into one document",
    "-p": "Beamer slides",
    "--section": "build only these sections of a document in parts",
    "-w": "rebuild whenever the source changes",
    "--open": "open the result when it is done",
    "-v": "show every automatic decision and the commands run",
    "--json": "one build result on stdout (see --help debug)",
}

SHORT = """\
pdfmd: Markdown (and other Pandoc-readable files) to PDF, Word or HTML. It finds the metadata, preamble, filters,
fonts and an engine that works by itself.

  pdfmd                    build the Markdown file in this folder (when there is only one)
  pdfmd report             report.md -> report.pdf (the .md is optional; the name may be approximate)
  pdfmd report -t docx     another format: docx, odt, html, typst, epub ... (or -o report.docx)
  pdfmd -b                 every Markdown file in the folder, one PDF each
  pdfmd -r                 all of them joined into one PDF
  pdfmd report#results     just one section of a long document (report@results where # is a comment)
  pdfmd -w report          rebuild whenever something changes
  pdfmd --view report      read it in the terminal: styled, tables drawn, paged (also: cat x.md | pdfmd --view)
  pdfmd --restore a.pdf    write back attached source (may normalise front matter)

{options}

A failed build exits non-zero and identifies unchanged earlier outputs on stderr.

More:
  pdfmd --help TOPIC       the options of one subject:  {topics}
  pdfmd --help all         every option, the complete list
  pdfmd --doctor           what is installed and what is missing        pdfmd --setup   change the defaults
  README / CHANGELOG: https://github.com/aliperdehan/pdfmd
"""


# Topics the config can switch off as a whole (v3.27.8, `disabled:` in config.yaml, `pdfmd --setup` and `d`): their
# options are hidden from --help, completion and the setup screen, and refused on the command line unless --disabled
# is given. An option that also belongs to a topic still on stays. Keep build and setup controls available. The agent guide owns no options.
CORE = ("output", "setup", "debug", "agent")
DISABLEABLE = tuple(topic for topic in TOPICS if topic not in CORE)


def topics_of(action: argparse.Action) -> set[str]:
    return {topic for topic, (_, names) in TOPICS.items() if any(name in names for name in action.option_strings)}


def hide(parser: argparse.ArgumentParser, disabled) -> list[argparse.Action]:
    """Hide the options of switched-off topics from `parser`'s help (they still parse); returns their actions."""
    off = {topic for topic in disabled or () if topic in DISABLEABLE}
    parser.pdfmd_disabled = off
    hidden = []
    for action in _option_actions(parser):
        topics = topics_of(action)
        if topics and topics <= off:
            action.help = argparse.SUPPRESS
            hidden.append(action)
    return hidden


def _option_actions(parser: argparse.ArgumentParser) -> list[argparse.Action]:
    return [action for action in parser._actions if action.option_strings]


def _named(action: argparse.Action, names: tuple[str, ...]) -> bool:
    return any(option in names for option in action.option_strings)


def uncovered(parser: argparse.ArgumentParser) -> list[str]:
    """The options that belong to no topic (a test keeps this empty)."""
    every = {name for _, names in TOPICS.values() for name in names}
    return [action.option_strings[-1] for action in _option_actions(parser)
            if not _named(action, tuple(every)) and "-h" not in action.option_strings
            and action.help != argparse.SUPPRESS]          # an internal option (--ascii-stdio) has no page


FIGURE_FIT_HELP = ("pdfmd-options.figure-fit: on (default) or off. LaTeX and Typst fit images and their captions "
                   "to the page body. A figure image can override it with fit=on or fit=off. "
                   "Typst still warns about figures that are too tall when fitting is off.\n")

FAILED_BUILD_HELP = ("A failed build exits non-zero. If an earlier output is unchanged, pdfmd keeps it and prints "
                     "its name and modification time on stderr, including with -q.\n")

AGENT_HELP = """\
pdfmd for an agent

Start in the project folder. Name the source and destination explicitly.
  pdfmd --doctor --json
  Review missing before --doctor --fix, which installs without prompting.
  pdfmd report.md -e inkmd -o out.pdf --profile agent --dry-run --json
  pdfmd report.md -e inkmd -o out.pdf --profile agent --json

The agent profile needs one Markdown file and one PDF engine. It disables prompts,
automatic user and folder defaults, and engine fallback. It still reads
the document. Review untrusted input before building.
Use --rewrite only when replacing an existing output is intended.
For HTML, use -o out.html and omit -e. Run one build per invocation.

Read the JSON receipt
  Parse stdout once. Send stderr to a separate log.
  api is 1. Ignore new fields. Check exit_code and status together.
  outputs lists path, format and bytes. paths defaults to absolute.
  A preview gives inputs and engine.chosen without writing the output.
  engine.requested and engine.used describe the build. Check fallbacks.
  found lists discovered files or parts. defaults lists names and values.
  warnings have id, message, source and line. Locations can be null.
  Warnings alone leave status unchanged. Check every entry in degraded.
  error has id, message and fix on failure. record points to a log if kept.
  timings.total_s is elapsed time in seconds.

Build exit codes
  0  Completed. Check for degraded output even on success.
  1  Failed. An unchanged earlier file can still exist in stale_outputs.
  2  Usage error. Check error.message before retrying.
  With --exit-degraded, a successful engine fallback or font substitution
  can give exit 3. Other degradations can still give exit 0.

Investigate
  pdfmd --explain CODE --json       cause and remedy, or similar names
  pdfmd report.md --check          check the source without a full build
  pdfmd --doc agents --print        read the agent guide without a pager
"""


JSON_BUILD_HELP = """\
JSON build result
  pdfmd FILE --json writes one object on stdout. Chatter goes to stderr.
  Use it for one file or one --report build from source documents.
  --dry-run --json previews a named source without writing. Read inputs,
  outputs, engine.chosen, found and defaults. No engine has run.
  Run PDF inputs and batch inputs separately.
  Run --help and --version separately from --json.
  --json-paths formats structured path fields. absolute is the default.
  home uses ~/ under the home folder. typed keeps matched command-line
  spellings and uses working-folder-relative paths where possible.
  Diagnostic messages may still contain absolute paths.
  For PDF OCR and standalone text-to-Markdown, the command line or the
  per-install and user config selects the form. Builds also apply document,
  metadata and folder settings when there is no command-line choice.

  api is 1. The schema is additive-only.
  status is ok, degraded or failed. Read degraded even when the exit code is 0.
  exit_code gives the process status. paths names the path form.
  outputs lists {path, format, bytes}. stale_outputs lists old destinations.
  routes and engine_candidates report the route and PDF engine choices.
  auto lists automatic decision kinds. cache_hits counts observed reuse.
  attachments gives destination paths and attachment counts.
  engine gives {requested, used}. Each fallback gives {from, to, why}.
  found lists {kind, path} for metadata, preamble, filter, kit and csl, and
  {kind, count} for parts. defaults lists {name, value} with open names.
  warnings lists {id, message, source, line}. Unknown IDs or locations may be
  null. warnings alone never change status. notes lists {id, text}.
  degraded lists {id, message}. IDs include engine-fallback, stale-output,
  font-substituted, step-failed:polish, step-failed:shrink, step-failed:attach-source,
  step-failed:stamp, step-failed:backups, feature-lost, asset-skipped, code-not-run,
  math-not-converted and diagram-failed.
  error is null or {id, message, fix}. Usage errors exit 2 with id usage-error.
  timings provides total_s, build_s and named steps, in seconds.
  record is the text build log path or null.
  A stale output is degraded and the failed command still exits non-zero.
  See pdfmd --doc reference for details.

"""

READ_CAPS_HELP = ("\npdfmd-options: pandoc-defaults-attribution-max-files and pandoc-defaults-attribution-max-bytes cap "
                  "optional Pandoc defaults reads for warning attribution. rst-defaults-max-files and "
                  "rst-defaults-max-bytes cap the rst image check's defaults reads. wikilink-heading-max-files and "
                  "wikilink-heading-max-bytes cap linked note reads. obsidian-vault-max-files and obsidian-vault-max-bytes "
                  "cap vault settings reads. Each file count defaults to 64. "
                  "eisvogel-template-max-bytes caps the Tectonic-to-LaTeX template preflight. "
                  "If that cap is hit, auxiliary-read-limit describes the change to the engine chain. "
                  "kit-style-max-bytes caps kit style inspection and staging. TeX also searches the original directory of an unstaged kit dependency. "
                  "The rst defaults and Eisvogel byte caps are 8388608 (8 MiB); the other file byte caps are 1048576 each. "
                  "table-box-max-bytes caps each Unicode box table at 16777216 bytes (16 MiB); "
                  "a larger box stays literal and emits table-box-limit. "
                  "embed-max-total-bytes caps each Obsidian note expansion at 67108864 admitted bytes (64 MiB); "
                  "further embeds become links and emit one note-embed-total-limit. "
                  "The lowest valid global value wins, including for attribution without a document. "
                  "Set caps in --setup or the user config. A trusted project can raise a cap with a warning. "
                  "Use --read-cap NAME=COUNT to set one of these caps for one run.\n"
                  "Set retained-global-metadata-max-bytes in --setup or the user config to cap the optional read "
                  "of an omitted global metadata file. The default is 1048576 bytes. A refused read keeps the tighter of the "
                  "remaining global and built-in caps.\n")

PROPERTIES_HELP = ("pdfmd-options.properties: show: false (default), true (ordinary non-empty keys), all, "
                   "or a list of keys. hide removes keys, labels renames them, place is top (default) or end, "
                   "and style is table (default), list or inline. Slides use properties only when the document "
                   "sets properties in its own front matter. Also in --setup.\n")

PRE_CITEPROC_HELP = ("pdfmd-options.lua-filter-before-citeproc: named Lua filters run before citation processing. "
                    "Use a path or list, or append with lua-filter-before-citeproc+. Default: none.\n")


CITATION_ALIASES_HELP = ("pdfmd-options.citation-aliases: map short keys to bibliography keys before citeproc, e.g. "
                         "{short: existing-key}. Real keys win. Missing targets warn. Default: none.\n")

NUMBERED_REFERENCES_HELP = ("pdfmd-options.numbered-references: trailing numbered source lists become Pandoc citations "
                            "when every marker matches. On by default in pdfmd and obsidian, off in pandoc, gfm and "
                            "commonmark. Set on or off to override the flavour. Use --numbered-references on or off for one run. "
                            "With a citeproc bibliography, web sources keep their own list and numbers. "
                            "--check reports numbered-references-off for a matching document with conversion off. "
                            "--to md writes the converted citations and references. Also in --setup.\n")


def _check_codes() -> str:
    from pdfmd_check import CODES

    return ("\n--check codes\n"
            "  HTML <pre> blocks are literal for attribute, heading, empty-emphasis and citation-use checks.\n"
            + "".join(f"  {code} ({severity}): {description}\n"
                      for code, (severity, description) in CODES.items()))


def _full(parser: argparse.ArgumentParser) -> str:
    return parser.format_help() + ("\npdfmd-options.pandoc-memory: heap size (512m, 2g); unset = off. Project values can only tighten it by default.\n"
                                 "pdfmd-options.indent (or indent:): false/unset = writer default; true = the writer's standard indent; lengths: 0.5in, 3em, 1cm. LaTeX and Beamer reject percentages, including 0%.\n"
                                 + FIGURE_FIT_HELP + PRE_CITEPROC_HELP + CITATION_ALIASES_HELP + NUMBERED_REFERENCES_HELP + PROPERTIES_HELP
                                 + ENGINE_CARD_HELP + READ_CAPS_HELP + FAILED_BUILD_HELP + "\n" + JSON_BUILD_HELP + _check_codes())


ENGINE_CARD_HELP = ("Use -e CARD or pdf-engine to name a registered PDF engine card. --kits shows cards and "
                    "--doctor explains the order and missing programs. Card names can end in .exe; built-in "
                    "engine words and their .exe spellings are reserved. A converter card gives another format "
                    "and is refused in the PDF list.\n"
                    "pdfmd-options.converters maps an output format to an ordered list, such as "
                    "converters: {docx: [pandoc, calibre]}. Use --converter docx=pandoc,calibre for one run. "
                    "--doctor and --kits show the lists. Name a card to use it. A list advances only if a converter "
                    "is missing or declares the failure retryable. Doctor announces new cards once. "
                    "See --doc kits for engine.retryable.\n"
                    "pdfmd-options.engine-card-timeout can lower, never raise, the configured limit (300 seconds by default) "
                    "for a card without its own timeout; a nearer folder's lower value can be replaced by the document's, "
                    "but never above that configured limit. Set options.engine-error-scan-kib in the user config "
                    "to limit regex matching to the first and last parts of long stderr (default 64 KiB each).\n")


def _topic(parser: argparse.ArgumentParser, topic: str) -> str:
    """argparse's own help for the options of one topic (the others are hidden for the moment)."""
    if topic == "agent":
        return AGENT_HELP
    summary, names = TOPICS[topic] if topic != "other" else ("options no topic claims", ())
    every = tuple({name for _, listed in TOPICS.values() for name in listed})
    hidden: list[tuple[argparse.Action, object]] = []
    for action in _option_actions(parser):
        keep = _named(action, names) if topic != "other" else not _named(action, every)
        if "-h" in action.option_strings:
            keep = True
        if not keep:
            hidden.append((action, action.help))
            action.help = argparse.SUPPRESS
    previous = parser.description
    parser.description = f"{topic}: {summary}"
    if topic == "tables":
        parser.description += (". column-estimate: count (default) | measure (LaTeX/Typst PDF, --verbose: measured/cached). "
                               "table-chars: 95. table-row-spacing: 1.4. table-style: off | spaced | zebra | rules. "
                               "Equal dashes use default sizing in Typst, HTML, EPUB, Word and ODT. "
                               "table-align: justify (&j&, align=j). "
                               "table-height-mode: grow (default) | pin (&pin&). "
                               "table-height-shrink: off (default) | on (&shrink&, &no-shrink&). "
                               "table-height-shrink-min: 50 (percent). "
                               "table-colons: ignore | count. column-widths: auto (default) | keep | force. column-word-ceil: on | off. "
                               "column-ceil-margin: 25%. --check: table-unparsed. See --setup.")
    try:
        text = parser.format_help()
        if topic == "raw":
            text += ("\npdfmd-options.comment-blocks: true blanks ::: comment blocks before builds and dependency scans. "
                     "--attach-source keeps the original block for restore.\n")
        if topic == "serve":
            text += ("\nAn invalid request path returns request-target (400). "
                     "A supplied Origin must parse with the HTTP scheme and an expected local authority (403 on failure).\n")
        if topic == "output":
            text += ("\npdfmd-options.pandoc-memory: heap size (512m, 2g); unset = off. Project values can only tighten it by default.\n"
                     "pdfmd-header-file-N: extra numbered LaTeX header paths. Project paths must stay beside or below the document, "
                     "without .. or an outside link. Use the tool-paths permission or trusted folders for outside paths.\n"
                     "pdfmd-options.tex-resources: extra folders for TeX's input search path, added after the document's folder "
                     "(a macro of your own that reads a file beside an \\input-ed file). Relative entries start beside the file that "
                     "names them; tex-resources+: appends. A project entry must stay inside its folder unless the tool-paths "
                     "permission or folder trust allows it. Default: empty.\n"
                     "pdfmd-options.header-max-kib: per-file size limit in the LaTeX header merger (default 1024 KiB). "
                     "The merger skips non-regular and oversized files. The limit also caps inspection during Office kit preamble settlement. "
                     "The smallest global value wins. Project files can tighten the limit.\n"
                     "pdfmd-options.office.profile: a Lua Office profile. A project selection needs the tool-paths permission "
                     "or a trusted folder, including package defaults and automatic discovery. A refusal uses the default profile "
                     "unless the user enables office-profile-fallback.\n"
                     "pdfmd-options.indent (or indent:): false/unset = writer default; true = the writer's standard indent; lengths: 0.5in, 3em, 1cm. LaTeX and Beamer reject percentages, including 0%.\n"
                     + FIGURE_FIT_HELP + PRE_CITEPROC_HELP + CITATION_ALIASES_HELP + NUMBERED_REFERENCES_HELP + PROPERTIES_HELP
                     + ENGINE_CARD_HELP)
        if topic == "office":
            text += ("\noptions.include-linked (user config): off by default. A picture that an office file only links to, on this "
                     "computer or in the web, is left out with a warning (office-links-left-out); --include-linked takes it in for one run.\n")
            text += ("\noptions.office-profile-fallback (user config): off by default. Set it to true to use your own "
                     "options.office.profile when a named project profile is refused. The agent profile ignores it.\n"
                     "The Office profile reads the selected kit's generated LaTeX preamble before discovered preamble files. "
                     "Profiles can find original merged package declarations, including multi-line spellings. "
                     "Settlement notes name the remedy for a clash, size cap, mode conflict or invalid UTF-8. "
                     "Changed oversized preambles are left out of the profile copy with a note. "
                     "--no-auto preamble skips those files and keeps the kit's header.\n"
                     "If defaults lookup times out during Office preflight, retry with a local defaults file.\n")
        if topic == "output":
            text += ("\nA bare Lua reader in global metadata uses the build working folder. "
                     "If a different file exists beside the metadata, global-lua-reader-relative gives "
                     "its absolute path for --from.\n")
        if topic == "cache":
            text += ("\noptions.tex-safe-cache-dir (user config): absolute writable folder for reusable LaTeX "
                     "assets. Avoid characters such as % and #. Cache children must resolve inside it. "
                     "A file or unwritable directory falls back to the usual cache for its assets with a note. The fallback child must resolve within that cache. "
                     "All headers under it count as pdfmd's own. Unset uses the usual cache.\n")
        if topic == "setup":
            text += ("\noptions.outside-project-bibliography (user config): allow (default) or refuse. "
                     "Refuse also covers excerpts and --check, and stops conversions whose Pandoc defaults name an outside bibliography. "
                     "Allowed outside BibTeX files with @preamble warn about raw TeX.\n")
            text += ("\noptions.project-template-symlink (user config): allow (default) or refuse template links "
                     "leaving the project, including Pandoc template partials and Office reference documents. "
                     "An automatically selected ms template through an outside link reports "
                     "ms-template-link-outside when allowed. See --doc templates.\n")
            text += ("\nOn macOS, if a downloaded Calibre disk image stays attached, pdfmd prints the manual detach command.\n")
        if topic == "debug":
            text += READ_CAPS_HELP + "\n" + FAILED_BUILD_HELP + "\n" + JSON_BUILD_HELP + _check_codes()
        return text
    finally:
        parser.description = previous
        for action, text in hidden:
            action.help = text


def _short(parser: argparse.ArgumentParser) -> str:
    rows = []
    for key, text in COMMON.items():
        action = next((item for item in _option_actions(parser) if key in item.option_strings), None)
        if action is None:
            continue
        longer = next((name for name in action.option_strings if name.startswith("--")), None)
        flags = action.option_strings[0] + (f", {longer}" if longer and longer != action.option_strings[0] else "")
        if action.nargs != 0 and action.metavar:
            flags += f" {action.metavar}"
        rows.append((flags, text))
    width = max(len(flags) for flags, _ in rows) + 2
    options = "Common options:\n" + "\n".join(f"  {flags.ljust(width)}{text}" for flags, text in rows)
    off = getattr(parser, "pdfmd_disabled", set())
    return SHORT.format(options=options, topics=", ".join(topic for topic in TOPICS if topic not in off))


def _write(text: str) -> None:
    """Print `text`; a console that cannot show a character (a cp1252 Windows pipe and the CJK sample in
    `--translit`'s help) gets `?` for it instead of a traceback."""
    text = text if text.endswith("\n") else text + "\n"
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        sys.stdout.write(text.encode(encoding, "replace").decode(encoding))


class TieredHelp(argparse.Action):
    """`-h` / `--help` [TOPIC]: the short page, a topic, or `all`."""

    def __init__(self, option_strings, dest=argparse.SUPPRESS, default=argparse.SUPPRESS, **kwargs):
        super().__init__(option_strings, dest=dest, default=default, nargs="?",
                         choices=["all", "other", *TOPICS], metavar="TOPIC",
                         help="this help; `--help all` lists every option, `--help TOPIC` one subject ("
                              + ", ".join(TOPICS) + ")")

    def __call__(self, parser, namespace, values, option_string=None):
        if RESULT_LISTENER.get() is not None:
            parser.error("--help cannot be combined with --json")
        if values is None:
            text = _short(parser)
        elif values == "all":
            text = _full(parser)
        elif values in getattr(parser, "pdfmd_disabled", set()):
            text = (f"The {values} features are switched off (`pdfmd --setup`, d). `pdfmd --disabled --help {values}` "
                    "shows them; `--disabled` also lets one run use them.")
        else:
            text = _topic(parser, values)
        _write(text)
        parser.exit()
