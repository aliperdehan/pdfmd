"""v3.28.45: the manifest of an attached source is format 2; a pdfmd that reads up to 1 refuses it, this one reads 1 and 2.
v3.31.36: format 3 is written only for a source with folder layers (a plain one stays 2); this one reads up to 3."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pdfmd  # noqa: E402
from env_support import can_symlink  # noqa: E402

try:
    import pypdf
except ImportError:                                      # pragma: no cover
    pypdf = None


@unittest.skipIf(pypdf is None, "needs pypdf")
class Format(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.md = self.root / "doc.md"
        self.md.write_text("---\ntitle: T\n---\n\nText.\n", encoding="utf-8")
        self.pdf = self.root / "doc.pdf"
        writer = pypdf.PdfWriter()
        writer.add_blank_page(width=100, height=100)
        with self.pdf.open("wb") as handle:
            writer.write(handle)
        with contextlib.redirect_stdout(io.StringIO()):
            self.attachments, _, self.manifest = pdfmd.source_attachments(self.md, self.pdf, [], [], [], None)

    def restore(self, manifest: dict, out: str) -> int:
        attachments = dict(self.attachments)
        attachments[pdfmd.ATTACH_MANIFEST] = json.dumps(manifest).encode("utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            return pdfmd.restore_attachments_in_place(self.pdf, attachments, self.root / out, False)

    def test_a_plain_manifest_is_format_2_and_this_pdfmd_reads_up_to_3(self):
        self.assertEqual((pdfmd.ATTACH_FORMAT, pdfmd.ATTACH_FORMAT_PLAIN), (3, 2))
        self.assertEqual(self.manifest["format"], 2)

    def test_format_1_2_and_3_all_restore(self):
        for number in (1, 2, 3):
            status = self.restore({**self.manifest, "format": number}, f"out{number}")
            self.assertEqual(status, 0)
            self.assertIn("Text.", (self.root / f"out{number}" / "doc.md").read_text(encoding="utf-8"))

    def test_restore_budget_counts_each_also_output_before_writing(self):
        data = b"x" * 383 + b"\n"
        block = pdfmd.render_embedded_file("data.txt", "data.txt", data)
        block = block.replace("path: data.txt\n", "path: data.txt\nalso: first.txt\nalso: second.txt\n")
        source = self.attachments[pdfmd.ATTACH_SOURCE].decode("utf-8") + "\n" + block
        self.attachments[pdfmd.ATTACH_SOURCE] = source.encode("utf-8")
        manifest = {**self.manifest, "sha256": pdfmd.sha256_text(source)}
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.001}), \
                mock.patch.object(pdfmd, "atomic_write_bytes", wraps=pdfmd.atomic_write_bytes) as write, \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(self.restore(manifest, "too-large"), 1)
            self.assertIn("bundle-max-mb", errors.getvalue())
            self.assertFalse((self.root / "too-large").exists())
            write.assert_not_called()
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.002}):
            self.assertEqual(self.restore(manifest, "fits"), 0)
        for name in ("data.txt", "first.txt", "second.txt"):
            self.assertEqual((self.root / "fits" / name).read_bytes(), data)

    def test_restore_budget_counts_the_source_with_attachment_bytes(self):
        payload = b"x" * 1048
        name = "data.bin"
        self.attachments[pdfmd.extra_key(name)] = payload
        manifest = {**self.manifest, "extras": [
            {"path": name, "size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()},
        ]}
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.001}), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(self.restore(manifest, "too-large"), 1)
            self.assertIn("restore exceeds bundle-max-mb", errors.getvalue())
            self.assertFalse((self.root / "too-large").exists())

    def test_pdf_budget_counts_decoded_attachments_before_layout(self):
        attachments = {**self.attachments, "unreferenced.bin": b"x" * 8192}
        pdfmd.write_pdf_attachments(self.pdf, attachments)
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.004}), \
                mock.patch("pdfmd_restore.layout_from_source", side_effect=AssertionError("entered restore scratch")), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(pdfmd.restore_from_pdf(self.pdf, self.root / "too-large"), 1)
            self.assertIn("restore exceeds bundle-max-mb", errors.getvalue())
        self.assertFalse((self.root / "too-large").exists())

    def test_pdf_budget_checks_reported_sizes_before_decoding(self):
        if not hasattr(pypdf.PdfReader, "attachment_list"):
            self.skipTest("needs pypdf's attachment list")
        pdfmd.write_pdf_attachments(self.pdf, {**self.attachments, "data.bin": b"x" * 8192})
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.004}), \
                mock.patch("pypdf.generic.EmbeddedFile.content", new_callable=mock.PropertyMock,
                           side_effect=AssertionError("decoded an attachment")), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(pdfmd.restore_from_pdf(self.pdf, self.root / "too-large"), 1)
            self.assertIn("restore exceeds bundle-max-mb", errors.getvalue())

    def test_chunk_padding_is_bounded_before_creating_scratch(self):
        chunk = self.manifest["chunks"][0]
        manifest = {**self.manifest, "chunks": [
            {**chunk, "lead": 10**30}, {**chunk, "path": "part.md", "lead": 0},
        ]}
        with mock.patch("pdfmd_restore.mkdtemp", side_effect=AssertionError("created restore scratch")), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(self.restore(manifest, "too-large"), 1)
            self.assertIn("restore exceeds bundle-max-mb", errors.getvalue())
        self.assertFalse((self.root / "too-large").exists())

    def test_malformed_pdf_picture_records_are_reported(self):
        for record in ([1], {"kind": "image"}, {"kind": "image", "sha256": "a", "width": "bad", "height": 1}):
            with self.subTest(record=record), contextlib.redirect_stderr(io.StringIO()) as errors, \
                    mock.patch("pdfmd_restore.extract_pdf_images", side_effect=AssertionError("read pictures")):
                manifest = {**self.manifest, "images": [{"path": "a.svg", "pdf": record}]}
                self.assertEqual(self.restore(manifest, "invalid"), 1)
                self.assertIn("invalid source manifest (invalid image pdf)", errors.getvalue())
                self.assertFalse((self.root / "invalid").exists())

    def test_a_picture_without_a_digest_does_not_trigger_pdf_extraction(self):
        record = {"kind": "image", "sha256": "", "width": -1, "height": -2}
        manifest = {**self.manifest, "images": [{"path": "a.svg", "pdf": record}]}
        with mock.patch("pdfmd_pdfimages.pdf_pictures") as pictures, \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(self.restore(manifest, "restored"), 0)
        pictures.assert_not_called()
        self.assertIn("a.svg: invalid PDF picture record", errors.getvalue())
        self.assertIn("Text.", (self.root / "restored" / "doc.md").read_text(encoding="utf-8"))

    def test_matching_pdf_picture_digest_still_restores_with_negative_width(self):
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

        samples = b"\xff\x00\x80"
        image = DecodedStreamObject()
        image.set_data(samples)
        image.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(1),
            NameObject("/Height"): NumberObject(1),
            NameObject("/BitsPerComponent"): NumberObject(8),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
        })
        writer = pypdf.PdfWriter()
        page = writer.add_blank_page(width=100, height=100)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): writer._add_object(image)}),
        })
        with self.pdf.open("wb") as handle:
            writer.write(handle)

        record = {"kind": "image", "sha256": hashlib.sha256(samples).hexdigest(), "width": -1, "height": 1}
        manifest = {**self.manifest, "images": [{"path": "picture.png", "pdf": record}]}
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(self.restore(manifest, "restored"), 0)
        self.assertIn("picture.png: invalid PDF picture record; will try the recorded digest", errors.getvalue())
        self.assertEqual((self.root / "restored" / "picture.png").read_bytes(),
                         pdfmd.encode_png(1, 1, 8, 2, samples))

    def test_embedded_binary_is_capped_before_scratch_and_restores_its_alias(self):
        payload = b"\xff\x00" * 256
        block = pdfmd.render_embedded_file("data.bin", "data.bin", payload)
        block = block.replace("path: data.bin\n", "path: data.bin\nalso: second.bin\n")
        source = self.attachments[pdfmd.ATTACH_SOURCE].decode("utf-8") + "\n" + block
        self.attachments[pdfmd.ATTACH_SOURCE] = source.encode("utf-8")
        manifest = {**self.manifest, "sha256": pdfmd.sha256_text(source)}
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.0004}), \
                mock.patch("pdfmd_restore.mkdtemp", side_effect=AssertionError("created restore scratch")), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(self.restore(manifest, "too-large"), 1)
            self.assertIn("restore exceeds bundle-max-mb", errors.getvalue())
        with mock.patch.object(pdfmd, "config_options", return_value={"bundle-max-mb": 0.004}):
            self.assertEqual(self.restore(manifest, "fits"), 0)
        for name in ("data.bin", "second.bin"):
            self.assertEqual((self.root / "fits" / name).read_bytes(), payload)

    def test_malformed_manifest_types_are_reported(self):
        for updates in ({"format": "3"}, {"source": []}, {"extras": ["a.txt"]}, {"layers": []}):
            with self.subTest(updates=updates), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(self.restore({**self.manifest, **updates}, "invalid"), 1)
                self.assertIn("invalid source manifest", errors.getvalue())
                self.assertFalse((self.root / "invalid").exists())

    def test_a_newer_format_is_refused_with_the_versions(self):
        with self.assertRaises(SystemExit) as raised:
            self.restore({**self.manifest, "format": 4, "pdfmd": "9.9.9"}, "out4")
        text = str(raised.exception)
        for word in ("newer pdfmd", "pdfmd 9.9.9", "format 4", f"reads up to {pdfmd.ATTACH_FORMAT}", "upgrade pdfmd"):
            self.assertIn(word, text)
        self.assertFalse((self.root / "out4").exists())

    def test_truthy_resource_data_must_be_a_mapping(self):
        source = self.attachments[pdfmd.ATTACH_SOURCE].decode("utf-8")
        source += "\n" + pdfmd.render_embedded_block("bibliography", "refs.bib", "@book{test, title={Example}}\n")
        self.attachments[pdfmd.ATTACH_SOURCE] = source.encode("utf-8")
        manifest = {**self.manifest, "sha256": pdfmd.sha256_text(source)}
        for i, invalid in enumerate((7, True, "refs.bib", ["refs.bib"])):
            with self.subTest(invalid=invalid), contextlib.redirect_stderr(io.StringIO()) as errors:
                out = f"out{i}"
                self.assertEqual(self.restore({**manifest, "resource_data": invalid}, out), 1)
                self.assertIn("resource_data must be a mapping", errors.getvalue())
                self.assertFalse((self.root / out).exists())

    def test_restore_refuses_windows_reserved_payload_names_on_every_host(self):
        data = b"Payload\n"
        digest = hashlib.sha256(data).hexdigest()
        for index, name in enumerate(("NUL.txt", "nested/con", "prn.md", "AuX.txt", "COM1.log", "com9",
                     "LPT1", "lpt9.txt", "NUL .txt", "COM\u00b9.txt", "note.txt:stream", "a:stream",
                     "dir./notes.txt", "notes.txt ", "note?.txt")):
            with self.subTest(name=name):
                entry = {"path": name, "size": len(data), "sha256": digest}
                self.attachments[pdfmd.extra_key(name)] = data
                manifest = {**self.manifest, "extras": [entry]}
                out = f"out{index}"
                with self.assertRaisesRegex(SystemExit, "Windows-reserved") as raised:
                    self.restore(manifest, out)
                self.assertIn(repr(name), str(raised.exception))
                self.assertFalse((self.root / out).exists())

    def test_restore_refuses_an_embedded_windows_device_name_in_scratch(self):
        source = self.attachments[pdfmd.ATTACH_SOURCE].decode("utf-8")
        source += "\n" + pdfmd.render_embedded_block("bibliography", "NUL.bib", "@book{test, title={Example}}\n")
        self.attachments[pdfmd.ATTACH_SOURCE] = source.encode("utf-8")
        manifest = {**self.manifest, "sha256": pdfmd.sha256_text(source), "resource_data": {"NUL.bib": True}}
        with self.assertRaisesRegex(SystemExit, r"NUL\.bib.*Windows-reserved"):
            self.restore(manifest, "out")
        self.assertFalse((self.root / "out").exists())

    def test_restore_accepts_com10(self):
        self.assertEqual(self.restore({**self.manifest, "name": "COM10/doc.md"}, "out"), 0)
        self.assertIn("Text.", (self.root / "out" / "COM10" / "doc.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_restore_refuses_linked_default_and_explicit_roots(self):
        for kind, attachments in (("source", self.attachments), ("hybrid", {"Original.odt": b"fixture"})):
            for explicit in (False, True):
                with self.subTest(kind=kind, explicit=explicit):
                    folder = self.root / f"{kind}-{explicit}"
                    outside = folder / "outside"
                    outside.mkdir(parents=True)
                    pdf = folder / "doc.pdf"
                    pdf.write_bytes(self.pdf.read_bytes())
                    pdfmd.write_pdf_attachments(pdf, attachments)
                    out = folder / "doc.restored"
                    out.symlink_to(outside, target_is_directory=True)
                    command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "--restore", str(pdf)]
                    if explicit:
                        command += ["-o", str(out)]
                    listing = subprocess.run([*command, "--list"], capture_output=True, encoding="utf-8")
                    self.assertEqual(listing.returncode, 0, listing.stderr)
                    commands = [command]
                    if kind == "source":
                        commands.append([*command[:2], *command[3:]])  # a PDF with source restores when given as input
                    for restore in commands:
                        restored = subprocess.run(restore, capture_output=True, encoding="utf-8")
                        self.assertNotEqual(restored.returncode, 0, restored.stdout)
                        self.assertRegex(restored.stderr, r"doc\.restored.*symbolic link.*-o")
                    self.assertTrue(out.is_symlink())
                    self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_restore_refuses_to_read_folder_settings_outside_the_destination(self):
        outside = self.root / "config.yaml"
        outside.write_text("options: {paper: letter}\n", encoding="utf-8")
        out = self.root / "out"
        settings = out / ".pdfmd" / "config.yaml"
        settings.parent.mkdir(parents=True)
        settings.symlink_to(outside)
        manifest = {**self.manifest, "format": 3, "layers": {"options": {"paper": "a4"}}}
        with mock.patch.object(pdfmd, "folder_file_data", wraps=pdfmd.folder_file_data) as read:
            with self.assertRaisesRegex(SystemExit, r"\.pdfmd/config\.yaml.*outside"):
                self.restore(manifest, out.name)
        read.assert_not_called()
        self.assertFalse((out / "doc.md").exists())

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_restore_refuses_a_destination_link_outside_before_writing(self):
        outside = self.root / "outside"
        outside.mkdir()
        out = self.root / "out"
        out.mkdir()
        link = out.resolve() / "doc.md"
        link.symlink_to(outside / "doc.md")
        resolve = type(link).resolve

        def legacy_resolve(path, *args, **kwargs):
            # Older Windows pathlib can stop at a dangling file link.
            if path == link:
                return link
            return resolve(path, *args, **kwargs)

        for legacy in (False, True):
            with self.subTest(legacy=legacy), mock.patch.object(type(link), "resolve", legacy_resolve if legacy else resolve):
                with self.assertRaisesRegex(SystemExit, r"doc\.md.*outside"):
                    self.restore(self.manifest, "out")
                self.assertTrue(link.is_symlink())
                self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_restore_refuses_a_destination_parent_link_outside(self):
        outside = self.root / "outside"
        outside.mkdir()
        out = self.root / "out"
        out.mkdir()
        (out / "nested").symlink_to(outside, target_is_directory=True)
        manifest = {**self.manifest, "name": "nested/doc.md"}
        with self.assertRaisesRegex(SystemExit, r"doc\.md.*outside"):
            self.restore(manifest, "out")
        self.assertFalse((outside / "doc.md").exists())


if __name__ == "__main__":
    unittest.main()
