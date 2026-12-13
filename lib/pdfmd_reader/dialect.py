"""Opt-in detection of GFM blocks in front-matter documents, and Hugo TOML metadata."""

from __future__ import annotations

import re
import sys
from itertools import groupby
from pathlib import Path

from pdfmd_base import core
from pdfmd_log import emit
from pdfmd_obsidian.comments import _PROTECTED, _pairs
from pdfmd_tables.scan import _pipe_end


_TOML = re.compile(r"\A\+\+\+[ \t]*\n(?P<body>.*?)^\+\+\+[ \t]*(?:\n|$)", re.MULTILINE | re.DOTALL)
_ASSIGNMENT = re.compile(r"""(?m)^\s*(?:[\w.-]+|"[^"\n]+"|'[^'\n]+')\s*=\s*\S""")
_YAML_END = re.compile(r"(?m)^(?:---|\.\.\.)[ \t]*(?:\n|$)")
_BLOCK = re.compile(r"^ {0,3}(?:#{1,6}(?:[ \t]|$)|>|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+\S)")
_QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)*")
_PROSE = re.compile(_PROTECTED, re.MULTILINE | re.DOTALL)
EXTENSIONS = "+lists_without_preceding_blankline-blank_before_header-blank_before_blockquote"


def deep(path: Path, metadata_files) -> bool:
    return str(core.first_pdfmd_option(path, metadata_files, "dialect-detect")).strip().casefold() == "deep"


def toml_front_matter(text: str):
    """Return the fenced block and its metadata, or None for ordinary Markdown."""
    if not text.startswith("+++"):
        return None
    block = _TOML.match(text)
    if not block or not _ASSIGNMENT.search(block["body"]):
        return None
    try:
        import tomllib
    except ImportError:           # Python 3.9 and 3.10
        return block, None
    try:
        return block, tomllib.loads(block["body"])
    except tomllib.TOMLDecodeError:
        return None


def _gfm_body(text: str, path: Path, metadata_files):
    """Return the numbered GFM block starts and the starts that need a blank line."""
    def spaces(value):
        return re.sub(r"[^\n]", " ", value)

    def mask(match):
        blank = spaces(match[0])
        return blank.replace(" ", "x", 1) if match.lastgroup == "code" else blank

    if ">" in text and ("```" in text or "~~~" in text):
        from pdfmd_check.lint import mask_code

        # The opener's container determines the fence extent. Extra quote
        # markers in the fenced content are literal.
        fenced_lines = set()
        maths_lines = {}
        line, cursor = 1, 0
        for display in (item for item in _PROSE.finditer(text) if item.lastgroup == "display"):
            line += text.count("\n", cursor, display.start())
            maths_lines[line] = line + display[0].count("\n")
            cursor = display.start()
        mask_code(text, container_fences=True, fenced_lines=fenced_lines, maths_lines=maths_lines)
        text = "\n".join(spaces(line) if number in fenced_lines else line
                         for number, line in enumerate(text.split("\n"), 1))
    visible = _PROSE.sub(mask, text)
    if "%%" in visible:
        preset = core.effective_preset(path, metadata_files)
        if preset and preset.comments:
            pairs, _ = _pairs(visible, core.unclosed_comment_mode(path, metadata_files))
            for opening, closing, closed in reversed(pairs):
                end = closing + 2 if closed else closing
                visible = visible[:opening] + spaces(visible[opening:end]) + visible[end:]
    lines = visible.split("\n")
    hits, tables = [], []
    prefixes = (_QUOTE.match(line)[0] for line in lines)
    offset = 0
    for depth, group in groupby(prefixes, key=lambda prefix: prefix.count(">")):
        quotes = list(group)
        end = offset + len(quotes)
        section = [line[len(prefix):] for line, prefix in zip(lines[offset:end], quotes)]
        if depth:
            section = _PROSE.sub(mask, "\n".join(section)).split("\n")
        after_table = 0
        enclosing_previous = lines[offset - 1] if offset else ""
        for index, line in enumerate(section):
            previous = section[index - 1] if index else enclosing_previous
            # Entering a quote can itself interrupt prose in the enclosing document.
            block_line = lines[offset] if depth and not index else line
            if index < after_table or not block_line.strip() or not previous.strip():
                continue
            if _BLOCK.match(block_line):
                if not _BLOCK.match(previous):
                    hits.append(offset + index)
            elif not line.startswith(("    ", "\t")):
                table_end = _pipe_end(section, index)
                if table_end:
                    hits.append(offset + index)
                    tables.append(offset + index)
                    after_table = table_end
        offset = end
    return hits, tables


def _body_start(text: str, toml) -> int:
    if toml:
        return toml[0].end()
    if core.has_yaml_frontmatter(text):
        delimiters = _YAML_END.finditer(text)
        next(delimiters, None)
        closing = next(delimiters, None)
        if closing:
            return closing.end()
    return 0


def reader(text: str, path: Path, metadata_files, toml) -> tuple[str | None, str]:
    start = _body_start(text, toml)
    if not deep(path, metadata_files):
        return None, f"{path}: YAML front matter; using Pandoc's Markdown (dialect-detect: deep checks the body)"
    hits, _ = _gfm_body(text[start:], path, metadata_files)
    if hits:
        offset = text.count("\n", 0, start) + 1
        lines = ", ".join(str(index + offset) for index in hits)
        return "markdown" + EXTENSIONS, f"{path}: GFM-style blocks after front matter at lines {lines}; using relaxed Markdown"
    return None, f"{path}: front matter; using Pandoc's Markdown"


def prepare(text: str, path: Path, metadata_files, relax: bool = False) -> str:
    """Prepare the copy Pandoc reads. Tables still require a blank line with the relaxed reader."""
    toml = toml_front_matter(text)
    if toml is None and not relax:
        return text
    start = _body_start(text, toml)
    front, body = text[:start], text[start:]
    if toml:
        if not deep(path, metadata_files):
            emit("warning", "toml-disabled", f"WARN  {core.display_path(path)}: TOML front matter is read as text; set dialect-detect: deep to use it",
                  file=sys.stderr)
            return text
        metadata = toml[1]
        if metadata is None:
            emit("note", "toml-unavailable", f"NOTE  {core.display_path(path)}: TOML front matter needs Python 3.11; the block was dropped",
                  file=sys.stderr)
            front = ""
        else:
            front = "---\n" + core.yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True) + "---\n\n"
    if relax and deep(path, metadata_files):
        lines = body.split("\n")
        _, tables = _gfm_body(body, path, metadata_files)
        for index in reversed(tables):
            lines.insert(index, _QUOTE.match(lines[index])[0].rstrip())
        body = "\n".join(lines)
    return front + body
