"""Lower MkDocs admonitions to the existing Pandoc callout or plain native Markdown.

The core seam supplies the literal-source masker, the selected flavour and
the document's enabled markup kinds.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from pdfmd_base import core
from pdfmd_base.markdown import DISPLAY_MATH


_MARKER = re.compile(r'([ \t]*)(!!!|\?\?\?\+?)[ \t]+([a-zA-Z][\w-]*)(?:[ \t]+"((?:[^"\\]|\\.)*)")?[ \t]*')
_FRONT = re.compile(r"(?ms)\A\ufeff?(?:[ \t]*\n)*(?:---[ \t]*\n(?=[ \t]*\S).*?^(?:---|\.\.\.)"
                    r"|\+\+\+[ \t]*\n.*?^\+\+\+)[ \t]*(?:\n|$)")
_INDENT = re.compile(r"[ \t]*")
_BODY_INDENT = 4                     # MkDocs' tab stop and admonition body indent


def _unindent(line: str, columns: int) -> str:
    """Dedent by columns without expanding tabs in the line's content."""
    leading = _INDENT.match(line)[0]
    return leading.expandtabs(_BODY_INDENT)[columns:] + line[len(leading):]


def _visible(text):
    mask_code = core.deferred("pdfmd_check.lint", "mask_code")
    masked, _ = mask_code(text, container_fences=True)
    if "$$" in text:
        maths = {}
        for display in re.finditer(DISPLAY_MATH, text, re.S):
            if masked[display.start():display.start() + 2] == "$$":
                number = text.count("\n", 0, display.start()) + 1
                maths[number] = number + display[0].count("\n")
        if maths:
            masked, _ = mask_code(text, container_fences=True, maths_lines=maths)
    lines = masked.split("\n")
    indented_code = core.load_package("pdfmd_obsidian.comments")._indented_code
    code = {start for start, _ in indented_code(text, container_fences=True)}
    offset = 0
    for index, line in enumerate(lines):
        if offset in code:
            lines[index] = ""
        offset += len(line) + 1
    return lines


def _blocks(lines):
    """Yield literal lines and (indent, marker, kind, title, body) of complete admonitions."""
    if not any("!!!" in line or "???" in line for line in lines):
        yield from lines
        return
    visible = _visible("\n".join(lines))
    i = 0
    while i < len(lines):
        opening = _MARKER.fullmatch(lines[i]) if visible[i].strip() else None
        if opening:
            indent, marker, kind, title = opening.groups()
            if not visible[i][len(indent):].startswith(marker):
                opening = None
        if not opening:
            yield lines[i]
            i += 1
            continue
        width = len(indent.expandtabs(_BODY_INDENT))
        required = width + _BODY_INDENT
        end = last = i + 1
        while end < len(lines):
            line = lines[end]
            if line.strip():
                if len(_INDENT.match(line)[0].expandtabs(_BODY_INDENT)) < required:
                    break
                last = end + 1
            end += 1
        if last == i + 1:
            yield lines[i]
            i += 1
            continue
        body = [_unindent(line, required) for line in lines[i + 1:last]]
        title = kind.casefold().capitalize() if title is None else re.sub(r'\\(["\\])', r"\1", title)
        yield (" " * width, marker, kind.casefold(), title, body)
        i = last


def _lower(lines, mode):
    result = []
    # Use an explicit stack so a nested source does not consume Python call frames.
    pending = [(iter(_blocks(lines)), "", "")]
    while pending:
        blocks, prefix, closing = pending[-1]
        piece = next(blocks, None)
        if piece is None:
            if closing:
                result.extend((prefix.rstrip(), closing, prefix.rstrip()))
            pending.pop()
            continue
        if isinstance(piece, str):
            result.append(prefix + piece if piece.strip() else prefix.rstrip() + piece)
            continue
        indent, marker, kind, title, body = piece
        if mode == "check":
            result.append("")
            pending.append((iter(_blocks(body)), prefix + indent, ""))
        elif mode == "native":
            quote_prefix = prefix + indent + "> "
            if title:
                title = re.sub(r"([\\`*_\[\]<>])", r"\\\1", title)
                result.append(quote_prefix + f"**{title}**")
                result.append(quote_prefix.rstrip())
            pending.append((iter(_blocks(body)), quote_prefix, ""))
        else:
            prefix += indent
            fold = {"!!!": "none", "???": "closed", "???+": "open"}[marker]
            result.extend(("", f'{prefix}::: {{.pdfmd-mkdocs-callout kind="{kind}" title="{quote(title, safe="")}" fold="{fold}"}}', ""))
            pending.append((iter(_blocks(body)), prefix, prefix + ":::"))
    return result


def admonitions(text: str, mode: str = "pandoc") -> str:
    """Recognise valid MkDocs containers while leaving literal examples alone."""
    if "!!!" not in text and "???" not in text:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    source = text.replace("\r\n", "\n")
    front = _FRONT.match(source)
    start = front.end() if front else 0
    lowered = source[:start] + "\n".join(_lower(source[start:].split("\n"), mode))
    return text if lowered == source else lowered.replace("\n", newline)


def source(text, path, metadata_files=(), mode="pandoc"):
    if ("!!!" in text or "???" in text) and core.flavour_base(path, metadata_files) == "mkdocs" and (
            "callouts" in core.markup_kinds(path, list(metadata_files))):
        return admonitions(text, mode)
    return text
