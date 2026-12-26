"""Version 1 of the CLI build result.

The build sends facts through pdfmd_base.result_event. The core seam reads
config_options, first_pdfmd_option and format_from_output.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from contextlib import contextmanager, redirect_stdout
from pathlib import Path

from pdfmd_base import core
from pdfmd_base import RESULT_LISTENER, UsageError
from pdfmd_log import parse_mutes

PATH_FORMS = ("absolute", "home", "typed")

_NON_BUILD = (
    "api", "serve", "serve_new", "upgrade", "trust", "untrust", "trust_file", "trust_lua", "ascii_stdio", "view",
    "restore", "init_reference", "completion", "user_path", "add_to_path", "remove_from_path",
    "show_user_path", "cache_info", "clear_cache", "check_docx", "init", "check_dependencies",
    "extract_tables", "expand_tables", "expand_calc", "extract_inline_csv", "fix_tables", "last_build", "history",
    "history_diff", "history_restore", "init_backups", "history_to_file", "history_to_notes",
    "merge_history", "check_fonts", "edit", "init_vscode", "init_config", "presets", "kits",
    "which", "check_source", "doc", "setup", "install", "uninstall", "unpack", "split",
    "list_parts", "watch",
)
_WARNING = re.compile(r"^\s*(?:\[pdfmd\]\s*)?(?:WARN\b|\[WARNING\])\s*")


def _diagnostic_id(value, fallback=None):
    try:
        hash(value)
    except TypeError:
        return fallback
    ids = parse_mutes(value)
    return next(iter(ids)) if len(ids) == 1 else fallback


@contextmanager
def chatter_to_stderr():
    """Route Python chatter and inherited subprocess stdout to stderr during the build."""
    out, err = sys.stdout, sys.stderr
    try:
        out_fd, err_fd = out.fileno(), err.fileno()
    except (AttributeError, OSError, ValueError):
        out_fd = err_fd = None
    if out_fd is None or out_fd == err_fd:
        with redirect_stdout(err):
            yield
        return
    out.flush()
    saved = os.dup(out_fd)
    try:
        os.dup2(err_fd, out_fd)
        with redirect_stdout(err):
            yield
    finally:
        try:
            err.flush()
        finally:
            os.dup2(saved, out_fd)
            os.close(saved)


class Result:
    def __init__(self):
        self.started = time.monotonic()
        self.mode = "absolute"
        self.cli_mode = None
        self.requested_engine = None
        self.typed = {}
        self.outputs = {}
        self.found = {}
        self.defaults = {}
        self.warnings = {}
        self.notes = {}
        self.auto = {}
        self.routes = {}
        self.cache_hits = {}
        self.attachments = []
        self.build_seconds = None
        self.steps = []
        self.engine_candidates = []
        self.degraded = {}
        self.stale = {}
        self.missing_engines = {}
        self.failed_engines = []
        self.engine_messages = {}
        self.engine = None
        self.log = None
        self.error = None
        self.usage_message = None
        self.report = None
        self.inputs = None
        self.checked = None                          # the findings of --check: None on any other run
        self.finding_texts = {}

    def invocation(self, argv):
        self.cwd = Path.cwd()
        # Keep spelling lost when argparse turns e.g. ./out.html into a Path.
        for word in argv:
            word = word.split("=", 1)[1] if word.startswith(("--out=", "--output=")) else word
            word = word[2:] if word.startswith("-o") and len(word) > 2 else word
            if word and not word.startswith("-") and "\0" not in word:
                self.typed.setdefault(self.absolute(word), word)

    def absolute(self, path):
        return Path(os.path.abspath(self.cwd / path))

    def path(self, path):
        if path is None:
            return None
        if str(path).startswith(("http://", "https://")):
            return str(path)
        absolute = self.absolute(path)
        if self.mode == "typed":
            if absolute in self.typed:
                return self.typed[absolute]
            try:
                relative = os.path.relpath(absolute, self.cwd)
                if relative.startswith(os.pardir):       # the same folder under two names (a link, Windows' short RUNNER~1)?
                    real = os.path.relpath(os.path.realpath(absolute), os.path.realpath(self.cwd))
                    relative = relative if real.startswith(os.pardir) else real
                return relative
            except ValueError:  # another Windows drive
                pass
        if self.mode == "home":
            try:
                relative = absolute.relative_to(Path.home())
                return "~/" if not relative.parts else "~/" + relative.as_posix()
            except ValueError:
                pass
        return str(absolute)

    def arguments(self, args, parser):
        self.checked = [] if args.check else None
        self.cli_mode = args.json_paths
        self.requested_engine = args.engine or None
        # Early errors and stdin have no document layer.
        fallback = str(core.config_options().get("json-paths", "absolute")).strip().casefold()
        self.mode = self.cli_mode or (fallback if fallback in PATH_FORMS else "absolute")
        if args.dry_run and (not args.path or args.doctor or args.show_config or args.deep):
            parser.error("--dry-run --json needs a named build input")
        if args.excerpts is not None:
            parser.error("Put --json after the --excerpts action to request JSON from it.")
        if args.show_config or args.doctor:
            if len(args.path or []) > 1:
                flag = "--doctor" if args.doctor else "--show-config"
                parser.error(f"{flag} accepts one document or folder")
        else:
            if args.batch or (not args.report and len(args.path or []) > 1):
                parser.error("--json describes one build. Run each batch input separately or use --report to combine inputs.")
            if args.report and any(path.suffix.casefold() == ".pdf" for path in args.path or []):
                parser.error("--json with --report cannot take PDF inputs. Run PDF operations separately.")
        for name in _NON_BUILD:
            if getattr(args, name, None) != parser.get_default(name):
                parser.error(f"--json cannot be combined with --{name.replace('_', '-')}")
        if args.out is not None and str(args.out) == "-":
            parser.error("--json needs a file destination; -o - writes the document to stdout")

    def source(self, document, metadata):
        value = self.cli_mode
        if value is None:
            value = (core.first_pdfmd_option(document, metadata, "json-paths") if document is not None
                     else core.config_options().get("json-paths"))
        mode = "absolute" if value is None else str(value).strip().casefold()
        if mode not in PATH_FORMS:
            raise UsageError(f"json-paths: {value!r} must be absolute, home or typed")
        self.mode = mode

    def finding(self, problem, path, text):
        """One finding of --check. `text` is the console line that follows as a diagnostic: the record keeps the bare message."""
        from .explain import catalogue

        fix = catalogue().get(problem.code, (None, None))[1]
        self.checked.append((problem, path, fix))
        self.finding_texts[text] = problem.message
        if problem.severity == "error" and self.error is None:
            self.error = {"id": problem.code, "message": problem.message, "fix": None}      # a command there, a sentence here

    def check_strict(self, warnings):
        if self.error is None:
            self.error = {"id": "check-strict", "message": f"--strict: the check found {warnings} warning{'s' if warnings != 1 else ''}, "
                          "so it counts as failed", "fix": None}

    def diagnostic(self, level, ident, text, source, line):
        text = self.finding_texts.get(text, text)
        if level == "error" and self.error is None and (ident or text.startswith("ERROR")):
            self.error = {"id": ident or "build-failed", "message": text.strip(), "fix": None}
        elif level == "note":
            self.notes[_diagnostic_id(ident), text.strip()] = None
        elif level == "warning":
            message = _WARNING.sub("", text, count=1).strip()
            key = (_diagnostic_id(ident), message)
            if key not in self.warnings or self.warnings[key] == (None, None):
                self.warnings[key] = source, line

    def writer(self, text):
        from pdfmd_log.relayed import relayed_id
        for line in (text or "").splitlines():
            if not _WARNING.match(line):
                continue
            name = relayed_id(line)
            self.diagnostic("warning", name, line, None, None)
            if name is not None:
                self.degrade(name, _WARNING.sub("", line, count=1).strip())
            if line.startswith("WARN  diagram: ") and "the setting `diagram-timeout` is 0" not in line:
                self.degrade("diagram-failed", _WARNING.sub("", line, count=1))

    def degrade(self, ident, message):
        self.degraded[_diagnostic_id(ident, "unknown"), message] = None

    def font_substitution(self):
        if all(ident != "font-substituted" for ident, _ in self.degraded):
            self.degrade("font-substituted", "The build used a substitute font.")

    def stale_output(self, path, message):
        self.stale[path] = message

    def discovery(self, kind, value):
        self.found[kind, value] = None

    def default(self, name, value):
        self.defaults[name] = value

    def automatic(self, kind):
        self.auto[kind] = None

    def route(self, kind):
        self.routes[kind] = None

    def cache_hit(self, kind):
        self.cache_hits[kind] = self.cache_hits.get(kind, 0) + 1

    def attached(self, output, count, source_lines, extra_files, extra_bytes):
        self.attachments.append((output, count, source_lines, extra_files, extra_bytes))

    def candidates(self, engines):
        self.engine_candidates = list(engines)

    def requested_by_document(self, engine):
        if self.requested_engine is None:
            self.requested_engine = engine

    def engine_missing(self, name, earlier):
        self.missing_engines[name] = earlier

    def engine_failed(self, engine, message):
        self.engine_messages.setdefault(engine, message)

    def notice(self, folders):
        """What is worth a look in a build that made its output: another engine had to do it, and why the first one could not."""
        if not (self.engine and self.failed_engines):
            return None
        from .summary import summary
        first = self.failed_engines[0]
        reason = summary(self.engine_messages.get(first), folders)
        source, line = next((place for (ident, _), place in self.warnings.items() if ident == "tex-error-location"), (None, None))
        return {"id": "engine-fallback", "summary": f"Built with {self.engine}, because {first} failed" + (f": {reason}" if reason else "."),
                "source": self.path(source), "line": line}

    def use_engine(self, engine, failed):
        self.engine, self.failed_engines = engine, list(failed)

    def written(self, path, format_name=None):
        self.outputs[self.absolute(path)] = "markdown" if format_name == "assembled" else format_name

    def build(self, built, format_name):
        self.build_seconds = built.seconds
        self.steps = built.steps
        if built.engine and self.engine != built.engine:
            self.use_engine(built.engine, built.failed)
        path = built.output
        if path is not None and (built[1] or getattr(built, "wrote_output", False)) and Path(path).is_file():
            self.written(path, format_name)
        if not built[1] and built[2]:
            self.error = {"id": "build-failed", "message": str(built[2]).strip(), "fix": None}

    def preview(self, files, outputs, choices):
        self.inputs = files
        self.candidates(choices)
        for path, kind in outputs:
            self.written(path, kind)

    def output_entry(self, path, kind):
        try:
            size = path.stat().st_size if self.inputs is None else None
        except OSError:
            size = None
        return {"path": self.path(path), "format": kind or core.format_from_output(path) or path.suffix.lstrip("."),
                "bytes": size}

    def log_file(self, path):
        self.log = path

    def usage(self, message):
        self.usage_message = message

    def structured_report(self, report):
        self.report = report

    def event(self, event, *args):
        getattr(self, event)(*args)

    def record(self, status, detail=None):
        ok = status in (0, 3, None)
        fallbacks = []
        if ok and self.engine:
            fallbacks = [{"from": name, "to": self.engine, "why": "engine-missing"}
                         for name, earlier in self.missing_engines.items() if self.engine not in earlier]
            fallbacks += [{"from": name, "to": self.engine, "why": "engine-failed"} for name in self.failed_engines]
            for item in fallbacks:
                self.degrade("engine-fallback", f"{item['to']} used after {item['from']} ({item['why']}).")
        if not ok:
            self.degraded.clear()
            if status != 2:
                for path, message in self.stale.items():
                    self.written(path)
                    self.degrade("stale-output", message)
        identified = {message for (ident, message), location in self.warnings.items()
                      if ident is not None or location != (None, None)}
        warnings = [{"id": ident, "message": message, "source": self.path(source), "line": line}
                    for (ident, message), (source, line) in self.warnings.items()
                    if ident is not None or source is not None or line is not None or message not in identified]
        error = None
        if status == 2:
            error = {"id": "usage-error", "message": self.usage_message, "fix": "pdfmd --help"}
            if self.error is not None and self.error["message"].removeprefix("ERROR  ") == self.usage_message:
                error["id"] = self.error["id"] or error["id"]
        elif not ok:
            error = (self.error if detail is None else None) or {
                "id": "build-failed", "message": detail or "pdfmd could not finish the build.", "fix": None}
        folders = {folder for path in self.typed for folder in (path.parent, Path(os.path.realpath(path.parent)))}
        if error:
            from .summary import summary
            error = {**error, "id": _diagnostic_id(error["id"], "build-failed"), "summary": summary(error["message"], folders, self.stale)}
        engine = {"requested": self.requested_engine, "used": self.engine}
        preview = {}
        if self.checked is not None:
            preview["findings"] = [{"code": problem.code, "level": problem.severity, "file": self.path(path),
                                    "line": problem.line or None, "message": problem.message, "fix": fix}
                                   for problem, path, fix in self.checked]
        if self.inputs is not None:
            preview.update({"dry_run": True, "inputs": [self.path(path) for path in self.inputs]})
            engine["chosen"] = next(iter(self.engine_candidates), None)
        return {
            **preview,
            "api": 1,
            "status": "degraded" if self.degraded else "ok" if ok else "failed",
            "paths": self.mode,
            "outputs": [self.output_entry(path, kind) for path, kind in self.outputs.items()],
            "stale_outputs": [self.path(path) for path in self.stale] if not ok and status != 2 else [],
            "exit_code": status if isinstance(status, int) else 0 if status is None else 1,
            "routes": list(self.routes),
            "engine_candidates": self.engine_candidates,
            "engine": engine,
            "fallbacks": fallbacks,
            "found": [{"kind": kind, "count": value} if kind == "parts" else {"kind": kind, "path": self.path(value)}
                      for kind, value in self.found],
            "defaults": [{"name": name, "value": self.path(value) if isinstance(value, Path) else value}
                         for name, value in self.defaults.items()],
            "warnings": warnings,
            "notes": [{"id": ident, "text": text} for ident, text in self.notes],
            "auto": list(self.auto),
            "cache_hits": self.cache_hits,
            "attachments": [
                {"path": self.path(path), "count": count, "source_lines": lines,
                 "extra_files": extras, "extra_bytes": size}
                for path, count, lines, extras, size in self.attachments
            ],
            "degraded": [{"id": ident, "message": message} for ident, message in self.degraded],
            "error": error,
            "notice": self.notice(folders) if ok else None,
            "timings": {
                "total_s": round(time.monotonic() - self.started, 3),
                "build_s": self.build_seconds,
                "steps": [{"name": name, "depth": depth, "seconds": seconds} for name, depth, seconds in self.steps],
            },
            "record": None if status == 2 else self.path(self.log),
        }


def as_json(payload):
    print(json.dumps(payload, default=str))


def run(build, argv, write=as_json):
    """Write the one stdout object after the command and its diagnostics finish. `write`: who writes it, when it is not the JSON."""
    result = Result()
    token = RESULT_LISTENER.set(result.event)
    status, detail = 0, None
    try:
        with chatter_to_stderr():
            result.invocation(argv)
            build()
    except UsageError as error:
        status = 2
        result.usage(str(error))
        print(error, file=sys.stderr)
        raise SystemExit(status) from None
    except SystemExit as error:
        status = error.code
        if status == 1 and result.usage_message is not None:
            status = 2
            raise SystemExit(status) from None
        if status == 2 and result.usage_message is None:
            result.usage("The conversion tool rejected the command-line arguments.")
            print(result.usage_message, file=sys.stderr)
        detail = status if isinstance(status, str) else None
        raise
    except KeyboardInterrupt:
        status, detail = 130, "Interrupted"
        raise
    except Exception as error:
        status, detail = 1, str(error)
        raise
    finally:
        RESULT_LISTENER.reset(token)
        payload = result.report if status in (0, 1, None) and result.report is not None else result.record(status, detail)
        write(payload)
