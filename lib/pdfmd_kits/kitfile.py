"""The `.kit` file, formats 1 and 2.

A kit is a folder that holds a YAML file named `.kit` (or `NAME.kit`). pdfmd names no package and no course: the
file is the data. Every path in it is relative to the kit's folder and stays inside it.

    kit-format: 1                  # required; a larger number stops with "needs a newer pdfmd"
    name: nulabreport              # defaults to the folder's name
    version: 1.30.0                # optional: left out, it is the version `<package>.sty` announces in \\ProvidesPackage
    description: House style of a chemistry department's lab reports
    package: nulabreport           # the LaTeX package the kit ships (NAME.sty beside this file); writes \\usepackage
    default-mode: genchem          # the mode used when none is asked for (optional)
    modes:                         # one named variant: package options, a defaults file, default text
      qca:
        aliases: [220, "chem 220"] # other names of the mode, matched like names (case, - _ . and spaces ignored)
        options: [qca]             # package options (a list or one word)
        defaults: qca-metadata.yaml  # a metadata file (a list works too), below the kit-level defaults
        metadata: {course: "CHEM 220L"}   # default text: front-matter keys, over `defaults`
        latex: ['\\LabScheme{word}']      # lines written after the package line, for this mode
      slides:
        metadata: {pdfmd-options: {presentation: true}}  # choose the Beamer writer (also works in a defaults file)
    latex: ['\\input{chemicals}']  # lines written after the package line, for every mode
    lua: [nulabreport.lua]         # Lua filters the kit adds to the build
    defaults: metadata.yaml        # metadata file(s) every mode gets (pdfmd-options, fonts, csl, bibliography ...)
    metadata: {}                   # default front-matter keys of every mode
    latex-keys: {experiment: LabExperiment}   # the helper blocks of `<package>-pdfmd.yaml`, with the same meaning:
    picture-cache: {}              #   latex-keys, picture-cache, draft-skip, office
    carry: [nulabreport.sty, chemicals.tex, assets/]   # the parts an attached source or a bundle takes along
    no-auto: [margin]              # pdfmd's own defaults the kit takes over (v3.32.8): margin, mainfont, monofont, mathfont,
                                   #   font, tablewidth; the document, a folder or the command line can still switch one back on
    markup-off: [landscape]        # kinds of pdfmd's universal markup the kit takes out of the default list (v3.33.68); a
                                   #   `markup:` of the document, its metadata, a folder or the command line wins; pdfmd warns
                                   #   about a word that is not a kind (it knows the kinds, this file does not)

Format 2 adds `kind` (template by default), `requires`, `provides`, `install`, `tier` and template `resources`.
In a template kit, `dependencies: [NAME, ...]` declares offline LaTeX package dependencies.
A `NAME: VERSION` pin at the kit root applies to every mode. The same key in a mode overrides it.
In format 1, `settings`, `requires` and `options` are reserved. Both formats
warn about unknown keys and ignore them, allowing optional fields to be added.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .engine import EngineCard

FORMAT = 2
FILE = ".kit"
SUFFIX = ".kit"

HELPER_BLOCKS = ("latex-keys", "picture-cache", "draft-skip", "office")
TOP_KEYS = frozenset({"kit-format", "name", "version", "description", "package", "default-mode", "modes", "latex", "lua",
                      "defaults", "metadata", "carry", "no-auto", "markup-off", *HELPER_BLOCKS})
# What `no-auto:` may name: the defaults that are decided once the kit is known. A kit is chosen from the layers and
# the discovered files, so it cannot switch off the finding of those (metadata, lua, preamble, kit ...).
KIT_NO_AUTO_KINDS = ("margin", "mainfont", "monofont", "mathfont", "font", "tablewidth")
RESERVED_KEYS = frozenset({"settings", "requires", "options"})
FORMAT_TWO_KEYS = frozenset({"kind", "requires", "provides", "install", "tier"})
UNSUPPORTED_KINDS = ("code", "filter", "theme", "gui")
MODE_KEYS = frozenset({"aliases", "options", "defaults", "metadata", "latex", "description"})


def normalise(text) -> str:
    """A name for comparing: case folded, `-` `_` `.` and white space left out (`Nu-Lab-Report` = `nulab_report`)."""
    return re.sub(r"[-_.\s]+", "", str(text).strip()).casefold()


class KitError(Exception):
    """A kit that cannot be used. `problems` are whole sentences, one per fault, each naming the file or the key."""

    def __init__(self, problems, path: Path | None = None):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        self.path = path
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class Mode:
    name: str
    aliases: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    defaults: tuple[Path, ...] = ()          # absolute, inside the kit's folder
    metadata: dict = field(default_factory=dict)
    latex: tuple[str, ...] = ()
    description: str = ""
    dependency_pins: dict[str, str] = field(default_factory=dict)

    def answers_to(self, text) -> bool:
        wanted = normalise(text)
        return wanted == normalise(self.name) or any(wanted == normalise(alias) for alias in self.aliases)


@dataclass(frozen=True)
class Kit:
    path: Path                                # the `.kit` file
    folder: Path
    name: str
    version: str = ""
    description: str = ""
    package: str = ""
    default_mode: str = ""
    modes: dict = field(default_factory=dict)   # name -> Mode
    latex: tuple[str, ...] = ()
    lua: tuple[Path, ...] = ()
    defaults: tuple[Path, ...] = ()
    metadata: dict = field(default_factory=dict)
    helper: dict = field(default_factory=dict)  # the helper blocks that are there, by their names
    carry: tuple[str, ...] = ()
    no_auto: tuple[str, ...] = ()               # pdfmd defaults the kit switches off (KIT_NO_AUTO_KINDS)
    markup_off: tuple[str, ...] = ()            # kinds of universal markup the kit switches off, as written (pdfmd checks them)
    warnings: tuple[str, ...] = ()
    format: int = 1
    kind: str = "template"
    requires: dict = field(default_factory=dict)
    provides: dict = field(default_factory=dict)
    install: dict = field(default_factory=dict)
    tier: str = ""
    engine: EngineCard | None = None
    resources: tuple[Path, ...] = ()          # folders inside the kit, in search order
    dependencies: tuple[str, ...] = ()
    dependency_pins: dict[str, str] = field(default_factory=dict)

    def answers_to(self, text) -> bool:
        return normalise(text) == normalise(self.name)


def _strings(value, where: str, problems: list[str]) -> tuple[str, ...]:
    """A string or a list of scalars as a tuple of strings."""
    if value is None:
        return ()
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return (str(value),)
    if isinstance(value, (list, tuple)) and all(isinstance(item, (str, int, float)) and not isinstance(item, bool) for item in value):
        return tuple(str(item) for item in value)
    problems.append(f"{where} must be a word or a list of words")
    return ()


def _dependencies(value, problems):
    if not isinstance(value, list):
        problems.append("`dependencies:` must be a list of LaTeX package names")
        return ()
    reserved = TOP_KEYS | RESERVED_KEYS | FORMAT_TWO_KEYS | MODE_KEYS | {"dependencies", "resources", "engine", "profile"}
    names = []
    for name in value:
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]+", name) or name in (".", ".."):
            problems.append(f"`dependencies:` contains an invalid LaTeX package name: {name!r}")
        elif name.casefold() in reserved:
            problems.append(f"`dependencies:` package `{name}` collides with a kit key")
        elif name not in names:
            names.append(name)
    return tuple(names)


def _dependency_pins(data, dependencies, where, problems):
    pins = {}
    for name in dependencies:
        if name not in data:
            continue
        value = data[name]
        if not isinstance(value, (str, int, float)) or isinstance(value, bool) or not str(value).strip():
            problems.append(f"{where}: `{name}:` must name a package version")
        else:
            pins[name] = str(value).strip()
    return pins


def _relative(text: str, folder: Path, where: str, problems: list[str], must_exist: bool = True) -> Path | None:
    """`text` as a path inside ``folder`` (never absolute, never leaving it), or None with the fault added to ``problems``."""
    if not text.strip():
        problems.append(f"{where} has an empty path")
        return None
    spelled = text.replace("\\", "/")
    if PurePosixPath(spelled).is_absolute() or PureWindowsPath(text).is_absolute() or PureWindowsPath(text).drive or spelled.startswith("~"):
        problems.append(f"{where}: {text!r} is not relative to the kit's folder")
        return None
    if ".." in PurePosixPath(spelled).parts:
        problems.append(f"{where}: {text!r} leaves the kit's folder")
        return None
    path = folder / spelled
    if must_exist and not path.is_file():
        problems.append(f"{where}: {text!r} is not a file in the kit's folder")
        return None
    return path


def _files(value, folder: Path, where: str, problems: list[str], resources=(), report_folders=()) -> tuple[Path, ...]:
    found = []
    for item in _strings(value, where, problems):
        if not resources:
            found.append(_relative(item, folder, where, problems))
            continue
        path = _relative(item, folder, where, problems, must_exist=False)
        if path is None:
            continue
        name = path.relative_to(folder)
        try:
            hit = resource_file((name,), (*report_folders, folder, *resources) if bare_name(name) else (folder,))
        except KitError as error:
            problems.append(f"{where}: {error}")
            continue
        if hit is None:
            problems.append(f"{where}: {item!r} is not a file in the kit's folder")
        else:
            found.append(hit)
    return tuple(path for path in found if path is not None)


def contains_path(folder: Path, path: Path) -> bool:
    """Check the resolved path, including all symlink targets."""
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def bare_name(path: Path) -> bool:
    return len(path.parts) == 1 and path.name != ".." and not PureWindowsPath(str(path)).drive and "\\" not in str(path)


def check_resource_path(folder: Path, path: Path, *, within: Path | None = None) -> None:
    """Check a resource against its search folder and, if given, the folder's owner."""
    if (within is not None and not contains_path(within, folder)) or not contains_path(folder, path):
        raise KitError(f"{path.name}: resource leaves its search folder {folder}; refused")


def resource_file(names, folders) -> Path | None:
    """First file in shelf order, with name variants tried within each shelf."""
    for folder in dict.fromkeys(folders):
        for name in names:
            path = folder / name
            if path.is_file():
                check_resource_path(folder, path)
                return path
    return None


def _resource_folders(value, folder: Path, problems: list[str]) -> tuple[Path, ...]:
    where = "`resources:`"
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        problems.append(f"{where} must be a list of folder names")
        return ()
    found = []
    for item in value:
        path = _relative(item, folder, where, problems, must_exist=False)
        if path is None:
            continue
        if not contains_path(folder, path):
            problems.append(f"{where}: {item!r} leaves the kit's folder")
        elif not path.is_dir():
            problems.append(f"{where}: {item!r} is not a folder in the kit")
        else:
            found.append(path)
    return tuple(found)


def _yaml(path: Path):
    try:
        from pdfmd_yaml_support import yaml
    except ImportError:
        raise KitError(f"{path}: reading a .kit file needs PyYAML (pip install pyyaml)", path) from None
    if yaml is None:
        raise KitError(f"{path}: reading a .kit file needs YAML support (reinstall pdfmd-cli)", path)
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise KitError(f"{path}: cannot be read ({error.strerror or error})", path) from None
    except (UnicodeDecodeError, yaml.YAMLError) as error:
        first = str(error).strip().splitlines()[0] if str(error).strip() else "not valid YAML"
        raise KitError(f"{path}: not valid YAML ({first})", path) from None


def kit_kind(data: dict, problems: list[str]) -> str:
    """Check a declared kind before any caller can consume the kit's build inputs."""
    kind = data.get("kind", "template")
    if not isinstance(kind, str):
        problems.append("`kind:` must be a string")
    elif kind in UNSUPPORTED_KINDS:
        problems.append(f"`kind: {kind}`: this kind is not supported by this pdfmd yet")
    elif kind not in ("template", "engine"):
        problems.append(f"`kind:` unknown kind {kind!r}")
    elif kind == "engine" and data.get("kit-format") != 2:
        problems.append("`kind: engine` requires `kit-format: 2`")
    return kind if not problems else "template"


def _manifest_fields(data: dict, problems: list[str]) -> dict:
    fields = {}
    for key in ("requires", "provides", "install", "tier"):
        if key in data:
            value = data[key]
            expected = str if key == "tier" else dict
            if isinstance(value, expected):
                fields[key] = value
            else:
                problems.append(f"`{key}:` must be a {'string' if expected is str else 'mapping'}")
    return fields


def load_kit(path: Path, extra_aliases: dict | None = None, *, package_folder: Path | None = None,
             report_folders: tuple[Path, ...] = ()) -> Kit:
    """The kit of the `.kit` file ``path``, checked. ``extra_aliases`` ({mode: [alias, ...]}) are names a user added without
    editing the kit (the config's `kits:` entry). A TeX lookup supplies the style file's folder for the version fallback.
    Raises KitError listing every fault found, not just the first."""
    path = Path(path)
    data = _yaml(path)
    if not isinstance(data, dict):
        raise KitError(f"{path}: a .kit file is a mapping (kit-format: {FORMAT}, name: ...); this one is not", path)
    problems: list[str] = []
    warnings: list[str] = []
    if "profile" in data:
        from pdfmd_base import core

        core.load_package("pdfmd_profile").ignore(path, data.pop("profile"))
    if "kit-format" not in data:
        raise KitError(f"{path}: no `kit-format:`; write `kit-format: {FORMAT}` as the first line", path)
    declared = data["kit-format"]
    if isinstance(declared, bool) or not isinstance(declared, int) or declared < 1:
        raise KitError(f"{path}: `kit-format:` must be a whole number (this pdfmd reads {FORMAT})", path)
    if declared > FORMAT:
        raise KitError(f"{path}: kit-format {declared} needs a newer pdfmd (this one reads kit-format {FORMAT}); "
                       "pip install --upgrade pdfmd-cli", path)
    kind = kit_kind(data, problems)
    known_keys = TOP_KEYS | RESERVED_KEYS | (FORMAT_TWO_KEYS if declared == 2 else set())
    resources_allowed = declared == 2 and kind == "template" and not problems
    if resources_allowed:
        known_keys |= {"resources"}
    if kind == "engine":
        known_keys |= {"engine"}
    dependencies = ()
    if kind == "template" and "dependencies" in data:
        dependencies = _dependencies(data["dependencies"], problems)
        known_keys |= {"dependencies", *dependencies}
    for key in data:
        if key not in known_keys:
            warnings.append(f"{path}: unknown key `{key}` (ignored)")
    manifest = _manifest_fields(data, problems) if declared == 2 else {}
    if kind == "engine":
        from .engine import read_card

        try:
            manifest["engine"] = read_card(data.get("engine"))
        except ValueError as error:
            problems.append(str(error))
    folder = path.parent
    resources = _resource_folders(data["resources"], folder, problems) if resources_allowed and "resources" in data else ()
    name = data.get("name", folder.name if folder.name else path.stem)
    if not isinstance(name, (str, int, float)) or isinstance(name, bool) or not str(name).strip() or not normalise(name):
        problems.append("`name:` must be a word")
        name = folder.name
    if kind == "engine" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", str(name)):
        problems.append("`name:` of an engine card must be one engine word (letters, digits, `_`, `.`, `+`, `-`): "
                        "it is what `-e` and `pdf-engine` use, and a comma splits a list")
    version = data.get("version", "")
    version = "" if version is None else str(version)
    description = data.get("description", "")
    description = description if isinstance(description, str) else ""
    package = data.get("package", "")
    if package is None:
        package = ""
    if not isinstance(package, str) or (package and not re.fullmatch(r"[A-Za-z0-9_.+-]+", package)):
        problems.append("`package:` must be the name of one LaTeX package (letters, digits, - _ . +)")
        package = ""
    modes: dict[str, Mode] = {}
    seen: dict[str, str] = {}
    raw_modes = data.get("modes", {})
    if raw_modes is None:
        raw_modes = {}
    if not isinstance(raw_modes, dict):
        problems.append("`modes:` must be a mapping of mode name -> its settings")
        raw_modes = {}
    extra = extra_aliases or {}
    for raw_name, raw in raw_modes.items():
        mode_name = str(raw_name)
        where = f"mode `{mode_name}`"
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            problems.append(f"{where} must be a mapping (options:, aliases:, defaults:, metadata:, latex:)")
            continue
        for key in raw:
            if key not in MODE_KEYS and key not in dependencies:
                warnings.append(f"{path}: unknown key `{key}` in {where} (ignored)")
        aliases = _strings(raw.get("aliases"), f"{where}: `aliases:`", problems)
        for given, aliased in extra.items():
            if normalise(given) == normalise(mode_name):
                aliases += _strings(aliased, f"the config's aliases of mode `{mode_name}`", problems)
        metadata = raw.get("metadata", {}) or {}
        if not isinstance(metadata, dict):
            problems.append(f"{where}: `metadata:` must be a mapping of front-matter keys")
            metadata = {}
        for word in (mode_name, *aliases):
            key = normalise(word)
            if not key:
                problems.append(f"{where}: an empty name")
            elif key in seen and seen[key] != mode_name:
                problems.append(f"{where}: `{word}` is also a name of mode `{seen[key]}`")
            else:
                seen[key] = mode_name
        modes[mode_name] = Mode(
            name=mode_name, aliases=aliases, options=_strings(raw.get("options"), f"{where}: `options:`", problems),
            defaults=_files(raw.get("defaults"), folder, f"{where}: `defaults:`", problems, resources, report_folders),
            metadata=metadata,
            latex=_strings(raw.get("latex"), f"{where}: `latex:`", problems),
            description=raw.get("description", "") if isinstance(raw.get("description", ""), str) else "",
            dependency_pins=_dependency_pins(raw, dependencies, where, problems))
    default_mode = data.get("default-mode", "")
    default_mode = "" if default_mode is None else str(default_mode)
    if default_mode:
        match = [mode for mode in modes.values() if mode.answers_to(default_mode)]
        if match:
            default_mode = match[0].name
        else:
            problems.append(f"`default-mode: {default_mode}` is not one of the modes ({', '.join(modes) or 'none'})")
            default_mode = ""
    metadata = data.get("metadata", {}) or {}
    if not isinstance(metadata, dict):
        problems.append("`metadata:` must be a mapping of front-matter keys")
        metadata = {}
    helper = {}
    for block in HELPER_BLOCKS:
        if block in data and data[block] is not None:
            if isinstance(data[block], (dict, list)):
                helper[block] = data[block]
            else:
                problems.append(f"`{block}:` must be a mapping" if block != "draft-skip" else "`draft-skip:` must be a mapping")
    carry = []
    for item in _strings(data.get("carry"), "`carry:`", problems):
        if _relative(item.rstrip("/"), folder, "`carry:`", problems, must_exist=False) is not None:
            carry.append(item)
    no_auto: list[str] = []
    given = data.get("no-auto")
    if given is True or (isinstance(given, str) and given.casefold() in ("true", "yes", "all")):
        warnings.append(f"{path}: `no-auto:` names the kinds to switch off ({', '.join(KIT_NO_AUTO_KINDS)}), not everything (ignored)")
    elif given not in (None, False):
        for item in _strings(given, "`no-auto:`", problems):
            if item in KIT_NO_AUTO_KINDS:
                if item not in no_auto:
                    no_auto.append(item)
            else:
                warnings.append(f"{path}: `no-auto: {item}` is not something a kit can switch off (it may name "
                                f"{', '.join(KIT_NO_AUTO_KINDS)}); ignored")
    markup_off: list[str] = []
    for item in _strings(None if data.get("markup-off") is False else data.get("markup-off"), "`markup-off:`", problems):
        for word in item.replace(",", " ").casefold().split():        # a list, or one string with commas, as `markup:` takes
            if word not in markup_off:
                markup_off.append(word)
    latex = _strings(data.get("latex"), "`latex:`", problems)
    lua = _files(data.get("lua"), folder, "`lua:`", problems, resources, report_folders)
    defaults = _files(data.get("defaults"), folder, "`defaults:`", problems, resources, report_folders)
    dependency_pins = _dependency_pins(data, dependencies, "kit root", problems)
    if problems:
        raise KitError([f"{path}: {problem}" for problem in problems], path)
    if not version and package:
        version = package_file_version(package_folder if package_folder is not None else folder, package)
    return Kit(path=path, folder=folder, name=str(name), version=version, description=description, package=package,
               default_mode=default_mode, modes=modes, latex=latex, lua=lua, defaults=defaults, metadata=metadata,
               helper=helper, carry=tuple(carry), no_auto=tuple(no_auto), markup_off=tuple(markup_off),
               warnings=tuple(warnings), format=declared, kind=kind, resources=resources,
               dependencies=dependencies, dependency_pins=dependency_pins, **manifest)


def package_file_version(folder: Path, package: str) -> str:
    """The version a kit's own `<package>.sty` announces in its `\\ProvidesPackage{package}[date vX.Y.Z ...]` line, or "" (no
    such file, no such line). A kit that leaves `version:` out takes it from here, so it cannot go stale at a release."""
    try:
        text = (Path(folder) / f"{package}.sty").read_text(encoding="utf-8-sig")
    except OSError:
        return ""
    provides = re.search(rf"\\ProvidesPackage\{{{re.escape(package)}\}}\[([^\]]*)\]", text)
    version = re.search(r"\bv(\d+(?:\.\d+)*[a-zA-Z]*)\b", provides.group(1)) if provides else None
    return version.group(1) if version else ""


def resolve_mode(kit: Kit, text) -> Mode | None:
    """The mode ``text`` names (by name or alias), ``kit.default_mode`` for no text, None when the kit has no mode to give.
    An unknown mode raises KitError listing the modes."""
    if text is None or not str(text).strip():
        return kit.modes.get(kit.default_mode) if kit.default_mode else None
    for mode in kit.modes.values():
        if mode.answers_to(text):
            return mode
    known = "; ".join(f"{mode.name}" + (f" ({', '.join(mode.aliases)})" if mode.aliases else "") for mode in kit.modes.values())
    raise KitError(f"kit `{kit.name}` has no mode `{text}`" + (f" (its modes: {known})" if known else " (it has no modes)"), kit.path)
