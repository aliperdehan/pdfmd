"""MDZip specification v1.2.2 link resolution (§9.3–§9.6, test `T-011`).

Resolves links from documents inside an `.mdz` archive or on a host filesystem against a
`HostModel` (or the real-disk `FilesystemHost` adapter). Has zero `pdfmd` core imports;
only `FilesystemHost` lazily uses `.container` and `.manifest`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
DRIVE_RE = re.compile(r"^[A-Za-z]:[/\\]")
_HEX = frozenset("0123456789abcdefABCDEF")
_UNSET = object()


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _is_mdz_name(name: str) -> bool:
    return len(name) >= 4 and name[-4:].isascii() and name[-4:].lower() == ".mdz"


def _dirname_parts(path: str) -> list[str]:
    if not path:
        return []
    parts = [_nfc(seg) for seg in path.split("/") if seg]
    return parts[:-1]


def _decode_segment(raw: str) -> str | None:
    """Percent-decode a single path segment once, validating hex, strict UTF-8 and forbidden chars."""
    if not raw:
        return ""
    buf = bytearray()
    index = 0
    length = len(raw)
    while index < length:
        ch = raw[index]
        if ch == "%":
            if index + 2 >= length:
                return None
            h1, h2 = raw[index + 1], raw[index + 2]
            if h1 not in _HEX or h2 not in _HEX:
                return None
            buf.append(int(h1 + h2, 16))
            index += 3
        else:
            buf.extend(ch.encode("utf-8"))
            index += 1
    try:
        decoded = bytes(buf).decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None
    if "/" in decoded or "\\" in decoded or any(ord(sign) < 32 or 127 <= ord(sign) < 160 for sign in decoded):
        return None
    return decoded


@dataclass(frozen=True)
class ArchiveEntrySet:
    """The entries and resolved entry point of an `.mdz` archive."""

    entries: tuple[str, ...]
    entry_point: str | None = None

    @cached_property
    def _by_name(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for entry in self.entries:
            found.setdefault(_nfc(entry), entry)
        return found

    def find(self, candidate: str) -> str | None:
        return self._by_name.get(_nfc(candidate))


@dataclass
class HostModel:
    """In-memory model of a host filesystem containing files, directories and `.mdz` archives."""

    files: frozenset[str] = field(default_factory=frozenset)
    directories: frozenset[str] = field(default_factory=frozenset)
    archives: dict[str, ArchiveEntrySet] = field(default_factory=dict)
    trust_root: str | None = None

    @classmethod
    def from_fixture(cls, data: dict) -> HostModel:
        archives: dict[str, ArchiveEntrySet] = {}
        for arc_path, info in (data.get("archives") or {}).items():
            archives[_nfc(arc_path)] = ArchiveEntrySet(
                entries=tuple(info.get("entries") or ()),
                entry_point=info.get("entryPoint"),
            )
        return cls(
            files=frozenset(_nfc(p) for p in (data.get("files") or ())),
            directories=frozenset(_nfc(p) for p in (data.get("directories") or ())),
            archives=archives,
            trust_root=_nfc(data["trustRoot"]) if isinstance(data.get("trustRoot"), str) else None,
        )

    def is_dir(self, path: str) -> bool:
        return _nfc(path) in self.directories

    def is_file(self, path: str) -> bool:
        return _nfc(path) in self.files

    def get_archive(self, path: str) -> ArchiveEntrySet | None:
        key = _nfc(path)
        if key in self.archives:
            return self.archives[key]
        for stored, entry_set in self.archives.items():
            if _nfc(stored) == key:
                return entry_set
        return None


class FilesystemHost(HostModel):
    """Real-disk adapter resolving files, directories and `.mdz` archives under ``root``."""

    def __init__(self, root: Path, trust_root: Path | None = None):
        self.root = Path(root).resolve()
        rel_trust: str | None = None
        if trust_root is not None:
            resolved_trust = Path(trust_root).resolve()
            try:
                rel = resolved_trust.relative_to(self.root).as_posix()
                rel_trust = "" if rel == "." else _nfc(rel)
            except ValueError:
                rel_trust = None
        super().__init__(frozenset(), frozenset(), {}, trust_root=rel_trust)
        self._archive_cache: dict[str, ArchiveEntrySet | None] = {}

    def _resolve_rel(self, rel: str) -> Path | None:
        if not rel or rel.startswith("/") or "\\" in rel:
            return None
        try:
            candidate = (self.root / rel).resolve()
        except (OSError, RuntimeError):
            return None
        try:
            candidate.relative_to(self.root)
        except ValueError:
            return None
        return candidate

    def is_dir(self, path: str) -> bool:
        target = self._resolve_rel(path)
        return target is not None and target.is_dir()

    def is_file(self, path: str) -> bool:
        target = self._resolve_rel(path)
        return target is not None and target.is_file()

    def get_archive(self, path: str) -> ArchiveEntrySet | None:
        key = _nfc(path)
        if key in self._archive_cache:
            return self._archive_cache[key]
        target = self._resolve_rel(path)
        if target is None or target.is_dir() or not target.is_file():
            self._archive_cache[key] = None
            return None
        from .container import Limits, MdzError, read, read_file
        from .manifest import NAME, Manifest, first_file, parse

        try:
            found = read(target, Limits())
            parsed = parse(read_file(found, NAME)) if NAME in found.files else Manifest()
            try:
                entry = first_file(found, parsed)
            except MdzError:
                entry = None
            entry_set = ArchiveEntrySet(entries=tuple(found.files.keys()), entry_point=entry)
        except (MdzError, OSError):
            entry_set = None
        self._archive_cache[key] = entry_set
        return entry_set


@dataclass(frozen=True)
class LinkOrigin:
    """Where a link originates: either inside an archive (``archive``, ``path``) or on the host (``host``)."""

    archive: str | None = None
    path: str | None = None
    host: str | None = None


@dataclass(frozen=True)
class LinkContext:
    """Policy and capability context for resolving a link.

    ``trust_root`` defaults to a private sentinel so omitting it inherits ``host.trust_root``,
    whereas passing ``trust_root=None`` explicitly means no trusted location.
    """

    host_location: bool = True
    outside_links: bool = True
    into_archive_links: bool = True
    trust_root: str | None = _UNSET  # type: ignore[assignment]
    allowed_paths: tuple[str, ...] = ()
    load_outside_resources: bool = False


@dataclass(frozen=True)
class ResolvedLink:
    """Result of resolving a link per MDZip v1.2.2 §9.3–§9.6.

    When ``reason == "denied"`` on a host target, ``target`` carries that normalized
    host path (relative to the host model root) so a caller can ask the user and pass
    it back in ``LinkContext(allowed_paths=(target,))``.
    """

    kind: str
    entry: str | None = None
    path: str | None = None
    archive: str | None = None
    fragment: str | None = None
    reason: str | None = None
    target: str | None = None


def _within_trust_root(path: str, trust_root: str | None) -> bool:
    if trust_root is None:
        return False
    norm_root = _nfc(trust_root).strip("/")
    if not norm_root:
        return True
    norm_path = _nfc(path).strip("/")
    return norm_path == norm_root or norm_path.startswith(norm_root + "/")


def _is_trusted(path: str, trust_root: str | None, allowed_paths: frozenset[str], use: str) -> bool:
    if _within_trust_root(path, trust_root):
        return True
    if use == "embed":
        return False
    return _nfc(path) in allowed_paths


def _walk_host(
    host_stack: list[str],
    remaining: list[str],
    *,
    trailing_slash: bool,
    fragment: str | None,
    host: HostModel,
    ctx: LinkContext,
    trust_root: str | None,
    allowed_paths: frozenset[str],
    use: str,
) -> ResolvedLink:
    for idx, seg in enumerate(remaining):
        if seg == ".":
            continue
        if seg == "..":
            if not host_stack:
                return ResolvedLink(kind="unresolved", reason="not-found")
            host_stack.pop()
            continue
        host_stack.append(seg)
        current = "/".join(host_stack)
        if _is_mdz_name(seg) and not host.is_dir(current):
            if not _is_trusted(current, trust_root, allowed_paths, use):
                return ResolvedLink(kind="unresolved", reason="denied", target=current)
            archive_set = host.get_archive(current)
            if archive_set is not None:
                if not ctx.into_archive_links:
                    return ResolvedLink(kind="unresolved", reason="unsupported")
                arc_remaining = remaining[idx + 1:]
                arc_stack: list[str] = []
                for aidx, aseg in enumerate(arc_remaining):
                    if aseg == ".":
                        continue
                    if aseg == "..":
                        if not arc_stack:
                            return ResolvedLink(kind="unresolved", reason="invalid")
                        arc_stack.pop()
                        continue
                    arc_stack.append(aseg)
                    if (
                        _is_mdz_name(aseg)
                        and aidx + 1 < len(arc_remaining)
                        and archive_set.find("/".join(arc_stack)) is not None
                    ):
                        return ResolvedLink(kind="unresolved", reason="nested-archive")
                if not arc_stack:
                    if archive_set.entry_point is not None:
                        return ResolvedLink(
                            kind="archive",
                            archive=current,
                            entry=archive_set.entry_point,
                            fragment=fragment,
                        )
                    return ResolvedLink(kind="unresolved", reason="not-found")
                if trailing_slash:
                    return ResolvedLink(kind="unresolved", reason="not-found")
                matched = archive_set.find("/".join(arc_stack))
                if matched is not None:
                    return ResolvedLink(kind="archive", archive=current, entry=matched, fragment=fragment)
                return ResolvedLink(kind="unresolved", reason="not-found")

    target = "/".join(host_stack)
    if not _is_trusted(target, trust_root, allowed_paths, use):
        return ResolvedLink(kind="unresolved", reason="denied", target=target)
    if trailing_slash:
        return ResolvedLink(kind="unresolved", reason="not-found")
    if host.is_file(target):
        return ResolvedLink(kind="host", path=target, fragment=fragment)
    return ResolvedLink(kind="unresolved", reason="not-found")


def resolve_link(
    link: str,
    origin: LinkOrigin,
    host: HostModel,
    *,
    context: LinkContext | None = None,
    use: str = "navigate",
) -> ResolvedLink:
    """Resolve ``link`` relative to ``origin`` against ``host`` under MDZip v1.2.2 §9.3–§9.6."""
    ctx = context if context is not None else LinkContext()
    trust_root = host.trust_root if ctx.trust_root is _UNSET else ctx.trust_root
    allowed_paths = frozenset(_nfc(p) for p in ctx.allowed_paths)

    if DRIVE_RE.match(link):
        return ResolvedLink(kind="unresolved", reason="invalid")

    if SCHEME_RE.match(link):
        return ResolvedLink(kind="url")

    # Split fragment BEFORE percent-decoding so `%23` stays part of the filename.
    if "#" in link:
        before_hash, fragment = link.split("#", 1)
    else:
        before_hash, fragment = link, None

    # Discard query string (after fragment has already been separated).
    path_part = before_hash.split("?", 1)[0]

    if not path_part:
        if origin.archive is not None:
            return ResolvedLink(kind="internal", entry=origin.path, fragment=fragment)
        return ResolvedLink(kind="host", path=origin.host, fragment=fragment)

    if path_part.startswith(("/", "\\")) or "\\" in path_part:
        return ResolvedLink(kind="unresolved", reason="invalid")

    trailing_slash = path_part.endswith("/")
    segments: list[str] = []
    for raw_seg in path_part.split("/"):
        decoded = _decode_segment(raw_seg)
        if decoded is None:
            return ResolvedLink(kind="unresolved", reason="invalid")
        if decoded == "":
            continue
        segments.append(_nfc(decoded))

    if origin.archive is not None:
        internal_stack = _dirname_parts(origin.path or "")
        for idx, seg in enumerate(segments):
            if seg == ".":
                continue
            if seg == "..":
                if internal_stack:
                    internal_stack.pop()
                else:
                    if not ctx.outside_links:
                        return ResolvedLink(kind="unresolved", reason="unsupported")
                    if not ctx.host_location:
                        return ResolvedLink(kind="unresolved", reason="no-host-location")
                    if use == "embed" and not ctx.load_outside_resources:
                        return ResolvedLink(kind="unresolved", reason="denied")
                    return _walk_host(
                        _dirname_parts(origin.archive),
                        segments[idx + 1:],
                        trailing_slash=trailing_slash,
                        fragment=fragment,
                        host=host,
                        ctx=ctx,
                        trust_root=trust_root,
                        allowed_paths=allowed_paths,
                        use=use,
                    )
            else:
                internal_stack.append(seg)

        if trailing_slash:
            return ResolvedLink(kind="unresolved", reason="not-found")
        archive_set = host.get_archive(origin.archive)
        if archive_set is None:
            return ResolvedLink(kind="unresolved", reason="not-found")
        matched = archive_set.find("/".join(internal_stack))
        if matched is not None:
            return ResolvedLink(kind="internal", entry=matched, fragment=fragment)
        return ResolvedLink(kind="unresolved", reason="not-found")

    return _walk_host(
        _dirname_parts(origin.host or ""),
        segments,
        trailing_slash=trailing_slash,
        fragment=fragment,
        host=host,
        ctx=ctx,
        trust_root=trust_root,
        allowed_paths=allowed_paths,
        use=use,
    )
