"""Typst spacing defaults, before a custom template's rules and inside Pandoc's default conf.

The Lua filter computes lengths from resolved metadata and variables. Template copies live in the
cache; custom templates' partials are copied with distinct names so relative lookups keep their base.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_base import pandoc_run
from pdfmd_config.pandoc_defaults import custom_template, option_values, template_source


_HEADING_WRAP: dict[tuple[int, ...], bool] = {}
_TEMPLATE_TOKEN = re.compile(r"\$\$|\$\{([^}]+)\}|\$([^$\n]+)\$")
_PARTIAL_CALL = re.compile(r"([\w./\\-]+)\(\)")


def heading_args() -> list[str]:
    """`--wrap=none` for a Pandoc whose Typst writer wraps a long heading over several source lines (3.1.3 does): Typst
    reads the continuation as body text, which then swallows the next paragraph's first line. Asked of the writer once
    per Pandoc version; a writer that keeps its headings on one line (3.13) gets nothing, so its output is unchanged."""
    version = core.pandoc_version()
    if version not in _HEADING_WRAP:
        done = core.run_probe(["pandoc", "-f", "markdown", "-t", "typst"], input="# " + "word " * 30 + "\n")
        lines = done.stdout.splitlines() if done is not None and done.returncode == 0 else []
        _HEADING_WRAP[version] = (len(lines) > 1 and lines[0].startswith("= ") and lines[1].strip() != ""
                                  and not lines[1].startswith("<"))
    return ["--wrap=none"] if _HEADING_WRAP[version] else []


def line_spacing_mode(md_path: Path, metadata_files: list[Path]) -> str:
    """LaTeX's line pitch by default, or Pandoc's unmodified Typst template (DECISION 96)."""
    value = core.first_pdfmd_option(md_path, metadata_files, "typst-line-spacing")
    mode = "latex" if value is None else str(value).strip().casefold()
    if mode not in ("latex", "pandoc"):
        raise UsageError(f"{core.display_path(md_path)}: pdfmd-options.typst-line-spacing must be latex or pandoc, not {value!r}")
    return mode


_VARIABLE = re.compile(r"\s*(?:if\(|for\(|elseif\()?\s*([A-Za-z][\w.-]*)(?!\()")


def template_variables(text):
    """The variables a Pandoc template prints, tests or loops over."""
    return {name[1] for token in _TEMPLATE_TOKEN.finditer(text) if (name := _VARIABLE.match(token[1] or token[2] or ""))}


def partial_names(text):
    for token in _TEMPLATE_TOKEN.finditer(text):
        content = token[1] or token[2]
        if content:
            for call in _PARTIAL_CALL.finditer(content):
                yield call[1]


def check_partials(text: str, origin: Path, command: list[str], *, check_path) -> None:
    """Visit partial links in order, keeping the first load error until all links have been checked."""
    for _ in _partial_tree(text, origin, command, check_path=check_path, defer_errors=True):
        pass


def _partial_tree(text, origin, command, *, check_path, defer_errors=False):
    """Yield children before their callers, without revisiting a completed partial."""
    frames = [(origin, text, partial_names(text), {})]
    active = {origin}
    completed = set()
    local_sources = {}
    resolved = {}
    first_error = None
    while frames:
        parent, text, names, children = frames[-1]
        name = next(names, None)
        if name is None:
            frames.pop()
            active.remove(parent)
            completed.add(parent)
            yield parent, text, children
            continue
        try:
            key = (parent.parent, parent.suffix, name)
            if key not in resolved:
                source, path = template_source(name, parent.parent, command, parent.suffix,
                                               check_path=check_path, local_sources=local_sources)
                resolved[key] = path
            else:
                # A previously resolved path is active or has already been yielded.
                path = resolved[key]
            if path in active:
                raise ValueError("recursive template partial")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            if not defer_errors:
                raise
            if first_error is None:
                first_error = error
            continue
        children[name] = path
        if path not in completed:
            frames.append((path, source, partial_names(source), {}))
            active.add(path)
    if first_error is not None:
        raise first_error


def _rewrite_calls(text, names):
    def token(match):
        if match.group(0) == "$$":
            return "$$"
        content = match.group(1) or match.group(2)
        rewritten = _PARTIAL_CALL.sub(lambda call: names[call[1]] + "()", content)
        return "${" + rewritten + "}" if match.group(1) is not None else "$" + rewritten + "$"

    return _TEMPLATE_TOKEN.sub(token, text)


def cache_template(path, text):
    from os import linesep
    import sys
    from pdfmd_base import cache_exact_bytes
    from pdfmd_log import emit

    try:
        cache_exact_bytes(path, text.replace("\n", linesep).encode("utf-8"))
    except ValueError as error:
        message = f"Cannot verify Typst template cache {path}: {error}. Check the cache entry and rebuild."
        emit("warning", "typst-template-cache-conflict", f"WARN  {message}", file=sys.stderr)
        raise UsageError(message) from error


def copy_partials(text: str, origin: Path, command: list[str], target: Path, *, check_path=None) -> str:
    """Keep Pandoc partial calls and their context, changing only their names to cached copies.

    Rewriting calls rather than inlining retains mapped partials and whitespace handling. Only Pandoc
    template tokens are inspected: Typst's own function calls and escaped dollar signs stay literal.
    """
    cached = {}
    for path, source, children in _partial_tree(text, origin, command, check_path=check_path):
        rewritten = _rewrite_calls(source, {name: cached[child] for name, child in children.items()})
        if path == origin:
            return rewritten
        name = "partial-" + hashlib.sha256((str(path) + rewritten).encode()).hexdigest() + ".typ"
        cache_template(target / name, rewritten)
        cached[path] = name


def css_heading_rules(document: Path, metadata_files: list[Path], no_auto, command: list[str]) -> str:
    from pdfmd_css.headings import heading_values, stylesheet_headings

    headings = stylesheet_headings(document, metadata_files, no_auto, command)
    if not headings:
        return ""
    variables = option_values(command, "--variable", "-V")
    size = core.document_font_setting("fontsize", [document], metadata_files, variables)
    points = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*pt\s*", str(size))
    base = float(points[1]) if points else 11.0    # Pandoc's default Typst text size
    lines = []
    for level, rule in headings.items():
        values = heading_values(rule, base)
        options = []
        if "colour" in values:
            options.append(f'fill: rgb("#{values["colour"]}")')
        if "size" in values:
            options.append(f'size: {values["size"]:g}pt')
        if "font" in values:
            options.append("font: " + json.dumps(values["font"], ensure_ascii=False))
        if "bold" in values:
            options.append('weight: "bold"' if values["bold"] else 'weight: "regular"')
        if "italic" in values:
            options.append('style: "italic"' if values["italic"] else 'style: "normal"')
        if options:
            lines.append(f"#show heading.where(level: {level}): set text({', '.join(options)})")
    return "\n".join(lines)


def template_args(writer: str, command: list[str], directory: Path | None = None, heading_rules: str = "",
                  *, document: Path | None = None) -> list[str]:
    """A cached template whose default rules yield separately to every custom setting."""
    if writer != "typst" or not command:
        return []
    metadata = option_values(command, "--metadata", "-M")
    spacing = "pdfmd-typst-line-spacing=pandoc" not in metadata
    unnumbered = "pdfmd-page-numbers=off" in metadata
    edit = spacing or unnumbered or heading_rules
    if not edit and os.name != "nt":
        return []
    directory = directory or Path.cwd()
    staged = None
    try:
        custom = custom_template(command, directory)
        check = None
        if custom is not None:
            def check(path):
                nonlocal staged
                if document is not None:
                    from pdfmd_config.project_styles import template_path_allowed
                    if not template_path_allowed(document, path, explicit=True):
                        return False
                if os.name == "nt":
                    from pdfmd_build.typst import check_template, local_folder
                    if (local := local_folder(path.parent)) != path.parent and path.is_file():
                        staged = local
                        check_template(path)
                return True

        if os.name == "nt":
            from pdfmd_build.typst import local_folder
            if custom and not edit:
                from pdfmd_config.pandoc_defaults import local_template_path
                local_template_path(custom, directory, command, ".typst", check_path=check)
            if not edit and staged is None:
                return []
        pdf = any(word.lower().endswith(".pdf") for word in option_values(command, "--output", "-o"))
        if not pdf and custom is None and not any(word in ("-s", "--standalone") for word in command):
            return ["-V", f"pdfmd-css-headings={heading_rules}"] if heading_rules else []
        folder = core.cache_root() / "typst"
        if custom is not None:
            template, origin = template_source(custom, directory, command, check_path=check)
        if os.name == "nt":
            folder = staged or local_folder(folder)
        folder.mkdir(parents=True, exist_ok=True)
        if custom is not None:
            template = copy_partials(template, origin, command, folder, check_path=check)
        else:
            template = pandoc_run(["pandoc", "-D", "typst"], capture_output=True, check=True,
                                      timeout=core.PROBE_TIMEOUT).stdout.decode("utf-8", errors="replace")
            template = template.replace("\r\n", "\n")
            if "$template.typst()$" in template:
                partial = pandoc_run(["pandoc", "--print-default-data-file", "templates/template.typst"],
                                         capture_output=True, check=True,
                                         timeout=core.PROBE_TIMEOUT).stdout.decode("utf-8", errors="replace")
                template = template.replace("$template.typst()$", partial.replace("\r\n", "\n"))
            if spacing:
                original = "leading: linestretch * 0.65em"
                if original in template:
                    template = template.replace(original, "leading: $pdfmd-typst-leading$, spacing: $pdfmd-typst-spacing$")
                elif "set par(justify: true)" in template:
                    # Pandoc 3.1.3's conf has no linestretch parameter or leading rule.
                    template = template.replace("set par(justify: true)",
                                                "set par(justify: true, leading: $pdfmd-typst-leading$, "
                                                "spacing: $pdfmd-typst-spacing$)")
                else:
                    spacing = False
                    if not (unnumbered or heading_rules):
                        return []
        if unnumbered:
            # Newer Pandoc passes this argument to conf; 3.1.3 hard-codes the setting inside conf.
            template = re.sub(r'^([ \t]*)pagenumbering:[^\n]*\$page-numbering\$[^\n]*,$',
                              r'\1pagenumbering: none,', template, flags=re.M)
            if custom is None:
                template = template.replace('numbering: "1",', 'numbering: none,')
            else:
                template = '#set page(numbering: none)\n' + template
        if spacing:
            template = ('#set text(top-edge: $pdfmd-typst-top-edge$, bottom-edge: "baseline")\n'
                        '#set par(leading: $pdfmd-typst-leading$, spacing: $pdfmd-typst-spacing$)\n' + template)
        if heading_rules:
            # Rules in the user's template or its imported conf take precedence.
            template = heading_rules.replace("$", "$$") + "\n" + template
        target = folder / (hashlib.sha256(template.encode()).hexdigest() + ".typ")
        cache_template(target, template)
        if not spacing:
            return ["--template", str(target)]
        marker = "pdfmd-typst-template-rules" if custom is not None else "pdfmd-typst-template-default"
        return ["--template", str(target), "-M", marker + "=true"]
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if staged is not None:
            from pdfmd_build.typst import warn
            warn(f"{custom}: {error}. Put the template and its partials on the document drive.")
        return []
