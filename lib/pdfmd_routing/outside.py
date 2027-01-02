"""A Markdown file from anywhere, which Convert takes in: it counts as a stranger's, and a build of it reads no other file.

Which files a text can name is a different list for every program that makes a result: TeX's `\\input`, Typst's `#read`, a page's
`<iframe>`, a bibliography, a style. So nothing is searched for and blocked. Pandoc reads the text once, shut off from the disk
(`--sandbox`), and the document is made anew out of the kinds of nodes that are known here (`_Maker`); the build reads that tree, as it
does for a Word file (`office.py`). Raw HTML and LaTeX are read into the same nodes, a formula goes on only when Pandoc itself
reads it as mathematics and every command in it is a known one (`formula_names.py`), and a picture only when it came with the file.

`PDFMD_OUTSIDE` names the file for the list of what was left out (`LEFT`), as JSON; its presence is what makes a run one of these.
`PDFMD_OUTSIDE_EXACT` says that the pictures lie under the very names the text has for them (they came in an archive).
The core seam reads `DISPLAY_ALIAS`, `PANDOC_MISSING`, `block_comment_source`, `display_path`, `log_cmd`, `promote_bare_title`,
`resolve_from_format`, `which` and `yaml`.
"""

from __future__ import annotations

import atexit
import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import sys
import unicodedata
from bisect import bisect_left
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from tempfile import mkdtemp
from urllib.parse import unquote

from pdfmd_base import UsageError, core, pandoc_run
from pdfmd_log import emit

from .formula_names import COMMANDS, ENVIRONMENTS, UNITS

OUTSIDE = "PDFMD_OUTSIDE"
EXACT = "PDFMD_OUTSIDE_EXACT"
MARKDOWN = frozenset({".md", ".markdown", ".mdown", ".mkd", ".mkdn", ".mdwn"})
PICTURES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".tif", ".tiff", ".ico", ".avif", ".heic"})
MIME = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/svg+xml": ".svg", "image/webp": ".webp", "image/bmp": ".bmp"}

# What the front matter may say, and which form a value that a program reads as a setting must have.
TEXTS = frozenset({"title", "subtitle", "author", "date", "abstract", "keywords", "subject", "description"})
SETTINGS = {"lang": r"[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*", "papersize": r"[A-Za-z0-9]{1,12}", "fontsize": r"\d{1,2}(\.\d+)?pt",
            "toc": r"true|false", "toc-depth": r"[1-6]", "numbersections": r"true|false"}
CLASSES = frozenset({"unnumbered", "unlisted", "underline", "mark", "smallcaps", "note", "tip", "important", "warning", "caution", "title", "task-list"})
ENDINGS = ((b"\x89PNG", (".png",)), (b"\xff\xd8\xff", (".jpg", ".jpeg", ".jpe", ".jfif")), (b"GIF8", (".gif",)), (b"RIFF", (".webp",)), (b"BM", (".bmp", ".dib")), (b"<", (".svg",)))
LEFT = ("missing", "web", "latex", "html", "formulas", "citations", "settings", "drawings")

# A formula: signs that write a letter of a command in another way, or hide what follows; \" is an accent, and no sign for Typst.
# A number sign is TeX's place for a definition's argument, and begins code in Typst.
HIDDEN = re.compile(r"\^\^|(?<!\\)[%#]|\\\"")
OPERATOR = re.compile(r"\\operatorname(?!\s*\*?\s*\{(?:[A-Za-z0-9 .*'-]|\\[,;:! ]|\\math[a-z]+\{[A-Za-z0-9 ]*\})*\})")       # its name is text for Typst, whatever makes it
# What Pandoc writes for Typst: its strings, and the only code it puts between them
TYPST_TEXT = re.compile(r'"((?:[^"\\]|\\.)*)"', re.S)
TYPST_CODE = re.compile(r"(?<!\\)#(?!(?:none|true|false)\b|(?:box|h|scale)\(|hide\[)")
CHEMISTRY = re.compile(r"\\(?:ce|pu)\s*\{((?:[^\\{}]|\{[^\\{}]*\})*)\}")           # mhchem without a command inside
EQUATION = re.compile(r"\s*\\begin\{(equation|align|alignat|gather|multline|eqnarray|flalign|math|displaymath)(\*?)\}(.*)\\end\{\1\2\}\s*", re.S)
BREAKS = frozenset({"\\newpage", "\\pagebreak", "\\clearpage"})
SILENT = re.compile(r"\s*(\\(newpage|pagebreak|clearpage|noindent|bigskip|medskip|smallskip|centering|hfill|vfill|small|normalsize|large|[vh]space\*?\{[^{}]*\})\s*)*")


def wanted() -> bool:
    """Whether this run is on a file from outside."""
    return bool(os.environ.get(OUTSIDE))


class _Html(HTMLParser):
    """A piece of raw HTML made anew: the tags that text needs, with their harmless attributes, each closed. What loads or runs is gone."""

    KEPT = frozenset("a b blockquote br caption code dd del div dl dt em h1 h2 h3 h4 h5 h6 hr i img ins kbd li mark ol p pre q s samp small span "
                     "strike strong sub sup table tbody td tfoot th thead tr tt u ul var".split())
    EMPTY = frozenset({"br", "hr", "img"})
    GONE = frozenset("script style iframe object embed applet svg math template noscript noframes frameset video audio canvas select textarea title".split())
    ALONE = frozenset({"embed"})
    ATTRIBUTES = {"a": ("href",), "img": ("src", "alt", "width", "height"), "td": ("colspan", "rowspan", "align"), "th": ("colspan", "rowspan", "align"), "ol": ("start",)}

    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.made, self.open, self.gone, self.lost = [], [], [], False
        self.feed(text)
        self.close()
        self.made.extend(f"</{tag}>" for tag in reversed(self.open))

    def handle_starttag(self, tag, attrs):
        from html import escape

        if self.gone:
            if tag == self.gone[-1]:
                self.gone.append(tag)
            return
        if tag in self.GONE:
            self.lost = True
            if tag not in self.ALONE:
                self.gone.append(tag)
        elif tag == "summary":
            self.made.append("<p><b>")
            self.open += ["p", "b"]
        elif tag in self.KEPT:
            given = "".join(f' {name}="{escape(value or "")}"' for name, value in attrs if name in self.ATTRIBUTES.get(tag, ()))
            self.made.append(f"<{tag}{given}>")
            if tag not in self.EMPTY:
                self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag in self.GONE:                    # `<script/>` is no empty element for a browser; here nothing after it is lost
            self.lost = True
        else:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.gone:
            if tag == self.gone[-1]:
                self.gone.pop()
            return
        tag = "p" if tag == "summary" else tag
        if tag in self.open:
            while True:
                last = self.open.pop()
                self.made.append(f"</{last}>")
                if last == tag:
                    return

    def handle_data(self, data):
        from html import escape

        if not self.gone:
            self.made.append(escape(data, quote=False))


def _pandoc(source: Path, reader: str, target: Path, *more: str, verbose: bool = False):
    command = ["pandoc", "--sandbox", str(source), "-f", reader, "-t", "json", "-o", str(target), *more]
    core.log_cmd(command, source.parent, verbose)
    return pandoc_run(command, capture_output=True, encoding="utf-8", errors="replace", cwd=source.parent)


def _walk(node):
    """Every node of a tree, the outer ones first."""
    if isinstance(node, dict):
        if "t" in node:
            yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def _pieces(texts: list[str], reader: str, folder: Path) -> dict[str, list]:
    """What Pandoc reads out of each piece of raw text, as blocks. One run for all; a piece that spoils it is found by halving."""
    if not texts:
        return {}
    mark = "pdfmdpiece" + hashlib.sha256("\0".join(texts).encode("utf-8")).hexdigest()[:12]
    apart = (lambda i: f'<p>{mark}{i}</p>') if reader == "html" else (lambda i: f"\n\n{mark}{i}\n\n")
    source, made = folder / "pieces.txt", folder / "pieces.json"
    source.write_text("\n".join(apart(i) + "\n" + text for i, text in enumerate(texts)) + "\n", encoding="utf-8")
    done = _pandoc(source, reader, made)
    if done.returncode == 0:
        found, at = {}, None
        for block in json.loads(made.read_text(encoding="utf-8"))["blocks"]:
            words = "".join(node["c"] for node in _walk(block) if node["t"] == "Str")
            if block["t"] in ("Para", "Plain") and re.fullmatch(mark + r"\d+", words):
                at = int(words[len(mark):])
                found[at] = []
            elif at is not None:
                found[at].append(block)
        if len(found) == len(texts):
            return {text: found[i] for i, text in enumerate(texts)}
    if len(texts) == 1:
        return {}
    half = len(texts) // 2
    return {**_pieces(texts[:half], reader, folder), **_pieces(texts[half:], reader, folder)}


def _known_names(formula: str) -> bool:
    """Whether every command and environment in a formula, wherever it stands, is one of `formula_names.py`."""
    if HIDDEN.search(formula):
        return False
    for found in re.finditer(r"\\(?:([A-Za-z]+)|.|$)", formula, re.S):         # in turn, so that `\\\\input` is a new line and a word
        name = found[1]
        if name in ("begin", "end"):
            if (said := re.compile(r"\s*\{([A-Za-z]+\*?)\}").match(formula, found.end())) is None or said[1] not in ENVIRONMENTS:
                return False
        elif name is not None and name not in COMMANDS and name not in UNITS:
            return False
    return OPERATOR.search(formula) is None


def _typst_is_text(written: str) -> bool:
    """Whether a formula in Typst's markup is what Pandoc makes of mathematics: text that ends where it seems to, and no code but Pandoc's own.

    An old Pandoc writes a backslash or a quote into a text as it is, and what follows runs. `#hide[` holds markup, where a text's `#` is code too."""
    between = TYPST_TEXT.sub("", written)
    return '"' not in between and TYPST_CODE.search(between) is None and not ("#hide[" in between and any("#" in text for text in TYPST_TEXT.findall(written)))


def _mathematics(formulas: list[str], folder: Path) -> set[str]:
    """The formulas that go on: every command in them is a known one, and Pandoc reads them as mathematics.

    The second alone is not enough: Pandoc passes over what stands in a tag, a label, the columns of an array and the body of a definition."""
    asked = [text for text in dict.fromkeys(formulas) if _known_names(text)]
    if not asked:
        return set()
    source, made = folder / "formulas.json", folder / "formulas.html"
    # the marks stand in paragraphs of their own: what a formula holds cannot make one
    blocks = [{"t": "Para", "c": [{"t": "Math", "c": [{"t": "DisplayMath"}, _quoted(CHEMISTRY.sub("x", text))]}]} for text in asked]
    version = pandoc_run(["pandoc", "--sandbox", "-f", "markdown", "-t", "json"], input="", capture_output=True, encoding="utf-8")
    source.write_text(json.dumps({**json.loads(version.stdout), "blocks": blocks}), encoding="utf-8")
    command = ["pandoc", "--sandbox", str(source), "-f", "json", "-t", "html", "--mathml", "--wrap=none", "-o", str(made)]
    if pandoc_run(command, capture_output=True, encoding="utf-8", errors="replace", cwd=folder).returncode != 0:
        return set()
    parts = made.read_text(encoding="utf-8").split("<p>")[1:]
    if len(parts) != len(asked):
        return set()
    read = [text for text, part in zip(asked, parts) if "<math" in part]
    # and once more for Typst, in which a formula can become code; the marks between them hold no sign that means anything
    mark = "pdfmdformula" + hashlib.sha256("\0".join(read).encode("utf-8")).hexdigest()[:12]
    blocks = [block for i, text in enumerate(read) for block in (
        {"t": "Para", "c": [{"t": "Str", "c": f"{mark}{i}x"}]}, {"t": "Para", "c": [{"t": "Math", "c": [{"t": "DisplayMath"}, _quoted(text)]}]})]
    source.write_text(json.dumps({**json.loads(version.stdout), "blocks": blocks}), encoding="utf-8")
    made = folder / "formulas.typ"
    command = ["pandoc", "--sandbox", str(source), "-f", "json", "-t", "typst", "--wrap=none", "-o", str(made)]
    if not read or pandoc_run(command, capture_output=True, encoding="utf-8", errors="replace", cwd=folder).returncode != 0:
        return set()
    parts = re.split(mark + r"\d+x", made.read_text(encoding="utf-8"))[1:]
    return {text for text, part in zip(read, parts) if _typst_is_text(part)} if len(parts) == len(read) else set()


def _quoted(formula: str) -> str:
    """TeX prints a straight quote as this one; an old Pandoc writes it into Typst's text unescaped, where it ends that."""
    return formula.replace('"', "\u201d")


def _equation(text: str) -> str | None:
    """A LaTeX equation that stands in the text without dollar signs, as what stands between them."""
    found = EQUATION.fullmatch(text)
    if not found:
        return None
    name, inner = found[1], found[3].strip()
    if name in ("equation", "math", "displaymath"):
        return inner
    if name == "alignat":
        inner = re.sub(r"^\{\d+\}", "", inner)
    inside = "gathered" if name in ("gather", "multline") else "aligned"
    return f"\\begin{{{inside}}}{inner}\\end{{{inside}}}"


class _Cells(HTMLParser):
    """HTML tables that Pandoc's Markdown gives in pieces: tags as raw blocks, and between them what the cells hold. Every sign of the pieces goes
    somewhere: into a cell, into a caption, or into `made`, between the tables, which stand there as `Pieces`."""

    ROWS = frozenset({"thead", "tbody", "tfoot", "colgroup", "col"})

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.depth, self.rows, self.caption, self.made = 0, [], [], []
        self.into, self.words = self.made, []

    def take(self, node) -> None:
        if node["t"] == "RawBlock" and node["c"][0].startswith("html"):
            self.feed(node["c"][1])
            self.close()                    # what was open at its end is text
            self.reset()
        else:
            self.turn(self.into).append(node)

    def turn(self, into: list) -> list:
        """The words so far end here, and what follows goes to `into`."""
        if "".join(self.words).strip():
            self.into.append({"t": "RawBlock", "c": ["html", "".join(self.words)]})
        self.words, self.into = [], into
        return into

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.rows, self.caption = [], []
                self.turn(self.caption)
                return
        if self.depth != 1:
            self.words.append(self.get_starttag_text())
        elif tag == "tr":
            self.turn(self.caption)
            self.rows.append([])
        elif tag in ("td", "th"):
            cell = []
            given = {name: value or "" for name, value in attrs}
            span = {name: min(max(int(given[name].strip()), 1), 1000) for name in ("colspan", "rowspan") if re.fullmatch(r"\s*[0-9]{1,4}\s*", given.get(name, ""))}
            self.rows = self.rows or [[]]
            self.rows[-1].append([tag, span, self.turn(cell)])
        elif tag == "caption":
            self.turn(self.caption)
        elif tag not in self.ROWS:
            self.words.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        self.words.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == "table" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.turn(self.made).append({"t": "Pieces", "c": [self.rows, self.caption]})
                return
        if self.depth == 1 and tag in ("td", "th", "tr", "caption"):
            self.turn(self.caption)
        elif self.depth != 1 or tag not in self.ROWS:
            self.words.append(f"</{tag}>")

    def handle_data(self, data):
        self.words.append(data)

    def handle_entityref(self, name):
        self.words.append(f"&{name};")

    def handle_charref(self, name):
        self.words.append(f"&#{name};")


def _closed_at(nodes: list) -> dict[int, int]:
    """For each raw block that opens a table: where the last table that it opens is closed. One pass, so that a text full of open tables is no work."""
    ends, open_ = {}, []
    for at, node in enumerate(nodes):
        if isinstance(node, dict) and node.get("t") == "RawBlock" and node["c"][0].startswith("html"):
            for tag in re.findall(r"(?i)<(/?)table\b", node["c"][1]):
                if not tag:
                    open_.append(at)
                elif open_:
                    ends[open_.pop()] = at
    return ends


def _joined(value):
    """The tree with each table that lies in pieces as one node: `Pieces`, with its rows and its caption."""
    if isinstance(value, dict):
        return {key: _joined(item) for key, item in value.items()}
    if not isinstance(value, list):
        return value
    made, at, ends = [], 0, _closed_at(value)
    while at < len(value):
        node = value[at]
        end = ends.get(at, at)
        if end > at:
            cells, last = _Cells(), at
            cells.take(node)
            while last < end or cells.depth and ends.get(last, last) > last:        # the block that closes one table may open the next
                last += 1
                end = max(end, ends.get(last, last))
                cells.take(value[last])
            if cells.depth:                         # the last of them stays open: it ends here, and what follows stands behind it
                cells.turn(cells.made).append({"t": "Pieces", "c": [cells.rows, cells.caption]})
            cells.turn(cells.made)
            made += _joined(cells.made)
            at = last + 1
            continue
        made.append(_joined(node))
        at += 1
    return made


class _Maker:
    """The document made anew from the nodes that are known here. A node, a class or an attribute that is not does not get into it."""

    PAIRS = {"b": "Strong", "strong": "Strong", "i": "Emph", "em": "Emph", "u": "Underline", "ins": "Underline", "s": "Strikeout", "del": "Strikeout",
             "strike": "Strikeout", "sub": "Subscript", "sup": "Superscript"}

    def __init__(self, home: Path, media: Path):
        self.home, self.media = home, media
        self.raw: dict[tuple[str, str], list] = {}
        self.good: set[str] = set()
        self.left = {name: [] for name in LEFT}
        self.names: dict[str, str] = {}
        self.inside = False                         # in what a piece of raw text was read into

    def note(self, what: str, said: str) -> None:
        if said not in self.left[what]:
            self.left[what].append(said)

    # ---- attributes, addresses, pictures ---------------------------------------------------------------------------------

    @staticmethod
    def attr(given, size=False) -> list:
        ident, classes, pairs = given
        ident = ident if re.fullmatch(r"[\w.-]+", ident) else ""
        kept = [[key, value] for key, value in pairs if size and key in ("width", "height") and re.fullmatch(r"\d+(\.\d+)?\s*(%|[a-z]{2,3})?", value)]
        return [ident, [name for name in classes if name in CLASSES], kept]

    @staticmethod
    def address(target: str) -> str | None:
        """Where a link may lead: the web, mail, a place in the text, or a file beside it. Following it is the reader's own act."""
        if re.search(r"[\x00-\x1f\x7f]", target) or target != target.strip():        # a browser leaves these out, and then reads another address
            return None
        if target.startswith("#"):
            return target if re.fullmatch(r"#[\w.-]+", target) else None
        if re.match(r"(?i)(https?|mailto):", target):
            return target
        return None if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:|[/\\]|~", target) or "\\" in target or ".." in target.split("/") else target

    def picture(self, target: str) -> str | None:
        """The name of a picture in the folder that the build reads, when it came with the file."""
        from .linked import only_picture

        if target in self.names:
            return self.names[target]
        data = name = None
        if target.lower().startswith("data:"):
            head, _, body = target[5:].partition(",")
            ending = MIME.get(head.split(";")[0].strip().lower())
            if ending and head.lower().endswith(";base64"):
                try:
                    data, name = base64.b64decode(unquote(body), validate=False), "picture" + ending
                except (binascii.Error, ValueError):
                    data = None
            if not data:
                self.note("missing", "data:")
                return None
        elif re.match(r"(?i)[a-z][a-z0-9+.-]*://|//", target):
            self.note("web", target)
            return None
        else:
            for spelled in dict.fromkeys((target, unquote(target), unquote(re.split(r"[?#]", target)[0]))):
                found = self.beside(spelled)
                if found is not None:
                    data, name = found.read_bytes(), found.name
                    break
            else:
                self.note("missing", unquote(target))
                return None
        said = "data:" if target.lower().startswith("data:") else unquote(target)
        data, lost = only_picture(data)             # a drawing names no other file for the program that draws it next
        if not data:
            self.note("missing", said)
            return None
        if lost:
            self.note("drawings", said)
        path = Path(name)
        ending = path.suffix.lower()                 # the programs that come next go by the name, so it says what the picture is
        real = next((endings for begin, endings in ENDINGS if data.startswith(begin)), ())
        if ending not in real and (real or ending == ".svg"):
            if not real:
                self.note("missing", said)
                return None
            ending = real[0]
        stem = re.sub(r"[^A-Za-z0-9_-]", "", path.stem)[:40] or "picture"
        kept = f"{stem}-{hashlib.sha256(data).hexdigest()[:10]}{ending}"
        self.media.mkdir(exist_ok=True)
        (self.media / kept).write_bytes(data)
        self.names[target] = "media/" + kept
        return self.names[target]

    def beside(self, name: str) -> Path | None:
        """A picture that lies in the folder of the file or below it, by a name that leads nowhere else."""
        parts = [part for part in unicodedata.normalize("NFC", name).split("/") if part != "."]
        if not parts or "\0" in name or "\\" in name or ":" in name or any(part in ("", "..") for part in parts):
            return None
        path = self.home.joinpath(*parts)
        if os.environ.get(EXACT):               # out of an archive, whose names are certain: no other picture stands in, nor A.png for a.png on a disk that takes both for one
            at = self.home
            for part in parts:
                if not at.is_dir() or part not in {unicodedata.normalize("NFC", item.name) for item in at.iterdir()}:
                    return None
                at /= part
        elif not path.is_file():                # dropped by itself: the one picture of that name, wherever the text looks for it
            same = [item for item in self.home.rglob("*") if item.name == parts[-1]]
            path = same[0] if len(same) == 1 else path
        try:
            if path.suffix.lower() not in PICTURES or path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(self.home.resolve()):
                return None
        except (OSError, ValueError):
            return None
        return path

    # ---- nodes -----------------------------------------------------------------------------------------------------------

    def blocks(self, nodes) -> list:
        made = []
        for node in nodes:
            made.extend(self.table(node) if node["t"] == "Pieces" else self.block(node))
        return made

    def table(self, node) -> list:
        """A table that `_joined` put together."""
        rows, caption = node["c"]
        rows = [row for row in rows if row]
        if not rows:
            return self.blocks(caption)
        wide = max(sum(span.get("colspan", 1) for _, span, _ in row) for row in rows)
        plain, left = ["", [], []], {"t": "AlignDefault"}
        made = [[plain, [[plain, left, span.get("rowspan", 1), span.get("colspan", 1), self.blocks(inner)] for _, span, inner in row]] for row in rows]
        head = 1 if len(rows) > 1 and all(tag == "th" for tag, _, _ in rows[0]) else 0
        return [{"t": "Table", "c": [plain, [None, self.blocks(caption)], [[left, {"t": "ColWidthDefault"}]] * wide, [plain, made[:head]],
                                     [[plain, 0, [], made[head:]]], [plain, []]]}]

    def alert(self, nodes) -> list | None:
        """`> [!NOTE]` as Pandoc's own reader of GitHub's Markdown gives it."""
        first = nodes[0]["c"] if nodes and nodes[0]["t"] in ("Para", "Plain") else []
        name = re.fullmatch(r"\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", first[0]["c"]) if first and first[0]["t"] == "Str" else None
        if name is None or len(first) > 1 and first[1]["t"] not in ("SoftBreak", "LineBreak"):
            return None
        title = {"t": "Div", "c": [["", ["title"], []], [{"t": "Para", "c": [{"t": "Str", "c": name[1].title()}]}]]}
        rest = [{"t": "Para", "c": first[2:]}] if len(first) > 2 else []
        return [{"t": "Div", "c": [["", [name[1].lower()], []], [title, *self.blocks([*rest, *nodes[1:]])]]}]

    def block(self, node) -> list:
        kind, c = node["t"], node.get("c")
        if kind in ("Para", "Plain"):
            inner = self.inlines(c)
            return [{"t": kind, "c": inner}] if inner else []
        if kind == "Header":
            return [{"t": kind, "c": [c[0], self.attr(c[1]), self.inlines(c[2])]}]
        if kind == "CodeBlock":
            language = [name for name in c[0][1][:1] if re.fullmatch(r"[A-Za-z][A-Za-z0-9+#-]*", name)]
            return [{"t": kind, "c": [["", language, []], c[1]]}]
        if kind == "RawBlock":
            return self.raw_block(*c)
        if kind == "BlockQuote":
            return self.alert(c) or [{"t": kind, "c": self.blocks(c)}]
        if kind == "BulletList":
            return [{"t": kind, "c": [self.blocks(item) for item in c]}]
        if kind == "OrderedList":
            return [{"t": kind, "c": [c[0], [self.blocks(item) for item in c[1]]]}]
        if kind == "DefinitionList":
            return [{"t": kind, "c": [[self.inlines(term), [self.blocks(item) for item in said]] for term, said in c]}]
        if kind == "LineBlock":
            return [{"t": kind, "c": [self.inlines(line) for line in c]}]
        if kind == "HorizontalRule":
            return [{"t": kind}]
        if kind == "Div":
            attr = self.attr(c[0])
            inner = self.blocks(c[1])
            return [{"t": kind, "c": [attr, inner]}] if attr[0] or attr[1] else inner
        if kind == "Figure":
            inner = self.blocks(c[2])
            caption = self.caption(c[1])
            if any(item["t"] == "Image" for item in _walk(inner)):
                return [{"t": kind, "c": [self.attr(c[0]), caption, inner]}]
            return inner or [{**item, "t": "Para"} if item["t"] == "Plain" else item for item in caption[1]]      # the picture is left out: its words stay
        if kind == "Table":
            return [{"t": kind, "c": [self.attr(c[0]), self.caption(c[1]), c[2], self.part(c[3]),
                                      [[self.attr(body[0]), int(body[1]), self.rows(body[2]), self.rows(body[3])] for body in c[4]], self.part(c[5])]}]
        return []

    def caption(self, given) -> list:
        return [None if given[0] is None else self.inlines(given[0]), self.blocks(given[1])]

    def part(self, given) -> list:
        return [self.attr(given[0]), self.rows(given[1])]

    def rows(self, given) -> list:
        return [[self.attr(row[0]), [[self.attr(cell[0]), cell[1], int(cell[2]), int(cell[3]), self.blocks(cell[4])] for cell in row[1]]] for row in given]

    def raw_block(self, form: str, text: str) -> list:
        if form in ("tex", "latex"):
            if text.strip() in BREAKS:
                return [{"t": "RawBlock", "c": ["tex", "\\newpage"]}]
            if (formula := _equation(text)) is not None:
                return self.blocks([{"t": "Para", "c": [{"t": "Math", "c": [{"t": "DisplayMath"}, formula]}]}])
        return self.read(form, text)

    def read(self, form: str, text: str) -> list:
        """The nodes that a piece of raw text was read into; what it holds of raw text itself goes no further."""
        kind = {"tex": "latex", "latex": "latex", "html": "html", "html4": "html", "html5": "html"}.get(form)
        if kind == "html" and re.fullmatch(r"\s*(<!--.*?-->\s*)*", text, re.S):
            return []                               # a comment
        if self.inside:                             # raw text that its own reader gives back again
            self.note("html" if kind == "html" else "latex", _first(text))
            return []
        self.inside = True
        try:
            inner = [] if kind is None else self.blocks(self.raw.get((kind, text), ()))
        finally:
            self.inside = False
        if kind == "html":
            if _Html(text).lost:
                self.note("html", _first(text))
        elif not inner and not (kind == "latex" and SILENT.fullmatch(text)):
            self.note("latex", _first(text))
        return inner

    def inlines(self, nodes) -> list:
        made, at, nodes = [], 0, list(nodes)
        ends: dict[str, list[int]] = {}             # where each tag is closed: looked up, not searched for with every tag
        for place, node in enumerate(nodes):
            if node["t"] == "RawInline" and (said := re.fullmatch(r"</\s*([a-zA-Z][a-zA-Z0-9]*)\s*>", node["c"][1])):
                ends.setdefault(said[1].lower(), []).append(place)
        while at < len(nodes):
            node = nodes[at]
            kind, c = node["t"], node.get("c")
            at += 1
            if kind == "RawInline" and c[0].startswith("html"):
                tag = re.fullmatch(r"<\s*([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>", c[1], re.S)
                name = tag[1].lower() if tag else ""
                closers = ends.get(name, [])
                end = closers[place] if (place := bisect_left(closers, at)) < len(closers) else None
                if name in _Html.GONE:
                    self.note("html", _first(c[1]))
                    at = at if end is None else end + 1
                elif end is not None and (name in self.PAIRS or name == "a"):
                    inner = self.inlines(nodes[at:end])
                    at = end + 1
                    if name in self.PAIRS:
                        made.append({"t": self.PAIRS[name], "c": inner})
                    else:
                        found = re.search(r"""(?i)\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", c[1])
                        to = self.address(unescape(next((part for part in found.groups() if part is not None), ""))) if found else None
                        made.extend([{"t": "Link", "c": [["", [], []], inner, [to, ""]]}] if to else inner)
                elif name == "br":
                    made.append({"t": "LineBreak"})
                elif name == "img":
                    for block in self.read("html", c[1]):
                        made.extend(block["c"] if block["t"] in ("Plain", "Para") else ())
                elif not re.match(r"\s*<[a-zA-Z/!?]", c[1]) and c[1].strip():
                    self.note("html", _first(c[1]))
                continue
            made.extend(self.inline(kind, c))
        return made

    def inline(self, kind: str, c) -> list:
        if kind == "Str":
            return [{"t": kind, "c": c}]
        if kind in ("Space", "SoftBreak", "LineBreak"):
            return [{"t": kind}]
        if kind in ("Emph", "Underline", "Strong", "Strikeout", "Superscript", "Subscript", "SmallCaps"):
            return [{"t": kind, "c": self.inlines(c)}]
        if kind == "Quoted":
            return [{"t": kind, "c": [c[0], self.inlines(c[1])]}]
        if kind == "Code":
            return [{"t": kind, "c": [["", [], []], c[1]]}]
        if kind == "Note":
            return [{"t": kind, "c": self.blocks(c)}]
        if kind == "Cite":
            self.note("citations", " ".join(item["citationId"] for item in c[0]))
            if any(node["t"] == "RawInline" for node in c[1]):              # `\\cite{key}`: Pandoc gives the command itself
                return [{"t": "Str", "c": "".join(node["c"][1] for node in c[1] if node["t"] == "RawInline")}]
            return self.inlines(c[1])
        if kind == "Math":
            if c[1] in self.good:
                return [{"t": kind, "c": [c[0], _quoted(c[1])]}]
            self.note("formulas", _first(c[1]))
            return [{"t": "Code", "c": [["", [], []], c[1]]}]
        if kind == "Link":
            to = self.address(c[2][0])
            inner = self.inlines(c[1])
            return [{"t": kind, "c": [["", [], []], inner, [to, c[2][1]]]}] if to else inner
        if kind == "Image":
            words = self.inlines(c[1])
            target = c[2][0]
            name = self.picture(target)
            if name:
                return [{"t": kind, "c": [self.attr(c[0], size=True), words, [name, c[2][1]]]}]
            if target in self.left["web"] and self.address(target):         # a link to it, which nothing follows by itself
                return [{"t": "Link", "c": [["", [], []], words or [{"t": "Str", "c": target}], [target, ""]]}]
            return words
        if kind == "Span":
            attr = self.attr(c[0])
            inner = self.inlines(c[1])
            return [{"t": kind, "c": [attr, inner]}] if attr[0] or attr[1] else inner
        if kind == "RawInline" and c[0] in ("tex", "latex"):
            made = []
            for block in self.read(c[0], c[1]):
                made.extend(block["c"] if block["t"] in ("Plain", "Para") else ())
            return made
        if kind == "RawInline":
            self.note("latex", _first(c[1]))
        return []

    def meta(self, given: dict) -> dict:
        made = {}
        for key, value in given.items():
            if key in TEXTS:
                made[key] = self.value(value)
            elif key in SETTINGS:
                said = str(value["c"]).lower() if value["t"] in ("MetaBool", "MetaString") else "".join(node["c"] for node in _walk(value) if node["t"] == "Str")
                if re.fullmatch(SETTINGS[key], said):
                    made[key] = {"t": "MetaBool", "c": said == "true"} if said in ("true", "false") else {"t": "MetaInlines", "c": [{"t": "Str", "c": said}]}
                else:
                    self.note("settings", key)
            else:
                self.note("settings", key)
        return made

    def value(self, value) -> dict:
        kind, c = value["t"], value.get("c")
        if kind == "MetaInlines":
            return {"t": kind, "c": self.inlines(c)}
        if kind == "MetaBlocks":
            return {"t": kind, "c": self.blocks(c)}
        if kind == "MetaList":
            return {"t": kind, "c": [self.value(item) for item in c]}
        if kind == "MetaMap":                       # an author with a name, an address and so on: a template of the person's own may ask for them
            return {"t": kind, "c": {key: self.value(item) for key, item in c.items() if re.fullmatch(r"[A-Za-z][\w-]*", key)}}
        return {"t": "MetaInlines", "c": [{"t": "Str", "c": str(c)}]}


def _first(text: str) -> str:
    """The beginning of a piece of text, for the list."""
    line = " ".join(text.split())
    return line if len(line) <= 60 else line[:59] + "…"


def _as_written():
    """A reader of YAML that takes every value as it stands, 12:30 and 010 too; only an empty one is empty."""
    class Loader(core.yaml.BaseLoader):
        pass

    Loader.add_implicit_resolver("tag:yaml.org,2002:null", re.compile(r"(?:~|null|Null|NULL|)$"), ["~", "n", "N", ""])
    Loader.add_constructor("tag:yaml.org,2002:null", lambda loader, node: None)
    return Loader


def _own_front_matter(text: str) -> str:
    """The text whose front matter keeps only what `_Maker.meta()` knows, so that no part of pdfmd that looks for a setting finds one there."""
    from pdfmd_base.markdown import front_line_count

    lines = text.split("\n")
    count = front_line_count(lines)
    if not count or core.yaml is None:
        return text
    try:
        found = core.yaml.load("\n".join(lines[1:count - 1]), Loader=_as_written())
    except Exception:                               # Pandoc says what is wrong with it
        return text
    if not isinstance(found, dict):
        return text
    # an unknown key stays as a word without a value, for the list of what was left out
    kept = {str(key): value if key in TEXTS or key in SETTINGS else None for key, value in found.items()}
    for key in SETTINGS:                            # YAML 1.1's other words for a switch
        if isinstance(kept.get(key), str) and kept[key].lower() in ("yes", "on", "no", "off"):
            kept[key] = kept[key].lower() in ("yes", "on")
    return "---\n" + core.yaml.safe_dump(kept, allow_unicode=True, sort_keys=False) + "---\n" + "\n".join(lines[count:])


def cleaned(source: Path, folder: Path, *, verbose: bool = False, chapter=False) -> tuple[Path, dict]:
    """`source` as a tree and as Markdown in `folder`, with its pictures; the Markdown's path, and what was left out."""
    from pdfmd_lua import path as shipped_filter
    from pdfmd_reader import lua_reader_parts
    from pdfmd_tables.prepass import table_source

    from .office import office_tree

    if not core.which("pandoc"):
        raise SystemExit(core.PANDOC_MISSING)
    shown = core.display_path(source)
    try:
        text = source.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise SystemExit(f"{shown}: this file is no UTF-8 text. Save it as UTF-8 and try again.") from None
    work = folder / "read"
    work.mkdir(parents=True)
    copy = work / "text.md"                         # alone: what looks beside a document finds nothing
    copy.write_text(_own_front_matter(text), encoding="utf-8")
    reader, _ = core.resolve_from_format(copy, None, [])
    reader = "markdown" if reader is None or lua_reader_parts(reader) else reader
    prepared = table_source(core.block_comment_source(copy.read_text(encoding="utf-8"), copy, []), shown, reader=reader)
    prepared, shifted = (prepared, False) if chapter else core.promote_bare_title(prepared)
    copy.write_text(prepared, encoding="utf-8")
    first = work / "text.json"
    done = _pandoc(copy, reader, first, *(["--shift-heading-level-by=-1"] if shifted else []), verbose=verbose)
    if done.returncode != 0 or not first.is_file():
        said = next((line.strip() for line in (done.stderr or "").splitlines() if line.strip()), "no output")
        raise SystemExit(f"{shown}: Pandoc could not read it ({said.replace(str(work) + os.sep, '')}).")
    document = json.loads(first.read_text(encoding="utf-8"))

    document["blocks"] = _joined(document["blocks"])

    maker = _Maker(source.resolve().parent, folder / "media")
    texts: dict[str, dict[str, None]] = {"latex": {}, "html": {}}
    for node in _walk([document["meta"], document["blocks"]]):
        if node["t"] in ("RawBlock", "RawInline"):
            form, said = node["c"]
            if form in ("tex", "latex"):
                texts["latex"][said] = None
            elif form.startswith("html"):
                texts["html"][said] = None
    for kind, found in texts.items():
        given = {said: _Html(said) for said in found} if kind == "html" else {said: said for said in found}
        pieces = _pieces(list(dict.fromkeys("".join(made.made) if kind == "html" else made for made in given.values())), kind, work)
        for said, made in given.items():
            maker.raw[kind, said] = pieces.get("".join(made.made) if kind == "html" else made, [])
    formulas = [node["c"][1] for node in _walk([document["meta"], document["blocks"], list(maker.raw.values())]) if node["t"] == "Math"]
    formulas += [formula for said in texts["latex"] if (formula := _equation(said)) is not None]
    maker.good = _mathematics(formulas, work)

    markdown = folder / (source.stem + ".md")
    tree = {"pandoc-api-version": document["pandoc-api-version"], "meta": maker.meta(document["meta"]), "blocks": maker.blocks(document["blocks"])}
    office_tree(markdown).write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")
    command = ["pandoc", "--sandbox", str(office_tree(markdown)), "-f", "json", "-s", "-t", "markdown", "--wrap=none", "-o", str(markdown),
               "--lua-filter", str(shipped_filter("office_markdown"))]
    if pandoc_run(command, capture_output=True, encoding="utf-8", errors="replace", cwd=folder).returncode != 0:
        raise SystemExit(f"{shown}: Pandoc could not read it.")
    shutil.rmtree(work, ignore_errors=True)
    return markdown, {name: found for name, found in maker.left.items() if found}


def join_checked(files):
    """Join only sanitised Pandoc trees, never reparse an upload as trusted Markdown."""
    from .office import office_tree

    home = files[0].parent
    document = None
    for index, path in enumerate(files):
        part = json.loads(office_tree(path).read_text(encoding="utf-8"))
        if not index:
            document = part
            continue
        for node in _walk(part["blocks"]):
            if node["t"] == "Image":
                target = node["c"][-1]
                picture = path.parent / target[0]
                if picture.parent != path.parent / "media" or not picture.is_file():
                    raise UsageError("A chapter picture was not prepared.")
                (home / "media").mkdir(exist_ok=True)
                name = f"{index}-{picture.name}"
                shutil.copyfile(picture, home / "media" / name)
                target[0] = "media/" + name
        document["blocks"].extend(part["blocks"])
    office_tree(files[0]).write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def take_in(source: Path, *, verbose: bool = False, omissions=None, chapter=False) -> Path:
    """The Markdown that stands for `source` in the rest of the run. What was left out goes into the file that `PDFMD_OUTSIDE` names."""
    if source.suffix.lower() not in MARKDOWN:
        raise UsageError(f"{core.display_path(source)}: a file from outside the project is Markdown, Word, OpenDocument or Rich Text.")
    scratch = Path(mkdtemp(prefix="pdfmd-outside-")).resolve()
    atexit.register(shutil.rmtree, scratch, ignore_errors=True)
    try:
        markdown, left = cleaned(source, scratch, verbose=verbose, chapter=chapter)
    except RecursionError:
        raise SystemExit(f"{core.display_path(source)}: its lists, quotations or HTML lie too deep inside one another to be converted.") from None
    core.DISPLAY_ALIAS[markdown] = core.DISPLAY_ALIAS[markdown.resolve()] = source
    if omissions is None:
        omissions = {}
    for key, values in left.items():
        omissions.setdefault(key, []).extend(values)
    Path(os.environ[OUTSIDE]).write_text(json.dumps(omissions, ensure_ascii=False), encoding="utf-8")
    if left:
        said = "; ".join(f"{WORDS[name]}: {', '.join(found[:3])}{' …' if len(found) > 3 else ''}" for name, found in left.items())
        emit("warning", "outside-left-out", f"WARN  {core.display_path(source)}: a file from outside the project is converted without {said}.", file=sys.stderr)
    return markdown


WORDS = {"missing": "pictures that did not come with it", "web": "pictures from the web", "latex": "LaTeX or Typst code that is no text",
         "html": "active parts of its HTML", "formulas": "formulas that Pandoc cannot read (they stand as code)",
         "drawings": "what its drawings load (styles, fonts, other pictures)", "citations": "its references (they stand as written)", "settings": "settings of its front matter"}
