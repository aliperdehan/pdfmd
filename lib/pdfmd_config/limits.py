"""Document limit policy. The core seam supplies config layers, option flags, CLI
state and display paths. Each consumer parses its own numbers and unlimited value.
"""
from __future__ import annotations

import argparse
import math
import os
import shlex
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from pdfmd_base import UsageError, core, spelling
from pdfmd_log import emit

LIMITS = (
    "backup.keep", "backup.pdfs", "build-log-keep", "build-log-max-size", "bundle-max-mb",
    "diagram-timeout", "embed-depth", "embed-max-bytes", "embed-max-total-bytes", "header-max-kib",
    "max-asset-mb", "max-output-mb",
    "pandoc-memory", "shrink-timeout", "soffice-timeout", "wikilink-embed-depth",
)
TOOL_PATHS = "tool-paths"
PERMISSIONS = (*LIMITS, TOOL_PATHS)
PREFIX = "allow-document-"
RETAINED_METADATA_CAP = "retained-global-metadata-max-bytes"
RETAINED_METADATA_DEFAULT = 1048576
USER_ONLY = ("outside-project-bibliography", "tex-safe-cache-dir", "project-template-symlink",
             "engine-error-scan-kib", "office-profile-fallback", RETAINED_METADATA_CAP)
MISSING = object()
_REPORTED: ContextVar[set | None] = ContextVar("document_limit_warnings", default=None)
_HINT_DIRECTORY = "PDFMD_COMMAND_HINT_DIRECTORY"
_READ_SCOPE: ContextVar[dict | None] = ContextVar("auxiliary_read_caps", default=None)
_READ_DOCUMENT: ContextVar[tuple | None] = ContextVar("auxiliary_read_document", default=None)
_DEFAULTS_PARSE: ContextVar[dict | None] = ContextVar("pandoc_defaults_parse", default=None)

# Optional reads by pdfmd. The command line or existing folder trust can raise these caps.
READ_CAPS = {
    "pandoc-defaults-attribution": (64, 1048576),
    "rst-defaults": (64, 8388608),
    "eisvogel-template": (None, 8388608),
    "kit-style": (None, 1048576),
    "wikilink-heading": (64, 1048576),
    "obsidian-vault": (64, 1048576),
    "table-box": (None, 16777216),
    "embed-total": (None, 67108864),
}
READ_CAP_UNITS = ("files", "bytes")


def _read_cap_name(prefix, unit):
    return "embed-max-total-bytes" if (prefix, unit) == ("embed-total", "bytes") else f"{prefix}-max-{unit}"


READ_CAP_DEFAULTS = {
    _read_cap_name(prefix, unit): value
    for prefix, values in READ_CAPS.items()
    for unit, value in zip(READ_CAP_UNITS, values)
    if value is not None
}

# subprocess.communicate can pass the timeout in signed milliseconds to poll.
_WAIT_SECONDS = (2**31 - 1) / 1000
_MIB = 1024 * 1024
_NUMERIC_RANGES = {
    "bundle-max-mb": (0, sys.maxsize // _MIB, "the maximum byte count fits in a platform-sized integer"),
    "image-dpi": (0, 2400, "the maximum scan resolution is 2400 dpi"),
    "shrink-timeout": (-sys.float_info.max, _WAIT_SECONDS, "the process wait ceiling is 2147483.647 seconds"),
    "soffice-timeout": (-sys.float_info.max, _WAIT_SECONDS, "the process wait ceiling is 2147483.647 seconds"),
}


class LimitValueError(ValueError):
    """A limit reader's explanation for ignoring a value outside its range."""


def number_parser(name):
    """Return the shared numeric reader for a bounded size, resolution or timeout."""
    minimum, ceiling, reason = _NUMERIC_RANGES[name]

    def parse(value):
        number = core.option_flag_number(value)
        if number is None:
            raise LimitValueError("must be a finite number")
        if not math.isfinite(number):
            raise OverflowError
        if number < minimum or (minimum == 0 and number == 0):
            raise LimitValueError("must be a number above 0")
        if number > ceiling:
            raise LimitValueError(f"must be at most {ceiling} ({reason})")
        return number

    return parse


def permission(name: str) -> str:
    return PREFIX + name.replace(".", "-")


def budget_number(text: str | float) -> float:
    number = float(text)
    if not math.isfinite(number * 1048576):
        raise OverflowError
    return number


def cli_budget(text: str) -> float:
    try:
        return budget_number(text)
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError("expected a finite size in MB that can be converted to bytes") from None


def cli_names(text: str) -> tuple[str, ...]:
    names = tuple(word.strip() for word in text.split(","))
    unknown = [name for name in names if name not in PERMISSIONS]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown document limit {unknown[0]!r}; choose from {', '.join(PERMISSIONS)}")
    return names


@contextmanager
def scope():
    """Share diagnostics, read budgets and defaults parsing within a command."""
    token = _REPORTED.set(set()) if _REPORTED.get() is None else None
    reads = _READ_SCOPE.set({}) if _READ_SCOPE.get() is None else None
    defaults = _DEFAULTS_PARSE.set({}) if reads is not None else None
    try:
        yield
    finally:
        if defaults is not None:
            _DEFAULTS_PARSE.reset(defaults)
        if reads is not None:
            _READ_SCOPE.reset(reads)
        if token is not None:
            _REPORTED.reset(token)


def _first_report(path: Path | None, kind: str, name: str) -> bool:
    reports = _REPORTED.get()
    if reports is None:
        return True
    key = (path.resolve() if path is not None else None, kind, name)
    if key in reports:
        return False
    reports.add(key)
    return True


@contextmanager
def shared_command_hints():
    """Let batch workers and writer subprocesses share a command's one-time hints."""
    if os.environ.get(_HINT_DIRECTORY):
        yield
        return
    with tempfile.TemporaryDirectory(prefix="pdfmd-hints-") as directory:
        os.environ[_HINT_DIRECTORY] = directory
        try:
            yield
        finally:
            del os.environ[_HINT_DIRECTORY]


def first_command_hint(name: str) -> bool:
    directory = os.environ.get(_HINT_DIRECTORY)
    if directory:
        try:
            (Path(directory) / name).touch(exist_ok=False)
        except FileExistsError:
            return False
        except OSError:
            pass
        else:
            return True
    return _first_report(Path.cwd(), "command-hint", name)


def without_destinations(path: Path, options: dict) -> dict:
    from .destinations import SETTINGS

    keys = sorted(key for key in options if isinstance(key, str) and key.replace("_", "-") in SETTINGS)
    if not keys:
        return options
    if _first_report(path, "install-dir", ""):
        emit("warning", "install-dir-untrusted-source",
             f"WARN  {core.display_path(path)}: ignoring {', '.join(keys)}. Set install folders in the user "
             "or per-install config, the environment or on the command line.", file=sys.stderr, source=path)
    return {key: value for key, value in options.items() if key not in keys}


def project_options(path: Path, options: dict) -> dict:
    options = without_destinations(path, options)
    if "flavour-presets" in options:
        if _first_report(path, "user-option", "flavour-presets"):
            emit("warning", "flavour-preset-scope",
                 f"WARN  {core.display_path(path)}: flavour-presets may only be defined at the top level of the user config",
                 file=sys.stderr, source=path)
        options = {key: value for key, value in options.items() if key != "flavour-presets"}
    denied = [key for key in options if isinstance(key, str)
              and key.replace("_", "-").startswith(PREFIX)]
    user_only = [key for key in USER_ONLY if key in options]
    if user_only:
        settings = ", ".join(user_only)
        if _first_report(path, "user-option", settings):
            emit("warning", "document-user-setting",
                 f"WARN  {core.display_path(path)}: {settings} ignored here. Set it under options in the user config.",
                 file=sys.stderr, source=path)
    if not denied:
        return {key: value for key, value in options.items() if key not in user_only} if user_only else options
    keys = ", ".join(sorted(denied))
    if _first_report(path, "permission", keys):
        emit("warning", "document-limit-permission",
             f"WARN  {core.display_path(path)}: {keys} cannot grant permission here; "
             "use the user config or --allow-document-limits for this run", file=sys.stderr, source=path)
    return {key: value for key, value in options.items() if key not in denied and key not in user_only}


def option_value(options: dict, name: str):
    for part in name.split("."):
        if not isinstance(options, dict):
            return MISSING
        options = next((options[key] for key in spelling.spellings(part) if key in options), MISSING)
    return options


def _in_folder(path: Path, folder: Path) -> bool:
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except (OSError, RuntimeError):
        return False


def user_option(name: str, default=None):
    from . import global_config_layers

    user = next((data.get("options") for kind, _, data in global_config_layers() if kind == "user"), {})
    value = option_value(user, name)
    return default if value is MISSING else value


def granted(name: str) -> bool:
    return (any(name in group for group in core.ALLOW_DOCUMENT_LIMITS_CLI)
            or core.option_flag(user_option(permission(name))) is True)



def trusted_roots(document: Path):
    from .trust import FOLDERS, trusted_folder_entries

    return [folder for folder, store in trusted_folder_entries()
            if store.name == FOLDERS and _in_folder(document, folder)]


def trusted_source(path: Path, roots) -> bool:
    return any(_in_folder(path, root) for root in roots)


def permission_advice(document: Path, source: Path, name: str, *, setting: str = "",
                      once_only: bool = False, preserve_command: bool = False) -> str:
    quote = subprocess.list2cmdline if os.name == "nt" else shlex.join
    original = os.environ.get("PDFMD_COMMAND_LINE") if preserve_command else None
    try:
        arguments = shlex.split(original) if original else [str(document.resolve())]
    except ValueError:
        arguments = [str(document.resolve())]
    once = quote(["pdfmd", "--allow-document-limits", name, *arguments])
    if once_only:
        return f"Allow this time with `{once}`."
    return (f"Allow this time with `{once}`, {setting}set {permission(name)} in the user config, "
            f"or use {trust_advice(document, source)}.")


def trust_advice(document: Path, source: Path) -> str:
    quote = subprocess.list2cmdline if os.name == "nt" else shlex.join
    folder = source.resolve().parent
    if folder.name == ".pdfmd":
        folder = folder.parent
    try:
        common = os.path.commonpath([document.resolve().parent, folder])
    except ValueError:       # different Windows drives
        return "`pdfmd --trust DIR` once the document and its metadata share a folder, review before trusting it"
    return f"`{quote(['pdfmd', '--trust', common])}` (narrowest shared folder; review before trusting)"


def timeout_rank(seconds):
    """A negative timeout removes the limit; zero can be the strictest value."""
    return float("inf") if seconds < 0 else seconds


def checked_number(path, given, name, default, parse, *, check_number=True):
    try:
        if check_number and isinstance(given, (int, float, str)):
            try:
                number = float(given)
            except ValueError:
                pass  # Units and words are interpreted by the individual reader.
            else:
                if not math.isfinite(number):
                    raise OverflowError
        return parse(given)
    except (OverflowError, LimitValueError) as error:
        path = path or core.config_path() or Path.cwd()
        reason = str(error) if isinstance(error, LimitValueError) else "must be finite and in range"
        if _first_report(path, "invalid", name):
            emit("warning", "document-limit-invalid",
                 f"WARN  {core.display_path(path)}: {name} {reason}; "
                 f"ignoring it (default: {default if default is not None else 'unset'})",
                 file=sys.stderr, source=path)
        return MISSING

def first_number(layers, name, default, parse):
    """Read the first valid value with ordinary layer precedence."""
    for _, path, options, _ in layers:
        given = option_value(options, name)
        if given is not MISSING:
            value = checked_number(path, given, name, default, parse)
            if value is not MISSING:
                return value
    return default


def resolve(document: Path, metadata, name: str, default, parse, *, rank=lambda value: value,
            cli=MISSING, include_metadata=True, value=option_value, extra=(), check_number=True, allow_raise=True,
            layers=None, smallest_global=False, global_alternative=None, selected_source=None):
    """Apply the user ceiling, then any tighter project layers.

    A permitted request uses normal precedence. Unpermitted layers may only
    tighten that result. The parser distinguishes an explicit unlimited value
    from the absence of a setting. Rank puts unlimited above any finite cap.
    A reader that checks and reports its own numeric failures may return MISSING.
    When requested, record the source of the tighter global value and the
    result the largest configured global value would allow.
    A selected_source list receives the winning settings path, if any.
    """
    from . import ISOLATED, option_layers

    def checked(path, given):
        return checked_number(path or core.config_path() or document, given, name, default, parse,
                              check_number=check_number)

    def global_values():
        first_error = None
        found = False
        for _, path, options, global_layer in layers:
            if not global_layer or (given := value(options, name)) is MISSING:
                continue
            try:
                candidate = checked(path, given)
            except UsageError as error:
                if not smallest_global:
                    raise
                if first_error is None:
                    first_error = error
                continue
            if candidate is not MISSING:
                found = True
                yield candidate, path or (core.config_path() if selected_source is not None else None)
        if first_error is not None and not found:
            raise first_error

    if layers is None:
        layers = option_layers(document, metadata, include_metadata=include_metadata)
    baseline = cli
    baseline_path = None
    comparison = None
    if baseline is MISSING:
        candidates = global_values()
        if smallest_global:
            if global_alternative is not None:
                candidates = list(candidates)
                comparison = max(candidates, key=lambda entry: rank(entry[0]), default=None)
            baseline, baseline_path = min(candidates, key=lambda entry: rank(entry[0]), default=(default, None))
        else:
            baseline, baseline_path = next(candidates, (default, None))
    requests = [*extra, *((path, given) for _, path, options, global_layer in layers if not global_layer
                         and (given := value(options, name)) is not MISSING)]
    projects = [(path, candidate) for path, given in requests
                if (candidate := checked(path, given)) is not MISSING]
    if not projects:
        if selected_source is not None:
            selected_source.append(baseline_path)
        if comparison is not None and rank(comparison[0]) > rank(baseline):
            global_alternative[name] = (baseline_path, comparison[0])
        return baseline
    isolated = ISOLATED.get()
    if allow_raise and not isolated and granted(name):
        if selected_source is not None:
            selected_source.append(projects[0][0])
        return projects[0][1]
    roots = trusted_roots(document) if allow_raise and not isolated else []
    permitted, restricted = [], []
    for path, candidate in projects:
        (permitted if trusted_source(path, roots) else restricted).append((path, candidate))
    limit = permitted[0][1] if permitted else baseline
    raised_at = next((path for path, candidate in restricted if rank(candidate) > rank(baseline)), None)
    if raised_at is not None and _first_report(document, "clamped", name):
        if not allow_raise:
            advice = f"Raise {name} in the user config."
        elif isolated:
            advice = "Under the agent profile, set the limit on the command line where supported, or use --profile off."
        else:
            advice = permission_advice(document, raised_at, name, setting=f"raise {name} or ")
        emit("warning", "document-limit-clamped",
             f"WARN  {core.display_path(raised_at)}: {name} cannot exceed the user limit ({baseline!s}); "
             "using the tighter limit. " + advice,
             file=sys.stderr, source=document)
    source = permitted[0][0] if permitted else baseline_path
    effective_path, effective = min([*restricted, (source, limit)], key=lambda entry: rank(entry[1]))
    if selected_source is not None:
        selected_source.append(effective_path)
    if comparison is not None and not permitted:
        larger = min([*(candidate for _, candidate in restricted), comparison[0]], key=rank)
        if rank(larger) > rank(effective):
            global_alternative[name] = (baseline_path, larger)
    return effective


@contextmanager
def read_document(document, metadata):
    """Keep the source layer for optional reads triggered in writer subprocess wrappers."""
    token = _READ_DOCUMENT.set((document, tuple(metadata)))
    try:
        yield
    finally:
        _READ_DOCUMENT.reset(token)


def nonnegative_integer(value):
    """Parse a whole count without rounding a fractional setting."""
    try:
        count = int(str(value))
    except ValueError:
        raise LimitValueError("must be a non-negative integer") from None
    if count < 0:
        raise LimitValueError("must be a non-negative integer")
    return count


def _read_count(value):
    count = nonnegative_integer(value)
    if count >= sys.maxsize:
        raise LimitValueError("must be a non-negative integer smaller than the platform file size limit")
    return count


def cli_read_cap(text: str) -> tuple[str, int]:
    name, equals, value = text.partition("=")
    if not equals or name not in READ_CAP_DEFAULTS:
        raise argparse.ArgumentTypeError("expected an optional read cap NAME=COUNT (see --help debug)")
    try:
        return name, _read_count(value)
    except LimitValueError as error:
        raise argparse.ArgumentTypeError(f"{name} {error}") from None


def read_cap_advice(name, document, source):
    from . import ISOLATED

    advice = f"Raise {name} with `--read-cap {name}=COUNT`."
    if not ISOLATED.get():
        advice += f" Edit `{name}` in the settings file or use `--setup` for the user config."
        if document is not None:
            advice += f" To allow a project value, use {trust_advice(document, source or document)}."
            if name in LIMITS:
                advice += f" You can also use `--allow-document-limits {name}` or set `{permission(name)}` in the user config."
    return advice


class ReadBudget:
    """Limit distinct paths and bytes per read. Reading an admitted path again uses the same slot."""

    def __init__(self, prefix, document, caps, seen, refusal_level):
        self.prefix, self.document, self.caps, self.seen = prefix, document, caps, seen
        self.refusal_level = refusal_level
        self.refusals = set()

    def refused(self, path, unit, limit, layer, detail):
        key = _read_cap_name(self.prefix, unit)
        attribution = self.document is None and self.prefix == "pandoc-defaults-attribution"
        document = self.document if attribution else self.document or path
        report_key = self.prefix if attribution else key
        if (document, report_key) in self.refusals:
            return
        self.refusals.add((document, report_key))
        if _first_report(document, "auxiliary-read-cap", report_key):
            label = "NOTE" if self.refusal_level == "note" else "WARN"
            prefix = "context-free-read-cap: " if attribution else ""
            emit(self.refusal_level, "context-free-read-cap" if attribution else "auxiliary-read-limit",
                 f"{label}  {prefix}{core.display_path(path)}: "
                 f"optional read exceeds {key} ({limit}, set by {layer}). "
                 + detail + read_cap_advice(key, self.document, None),
                 file=sys.stderr, source=self.document or path)

    def read(self, path, *, agent_limit=None, refusal_detail=""):
        path = path.resolve(strict=True)
        (files, files_layer), (size, size_layer) = self.caps
        position = self.seen.get(path, len(self.seen))
        if files is not None and position >= files:
            self.refused(path, "files", files, files_layer, refusal_detail)
            return None
        self.seen[path] = position
        data = _read_capped_file(path, size, agent_limit=agent_limit)
        if data is None:
            self.refused(path, "bytes", size, size_layer, refusal_detail)
        return data


@contextmanager
def _open_regular_file(path):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise OSError("optional read needs a regular file")
        yield stream, info


def _read_capped_file(path, size, *, agent_limit=None, file_info=None):
    with _open_regular_file(path) as (stream, info):
        if file_info is not None:
            file_info.append(info)
        if info.st_size > size:
            return None
        if agent_limit is not None:
            kib, layer = agent_limit
            if info.st_size > kib * 1024:
                raise ValueError(f"{path.name}: defaults file exceeds {kib} KiB (set by {layer})")
        data = stream.read(info.st_size + 1)
    if len(data) > size:
        return None
    if len(data) != info.st_size:
        raise OSError("file changed during optional read")
    return data


def _retained_read_options(path, document):
    from . import global_option_layers

    name, default = RETAINED_METADATA_CAP, RETAINED_METADATA_DEFAULT
    caps = [(value, origin) for _, origin, options in global_option_layers()
            if (given := option_value(options, name)) is not MISSING
            and (value := checked_number(origin, given, name, default, _read_count)) is not MISSING]
    size, origin = min(caps, default=(default, None), key=lambda entry: entry[0])
    layer = core.display_path(origin) if origin is not None else "the built-in default"
    recovery = "Using the remaining global caps and keeping the tighter defaults."
    override = "Use `--read-cap NAME=COUNT` to set an optional-read cap for one run."
    failure = None
    try:
        payload = _read_capped_file(path.resolve(strict=True), size)
        if payload is not None:
            return core.metadata_file_yaml(
                path, text=payload.decode("utf-8-sig"), raise_yaml_error=True).get("pdfmd-options")
        reason = f"retained global metadata exceeds {name} ({size}, set by {layer})."
        remedy = f"Raise `{name}` under `options` in the limiting config file or use `--setup` for the user config."
    except UnicodeDecodeError as error:
        failure = error
        reason = f"invalid UTF-8 in retained global metadata ({error})."
        remedy = "Save the metadata file as UTF-8."
    except (core.yaml.YAMLError, ValueError, RecursionError):
        if _first_report(document, "retained-global-metadata-refused", str(path)):
            emit("note", "retained-global-metadata-invalid-yaml",
                 f"NOTE  retained-global-metadata-invalid-yaml: {core.display_path(path)}: retained global "
                 f"metadata has invalid YAML. {recovery} Fix the YAML in the metadata file. {override}",
                 file=sys.stderr, source=document)
        return MISSING
    except (OSError, RuntimeError) as error:
        failure = error
        reason = "retained global metadata could not be read."
        remedy = "Make the metadata file a readable regular file."
    if _first_report(document, "retained-global-metadata-refused", str(path)):
        unreadable = isinstance(failure, (OSError, RuntimeError))
        emit("note" if unreadable else "warning",
             "auxiliary-read-limit" if failure is None else
             "document-limit-invalid" if isinstance(failure, UnicodeDecodeError) else "retained-global-metadata-unreadable",
             f"{'NOTE' if unreadable else 'WARN'}  {core.display_path(path)}: {reason} {recovery} {remedy} {override}",
             file=sys.stderr, source=document)
    return MISSING


def _read_caps(prefix, document, metadata):
    from . import ISOLATED, global_option_layers, option_layers
    from pdfmd_metadata import chosen_global_metadata

    defaults = READ_CAPS[prefix]
    names = [_read_cap_name(prefix, unit) for unit in READ_CAP_UNITS]
    cli = core.READ_CAP_CLI
    if all(name in cli or default is None for name, default in zip(names, defaults)):
        return tuple((cli.get(name), "the command line") for name in names)

    retained, retained_options = None, None
    if document is None:
        layers = [(kind, path, options, True) for kind, path, options in global_option_layers()]
    else:
        layers = option_layers(document, metadata)
        try:
            retained = chosen_global_metadata(document, [], with_project=False)
        except UsageError:
            # A preset name that was bypassed by the build must not fail this lookup.
            pass
        if retained is not None and not any(path == retained for _, path, _, _ in layers):
            retained_options = _retained_read_options(retained, document)
    roots = trusted_roots(document) if document is not None and not ISOLATED.get() else ()

    caps = []
    for name, default in zip(names, defaults):
        if default is None:
            caps.append((None, None))
            continue
        if name in cli:
            caps.append((cli[name], "the command line"))
            continue
        permitted = name in LIMITS and not ISOLATED.get() and granted(name)
        global_caps, trusted_caps, project_caps = [], [], []
        for _, path, options, global_layer in layers:
            given = option_value(options, name)
            if given is MISSING:
                continue
            path = path or core.config_path()
            count = checked_number(path, given, name, default, _read_count)
            if count is MISSING:
                continue
            choices = global_caps if global_layer else trusted_caps if permitted or trusted_source(path, roots) else project_caps
            choices.append((count, path))
        baseline = min(global_caps, default=(default, None), key=lambda entry: entry[0])
        retained_cap = option_value(retained_options, name)
        if retained_cap is not MISSING:
            retained_cap = checked_number(retained, retained_cap, name, default, _read_count)
            if retained_cap is not MISSING and retained_cap < baseline[0]:
                baseline = (retained_cap, retained)
        trusted = trusted_caps[:1]
        if retained_options is MISSING:
            ceiling = min(baseline, (default, None), key=lambda entry: entry[0])
            cap, origin = min([*project_caps, *trusted, ceiling], key=lambda entry: entry[0])
        else:
            ceiling = trusted[0] if trusted else baseline
            cap, origin = min([*project_caps, ceiling], key=lambda entry: entry[0])
        layer = core.display_path(origin) if origin is not None else "the built-in default"
        if trusted and cap > baseline[0] and _first_report(document, "trusted-read-cap-raised", name):
            previous = core.display_path(baseline[1]) if baseline[1] is not None else "the built-in default"
            permission_source = "document-limit permission" if permitted else "folder trust"
            emit("warning", "trusted-read-cap-raised",
                 f"WARN  trusted-read-cap-raised: {permission_source} raised {name} from {baseline[0]} "
                 f"(set by {previous}) to {cap} (set by {layer}). "
                 f"Use `--read-cap {name}={baseline[0]}` to keep the previous ceiling for this run.",
                 file=sys.stderr, source=document)
        if origin == retained and retained_options not in (None, MISSING) and document is not None:
            if _first_report(document, "auxiliary-read-cap", "global-metadata"):
                emit("note", "global-metadata-read-cap",
                     f"NOTE  Omitting {layer} keeps its tighter optional-read limits in force "
                     f"({name}={cap}, set by {layer}). " + read_cap_advice(name, document, None),
                     file=sys.stderr, source=document)
        raised_at = next((path for count, path in project_caps if count > ceiling[0]), None)
        if retained_options is not MISSING and raised_at is not None and _first_report(document, "clamped", name):
            emit("warning", "document-limit-clamped",
                 f"WARN  {core.display_path(raised_at)}: {name} cannot exceed the user limit "
                 f"({ceiling[0]}). The effective value is {cap}, set by {layer}. "
                 + read_cap_advice(name, document, raised_at), file=sys.stderr, source=document)
        caps.append((cap, layer))
    return tuple(caps)


def read_budget(prefix, document=None, metadata=(), *, shared=False, refusal_level=None):
    if document is None and (context := _READ_DOCUMENT.get()) is not None:
        document, metadata = context
    scope = _READ_SCOPE.get()
    state = {} if scope is None else scope
    key = prefix, document, tuple(metadata)
    if key not in state:
        state[key] = _read_caps(prefix, document, metadata)
    seen = state.setdefault(prefix, {}) if shared else {}
    return ReadBudget(prefix, document, state[key], seen, refusal_level or ("note" if document is None else "warning"))
