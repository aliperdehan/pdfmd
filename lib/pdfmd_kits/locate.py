"""Where a kit's and a package's files are: the folders a local LaTeX package keeps what it ships for pdfmd, what kpsewhich finds, the
`<package>-pdfmd.yaml` helper, the folders of the kits chosen for a document, `--kits`, the kits' header file (its place in the Pandoc
command, what the other header files say settled with the kits' lines, the file in the cache folder), and the files a kit carries.

Moved out of `pdfmd.py` unchanged (v3.33.22, SPLIT.md). `core` is the `pdfmd` module, bound when the module is first loaded (a stand-in in
`pdfmd.py` loads it on the first call; the first binding wins); the pdfmd names the code uses (`BUNDLE_SKIP_DIRS`, `KIT_HEADER_PREFIX`,
`VERBOSE_OUTPUT`, `active_kits`, `auto_disabled`, `cache_root`, `configured_kits`, `display_path`, `find_kit`, `header_argument_positions`,
`kit_cache`, `kit_explicit_sources`, `kit_locations`, `kit_preamble_kits`, `kit_writes_preamble`, `read_text_best_effort`, `run_probe`,
`which` and `yaml`, pdfmd's own optional import) are read as `core.X` when it runs. `VERBOSE_OUTPUT` is rebound by `main`, so it stays in
`pdfmd.py`; `core.cache_root`, `core.run_probe`, `core.which` and `core.VERBOSE_OUTPUT` are patched by tests as `pdfmd.X`.
`kit_package_folders`, which tests patch as `pdfmd.kit_package_folders`, is called only from `package_helper` in
`pdfmd_kitset`, which reads it through `core`.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_log import emit

from .discovery import package_kit_files, package_kit_places
from .kitfile import HELPER_BLOCKS, KitError, check_resource_path, contains_path, kit_kind


def package_places(folder: Path) -> list[Path]:
    """Where a local LaTeX package keeps what it ships for pdfmd: beside its `.sty`, else in an `office/` or a
    `pdfmd/` folder there."""
    return [folder, folder / "office", folder / "pdfmd"]


def kpsewhich_locate(names: list[str], cwd: str | None = None, **options) -> dict[str, Path]:
    """{name: path} of the files TeX finds, one kpsewhich call for all of them (a missing name is left out). TeX looks in the
    current folder first; `cwd` runs the search from another one."""
    kpsewhich = core.which("kpsewhich")
    if not kpsewhich or not names:
        return {}
    done = core.run_probe([kpsewhich, "--", *names], cwd=cwd, **options)
    found: dict[str, Path] = {}
    for line in (done.stdout if done else "").splitlines():
        if line.strip():
            found.setdefault(Path(line.strip()).name, Path(line.strip()))
    return found


def installed_resources(names, **options):
    """Look up shared files away from the report folder, where local copies win."""
    from tempfile import TemporaryDirectory

    if not names:
        return {}
    with TemporaryDirectory(prefix="pdfmd-kpse-") as empty:
        return {name: path for name, path in core.kpsewhich_locate(sorted(names), empty, **options).items()
                if name in names and path.is_absolute() and path.is_file()}


def _check_helper_path(folder: Path, root: Path, path: Path) -> None:
    try:
        check_resource_path(root, path, within=folder)
    except KitError as error:
        raise SystemExit(str(error)) from None


def read_package_helper(folder: Path, package: str, *, shelves=(), checked=False, folded=True) -> tuple[dict, Path] | None:
    """The first sidecar file, else the helper blocks of the package's kit, as (mapping, path) or None."""
    if core.yaml is None:
        return None
    name = f"{package}-pdfmd.yaml"
    candidates = [(folder / name, folder)]
    for place in package_kit_places(folder)[1:]:
        candidates.extend(((place / name, folder), (place / "pdfmd.yaml", folder)))
    candidates.extend((shelf / name, shelf) for shelf in shelves)
    for candidate, root in candidates:
        if candidate.is_file():
            if checked:
                _check_helper_path(folder, root, candidate)
            try:
                data = core.yaml.safe_load(candidate.read_text(encoding="utf-8"))
            except (OSError, core.yaml.YAMLError):
                return None
            return (data, candidate) if isinstance(data, dict) else None
    return _folded_package_helper(folder, package, checked=checked) if folded else None


def _folded_package_helper(folder: Path, package: str, *, checked=False) -> tuple[dict, Path] | None:
    files = package_kit_files(folder)
    if not files:
        return None
    kit = files[0]
    if checked:
        _check_helper_path(folder, kit.parent, kit)
    try:
        data = core.yaml.safe_load(kit.read_text(encoding="utf-8-sig"))
    except (OSError, core.yaml.YAMLError):
        return None
    if isinstance(data, dict) and str(data.get("package") or "").casefold() == package.casefold():
        problems: list[str] = []
        kind = kit_kind(data, problems)
        if problems:
            emit("warning", "kit-invalid", f"WARN  {kit}: {problems[0]}", file=sys.stderr)
            return None
        if kind == "engine":
            return None
        return {key: data[key] for key in (*HELPER_BLOCKS, "lua") if key in data}, kit
    return None


def _report_package_helper(kit, folder: Path) -> None:
    package = kit.package
    helper = read_package_helper(folder, package, checked=bool(kit.resources), folded=not kit.resources)
    if helper is None and kit.resources:
        helper = read_package_helper(kit.folder, package, shelves=kit.resources, checked=True)
    if helper is None:
        return
    data, path = helper
    if path.suffix == ".yaml":
        print(f"  helper    {core.display_path(path)} (sidecar)")
        folded = _folded_package_helper(folder, package, checked=bool(kit.resources))
        if folded and folded[0]:
            print(f"  ignored   helper blocks in {core.display_path(folded[1])}")
    elif data:
        print(f"  helper    {core.display_path(path)} (kit blocks: {', '.join(data)})")


def kit_package_folders(package: str, document: Path | None = None, no_auto=None) -> list[Path]:
    """The folders of the kits chosen for ``document`` that ship `<package>.sty` (the kit names its package)."""
    chosen = [item for item in core.active_kits(document, no_auto=no_auto) if item.kit.package]
    if not chosen:
        return []
    from pdfmd_kits import normalise
    return [item.package_folder for item in chosen if normalise(item.kit.package) == normalise(package)]


def kit_install_record(folder: Path) -> dict | None:
    """What `--install kit` recorded about the kit in ``folder`` (where it came from), or None."""
    from pdfmd_kits.install import read_record
    return read_record(folder)


def _manifest_lines(kit):
    if kit.format == 2:
        yield "kind", kit.kind
        if kit.engine is not None:
            from .engine import route_label

            role = "PDF engine" if "pdf" in kit.engine.gives else "converter card"
            yield "role", f"{role} ({route_label(kit.engine)})"
        for field in ("requires", "provides", "install", "tier"):
            value = getattr(kit, field)
            if value:
                yield field, value
        if kit.resources:
            yield "resources", ", ".join(path.relative_to(kit.folder).as_posix() for path in kit.resources)
    if kit.dependencies:
        yield "dependencies", ", ".join(kit.dependencies)
    if kit.dependency_pins:
        yield "pins", _pin_list(kit.dependency_pins)


def _pin_list(pins):
    return ", ".join(f"{name}: {version}" for name, version in pins.items())


def _report_resource_duplicates(kit) -> None:
    first = {}
    for shelf in dict.fromkeys(kit.resources):
        try:
            paths = sorted(shelf.iterdir())
        except OSError as error:
            emit("warning", "kit-resource-folder",
                 f"WARN  kits: could not read resource folder {core.display_path(shelf)} ({error.strerror or error})",
                 file=sys.stderr)
            continue
        for path in paths:
            if not contains_path(shelf, path):
                continue
            try:
                if not path.is_file():
                    continue
            except OSError as error:
                emit("warning", "kit-resource-file",
                     f"WARN  kits: could not check resource file {core.display_path(path)} ({error.strerror or error})",
                     file=sys.stderr)
                continue
            original = first.setdefault(path.name, shelf)
            if original != shelf:
                if path.suffix == ".sty" and path.stem in kit.dependencies:
                    continue
                emit("note", "kit-resource-shadow",
                     f"  NOTE {path.name} is in {original.relative_to(kit.folder).as_posix()} and "
                     f"{shelf.relative_to(kit.folder).as_posix()}; the first resource folder wins")


def _warn_kit_check(reference: str, error: OSError) -> None:
    path = f" ({core.display_path(Path(error.filename))})" if error.filename else ""
    emit("warning", "kit-check", f"WARN  kits: could not check {reference}{path}: {error.strerror or error}", file=sys.stderr)


def kits_report(names: list[str], no_auto: list[str] | None = None) -> bool:
    """`--kits [NAME|PATH ...]`: the kits there are (name, version, modes, where), or each named kit in full."""
    from pdfmd_kits import KitError, list_kits, load_kit

    from .discovery import bundled_card_location

    base = Path.cwd().resolve()
    ok = True
    if names:
        for reference in names:
            try:
                found = core.find_kit(reference, base, no_auto, include_bundled=True)
                kit = load_kit(found.path, found.aliases, package_folder=found.package_folder)
            except KitError as error:
                emit("error", "kit-load-failed", f"ERROR  {error}", file=sys.stderr)
                ok = False
                continue
            except OSError as error:
                _warn_kit_check(reference, error)
                continue
            print(f"{kit.name} {kit.version}".rstrip() + (f"  {kit.description}" if kit.description else ""))
            print(f"  kit file  {core.display_path(found.path)}  ({found.source}{', cached' if found.cached else ''})")
            for label, value in _manifest_lines(kit):
                print(f"  {label:<9} {value}")
            _report_resource_duplicates(kit)
            if found.shadowed:
                ignored = ", ".join(core.display_path(path) for path in found.shadowed)
                emit("warning", "kit-shadowed", f"WARN  package kit: using {core.display_path(found.path)}; ignoring {ignored}", file=sys.stderr)
            record = kit_install_record(found.folder)
            if record:
                print(f"  from      {record.get('source', '?')}" + (f"@{record['ref']}" if record.get("ref") else "")
                      + (f" {record['commit'][:10]}" if record.get("commit") else "") + f"  (installed {record.get('installed', '?')[:10]})")
            if kit.engine is not None:
                from .engine import shown_command

                print(f"  runs      {shown_command(kit.engine, kit.engine.command)}")
                if kit.engine.version_regex:
                    print(f"  version   {shown_command(kit.engine, kit.engine.version_probe)}")
            if kit.package:
                print(f"  package   {kit.package}")
            for mode in kit.modes.values():
                names_of = f"{mode.name}" + (f" ({', '.join(mode.aliases)})" if mode.aliases else "")
                print(f"  mode      {names_of}" + ("  [default]" if mode.name == kit.default_mode else "")
                      + (f"  options: {', '.join(mode.options)}" if mode.options else "")
                      + (f"  pins: {_pin_list(mode.dependency_pins)}" if mode.dependency_pins else ""))
            for label, value in (("lua", kit.lua), ("defaults", kit.defaults)):
                if value:
                    print(f"  {label:<9} {', '.join(item.name for item in value)}")
            if kit.package:
                try:
                    _report_package_helper(kit, found.package_folder or kit.folder)
                except OSError as error:
                    _warn_kit_check(f"{kit.name} package helper", error)
                except SystemExit as error:  # the shared helper refuses paths outside a shelved kit
                    emit("error", "kit-helper-path", f"ERROR  {error}", file=sys.stderr)
                    ok = False
            elif kit.helper:
                print(f"  helper    {', '.join(kit.helper)}")
            if kit.carry:
                print(f"  carries   {', '.join(kit.carry)}")
            if kit.no_auto:
                print(f"  no-auto   {', '.join(kit.no_auto)}")
            if kit.markup_off:
                print(f"  markup-off {', '.join(kit.markup_off)}")
            for warning in kit.warnings:
                emit("warning", "kit-manifest-warning", f"WARN  {warning}", file=sys.stderr)
        return ok
    locations = [*core.kit_locations(base, no_auto), bundled_card_location()]
    cache = core.kit_cache() if not (core.auto_disabled(no_auto, "kit") or core.auto_disabled(no_auto, "kpsewhich")) else None
    rows = list_kits(locations, cache)
    for path, _ in core.configured_kits():
        if not path.is_dir():
            emit("warning", "kit-folder-missing", f"WARN  kits: {core.display_path(path)} (in the config) is not a folder", file=sys.stderr)
    for found in rows:
        try:
            kit = load_kit(found.path, found.aliases, package_folder=found.package_folder)
        except KitError as error:
            emit("error", "kit-manifest-invalid", f"ERROR  {error.problems[0]}", file=sys.stderr)
            ok = False
            continue
        except OSError as error:
            _warn_kit_check(core.display_path(found.path), error)
            continue
        modes = ", ".join(mode.name + (f" ({', '.join(mode.aliases)})" if mode.aliases else "") for mode in kit.modes.values())
        record = kit_install_record(found.folder)
        origin = (f"\n{'':<26}from: {record.get('source', '?')}" + (f"@{record['ref']}" if record.get("ref") else "")) if record else ""
        print(f"{kit.name} {kit.version}".rstrip().ljust(24) + f"  {core.display_path(found.path)}  ({found.source}{', cached' if found.cached else ''})"
              + (f"\n{'':<26}modes: {modes}" if modes else "") + origin)
        for label, value in _manifest_lines(kit):
            print(f"{'':<26}{label}: {value}")
        for warning in kit.warnings:
            emit("warning", "kit-list-warning", f"WARN  {warning}", file=sys.stderr)
    if not rows:
        print("No kit found. A kit is a folder with a `.kit` file: put it in a kits/ folder beside your documents, or list its "
              "folder under `kits:` in the config file (pdfmd --setup). A named kit that only the TeX tree knows is found "
              "when a document selects it.")
    cards = core.registered_cards()
    converters = core.load_package("pdfmd_bridge.converters")
    for _, message in converters.listings(None, [], cards):
        print(message)
    engines = core.load_package("pdfmd_engines")
    from . import engine as adapter

    requested = core.ENGINE_CLI if core.ENGINE_CLI is not None else engines.configured_engine()
    pdf = adapter.pdf_names(requested, cards) or list(engines.default_engine_order(cards))
    pdf.extend(f"{name} (opt-in)" for name in adapter.opt_in_pdf_cards(cards, requested))
    print(f"Converters for pdf: {', '.join(pdf)}")
    return ok


def kit_header_insert(cmd: list[str], document: Path | None, metadata_files: list[Path]) -> bool:
    """Step 1: a place for the kit's header file, before every other header file but the code-wrapping one."""
    if not core.kit_writes_preamble(document, metadata_files):
        return False
    positions = [index for index, item in enumerate(cmd[:-1]) if item == "--include-in-header"]
    at = next((index for index in positions if not cmd[index + 1].endswith("code_wrap.tex")), len(cmd))
    cmd[at:at] = ["--include-in-header", str(core.tex_export_cache("tex") / (core.KIT_HEADER_PREFIX + "pending.tex"))]
    return True


def kit_header_settle(document: Path, kits: list, places: list[tuple[Path, str, bool]],
                      *, texts=None, annotate=True) -> tuple[str, list[str], list]:
    """(the text of the kits' header file, the text of each of ``places`` = (path, name for messages, explicit) once what a kit
    writes is settled in it, the events). Raises SystemExit where a kit and an explicit source contradict."""
    from pdfmd_kits import preamble
    if texts is None:
        texts = [core.read_text_best_effort(path) for path, _, _ in places]
    blocks: list[str] = []
    events = []
    for item in kits:
        kit, mode = item.kit, item.mode
        own = tuple(mode.options) if mode else ()
        foreign = frozenset(option for other in kit.modes.values() if other is not mode for option in other.options) - frozenset(own)
        lines = [*kit.latex, *(mode.latex if mode else ())]
        label = f"{kit.name}" + (f" {kit.version}" if kit.version else "") + (f" (mode {mode.name})" if mode else "")
        sources = [preamble.Source(name, text, explicit) for text, (_, name, explicit) in zip(texts, places)]
        try:
            result = preamble.resolve(label, kit.package, own, foreign, preamble.kit_inputs(lines), sources,
                                      annotate=annotate)
        except preamble.PreambleClash as error:
            raise UsageError(f"{document.name}: {error}")
        texts = result.texts
        events += result.events
        blocks.append("\n".join([f"% pdfmd: kit {label}; written by pdfmd, edit the kit, not this file",
                                *([preamble.package_line(kit.package, result.options)] if kit.package else []), *lines]))
    return "\n".join(blocks) + "\n", texts, events


def kit_cache_tex(prefix: str, text: str, digits: int) -> Path:
    """``text`` as a file of the cache folder named ``prefix`` and its content's hash (written once); SystemExit when the folder
    cannot be written."""
    path = core.tex_export_cache("tex") / f"{prefix}{hashlib.sha1(text.encode('utf-8')).hexdigest()[:digits]}.tex"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file():
            path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise SystemExit(f"cannot write the kit's preamble to {path} ({error.strerror or error})")
    return path


def kit_header_resolve(cmd: list[str], document: Path, metadata_files: list[Path], pandoc_options: list[str],
                       *, no_auto: list[str] | None = None) -> None:
    """Step 2: read the other header files, settle what they say twice with the kits' lines, write the kits' header file."""
    kits = core.kit_preamble_kits(document, metadata_files)
    pending = next((index for index, item in enumerate(cmd[:-1]) if item == "--include-in-header"
                    and Path(cmd[index + 1]).name == core.KIT_HEADER_PREFIX + "pending.tex"), None)
    if pending is None:
        return
    found = []                                           # (index, is the `=` form, path)
    for index, equals in core.header_argument_positions(cmd):
        raw = cmd[index].split("=", 1)[1] if equals else cmd[index]
        path = Path(raw)
        if not (path.name.startswith(core.KIT_HEADER_PREFIX) or path.name == "code_wrap.tex" or not path.is_file()):
            found.append((index, equals, path))
    explicit = core.kit_explicit_sources(document, [path for _, _, path in found], pandoc_options, metadata_files,
                                         no_auto=no_auto)
    places = [(path, core.display_path(path), flag) for (_, _, path), flag in zip(found, explicit)]
    body, texts, events = kit_header_settle(document, kits, places)
    for event in events:
        if event.warn:
            emit("warning", "kit-event", f"WARN  {event.id}  {event.message}", file=sys.stderr)
        elif core.VERBOSE_OUTPUT:
            emit("normal", event.id, f"AUTO {event.id}  {event.message}")
    for (index, equals, path), text in zip(found, texts):
        if text != core.read_text_best_effort(path):
            copy = kit_cache_tex(f"kit-{path.stem}-", text, 12)
            cmd[index] = f"--include-in-header={copy}" if equals else str(copy)
    cmd[pending + 1] = str(kit_cache_tex(core.KIT_HEADER_PREFIX, body, 16))


def kit_carried_files(kits: list, base: Path, limit: float, resources=()) -> tuple[dict[str, Path], list[dict], list[str]]:
    """The files the chosen ``kits`` take along (their `carry:` lists) as {name beside the document: path}, the manifest's record
    of each kit ({name, version, mode, package, carried}) and the notes to print. A named file keeps its path from the kit's
    folder; a named folder is carried by its files, which land beside the document (TeX and Pandoc look there first: a package
    that finds its logo by a bare name finds it again). A name the document's folder already holds is left to the folder."""
    files: dict[str, Path] = {}
    record: list[dict] = []
    notes: list[str] = []
    carried_size = 0
    for item in kits:
        kit = item.kit
        mine: dict[str, Path] = {}
        for entry in kit.carry:
            target = kit.folder / entry.rstrip("/")
            if kit.resources and target.exists() and not contains_path(kit.folder, target):
                raise SystemExit(f"{target.name}: resource leaves its search folder {kit.folder}; refused")
            if target.is_dir():
                found = sorted(path for path in target.rglob("*") if path.is_file()
                               and not any(part.startswith(".") or part in core.BUNDLE_SKIP_DIRS
                                           for part in path.relative_to(target).parts))
                pairs = [(path.name, path) for path in found]
            elif target.is_file():
                pairs = [(entry, target)]
            else:
                notes.append(f"NOTE  kit {kit.name}: `carry: {entry}` names nothing in {core.display_path(kit.folder)}; not carried")
                continue
            for name, path in pairs:
                if kit.resources and not contains_path(target if target.is_dir() else kit.folder, path):
                    raise SystemExit(f"{path.name}: resource leaves its search folder {target}; refused")
                if name in mine:
                    notes.append(f"NOTE  kit {kit.name}: {name} is named twice in `carry:`; the first is carried")
                elif name in files:
                    notes.append(f"NOTE  kit {kit.name}: {name} is also carried by another kit; the first is kept")
                elif not (base / name).exists():
                    mine[name] = path
        for owner, path in resources:
            if owner is item and path.name not in files and not (base / path.name).exists():
                mine[path.name] = path
        size = sum(path.stat().st_size for path in mine.values())
        if carried_size + size > limit:
            notes.append(f"WARN  kit {kit.name}: its {len(mine)} carried files would take the bundle over the "
                         f"{limit / 1048576:g} MB limit (pdfmd-options.bundle-max-mb); not carried")
            mine = {}
        else:
            carried_size += size
        files.update(mine)
        record.append({"name": kit.name, "version": kit.version or None, "mode": item.mode.name if item.mode else None,
                       "package": kit.package or None, "carried": sorted(mine)})
    return files, record, notes
