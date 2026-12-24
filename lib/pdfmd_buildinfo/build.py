"""How long a build took and the record it leaves: the build's timer (`begin_timer`, `resolve_build_time`, `attach_time`,
`time_breakdown`), and the record of a build (`BuildRecorder` with what it listens to, `build_log_mode_word`,
`resolve_build_log`, `build_record_folders`, `record_module`), and `--last-build` (`last_build_command`).

Moved out of `pdfmd.py` unchanged (v3.33.23, SPLIT.md), with `BUILD_LOG_KEEP` and `BUILD_LOG_KILOBYTES`. `core` is the `pdfmd` module,
bound when the module is first loaded (a stand-in in `pdfmd.py` loads it on the first call; the first binding wins); the pdfmd names
the code uses (`AutoLog`, `BUILD`, `BUILD_LOG_CLI`, `BUILD_TIME_CLI`, `LOCAL_CACHE_DIRNAME`, `PDFMD_VERSION`, `TIME_FORMAT_CLI`,
`cache_location`, `cache_root`, `config_options`, `display_path`, `engine_label`, `engine_version_line`, `find_markdown`,
`first_pdfmd_option`, `option_flag`, `option_flag_number`, `pandoc_version`, `prepare_cache_root`, `record_note`, `safe_stem`,
`timing_module` and `which`) are read as `core.X` when it runs. `BUILD_LOG_CLI`, `BUILD_TIME_CLI` and `TIME_FORMAT_CLI` are rebound by
`main`, so they stay in `pdfmd.py`; `timed`, which definitions there apply as a decorator when the file is loaded, is in
`pdfmd_base` (v3.33.209), which `pdfmd.py` imports at start, and `timing_module`, which `pdfmd.py` calls itself, stays. `core.cache_root`, `core.config_options`, `core.pandoc_version` and
`core.which` are patched by tests as `pdfmd.X`. `pdfmd.py` starts a record as `load_package("pdfmd_buildinfo.build").BuildRecorder.start(...)`:
a class attribute, which a stand-in (a function) does not have.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shlex
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from pdfmd_base import core
from pdfmd_base import result_event
from pdfmd_log import emit


def begin_timer() -> None:
    """Start the clock of the build that is about to run."""
    timing = core.timing_module()
    core.BUILD["timer"] = timing.Timer() if timing else None


def resolve_build_time(md_path: Path, metadata_files: list[Path]) -> tuple[bool, str]:
    """(whether the closing line shows the time, its style): the command line, else the document's `pdfmd-options`
    (`build-time`, `time-format`), its metadata files', the config file's, else on and `auto`."""
    show = core.BUILD_TIME_CLI
    if show is None and os.environ.get("PDFMD_BUILD_TIME") in ("0", "1"):
        show = os.environ["PDFMD_BUILD_TIME"] == "1"
    style = core.TIME_FORMAT_CLI or os.environ.get("PDFMD_TIME_FORMAT") or ""

    def option(key: str):
        return core.first_pdfmd_option(md_path, metadata_files, key)

    if show is None:
        show = core.option_flag(option("build-time"))
        show = True if show is None else show
    if not style:
        style = str(option("time-format") or "auto").strip()
    timing = core.timing_module()
    problem = timing.check_style(style) if timing else None
    if problem:
        emit("warning", "build-log-invalid", f"WARN  {core.display_path(md_path)}: {problem}; using auto", file=sys.stderr)
        style = "auto"
    return show, style


def attach_time(built: "core.Built", md_path: Path, metadata_files: list[Path]) -> "core.Built":
    """Put the build's time, as it is to be written, and its steps on ``built``."""
    timer, timing = core.BUILD.get("timer"), core.timing_module()
    if timer is None or timing is None:
        return built
    show, style = resolve_build_time(md_path, metadata_files)
    built.seconds = timer.elapsed()
    built.time_text = timing.format_duration(built.seconds, style) if show else ""
    built.time_style = style
    built.steps = [(step.name, step.depth, step.seconds) for step in timer.steps]
    return built


def time_breakdown(result) -> list[str]:
    """The TIME lines of --verbose: the whole build, then every step, a step inside another indented, and what no step
    covers (finding the files and settings, the pre-passes, Pandoc's own work for formats with no engine)."""
    timing = core.timing_module()
    seconds = getattr(result, "seconds", None)
    if timing is None or seconds is None:
        return []
    style = getattr(result, "time_style", "auto")
    steps = getattr(result, "steps", [])
    lines = [f"TIME  {core.display_path(result[0])}  {timing.format_duration(seconds, style)}"]
    lines += [f"TIME  {'  ' * (depth + 1)}{name}  {timing.format_duration(took, style)}" for name, depth, took in steps]
    covered = sum(took for _, depth, took in steps if depth == 0)
    if steps and seconds - covered > 0:
        lines.append(f"TIME    the rest (files, settings, pre-passes)  {timing.format_duration(seconds - covered, style)}")
    return lines


BUILD_LOG_KEEP = 5            # defaults of the two numbers; both are settings
BUILD_LOG_KILOBYTES = 512


def record_module():
    """pdfmd_buildinfo.record, or None in a lone pdfmd.py."""
    try:
        from pdfmd_buildinfo import record
        return record
    except ImportError:
        return None


def record_tex(text: str) -> None:
    """Record the engine banner and the dates and versions LaTeX reported loading."""
    lines = core.BUILD["record"]
    if lines is None:
        return
    year = re.search(r"(?m)^\s*This is [^\n]*\bTeX Live (\d{4})\b", text)
    details = [f"TeX Live year: {year[1]}"] if year else []
    for match in re.finditer(r"(?m)^(?:Package: ([^\s]+)|File: ([^\s]+)\.sty)\s+"
                             r"(\d{4}[/-]\d{2}[/-]\d{2})(?:[ \t]+(v\d[^\s]*))?", text):
        name, file, date, version = match.groups()
        details.append(" ".join(filter(None, ("LaTeX package:", name or file, date, version))))
    known = set(lines)
    core.record_note("\n".join(row for row in dict.fromkeys(details) if row not in known))


def tex_log_state(path: Path) -> tuple[int, int, int] | None:
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns
    except OSError:
        return None


def record_tex_log(path: Path, previous=None) -> None:
    state = tex_log_state(path)
    if state is not None and state != previous:
        data = core.read_text_or_none(path)
        if data:
            record_tex(data)


def recorded_pandoc_tex(run, command: list[str], target: Path, engine: str):
    """Keep Pandoc's engine log in scratch until the build record has read it."""
    if core.BUILD["record"] is None or engine not in {"lualatex", "xelatex", "pdflatex", "latexmk", "tectonic"}:
        return run(command, target)
    from pdfmd_config.pandoc_defaults import option_values

    output_options = {"-output-directory", "--output-directory", "-outdir", "--outdir"}
    if engine == "tectonic":
        output_options.add("-o")
    engine_options = option_values(command, "--pdf-engine-opt")
    if (any(option.partition("=")[0] in output_options for option in engine_options)
            or option_values(command, "--defaults", "-d")):
        result = run(command, target)
        record_tex((result.stdout or "") + "\n" + (result.stderr or ""))
        return result
    try:
        scratch = TemporaryDirectory(prefix="pdfmd-tex-record-")
    except OSError:
        return run(command, target)
    with scratch as folder:
        option = "--outdir=" if engine == "tectonic" else "-output-directory="
        options = [f"--pdf-engine-opt={option}{Path(folder).as_posix()}"]
        if engine == "tectonic":
            options.append("--pdf-engine-opt=--keep-logs")
        result = run([*command, *options], target)
        for log in sorted(Path(folder).glob("*.log")):
            record_tex_log(log)
        record_tex((result.stdout or "") + "\n" + (result.stderr or ""))
        return result


class _RecordTee:
    """A text stream that passes everything on and keeps each line, in order, in the record."""

    def __init__(self, stream, lines: list[str]):
        self._stream, self._lines, self._partial = stream, lines, ""

    def write(self, text):
        self._partial += text
        *complete, self._partial = self._partial.split("\n")
        self._lines.extend(complete)
        return self._stream.write(text)

    def finish(self) -> None:
        if self._partial:
            self._lines.append(self._partial)
            self._partial = ""

    def __getattr__(self, name):
        return getattr(self._stream, name)


def build_log_mode_word(value) -> str | None:
    if isinstance(value, bool):
        return "on" if value else "off"
    text = str(value).strip().casefold() if value is not None else ""
    return {"on": "on", "true": "on", "yes": "on", "off": "off", "false": "off", "no": "off", "failed": "failed"}.get(text)


def resolve_build_log(md_path: Path, metadata_files: list[Path]) -> tuple[str, int, int]:
    """(on | failed | off, how many records to keep, the size cap in KB): the command line, else the document's
    `pdfmd-options` (`build-log`, `build-log-keep`, `build-log-max-size`), its metadata files', the config's, else on, 5, 512."""
    def option(key: str):
        if md_path.suffix.lower() in (".md", ".markdown", ".qmd"):
            return core.first_pdfmd_option(md_path, metadata_files, key)
        return core.config_options().get(key)

    mode = build_log_mode_word(core.BUILD_LOG_CLI or os.environ.get("PDFMD_BUILD_LOG")) or build_log_mode_word(option("build-log")) or "on"
    from pdfmd_config.limits import LimitValueError, resolve

    def retention(value):
        count = core.option_flag_number(value)
        return int(count) if count and 1 <= count < float("inf") else BUILD_LOG_KEEP

    keep = resolve(md_path, metadata_files, "build-log-keep", BUILD_LOG_KEEP, retention,
                   include_metadata=md_path.suffix.lower() in (".md", ".markdown", ".qmd"))
    def record_size(value):
        number = core.option_flag_number(value)
        if number is None:
            return BUILD_LOG_KILOBYTES
        if number < 1:
            raise LimitValueError("must be at least 1 KiB")
        return int(number)

    kilobytes = resolve(md_path, metadata_files, "build-log-max-size", BUILD_LOG_KILOBYTES, record_size,
                        include_metadata=md_path.suffix.lower() in (".md", ".markdown", ".qmd"))
    return mode, keep, kilobytes


def build_record_folders(md_path: Path, metadata_files: list[Path] | None = None) -> list[Path]:
    """Where ``md_path``'s records are kept: [the folder its cache location names]; for a look-up, both places."""
    resolved = md_path.resolve()
    stem = core.safe_stem(md_path.stem)
    # These records travel with the document. Use the whole filename and a prefix outside the old safe-stem alphabet.
    filename = hashlib.sha1(os.fsencode(os.path.normcase(resolved.name))).hexdigest()
    document = resolved.parent / core.LOCAL_CACHE_DIRNAME / "builds" / f"@{filename}"
    record_cache = core.load_package("pdfmd_profile").record_cache_root()
    machine = record_cache / "builds" / f"{stem}-{hashlib.sha1(str(resolved).encode('utf-8')).hexdigest()[:8]}"
    if metadata_files is None:
        return [machine, document]
    try:
        where = core.cache_location(md_path, metadata_files)
    except (SystemExit, OSError):
        where = "global"
    return [document if where == "document" else machine]


def written_outputs(files: list[Path], folders=()) -> dict[Path, frozenset[str]]:
    """Those of ``files`` that a retained build record says pdfmd wrote, unchanged since, with the keys of what each was made from.
    The records looked at are the cache's and those kept beside the files, in the current folder and in ``folders``."""
    record = record_module()
    if record is None or not files:
        return {}
    places = {Path.cwd(), *folders, *(file.parent for file in files)}
    return record.output_sources(files, {core.cache_root() / "builds",
                                         *(folder / core.LOCAL_CACHE_DIRNAME / "builds" for folder in places)})


def without_copies(files: list[Path], written: dict[Path, frozenset[str]], candidates: list[Path]) -> list[Path]:
    """``files`` without the outputs (``written``, see `written_outputs`) made from one of ``candidates``, which would be built
    twice or instead of their source. An output whose source is elsewhere is a document like any other."""
    record = record_module()
    if record is None or not written:
        return files
    keys = {file: record.output_key(file) for file in candidates}
    kept = [file for file in files if not any(key in written.get(file, ()) for other, key in keys.items() if other != file)]
    return kept or files


def document_records(md_path: Path):
    """Records for this source, including matching entries from the old shared local folder."""
    record = record_module()
    if record is None:
        return
    for folder in build_record_folders(md_path):
        yield from record.records(folder)
    resolved = md_path.resolve()
    legacy = resolved.parent / core.LOCAL_CACHE_DIRNAME / "builds" / core.safe_stem(md_path.stem)
    for path in record.records(legacy):
        source = record.header_rows(path).get("document")
        if source and Path(Path(source).name) == Path(resolved.name):
            yield path


class BuildRecorder:
    """The record of one build: it listens to the console from the start, and writes the file when the build ends."""

    def __init__(self, md_path: Path, metadata_files: list[Path], mode: str, keep: int, kilobytes: int):
        self.md_path, self.metadata_files, self.mode, self.keep, self.kilobytes = md_path, metadata_files, mode, keep, kilobytes
        self.lines: list[str] = []
        self.written: list[Path] = []
        self.active = True
        self.started = datetime.now()
        self.out, self.err = sys.stdout, sys.stderr
        self.tees = (_RecordTee(self.out, self.lines), _RecordTee(self.err, self.lines))
        sys.stdout, sys.stderr = self.tees
        core.BUILD["record"] = self.lines
        for path in metadata_files:             # main announces these after the build, when the record is closed
            core.record_note(core.AutoLog.file_line("YAML", path))

    @classmethod
    def start(cls, md_path: Path, metadata_files: list[Path]) -> "BuildRecorder | None":
        """The recorder, or None when the record is off or cannot be made: a record never fails a build."""
        try:
            if record_module() is None:
                return None
            mode, keep, kilobytes = resolve_build_log(md_path, metadata_files)
            return None if mode == "off" else cls(md_path, metadata_files, mode, keep, kilobytes)
        except Exception:
            return None

    def stop(self) -> None:
        self.active = False
        for tee in self.tees:
            tee.finish()
        if sys.stdout is self.tees[0]:
            sys.stdout = self.out
        if sys.stderr is self.tees[1]:
            sys.stderr = self.err
        core.BUILD["record"] = None

    def header(self, built, failure: str) -> list[str]:
        ok = built is not None and bool(built[1])
        command = os.environ.get("PDFMD_COMMAND_LINE") or shlex.join(sys.argv[1:])
        pandoc = ".".join(str(part) for part in core.pandoc_version()) if core.which("pandoc") else "not found"
        engines = [name for name in [*core.BUILD["tried"], *(built.failed if built is not None else []),
                                     (built.engine if built is not None else "") or ""] if name]
        rows = [("pdfmd", f"{core.PDFMD_VERSION}   python {platform.python_version()}   {platform.platform()}"),
                ("when", f"{self.started:%Y-%m-%d %H:%M:%S}"),
                ("document", str(self.md_path.resolve())),
                ("folder", str(Path.cwd())),
                ("command", f"pdfmd {command}"),
                ("pandoc", pandoc),
                ("engines", ", ".join(f"{name}: {core.engine_version_line(name) or 'no version'}" for name in dict.fromkeys(engines)) or "none")]
        took = getattr(built, "seconds", None) if built is not None else None
        timing = core.timing_module()
        spent = f"  in {timing.format_duration(took)}" if took is not None and timing else ""
        by = core.engine_label(built).strip() if built is not None else ""
        rows.append(("result", ("ok" if ok else "FAILED") + spent + (f"  {by}" if by else "")))
        if built is not None and getattr(built, "output", None):
            rows.append(("output", str(built.output)))
        if failure:
            rows.append(("reason", failure))
        return ["pdfmd build record", *(f"{name + ':':<10} {value}" for name, value in rows)]

    def finish(self, built=None, failure: str = "", *, wrote_output: bool = False) -> Path | None:
        """Stop listening and write the record (a failed build always; a good one unless build-log is `failed`). The path."""
        if not self.active:
            return None
        self.stop()
        ok = built is not None and bool(built[1])
        if ok and self.mode == "failed":
            return None
        try:
            record = record_module()
            destinations = list(self.written)
            if (ok or wrote_output) and (destination := getattr(built, "output", None)):
                destinations.insert(0, Path(destination))
            written = []
            for output in dict.fromkeys(path.resolve() for path in destinations):
                if fingerprint := record.output_fingerprint(output):
                    written.append(f"written:   {record.output_key(output)} {fingerprint}")
            header = self.header(built, failure)
            if written:           # what the output was made from: the document, the parts, the other files of a report
                sources = dict.fromkeys(record.output_key(Path(path)) for path in [self.md_path, *core.BUILD["sources"]])
                written += [f"source:    {key}" for key in sources]
            header[1:1] = written
            steps = time_breakdown(built) if built is not None else []
            answer = built[2].strip() if built is not None and len(built) > 2 and isinstance(built[2], str) else ""
            text = "\n".join([*header, "", *steps, "",
                              "----- what pdfmd printed, and what it ran -----", *self.lines, "",
                              *(["----- what the build answered (the last 3000 characters of Pandoc's messages) -----", answer, ""]
                                if answer else [])])
            try:
                cache, folder, check_path = record.cache_destination(self.build_folder())
                core.prepare_cache_root(cache, check_path=check_path)
                where = record.write(folder, text, ok, self.keep, self.kilobytes * 1024, check_path=check_path)
            except ValueError as error:
                emit("warning", "build-log-cache-path",
                     f"WARN  build log refused: {error}. Choose another --cache-location or fix the cache links.",
                     file=sys.stderr, source=self.md_path)
                return None
            result_event("log_file", where)
            return where
        except Exception:
            return None

    def build_folder(self) -> Path:
        return build_record_folders(self.md_path, self.metadata_files)[0]


@contextmanager
def build_record(document: Path, metadata_files: list[Path]):
    """Keep a record through the route's success, returned failure or exception."""
    recorder = BuildRecorder.start(document, metadata_files)
    try:
        yield recorder
    except BaseException as error:
        where = recorder.finish(None, core.failure_text(error)) if recorder else None
        if where:
            emit("error", "last-build-location", f"      full record: {core.under_home(where)}", file=sys.stderr, counted=False)
        raise
    finally:
        if recorder and recorder.active:
            recorder.stop()


def last_build_command(args) -> int:
    """`pdfmd --last-build FILE [--failed]`: the newest record of FILE."""
    record = record_module()
    if record is None:
        emit("error", "last-build-package", "ERROR  --last-build needs the pdfmd_buildinfo package (a full install of pdfmd-cli).", file=sys.stderr)
        return 1
    status = 0
    targets = args.path or [Path.cwd()]
    for target in targets:
        try:
            document = core.find_markdown(target)
        except FileNotFoundError as error:
            raise SystemExit(f"ERROR  {error}")
        found = record.newest_record(document_records(document), failed=args.failed)
        if found is None:
            print(f"{core.display_path(document)}: no record of a {'failed ' if args.failed else ''}build "
                  "(build-log is off, or it was never built here)", file=sys.stderr)
            status = 1
            continue
        if len(targets) > 1:
            print(f"==> {core.display_path(found)} <==")
        sys.stdout.write(found.read_text(encoding="utf-8", errors="replace"))
    return status
