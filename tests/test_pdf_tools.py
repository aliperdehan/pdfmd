"""Exercise the whole-file PDF tools through the same API as Convert."""

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "lib")]
import isolation_support  # noqa: E402,F401
from pdfmd_serve import Core

QPDF = shutil.which("qpdf")


class Tools(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "Қағаз.pdf"
        shutil.copyfile(ROOT / "gui/web/fixtures/report.pdf", self.source)
        self.studio = Core(self.root)
        self.addCleanup(self.studio.close)

    def call(self, tool, **body):
        return self.studio.handle("POST", "/api/pdf-trays", {"tool": tool, **body})

    def save(self, tool, **body):
        status, answer = self.call(tool, source=body.pop("source", self.source.name), **body)
        self.assertEqual(status, 200, answer)
        return self.root / answer["outputs"][0]

    @unittest.skipUnless(QPDF and importlib.util.find_spec("pypdf"), "needs qpdf and pypdf")
    def test_flatten_retains_visible_ink_and_refuses_popup_text(self):
        from pypdf import PdfWriter, PdfReader
        from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, NameObject,
                                   RectangleObject, TextStringObject)
        writer = PdfWriter()
        page = writer.add_blank_page(300, 400)
        icon = DecodedStreamObject()
        icon.set_data(b"1 0 0 rg 0 0 20 20 re f")
        icon[NameObject("/Subtype")] = NameObject("/Form")
        icon[NameObject("/BBox")] = RectangleObject((0, 0, 20, 20))
        note = DictionaryObject({NameObject("/Subtype"): NameObject("/Stamp"),
                                 NameObject("/Rect"): RectangleObject((10, 10, 30, 30)),
                                 NameObject("/AP"): DictionaryObject({NameObject("/N"): writer._add_object(icon)})})
        page[NameObject("/Annots")] = ArrayObject([writer._add_object(note)])
        writer.write(self.source)
        result = PdfReader(self.save("flatten")).pages[0]
        self.assertFalse(result.get("/Annots"))
        self.assertIn(b" Do", result.get_contents().get_data())
        note[NameObject("/Contents")] = TextStringObject("Keep this comment")
        writer.write(self.source)
        status, answer = self.call("flatten", source=self.source.name)
        self.assertEqual((status, answer.get("code")), (400, "note_text"))

    def test_missing_program_and_closed_options(self):
        with patch("pdfmd_engines.tools.which", return_value=None):
            self.assertIs(self.call("available")[1].get("qpdf"), False)
            self.assertEqual(self.call("compress", source=self.source.name)[0], 501)
        for body in ({"tool": "--help"}, {"tool": "compress", "password": "unexpected"},
                     {"tool": "add", "password": "bad\nargument", "owner": "different"}):
            self.assertEqual(self.call(source=self.source.name, **body)[0], 400)

    @unittest.skipUnless(QPDF, "needs qpdf")
    def test_write_new_pdfs_and_repair_damaged_xref(self):
        original = self.source.read_bytes()
        for tool in ("compress", "linearize", "flatten"):
            output = self.save(tool)
            self.assertNotEqual(output, self.source)
            subprocess.run([QPDF, "--check", output], check=True, capture_output=True)
            if tool == "linearize":
                self.assertIn(b"/Linearized", output.read_bytes()[:1024])
        self.assertEqual(self.source.read_bytes(), original)
        self.source.write_bytes(original.rsplit(b"startxref", 1)[0] + b"startxref\n1\n%%EOF\n")
        subprocess.run([QPDF, "--check", self.save("repair")], check=True, capture_output=True)

    @unittest.skipUnless(QPDF, "needs qpdf")
    def test_owner_only_and_secrets_never_in_argv_or_response(self):
        user, owner = "тест-reader", "құпия-owner"
        with patch("subprocess.run", wraps=subprocess.run) as run:
            protected = self.save("add", password=user, owner=owner)
            self.assertIn(b"/Encrypt", protected.read_bytes())
            for tool, payload in [("remove", {"password": user}), ("remove", {"password": "wrong"}),
                                  ("compress", {})]:
                status, answer = self.call(tool, source=protected.name, **payload)
                self.assertEqual(status, 400, answer)
                self.assertNotIn(user, str(answer))
                self.assertNotIn(owner, str(answer))
            opened = self.save("remove", source=protected.name, password=owner)
            self.assertNotIn(b"/Encrypt", opened.read_bytes())
            for call in run.call_args_list:
                self.assertNotIn(user, str(call.args))
                self.assertNotIn(owner, str(call.args))
                self.assertNotIn("password", str(call.args))
