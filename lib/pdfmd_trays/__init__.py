"""Make a fresh PDF from selected pages. Page indices start at zero."""

from __future__ import annotations

from collections import Counter
from io import BytesIO

from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject


def _outline(reader, entries, positions):
    """Keep children of a removed heading, promoting them to its level."""
    items = []
    current = None
    for entry in entries:
        if isinstance(entry, list):
            children = _outline(reader, entry, positions)
            if current is None:
                items.extend(children)
            else:
                current[2].extend(children)
            continue
        index = reader.get_destination_page_number(entry)
        current = None
        if index in positions:
            current = (positions[index], entry.title, [])
            items.append(current)
    return items


def _bookmarks(writer, entries, parent=None):
    for index, title, children in sorted(entries, key=lambda item: item[0]):
        node = writer.add_outline_item(title, index, parent=parent)
        _bookmarks(writer, children, node)


def _key(item):
    return getattr(item, "idnum", None), getattr(item, "generation", None)


def _forget(reader, keep):
    """Empty the pages left out, in memory only.

    A kept page can still lead to one of them: by the action of a button, by the popup of a note, by a form field on
    both. The writer copies whatever it can reach, so nothing may be left there to copy.
    """
    def annotations(page):
        found = page.get("/Annots")
        found = found.get_object() if found is not None else None
        return found if isinstance(found, ArrayObject) else []

    pages = list(reader.pages)
    shown = {_key(item) for n in keep for item in annotations(pages[n])}
    form = reader.root_object.get("/AcroForm")
    form = form.get_object() if form is not None else None
    if isinstance(form, DictionaryObject):
        form.pop("/XFA", None)         # the same form once more, with every value of it
    else:
        form = {}

    def drop(ref):
        """A field goes with the last of its boxes, and so does the group it was in."""
        field = ref.get_object()
        if not isinstance(field, DictionaryObject):
            return
        above = field.get("/Parent")
        field.clear()
        home = above.get_object() if above is not None else None
        kids = (home.get("/Kids") if isinstance(home, DictionaryObject) else form.get("/Fields"))
        kids = kids.get_object() if kids is not None else None
        if isinstance(kids, ArrayObject):
            kids[:] = [kid for kid in kids if _key(kid) != _key(ref)]
            if not kids and isinstance(home, DictionaryObject) and _key(above) != (None, None):
                drop(above)

    for n, page in enumerate(pages):
        if n in keep:
            continue
        for item in annotations(page):
            if _key(item) != (None, None) and _key(item) not in shown:
                drop(item)
        reader.get_object(page.indirect_reference).clear()


def _groups(page):
    """The layers that a page is drawn with, found through its resources, its pictures and its annotations."""
    found, seen = [], set()
    waiting = [page.raw_get(key) for key in ("/Resources", "/Annots") if key in page]
    while waiting:
        ref = waiting.pop()
        if _key(ref) != (None, None):
            if _key(ref) in seen:
                continue
            seen.add(_key(ref))
        item = ref.get_object() if ref is not None else None
        if isinstance(item, ArrayObject):
            waiting.extend(item)
        elif isinstance(item, DictionaryObject):
            if item.get("/Type") == "/OCG":
                found.append(ref)
            else:
                waiting.extend(item.raw_get(key) for key in item if key not in ("/Parent", "/P", "/Popup", "/IRT", "/A", "/AA", "/PA", "/Dest"))
    return found


def _keep_layers(writer, reader, numbers):
    """Layers switched off in a source stay off: without these settings every viewer shows them."""
    source = reader.root_object.get("/OCProperties")
    source = source.get_object() if source is not None else None
    if not isinstance(source, DictionaryObject):
        return
    used = {_key(ref): ref for n in numbers for ref in _groups(reader.pages[n])}
    first = source.get("/D")
    first = first.get_object() if first is not None else {}

    def only(items):
        """The same list with the layers that came along, in the numbering of the new file."""
        items = items.get_object() if items is not None else None
        kept, any_layer = ArrayObject(), False
        for item in items if isinstance(items, ArrayObject) else []:
            if _key(item) in used:
                kept.append(item.clone(writer))
                any_layer = True
            elif isinstance(item.get_object(), ArrayObject):
                inner = only(item)
                if inner:
                    kept.append(inner)
                    any_layer = True
            elif isinstance(item, TextStringObject):
                kept.append(TextStringObject(item))          # the heading of a group in the list
        return kept if any_layer else ArrayObject()

    if not used:
        return
    root = writer.root_object
    if "/OCProperties" not in root:
        root[NameObject("/OCProperties")] = DictionaryObject({NameObject("/OCGs"): ArrayObject(), NameObject("/D"): DictionaryObject()})
    new = root["/OCProperties"]
    new["/OCGs"].extend(ref.clone(writer) for ref in used.values())
    parts = {key: only(first.get(key)) for key in ("/OFF", "/Order", "/Locked", "/RBGroups")}
    if first.get("/BaseState") == "/OFF":
        shown = {_key(ref) for ref in first.get("/ON", ArrayObject()).get_object()}
        parts["/OFF"] = ArrayObject(ref.clone(writer) for key, ref in used.items() if key not in shown)
    parts["/AS"] = ArrayObject()                             # which of them only print, or only show on a screen
    for event in first.get("/AS", ArrayObject()).get_object():
        event = event.get_object()
        groups = only(event.get("/OCGs"))
        if groups and "/Event" in event and isinstance(event.get("/Category"), ArrayObject):
            parts["/AS"].append(DictionaryObject({NameObject("/Event"): NameObject(event["/Event"]), NameObject("/OCGs"): groups,
                                                  NameObject("/Category"): ArrayObject(NameObject(name) for name in event["/Category"])}))
    for key, items in parts.items():
        if items:
            new["/D"].setdefault(NameObject(key), ArrayObject()).extend(items)


def inspect(source):
    """Count pages and flag losses before a new file is made."""
    reader = PdfReader(source)
    if reader.is_encrypted:
        raise ValueError("A locked PDF cannot be rearranged.")
    root = reader.root_object
    warnings = set()
    if "/StructTreeRoot" in root or ("/MarkInfo" in root and root["/MarkInfo"].get("/Marked")):
        warnings.add("tags")
    if "/Perms" in root or any(field.get("/FT") == "/Sig" and "/V" in field for field in (reader.get_fields() or {}).values()):
        warnings.add("signature")
    return len(reader.pages), warnings


def compose(pages, sources=None, *, labels=None, hide=False, attachments=None, geometry=None, layers=None, numbers=None):
    """Return bytes without ever opening the input files for writing."""
    files, blanks = {}, {}
    for index, (path, number, turn) in enumerate(pages):
        blank = isinstance(number, dict) and number.keys() == {"blank"}
        if blank:
            number = number["blank"]
        if type(number) is not int or number < 0 or type(turn) is not int or turn % 90:
            raise ValueError("Expected a page and a turn in quarter circles.")
        if blank:
            blanks[index] = number
        else:
            files.setdefault(path, {}).setdefault(number, index)
    if not files and not blanks:
        raise ValueError("Choose at least one page.")
    def read(path):
        return PdfReader(BytesIO(sources[path]) if sources is not None else path)

    contributions = Counter(path for path, n, _ in pages if type(n) is int)
    primary = contributions.most_common(1)[0][0] if contributions else None
    writer = PdfWriter()
    refs, originals, bookmarks, fields, plain = {}, {}, [], set(), {}
    times = Counter((path, n) for path, n, _ in pages if type(n) is int)
    for part, (path, positions) in enumerate(files.items(), 1):
        reader = read(path)
        indices = sorted(positions)
        if indices[-1] >= len(reader.pages):
            raise ValueError("No such page.")
        labelled, headings, attached = reader.page_labels, _outline(reader, reader.outline, positions), reader.attachments
        _forget(reader, set(indices))
        names = set(reader.get_fields() or {})
        if names & fields:
            reader.add_form_topname(f"part{part}")
        fields.update(names)
        # Append just the selected pages in one pass per file so cross-page links survive.
        start = len(writer.pages)
        writer.append(reader, pages=indices, import_outline=False)
        _keep_layers(writer, reader, indices)
        for offset, n in enumerate(indices):
            page = writer.pages[start + offset]
            refs[path, n] = page.indirect_reference
            if times[path, n] > 1 and not page.get("/Annots"):
                plain[path, n] = {key: page.raw_get(key) for key in page if key not in ("/B", "/StructParents")}
        originals[path] = labelled
        bookmarks.extend(headings)
        for name, contents in attached.items():
            for data in contents if isinstance(contents, list) else [contents]:
                writer.add_attachment(name, data)
        if not hide and path == primary and reader.metadata:
            writer.add_metadata({k: v for k, v in reader.metadata.items() if k in ("/Title", "/Author", "/Subject", "/Keywords")})

    from .geometry import fit
    from .layers import paint, prepare
    artwork = prepare(writer, layers or {})
    order, templates = [], {}
    for index, (path, number, turn) in enumerate(pages):
        if index in blanks:
            # Read geometry only. Even an unreferenced source stream must stay out.
            if path not in templates:
                templates[path] = read(path)
            original = templates[path].pages[blanks[index]]
            box, unit = original.cropbox, original.user_unit
            empty = writer.add_blank_page(float(box.width) * unit, float(box.height) * unit)
            empty.rotate(original.rotation)
            ref = empty.indirect_reference
        elif files[path][number] == index:
            ref = refs[path, number]
        elif (path, number) in plain:
            # Only the page is new: its text, pictures and fonts are in the file once, however often it is used.
            copy = PageObject(writer)
            copy.update(plain[path, number])
            ref = writer._add_object(copy)
        else:
            # Links, notes and fields belong to one page, so a copy with any is read once more.
            again = read(path)
            _forget(again, {number})
            writer.append(again, pages=[number], import_outline=False)
            _keep_layers(writer, again, [number])
            ref = writer.pages[-1].indirect_reference
        if turn:
            ref.get_object().rotate(turn % 360)
        if geometry and geometry[index]:
            fit(ref.get_object(), geometry[index])
        if artwork:
            paint(ref.get_object(), artwork, index)
        order.append(ref)

    if numbers is not None:
        from .numbers import number_pages
        number_pages(writer, order, **numbers)

    # The writer appends to a flat page tree. Reorder its references without cloning the original page tree.
    tree = writer._pages.get_object()
    tree["/Kids"][:] = order
    tree[NameObject("/Count")] = NumberObject(len(order))
    writer.flattened_pages = None
    for index, (path, number, _) in enumerate(pages):
        label = str(index + 1) if index in blanks else originals[path][number]
        if labels and labels[index]:
            label = labels[index]
        writer.set_page_label(index, index, prefix=label)
    for name, content in (attachments or {}).items():
        writer.add_attachment(name, content)
    if hide:
        writer.metadata = None
    _bookmarks(writer, bookmarks)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()
