"""Lower opt-in rst markup to Markdown before Pandoc reads it.

The seam uses the shared literal-source mask, display_path, yaml, and the
metadata_cwd, pandoc_working_directory, resource_path_option and Pandoc option
scanner. Writer routes scope their primary document and options during preparation.
"""

from __future__ import annotations

import os
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from pdfmd_base import core
from pdfmd_base.markdown import container_lines, continue_containers, escaped_opener, front_block_end
from pdfmd_log import emit


ADMONITIONS = frozenset(("note", "warning", "tip", "important", "caution", "danger", "hint",
                         "attention", "error", "seealso"))
DIRECTIVES = ADMONITIONS | {"math", "code-block", "code", "image"}
READERS = frozenset(("markdown", "markdown_strict", "markdown_mmd", "markdown_phpextra",
                     "gfm", "commonmark", "commonmark_x"))
DIRECTIVE = re.compile(r"\.\.[ \t]+([a-z][a-z-]*)::(?:[ \t]+(.*?))?[ \t]*$", re.I)
COMMENT = re.compile(r"\.\.[ \t]+comment[ \t]*$", re.I)
OPTION = re.compile(r":([a-z][a-z-]*):(?:[ \t]+(.*?))?[ \t]*$", re.I)
ROLE = re.compile(r":(math|code|kbd|sub|sup|ref|doc|class):`([^`\n]+)`(?!`)", re.I)
INDENT = re.compile(r"[ \t]*")
TRIGGERS = re.compile(r"\.\.[ \t]|:[a-z]+:`", re.I)
YAML_OPEN = re.compile(r"---[ \t]*$")
ROLE_EXTENSIONS = {"math": "tex_math_dollars", "kbd": "bracketed_spans",
                   "sub": "subscript", "sup": "superscript"}
YAML_CLOSE = re.compile(r"(?:---|\.\.\.)[ \t]*$")
_IMAGE_RESOURCES = ContextVar("rst_image_resources", default=None)


def markdown_reader(reader):
    return reader is None or re.split(r"[+-]", reader, maxsplit=1)[0] in READERS


def _extensions(reader):
    return {name: sign for sign, name in re.findall(r"([+-])([^+-]+)", reader or "")}


def reader_for(reader):
    """Supply the Markdown extensions used by the translated constructs."""
    base = re.split(r"[+-]", reader or "markdown", maxsplit=1)[0]
    additions = ["fenced_divs", "bracketed_spans", "tex_math_dollars", "subscript", "superscript"]
    if base in ("gfm", "commonmark", "commonmark_x"):
        additions.append("attributes")
    if base.startswith("markdown") and base != "markdown":
        additions.extend(("backtick_code_blocks", "fenced_code_blocks"))
    extensions = _extensions(reader)
    return (reader or "markdown") + "".join("+" + name for name in additions if name not in extensions)


@contextmanager
def image_resources(document, metadata, pandoc_options, no_auto):
    token = _IMAGE_RESOURCES.set((document, tuple(metadata), pandoc_options, no_auto))
    try:
        yield
    finally:
        _IMAGE_RESOURCES.reset(token)


def _image_policy(document, metadata, mode):
    """Check local targets against the folders supplied to the normal reader."""
    if document is None or mode == "comments":
        return None
    document, metadata, options, no_auto = _IMAGE_RESOURCES.get() or (document, metadata, (), None)
    cwd = core.pandoc_working_directory(core.metadata_cwd(metadata, document.parent))
    automatic = core.resource_path_option(document.parent, cwd, metadata, document=document, no_auto=no_auto)
    folders = core.deferred("pdfmd_config.pandoc_defaults", "resource_paths")(
        [*automatic, *options], cwd, document, metadata)
    roots = {}
    for folder in folders:
        if folder is None:
            roots[None] = None
            continue
        try:
            roots[(cwd / folder).resolve()] = None
        except (OSError, RuntimeError, ValueError):
            continue
    known_roots = [root for root in roots if root is not None]
    check = mode == "check" or bool(os.environ.get("PDFMD_FIGURE_REPORT"))

    def admission(argument):
        try:
            uri = urlsplit(argument)
            name = unquote(re.split(r"[?#]", argument, maxsplit=1)[0])
            # Backslashes and network-path references have different meanings
            # in the local filesystem and in Pandoc's URI handling.
            if not name or "\\" in name or name.startswith("//") or any(
                    ord(char) < 32 or 127 <= ord(char) < 160 for char in name):
                return "refused"
            path = Path(name)
            if uri.scheme and not path.is_absolute():
                return "allowed" if not check and uri.scheme in ("http", "https") and uri.netloc else "refused"
            contained = False
            candidates = (cwd,) if path.is_absolute() else roots
            for root in candidates:
                if root is None:
                    return "unverified"  # A skipped defaults file could shadow the next candidate.
                try:
                    target = (root / path).resolve()
                    inside = any(target.is_relative_to(allowed_root) for allowed_root in known_roots)
                    if path.is_absolute() and not inside:
                        return "outside"
                    if target.is_file():
                        return "allowed" if inside else "outside"
                    contained |= inside
                except (OSError, RuntimeError):
                    continue
            return "allowed" if contained else "refused"
        except (OSError, RuntimeError, ValueError):
            return "refused"

    return admission


def _extent(lines, start, containers):
    """Use the first nonblank body's indent as the directive's margin."""
    end = start
    margin = None
    contents = []
    for index in range(start, len(lines)):
        line = lines[index]
        relative, continued = continue_containers(line, containers)
        if continued < len(containers):
            break
        if relative.strip():
            indent = len(INDENT.match(relative)[0].expandtabs(4))
            if not indent or margin is not None and indent < margin:
                break
            if margin is None:
                margin = indent
            lead = INDENT.match(relative)[0]
            contents.append(lead.expandtabs(4)[margin:] + relative[len(lead):])
            end = start + len(contents)
        else:
            contents.append("")
    return end, contents[:end - start]


def _options(body, *, image=False):
    """Take the option field list from the beginning of the directive body."""
    start = next((i for i, line in enumerate(body) if line.strip()), len(body))
    options = {}
    while start < len(body) and (match := OPTION.fullmatch(body[start])):
        key = match[1].casefold()
        value = [match[2]] if match[2] else []
        start += 1
        if image and key == "alt":
            while start < len(body) and body[start].strip() and body[start][0] in " \t":
                value.append(body[start].strip())
                start += 1
        options[key] = " ".join(value)
    rest = body[start:]
    return options, rest


def _render(kind, argument, body, notes):
    if kind in ADMONITIONS:
        title = quote(argument or kind.capitalize(), safe="")
        return [f'::: {{.pdfmd-mkdocs-callout kind="{kind}" title="{title}" fold="none" rst="true"}}', "",
                *body, "", ":::"]
    if kind == "math":
        start = next(i for i, line in enumerate(body) if line.strip())
        return ["$$", *body[start:], "$$"]
    options, body = _options(body, image=kind == "image")
    if kind == "image":
        alt = re.sub(r"([\\\[\]])", r"\\\1", options.get("alt", ""))
        url = quote(argument, safe="/:?&=%#@+;,~!$'*-._")
        return [f"![{alt}](<{url}>)"]
    if options:
        notes["options"].update(options)
    start = next((i for i, line in enumerate(body) if line.strip()), None)
    if start is None:
        return []
    body = body[start:]
    backticks = max((len(run) for line in body for run in re.findall(r"`+", line)), default=2)
    fence = "`" * max(3, backticks + 1)
    language = argument if re.fullmatch(r"[A-Za-z0-9_+.-]+", argument) else ""
    return [fence + language, *body, fence]


def _visible(text, reader):
    mask_source = core.deferred("pdfmd_check.lint", "mask_source")
    base, *extensions = re.split(r"(?=[+-])", reader or "markdown")
    commonmark = base in ("commonmark", "commonmark_x", "gfm")
    visible = mask_source(text, raw_divs=commonmark)
    yaml_enabled = next((mode[0] == "+" for mode in reversed(extensions) if mode[1:] == "yaml_metadata_block"),
                        base in ("markdown", "commonmark_x", "gfm"))
    if not yaml_enabled or "---" not in visible or core.yaml is None:
        return visible

    from pdfmd_yaml_support import safe_load_settings

    original = text.split("\n")
    masked = visible.split("\n")
    start = None
    for index, line in enumerate(masked):
        if start is not None and YAML_CLOSE.fullmatch(line):
            try:
                metadata = safe_load_settings(core.yaml, "\n".join(original[start + 1:index]))
            except core.yaml.YAMLError:
                metadata = None
            if isinstance(metadata, dict):
                masked[start:index + 1] = [" " * len(row) for row in masked[start:index + 1]]
                start = None
                continue
            start = None
        if start is None and YAML_OPEN.fullmatch(line) and (index == 0 or not original[index - 1].strip()):
            start = index
    return "\n".join(masked)


def _blocks(text, mode, notes, reader, extensions, image_admission):
    lines = text.split("\n")
    visible = _visible(text, reader).split("\n")
    result = []
    skip = 0
    after_directive = False
    for i, (line, (content, containers, starts)) in enumerate(zip(lines, container_lines(lines))):
        if i < skip:
            continue
        opening = len(line) - len(content)
        eligible = (starts or after_directive) and visible[i][opening:].startswith("..")
        match = DIRECTIVE.fullmatch(content) if eligible else None
        kind = match[1].casefold() if match else ""
        comment = eligible and COMMENT.fullmatch(content)
        after_directive = False
        disabled = (kind == "math" and extensions.get("tex_math_dollars") == "-"
                    or kind in ADMONITIONS and extensions.get("fenced_divs") == "-"
                    or kind in ("code", "code-block") and extensions.get("backtick_code_blocks") == "-")
        if not comment and (kind not in DIRECTIVES or mode == "comments" or disabled):
            result.append(line)
            continue
        end, body = _extent(lines, i + 1, containers)
        if comment:
            result.extend("" if not row.strip() else " " * len(row) for row in lines[i:end])
            skip, after_directive = end, True
            continue
        argument = (match[2] or "").strip()
        if kind == "image" and argument and image_admission is not None:
            admission = image_admission(argument)
            if admission != "allowed":
                if admission != "unverified":
                    notes["images"].add(admission)
                result.append(line)
                continue
        complete = bool(argument) if kind == "image" else any(body)
        rendered = _render(kind, argument, body, notes) if complete else []
        if not rendered:
            notes["empty"].add(kind)
            result.append(line)
            continue
        if kind == "image":
            _, following = _options(body, image=True)
            end -= len(following)
        prefix = line[:opening]
        # Subsequent lines retain the surrounding quote and list, including
        # when the opener itself began a new list item.
        continuation = re.sub(r"(?:[-+*]|[0-9]+[.)])(?= +)", lambda marker: " " * len(marker[0]), prefix)
        if mode == "check":
            if kind in ADMONITIONS:
                retained = [continuation + row if row else continuation.rstrip() for row in body]
                result.extend((prefix.rstrip(), *retained))
            elif kind == "image":
                result.extend((prefix + rendered[0], *[""] * (end - i - 1)))
            else:
                result.extend((prefix.rstrip(), *[""] * (end - i - 1)))
        else:
            if not prefix and result and result[-1].strip():
                result.append("")
            result.extend((prefix + rendered[0], *(continuation + row if row else continuation.rstrip()
                                                   for row in rendered[1:]), continuation.rstrip()))
        skip, after_directive = end, True
    return "\n".join(result)


def _roles(text, notes, reader, extensions):
    if ":`" not in text:
        return text
    visible = _visible(text, reader)
    pieces = []
    end = 0
    for role in ROLE.finditer(text):
        start = role.start()
        if visible[start] != ":":
            continue
        kind, value = role[1].casefold(), role[2]
        if extensions.get(ROLE_EXTENSIONS.get(kind)) == "-":
            continue
        if escaped_opener(text, start):
            replacement = re.sub(r"([\\`*_\[\]<>$~^])", r"\\\1", role[0])
        elif kind == "math":
            if not value.strip():
                continue
            replacement = "$" + value.strip() + "$"
        elif kind == "code":
            replacement = "`" + value + "`"
        elif kind == "kbd":
            replacement = "[" + re.sub(r"([\\\[\]])", r"\\\1", value) + "]{.kbd}"
        elif kind in ("sub", "sup"):
            marker = "~" if kind == "sub" else "^"
            replacement = marker + re.sub(r"([\\~^ ])", r"\\\1", value) + marker
        else:
            notes["unresolved"].add(kind)
            replacement = re.sub(r"([\\`*_\[\]<>$~^])", r"\\\1", role[0])
        pieces.extend((text[end:start], replacement))
        end = role.end()
    return "".join((*pieces, text[end:]))


def convert(text, mode="pandoc", *, path=None, reader=None, document=None, metadata=()):
    """Apply the stage-one subset to an already selected Markdown source."""
    if not TRIGGERS.search(text):
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    normal = text.replace("\r\n", "\n")
    start = front_block_end(normal)
    notes = {"empty": set(), "options": set(), "unresolved": set(), "images": set()}
    extensions = _extensions(reader)
    image_admission = None
    if re.search(r"\.\.[ \t]+image::", normal, re.I):
        image_admission = _image_policy(document, list(metadata), mode)
    body = _blocks(normal[start:], mode, notes, reader, extensions, image_admission)
    if mode != "comments":
        body = _roles(body, notes, reader, extensions)
    if path is not None:
        label = core.display_path(path)
        if notes["empty"]:
            names = ", ".join(sorted(notes["empty"]))
            emit("note", "rst-empty-directive", f"NOTE  {label}: rst directive has no body or image path: {names}", file=sys.stderr, source=path)
        if notes["options"]:
            names = ", ".join(sorted(notes["options"]))
            emit("note", "rst-code-options", f"NOTE  {label}: rst code options ignored: {names}", file=sys.stderr, source=path)
        if notes["unresolved"]:
            names = ", ".join(sorted(notes["unresolved"]))
            emit("note", "rst-unresolved-roles", f"NOTE  {label}: unresolved rst roles kept literal: {names}", file=sys.stderr, source=path)
        if notes["images"]:
            level, tag = ("warning", "WARN") if "refused" in notes["images"] else ("note", "NOTE")
            emit(level, "rst-image-outside-resources",
                 f"{tag}  {label}: rst image target refused by the resource folder or figure-check rule. "
                 "Use a local image inside a resource folder or add its folder with --resource-path=DIR. "
                 "For a remote image, use a local copy when checking figures.",
                 file=sys.stderr, source=path)
    result = normal[:start] + body
    return text if result == normal else result.replace("\n", newline)
