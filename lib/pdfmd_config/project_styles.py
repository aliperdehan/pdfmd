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
from .limits import _first_report, user_option
from .installed_styles import pinned_style
from .pandoc_defaults import custom_template, defaults_value, local_template_path, template_candidate_file, template_source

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


def find_style(document: Path, filenames, *, excludes=(), accessories: bool = False, eligible=None,
               check_path=None) -> Path | None:
    """First matching file, with the names ranked independently in each location."""
    folders = list(style_folders(document, accessories))
    paths = (folder / name for folder in folders for name in filenames)
    if check_path is not None:
        paths = (path for path in paths if template_candidate_file(path, check_path))
    candidates = automatic_styles(paths, folders,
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


def eisvogel_writer_error():
    return UsageError("The bundled Eisvogel template requires LaTeX output or PDF via pdflatex, xelatex or lualatex. "
                      "Choose one of those engines, or remove --template eisvogel or pdfmd-options.template.")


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

    def check(path):
        return template_path_allowed(document, path, explicit=True)

    writer = pdf_writer(engines[0], presentation) if target == "pdf" and engines else target
    if explicit is None:
        candidate = document.parent / "eisvogel"
        local = candidate if template_candidate_file(candidate, check) else None
    else:
        extensions = template_extensions(writer) or (writer,)
        try:
            local = local_template_path(explicit, cwd, options, "." + extensions[0], check_path=check)
        except (OSError, ValueError):
            local = None
    supported = [engine for engine in engines if engine in EISVOGEL_ENGINES]
    if local is not None:
        if target == "pdf" and writer == "latex" and supported and engines[0] != supported[0]:
            from .limits import read_budget

            # Give a compatible engine the attempt if preflight cannot read the file.
            try:
                budget = read_budget("eisvogel-template", document, metadata, refusal_level="note")
                payload = budget.read(
                    local, refusal_detail=f"From the {','.join(engines)} chain, trying only "
                    f"{','.join(supported)} with the bundled Eisvogel template. ")
                if payload is not None:
                    payload.decode("utf-8")
            except (OSError, UnicodeError):
                return supported, options
            if payload is not None:
                return engines, options
        else:
            return engines, options
    if target == "pdf" and not presentation and supported:
        engines = supported
    elif target != "latex":
        raise eisvogel_writer_error()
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


def _refuse_template(candidate: Path, explicit: bool, reason: str) -> bool:
    message = (f"{core.display_path(candidate)}: {reason}. "
               "Set project-template-symlink: allow under options in the user config, "
               "or use a template kit or --install template:SOURCE.")
    if explicit:
        emit("error", "project-template-symlink", f"ERROR  {message}", file=sys.stderr, source=candidate)
        raise UsageError(message)
    seen = core.BUILD.setdefault("refused-template-links", set())
    origin = candidate.absolute()
    if origin not in seen:
        seen.add(origin)
        emit("warning", "project-template-symlink", f"WARN  {message}", file=sys.stderr, source=candidate)
    return False


def inside_project(path: Path, project: Path) -> bool:
    """Check ancestors of a resolved path, including filesystem case aliases."""
    spelling = os.path.normcase(project)
    for parent in (path, *path.parents):
        if os.path.normcase(parent) == spelling:
            return True
        try:
            if parent.samefile(project):
                return True
        except (FileNotFoundError, NotADirectoryError):
            continue
    return False


def outside_template_target(document: Path, candidate: Path) -> Path | None:
    """Find a target outside the project reached through a spelling inside it."""
    project = document.parent.resolve(strict=True)
    target = candidate.resolve(strict=True)
    if inside_project(target, project):
        return None
    # Path.absolute keeps parent steps, so each spelling that entered the
    # project still takes part in the check after the final target resolves.
    if any(inside_project(parent.resolve(strict=True), project) for parent in candidate.absolute().parents):
        return target
    return None


def template_path_allowed(document: Path, candidate: Path, *, explicit=False) -> bool:
    """A single link policy for named and discovered templates of any writer."""
    key = "project-template-symlink"
    policy = str(user_option(key, "allow")).strip().casefold()
    if policy == "allow":
        return True
    if policy != "refuse":
        raise UsageError(f"options.{key} in the user config must be allow or refuse")
    try:
        if outside_template_target(document, candidate) is None:
            return True
    except (OSError, RuntimeError, ValueError):
        return _refuse_template(candidate, explicit, "template path could not be resolved and was refused")
    return _refuse_template(candidate, explicit, "template symlink leaves the project and was refused")


def takes_the_text(path: Path, options: list[str]) -> bool:
    """Whether a file found beside the document is a Pandoc template: it, or a local partial it calls, names `body`, where Pandoc
    puts the text. A finished page (an older export of the document, say) does not, and as a template it would be the output itself."""
    from pdfmd_lua.typst import partial_names, template_variables

    # Pandoc's own partials too (its JATS template has the text in one), but not for HTML: it has none with the text there, and a page's
    # scripts are full of `${name()}`.
    local_only = path.suffix.lower() in (".html", ".html5")
    origin = path.resolve()
    left, seen = [(origin, origin.read_text(encoding="utf-8", errors="replace"))], {origin}
    while left:
        file, text = left.pop()
        if "body" in template_variables(text):
            return True
        for name in dict.fromkeys(partial_names(text)):
            try:
                source, partial = template_source(name, file.parent, options, path.suffix, local_only=local_only)
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
            if partial not in seen:
                seen.add(partial)
                left.append((partial, source))
    return False


def template_args(document: Path, metadata_files: list[Path], writer: str, output: Path,
                  options: list[str], cwd: Path, no_auto: list[str] | None, verbose: bool, *,
                  engine: str | None = None) -> list[str]:
    """Select the template for this attempt and remember the local file for source attachment."""
    core.BUILD.pop("project-template", None)
    extensions = template_extensions(writer)
    if not extensions:
        return []
    options = options[:options.index("--")] if "--" in options else options
    refuse = str(user_option("project-template-symlink", "allow")).strip().casefold() == "refuse"

    class RefusedLink(Exception):
        pass

    def eligible(path, *, selected=False, bundle_on_read_error=False):
        if not template_path_allowed(document, path, explicit=selected):
            return False
        try:
            finished = not selected and not takes_the_text(path, options)
        except OSError:
            finished = False  # The checks below, or Pandoc, report a file that cannot be read.
        if finished:
            message = f"{core.display_path(path)} is not used as the template: nothing in it says $body$, where the text goes"
            if path.stem == "template":
                if _first_report(document, "template-without-body", str(path)):
                    emit("warning", "template-without-body", f"WARN  {message}.", file=sys.stderr, source=path)
            elif verbose:
                emit("note", "template-finished-page", f"NOTE  {message}: it looks like a finished page.", file=sys.stderr, source=path)
            return False
        if not refuse:
            if not selected and extensions == ("ms",):
                try:
                    target = outside_template_target(document, path)
                except (OSError, RuntimeError, ValueError):
                    target = None  # Keep the existing selection if the advisory check cannot resolve it.
                if target is not None and _first_report(document, "ms-template-link-outside", str(path)):
                    emit("note", "ms-template-link-outside",
                         f"NOTE  ms-template-link-outside: {core.display_path(path)} selects "
                         f"{core.display_path(target)} outside the project. To skip outside template links, set "
                         "project-template-symlink: refuse under options in the user config.",
                         file=sys.stderr, source=path)
            return True
        from pdfmd_lua.typst import check_partials

        def check(partial):
            if not template_path_allowed(document, partial, explicit=selected):
                raise RefusedLink

        try:
            origin = path.resolve(strict=True)
            text = origin.read_text(encoding="utf-8")
        except (OSError, RuntimeError, ValueError):
            if bundle_on_read_error:
                raise
            return _refuse_template(path, selected, "template could not be read and was refused")
        try:
            check_partials(text, origin, options, check_path=check)
        except RefusedLink:
            return False
        except (ValueError, subprocess.SubprocessError):
            pass  # Pandoc reports invalid or recursive partials.
        except OSError:
            return _refuse_template(path, selected, "a template partial could not be read and was refused")
        return True

    def eisvogel_fallback():
        if writer != "latex" or (engine is not None and engine not in EISVOGEL_ENGINES):
            raise eisvogel_writer_error()
        emit("warning", "eisvogel-local-unreadable",
             f"WARN  {core.display_path(document)}: local Eisvogel template could not be read as UTF-8; "
             "using the bundled template.", file=sys.stderr, source=document)
        core.BUILD["project-template"] = EISVOGEL_PATH
        discovered("TEMPLATE", EISVOGEL_PATH, verbose)
        return ["--template", str(EISVOGEL_PATH)]

    try:
        explicit = custom_template(options, cwd)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Let Pandoc diagnose a defaults file we could not read.
        return []
    if explicit is not None:
        try:
            _, path = template_source(explicit, cwd, options, "." + extensions[0], local_only=True,
                                      check_path=lambda path: eligible(path, selected=True,
                                                                      bundle_on_read_error=explicit == "eisvogel"))
        except FileNotFoundError:
            if path := pinned_style("template", explicit):
                eligible(path, selected=True)
                core.BUILD["project-template"] = path
                discovered("TEMPLATE", path, verbose)
                return ["--template", str(path)]
            discovered("TEMPLATE", explicit, verbose)
        except (OSError, UnicodeError):
            if explicit != "eisvogel":
                raise
            return eisvogel_fallback()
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
        if not template_candidate_file(path, lambda path: template_path_allowed(document, path, explicit=True)):
            path = pinned_style("template", named.strip())
            if path is None:
                raise UsageError(f"{core.display_path(document)}: template {named!r} does not exist")
        try:
            eligible(path, selected=True, bundle_on_read_error=name == Path("eisvogel"))
            if name == Path("eisvogel") and not refuse:
                path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            if name != Path("eisvogel"):
                raise
            return eisvogel_fallback()
        path = path.resolve()
    elif not core.discovery_disabled(no_auto, "template"):
        names = [f"{stem}.{extension}" for stem in (document.stem, "template") for extension in extensions]
        guard = (lambda path: template_path_allowed(document, path)) if refuse else None
        path = find_style(document, names, excludes=(output,), eligible=eligible, check_path=guard)
        if path is None:
            return []
    else:
        return []
    core.BUILD["project-template"] = path
    discovered("TEMPLATE", path, verbose)
    return ["--template", str(path)]
