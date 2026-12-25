"""Recognise Markdown block quote and list prefixes independently of the content."""
from __future__ import annotations

import re
from functools import lru_cache


LIST_MARKER_RE = re.compile(r" {0,3}(?:[-+*]|([0-9]+)[.)]) +")
QUOTE_MARKER_RE = re.compile(r" {0,3}> ?")
ATX_START_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
# What stands before the first line of a YAML block that says anything, and such a line when it is plainly `key:`.
YAML_COMMENTS_RE = re.compile(r"(?:[ \t]*(?:#[^\n]*|\r)?\n)*(?:[ \t]*#[^\n]*\Z)?")
# PyYAML refuses a tab in many places where Pandoc takes it as a space, more of them without its C part, and it ends a line
# at U+0085, U+2028 and U+2029, which Pandoc reads as ordinary characters (measured with Pandoc 3.13).
PANDOC_READS = {0x85: "x", 0x2028: "x", 0x2029: "x"}
# A character above U+FFFF written as two escapes, and a key with no name at all (`: x`): Pandoc reads both.
SURROGATES_RE = re.compile(r"(?<!\\)((?:\\\\)*)\\u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}")
EMPTY_KEY_RE = re.compile(r"(?m)^((?: |- )*):(?=[ \n]|\Z)")
# The same inside braces and brackets. It gets the name `~`, which changes nothing in a quoted text that looks like one.
EMPTY_FLOW_KEY_RE = re.compile(r"([\[{,] *):(?=[ \n,}\]])")
YAML_KEY_RE = re.compile(r"[ \t]*\w[\w .-]*:(?:[ \t\r\n]|\Z)")


@lru_cache(maxsize=32)
def yaml_root_is_text(block: str) -> bool:
    """Whether the YAML between two fences is something else than a mapping: a sentence, a number, a list. Pandoc then
    reads the block as text. A block with nothing in it but comments, or `null`, is empty front matter; one that does
    not parse is front matter with a mistake. Pandoc's error names that in the first file it reads; where pdfmd takes the
    block off before Pandoc sees it, pdfmd_metadata.left_out warns."""
    start = YAML_COMMENTS_RE.match(block).end()
    if not block[start:start + 1] or YAML_KEY_RE.match(block, start):
        return False                                       # empty, or a mapping (or a mistake): nothing to parse
    from pdfmd_yaml_support import yaml
    if yaml is None:
        return False
    loader = None
    try:
        loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)(block)
        root = loader.get_node() if loader.check_node() else None        # the first document only, as Pandoc does
    except (yaml.YAMLError, RecursionError, ValueError):
        return False
    finally:
        if loader is not None:
            loader.dispose()
    return not (root is None or isinstance(root, yaml.MappingNode) or root.tag == "tag:yaml.org,2002:null")


class FrontPattern:
    """A pattern for the front matter at the top of a text, which matches only when its group ``yaml`` is front matter
    (`yaml_root_is_text`). It has the two methods of a compiled pattern that its readers use."""

    def __init__(self, pattern: str, flags=0):
        self.pattern = re.compile(pattern, flags)

    def match(self, text: str):
        found = self.pattern.match(text)
        return None if found is None or yaml_root_is_text(found["yaml"] or "") else found

    def sub(self, replacement, text: str, count: int = 0) -> str:
        found = self.match(text)
        if found is None:
            return text
        new = replacement(found) if callable(replacement) else found.expand(replacement)
        return new + text[found.end():]


FRONT_BLOCK_RE = FrontPattern(r"(?ms)\A\ufeff?(?:[ \t\u00a0]*\n)*\u00a0*(?:---[ \t]*\n(?=[ \t]*\S)(?P<yaml>.*?)^(?:---|\.\.\.)"
                              r"|\+\+\+[ \t]*\n.*?^\+\+\+)[ \t]*(?:\n|$)")
# Front matter as settings: the one rule for every lookup, Pandoc's own. `---` and then a blank line is a horizontal rule,
# and the text up to a second rule is prose; `---` straight after `---` is an empty block, which has nothing to read. Any
# number of lines that are empty or hold spaces and tabs may come first; the `---` itself is not indented. A block that is
# no mapping (a sentence, a list) is text as well, which FrontPattern checks. A no-break space before the block, which comes with
# text copied from a web page and is not seen, is passed over; `front_margin()` takes it out of the text that Pandoc reads.
BLANK_LINES = r"(?:[ \t\u00a0]*\r?\n)*\u00a0*"
FRONT_MATTER = (BLANK_LINES + r"---[ \t]*\r?\n(?=[ \t]*\S)(?!(?:---|\.\.\.)[ \t]*\r?(?:\n|$))"
                r"(?P<yaml>.*?)\n(?:---|\.\.\.)[ \t]*\r?(?:\n|$)")
FRONT_MATTER_RE = FrontPattern(r"\A" + FRONT_MATTER, re.DOTALL)
# The same block for what passes over it: a byte order mark may come first, and an empty block counts.
FRONT_LINES_RE = FrontPattern(r"\A\ufeff?(?:" + FRONT_MATTER + "|" + BLANK_LINES + r"---[ \t]*\r?\n(?:---|\.\.\.)[ \t]*\r?(?:\n|$))", re.DOTALL)
# A metadata file is YAML from its first line, so a blank line after its `---` changes nothing there.
METADATA_FENCE_RE = re.compile(r"\A(?:[ \t]*\r?\n)*---[ \t]*\r?\n(?P<yaml>.*?)\n(?:---|\.\.\.)[ \t]*\r?(?:\n|$)", re.DOTALL)
DISPLAY_MATH = r"(?<![\\$])(?:\\\\)*\$\$.*?(?<![\\$])(?:\\\\)*\$\$"
THEMATIC_BREAK_RE = re.compile(r"^(?:(?:- *){3,}|(?:\* *){3,}|(?:_ *){3,})$")
PARAGRAPH_BOUNDARY_RE = re.compile(r"(?:#{1,6}(?: |$)|(?:=+|-+) *$|" + THEMATIC_BREAK_RE.pattern[1:] + ")")
REFERENCE_DEFINITION_RE = re.compile(
    r"""^ {0,3}\[([^\[\]\n]+)\]:[ \t]*(?:<([^<>\n]+)>|([^\s<>]+))"""
    r"""(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*$""")
REFERENCE_IMAGE_RE = re.compile(r"!\[([^\[\]\n]+)\](?:\[([^\[\]\n]*)\])?(?![\[(])")


def escaped_opener(text: str, start: int) -> bool:
    back = start
    while back and text[back - 1] == "\\":
        back -= 1
    return (start - back) % 2 == 1


def continue_containers(line: str, containers: list[int | None]) -> tuple[str, int]:
    """Consume the quote markers and list indentation continued from the preceding line."""
    position = 0
    end = len(line.rstrip())
    for index, width in enumerate(containers):
        if width is None:
            quote = QUOTE_MARKER_RE.match(line, position)
            if quote is None:
                return line[position:], index
            position = quote.end()
        elif position >= end or line.startswith(" " * width, position):
            position += width
        else:
            return line[position:], index
    return line[position:], len(containers)


def open_containers(line: str, containers: list[int | None], *, paragraph_open: bool) -> str:
    """Follow new quote and list markers to the line's content."""
    position = 0
    # Only a suffix made from one rule character can be a thematic break.
    # Find that suffix once so a long chain of markers is scanned in linear time.
    rule_text = line.rstrip(" \r")
    rule = rule_text[-1:]
    rule_start = len(rule_text.rstrip(" " + rule)) if rule in ("-", "*", "_") else len(line)
    end = len(line.rstrip())
    while position < len(line):
        if quote := QUOTE_MARKER_RE.match(line, position):
            containers.append(None)
            position = quote.end()
            paragraph_open = False
        elif position >= rule_start and THEMATIC_BREAK_RE.fullmatch(line[position:].lstrip(" ").rstrip("\r")):
            break
        elif item := LIST_MARKER_RE.match(line, position):
            ordinal = item[1]
            if paragraph_open and (ordinal is not None and ordinal.lstrip("0") != "1"
                                   or item.end() >= end):
                break
            paragraph_open = False
            padding = len(item[0]) - len(item[0].rstrip(" "))
            next_position = item.end() - (padding - 1 if padding > 4 else 0)
            containers.append(next_position - position)
            position = next_position
        else:
            break
    return line[position:]


def container_lines(lines):
    """Yield content, active containers, and paragraph starts for source scans."""
    containers: list[int | None] = []
    paragraph = False
    for line in lines:
        relative, continued = continue_containers(line, containers)
        same = continued == len(containers)
        del containers[continued:]
        content = open_containers(relative, containers, paragraph_open=paragraph and same)
        starts = not paragraph or not same or continued != len(containers)
        yield content, tuple(containers), starts
        trimmed = content.strip()
        paragraph = bool(trimmed and not PARAGRAPH_BOUNDARY_RE.match(trimmed))


def front_margin(text: str) -> str:
    """``text`` without the no-break spaces before its front matter, which Pandoc would take for text; as it is without front matter."""
    if "\u00a0" not in text[:len(text) - len(text.lstrip("\ufeff\u00a0 \t\r\n"))] or FRONT_LINES_RE.match(text) is None:
        return text
    top, dashes, rest = text.partition("---")
    return top.replace("\u00a0", "") + dashes + rest


def front_block_end(text: str) -> int:
    """End of leading YAML or TOML, including its closing delimiter."""
    front = FRONT_BLOCK_RE.match(text)
    return front.end() if front else 0


def front_matter_mistake(text: str) -> tuple[int, str] | None:
    """(line, what is wrong) for leading YAML front matter that neither PyYAML nor Pandoc reads, else None."""
    front = FRONT_MATTER_RE.match(text)
    from pdfmd_yaml_support import yaml
    if front is None or yaml is None:
        return None
    first = text.count("\n", 0, front.start("yaml")) + 1
    problems = []
    for block in _pandoc_readings(front["yaml"]):
        problem = _yaml_problem(yaml, block)
        if problem is None:
            return None
        problems.append(problem)
    line, reason = max(problems, key=lambda problem: problem[0])           # the one that no reading of what stands before it cures
    return first + line, reason


def _pandoc_readings(block: str):
    """``block``, then what Pandoc takes it for where PyYAML is stricter: see PANDOC_READS, SURROGATES_RE and EMPTY_KEY_RE. A tab
    at the start of a line is one space or more."""
    yield block
    seen = {block}
    for tab in (" ", "    "):
        plain = SURROGATES_RE.sub(r"\1x", block.replace("\t", tab).translate(PANDOC_READS))
        named = EMPTY_KEY_RE.sub(r'\1"":', plain)
        for reading in (plain, named, EMPTY_FLOW_KEY_RE.sub(r"\1~ : ", named)):
            if reading not in seen:
                seen.add(reading)
                yield reading


def _yaml_problem(yaml, block: str) -> tuple[int, str] | None:
    """(line in ``block`` from 0, what is wrong) when PyYAML does not read it. An anchor may be given twice, as YAML 1.2 and
    Pandoc have it; PyYAML's own composer refuses that."""
    anchors, documents = set(), 0
    try:
        for event in yaml.parse(block, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
            if isinstance(event, yaml.AliasEvent) and event.anchor not in anchors:
                return event.start_mark.line, f"found undefined alias {event.anchor!r}"
            anchors.add(getattr(event, "anchor", None))
            documents += isinstance(event, yaml.DocumentStartEvent)
            if documents > 1:
                return event.start_mark.line, "found another document"
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        reason = (getattr(error, "problem", None) or str(error)).split("\n")[0]
        return (min(mark.line, block.count("\n")) if mark else 0), reason
    except (RecursionError, ValueError) as error:
        return 0, str(error).split("\n")[0]
    return None


def front_line_count(lines: list[str]) -> int:
    """How many of a document's lines its YAML front matter takes, with the blank lines before it."""
    first = next((line for line in lines if line.strip("\ufeff\u00a0 \t\r")), "")
    if not first.lstrip("\ufeff\u00a0").startswith("---"):
        return 0
    text = "\n".join(lines)
    front = FRONT_LINES_RE.match(text)
    return text.count("\n", 0, front.end()) + (text[front.end() - 1] != "\n") if front else 0


def image_reference_targets(text: str):
    """Yield (image offset, definition target span, target) from masked Markdown."""
    if "![" not in text or "]:" not in text:
        return
    front = front_block_end(text.replace("\r\n", "\n"))
    lines = text.splitlines(keepends=True)
    content_lines = [line.rstrip("\r\n") for line in lines]
    definitions = {}
    offset = normal_offset = front_offset = 0
    previous_definition = None
    for line, content_line, (content, containers, starts) in zip(lines, content_lines, container_lines(content_lines)):
        if normal_offset < front:
            front_offset = offset + len(line)
        match = REFERENCE_DEFINITION_RE.fullmatch(content) if normal_offset >= front else None
        if match and (starts or previous_definition == containers):
            label = " ".join(match[1].split()).casefold()
            group = 2 if match[2] is not None else 3
            begin, end = match.span(group)
            start = offset + len(content_line) - len(content)
            target = (start + begin, start + end, match[group])
            # Pandoc Markdown and GFM disagree on which duplicate wins.
            definitions[label] = target if label not in definitions else None
            previous_definition = containers
        else:
            previous_definition = None
        offset += len(line)
        normal_offset += len(line.replace("\r\n", "\n"))
    for match in REFERENCE_IMAGE_RE.finditer(text):
        if match.start() < front_offset or escaped_opener(text, match.start()):
            continue
        label = " ".join((match[2] or match[1]).split()).casefold()
        if target := definitions.get(label):
            yield match.start(), *target
