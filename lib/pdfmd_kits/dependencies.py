"""Resolve declared TeX dependencies from local files and the installed TeX tree.

The core seam supplies `atomic_write_bytes`, `cache_root`, `display_path`
and `auto_disabled`.
"""

from __future__ import annotations

import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from pdfmd_base import core
from pdfmd_log import emit

from .kitfile import contains_path
from .locate import installed_resources
from .versions import PackageVersion, package_version


@dataclass(frozen=True)
class Copy:
    path: Path
    version: PackageVersion
    installed: bool
    bundled: bool

    def rank(self):
        return self.version.rank(), self.installed

    def describe(self):
        return f"{core.display_path(self.path)} ({self.version.describe() or 'version unknown'})"


@dataclass(frozen=True)
class Selection:
    winner: Copy | None
    pin: str | None
    matched: bool
    copies: tuple[Copy, ...]


def kit_dependency_paths(item, filename):
    """Candidate styles directly in the kit and below its declared resource paths."""
    kit = item.kit
    for folder in (kit.folder, item.package_folder, *kit.resources):
        path = folder / filename
        if contains_path(folder, path):
            yield path
    for name in kit.carry:
        path = kit.folder / name
        if not contains_path(kit.folder, path):
            continue
        if path.is_dir():
            for candidate in sorted(path.rglob(filename)):
                if contains_path(path, candidate):
                    yield candidate
        elif path.name == filename:
            yield path


def choices(kits, folders, no_auto, budget):
    declarations = {}
    for item in kits:
        for name in item.kit.dependencies:
            declarations.setdefault(name, []).append(item)
    if not declarations:
        return {}
    filenames = {name + ".sty" for name in declarations}
    texinputs = os.environ.get("TEXINPUTS", "")
    named, installed = {}, {}
    if not core.auto_disabled(no_auto, "kpsewhich"):
        if texinputs:
            named = installed_resources(filenames)
            installed = installed_resources(filenames, env={**os.environ, "TEXINPUTS": ""})
        else:
            installed = installed_resources(filenames)
    given_folders = [Path(os.path.expandvars(path)).expanduser()
                     for path in texinputs.split(os.pathsep) if path and not path.startswith("!!")]
    results = {}
    for name, declaring_kits in declarations.items():
        filename = name + ".sty"
        bundled = dict.fromkeys(path for item in declaring_kits for path in kit_dependency_paths(item, filename))
        paths = [*(folder / filename for folder in folders if contains_path(folder, folder / filename)),
                 *bundled,
                 *(folder.absolute() / filename for folder in given_folders)]
        preferred = installed.get(filename)
        paths.extend(path for path in (named.get(filename), preferred) if path is not None)
        copies = {}
        for path in paths:
            try:
                if not path.is_file():
                    continue
                resolved = path.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            if resolved not in copies or path == preferred:
                copies[resolved] = Copy(path, package_version(path, budget), path == preferred, path in bundled)
        item = declaring_kits[0]
        pin = item.kit.dependency_pins.get(name)
        if item.mode:
            pin = item.mode.dependency_pins.get(name, pin)
        version = pin.casefold().removeprefix("v") if pin else ""
        pinned = [copy for copy in copies.values()
                  if version and copy.version.version.casefold() == version]
        winner = max(pinned or copies.values(), key=Copy.rank, default=None)
        results[filename] = Selection(winner, pin, bool(pinned), tuple(copies.values()))
    return results


def search_folder(document, selections, budget, *, bundled_fallbacks=None):
    """Stage selected styles and record their kit directories if staging fails."""
    payloads = {}
    for name, selection in selections.items():
        winner, pin, matched, copies = selection.winner, selection.pin, selection.matched, selection.copies
        if pin and not matched:
            available = ", ".join(copy.describe() for copy in copies) or "no copies"
            fallback = f"using {winner.describe()}" if winner else "continuing with the existing TeX search"
            emit("warning", "kit-dependency-pin-missing",
                 f"WARN  kit-dependency-pin-missing: {name} has no copy matching {pin!r}. "
                 f"Found {available}; {fallback}.", file=sys.stderr, source=document)
        if winner is not None:
            try:
                payload = budget.read(winner.path, refusal_detail="Keeping the ordinary TeX search path and selected kit directories. ")
            except (OSError, RuntimeError) as error:
                emit("note", "kit-dependency-unreadable",
                     f"NOTE  kit-dependency-unreadable: cannot read {core.display_path(winner.path)} ({error}); "
                     "continuing with the existing TeX search and selected kit directories.", file=sys.stderr, source=document)
                payload = None
            if payload is not None:
                payloads[name] = payload
            elif bundled_fallbacks is not None and winner.bundled:
                bundled_fallbacks.append(str(winner.path.parent))
    if not payloads:
        return None
    digest = hashlib.sha256()
    for name, payload in sorted(payloads.items()):
        digest.update(name.encode("ascii") + b"\0" + hashlib.sha256(payload).digest())
    folder = core.cache_root() / "kit-dependencies" / digest.hexdigest()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name, payload in payloads.items():
            path = folder / name
            if not path.is_file():
                core.atomic_write_bytes(path, payload)
    except OSError as error:
        emit("note", "kit-dependency-unreadable",
             f"NOTE  kit-dependency-unreadable: cannot prepare the selected styles in {core.display_path(folder)} "
             f"({error}); continuing with the existing TeX search and selected kit directories.", file=sys.stderr, source=document)
        if bundled_fallbacks is not None:
            bundled_fallbacks.extend(str(selections[name].winner.path.parent) for name in payloads
                                     if selections[name].winner.bundled)
        return None
    return folder
