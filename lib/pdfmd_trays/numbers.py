"""Draw searchable page numbers in the visible, turned page's coordinates."""

from functools import lru_cache
from io import BytesIO

from pdfmd_pdffont import TrueTypeFont, default_font_file, emit_embedded_font, show_text_cid_hex
from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, IndirectObject,
                           NameObject, read_object)


class NumberFitError(ValueError):
    """A number would be clipped by the visible page."""


@lru_cache(maxsize=1)
def _face():
    raw = default_font_file().read_bytes()
    return TrueTypeFont(raw), raw


def valid(settings):
    if not isinstance(settings, dict) or settings.keys() - {
            "start", "total", "skip", "prefix", "size", "margin", "vertical", "horizontal"}:
        return False
    for key, low, high in (("start", 1, 999999), ("size", 6, 72), ("margin", 0, 720)):
        value = settings.get(key, low)
        if type(value) is not int or not low <= value <= high:
            return False
    prefix = settings.get("prefix", "")
    return (settings.get("vertical", "bottom") in ("top", "bottom")
            and settings.get("horizontal", "centre") in ("left", "centre", "right")
            and all(type(settings.get(key, False)) is bool for key in ("total", "skip"))
            and isinstance(prefix, str) and len(prefix) <= 80 and prefix.isprintable()
            and all(_face()[0].glyph_id(ord(c)) for c in prefix))


def number_pages(writer, pages, *, start=1, total=False, skip=False, prefix="", size=12,
                 margin=24, vertical="bottom", horizontal="centre"):
    pages = pages[int(skip):]
    if not pages:
        return

    class Objects:
        def add_object(self, body):
            return writer._add_object(read_object(BytesIO(body), writer)).idnum

    font, raw = _face()
    points = set(map(ord, prefix + "0123456789 /"))
    ids = emit_embedded_font(Objects(), font, raw, points)
    ref = IndirectObject(ids.type0, 0, writer)
    suffix = f" / {start + len(pages) - 1}" if total else ""

    def stream(data):
        obj = DecodedStreamObject()
        obj.set_data(data)
        return writer._add_object(obj)

    save = stream(b"q\n")
    for n, page_ref in enumerate(pages, start):
        page = page_ref.get_object()
        text = f"{prefix}{n}{suffix}"
        box, angle = page.cropbox, page.rotation % 360
        left, bottom, right, top = map(float, box)
        matrix = {0: (1, 0, 0, 1, left, bottom), 90: (0, 1, -1, 0, right, bottom),
                  180: (-1, 0, 0, -1, right, top), 270: (0, -1, 1, 0, left, top)}[angle]
        width, height = right - left, top - bottom
        if angle % 180:
            width, height = height, width
        em, inset = size / page.user_unit, margin / page.user_unit
        length = sum(round(font.advance_width(font.glyph_id(ord(c))) * 1000 / font.units_per_em)
                     for c in text) * em / 1000
        ascent = em * font.ascent / font.units_per_em
        descent = em * font.descent / font.units_per_em
        x = {"left": inset, "centre": (width - length) / 2, "right": width - inset - length}[horizontal]
        y = height - inset - ascent if vertical == "top" else inset - descent
        if x < 0 or x + length > width or y + descent < 0 or y + ascent > height:
            raise NumberFitError()

        resources = DictionaryObject(page.get("/Resources", DictionaryObject()).get_object())
        fonts = DictionaryObject(resources.get("/Font", DictionaryObject()).get_object())
        name = "/PageNumber"
        while name in fonts:
            name += "_"
        fonts[NameObject(name)] = ref
        resources[NameObject("/Font")] = fonts
        page[NameObject("/Resources")] = resources

        # Preserve shared streams and isolate transformations left by the original page.
        contents = ArrayObject([save])
        if "/Contents" in page:
            old = page.raw_get("/Contents")
            contents.extend(old.get_object() if isinstance(old.get_object(), ArrayObject) else [old])
        transform = " ".join(f"{v:.6f}" for v in matrix)
        ops = f"\nQ\nq {transform} cm BT {name} {em:.6f} Tf {x:.6f} {y:.6f} Td "
        contents.append(stream(ops.encode("ascii") + show_text_cid_hex(font, text) + b" ET Q\n"))
        page[NameObject("/Contents")] = contents
