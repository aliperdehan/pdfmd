"""Moved out of pdfmd.py in phase 2 of the split (SPLIT.md, `pdfmd_engines.tools`). pdfmd's own helpers, settings and
state are read as `core.X` when the code runs (`core` is pdfmd: lib/pdfmd_base), never imported."""

from __future__ import annotations

import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import cache, lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

from pdfmd_config.destinations import destination, fallback, original, search
from pdfmd_base import core
from pdfmd_base import spelling

from pdfmd_base import pandoc_run
from pdfmd_log import emit


# The tools pdfmd runs that Windows installers leave off PATH: tool -> (the `options:` key of the config that names it,
# its programs, its folders below an install root, other roots as (variable, folder below it), whether its folder goes on
# PATH for pdfmd's own runs). The folders are a file-system fact about those installers, not a behaviour threshold; a `*`
# matches a version in a folder name (poppler's builds). soffice stays off PATH: its folder holds a python.exe and DLLs of its own.
FOUND_TOOLS = {
    "tesseract": ("tesseract-path", ("tesseract",), ("Tesseract-OCR",), (), True),
    "soffice": ("soffice-path", ("soffice", "libreoffice"), ("LibreOffice/program",), (), False),
    "dot": ("dot-path", ("dot",), ("Graphviz/bin", "Graphviz*/bin"), (), True),
    "mmdc": ("mmdc-path", ("mmdc",), (), (("APPDATA", "npm"),), True),
    "poppler": ("poppler-path", ("pdftotext", "pdftoppm", "pdftocairo"), ("poppler*/Library/bin", "poppler*/bin"), (), True),
    "ghostscript": ("ghostscript-path", ("gs", "gswin64c", "gswin32c"), ("gs/gs*/bin",), (), False),
    "mutool": ("mutool-path", ("mutool",), (), (), False),
    "calibre": (None, ("ebook-convert",), ("Calibre2",), (), False),
    "pandoc": ("pandoc-path", ("pandoc",), ("Pandoc",), (("LOCALAPPDATA", "Pandoc"),), True),
    "typst": ("typst-path", ("typst",), (), (("LOCALAPPDATA", "Microsoft/WinGet/Links"),
                                              ("LOCALAPPDATA", "Microsoft/WinGet/Packages/Typst.Typst_*/typst-*")), True),
    "chrome": ("chrome-path", ("chrome",), ("Google/Chrome/Application",), (), False),      # by PDFMD_BROWSER, see use_found_tools()
}


WINDOWS_INSTALL_ROOTS = (("ProgramFiles", ""), ("ProgramW6432", ""), ("ProgramFiles(x86)", ""), ("LOCALAPPDATA", "Programs"))


TOOLS_FOUND: dict[str, tuple[str, str]] = {}      # tool -> (file, "key" | "probe") for what use_found_tools() found off PATH


TOOL_WARNED: set[str] = set()


TOOL_KEYS = tuple(item[0] for item in FOUND_TOOLS.values() if item[0])
TOOL_PINS = ContextVar("tool_pins", default={})
PANDOC_TYPST: ContextVar[Callable[[], str | None]] = ContextVar("pandoc_typst", default=lambda: None)


def pinned_program(program: str) -> str | None:
    found = TOOL_PINS.get().get(program)
    return found[0] if found else None


WINDOWS_SUFFIXES = (".exe", ".cmd", ".bat", ".com")


def path_program(program: str, *, path=None) -> str | None:
    """Some Windows versions of shutil.which also return the bare, unlaunchable file."""
    found = shutil.which(program) if path is None else shutil.which(program, path=path)
    if not found or sys.platform != "win32" or Path(found).suffix.casefold() in WINDOWS_SUFFIXES:
        return found
    key = "tool-path-unusable:" + found
    if key not in core.TOOL_WARNED:
        core.TOOL_WARNED.add(key)
        emit("note", "tool-path-unusable",
             f"NOTE  skipping {found} on PATH. Windows needs an executable suffix such as .exe.",
             file=sys.stderr)
    # Search the same directory too: a bare link can shadow its .exe neighbour.
    name = Path(program)
    entries = path.split(os.pathsep) if path is not None else os.get_exec_path()
    folders = [name.parent] if name.is_absolute() else (Path(entry) for entry in entries if entry)
    return next((str(file) for folder in folders if (file := tool_program(folder, name.name))), None)


def which(program: str) -> str | None:
    if TEX_BIN_FAULT is not None and program in TEX_ENGINE_NAMES:
        report_tex_bin()
    if pinned := pinned_program(program):
        return pinned
    found = path_program(program)
    if found and Path(found).parent == original("tools"):
        name = Path(program).stem.casefold()
        kind = ("typst" if name == "typst" else "diagram" if name in ("d2", "resvg", *core.GRAPHVIZ_COMMANDS)
                else "tools")
        if destination(kind) != original("tools"):
            fallback(Path(found).parent)
    return found


def tool_setting(name: str) -> str | None:
    for program in FOUND_TOOLS[name][1]:
        if found := TOOL_PINS.get().get(program):
            return found[1]
    return None


def runnable_file(path: Path) -> bool:
    return path.is_file() and (sys.platform == "win32" or os.access(path, os.X_OK))


def named_program(place: Path, programs: tuple[str, ...], name: str) -> Path | None:
    if place.is_dir():
        return next((found for program in programs if (found := tool_program(place, program))), None)
    return place if name != "poppler" and runnable_file(place) else None


@contextmanager
def tool_paths(document: Path | None = None, metadata_files=(), *, directory: Path | None = None):
    """Scope executable pins like soffice-timeout, with the command line above the option layers."""
    from pdfmd_base.process import CARD_PATH, engine_card_path
    from pdfmd_config.tool_paths import has_directory

    cli = getattr(core, "TOOL_PATHS_CLI", {})
    layers = None
    if document is not None:
        try:
            original = core.DISPLAY_ALIAS.get(document)
            if original is not None and original.suffix.casefold() in core.EBOOK_INPUT_EXTENSIONS:
                layers = core.option_sources(document, metadata_files, folder_document=original)
            else:
                layers = core.option_sources(document, metadata_files)
        except (OSError, UnicodeError):
            directory = document.parent
    if layers is None:
        layers = [*(core.folder_layers(directory / ".pdfmd") if directory else []), ("config", core.config_options())]
    pins: dict[str, tuple[str, str]] = {}
    directories = []
    updates = {}
    for name, (key, programs, _, _, on_path) in FOUND_TOOLS.items():
        if key is None:
            continue
        if key in cli:
            named, label, source = cli[key], "config", "--" + key
        else:
            named, label, source = next(((values[alias], label, f"options.{key}" if label == "config" else f"{label} ({key})")
                                  for label, values in layers for alias in spelling.spellings(key) if alias in values),
                                 (None, "", ""))
        if not isinstance(named, str) or not named.strip():
            continue
        expanded = os.path.expanduser(os.path.expandvars(named.strip()))
        place = Path(expanded).absolute()
        from_path = not has_directory(named)
        file = named_program(place, programs, name) if label in ("config", "per-install") or not from_path else None
        if from_path and file is None:
            # Search explicit PATH entries so a Windows current-directory lookup cannot
            # turn a bare name from a document into a project executable.
            found = next((result for folder in os.get_exec_path() if folder
                          and (result := path_program(str(Path(folder).absolute() / expanded)))), None)
            if found:
                file = Path(found)
                place = file.parent if name == "poppler" else file
        if file is None:
            warn_tool_pin(source, key, named, programs[0])
            continue
        if name == "poppler":
            for program in programs:
                if found := tool_program(place, program):
                    pins[program] = str(found), source
        else:
            pins[programs[0]] = str(file), source
        if on_path:
            directories.append(str(file.parent))
        if name == "chrome":
            updates["PDFMD_BROWSER"] = str(file)
        if name in ("pandoc", "typst"):
            updates["QUARTO_" + name.upper()] = str(file)
        if name in ("dot", "mmdc"):
            updates["PDFMD_TOOL_" + name.upper()] = str(file)
    if directories:
        updates["PATH"] = os.pathsep.join(dict.fromkeys([*directories, *os.environ.get("PATH", "").split(os.pathsep)]))
    previous = {key: os.environ.get(key) for key in updates}
    old_pandoc = pinned_program("pandoc")
    new_pandoc = pins.get("pandoc", (None, ""))[0]
    pandoc_changed = False
    if old_pandoc != new_pandoc or (new_pandoc is None and updates.get("PATH") != previous.get("PATH")):
        pandoc_changed = which("pandoc") != (new_pandoc or path_program("pandoc", path=updates.get("PATH")))
    probe_cache = {}
    if pandoc_changed:
        for key in ("_PANDOC_INFO", "_PANDOC_HELP"):
            probe_cache[key] = getattr(core, key)
            setattr(core, key, None)
        extensions = core._PANDOC_EXTENSIONS.copy()
        core._PANDOC_EXTENSIONS.clear()
    path_token = CARD_PATH.set(engine_card_path())
    token = TOOL_PINS.set(pins)
    try:
        with ExitStack() as stack:
            @cache
            def typst_for_pandoc():
                return pandoc_typst_path(pinned_program("typst"), stack)

            typst_token = PANDOC_TYPST.set(typst_for_pandoc)
            try:
                os.environ.update(updates)
                yield
            finally:
                PANDOC_TYPST.reset(typst_token)
    finally:
        TOOL_PINS.reset(token)
        CARD_PATH.reset(path_token)
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        for key, value in probe_cache.items():
            setattr(core, key, value)
        if pandoc_changed:
            core._PANDOC_EXTENSIONS.clear()
            core._PANDOC_EXTENSIONS.update(extensions)


def pandoc_typst_path(executable: str | None, stack: ExitStack) -> str | None:
    """Give Pandoc the basename it uses to identify its Typst PDF engine."""
    if executable is None or Path(executable).name in ("typst", "typst.exe"):
        return executable
    folder = Path(stack.enter_context(TemporaryDirectory(prefix="pdfmd-typst-")))
    alias = folder / ("typst.exe" if os.name == "nt" else "typst")
    try:
        alias.symlink_to(executable)
    except OSError:
        if os.name != "nt":
            raise
        # Windows can deny symlink creation even when the pinned executable is readable.
        try:
            os.link(executable, alias)
        except OSError:
            shutil.copy2(executable, alias)
    return str(alias)


def pinned_command(arguments):
    """Use exact filenames, including for a Typst subprocess started by Pandoc."""
    if not arguments or not TOOL_PINS.get():
        return arguments
    program, *rest = arguments
    fixed = pinned_program(str(program))
    if str(program) in ("pandoc", "pandoc.exe", pinned_program("pandoc")):
        uses_typst = "--pdf-engine=typst" in rest or any(
            flag == "--pdf-engine" and value == "typst" for flag, value in zip(rest, rest[1:])
        )
        if uses_typst and (typst := PANDOC_TYPST.get()()):
            rest = [f"--pdf-engine={typst}" if arg == "--pdf-engine=typst" else
                    typst if arg == "typst" and index and rest[index - 1] == "--pdf-engine" else arg
                    for index, arg in enumerate(rest)]
    return [fixed or program, *rest]


def pinned_flags() -> list[str]:
    """Pass the tools selected for this document to a diagnostic child."""
    options = []
    for key, programs, *_ in FOUND_TOOLS.values():
        if key and (program := next((pinned_program(name) for name in programs if pinned_program(name)), None)):
            options.extend(("--" + key, str(Path(program).parent) if key == "poppler-path" else program))
    return options


def warn_tool_pin(source, key, named, program):
    warning = f"{key}:{named}"
    if warning not in core.TOOL_WARNED:
        core.TOOL_WARNED.add(warning)
        emit("warning", "tool-pin-missing",
             f"WARN  {source} ({named}) holds no {program}; looking on PATH and in the usual folders. "
             f"Set {key} to a runnable tool, or pass --{key} for this run.", file=sys.stderr)


def tool_program(folder: Path, program: str) -> Path | None:
    """The file of ``program`` in ``folder`` (with the extensions Windows runs a program by there)."""
    for suffix in (WINDOWS_SUFFIXES if sys.platform == "win32" else ("",)):
        candidate = folder / (program + suffix)
        if runnable_file(candidate):
            return candidate
    return None


def app_path_file(program: str) -> Path | None:
    """The file the Windows registry (``App Paths``) gives for ``program.exe``, or None. PDFMD_NO_APP_PATHS=1 skips it; that
    switch is for the tests (a test that hides a tool must not find it through the registry), not a setting."""
    if sys.platform != "win32" or os.environ.get("PDFMD_NO_APP_PATHS"):
        return None
    try:
        import winreg
    except ImportError:
        return None
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{program}.exe") as key:
                value = winreg.QueryValueEx(key, "")[0]
        except OSError:
            continue
        file = Path(os.path.expandvars(str(value).strip().strip('"')))
        if file.is_file():
            return file
    return None


def locate_tool(name: str) -> tuple[str | None, str]:
    """(the tool's file, how it was found) for a tool of FOUND_TOOLS: ``"key"`` (the config's ``options.<tool>-path``, a file or a
    folder; a folder only for poppler), ``"path"`` (PATH), ``"probe"`` (the usual Windows install folders, then the registry's
    App Paths), or (None, ""). A key that names nothing is said once and passed over."""
    key, programs, folders, roots, _ = FOUND_TOOLS[name]
    if found := next((pinned_program(program) for program in programs if pinned_program(program)), None):
        return found, "key"
    named = core.config_options().get(key) if key else None
    if isinstance(named, str) and named.strip():
        place = Path(os.path.expandvars(named.strip())).expanduser()
        found = named_program(place, programs, name)
        if found:
            return str(found), "key"
        warn_tool_pin(f"config: options.{key}", key, named, programs[0])
    for program in programs:
        found = core.which(program)
        if found:
            return found, "path"
    if sys.platform == "win32":
        places = [Path(os.environ[variable]) / below for variable, below in WINDOWS_INSTALL_ROOTS if os.environ.get(variable)]
        for root in places:
            for pattern in folders:
                for folder in sorted(root.glob(pattern), reverse=True):
                    for program in programs:
                        if tool_program(folder, program):
                            return str(tool_program(folder, program)), "probe"
        for variable, below in roots:
            for folder in sorted(Path(os.environ[variable]).glob(below), reverse=True) if os.environ.get(variable) else []:
                for program in programs:
                    if tool_program(folder, program):
                        return str(tool_program(folder, program)), "probe"
        for program in programs:
            if app_path_file(program):
                return str(app_path_file(program)), "probe"
    return None, ""


def use_found_tools() -> None:
    """A tool that is installed but not on PATH (a Windows installer often leaves it off) is used all the same: its folder goes
    on PATH for pdfmd's own runs and the programs and filters it starts, in front when the config names it, behind otherwise.
    ``--doctor`` says where it was found."""
    for name, (_, _, _, _, on_path) in FOUND_TOOLS.items():
        file, how = locate_tool(name)
        if how not in ("key", "probe"):
            continue
        TOOLS_FOUND[name] = (file, how)
        if name == "chrome" and how == "key":
            os.environ.setdefault("PDFMD_BROWSER", file)       # the browser engines already read this for Chrome
        entries = os.environ.get("PATH", "").split(os.pathsep)
        folder = str(Path(file).parent)
        if on_path and folder not in entries:
            order = [folder, *entries] if how == "key" else [*entries, folder]
            os.environ["PATH"] = os.pathsep.join(entry for entry in order if entry)


SOFFICE_TIMEOUT = 300.0          # seconds a LibreOffice run may take when nothing says otherwise: the `soffice-timeout` setting's default
SOFFICE_DISABLED = "LibreOffice is turned off by the setting `soffice-timeout: 0`"


def soffice_timeout_from(value) -> float:
    """The `soffice-timeout` setting as seconds: 0 = LibreOffice is never run, a negative number = no limit, not set or
    not a number = SOFFICE_TIMEOUT."""
    from pdfmd_config.limits import MISSING, checked_number, number_parser

    if value is None:
        return SOFFICE_TIMEOUT
    number = checked_number(None, value, "soffice-timeout", SOFFICE_TIMEOUT, number_parser("soffice-timeout"))
    return SOFFICE_TIMEOUT if number is MISSING else number


def soffice_limit() -> float:
    """Seconds one LibreOffice run may take (0: never run it; negative: no limit). The environment variable `PDFMD_NO_SOFFICE`
    (any non-empty value) means 0 whatever the settings say: an agent's sandbox crashes LibreOffice and leaves a crash dialog."""
    if os.environ.get("PDFMD_NO_SOFFICE"):
        return 0
    if core.SOFFICE_TIMEOUT_NOW is not None:
        return core.SOFFICE_TIMEOUT_NOW

    from pdfmd_config import global_option_layers
    from pdfmd_config.limits import first_number, number_parser

    layers = [(kind, path, options, True) for kind, path, options in global_option_layers()]
    if not layers:
        layers.append(("config", None, core.config_options(), True))
    return first_number(layers, "soffice-timeout", SOFFICE_TIMEOUT, number_parser("soffice-timeout"))


def run_soffice(command: list[str], **options) -> subprocess.CompletedProcess:
    """subprocess.run for a LibreOffice command under the `soffice-timeout` limit: output captured as text, and when the
    time is up the whole process tree is stopped (the launcher starts the real program as a child) and the result is a
    failed run whose stderr names the setting. `cwd` is the only option passed on."""
    limit = soffice_limit()
    if limit == 0:
        return subprocess.CompletedProcess(command, 1, "", SOFFICE_DISABLED)
    from pdfmd_base.process import run_process_tree

    try:
        return run_process_tree(command, None if limit < 0 else limit, cwd=options.get("cwd"))
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 124, "", f"LibreOffice did not finish in {limit:g} s and was stopped "
                                           "(the setting `soffice-timeout`: seconds, 0 = never run it, -1 = no limit)")



def tool_folders_off_path() -> list[tuple[str, str]]:
    """(folder, why) for each folder of a tool pdfmd found off PATH that `pdfmd --user-path add` may put on the user PATH: the
    tools whose folder holds only their own programs (not LibreOffice or Chrome, whose folders hold others) and a TeX install."""
    found: dict[str, str] = {}
    for name, (file, _) in TOOLS_FOUND.items():
        if FOUND_TOOLS[name][4]:
            found.setdefault(str(Path(file).parent), f"{name} found there")
    if core.TEX_FOUND_AT is not None and TEX_AHEAD_OF is None:      # with another TeX on PATH, PDFMD_TEX_BIN is enough
        found.setdefault(str(core.TEX_FOUND_AT), "TeX found there")
    return list(found.items())


def resolve_soffice() -> str | None:
    """Locate the LibreOffice/soffice binary, beyond a bare PATH lookup.

    A common real-world setup (confirmed on this machine) has `soffice`
    reachable only through an interactive shell alias pointing straight at
    the macOS .app bundle's own binary -- invisible to both which() and
    subprocess (neither one consults shell aliases, only PATH), so a plain
    which("soffice") silently reports it missing even though it works
    fine for the user every day at a terminal prompt. Checked, in order:
    `options.soffice-path` of the config, `soffice` on PATH, `libreoffice` on
    PATH (the usual Linux package name -- often a symlink to the same binary),
    then the standard macOS app-bundle path directly, or on Windows the usual
    install folders and the registry's App Paths (see locate_tool()).
    """
    if soffice_limit() == 0:                 # `soffice-timeout: 0`: LibreOffice is turned off, whatever is installed
        return None
    found = locate_tool("soffice")[0]
    if found:
        return found
    if sys.platform == "darwin":
        mac_path = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if mac_path.exists():
            return str(mac_path)
    return None


def calibre_own_folders() -> list[Path]:
    """The Calibre folders `pdfmd --install calibre` unpacked (data_root()/calibre/<version>), newest first."""
    return [folder for root in search("calibre") for folder in _calibre_versions(root)]


def _calibre_versions(root):
    try:
        found = [folder for folder in root.iterdir() if folder.is_dir()]
    except OSError:
        return []
    return sorted(found, key=lambda folder: tuple(int(part) for part in re.findall(r"\d+", folder.name)), reverse=True)


def resolve_calibre() -> str | None:
    """Calibre's `ebook-convert`: on PATH (Linux packages, Homebrew's cask), else where the installers put it
    without touching PATH (the macOS app bundle, `%ProgramFiles%\\Calibre2` on Windows). `PDFMD_CALIBRE` names the file
    instead, or an empty value says there is none (the tests of the no-Pandoc tier use it)."""
    if "PDFMD_CALIBRE" in os.environ:
        named = os.environ["PDFMD_CALIBRE"]
        return named if named and Path(named).is_file() else None
    found = core.which("ebook-convert")
    if found:
        return found
    places: list[Path] = [folder / "ebook-convert" for folder in calibre_own_folders()]      # `pdfmd --install calibre` (Linux)
    if sys.platform == "darwin":
        places += [Path(folder) / "calibre.app" / "Contents" / "MacOS" / "ebook-convert"
                   for folder in ("/Applications", *search("calibre-app"))]
    found = next((str(place) for place in places if place.is_file()), None)
    if found:
        for kind in ("calibre", "calibre-app"):
            if original(kind) in Path(found).parents and destination(kind) != original(kind):
                fallback(original(kind))
                break
    elif sys.platform == "win32":
        found = locate_tool("calibre")[0]
    return found


def engine_executable(engine: str) -> str | None:
    """which(), except for "soffice" -- see resolve_soffice()'s docstring -- and "calibre" (its `ebook-convert`).

    Every PDF_ENGINES membership check (installed_engines, select_engines,
    dependency_report) goes through this instead of a bare which() so
    "soffice" is recognized as available under the same real-world
    condition the pipeline will actually invoke it under.
    """
    if engine == "calibre":
        return core.resolve_calibre()
    if engine in core.BROWSER_ENGINES:
        try:
            import pdfmd_direct as direct
        except ImportError:
            return None
        return direct.find_browser(engine, core.which)
    return core.resolve_soffice() if engine == "soffice" else core.which(engine)


def tools_directory() -> Path:
    return destination("tools")


def bundled_pandoc_directory() -> Path | None:
    """The folder of the Pandoc that `pip install pypandoc_binary` brings, if any."""
    try:
        spec = importlib.util.find_spec("pypandoc")
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.origin:
        return None
    folder = Path(spec.origin).parent / "files"
    return folder if any((folder / name).is_file() for name in ("pandoc", "pandoc.exe")) else None


def managed_tool_directories() -> list[Path]:
    folders = (destination("typst"), destination("diagram"), *search("tools", tools_directory()),
               bundled_pandoc_directory())
    return [folder for folder in dict.fromkeys(folders) if folder is not None and folder.is_dir()]


def use_managed_tools() -> None:
    """Make the tools `pdfmd --install` put in place findable, behind whatever the
    user has on PATH (a system Pandoc or Typst always wins over ours)."""
    entries = os.environ.get("PATH", "").split(os.pathsep)
    extra = [str(folder) for folder in managed_tool_directories() if str(folder) not in entries]
    if extra:
        os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", ""), *extra]).strip(os.pathsep)
    use_tex_install()
    use_found_tools()


TEX_ENGINE_NAMES = ("lualatex", "xelatex", "pdflatex", "latexmk")
TEX_BIN_FAULT: str | None = None    # what is wrong with PDFMD_TEX_BIN: which() says it when a build looks for a TeX engine
TEX_AHEAD_OF: Path | None = None    # the PATH folder that PDFMD_TEX_BIN's folder was put in front of, for --doctor


def tex_install_patterns(system: str | None = None, environ: dict | None = None) -> list[str]:
    """Where TeX Live and MiKTeX put their programs when the installer did not (or could not) add them to PATH:
    glob patterns, the year of a TeX Live (`bin/windows`, `bin/x86_64-linux`) matched by `*`, newest first once sorted."""
    system = (system or platform.system()).lower()
    environ = os.environ if environ is None else environ
    patterns: list[str] = []
    if system == "windows":
        drive = environ.get("SystemDrive", "C:")
        program_files = [environ.get(name) for name in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
        for root in dict.fromkeys([f"{drive}\\texlive", *(f"{base}\\texlive" for base in program_files if base),
                                   str(Path(environ.get("USERPROFILE", "~")).expanduser() / "texlive")]):
            patterns.append(str(Path(root) / "*" / "bin" / "*"))
        miktex = [str(Path(environ["LOCALAPPDATA"]) / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64")] \
            if environ.get("LOCALAPPDATA") else []
        patterns += miktex + [str(Path(base) / "MiKTeX*" / "miktex" / "bin" / "x64") for base in program_files if base]
    else:
        patterns += ["/usr/local/texlive/*/bin/*", str(Path("~/texlive").expanduser() / "*" / "bin" / "*"),
                     "/Library/TeX/texbin", "/usr/texbin"]
    return patterns


def find_tex_directory(patterns: list[str]) -> Path | None:
    """The first (newest year first) folder among the glob patterns that holds a TeX engine program."""
    import glob
    found: list[Path] = []
    for pattern in patterns:
        found += [Path(match) for match in glob.glob(pattern) if Path(match).is_dir()]
    for folder in sorted(found, key=lambda path: str(path), reverse=True):
        if holds_tex_engine(folder):
            return folder
    return None


def holds_tex_engine(folder: Path) -> bool:
    return any((folder / (name + suffix)).is_file() for name in TEX_ENGINE_NAMES for suffix in ("", ".exe"))


def named_tex_directory() -> Path | None:
    """The folder `PDFMD_TEX_BIN` names (or the newest one its glob pattern matches), None when it names none or none of
    them holds a TeX engine. That last case is kept for report_tex_bin(): a build that needs no TeX says nothing."""
    global TEX_BIN_FAULT
    TEX_BIN_FAULT = None
    chosen = os.environ.get("PDFMD_TEX_BIN", "").strip()
    if not chosen:
        return None
    place = Path(os.path.abspath(os.path.expanduser(chosen)))
    folder = place if holds_tex_engine(place) else find_tex_directory([str(place)])
    if folder is None:
        what = "holds none of " + ", ".join(TEX_ENGINE_NAMES) if place.is_dir() else "is not a folder"
        TEX_BIN_FAULT = f"{core.display_path(place)} {what}"
    return folder


def report_tex_bin() -> None:
    """Say once per run that PDFMD_TEX_BIN is of no use, since the person expects that TeX to be used."""
    if "tex-bin-no-engine" not in core.TOOL_WARNED:
        core.TOOL_WARNED.add("tex-bin-no-engine")
        emit("warning", "tex-bin-no-engine", f"WARN  PDFMD_TEX_BIN: {TEX_BIN_FAULT}; pdfmd looks for TeX on PATH "
             "and in its usual places instead", file=sys.stderr)


def use_tex_install() -> None:
    """A TeX that is installed but not on PATH (TeX Live's installer on Windows can leave it off, a shell started before
    the install does not have it yet) is used all the same: its folder goes behind PATH, for pdfmd's own runs.
    `PDFMD_TEX_BIN` names the folder of the TeX to use: it wins over a TeX on PATH, by going just before the first PATH folder
    that holds an engine (what stands earlier on PATH stays first). Without it nothing is
    done when a TeX engine is on PATH."""
    global TEX_AHEAD_OF
    named = named_tex_directory()
    if any(path_program(name) for name in TEX_ENGINE_NAMES):
        if named is None:
            return
        entries = os.environ.get("PATH", "").split(os.pathsep)
        first = next((index for index, entry in enumerate(entries) if entry and holds_tex_engine(Path(entry))), 0)
        if Path(entries[first]).resolve() == named.resolve():
            return
        TEX_AHEAD_OF = Path(entries[first])
        core.TEX_FOUND_AT = named
        os.environ["PATH"] = os.pathsep.join([*entries[:first], str(named), *entries[first:]])
        return
    folder = named or find_tex_directory(tex_install_patterns())
    if folder is None:
        return
    core.TEX_FOUND_AT = folder
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", ""), str(folder)]).strip(os.pathsep)


def _pandoc_info() -> tuple[tuple[int, ...], Path | None]:
    """Share the version probe within the current Pandoc tool scope."""
    if core._PANDOC_INFO is not None:
        return core._PANDOC_INFO
    done = core.run_probe(["pandoc", "--version"])
    lines = (done.stdout or "").splitlines() if done else []
    match = re.search(r"(\d+(?:\.\d+)+)", lines[0]) if lines else None
    try:
        version = tuple(int(part) for part in match.group(1).split(".")) if match else (0,)
    except ValueError:
        version = (0,)
    directory = None
    for line in lines:
        if line.lower().startswith("user data directory:"):
            directory = Path(line.split(":", 1)[1].strip())
    core._PANDOC_INFO = version, directory
    return core._PANDOC_INFO


def pandoc_user_data_dir() -> Path | None:
    """Pandoc's user data directory, where it also looks for CSL styles."""
    return _pandoc_info()[1]


def pandoc_version() -> tuple[int, ...]:
    return _pandoc_info()[0]


# `pandoc --version`, `kpsewhich`, `typst --version` ... answer at once; a hung one (a broken install, a network drive, a tool
# waiting on a prompt) must not hang pdfmd. A probe gets PROBE_TIMEOUT seconds, and one that does not answer counts as "not
# available" (a verbose line says so). Never used for a command that builds something (Pandoc, a LaTeX engine, a converter):
# those take as long as the document needs.
PROBE_TIMEOUT = 10


def run_probe(command: list, *, raise_timeout: bool = False, **options) -> "subprocess.CompletedProcess | None":
    """``subprocess.run`` of a probe: output captured as text, PROBE_TIMEOUT s. None when the program cannot be started or does
    not answer in time (unless raise_timeout is set). The text is read as UTF-8 (what kpsewhich, Pandoc and fc-list write), a byte that is not UTF-8
    replaced: left to `text=True` alone, Windows would decode with the console's code page (issue 13)."""
    options.setdefault("capture_output", True)
    options.setdefault("text", True)
    options.setdefault("encoding", "utf-8")
    options.setdefault("errors", "replace")
    try:
        return pandoc_run(command, timeout=core.PROBE_TIMEOUT, **options)
    except subprocess.TimeoutExpired:
        if core.VERBOSE_OUTPUT:
            asked = " ".join(Path(str(command[0])).name if index == 0 else str(word) for index, word in enumerate(command[:3]))
            emit("normal", "PROBE", f"AUTO PROBE  {asked}: no answer in {core.PROBE_TIMEOUT} s; counted as not available")
        if raise_timeout:
            raise
        return None
    except OSError:
        return None


def kpsewhich_path(name: str) -> Path | None:
    kpsewhich = core.which("kpsewhich")
    if not kpsewhich:
        return None
    done = core.run_probe([kpsewhich, name])
    found = done.stdout.strip().splitlines() if done else []
    return Path(found[0]) if found else None


@lru_cache(maxsize=None)
def _engine_version_line(program: str) -> str:
    done = core.run_probe([program, "--version"])
    out = done.stdout if done else ""
    return out.splitlines()[0] if out else ""


def engine_version_line(engine: str) -> str:
    if engine == "typst":
        program = core.which(engine)
        return _engine_version_line(os.path.abspath(program)) if program else ""
    if engine != "soffice":
        return _engine_version_line(pinned_program(engine) or engine)
    if soffice_limit() == 0:
        return ""
    program = core.engine_executable("soffice") or engine
    # On Windows, the console launcher answers --version without leaving the window launcher running.
    if os.name == "nt" and Path(program).suffix.lower() == ".exe" and Path(program).with_suffix(".com").is_file():
        program = str(Path(program).with_suffix(".com"))
    return _engine_version_line(program)


engine_version_line.cache_clear = _engine_version_line.cache_clear


def typst_version() -> tuple[int, ...]:
    """The active Typst executable's version, (0,) when none is found or it says something else."""
    found = re.search(r"(\d+(?:\.\d+)+)", engine_version_line("typst"))
    return tuple(int(part) for part in found.group(1).split(".")) if found else (0,)
