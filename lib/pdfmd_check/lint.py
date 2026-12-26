"""The checks of `pdfmd --check` (see the package docstring)."""

from __future__ import annotations

import bisect
import difflib
import html
import re
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pdfmd_base.markdown import (BLANK_LINES, DISPLAY_MATH, FENCE_RE, FRONT_MATTER, FrontPattern, LIST_MARKER_RE,
                                 PARAGRAPH_BOUNDARY_RE, continue_containers, escaped_opener, open_containers)

try:
    from pdfmd_yaml_support import yaml
except ImportError:                                # pragma: no cover -- incomplete installation
    yaml = None

# code -> (severity, what it means). The README table is this one.
CODES: dict[str, tuple[str, str]] = {
    "front-matter": ("error", "the YAML front matter does not parse, or is opened and never closed"),
    "front-matter-duplicate": ("warning", "a front-matter key is set twice (the last one wins)"),
    "fence-open": ("error", "a code fence is never closed, so the rest of the document is code"),
    "comment-open": ("error", "an HTML comment is never closed, so the rest of the document is hidden"),
    "div-open": ("warning", "a fenced div (:::) is never closed"),
    "div-stray": ("warning", "a closing ::: with no div open"),
    "attr-stray": ("warning", "a detached attribute block that Pandoc prints as text"),
    "emphasis-empty": ("warning", "empty emphasis markers in text"),
    "math-open": ("warning", "an odd number of $$ (a display formula is never closed)"),
    "math-digit": ("warning", "a $...$ that is not math because its closing $ is followed by a digit ($\\geq$3)"),
    "image-missing": ("error", "an image file is not there"),
    "figure-too-tall": ("warning", "a figure and its caption are taller than the PDF page body"),
    "file-missing": ("error", "a file= of a csv div is not there"),
    "table-unparsed": ("warning", "a pipe or grid table the selected reader cannot read as written"),
    "link-missing": ("warning", "a link to a local file that is not there"),
    "anchor-missing": ("warning", "a link to a #heading or {#id} that does not exist"),
    "id-duplicate": ("error", "the same {#id} is used twice"),
    "crossref-missing": ("error", "a @fig:x, @tbl:x, @eq:x, @sec:x or @lst:x with no {#fig:x} to point at"),
    "ref-missing": ("warning", "a \\ref{x} with no \\label{x} or {#x} in the document"),
    "cite-missing": ("error", "a @key the bibliography does not hold"),
    "cite-no-bibliography": ("warning", "citations in a document that names no bibliography"),
    "bib-uncited": ("note", "declared bibliography keys the document never cites"),
    "numbered-references-off": ("warning", "a matching numbered source list with conversion switched off"),
    "bibliography-missing": ("error", "a bibliography file that is not there"),
    "footnote-missing": ("warning", "a [^note] with no [^note]: definition"),
    "footnote-unused": ("warning", "a [^note]: definition nothing refers to"),
    "heading-jump": ("warning", "a heading level that skips one (# then ###)"),
    "heading-space": ("warning", "#Heading without a space after the # (it is a paragraph)"),
    "heading-empty": ("warning", "a heading with no text"),
    "duplicate-heading": ("note", "each repeat of heading text at one level, with its id and the first heading's id"),
    "heading-only": ("warning", "a heading immediately followed by one at the same or a higher level, or a heading-only part"),
    "asset-large": ("warning", "an image or data file bigger than the size budget (--max-asset-mb)"),
    "calc-undefined": ("error", "a calculator span, `::: calc` line or {ans} that uses a name nothing defines"),
    "calc-redefined": ("note", "a calculator name defined more than once (a use sees the nearest definition above it, else the first below)"),
    "excerpt-unknown": ("error", "a marker names an excerpt id that does not exist"),
    "excerpt-key-mismatch": ("error", "a long marker has a different key from the excerpt"),
    "excerpt-file": ("error", "the excerpt record file cannot be read or is invalid"),
    "excerpt-bib": ("warning", "the excerpt's source key is absent from the bibliography"),
    "excerpt-locator-differs": ("warning", "a typed locator differs from the one in the excerpt"),
    "excerpt-quote": ("warning", "a quotation does not match a cited excerpt"),
    "excerpt-overlap": ("warning", "unquoted words in a row match a cited excerpt"),
    "excerpt-remark-narrative": ("warning", "a remark is used as a narrative citation"),
    "excerpt-unused": ("note", "an excerpt has no marker in the project"),
    "excerpt-source-missing": ("note", "an excerpt's source PDF is missing"),
    "excerpt-source-changed": ("warning", "the source PDF's hash changed"),
    "excerpt-box": ("error", "an excerpt page or box falls outside the source PDF"),
}

CODE_ALIASES = {
    "heading-repeated": "duplicate-heading",
    "section-empty": "heading-only",
    "citation-unused": "bib-uncited",
}


@dataclass(frozen=True)
class Problem:
    file: str
    line: int                                       # 1-based; 0 = the file as a whole
    code: str
    message: str
    severity_override: str | None = None

    @property
    def severity(self) -> str:
        return self.severity_override or CODES[self.code][0]


@dataclass
class Source:
    label: str                                      # how messages name it
    path: Path | None                               # where relative paths start (its folder); None = the current one
    text: str


@dataclass
class Bibliography:
    declared: bool = False                          # a bibliography:, references: or csl-json source is set
    keys: frozenset = frozenset()                   # lower-cased
    complete: bool = True                           # False when a file could not be read: then no key is reported missing
    original_keys: frozenset[str] = frozenset()       # retain the spelling for an unused key's message
    nocite: frozenset[str] = frozenset()              # explicitly included keys, or '*' for the whole bibliography
    has_files: bool = False                         # a bibliography file was declared
    aliases: dict[str, str] = field(default_factory=dict)


# --- Reading the text ------------------------------------------------------------------------------------------

FRONT_RE = FrontPattern(r"\A\ufeff?" + FRONT_MATTER, re.DOTALL)
# CommonMark type 6 names, which end at a blank line. The current spec's
# additional <search> name was an ordinary tag in older Pandoc readers.
HTML_BLOCK_RE = re.compile(
    r"^ {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|"
    r"dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|"
    r"head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|"
    r"param|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?=[ \t\r]|/?>|$)", re.I)
HTML_SEARCH_RE = re.compile(r"^ {0,3}</?search(?=[ \t\r]|/?>|$)", re.I)
HTML_RAW_TEXT_RE = re.compile(r"^ {0,3}<(pre|script|style|textarea)(?=[ \t\r>]|$)", re.I)
PRE_BLOCK_RE = re.compile(r"(?ims)^ {0,3}<pre(?=[\s>])[^>]*>.*?</pre\s*>")
INLINE_TOKEN_RE = re.compile(r"<!--|(`+)")
DISPLAY_MATH_RE = re.compile(DISPLAY_MATH, re.DOTALL)
INLINE_MATH_RE = re.compile(r"(?<![\\$\w])\$(?![\s$])(?:[^$\n\\]|\\.)+?(?<![\s\\])\$(?!\d)")
# what is left of a `$...$` once the real math is blanked: no space before the closing $, a digit after it (Pandoc then reads
# text, as it does for "costs $5 and $10"); only text that looks like math counts: a TeX command, ^, _, a brace or one letter
DIGIT_MATH_RE = re.compile(r"(?<![\\$\w])\$(?=[^\s$])((?:[^$\n\\]|\\.)+?)(?<![\s\\])\$(?=\d)(\d+(?:[.,]\d+)?)")
MATH_LOOKING_RE = re.compile(r"\\[A-Za-z]+|[\^_{}]|^[A-Za-z]$")
LINK_TARGET_RE = re.compile(r"(?<=\])\([^)\n]*\)")
URL_RE = re.compile(r"https?://[^\s<>)\]]+|<[^>\s]+@[^>\s]+>|<[A-Za-z/!][^>\n]*>")
DEFINITION_LINE_RE = re.compile(r"(?m)^ {0,3}\[[^\]^][^\]]*\]:.*$")

ATTRIBUTES_RE = re.compile(
    r"\{((?:\s*(?:#[^\s{}]+|\.[^\s{}]+|[\w:-]+=(?:\"[^\"]*\"|'[^']*'|[^\s{}]+)))+)\s*\}")
EMPTY_EMPHASIS_RE = re.compile(r"(?<![\w\\*_])(?:(?P<marker>\*{2,3}|_{1,3})[ \t]+(?P=marker)|\*{4}|__)(?![\w*_])")
RULE_RE = re.compile(r"[ \t]*(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})")
QUOTE_PREFIX_RE = re.compile(r"^(?:[ \t]*>[ \t]*)+")
LIST_PREFIX_RE = re.compile(r"^[ \t]*(?:[-+*]|\d+[.)])[ \t]+")
RAW_BLOCK_RE = re.compile(
    r"(?ims)^ {0,3}(?:<(?P<tag>script|style|textarea)\b[^>]*>.*?</(?P=tag)\s*>"
    r"|\\begin\{(?P<env>[\w*]+)\}.*?\\end\{(?P=env)\})")
RAW_HTML_BLOCK_RE = re.compile(
    r"(?ims)^ {0,3}<(?P<tag>address|article|aside|blockquote|details|div|figure|footer|form|header|main|nav|"
    r"section|table|ul|ol|p|[a-z][a-z0-9]*-[a-z0-9-]+)(?=[ \t\n>/])[^>]*>.*?</(?P=tag)\s*>")
IMAGE_RE = re.compile(
    r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)|<img\b[^>]*?\bsrc=[\"']([^\"']+)[\"']",
    re.IGNORECASE)
LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
GRAPHICS_RE = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")
CSV_FILE_RE = re.compile(r"\{[^{}\n]*\.[ct]sv\b[^{}\n]*\}")
FILE_ATTRIBUTE_RE = re.compile(r"""\bfile\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s{}]+))""")
HTML_TAG_RE = re.compile(r"<[A-Za-z][^>]*>")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
HTML_ID_RE = re.compile(r"""\b(?:id|name)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
LATEX_LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
LATEX_REF_RE = re.compile(r"\\(?:eq|auto|c|C|page|name|v|)ref\*?\{([^}]+)\}")
CROSSREF_KINDS = ("fig", "eq", "tbl", "sec", "lst")
CROSSREF_RE = re.compile(r"(?<![\w@\\])@((?:" + "|".join(CROSSREF_KINDS) + r"):[-\w]+(?:[.:][-\w]+)*)")
CITE_RE = re.compile(r"(?<![\w@\\])@(?:\{([^}]+)\}|([A-Za-z0-9_](?:[\w:.#$%&+?<>~/-]*[\w])?))")
LATEX_CITE_RE = re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}")
FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]\s]+)\](?!:)")
FOOTNOTE_DEF_RE = re.compile(r"(?m)^ {0,3}\[\^([^\]\s]+)\]:")
ATX_RE = re.compile(r" {0,3}(#{1,6})[ \t]+(.*?)[ \t]*$")
ATX_EMPTY_RE = re.compile(r" {0,3}#{1,6}[ \t]*$")
ATX_NO_SPACE_RE = re.compile(r" {0,3}#{1,6}[A-Za-z]")
SETEXT_RE = re.compile(r" {0,3}(=+|-+)[ \t]*$")
DIV_OPEN_RE = re.compile(r"^ {0,3}(:{3,})[ \t]*\S")
DIV_CLOSE_RE = re.compile(r"^ {0,3}(:{3,})[ \t]*$")
DIRECTIVE_RE = re.compile(r"<!--\s*pdfmd-check:\s*ignore(?:[ \t]+([\w, -]+?))?\s*-->")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
IMAGE_EXTENSIONS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".svg", ".eps", ".gif", ".webp")


def parse_ignore(value) -> frozenset:
    """The codes of a `--check-ignore` / `pdfmd-options.check-ignore` value (a list or a comma-separated string);
    ValueError names one that is not a check."""
    if value is None or value is False:
        return frozenset()
    items = value if isinstance(value, (list, tuple, set, frozenset)) else [value]
    words = (piece.strip().casefold() for item in items for piece in str(item).split(",") if piece.strip())
    codes = frozenset(CODE_ALIASES.get(word, word) for word in words)
    unknown = sorted(code for code in codes if code not in CODES)
    if unknown:
        raise ValueError(f"unknown check(s): {', '.join(unknown)}; the checks are {', '.join(CODES)}")
    return codes


def blank(text: str) -> str:
    """The same text with every character but the newlines turned into a space (offsets and lines stay)."""
    return re.sub(r"[^\n]", " ", text)


def blank_matches(pattern: re.Pattern, text: str) -> str:
    return pattern.sub(lambda found: blank(found.group(0)), text)


def mask_inline(text: str, in_comment: bool, *, keep_comment_openers=False) -> tuple[str, bool, int | None]:
    """``text`` (a paragraph, newlines kept) with inline code and HTML comments blanked; whether a comment is open at
    its end and the offset where one opened last."""
    pieces: list[str] = []
    position = 0
    opened: int | None = None
    while position < len(text):
        if in_comment:
            end = text.find("-->", position)
            stop = len(text) if end < 0 else end + 3
            if keep_comment_openers and position == opened:
                pieces.append("<!--" + blank(text[position + 4:stop]))
            else:
                pieces.append(blank(text[position:stop]))
            position, in_comment = stop, end < 0
            continue
        found = INLINE_TOKEN_RE.search(text, position)
        if found is None:
            break
        if found.group(1) is None:                                       # <!--
            if escaped_opener(text, found.start()):
                pieces.append(text[position:found.end()])
                position = found.end()
                continue
            pieces.append(text[position:found.start()])
            position, in_comment, opened = found.start(), True, found.start()
            continue
        closing = re.compile("(?<!`)" + "`" * len(found.group(1)) + "(?!`)").search(text, found.end())
        if closing is None:
            pieces.append(text[position:found.end()])
            position = found.end()
            continue
        pieces.append(text[position:found.start()] + blank(text[found.start():closing.end()]))
        position = closing.end()
    pieces.append(text[position:])
    return "".join(pieces), in_comment, opened


def mask_code(body: str, *, list_fences: bool = False, container_fences: bool = False,
              raw_divs: bool = False, loose_fences: bool = False,
              pre_blocks: list[tuple[int, str]] | None = None,
              fenced_lines: set[int] | None = None,
              keep_comment_openers: bool = False,
              expose_fences: tuple[str, ...] = (),
              maths_lines: dict[int, int] | None = None, container_indents: bool = False) -> tuple[str, list[tuple[int, str]]]:
    """``body`` with its fenced code, inline code (across a line break too) and comments blanked, and the
    (line, code) of what is never closed. The table pre-pass also follows list-relative fences
    and, for GFM, raw HTML blocks that end at a blank line or a raw-text closing tag.
    Citation scans follow quote and list containers.
    ASCII table repair treats fences conservatively:
    with loose_fences it accepts any indentation and protects outdented lines until the closing fence.
    For the checks, pre_blocks collects closed HTML pre blocks and their offsets as they are masked.
    If given, fenced_lines collects the one-based line numbers of fence markers and their contents.
    maths_lines maps a display-maths opener to the last line of its block.
    keep_comment_openers leaves the opening delimiter of real HTML comments visible.
    container_indents also masks code indented relative to a list.
    Leave the contents of closed fences with matching info strings visible to a caller that reads them."""
    lines = body.split("\n")
    out: list[str] = []
    paragraph: list[str] = []
    fence: tuple[str, int, int, int] | None = None
    expose_fence = False
    in_comment, comment_line = False, 0
    first_of_paragraph = 1
    container_paragraph = False
    indented_code = False
    list_indents: list[int] = []
    containers: list[int | None] = []
    raw_html: tuple[int, str | None] | None = None
    offset = pre_end = maths_end = 0

    def flush() -> None:
        nonlocal in_comment, comment_line
        if not paragraph:
            return
        masked, in_comment, opened = mask_inline("\n".join(paragraph), in_comment,
                                                  keep_comment_openers=keep_comment_openers)
        if opened is not None:
            comment_line = first_of_paragraph + "\n".join(paragraph)[:opened].count("\n")
        out.extend(masked.split("\n"))
        paragraph.clear()

    for number, line in enumerate(lines, 1):
        line_start, offset = offset, offset + len(line) + 1
        expanded = line.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip(" "))
        nonblank = bool(line.strip())
        relative, continued = continue_containers(expanded, containers) if container_fences else (line, 0)
        if raw_html is not None:
            margin, closing_tag = raw_html
            same_container = continued == len(containers) if container_fences else not nonblank or indent >= margin
            if same_container and (closing_tag is not None or relative.strip()):
                out.append(blank(line))
                if closing_tag and closing_tag in relative.casefold():
                    raw_html = None
                continue
            raw_html = None
        if fence is not None:
            character, length, opener, margin = fence
            within_fence = continued == len(containers) if container_fences else not nonblank or indent >= margin
            if loose_fences or within_fence:
                if fenced_lines is not None:
                    fenced_lines.add(number)
                fence_line = line.lstrip(" \t") if loose_fences else expanded[margin:] if margin else relative
                closing = FENCE_RE.match(fence_line)
                if closing and closing.group(2)[0] == character and len(closing.group(2)) >= length \
                        and not closing.group(3).strip():
                    if expose_fence:
                        out[opener:number - 1] = lines[opener:number - 1]
                    fence = None
                out.append(blank(line))
                continue
            fence = None
        if maths_lines and not in_comment:
            maths_end = maths_lines.get(number, maths_end)
            if number <= maths_end:
                flush()
                if not in_comment:
                    out.append(blank(line))
                    container_paragraph = False
                    continue
        if pre_blocks is not None and not in_comment:
            if line_start >= pre_end and (block := PRE_BLOCK_RE.match(body, line_start)):
                flush()
                if not in_comment:
                    pre_end = block.end()
                    pre_blocks.append((line_start, blank_matches(HTML_COMMENT_RE, block[0])))
            if line_start < pre_end:
                container_paragraph = False
                masked = pre_end - line_start
                if masked >= len(line):
                    out.append(blank(line))
                else:
                    first_of_paragraph = number
                    paragraph.append(blank(line[:masked]) + line[masked:])
                continue
        margin = 0
        content = line
        if not in_comment:
            quoted_code = False
            had_paragraph = container_paragraph and continued == len(containers)
            if indented_code and not nonblank:
                out.append(line)
                continue
            if indented_code and indent < 4:
                indented_code = False
            if container_fences:
                del containers[continued:]
                content = open_containers(relative, containers, paragraph_open=had_paragraph)
                had_paragraph = had_paragraph and continued == len(containers)
                trimmed = content.strip()
                quoted_indent = (None in containers or container_indents) and content.startswith("    ")
                if quoted_indent:
                    # Indented code cannot interrupt a paragraph in the same quote.
                    quoted_code = not had_paragraph
                    container_paragraph = bool(trimmed and not quoted_code)
                else:
                    container_paragraph = bool(trimmed and not PARAGRAPH_BOUNDARY_RE.match(trimmed))
            else:
                while nonblank and list_indents and indent < list_indents[-1]:
                    list_indents.pop()
                if list_fences and list_indents:
                    margin = list_indents[-1]
                while marker := LIST_MARKER_RE.match(expanded, margin):
                    if not list_fences:
                        list_indents.clear()
                        list_indents.append(marker.end())
                        break
                    margin = marker.end()
                    list_indents.append(margin)
                if margin:
                    content = expanded[margin:]
            raw_text = HTML_RAW_TEXT_RE.match(content) if raw_divs else None
            if raw_divs and (raw_text or HTML_BLOCK_RE.match(content)
                             or (not had_paragraph and HTML_SEARCH_RE.match(content))):
                flush()
                if not in_comment:
                    closing_tag = f"</{raw_text[1].casefold()}>" if raw_text else None
                    if closing_tag is None or closing_tag not in content.casefold():
                        raw_html = margin, closing_tag
                    container_paragraph = False
                    out.append(blank(line))
                    continue
            after_blank = number == 1 or not lines[number - 2].strip()
            if quoted_code or (indented_code or (after_blank and indent >= 4 and not (list_indents or containers))) and nonblank:
                flush()
                indented_code = not quoted_code
                container_paragraph = False
                out.append(blank(line))
                continue
        opening = None if in_comment else FENCE_RE.match(content.lstrip(" \t") if loose_fences else content)
        if opening and not (opening.group(2)[0] == "`" and "`" in opening.group(3)):
            flush()
            if not in_comment:
                container_paragraph = False
                fence = (opening.group(2)[0], len(opening.group(2)), number, margin)
                expose_fence = opening.group(3).strip() in expose_fences
                if fenced_lines is not None:
                    fenced_lines.add(number)
                out.append(blank(line))
                continue
        if not line.strip() and not in_comment:
            flush()
            out.append(line)
            first_of_paragraph = number + 1
            continue
        if not paragraph:
            first_of_paragraph = number
        paragraph.append(line)
    flush()
    open_things = []
    if fence is not None:
        open_things.append((fence[2], "fence-open"))
    if in_comment:
        open_things.append((comment_line, "comment-open"))
    return "\n".join(out), open_things


def mask_source(body: str, *, raw_divs=False) -> str:
    """Mask code, comments, maths and raw material without moving source offsets."""
    from pdfmd_base.markdown import container_lines

    lines = body.split("\n")
    contents = [content for content, _, _ in container_lines(lines)]
    widths = [len(line) - len(content) for line, content in zip(lines, contents)]
    relative = "\n".join(contents)
    masked, _ = mask_code(body, container_fences=True, container_indents=True, raw_divs=raw_divs)
    views = masked.split("\n")
    literal = {}
    starts = [found.end() for found in re.finditer("\n", body)]
    for display in DISPLAY_MATH_RE.finditer(body):
        if masked[display.start():display.start() + 2] == "$$":
            line = bisect.bisect_right(starts, display.start()) + 1
            literal[line] = line + display[0].count("\n")
    relative_starts = [found.end() for found in re.finditer("\n", relative)]
    for pattern in (RAW_BLOCK_RE, PRE_BLOCK_RE, RAW_HTML_BLOCK_RE):
        for block in pattern.finditer(relative):
            line = bisect.bisect_right(relative_starts, block.start())
            opening = block[0].lstrip()[0]
            if views[line][widths[line]:].lstrip().startswith(opening):
                literal[line + 1] = line + 1 + block[0].count("\n")
    if literal:
        # A code-looking line in a raw or maths block cannot start a fence.
        last = 0
        blocks = {}
        for start, end in sorted(literal.items()):
            if start > last:
                blocks[start] = last = end
        masked, _ = mask_code(body, container_fences=True, maths_lines=blocks, container_indents=True, raw_divs=raw_divs)
        views = masked.split("\n")
    visible = "\n".join(view[width:] for view, width in zip(views, widths))
    for pattern in (INLINE_MATH_RE, HTML_TAG_RE, LINK_TARGET_RE):
        visible = blank_matches(pattern, visible)
    return "\n".join(line[:width] + rest for line, width, rest in zip(views, widths, visible.split("\n")))


def plain_heading(text: str) -> str:
    """A heading's text without its markup (what Pandoc and GitHub make an identifier from)."""
    text = re.sub(r"\s+\{[^{}]*\}\s*$", "", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\{[^}]*\}", r"\1", text)
    text = re.sub(r"\^\[[^\]]*\]", "", text)
    text = re.sub(r"\\(.)", r"\1", text)
    text = text.replace("*", "").replace("`", "")
    return re.sub(r"(?<!\w)_|_(?!\w)", "", text).strip()


def heading_identifiers(text: str) -> set[str]:
    """The ids a heading gets by itself: Pandoc's rule (uncollapsed and collapsed dashes) and GitHub's."""
    plain = plain_heading(text)
    found = set()
    pandoc = "".join(char for char in plain if char.isalnum() or char in "_-. " or char.isspace()).lower()
    pandoc = re.sub(r"\s", "-", pandoc.strip())
    letter = re.search(r"[^\W\d_]", pandoc)
    pandoc = pandoc[letter.start():] if letter else ""
    found.update({pandoc or "section", re.sub(r"-+", "-", pandoc) or "section"})
    github = "".join(char for char in plain.lower() if char.isalnum() or char in "_- ")
    found.add(re.sub(r"\s", "-", github.strip()))
    return found


def default_heading_id(text: str) -> str:
    """Approximate Pandoc Markdown's auto identifier when its reader is unavailable."""
    text = re.sub(r"--+", "", text)
    identifier = "".join(char for char in text if char.isalnum() or char in "_-. ").lower().replace(" ", "-")
    return re.sub(r"^[\W\d_]+", "", identifier) or "section"


def find_file(name: str, folders: list[Path], extensions: tuple[str, ...] = ("",)) -> Path | None:
    path = Path(name)
    places = [path] if path.is_absolute() else [folder / path for folder in folders]
    return next((Path(str(place) + extension) for place in places for extension in extensions
                 if Path(str(place) + extension).exists()), None)


def locate(name: str, folders: list[Path], extensions: tuple[str, ...] = ("",)) -> bool:
    return find_file(name, folders, extensions) is not None


def megabytes(size: int) -> str:
    return f"{size / 1048576:.1f} MB"


def local_target(target: str) -> str | None:
    """The path part of a link or image target when it names a local file, else None (a URL, an anchor, a template)."""
    target = target.strip()
    if not target or target.startswith(("#", "//", "{{", "$", "<")) or SCHEME_RE.match(target) \
            or "(" in target or "\\" in target:
        return None
    target = urllib.parse.unquote(target.split("#")[0].split("?")[0])
    return target or None


# --- The analysis of one source ----------------------------------------------------------------------------------

class Analysis:
    def __init__(self, source: Source, *, container_fences=False):
        self.source = source
        text = source.text
        self.starts = [0] + [found.end() for found in re.finditer("\n", text)]
        front = FRONT_RE.match(text)
        self.front_end = front.end() if front else 0
        self.front_yaml = front.group("yaml") if front else ""
        self.front_start_line = text.count("\n", 0, front.start("yaml")) + 1 if front else 2
        body_first_line = text.count("\n", 0, self.front_end) + 1
        self.pre_blocks = []
        masked_body, self.open_things = mask_code(text[self.front_end:], pre_blocks=self.pre_blocks,
                                                  container_fences=container_fences)
        self.after_pre = {}
        for offset, block in self.pre_blocks:
            end = self.front_end + offset + len(block)
            line = self.line(end - 1)
            self.after_pre[line] = end - self.starts[line - 1]
        self.open_things = [(line + body_first_line - 1, code) for line, code in self.open_things]
        self.masked = blank(text[:self.front_end]) + masked_body        # code and comments gone
        self.plain = blank_matches(INLINE_MATH_RE, blank_matches(DISPLAY_MATH_RE, self.masked))   # math gone too
        cited = blank_matches(URL_RE, blank_matches(LINK_TARGET_RE, self.plain))
        self.cited = blank_matches(DEFINITION_LINE_RE, cited)
        self.ignored = self.directives(text)

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)

    def ignores(self, line: int, code: str) -> bool:
        silenced = self.ignored.get(line, frozenset())
        return silenced is None or code in silenced

    def directives(self, text: str) -> dict[int, frozenset | None]:
        """line -> the codes a `<!-- pdfmd-check: ignore CODE -->` on that line or the one above turns off (None = all)."""
        ignored: dict[int, frozenset | None] = {}
        matches = DIRECTIVE_RE.finditer(text, self.front_end)
        first = next(matches, None)
        if first is None:
            return ignored

        from itertools import chain
        from pdfmd_obsidian.comments import _indented_code

        body = text[self.front_end:]
        # Protect indented code relative to list and quote markers before
        # locating real comment openers with the usual inline and fence mask.
        lines = body.split("\n")
        code_starts = {start for start, _ in _indented_code(body)}
        offset = 0
        for index, line in enumerate(lines):
            if offset in code_starts:
                lines[index] = blank(line)
            offset += len(line) + 1
        masked, _ = mask_code("\n".join(lines), container_fences=True, pre_blocks=[], keep_comment_openers=True)
        masked = blank_matches(DISPLAY_MATH_RE, masked)
        for found in chain((first,), matches):
            if escaped_opener(text, found.start()) or not masked.startswith("<!--", found.start() - self.front_end):
                continue
            line = self.line(found.start())
            words = (item.casefold() for item in re.split(r"[,\s]+", found.group(1) or "") if item)
            codes = frozenset(CODE_ALIASES.get(word, word) for word in words)
            for target in (line, line + 1):
                previous = ignored.get(target, frozenset())
                ignored[target] = None if (not codes or previous is None) else previous | codes
        return ignored


@dataclass
class Findings:
    problems: list[Problem] = field(default_factory=list)

    def add(self, analysis: Analysis, line: int, code: str, message: str, *, severity=None) -> None:
        if analysis.ignores(line, code):
            return
        self.problems.append(Problem(analysis.source.label, line, code, message, severity))


def suggestion(word: str, known) -> str:
    close = difflib.get_close_matches(word, sorted(known), n=1, cutoff=0.75)
    return f" (did you mean {close[0]}?)" if close else ""


def lint(sources: list[Source], bibliography: Bibliography | None = None, ignore: frozenset = frozenset(),
         folders: list[Path] | None = None, asset_limit: int | None = None,
         calc: "tuple[list, list] | None" = None, citation_key: Callable | None = None,
         extra_problems=(), read_heading_ids: Callable | None = None, excerpt_keys: frozenset[str] = frozenset(),
         *, analyses: list[Analysis] | None = None) -> list[Problem]:
    """The problems of ``sources`` taken as one document (a scaffold and its parts, or a single file), in order.
    ``folders`` are searched for files after the source's own folder; ``asset_limit`` (bytes) is the size budget of an
    image or data file; ``calc`` is what the calculator's filter found (see calc_names): the uses of undefined names and
    the definitions of names defined more than once. ``analyses`` lets --check reuse its source scans."""
    if analyses is None:
        analyses = [Analysis(source) for source in sources]
    findings = Findings()
    for analysis in analyses:
        front_matter(analysis, findings)
        for line, code in analysis.open_things:
            findings.add(analysis, line, code, {
                "fence-open": "this code fence is never closed (the rest of the document is code)",
                "comment-open": "this <!-- is never closed (the rest of the document is hidden)"}[code])
    ids = document_ids(analyses, findings)
    headings(analyses, findings, ids, read_heading_ids)
    for analysis in analyses:
        places = list(dict.fromkeys([analysis.source.path or Path.cwd(), *(folders or [])]))
        images_and_files(analysis, findings, places, asset_limit)
        links(analysis, findings, places, ids)
        structure(analysis, findings)
        stray_attributes(analysis, findings)
        empty_emphasis(analysis, findings)
        digit_math(analysis, findings)
    cross_references(analyses, findings, ids)
    footnotes(analyses, findings)
    citations(analyses, findings, bibliography, citation_key, excerpt_keys)
    if calc:
        calc_names(analyses, findings, *calc)
    ignored_codes = {CODE_ALIASES.get(code, code) for code in ignore}
    problems = [problem for problem in [*findings.problems, *extra_problems] if problem.code not in ignored_codes]
    order = {analysis.source.label: number for number, analysis in enumerate(analyses)}
    return sorted(problems, key=lambda item: (order.get(item.file, 0), item.line))


# --- The checks --------------------------------------------------------------------------------------------------

def front_matter(analysis: Analysis, findings: Findings) -> None:
    text = analysis.source.text
    if not analysis.front_end:
        text = text.lstrip("\ufeff")
        opened = re.match(BLANK_LINES, text).end()
        first = text[opened:].split("\n", 2)
        if first[0].strip() == "---" and len(first) > 1 and re.match(r"[\w-]+\s*:", first[1]):
            findings.add(analysis, text.count("\n", 0, opened) + 1, "front-matter", "the front matter opened here is never closed (--- or ...)")
        return
    if yaml is not None:
        try:
            yaml.safe_load(analysis.front_yaml)
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            reason = (getattr(error, "problem", None) or str(error)).split("\n")[0]
            findings.add(analysis, (mark.line if mark else 0) + analysis.front_start_line, "front-matter",
                         f"YAML does not parse: {reason}")
    seen: dict[str, int] = {}
    for offset, line in enumerate(analysis.front_yaml.split("\n")):
        key = re.match(r"([A-Za-z_][\w-]*)\s*:", line)
        if key:
            if key.group(1) in seen:
                findings.add(analysis, offset + analysis.front_start_line, "front-matter-duplicate",
                             f"'{key.group(1)}' is set twice in the front matter (line {seen[key.group(1)]}); "
                             "the last one wins")
            seen.setdefault(key.group(1), offset + analysis.front_start_line)


def document_ids(analyses: list[Analysis], findings: Findings) -> set[str]:
    """Every id the document defines (explicit {#id}, HTML id=, \\label, and the ones headings get by themselves);
    a {#id} used twice is reported."""
    known: set[str] = set()
    first_seen: dict[str, tuple[str, int]] = {}
    for analysis in analyses:
        for found in ATTRIBUTES_RE.finditer(analysis.masked):
            for identifier in re.findall(r"(?:^|\s)#([^\s{}]+)", found.group(1)):
                if identifier.isdigit():                                 # `{#1}` in a macro definition
                    continue
                line = analysis.line(found.start())
                known.add(identifier)
                if identifier in first_seen:
                    where = first_seen[identifier]
                    place = f"line {where[1]}" if where[0] == analysis.source.label else f"{where[0]} line {where[1]}"
                    findings.add(analysis, line, "id-duplicate", f"{{#{identifier}}} is already used ({place})")
                else:
                    first_seen[identifier] = (analysis.source.label, line)
        for html_text in (analysis.masked, *(block for _, block in analysis.pre_blocks)):
            for tag in HTML_TAG_RE.finditer(html_text):
                known.update(HTML_ID_RE.findall(tag.group(0)))
        known.update(label.strip() for label in LATEX_LABEL_RE.findall(analysis.masked))
    return known


@dataclass(frozen=True)
class Heading:
    analysis: Analysis
    line: int
    end_line: int
    level: int
    text: str


def headings(analyses: list[Analysis], findings: Findings, ids: set[str], read_heading_ids: Callable | None) -> None:
    """Heading levels in document order (a jump), empty headings, `#Heading`, and the ids headings get."""
    previous = 0
    counts: dict[str, int] = {}
    found: list[Heading] = []
    for analysis in analyses:
        lines = analysis.masked.split("\n")
        original = analysis.source.text.split("\n")
        for index, line in enumerate(lines):
            number = index + 1
            start = analysis.after_pre.get(number, 0)
            line = line[start:]
            boundary = start or index == 0 or not lines[index - 1].strip()
            end_line = number
            level, text = 0, ""
            atx = ATX_RE.match(line)
            if atx:
                level = len(atx.group(1))
                text = re.sub(r"[ \t]+#+$", "", original[index][start + atx.end(1):].strip())
            elif ATX_EMPTY_RE.match(line):
                findings.add(analysis, number, "heading-empty", "a heading with no text")
                continue
            elif ATX_NO_SPACE_RE.match(line) and boundary:
                findings.add(analysis, number, "heading-space",
                             "no space after the # (Pandoc reads this line as a paragraph, not a heading)")
                continue
            elif (line.strip() and index + 1 < len(lines) and boundary
                  and SETEXT_RE.match(lines[index + 1]) and not SETEXT_RE.match(line)
                  and not line.startswith(("    ", "\t", ">", "- ", "* ", "+ ", "|", ":"))):
                level, text = (1 if lines[index + 1].lstrip().startswith("=") else 2), original[index][start:].strip()
                end_line += 1
            if not level:
                continue
            if previous and level > previous + 1:
                findings.add(analysis, number, "heading-jump",
                             f"heading level {previous} is followed by level {level} (level {previous + 1} is skipped)")
            previous = level
            found.append(Heading(analysis, number, end_line, level, text))
            for identifier in heading_identifiers(text):
                count = counts.get(identifier, 0)
                counts[identifier] = count + 1
                ids.add(identifier if count == 0 else f"{identifier}-{count}")
    repeated_headings(found, findings, ids, read_heading_ids)
    empty_sections(analyses, found, findings)


def repeated_headings(headings: list[Heading], findings: Findings, ids: set[str], read_heading_ids: Callable | None) -> None:
    groups: dict[tuple[int, str], list[int]] = {}
    used: set[str] = set()
    identifiers: list[str] = []
    for index, heading in enumerate(headings):
        visible = html.unescape(plain_heading(HTML_TAG_RE.sub("", heading.text)))
        text = " ".join(visible.split())
        if text:
            groups.setdefault((heading.level, text), []).append(index)
        attr = ATTRIBUTES_RE.search(heading.text)
        explicit = re.search(r"(?:^|\s)#([^\s{}]+)", attr[1]) if attr and attr.end() == len(heading.text) else None
        if explicit:
            identifier = explicit[1]
        else:
            base = default_heading_id(text)
            identifier, suffix = base, 1
            while identifier in used:
                identifier = f"{base}-{suffix}"
                suffix += 1
        used.add(identifier)
        identifiers.append(identifier)
    if read_heading_ids is not None and any(len(group) > 1 for group in groups.values()):
        parsed = read_heading_ids()
        if [level for level, _ in parsed] == [heading.level for heading in headings]:
            identifiers = [identifier for _, identifier in parsed]
    ids.update(identifiers)
    for (level, text), group in groups.items():
        for index in group[1:]:
            heading = headings[index]
            names = ", ".join(f"#{identifier}" if identifier else "(no id)"
                              for identifier in (identifiers[group[0]], identifiers[index]))
            findings.add(heading.analysis, heading.line, "duplicate-heading",
                         f"{text!r} repeats a level {level} heading ({names})")


def empty_sections(analyses: list[Analysis], headings: list[Heading], findings: Findings) -> None:
    # Count content lines across the scaffold and parts. Code, maths and raw blocks count as body content.
    positions: dict[Analysis, list[int]] = {}
    total = 0
    for analysis in analyses:
        text = analysis.source.text
        body = blank(text[:analysis.front_end]) + blank_matches(HTML_COMMENT_RE, text[analysis.front_end:])
        positions[analysis] = counts = [total]
        for line in body.split("\n"):
            total += bool(line.strip())
            counts.append(total)

    for index, heading in enumerate(headings):
        counts = positions[heading.analysis]
        end = counts[heading.end_line]
        only_heading = (heading.analysis is not analyses[0] and heading.line not in heading.analysis.after_pre
                        and counts[heading.line - 1] == counts[0] and end == counts[-1])
        if only_heading:
            findings.add(heading.analysis, heading.line, "heading-only", "this part contains only its heading")
        elif index + 1 < len(headings):
            next_heading = headings[index + 1]
            if (next_heading.level <= heading.level and next_heading.line not in next_heading.analysis.after_pre
                    and end == positions[next_heading.analysis][next_heading.line - 1]):
                findings.add(heading.analysis, heading.line, "heading-only", "this section contains only its heading")


def images_and_files(analysis: Analysis, findings: Findings, folders: list[Path], limit: int | None = None) -> None:
    text = analysis.plain

    def too_big(path: Path, line: int, target: str) -> None:
        if limit is None:
            return
        try:
            size = path.stat().st_size
        except OSError:
            return
        if size > limit and path.is_file():
            findings.add(analysis, line, "asset-large", f"{target} is {megabytes(size)}, over the {megabytes(limit)} budget")

    def image_at(name: str, offset: int) -> None:
        target = local_target(name)
        if not target:
            return
        line = analysis.line(offset)
        path = find_file(target, folders, IMAGE_EXTENSIONS)
        if path is None:
            findings.add(analysis, line, "image-missing", f"image not found: {target}")
        else:
            too_big(path, line, target)
    for found in IMAGE_RE.finditer(text):
        image_at(found.group(1) or found.group(2) or "", found.start())
    for offset, block in analysis.pre_blocks:
        for found in IMAGE_RE.finditer(block):
            if found.group(2):  # HTML images still render in pre; Markdown examples are literal.
                image_at(found.group(2), analysis.front_end + offset + found.start())
    for found in GRAPHICS_RE.finditer(analysis.masked):
        image_at(found.group(1).strip(), found.start())
    for found in CSV_FILE_RE.finditer(analysis.masked):
        attribute = FILE_ATTRIBUTE_RE.search(found.group(0))
        name = next((item for item in attribute.groups() if item), "") if attribute else ""
        target = local_target(name)
        if not target:
            continue
        line = analysis.line(found.start())
        path = find_file(target, folders)
        if path is None:
            findings.add(analysis, line, "file-missing", f"data file not found: {target}")
        else:
            too_big(path, line, target)


def links(analysis: Analysis, findings: Findings, folders: list[Path], ids: set[str]) -> None:
    for found in LINK_RE.finditer(analysis.plain):
        if found.group(1).startswith("!"):                               # an image inside a link: the image check's
            continue
        raw = found.group(2).strip()
        line = analysis.line(found.start())
        if raw.startswith("#"):
            anchor = urllib.parse.unquote(raw[1:])
            if anchor and anchor not in ids:
                findings.add(analysis, line, "anchor-missing",
                             f"no heading or {{#id}} named '{anchor}'{suggestion(anchor, ids)}")
            continue
        target = local_target(raw)
        if target and not locate(target, folders):
            findings.add(analysis, line, "link-missing", f"link target not found: {target}")


def structure(analysis: Analysis, findings: Findings) -> None:
    stack: list[int] = []
    for number, line in enumerate(analysis.plain.split("\n"), 1):
        closing = DIV_CLOSE_RE.match(line)
        if closing:
            if stack:
                stack.pop()
            else:
                findings.add(analysis, number, "div-stray", "a closing ::: but no div is open")
        elif DIV_OPEN_RE.match(line):
            stack.append(number)
    for number in stack:
        findings.add(analysis, number, "div-open", "this fenced div is never closed")
    count = len(re.findall(r"\$\$", analysis.masked))
    if count % 2:
        last = [found.start() for found in re.finditer(r"\$\$", analysis.masked)][-1]
        findings.add(analysis, analysis.line(last), "math-open", "an odd number of $$ in this file; one is never closed")


def digit_math(analysis: Analysis, findings: Findings) -> None:
    """A `$\\geq$3` or `$\\pm$10`: Pandoc takes it for text, with the dollars printed (the usual cause of a missing glyph)."""
    for found in DIGIT_MATH_RE.finditer(analysis.plain):
        if MATH_LOOKING_RE.search(found.group(1)):
            findings.add(analysis, analysis.line(found.start()), "math-digit",
                         f"`{found.group(0)}` is not math (Pandoc needs the closing $ not followed by a digit); "
                         f"write ${found.group(1)} {found.group(2)}$")


def stray_attributes(analysis: Analysis, findings: Findings) -> None:
    lines = analysis.plain.split("\n")
    original = analysis.source.text.split("\n")
    candidates = []
    for index, line in enumerate(lines):
        start = analysis.after_pre.get(index + 1, 0)
        if (line.lstrip().startswith("{") and (start or index == 0 or not lines[index - 1].strip())
                and ATTRIBUTES_RE.fullmatch(original[index][start:].strip())):
            candidates.append(index)
    if not candidates:
        return
    from pdfmd_tables.celltags import _find_attribute_line
    from pdfmd_tables.scan import _scan_tables

    table_attributes = {_find_attribute_line(original, table.end)
                        for table in _scan_tables(analysis.masked) if table.kind == "pipe"}
    for index in candidates:
        if index not in table_attributes:
            findings.add(analysis, index + 1, "attr-stray",
                         "this attribute block has nothing to attach to and prints as text")


def empty_emphasis(analysis: Analysis, findings: Findings) -> None:
    if not EMPTY_EMPHASIS_RE.search(analysis.cited):
        return
    prose = blank_matches(ATTRIBUTES_RE, analysis.cited)
    for block in reversed(list(RAW_BLOCK_RE.finditer(analysis.plain))):
        start, end = block.span()
        prose = prose[:start] + blank(prose[start:end]) + prose[end:]
    for number, (line, visible) in enumerate(zip(analysis.source.text.split("\n"), prose.split("\n")), 1):
        content = QUOTE_PREFIX_RE.sub("", line)
        if RULE_RE.fullmatch(content) or RULE_RE.fullmatch(LIST_PREFIX_RE.sub("", content)):
            continue
        for found in EMPTY_EMPHASIS_RE.finditer(line):
            if visible[found.start():found.end()] == found.group():
                findings.add(analysis, number, "emphasis-empty", f"empty emphasis markers {found.group()!r} print as text")


def cross_references(analyses: list[Analysis], findings: Findings, ids: set[str]) -> None:
    for analysis in analyses:
        reported: set[str] = set()
        for found in CROSSREF_RE.finditer(analysis.cited):
            label = found.group(1)
            if label not in ids and label not in reported:
                reported.add(label)
                findings.add(analysis, analysis.line(found.start()), "crossref-missing",
                             f"@{label} has no {{#{label}}} to point at{suggestion(label, ids)}")
        for found in LATEX_REF_RE.finditer(analysis.masked):
            for label in (item.strip() for item in found.group(1).split(",")):
                if label and label not in ids and label not in reported:
                    reported.add(label)
                    findings.add(analysis, analysis.line(found.start()), "ref-missing",
                                 f"\\ref{{{label}}} has no \\label{{{label}}} or {{#{label}}} in this document"
                                 f"{suggestion(label, ids)}")


def footnotes(analyses: list[Analysis], findings: Findings) -> None:
    defined = {label for analysis in analyses for label in FOOTNOTE_DEF_RE.findall(analysis.plain)}
    used: set[str] = set()
    for analysis in analyses:
        for found in FOOTNOTE_REF_RE.finditer(analysis.plain):
            used.add(found.group(1))
            if found.group(1) not in defined:
                findings.add(analysis, analysis.line(found.start()), "footnote-missing",
                             f"[^{found.group(1)}] has no [^{found.group(1)}]: definition")
    for analysis in analyses:
        for found in FOOTNOTE_DEF_RE.finditer(analysis.plain):
            if found.group(1) not in used:
                findings.add(analysis, analysis.line(found.start()), "footnote-unused",
                             f"[^{found.group(1)}]: is never referenced")


def citations(analyses: list[Analysis], findings: Findings, bibliography: Bibliography | None,
              citation_key: Callable | None, excerpt_keys: frozenset[str]) -> None:
    if bibliography is None:
        return
    uses: dict[str, list[tuple[Analysis, int]]] = {}
    nocite_all = "*" in bibliography.nocite
    for analysis in analyses:
        for found in CITE_RE.finditer(analysis.cited):
            key = (found.group(1) or found.group(2)).strip()
            if key.split(":")[0] in CROSSREF_KINDS and ":" in key or key.startswith("*"):
                continue                                                  # a cross-reference, or `@*`
            key = citation_key(key) if citation_key else key
            if key is not None:
                key = bibliography.aliases.get(key, key)
                uses.setdefault(key, []).append((analysis, analysis.line(found.start())))
        if bibliography.declared:
            for found in LATEX_CITE_RE.finditer(analysis.masked):
                for key in (item.strip() for item in found.group(1).split(",")):
                    if key == "*" and found.group().startswith("\\nocite"):
                        nocite_all = True
                    elif key and key != "*":
                        uses.setdefault(key, []).append((analysis, analysis.line(found.start())))
    if not bibliography.declared:
        if uses:
            analysis, line = next(iter(uses.values()))[0]
            names = ", ".join(f"@{key}" for key in list(uses)[:4]) + (", ..." if len(uses) > 4 else "")
            findings.add(analysis, line, "cite-no-bibliography",
                         f"{len(uses)} citation(s) ({names}) but no bibliography: or references: is set")
        return
    if not bibliography.complete:
        return
    if analyses and (bibliography.has_files or uses or excerpt_keys) and not nocite_all:
        included = {key.casefold() for key in (*uses, *excerpt_keys)} | bibliography.nocite
        unused = sorted((key for key in bibliography.original_keys or bibliography.keys if key.casefold() not in included),
                        key=lambda key: (key.casefold(), key))
        if unused:
            findings.add(analyses[0], 0, "bib-uncited", "bibliography keys never cited: " + ", ".join(f"@{key}" for key in unused))
    for key, places in uses.items():
        if key.casefold() in bibliography.keys:
            continue
        analysis, line = places[0]
        more = f" ({len(places)} uses)" if len(places) > 1 else ""
        findings.add(analysis, line, "cite-missing",
                     f"@{key} is not in the bibliography{more}{suggestion(key.casefold(), bibliography.keys)}")


# --- The calculator's names ----------------------------------------------------------------------------------------
#
# Which names the calculator (pdfmd_lua/calc.lua) can see is its own business: pdfmd runs the filter in check mode and hands over
# what it found as `uses` -- [(name, text of the place)], one per statement that uses a name nothing defines -- and `definitions` --
# [(name, text of the place, "document" | "constants")], every definition of a name that has several, in document order. The filter
# knows the text of a place, not its line (Pandoc's Markdown reader keeps no positions), so the line is found here, by that text.

CALC_FENCES = ("{=}", "{=calc}")


def calc_places(analysis: Analysis) -> list[tuple[int, str]]:
    """(line, the line with its blanks collapsed) of every line of a source that can hold a calculator place: anything but front
    matter and code (a `{=calc}` fence is calculator lines)."""
    lines = analysis.source.text.split("\n")
    first = analysis.source.text.count("\n", 0, analysis.front_end)
    places, fence = [], None
    for number in range(first, len(lines)):
        line = lines[number]
        found = FENCE_RE.match(line)
        if fence:
            if found and found.group(2)[0] == fence[0][0] and len(found.group(2)) >= len(fence[0]) and not found.group(3).strip():
                fence = None
            elif fence[1]:
                places.append((number + 1, " ".join(line.split())))
            continue
        if found:
            fence = (found.group(2), found.group(3).strip() in CALC_FENCES)
            continue
        places.append((number + 1, " ".join(line.split())))
    return sorted(places + getattr(analysis, "calc_lines", []), key=lambda item: item[0])


def calc_names(analyses: list[Analysis], findings: Findings, uses: list, definitions: list) -> None:
    """`calc-undefined` for each use of a name nothing defines, `calc-redefined` (a note) for a name defined more than once."""
    places = [[(number, text) for number, text in calc_places(analysis)] for analysis in analyses]
    cursors: dict[str, dict[str, tuple[int, int]]] = {"use": {}, "definition": {}}   # text of a place -> (source, index) of the last match

    def locate(text: str, kind: str) -> tuple[int, int] | None:
        key = " ".join(text.split())
        if not key:
            return None
        cursor = cursors[kind]
        start = cursor.get(key, (0, -1))
        for source in range(start[0], len(places)):
            for index in range(start[1] + 1 if source == start[0] else 0, len(places[source])):
                if key in places[source][index][1]:
                    cursor[key] = (source, index)
                    return source, places[source][index][0]
        return None

    group_text, group_names, spot = None, set(), None
    for name, text in uses:
        if text == group_text and name not in group_names:        # another name of the statement just placed
            group_names.add(name)
        else:
            group_text, group_names, spot = text, {name}, locate(text, "use")
        source, line = spot if spot else (0, 0)
        shown = " ".join(text.split())
        shown = shown if len(shown) <= 70 else shown[:67] + "..."
        findings.add(analyses[source], line, "calc-undefined",
                     f"'{name}' is not defined for the calculator; give it a value with `{name} = 2 + 2`{{=}} somewhere "
                     f"(used in `{shown}`)")
    grouped: dict[str, list] = {}
    for name, text, origin in definitions:
        grouped.setdefault(name, []).append((text, origin))
    for name, items in grouped.items():
        found: list[tuple[int, int] | None] = []
        constants = 0
        for text, origin in items:
            if origin == "constants":
                constants += 1
                continue
            found.append(locate(text, "definition"))
        by_file: dict[int, list[int]] = {}
        for spot in found:
            if spot:
                by_file.setdefault(spot[0], []).append(spot[1])
        where = []
        if constants:
            where.append(f"the constants file{' ' + str(constants) + ' times' if constants > 1 else ''}")
        for source, lines in by_file.items():
            label = analyses[source].source.label
            counted = [f"{line}" + (f" (x{lines.count(line)})" if lines.count(line) > 1 else "") for line in dict.fromkeys(lines)]
            where.append(f"{label}: line{'s' if len(counted) > 1 else ''} {', '.join(counted)}")
        if not found or not any(found):
            continue                                              # defined in the constants file only, or nowhere to be found
        last_source, last_line = max((spot for spot in found if spot), key=lambda spot: (spot[0], spot[1]))
        first_source, first_line = min(spot for spot in found if spot)
        findings.add(analyses[first_source], first_line, "calc-redefined",
                     f"{name} is defined {len(items)} times ({'; '.join(where)}); a use below them sees the last one "
                     f"({analyses[last_source].source.label}: line {last_line})")
