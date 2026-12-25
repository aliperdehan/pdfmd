r"""Project-local references inside TeX files read with \input."""

from __future__ import annotations

import os
import re
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from pdfmd_base import core
from pdfmd_log import emit


INPUT = r"input|InputIfFileExists"
ASSET = (r"includegraphics\*?|includepdf|pgfplotstableread|pgfplotstabletypeset|lstinputlisting|verbatiminput|csvreader"
         r"|addplot\+?(?:\s*\[[^\]\n]*\])?\s*table")
REFERENCE = re.compile(
    r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}.*?\\end\{\1\}"
    r"|\\verb\*?([^A-Za-z@\s])[^\n]*?\2|\\[\\%]|%[^\n]*"
    rf"|\\(?P<command>{INPUT}|{ASSET})(?:\s*\[[^\]\n]*\])?\s*\{{(?P<name>[^{{}}\n]+)\}}",
    re.S,
)
HAS_INPUT = re.compile(r"\\(?:" + INPUT + r")\s*\{")
TEX_COMMANDS = {"input", "InputIfFileExists"}
GRAPHIC_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg")
SOURCE_EXTENSIONS = (".md", ".markdown", ".mdown", ".mkd", ".qmd", ".txt", ".tex", ".latex", ".yaml", ".yml")


def markdown_tex(text: str) -> str:
    """Mask ordinary code while exposing the contents of explicit raw TeX."""
    from pdfmd_check.lint import blank, mask_code
    from pdfmd_tex.inputs import RAW_INLINE_RE

    pieces = list(text)
    for found in RAW_INLINE_RE.finditer(text):
        if found[2] in ("tex", "latex"):
            pieces[found.start():found.end()] = (blank(text[found.start():found.start(1)]) + found[1]
                                                + blank(text[found.end(1):found.end()]))
    return mask_code("".join(pieces), container_fences=True, container_indents=True,
                     expose_fences=("{=tex}", "{=latex}"))[0]


def _is_file(path: Path) -> bool:
    """`Path.is_file()`, which raises for a name that is too long (before Python 3.14) and for one that no file can have."""
    try:
        return path.is_file()
    except (OSError, ValueError):
        return False


class IncludedPaths:
    def __init__(self, document: Path, cwd: Path, stack: ExitStack, warned: set, *, kit_document=None, metadata=(), no_auto=None):
        self.document = document.resolve()
        self.cwd = cwd.resolve()
        self.stack = stack
        self.warned = warned
        self.kit_document = kit_document
        self.metadata = metadata
        self.resource_kits = (core.deferred("pdfmd_kitset", "resource_kits")(kit_document, metadata, no_auto)
                              if kit_document is not None else [])
        self.scratch: Path | None = None
        self.saved = 0
        self.fragments: dict[Path, Path] = {}
        self.aliases: dict[Path, Path] = {}
        self.active: set[Path] = set()

    def scratch_file(self, name: str) -> Path:
        if self.scratch is None:
            self.scratch = Path(self.stack.enter_context(TemporaryDirectory(prefix="pdfmd-tex-inputs-")))
        self.saved += 1
        folder = self.scratch / str(self.saved)
        folder.mkdir()
        return folder / name

    def save(self, text: str, name: str) -> Path:
        path = self.scratch_file(name)
        path.write_text(text, encoding="utf-8")
        return path

    def percent_alias(self, path: Path) -> Path | None:
        """Stage only the already selected project file, within this build's scratch scope."""
        if path in self.aliases:
            return self.aliases[path]
        resolved = path.resolve()
        if not resolved.is_relative_to(self.document):
            return None
        alias = self.scratch_file(path.name)
        if "%" in alias.as_posix():
            return None
        try:
            copyfile(resolved, alias)
        except OSError:
            return None
        self.aliases[path] = alias
        return alias

    def lookup(self, name: str, command: str, source: Path, nested: bool) -> Path | None:
        if any(char in name for char in "\\#%{}$^~") or "://" in name:
            return None                        # macro, TeX syntax, or a URL
        absolute = Path(name).is_absolute()
        directories = [self.cwd, self.document, source.parent]
        if nested:
            directories = [source.parent, self.document, self.cwd]
        extensions = ("",)
        if not Path(name).suffix:
            if command in TEX_COMMANDS:
                extensions += (".tex",)
            elif command.startswith("includegraphics"):
                extensions += GRAPHIC_EXTENSIONS
            elif command == "includepdf":
                extensions += (".pdf",)
        if self.resource_kits and not absolute and len(Path(name).parts) == 1:
            return core.deferred("pdfmd_kitset", "find_resource")(
                self.kit_document, tuple(name + ext for ext in extensions), self.metadata,
                kits=self.resource_kits, fallback=directories)
        found = {}
        for folder in dict.fromkeys(directories):
            match = next((folder / (name + ext) for ext in extensions if _is_file(folder / (name + ext))), None)
            if match is not None:
                found[folder] = match
            if absolute:
                break
        if nested and not absolute and source.parent != self.document:
            local, main = found.get(source.parent), found.get(self.document)
            if local is not None and main is not None and local.resolve() != main.resolve():
                pair = local, main
                if pair not in self.warned:
                    self.warned.add(pair)
                    emit("warning", "tex-input-shadow", f"WARN  TeX input path: {core.under_home(local)} and {core.under_home(main)} both exist; "
                          f"using {core.under_home(local)}", file=sys.stderr)
        return next(iter(found.values()), None)

    def rewrite(self, text: str, source: Path, *, nested: bool = False, markdown: bool = False) -> str:
        if not self.resource_kits and not nested and not HAS_INPUT.search(text):
            return text
        visible = markdown_tex(text) if markdown else text
        result = []
        start = 0
        for match in REFERENCE.finditer(visible):
            command = match["command"]
            if command is None or (not self.resource_kits and not nested and command not in TEX_COMMANDS):
                continue
            left, right = match.span("name")
            name = text[left:right].strip()
            path = self.lookup(name, command, source, nested)
            if path is None:
                continue
            if command in TEX_COMMANDS:
                updated = self.fragment(path)
                if not self.resource_kits and not nested and updated == path:
                    continue
                path = updated
            elif not self.resource_kits and not nested:
                continue
            if "%" in path.as_posix():
                relative = self.cwd / name
                if self.cwd == self.document and (path == relative or (
                        command in TEX_COMMANDS and not relative.suffix
                        and path == relative.with_suffix(".tex") and not relative.is_file())):
                    continue
                path = self.percent_alias(path)
                if path is None:
                    continue
            result.extend((text[start:left], path.as_posix()))
            start = right
        return "".join(result) + text[start:]

    def fragment(self, path: Path) -> Path:
        if path in self.fragments:
            return self.fragments[path]
        if path in self.active:
            return path
        self.active.add(path)
        try:
            text = path.read_text(encoding="utf-8-sig")
            revised = self.rewrite(text, path, nested=True)
        except (OSError, UnicodeDecodeError):
            return path
        finally:
            self.active.remove(path)
        variant = self.save(revised, path.name) if text != revised else path
        self.fragments[path] = variant
        return variant

    def source(self, path: Path, markdown: bool = False) -> Path:
        try:
            original = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            return path
        text = core.block_comment_source(original, path, self.metadata) if markdown else original
        revised = self.rewrite(text, path.resolve(), markdown=markdown)
        return self.save(revised, path.name) if revised != original else path


class _Told(set):
    """Every shadowed path counts as told: the build that follows says it."""

    def __contains__(self, _pair):
        return True


def input_files(text: str, source: Path, document: Path, cwd: Path) -> dict[Path, str]:
    r"""The project's files that raw TeX in the Markdown ``text`` reads with \input, and what those read in turn, with
    their texts: the files `IncludedPaths` finds for a build, but only those inside the vault or, outside one, the folder
    ``document``, which is the boundary of embedded notes. Any other file is not opened, nor is one that a link inside
    the project leads out to."""
    if not HAS_INPUT.search(text):
        return {}
    from pdfmd_obsidian.vault import vault_root

    api = core.load_package("pdfmd_serve.core")
    guard = api.Core(vault_root(source) or document).resolve
    with ExitStack() as stack:
        paths = IncludedPaths(document, cwd, stack, _Told())
        found: dict[Path, str] = {}
        queue = [(markdown_tex(text), source.resolve(), False)]
        while queue:
            visible, origin, nested = queue.pop(0)
            for match in REFERENCE.finditer(visible):
                if match["command"] not in TEX_COMMANDS:
                    continue
                path = paths.lookup(match["name"].strip(), match["command"], origin, nested)
                if path is None or path in found:
                    continue
                try:
                    guard(str(path))
                    found[path] = path.read_text(encoding="utf-8-sig")
                except (api.ApiError, OSError, RuntimeError, ValueError):       # outside, unreadable, or not text
                    continue
                queue.append((found[path], path, True))
        return found


@contextmanager
def tex_source(path: Path, document: Path, cwd: Path, warned: set[tuple[Path, Path]]):
    with ExitStack() as stack:
        yield IncludedPaths(document, cwd, stack, warned).source(path)


@contextmanager
def pandoc_sources(command: list[str], document: Path, cwd: Path, warned: set[tuple[Path, Path]], *,
                   kit_document=None, metadata=(), no_auto=None):
    """Prepare only Pandoc's source and header arguments for the duration of a build."""
    with ExitStack() as stack:
        paths = IncludedPaths(document, cwd, stack, warned, kit_document=kit_document, metadata=metadata, no_auto=no_auto)
        revised = list(command)
        inputs = {index: "" for index in range(1, command.index("-o"))} if "-o" in command else {}
        for index, word in enumerate(command[:-1]):
            if word in ("-H", "--include-in-header", "--metadata-file"):
                inputs[index + 1] = ""
            elif word.startswith(("--include-in-header=", "--metadata-file=")):
                inputs[index] = word.split("=", 1)[0] + "="
            elif word.startswith("-H") and len(word) > 2:
                inputs[index] = "-H"
        for index, prefix in inputs.items():
            path = cwd / command[index][len(prefix):]
            suffix = path.suffix.lower()
            if suffix not in SOURCE_EXTENSIONS:
                continue
            prepared = paths.source(path, markdown=suffix not in (".tex", ".latex"))
            if prepared != path:
                revised[index] = prefix + os.fspath(prepared)
        yield revised
