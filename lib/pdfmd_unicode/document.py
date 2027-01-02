"""Moved out of pdfmd.py in phase 2 of the split. pdfmd's own helpers, settings and
state are read as `core.X` when the code runs (`core` is pdfmd: lib/pdfmd_base), never imported."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from pdfmd_base import UsageError, core

from pdfmd_base import pandoc_run


OWN_SCRIPT_SETUP_RE = re.compile(r"ucharclasses|\\newfontfamily|\\babelfont|xeCJK|luatexja|CJKutf8|\\setCJK"
                                 r"|add_fallback|\\setTransition|\\setmainfontfallback")


OWN_SCRIPT_VARIABLES = ("CJKmainfont", "CJKsansfont", "CJKmonofont", "mainfontfallback")


BIBLIOGRAPHY_TEXT_SUFFIXES = (".bib", ".bibtex", ".json", ".yaml", ".yml", ".ris", ".csl")


def unicode_module():
    """pdfmd_unicode, or None where it is not installed beside this file."""
    try:
        import pdfmd_unicode
    except ImportError:
        return None
    return pdfmd_unicode


def fonts_directory() -> Path:
    """Where pdfmd keeps the fonts `pdfmd --install fonts` fetches."""
    from pdfmd_config.destinations import destination
    return destination("fonts")


def font_folders():
    from pdfmd_config.destinations import search, setting
    folders = search("fonts", core.fonts_directory())
    emoji = setting("emoji-dir")
    if emoji and emoji != folders[0] and (emoji / "emoji").is_dir():
        folders = (emoji / "emoji", *folders)
    return tuple(folder for folder in folders if folder.is_dir()) or folders[:1]


def _index(module, use_system):
    from pdfmd_config.destinations import fallback, original
    primary, *extra = font_folders()
    index = module.FontIndex(primary, use_system=use_system, additional=extra)
    old = original("fonts")
    if old != core.fonts_directory() and any(face.managed and old in Path(face.path).parents for face in index.faces):
        fallback(old)
    return index


def managed_index():
    """Only the fonts in pdfmd's own folder (cheap: no system scan)."""
    if core._MANAGED_INDEX is None:
        module = unicode_module()
        core._MANAGED_INDEX = _index(module, False) if module else False
    return core._MANAGED_INDEX or None


def managed_face(family: str):
    index = managed_index()
    face = index.regular(family) if index is not None else None
    return face if face is not None and face.managed else None


# The math font that goes with a text font (v3.28.24). unicode-math sets formulas in Latin Modern Math (Typst: New
# Computer Modern Math) unless told otherwise, so a document in STIX Two Text had formulas that did not match its body. A
# row is (the text font pdfmd chooses, the math fonts that go with it: the first one installed is used; several spellings
# of one family, as fontconfig and Typst name them).
MATH_COMPANIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("STIX Two Text", ("STIX Two Math",)),
    ("DejaVu Serif", ("DejaVu Math TeX Gyre",)),
    ("Libertinus Serif", ("Libertinus Math",)),
    ("New Computer Modern", ("New Computer Modern Math", "NewComputerModern Math")),
    ("TeX Gyre Termes", ("TeX Gyre Termes Math",)),
    ("TeX Gyre Pagella", ("TeX Gyre Pagella Math",)),
)


_TEMPLATE_VARIABLES: dict[tuple[str, str], bool] = {}


def template_has_variable(writer: str, variable: str) -> bool:
    """Whether Pandoc's default template for ``writer`` reads ``$variable$`` (Pandoc 3.1.3's Typst one has no mathfont)."""
    key = (writer, variable)
    if key not in _TEMPLATE_VARIABLES:
        try:
            done = pandoc_run(["pandoc", "-D", writer], capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            _TEMPLATE_VARIABLES[key] = done.returncode == 0 and f"$if({variable})$" in done.stdout
        except (OSError, subprocess.SubprocessError):
            _TEMPLATE_VARIABLES[key] = False
    return _TEMPLATE_VARIABLES[key]


def math_companion(main_font: str) -> str | None:
    """The installed math font that goes with ``main_font``, None when there is none (or the font is not in the table)."""
    for text_font, candidates in MATH_COMPANIONS:
        if text_font.casefold() == main_font.casefold():
            return next((name for name in candidates if not core.system_font_missing(name)), None)
    return None


def mathfont_args(main_font: str | None, md_path: Path, metadata_files: list[Path], variables: list[str],
                  cli_font: str | None, no_auto: list[str] | None, engine: str | None, note=None, *,
                  typst_fonts: frozenset[str] | None = None) -> list[str]:
    """`-V mathfont=<companion>` when pdfmd chose the main font itself (no -f, no mainfont: or mathfont: in the document or
    its metadata files), the companion math font is installed, and the engine can use it (lualatex, xelatex, tectonic, Typst
    with a Pandoc whose template knows mathfont; not pdfLaTeX; ``engine`` None is a LaTeX file that any engine builds)."""
    if (not main_font or cli_font or core.auto_disabled(no_auto, "mathfont")
            or has_mainfont(md_path, variables, metadata_files) or has_font_setting("mathfont", md_path, variables, metadata_files)):
        return []
    if engine is not None and engine not in ("lualatex", "xelatex", "tectonic", "typst"):
        return []
    companion = math_companion(main_font)
    if typst_fonts is not None and companion and companion.casefold() not in typst_fonts:
        return []
    if companion is None or (engine == "typst" and not core.template_has_variable("typst", "mathfont")):
        return []
    if note:
        note("MATHFONT", f"{md_path}: no mathfont set; using {companion} to go with {main_font}")
    return ["-V", f"mathfont={companion}"]


def document_font_args(md_paths: list[Path], metadata_files: list[Path], variables: list[str], *,
                       kinds: tuple[str, ...] = ("mainfont", "sansfont", "monofont")) -> list[str]:
    """`-V` arguments for the fonts a document itself names (mainfont/sansfont/monofont) that
    exist only in pdfmd's own fonts folder, so LaTeX can load them by file."""
    args: list[str] = []
    for kind in kinds:
        if any(variable.startswith(f"{kind}options=") for variable in variables):
            continue
        family = document_font_setting(kind, md_paths, metadata_files, variables)
        if family and core.managed_face(family) is not None and core.system_font_missing(family):
            own = tuple(font_options(kind, md_paths, metadata_files)) if kind == "monofont" else ()
            args += core.font_args(kind, family, add_options=not own, own_options=own)
    return args


def font_options(kind: str, md_paths: list[Path], metadata_files: list[Path]) -> list[str]:
    """The fontspec options of ``kind`` (`mainfontoptions:`, a text or a list) in the document, else in its metadata files."""
    for path in [*md_paths[:1], *core.metadata_files_by_priority(metadata_files)]:
        try:
            data = (core.front_matter_dict(path.read_text(encoding="utf-8-sig"))
                    if path.suffix.lower() in (".md", ".markdown", ".txt", "") else core.metadata_file_yaml(path))
        except (OSError, UnicodeDecodeError):
            continue
        value = data.get(f"{kind}options") if isinstance(data, dict) else None
        if value:
            return [str(item) for item in (value if isinstance(value, list) else [value])]
    return []


def shaping_args(md_paths: list[Path], metadata_files: list[Path], variables: list[str], main_font: str | None,
                 engine: str | None) -> list[str]:
    """`-V mainfontoptions=Renderer=HarfBuzz` (and its `Script`) when the document's own main, sans or code font draws text in a
    script that LuaLaTeX shapes only through HarfBuzz (scripts.SHAPED_SCRIPTS): what a font of the per-script fallback gets in
    its own line (plan.py). ``main_font`` is the one pdfmd passes, None for the document's. For lualatex, and for a LaTeX file
    that any engine builds (``engine`` None: XeTeX ignores the option with a warning). Options of the document stay, and one
    that names a renderer itself is left alone. A variable hides the metadata's value, so that is handed on beside it."""
    module = unicode_module()
    if module is None or engine not in (None, "lualatex"):
        return []
    fonts = {kind: (main_font if kind == "mainfont" and main_font
                    else document_font_setting(kind, md_paths, metadata_files, variables))
             for kind in ("mainfont", "sansfont", "monofont")}
    if not any(fonts.values()):
        return []
    text = "\n".join(item.read_text(encoding="utf-8-sig", errors="replace") for item in [*md_paths, *metadata_files]
                     if item.is_file())
    if not any(module.script_of(ord(character)) in module.SHAPED_SCRIPTS for character in set(text)):
        return []                                    # nearly every document: no font is looked for
    index = core.font_index()
    args: list[str] = []
    for kind, family in fonts.items():
        script = module.shaped_script(text, family, index) if family and index is not None else None
        if script is None:
            continue
        given = [variable.split("=", 1)[1] for variable in variables if variable.startswith(f"{kind}options=")]
        own = [] if given else font_options(kind, md_paths, metadata_files)
        named = ",".join([*given, *own])
        if "Renderer" in named:
            continue
        options = [*own, "Renderer=HarfBuzz"]
        if "Script" not in named:
            options.append(f"Script={module.FONTSPEC_SCRIPTS[script]}")
        for option in options:
            args += ["-V", f"{kind}options={option}"]
    return args


def font_index():
    """The installed fonts (and pdfmd's own), read once per run."""
    if core._FONT_INDEX is None:
        module = unicode_module()
        core._FONT_INDEX = _index(module, True) if module else False
    return core._FONT_INDEX or None


def strip_code_text(text: str) -> str:
    """Markdown without its fenced and inline code (set in the monofont, not a fallback's)."""
    text = re.sub(r"(?ms)^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[ \t]*$", "", text)
    return re.sub(r"`[^`\n]*`", "", text)


def unicode_source_text(md_paths: list[Path], metadata_files: list[Path]) -> str:
    """All the text a document will print: its Markdown, metadata and bibliography files."""
    pieces: list[str] = []
    seen: set[Path] = set()

    def read(path: Path, code: bool = False) -> str:
        try:
            if path.resolve() in seen or not path.is_file():
                return ""
            seen.add(path.resolve())
            data = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            return ""
        return data if code else strip_code_text(data)

    for path in [*md_paths, *metadata_files]:
        text = read(path)
        pieces.append(text)
        front = core.front_matter_dict(text) if path.suffix.lower() in (".md", ".markdown", ".txt", "") \
            else core.metadata_file_yaml(path)
        wanted = front.get("bibliography") if isinstance(front, dict) else None
        for name in (wanted if isinstance(wanted, list) else [wanted] if wanted else []):
            candidate = Path(str(name))
            for folder in (path.parent, Path.cwd()):
                found = candidate if candidate.is_absolute() else folder / candidate
                if found.suffix.lower() in BIBLIOGRAPHY_TEXT_SUFFIXES and found.is_file():
                    pieces.append(read(found, code=True))
                    break
    return "\n".join(pieces)


def document_font_setting(key: str, md_paths: list[Path], metadata_files: list[Path],
                          variables: list[str]) -> str | None:
    """A Pandoc variable as the document sets it: -V, then its front matter, then metadata files."""
    for variable in variables:
        if variable.startswith(f"{key}="):
            return variable.split("=", 1)[1] or None
    for path in [*md_paths[:1], *core.metadata_files_by_priority(metadata_files)]:
        try:
            data = (core.front_matter_dict(path.read_text(encoding="utf-8-sig"))
                    if path.suffix.lower() in (".md", ".markdown", ".txt", "") else core.metadata_file_yaml(path))
        except (OSError, UnicodeDecodeError):
            continue
        value = data.get(key) if isinstance(data, dict) else None
        if isinstance(value, (str, int, float)) and str(value).strip():
            return str(value).strip()
    return None


def own_script_setup(md_paths: list[Path], preamble_files: list[Path], variables: list[str],
                     metadata_files: list[Path]) -> bool:
    """Whether the document already sets up its own fonts per script."""
    if any(variable.split("=", 1)[0] in OWN_SCRIPT_VARIABLES for variable in variables):
        return True
    if any(document_font_setting(key, md_paths, metadata_files, []) for key in OWN_SCRIPT_VARIABLES):
        return True
    texts = [item.read_text(encoding="utf-8-sig", errors="replace") for item in preamble_files if item.is_file()]
    texts += [core.document_header_includes(item.read_text(encoding="utf-8-sig", errors="replace")) or ""
              for item in md_paths if item.suffix.lower() in (".md", ".markdown", ".txt")]
    return any(OWN_SCRIPT_SETUP_RE.search(text) for text in texts)


# What to do about characters the main font cannot draw (`pdfmd-options: {fallback: ..., missing: ...}`,
# --fallback / --missing, the config file's `options:`). See CONFIG_TEMPLATE for the meaning of each.
FALLBACK_MODES = ("char", "word", "document", "off", "box", "error")


MISSING_MODES = ("warn", "box", "error")


FALLBACK_NAMES = {"character": "char", "per-character": "char", "run": "char", "words": "word",
                  "per-word": "word", "whole": "document", "whole-document": "document", "doc": "document",
                  "none": "off", "no": "off", "false": "off", "true": "word", "on": "word", "yes": "word",
                  "black-box": "box", "err": "error", "fail": "error"}


def normalise_mode(value, allowed: tuple[str, ...], aliases: dict[str, str], label: str, source: str) -> str | None:
    if value is None:
        return None
    if value is False:      # YAML reads a bare `off` or `no` as false
        text = "off"
    elif value is True:
        text = "on"
    else:
        text = str(value).strip().casefold()
    text = aliases.get(text, text)
    if text not in allowed:
        raise UsageError(f"{source}: {label} {value!r} is not one of {', '.join(allowed)}")
    return text


def fallback_settings(md_path: Path, metadata_files: list[Path]) -> tuple[str, str]:
    """(fallback mode, missing mode): the command line, else the document, its metadata files, the
    config file, else word / warn. `box` and `error` as a fallback mode mean no fallback and that
    treatment of every missing character."""
    where = f"{md_path}: pdfmd-options"
    mode = normalise_mode(core.FALLBACK_CLI, FALLBACK_MODES, FALLBACK_NAMES, "--fallback", "pdfmd") or normalise_mode(
        core.first_pdfmd_option(md_path, metadata_files, "fallback"), FALLBACK_MODES, FALLBACK_NAMES,
        "fallback", where) or "word"
    missing = normalise_mode(core.MISSING_CLI, MISSING_MODES, FALLBACK_NAMES, "--missing", "pdfmd") or normalise_mode(
        core.first_pdfmd_option(md_path, metadata_files, "missing"), MISSING_MODES, FALLBACK_NAMES,
        "missing", where) or "warn"
    if mode in ("box", "error"):
        missing = mode
    return mode, missing


def mainfont_choice(md_paths: list[Path], metadata_files: list[Path], variables: list[str],
                    cli_font: str | None, document_font: bool, mainfont_auto: bool,
                    no_auto: list[str] | None, note=None, *, typst_fonts: frozenset[str] | None = None) -> str | None:
    """The main font to pass to Pandoc (None: leave the document's own). A font the document or the
    command line names is never changed for a few missing characters -- that is the fallback's job --
    except in `fallback: document` mode, where the installed font that draws most of the document
    replaces it. pdfmd's own default (no font named) is changed, with an AUTO MAINFONT note, when it
    lacks letters of the script the document is mostly written in (STIX Two Text has no Kazakh
    Cyrillic), so the text is not set half in one font and half in another."""
    explicit = cli_font or (document_font_setting("mainfont", md_paths, metadata_files, variables)
                            if document_font else None)
    if explicit:
        base = explicit
    elif mainfont_auto:
        if typst_fonts is None:
            base = core.preferred_font()
        else:
            from .fonts_choice import typst_fallback
            base = core.PREFERRED_FONT if core.PREFERRED_FONT.casefold() in typst_fonts else typst_fallback(core.PREFERRED_FONT)
    else:
        return None
    module, index = unicode_module(), font_index()
    if (module is not None and index is not None and not core.auto_disabled(no_auto, "unicode")
            and not own_script_setup(md_paths, [], variables, metadata_files)):
        mode = fallback_settings(md_paths[0], metadata_files)[0]
        text = unicode_source_text(md_paths, metadata_files) if mode in ("document", "char", "word") else ""
        if mode == "document":
            chosen = module.choose_document_font(text, base, index)
            reason = "fallback: document"
        elif mode in ("char", "word") and not explicit:
            chosen = module.choose_main_font(text, base, index)
            reason = "it lacks letters of the document's own script"
        else:
            chosen = base
        if chosen != base and (typst_fonts is None or chosen.casefold() in typst_fonts):
            if note:
                note("MAINFONT", f"{md_paths[0]}: {chosen} instead of {base} ({reason}; "
                                 f"name a font with mainfont: to keep your own)")
            return chosen
    if cli_font:
        return cli_font
    if not document_font and note:
        # pdfmd's own default, named like every other default it applies (v3.28.14; it was silent)
        note("MAINFONT", f"{md_paths[0]}: no mainfont set; using {base}")
    return None if document_font else base


def name_candidates(value: str) -> list[str]:
    value = core.strip_lookup_suffix(value)
    candidates = [value]
    if not core.TRANSLIT_CYRILLIC:  # --translit none
        return candidates
    if re.search("[А-Яа-яЁё]", value):
        candidates += core.cyrillic_candidates(value)
    else:
        candidates += core.latin_candidates(value)
    candidates = list(dict.fromkeys(candidates))
    return candidates + [f"Пробный {item}" for item in candidates]


def has_mainfont(md_path: Path, variables: list[str], metadata_files=()) -> bool:
    return has_font_setting("mainfont", md_path, variables, metadata_files)


def has_font_setting(key: str, md_path: Path, variables: list[str], metadata_files=()) -> bool:
    """Whether the document names this font itself: with -V, in its front matter, or in a metadata file it gets
    (the folder's metadata.yaml, the global one of pdfmd --setup). Until v3.28.14 only the first two counted, so
    pdfmd's own default (`-V mainfont=STIX Two Text`, `-V monofont=Monaspace Neon`) overrode a metadata file's."""
    if any(variable.startswith(f"{key}=") for variable in variables):
        return True
    text = md_path.read_text(encoding="utf-8-sig")
    front_matter = core.LEADING_FRONT_MATTER_RE.match(text)
    if front_matter and re.search(rf"^{key}\s*:", front_matter.group(1), re.MULTILINE):
        return True
    return any(core.metadata_file_yaml(path).get(key) not in (None, "") for path in metadata_files)


# Raw content (v3.28.17): ```{=latex} ... ``` and `x`{=html}, in any format, is not code -- Pandoc hands it to the
# writer as it is, and `{=pdfmd}` blocks are the same shape. A plain ```{pdfmd} fence (no `=`) is ordinary code.
# The fence is any run of three or more backticks (or tildes) -- a longer one lets the block hold shorter ones -- and
# the closing line is a run of at least as many.
CODE_RAW_FENCE_RE = re.compile(r"^[ \t]*(?P<fence>(?P<c>[`~])(?P=c){2,})[ \t]*\{=[^}\n]*\}[ \t]*\n.*?\n[ \t]*(?P=fence)(?P=c)*[ \t]*$",
                          re.MULTILINE | re.DOTALL)


CODE_RAW_SPAN_RE = re.compile(r"(`+)(?:(?!\1).)+?\1\{=[^}\s]+\}", re.DOTALL)


def has_code_spans(text: str) -> bool:
    """Detect inline code or fenced code blocks -- the only things Pandoc's
    LaTeX writer actually sets in the monofont. A bare backtick covers both
    (a fence is just 3+ backticks), plus the rarer ``~~~`` fence style; raw
    blocks and spans (`{=latex}`, `{=html}`, `{=typst}`, `{=pdfmd}` ...) are not code.
    """
    text = CODE_RAW_SPAN_RE.sub("", CODE_RAW_FENCE_RE.sub("", core.EMBED_BLOCK_RE.sub("", text)))
    return "`" in text or bool(re.search(r"(?m)^\s{0,3}~~~", text))


# Characters no installed font draws (script_fallback has already warned about them): a
# missing-glyph warning that is only about those is not a reason to retry with another font.
UNICODE_UNCOVERED: set[int] = set()


# Characters a build printed that the document's source text does not hold (a filter wrote them, such as the
# calculator's assignment arrow) and that the main font lacks: the build adds them to what it plans per-character
# fonts for, so the one missing glyph is drawn from another font and the document's font stays (`extra_fallback_codes`).
UNICODE_EXTRA: set[int] = set()


# The families code needs for the characters its monofont lacks, for Typst's `codefont` list and
# WeasyPrint's CSS (script_fallback sets it; LaTeX gets them through its Lua filter instead).
UNICODE_CODE_FONTS: list[str] = []


def filter_added_text(md_paths: list[Path], metadata_files: list[Path], text: str) -> str:
    """The characters that filters will add to ``text`` (the document's source text): what the calculator prints
    (`pdfmd_calc.filter_characters`) and the codes a build found missing (UNICODE_EXTRA)."""
    extra = core.load_package("pdfmd_calc").filter_characters(md_paths[0], metadata_files, text)
    return extra + "".join(chr(code) for code in sorted(UNICODE_EXTRA))


def unicode_filter_text(md_paths: list[Path], metadata_files: list[Path], text: str) -> str:
    """``text`` (the document's source text) with the characters that filters will add (`filter_added_text`)."""
    return text + filter_added_text(md_paths, metadata_files, text)


def unicode_filter_codes(md_paths: list[Path], metadata_files: list[Path], text: str) -> frozenset[int]:
    """The code points of the characters that filters will add (the ones `math_font_names` goes first for)."""
    return frozenset(ord(character) for character in filter_added_text(md_paths, metadata_files, text))


# Pandoc options that bring a filter (or a defaults file, which may name some) of the user's own into a build.
USER_FILTER_OPTIONS = ("--lua-filter", "--filter", "-L", "-F", "--defaults", "-d")


def filters_may_write(md_paths: list[Path], metadata_files: list[Path], lua_filters: list[Path],
                      pandoc_options: list[str], no_auto: list[str] | None, text: str) -> bool:
    """Whether a build may print characters the document's source text does not hold (v3.35.63, D291 (a)): a Lua filter
    of the document's own (found beside it, named in its front matter or embedded), a filter or defaults file given to
    Pandoc (`--lua-filter`, `--filter`, `-L`, `-F`, `--defaults`), a CSV table (its file is not in the text), or the
    calculator printing a glyph that was planned before the build (`pdfmd_calc.filter_characters`). Only then is a missing-glyph
    line of the first run worth a second build that sets those glyphs in another font; otherwise the line is about
    raw TeX in text mode (`\\geq`), which no font switch can wrap, and the second build would be one run wasted."""
    if lua_filters:
        return True
    for option in pandoc_options:
        if isinstance(option, str) and (option.split("=", 1)[0] in USER_FILTER_OPTIONS
                                        or (option[:2] in ("-L", "-F", "-d") and not option.startswith("--") and len(option) > 2)):
            return True
    if (not core.auto_disabled(no_auto, "csvtable") and any(core.contains_csv_table(path) for path in md_paths)
            and not core.csv_is_off(md_paths[0], metadata_files)):
        return True
    return bool(core.load_package("pdfmd_calc").filter_characters(md_paths[0], metadata_files, text))


def math_font_names(main_font: str | None, md_paths: list[Path], metadata_files: list[Path],
                    variables: list[str]) -> tuple[str, ...]:
    """The math font(s) a glyph a filter writes is tried in, before pdfmd's ranked symbol fonts (v3.35.62, D292): the
    `mathfont` the document sets (a -V, its front matter, a metadata file), else every spelling of the font that
    goes with ``main_font`` in MATH_COMPANIONS. Names only: whether one is installed, and draws the glyph, is for
    the planner to find out, so the table and the document decide and no font is named here."""
    explicit = core.document_font_setting("mathfont", md_paths, metadata_files, variables)
    if explicit:
        return (explicit,)
    for text_font, candidates in MATH_COMPANIONS:
        if main_font and text_font.casefold() == main_font.casefold():
            return candidates
    return ()


MISSING_GLYPH_LINE_RE = re.compile(r"missing character|Missing character|Unicode character .* not set|font .* not found")


def missing_glyph_warning(output: str) -> bool:
    for line in output.splitlines():
        if not MISSING_GLYPH_LINE_RE.search(line):
            continue
        codes = {int(code, 16) for code in re.findall(r"U\+([0-9A-Fa-f]{4,6})", line)}
        if not codes or not codes <= UNICODE_UNCOVERED:
            return True
    return False


def missing_glyph_codes(output: str) -> list[int]:
    """The code points a build's missing-glyph lines name (LuaLaTeX and XeLaTeX print `There is no ≥ (U+2265) in font`),
    in order; characters no installed font draws are left out (script_fallback has warned about them). A count of the lines
    is no count of the uses: LuaLaTeX prints each missing character three times."""
    codes: dict[int, None] = {}
    for line in output.splitlines():
        if MISSING_GLYPH_LINE_RE.search(line):
            for code in re.findall(r"U\+([0-9A-Fa-f]{4,6})", line):
                if int(code, 16) not in UNICODE_UNCOVERED:
                    codes[int(code, 16)] = None
    return sorted(codes)


def retry_font_note(md_path: Path, tried: str, instead: str, codes: list[int]) -> str:
    """The WARN line for the missing-glyph retry that rebuilds the whole document in another font."""
    lacks = (f"lacks {', '.join(f'U+{code:04X}' for code in codes)}" if codes
             else "lacked glyphs the build did not name (--verbose shows the log)")
    return (f"WARN  {core.display_path(md_path)}: {tried} {lacks}; rebuilt in {instead} "
            "(set mainfont: to keep your own)")
