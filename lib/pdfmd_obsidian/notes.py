"""Expand Obsidian note embeds before the reader and writers.

The core seam supplies document options, WIKILINK_EMBED_DEPTH_CLI, the excerpt
API's path guard, Markdown source masking and the host's comment policy.
"""

from __future__ import annotations

import os
import re
import stat
import string
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path, PureWindowsPath

from pdfmd_base import core
from pdfmd_base.markdown import DISPLAY_MATH, escaped_opener, front_block_end
from pdfmd_config import limits
from pdfmd_log import emit

from .comments import _SCAN as _COMMENTS, hide_comments
from .embeds import IMAGE_SUFFIXES, _SCAN
from .properties import source_matches, syntax_matches
from .vault import _embed_distance, _embed_folder_index, embed_settings, embed_source, vault_root


DEFAULT_DEPTH = 3
DEFAULT_MAX_BYTES = 1024 * 1024
TOTAL_BYTES = "embed-max-total-bytes"
WIKILINK_DEPTH = "wikilink-embed-depth"
NOTE_SUFFIXES = (".md", ".markdown")
_ATX = re.compile(r" {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_SETEXT = re.compile(r" {0,3}(=+|-+)[ \t]*$")
_BLOCK_ID = re.compile(r" {0,3}\^([A-Za-z0-9-]+)[ \t]*$")
_BLOCK_START = re.compile(r" {0,3}(?:#{1,6}[ \t]+|[-+*][ \t]+|[0-9]+[.)][ \t]+|>|:{3,})")
_CONTAINER = re.compile(r"((?: {0,3}>[ \t]?)*)([ \t]*(?:[-+*]|[0-9]+[.)])[ \t]+)?([ \t]*)$")
_PUNCTUATION = re.compile(f"[{re.escape(string.punctuation)}]")
_YAML_BLOCK = re.compile(r"(?ms)^---[ \t]*\n(?=[ \t]*\S).*?\n^(?:---|\.\.\.)[ \t]*(?=\n|\Z)")


# (note, heading or ^block) of the embeds that became links before their selector was looked for. A note has said so, so
# links.py does not call the heading missing.
UNCHECKED: set[tuple[Path, str]] = set()
_TRANSCLUDE = ContextVar("obsidian_transclude_notes", default=True)


@contextmanager
def without_transclusion():
    """Inspect a linked heading without reading the linked document's embeds."""
    token = _TRANSCLUDE.set(False)
    try:
        yield
    finally:
        _TRANSCLUDE.reset(token)


class Unresolved(ValueError):
    pass


class TotalLimit(Exception):
    """The target is valid, so the unexpanded embed can become a link."""


def _total_cap(document, metadata):
    return limits.read_budget("embed-total", document, metadata).caps[1]


def _limit(document, metadata, name, default, minimum, *, cli=limits.MISSING):
    def parse(value):
        digits = str(value).strip()
        if digits.isascii() and digits.isdecimal():
            try:
                number = int(digits)
            except ValueError:
                raise OverflowError from None
            if number >= minimum:
                return number
        raise limits.LimitValueError(f"needs a whole number of at least {minimum}")

    return limits.resolve(document, metadata, name, default, parse, cli=cli)


def _note_markers(text):
    for match in source_matches(text, _SCAN, container_fences=True):
        if match.lastgroup != "embed" or match["options"] is not None or escaped_opener(text, match.start()):
            continue
        name = match["name"].strip()
        if name and not name.casefold().endswith(IMAGE_SUFFIXES):
            yield match, name


def wikilink_heading_source(text, note, metadata, document, document_metadata, root):
    """Read embeds within the scan ceiling and the destination's own embed depth."""
    if "![[" not in text or next(_note_markers(text), None) is None:
        return text, False, None, False
    preset = core.effective_preset(note, metadata)
    if not preset or not preset.embeds or core.flavour_base(note, metadata) != "obsidian":
        return text, False, None, False
    cli = core.WIKILINK_EMBED_DEPTH_CLI
    depth = _limit(document, document_metadata, WIKILINK_DEPTH, 0, 0,
                   cli=limits.MISSING if cli is None else cli)
    target_depth = _limit(note, metadata, "embed-depth", DEFAULT_DEPTH, 0)
    if target_depth == 0:
        return text, False, target_depth, False
    if depth == 0:
        return text, True, None, False
    maximum = _limit(document, document_metadata, "embed-max-bytes", DEFAULT_MAX_BYTES, 1)
    total_cap = min(_total_cap(document, document_metadata), _total_cap(note, metadata), key=lambda cap: cap[0])
    embeds = NoteEmbeds(note, metadata, None, preset.comments, core.show_comments_on(note, metadata),
                        wikilink_depth=min(depth, target_depth), maximum=maximum, root=root,
                        target_limited=target_depth <= depth, total_cap=total_cap, budget_owner=document)
    expanded = embeds.expand(text, note, (note,))
    return expanded, False, target_depth if embeds.stopped_at_target_depth else None, embeds.total_note_given


def _source_lines(text):
    mask = core.deferred("pdfmd_check.lint", "mask_code")
    visible = mask(text, container_fences=True)[0]
    maths = {}
    for display in re.finditer(DISPLAY_MATH, text, re.S):
        if visible[display.start():display.start() + 2] == "$$":
            line = text.count("\n", 0, display.start()) + 1
            maths[line] = line + display[0].count("\n")
    if maths:
        visible = mask(text, container_fences=True, maths_lines=maths)[0]
    return text.split("\n"), visible.split("\n")


def _without_metadata(text):
    if end := front_block_end(text):
        text = text[end:].lstrip("\n")
    text = core.strip_part_front_matter(text)
    for comment in source_matches(text, _COMMENTS, container_fences=True):
        if comment.lastgroup == "html" and not comment[0].endswith("-->"):
            text = text[:comment.start()]
            break
    if "\n---" not in text and not text.startswith("---"):
        return text
    mask = core.deferred("pdfmd_check.lint", "mask_code")
    visible, _ = mask(text, container_fences=True)
    openers = list(re.finditer(r"(?m)^---[ \t]*$", visible))
    for opening in reversed(openers):
        start = opening.start()
        previous = visible.rfind("\n", 0, max(0, start - 1))
        if start and visible[previous + 1:start].strip():
            continue
        if not (match := _YAML_BLOCK.match(visible, start)):
            continue
        fragment = text[match.start():match.end()]
        if core.front_matter_dict(fragment + "\n"):
            text = text[:match.start()] + "\n" * fragment.count("\n") + text[match.end():]
    return text


def _headings(lines, visible):
    for index, line in enumerate(visible):
        if _ATX.fullmatch(line) and (heading := _ATX.fullmatch(lines[index])):
            yield index, index + 1, len(heading[1]), heading[2]
        elif index and (rule := _SETEXT.fullmatch(line)) and visible[index - 1].strip() and not (
                _BLOCK_START.match(lines[index - 1]) or visible[index - 1].startswith(("    ", "\t"))):
            yield index - 1, index + 1, 1 if rule[1][0] == "=" else 2, visible[index - 1].strip()


def _heading_key(title):
    return re.sub(r"[ \t]+\{[^{}]+\}$", "", title).strip().casefold()


def _section(text, selector):
    lines, visible = _source_lines(text)
    headings = list(_headings(lines, visible))
    wanted = selector.casefold()
    chosen = next((index for index, (_, _, _, title) in enumerate(headings) if _heading_key(title) == wanted), None)
    if chosen is None:
        def visible_title(title):
            return _COMMENTS.sub(lambda match: "" if match.lastgroup == "html" else match[0], title)

        chosen = next((index for index, (_, _, _, title) in enumerate(headings)
                       if " ".join(_heading_key(visible_title(title)).split()) == wanted), None)
    if chosen is None:
        raise Unresolved(f"heading {selector!r} was not found")
    _, first, level, _ = headings[chosen]
    end = next((start for start, _, rank, _ in headings[chosen + 1:] if rank <= level), len(lines))
    return "\n".join(lines[first:end])


def _block(text, identifier):
    lines, visible = _source_lines(text)
    for match in syntax_matches(text):
        if match.lastgroup == "block" and match.group("identifier") == identifier:
            last = text.count("\n", 0, match.start())
            offset = match.start() - (text.rfind("\n", 0, match.start()) + 1)
            lines[last] = lines[last][:offset]
            break
    else:
        last = next((index for index, line in enumerate(visible)
                     if (marker := _BLOCK_ID.fullmatch(line)) and marker[1] == identifier), -1)
        if last < 0:
            raise Unresolved(f"block {identifier!r} was not found")
        last -= 1
        while last >= 0 and not visible[last].strip():
            last -= 1
        if last < 0:
            raise Unresolved(f"block {identifier!r} has no content")
    start = last
    while start > 0 and visible[start - 1].strip() and not _BLOCK_START.match(visible[start]):
        if _ATX.fullmatch(visible[start - 1]) or _SETEXT.fullmatch(visible[start - 1]):
            break
        start -= 1
    return "\n".join(lines[start:last + 1])


def _placement(text, match, body):
    """Keep a standalone marker in its list item or blockquote."""
    start = text.rfind("\n", 0, match.start()) + 1
    end = text.find("\n", match.end())
    prefix = text[start:match.start()]
    container = _CONTAINER.fullmatch(prefix)
    if body and prefix and container and not text[match.end():None if end < 0 else end].strip():
        quote, item, indent = container.groups()
        if quote or item:
            first, *rest = body.split("\n")
            continuation = quote + " " * len(((item or "") + indent).expandtabs(4))
            lines = [prefix + first, *(continuation + line if line else continuation.rstrip() for line in rest)]
            if quote and not item:
                lines = [quote.rstrip(), *lines, quote.rstrip()]
            return start, "\n".join(lines)
    return match.start(), f"\n\n{body}\n\n" if body else ""


class NoteEmbeds:
    def __init__(self, document, metadata, directory, percent_comments, show, *,
                 wikilink_depth=None, maximum=None, root=None, target_limited=False, total_cap=None, budget_owner=None, quiet=False,
                 printed=None):
        self.document = document.resolve()
        self.metadata = list(metadata)
        self.here = directory.resolve() if directory is not None else self.document.parent
        self.vault = vault_root(document)
        self.image_settings = embed_settings(document, self.metadata)
        self.search = self.image_settings["search"]
        self.depth_option = "embed-depth" if wikilink_depth is None else WIKILINK_DEPTH
        self.depth = _limit(document, self.metadata, self.depth_option, DEFAULT_DEPTH, 0) if wikilink_depth is None else wikilink_depth
        self.quiet = quiet or wikilink_depth is not None       # a pass whose text is not printed
        self.printed = printed                                 # the document's lines that are shown, None for all
        self.shown = True                                      # whether the embed being expanded stands in them
        self.whole = {}                                        # each note read, with its front matter
        self.target_limited = target_limited
        self.stopped_at_target_depth = False
        self.maximum = _limit(document, self.metadata, "embed-max-bytes", DEFAULT_MAX_BYTES, 1) if maximum is None else maximum
        self.total_maximum, self.total_layer = _total_cap(document, self.metadata) if total_cap is None else total_cap
        self.remaining = self.total_maximum
        self.budget_owner = budget_owner or self.document
        self.total_note_given = False
        self.unverified_selectors = set()
        self.percent_comments = percent_comments
        self.show = show
        self.indexes = {}
        # The excerpt API resolves both sides, rejects a symlink out and does
        # not let a reader open the repository's own directory.
        api = core.load_package("pdfmd_serve.core")
        self.guard = api.Core(root or self.vault or self.here).resolve
        self.api_error = api.ApiError
        self.outside = "outside the document folder or vault; use a path to a note inside it"

    def _guard(self, path):
        try:
            return self.guard(str(path))[0]
        except (self.api_error, OSError, RuntimeError, ValueError):
            raise Unresolved(self.outside) from None

    def _find(self, name, origin):
        note = Path(name)
        foreign = PureWindowsPath(name)
        if "\0" in name or not note.name or (foreign.drive and not note.is_absolute()):
            raise Unresolved(self.outside)
        names = (note,) if note.suffix.casefold() in NOTE_SUFFIXES else tuple(
            note.with_name(note.name + suffix) for suffix in NOTE_SUFFIXES)
        vault = self.vault if self.search == "vault" else None
        for folder in dict.fromkeys((origin.parent, self.here, vault)):
            if folder is None:
                continue
            for item in names:
                target = self._guard(folder / item)
                if target.is_file():
                    return target
        if self.search != "none" and not note.is_absolute() and ".." not in note.parts:
            for root in dict.fromkeys((self.here, vault)):
                if root is None:
                    continue
                index = _embed_folder_index(root, NOTE_SUFFIXES, self.indexes)
                candidates = set()
                for item in names:
                    tail = tuple(part.casefold() for part in item.parts)
                    for path in index.get(item.name.casefold(), ()):
                        parts = tuple(part.casefold() for part in path.relative_to(root).parts)
                        if parts[-len(tail):] == tail and path.is_file():
                            candidates.add(path)
                # Measure the paths as written; resolving a symlink does not
                # give the alias a different place in the search order.
                if candidates:
                    nearest = min(_embed_distance(origin.parent, path) for path in candidates)
                    hits = {self._guard(path) for path in candidates if _embed_distance(origin.parent, path) == nearest}
                    hits = {path for path in hits if path.is_file()}
                    if not hits:
                        continue
                    if len(hits) == 1:
                        return hits.pop()
                    raise Unresolved("the name is ambiguous; use its relative path")
        raise Unresolved("no note of that name was found")

    def _read(self, target):
        try:
            flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(target, flags), "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise Unresolved("the note is not a regular file")
                size = info.st_size
                if size > self.maximum:
                    raise Unresolved(f"the note exceeds embed-max-bytes ({self.maximum})")
                payload = stream.read(size + 1)
            if len(payload) > self.maximum:
                raise Unresolved(f"the note exceeds embed-max-bytes ({self.maximum})")
            if len(payload) > size:
                raise Unresolved("the note changed while it was being read; retry the build")
            text = payload.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except (OSError, UnicodeError):
            raise Unresolved("the note could not be read as UTF-8") from None
        self.whole[target] = text
        text = _without_metadata(text)
        text = core.block_comment_source(text, self.document, self.metadata)
        if self.percent_comments and "%%" in text:
            text = hide_comments(text, self.show, core.unclosed_comment_mode(self.document, self.metadata)).text
        return text

    def _expand_one(self, name, selector, origin, chain):
        if len(chain) > self.depth:
            raise Unresolved(f"the {self.depth_option} limit ({self.depth}) was reached")
        target = self._find(name, origin)
        if target in chain:
            raise Unresolved("it would create a cycle")
        if self.remaining == 0:
            raise TotalLimit(target)
        text = self._read(target)
        UNCHECKED.discard((target.resolve(), selector.casefold()))
        if selector.startswith("^"):
            text = _block(text, selector[1:])
        elif selector:
            text = _section(text, selector)
        # Charge each occurrence, including nested ones, before expanding it.
        body = text.strip("\n")
        if len(body) > self.remaining or (size := len(body.encode("utf-8"))) > self.remaining:
            raise TotalLimit(target)
        self.remaining -= size
        if self.shown and not (selector or self.quiet):
            core.deferred("pdfmd_metadata.left_out", "warn")(self.whole[target], target)
        text = self.expand(text, target, (*chain, target))
        if "![[" in text:
            text = embed_source(text, target, relative_to=self.here, settings=self.image_settings, check_path=self._guard)
        return text.strip("\n")

    def _limited_link(self, target, origin, name, selector, text, start):
        unchecked = self.remaining == 0 and bool(selector)
        self.remaining = 0
        if not self.total_note_given:
            self.total_note_given = True
            if limits._first_report(self.budget_owner, "note-embed-total-limit", TOTAL_BYTES):
                line = text.count("\n", 0, start) + 1
                emit("note", "note-embed-total-limit",
                     f"NOTE  {core.display_path(origin)}:{line}: note expansion reached {TOTAL_BYTES} "
                     f"({self.total_maximum}, set by {self.total_layer}); further note embeds stay as links. "
                     + limits.read_cap_advice(TOTAL_BYTES, self.budget_owner, None),
                     file=sys.stderr, source=origin, line=line)
        key = target, selector
        if unchecked:
            UNCHECKED.add((target.resolve(), selector.casefold()))
        if unchecked and key not in self.unverified_selectors:
            self.unverified_selectors.add(key)
            line = text.count("\n", 0, start) + 1
            requested = f"block {selector[1:]!r}" if selector.startswith("^") else f"heading {selector!r}"
            emit("note", "note-embed-selector-unverified",
                 f"NOTE  {core.display_path(origin)}:{line}: could not verify {requested} in "
                 f"{core.display_path(target)} after reaching {TOTAL_BYTES}; keeping the link fallback.",
                 file=sys.stderr, source=origin, line=line)
        relative = Path(os.path.relpath(target, self.document.parent)).as_posix()
        fragment = "#" + selector if selector else ""
        if any(char in relative for char in "[]|#:\\\n\r"):
            return f"[[{name}{fragment}]]"
        label = " > ".join(part for part in (name, selector) if part)
        return f"[[{relative}{fragment}\\|{label}]]"

    def _in_output(self, text, place):
        """Whether the output shows what stands at ``place`` of the document: a section or part numbered in the whole document
        (`wrap_part`, `wrap_runs`) has the rest around it, marked to be dropped."""
        if self.printed is not None:
            line = text.count("\n", 0, place)
            return any(start <= line < end for start, end in self.printed)
        marks = core.load_package("pdfmd_parts").PART_MARK_RE.findall(text, 0, place)
        return not marks or marks[-1] == "yes"

    def expand(self, text, origin, chain):
        pieces = []
        cursor = 0
        for match, name in _note_markers(text):
            selector = (match["heading"] or "").strip()
            if len(chain) == 1:
                self.shown = self._in_output(text, match.start())
            try:
                body = self._expand_one(name, selector, origin, chain)
            except TotalLimit as error:
                start = match.start()
                replacement = self._limited_link(error.args[0], origin, name, selector, text, start)
            except (Unresolved, RecursionError) as error:
                if self.target_limited and len(chain) > self.depth:
                    self.stopped_at_target_depth = True
                elif self.shown and not core.BUILD.get("scanning"):    # not for a part that is not built, nor in the label scan
                    reason = "the note nesting is too deep" if isinstance(error, RecursionError) else str(error)
                    key = f"note-embed:{self.document}:{origin}:{match[0]}:{reason}"
                    if key not in core._FLAVOUR_TOLD:
                        core._FLAVOUR_TOLD.add(key)
                        line = text.count("\n", 0, match.start()) + 1
                        emit("warning", "note-embed-unresolved",
                             f"WARN  {core.display_path(origin)}:{line}: {match[0]}: {reason}; left as text",
                             file=sys.stderr, source=origin, line=line)
                # Pandoc 3.1.3's Markdown can consume the unescaped !,
                # and readers with wikilinks can interpret the brackets.
                start = match.start()
                replacement = _PUNCTUATION.sub(lambda part: "\\" + part[0], match[0])
            else:
                start, replacement = _placement(text, match, body)
            pieces.append(text[cursor:start])
            pieces.append(replacement)
            cursor = match.end()
        return "".join((*pieces, text[cursor:])) if pieces else text


class _Trace(NoteEmbeds):
    """The notes an expansion reads, in place of the expanded text; it says nothing, since the build itself will."""

    def __init__(self, document, metadata, directory, percent_comments):
        super().__init__(document, metadata, directory, percent_comments, False, quiet=True)
        self.read = []

    def _read(self, target):
        text = super()._read(target)
        self.read.append(target)
        return text

    def expand(self, text, origin, chain):
        bodies = [text]
        for match, name in _note_markers(text):
            try:
                bodies.append(self._expand_one(name, (match["heading"] or "").strip(), origin, chain))
            except TotalLimit:
                self.remaining = 0
            except (Unresolved, RecursionError):
                continue
        return "\n\n".join(bodies).replace("![[", "[[")            # no picture is looked up here


def embedded_notes(text, document, metadata, directory):
    """(the text with that of the notes it embeds, those notes), as deep and as far as a build of ``document`` embeds them."""
    if "![[" not in text or not _TRANSCLUDE.get() or core.flavour_base(document, metadata) != "obsidian":
        return text, []
    preset = core.effective_preset(document, metadata)
    if not preset or not preset.embeds:
        return text, []
    trace = _Trace(document, metadata, directory, preset.comments)
    return trace.expand(text, trace.document, (trace.document,)), trace.read


def embed_notes(text, document, metadata, directory, percent_comments, show, *, quiet=False, printed=None):
    if not _TRANSCLUDE.get():
        return text
    if next(_note_markers(text), None) is None:
        return text
    embeds = NoteEmbeds(document, metadata, directory, percent_comments, show, quiet=quiet, printed=printed)
    return embeds.expand(text, embeds.document, (embeds.document,))
