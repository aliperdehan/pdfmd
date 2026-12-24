"""The record a build leaves behind: one plain-text file per build, kept in a folder per document, so that whoever debugs
a failure reads what happened instead of building again.

Pure: no pdfmd import. The caller composes the text; this module keeps it safe to store and to share (the home folder
written as ``~``, a size cap that keeps the start and the end), names the files, writes them without a half-written file
ever being seen, and prunes: the newest ``keep`` records stay, and the newest failed one stays whatever its age, so a
later successful build never erases the evidence of a failure.

    folder/20261029-140533-ok.log
    folder/20261029-135901-failed.log
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG
from unicodedata import normalize

NAME = re.compile(r"^(\d{8}-\d{6})(?:-(\d+))?-(ok|failed)\.log$")
WRITTEN = re.compile(r"written:   ([0-9a-f]{64}) ([0-9a-f]{64})\n")
SOURCE = re.compile(r"source:    ([0-9a-f]{64})\n")


def output_key(path: Path) -> str:
    """Find candidate records even under a different spelling on a case-insensitive file system."""
    spelling = normalize("NFC", str(path.resolve()).casefold())
    return sha256(os.fsencode(spelling)).hexdigest()


def file_identity(info: os.stat_result) -> tuple[int, int, int | float | None]:
    birth = getattr(info, "st_birthtime", None)
    if os.name == "nt":
        birth = getattr(info, "st_birthtime_ns", info.st_ctime_ns)
    return info.st_dev, info.st_ino, birth


def output_fingerprint(path: Path) -> str | None:
    """Identify the written file and its contents. A byte-identical replacement is a different file."""
    def state(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    try:
        if not S_ISREG(path.stat().st_mode):
            return None
        with path.open("rb") as handle:
            before = os.fstat(handle.fileno())
            if not S_ISREG(before.st_mode):
                return None
            digest = sha256(repr(file_identity(before)).encode("ascii"))
            for block in iter(lambda: handle.read(128 * 1024), b""):
                digest.update(block)
            # Use handle metadata for both snapshots. On Windows the path
            # lookup can return different metadata for the same file.
            with path.open("rb") as current:
                if state(before) == state(os.fstat(current.fileno())):
                    return digest.hexdigest()
    except OSError:
        pass
    return None


def matching_outputs(paths: list[Path], roots: set[Path]) -> set[Path]:
    """Look at retained build records only. Older records lack a fingerprint and prove no ownership."""
    return set(output_sources(paths, roots))


def output_sources(paths: list[Path], roots: set[Path]) -> dict[Path, frozenset[str]]:
    """The outputs among ``paths``, each with the `output_key()` of every file it was made from. A record without `source:`
    lines (before 3.35.113) names the document only."""
    candidates = {}
    for path in paths:
        candidates.setdefault(output_key(path), set()).add(path)
    fingerprints = {}
    found = {}
    for root in roots if candidates else ():
        try:
            entries = list(root.glob("*/*.log"))
        except OSError:
            continue
        for entry in entries:
            if not NAME.fullmatch(entry.name):
                continue
            try:
                with entry.open(encoding="utf-8", errors="replace") as handle:
                    if handle.readline() != "pdfmd build record\n":
                        continue
                    line = handle.readline()
                    matched = set()
                    while match := WRITTEN.fullmatch(line):
                        line = handle.readline()
                        for path in candidates.get(match[1], set()) - found.keys():
                            if path not in fingerprints:
                                fingerprints[path] = output_fingerprint(path)
                            if fingerprints[path] == match[2]:
                                matched.add(path)
                    if not matched:
                        continue
                    sources = set()
                    while match := SOURCE.fullmatch(line):
                        sources.add(match[1])
                        line = handle.readline()
                    while not sources and line.strip():
                        if line.startswith("document:"):
                            sources.add(output_key(Path(line.partition(":")[2].strip()).expanduser()))
                        line = handle.readline()
                    found.update(dict.fromkeys(matched, frozenset(sources)))
                    if all(files <= found.keys() for files in candidates.values()):
                        return found
            except (OSError, RuntimeError):
                continue
    return found


def scrub_home(text: str, home: str) -> str:
    """``home`` (and its forward-slash spelling) written as ``~``, so a record can be pasted into a bug report."""
    if not home or home in ("/", "\\"):
        return text
    for spelling in {home, home.replace("\\", "/")}:
        text = text.replace(spelling, "~")
    return text


def clip(text: str, limit: int) -> str:
    """Keep the start and more of the end within the UTF-8 byte cap."""
    data = text.encode("utf-8", "replace")
    if limit <= 0 or len(data) <= limit:
        return text
    cut = len(data) - limit
    while True:
        marker = f"\n\n[... {cut} bytes cut out of the middle (build-log-max-size) ...]\n\n"
        room = limit - len(marker)
        if room <= 0:
            return marker[:limit]
        head = room // 3
        start = data[:head].decode("utf-8", "ignore")
        end = data[-(room - head):].decode("utf-8", "ignore")
        removed = len(data) - len(start.encode("utf-8")) - len(end.encode("utf-8"))
        if removed == cut:
            return start + marker + end
        cut = removed


def file_name(when: datetime, ok: bool, folder: Path) -> str:
    base = when.strftime("%Y%m%d-%H%M%S")
    kind = "ok" if ok else "failed"
    name, number = f"{base}-{kind}.log", 1
    while os.path.lexists(folder / name) or os.path.lexists(folder / (name + ".tmp")):
        number += 1
        name = f"{base}-{number}-{kind}.log"
    return name


def records(folder: Path) -> list[Path]:
    """The records of ``folder``, newest first."""
    try:
        found = [path for path in folder.iterdir() if NAME.match(path.name)]
    except OSError:
        return []

    def key(path: Path):
        match = NAME.match(path.name)
        return match.group(1), int(match.group(2) or 1)
    return sorted(found, key=key, reverse=True)


def newest(folder: Path, failed: bool = False) -> Path | None:
    for path in records(folder):
        if not failed or path.name.endswith("-failed.log"):
            return path
    return None


def newest_of(folders: list[Path], failed: bool = False) -> Path | None:
    """The newest record of several folders (the cache of the machine and the one beside the document)."""
    return newest_record(path for folder in folders if (path := newest(folder, failed)) is not None)


def newest_record(paths, failed: bool = False) -> Path | None:
    def key(path: Path):
        match = NAME.match(path.name)
        return match.group(1), int(match.group(2) or 1)

    return max((path for path in paths if not failed or path.name.endswith("-failed.log")), key=key, default=None)


def header_rows(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    break
                name, _, value = line.partition(":")
                if value and name and " " not in name.strip():
                    rows.setdefault(name.strip(), value.strip())
    except OSError:
        pass
    return rows


def prune(folder: Path, keep: int, *, check_path=None) -> None:
    """Keep the newest ``keep`` records and the newest failed one; delete the rest, by name."""
    if check_path is not None:
        check_path(folder)
    everything = records(folder)
    survivors = set(everything[:max(1, keep)])
    latest_failure = next((path for path in everything if path.name.endswith("-failed.log")), None)
    if latest_failure is not None:
        survivors.add(latest_failure)
    for path in everything:
        if path not in survivors:
            try:
                if check_path is not None:
                    check_path(path)
                path.unlink()
            except OSError:
                pass


def cache_destination(folder: Path):
    """Resolve the cache and record directory and retain their boundary for subsequent writes."""
    root = folder.parent.parent

    def resolve(path):
        try:
            try:
                return path.resolve(strict=True)
            except FileNotFoundError:
                return path.resolve()
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"{path} could not be resolved ({error})") from None

    boundary = resolve(root.parent)

    def inside(path):
        resolved = resolve(path)
        if not resolved.is_relative_to(boundary):
            raise ValueError(f"{path} resolves outside {boundary}")
        return resolved

    cache = inside(root)
    destination = inside(folder)
    inside(cache / "CACHEDIR.TAG")
    if cache.parent.name == ".cache":
        inside(cache.parent / ".gitignore")
    return cache, destination, inside


def write(folder: Path, text: str, ok: bool, keep: int, limit: int, when: datetime | None = None,
          home: str | None = None, *, check_path=None) -> Path:
    """Store ``text`` as the newest record of ``folder`` and prune the older ones; the path. May raise OSError."""
    when = when or datetime.now()
    home = str(Path.home()) if home is None else home
    if check_path is not None:
        check_path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    text = scrub_home(clip(text, limit), home)
    while True:
        path = folder / file_name(when, ok, folder)
        temporary = folder / (path.name + ".tmp")
        try:
            if check_path is not None:
                check_path(temporary)
            handle = temporary.open("x", encoding="utf-8", errors="replace", newline="\n")
        except FileExistsError:
            continue
        try:
            with handle:
                taken = os.path.lexists(path)    # a concurrent writer finished after file_name checked
                if not taken:
                    handle.write(text)
            if taken:
                if check_path is not None:
                    check_path(temporary)
                temporary.unlink()
                continue
            if check_path is not None:
                check_path(path)
                check_path(temporary)
            os.replace(temporary, path)
        except BaseException:
            try:
                if check_path is not None:
                    check_path(temporary)
                temporary.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            raise
        break
    prune(folder, keep, check_path=check_path)
    return path
