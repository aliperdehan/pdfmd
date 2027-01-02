"""PDF trays: inspect the saved objects as well as the visible pages."""

import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

HAS_PYPDF = importlib.util.find_spec("pypdf") is not None
if HAS_PYPDF:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, StreamObject,
                               TextStringObject)


def document(*words):
    writer = PdfWriter()
    for word in words:
        page = writer.add_blank_page(300, 400)
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf ({word}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    return writer


def data(writer):
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@unittest.skipUnless(HAS_PYPDF, "needs pypdf")
class Trays(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a, self.b = self.root / "a.pdf", self.root / "b.pdf"
        self.a.write_bytes(data(document("first", "removed-statement", "last")))
        self.b.write_bytes(data(document("middle")))

    def test_numbers_reject_invalid_settings_before_save(self):
        from pdfmd_serve import Core
        studio = Core(self.root)
        self.addCleanup(studio.close)
        for bad in [None, {"start": True}, {"prefix": "a\nb"}, {"vertical": "centre"},
                    {"margin": -1}, {"size": 0}, {"total": 1}, {"prefix": "漢"}]:
            status, answer = studio.handle("POST", "/api/pdf-trays", {
                "trays": [[["a.pdf", 0, 0]]], "options": [{"numbers": bad}]})
            self.assertEqual((status, answer.get("code")), (400, "numbers"), bad)

    def test_numbers_too_large_for_crop_explain_how_to_fit(self):
        from pdfmd_serve import Core
        studio = Core(self.root)
        self.addCleanup(studio.close)
        status, answer = studio.handle("POST", "/api/pdf-trays", {
            "trays": [[["a.pdf", 0, 0]]], "save": True,
            "options": [{"numbers": {"size": 72, "prefix": "Very long prefix "}}]})
        self.assertEqual((status, answer.get("code")), (400, "number_fit"))
        self.assertEqual(set(self.root.glob("*.pdf")), {self.a, self.b})

    def test_numbers_follow_visible_crop_and_leave_repeated_cover_alone(self):
        from pdfmd_serve import Core
        writer = PdfWriter()
        page = writer.add_blank_page(300, 400)
        page.cropbox.lower_left = (20, 30)
        page.cropbox.upper_right = (280, 380)
        stream = DecodedStreamObject()
        stream.set_data(b"2 0 0 2 0 0 cm")
        page[NameObject("/Contents")] = writer._add_object(stream)
        self.a.write_bytes(data(writer))
        studio = Core(self.root)
        self.addCleanup(studio.close)
        options = dict(prefix="Қазақша бет ", start=7, total=True, skip=True,
                       vertical="bottom", horizontal="left", size=12, margin=15)
        status, answer = studio.handle("POST", "/api/pdf-trays", {
            "trays": [[["a.pdf", 0, n] for n in (0, 0, 90, 180, 270)]],
            "options": [{"numbers": options}], "save": True})
        self.assertEqual(status, 200, answer)
        pdf = PdfReader(self.root / answer["outputs"][0])
        self.assertEqual(pdf.pages[0].get_contents().get_data(), stream.get_data())
        fonts = set()
        for n, (page, expected) in enumerate(zip(pdf.pages[1:], [
                (1, 0, 0, 1, 20, 30), (0, 1, -1, 0, 280, 30),
                (-1, 0, 0, -1, 280, 380), (0, -1, 1, 0, 20, 380)])):
            self.assertEqual(page.extract_text().strip(), f"Қазақша бет {7+n} / 10")
            ops = page.get_contents().operations
            self.assertEqual([op for _, op in ops[:3]], [b"q", b"cm", b"Q"])
            self.assertEqual([tuple(args) for args, op in ops if op == b"cm"][-1], expected)
            x, y = next(args for args, op in ops if op == b"Td")
            self.assertEqual(x, 15)
            self.assertAlmostEqual(y, 17.83, delta=0.1)
            fonts.add(page["/Resources"]["/Font"].raw_get("/PageNumber").idnum)
        self.assertEqual(len(fonts), 1)

    def test_layers_wrap_existing_content_and_share_images(self):
        from pdfmd_serve import Core
        studio = Core(self.root)
        self.addCleanup(studio.close)
        def write(layer):
            return studio.handle("POST", "/api/pdf-trays", {"trays": [[["a.pdf", 0, 0], ["a.pdf", 1, 90]]],
                "options": [{"layers": layer}], "save": True})
        for invalid in [{"letter": [0, 1, "AAAA"]}, {"mark": [2, 2, "AAAA"]}, {"other": []}]:
            self.assertEqual(write(invalid)[0], 400)
        status, answer = write({"letter": [1, 1, "/wAA/w=="], "mark": [1, 1, "AAAAQA=="]})
        self.assertEqual(status, 200, answer)
        pdf = PdfReader(self.root / answer["outputs"][0])
        refs = []
        for page in pdf.pages:
            stream = page.get_contents().get_data()
            self.assertLess(stream.index(b"/Letter Do"), stream.index(b"BT"))
            self.assertGreater(stream.index(b"/Mark Do"), stream.index(b"ET"))
            images = page["/Resources"]["/XObject"]
            self.assertEqual(images["/Mark"]["/SMask"].get_data(), bytes([64]))
            refs.append(images.raw_get("/Letter").idnum)
        self.assertEqual(refs[0], refs[1])

    def test_same_size_refuses_misaligned_links(self):
        from pdfmd_trays import compose
        from pypdf.annotations import Link
        writer = document("linked", "end")
        writer.add_annotation(0, Link(rect=(0, 0, 20, 20), target_page_index=1))
        self.a.write_bytes(data(writer))
        with self.assertRaises(ValueError):
            compose([(self.a, 0, 0), (self.a, 1, 0)], geometry=[{"paper": "A4"}, {}])

    def test_same_size_leaves_the_other_page_with_the_same_text_alone(self):
        from pdfmd_trays import compose
        pdf = document("shared", "")
        pdf.pages[1][NameObject("/Contents")] = pdf.pages[0].raw_get("/Contents")
        self.a.write_bytes(data(pdf))
        pages = [(self.a, 0, 0), (self.a, 1, 0)]
        plain = [page.get_contents().get_data() for page in PdfReader(io.BytesIO(compose(pages))).pages]
        for geometry in ([{"paper": "A4"}, {}], [{}, {"paper": "A4"}], [{"paper": "A4"}, {"paper": "A4"}]):
            made = PdfReader(io.BytesIO(compose(pages, geometry=geometry))).pages
            for page, item, before in zip(made, geometry, plain):
                text = page.get_contents().get_data()
                self.assertEqual(text.count(b" cm"), len(item))
                self.assertEqual(text.count(b"(shared) Tj"), 1)
                if not item:
                    self.assertEqual(text, before)

    def test_crop_and_centre_rotated_sheet(self):
        from pdfmd_serve import Core
        studio = Core(self.root)
        self.addCleanup(studio.close)
        def render(geometry):
            return studio.handle("POST", "/api/pdf-trays", {"trays": [[["a.pdf", 0, 90]]],
                "options": [{"geometry": [geometry]}], "save": True})
        for bad in [{"crop": [0, 1, 1, 0]}, {"crop": [-1, 0, 1, 1]}, {"paper": "other"}, {"paper": []}]:
            self.assertEqual(render(bad)[0], 400)
        status, answer = render({"crop": [0.1, 0.25, 0.9, 1]})
        self.assertEqual(status, 200, answer)
        page = PdfReader(self.root / answer["outputs"][0]).pages[0]
        self.assertEqual(list(page.cropbox), [30, 0, 270, 300])
        status, answer = render({"paper": "Letter", "crop": [0.1, 0.25, 0.9, 1]})
        self.assertEqual(status, 200, answer)
        page = PdfReader(self.root / answer["outputs"][0]).pages[0]
        self.assertEqual(list(page.mediabox), [0, 0, 792, 612])
        self.assertEqual(page.rotation, 90)
        stream = page.get_contents().get_data()
        self.assertIn(b"first", stream)
        self.assertIn(b"re", stream)
        self.assertIn(b"cm", stream)

    def test_new_attachment_is_data_and_never_a_path(self):
        from pdfmd_serve import Core
        studio = Core(self.root)
        self.addCleanup(studio.close)
        def write(items):
            return studio.handle("POST", "/api/pdf-trays", {"trays": [[["a.pdf", 0, 0]]],
                "options": [{"attachments": items}], "save": True})
        for bad in [{"../a": "TQ=="}, {"x:y": ""}, {"a": "wrong"}, ["file"], {"": ""}]:
            self.assertEqual(write(bad)[0], 400)
        status, answer = write({"notes.txt": "TQ==", "empty.txt": ""})
        self.assertEqual(status, 200, answer)
        pdf = PdfReader(self.root / answer["outputs"][0])
        self.assertEqual(pdf.attachments["notes.txt"], [b"M"])
        self.assertEqual(pdf.attachments["empty.txt"], [b""])
        self.assertFalse((self.root / "notes.txt").exists())

    def test_labels_and_removing_document_details(self):
        from pdfmd_serve import Core
        source = document("front", "start", "end")
        source.add_metadata({"/Title": "Private", "/Author": "Someone", "/Creator": "Editor"})
        self.a.write_bytes(data(source))
        studio = Core(self.root)
        self.addCleanup(studio.close)
        body = {"trays": [[["a.pdf", i, 0] for i in range(3)]], "save": True}
        def write(options):
            return studio.handle("POST", "/api/pdf-trays", dict(body, options=[options]))
        for bad in [{"labels": ["i"]}, {"labels": [0, 1, 2]}, {"hide": "no"}, {"unexpected": True}]:
            self.assertEqual(write(bad)[0], 400)
        status, answer = write({"labels": ["i", "A-1", "A-2"], "hide": True})
        self.assertEqual(status, 200, answer)
        raw = (self.root / answer["outputs"][0]).read_bytes()
        reader = PdfReader(io.BytesIO(raw))
        self.assertEqual(reader.page_labels, ["i", "A-1", "A-2"])
        self.assertFalse(reader.metadata)
        for key in (b"Private", b"Someone", b"Editor"):
            self.assertNotIn(key, raw)

    def test_blank_between_pages_preserves_the_bookmark_target(self):
        from pdfmd_trays import compose
        writer = document("first", "last")
        writer.add_outline_item("End", 1)
        self.a.write_bytes(data(writer))
        raw = compose([(self.a, 0, 0), (self.a, {"blank": 0}, 90), (self.a, 1, 0)])
        pdf = PdfReader(io.BytesIO(raw))
        self.assertEqual(len(pdf.pages), 3)
        self.assertEqual(pdf.get_destination_page_number(pdf.outline[0]), 2)
        self.assertIn(b"first", pdf.pages[0].get_contents().get_data())
        self.assertIsNone(pdf.pages[1].get_contents())
        self.assertEqual(pdf.pages[1].rotation, 90)
        self.assertIn(b"last", pdf.pages[2].get_contents().get_data())

    def test_blank_uses_only_dimensions_and_rotation(self):
        from pdfmd_serve import Core
        source = document("private-text")
        source.pages[0].rotate(90)
        source.add_metadata({"/Title": "private-title"})
        source.add_attachment("source.txt", b"private-attachment")
        self.a.write_bytes(data(source))
        studio = Core(self.root)
        self.addCleanup(studio.close)
        def write(page):
            return studio.handle("POST", "/api/pdf-trays", {"trays": [[["a.pdf", page, 90]]], "save": True})
        for bad in [{"blank": -1}, {"blank": 1}, {"blank": True}, {"blank": 0, "file": "b"}]:
            self.assertEqual(write(bad)[0], 400)
        status, answer = write({"blank": 0})
        self.assertEqual(status, 200, answer)
        raw = (self.root / answer["outputs"][0]).read_bytes()
        self.assertNotIn(b"private", raw)
        pdf = PdfReader(io.BytesIO(raw))
        self.assertFalse(pdf.attachments)
        self.assertEqual(len(pdf.pages), 1)
        self.assertEqual(pdf.pages[0].rotation, 180)
        self.assertEqual(list(pdf.pages[0].mediabox), [0, 0, 300, 400])
        self.assertIsNone(pdf.pages[0].get_contents())

    def test_no_removed_text_even_in_unreachable_streams(self):
        from pdfmd_trays import compose
        original = self.a.read_bytes()
        result = compose([(self.a, 2, 90), (self.b, 0, 0), (self.a, 0, 0), (self.a, 2, -90)])
        reader = PdfReader(io.BytesIO(result))
        self.assertEqual([p.rotation % 360 for p in reader.pages], [90, 0, 0, 270])
        self.assertEqual([p.get_contents().get_data().split(b"(")[1].split(b")")[0] for p in reader.pages],
                         [b"last", b"middle", b"first", b"last"])
        self.assertNotIn(b"removed-statement", result)
        for number in reader.xref[0]:
            obj = reader.get_object(number)
            if isinstance(obj, StreamObject):
                self.assertNotIn(b"removed-statement", obj.get_data())
        self.assertEqual(self.a.read_bytes(), original)

    def test_links_labels_bookmarks_attachments_and_title(self):
        from pdfmd_trays import compose
        from pypdf.annotations import Link
        a, b = document("first", "last"), document("middle")
        a.add_annotation(0, Link(rect=(0, 0, 20, 20), target_page_index=1))
        a.add_metadata({"/Title": "Long", "/Author": "Club"})
        a.add_attachment("source.md", b"original")
        b.add_attachment("source.md", b"second")
        a.set_page_label(0, 1, style="/r")
        a.add_outline_item("Last", 1)
        a.add_outline_item("Start", 0)
        b.add_outline_item("Middle", 0)
        self.a.write_bytes(data(a))
        self.b.write_bytes(data(b))
        reader = PdfReader(io.BytesIO(compose([(self.a, 0, 0), (self.b, 0, 0), (self.a, 1, 0)])))
        self.assertEqual(reader.pages[0]["/Annots"][0].get_object()["/Dest"][0], reader.pages[2].indirect_reference)
        self.assertEqual(reader.page_labels, ["i", "1", "ii"])
        self.assertEqual([item.title for item in reader.outline], ["Start", "Middle", "Last"])
        self.assertEqual([reader.get_destination_page_number(item) for item in reader.outline], [0, 1, 2])
        self.assertEqual((reader.metadata.title, reader.metadata.author), ("Long", "Club"))
        self.assertCountEqual(reader.attachments["source.md"], [b"original", b"second"])

    def test_two_forms_keep_independent_values(self):
        from pdfmd_trays import compose
        from pypdf.generic import ArrayObject, DictionaryObject, NumberObject, TextStringObject
        for path, value in ((self.a, "one"), (self.b, "two")):
            w = document("form")
            field = DictionaryObject({
                NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
                NameObject("/FT"): NameObject("/Tx"), NameObject("/T"): TextStringObject("name"),
                NameObject("/Rect"): ArrayObject([NumberObject(n) for n in (10, 20, 80, 50)]),
                NameObject("/V"): TextStringObject(value), NameObject("/P"): w.pages[0].indirect_reference})
            fields = ArrayObject([w._add_object(field)])
            w.pages[0][NameObject("/Annots")] = fields
            w.root_object[NameObject("/AcroForm")] = DictionaryObject({NameObject("/Fields"): fields})
            path.write_bytes(data(w))
        reader = PdfReader(io.BytesIO(compose([(self.a, 0, 0), (self.b, 0, 0)])))
        self.assertCountEqual(reader.get_form_text_fields().values(), ["one", "two"])

    def test_warnings_before_save_and_unchanged_sources(self):
        from pdfmd_serve import Core
        from pypdf.generic import DictionaryObject
        w = document("signed")
        w.root_object[NameObject("/StructTreeRoot")] = DictionaryObject()
        w.root_object[NameObject("/Perms")] = DictionaryObject({NameObject("/DocMDP"): DictionaryObject()})
        original = data(w)
        self.a.write_bytes(original)
        core = Core(self.root)
        trays = [[["a.pdf", 0, 90], ["b.pdf", 0, 0]]]
        call = lambda **more: core.handle("POST", "/api/pdf-trays", {"trays": trays, **more})
        status, plan = call()
        self.assertEqual(status, 200, plan)
        self.assertEqual(set(plan["warnings"]), {"tags", "signature"})
        self.assertEqual(call(save=True)[0], 409)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["a.pdf", "b.pdf"])
        occupied = self.root / "a-2.pdf"
        occupied.write_bytes(b"mine")
        status, saved = call(save=True, checked=plan["checked"])
        self.assertEqual(status, 200, saved)
        self.assertEqual(saved["outputs"], ["a-3.pdf"])
        self.assertEqual(occupied.read_bytes(), b"mine")
        self.assertEqual(self.a.read_bytes(), original)
        self.assertEqual(len(PdfReader(self.root / "a-3.pdf").pages), 2)
        self.b.write_bytes(data(document("changed")))
        self.assertEqual(call(save=True, checked=plan["checked"])[0], 409)

    def test_split_and_invalid_trays(self):
        from pdfmd_serve import Core
        core = Core(self.root)
        def save(trays):
            return core.handle("POST", "/api/pdf-trays", {"trays": trays, "save": True})
        first = [["a.pdf", 0, 0]]
        for bad in ([], ["a.pdf", -1, 0], ["a.pdf", 3, 0], ["a.pdf", True, 90],
                    ["a.pdf", 0, 1], ["../elsewhere.pdf", 0, 0], ["a.pdf", 0], None):
            self.assertIn(save([first, [bad]])[0], (400, 403, 404))
        self.assertEqual(len(list(self.root.iterdir())), 2)
        status, saved = save([first, [["a.pdf", 2, 180]]])
        self.assertEqual(status, 200, saved)
        self.assertEqual(saved["outputs"], ["a-book-1.pdf", "a-book-2.pdf"])
        core.reader_file = "a.pdf"
        self.assertEqual(save([[["b.pdf", 0, 0]]])[0], 403)

    def test_link_to_taken_out_page_does_not_keep_it(self):
        from pypdf.annotations import Link
        from pdfmd_trays import compose
        w = document("first", "private-page")
        w.add_annotation(0, Link(rect=(0, 0, 10, 10), target_page_index=1))
        self.a.write_bytes(data(w))
        self.assertNotIn(b"private-page", compose([(self.a, 0, 0)]))

    def everything(self, pdf):
        """All that the file holds, whether or not a page shows it."""
        from pdfmd_trays import compose
        made = compose([(self.a, 0, 0)], sources={self.a: data(pdf)})
        reader = PdfReader(io.BytesIO(made))
        found = [made]
        for generation in reader.xref:
            for number in reader.xref[generation]:
                item = reader.get_object(number)
                found.append(repr(item).encode())
                if isinstance(item, StreamObject):
                    found.append(item.get_data())
        for number in reader.xref_objStm:
            found.append(repr(reader.get_object(number)).encode())
        return reader, b"\n".join(found)

    def test_nothing_on_a_kept_page_brings_back_a_removed_one(self):
        name, text = NameObject, TextStringObject
        box = ArrayObject([NumberObject(n) for n in (10, 10, 90, 40)])

        def go(pdf):
            return DictionaryObject({name("/S"): name("/GoTo"), name("/D"): ArrayObject([pdf.pages[1].indirect_reference, name("/Fit")])})

        def mark(pdf, page, subtype, **more):
            item = DictionaryObject({name("/Type"): name("/Annot"), name("/Subtype"): name(subtype), name("/Rect"): box})
            item.update({name("/" + key): value for key, value in more.items()})
            ref = pdf._add_object(item)
            pdf.pages[page].setdefault(name("/Annots"), ArrayObject()).append(ref)
            return ref

        def form(pdf, *fields, **more):
            pdf.root_object[name("/AcroForm")] = DictionaryObject({name("/Fields"): ArrayObject(fields), **{name("/" + key): value for key, value in more.items()}})

        def opened(pdf):
            pdf.pages[0][name("/AA")] = DictionaryObject({name("/O"): go(pdf)})

        def button(pdf):
            form(pdf, mark(pdf, 0, "/Widget", FT=name("/Btn"), T=text("next"), A=go(pdf)))

        def second_action(pdf):
            mark(pdf, 0, "/Link", A=DictionaryObject({name("/S"): name("/URI"), name("/URI"): text("https://example.org"), name("/Next"): go(pdf)}))

        def popup(pdf):
            note = pdf._add_object(DictionaryObject({name("/Type"): name("/Annot"), name("/Subtype"): name("/Popup"), name("/Rect"): box,
                                                     name("/P"): pdf.pages[1].indirect_reference}))
            mark(pdf, 0, "/Text", Contents=text("kept note"), Popup=note)

        def group(pdf):
            above = pdf._add_object(DictionaryObject({name("/T"): text("person"), name("/Kids"): ArrayObject()}))
            inner = pdf._add_object(DictionaryObject({name("/T"): text("bank"), name("/Parent"): above, name("/FT"): name("/Tx"),
                                                      name("/V"): text("hidden-statement"), name("/Kids"): ArrayObject()}))
            inner.get_object()["/Kids"].append(mark(pdf, 1, "/Widget", Parent=inner))
            above.get_object()["/Kids"].extend([mark(pdf, 0, "/Widget", Parent=above, T=text("name"), FT=name("/Tx"), V=text("kept value")), inner])
            form(pdf, above)

        def xml_form(pdf):
            form(pdf, mark(pdf, 0, "/Widget", FT=name("/Tx"), T=text("name"), V=text("kept value")), XFA=text("hidden-statement"))

        for case in (opened, button, second_action, popup, group, xml_form):
            with self.subTest(case.__name__):
                pdf = document("kept", "hidden-statement")
                case(pdf)
                self.assertIn(b"hidden-statement", data(pdf))
                made, found = self.everything(pdf)
                self.assertEqual(len(made.pages), 1)
                self.assertIn(b"kept", found)
                self.assertNotIn(b"hidden-statement", found)
                if case is group:
                    self.assertEqual({key: field.get("/V") for key, field in made.get_fields().items() if "/V" in field}, {"person.name": "kept value"})
                if case is popup:
                    self.assertEqual(made.pages[0]["/Annots"][0].get_object()["/Contents"], "kept note")

    def test_copies_share_what_they_show_and_nothing_else(self):
        from pdfmd_trays import compose
        pdf = document("often", "once")
        pdf.pages[0]["/Contents"].get_object().set_data(b"(often) Tj " + bytes(range(256)) * 400)
        self.a.write_bytes(data(pdf))
        one = compose([(self.a, 0, 0), (self.a, 1, 0)])
        pages = [(self.a, 0, 0), (self.a, 1, 0), (self.a, 0, 90), (self.a, 0, 0), (self.a, 0, 180)]
        made = compose(pages)
        self.assertLess(len(made), len(one) + 3000, "the page's text is there once")
        reader = PdfReader(io.BytesIO(made))
        self.assertEqual([page.rotation for page in reader.pages], [0, 0, 90, 0, 180])
        self.assertEqual(reader.root_object["/Pages"]["/Count"], 5)
        self.assertEqual([b"often" in page.get_contents().get_data() for page in reader.pages], [True, False, True, True, True])
        sized = PdfReader(io.BytesIO(compose(pages, geometry=[{"paper": "A4"}, {}, {}, {"crop": [0, 0, 0.5, 1]}, {"paper": "Letter"}]))).pages
        self.assertEqual([round(float(page.cropbox.width)) for page in sized], [595, 300, 300, 150, 612])
        self.assertEqual([page.get_contents().get_data().count(b" cm") for page in sized], [1, 0, 0, 0, 1])

    def test_hidden_layers_stay_hidden_and_others_stay_behind(self):
        from pdfmd_trays import compose
        name, text = NameObject, TextStringObject

        def layered(base=None):
            pdf = document("questions", "more", "other")
            layers = {word: pdf._add_object(DictionaryObject({name("/Type"): name("/OCG"), name("/Name"): text(word)})) for word in ("answers", "notes", "left-out")}
            for page, words in zip(pdf.pages, (("answers", "notes"), ("answers",), ("left-out",))):
                page[name("/Resources")] = DictionaryObject({name("/Properties"): DictionaryObject({name("/" + word): layers[word] for word in words})})
            shown = DictionaryObject({name("/Order"): ArrayObject([text("Lesson"), ArrayObject(layers.values())])})
            if base:
                shown.update({name("/BaseState"): name("/OFF"), name("/ON"): ArrayObject([layers["notes"]])})
            else:
                shown[name("/OFF")] = ArrayObject([layers["answers"], layers["left-out"]])
            shown[name("/AS")] = ArrayObject([DictionaryObject({name("/Event"): name("/Print"), name("/OCGs"): ArrayObject([layers["notes"]]),
                                                                name("/Category"): ArrayObject([name("/Print")])})])
            pdf.root_object[name("/OCProperties")] = DictionaryObject({name("/OCGs"): ArrayObject(layers.values()), name("/D"): shown})
            return pdf

        for base in (None, "off"):
            self.a.write_bytes(data(layered(base)))
            self.b.write_bytes(data(layered(base)))
            # the second page twice: its copy may have a layer of its own, which is then off as well
            made = compose([(self.a, 0, 0), (self.a, 1, 0), (self.a, 1, 0), (self.b, 0, 0)])
            self.assertNotIn(b"left-out", made)
            settings = PdfReader(io.BytesIO(made)).root_object["/OCProperties"]
            off = {ref.idnum for ref in settings["/D"]["/OFF"]}
            known = {ref.idnum for ref in settings["/OCGs"]}
            self.assertEqual({ref.get_object()["/Name"] for ref in settings["/D"]["/OFF"]}, {"answers"})
            for page in PdfReader(io.BytesIO(made)).pages:
                for word, ref in ((key, page["/Resources"]["/Properties"].raw_get(key)) for key in page["/Resources"]["/Properties"]):
                    self.assertIn(ref.idnum, known)
                    self.assertEqual(ref.idnum in off, word == "/answers")
            self.assertEqual(settings["/D"]["/Order"][0], "Lesson")
            self.assertEqual([ref.get_object()["/Name"] for ref in settings["/D"]["/AS"][0]["/OCGs"]], ["notes"])
        self.assertNotIn("/OCProperties", PdfReader(io.BytesIO(compose([(self.a, 0, 0)], sources={self.a: data(document("plain"))}))).root_object)

    def test_locked_and_unreadable_sources_are_refused(self):
        from pdfmd_serve import Core
        w = document("locked")
        w.encrypt("secret")
        core = Core(self.root)
        for content in (data(w), b""):
            self.a.write_bytes(content)
            status, _ = core.handle("POST", "/api/pdf-trays", {"trays": [[["a.pdf", 0, 0]]], "save": True})
            self.assertEqual(status, 400)
            self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_many_copies_and_a_larger_contribution(self):
        from pdfmd_trays import compose
        small, large = document("first"), document("one", "two", "three")
        small.add_metadata({"/Title": "Short"})
        large.add_metadata({"/Title": "Long"})
        self.a.write_bytes(data(small))
        self.b.write_bytes(data(large))
        reader = PdfReader(io.BytesIO(compose([(self.a, 0, 0), (self.b, 0, 0), (self.b, 0, 90)])))
        self.assertEqual(reader.metadata.title, "Long")

    def test_chapter_names_stay_in_a_fresh_folder(self):
        from pdfmd_serve import Core
        studio = Core(self.root)
        self.addCleanup(studio.close)
        call = lambda body: studio.handle("POST", "/api/pdf-trays", body)
        (self.root / "a").mkdir()
        body = {"trays": [[["a.pdf", i, 0]] for i in range(3)], "chapters": ["start", "../Lake / Two", "Map"]}
        status, plan = call(body)
        self.assertEqual(status, 200, plan)
        self.assertFalse((self.root / "a-2").exists())
        self.assertEqual(call(dict(body, save=True, checked=plan["checked"], chapters=["changed"] * 3))[0], 409)
        self.assertEqual(call(dict(body, chapters=["short"]))[0], 400)
        with mock.patch("pdfmd_serve.undo.has_bin", return_value=True):          # Undo is offered where there is a bin; Linux has none
            status, done = call(dict(body, save=True, checked=plan["checked"]))
        self.assertEqual(status, 200, done)
        self.assertEqual(done["outputs"], ["a-2/1-start.pdf", "a-2/2-lake-two.pdf", "a-2/3-map.pdf"])
        self.assertEqual(len(done["undo"]), 3)

    def test_a_full_disk_reports_what_was_already_saved(self):
        from unittest.mock import patch
        from pdfmd_serve import Core, trays
        original = trays.store

        def full(studio, folder, stem, content):
            if stem.endswith("-2"):
                raise OSError("disk full")
            return original(studio, folder, stem, content)

        with patch.object(trays, "store", full):
            status, answer = Core(self.root).handle("POST", "/api/pdf-trays", {
                "save": True, "trays": [[["a.pdf", 0, 0]], [["a.pdf", 2, 0]]]})
        self.assertGreaterEqual(status, 400)
        self.assertEqual(answer["outputs"], ["a-book-1.pdf"])
        self.assertTrue((self.root / "a-book-1.pdf").is_file())
