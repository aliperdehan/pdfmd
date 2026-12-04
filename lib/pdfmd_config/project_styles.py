"""Find a named project style in the same locations for every Pandoc writer."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

from pdfmd_base import UsageError, core
from pdfmd_base import result_event
from pdfmd_log import emit
from .limits import user_option
from .installed_styles import pinned_style
from .pandoc_defaults import custom_template, defaults_value, template_source

WRITER_EXTENSIONS = {
    "html": ("html5", "html"), "html5": ("html5", "html"),
    "epub": ("epub3", "epub"), "epub3": ("epub3", "epub"),
    "docbook": ("docbook4", "docbook"),
    "jats": ("jats_archiving", "jats"),
}
# Pandoc uses reference documents for these binary office formats.
NO_TEMPLATES = frozenset({"ansi", "docx", "json", "native", "odt", "pptx"})
EISVOGEL_ENGINES = ("pdflatex", "xelatex", "lualatex")
EISVOGEL_PATH = Path(__file__).resolve().parent / "templates" / "eisvogel.latex"

SELECTED_INPUTS: ContextVar[frozenset[Path]] = ContextVar("style_selected_inputs", default=frozenset())
_INPUTS_FILE = "PDFMD_WRITER_INPUTS_FILE"


@contextmanager
def input_scope(paths):
    token = SELECTED_INPUTS.set(SELECTED_INPUTS.get().union(path.resolve() for path in paths))
    try:
        yield
    finally:
        SELECTED_INPUTS.reset(token)


@cache
def _writer_inputs(filename: str) -> frozenset[Path]:
    if not filename:
        return frozenset()
    return frozenset(map(Path, json.loads(Path(filename).read_text(encoding="utf-8"))))


def selected_inputs() -> frozenset[Path]:
    return SELECTED_INPUTS.get() | _writer_inputs(os.environ.get(_INPUTS_FILE, ""))


@contextmanager
def writer_environment():
    """Carry the card search path and enclosing inputs to a separate writer."""
    from pdfmd_base.process import WRITER_CARD_PATH, engine_card_path

    environment = {**os.environ, WRITER_CARD_PATH: engine_card_path()}
    core.load_package("pdfmd_profile").restore_writer_environment(environment)
    selected = SELECTED_INPUTS.get()
    if not selected:
        yield environment
        return
    selected = selected_inputs()
    with TemporaryDirectory(prefix="pdfmd-writer-inputs-") as folder:
        path = Path(folder) / "inputs.json"
        path.write_text(json.dumps(sorted(map(str, selected))), encoding="utf-8")
        yield {**environment, _INPUTS_FILE: str(path)}


def style_folders(document: Path, accessories: bool):
    root = document.parent
    yield root
    yield root / "templates"
    config = core.config_path()
    if config is not None:
        yield config.parent
        yield config.parent / "templates"
    if accessories:
        yield from core.accessory_directories(root, document.stem)[1:]


def find_style(document: Path, filenames, *, excludes=(), accessories: bool = False, eligible=None) -> Path | None:
    """First matching file, with the names ranked independently in each location."""
    folders = list(style_folders(document, accessories))
    candidates = automatic_styles((folder / name for folder in folders for name in filenames), folders,
                                  excludes=(document, *excludes), keep_spelling=eligible is not None)
    return next((path.resolve() for path in candidates if eligible is None or eligible(path)), None)


def automatic_styles(paths, folders, *, excludes=(), keep_spelling=False) -> list[Path]:
    """Keep the discovery order while dropping inputs and recorded outputs."""
    excluded = selected_inputs()
    excluded |= frozenset(path.resolve() for path in excludes)
    candidates = [(candidate, path) for candidate in paths
                  if candidate.is_file() and (path := candidate.resolve()) not in excluded]
    if not candidates:
        return []
    from pdfmd_buildinfo.record import matching_outputs

    roots = {core.cache_root() / "builds",
             *(folder.resolve() / core.LOCAL_CACHE_DIRNAME / "builds"
               for folder in (Path.cwd(), *folders, *(path.parent for _, path in candidates)))}
    written = matching_outputs([path for _, path in candidates], roots)
    return [candidate if keep_spelling else path for candidate, path in candidates if path not in written]


def local_csl(document: Path, no_auto: list[str] | None) -> Path | None:
    if not core.discovery_disabled(no_auto, "csl"):
        return find_style(document, (f"{document.stem}.csl", "csl.csl"))
    return None


def discovered(kind: str, value: str | Path, verbose: bool, *, folder: Path | None = None) -> None:
    if kind == "CSL":
        result_event("discovery", "csl", value if isinstance(value, Path) or value.startswith(("http://", "https://"))
                     else (folder or Path.cwd()) / value)
    detail = core.display_path(value) if isinstance(value, Path) else value
    core.AUTO_LOG.record(kind, detail, verbose, heading="FOUND", short=detail)


def pdf_writer(engine: str, presentation: bool) -> str:
    if presentation:
        return "beamer"
    if engine in ("groff", "pdfroff"):
        return "ms"
    if engine in ("typst", "context"):
        return engine
    if engine in core.LATEX_ENGINES:
        return "latex"
    return "html5"


def template_extensions(writer: str) -> tuple[str, ...]:
    writer = writer.split("+", 1)[0].split("-", 1)[0]
    return () if writer in NO_TEMPLATES else WRITER_EXTENSIONS.get(writer, (writer,))


def bundled_template_options(document: Path, metadata: list[Path], target: str, engines: list[str],
                             presentation: bool, options: list[str]) -> tuple[list[str], list[str]]:
    """Turn the bundled name into an ordinary Pandoc template path before selecting a writer."""
    if target == core.ASSEMBLED_FORMAT:
        return engines, options
    cwd = core.pandoc_working_directory(core.metadata_cwd(metadata, document.parent))
    try:
        explicit = custom_template(options, cwd)
    except (OSError, ValueError, subprocess.SubprocessError):
        return engines, options  # Pandoc reports unreadable defaults.
    name = explicit if explicit is not None else core.first_pdfmd_option(document, metadata, "template")
    if not isinstance(name, str) or name.strip() != "eisvogel":
        return engines, options
    if explicit is None:
        if (document.parent / "eisvogel").is_file():
            return engines, options
    else:
        writer = pdf_writer(engines[0], presentation) if target == "pdf" and engines else target
        extensions = template_extensions(writer) or (writer,)
        try:
            template_source(explicit, cwd, options, "." + extensions[0], local_only=True)
            return engines, options
        except (OSError, ValueError):
            pass
    supported = [engine for engine in engines if engine in EISVOGEL_ENGINES]
    if target == "pdf" and not presentation and supported:
        engines = supported
    elif target != "latex":
        raise UsageError("The bundled Eisvogel template requires LaTeX output or PDF via pdflatex, xelatex or lualatex. "
                         "Choose one of those engines, or remove --template eisvogel or pdfmd-options.template.")
    position = options.index("--") if "--" in options else len(options)
    return engines, [*options[:position], f"--template={EISVOGEL_PATH}", *options[position:]]


def defaults_csl(document: Path, metadata: list[Path], options) -> str | None:
    if not options:
        return None
    cwd = core.pandoc_working_directory(core.metadata_cwd(metadata, document.parent))
    value = defaults_value("csl", options, cwd)
    if value is None:
        mapping = defaults_value("metadata", options, cwd)
        if isinstance(mapping, dict):
            value = mapping.get("csl")
    return value if isinstance(value, str) and value else None


def template_path_allowed(document: Path, candidate: Path, *, explicit=False) -> bool:
    """A single link policy for named and discovered templates of any writer."""
    key = "project-template-symlink"
    policy = str(user_option(key, "allow")).strip().casefold()
    if policy == "allow":
        return True
    if policy != "refuse":
        raise UsageError(f"options.{key} in the user config must be allow or refuse")
    origin = Path(os.path.abspath(candidate))
    project = document.parent.resolve()
    if candidate.resolve().is_relative_to(project):
        return True
    # A CLI path may enter the project under an alias, such as a Windows short path.
    in_project = (origin.is_relative_to(document.parent.absolute()) or origin.is_relative_to(project)
                  or any(parent.resolve().is_relative_to(project) for parent in origin.parents))
    if not in_project:
        return True
    message = (f"{core.display_path(candidate)}: template symlink leaves the project; refused. "
               f"Set {key}: allow under options in the user config, or use a template kit or --install template:SOURCE.")
    if explicit:
        emit("error", "project-template-symlink", f"ERROR  {message}", file=sys.stderr, source=candidate)
        raise UsageError(message)
    seen = core.BUILD.setdefault("refused-template-links", set())
    if origin not in seen:
        seen.add(origin)
        emit("warning", "project-template-symlink", f"WARN  {message}", file=sys.stderr, source=candidate)
    return False


def template_args(document: Path, metadata_files: list[Path], writer: str, output: Path,
                  options: list[str], cwd: Path, no_auto: list[str] | None, verbose: bool) -> list[str]:
    """Select the template for this attempt and remember the local file for source attachment."""
    core.BUILD.pop("project-template", None)
    extensions = template_extensions(writer)
    if not extensions:
        return []
    options = options[:options.index("--")] if "--" in options else options

    class RefusedLink(Exception):
        pass

    def eligible(path, *, selected=False):
        if not template_path_allowed(document, path, explicit=selected):
            return False
        if writer != "typst" or str(user_option("project-template-symlink", "allow")).strip().casefold() != "refuse":
            return True
        from pdfmd_lua.typst import copy_partials

        def check(partial):
            if not template_path_allowed(document, partial, explicit=selected):
                raise RefusedLink

        try:
            origin = path.resolve()
            copy_partials(origin.read_text(encoding="utf-8"), origin, options, None, frozenset({origin}), check_path=check)
        except RefusedLink:
            return False
        except (OSError, ValueError, subprocess.SubprocessError):
            pass  # Pandoc reports missing, invalid or recursive partials.
        return True

    try:
        explicit = custom_template(options, cwd)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Let Pandoc diagnose a defaults file we could not read.
        return []
    if explicit is not None:
        try:
            _, path = template_source(explicit, cwd, options, "." + extensions[0], local_only=True,
                                      check_path=lambda path: eligible(path, selected=True))
        except (OSError, ValueError):
            if path := pinned_style("template", explicit):
                eligible(path, selected=True)
                core.BUILD["project-template"] = path
                discovered("TEMPLATE", path, verbose)
                return ["--template", str(path)]
            discovered("TEMPLATE", explicit, verbose)
        else:
            core.BUILD["project-template"] = path
            discovered("TEMPLATE", path, verbose)
        return []
    named = core.first_pdfmd_option(document, metadata_files, "template")
    if named is not None:
        if not isinstance(named, str) or not named.strip():
            raise UsageError(f"{core.display_path(document)}: pdfmd-options.template must be a template path")
        name = Path(named.strip()).expanduser()
        path = document.parent / name
        if not path.is_file():
            path = pinned_style("template", named.strip())
            if path is None:
                raise UsageError(f"{core.display_path(document)}: template {named!r} does not exist")
        eligible(path, selected=True)
        path = path.resolve()
    elif not core.discovery_disabled(no_auto, "template"):
        names = [f"{stem}.{extension}" for stem in (document.stem, "template") for extension in extensions]
        path = find_style(document, names, excludes=(output,), eligible=eligible)
        if path is None:
            return []
    else:
        return []
    core.BUILD["project-template"] = path
    discovered("TEMPLATE", path, verbose)
    return ["--template", str(path)]
