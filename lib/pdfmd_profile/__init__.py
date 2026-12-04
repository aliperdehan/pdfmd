"""Opt-in CLI profiles. The seam reads core.MUTE_CLI, core.ENGINE_GROUPS, core.CACHE_LOCATION_CLI,
core.LOCAL_CACHE_DIRNAME, core.cache_root and core.load_package."""

import os
import sys
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from pdfmd_base import core, result_event
from pdfmd_log import CHATTER, chatter_scope, emit

PROFILES = {"agent": "The agent profile"}
_ignored_sources = set()
_STATE = ContextVar("agent_scratch_state", default=None)
_TEX_EXPORT = ContextVar("agent_tex_export_document", default=None)


def record_cache_root():
    state = _STATE.get()
    return state[0] if state else core.cache_root()


@contextmanager
def tex_export(document):
    token = _TEX_EXPORT.set(document)
    try:
        yield
    finally:
        _TEX_EXPORT.reset(token)


def tex_asset_cache():
    state, document = _STATE.get(), _TEX_EXPORT.get()
    if state is None or document is None:
        return None
    location = core.CACHE_LOCATION_CLI
    if location is None:
        reject("this LaTeX export needs reusable assets. Choose --cache-location global or document, or use --profile off.")
    return state[0] if location == "global" else document.resolve().parent / core.LOCAL_CACHE_DIRNAME


def restore_writer_environment(environment):
    """Let a separate pdfmd writer select its own profile and scratch tree."""
    state = _STATE.get()
    if state:
        for key, value in state[1].items():
            if key == "PDFMD_NO_PROMPT":
                continue
            if value is None:
                environment.pop(key, None)
            else:
                environment[key] = value


@contextmanager
def scratch_state():
    """Route feature and tool caches to a temporary tree, retaining the explicit record location."""
    locations = {
        "XDG_CACHE_HOME": "cache", "LOCALAPPDATA": "cache",
        "XDG_CONFIG_HOME": "config", "APPDATA": "config",
        "XDG_DATA_HOME": "data", "XDG_STATE_HOME": "state",
        "TEXMFVAR": "texmf-var", "TEXMFCACHE": "texmf-var", "TEXMFCONFIG": "texmf-config",
        "MPLCONFIGDIR": "matplotlib", "TECTONIC_CACHE_DIR": "tectonic",
    }
    previous = {key: os.environ.get(key) for key in (*locations, "PDFMD_NO_PROMPT")}
    with tempfile.TemporaryDirectory(prefix="pdfmd-agent-") as directory:
        scratch = Path(directory)
        token = _STATE.set((core.cache_root(), previous))
        try:
            for key, name in locations.items():
                folder = scratch / name
                folder.mkdir(exist_ok=True)
                os.environ[key] = str(folder)
            os.environ["PDFMD_NO_PROMPT"] = "1"
            yield
        finally:
            _STATE.reset(token)
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def select(cli, user):
    """Return the selected profile and its source, or (None, None)."""
    environment = os.environ.get("PDFMD_PROFILE")
    for value, origin in ((cli, "--profile"), (environment or None, "PDFMD_PROFILE"), (user, "user config")):
        if value is None:
            continue
        if value is False or (isinstance(value, str) and value.strip().casefold() == "off"):
            return None, None
        name = str(value).strip().casefold()
        if name not in PROFILES:
            raise ValueError(f"{origin}: unknown profile {value!r}. Known profiles: {', '.join(PROFILES)}. "
                             "Use --profile off to leave the profile.")
        return name, origin
    return None, None


def ignore(source, *values):
    if not any(isinstance(value, str) and value.strip().casefold() in PROFILES for value in values):
        return
    path = Path(source).resolve()
    if path in _ignored_sources:
        return
    _ignored_sources.add(path)
    with chatter_scope(CHATTER.get(), core.MUTE_CLI):
        emit("warning", "profile-ignored-in-document",
             f"WARN  [profile-ignored-in-document] {source}: profile is selected only by --profile, "
             "PDFMD_PROFILE or the user config; ignoring it here.", file=sys.stderr, source=path)


MARKDOWN_SUFFIXES = frozenset({".md", ".markdown", ".mdown", ".mkd"})
MARKDOWN_READERS = frozenset({"md", "markdown", "markdown_strict", "markdown_phpextra",
                              "markdown_mmd", "github", "gfm", "commonmark", "commonmark_x"})


def reject(message):
    message = f"Agent profile: {message}"
    result_event("usage", message)
    emit("error", "agent-profile-usage", f"ERROR  {message}", file=sys.stderr)
    raise SystemExit(2)


def require_markdown(paths, reader=None):
    if (len(paths) != 1 or not paths[0].is_file()
            or paths[0].suffix.casefold() not in MARKDOWN_SUFFIXES
            or paths[0].resolve().suffix.casefold() not in MARKDOWN_SUFFIXES):
        reject("name one Markdown file by its path, or use --profile off.")
    require_markdown_reader(reader)


def require_markdown_reader(reader):
    if reader and str(reader).split("+", 1)[0].split("-", 1)[0].casefold() not in MARKDOWN_READERS:
        reject("use a Markdown reader, or use --profile off.")


def check_pandoc_defaults(options, directory):
    def inspect(path, settings):
        for key in ("input-files", "output-file", "pdf-engine"):
            if settings.get(key):
                reject(f"{path.name} sets {key}. Name the input, -o or -e on the command line, or use --profile off.")
        require_markdown_reader(settings.get("from") or settings.get("reader"))

    defaults = core.load_package("pdfmd_config.pandoc_defaults")
    try:
        defaults.defaults_value("metadata", options, directory, inspect=inspect)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        reject(f"{error}. Name defaults inside the invocation folder, adjust --agent-defaults-max-kib, "
               "or use --profile off.")


def require_engine(args, pandoc_options, *, allow_pandoc=False):
    engine = (args.engine or "").strip().casefold().removesuffix(".exe")
    if (getattr(args, "engine_occurrences", 0) != 1 or not engine or "," in engine
            or engine == "native" or (engine == "pandoc" and not allow_pandoc)
            or len(core.ENGINE_GROUPS.get(engine, ())) > 1
            or any(option.partition("=")[0] == "--pdf-engine" for option in pandoc_options)):
        reject("this output needs exactly one -e ENGINE, for example -e inkmd for PDF. "
               "For an engine chain use --profile off.")


def check_destination(path, rewrite):
    if path is not None and rewrite is not True and os.path.lexists(path):
        reject(f"{path} already exists. Use --rewrite to replace it or choose another -o path.")
