"""Plain hide containers: read first, remove at the end; source copies stay literal."""
from __future__ import annotations

import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar

from pdfmd_base import core

from pdfmd_base import pandoc_run
from pdfmd_base.markdown import (
    ATX_START_RE, DISPLAY_MATH, FENCE_RE, PARAGRAPH_BOUNDARY_RE, THEMATIC_BREAK_RE,
    container_lines, continue_containers, escaped_opener, front_block_end, open_containers,
)
from pdfmd_log import emit


QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)*")
DIV = re.compile(r" {0,3}(:{3,})[ \t]*(.*?)[ \t]*$")
CLASSES = re.compile(r"(?<!\S)\.(hide|calc)(?![\w-])")


AUTHORED_HEADING_ID = "pdfmd-authored-heading-id"
_HEADING_ID_TOKEN = ContextVar("authored_heading_id_token", default=None)
_ATTRIBUTE_TOKEN = re.compile(r"""#[^\s{}]+|\.[^\s{}]+|[\w:-]+=(?:"[^"]*"|'[^']*'|[^\s{}]+)""")


@contextmanager
def heading_id_scope():
    """Share a marker between the prepared inputs and their Pandoc command."""
    scope = _HEADING_ID_TOKEN.set("")
    try:
        yield
    finally:
        _HEADING_ID_TOKEN.reset(scope)


def _heading_attributes(content, *, closing_hashes=False):
    from pdfmd_check.lint import ATTRIBUTES_RE

    for attrs in ATTRIBUTES_RE.finditer(content):
        tail = content[attrs.end():].strip()
        if not tail or closing_hashes and tail.strip("#") == "":
            if not escaped_opener(content, attrs.start()):
                return attrs
    return None


def _authored_id(tokens):
    return any(word.startswith("#") or word.startswith("id=") and word[3:].strip("'\"") for word in tokens)


def has_authored_heading_id(title):
    """Whether a bare-title candidate has a trailing identifier attribute."""
    attrs = _heading_attributes(title) if "{" in title else None
    if attrs is None:
        return False
    preceding = title[:attrs.start()]
    inline = preceding.endswith(("]", "`")) or re.search(r"\]\([^\n]*\)$", preceding)
    return not inline and _authored_id(_ATTRIBUTE_TOKEN.findall(attrs[1]))


def mark_heading_ids(text, reader=None):
    """Carry authored IDs to the hide pass on the headings that own them."""
    marker = _HEADING_ID_TOKEN.get()
    if marker is None or not re.search(r"\{[^{}\n]*(?:#|id=)", text):
        return text
    base, *modes = re.split(r"(?=[+-])", reader or "markdown")
    if base not in ("markdown", "markdown_mmd", "markdown_phpextra", "markdown_strict", "gfm",
                    "commonmark", "commonmark_x"):
        return text
    commonmark = base in ("gfm", "commonmark", "commonmark_x")
    extension = "attributes" if commonmark else "header_attributes"
    default = base in ("markdown", "markdown_phpextra", "commonmark_x")
    if next((mode[0] == "+" for mode in reversed(modes) if mode[1:] == extension), default) is False:
        return text

    from pdfmd_check.lint import SETEXT_RE, mask_source

    normal = text.replace("\r\n", "\n")
    front = front_block_end(normal)
    body = normal[front:]
    lines = body.split("\n")
    visible = mask_source(body, raw_divs=commonmark).split("\n")
    contexts = list(container_lines(lines))
    needs_blank = next((mode[0] == "+" for mode in reversed(modes) if mode[1:] == "blank_before_header"),
                       not commonmark)
    changed = False
    for index, (content, containers, starts) in enumerate(contexts):
        if "{" not in content:
            continue
        prefix = len(lines[index]) - len(content)
        view = visible[index][prefix:]
        atx = ATX_START_RE.match(view)
        if atx and not commonmark and view.startswith(" "):
            continue
        if atx and needs_blank and not starts:
            # A fenced or raw block may end directly before a heading.
            previous = contexts[index - 1][0]
            if not (FENCE_RE.match(previous) or previous.lstrip().startswith(("</", "\\end{"))):
                continue
        if not atx:
            if not view.strip() or content.startswith(("    ", "\t")) or index + 1 == len(lines):
                continue
            following, followed = continue_containers(lines[index + 1], containers)
            if followed != len(containers) or not SETEXT_RE.fullmatch(following) or not visible[index + 1].strip():
                continue
        attrs = _heading_attributes(content, closing_hashes=bool(atx and commonmark))
        if not attrs or view[attrs.start():attrs.start() + 1] != "{":
            continue
        tokens = _ATTRIBUTE_TOKEN.findall(attrs[1])
        kept = [word for word in tokens if not word.startswith(AUTHORED_HEADING_ID + "=")]
        if _authored_id(kept):
            if not marker:
                from secrets import token_hex

                marker = token_hex()
                _HEADING_ID_TOKEN.set(marker)
            spelling = attrs[1].rstrip() if len(kept) == len(tokens) else " ".join(kept)
            replacement = "{" + spelling + " " + AUTHORED_HEADING_ID + "=" + marker + "}"
        elif kept != tokens:
            replacement = "{" + " ".join(kept) + "}" if kept else ""
        else:
            continue
        lines[index] = lines[index][:prefix + attrs.start()] + replacement + content[attrs.end():]
        changed = True
    if not changed:
        return text
    marked = normal[:front] + "\n".join(lines)
    return marked.replace("\n", "\r\n") if "\r\n" in text else marked


def show_hidden(source, metadata_files=()):
    value = core.SHOW_HIDDEN_CLI
    if value is None:
        value = core.first_pdfmd_option(source, list(metadata_files), "show-hidden")
    return core.option_flag(value) is True


def ranges(text, *, comment_blocks=False, unclosed=None):
    """Source intervals of plain hidden divs/spans, excluding code and front matter.

    Keep source offsets (and hence the spelling of everything outside a removed
    container). Balance nested divs and brackets; do not parse a code example.
    """
    from pdfmd_check.lint import SETEXT_RE, mask_code

    if comment_blocks:
        front = re.match(r"(?ms)\A(?:[ \t]*\r?\n)*(?:---[ \t]*\r?\n(?=[ \t]*\S).*?^(?:---|\.\.\.)"
                         r"|\+\+\+[ \t]*\r?\n.*?^\+\+\+)[ \t]*(?:\r?\n|$)", text.lstrip("\ufeff"))
        start = (front.end() if front else 0) + int(text.startswith("\ufeff"))
        body = text[start:]
    else:
        _, body = core.split_front_matter(text)
    offset = len(text) - len(body)
    fenced_lines: set[int] = set()
    maths_lines = None
    if comment_blocks and "$$" in body:
        # A display may contain a div closer or the spelling of a code fence.
        view, _ = mask_code(body, container_fences=True)
        maths_lines = {}
        for display in re.finditer(DISPLAY_MATH, body, re.S):
            if view[display.start():display.start() + 2] == "$$":
                first = body.count("\n", 0, display.start()) + 1
                maths_lines[first] = first + display[0].count("\n")
    masked, _ = mask_code(body, container_fences=True, fenced_lines=fenced_lines, maths_lines=maths_lines)
    found, stack = [], []
    line_start = offset
    lazy_depth = 0
    for number, (raw, line) in enumerate(zip(body.split("\n"), masked.split("\n")), 1):
        start = line_start
        line_start += len(raw) + 1
        prefix = QUOTE.match(raw)
        markers = prefix[0].count(">")
        # A quoted blank stays in the quote but ends its paragraph. A line
        # that starts a new block cannot continue a quote without its marker.
        block_content = raw[prefix.end():].expandtabs(4)
        content = block_content.strip()
        # Pandoc collects the lazy quote lines before parsing a Setext heading.
        setext = bool(lazy_depth and markers <= lazy_depth and SETEXT_RE.fullmatch(block_content.rstrip("\r")))
        depth = markers
        if content and markers < lazy_depth:
            last_marker = prefix[0].rfind(">")
            block = raw[last_marker + 1:]
            if markers and block.startswith((" ", "\t")):
                block = block[1:]
            block = block.expandtabs(4).rstrip("\r")
            fence = FENCE_RE.match(block)
            starts_fence = fence and (fence[2][0] == "~" or "`" not in fence[3])
            if setext or not (ATX_START_RE.match(block) or starts_fence
                    or len(block) - len(block.lstrip(" ")) <= 3
                    and THEMATIC_BREAK_RE.fullmatch(block.lstrip(" "))
                    or open_containers(block, [], paragraph_open=True) != block):
                depth = lazy_depth
        if block_content.startswith("    "):
            continuation = bool(content and depth == lazy_depth)
        else:
            continuation = setext or bool(content and not DIV.fullmatch(content)
                                          and not PARAGRAPH_BOUNDARY_RE.match(content))
        lazy_depth = depth if continuation and number not in fenced_lines else 0
        while stack and stack[-1][2] > depth:
            opening, hidden, _, _ = stack.pop()
            if hidden:
                found.append((opening, start))
        if markers != depth or line[:prefix.end()] != raw[:prefix.end()]:
            continue
        block = line[prefix.end():].rstrip("\r")
        list_column = 0
        if comment_blocks:
            block = block.expandtabs(4)
            while stack and stack[-1][3] and block.strip() and not block.startswith(" " * stack[-1][3]):
                opening, hidden, _, _ = stack.pop()
                if hidden:
                    found.append((opening, start))
            list_column = stack[-1][3] if stack and stack[-1][2] == depth else 0
            block = block[list_column:]
            relative = open_containers(block, [], paragraph_open=False)
            list_column += len(block) - len(relative)
            block = relative
        match = DIV.fullmatch(block)
        if not match:
            continue
        attrs = match[2].strip()
        if not attrs:
            if stack and stack[-1][2:] == (depth, list_column):
                opening, hidden, _, _ = stack.pop()
                if hidden:
                    found.append((opening, min(line_start, len(text))))
            continue
        # Pandoc allows a decorative colon run after the attributes. A bare
        # class needs a separating space, otherwise the colons are in its name.
        attrs = re.sub(r"(?<=})[ \t]*:+$|[ \t]+:+$", "", attrs)
        classes = set(CLASSES.findall(attrs.strip("{} ")))
        if comment_blocks:
            plain = attrs == "comment"
        else:
            plain = attrs == "hide" or "hide" in classes and "calc" not in classes
        stack.append((start, plain, depth, list_column))
    for start, hidden, _, _ in stack:  # Pandoc closes an unclosed fenced div at EOF
        if hidden:
            found.append((start, len(text)))
            if unclosed is not None:
                unclosed.append(text.count("\n", 0, start) + 1)
    if not comment_blocks:
        found.extend((offset + start, offset + end) for start, close, end in spans(masked))
    merged = []
    for start, end in sorted(found):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def spans(masked):
    brackets = []
    for match in re.finditer(r"(?<!\\)[\[\]]", masked):
        if match[0] == "[":
            brackets.append(match.start())
        elif brackets:
            start = brackets.pop()
            attrs = re.match(r"\{([^{}]*)\}", masked[match.end():])
            if attrs and "hide" in CLASSES.findall(attrs[1]):
                yield start, match.start(), match.end() + attrs.end()


def reveal_hidden(text):
    """The native reader has no span attributes: reveal their ordinary contents."""
    from pdfmd_check.lint import mask_code

    _, body = core.split_front_matter(text)
    offset = len(text) - len(body)
    fenced_lines: set[int] = set()
    masked, _ = mask_code(body, container_fences=True, fenced_lines=fenced_lines)
    edits = []
    for start, close, end in spans(masked):
        edits.extend(((offset + start, offset + start + 1), (offset + close, offset + end)))
    for start, end in sorted(edits, reverse=True):
        text = text[:start] + text[end:]
    return text


def strip_hidden(text):
    for start, end in reversed(ranges(text)):
        text = text[:start] + text[end:]
    return text


def mask_comment_blocks(text, source=None):
    """Make inert comments blank before readers run, retaining line numbers and offsets."""
    unclosed = []
    for start, end in reversed(ranges(text, comment_blocks=True, unclosed=unclosed)):
        text = text[:start] + re.sub(r"[^\r\n]", " ", text[start:end]) + text[end:]
    if source is not None:
        for line in unclosed:
            key = f"comment-block-unclosed:{source.resolve()}:{line}"
            if key not in core._FLAVOUR_TOLD:
                core._FLAVOUR_TOLD.add(key)
                emit("warning", "comment-block-unclosed",
                     f"WARN  {core.display_path(source)}:{line}: comment-block-unclosed: "
                     "unclosed ::: comment; blanked through the end of the source",
                     file=sys.stderr, source=source, line=line)
    return text


def native_text(text, source, metadata_files=()):
    # The native tier has no calculator (as before); hiding needs no Pandoc.
    return reveal_hidden(text) if show_hidden(source, metadata_files) else strip_hidden(text)


def mark_args(inputs, metadata_files):
    try:
        import pdfmd_lua
    except ImportError:
        core.pdfmd_lua_missing()
        return []

    files = inputs if isinstance(inputs, list) else [inputs]
    shown = show_hidden(files[0], metadata_files)
    path = pdfmd_lua.path("hidden_mark")
    if not path:
        return []
    return ["-M", "pdfmd-show-hidden=" + str(shown).lower(), "--lua-filter", str(path)] + heading_id_args()


def heading_id_args():
    marker = _HEADING_ID_TOKEN.get()
    return ["-V", "pdfmd-authored-heading-token=" + marker] if marker else []


def preview_heading_ids(text, reader):
    """Mark the draft and return its writer arguments without retaining the token."""
    if not filter_args("hidden_mark"):
        return text, []
    with heading_id_scope():
        return mark_heading_ids(text, reader), heading_id_args()


def filter_args(name):
    try:
        import pdfmd_lua
    except ImportError:
        return []

    path = pdfmd_lua.path(name)
    return ["--lua-filter", str(path)] if path else []


def finish_args():
    return filter_args("hidden")


def attachment_warning(files, metadata_files, stripped):
    import sys

    if "hidden" in stripped or show_hidden(files[0], metadata_files):
        return
    if any(ranges(core.read_text_best_effort(path)) for path in files):
        emit("warning", "hidden-attached", "WARN  hidden: hidden content travels in the attached source; strip it with "
              "--strip-comments-in hidden (pdfmd-options: {strip-comments: [hidden]})", file=sys.stderr)


def stripped_calc_note(files, metadata_files):
    """Compare the calculator's own undefined-name reports, without evaluating a second parser."""
    import sys
    import tempfile
    from pathlib import Path

    text = "\n\n".join(core.read_text_best_effort(path) for path in files)
    if not ranges(text) or not core.CALC_SPAN_RE.search(text) or core.calc_is_off(files[0], metadata_files):
        return
    pandoc = core.which("pandoc")
    if not pandoc:
        return
    arguments = core.calc_filter_args(files, metadata_files)
    if not arguments:
        return
    # Read the actual source, without partial-build seeds or exported-name side effects.
    clean = []
    index = 0
    while index < len(arguments):
        if arguments[index] in ("-M", "-V") and arguments[index + 1].startswith(
                ("pdfmd-calc-seed=", "pdfmd-calc-below=", "pdfmd-calc-dump=")):
            index += 2
        else:
            clean.append(arguments[index])
            index += 1
    with tempfile.TemporaryDirectory(prefix="pdfmd-hidden-calc-") as scratch:
        report = Path(scratch) / "names.tsv"

        def undefined(source):
            # A scratch file, not os.devnull: `-o nul` fails on Windows (as `pdfmd --check` does it).
            done = pandoc_run([pandoc, "-f", "markdown", "-t", "native", "-o", str(Path(scratch) / "out.native"),
                                   *clean, "-V", "pdfmd-calc-check=" + str(report)], input=source,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  cwd=files[0].parent)
            if done.returncode or not report.is_file():
                return None
            return {line.split("\t")[1] for line in report.read_text(encoding="utf-8").splitlines() if line.startswith("U\t")}

        try:
            before, after = undefined(text), undefined(strip_hidden(text))
        except OSError:
            return
    if before is not None and after is not None and after - before:
        emit("note", "hidden-calculator", "NOTE  hidden: the restored source will not define calculator names used outside stripped hidden content: "
              + ", ".join(sorted(after - before)), file=sys.stderr)
