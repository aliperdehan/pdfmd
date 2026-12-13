"""Resolve Pandoc options and defaults without depending on the optional Lua package."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from pathlib import Path

from pdfmd_base import core
from pdfmd_base import pandoc_run


_BOUNDED = ContextVar("bounded_pandoc_defaults", default=None)
_OFFICE_PREFLIGHT = ContextVar("office_defaults_preflight", default=None)


class _DefaultsOutside(ValueError):
    pass


class _DefaultsSkipped(ValueError):
    pass


@contextmanager
def bounded(root: Path, kib: int | None):
    layer = "the built-in agent profile" if kib is None else "--agent-defaults-max-kib on the command line"
    token = _BOUNDED.set((root.resolve(), 1024 if kib is None else kib, layer))
    try:
        yield
    finally:
        _BOUNDED.reset(token)


@contextmanager
def office_defaults_preflights(document: Path, *, reference_check: bool = False):
    """Attribute optional defaults probes to the active Office conversion."""
    token = _OFFICE_PREFLIGHT.set((document, reference_check))
    try:
        yield
    finally:
        _OFFICE_PREFLIGHT.reset(token)


def _note_office_timeout(*, suffix_probe=False):
    scope = _OFFICE_PREFLIGHT.get()
    if scope is None:
        return
    document, reference_check = scope
    if reference_check and not suffix_probe:
        return  # The Office reference check reports its propagated timeout as an error.
    from .limits import _first_report
    from pdfmd_log import emit

    if _first_report(document, "office-defaults-timeout", ""):
        emit("note", "office-defaults-timeout",
             "NOTE  The Pandoc defaults lookup timed out during Office preflight. "
             "If this recurs, retry with a local defaults file named by --defaults.",
             file=sys.stderr, source=document)


def _local_defaults(name: str, directory: Path, root: Path, kib: int, layer: str,
                    *, budget=None, seen=()) -> tuple[str | None, Path]:
    """Read only checked local files, including Pandoc's implicit .yaml suffix."""
    if "${" in name or name.startswith("~"):
        raise ValueError(f"{name}: use a literal defaults path")
    path = directory / name

    def contained(candidate):
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"{candidate}: defaults file is outside the invocation folder")
        return resolved

    resolved = contained(path)
    if not path.suffix:
        # Pandoc 3.1.3 appends .yaml even when an extensionless file exists.
        if resolved.is_file():
            raise ValueError(f"{path}: name defaults with an explicit file suffix")
        path = path.with_name(path.name + ".yaml")
        resolved = contained(path)
    if not resolved.is_file():
        raise FileNotFoundError(f"{path}: no local defaults file found")
    if budget is not None:
        if resolved in seen:
            return None, path
        raw = budget.read(resolved, agent_limit=(kib, layer))
        return (raw.decode("utf-8-sig") if raw is not None else None), path
    with resolved.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > kib * 1024:
            raise ValueError(f"{path.name}: defaults file exceeds {kib} KiB (set by {layer})")
        raw = stream.read(size + 1)
    if len(raw) != size:
        raise ValueError(f"{path.name}: defaults file changed while reading")
    return raw.decode("utf-8-sig"), path


# Pandoc 3.1.3 through 3.13. Optional arguments are attached to the option.
_REQUIRED_LONG = frozenset("""
    abbreviations base-header-level bibliography chunk-template citation-abbreviations
    columns completion csl css data-dir default-image-extension defaults dpi email-obfuscation
    eol epub-chapter-level epub-cover-image epub-embed-font epub-metadata epub-subdirectory
    extract-media figure-caption-position filter from highlight-style id-prefix
    include-after-body include-before-body include-in-header indented-code-classes ipynb-output
    log lua-filter markdown-headings math-method metadata metadata-file number-offset
    output pdf-engine pdf-engine-opt print-default-data-file print-default-template
    print-highlight-style read reference-doc reference-location request-header resource-path
    shift-heading-level-by slide-level split-level syntax-definition syntax-highlighting
    tab-stop table-caption-position template title-prefix to toc-depth top-level-division
    track-changes typst-input variable variable-json wrap write
""".split())
_REQUIRED_SHORT = frozenset("frtwoMdVHBAFLTcD")
_BOOLEAN_SHORT = frozenset("sNpi")


def option_arguments(command):
    """Yield Pandoc option/value pairs, consuming values before looking at another option."""
    words = iter(command)
    for word in words:
        if word == "--":
            break
        if word.startswith("--"):
            key, equals, value = word[2:].partition("=")
            if equals or key in _REQUIRED_LONG:
                yield "--" + key, value if equals else next(words, None)
        elif word.startswith("-"):
            for index, key in enumerate(word[1:], 2):
                if key in _REQUIRED_SHORT:
                    yield "-" + key, word[index:] or next(words, None)
                    break
                if key in _BOOLEAN_SHORT:
                    if word[index:] in ("true", "false"):
                        break
                elif key not in "Chv":
                    break


def option_values(command: list[str], long: str, short: str = "") -> list[str]:
    """Values of a Pandoc option, including equals and attached short forms."""
    return [value for option, value in option_arguments(command) if option in (long, short) and value is not None]


def template_candidate_file(path: Path, check_path=None) -> bool:
    """Distinguish an absent candidate from an alias that cannot be resolved."""
    if check_path is not None:
        try:
            path.resolve(strict=True)
        except (FileNotFoundError, NotADirectoryError):
            if not any(part.is_symlink() and not part.exists() for part in (path, *path.parents)):
                return False
        except (OSError, RuntimeError, ValueError):
            pass
        if check_path(path) is False:
            return False
    return path.is_file()


@cache
def _pandoc_appends_defaults_suffix(program: str | None) -> bool | None:
    """The supported Pandocs differ when an extensionless defaults file exists."""
    if program is None:
        return False
    from tempfile import TemporaryDirectory

    try:
        with TemporaryDirectory(prefix="pdfmd-defaults-probe-") as folder:
            path = Path(folder) / "settings"
            path.write_text("output-file: literal\n", encoding="utf-8")
            path.with_suffix(".yaml").write_text("output-file: suffixed\n", encoding="utf-8")
            result = core.run_probe([program, "--defaults", str(path), "--dump-args"], cwd=folder, raise_timeout=True)
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        return False
    return result is not None and result.returncode == 0 and result.stdout.partition("\n")[0] == "suffixed"


def template_names(name: str, suffix: str, kind: str = "templates") -> tuple[Path, ...]:
    path = Path(name)
    if path.suffix:
        return (path,)
    suffixed = Path(name + suffix)
    if kind == "defaults":
        appended = _pandoc_appends_defaults_suffix(core.which("pandoc"))
        if appended is None:
            _note_office_timeout(suffix_probe=True)
        elif appended:
            return (suffixed,)
    return path, suffixed


def _defaults_sibling_is_file(path: Path, check_path) -> bool:
    if check_path is not None:
        try:
            if check_path(path) is False:
                return False
        except _DefaultsOutside:
            return False
    return os.path.isfile(path)


def local_template_path(name: str, directory: Path, command: list[str], suffix: str,
                        kind: str = "templates", *, check_path=None) -> Path | None:
    """Find a local template candidate without loading it."""
    names = template_names(name, suffix, kind)
    literal = Path(name)
    data_dirs = [directory / path for path in option_values(command, "--data-dir")]
    if not data_dirs:
        home = Path.home()
        data_dirs = ([Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "pandoc"] if os.name == "nt" else
                     [Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")) / "pandoc", home / ".pandoc"])
    locations = [directory, *(path / kind for path in data_dirs)]
    for location in locations:
        for item in names:
            path = location / item
            if template_candidate_file(path, check_path):
                if (kind == "defaults" and len(names) == 1 and item != literal
                        and _defaults_sibling_is_file(location / literal, check_path)):
                    from .limits import _first_report
                    from pdfmd_log import emit

                    if _first_report(path, "pandoc-defaults-suffix", ""):
                        emit("note", "pandoc-defaults-suffix",
                             f"NOTE  pandoc-defaults-suffix: Pandoc uses {core.display_path(path)} for "
                             f"{name!r}. To select the extensionless file, give it an explicit suffix "
                             "and name that file in the defaults option.",
                             file=sys.stderr, source=path)
                return path
    return None


def template_source(name: str, directory: Path, command: list[str], suffix: str = ".typst",
                    kind: str = "templates", *, local_only: bool = False, check_path=None,
                    local_sources=None) -> tuple[str, Path]:
    """Read a template/partial using its original base and Pandoc's data-file fallback."""
    if path := local_template_path(name, directory, command, suffix, kind, check_path=check_path):
        origin = path.resolve()
        if local_sources is None:
            return path.read_text(encoding="utf-8"), origin
        if origin not in local_sources:
            local_sources[origin] = path.read_text(encoding="utf-8")
        return local_sources[origin], origin
    if local_only:
        raise FileNotFoundError(name)
    for item in template_names(name, suffix, kind):
        data_args = [word for path in option_values(command, "--data-dir") for word in ("--data-dir", path)]
        try:
            done = pandoc_run(["pandoc", *data_args,
                               "--print-default-data-file", kind + "/" + item.as_posix()],
                              capture_output=True, cwd=directory, timeout=core.PROBE_TIMEOUT)
        except subprocess.TimeoutExpired:
            if kind == "defaults":
                _note_office_timeout()
            raise
        if done.returncode == 0:
            text = done.stdout.decode("utf-8", errors="replace")
            if kind == "templates":  # Match the universal newlines of local templates.
                text = text.replace("\r\n", "\n")
            return text, directory / item
    raise FileNotFoundError(name)


def _merge_default(key: str, earlier, later):
    if key == "metadata" and isinstance(earlier, dict) and isinstance(later, dict):
        return {**earlier, **later}
    if key == "bibliography" and earlier is not None:
        return (earlier if isinstance(earlier, list) else [earlier]) + (later if isinstance(later, list) else [later])
    if key == "resource-path" and isinstance(earlier, list) and isinstance(later, list):
        return later + earlier
    return later


def _parse_defaults(text):
    """Reuse a parse only after the caller has read and admitted the YAML text."""
    from copy import deepcopy
    from .limits import _DEFAULTS_PARSE

    yaml = core.yaml
    if yaml is None:
        return {}
    cache = _DEFAULTS_PARSE.get()
    if cache is None:
        return yaml.safe_load(text)
    # Bounded reads keep physical line endings. Text mode and YAML both
    # treat CRLF and CR as LF, so these spellings can share a parse.
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    key = (yaml, normalised)
    if key not in cache:
        data = yaml.safe_load(text)
        # Retain just the largest text seen so far. A small parent defaults file
        # does not evict its large child on every traversal.
        if cache and len(normalised) < len(next(iter(cache))[1]):
            return data
        cache.clear()
        cache[key] = data
    try:
        return deepcopy(cache[key])
    except RecursionError:
        return yaml.safe_load(text)


def defaults_option(name: str, directory: Path, command: list[str], seen: set[Path], key: str, inspect=None,
                    *, budget=None, check_path=None):
    """An option selected by a local defaults file (including its nested defaults)."""
    def visit(default):
        boundary = _BOUNDED.get()
        if boundary is not None:
            text, path = _local_defaults(default, directory, *boundary, budget=budget, seen=seen)
        elif budget is not None:
            path = local_template_path(default, directory, command, ".yaml", "defaults", check_path=check_path)
            if path is None:
                if check_path is not None:
                    raise FileNotFoundError(default)
                return iter(()), {}, None
            resolved = path.resolve()
            if resolved in seen:
                return iter(()), {}, None
            if check_path is not None:
                check_path(resolved)
            raw = budget.read(resolved)
            text = raw.decode("utf-8-sig") if raw is not None else None
        else:
            text, path = template_source(default, directory, command, ".yaml", "defaults")
        resolved = path.resolve()
        if text is None and check_path is not None and resolved not in seen:
            raise _DefaultsSkipped
        if text is None or resolved in seen:
            return iter(()), {}, None
        seen.add(resolved)
        try:
            data = _parse_defaults(text)
        except core.yaml.YAMLError as error:
            raise ValueError(f"invalid Pandoc defaults: {path}") from error
        data = data if isinstance(data, dict) else {}
        metadata = data.get("metadata")
        options = metadata.get("pdfmd-options") if isinstance(metadata, dict) else None
        if ("profile" in data or isinstance(metadata, dict) and "profile" in metadata
                or isinstance(options, dict) and "profile" in options):
            core.load_package("pdfmd_profile").ignore(path, data.get("profile"),
                                                      metadata.get("profile") if isinstance(metadata, dict) else None,
                                                      options.get("profile") if isinstance(options, dict) else None)
        if inspect is not None:
            inspect(path, data)
        parents = data.get("defaults", [])
        base = str(path.parent)
        if key != "resource-path" and isinstance(data.get(key), str):
            data[key] = data[key].replace("${.}", base)
        return (str(parent) if boundary else str(parent).replace("${.}", base)
                for parent in (parents if isinstance(parents, list) else [parents])), data, base

    # Each file overrides its inherited value after all its parents have been read.
    parents, own, base = visit(name)
    stack = []
    chosen = None
    while True:
        parent = next(parents, None)
        if parent is not None:
            stack.append((parents, own, base, chosen))
            parents, own, base = visit(parent)
            chosen = None
            continue
        if key == "resource-path" and base is not None:
            # Pandoc applies nested defaults before this file's data-dir and
            # carries the new data directory on to subsequent defaults.
            data_dirs = option_values(command, "--data-dir")
            if isinstance(data_dir := own.get("data-dir"), str):
                data_dir = _resource_directory(data_dir, base, directory, data_dirs)
                command[:] = ["--data-dir", data_dir]
                data_dirs = [data_dir]
            if isinstance(directories := own.get(key), list):
                own[key] = [_resource_directory(folder, base, directory, data_dirs)
                            for folder in directories if isinstance(folder, str)]
        value = _merge_default(key, chosen, own[key]) if key in own else chosen
        if not stack:
            return value
        parents, own, base, chosen = stack.pop()
        if value is not None:
            chosen = _merge_default(key, chosen, value)


def defaults_value(key: str, options: list[str], cwd: Path, *, inspect=None):
    chosen = None
    for default in option_values(options, "--defaults", "-d"):
        value = defaults_option(default, cwd, options, set(), key, inspect)
        if value is not None:
            chosen = _merge_default(key, chosen, value)
    return chosen


def _resource_directory(folder, base, cwd, data_dirs):
    def expand(match):
        name = match[1]
        if name == ".":
            return base
        if name == "USERDATA":
            if data_dirs:
                return str(cwd / data_dirs[-1])
            home = Path.home()
            if os.name == "nt":
                return str(Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "pandoc")
            legacy = home / ".pandoc"
            return str(legacy if legacy.is_dir()
                       else Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")) / "pandoc")
        return os.environ.get(name, "")

    return re.sub(r"\$\{([^}]+)\}", expand, folder)


def resource_paths(options, cwd, document, metadata):
    """List resource folders in lookup order, marking unread defaults with None."""
    from .limits import _first_report, read_budget
    from pdfmd_log import emit

    folders = ["."]
    user_data = _resource_directory("${USERDATA}", "", cwd, [])
    data_dir = ["--data-dir", user_data]
    roots = set()
    budget = None

    def add_root(root):
        try:
            roots.add(root.resolve())
        except (OSError, RuntimeError, ValueError):
            pass

    def check_path(path):
        try:
            resolved = path.resolve()
        except (OSError, RuntimeError, ValueError):
            raise _DefaultsOutside(path) from None
        if not any(resolved.is_relative_to(root) for root in roots):
            raise _DefaultsOutside(path)

    for root in (cwd, document.parent, Path(user_data)):
        add_root(root)

    for option, value in option_arguments(options):
        if value is None:
            continue
        if option == "--data-dir":
            data_dir = ["--data-dir", value]
            add_root(cwd / value)
        elif option == "--resource-path":
            folders[:0] = value.split(os.pathsep)
        elif option in ("--defaults", "-d"):
            if data_dir is None:
                folders.insert(0, None)
                continue
            if budget is None:
                budget = read_budget("rst-defaults", document, metadata, refusal_level="note")
            try:
                inherited = defaults_option(value, cwd, data_dir, set(), "resource-path",
                                            budget=budget, check_path=check_path)
            except _DefaultsOutside as error:
                path = error.args[0]
                if _first_report(document, "rst-defaults-outside", str(path)):
                    emit("note", "rst-defaults-outside",
                         f"NOTE  rst-defaults-outside: {core.display_path(path)}: rst image pre-check skipped defaults "
                         "outside its folders. "
                         "Move the defaults into the document or working folder, or supply the image folder "
                         "after the defaults with --resource-path=DIR.",
                         file=sys.stderr, source=document)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                pass  # Pandoc reports invalid defaults itself.
            else:
                if isinstance(inherited, list):
                    folders[:0] = inherited
                continue
            folders.insert(0, None)
            data_dir = None    # An unread defaults file may also have changed data-dir.
    return folders


def custom_template(command: list[str], directory: Path) -> str | None:
    """Command-line template over defaults-file templates, as Pandoc resolves them."""
    explicit = option_values(command, "--template")
    if explicit:
        return explicit[-1]
    chosen = defaults_value("template", command, directory)
    return str(chosen) if chosen is not None else None
