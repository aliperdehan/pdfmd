"""Citation sources in priority order, with one explicit winner for every key (D61).

Bibliographies and inline references accumulate; all other metadata keeps its normal precedence. The first source of a key
wins. Pandoc keeps the LAST bibliography entry and always prefers inline references, so relying on its merge would lose the
per-layer ordering. Remove losing entries before passing the accumulated values through the existing metadata append filter.
Original files are never edited. Bibliography syntax (including BibTeX strings and crossrefs) stays in its original format.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from pdfmd_base import LIVE_CITATION_PATH, UsageError, atomic_file, core

from pdfmd_base import pandoc_run
from pdfmd_log import emit


def values(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def command_sources(arguments):
    """Pandoc bibliography/metadata spellings; template variables are deliberately excluded."""
    from pdfmd_args import metadata_command_layers

    result = []
    tokens = iter(arguments)
    for token in tokens:
        if token == "--bibliography":
            result.append(next(tokens, ""))
        elif token.startswith("--bibliography="):
            result.append(token.split("=", 1)[1])
        elif token in ("-M", "--metadata") or token.startswith(("-M", "--metadata=")):
            parts = [token, next(tokens, "")] if token in ("-M", "--metadata") else [token]
            for mapping, _ in metadata_command_layers(parts):
                for key in ("bibliography", "bibliography+"):
                    result.extend(values(mapping.get(key)))
    return {"bibliography": result} if result else {}


def layers(sources, metadata_files, arguments, *, front=None):
    """Highest first: CLI, defaults, explicit -y, documents, then other metadata."""
    from pdfmd_config.pandoc_defaults import defaults_value, option_values

    defaults = {}
    if option_values(arguments, "--defaults", "-d"):
        cwd = core.metadata_cwd(metadata_files, sources[0].resolve().parent)
        try:
            metadata = defaults_value("metadata", arguments, cwd)
            defaults = {key: metadata[key] for key in ("bibliography", "bibliography+", "references", "references+")
                        if isinstance(metadata, dict) and key in metadata}
            bibliography = defaults_value("bibliography", arguments, cwd)
            if bibliography is not None:
                defaults["bibliography"] = bibliography
        except (OSError, ValueError, subprocess.SubprocessError):
            pass  # Pandoc reports unavailable or invalid defaults.
    ordered = core.metadata_files_by_priority(metadata_files)
    named = [path for path in metadata_files if path in core.EXPLICIT_METADATA_CLI]
    if len(named) > 1 and core.metadata_precedence() == "later":
        named.reverse()
    documents = ([(core.display_path(sources[0]), front)] if front is not None else
                 [(core.display_path(path), core.front_matter_dict(core.read_text_best_effort(path)))
                  for path in reversed(sources)])
    return [("command line", command_sources(arguments)),
            ("Pandoc defaults", defaults),
            *((core.display_path(path), core.metadata_file_yaml(path)) for path in named),
            *documents,
            *((core.display_path(path), core.metadata_file_yaml(path)) for path in ordered if path not in named)]


def resource_folders(sources, metadata_files):
    """Use the same cwd and resource path as the build, including symlink targets and embedded resources."""
    import os

    directory = sources[0].resolve().parent
    cwd = core.metadata_cwd(metadata_files, directory)
    option = core.resource_path_option(directory, cwd, metadata_files)
    entries = option[1].split(os.pathsep) if option else [str(cwd)]
    return list(dict.fromkeys((cwd if name == "." else Path(name)).resolve() for name in entries))


def locate(name, folders, document=None, metadata_files=(), *, no_auto=None):
    path = Path(str(name)).expanduser()
    if document is not None and len(path.parts) == 1 and path.name != ".." and not path.is_absolute():
        kits = core.deferred("pdfmd_kitset", "resource_kits")(document, metadata_files, no_auto)
        if kits:
            return core.deferred("pdfmd_kitset", "find_resource")(
                document, (path,), metadata_files, kits=kits, fallback=folders) or path
    return next((folder / path for folder in folders if (folder / path).is_file()), path)


def outside_policy():
    setting = "outside-project-bibliography"
    policy = str(core.deferred("pdfmd_config.limits", "user_option")(setting, "allow")).strip().casefold()
    if policy not in ("allow", "refuse"):
        raise UsageError(f"options.{setting} in the user config must be allow or refuse")
    return policy


def outside_report(path, message, *, refused=False):
    code = "outside-bibliography-refused" if refused else "outside-bibliography-raw-tex"
    seen = core.BUILD.setdefault("outside-bibliography-warnings", set())
    if (code, path) not in seen:
        seen.add((code, path))
        emit("warning", "outside-bibliography-refused" if refused else "outside-bibliography-raw-tex",
             f"WARN  {core.display_path(path)}: {message}", file=sys.stderr, source=path)


def bibliography_allowed(path, document, *, policy=None):
    if (policy or outside_policy()) == "refuse":
        path = path.resolve()
        if not path.is_relative_to(document.resolve().parent):
            outside_report(path, "outside-project bibliography refused. Set outside-project-bibliography: "
                           "allow under options in the user config.", refused=True)
            return False
    return True


def admitted_bytes(path):
    from pdfmd_build.typst import verified_reader
    try:
        with verified_reader(path) as reader:
            return reader.read()
    except (ValueError, RuntimeError) as error:
        message = f"Bibliography changed after checking {path}. Check the file and rebuild."
        emit("warning", "bibliography-changed", f"WARN  {message}", file=sys.stderr)
        raise UsageError(message) from error


def read_entries(path, *, on_preamble=None, verified=False):
    """(entries as (key, original), render function), or None for an unreadable/unsupported source.
    Case matters for citation identifiers, as it does in Pandoc.
    """
    try:
        if verified:
            import io
            with io.TextIOWrapper(io.BytesIO(admitted_bytes(path)), encoding="utf-8-sig") as reader:
                text = reader.read()
        else:
            text = path.read_text(encoding="utf-8-sig")
        suffix = path.suffix.lower()
        if suffix in (".bib", ".bibtex", ".biblatex"):
            items, tail = core.parse_bibliography(text)
            if on_preamble is not None and "preamble" in text.casefold():
                commands, _ = core.parse_bibliography(text, any_column=True)
                if any(item["kind"] == "preamble" for item in commands):
                    on_preamble(path)

            def render(kept):
                return "".join(item["gap"] + (item["text"] if id(item) in kept or not item["key"] else "")
                               for item in items) + tail
            return [(item["key"], item) for item in items if item["key"]], render
        if suffix == ".json":
            data = json.loads(text)
            entries = data.get("items", data) if isinstance(data, dict) else data
        elif suffix in (".yaml", ".yml"):
            data = core.yaml.safe_load(text)
            entries = data.get("references", []) if isinstance(data, dict) else data
        else:
            return None
        if not isinstance(entries, list):
            return None

        def render(kept):
            filtered = [item for item in entries if id(item) in kept or not isinstance(item, dict) or "id" not in item]
            result = {**data, ("items" if suffix == ".json" else "references"): filtered} if isinstance(data, dict) else filtered
            return json.dumps(result, ensure_ascii=False) if suffix == ".json" else core.yaml.safe_dump(result, allow_unicode=True)
        return [(str(item["id"]), item) for item in entries if isinstance(item, dict) and "id" in item], render
    except (OSError, UnicodeError, ValueError, core.yaml.YAMLError):
        return None


def literal(name):
    """A file name as Pandoc must read it from a metadata file.

    Pandoc parses every YAML string as Markdown, so a Windows path loses its folders (`\\Users` and `\\Temp` are read as raw
    TeX commands, which gave `C:22wg_n_7.bib`) and smart punctuation rewrites dots and quotes. A backslash before an ASCII
    punctuation mark is that mark, literally, in Pandoc's Markdown, so every one of them gets one, except `/` and `:`: they
    mean nothing inside a path, and Pandoc's plain `commonmark` reader keeps `\\/` and `\\:` as written (a CommonMark document
    would then name a file that does not exist).
    """
    return re.sub(r"([!-.;-@\[-`{-~])", r"\\\1", str(name))


def written_name(name, path, folders):
    """What the build hands Pandoc for a bibliography file nothing rewrote.

    The name as the author wrote it when it is the file the start folder holds (as before 3.33.232: natbib and biblatex copy
    the name into `\\bibliography{}`, and Pandoc 3.1.3 escapes every `_` of a long absolute path there); otherwise the file's
    absolute path, with forward slashes, which Pandoc, BibTeX and Biber read on every system.
    """
    start = Path(str(name)).expanduser()
    if not start.is_absolute() and (folders[0] / start).is_file() and (folders[0] / start).resolve() == path.resolve():
        return str(name)
    return path.resolve().as_posix()


def cache_bytes(text):
    # Preserve the platform line endings used by atomic_write_text, including on Windows.
    import os
    return text.replace("\n", os.linesep).encode("utf-8")


def cached(text, suffix, *, native_latex=False):
    root = (core.tex_export_cache("bibliography", output_asset=True) if native_latex
            else core.cache_root() / "bibliography")
    target = root / (hashlib.sha256(text.encode("utf-8")).hexdigest() + suffix)
    expected = cache_bytes(text)
    try:
        if not target.exists():
            root.mkdir(parents=True, exist_ok=True)
            try:
                with atomic_file(target, replace=False) as temporary:
                    with temporary.open("xb") as output:
                        output.write(expected)
            except FileExistsError:
                pass  # Another build may have published the same winners.
        if target.is_symlink() or not target.is_file():
            raise ValueError("not a regular file")
        with target.open("rb") as existing:
            if existing.read(len(expected) + 1) != expected:
                raise ValueError("contents differ from the selected entries")
    except (OSError, ValueError) as error:
        message = f"Cannot verify bibliography cache {target}: {error}. Check the cache entry and rebuild."
        emit("warning", "bibliography-cache-conflict", f"WARN  {message}", file=sys.stderr)
        raise UsageError(message) from error
    return target


def native_name(name: str, path: Path, *, verified=False) -> str:
    """Give a bibliography that TeX cannot name literally a stable cache name."""
    if not any(char in name for char in "\\{}%#~^"):
        return name
    root = core.tex_export_cache("bibliography", output_asset=True)
    try:
        data = admitted_bytes(path) if verified else path.read_bytes()
        target = root / (hashlib.sha256(data).hexdigest() + ".bib")
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            core.atomic_write_bytes(target, data)
    except OSError:
        if root != core.cache_root() / "bibliography":
            raise
        emit("warning", "tex-bibliography-cache-copy",
             f"WARN  {core.display_path(path)}: could not cache a LaTeX-safe bibliography copy. "
             "Set tex-safe-cache-dir to a writable folder in the user config or rename the bibliography.",
             file=sys.stderr, source=path)
        return name
    return target.resolve().as_posix()


def native_references(references):
    """BibTeX/Biber read files, not Pandoc's inline reference metadata. Let Pandoc translate CSL fields losslessly."""

    done = pandoc_run([core.which("pandoc"), "-f", "csljson", "-t", "biblatex"],
                          input=json.dumps(references, ensure_ascii=False), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode:
        raise SystemExit("Cannot prepare inline bibliography references: " + done.stderr)
    return cached(done.stdout, ".bib", native_latex=True)


class CitationKeys:
    def __init__(self):
        self.winners = {}
        self.clashes = {}

    def accept(self, key, label):
        if key not in self.winners:
            self.winners[key] = label
            return True
        self.clashes.setdefault(key, [self.winners[key]]).append(label)
        return False

    def inline(self, label, mapping):
        # Inside a layer keep Pandoc's last-entry-wins order, including key+ after the plain key.
        for key in ("references+", "references"):
            for item in reversed(values(mapping.get(key))):
                if isinstance(item, dict) and "id" in item and self.accept(str(item["id"]), label + " references"):
                    yield item

    def report_clashes(self):
        seen = core.BUILD.setdefault("bibliography-warnings", set())
        for key, origins in self.clashes.items():
            message = f"WARN  bibliography key {key}: {origins[0]} wins; ignored in {', '.join(origins[1:])}"
            if message not in seen:
                seen.add(message)
                emit("warning", "bibliography-source-warning", message, file=sys.stderr)


def merge_inline_references(document, metadata_files, front):
    """Accumulate already selected inline entries for assembly without looking for bibliography files."""
    keys = CitationKeys()
    references = [entry for label, mapping in layers([document], metadata_files, (), front=front)
                  for entry in keys.inline(label, mapping)]
    keys.report_clashes()
    return references


def merge_sources(sources, metadata_files, arguments, no_auto=None, *, native_latex=False):
    """Accumulated citation metadata, with at most one warning per clashing key per build."""
    folders = resource_folders(sources, metadata_files)
    policy = outside_policy()
    project = sources[0].resolve().parent
    guard = LIVE_CITATION_PATH.get()
    keys = CitationKeys()
    references, bibliographies, files = [], [], set()
    declared = False
    parsed_files = {}

    def outside(path):
        return not (folders[0] / path).resolve().is_relative_to(project)

    def checked(path):
        candidate = folders[0] / path
        if guard is not None:
            candidate = guard(candidate)
            if candidate is None:
                return None
        elif not path.is_absolute() and not candidate.is_file() and path.is_file():
            emit("warning", "bibliography-lookup",
                 f"WARN  {path}: ignoring a namesake in the invocation folder. "
                 "Put the bibliography beside the document or name its full path.", file=sys.stderr)
        path = candidate.resolve()
        if not bibliography_allowed(path, sources[0], policy=policy):
            return None
        return path

    def raw_tex(path):
        outside_report(path, "outside-project bibliography contains a BibTeX @preamble (raw TeX). "
                       "Set outside-project-bibliography: refuse under options in the user config to refuse outside bibliographies.")

    def read(path, *, admitted=False):
        if not admitted:
            path = checked(path)
        if path is None:
            return None
        if path not in parsed_files:
            parsed_files[path] = read_entries(path, on_preamble=raw_tex if outside(path) else None,
                                              verified=policy == "refuse" or guard is not None)
        return parsed_files[path]

    ordered = layers(sources, metadata_files, arguments)
    from .discovery import discover
    if no_auto is None:
        no_auto = core.effective_no_auto(sources[0], core.NO_AUTO_CLI)
    automatic = discover(sources, metadata_files, ordered, read, no_auto, arguments)
    if automatic:
        ordered.append(("automatic bibliography", {"bibliography": automatic}))

    for label, mapping in ordered:
        declared |= any(key in mapping for key in ("bibliography", "bibliography+", "references", "references+"))
        references.extend(keys.inline(label, mapping))
        for key in ("bibliography+", "bibliography"):
            for name in reversed(values(mapping.get(key))):
                if not name or isinstance(name, (dict, bool)):
                    continue
                path = locate(name, folders, sources[0], metadata_files, no_auto=no_auto)
                path = checked(path)
                if path is None:
                    if label == "Pandoc defaults" and guard is None:
                        # Pandoc can read its own bibliography option independently
                        # of the merged AST metadata, including on a second citeproc pass.
                        raise UsageError("Pandoc defaults name an outside-project bibliography. "
                                         "Remove that entry or set outside-project-bibliography: allow in the user config.")
                    continue
                if path in files:
                    continue
                files.add(path)
                parsed = read(path, admitted=True)
                rewritten = False
                if parsed is not None:
                    entries, render = parsed
                    kept = {id(item) for citation, item in reversed(entries) if keys.accept(citation, core.display_path(path))}
                    if len(kept) != len(entries):
                        text = render(kept)
                        path, rewritten = cached(text, path.suffix, native_latex=native_latex), True
                        if policy == "refuse" and not native_latex:
                            # Only this build's admitted winners can cross the project boundary via the cache.
                            from pdfmd_build.typst import remember_merged
                            remember_merged(path, hashlib.sha256(cache_bytes(text)).hexdigest())
                if not path.is_file():
                    bibliographies.append(literal(name))
                else:
                    filename = path.resolve().as_posix() if rewritten else written_name(name, path, folders)
                    bibliographies.append(literal(native_name(filename, path, verified=policy == "refuse" and not rewritten)
                                                if native_latex else filename))
    keys.report_clashes()
    if not declared:
        return {}
    method = core.first_pdfmd_option(sources[0], metadata_files, "citation-engine")
    if references and ("--biblatex" in arguments or "--natbib" in arguments or method in ("biblatex", "natbib")):
        bibliographies.append(literal(native_references(references).resolve().as_posix()))
        references = []
    return {"bibliography": bibliographies, "references": references}
