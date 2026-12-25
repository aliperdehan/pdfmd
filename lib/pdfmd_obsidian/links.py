"""Resolve Obsidian notes into ordinary Pandoc links before the writer runs."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from pdfmd_base import UsageError, core
from pdfmd_base import pandoc_run
from pdfmd_log import emit
from pdfmd_obsidian.properties import syntax_matches, write_syntax
from pdfmd_obsidian.wikilinks import wikilinks_as_text


_SUFFIXES = (".md", ".markdown")


def _inline_text(nodes):
    words = []
    for node in nodes:
        kind, content = node["t"], node.get("c")
        if kind == "Str":
            words.append(content)
        elif kind in ("Space", "SoftBreak", "LineBreak"):
            words.append(" ")
        elif kind in ("Code", "Math"):
            words.append(content[-1])
        elif kind in ("Link", "Image", "Span", "Quoted"):
            words.append(_inline_text(content[1]))
        elif isinstance(content, list) and all(isinstance(item, dict) for item in content):
            words.append(_inline_text(content))
    return "".join(words)


def _ast_nodes(document):
    if isinstance(document, list):
        for item in document:
            yield from _ast_nodes(item)
    elif isinstance(document, dict):
        yield document
        yield from _ast_nodes(document.get("c"))


def _read_headings(texts, reader):
    """Use the same reader and order as the build, including duplicate and explicit identifiers."""
    pandoc = core.which("pandoc")
    headings = [{} for _ in texts]
    if not pandoc:
        return headings
    marker = "pdfmdwikilinksourcebreak"
    while any(marker in text for text in texts):
        marker += "x"
    marked = []
    for index, text in enumerate(texts):
        marked.append((f"{marker}{index}\n\n" if index else "") + wikilinks_as_text(text).text)
    try:
        result = pandoc_run([pandoc, "-f", reader or "markdown", "-t", "json"],
                            input="\n\n".join(marked), capture_output=True, encoding="utf-8", timeout=120)
        if result.returncode:
            return headings
        blocks = json.loads(result.stdout)["blocks"]
    except (OSError, ValueError, subprocess.SubprocessError):
        return headings
    current = headings[0]
    for node in _ast_nodes(blocks):
        if node["t"] == "Para":
            text = _inline_text(node["c"])
            if text.startswith(marker) and text[len(marker):].isdigit():
                current = headings[int(text[len(marker):])]
        if node["t"] == "Header":
            _, (identifier, _, _), inlines = node["c"]
            if identifier:
                current.setdefault(_inline_text(inlines).casefold(), identifier)
                current.setdefault(identifier.casefold(), identifier)
    for names in headings:
        for title, identifier in list(names.items()):
            names.setdefault(" ".join(title.split()), identifier)
    return headings


def _block_syntax(texts, matches, headings):
    """Allocate one document-wide anchor per block and retain each note's local names."""
    used = {identifier for names in headings for identifier in names.values()}
    names = []
    converted = []
    for text, local_matches in zip(texts, matches):
        local, offsets = {}, {}
        for match in local_matches:
            if match.lastgroup != "block":
                continue
            name = match.group("identifier")
            identifier = name
            suffix = 1
            while identifier in used:
                identifier = f"{name}-{suffix}"
                suffix += 1
            used.add(identifier)
            local.setdefault(name, identifier)
            offsets[match.start()] = identifier
        names.append(local)
        converted.append(write_syntax(text, local_matches, offsets))
    return converted, names


def _reader_extensions(reader):
    return {word[1:]: word[0] for word in re.findall(r"[+-][^+-]+", reader or "")}


def _allows_spans(reader):
    effective = _span_reader(reader)
    base = re.split(r"[+-]", effective, maxsplit=1)[0]
    default = "+" if base == "markdown" else "-"
    return _reader_extensions(effective).get("bracketed_spans", default) == "+"


def _span_reader(reader):
    reader = reader or "markdown"
    base = re.split(r"[+-]", reader, maxsplit=1)[0]
    if base in ("gfm", "commonmark", "commonmark_x"):
        extensions = _reader_extensions(reader)
        for extension in ("attributes", "bracketed_spans"):
            if extension not in extensions:
                reader += "+" + extension
    return reader


@dataclass
class _LinkedNote:
    text: str | None
    metadata: list[Path]
    root: Path
    base_headings: list | None = None
    identifiers: dict = field(default_factory=dict)
    verifiable: dict = field(default_factory=dict)      # false for blocks where the reader has no anchors for them


def _unread_reason(error, note, root):
    if isinstance(error, UnicodeDecodeError):
        return "is not UTF-8 text (save it as UTF-8)"
    if isinstance(error, FileNotFoundError):
        return "is not there any more"
    if isinstance(error, PermissionError):
        return "may not be read (its permissions refuse it)"
    if isinstance(error, (OSError, RuntimeError, ValueError)):
        return f"cannot be read ({getattr(error, 'strerror', None) or error})"
    if not note.is_relative_to(root):
        return "is outside the vault or folder of this document (a link without the heading works)"
    return "is in a folder that pdfmd does not read, such as .git (a link without the heading works)"


class Links:
    def __init__(self, sources, texts, reader, target, output, title_auto, metadata_files):
        self.sources = [path.resolve() for path in sources]
        self.texts = texts
        self.reader = reader
        self.target = target
        self.output = output
        self.title_auto = title_auto
        self.metadata_files = metadata_files
        self.anchors = {}
        self.told = set()
        self.headings = None
        self.blocks = None
        self.external = {}
        self.external_reads = {}
        self.indexes = {}
        self.embed_hint_given = False
        self.target_depth_notes = set()
        self.metadata_refusals = set()

    def find(self, path, name):
        """(the note a name stands for or None, the notes that share the name)."""
        note = Path(name)
        if not note.name or note.is_absolute() or note.drive:
            return None, []
        names = (note,) if note.suffix.casefold() in _SUFFIXES else tuple(note.with_name(note.name + s) for s in _SUFFIXES)
        vault = core.vault_root(path)
        for folder in dict.fromkeys((path.parent, self.sources[0].parent, vault)):
            if folder is None:
                continue
            for candidate in names:
                found = folder / candidate
                if found.is_file():
                    return found.resolve(), []
        if len(note.parts) > 1:
            return None, []
        index = self.index(vault or self.sources[0].parent)
        matches = {found.resolve() for candidate in names for found in index.get(candidate.name.casefold(), ())}
        matches.update(source for source in self.sources if source.name.casefold() in {n.name.casefold() for n in names})
        return (matches.pop(), []) if len(matches) == 1 else (None, sorted(matches))

    def index(self, folder):
        """The files below a folder by their names, without those in hidden folders."""
        if folder not in self.indexes:
            index = {}
            for root, directories, files in os.walk(folder):
                directories[:] = [directory for directory in directories if not directory.startswith(".")]
                for file in files:
                    index.setdefault(file.casefold(), []).append(Path(root) / file)
            self.indexes[folder] = index
        return self.indexes[folder]

    def find_file(self, path, name):
        """(the file that is no note a name stands for, or None, the files that share the name), looked for as a note is.
        In a vault it stays inside it; a symbolic link there is linked as it stands, not as what it points to."""
        file = Path(name)
        if not file.name or file.is_absolute() or file.drive or file.suffix.casefold() in _SUFFIXES:
            return None, []
        vault = core.vault_root(path)
        for folder in dict.fromkeys((path.parent, self.sources[0].parent, vault)):
            if folder is None:
                continue
            found = Path(os.path.abspath(folder / file))
            if found.is_file() and (vault is None or found.is_relative_to(vault)):
                return found, []
        if len(file.parts) > 1:
            return None, []
        matches = {found.resolve(): found for found in self.index(vault or self.sources[0].parent).get(file.name.casefold(), ())
                   if found.is_file()}
        return (matches.popitem()[1], []) if len(matches) == 1 else (None, sorted(matches.values()))

    def tell_shared(self, path, name, candidates):
        if name.casefold() in self.told:
            return
        self.told.add(name.casefold())
        folder = core.vault_root(path) or self.sources[0].parent
        places = [found.relative_to(folder).as_posix() if found.is_relative_to(folder) else core.display_path(found)
                  for found in candidates]
        emit("warning", "wikilink-note-ambiguous",
             f"WARN  {core.display_path(path)}: wikilink [[{name}]] fits {len(places)} files: {', '.join(places)}. "
             f"It stays text; write the path to choose one, as in [[{places[0].removesuffix('.md')}]]",
             file=sys.stderr, source=path)

    def tell_heading(self, path, note, heading, text):
        """Say that a note has no such heading or block. One that its own text has (it became the title, or a partial build left
        it out) is not missing."""
        from .notes import UNCHECKED, Unresolved, _block, _section

        key = note, heading.casefold()
        if key in self.told or key in UNCHECKED:
            return
        try:
            _block(text, heading[1:]) if heading.startswith("^") else _section(text, heading)
        except Unresolved:
            kind, shown = ("block", heading) if heading.startswith("^") else ("heading", repr(heading))
            self.told.add(key)
            emit("warning", "wikilink-heading-missing",
                 f"WARN  {core.display_path(path)}: wikilink {kind} not found in {core.display_path(note)}: {shown}",
                 file=sys.stderr, source=path)

    def tell_unread(self, path, note, reason):
        """Say once per note why the links to its headings and blocks stay text."""
        try:
            info = note.stat()                      # one note, however a link spells its name on this disk
            key = "unread", (info.st_dev, info.st_ino) if info.st_ino else note
        except (OSError, ValueError):
            key = "unread", note
        if key in self.told:
            return
        self.told.add(key)
        emit("warning", "wikilink-note-unread",
             f"WARN  {core.display_path(path)}: a wikilink to a heading or block of {core.display_path(note)} stays text, "
             f"because the note {reason}", file=sys.stderr, source=path)

    def read_linked_note(self, path, note):
        api = core.load_package("pdfmd_serve.core")
        root = (core.vault_root(self.sources[0]) or self.sources[0].parent).resolve()
        try:
            note, _ = api.project_path(root, str(note))
            if not note.is_file():
                self.tell_unread(path, note, "is not there any more")
                return None
            if path not in self.external_reads:
                from pdfmd_config.limits import read_budget

                self.external_reads[path] = read_budget("wikilink-heading", path, self.metadata_files)
            payload = self.external_reads[path].read(note)
            if payload is None:
                return _LinkedNote(None, [], root)
            raw = payload.decode("utf-8-sig")
        except (api.ApiError, OSError, RuntimeError, ValueError) as error:
            self.tell_unread(path, note, _unread_reason(error, note, root))
            return None
        from pdfmd_reader.controls import repair_controls

        metadata = core.scaffold_metadata_files(
            note, None, named_path_allowed=lambda candidate, discovered=False: self.metadata_allowed(
                note, candidate, root, discovered=discovered))
        text = core.obsidian_source(repair_controls(raw), note, metadata, transclude=False)
        return _LinkedNote(text, metadata, root)

    def metadata_allowed(self, note, candidate, root, *, discovered=False):
        from pdfmd_config import ISOLATED
        from pdfmd_config.limits import trust_advice, trusted_roots, trusted_source

        if trusted_source(candidate, (root,)):
            return True
        try:
            configured = core.deferred("pdfmd_metadata", "chosen_global_metadata")(note, [], with_project=False)
        except UsageError:
            configured = None
        resolved = candidate.resolve()
        if (core.is_global_metadata(resolved)
                or configured is not None and resolved == configured.resolve()
                or not ISOLATED.get() and trusted_source(candidate, trusted_roots(note))):
            return True
        key = note, resolved
        if key not in self.metadata_refusals:
            self.metadata_refusals.add(key)
            if discovered:
                emit("note", "wikilink-metadata-discovery-outside",
                     f"NOTE  {core.display_path(note)}: `yaml: all` uses metadata "
                     f"{core.display_path(candidate)} outside the vault or document folder. "
                     f"Review the file before using {trust_advice(note, resolved)}.",
                     file=sys.stderr, source=note)
                return True
            emit("note", "wikilink-metadata-outside",
                 f"NOTE  {core.display_path(note)}: skipped named metadata {core.display_path(candidate)} outside "
                 f"the vault or document folder. To allow it, use {trust_advice(note, resolved)}.",
                 file=sys.stderr, source=note)
        return discovered

    def identifier(self, path, note, heading):
        is_block = heading.startswith("^")
        key = heading[1:] if is_block else heading.casefold()
        if note in self.sources:
            index = self.sources.index(note)
            if is_block:
                identifier = self.blocks[index].get(key)
            else:
                if self.headings is None:
                    self.headings = _read_headings(self.texts, self.reader)
                identifier = self.headings[index].get(key)
            if identifier is None and (not is_block or _allows_spans(self.reader)):
                self.tell_heading(path, note, heading, core.read_text_best_effort(note))
            return identifier
        scan = (path, note)
        if scan not in self.external:
            self.external[scan] = self.read_linked_note(path, note)
        linked = self.external[scan]
        if linked is None:
            return None
        if linked.text is None:
            return ""  # The read budget permits the link, but the fragment is unverified.
        if is_block not in linked.identifiers:
            from .notes import wikilink_heading_source, without_transclusion

            metadata = linked.metadata
            text = linked.text
            skipped_embeds = False
            target_depth = None
            total_limited = False
            if not is_block:
                text, skipped_embeds, target_depth, total_limited = wikilink_heading_source(
                    text, note, metadata, path, self.metadata_files, linked.root)
            base = text == linked.text
            if self.title_auto:
                text, _ = core.promote_bare_title(text, bool(metadata))
            with without_transclusion():
                reader, _ = core.resolve_from_format(note, None, metadata)
            headings = linked.base_headings if base else None
            if headings is None:
                headings = _read_headings([text], reader)
                if base:
                    linked.base_headings = headings
            identifiers = headings[0]
            if is_block:
                matches = list(syntax_matches(text)) if _allows_spans(reader) else []
                _, blocks = _block_syntax([text], [matches], headings)
                identifiers = blocks[0]
            linked.identifiers[is_block] = identifiers, skipped_embeds, target_depth, total_limited
            linked.verifiable[is_block] = not is_block or _allows_spans(reader)
        identifiers, skipped_embeds, target_depth, total_limited = linked.identifiers[is_block]
        identifier = identifiers.get(key)
        if identifier is None and total_limited:
            return ""
        if identifier is None and target_depth is not None:
            if note not in self.target_depth_notes:
                self.target_depth_notes.add(note)
                emit("note", "wikilink-target-embed-depth",
                     f"NOTE  {core.display_path(note)}: wikilink heading {heading!r} was not found within "
                     f"the target's embed-depth ({target_depth}); linking to the note without a fragment.",
                     file=sys.stderr, source=path)
            return ""
        if not identifier and skipped_embeds and not self.embed_hint_given:
            self.embed_hint_given = True
            emit("note", "wikilink-embed-depth",
                 f"NOTE  {core.display_path(note)}: wikilink heading {heading!r} may be in an embedded note. "
                 "Use --wikilink-embed-depth 1 and remove any project cap of 0.", file=sys.stderr, source=path)
        if identifier is None and not skipped_embeds and linked.verifiable[is_block]:
            self.tell_heading(path, note, heading, linked.text)
        return identifier

    def destination(self, path, name, heading):
        if name:
            note, shared = self.find(path, name)
            if not note and not shared:
                file, shared = self.find_file(path, name)
                if file:
                    return self.address(file, "#" + heading if heading else "", safe="#=&,")       # paper.pdf#page=3
            if shared:
                self.tell_shared(path, name, shared)
                return None
            if not note:
                if name.casefold() not in self.told:
                    self.told.add(name.casefold())
                    emit("warning", "wikilink-note-missing",
                         f"WARN  {core.display_path(path)}: wikilink note not found: {name}", file=sys.stderr)
                return None
        else:
            note = path
        if heading:
            identifier = self.identifier(path, note, heading)
            if identifier is None:
                return None
            fragment = "#" + identifier if identifier else ""
        else:
            fragment = ""
        if note not in self.sources:
            return self.address(note.with_suffix(core.output_extension_for(self.target, note)), fragment)
        if fragment:
            return fragment
        if not _allows_spans(self.reader):
            return None
        if note not in self.anchors:
            identifier = f"pdfmd-wikilink-note-{self.sources.index(note) + 1}"
            while any(identifier in text for text in self.texts):
                identifier += "x"
            self.anchors[note] = identifier
        return "#" + self.anchors[note]


    def address(self, path, fragment, safe="#"):
        """A file as a link from the output."""
        try:
            relative = Path(os.path.relpath(path, self.output.resolve().parent)).as_posix()
        except ValueError:                 # another drive on Windows
            return path.as_uri() + quote(fragment, safe=safe)
        return quote(relative) + quote(fragment, safe=safe)


def obsidian_input(path, metadata_files, first_obsidian):
    """Whether this input uses Obsidian's resolved wikilinks."""
    return path.suffix.lower() in core.MARKDOWN_LIKE_SUFFIXES and (
        core.flavour_base(path, metadata_files) == "obsidian"
        or (first_obsidian and core.first_pdfmd_option(path, metadata_files, "flavour", "flavor", "reader") is None)
    )


@contextmanager
def linked_inputs(inputs, sources, reader, metadata_files, target, output, title_auto=True):
    """Convert only the Obsidian inputs and keep their copies beside their original paths."""
    first_obsidian = core.flavour_base(sources[0], metadata_files) == "obsidian"
    active = [obsidian_input(path, metadata_files, first_obsidian) for path in sources]
    if not any(active):
        yield inputs, reader
        return
    wikilinks = [enabled and core.effective_preset(path, metadata_files).wikilinks
                 for enabled, path in zip(active, sources)]
    texts = [path.read_text(encoding="utf-8-sig") for path in inputs]
    kinds = core.markup_kinds(sources[0], metadata_files)
    from pdfmd_obsidian.markup import callouts_and_tasks
    try:
        from pdfmd_lua import path as lua_path
    except ImportError:
        lua_path = None
    spans = _allows_spans(reader)
    fold = target in ("html", "html4", "html5") and "callouts" in kinds
    styled = [callouts_and_tasks(text, fold) if enabled else text for enabled, text in zip(active, texts)] \
        if spans and kinds and lua_path and lua_path("markup") else texts
    matches = [list(syntax_matches(text)) if spans and enabled and ("#" in text or "^" in text) else []
               for enabled, text in zip(active, styled)]
    if styled == texts and not any(matches) and not any(enabled and "[[" in text for enabled, text in zip(wikilinks, texts)):
        yield inputs, reader
        return
    links = Links(sources, texts, reader, target, output, title_auto, metadata_files)
    if any(match.lastgroup == "block" for local in matches for match in local):
        links.headings = _read_headings(texts, reader)
    marked, links.blocks = _block_syntax(styled, matches, links.headings or [])
    converted = []
    for enabled, path, text in zip(wikilinks, links.sources, marked):
        def destination(name, heading):
            return links.destination(path, name, heading)

        converted.append(wikilinks_as_text(text, destination).text if enabled else text)
    if links.anchors or any(matches) or styled != texts:
        reader = _span_reader(reader)
    with ExitStack() as stack:
        prepared = []
        for index, (path, original, changed) in enumerate(zip(inputs, texts, converted)):
            if identifier := links.anchors.get(links.sources[index]):
                front = core.LEADING_FRONT_MATTER_RE.match(changed)
                offset = front.end() if front else 0
                changed = changed[:offset] + f"\n\n[]{{#{identifier}}}\n\n" + changed[offset:]
            if changed == original:
                prepared.append(path)
                continue
            copy = NamedTemporaryFile("w", encoding="utf-8", suffix=path.suffix, prefix=".pdfmd-wikilinks-",
                                      dir=path.parent, delete=False)
            prepared.append(Path(copy.name))
            stack.callback(prepared[-1].unlink, missing_ok=True)
            with copy:
                copy.write(changed)
        yield prepared, reader
