"""Finish pipe-table dimensions which Pandoc's table model cannot express.

The cell filter leaves a private XML comment inside the first cell. The actual
table, caption, bookmarks and merged cells still come from Pandoc.
"""

from __future__ import annotations

import re
from xml.dom import Node, minidom

from pdfmd_log import emit

from .units import TWIPS_PER_INCH, length_to_twips


WIDTH_MARKER = "pdfmd-table-width:"
HEIGHT_MARKER = "pdfmd-table-height:"
VALIGN_MARKER = "pdfmd-cell-valign:"
JUSTIFY_MARKER = "pdfmd-cell-justify:"
MARKERS = (WIDTH_MARKER, HEIGHT_MARKER, VALIGN_MARKER, JUSTIFY_MARKER)
ALIGNMENT = {"t": "top", "m": "middle", "b": "bottom"}


def children(parent, name):
    return [node for node in parent.childNodes if node.nodeType == Node.ELEMENT_NODE and node.tagName == name]


def child(parent, name):
    return next(iter(children(parent, name)), None)


def ancestor(node, name):
    while node.parentNode is not None:
        node = node.parentNode
        if getattr(node, "tagName", None) == name:
            return node
    return None


def take_markers(document, prefix):
    """Yield marked nodes before unlinking them, so the caller can find their enclosing cell."""
    pending = [document]
    while pending:
        node = pending.pop()
        if node.nodeType == Node.COMMENT_NODE and node.data.startswith(prefix):
            yield node, node.data[len(prefix):]
            node.parentNode.removeChild(node)
        else:
            pending.extend(reversed(node.childNodes))


def in_twips(word, full=None):
    if word in ("*", "auto"):
        return None
    try:
        if word.endswith("%"):
            return round(full * float(word[:-1]) / 100) if full is not None else None
        return length_to_twips(word)
    except (OverflowError, ValueError):
        return None


def column_sizes(words, total, original):
    """Reserve lengths and percentages, then share the remainder.

    An automatic track retains Pandoc's initial share of the remaining space.
    The writer may adjust it to fit the cell contents.
    """
    sizes = [in_twips(word, total) for word in words]
    spare = max(0, total - sum(size for size in sizes if size is not None))
    free = [i for i, size in enumerate(sizes) if size is None]
    if free:
        original_free = sum(original[i] for i in free)
        automatic = [i for i in free if words[i] == "auto"]
        for i in automatic:
            sizes[i] = round(spare * original[i] / original_free) if original_free else spare // len(free)
        stars = [i for i in free if sizes[i] is None]
        if stars:
            rest = max(0, spare - sum(sizes[i] for i in automatic))
            for offset, i in enumerate(stars):
                sizes[i] = round(rest * (offset + 1) / len(stars)) - round(rest * offset / len(stars))
    return sizes


def set_word_property(parent, name, attrs, *, first=False):
    node = child(parent, "w:" + name)
    if node is None:
        node = parent.ownerDocument.createElement("w:" + name)
        parent.insertBefore(node, parent.firstChild if first else None)
    for key, value in attrs.items():
        node.setAttribute("w:" + key, str(value))
    return node


def word_widths(table, width, words):
    grid = child(table, "w:tblGrid")
    props = child(table, "w:tblPr")
    if grid is None or props is None:
        return
    columns = children(grid, "w:gridCol")
    if not columns or (words and len(words) != len(columns)):
        return
    original = [int(col.getAttribute("w:w") or 0) for col in columns]
    baseline = sum(original)
    total = in_twips(width, baseline)
    if total is not None:
        if width.endswith("%"):
            set_word_property(props, "tblW", {"type": "pct", "w": round(float(width[:-1]) * 50)})
        else:
            set_word_property(props, "tblW", {"type": "dxa", "w": total})
    if not words:
        if not baseline or total is None:
            return
        sizes = [round(total * size / baseline) for size in original]
        words = ["*"] * len(columns)
    else:
        sizes = column_sizes(words, baseline if total is None else total, original)
    for column, size in zip(columns, sizes):
        column.setAttribute("w:w", str(size))
    for row in children(table, "w:tr"):
        index = 0
        for cell in children(row, "w:tc"):
            cell_props = set_word_property(cell, "tcPr", {}, first=True)
            merged = child(cell_props, "w:gridSpan")
            span = int(merged.getAttribute("w:val")) if merged is not None else 1
            automatic = all(word == "auto" for word in words[index:index + span])
            set_word_property(cell_props, "tcW", {"type": "auto" if automatic else "dxa",
                                                 "w": 0 if automatic else sum(sizes[index:index + span])},
                              first=True)
            index += span


def word_heights(table, heights):
    for row, instruction in zip(children(table, "w:tr"), heights):
        height, _, mode = instruction.partition(":")
        twips = in_twips(height)
        if twips is not None:
            props = set_word_property(row, "trPr", {}, first=True)
            existing = child(props, "w:trHeight")
            if existing is None:
                existing = props.ownerDocument.createElement("w:trHeight")
                props.insertBefore(existing, child(props, "w:tblHeader"))
            existing.setAttribute("w:val", str(twips))
            existing.setAttribute("w:hRule", "exact" if mode == "pin" else "atLeast")


def finish_word_tables(xml):
    if not any("<!--" + marker in xml for marker in MARKERS):
        return xml
    document = minidom.parseString(xml)
    changed = False
    for marker, data in take_markers(document, WIDTH_MARKER):
        changed = True
        width, _, columns = data.partition(":")
        table = ancestor(marker, "w:tbl")
        if table is not None:
            word_widths(table, width, columns.split(",") if columns else [])
    for marker, data in take_markers(document, HEIGHT_MARKER):
        changed = True
        table = ancestor(marker, "w:tbl")
        if table is not None:
            word_heights(table, data.split(","))
    for marker, data in take_markers(document, VALIGN_MARKER):
        changed = True
        cell = ancestor(marker, "w:tc")
        if cell is not None and data in ALIGNMENT:
            props = set_word_property(cell, "tcPr", {}, first=True)
            set_word_property(props, "vAlign", {"val": "center" if data == "m" else ALIGNMENT[data]})
    for marker, data in take_markers(document, JUSTIFY_MARKER):
        changed = True
        cell = ancestor(marker, "w:tc")
        if cell is not None and data == "j":
            for paragraph in cell.getElementsByTagName("w:p"):
                if ancestor(paragraph, "w:tc") is cell:
                    props = set_word_property(paragraph, "pPr", {}, first=True)
                    set_word_property(props, "jc", {"val": "both"})
    return document.toxml() if changed else xml


def odf_length(word, twips):
    if re.fullmatch(r"\d+(?:\.\d+)?(?:cm|mm|in|pt)", word):
        return word
    return f"{twips / TWIPS_PER_INCH:.6f}in"


def odf_text_width(styles):
    references = minidom.parseString(styles)
    layout = next(iter(references.getElementsByTagName("style:page-layout-properties")), None)
    if layout is None:
        return None
    width = length_to_twips(layout.getAttribute("fo:page-width"))
    common = length_to_twips(layout.getAttribute("fo:margin")) or 0
    margins = [length_to_twips(layout.getAttribute("fo:margin-" + edge)) for edge in ("left", "right")]
    return width - sum(common if margin is None else margin for margin in margins) if width else None


def odf_widths(table, width, words, styles, page_width):
    properties = child(styles[table.getAttribute("table:style-name")], "style:table-properties")
    columns = children(table, "table:table-column")
    if properties is None or not columns or (words and len(columns) != len(words)):
        return
    tracks = [child(styles[col.getAttribute("table:style-name")], "style:table-column-properties") for col in columns]
    if any(track is None for track in tracks):
        return
    total = in_twips(width, page_width)
    if total is not None:
        if width.endswith("%"):
            properties.setAttribute("style:rel-width", width)
        else:
            if properties.hasAttribute("style:rel-width"):
                properties.removeAttribute("style:rel-width")
            properties.setAttribute("style:width", odf_length(width, total))
    if not words:
        return
    weights = [int(track.getAttribute("style:rel-column-width").rstrip("*") or 0) for track in tracks]
    sizes = column_sizes(words, total or page_width or 0, weights)
    for word, size, track in zip(words, sizes, tracks):
        if track.hasAttribute("style:rel-column-width"):
            track.removeAttribute("style:rel-column-width")
        track.setAttribute("style:column-width", odf_length(word, size))
        if word == "auto":
            track.setAttribute("style:use-optimal-column-width", "true")


def odf_rows(table):
    for node in table.childNodes:
        tag = getattr(node, "tagName", None)
        if tag == "table:table-row":
            yield node
        elif tag in ("table:table-header-rows", "table:table-rows", "table:table-row-group"):
            yield from odf_rows(node)


def odf_row_overflows(row, height):
    """An explicitly sized inline frame alone can exceed the row track."""
    for cell in children(row, "table:table-cell"):
        if cell.getAttribute("table:number-rows-spanned") not in ("", "1"):
            continue
        for frame in cell.getElementsByTagName("draw:frame"):
            anchor = frame.getAttribute("text:anchor-type")
            # Pandoc 3.1.3 omits the anchor on images within a table paragraph.
            inline = anchor == "as-char" or (
                not anchor and child(frame, "draw:image") is not None and ancestor(frame, "text:p") is not None
            )
            if inline and ancestor(frame, "table:table-cell") is cell:
                size = in_twips(frame.getAttribute("svg:height"))
                if size is not None and size > height:
                    return True
    return False


def finish_odf_tables(xml, references):
    if not any("<!--" + marker in xml for marker in MARKERS):
        return xml
    document = minidom.parseString(xml)
    automatic = next(iter(document.getElementsByTagName("office:automatic-styles")), None)
    if automatic is None:
        return xml
    styles = {style.getAttribute("style:name"): style for style in children(automatic, "style:style")}
    variants = {}

    def decorate(node, family, prop, value):
        attribute = "text:style-name" if family == "paragraph" else "table:style-name"
        original = node.getAttribute(attribute)
        key = (family, original, prop, value)
        if key not in variants:
            if original in styles:
                style = styles[original].cloneNode(True)
            else:
                style = document.createElement("style:style")
                style.setAttribute("style:family", family)
                if original:
                    style.setAttribute("style:parent-style-name", original)
            name = f"PdfmdTableLayout{len(variants) + 1}"
            while name in styles:
                name += "_"
            style.setAttribute("style:name", name)
            tag = f"style:{family}-properties"
            properties = child(style, tag)
            if properties is None:
                properties = style.appendChild(document.createElement(tag))
            if prop == "style:row-height":
                if properties.hasAttribute("style:min-row-height"):
                    properties.removeAttribute("style:min-row-height")
                properties.setAttribute("style:use-optimal-row-height", "false")
            properties.setAttribute(prop, value)
            automatic.appendChild(style)
            styles[name] = style
            variants[key] = name
        node.setAttribute(attribute, variants[key])

    changed = False
    overflow_noted = False
    page_width = None
    for marker, data in take_markers(document, WIDTH_MARKER):
        if not changed:
            page_width = odf_text_width(references)
        changed = True
        width, _, columns = data.partition(":")
        table = ancestor(marker, "table:table")
        if table is not None:
            odf_widths(table, width, columns.split(",") if columns else [], styles, page_width)
    for marker, data in take_markers(document, HEIGHT_MARKER):
        changed = True
        table = ancestor(marker, "table:table")
        if table is not None:
            for row, instruction in zip(odf_rows(table), data.split(",")):
                height, _, mode = instruction.partition(":")
                twips = in_twips(height)
                if twips is not None:
                    prop = "style:row-height" if mode == "pin" else "style:min-row-height"
                    decorate(row, "table-row", prop, odf_length(height, twips))
                    if mode == "pin" and not overflow_noted and odf_row_overflows(row, twips):
                        overflow_noted = True
                        emit("note", "table-height-overflow", "NOTE  table-height-overflow: an inline object is taller "
                             "than its pinned ODT row. The reader controls how the overflow is displayed.")
    for marker, data in take_markers(document, VALIGN_MARKER):
        changed = True
        cell = ancestor(marker, "table:table-cell")
        if cell is not None and data in ALIGNMENT:
            decorate(cell, "table-cell", "style:vertical-align", ALIGNMENT[data])
    for marker, data in take_markers(document, JUSTIFY_MARKER):
        changed = True
        cell = ancestor(marker, "table:table-cell")
        if cell is not None and data == "j":
            for paragraph in cell.getElementsByTagName("text:p"):
                if ancestor(paragraph, "table:table-cell") is cell:
                    decorate(paragraph, "paragraph", "fo:text-align", "justify")
    return document.toxml() if changed else xml
