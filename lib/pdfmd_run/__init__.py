"""Moved out of pdfmd.py in phase 2 of the split. pdfmd's own helpers, settings and
state are read as `core.X` when the code runs (`core` is pdfmd: lib/pdfmd_base), never imported.

The command line, from its options to the builds: `run_main` (moved whole, plan decision D1), which `main()` in pdfmd.py
calls through a stand-in, and what only it uses: the parser of the run with the options of switched-off features hidden
(`command_line_parser`, `disabled_topics`, `DISABLED_OK_ENV`; lib/pdfmd_doctor reads the parser too), the refusal of such an
option without `--disabled` (`refuse_disabled`) and the PDF info keys of `--pdf-title` and the like (`POLISH_INFO_KEYS`).
What the command line sets (the `*_CLI` names, `SHOW_FULL_PATHS`, `PATH_STYLE`, `VERBOSE_OUTPUT` ...) stays pdfmd's state,
written as `core.X = ...`: the rest of pdfmd reads it as before, and `-j` workers get it with pdfmd's `worker_state()`.
`-b` and `-r` hand `core` to lib/pdfmd_batch and lib/pdfmd_report, where pdfmd.py handed them itself."""

from __future__ import annotations

import argparse
import os
from contextlib import ExitStack
import pdfmd_routing
import re
import shlex
import sys
from pathlib import Path

from pdfmd_base import core
from pdfmd_base import UsageError, result_event
from pdfmd_log import (CHATTER, MUTED, chatter_scope, document_chatter, emit, emit_outcome, parse_mutes,
                       select_chatter, summary, transcript, visible, verbose_output)


POLISH_INFO_KEYS = {"title": "/Title", "subject": "/Subject", "author": "/Author", "keywords": "/Keywords"}


def disabled_topics() -> list[str]:
    value = core.load_config().get("disabled")
    names = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    names = [str(name).strip().casefold() for name in names]
    try:
        from pdfmd_help import CORE, DISABLEABLE
    except ImportError:
        return []
    wrong = [name for name in names if name not in DISABLEABLE]
    if wrong and not core.DISABLED_WARNED:
        core.DISABLED_WARNED = True
        emit("warning", "disabled-invalid", f"WARN  config {core.config_path()}: disabled: {', '.join(wrong)} "
              f"{'is not a feature that can be switched off' if len(wrong) == 1 else 'are not features that can be switched off'}"
              f" (can: {', '.join(DISABLEABLE)}; {', '.join(CORE)} stay on)", file=sys.stderr)
    return [name for name in names if name in DISABLEABLE]


DISABLED_OK_ENV = "PDFMD_ALLOW_DISABLED"     # set by a run that passed the check, for pdfmd's own child processes


def command_line_parser(argv: list[str] | None = None) -> tuple[argparse.ArgumentParser, list[argparse.Action]]:
    """The parser for this run, with the options of switched-off features hidden unless --disabled is on it (or this
    is pdfmd's own child process: the Word route, --doctor --deep, --watch ... pass --no-stamp and the like)."""
    parser = core.build_parser()
    argv = sys.argv[1:] if argv is None else argv
    if "--disabled" in argv or os.environ.get(DISABLED_OK_ENV):
        return parser, []
    try:
        from pdfmd_help import hide
    except ImportError:
        return parser, []
    return parser, hide(parser, disabled_topics())


def refuse_disabled(args: argparse.Namespace, hidden: list[argparse.Action],
                    parser: argparse.ArgumentParser | None = None) -> None:
    """Stop when the command line used an option of a switched-off feature without --disabled. "Used" is a value that
    differs from what the parser gives with no options at all (two flags sharing a dest, --strip-comments and
    --keep-comments, have different defaults of their own); a dest a visible option shares is never refused."""
    if not hidden:
        return
    from_help = __import__("pdfmd_help")
    baseline = vars((parser or core.build_parser()).parse_known_args([])[0])
    visible = {action.dest for action in (parser or core.build_parser())._actions if action not in hidden}
    for action in hidden:
        if action.dest not in visible and getattr(args, action.dest, None) != baseline.get(action.dest):
            name = next((item for item in action.option_strings if item.startswith("--")), action.option_strings[0])
            topics = " and ".join(sorted(from_help.topics_of(action)))
            raise UsageError(f"{name}: the {topics} features are switched off (`pdfmd --setup`, d). Run it once with "
                             f"`pdfmd --disabled {name} ...`, or switch them back on.")


class ArchiveMeant(Exception):
    """A bare build has nothing to build but this `.mdz`: the run starts again with it named."""

    def __init__(self, path: Path):
        super().__init__(str(path))
        self.path = path


def run_main() -> None:
    argv, excerpts = sys.argv[1:], None
    want_json = False
    for index, word in enumerate(argv):
        if word == "--":
            break
        # --exce is the shortest unambiguous prefix (--exc also matches --exclude).
        # Split the excerpts command before argparse can interpret any of its options.
        if word.startswith("--exce") and "--excerpts".startswith(word):
            argv, excerpts = [*argv[:index], "--excerpts"], argv[index + 1:]
            break
        if word.partition("=")[0] in ("--json", "--jso"):
            want_json = True
    if want_json:
        result = core.load_package("pdfmd_result")
        return result.run(lambda: _run_command(argv, excerpts), argv)
    _run_command(argv, excerpts)


@chatter_scope(muted=frozenset())
@transcript.scope(pending=True)
@summary.scope(display=True)
def _run_command(argv, excerpts) -> None:
    try:
        _run_once(argv, excerpts)
    except ArchiveMeant as meant:                                    # a bare `pdfmd` in a folder that holds an .mdz and no Markdown
        _run_once([str(meant.path), *argv], excerpts)


def _run_once(argv, excerpts) -> None:
    from pdfmd_output import stale

    with stale.track(), ExitStack() as tools, ExitStack() as document_tools:
        try:
            _run_main(tools, document_tools, argv, excerpts)
        except (UnicodeDecodeError, UsageError) as error:
            from .undecodable import cause_message

            text = cause_message(error)
            if text is None:
                raise
            emit("error", "input-not-text", text, file=sys.stderr)
            raise SystemExit(1) from None                                  # a failed run, not a refused command line (2 with --json)


def export_command_line(tools, argv) -> None:
    """Tell child pdfmd processes and the permission hints which command the user typed.

    A parent's value wins (a batch worker keeps the command of the run that started it). A value set here is
    removed when the command ends, so a second run in the same process (the Python API, a test run) does not
    inherit the first one's command line.
    """
    if "PDFMD_COMMAND_LINE" not in os.environ:
        os.environ["PDFMD_COMMAND_LINE"] = shlex.join(argv)
        tools.callback(os.environ.pop, "PDFMD_COMMAND_LINE", None)


def restore_environment(previous: dict[str, str]) -> None:
    """Undo the command's environment changes, including those made by its helpers."""
    for key in os.environ.keys() - previous.keys():
        del os.environ[key]
    for key, value in previous.items():
        if os.environ.get(key) != value:
            os.environ[key] = value


def _run_main(tools, document_tools, argv, excerpts) -> None:
    # Register first so the tool and document scopes close before restoring the caller's values.
    tools.callback(restore_environment, dict(os.environ))
    parser, hidden = command_line_parser()
    from pdfmd_args import normalise_metadata_options, normalise_style_options

    args, pandoc_options = parser.parse_known_args(normalise_metadata_options(normalise_style_options(argv)))
    from pdfmd_config.limits import scope

    tools.enter_context(scope())
    config = core.load_package("pdfmd_config")
    profiles = core.load_package("pdfmd_profile")
    user_profile = next((data.get("profile") for layer, _, data in config.global_config_layers()
                         if layer == "user"), None)
    try:
        profile, profile_origin = profiles.select(args.profile, user_profile)
    except ValueError as error:
        parser.error(str(error))
    agent = profile == "agent"
    if agent and args.setup is None:
        tools.callback(config.ISOLATED.reset, config.ISOLATED.set(True))
        if args.agent_defaults_max_kib is not None and args.agent_defaults_max_kib < 1:
            profiles.reject("--agent-defaults-max-kib needs a positive integer.")
        defaults = core.load_package("pdfmd_config.pandoc_defaults")
        tools.enter_context(defaults.bounded(Path.cwd(), args.agent_defaults_max_kib))
    else:
        refuse_disabled(args, hidden, parser)
    if agent and (args.watch or args.batch or args.report):
        profiles.reject("build one Markdown file per invocation. Use --profile off for batch, report or watch.")
    if args.bopen is not None and not (args.upgrade or args.excerpts is not None):
        try:
            core.parse_bopen(args.bopen)
        except UsageError:
            try:
                is_path = bool(args.bopen) and Path(args.bopen).exists()
            except OSError:
                is_path = False
            if not is_path:
                raise
            args.path = [Path(args.bopen), *(args.path or [])]       # `--bopen notes`: the folder, not a spec
            args.bopen = "all"
        if not args.batch:
            args.open = True
    if args.json:
        result_event("arguments", args, parser)
    if args.fix:
        if not args.doctor:
            parser.error("--fix requires --doctor")
        allowed = {"doctor", "fix", "json", "deep", "path", "engine", "engine_occurrences", "profile",
                   "metadata_file", "no_auto", "presentation", "disabled"}
        from pdfmd_config.destinations import SETTINGS
        allowed.update(key.replace("-", "_") for key in SETTINGS)
        baseline = vars(parser.parse_known_args([])[0])
        if pandoc_options or any(key not in allowed and value != baseline.get(key)
                                 for key, value in vars(args).items()):
            parser.error("--doctor --fix cannot be combined with other commands or build options")
    if args.dry_run:
        dry_run = core.load_package("pdfmd_result.dry_run")
        if dry_run.wanted(args, parser):
            return dry_run.run(argv, _run_command)
    if args.explain is not None:
        from pdfmd_result.explain import explain

        if args.path or args.doctor or args.show_config or args.dry_run or pandoc_options:
            parser.error("--explain takes one diagnostic code and an optional --json")
        raise SystemExit(explain(args.explain, args.json))
    preview = args.json and args.dry_run
    if preview:
        from pdfmd_base import PLANNED_METADATA

        tools.callback(PLANNED_METADATA.reset, PLANNED_METADATA.set({}))
        for path in args.path:
            if str(path) == "-" or path.suffix.casefold() in {".pdf", *pdfmd_routing.EBOOK_INPUT_EXTENSIONS}:
                raise UsageError("--dry-run needs a source document, without an input conversion")
    if args.upgrade:
        from pdfmd_install.provenance import upgrade_command

        upgrade_command()
        raise SystemExit(0)
    if args.excerpts is not None:
        raise SystemExit(core.load_package("pdfmd_excerpts.cli").command(list(args.excerpts if excerpts is None else excerpts)))
    if hidden or args.disabled:
        os.environ[DISABLED_OK_ENV] = "1"          # pdfmd's own child processes are not refused again
    if args.ascii_stdio:       # pdfmd_lua/ascii.lua's helper: text in, ASCII text out (see pdfmd_flat/asciify.py)
        from pdfmd_flat import asciify
        raise SystemExit(asciify.serve(*args.ascii_stdio))
    if args.trust is not None or args.untrust is not None:
        from pdfmd_config.trust import folder_command

        remove = args.untrust is not None
        raise SystemExit(folder_command(parser, args.untrust if remove else args.trust, remove=remove))
    if args.trust_file:
        from pdfmd_config.linked import file_command

        raise SystemExit(file_command(parser, *args.trust_file, whole=core.load_package("pdfmd_serve.commands").serve_document_of))
    if args.trust_lua:
        raise SystemExit(0 if core.trust_lua(args.trust_lua) else 1)
    if args.path and all(path.suffix.lower() == ".pdf" for path in args.path):
        # Reading a PDF: the unknown flags are batchocr's, and an abbreviation must not
        # swallow one (`-c` is batchocr's --concat and an abbreviation of pdfmd's -cwd).
        reader_parser = core.build_parser()
        reader_parser.allow_abbrev = False
        for flag in [flag for flag in reader_parser._option_string_actions if len(flag) > 2 and flag[1] != "-"]:
            del reader_parser._option_string_actions[flag]     # `-cwd`: older argparse still abbreviates it
        args, pandoc_options = reader_parser.parse_known_args()
        if args.json:
            result_event("arguments", args, reader_parser)
    core.CHATTER_CLI = args.chatter or (None, "warnings", "result", "off")[args.quiet]
    if core.CHATTER_CLI is None:
        core.CHATTER_CLI = "debug" if args.debug else "verbose" if args.verbose else None
    previous_permissions = core.ALLOW_DOCUMENT_LIMITS_CLI
    tools.callback(setattr, core, "ALLOW_DOCUMENT_LIMITS_CLI", previous_permissions)
    core.ALLOW_DOCUMENT_LIMITS_CLI = tuple(args.allow_document_limits or ())
    tools.callback(setattr, core, "READ_CAP_CLI", core.READ_CAP_CLI)
    core.READ_CAP_CLI = dict(args.read_cap or ())
    core.MUTE_CLI = parse_mutes(args.mute) if args.mute is not None else None
    if core.MUTE_CLI is not None:
        MUTED.set(core.MUTE_CLI)
    source = args.path[0] if len(args.path or []) == 1 and not (args.batch or args.report) and args.path[0].is_file() else None
    args.verbose = select_chatter(source)
    # Build routes resolve the summary setting after path formatting and metadata discovery.
    summary.CURRENT.get().requested = args.summary
    from pdfmd_config import destinations
    tools.callback(setattr, core, "INSTALL_DIRS_CLI", core.INSTALL_DIRS_CLI)
    core.INSTALL_DIRS_CLI = destinations.command_line(args)
    destinations.use_python_folders(tools)
    core.use_managed_tools()
    from pdfmd_base.process import CARD_PATH, WRITER_CARD_PATH
    from pdfmd_engines.tools import TOOL_KEYS, tool_paths

    if (card_path := os.environ.pop(WRITER_CARD_PATH, None)) is not None:
        tools.callback(CARD_PATH.reset, CARD_PATH.set(card_path))
    core.TOOL_PATHS_CLI = {key: value for key in TOOL_KEYS if (value := getattr(args, key.replace("-", "_"))) is not None}
    tools.enter_context(tool_paths())
    if not (args.path and all(path.suffix.lower() == ".pdf" for path in args.path)):
        from pdfmd_args.paths import invocation_paths
        pandoc_options = invocation_paths(pandoc_options, Path.cwd())
        if args.document_title is not None:
            pandoc_options.append(f"-Mtitle={args.document_title}")
    if agent:
        if args.doctor:
            tools.enter_context(profiles.scratch_state())
    else:
        core.provide_writable_places()
    if args.json and (args.show_config or args.doctor):
        if (args.show_config and args.doctor) or args.init_config:
            raise UsageError("--json goes with either --show-config or --doctor")
        if args.deep and not args.doctor:
            raise UsageError("--deep goes with --doctor: pdfmd --doctor --deep")
        if args.show_config:
            if (args.verbose or args.debug) and core.config_path() is None:
                core.load_package("pdfmd_config").note_config_off()
            raise SystemExit(0 if core.config_report(document=args.path[0] if args.path else None, as_json=True) else 1)
    if args.merge:
        # --merge (v3.27.6): one Markdown file that builds alone, = --assemble-only --embed-metadata all
        if args.no_embed_metadata:
            raise UsageError("--merge embeds everything; it contradicts --no-embed-metadata")
        args.assemble_only = True
        if args.embed_metadata is None:
            args.embed_metadata = ["all"]
    if args.verbose and not agent and core.config_path() is None:
        config.note_config_off()
    args.to_many = None
    args.original_source_paths = tuple(str(path) for path in args.path or [])
    explicit_output = args.out is not None
    if args.to and "," in args.to:
        # `--to png,pdf`: several picture formats from one build (see picture_command)
        wanted = []
        for name in args.to.split(","):
            name = name.strip().casefold().lstrip(".")
            name = core.DEFAULT_OUTPUT_ALIASES.get(name, name)
            if name and name not in wanted:
                wanted.append(name)
        if not wanted:
            raise UsageError("--to needs at least one output format")
        args.to_many, args.to = wanted, wanted[0]
    if args.to:
        # `--to md`, `--to tex`, `--to typ`: the names of the files, as `default-output:` takes them.
        # Preserve custom Lua writer paths verbatim (resolving an existing relative path against cwd).
        raw_to = args.to.strip()
        if raw_to.casefold().endswith(".lua"):
            candidate = Path(raw_to)
            args.to = str(candidate.resolve()) if not candidate.is_absolute() and candidate.exists() else raw_to
        else:
            args.to = raw_to.casefold().lstrip(".")
            args.to, ascii_asked = core.split_ascii_target(args.to)
            core.ASCII_CLI["on"] = ascii_asked
            args.to = core.DEFAULT_OUTPUT_ALIASES.get(args.to, args.to)
    if args.json and args.to is not None and not args.to:
        raise UsageError("--to needs at least one output format")
    if args.view:
        if args.to and args.to != "ansi":
            raise UsageError(f"--view shows the styled terminal text (--to ansi); it cannot be combined with --to {args.to}")
        args.to = "ansi"
        if args.out is not None and str(args.out) != "-":
            args.view = False                         # -o FILE saves it: no pager, nothing shown (one meaning per flag)
    if args.color:
        os.environ[core.ANSI_COLOR_ENV] = args.color
    if args.width:
        os.environ[core.ANSI_WIDTH_ENV] = str(args.width)
    if (args.out is not None and str(args.out) == "-" and not args.view and args.path
            and all(path.suffix.lower() == ".pdf" for path in args.path)):
        args.out, core.PDF_TO_STDOUT_CLI = None, True     # `pdfmd x.pdf -o -`: the Markdown on standard output (M1ck4's pdfmd pipes so)
    if args.view or (args.out is not None and str(args.out) == "-"):
        if agent:
            profiles.require_markdown(args.path or [], args.from_format)
        raise SystemExit(core.terminal_view(args))
    args.stdin_source = None
    if args.path and [str(path) for path in args.path] == ["-"]:
        if agent:
            profiles.require_markdown(args.path)
        core.stdin_build(args)
    core.set_kit_cli(args.kit, args.kit_stack)
    # Watch and the ordinary Python API replace their previous outputs by default.
    api_rewrite = not agent and args.rewrite is None and os.environ.get("PDFMD_API_REWRITE") == "1"
    core.REWRITE_CLI = True if args.watch or api_rewrite else args.rewrite
    core.ALLOW_OVERWRITE_CLI = args.allow_overwrite
    core.BUNDLE_PACKAGES_CLI = args.bundle_packages
    core.STRIP_COMMENTS_CLI = args.strip_comments
    core.STRIP_KINDS_CLI = core.comment_kind_set(args.strip_comments_in)
    core.KEEP_KINDS_CLI = core.comment_kind_set(args.keep_comments_in)
    core.BIB_ATTACH_CLI = args.attach_bibliography
    core.CSL_ATTACH_CLI = args.attach_csl
    core.TEMPLATE_ATTACH_CLI = args.attach_template
    core.CSS_CLI[:] = args.css
    core.CSS_SCOPE_CLI = args.css_scope
    core.ATTACH_CLI = args.attach_source
    core.KEEP_SOURCE_CLI = args.keep_source
    core.HYBRID_CLI = args.hybrid
    core.BUNDLE_CLI = args.bundle
    core.VERBOSE_OUTPUT = bool(args.verbose)
    core.AUTO_LOG.reset(dedupe=bool(args.batch) or len(args.path or []) > 1)
    core.PAPER_CLI = args.paper
    core.INKMD_CLI.clear()
    for flag, key, value in (("family", "family", args.family), ("no_autolinks", "autolinks", False),
                             ("no_html", "html", False), ("allow_unsafe_urls", "safe", False),
                             ("allow_remote_images", "allow_remote_images", True),
                             ("emoji_fallback", "emoji_fallback", args.emoji_fallback)):
        if getattr(args, flag) not in (None, False):
            core.INKMD_CLI[key] = value
    core.IMAGE_DPI_CLI = args.image_dpi
    core.CODE_CLI.clear()
    if args.line_numbers:
        core.CODE_CLI["line-numbers"] = True
        if args.line_numbers.isdigit():
            try:
                step = int(args.line_numbers)
            except ValueError:
                raise UsageError("--line-numbers STEP must be a whole number") from None
            if step > 1:
                core.CODE_CLI["line-number-step"] = step
    if args.no_code_wrap:
        core.CODE_CLI["code-wrap"] = False
    core.POLISH_CLI.clear()
    core.HTML_CLI.update(title=args.document_title, body_classes=args.body_class)
    configured = core.config_options()          # the config file's defaults (pdfmd --setup); the command line wins
    core.POLISH_CLI.update(header=args.header or configured.get("header") or None,
                      footer=args.footer or configured.get("footer") or None,
                      header_cli=bool(args.header),
                      footer_cli=bool(args.footer),
                      presentation_cli=bool(args.presentation),
                      bookmarks=args.bookmarks or bool(configured.get("bookmarks")),
                      attach_links=args.attach_links or bool(configured.get("attach-links")),
                      crop=(args.crop, args.crop_pad, args.crop_ignore_bottom, args.crop_page),
                      **{"image-quality": args.image_quality, "image-background": args.image_background,
                         "page-folder": args.page_folder},
                      info={POLISH_INFO_KEYS[name]: getattr(args, f"pdf_{name}")
                            for name in POLISH_INFO_KEYS if getattr(args, f"pdf_{name}")})
    if args.document_title:
        core.POLISH_CLI["info"].setdefault("/Title", args.document_title)
    if args.restore is not None:
        restorer = (core.restore_from_markdown if args.restore.suffix.lower() in (".md", ".markdown")
                    else core.restore_from_pdf)
        raise SystemExit(restorer(args.restore, args.out, args.list_only))
    # -v/--verbose (or --debug) writes full paths, as it always did; otherwise the style is a setting (entry 3ea): --path-style,
    # then the folder settings above the first document, then the config (the folder settings are read at the first input only:
    # the style is one for the whole run).
    core.SHOW_FULL_PATHS = args.full_paths
    first_input = next(iter(args.path or []), None)
    if first_input is not None and Path(first_input).is_dir():
        first_input = Path(first_input) / "x.md"
    core.PATH_STYLE, core.PATH_UP = core.path_style_settings(args.path_style, args.path_up, first_input, args.verbose)
    core.CITEPROC_DISABLED = args.no_citeproc
    core.PAGE_NUMBERS_CLI = args.page_numbers
    # A CLI switch only: the document's own `pdfmd-options: no-auto` cannot
    # turn off the lookup that is still busy finding that document.
    core.FUZZY_LOOKUP = not agent and not core.auto_disabled(args.no_auto, "lookup")
    core.NO_AUTO_CLI = args.no_auto
    core.FALLBACK_CLI, core.MISSING_CLI, core.STRICT_CLI = args.fallback, args.missing, args.strict
    core.EXIT_DEGRADED_CLI = args.exit_degraded
    core.ENGINE_CLI, core.ENGINE_FALLBACK_CLI = args.engine, "off" if agent else args.engine_fallback
    core.CONVERTER_CLI = (core.load_package("pdfmd_bridge.converters").cli_options(args.converter)
                          if args.converter else {})
    if args.strict is not None:
        os.environ["PDFMD_STRICT"] = "1" if args.strict else "0"
    if args.shrink is not None:
        os.environ["PDFMD_SHRINK"] = "true" if args.shrink else "false"      # a -j worker is a fresh process: it reads this
    core.BUILD_TIME_CLI, core.TIME_FORMAT_CLI = args.build_time, args.time_format
    core.BUILD_LOG_CLI = (args.build_log or "off") if agent else args.build_log
    if args.build_log:
        os.environ["PDFMD_BUILD_LOG"] = args.build_log
    export_command_line(tools, sys.argv[1:])
    if args.build_time is not None:
        os.environ["PDFMD_BUILD_TIME"] = "1" if args.build_time else "0"
    if args.time_format:
        timing = core.timing_module()
        problem = timing.check_style(args.time_format) if timing else None
        if problem:
            raise UsageError(f"--time-format: {problem}")
        os.environ["PDFMD_TIME_FORMAT"] = args.time_format
    for value, variable in ((args.csv_rows, core.CSV_ENV["rows"]), (args.csv_cols, core.CSV_ENV["cols"]), (args.csv_note, core.CSV_NOTE_ENV)):
        if value is not None:
            os.environ[variable] = str(value)
    if args.csv is not None:
        os.environ[core.CSV_ENABLED_ENV] = "on" if args.csv else "off"
    if args.calc is not None:
        os.environ[core.CALC_ENV] = "on" if args.calc else "off"
    if args.calc_digits is not None:
        os.environ[core.CALC_DIGITS_ENV] = args.calc_digits
    if args.calc_round is not None:
        os.environ[core.CALC_ROUND_ENV] = args.calc_round
    if args.calc_subs is not None:
        os.environ[core.CALC_SUBS_ENV] = "true" if args.calc_subs else "false"
    if args.calc_typeset is not None:
        os.environ[core.CALC_TYPESET_ENV] = args.calc_typeset
    for style, env in core.CALC_TYPESET_STYLE_ENVS.items():
        if getattr(args, "calc_typeset_" + style) is not None:
            os.environ[env] = getattr(args, "calc_typeset_" + style)
    if args.calc_noindent is not None:
        os.environ[core.CALC_NOINDENT_ENV] = args.calc_noindent
    if args.calc_space is not None:
        os.environ[core.CALC_SPACE_ENV] = args.calc_space
    if args.paragraph_spacing is not None:
        core.paragraph_spacing_command_line(args.paragraph_spacing)
    if args.bibliography_indent is not None:
        core.bibliography_indent_command_line(args.bibliography_indent)
    if args.pagecite is not None:
        core.deferred("pdfmd_excerpts.pagecite", "command_line")(args.pagecite)
    if args.fullcite_list is not None:
        core.fullcite_command_line(args.fullcite_list)
    if args.calc_align is not None:
        os.environ[core.CALC_ALIGN_ENV] = args.calc_align
    if args.calc_constants is not None:
        os.environ[core.CALC_CONSTANTS_ENV] = args.calc_constants
    if args.calc_export is not None:
        os.environ[core.CALC_EXPORT_ENV] = args.calc_export
    if args.table_keep is not None:
        os.environ[core.TABLE_KEEP_ENV] = str(args.table_keep)
    core.TABLE_REPAIR_CLI = args.table_repair
    for value, variable in ((args.max_asset_mb, "PDFMD_MAX_ASSET_MB"), (args.max_output_mb, "PDFMD_MAX_OUTPUT_MB")):
        if value is not None:
            os.environ[variable] = str(value)
    # Only the command line and the person's own setup ask for the files that an office file links to, never the project's.
    from pdfmd_config.limits import user_option
    os.environ["PDFMD_INCLUDE_LINKED"] = "1" if args.include_linked or core.option_flag(user_option("include-linked")) is True else "0"
    configured = core.load_config().get("translit")
    if isinstance(configured, list):
        configured = ",".join(str(item) for item in configured)
    if args.translit is not None:
        translit = args.translit
    elif os.environ.get("PDFMD_TRANSLIT") is not None:
        translit = os.environ["PDFMD_TRANSLIT"]
    else:
        translit = configured
    if args.json and args.translit and args.translit.strip().casefold() == "list":
        raise UsageError("--translit list cannot be combined with --json")
    if translit and translit.strip().casefold() == "list" and not args.json:
        raise SystemExit(0 if core.translit_report() else 1)
    for problem in core.set_translit(translit):
        emit("warning", "translit-invalid", f"WARN  --translit: {problem}", file=sys.stderr)
    core.CACHE_PLOTS_CLI = args.cache_plots or None
    core.SEED_LABELS_CLI = args.seed_labels
    core.SEED_CALC_CLI = args.seed_calc
    core.METADATA_PRECEDENCE_CLI = args.metadata_precedence
    core.METADATA_REQUEST_CLI = args.metadata_file
    core.EXPLICIT_METADATA_CLI.clear()
    core.PRESET_CLI, core.GLOBAL_METADATA_CLI = args.preset, args.global_metadata
    core.CACHE_LOCATION_CLI = args.cache_location
    core.RAW_CLI.update({"all": args.raw, "off": args.no_raw, "for": list(args.raw_for or [])})
    if args.pagebreak_marker is not None:
        from pdfmd_filters import validate_pagebreak_marker

        args.pagebreak_marker = validate_pagebreak_marker(args.pagebreak_marker, "--pagebreak-marker")
    core.PAGEBREAK_CLI.update(kinds=args.pagebreak, off=args.no_pagebreak, marker=args.pagebreak_marker)
    core.LINEBREAK_CLI.update({"kinds": args.linebreak, "off": args.no_linebreak})
    core.MARKUP_CLI.update({"kinds": args.markup, "off": args.no_markup})
    core.SHOW_COMMENTS_CLI["on"] = args.show_comments
    core.SHOW_HIDDEN_CLI = args.show_hidden
    core.RST_CLI.update(enabled=args.rst_constructs, reader=args.from_format)
    core.FLAVOUR_CLI["name"] = args.flavour
    core.WIKILINK_EMBED_DEPTH_CLI = args.wikilink_embed_depth
    core.NUMBERED_REFERENCES_CLI = core.option_flag(args.numbered_references)
    core.UNCLOSED_CLI["mode"] = args.unclosed_comment
    core.GFM_CLI.update({"scripts": args.gfm_scripts, "math": args.gfm_math})
    core.ASCII_CLI["missing"] = args.ascii_missing
    if args.serve is not None or args.serve_new:
        raise SystemExit(core.serve_command(args))
    if args.api is not None:
        raise SystemExit(core.api_command(list(args.api), profile=args.profile))
    if args.init_reference:
        raise SystemExit(0 if core.init_reference(args.init_reference) else 1)
    if args.import_file is not None:
        raise SystemExit(core.load_package("pdfmd_routing.office").import_office_project(
            args.import_file, args.out, verbose=args.verbose))
    if args.completion:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(newline="\n")          # CRLF in a shell script breaks it in Git Bash and WSL
        sys.stdout.write(core.completion_script(args.completion))
        raise SystemExit(0)
    if args.user_path or args.add_to_path is not None or args.remove_from_path or args.show_user_path:
        raise SystemExit(core.user_path_command(args))
    if args.deep and not args.doctor:
        raise UsageError("--deep goes with --doctor: pdfmd --doctor --deep")
    if args.doctor:
        if profile and not args.json:
            emit("result", "profile-active", f"Profile: {profile} ({profile_origin})")
        if len(args.path or []) > 1:
            raise UsageError("--doctor accepts one document or folder")
        target = (args.path or [Path.cwd()])[0]
        engine_package = core.load_package("pdfmd_engines")
        requested = args.engine
        presentation = bool(args.presentation)
        document, files, no_auto, metadata_error = None, [], None, None
        if target.is_dir():
            if requested is None:
                requested = engine_package.configured_engine(target / "document.md")
            scope = tool_paths(directory=target)
        else:
            try:
                document = core.find_markdown(target)
            except FileNotFoundError as error:
                raise UsageError(str(error)) from error
            standalone = document.suffix.lower() in {".qmd", ".pdf", *core.OFFICE_INPUT_EXTENSIONS}
            if not standalone:
                try:
                    no_auto = core.effective_no_auto(document, args.no_auto)
                    files = core.scaffold_metadata_files(document, args.metadata_file, no_auto=no_auto, raise_errors=True)
                except (SystemExit, OSError, ValueError) as error:
                    metadata_error = str(error)
            scope = tool_paths(document, files)
            if requested is None:
                requested = (engine_package.configured_engine(document) if standalone
                             else core.frontmatter_engine(document, files))
            if not standalone:
                from .presentation import source as presentation_source

                presentation = bool(presentation_source(document, files, args.presentation))
            else:
                document = None
        with scope:
            raise SystemExit(0 if core.doctor_report(deep=args.deep, as_json=args.json, fix=args.fix, requested=requested,
                                                    presentation=presentation, document=document, metadata_files=files,
                                                    no_auto=no_auto, pandoc_options=pandoc_options,
                                                    metadata_error=metadata_error) else 1)
    if args.cache_info or isinstance(args.clear_cache, str):
        status = core.cache_command(args)                        # --cache-info, --clear-cache WHAT (pdfmd_cache.manage)
        if status is not None:
            raise SystemExit(status)
    if len(args.path or []) == 1 and not (agent or args.batch or args.report or args.init is not None) and not args.path[0].exists():
        if (archive := core.load_package("pdfmd_mdz.found").named(args.path[0])) is not None:
            args.path = [archive]                                    # `pdfmd report`, where only report.mdz has that name
    if any(path.suffix.casefold() == ".mdz" for path in args.path or []):
        if agent:
            profiles.require_markdown(args.path, args.from_format)
        routed = core.load_package("pdfmd_mdz.route").route(args)      # after it the run is one on the unpacked first file
        if routed is not None:
            raise SystemExit(routed)
    elif os.environ.get("PDFMD_OUTSIDE") and args.path and args.path[0].suffix.lower() not in core.OFFICE_INPUT_EXTENSIONS:
        from pdfmd_routing.outside import take_in

        omissions = {}
        # Only the opening chapter can supply the document title. Keep later headings in the body.
        args.path = [take_in(path, verbose=args.verbose, omissions=omissions,
                             chapter=bool(i and args.report_in_order)) for i, path in enumerate(args.path)]
    elif args.entry or args.mdz_lenient or args.mdz_kits:
        raise UsageError("--entry, --mdz-lenient and --mdz-kits go with an .mdz: pdfmd project.mdz --entry NAME.md")
    if (args.share_with or args.share_without or args.share_whole or args.share_keep) and args.share is None and not args.share_list:
        raise UsageError("--share-with, --share-without, --share-whole and --share-keep require --share or --share-list")
    if args.share_whole and args.share_keep:
        raise UsageError("--share-keep remembers the choices for a copy that others get; --share-whole makes one of your own")
    if args.share is not None or args.share_list:
        if agent and args.share is not None:
            profiles.require_markdown(args.path or [], args.from_format)
        args.pandoc_options = pandoc_options
        raise SystemExit(core.load_package("pdfmd_mdz.share").share_command(args))
    mdz_to = bool(args.to and args.to.casefold() == "mdz")
    mdz_out = (not args.to and args.out is not None and not args.batch and args.out.suffix.casefold() == ".mdz")
    if (mdz_to or mdz_out) and len(args.to_many or ()) <= 1 and not (args.list_only or args.check or args.unpack):
        if agent:
            profiles.require_markdown(args.path or [], args.from_format)
        raise SystemExit(core.load_package("pdfmd_mdz.writer").write_command(args))
    pdf_input = any(path.suffix.casefold() == ".pdf" for path in args.path or [])
    if agent and pdf_input:
        profiles.require_markdown(args.path or [], args.from_format)
    from pdfmd_crop.build import CROPPED_OFFICE, crop_requested, pdf_formats
    if args.crop is False and any(
            value is not None for value in (args.crop_pad, args.crop_ignore_bottom, args.crop_page)):
        from pdfmd_crop.build import CROP_OPTIONS_REQUIRED
        raise UsageError(CROP_OPTIONS_REQUIRED)
    picture = core.picture_target(args)
    pdf_crop = args.crop
    if pdf_input and pdf_crop is None and not core.PDF_TO_STDOUT_CLI and (picture in (None, "pdf") or args.to_many):
        from pdfmd_crop.targets import standalone_metadata

        try:
            pdf_crop = any(crop_requested(path, standalone_metadata(path.resolve(), args))
                           for path in args.path if path.suffix.casefold() == ".pdf")
        except (FileNotFoundError, ValueError) as error:
            raise UsageError(str(error)) from error
    if (args.image_dpi is not None and args.path and all(path.suffix.lower() == ".pdf" for path in args.path)
            and not (pdf_crop or args.to_many or picture in (*core.PICTURE_ONLY, *CROPPED_OFFICE))):
        raise UsageError("--image-dpi on a PDF input goes with a picture output format")
    if pdf_input and args.to_many and any(target not in pdf_formats(bool(pdf_crop)) for target in args.to_many):
        raise SystemExit(core.multi_target_command(args, cropped=bool(pdf_crop)))
    if pdf_input and (pdf_crop or picture in (*core.PICTURE_ONLY, *CROPPED_OFFICE) or args.to_many
                      or any(value is not None for value in (args.crop_pad, args.crop_ignore_bottom, args.crop_page))):
        raise SystemExit(core.picture_command(args))
    if args.check_docx:
        raise SystemExit(core.check_docx_command(args, pandoc_options))
    if args.init is not None:
        raise SystemExit(core.init_command(args))
    if args.check_ignore and not args.check:
        raise UsageError("--check-ignore goes with --check: pdfmd --check --check-ignore heading-jump")
    if args.expand_calc:
        raise SystemExit(core.load_package("pdfmd_calc.each").preview(args))
    if args.check:
        raise SystemExit(core.check_command(args, pandoc_options))
    if args.check_dependencies:
        raise SystemExit(0 if core.dependency_report() else 1)
    if args.extract_tables or args.expand_tables or args.extract_inline_csv or args.fix_tables is not None:
        raise SystemExit(core.tables_command(args, pandoc_options))
    if args.failed and not args.last_build:
        raise UsageError("--failed goes with --last-build: pdfmd --last-build --failed FILE")
    if args.last_build:
        raise SystemExit(core.last_build_command(args))
    if args.history or args.history_diff or args.history_restore:
        if args.history_diff and args.history_restore:
            raise UsageError("--history-diff and --history-restore are different things; pick one.")
        raise SystemExit(core.history_view_command(args))
    if args.init_backups:
        raise SystemExit(core.init_backups_command(args))
    if args.history_to_file or args.history_to_notes or args.merge_history:
        if args.history_to_file and args.history_to_notes:
            raise UsageError("--history-to-file and --history-to-notes are opposites; pick one.")
        raise SystemExit(core.history_command(args))
    if args.check_fonts:
        ok = True
        for target in (args.path or [Path.cwd()]):
            try:
                document = core.find_markdown(target)
            except FileNotFoundError as error:
                raise UsageError(str(error)) from error
            ok = core.check_fonts(document, args.no_auto, list(args.variable or [])) and ok
        raise SystemExit(0 if ok else 1)
    if args.edit:
        raise SystemExit(core.edit_command(args))
    if args.init_vscode:
        raise SystemExit(core.init_vscode_command(args))
    if args.show_config or args.init_config:
        raise SystemExit(0 if core.config_report(init=args.init_config, document=args.path[0] if args.path else None,
                                                no_auto=args.no_auto, metadata_request=args.metadata_file) else 1)
    if args.presets:
        raise SystemExit(0 if core.presets_report(args.path[0] if args.path else None) else 1)
    if args.kits is not None:
        raise SystemExit(0 if core.kits_report(list(args.kits), args.no_auto) else 1)
    if args.which is not None:
        raise SystemExit(0 if core.which_command(list(args.which), args) else 1)
    if args.check_source:
        raise SystemExit(0 if core.check_source_command(list(args.path or []), args.recursive) else 1)
    if args.doc is not None:
        raise SystemExit(core.doc_command(args.doc, args.doc_print, args.doc_path))
    if args.doc_print or args.doc_path:
        raise UsageError("--print and --path go with --doc: pdfmd --doc readme --print")
    if args.setup is not None:
        if profile:
            emit("result", "profile-active", f"Profile: {profile} ({profile_origin})")
        late = [str(word) for word in args.path or [] if "=" in str(word)]
        if late:                                       # read as a file's name by now, which may have changed it
            raise UsageError(f"{late[0]}: KEY=VALUE goes straight after --setup (or its FOLDER), before other options")
        raise SystemExit(0 if core.setup_command(args.setup, args.setup_words, args.dry_run) else 1)
    if args.install is not None:
        if args.dry_run:
            from pdfmd_install.catalogue import table
            print(table(args.install))
            raise SystemExit(0)
        raise SystemExit(0 if core.install_extra(args.install, bool(getattr(args, "yes", False))) else 1)
    if args.uninstall:
        if args.uninstall.startswith("kit"):
            raise SystemExit(0 if core.uninstall_kit(args.uninstall.partition(":")[2]) else 1)
        if args.uninstall.startswith("ocr"):
            raise SystemExit(0 if core.install_ocr_languages(args.uninstall.partition(":")[2], remove=True) else 1)
        raise SystemExit(0 if core.uninstall_fonts(args.uninstall.partition(":")[2]) else 1)
    if agent:
        profiles.require_markdown(args.path or [], args.from_format)
        if args.build_log in {"on", "failed"} and args.cache_location is None:
            profiles.reject("choose --cache-location global or document to save a build record.")
        if args.out is not None and not args.out.is_dir():
            typed_destination = Path.cwd() / args.out.name if args.destination_cwd else args.out
            profiles.check_destination(typed_destination, args.rewrite)
    if args.batch or (not args.report and len(args.path or []) > 1):
        from pdfmd_batch import prepare_inputs
        prepare_inputs(core, args)
    else:
        with tool_paths(directory=source.parent if source else None):
            if preview and args.path[0].suffix.casefold() == ".txt" and pdfmd_routing.text_to_markdown_mode(args):
                raise UsageError("--dry-run --json cannot convert text to Markdown")
            routed = core.route_pdf_input(args, pandoc_options)
            if routed is not None:
                raise SystemExit(routed)
            routed = core.route_text_input(args, pandoc_options)
            if routed is not None:
                raise SystemExit(routed)
            core.route_ebook_input(args)
    paths = args.path or [Path.cwd()]
    if args.clear_cache:
        if args.path:
            try:
                document = core.find_markdown(paths[0])
            except FileNotFoundError as error:
                raise UsageError(str(error)) from error
            plan = core.plan_scaffold(document, [], args.no_auto, args.metadata_file)
            source = plan.scaffold if plan else document
            local = source.resolve().parent / core.LOCAL_CACHE_DIRNAME
            status = core.remove_cache_paths([core.cache_directory(source), core.cache_directory(source, local)], [core.cache_root(), local])
        else:
            status = core.clear_cache("all")                     # the cache folder and ./.cache/pdfmd (v3.33.74: with sizes)
        if status:
            raise SystemExit(status)
        return
    if args.slim and not args.unpack:
        raise UsageError("--slim goes with --unpack")
    if args.unpack:
        if len(paths) != 1 or not args.path:
            raise UsageError("--unpack takes one assembled Markdown file")
        try:
            raise SystemExit(core.unpack_assembled(core.find_markdown(paths[0]), args.out.resolve() if args.out else None,
                                              slim=args.slim))
        except FileNotFoundError as error:
            raise UsageError(str(error)) from error
    if args.split:
        if len(paths) != 1:
            raise UsageError("--split takes one Markdown file")
        try:
            document = core.find_markdown(paths[0])
            requested = args.metadata_file
            if requested is None and core.auto_disabled(core.effective_no_auto(document, args.no_auto), "metadata"):
                requested = []
            select_chatter(document, core.scaffold_metadata_files(document, requested))
            raise SystemExit(core.split_into_parts(document, args.split.resolve(), max(1, args.split_depth)))
        except FileNotFoundError as error:
            raise UsageError(str(error)) from error
    if agent and not preview:
        tools.enter_context(profiles.scratch_state())
    variables = core.DEFAULT_VARS + args.variable
    if args.paper and not any(variable.startswith("papersize") for variable in args.variable):
        variables = variables + [f"papersize={args.paper}"]
    stamp_overrides: dict = {}
    if args.stamp:
        stamp_overrides["enabled"] = True
    if args.no_stamp or agent:
        stamp_overrides["enabled"] = False
    if args.stamp_mode:
        stamp_overrides["mode"] = args.stamp_mode
    if args.stamp_packages:
        stamp_overrides["packages"] = args.stamp_packages
    if args.stamp_scope:
        stamp_overrides["scope"] = args.stamp_scope
    if args.stamp_store:
        stamp_overrides["store"] = args.stamp_store
    if args.stamp_output:
        stamp_overrides["include_output"] = True
    if args.no_stamp_output:
        stamp_overrides["include_output"] = False
    if args.stamp_partial:
        stamp_overrides["partial"] = True
    if args.no_stamp_partial:
        stamp_overrides["partial"] = False
    if args.stamp_pdf_metadata:
        stamp_overrides["pdf_metadata"] = True
    if args.no_stamp_pdf_metadata:
        stamp_overrides["pdf_metadata"] = False
    if args.no_auto:
        unknown = sorted(set(args.no_auto) - core.NO_AUTO_KINDS)
        if unknown:
            raise UsageError(f"Unknown --no-auto kind(s): {', '.join(unknown)}. "
                             f"Valid: {', '.join(sorted(core.NO_AUTO_KINDS))}")
    if args.batch and args.report:
        raise UsageError("Choose either --batch or --report/--book, not both")
    from pdfmd_run import presentation as slides

    cli_presentation = "-p/--presentation" if args.presentation else None
    if cli_presentation and args.report:
        slides.validate(cli_presentation, "pdf", None, report=True)

    # Stop-at stage (see STOP_STAGES). --assemble-only is --stop-at markdown;
    # so is an -o ending .assembled.md (single-file/report only, like every
    # -o extension below). The stage then fixes the target format: `tex` is
    # --to latex (beamer with -p), `markdown` is the internal assembled one.
    stop_at = args.stop_at
    if args.assemble_only:
        if stop_at not in (None, "markdown"):
            raise UsageError(f"--assemble-only means --stop-at markdown; it conflicts with --stop-at {stop_at}")
        stop_at = "markdown"
    if (stop_at is None and args.out and not args.batch
            and args.out.name.casefold().endswith(core.ASSEMBLED_SUFFIX)):
        stop_at = "markdown"
    embed_request = None
    if args.no_embed_metadata and args.embed_metadata is not None:
        raise UsageError("--embed-metadata and --no-embed-metadata contradict each other")
    if args.lua_mode is not None and args.embed_metadata is None and stop_at != "markdown":
        raise UsageError("--lua-mode applies to --stop-at markdown (--assemble-only) only")
    if args.embed_metadata is not None:
        unknown_kinds = sorted(set(args.embed_metadata) - {*core.EMBED_ALL, "all"})
        if unknown_kinds:
            raise UsageError(f"Unknown --embed-metadata kind(s): {', '.join(unknown_kinds)}. "
                             f"Valid: {', '.join(core.EMBED_ALL)}, all")
        if stop_at != "markdown":
            raise UsageError("--embed-metadata applies to --stop-at markdown (--assemble-only) only")
        wanted = (set(core.EMBED_KINDS) if not args.embed_metadata
                  else set(core.EMBED_ALL) if "all" in args.embed_metadata else set(args.embed_metadata))
        embed_request = core.EmbedRequest(frozenset(wanted), args.lua_mode, False)
    elif stop_at == "markdown":
        # No kinds named: each document's own pdfmd-options.embed decides.
        embed_request = core.EmbedRequest(None, args.lua_mode, args.no_embed_metadata)
    if stop_at in ("markdown", "tex"):
        if args.to:
            raise UsageError(f"--stop-at {stop_at} fixes the output format; drop --to {args.to}")
        out_format = core.format_from_output(args.out) if args.out and not args.batch else None
        if stop_at == "tex" and out_format not in (None, "latex"):
            raise UsageError(f"--stop-at tex writes a .tex file; -o {args.out} names another format")
        if stop_at == "markdown" and out_format not in (None, "markdown"):
            raise UsageError(f"--stop-at markdown writes Markdown; -o {args.out} names another format")
        if stop_at == "markdown" and args.engine is not None:
            emit("warning", "markdown-engine-ignored", "WARN  --engine is ignored for --stop-at markdown: no engine is involved",
                  file=sys.stderr)

    # Target format: explicit --to wins; otherwise a recognized -o/--out
    # extension implies it (single-file/report only -- batch's -o is a
    # directory, so it only responds to --to); default is pdf.
    from pdfmd_output import require_output_format

    inferred_format = None
    if not args.to and not args.batch and stop_at is None and args.out is not None:
        inferred_format = require_output_format(args.out)
    elif args.out and not args.batch and not args.out.is_dir():
        inferred_format = core.format_from_output(args.out)
    target_format = args.to or inferred_format or "pdf"
    from pdfmd_crop.build import build_target
    from pdfmd_crop.targets import check_suffix, output_folder
    from pdfmd_output import stale
    # Standalone PDF dispatch above uses the presence of a target list. At
    # document planning, a list that resolves to one writer takes its route.
    if args.to_many and len(args.to_many) == 1:
        args.to_many = None
    if args.to_many:
        output_folder(args.out, True, create=not preview)
    requested_formats = ",".join(args.to_many or [target_format])
    target_format, cli_export = build_target(requested_formats, cropped=args.crop is True)
    target_format = target_format.split(",")[0]
    target_format, ascii_named = core.split_ascii_target(target_format)      # `-o notes.ascii.txt`
    core.ASCII_CLI["on"] = core.ASCII_CLI["on"] or ascii_named
    if cli_presentation:
        slides.validate(cli_presentation, target_format, stop_at)
    if stop_at == "markdown":
        target_format = core.ASSEMBLED_FORMAT
    elif stop_at == "tex":
        target_format = "beamer" if cli_presentation else "latex"
    metadata_by_dir = {}
    metadata_announced = set()

    def metadata_for(file, document_class=None, announce=True):
        """The metadata files of a document, looked up once. They are announced (FOUND) at the first call that
        has ``announce``: a batch looks every file up before building any (announce=False) and announces each file's
        metadata when it builds it, so each file's FOUND line lists its own files (v3.34.34)."""
        from pdfmd_routing.office import office_origin

        origin = office_origin(file)
        anchor = origin or file
        directory = anchor.parent.resolve()
        cache_key = str(file.resolve())
        if cache_key not in metadata_by_dir:
            if (document_class is None and not args.batch
                    and file.suffix.lower() not in core.OFFICE_INPUT_EXTENSIONS
                    and origin is None):
                document_class = (core.frontmatter_value(file, "documentclass")
                                  or core.frontmatter_value(file, "class"))
            # An explicit -y/--metadata-file always wins over --no-auto
            # metadata; only auto-discovery (args.metadata_file is None) is
            # what --no-auto metadata/yaml suppresses -- per file, since
            # each file's own pdfmd-options can differ even in one batch.
            file_no_auto = core.effective_no_auto(file, args.no_auto)
            requested = ([] if args.metadata_file is None
                        and core.auto_disabled(file_no_auto, "metadata")
                        else args.metadata_file)
            if agent and requested is None:
                requested = []
            if agent and requested == ["all"]:
                profiles.reject("name each metadata file with -y, or use --profile off.")
            if requested is None and origin is None:
                # pdfmd-options.yaml / .metadata: the document names its own
                # metadata files (like -y, but written in the document).
                requested = core.option_names(core.frontmatter_pdfmd_options(file), "yaml") or None
            metadata_by_dir[cache_key] = core.find_metadata(directory, requested,
                                                        document_class=document_class,
                                                        document_stem=anchor.stem, document=file,
                                                        discover=not (requested is None and core.discovery_disabled(file_no_auto, "metadata")),
                                                        no_auto=file_no_auto)
        if announce and cache_key not in metadata_announced:
            metadata_announced.add(cache_key)
            discovered = metadata_by_dir[cache_key]
            if args.metadata_file is None and discovered is not None and discovered is not core.AUTO_METADATA_DISABLED:
                paths = discovered if isinstance(discovered, list) else [discovered]
                for path in paths:
                    with document_chatter(file, paths):
                        core.AUTO_LOG.record_file("YAML", path, verbose_output(args.verbose))
        value = metadata_by_dir[cache_key]
        return None if value is core.AUTO_METADATA_DISABLED else value

    newest_used: list[bool] = []

    def only_markdown_in(directory: Path) -> Path:
        """The one Markdown file of a folder (what `pdfmd` and `pdfmd '#section'` mean)."""
        markdown_files = sorted(directory.glob("*.md"), key=lambda path: path.name.casefold())
        if not markdown_files:
            hint = ""
            try:
                if not sys.stdin.isatty():
                    hint = " To build Markdown piped in, name it: `pdfmd -` reads standard input."
            except (AttributeError, ValueError, OSError):
                pass
            raise UsageError("No Markdown files found in the current directory." + hint)
        picking = len(markdown_files) > 1 and (args.newest or core.priority_enabled(directory))
        if picking or len(markdown_files) == 1:
            written = core.load_package("pdfmd_buildinfo.build").written_outputs(markdown_files)
            note_written = core.load_package("pdfmd_ranking.choice").note_written
        if picking:
            newest_used.append(True)
            markdown_files = core.source_markdown(markdown_files, written=written, include_never=args.include_never)
        if len(markdown_files) > 1:
            if picking:
                chosen = core.choose_markdown(markdown_files, args.newest, args.include_never)
                note_written(chosen, written)
                return chosen
            names = ", ".join(path.name for path in markdown_files)
            raise UsageError(
                f"Multiple Markdown files found: {names}\n"
                "Specify one file, use -b to convert all separately, or use -r to combine them."
            )
        with document_chatter(markdown_files[0]):
            emit("normal", "MD", f"AUTO MD    {core.display_path(markdown_files[0])}")
        note_written(markdown_files[0], written)
        return markdown_files[0]

    if not args.path and not args.batch and not args.report:
        if not agent and next(Path.cwd().glob("*.md"), None) is None:
            if (archive := core.load_package("pdfmd_mdz.found").bare(Path.cwd(), args.newest)) is not None:
                raise ArchiveMeant(archive)
        paths = [only_markdown_in(Path.cwd())]
    # `pdfmd report#intro` is shorthand for --section: a part in parts mode,
    # any heading (or {#id}) otherwise. A literal path with a '#' in its name
    # wins, so nothing that already worked changes meaning. `doc##name` asks
    # for a level-2 heading (see find_heading); `#name` alone, with no
    # document, means the folder's only Markdown file.
    section_requests = core.split_section_requests(args.section)
    # `@` says the same as `#` (`pdfmd report@intro`, `doc@@yield`): an interactive bash and some other shells take a `#`
    # for the start of a comment and never pass it on.
    if len(paths) == 1 and re.search(r"[#@]", str(paths[0])) and not paths[0].exists():
        # The whole string, not .name: a section path (`doc#results/yield`) has a slash.
        base, separator, suffix = re.split(r"([#@])", str(paths[0]), maxsplit=1)
        if os.sep != "/":
            suffix = suffix.replace(os.sep, "/")        # Path turned `doc#results/yield` into `doc#results\\yield` on Windows
        if base and not base.endswith(("/", os.sep)):
            paths = [Path(base)]
        else:
            paths = [only_markdown_in(Path(base) if base else Path.cwd())]
        # `doc#name` asks for `name`; `doc##name` for `##name`, a level-2 heading.
        section_requests += core.split_section_requests(["#" + suffix.replace("@", "#", 1) if suffix.startswith(("#", "@")) else suffix])
    if args.whole and (section_requests or args.batch or args.report):
        raise UsageError("--whole builds one document in full: not with --section, 'name#section', -b/--batch or -r/--report")
    if args.newest and not newest_used:
        emit("warning", "newest-ignored", "WARN  --newest picks among the Markdown files of a folder for a bare `pdfmd` (or `pdfmd '#section'`); "
              "it does nothing with a named file, -b or -r", file=sys.stderr)
    plan_source = None
    single_input = not args.batch and not args.report and len(paths) == 1
    presentation_request = cli_presentation
    args.to_pandoc = pandoc_options
    if single_input:
        from pdfmd_routing.office import converts_directly, refusal_message, same_format_error, wants_pandoc_route

        try:
            plan_source = core.find_markdown(paths[0])
            if plan_source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS and not args.to_many:
                if error := same_format_error(plan_source, target_format):
                    raise UsageError(error)
                if (not converts_directly(plan_source, target_format, args) and cli_export is None
                        and not wants_pandoc_route(plan_source, target_format, export=cli_export, args=args)):
                    raise UsageError(refusal_message(plan_source, target_format=target_format))
            if (plan_source.suffix.lower() not in {".qmd", *core.OFFICE_INPUT_EXTENSIONS}
                    or wants_pandoc_route(plan_source, target_format, export=cli_export, args=args)):
                given = metadata_for(plan_source, announce=False)
            else:
                given = None
            source_options = given if isinstance(given, list) else [given] if given else []
            document_tools.enter_context(tool_paths(plan_source, source_options))
            if not pdfmd_routing.quarto_input(args) and not core.which("pandoc") and not core.native_possible(args):
                raise SystemExit(core.PANDOC_MISSING)
            args.verbose = select_chatter(plan_source, source_options)
            summary.select(args.summary, plan_source, source_options)
            if not agent and args.presentation is None:
                metadata = None if plan_source.suffix.lower() == ".qmd" else metadata_for(plan_source)
                presentation_request = slides.source(plan_source, metadata, args.presentation)
            if not agent and set(requested_formats.split(",")) & set(CROPPED_OFFICE):
                if crop_requested(plan_source, source_options):
                    target_format, cli_export = build_target(requested_formats, cropped=True)
        except (FileNotFoundError, ValueError) as error:
            raise UsageError(str(error)) from error
        if presentation_request:
            slides.validate(presentation_request, target_format, stop_at, document=plan_source)
            if stop_at == "tex" and cli_presentation is None:
                target_format = "beamer"
    presentation = bool(presentation_request)
    if stop_at == "markdown" and args.watch:
        raise UsageError("--stop-at markdown can't be combined with -p/--presentation or -w/--watch")

    def plan_bridge(target_format, document=None, files=()):
        if stop_at is not None:
            return target_format, None, False
        if (document is not None and document.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS and target_format != "pdf"
                and converts_directly(document, target_format, args)):
            return target_format, None, agent
        if target_format != "pdf":
            converters = core.load_package("pdfmd_bridge.converters")
            selected = converters.configured(document, files, converters.output_name(target_format))
            if selected:
                profile_bridge = agent and selected != ["pandoc"]
                if profile_bridge:
                    profiles.require_engine(args, pandoc_options)
                    word = args.engine.strip().casefold()
                    if selected != [core.ENGINE_ALIASES.get(word, word)]:
                        profiles.reject("use a single converter matching -e ENGINE, or use --profile off for a list.")
                elif agent and target_format == "odt" and args.engine is not None:
                    profiles.require_engine(args, pandoc_options, allow_pandoc=True)
                return target_format, None, profile_bridge
        goal = core.calibre_goal(args.engine, target_format)
        if goal:
            if agent:
                profiles.require_engine(args, pandoc_options)
                if not core.calibre_asked_first(args.engine):
                    profiles.reject("this output requires -e calibre, or use --profile off.")
            if preview:
                return target_format, {"tool": "calibre", "goal": goal, "final": args.out}, agent
            if args.engine is not None and not core.calibre_asked_first(args.engine):
                emit("warning", "calibre-engine-ignored", f"WARN  --engine is ignored for --to {target_format}: Calibre writes it", file=sys.stderr)
            return "epub", core.start_calibre_job(args, goal, target_format, pandoc_options), agent
        goal = core.soffice_goal(args.engine, target_format)
        if goal:
            if agent:
                profiles.require_engine(args, pandoc_options)
                if not core.soffice_asked_first(args.engine):
                    profiles.reject("this output requires -e soffice, or use --profile off.")
            if preview:
                return target_format, {"tool": "soffice", "goal": goal, "final": args.out}, agent
            if args.engine is not None and not core.soffice_asked_first(args.engine):
                emit("warning", "soffice-engine-ignored", f"WARN  --engine is ignored for --to {target_format}: LibreOffice writes it", file=sys.stderr)
            return "docx", core.start_soffice_job(args, goal, target_format), agent
        if agent and target_format == "odt":
            if core.load_package("pdfmd_bridge.odt").engine(document, files) != "pandoc":
                profiles.reject("for ODT, use -e pandoc or -e soffice, or use --profile off for automatic selection.")
            if args.engine is not None:
                profiles.require_engine(args, pandoc_options, allow_pandoc=True)
        return target_format, None, False

    convert_job = None
    profile_bridge = False
    export = cli_export
    if single_input and not args.to_many:
        target_format, convert_job, profile_bridge = plan_bridge(target_format, plan_source, source_options)
    if (args.engine is not None and target_format != "pdf" and stop_at != "markdown"
            and not profile_bridge
            and not (plan_source is not None and plan_source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS
                     and core.soffice_asked_first(args.engine) and converts_directly(plan_source, target_format, args))
            and not (target_format == "odt" and args.engine.strip().casefold() == "pandoc")):
        emit("warning", "writer-engine-ignored", f"WARN  --engine is ignored for "
              f"{'--stop-at tex' if stop_at == 'tex' else f'--to {target_format}'}: "
              "no PDF engine is involved", file=sys.stderr)
    # Explicit: the command line named a format (or a stage), so a document's
    # pdfmd-options.default-output does not apply.
    target_explicit = agent or stop_at is not None or bool(args.to) or presentation or bool(inferred_format)
    engines: list[str] = []
    engines_error: SystemExit | None = None
    if target_format == "pdf" and not presentation and not agent:
        try:
            engines = core.select_engines(args.engine, False)
        except SystemExit as error:
            # A document can choose its own output or the Beamer engine chain.
            engines_error = error
    native_auto = (bool(engines) and not args.engine
                   and all(core.is_native_engine(engine) for engine in engines))
    if native_auto and not preview:
        core.native_run_note(engines)

    def need_engines(format_name: str) -> None:
        nonlocal engines
        if format_name == "pdf" and engines_error is not None:
            raise engines_error
        if format_name == "pdf" and not engines:
            # Keep the selection's record of unavailable earlier choices.
            engines = core.select_engines(args.engine, False)
        if format_name in CROPPED_OFFICE and not core.which("pandoc"):
            raise SystemExit(core.PANDOC_MISSING)

    def default_target(document: Path, metadata_files: list[Path]) -> str:
        """target_format, or the document's own default-output (never over an explicit one)."""
        if args.report:
            if request := slides.source(document, metadata_files, args.presentation):
                slides.validate(request, target_format, stop_at, report=True)
            if target_format not in CROPPED_OFFICE or not crop_requested(document, metadata_files):
                plan_bridge(target_format, document, metadata_files)
        if target_explicit:
            return ",".join(args.to_many) if args.to_many else cli_export.primary if cli_export else target_format
        chosen = core.default_output_format(document, metadata_files)
        if chosen and chosen != target_format:
            emit("normal", "OUTPUT", f"AUTO OUTPUT  {core.display_path(document)}: default-output {chosen} (pdfmd-options)")
        return chosen or target_format

    scaffold_plan = None
    section_plan = None
    single_document = single_input and not presentation
    if single_document and not agent:
        scaffold_plan = core.plan_scaffold(plan_source, section_requests, args.no_auto, args.metadata_file,
                                          merge=args.merge, include_never=args.include_never, whole=args.whole)
    if scaffold_plan is None and (section_requests or args.list_parts):
        if not single_document:
            raise UsageError("--section, --list-parts and 'name#section' take one document, "
                             f"not -b/--batch, -r/--report or {presentation_request or '-p/--presentation'}")
        if plan_source.suffix.lower() != ".md":
            raise UsageError(f"{plan_source}: sections can only be taken from a Markdown (.md) document")
        if args.list_parts:
            core.print_headings(plan_source, args.no_auto, args.metadata_file)
            return
        section_plan = core.plan_sections(plan_source, section_requests, args.no_auto, args.metadata_file)
    if scaffold_plan is not None and args.list_parts:
        core.load_package("pdfmd_parts.leftovers").warn_passed_over(scaffold_plan)
        core.print_parts(scaffold_plan)
        return
    if scaffold_plan is not None:
        core.PART_CUTS.update(scaffold_plan.cuts)
        if scaffold_plan.scaffold != plan_source:
            source_given = metadata_for(scaffold_plan.scaffold, announce=False)
            scaffold_metadata = source_given if isinstance(source_given, list) else [source_given] if source_given else []
            document_tools.close()
            document_tools.enter_context(tool_paths(scaffold_plan.scaffold, scaffold_metadata))
            args.verbose = select_chatter(scaffold_plan.scaffold, scaffold_metadata)
            summary.select(args.summary, scaffold_plan.scaffold, scaffold_metadata)
            if target_format == "pdf":
                try:
                    engines, engines_error = core.select_engines(args.engine, False), None
                except SystemExit as error:
                    engines, engines_error = [], error
        from pdfmd_config.project_styles import input_scope

        document_tools.enter_context(input_scope(scaffold_plan.files))
        core.load_package("pdfmd_parts.leftovers").warn_passed_over(scaffold_plan)
    if args.watch:
        if args.batch or args.report:
            raise UsageError("-w/--watch only supports single-file mode, not -b/--batch or -r/--report")
        if len(paths) != 1:
            raise UsageError("-w/--watch accepts one Markdown name or path")
        if scaffold_plan is not None:
            watch_source = scaffold_plan.scaffold
        else:
            watch_source = plan_source
        core.run_watch(watch_source, core.pinned_watch_argv(sys.argv[1:], args.path, paths[0]), args, default_target, scaffold_plan, section_plan)
        return
    if args.report:
        from pdfmd_report import run as run_report
        return run_report(core, args=args, default_target=default_target, embed_request=embed_request,
                          engines=engines, pandoc_options=pandoc_options, paths=paths,
                          stamp_overrides=stamp_overrides, target_format=target_format, variables=variables)
    def embeds_preamble(file) -> bool:
        """Whether the assembled stage folds `file`'s preamble in (so it has to be found)."""
        if target_format != core.ASSEMBLED_FORMAT or embed_request is None:
            return False
        try:
            found = metadata_for(file)
        except (FileNotFoundError, ValueError):
            return False
        chosen = core.resolve_embed(file, found if isinstance(found, list) else ([found] if found else []),
                               embed_request)
        return chosen is not None and "preamble" in chosen[0]

    if args.batch:
        from pdfmd_batch import run as run_batch
        results = run_batch(core, args=args, embed_request=embed_request, embeds_preamble=embeds_preamble,
                            engines=engines, metadata_for=metadata_for,
                            pandoc_options=pandoc_options, paths=paths, plan_bridge=plan_bridge, stamp_overrides=stamp_overrides,
                            stop_at=stop_at, target_explicit=target_explicit, target_format=target_format, cli_export=cli_export,
                            variables=variables)
    else:
        if not single_input:
            raise UsageError("Single-file mode accepts one Markdown name or path")
        source = plan_source
        from pdfmd_routing.office import (
            OFFICE_FORMAT_BY_SUFFIX,
            PANDOC_OFFICE_EXTENSIONS,
            converts_directly,
            refusal_message,
            look_lost,
            same_format_error,
            unpack_to_scratch,
            wants_pandoc_route,
        )

        if target_format == core.ASSEMBLED_FORMAT:
            if source.suffix.lower() not in (".md", ".markdown", *PANDOC_OFFICE_EXTENSIONS):
                raise UsageError(f"{source}: --stop-at markdown assembles Markdown files only")
            if source.suffix.lower() not in PANDOC_OFFICE_EXTENSIONS and core.is_assembled_document(source):
                raise UsageError(f"{core.display_path(source)} is already an assembled file "
                                 f"({core.ASSEMBLED_KEY}: true); there is nothing left to assemble")
        # A parts-mode build is the scaffold plus its parts: it takes the
        # scaffold's own name and folder, and a partial build carries the
        # section names in its file name so it never replaces the full report.
        output_stem = "stdin" if source == args.stdin_source else source.stem
        if scaffold_plan is not None:
            source = scaffold_plan.scaffold
            output_stem = scaffold_plan.output_stem
        elif section_plan is not None:
            output_stem = section_plan.output_stem
        if source.suffix.lower() in {".qmd", *core.OFFICE_INPUT_EXTENSIONS}:
            source_metadata = core.scaffold_metadata_files(
                source, args.metadata_file, no_auto=core.effective_no_auto(source, args.no_auto))
        else:
            given = metadata_for(source, announce=False)
            source_metadata = given if isinstance(given, list) else [given] if given else []
        result_event("source", source, source_metadata)
        if agent:
            if core.parts_setting(source, source_metadata):
                profiles.reject("a document in parts needs more than one input. Use --profile off.")
            reader, _ = core.resolve_from_format(source, args.from_format, source_metadata)
            profiles.require_markdown_reader(reader)
            profiles.check_pandoc_defaults(pandoc_options, core.metadata_cwd(source_metadata, source.parent))
        chosen = default_target(source, source_metadata)
        cropped = False
        if set(chosen.split(",")) & set(CROPPED_OFFICE):
            cropped = args.crop is True if agent else crop_requested(source, source_metadata)
        if "," in chosen and any(name not in pdf_formats(cropped) for name in chosen.split(",")):
            named = Path(args.original_source_paths[0]) if args.original_source_paths else paths[0]
            raise SystemExit(core.multi_target_command(args, formats=chosen.split(","), source=named, cropped=cropped))
        if not agent:
            target_format, export = build_target(chosen, cropped=cropped)
        if "," in chosen:
            output_folder(args.out, True, create=not preview)
        if export is not None and args.out and not export.keep_pdf and len(export.formats) == 1:
            check_suffix(args.out, export.primary)
            output_folder(args.out, False, create=not preview)
        elif export is None:
            if args.image_background is not None:
                raise UsageError("--image-background goes with a picture output format")
            if args.image_quality is not None and not args.crop:
                raise UsageError("--image-quality goes with a picture output format")
        direct_kind = (core.direct_route(source, target_format, args.from_format, args.no_auto, args.engine)
                       if scaffold_plan is None and section_plan is None and not presentation else None)
        output_kind = export.primary if export is not None else target_format
        output_extension = core.output_extension_for(output_kind, source)
        if export and output_kind in CROPPED_OFFICE and source.suffix.casefold() == output_extension and not args.out:
            output_stem += "-crop"
        out_dir = None
        output_file = None
        planned_folder = preview and export and ("," in chosen or not export.keep_pdf) and args.out and not args.out.suffix
        if args.out and not args.destination_cwd and (args.out.is_dir() or planned_folder):
            # Check is-a-directory BEFORE adding a default suffix -- a dot-less
            # directory name would otherwise get an extension appended to the
            # directory's own name instead of being used as a directory.
            out_dir = args.out.resolve()
        elif args.out:
            requested_output = Path.cwd() / args.out.name if args.destination_cwd else args.out.resolve()
            output_file = core.default_output_path(requested_output, output_kind)
        elif args.destination_cwd or source == args.stdin_source:
            output_file = Path.cwd() / f"{output_stem}{output_extension}"
        output = output_file or ((out_dir / f"{output_stem}{output_extension}") if out_dir
                                 else source.with_name(f"{output_stem}{output_extension}"))
        from pdfmd_crop.targets import writer_destination

        reserved_output = writer_destination()
        if agent and explicit_output:
            final = (core.load_package("pdfmd_routing.output").job_target(convert_job["final"], source, convert_job["goal"])
                     if convert_job is not None else output)
            profiles.check_destination(final, args.rewrite)
            if export is not None:
                from dataclasses import replace
                from pdfmd_crop import CropError

                export = replace(export, protected=True)
                try:
                    existing = export.existing_destination(output, source, source_metadata,
                                                           check_existing=args.rewrite is not True)
                except CropError as error:
                    profiles.reject(str(error))
                profiles.check_destination(existing, args.rewrite)
        if reserved_output is not None or export is None or export.keep_pdf:
            output = core.load_package("pdfmd_routing.output").single(
                source, output, convert_job, target_format, metadata_for, reserved_output=reserved_output, export=export)
        output_file = output
        log_metadata = metadata_for(source, announce=False) if source.suffix.lower() != ".qmd" else None
        log_metadata = log_metadata if isinstance(log_metadata, list) else [log_metadata] if log_metadata else []
        logged_output = convert_job.get("resolved_final", convert_job["final"]) if convert_job else output
        if not preview:
            stale.remember_build(logged_output, export, sources=scaffold_plan.files if scaffold_plan else (source,))
        if agent and target_format == "pdf":
            profiles.require_engine(args, pandoc_options)
        if direct_kind is None and not presentation:
            need_engines(target_format)
        if not preview:
            transcript.CURRENT.get().start(transcript.destination(args.log, source, log_metadata), source, logged_output, log_metadata)
        if preview and (source.suffix.lower() in {".qmd", *core.OFFICE_INPUT_EXTENSIONS} or direct_kind):
            if source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS:
                goal = convert_job["goal"] if convert_job else target_format
                if error := same_format_error(source, goal):
                    raise UsageError(error)
                if export is None and not converts_directly(source, target_format, args):
                    if not wants_pandoc_route(source, target_format, export=export, args=args):
                        raise UsageError(refusal_message(source, target_format=target_format))
                    if not core.which("pandoc"):
                        raise SystemExit(core.PANDOC_MISSING)
                    metadata_for(source)
                    return core.load_package("pdfmd_result.plan").preview(
                        [source], logged_output, target_format, export, [], job=convert_job)
            choices = engines if target_format == "pdf" else ["soffice"] if source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS else []
            if source.suffix.lower() == ".qmd":
                choices = ["quarto"]
            elif direct_kind == "html":
                attempts = core.load_package("pdfmd_direct").html_attempts(
                    core.read_text_best_effort(source), args.engine, core.which, core.resolve_soffice)
                choices = [name for name, _ in attempts]
            elif direct_kind:
                choices = [direct_kind]
            return core.load_package("pdfmd_result.plan").preview(
                [source], logged_output, target_format, export, choices, job=convert_job)
        if source.suffix.lower() == ".qmd" and target_format != "pdf":
            converters = core.load_package("pdfmd_bridge.converters")
            if converters.configured(source, source_metadata, converters.output_name(target_format)):
                raise UsageError("Quarto uses its own writers. Choose a Quarto output with --to.")
        routed_office_source = None
        if source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS and wants_pandoc_route(source, target_format, export=export, args=args):
            goal = convert_job["goal"] if convert_job else target_format
            if error := same_format_error(source, goal):
                raise UsageError(error)
            if args.from_format is not None and args.from_format.casefold() != OFFICE_FORMAT_BY_SUFFIX[source.suffix.lower()]:
                raise UsageError(f"{core.display_path(source)}: --from {args.from_format} does not match a {source.suffix.lower()} file.")
            routed_office_source = source
            look_lost(source, goal, args)
            source = unpack_to_scratch(source, verbose=args.verbose)
        if source.suffix.lower() == ".qmd" or direct_kind is not None:
            from pdfmd_direct.route import build_standalone
            kind, crop_metadata = (("quarto", []) if source.suffix.lower() == ".qmd" else (direct_kind, source_metadata))
            results = [build_standalone(kind, source, output, crop_metadata, target_format, args, variables,
                                        pandoc_options, export=export, convert_job=convert_job)]
        elif source.suffix.lower() in core.OFFICE_INPUT_EXTENSIONS:
            # A binary office document (.docx/.pptx/.xlsx/.odt/etc.) targeting PDF
            # (or a PDF-derived format) goes straight to LibreOffice.
            if target_format == "pdf":
                result_event("candidates", engines)
            results = [core.convert_one(source, out_dir, False, args.font, engines, variables, args.slide_level, pandoc_options, None, output_file, [], target_format=target_format, from_format=args.from_format, no_auto=args.no_auto, verbose=args.verbose, debug=args.debug, stamp_overrides=stamp_overrides, keep_aux=args.keep_aux, backup=args.backup, backup_format=args.backup_format, output_resolved=True, export=export, convert_job=convert_job)]
        else:
            if scaffold_plan is not None or section_plan is not None:
                # _convert_one derives the output name from the document's own
                # stem; a partial build's differs, so hand over the final path.
                output_file = output
            try:
                metadata = metadata_for(source)
            except (FileNotFoundError, ValueError) as error:
                raise UsageError(str(error)) from error
            engine_metadata_files = metadata if isinstance(metadata, list) else ([metadata] if metadata else [])
            preambles = []
            if target_format in {"pdf", *core.TEX_STANDALONE_FORMATS} or embeds_preamble(source):
                preambles = core.document_preambles(source, pandoc_options, core.effective_no_auto(source, args.no_auto), engine_metadata_files)
                core.announce_preambles(preambles)
            file_engines = (slides.engines(source, engine_metadata_files, args.engine, presentation_request, target_format, args.verbose)
                            if presentation else core.resolve_engines(source, args.engine, engines, False,
                                                                     target_format, engine_metadata_files, args.verbose))
            if target_format == "pdf":
                result_event("candidates", file_engines)
            if preview:
                files = scaffold_plan.files if scaffold_plan else [source]
                return core.load_package("pdfmd_result.plan").preview(
                    files, logged_output, target_format, export, file_engines, job=convert_job,
                    options=(engine_metadata_files, preambles, variables, core.effective_no_auto(source, args.no_auto)))
            build_from = None if routed_office_source is not None else args.from_format
            results = [core.convert_one(source, out_dir, presentation, args.font, file_engines, variables, args.slide_level, pandoc_options, metadata, output_file, preambles, target_format=target_format, from_format=build_from, no_auto=args.no_auto, verbose=args.verbose, debug=args.debug, stamp_overrides=stamp_overrides, keep_aux=args.keep_aux, backup=False if (agent or routed_office_source is not None) else args.backup, backup_format=args.backup_format,
                                   extra_inputs=(scaffold_plan.files[1:] if scaffold_plan is not None else None),
                                   all_parts=(scaffold_plan.parts if scaffold_plan is not None else None),
                                   cache_cli=False if agent else args.cache, embed=embed_request, trust_embedded=args.trust_embedded,
                                   self_contained=args.self_contained,
                                   parts_root=(scaffold_plan.directory if scaffold_plan is not None else None),
                                   partial=((scaffold_plan is not None and scaffold_plan.selected is not None)
                                            or section_plan is not None),
                                   source_override=((section_plan.text, section_plan.shifted)
                                                    if section_plan is not None else None),
                                   full_override=(section_plan.full_text if section_plan is not None else None),
                                   calc_text_override=(section_plan.calc_text if section_plan is not None else None),
                                   output_resolved=True, export=export, convert_job=convert_job)]
            if section_plan is not None and results[0][1] and target_format != core.ASSEMBLED_FORMAT:
                if core.LAST_WHOLE:
                    emit("note", "section-numbered", "NOTE  section build: the whole document was numbered and this section kept, so its "
                          "numbers and the references to the rest are the full document's (a reference written "
                          "as raw LaTeX \\ref is not resolved outside LaTeX; use @sec:/@fig: with pandoc-crossref)")
                elif core.LAST_SEEDED:
                    emit("note", "section-references-cached", "NOTE  section build: references to other sections come from the last full build "
                          "(cache); they are stale if you have since changed the document. This section's "
                          "own heading, figure, table and equation numbers restart at its first one")
                elif core.LAST_SCANNED and core.LAST_EXACT:
                    emit("note", "section-references-scanned", f"NOTE  section build: references to other sections ({core.LAST_SCANNED} labels) come from a draft "
                          "pass over the whole document, so they are exact. This section's own heading, figure, "
                          "table and equation numbers restart at its first one")
                elif core.LAST_SCANNED:
                    emit("note", "section-references-estimated", f"NOTE  section build: references to other sections ({core.LAST_SCANNED} labels) are counted "
                          "from the document's sources: approximate where it defines its own macros; a full build "
                          "with the cache on (--cache) first makes them exact. This section's own heading, "
                          "figure, table and equation numbers restart at its first one")
                else:
                    emit("note", "section-references-missing", "NOTE  section build: references to other sections print as ??, and heading, "
                          "figure and table numbers restart from this section's own first one (with the "
                          "cache on -- pdfmd-options: {cache: {aux: true}}, or --cache -- a full build "
                          "first lets later section builds fill the references in)")
            if (scaffold_plan is not None and scaffold_plan.selected is not None and results[0][1]
                    and target_format != core.ASSEMBLED_FORMAT):
                if core.LAST_WHOLE:
                    emit("note", "partial-numbered", "NOTE  partial build: the whole document was numbered and these parts kept, so their "
                          "numbers and the references to the rest are the full document's (a reference written "
                          "as raw LaTeX \\ref is not resolved outside LaTeX; use @sec:/@fig: with pandoc-crossref)")
                elif core.LAST_SEEDED:
                    emit("note", "partial-references-cached", "NOTE  partial build: numbers of parts left out come from the last full build "
                          "(--cache); they are stale if you have since added or moved a figure or table there"
                          + (f" (and {core.LAST_SCANNED} labels counted from the sources fill in what it lacks)"
                             if core.LAST_SCANNED else ""))
                elif core.LAST_SCANNED and core.LAST_EXACT:
                    emit("note", "partial-references-scanned", f"NOTE  partial build: numbers of parts left out ({core.LAST_SCANNED} labels) come from a draft "
                          "pass over the whole document, so they are exact")
                elif core.LAST_SCANNED:
                    emit("note", "partial-references-counted", f"NOTE  partial build: numbers of parts left out are counted from the sources "
                          f"({core.LAST_SCANNED} labels); approximate where the document defines its own macros -- "
                          "a full build with the cache on (--cache) makes them exact")
                else:
                    emit("note", "partial-references-missing", "NOTE  partial build: references to parts left out print as ??, and figure/"
                          "table numbers restart from this build's own first one (pdfmd-options: "
                          "{cache: {aux: true}} carries them over from the last full build)")
                if scaffold_plan.cuts:
                    emit("note", "section-part-numbering", "NOTE  a section or element cut out of a part is numbered from its own start, "
                          "cache or not: its heading, figure, table and equation numbers restart there "
                          "(only whole parts get their numbers from the last full build)")
            if (core.LAST_SKIPPED and not (core.LAST_EXACT or core.LAST_SEEDED or core.LAST_WHOLE) and results[0][1]
                    and target_format != core.ASSEMBLED_FORMAT
                    and (section_plan is not None or (scaffold_plan is not None and scaffold_plan.selected is not None))):
                emit("note", "labels-skipped", f"NOTE  {core.LAST_SKIPPED} label{'' if core.LAST_SKIPPED == 1 else 's'} came after a caption in an "
                      "environment pdfmd does not know, so a reference to one outside this build prints ?? rather "
                      "than the number of the heading before it (--seed-labels draft counts them exactly)")
        if args.open and results[0][1]:
            core.open_file(getattr(results[0], "output", None) or output)
    failures = [result for result in results if not result[1]]
    for result in results:
        summary.collect(result)
        result_event("build", result, output_kind if not args.batch and convert_job is None else None)
        source, ok, error = result
        with chatter_scope(getattr(result, "chatter", CHATTER.get())), transcript.result_scope(args.batch, result):
            emit("result" if ok else "error", "run-result",
                 f"{'OK  ' if ok else 'FAIL'}  {core.display_path(source)}{core.built_name(result)}"
                 f"{core.time_label(result)}{core.engine_label(result)}")
            if verbose_output(args.verbose):
                for line in core.time_breakdown(result):
                    emit("verbose", None, line)
            if not ok and getattr(result, "not_text", False):
                emit("error", "input-not-text", error, file=sys.stderr, counted=False)
            elif not ok and error and (export is not None or getattr(result, "picture_export", False)):
                emit("error", "run-error", error, file=sys.stderr, counted=False)
            else:
                emit_outcome(error, ok, full_text=getattr(result, "diagnostics", None))
            if getattr(result, "record_path", None) and (verbose_output(args.verbose) or not ok):
                emit("verbose" if ok else "error", "run-record",
                     f"{'      full record: ' if not ok else 'RECORD  '}{core.under_home(result.record_path)}",
                     counted=False)
    if args.batch and args.bopen is not None:
        built = [Path(result.output) for result in results
                 if result[1] and getattr(result, "output", None) is not None and Path(result.output).is_file()]
        picked = [built[index] for index in core.bopen_indices(args.bopen, len(built))]
        for path in picked:
            core.open_file(path)
        if picked:
            emit("normal", None, f"OPENED  {len(picked)} of {len(built)} ({args.bopen}): " + ", ".join(path.name for path in picked[:6])
                  + (f", +{len(picked) - 6} more" if len(picked) > 6 else ""))
    if native_auto and not failures and visible("normal"):
        core.offer_native_upgrade()
    if not agent and not failures and visible("normal"):
        core.maybe_hint_setup()
    if failures:
        raise SystemExit(1)
    if any(getattr(result, "degraded_success", False) for result in results):
        raise SystemExit(core.load_package("pdfmd_profile.degraded").EXIT_CODE)
