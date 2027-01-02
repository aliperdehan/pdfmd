"""The command line: `build_parser`, the whole argparse tree of `pdfmd` (every option, its help text and the topics of
`--help TOPIC`), with the `type=` checks of its options (`csv_note_argument`, `csv_count_argument`, `table_keep_argument`,
`calc_round_argument`, `calc_digits_argument`) and the modes `--seed-labels` offers (`pdfmd_labels_modes`).

Moved out of `pdfmd.py` unchanged (v3.33.40), with `BUILD_LOG_MODES` (`--build-log MODE`) and `STOP_STAGES`
(`--stop-at STAGE`); `BUILD_LOG_CLI` stays in `pdfmd.py`; `ASSEMBLED_KEY` lives in `pdfmd_assemble.embed`,
and `ASSEMBLED_FORMAT` and `ASSEMBLED_SUFFIX` live in `pdfmd_output`. `core` is the `pdfmd` module, bound by `pdfmd.py` when it loads (the first binding wins); the pdfmd names the
code uses (`ASSEMBLED_SUFFIX`, `BOPEN_HELP`, `BUNDLE_MAX_MB`, `CACHE_LOCATIONS`, `CALC_ALIGNS`, `CALC_ROUNDS`, `CSS_SCOPES`,
`LUA_MODES`, `METADATA_PRECEDENCES`, `PATH_STYLES`, `PDFMD_VERSION`, `SEED_CALC_MODES`, `STAMP_MODES`, `STAMP_SCOPES`,
`STAMP_STORES`, `UNCLOSED_WORDS`, `ansi_width_argument`, `calc_digits_value`, `csv_count`, `csv_note_mode`, `install_kind`,
`table_keep_count` and `uninstall_kind`) are read as `core.X` when `build_parser` runs. `core.install_kind`,
`core.uninstall_kind` (`pdfmd_install`'s, re-exported by `pdfmd.py`) and `core.ansi_width_argument` (a stand-in there that loads
`pdfmd_ansi.cli`) are the same function objects the options had before, so argparse's "invalid ... value" messages name them as
before. `pdfmd_help` and `pdfmd_labels` are imported inside the functions, as they were. `pdfmd.py` re-exports `build_parser`
(`main`, `lib/pdfmd_compat`, `lib/pdfmd_setup` and the tests call it).

`PASS_THROUGH` (DECISION 82): a Pandoc long option that is a unique start of a longer pdfmd option (`--bibliography` of
`--bibliography-indent`) would be taken by argparse's abbreviation for the pdfmd one. Each is registered as an exact option of
its own, which beats an abbreviation, and `Parser.parse_known_args` puts its tokens back among the Pandoc options where they
stood, so everything that reads them (the start-folder paths, the command-line bibliography layer) sees what it saw before.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pdfmd_base import core
from pdfmd_base import RESULT_LISTENER, result_event
from pdfmd_base import spelling


PASS_THROUGH = ("--bibliography", "--read", "--template", "--csl")      # Pandoc's options that are a unique start of a pdfmd one (tests/test_bibliography_indent.py)
# Pandoc's options that always take a value, which may stand after a space. pdfmd's own are skipped when they are looked at.
PANDOC_VALUES = frozenset("""
    -A -B -F -H -L -M -T -d --abbreviations --base-header-level --chunk-template --citation-abbreviations --columns
    --default-image-extension --defaults --dpi --email-obfuscation --eol --epub-chapter-level --epub-cover-image --epub-embed-font
    --epub-metadata --epub-subdirectory --extract-media --figure-caption-position --filter --highlight-style --id-prefix
    --include-after-body --include-before-body --include-in-header --indented-code-classes --ipynb-output --log --lua-filter
    --markdown-headings --math-method --metadata --number-offset --pdf-engine-opt --reference-doc --reference-location
    --request-header --resource-path --shift-heading-level-by --split-level --syntax-definition --syntax-highlighting --tab-stop
    --table-caption-position --title-prefix --toc-depth --top-level-division --track-changes --typst-input --variable --variable-json
    --wrap
""".split())
PERSONA_ALIASES = "long aliases from mdpdf, md2pdf and inkmd"


class PassThrough(argparse.Action):
    """A Pandoc option pdfmd only names; its tokens go back to Pandoc (`Parser.parse_known_args`), nothing is kept here."""

    def __call__(self, parser, namespace, values, option_string=None):
        pass


def with_pass_through(arguments: list[str], extras: list[str], *, data_dir=False) -> list[str]:
    """`extras` (what argparse left unknown, in order) with each `PASS_THROUGH` option and its value back where it stood in
    `arguments`. After `--` every word is a path, as argparse reads it."""
    out, rest, index = [], 0, 0
    while index < len(arguments) and arguments[index] != "--":
        token = arguments[index]
        flag = token.partition("=")[0]
        if flag in PASS_THROUGH or (data_dir and flag == "--data-dir"):
            step = 1 if "=" in token else 2
            out += arguments[index:index + step]
            index += step
            continue
        if rest < len(extras) and token == extras[rest]:
            out.append(token)
            rest += 1
        index += 1
    return out + extras[rest:]


class EngineRequest(argparse.Action):
    """Keep the last engine as usual and count explicit occurrences for profiles. A program named by a path from the folder
    pdfmd was started in keeps its place: the build runs in another folder."""

    def __call__(self, parser, namespace, values, option_string=None):
        namespace.engine_occurrences = getattr(namespace, "engine_occurrences", 0) + 1
        if values and os.path.dirname(values) and os.path.isfile(os.path.expanduser(values)):
            values = os.path.abspath(os.path.expanduser(values))
        setattr(namespace, self.dest, values)


class Setup(argparse.Action):
    """`--setup [SCREEN|FOLDER] [KEY=VALUE ...]`: the first word in `setup` ("" for none), the others as typed in `setup_words`."""

    def __call__(self, parser, namespace, values, option_string=None):
        namespace.setup, namespace.setup_words = (values[0] if values else ""), list(values[1:])


class HelpFormatter(argparse.HelpFormatter):
    def _format_actions_usage(self, actions, groups):
        # Python 3.9/3.10 leave spaces behind when a whole group is hidden,
        # then assert that wrapping the usage does not change its spacing.
        return " ".join(super()._format_actions_usage(actions, groups).split())

    # argparse wraps help text with textwrap's defaults, which break a word at its hyphen: a full line
    # ended `--reference-` and the next began `doc`, so a flag copied from `--help` was wrong. Flags and
    # compound words now stay whole (a word longer than the line is still broken, as before).
    def _split_lines(self, text, width):
        import textwrap
        text = self._whitespace_matcher.sub(" ", text).strip()
        return textwrap.wrap(text, width, break_on_hyphens=False)

    def _fill_text(self, text, width, indent):
        import textwrap
        text = self._whitespace_matcher.sub(" ", text).strip()
        return textwrap.fill(text, width, initial_indent=indent, subsequent_indent=indent,
                             break_on_hyphens=False)


class _ArgumentToken(str):
    """Give each argument its own identity, even when two have the same text."""


class Parser(argparse.ArgumentParser):
    """pdfmd's parser: the unknown options it returns (Pandoc's) include the `PASS_THROUGH` ones it registers."""

    def error(self, message):
        result_event("usage", message)
        super().error(message)

    def _get_option_tuples(self, option_string):
        matches = super()._get_option_tuples(option_string)
        # Keep established abbreviations such as --colo unambiguous when both
        # spellings name the same flag.
        canonical = {(match[0], match[1]) for match in matches}
        return [match for match in matches if match[1][2:] == spelling.british(match[1][2:])
                or (match[0], "--" + spelling.british(match[1][2:])) not in canonical]

    def _get_value(self, action, arg_string):
        if isinstance(arg_string, _ArgumentToken):
            arg_string = str(arg_string)
        return super()._get_value(action, arg_string)

    def _values_joined(self, arguments):
        """(`arguments` in which each of Pandoc's options that has its value after it, or a value with a space in it, is one word without
        a space, since argparse takes the rest for files; those words with what was typed). A NUL, which no argument can hold, marks them."""
        out, typed, index = [], {}, 0
        while index < len(arguments):
            token = arguments[index]
            if token in ("--", "--excerpts"):
                break
            flag, words = self._pandoc_words(arguments[index:index + 2])
            if words:
                word = f"{flag}{'=' if flag.startswith('--') else ''}\0{len(typed)}"
                typed[word] = words
                out.append(word)
                index += len(words)
                continue
            out.append(token)
            index += 1
        return out + arguments[index:], typed

    def _pandoc_words(self, words):
        """(the option, the words that belong together) when ``words`` begin with one of Pandoc's options that argparse would misread;
        else (None, [])."""
        token = words[0]
        flag = token.partition("=")[0] if token.startswith("--") else token[:2]
        if not flag.startswith("-") or flag == "-" or flag in self._option_string_actions or self._get_option_tuples(flag):
            return None, []
        if token == flag:
            return flag, words if flag in PANDOC_VALUES and len(words) == 2 and words[1] != "--" else []
        if " " not in token or " " in flag or not (token.startswith("--") or flag in PANDOC_VALUES and not os.path.exists(token)):
            return None, []
        return flag, [token]

    def parse_known_args(self, args=None, namespace=None):
        given = sys.argv[1:] if args is None else list(args)
        arguments, typed = self._values_joined(given)
        named, extras = self._parse_words(arguments, namespace)
        return named, [word for token in extras for word in typed.get(token, [token])]

    def _parse_words(self, arguments, namespace):
        parsed = arguments.copy()
        input_action = self._option_string_actions["--input"]
        has_named_input = False
        for index, token in enumerate(arguments):
            if token in ("--", "--excerpts"):
                break
            flag = token.partition("=")[0]
            if flag.startswith("--") and "--input".startswith(flag):
                has_named_input |= self._option_string_actions.get(flag, input_action) is input_action
            if token in ("--attach-source", "--embed-source") and arguments[index + 1:index + 2] != ["private"]:
                # The original switch can come immediately before a positional file.
                parsed[index] += "=true"
        if has_named_input:
            parsed = [_ArgumentToken(token) for token in parsed]
            # A reparse must start with the same caller-supplied defaults.
            initial_namespace = None if namespace is None else argparse.Namespace(**vars(namespace))
            named, extras = super().parse_known_args(parsed, initial_namespace)
            if (mixed := self._mixed_inputs(parsed, extras)) is not None:
                named, extras = super().parse_known_args(mixed, namespace)
            elif namespace is not None:
                vars(namespace).update(vars(named))
                named = namespace
            extras = list(map(str, extras))
        else:
            named, extras = super().parse_known_args(parsed, namespace)
        if named.quiet:
            if named.quiet > 3:
                self.error("-q can be given at most three times")
            if named.verbose or named.debug:
                self.error("-q cannot be combined with -v/--verbose or --debug")
        orientation = getattr(named, "persona_orientation", None)
        if orientation is not None:
            size, _ = core.paper_words(named.paper)
            named.paper = ",".join(filter(None, (size, orientation)))
        if getattr(named, "_persona_stylesheet", False):
            del named._persona_stylesheet
            if named.engine is None and named.to != "html":
                named.engine = "html"
        # Keep D229's Pandoc data search in its original position among defaults.
        forward = named.data_dir is not None and named.install is None and not named.fix
        return named, with_pass_through(arguments, extras, data_dir=forward)

    def _mixed_inputs(self, arguments, extras):
        """Return a parse with unclaimed positional runs treated as inputs.

        Preserve the arguments already forwarded with unknown Pandoc options.
        Use identity to distinguish them from equal tokens consumed by pdfmd.
        """
        extra_ids = {id(token) for token in extras}
        if not extra_ids or extra_ids - {id(token) for token in arguments}:
            return None
        mixed = []
        forwarding = changed = False
        for index, token in enumerate(arguments):
            is_extra = id(token) in extra_ids
            if token == "--":
                tail = arguments[index + 1:]
                mixed.extend(["--input=" + path for path in tail] if is_extra else [token, *tail])
                changed |= is_extra
                break
            if not is_extra:
                forwarding = False
            elif self._parse_optional(token) is not None:
                forwarding = True
            elif not forwarding:
                token = "--input=" + token
                changed = True
            mixed.append(token)
        return mixed if changed else None


class PersonaStylesheet(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        namespace.css = [*namespace.css, values]
        namespace._persona_stylesheet = True


class ReportVersion(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if RESULT_LISTENER.get() is not None:
            parser.error("--version cannot be combined with --json")
        print(f"pdfmd {core.PDFMD_VERSION}", flush=True)
        options = core.config_options()
        if core.option_flag(options.get("version-check")):
            from pdfmd_install.provenance import report_newer_version

            report_newer_version(options.get("version-check-cache-hours"))
        parser.exit()


class PersonaBorder(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        from pdfmd_compat import MDPDF_BORDER_SIDES, mdpdf_npm_length

        side = MDPDF_BORDER_SIDES[option_string]
        namespace.variable = [*namespace.variable, f"geometry:{side}={mdpdf_npm_length(values)}"]


def add_persona_aliases(parser: argparse.ArgumentParser) -> None:
    """These long spellings have a conversion meaning and are free in the downstream command lines."""
    from pdfmd_compat import MDPDF_BORDER_SIDES

    group = parser.add_argument_group(PERSONA_ALIASES)
    group.add_argument("--input", dest="path", default=argparse.SUPPRESS, action="append", type=Path, metavar="FILE",
                       help="name an input file or folder (repeat it or mix it with positional inputs in command-line order)")
    group.add_argument("--stylesheet", "--style", "--css-file", dest="css", default=argparse.SUPPRESS,
                       action=PersonaStylesheet, metavar="FILE",
                       help="add a style sheet (like --css) and select an HTML PDF engine unless an engine is named")
    group.add_argument("--format", "--page-size", dest="paper", default=argparse.SUPPRESS, type=str.casefold, metavar="SIZE",
                       help="paper size, like --paper")
    group.add_argument("--orientation", dest="persona_orientation", type=str.casefold, choices=("portrait", "landscape"),
                       help="set the orientation of the paper")
    for flag, side in MDPDF_BORDER_SIDES.items():
        group.add_argument(flag, dest="variable", default=argparse.SUPPRESS, action=PersonaBorder, metavar="LENGTH",
                           help=f"set geometry:{side} (px are converted to points)")
    group.add_argument("--as-html", dest="to", default=argparse.SUPPRESS, action="store_const", const="html",
                       help="write HTML, like --to html (the last target switch wins)")
    group.add_argument("--workers", dest="jobs", default=argparse.SUPPRESS, type=int, metavar="N", help="alias for --jobs")
    group.add_argument("--document-title", metavar="TEXT",
                       help="override title metadata; write a full page for HTML output")
    group.add_argument("--body-class", action="append", default=[], metavar="CLASS",
                       help="add classes to the HTML body (repeat or separate classes with spaces)")
    for flag, name in (("--subject", "subject"), ("--author", "author"), ("--keywords", "keywords")):
        group.add_argument(flag, dest=f"pdf_{name}", default=argparse.SUPPRESS, metavar="TEXT", help=f"alias for --pdf-{name}")


def attach_source_argument(value: str) -> bool | str:
    if value == "true":
        return True
    if value == "private":
        return value
    raise argparse.ArgumentTypeError("use --attach-source or --attach-source private")


def csv_note_argument(value: str) -> str:
    found = core.csv_note_mode(value)
    if found is None:
        raise argparse.ArgumentTypeError(f"{value!r}: short, off or full")
    return found


def csv_count_argument(value: str) -> int | str:
    found = core.csv_count(value)
    if found is None:
        raise argparse.ArgumentTypeError(f"{value!r}: a whole number of rows or columns, or all")
    return found


def table_keep_argument(value: str) -> int:
    found = core.table_keep_count(value)
    if found is None:
        raise argparse.ArgumentTypeError(f"{value!r}: a whole number of rows (0 lets every table break)")
    return found


def wikilink_depth_argument(value: str) -> int:
    digits = value.strip()
    if digits.isascii() and digits.isdecimal():
        try:
            return int(digits)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError("expected a whole number of at least 0")


def calc_round_argument(value: str) -> str:
    if value.strip().lower() not in core.CALC_ROUNDS:
        raise argparse.ArgumentTypeError(f"{value!r}: even (2.5 rounds to 2, as R and Python do) or away (2.5 rounds to 3)")
    return value.strip().lower()


def calc_digits_argument(value: str) -> str:
    found = core.calc_digits_value(value)
    if found is None:
        raise argparse.ArgumentTypeError(f"{value!r}: like 4sf (four significant figures) or 2dp (two decimal places)")
    return found


BUILD_LOG_MODES = ("on", "failed", "off")
STOP_STAGES = ("markdown", "tex", "pdf")


def pdfmd_labels_modes() -> tuple[str, ...]:
    try:
        import pdfmd_labels
    except ImportError:
        return ("off",)
    return pdfmd_labels.MODES


def build_parser() -> argparse.ArgumentParser:
    try:
        from pdfmd_help import TieredHelp           # without pdfmd_help argparse keeps its one long page (since 3.33.0 not a shipped case)
    except ImportError:
        TieredHelp = None
    parser = Parser(description="Convert Markdown (and other Pandoc-readable) files to PDF or another format with Pandoc.",
                    add_help=TieredHelp is None, formatter_class=HelpFormatter)
    if TieredHelp is not None:
        parser.add_argument("-h", "--help", action=TieredHelp)
    parser.add_argument("--version", action=ReportVersion, nargs=0, default=argparse.SUPPRESS,
                        help="print the installed version. Enable 'Check PyPI for a newer pdfmd release' in --setup "
                             "to see update notices. The check is off by default. It caches results for 24 hours unless "
                             "you change the lifetime in --setup")
    parser.add_argument("--upgrade", action="store_true",
                        help="print upgrade guidance for this install")
    parser.add_argument("path", type=Path, nargs="*", action="extend",
                        help="Markdown name, input files or folders; several paths build separately (default: current directory)")
    parser.add_argument("-p", "--presentation", action="store_true", default=None,
                        help="create Beamer slides. Also pdfmd-options.presentation in front matter, metadata and kit "
                             "modes, or options.presentation in folder and global config")
    parser.add_argument("--no-presentation", dest="presentation", action="store_false",
                        help="turn off Beamer slides for this run, overriding the document's settings")
    parser.add_argument("--slide-level", type=int, help="Beamer heading level used for slide breaks")
    parser.add_argument("-b", "--batch", action="store_true",
                        help="build named files or folders of *.md. Skip non-inputs, verified build outputs and "
                             "inputs that share a planned destination with a preferred input.")
    parser.add_argument("-r", "--report", "--book", action="store_true",
                        help="combine all Markdown files in PATH into one PDF")
    parser.add_argument("--report-in-order", action="store_true",
                        help="keep the given Markdown file order with -r/--report instead of sorting by chapter metadata")
    parser.add_argument("--recursive", action="store_true",
                        help="include Markdown files in subdirectories (batch and report/book modes; "
                             "off by default, both search the given directory only)")
    parser.add_argument("-o", "--out", "--output", type=Path,
                        help="output directory (batch) or filename (single-file/report/book); "
                             "a recognized extension (e.g. .html, .tex, .typ) also selects the "
                             "target format, same as --to. Without --to, an unknown ending is an error")
    from pdfmd_log import CHATTER_LEVELS
    parser.add_argument("-q", dest="quiet", action="count", default=0,
                        help="-q shows warnings and results, -qq shows results, -qqq keeps only errors. "
                             "--chatter takes precedence for pdfmd. When reading a PDF, the quiet flags still pass one -q to batchocr. "
                             "Incompatible with -v/--verbose and --debug")
    parser.add_argument("--chatter", type=lambda word: word.strip().casefold(), choices=CHATTER_LEVELS, metavar="LEVEL",
                        help="build output: off, result, warnings, normal (default, with build progress), verbose or debug. Also "
                             "`pdfmd-options: {chatter: LEVEL}` and `--setup`")
    parser.add_argument("--mute", action="append", metavar="ID[,ID]",
                        help="accept named diagnostics without printing them or failing --strict. Also "
                             "`pdfmd-options: {mute: [ID]}` and `--setup`")
    parser.add_argument("--log", type=Path, metavar="FILE",
                        help="append build diagnostics, including hidden and muted lines, to FILE. "
                             "FILE must be separate from the build inputs, including selected metadata, and the output. After rendering, "
                             "a write error is reported once output bookkeeping finishes. Also "
                             "`pdfmd-options: {log: FILE}` and `--setup`")
    parser.add_argument("--summary", action="store_true",
                        help="after the last build result, count unmuted warnings, notes and errors, "
                             "unless chatter is off for every document. Also `pdfmd-options: {summary: true}` and `--setup`")
    parser.add_argument("--strict", action=argparse.BooleanOptionalAction, default=None,
                        help="a build that printed a warning (an engine that failed and was replaced, a missing glyph, "
                             "TeX repairs, repaired source control characters, a Pandoc [WARNING]...) counts as failed: "
                             "the output is kept, the exit code is 1 "
                             "(also `pdfmd-options: {strict: true}`); --no-strict overrides the document")
    parser.add_argument("--exit-degraded", action=argparse.BooleanOptionalAction, default=None,
                        help="pdfmd-options.exit-degraded: true or this flag makes a successful build exit 3 "
                             "if it used a fallback engine or substituted a font. Off by default, including under "
                             "--profile agent. Streaming writes the completed output and preserves exit 3. "
                             "--no-exit-degraded overrides the setting; failed builds keep their usual exit status")
    parser.add_argument("--build-time", action=argparse.BooleanOptionalAction, default=None,
                        help="print how long a build took on its closing line (`OK  a.md > a.pdf  in 3:07`; on by default; "
                             "--verbose adds the time of every step). Also `pdfmd-options: {build-time: off}`")
    parser.add_argument("--build-log", choices=BUILD_LOG_MODES, metavar="MODE",
                        help="the record of each build, kept in the cache for debugging afterwards (on, failed: only a build "
                             "that failed, off). Includes TeX Live and loaded LaTeX package versions where available. "
                             "Also `pdfmd-options: {build-log: failed}`; `build-log-keep` and "
                             "`build-log-max-size` (KiB, at least 1) are settings too; project size and retention caps can only tighten by default")
    parser.add_argument("--last-build", action="store_true",
                        help="print the newest record of FILE's build (see --build-log)")
    parser.add_argument("--failed", action="store_true", help="with --last-build: the newest record of a build that failed")
    parser.add_argument("--excerpts", nargs=argparse.REMAINDER, metavar="ACTION ...",
                        help="manage the project's local excerpt records: list, show, add, edit, remove, sources, where, export, detach, "
                             "check, reanchor, renumber, rekey, import FILE.pdf --key KEY (add saved PDF annotations; --dry-run previews); "
                             "takes the rest of the command line. --json on every action; --in PATH selects a document or folder. "
                             "pdfmd-options.excerpts names the record file relative to its naming file; off disables discovery. "
                             "Default: nearest excerpts.json beside the document, in metadata/, then parent/folder layers. "
                             "pdfmd-options.excerpt-prefix (default x; --setup) sets the short marker prefix. "
                             "Both : and # are read in either form; canonical forms are @x:ID and @KEY#ID. "
                             "Builds resolve citations using the local record. pdfmd-options.excerpt-page-terms sets the singular and "
                             "plural page terms (p., pp. by default; --setup). "
                             "pdfmd-options.excerpt-repeat: page uses the pagecite page form for repeated sources; default full. "
                             "Checks use excerpt-quote-min-words (3) and excerpt-overlap-words (6; 0 switches overlap off). "
                             "Markup kind: excerpts. "
                             "`pdfmd --excerpts --help` lists command options")
    parser.add_argument("--serve", nargs="?", const="", metavar="FOLDER",
                        help="the web UI's local server for the project FOLDER (default: the working folder) or an .mdz: 127.0.0.1, a random port "
                             "(PDFMD_SERVE_ADDRESS and PDFMD_SERVE_PORT name others, for a container), a token. Prints one JSON line {api, url, port, token, root}; open the url. "
                             "/api/excerpts manages local excerpts; /api/source serves their PDFs. Live preview skips excerpt records and bibliography files outside the project. Stops with Ctrl-C")
    parser.add_argument("--serve-new", action="store_true",
                        help="like --serve, on a new text that has no place yet: it waits in a folder of its own in pdfmd's data folder "
                             "(studio/unsaved/), which the JSON line names (folder). From there, --api POST /api/unsaved "
                             "'{\"file\": \"/full/path/report.md\"}' copies the text and what was put in to its place")
    parser.add_argument("--api", nargs="+", metavar="METHOD PATH [JSON]",
                        help="one request of the web UI's API for the project in the working folder, on stdout: "
                             "`pdfmd --api GET /api/project`, `pdfmd --api GET '/api/file?path=report.md'`, "
                             "`pdfmd --api POST /api/render '{\"text\": \"# Hi\"}'`; JSON `-` reads it from standard input. "
                             "Answers are JSON, with PDF bytes on success for GET /api/source?key=KEY. "
                             "POST /api/build takes file and optional engine, and returns ok and the --json receipt in result. "
                             "The API version is result.api for builds and api for other JSON answers. "
                             "GET /api/excerpts and GET /api/excerpts/check read the local excerpt records and checks")
    parser.add_argument("--time-format", metavar="STYLE",
                        help="how a time is written: auto (0.42 s, 12.4 s, 3:07, 1:02:03, 1 d 02:03:04), clock (03:07), "
                             "seconds (12.4 s), words (3 min 7 s), or a template with {d} {h} {hh} {m} {mm} {s} {ss} {s1} "
                             "{s2} {ms}, e.g. '{h}:{mm}:{ss}'. Also `pdfmd-options: {time-format: clock}`")
    parser.add_argument("--max-asset-mb", type=core.deferred("pdfmd_config.limits", "cli_budget"), metavar="MB",
                        help="a size budget for one image or data file: the build warns about each one over it before it "
                             "starts, --check reports it (asset-large). Windows Typst builds refuse cross-drive copies "
                             "over this limit. Also `pdfmd-options: {max-asset-mb: 5}`; 0 turns "
                             "a document's budget off on the CLI. The smallest enabled global value applies by default")
    parser.add_argument("--max-output-mb", type=core.deferred("pdfmd_config.limits", "cli_budget"), metavar="MB",
                        help="a size budget for the file that is made: the build warns when it is over (output-large), and names the "
                             "largest images behind it. Also `pdfmd-options: {max-output-mb: 20}`; 0 turns it off on the CLI. "
                             "The smallest enabled global value applies by default")
    parser.add_argument("--stop-at", choices=STOP_STAGES, default=None, metavar="STAGE",
                        help="stop the build early, after STAGE: 'markdown' -- the assembled Markdown "
                             "(the parts joined into one file, NAME.assembled.md); 'tex' -- the "
                             "standalone .tex a LaTeX engine would get (same as --to latex, or "
                             "beamer with -p); 'pdf' -- the whole build (default). An -o ending "
                             f"{core.ASSEMBLED_SUFFIX} also means 'markdown'")
    parser.add_argument("--assemble-only", action="store_true",
                        help="shorthand for --stop-at markdown")
    parser.add_argument("--merge", action="store_true",
                        help="one standalone Markdown file that builds alone, anywhere: the parts joined and everything "
                             "pdfmd finds beside the document (metadata, preamble, Lua filters, bibliography, data files "
                             "and pictures) embedded, NAME.assembled.md (or -o). Shorthand for --assemble-only "
                             "--embed-metadata all; --unpack gives the files back. Folder parts marked priority: never "
                             "are skipped unless named or --all is given"),
    parser.add_argument("--embed-metadata", nargs="*", default=None, metavar="KIND",
                        help="with --stop-at markdown: fold what pdfmd discovers beside the document "
                             "into the assembled file, so it builds the same without them. KIND is "
                             "metadata (the YAML files, merged with the front matter after resolving Pandoc key aliases "
                             "in each layer, including inherited inline references), preamble (the "
                             "LaTeX preamble, into header-includes), lua (the Lua filters, see "
                             "--lua-mode) or bibliography (the bibliography and CSL files the metadata "
                             "names; the style itself only with `csl`), hst (the NAME.hst history file), csl (the "
                             "citation style, 10-90 KB, not in the default) or files (the images, CSV data and "
                             "included files the text and preamble point at; text as it is, the rest base64: "
                             "not in the default as it can be big); none given means all but files and csl, "
                             "`all` means every kind")
    parser.add_argument("--no-embed-metadata", action="store_true",
                        help="turn off embedding for this run, even where a document's "
                             "pdfmd-options.embed asks for it")
    parser.add_argument("--lua-mode", choices=core.LUA_MODES, default=None,
                        help="how --embed-metadata carries Lua filters (default: the document's "
                             "pdfmd-options.embed.lua, else embed): 'embed' -- the whole "
                             "filter in a {=pdfmd} block at the end of the file; 'ref' -- only its "
                             "path (a missing one is a warning, and the build goes on); 'apply' -- run "
                             "now, Markdown to Markdown, so the text already has their effect (a "
                             "filter that checks FORMAT is embedded instead); 'off' -- not carried")
    parser.add_argument("--strip-comments", dest="strip_comments", action="store_true", default=None,
                        help="remove every <!-- --> comment from the Markdown that leaves your hands: "
                             "the build, the assembled file (--stop-at markdown) and the source attached to a PDF. "
                             "Escaped openers and comments inside code blocks and code spans stay, and so do "
                             "pdfmd's own markers (<!-- pdfmd-... -->, <!-- pagebreak -->). In a PDF bundle, "
                             "also detach excerpt citations and omit local or embedded record files and PDFs carrying them. A document "
                             "sets it with pdfmd-options.strip-comments")
    parser.add_argument("--keep-comments", dest="strip_comments", action="store_false",
                        help="keep comments, even where a document's pdfmd-options.strip-comments says to "
                             "strip them")
    parser.add_argument("--strip-comments-in", default="", metavar="KINDS",
                        help="strip comments from just these kinds of source (comma-separated: markdown, "
                             "preamble, bibliography, csl, metadata, excerpts, hidden; hide aliases hidden), whatever the rest do. "
                             "Plain hide blocks/spans "
                             "are stripped only when named, never by --strip-comments alone. Kept, the YAML "
                             "files come back as written; Lua filters are never touched")
    parser.add_argument("--keep-comments-in", default="", metavar="KINDS",
                        help="keep the comments of these kinds of source (comma-separated, as "
                             "--strip-comments-in). Keeping excerpts in attached PDF source preserves their markers "
                             "and stores the record file")
    parser.add_argument("--attach-bibliography", choices=("used", "all"), default=None,
                        help="what the attached bibliography holds (and the one --assemble-only and --merge "
                             "embed): 'used' (default) only the entries the "
                             "text cites (and what they cross-reference; all of them if it has "
                             "`nocite: '@*'`), 'all' the file as it is. A document sets it with "
                             "pdfmd-options.attach-bibliography")
    parser.add_argument("--css", action="append", default=[], metavar="FILE",
                        help="an explicit style sheet for HTML, EPUB and the HTML engines' PDF, after any sheets named in "
                             "metadata (css:, -M css:FILE, pdfmd-options.css). Repeat it for more. Discovery of NAME.css or pdfmd.css "
                             "fills in an otherwise unset style sheet. With --css-scope all it is read for the paper, "
                             "margins, body font and size, line spacing, link colour and code font of the other writers too")
    parser.add_argument("--css-scope", dest="css_scope", choices=core.CSS_SCOPES, default=None,
                        help="what a style sheet is for: html (default) the writers that read CSS, all those and the "
                             "settings LaTeX, Typst and Word take from the parts of it that say them (@page size and "
                             "margin, body, a, code and heading rules; @media print counts, @media screen does not), below "
                             "what the document, its metadata and the command line set. A document sets it with "
                             "pdfmd-options.css-scope")
    parser.add_argument("--attach-csl", dest="attach_csl", action="store_true", default=None,
                        help="also attach the citation style (.csl) the metadata names, with the source: it is not "
                             "attached by default (a style is 10-90 KB, apa.csl 86 KB, and the global metadata sets one "
                             "for every document), so a machine that builds the source again needs the style by its name. "
                             "A document sets it with pdfmd-options.attach-csl; --embed-metadata csl does the same for "
                             "an assembled file")
    parser.add_argument("--no-attach-csl", dest="attach_csl", action="store_false",
                        help="attach no style, even where a document's pdfmd-options.attach-csl asks for it")
    parser.add_argument("--attach-template", dest="attach_template", action="store_true", default=None,
                        help="pdfmd-options.attach-template or this flag includes the local Pandoc template "
                             "used by the PDF when attaching its source. Off by default. External templates "
                             "restore under templates/ with a numbered name on collision")
    parser.add_argument("--no-attach-template", dest="attach_template", action="store_false",
                        help="omit the Pandoc template from the attached source")
    parser.add_argument("--attach-source", "--embed-source", dest="attach_source", nargs="?", const=True,
                        type=attach_source_argument, default=None, metavar="private",
                        help="attach the document's whole source (the assembled Markdown, comments "
                             "stripped, plus a manifest of the original layout) to the PDF it builds, so "
                             "`pdfmd --restore FILE.pdf` can write the folder back. A document sets it with "
                             "pdfmd-options.attach-source (alias embed-source). Use --attach-source private "
                             "or attach-source: private as a shortcut to keep excerpts. An explicit strip-comments "
                             "setting that strips excerpts overrides the shortcut")
    parser.add_argument("--no-attach-source", dest="attach_source", action="store_false",
                        help="attach nothing, even where a document's pdfmd-options.attach-source asks for it")
    parser.add_argument("--keep-source", nargs="?", const="packed", choices=("packed", "readable"), default=None,
                        metavar="MODE",
                        help="end a Markdown output (--to gfm, gfm+raw, markdown ...) with its whole source in one "
                             "HTML comment, so `pdfmd --restore FILE.md` can write the folder back. MODE packed "
                             "(default: compressed, nothing in the source can close the comment) or readable (the "
                             "text, `>` escaped). A document sets it with pdfmd-options.keep-source")
    parser.add_argument("--no-keep-source", dest="keep_source", action="store_const", const=False,
                        help="keep nothing, even where a document's pdfmd-options.keep-source asks for it")
    parser.add_argument("--bundle", nargs="?", const="referenced", choices=("sources", "referenced", "all"), default=None,
                        help="with the source, attach the files it cannot carry: 'sources' (what an attached "
                             "PDF gets without this flag) the LaTeX inputs and data the text and preamble "
                             "read, never images (the PDF holds those and --restore takes them out), "
                             "'referenced' (default for --bundle alone) those and the image files, 'all' every file in the "
                             "document's folder except output and housekeeping (hidden files, .aux/.log, "
                             "backups). The template used by the PDF needs --attach-template. A PDF bundle keeps comments and excerpt records by default. "
                             "Implies --attach-source. --restore puts the files back. A document sets it "
                             "with pdfmd-options.bundle (sources | true | all | false); pdfmd-options.bundle-max-mb (default "
                             f"{core.BUNDLE_MAX_MB}) caps the file payload including an attached template; "
                             "source text, manifest, excerpt records and base64 overhead are excluded. "
                             "File links resolving outside the collection folder are skipped. "
                             "Project values only tighten by default")
    parser.add_argument("--bundle-packages", dest="bundle_packages", action="store_true", default=None,
                        help="with --bundle, also store the LaTeX packages and classes of your own TeX tree "
                             "that a preamble loads (a house style installed in texmf-home), so a machine "
                             "without them builds the same. Off by default: they are recorded (name, version) "
                             "and restore tells what is missing. A document sets it with "
                             "pdfmd-options.bundle-packages")
    parser.add_argument("--no-bundle", dest="bundle", action="store_const", const="off",
                        help="attach the source alone, with no files beside it (no LaTeX inputs, no data), even where a document's "
                             "pdfmd-options.bundle asks")
    parser.add_argument("--bookmarks", action="store_true",
                        help="add PDF bookmarks from the Markdown headings when the engine made none "
                             "(ideas from mdpdf; always on under the `mdpdf` command)")
    parser.add_argument("--header", default=None, metavar="LEFT,MIDDLE,RIGHT",
                        help="running header printed on every page; fields may use {page} {pages} {header} "
                             "{date} {title}; write \\, for a comma inside a field")
    parser.add_argument("--footer", default=None, metavar="LEFT,MIDDLE,RIGHT",
                        help="running footer, same fields as --header")
    parser.add_argument("--attach-links", action="store_true",
                        help="attach the local files the document links to, with a paperclip in the margin beside the link")
    parser.add_argument("--paper", default=None, metavar="SIZE",
                        help="paper size (a4, letter ...), with the orientation if you like: a4,landscape; same as "
                             "-V papersize=SIZE, but written for each engine (LaTeX, Typst, WeasyPrint, Calibre, the "
                             "browsers and the native renderers all turn the page)")
    parser.add_argument("--paragraph-spacing", metavar="LENGTH", default=None,
                        help="the space between paragraphs, added to the line spacing: a length (6pt, 1em, 2mm; pt mm cm in "
                             "em), 0 for none, or auto (the default: each engine's own; with `indent: true` none). LaTeX and "
                             "Typst (typst-line-spacing: pandoc keeps the template’s own spacing); the HTML engines take it from a style sheet. Also "
                             "`pdfmd-options: {paragraph-spacing: 6pt}`, or --setup")
    parser.add_argument("--bibliography-indent", metavar="LENGTH", default=None,
                        help="how far the lines of a reference after its first are set in, in the reference list and in the entries "
                             "`[@key]{.fullcite}` places: a length (0.5in, 1.5em; pt mm cm in em), 0 for none, or auto (the "
                             "default: each writer's own list, Pandoc's 1.5em for Typst). Also "
                             "`pdfmd-options: {bibliography-indent: 0.5in}`, or --setup. "
                             "bibliography-line-spacing in pdfmd-options or --setup sets the pitch in LaTeX, Typst, Word and HTML: "
                             "off (default, writer spacing), style (CSL line-spacing), or a positive number (1 for single spacing). "
                             "pdfmd-options.csl takes a CSL file path or {file: FILE, spacing: VALUE}; explicit Pandoc CSL options (--csl) and defaults win for the file")
    parser.add_argument("--bibliography", action=PassThrough, dest="pandoc_bibliography", metavar="FILE", default=argparse.SUPPRESS,
                        help="Pandoc's own option, passed to it as written (both `--bibliography FILE` and `--bibliography=FILE`); "
                             "pdfmd names it so that it is never read as a shortened --bibliography-indent")
    parser.add_argument("--template", action=PassThrough, dest="pandoc_template", metavar="FILE", default=argparse.SUPPRESS,
                        help="Pandoc template or installed selector, passed through to the writer")
    parser.add_argument("--csl", action=PassThrough, dest="pandoc_csl", metavar="FILE", default=argparse.SUPPRESS,
                        help="Pandoc citation style or installed selector, passed through to the writer")
    parser.add_argument("--read", action=PassThrough, dest="pandoc_read", metavar="FORMAT", default=argparse.SUPPRESS,
                        help="Pandoc's own option (the input format, like --from), passed to it as written (both `--read FORMAT` and "
                             "`--read=FORMAT`); pdfmd names it so that it is never read as a shortened --read-cap")
    parser.add_argument("--pagecite", choices=("off", "auto", "style", "page", "drop", "bare", "full"), default=None, metavar="MODE",
                        help="bare [p. 5] after a citation: off (default), auto (CSL chooses), style (real citation), "
                             "page (pages in the style’s brackets), drop; bare/full mean page/style. "
                             "pdfmd-options.pagecite at every layer; pdfmd-options.pagecite-terms: [p., pp.] "
                             "sets the marker terms (e.g. add S.); --setup. Markup kind: pagecite")
    parser.add_argument("--fullcite-list", choices=("rest", "all", "none"), default=None, metavar="WHAT",
                        help="what becomes of the combined reference list when entries were placed in the text with "
                             "`[@key]{.fullcite}`: rest (the placed ones leave it; the default), all (it stays whole) or none "
                             "(no combined list). Also `pdfmd-options: {fullcite-list: rest}`, or --setup")
    parser.add_argument("--family", choices=("helvetica", "times"), default=None,
                        help="font family of the built-in renderer (inkmd)")
    parser.add_argument("--no-autolinks", action="store_true",
                        help="built-in renderer: do not turn bare URLs and e-mail addresses into links")
    parser.add_argument("--no-html", action="store_true",
                        help="built-in renderer: show HTML as literal text instead of rendering the safe subset")
    parser.add_argument("--allow-unsafe-urls", action="store_true",
                        help="built-in renderer: allow javascript:, data:, file: links (trusted Markdown only)")
    parser.add_argument("--allow-remote-images", action="store_true",
                        help="built-in renderer: fetch http(s) images while building")
    parser.add_argument("--include-linked", action="store_true",
                        help="Word, OpenDocument, Rich Text and other office files: take in the pictures that the file only links to, "
                             "on this disk or in the web (they are left out, with a warning; for trusted files only)")
    parser.add_argument("--emoji-fallback", choices=("name", "drop"), default=None,
                        help="built-in renderer: an emoji its font lacks becomes a [name] label or is dropped")
    for name in ("title", "subject", "author", "keywords"):
        parser.add_argument(f"--pdf-{name}", default=None, metavar="TEXT",
                            help=f"set the PDF's {name} property (the document itself is unchanged)")
    parser.add_argument("--extract", action="store_true",
                        help="a PDF input that carries its own pdfmd source is restored by default; "
                             "--extract reads its pages instead (through batchocr), as any other PDF is")
    parser.add_argument("--restore", type=Path, default=None, metavar="FILE",
                        help="write back the folder layout the source a PDF carries (--attach-source), or a Markdown "
                             "file keeps (--keep-source), records (name.md, metadata/, parts/, ...) into "
                             "FILE's NAME.restored/ folder (or -o DIR). It refuses a symbolic link as the destination folder, "
                             "refuses dangling output links and Windows-reserved names, and never overwrites. It may normalise front matter. "
                             "The total bytes of all restored files are capped by pdfmd-options.bundle-max-mb. "
                             "With --list, only show what it carries")
    parser.add_argument("--list", dest="list_only", action="store_true",
                        help="with --restore: show what the PDF carries, write nothing. With an .mdz: "
                             "its files, and which one opens first")
    parser.add_argument("--self-contained", dest="self_contained", action="store_true", default=None,
                        help="for an HTML target: one file with everything inlined (images, CSS; "
                             "--standalone --embed-resources, MathML for math). A document sets it "
                             "with `pdfmd-options: {html: {self-contained: true}}`")
    parser.add_argument("--no-self-contained", dest="self_contained", action="store_false",
                        help="for an HTML target: not self-contained, even where the document says so")
    parser.add_argument("--unpack", action="store_true",
                        help="write what an assembled file embeds (Lua filters, preamble, merged "
                             "metadata) back out as files into NAME.unpacked/ (or -o DIR), checking "
                             "each filter's hash; never overwrites, never edits the file. With an .mdz: "
                             "its folder, as NAME/ (or -o DIR)")
    parser.add_argument("--slim", action="store_true",
                        help="with --unpack: after writing the files, rewrite the assembled file "
                             "without what was unpacked, leaving the document plus its NAME.unpacked/ "
                             "folder, which pdfmd discovers by itself")
    parser.add_argument("--trust-embedded", action="store_true",
                        help="run Lua filters embedded in a document even if this pdfmd did not "
                             "write them (a filter can run any command; by default only ones this "
                             "machine's pdfmd embedded itself run), and the code that came in an .mdz")
    parser.add_argument("--entry", metavar="NAME",
                        help="with an .mdz: build this file of it (a path inside the archive), not the one that opens first")
    parser.add_argument("--mdz-lenient", action="store_true",
                        help="with an .mdz: open it although its manifest cannot be read (as if it had none) or a file name in it is "
                             "not allowed (that file is left out). Each case is named")
    parser.add_argument("--mdz-kits", choices=("own", "packed"), default=None,
                        help="with an .mdz that brought a kit which you have installed too: use yours (own, the default) or the one in "
                             "the archive (packed). Yours is trusted already; a packed one's filters run only after you allow them. For "
                             "every archive: mdz-kits in the options of the user config")
    parser.add_argument("--share", nargs="?", const="", default=None, metavar="FILE",
                        help="save a project as an .mdz for sharing, with the kit it uses, omitting history, backups and assistant folders by default "
                             "(options.mdz-share-exclude), stripping share: from the archived .pdfmd/config.yaml, and verifying "
                             "the result with an isolated build check (default output: NAME.mdz or -o FILE)")
    parser.add_argument("--share-list", action="store_true",
                        help="show the rows, choices, sizes, total size and warnings for --share without writing an archive "
                             "(add --json for machine-readable output)")
    parser.add_argument("--share-with", action="append", default=[], metavar="NAME",
                        help="with --share or --share-list: include a row, folder, file, outside file, package or kit, or set a mode "
                             "(pictures=used, parts=joined); repeat as needed")
    parser.add_argument("--share-without", action="append", default=[], metavar="NAME",
                        help="with --share or --share-list: exclude a row, folder, file, outside file, package or kit; repeat as needed")
    parser.add_argument("--share-whole", action="store_true",
                        help="with --share or --share-list: start from everything in the folder, as -o FILE.mdz writes it, for a copy of "
                             "your own: history, backups and assistant folders are in, --share-without leaves something out, and nothing is built as a check")
    parser.add_argument("--share-keep", action="store_true",
                        help="with --share or --share-list: persist only differences from defaults under share: in .pdfmd/config.yaml")
    parser.add_argument("--read-cap", type=core.deferred("pdfmd_config.limits", "cli_read_cap"), action="append",
                        metavar="NAME=COUNT",
                        help="set an optional read cap for this run, overriding every file layer. Repeat for more "
                             "caps. NAME ends in -max-files or -max-bytes. See --help debug for the names, "
                             "including table-box-max-bytes and embed-max-total-bytes")
    parser.add_argument("--allow-document-limits", type=core.deferred("pdfmd_config.limits", "cli_names"),
                        action="append", metavar="NAME[,NAME]",
                        help="allow these named document limits to be raised for this run (including embed-depth, "
                             "embed-max-bytes, embed-max-total-bytes and wikilink-embed-depth), or use tool-paths to allow "
                             "project executable paths and Lua readers (including bare Lua filenames). For future builds, "
                             "set each allow-document-NAME in the user config or use --trust DIR")
    trust = parser.add_mutually_exclusive_group()
    trust.add_argument("--trust", metavar="DIR",
                       help="trust a folder in the user config list. Lua filters and readers under it run without a trust note, even with --strict")
    trust.add_argument("--untrust", metavar="DIR",
                       help="remove a folder from both user trust lists, or a file that --trust-file let documents read")
    trust.add_argument("--trust-file", nargs=2, metavar=("FILE", "DOCUMENT"),
                       help="let this one document read this one table file (.csv, .xlsx ...) outside its folder, at every build")
    trust.add_argument("--trust-lua", type=Path, nargs="+", metavar="PATH",
                       help="alias for --trust for folders. A file is trusted at its current contents")
    parser.add_argument("-d", "-cwd", "--cwd", "--destination-cwd", action="store_true",
                        dest="destination_cwd",
                        help="save PDFs in the current working directory")
    parser.add_argument("-f", "--font", default=None, help="font to use if glyph fallback is needed")
    parser.add_argument("-e", "--engine", "--pdf-engine", action=EngineRequest, nargs="?", const="", default=None,
                        help="PDF engine, family (tex/html/typst/office), numeric shortcut, or alias; run "
                             "--check-dependencies to see engine choices. 'soffice' (family 'office') is "
                             "a last-resort fallback for Markdown/Pandoc input -- Pandoc -> .docx -> "
                             "headless LibreOffice -- tried only after every tex/typst/html engine has "
                             "failed or is missing in the unrestricted chain, or on request. 'calibre' "
                             "(Calibre's ebook-convert: Pandoc -> one HTML page with MathML -> PDF) and the browsers "
                             "chrome, chromium, edge, brave (family word 'browser': headless, printing the same "
                             "page) are last resorts of the automatic chain, after the numbered engines, and "
                             "are used first when named. With --to an "
                             "ebook or .doc, `-e calibre` / `-e soffice` also name the converter that writes "
                             "it. Meaningless (and ignored) when "
                             "--to targets another non-PDF format. Always wins over a document's own "
                             "pdf-engine/engine front-matter key (see below). A bare -e (no value) "
                             "explicitly requests the full, unrestricted fallback chain across every "
                             "installed engine, overriding even a family restriction in front matter -- "
                             "use it to force output out of a document that would otherwise refuse to "
                             "leave its family. With neither a value nor front matter, the same full "
                             "fallback chain applies by default. A comma list is an ordered chain, tried in "
                             "the order written and nothing else (-e typst,calibre,lualatex; a family word or "
                             "`pandoc`, every engine Pandoc drives, expands in place); a pdf-engine: setting "
                             "takes the same list. Use a registered PDF engine card's name in either list; --doctor "
                             "explains the resolved order and --kits shows card roles")
    parser.add_argument("--converter", action="append", default=[], metavar="FORMAT=LIST",
                        help="choose an ordered list of named converters for one non-PDF output format "
                             "(repeat for different formats); see --help output")
    parser.add_argument("--engine-fallback", choices=("auto", "on", "missing", "off"), default=None, metavar="MODE",
                        help="what a PDF engine's failure does: on (try the next engine), missing (only "
                             "an engine that cannot run here falls through; an error in the document stops the build and "
                             "keeps the PDF already there), off (the first failure stops it), auto (default: on when the "
                             "PDF does not exist yet; else the chain starts with the engine that made it, as missing). "
                             "Confirmed Pandoc input errors, such as invalid YAML or a missing citation file or "
                             "Pandoc include, stop in every mode. "
                             "Also `pdfmd-options: {engine-fallback: MODE}`")
    parser.add_argument("-t", "--to", dest="to", default=None, metavar="FORMAT",
                        help="Pandoc target format, e.g. html, latex (tex), typst, plain (txt), docx; or an ebook only "
                             "Calibre writes: azw3, mobi, kepub, lit, lrf, pdb, rb, snb, tcr, pmlz, htmlz, txtz. "
                             "Default is pdf. An -o/--out filename with a recognized extension "
                             "(single-file/report modes only, e.g. -o notes.html) implies this too; "
                             "an explicit --to always wins. png, jpg, tiff, eps, ps, svg and webp are made from a PDF build. "
                             "For a comma-separated list (e.g. --to pdf,png,docx), the PDF and pictures share a build, "
                             "and -o names a folder. Also pdfmd-options.default-output and --setup. "
                             "Use --template SOURCE or pdfmd-options.template to override Pandoc template discovery. "
                             "Use the bundled eisvogel template for LaTeX output or PDF via pdflatex, xelatex or lualatex")
    parser.add_argument("--from", dest="from_format", default=None, metavar="FORMAT",
                        type=lambda reader: core.load_package("pdfmd_reader").markdown_reader_alias(reader),
                        help="Pandoc source format override (no short flag: -f is --font). Only needed "
                             "when Pandoc's own extension-based guess is wrong, e.g. a .txt file that "
                             "is actually reStructuredText: --from rst. Use --from md to read any extension as Markdown. "
                             "The md alias also takes extension modifiers such as md+smart. "
                             "With .hst history on, changes of the automatic "
                             "reader warn; an explicit --from or pdfmd-options reader never warns")
    from pdfmd_config.destinations import SETTINGS
    for key, description in SETTINGS.items():
        parser.add_argument("--" + key, metavar="DIR", help=description)
    parser.add_argument("--install", nargs="?", const="", type=core.install_kind, metavar="KIND",
                        help="alone: list every kind, size, source, target and removal; with KIND, install an optional piece for pdfmd to use. "
                             "Add --dry-run to show the target without fetching. For fonts:NAME and ocr:LANG it lists files, sizes and missing bytes. "
                             "PDF tools show the command too. Use pikepdf (pip), qpdf, mutool (also mupdf), ghostscript or poppler. "
                             "System installs (brew, winget or the Windows Ghostscript installer) choose their own folder "
                             "and need confirmation or --yes. "
                             "Use eisvogel to copy the bundled LaTeX template and licence into the templates folder. "
                             "Use template:SOURCE (an index name, GitHub repository or URL) or csl:SOURCE (a CSL name or URL). "
                             "When available, Pandoc checks text templates before saving a pin. "
                             "Use a pinned Office reference with --reference-doc SOURCE. "
                             "Append #ASSET-PATH if several assets match. Repeat --install to refresh a pinned copy. "
                             "Other kinds are 'pandoc' (Pandoc's release binary from GitHub, into pdfmd's own tools folder, 31 to 47 MB), 'git' (MinGit from GitHub on Windows, Apple Command Line Tools on macOS after confirmation, or the system package manager on Linux), 'typst' (Typst's release binary from "
                             "GitHub, into pdfmd's own tools folder), 'core' (also 'core:typst' and 'full': Pandoc, Typst and fonts:core, "
                             "53 to 77 MB, a complete Markdown-to-PDF setup with no admin rights), 'math' (md2pdf with offline math, about 150 MB, "
                             "Python 3.11+), 'math:mathjax' (MathJax 4 and its STIX Two math font, about 12 MB to download, and node "
                             "when there is none, about 30 MB: WeasyPrint's PDFs then have their math typeset by MathJax), "
                             "'math:katex' (KaTeX, about 1.5 MB, and node when there is none, "
                             "about 30 MB: WeasyPrint's PDFs then typeset math, KaTeX alone or what MathJax cannot read), 'diagram' (alone: list tools; diagram:all installs D2's release binary, 17 MB, and Graphviz as "
                             "WebAssembly run by node, 2 MB, plus resvg (about 3 MB, SVG to PNG); diagram:d2, diagram:dot or diagram:resvg "
                             "alone), 'core:tex' (also 'cortex': Pandoc, Tectonic and fonts:core, "
                             "49 to 77 MB download), 'calibre' (Calibre, 190 to 360 MB: ebooks as output and input; offers Homebrew or winget "
                             "in a terminal, else downloads the release checked against GitHub's SHA-256: a disk image into "
                             "~/Applications on macOS, an archive into pdfmd's data folder on Linux), 'emoji' (the colour emoji font, about 11 MB, into pdfmd's own "
                             "fonts folder: every engine that can draw colour emoji uses it, and the built-in "
                             "renderer) or 'fonts' (alone: lists the fonts pdfmd can fetch; "
                             "fonts:NAME[,NAME...] installs some, e.g. fonts:arabic,cjk-sc or fonts:core, "
                             "into pdfmd's own folder with no admin rights) or 'ocr' (alone: lists the Tesseract "
                             "languages pdfmd can fetch; ocr:rus,kaz installs some into its own folder) or 'kit' (alone: lists the kits pdfmd "
                             "installed; kit:owner/repo installs the kits of a GitHub repository, kit:owner/repo@v1#name one of them at a "
                             "tag, kit:https://host/x.git any git URL, kit:./folder a folder, kit:apa7 a kit by name from the "
                             "repositories of `kit-sources`; a kit is a folder with a .kit file, at the repository's root or in its "
                             "folders; --uninstall kit:NAME removes it). "
                             "math equals `pip install \"pdfmd-cli[math]\"`. "
                             "A Pandoc or Typst already on PATH always wins over the installed ones")
    parser.add_argument("--translit", metavar="PACKS",
                        help="romanization packs for finding a document by a name typed in Latin letters "
                             "(`mingyun` finds 命運.md): greek, armenian, georgian, hebrew, arabic, hangul, kana "
                             "(built in), han (pinyin, needs pypinyin or anyascii), other (every other script, "
                             "needs anyascii); `all`, `none` (Cyrillic too), `list` shows what is available. "
                             "Cyrillic (Russian, Kazakh, Ukrainian, Belarusian) is always on. Also PDFMD_TRANSLIT")
    parser.add_argument("--fallback", metavar="MODE",
                        help="what to do about characters the main font cannot draw: char (just those "
                             "characters in another installed font), word (the default, using another font for the whole word), "
                             "document (the one installed font that draws most of the document is the main "
                             "font), off (nothing), box (black boxes) or error (stop). `pdfmd-options: "
                             "{fallback: MODE}` or the config file's `options:` set it per document or "
                             "for all")
    parser.add_argument("--missing", metavar="MODE",
                        help="what to do about characters no installed font draws: warn (default), box "
                             "(a black box each) or error")
    parser.add_argument("--check-fonts", action="store_true",
                        help="say which fonts a document would be set in, which characters need a fallback "
                             "font and which no installed font draws (and what to install), without building")
    # Keep the old abbreviation when --json-paths shares its prefix.
    parser.add_argument("--json", "--jso", action="store_true",
                        help="write one versioned JSON object for a file build, --check, --show-config or --doctor")
    parser.add_argument("--json-paths", choices=("absolute", "home", "typed"),
                        help="paths in a JSON build result. Default: absolute. Also pdfmd-options.json-paths")
    parser.add_argument("--show-config", action="store_true",
                        help="show the global config files, their settings and the sources of trusted folders. "
                             "PDFMD_CONFIG names another user file, or switches it off with off or none. Empty uses the usual file")
    parser.add_argument("--text-to-markdown", nargs="?", const="auto", choices=("auto", "force", "paragraphs"), metavar="MODE",
                        help="read .txt input as Markdown: headings, lists, tables and paragraphs guessed from how the text "
                             "is typed, the words never changing (needs batchocr 1.2.5: pdfmd --install batchocr). MODE: "
                             "auto (default; a garbled text gets paragraphs only), force, or paragraphs (no structure). Writes "
                             "notes.md beside the text; with -o x.md that is all it does. Off unless asked")
    parser.add_argument("--profile", metavar="NAME",
                        help="select a run profile (agent or off); overrides PDFMD_PROFILE and profile: in the user config. "
                             "Agent builds one named Markdown file, including with --view or -o -, with isolated defaults "
                             "and no engine fallback. The command line selects the output format, default PDF. "
                             "Give one -e ENGINE for PDF or a converter bridge. Explicitly pass --rewrite to replace "
                             "an existing -o file or one of its numbered picture pages, including in Python API extra_args. "
                             "Document tool pins are ignored and document limits can only tighten. "
                             "Use --log FILE, or --build-log MODE with --cache-location WHERE, to save diagnostics")
    parser.add_argument("--agent-defaults-max-kib", type=int, metavar="KIB",
                        help="under the agent profile, cap each named or nested Pandoc defaults file at KIB "
                             "(positive integer, default 1024). Defaults must resolve inside the invocation folder")
    parser.add_argument("--setup", "--config", nargs="*", action=Setup, metavar="KEY=VALUE",
                        help="change pdfmd's global defaults from a menu (a numbered list; `--setup fancy` is the optional "
                             "full-screen one, installed by `pdfmd --install tui`) instead of editing the config file, or at once "
                             "with `--setup pdf-engine=xelatex papersize=a4` (the names of the config file; `pdf-engine=` puts the "
                             "default back). `--setup FOLDER` (or `.`), with or without KEY=VALUE after it, does it for that folder "
                             "and every folder under it, in FOLDER/.pdfmd/. --config is the same")
    parser.add_argument("--doc", nargs="*", default=None, metavar="NAME",
                        help="the documents of this version, offline: --doc lists them (readme, recipes, agents, changelog, "
                             "reference, templates, windows and the generated reference pages); --doc kits shows the kits reference; "
                             "--doc generated shows the index and --doc generated/options lists all command-line options; --doc NAME "
                             "shows one (the Markdown when the output is not a terminal or with --print, else a web page it opens); "
                             "--doc NAME SECTION shows a part (a number counts the ## headings, else a word of the title); "
                             "--doc search WORD finds the lines that have it; --path says where the file is")
    parser.add_argument("--print", dest="doc_print", action="store_true",
                        help="with --doc: print the Markdown, whatever the output is")
    parser.add_argument("--path", dest="doc_path", action="store_true",
                        help="with --doc: print the path of the document's file and nothing else")
    parser.add_argument("--disabled", action="store_true",
                        help="use features the config switches off (`disabled:` in config.yaml, `pdfmd --setup` and d) "
                             "for this run, and show them in --help")
    parser.add_argument("--init-config", action="store_true",
                        help="write a commented config file (~/.config/pdfmd/config.yaml) if there is none")
    parser.add_argument("--uninstall", metavar="fonts:NAME|ocr:LANG|kit:NAME", type=core.uninstall_kind,
                        help="remove fonts, OCR languages or kits installed by --install, e.g. --uninstall fonts:arabic,cjk, "
                             "ocr:rus or kit:apa7")
    parser.add_argument("--init-reference", nargs="?", const="docx", metavar="FORMAT",
                        help="write reference.docx (or odt, pptx) into this folder: Pandoc's own reference document "
                             "with pdfmd's look, to restyle in Word; pdfmd then uses it for every .docx/.odt/.pptx "
                             "it writes beside it (or below it, or in a metadata/ folder). office.replace values may use "
                             "metadata ($course$ $term$, $$ for a dollar), including office profile changes")
    parser.add_argument("--import", dest="import_file", type=Path, default=None, metavar="FILE",
                        help="open a Word (.docx, .docm, .doc), OpenDocument (.odt, .ott) or Rich Text (.rtf) file "
                             "as a pdfmd project folder (NAME/ beside FILE, or -o DIR): extracts NAME.md with "
                             "comments and tracked changes kept, embedded pictures in media/, keeps the original "
                             "as reference.docx (or reference.odt) and writes metadata.yaml with pdf-engine: soffice")
    parser.add_argument("--completion", choices=("bash", "zsh", "fish"), metavar="SHELL",
                        help="print a tab-completion script for bash, zsh or fish (generated from this command "
                             "line, so it is never out of date), e.g. pdfmd --completion zsh > ~/.zfunc/_pdfmd")
    parser.add_argument("--user-path", nargs="+", metavar=("VERB", "FOLDER"),
                        help="Windows: put folders on your USER PATH (no administrator rights; it asks first, --yes skips the "
                             "question, --dry-run only shows). `--user-path add FOLDER...` adds the folders you name, or, with no "
                             "folder, those of the tools pdfmd found off PATH (--doctor names them); `--user-path remove` takes off "
                             "exactly what pdfmd added; `--user-path show` lists the entries. Nothing else in pdfmd touches PATH. "
                             "The global --setup has the same as a row")
    parser.add_argument("--add-to-path", nargs="*", metavar="FOLDER", default=None,
                        help="the same as --user-path add [FOLDER...]")
    parser.add_argument("--remove-from-path", action="store_true", help="the same as --user-path remove")
    parser.add_argument("--show-user-path", action="store_true", help="the same as --user-path show")
    parser.add_argument("--yes", action="store_true",
                        help="with --user-path, or --install for a kit, template, CSL style or system PDF tool: approve without asking")
    parser.add_argument("--init", nargs="?", const="", metavar="TEMPLATE",
                        help="start a new document from a template: `pdfmd --init article paper` makes the folder paper/ "
                             "(a template that is one file makes paper.md) with the title, author and date filled in "
                             "(-V title=... -V author=...); nothing that exists is overwritten. Alone it lists the "
                             "templates: article, report, notes, slides, book, and yours (a folder or .md file in the "
                             "config folder's templates/, or any path)")
    parser.add_argument("--check", action="store_true",
                        help="read FILE (a scaffold and its parts too) and report what would go wrong or print wrongly, "
                             "without keeping a build: a missing image or csv file, a link or #anchor to nowhere, a duplicate "
                             "{#id}, a @fig:x or \\ref{x} nothing defines, a citation the bibliography lacks, a "
                             "footnote with no text, a skipped heading level, a code fence or <!-- never closed, front "
                             "matter that does not parse, or excerpt markers, locators and quotation problems. "
                             "Citation checks use local bibliography discovery and citation aliases. "
                             "A temporary LaTeX or Typst build can report figures that are too "
                             "tall (figure-too-tall), using the selected engine, kits and tool paths. "
                             "Exit 1 on an error (also on a warning with --strict). With --json the findings are in the build record")
    parser.add_argument("--explain", metavar="CODE",
                        help="explain a diagnostic ID and how to address it, with close names for an unknown ID. Also accepts --json")
    parser.add_argument("--check-ignore", action="append", metavar="CODE[,CODE]",
                        help="with --check: leave out these checks (also `pdfmd-options: {check-ignore: [heading-jump]}`; "
                             "use `<!-- pdfmd-check: ignore CODE -->` on a line or the line above it. "
                             "Code examples keep the directive literal. "
                             "Above a pipe-table header, the comment also covers its separator)")
    parser.add_argument("--check-docx", action="store_true",
                        help="say what a Word build of FILE would make native, draw as a picture or leave out, without "
                             "drawing or writing anything (the macro or environment behind each picture is named)")
    parser.add_argument("--crop", action=argparse.BooleanOptionalAction, default=None,
                        help="cut each PDF page to what it draws. With a source, crop the result of the normal PDF build. "
                             "With an existing PDF, write NAME-crop.pdf. For pictures, crop before drawing them. "
                             "With --to docx or odt, embed the cropped pages as full-page pictures. "
                             "Also pdfmd-options: {crop: true} and --setup (default off). --no-crop overrides the setting. "
                             "Needs pypdf and Ghostscript, MuPDF or Poppler (see --doctor). "
                             "Options: --crop-pad, --crop-ignore-bottom, --crop-page")
    parser.add_argument("--crop-pad", type=float, default=None, metavar="PT",
                        help="with --crop: points of room left around the ink (default 2); also pdfmd-options.crop-pad and --setup")
    parser.add_argument("--crop-ignore-bottom", type=float, default=None, metavar="PT",
                        help="with --crop: ignore the bottom PT points of each page (default 0); also pdfmd-options.crop-ignore-bottom and --setup")
    parser.add_argument("--image-dpi", type=float, default=None, metavar="DPI",
                        help="pixels per inch, above 0 and up to 2400: SVG images and raster diagrams (default 192), "
                             "exported png, jpg, tiff or webp pages (300); "
                             "also pdfmd-options: {image-dpi: N} and --setup")
    parser.add_argument("--image-quality", type=int, default=None, metavar="1-100",
                        help="JPEG or WebP export quality (default 90); also pdfmd-options.image-quality and --setup")
    parser.add_argument("--image-background", default=None, metavar="COLOUR",
                        help="paint this colour behind exported pages, e.g. white or '#ddeeff'. Default transparent "
                             "for formats with alpha and white for opaque raster formats. Use transparent to restore "
                             "the format default. Also pdfmd-options.image-background and --setup")
    parser.add_argument("--page-numbers", action=argparse.BooleanOptionalAction, default=None,
                        help="keep the writer's page numbering (the default), or suppress it with --no-page-numbers. "
                             "Also pdfmd-options: {page-numbers: off} and --setup. A Markdown --crop build suppresses "
                             "page numbers unless --page-numbers is given")
    parser.add_argument("--page-folder", action=argparse.BooleanOptionalAction, default=None,
                        help="with a picture target of several pages: put them in a folder NAME/ (001.png ...; the default) "
                             "or, with --no-page-folder, beside the document as NAME-001.png ... (also `pdfmd-options: "
                             "{page-folder: false}` and --setup)")
    parser.add_argument("--crop-page", type=int, default=None, metavar="N",
                        help="with --crop: keep page N alone, cropped (default all pages); also pdfmd-options.crop-page and --setup")
    parser.add_argument("--editor", metavar="CMD", default=None,
                        help="with --edit: an editor of your own instead of the built-in one (\"code --wait\", \"vim\"); "
                             "the file is watched and rebuilt on every save. On a PDF that carries its source the "
                             "restored source is what it opens. Also `options: {editor: CMD}` in --setup")
    parser.add_argument("--edit", action="store_true",
                        help="edit FILE (default: the Markdown file of this folder) in a small full-screen editor "
                             "with the build one key away (Ctrl-B; F1 lists the keys). Alpha. Needs "
                             "prompt_toolkit: pdfmd --install tui. Other options given beside it are used for the build")
    parser.add_argument("--raw", action="store_true",
                        help="carry the non-Markdown pieces of a document into every output: raw HTML (<img>, "
                             "<table>, <b>...) and raw LaTeX are read by Pandoc into the target's own elements, raw "
                             "Typst is drawn as a vector picture, and nothing is silently dropped for being written in "
                             "another syntax. Per family and syntax: pdfmd-options.raw (or --raw-for)")
    parser.add_argument("--no-raw", action="store_true",
                        help="switch the raw option off for this run, whatever a document's pdfmd-options.raw says")
    parser.add_argument("--raw-for", action="append", metavar="FAMILY=SYNTAXES",
                        help="with --raw or alone: the raw syntaxes one output family takes, e.g. html=tex,typst "
                             "(families: tex, typst, html, office, md; syntaxes: tex, html, typst, office; a syntax "
                             "left out is dropped, the family's own included). Repeat for more families")
    parser.add_argument("--pagebreak", nargs="*", default=None, metavar="KIND",
                        help="carry page breaks into every output format: each spelling of the named families becomes "
                             "the format's own (LaTeX \\newpage, Typst #pagebreak, a CSS break, a Word break ...). "
                             "Families: comment (<!-- pagebreak -->, <!-- pdfmd: pagebreak -->), tex (\\newpage, "
                             "\\clearpage ...), html (a CSS-break or class=pagebreak div), div (::: pagebreak), typst "
                             "(#pagebreak()), word (a raw Word break); bare: all. On, every family, in the pdfmd and obsidian flavours (off with flavour: pandoc); also "
                             "pdfmd-options.pagebreak (true, false or a list) and pdfmd --setup")
    parser.add_argument("--no-pagebreak", action="store_true",
                        help="no page-break carrying for this run, whatever pdfmd-options.pagebreak says")
    parser.add_argument("--pagebreak-marker", metavar="TEXT",
                        help="turn a whole plain-text paragraph matching TEXT into a page break (Pandoc writers); "
                             "also pdfmd-options.pagebreak-marker and pdfmd --setup")
    parser.add_argument("--linebreak", nargs="*", default=None, metavar="KIND",
                        help="carry line breaks into every output format, everywhere (without it: inside table cells only): each "
                             "spelling of the named families becomes the format's own line break (LaTeX \\\\, Typst \\, a Word "
                             "break, HTML <br />). Families: html (<br>, <br/>), tex (\\newline, \\linebreak), typst "
                             "(#linebreak()), word (a raw Word break), context (\\crlf); bare: all. Also pdfmd-options.linebreak "
                             "(auto, true, false or a list) and pdfmd --setup")
    parser.add_argument("--no-linebreak", action="store_true",
                        help="no line-break carrying for this run, whatever pdfmd-options.linebreak says")
    parser.add_argument("--markup", nargs="*", default=None, metavar="KIND",
                        help="carry spellings other Markdown dialects share into every output: callouts (> [!NOTE], "
                             "> [!warning] Title, ::: note) become a box (LaTeX, Typst), a styled div (HTML, EPUB) or a "
                             "quote with a bold title (the rest); toc ([TOC], [[_TOC_]], <!-- toc -->) is the table "
                             "of contents where it stands; centre (<center>, <div align=center>, ::: centre) centres the "
                             "text; highlight (==text==) marks it; underline (<u>text</u>) underlines it; "
                             "spans ([text]{.caps}, .wavy, .dotted) capitalise or underline text (the built-in renderer reports the loss); "
                             "keep (::: keep) holds blocks on one page, "
                             "including in Word; landscape (::: landscape) puts them on landscape pages. OpenDocument supports centre, "
                             "highlight and landscape. Appendix (\\appendix, <!-- appendix -->, "
                             "{.appendix}) letters the sections after it; pagecite ([p. 5]) uses the previous citation (requires --pagecite MODE); excerpts ([@x:1]) resolves local excerpt records; space (\\vspace{1cm}, \\bigskip, <br>) is vertical space; bare: all kinds. On, except space, in the pdfmd and obsidian flavours (off with flavour: pandoc); also "
                             "pdfmd-options.markup (true, false or a list) and pdfmd --setup")
    parser.add_argument("--show-hidden", action="store_true", default=None,
                        help="print plain hide blocks and spans (off by default). This includes hidden headings in contents, "
                             "hidden citations in the bibliography and hidden spans in folded HTML callout titles. Calc hide stays silent. "
                             "Macro-only TeX in a hidden block can still define commands for later maths. "
                             "Also pdfmd-options.show-hidden and pdfmd --setup")
    parser.add_argument("--show-comments", action="store_true", default=None,
                        help="show HTML comments and the active flavour's %%%%comments%%%% in documents, chapters and parts: a box labelled "
                             "Comment (LaTeX, Typst, HTML, EPUB), a real Word comment (docx); the Markdown family keeps them as "
                             "they are. pdfmd's own markers (<!-- pdfmd: ... -->, <!-- pagebreak -->) stay invisible. Off by "
                             "default; also pdfmd-options.show-comments and pdfmd --setup. "
                             "--strip-comments removes ordinary comments before display. "
                             "With pdfmd-options.comment-blocks: true, ::: comment blocks are removed before filters run.")
    parser.add_argument("--no-show-comments", dest="show_comments", action="store_false",
                        help="do not show comments in this run, whatever pdfmd-options.show-comments says")
    parser.add_argument("--rst-constructs", action="store_true", default=None,
                        help="read opt-in reStructuredText directives and roles in Markdown with Pandoc "
                             "(off in all flavours). Also pdfmd-options.rst-constructs and pdfmd --setup")
    parser.add_argument("--no-rst-constructs", dest="rst_constructs", action="store_false",
                        help="leave reStructuredText constructs in Markdown literal for this run")
    parser.add_argument(*spelling.flags("flavour"), dest="flavour", metavar="NAME",
                        type=core.deferred("pdfmd_reader", "cli_flavour"),
                        help="the flavour of Markdown the files are written in: obsidian (%%%%comments%%%% hidden, [[wikilinks]] "
                             "resolved, ![[note]] expanded subject to embed-depth, embed-max-bytes and embed-max-total-bytes "
                             "(64 MiB across note embeds), ^block ids anchored with a span-capable reader, "
                             "#tags visible, foldable callouts and extra task statuses), pdfmd "
                             "(%%%%comments%%%% hidden; the rest of pdfmd's own syntax follows), pandoc (strict "
                             "Pandoc: nothing added), gfm, commonmark, mkdocs (GFM and !!! / ??? admonitions), mdzip (what other programs put into an .mdz), "
                             "or auto (the default: obsidian inside a vault, a folder with "
                             ".obsidian/ above the document, pdfmd elsewhere). A Pandoc reader such as gfm+smart is taken as the reader "
                             "with the flavour on auto, like --from. Also pdfmd-options.flavour (or reader) and pdfmd --setup. "
                             "User presets come from the top-level flavour-presets mapping in the user config, with one built-in base each. "
                             "A relative Lua reader in a user preset is relative to its config file. "
                             "A Lua path given directly to --flavour must be absolute. "
                             "Use pdfmd-options.flavour-overrides for individual preset settings, e.g. {comments: false}. "
                             "A Lua reader selected through settings uses the same trust check as Lua filters. "
                             "With an automatic reader, pdfmd-options.dialect-detect: deep checks for GFM-style blocks "
                             "after front matter, including inside blockquotes, and reads TOML metadata")
    parser.add_argument("--wikilink-embed-depth", type=wikilink_depth_argument, metavar="N",
                        help="set the user ceiling for note embeds during an Obsidian [[Note#Heading]] scan "
                             "(default 0). Project pdfmd-options.wikilink-embed-depth can lower it. "
                             "Also available in --setup")
    parser.add_argument("--numbered-references", metavar="MODE", type=str.casefold, choices=("on", "off"),
                        help="convert matching trailing numbered source lists to citations (on) or keep them as written (off). "
                             "Overrides the document, config and flavour, including strict flavours. Also pdfmd-options.numbered-references and --setup")
    parser.add_argument("--unclosed-comment", dest="unclosed_comment", metavar="WORD", type=str.casefold, choices=core.UNCLOSED_WORDS,
                        help="what a %%%% with no closing %%%% does: hide (the default in an Obsidian vault, as Obsidian does: the rest "
                             "of the note is the comment) or keep (the default elsewhere: it stays text); both warn; also pdfmd-options.unclosed-comment "
                             "and pdfmd --setup")
    parser.add_argument("--no-markup", action="store_true",
                        help="no universal markup for this run, including in the built-in renderer, "
                             "whatever pdfmd-options.markup says")
    parser.add_argument("--gfm-scripts", choices=("unicode", "html", "drop", "ascii"), default=None, metavar="MODE",
                        help="with --to gfm (flat Markdown) or --to txt: how subscripts and superscripts are written -- unicode "
                             "(H2O -> H\u2082O; `_(..)`/`^(..)` for what has no Unicode form; the default), html "
                             "(<sub>/<sup>; unicode in a text file), drop (the plain text) or ascii (`_2`, `^(2+)`). Also "
                             "`pdfmd-options: {gfm: {scripts: ...}}` (`txt:` for text)")
    parser.add_argument("--ascii-missing", choices=("question", "escape", "drop", "fail"), default=None, metavar="MODE",
                        help="with --to ascii: what a character with no ASCII form becomes -- question (`?`, the "
                             "default), escape (`\\u65e5`), drop (nothing) or fail (no file is written). Also "
                             "`pdfmd-options: {ascii: {missing: ...}}`")
    parser.add_argument("--ascii-stdio", nargs="+", metavar="ARG", help=argparse.SUPPRESS)
    parser.add_argument("--gfm-math", choices=("dollars", "fenced"), default=None, metavar="MODE",
                        help="with --to gfm: math as `$..$` / `$$..$$` (default; GitHub, VS Code and Obsidian read it) "
                             "or as ```math fences (GitHub's older form). Also `pdfmd-options: {gfm: {math: ...}}`")
    parser.add_argument("--init-vscode", action="store_true",
                        help="write .vscode/tasks.json with pdfmd build, watch, check and table tasks; never overwrites it")
    parser.add_argument("--extract-tables", action="store_true",
                        help="convert pipe, simple, multiline and grid tables to `.csv` blocks, preserving captions "
                             "and alignment. Backs up the source and verifies with Pandoc. See --table-names and --tables-inline")
    parser.add_argument("--extract-inline-csv", action="store_true",
                        help="also move inline CSV data to tables/<name>.csv (implies --extract-tables). "
                             "`<!-- pdfmd: ignore -->` above a table or block, or under a caption, skips it")
    parser.add_argument("--expand-tables", action="store_true",
                        help="expand `.csv` blocks with all rows and captions. Keep CSV files and respect soffice-timeout")
    parser.add_argument("--table-repair", choices=("pandoc", "header", "widest"), metavar="MODE",
                        help="pipe rows: pandoc (default), header (pad or cut), widest (pad, keep every cell)")
    parser.add_argument("--fix-tables", type=Path, metavar="FILE",
                        help="save normalised pipe and box-drawing tables with a backup. Keeps code fences inside lists "
                             "and raw HTML div blocks under GFM")
    parser.add_argument("--csv", action=argparse.BooleanOptionalAction, default=None,
                        help="build a table from a `::: {.csv}` or `{.tsv}` div (on by default); --no-csv leaves the div as written, "
                             "a plain div with its text. Also `pdfmd-options: {csv: off}`, or --setup. With Pandoc, widths= on the div takes numbers, percentages and * for free columns. "
                             "A wrong width count is repaired with one warning")
    parser.add_argument("--csv-note", type=csv_note_argument, default=None, metavar="MODE",
                        help="note under a cut CSV table: short (default, counts only), full (adds advice), "
                             "or off (keep the \u2026 row). The warning still gives advice. Set with "
                             "`pdfmd-options: {csv: {note: off}}` or --setup. A div's note= wins")
    parser.add_argument("--csv-rows", type=csv_count_argument, default=None, metavar="N|all",
                        help="how many data rows a `::: {.csv}` table shows when its div does not say (default 10). "
                             "Also `pdfmd-options: {csv: {rows: N}}`, or --setup")
    parser.add_argument("--csv-cols", type=csv_count_argument, default=None, metavar="N|all",
                        help="how many columns a `::: {.csv}` table shows when its div does not say (default 7). "
                             "Also `pdfmd-options: {csv: {cols: N}}`, or --setup")
    parser.add_argument("--table-keep", type=table_keep_argument, default=None, metavar="N",
                        help="keep a Markdown table of up to N body rows on one page, for a Lua filter that reads "
                             "`tablekeep` (nulabreport.lua; 0 lets every table break). Also `pdfmd-options: "
                             "{table-keep: N}`, or --setup")
    parser.add_argument("--view", action="store_true",
                        help="read the document in the terminal: styled text (bold, italic, code, box-drawn tables, lists, "
                             "math as text) wrapped to the window, through a pager when it is longer. = `--to ansi -o -` "
                             "+ a pager. Takes files, `-` or a pipe, else the Markdown files here, else what you type "
                             "(Ctrl-D ends it)")
    parser.add_argument("--rewrite", action=argparse.BooleanOptionalAction, default=None,
                        help="replace an older output of the same name (the default); --no-rewrite writes `report (1).pdf` "
                             "(the first free number) and leaves the old file alone. Also `pdfmd-options: {rewrite: false}`, "
                             "`{rewrite-name: \"{stem}-{n}{ext}\"}` for the exact numbered Pandoc filename, or --setup. "
                             "When keeping a PDF with picture exports, existing same-stem companions also reserve the name. "
                             "A watch (-w) always rewrites")
    parser.add_argument("--allow-overwrite", action="store_true",
                        help="write the output over a file that this build reads (its settings, a preamble, bibliography, style, "
                             "template or part), which is refused otherwise; the old file is kept in the backup folder")
    parser.add_argument("--pager", action=argparse.BooleanOptionalAction, default=None,
                        help="with --view: use $PDFMD_PAGER / $PAGER / the `pager_command` setting / `less -FRX` when stdout is a terminal "
                             "(the default); --no-pager prints it all. Also `pdfmd-options: {pager: false}` (and "
                             "`{pager_command: \"bat --paging=always\"}` for the command), or --setup")
    parser.add_argument("--calc", action=argparse.BooleanOptionalAction, default=None,
                        help="evaluate inline code followed by `{=}` (`2026 - 2006`{=} is 20) and the lines of a `::: calc` div "
                             "(`C = n / V = {ans:4sf}`); --no-calc leaves them as written. On by default; also "
                             "`pdfmd-options: {calc: {enabled: false}}` (or `calc: off`), or --setup")
    parser.add_argument("--expand-calc", action="store_true",
                        help="Print one Markdown file with .calc-each CSV templates expanded, before Pandoc.")
    parser.add_argument("--calc-digits", type=calc_digits_argument, default=None, metavar="4sf|2dp",
                        help="how many figures a calculated value shows: 4sf (four significant figures), 2dp (two decimal "
                             "places). Unset: as R prints, up to 7 figures. `{ans:2dp}` in a span wins. Also "
                             "`pdfmd-options: {calc: {digits: 4sf}}`, or --setup")
    parser.add_argument("--calc-round", type=calc_round_argument, default=None, metavar="even|away",
                        help="how round() in a calculation settles an exact half: even (the default; 2.5 is 2, as R and Python "
                             "do) or away from zero (2.5 is 3). Also `pdfmd-options: {calc: {round: away}}`, or --setup")
    parser.add_argument("--calc-subs", action=argparse.BooleanOptionalAction, default=None,
                        help="a calculation shows its expression with the names replaced by their values in front of the result "
                             "(`ppm = C * V = 0.002 * 34.41 = 28.12`); the computation keeps the full values. {subs} on a line "
                             "forces it, {nosubs} stops it. Use {exp} or calc.exp for aggregate working (names then values), "
                             "calc.shorten to shorten long expansions. Also `pdfmd-options: {calc: {subs: true}}`, or --setup")
    parser.add_argument("--calc-typeset", nargs="?", const="inline", choices=("inline", "display"), default=None, metavar="inline|display",
                        help="print each calculation as typeset maths instead of plain text: names with subscripts (C_EDTA becomes C with an "
                             "EDTA subscript), a centred dot for *, Greek letters. `--calc-typeset` (inline) keeps the label and the unit as "
                             "text in the line; `--calc-typeset display` makes each `::: calc` line a centred display formula with the label "
                             "and the unit inside it (it does not wrap). Works in the writers that have maths (LaTeX, Typst, HTML, Word...); "
                             "the others keep the text. Off by default; --no-calc-typeset turns it off. Also "
                             "`pdfmd-options: {calc: {typeset: true|display}}`, or --setup")
    parser.add_argument("--no-calc-typeset", dest="calc_typeset", action="store_const", const="off",
                        help="print calculations as plain text (the default); turns --calc-typeset, or the document's typeset setting, off")
    parser.add_argument("--calc-typeset-upright", metavar="PIECES", default=None,
                        help="pieces of a name a typeset calculation sets upright (\\mathrm), comma separated: V for V_el, e for c_e. The "
                             "default is a one-letter piece italic and a longer one upright. A piece is the letters of a name's base or "
                             "one word after an underscore. Use {upright: s, V} in the text for one calculation line. "
                             "Also `pdfmd-options: {calc: {typeset-upright: [V]}}`, or --setup")
    parser.add_argument("--calc-typeset-italic", metavar="PIECES", default=None,
                        help="pieces of a name a typeset calculation sets italic, comma separated: el for V_el, DNA for k_DNA (a word of "
                             "several letters is one italic word, \\mathit). Use {italic: el, DNA} in the text for one calculation line. "
                             "Also `pdfmd-options: {calc: {typeset-italic: [el]}}`, or --setup")
    parser.add_argument("--calc-noindent", nargs="?", const="all", choices=("lines", "all"), default=None, metavar="lines|all",
                        help="the first-line indent in a `::: calc` div: `lines` (the default) takes it off the paragraphs that hold a "
                             "calculation line and leaves the document's on the prose between them; `--calc-noindent` (all) takes it off "
                             "every paragraph of the div; --no-calc-noindent gives the whole div the document's own. An `indent=` on the "
                             "div wins, and so does a nested `::: indent` / `::: noindent` div. Also "
                             "`pdfmd-options: {calc: {noindent: lines|true|false}}`, or --setup")
    parser.add_argument("--no-calc-noindent", dest="calc_noindent", action="store_const", const="false",
                        help="a `::: calc` div keeps the document's first-line indent, calculation lines included")
    parser.add_argument("--calc-space", metavar="LENGTH", default=None,
                        help="the room above and below a `::: calc` div: a length (0.75em, 6pt, 2mm; pt mm cm in em) or off. "
                             "Default 0.75em. Also `pdfmd-options: {calc: {space: 0.75em}}`, or --setup")
    parser.add_argument("--calc-align", choices=core.CALC_ALIGNS, type=spelling.british, default=None,
                        help="the lines of a `::: calc` div flush left (the default) or centred. Also "
                             "`pdfmd-options: {calc: {align: centre}}`, or --setup")
    parser.add_argument("--calc-constants", metavar="FILE", default=None,
                        help="a CSV file of named values the calculator knows before the document starts (columns "
                             "name,value[,digits[,note]]), looked for beside the document and its metadata files. Also "
                             "`pdfmd-options: {calc: {constants: tables/constants.csv}}`, or --setup")
    parser.add_argument("--calc-export", metavar="FILE", default=None,
                        help="after a build, write the calculator's names to this CSV (name,value,digits; the value of the last "
                             "definition of each name, at full precision), beside the document unless the path is absolute: "
                             "the mirror of --calc-constants, and a file it can read back. Also "
                             "`pdfmd-options: {calc: {export: results.csv}}`, or --setup")
    parser.add_argument(*spelling.flags("colour"), dest="color", choices=("auto", "always", "never"), default=None,
                        help="--to ansi / --view: escape codes always, never, or auto (a file and --view: yes; `-o -` "
                             "into a pipe: no; NO_COLOR turns auto off)")
    parser.add_argument("--width", type=core.ansi_width_argument, default=None, metavar="N",
                        help="--to ansi / --view: draw for N columns (default: the terminal's, else 120)")
    parser.add_argument("--table-numbers", metavar="1,3-4",
                        help="with --extract-tables: select tables by position, from 1, with ranges. "
                             "--table-names names only the selected tables. Applied to each part separately")
    parser.add_argument("--table-names", metavar="A,B,C",
                        help="with --extract-tables: the file names for the tables, in the order they appear")
    parser.add_argument("--tables-dir", default="tables", metavar="DIR",
                        help="with --extract-tables: the folder for the CSV files, beside the document (default tables)")
    parser.add_argument("--tables-inline", action="store_true",
                        help="with --extract-tables: write each table's data inside its `.csv` block, no files")
    parser.add_argument("--dry-run", action="store_true",
                        help="with a named input, say what a build would read and write (--json: the plan). "
                             "With --fix-tables, --extract-tables, --expand-tables, --history-to-file, --history-to-notes or "
                             "--history-restore: show what would change and write nothing")
    parser.add_argument("--line-numbers", nargs="?", const="1", metavar="STEP",
                        help="number the lines of every code block (LaTeX builds); STEP numbers every STEP-th line. "
                             "Per block: {.numberLines startFrom=10 step=5}, {.noNumberLines}. Off unless asked; "
                             "`pdfmd-options: {line-numbers: true}` or --setup make it the default")
    parser.add_argument("--no-code-wrap", action="store_true",
                        help="let long code blocks and inline code run on (LaTeX builds wrap them by default); "
                             "inline breaks avoid overflow without a hyphen; per block: {wrap=false}")
    parser.add_argument("--apply-defaults", action=argparse.BooleanOptionalAction, default=None,
                        help="for a .typ or .html file built directly (which gets none of pdfmd's defaults): give it "
                             "the title, author, date, language, font, font size, paper and margin of its metadata "
                             "files, ahead of its own settings, so those win. `pdfmd-options: {apply-defaults: true}` "
                             "in the config, or --setup, makes it the default; --no-apply-defaults turns it off")
    parser.add_argument("--hybrid", action=argparse.BooleanOptionalAction, default=None,
                        help="make the PDF a LibreOffice 'hybrid PDF': it carries an OpenDocument copy of the document as "
                             "Original.odt (.odp, .ods), and LibreOffice opens the PDF as that editable document. An "
                             "Office file is converted by LibreOffice; anything else is built to .odt by pdfmd. "
                             "`pdfmd-options: {hybrid: true}` or --setup makes it the default")
    parser.add_argument("--shrink", action=argparse.BooleanOptionalAction, default=None,
                        help="the last step on every PDF: rewrite it losslessly, smaller (object streams and Flate streams "
                             "deflated again), through qpdf, pikepdf or mutool, whichever is installed first. On by default; "
                             "--no-shrink leaves the PDF as the engine and pdfmd wrote it. `pdfmd-options: {shrink: true | fast "
                             "| false}` (fast: object streams only), or --setup, sets it for a document or every document. "
                             "shrink-timeout takes finite seconds up to 2147483.647, defaults to 120, and only tightens in project files by default")
    parser.add_argument("--fix", action="store_true",
                        help="with --doctor, run only the listed built-in pdfmd --install commands without prompting. "
                             "Other advice is refused. Review missing in --doctor --json first")
    parser.add_argument("--doctor", action="store_true",
                        help="one report on everything pdfmd uses (Pandoc and engines, fonts, emoji, PDF "
                             "reading, OCR, diagram SVG converters, config, cache) and the command that fixes each missing piece; "
                             "includes the engine and converter lists and announces new cards once; name a document to see its effective "
                             "engine choices, tool paths and discovery findings, including kit resources hidden by report files")
    parser.add_argument("--deep", action="store_true",
                        help="with --doctor: also build a small page with each installed engine (a few seconds "
                             "each), to find one that is installed but cannot make a PDF")
    parser.add_argument("--check-dependencies", action="store_true",
                        help="show Pandoc and supported PDF-engine availability, then exit")
    from pdfmd_engines.tools import TOOL_KEYS
    for key in TOOL_KEYS:
        kind = "folder holding pdftotext, pdftoppm or pdftocairo" if key == "poppler-path" else "program or its folder"
        if key == "typst-path":
            kind = "program (including a renamed executable) or its folder"
        parser.add_argument("--" + key, metavar="PATH",
                            help=f"pin the {key.removesuffix('-path')} {kind} for this run; also pdfmd-options.{key}")
    parser.add_argument("-j", "--jobs", type=int, default=1, help="parallel workers in batch mode")
    parser.add_argument("-V", "--var", action="append", default=[], dest="variable", metavar="KEY=VALUE")
    parser.add_argument("-y", "--metadata-file", nargs="*", default=None, metavar="FILE",
                        help="metadata YAML file(s), 'all', or bare -y to disable discovery")
    parser.add_argument("--check-source", "--sources", dest="check_source", action="store_true",
                        help="say which PDFs carry their source (a PDF or a folder of them, default the working folder; "
                             "--recursive goes below it): reads only the attachment list, builds nothing. Exit 1 when one "
                             "does not. `pdfmd FILE.pdf --restore --list` shows what one carries")
    parser.add_argument("--preset", metavar="NAME", default=None,
                        help="take the global metadata from another file than metadata.yaml: NAME (or NAME.yaml) in the "
                             "presets/ folder beside the config file, or a path; `default` is metadata.yaml, `none` no "
                             "global metadata at all. Also `pdfmd-options: {preset: lab}`. With --setup it is the file the "
                             "'Every document' rows edit (made if it is not there). The presets there are: --presets")
    parser.add_argument("--global-metadata", action=argparse.BooleanOptionalAction, default=None,
                        help="--no-global-metadata: build without the global metadata of pdfmd --setup (and its presets), "
                             "--global-metadata: with it, whatever a document's `pdfmd-options: {global-metadata: false}` "
                             "or the config says. Also `options: {global-metadata: false}` in --setup")
    parser.add_argument("--presets", action="store_true",
                        help="list the presets (global metadata files, see --preset) and the one a build here would use")
    parser.add_argument("--kit", action="append", nargs="?", const="", default=None, metavar="KIT",
                        help="use this kit for the run: nulabreport, nulabreport:qca, nulabreport[qca], or a path; repeat it to stack "
                             "several. It replaces every `kit:` setting (the --kit-stack setting keeps some); `--kit none`, or "
                             "a bare --kit before another option, uses no kit. A kit is a folder with a `.kit` file. --kit builds with a kit; "
                             "--kits NAME describes it (what it sets, its modes, its files)")
    parser.add_argument("--kit-stack", default=None, metavar="LAYERS",
                        help="which kit settings --kit stacks on instead of replacing: all, or a list of global, preset, folder, "
                             "document (e.g. folder,document); off (default) replaces them all. Also `pdfmd-options: {kit-stack: ...}`")
    parser.add_argument("--kits", nargs="*", default=None, metavar="NAME",
                        help="list template kits and engine cards, or show the named ones (a name or a path) in full and "
                             "check them (reads .kit formats 1 and 2, including template resource folders, TeX dependencies "
                             "and pins); where kits are "
                             "looked for: a kits/ folder above the document, `kits:` in the config, the TeX tree")
    parser.add_argument("--metadata-precedence", choices=core.METADATA_PRECEDENCES, default=None,
                        help="which of two metadata files wins a key both set, pdfmd-options too: later (default, as "
                             "Pandoc takes them) or first. The document's own front matter beats both, the global "
                             "metadata.yaml (pdfmd --setup) is below both. Also `options: {metadata-precedence: first}` "
                             "in the config (pdfmd --setup). Explicit -y files use their selected order for duplicate citation keys.")
    parser.add_argument("-i", "--ignore", "--exclude", action="append", default=[], metavar="FILE",
                        help="exclude a file from report/book or batch input (the extension of a Markdown file is optional)")
    parser.add_argument("--exclude-unnumbered", action="store_true",
                        help="exclude Markdown files without a chapter field in report/book mode")
    parser.add_argument("--section", "--only", action="append", default=[], metavar="NAME",
                        dest="section",
                        help="build just these sections: in a parts-mode document (pdfmd-options: "
                             "{parts: auto}) parts named by file, by file without its numeric prefix, by "
                             "folder, or by number; in any Markdown document headings, named by their text "
                             "(case, spaces and spelling are forgiving) or {#id}: `name`, `##name` for a "
                             "level-2 heading, `parent/name`; repeat the flag or join with + or , (a+b). "
                             "`pdfmd report#intro` is shorthand for `pdfmd report --section intro`, and "
                             "so is naming a part's own path. (No short flag: -s is Pandoc's --standalone.)")
    parser.add_argument("--whole", action="store_true",
                        help="with the path of a part, build the whole document it belongs to instead of the part alone: "
                             "`pdfmd --whole parts/20-methods.md` is `pdfmd report`, whichever document of the folder the part "
                             "is of. Any other file builds as it would without it. For an editor that has a part open; not "
                             "with --section, -b or -r")
    parser.add_argument("--cache", dest="cache", action="store_true", default=None,
                        help="keep LaTeX's .aux files between builds in pdfmd's cache folder, so an "
                             "unchanged document settles in one engine pass and a part of a split "
                             "document built alone can reference the last full build's numbers "
                             "(pdfmd-options: {cache: {aux: true}} does this by default)")
    parser.add_argument("--cache-location", metavar="WHERE", choices=core.CACHE_LOCATIONS,
                        type=core.deferred("pdfmd_cache", "location_word"),
                        help="where the cache lives: global (~/.cache/pdfmd; default; a moved document still "
                             "finds its folder by what it recorded) or document (a .cache/pdfmd folder beside "
                             "the document, so it travels with it). Also `pdfmd-options: {cache: {location: "
                             "document}}` or the config file. Aliases: root/user/home/central = global; "
                             "local/folder/here/doc/self-contained = document (case and surrounding spaces ignored). "
                             "The agent profile needs this flag for saved build records and reusable LaTeX export assets")
    parser.add_argument("--cache-plots", action="store_true",
                        help="also cache the pictures of a package that takes part in the picture cache (nulabreport >= 1.26.0 does; LuaLaTeX): each "
                             "plot is stored as a PDF after the build that first typesets it and reused by "
                             "the next, until the package, the preamble, the engine or the plot's data "
                             "file changes (pdfmd-options: {cache: {plots: true}} does this by default)")
    parser.add_argument("--seed-labels", metavar="MODE", choices=pdfmd_labels_modes(),
                        help="where a part (or a section) built alone takes the labels of the rest of the document "
                             "from, so a reference to them prints its number instead of ??: auto (default: the last "
                             "full build's .aux when the cache has one, then a scan of the whole document's LaTeX), "
                             "aux, scan, draft (a LaTeX pass over the whole document without output) or off. "
                             "Also `pdfmd-options: {seed-labels: scan}`")
    parser.add_argument("--seed-calc", metavar="MODE", choices=core.SEED_CALC_MODES,
                        help="where a part (or a section) built alone takes the calculator's names from: the whole "
                             "document is evaluated with the calculator only, not typeset, so a name has the value the "
                             "full build gives it at that place, defined above or below (auto, the default, or scan), "
                             "or off (a `name`{=} defined in a part left out is then undefined). "
                             "Also `pdfmd-options: {seed-calc: off}`")
    parser.add_argument("--clear-cache", nargs="?", const=True, default=False, metavar="WHAT",
                        help="delete pdfmd's cache folder for the given document (or all of it, with no "
                             "document), then exit; always safe. WHAT clears one part of the whole cache: builds "
                             "(the build records), documents (every document's own cache), stale (the document "
                             "caches and build records whose document is gone) or all; each with its size")
    parser.add_argument("--cache-info", action="store_true",
                        help="show pdfmd's cache folder and the size of each part (the documents' caches, the build "
                             "records, the shared folders), and how much of it is stale, then exit")
    parser.add_argument("--no-cache", dest="cache", action="store_false",
                        help="turn the cache off for this build, whatever pdfmd-options says")
    parser.add_argument("--split", type=Path, metavar="DIR",
                        help="cut a single-file document at its level-1 headings ('# ' or a line underlined with ===) into a scaffold plus "
                             "parts/ in a new folder DIR (the source is untouched; other files it "
                             "uses are symlinked in), and check that the parts read back as the "
                             "identical document. Split progress follows the document’s chatter. See 'A long document in parts' in the docs")
    parser.add_argument("--split-depth", type=int, default=1, metavar="N",
                        help="with --split: also cut at level-2 (N=2; '## ' or a line underlined with ---), level-3 (N=3) headings, each "
                             "cut section becoming a folder of parts, so that a subsection can be "
                             "built alone. Default 1: top-level sections only")
    parser.add_argument("--list-parts", action="store_true",
                        help="print what `--section`/`name#section` can name and exit: a parts-mode "
                             "document's parts in build order, or any other Markdown document's "
                             "headings and {#ids} with their lines")
    parser.add_argument("--no-auto", nargs="*", default=None, metavar="KIND",
                        help="disable pdfmd's own automatic per-document behavior. Bare --no-auto "
                             "disables all of it; or name one or more of: reader (the gfm switch "
                             "for front-matter-less documents), title (bare '# Title' promotion), "
                             "margin (geometry:margin=1in for LaTeX documents, with Beamer using its own margins), "
                             "mainfont (the STIX Two Text/DejaVu Serif "
                             "fallback, Libertinus Serif when Typst cannot find STIX), monofont (Monaspace Neon for code), font (mainfont and "
                             "monofont together), tablewidth (proportional pipe-table column widths), "
                             "standalone (the --to latex/beamer/context --standalone default), "
                             "bib (local bibliography discovery for missing citation keys), "
                             "template (Pandoc template discovery for the output writer, overridden by --template "
                             "or pdfmd-options.template), csl (local citation style discovery), css (style sheet discovery), "
                             "metadata/yaml (auto-discovered --metadata-file), preamble/tex "
                             "(auto-included LaTeX preambles), lua (auto-included Lua filters), "
                             "unicode (fonts for text in other scripts, and the main font chosen for the "
                             "document's own script), "
                             "priority (choosing one of several Markdown files for a bare `pdfmd` by priority, name and age; off, "
                             "it stops with the list), "
                             "files (metadata+preamble+lua together), lookup (finding a document by "
                             "its title, alias, the start of its name or a looser spelling), texdirect (the direct-.tex-"
                             "compile path -- see 'Input formats' in --doc reference; disabling "
                             "it routes .tex input back through Pandoc the pre-v3.1.0 way), "
                             "officedirect (the direct office-document-to-PDF path, same section -- "
                             "PDF output from office files always uses LibreOffice directly; for "
                             "non-PDF targets from .docx/.docm/.doc/.odt/.ott/.rtf, use --to or -o), typstdirect / htmldirect (a .typ / .html file is built by Typst / WeasyPrint "
                             "or a browser directly; off, it goes through Pandoc), pdfimages (PDF images in HTML builds), diagrams (```mermaid / ```d2 / ```dot blocks drawn by their tool), smiles (```smiles / ::: smiles blocks drawn as chemical structures), mathjax (MathJax typesets the math of WeasyPrint PDFs; off, KaTeX or text does), texpackages (mhchem or siunitx loaded for a document that uses \\ce or \\SI and does not load them), draftpictures (the draft pass of seed-labels: draft does not draw TikZ, chemfig or images), remotecsl (a csl: style named by URL fetched once and kept, with Pandoc's own csl/ folder and its default style as fallbacks), svg / remoteimages (SVG "
                             "converted, and remote images fetched, for LaTeX builds), crossref (the auto-detected --filter pandoc-crossref "
                             "for @fig:/@eq:/@tbl:/@sec:/@lst: syntax), excerpts (local excerpt citations), citationengine (a document's own "
                             "pdfmd-options.citation-engine setting -- see 'Output formats' in --doc reference; disabling this KIND always means plain --citeproc), csvtable "
                             "(the .csv-div table inclusion -- see 'CSV/TSV table inclusion' in --doc reference), papersize (a document's own pagesize: front-matter key, "
                             "auto-translated to Pandoc's real papersize: variable since pagesize: alone "
                             "silently does nothing -- disabling this KIND leaves that typo uncorrected, "
                             "same as before this existed), kit / kpsewhich (a package's "
                             "<package>-pdfmd.yaml is read from the next place that has it when none sits beside "
                             "the .sty the document uses: a selected kit that ships the package, then the "
                             "installed copy; each takes one place off). An "
                             "explicit -y/-H/-f/-V/--from always wins over --no-auto metadata/preamble "
                             "regardless of this flag -- --no-auto only stops pdfmd from filling in or "
                             "discovering what's otherwise unset. Same KIND names work in a document's "
                             "own pdfmd-options.no-auto front matter (see --doc reference)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="show each decision pdfmd made, with its reason, as it happens (AUTO YAML, AUTO TEX, "
                             "AUTO MARGIN ...). Default is three short lines: FOUND (the metadata, preamble, "
                             "filter and parts it picked up), DEFAULTS (what it applied because nothing said "
                             "otherwise: the global metadata of --setup, margin, fonts, packages), and "
                             "'AUTO: KIND KIND' for the rest, each cut at the screen's width. AUTO ENGINE and "
                             "AUTO MD always print in full")
    parser.add_argument("--which", nargs="*", default=None, metavar="NAME",
                        help="say what a bare `pdfmd` would build and why (every Markdown file of the folder, its priority and "
                             "name, what happened to it, and the rules in force with the files they came from), or which file "
                             "each NAME finds, and build nothing. With --newest, --all or --no-auto priority: as they would act")
    parser.add_argument("--newest", action="store_true",
                        help="bare `pdfmd` in a folder with several Markdown files builds the most recently changed one, "
                             "whatever their priorities and names say (documents marked `priority: never` stay out; "
                             "see --all). The setting `ranking: {by: [priority, newest]}` (the default) uses the time "
                             "only for documents of equal priority")
    parser.add_argument("--all", "--include-never", dest="include_never", action="store_true",
                        help="count the documents marked `priority: never` too: -b, -r, --merge and the viewer include them, and a "
                             "bare `pdfmd` ranks them as if they had no priority")
    parser.add_argument("--no-citeproc", action="store_true",
                        help="don't add --citeproc automatically when the document uses @citation "
                             "syntax (by default pdfmd adds it, so citations and the bibliography "
                             "render without any flag); native Typst omits an uncited bibliography unless "
                             "nocite or full-bibliography requests uncited entries")
    parser.add_argument("--full-paths", action="store_true",
                        help="print full/absolute paths in AUTO YAML/TEX/MD lines and (with -v) the "
                             "CMD line, instead of the default -- relative to the current directory, "
                             "falling back to absolute only for a path that isn't under it (a system "
                             "temp file, e.g.). The default reads fine from a shallow directory but "
                             "gets hard to read fast from a deep one; --full-paths is the escape hatch "
                             "for a copy-pasteable absolute path, or when cwd itself is ambiguous in a "
                             "script's own log. -v/--verbose (or --debug) already implies this -- more "
                             "detail is the point of asking for it -- so --full-paths on its own is "
                             "only needed to get full paths WITHOUT the rest of --verbose's output")
    parser.add_argument("--path-style", choices=core.PATH_STYLES, default=None,
                        help="how a path is written in a message: auto (default: relative to the current folder, up to 2 "
                             "`..` steps above it, else ~/... under your home folder, else absolute), relative (the same "
                             "without ~), home (~/... under your home folder), full (absolute, as --full-paths). Also "
                             "`options: {path-style: home, path-up: 2}` in the config and in a folder's settings (pdfmd --setup). "
                             "-v/--verbose gives full unless this is given")
    parser.add_argument("--path-up", type=int, default=None, metavar="N",
                        help="how many `..` steps above the current folder a path may still be written relative (default 2); "
                             "a folder further up is written ~/... or in full. Also `options: {path-up: N}` (pdfmd --setup)")
    parser.add_argument("--debug", action="store_true",
                        help="on ANY PDF-engine failure -- even one a later engine in the fallback "
                             "chain recovers from -- print the engine's full captured stderr inline, "
                             "not just the one-line reason every failure now shows by default (see "
                             "'WARN ... failed (...)' -- that short reason needs no flag at all). "
                             "Implies --verbose. Use this instead of guessing which engine to force "
                             "with --engine when a document's rendered output doesn't match what the "
                             "Markdown predicts and the short reason alone isn't enough to tell why")
    parser.add_argument("--bopen", nargs="?", const="all", default=None, metavar="SPEC",
                        help="in a batch (-b), open the finished files when it is done, which of them SPEC says: "
                             + core.BOPEN_HELP + " (fl15 = 8 first and 7 last; no SPEC = all). In a single-file build it is --open")
    parser.add_argument("--open", action="store_true",
                        help="open the finished file (via macOS 'open', Linux 'xdg-open' or Windows' default app) once "
                             "conversion succeeds. Applies to single-file and report/book mode, "
                             "each of which produce exactly one output; ignored in batch mode "
                             "(-b), which would otherwise pop open every file in the directory")
    parser.add_argument("--keep-aux", action="store_true",
                        help="for a direct .tex compile (see 'Input formats' in --doc reference), keep .aux/.log/.out/etc. beside the source instead of "
                             "the v3.1.0-default scratch-directory cleanup that leaves only the "
                             "PDF -- use this to inspect a failing or suspicious compile's own "
                             ".log by hand. No effect on a Markdown (Pandoc-mediated) input")
    parser.add_argument("-w", "--watch", action="store_true",
                        help="recompile automatically whenever the source file, or anything in its "
                             "own directory/metadata subfolder, changes on disk -- polling, not a "
                             "filesystem-events library, so it can miss a change made and reverted "
                             "within one poll interval (WATCH_INTERVAL, 1 second). Single-file mode "
                             "only, not -b/--batch or -r/--report. Compiles once immediately, then "
                             "again on each detected change, until Ctrl+C")
    stamp_enable = parser.add_mutually_exclusive_group()
    stamp_enable.add_argument("--stamp", action="store_true", default=None,
                              help="on a successful compile, append/update a 'BUILD NOTES' HTML "
                                   "comment near the end of the .md source recording what compiled "
                                   "it and when -- invisible in the rendered output, visible in the "
                                   "source. Off by default; also settable (and this is where a "
                                   "shared default belongs) via pdfmd-options.stamp in a document's "
                                   "own front matter or a --metadata-file, which this always "
                                   "overrides when given. See --stamp-mode/--stamp-packages/"
                                   "--stamp-scope/--stamp-output for the rest of its settings")
    stamp_enable.add_argument("--no-stamp", action="store_true", default=None,
                              help="force stamping off for this run, overriding pdfmd-options.stamp "
                                   "even if a document or metadata file turns it on")
    parser.add_argument("--stamp-mode", choices=sorted(core.STAMP_MODES), default=None,
                        help="'replace' (default): overwrite the current stamp line in place. "
                             "'history': keep one live stamp line at the top (right under BUILD "
                             "NOTES) and demote the previous one into a 'Compile History:' list at "
                             "the end of the comment, newest-demoted-first -- both leave any other "
                             "hand-written notes in the block untouched. Switching back to 'replace' "
                             "later freezes rather than deletes an existing history list (warns)")
    parser.add_argument("--stamp-store", choices=sorted(core.STAMP_STORES), default=None,
                        help="where --stamp writes a compile: 'notes' (default) the document's BUILD NOTES block, 'file' "
                             "a NAME.hst history file beside the backups (the document is left alone), or 'both'")
    parser.add_argument("--history-to-file", action="store_true",
                        help="move pdfmd's own lines out of FILE's BUILD NOTES block(s) into NAME.hst (merged with what is "
                             "there); what anybody else wrote in the block stays. Backed up first; --dry-run only shows")
    parser.add_argument("--history-to-notes", action="store_true",
                        help="the reverse: the compiles in NAME.hst go into FILE's BUILD NOTES (newest on top, the rest as "
                             "the history list) and leave the file")
    parser.add_argument("--history", action="store_true",
                        help="list FILE's versions, newest first: its backups (in every folder and naming form pdfmd "
                             "knows), its git commits, and compiles recorded in its history; in a terminal the list "
                             "is navigable (a number: what differs, d N: diff, r N: restore). Shows the newest 15")
    parser.add_argument("--history-all", action="store_true", help="with --history: list every version")
    parser.add_argument("--history-diff", metavar="REF",
                        help="show what differs between FILE and one of its versions: a number from --history, a "
                             "backup's timestamp (any prefix), its file name, a commit hash, `latest` or `previous`")
    parser.add_argument("--history-restore", metavar="REF",
                        help="put a version back as FILE (REF as for --history-diff). The file as it is now is backed up "
                             "first, its BUILD NOTES and history stay those of the newest file, and a 'Restored' entry "
                             "is added to the history; --dry-run shows the difference without writing")
    parser.add_argument("--no-restored-note", action="store_true",
                        help="with --history-restore: leave no 'Restored ...' entry (also `stamp: {restored-note: false}`)")
    parser.add_argument("--init-backups", action="store_true",
                        help="switch on backups and a history file for FILE: `backup` and `stamp: {store: file}` go into its "
                             "front matter (or its metadata.yaml) with an AUTO GENERATED note, the folder is made "
                             "(.backups, or --backup-folder), and the file is backed up once. --global sets them in "
                             "the config for every document instead")
    parser.add_argument("--backup-folder", metavar="FOLDER", default=None,
                        help="with --init-backups: where the copies go (beside the document, or an absolute path); "
                             "default .backups")
    parser.add_argument("--global", dest="global_", action="store_true", help="with --init-backups: for every document")
    parser.add_argument("--merge-history", nargs="+", metavar="HST",
                        help="join NAME.hst files: every entry once, newest first (to -o FILE, else printed)")
    parser.add_argument("--stamp-packages", nargs="+", default=None, metavar="PKG",
                        help="LaTeX package name(s) (e.g. nulabreport) whose version to include in "
                             "the stamp line, found via 'kpsewhich PKG.sty' and that file's own "
                             "\\ProvidesPackage line. A named package is silently left out of the "
                             "line if it isn't actually \\usepackage'd by this document's preambles/ "
                             "header-includes, or if its version can't be determined this way. "
                             "Default: none -- the stamp line then names only pdfmd's own version")
    parser.add_argument("--stamp-scope", choices=sorted(core.STAMP_SCOPES), default=None,
                        help="when stamping actually happens: 'always' (default) -- every successful "
                             "compile, standalone/batch or as part of a report/book; 'report' -- only "
                             "when this document is compiled as one chapter of a -r/--report build, "
                             "not on its own; 'standalone' -- the opposite, only outside -r/--report")
    stamp_output = parser.add_mutually_exclusive_group()
    stamp_output.add_argument("--stamp-output", action="store_true", default=None,
                              help="name the rendered output file in a standalone/batch stamp line "
                                   "('Compiled to `report.pdf` with ...') -- a report/book chapter's "
                                   "stamp always names the shared output ('...as part of `book.pdf`') "
                                   "regardless of this flag")
    stamp_output.add_argument("--no-stamp-output", action="store_true", default=None,
                              help="never name the output file in a standalone/batch stamp line, "
                                   "even if pdfmd-options.stamp.include_output turned it on")
    stamp_pdf = parser.add_mutually_exclusive_group()
    stamp_pdf.add_argument("--stamp-pdf-metadata", action="store_true", default=None,
                           help="force PDF-metadata embedding on (it's already on by default -- see "
                                "--no-stamp-pdf-metadata); only useful to override a document/"
                                "metadata file that set pdf_metadata: false")
    stamp_pdf.add_argument("--no-stamp-pdf-metadata", action="store_true", default=None,
                           help="on by default, independently of --stamp/pdfmd-options.stamp.enabled "
                                "(which only gates the .md BUILD NOTES comment): embeds the same "
                                "package/pdfmd version info as two custom PDF Info-dictionary keys "
                                "(PdfmdVersions, PdfmdBuildDate) on every LaTeX-engine compile -- "
                                "inspectable with exiftool/pdfinfo, invisible on the rendered page "
                                "and in a normal 'Document Properties' panel, and additive (never "
                                "overwrites pdftitle/pdfauthor/etc., a document's own or Pandoc's). "
                                "This flag turns it off; --stamp-pdf-metadata forces it back on over "
                                "a document/metadata file that disabled it. No effect on a non-LaTeX "
                                "PDF engine (weasyprint, typst, ...), which has no equivalent "
                                "mechanism this reaches")
    stamp_partial = parser.add_mutually_exclusive_group()
    stamp_partial.add_argument("--stamp-partial", action="store_true", default=None,
                               help="a build of some parts or sections (`pdfmd @60`) leaves a 'partial' entry in the "
                                    "NAME.hst history (needs --stamp-store file or both): which parts it built and which of "
                                    "them changed since the last entry that saw them. Off by default (also "
                                    "`stamp: {partial: true}`)")
    stamp_partial.add_argument("--no-stamp-partial", action="store_true", default=None,
                               help="a partial build leaves nothing in the history (the default); overrides a document or "
                                    "metadata file that set `stamp: {partial: true}`")
    backup_enable = parser.add_mutually_exclusive_group()
    backup_enable.add_argument("--backup", action="store_true", default=None,
                               help="after a successful compile, copy the source to "
                                    ".backups/<name>.YYYYMMDD-HHMMSS.<ext>.bak beside it (skipped when the "
                                    "newest backup is already identical). Off by default; also "
                                    "settable via pdfmd-options.backup in a document's own front "
                                    "matter or a --metadata-file (with dir:/keep: there), which this "
                                    "overrides when given. backup-retention-pruned identifies a smaller "
                                    "global count that caused extra pruning")
    backup_enable.add_argument("--no-backup", action="store_false", dest="backup", default=None,
                               help="force backups off for this run, overriding pdfmd-options.backup")
    parser.add_argument("--backup-format", default=None, metavar="FORMAT",
                        help="snapshot name for this run: a preset (typed: report.20260924-091500.md.bak "
                             "[default], compact: report.md.bak.20260924091500, dashed: report.md.bak.20260924-091500, stem: "
                             "report_20260924-091500.md, suffix: report.md.20260924-091500.bak, short: "
                             "report.md.09-24_09-15-00.bak) or a template using {name}/{stem}/{ext} "
                             "plus strftime codes. Overrides pdfmd-options.backup.format")
    add_persona_aliases(parser)
    return parser


def normalise_metadata_options(arguments: list[str]) -> list[str]:
    """Preserve Pandoc's --metadata spelling despite pdfmd's similarly named options."""
    from .metadata import command_aliases

    if "--excerpts" in arguments:
        index = arguments.index("--excerpts")
        return normalise_metadata_options(arguments[:index]) + arguments[index:]
    arguments = command_aliases(arguments)
    before, separator, after = arguments, [], []
    if "--" in arguments:
        index = arguments.index("--")
        before, separator, after = arguments[:index], ["--"], arguments[index + 1:]
    named = []
    for token in before:
        if token == "--metadata=":
            named += ["-M", ""]                     # `-M` alone would take the next word
        else:
            named.append("-M" if token == "--metadata" else "-M" + token[len("--metadata="):]
                         if token.startswith("--metadata=") else token)
    return named + separator + after


def normalise_style_options(arguments: list[str]) -> list[str]:
    """Keep an explicit style path with its option when finding positional inputs."""
    options = {"--template", "--csl", "--css", "--defaults"}
    normalised = []
    words = iter(enumerate(arguments))
    for index, word in words:
        if word == "--":
            normalised.extend(arguments[index:])
            break
        if word in options and index + 1 < len(arguments) and not arguments[index + 1].startswith("-"):
            _, value = next(words)
            word = f"{word}={value}"
        normalised.append(word)
    return normalised


def metadata_command_layers(arguments: list[str]) -> list[tuple[dict, bool]]:
    """Command-line metadata as one layer, retaining repeated values as Pandoc does."""
    import re

    values = {}
    tokens = iter(arguments)
    for token in tokens:
        if token in ("-M", "--metadata"):
            value = next(tokens, "")
        elif token.startswith("--metadata="):
            value = token[len("--metadata="):]
        elif token.startswith("-M"):
            value = token[2:]
        else:
            continue
        match = re.match(r"^([^:=]+)(?:[:=](.*))?$", value, re.DOTALL)
        if match:
            values.setdefault(match.group(1), []).append(match.group(2) if match.group(2) is not None else True)
    return [({key: items[0] if len(items) == 1 else items for key, items in values.items()}, False)]


def merged_cli_metadata(core, layers, append, where, arguments):
    from .metadata import merged_alias_metadata

    return merged_alias_metadata(layers, append, where, arguments)


def metadata_keys(arguments: list[str]) -> set[str]:
    """Keys explicitly set by Pandoc's command-line metadata options."""
    keys = set()
    tokens = iter(arguments)
    for token in tokens:
        if token in ("-M", "--metadata"):
            value = next(tokens, "")
        elif token.startswith("--metadata="):
            value = token[len("--metadata="):]
        elif token.startswith("-M"):
            value = token[2:]
        else:
            continue
        keys.add(value.split(":", 1)[0].split("=", 1)[0])
    return keys
