"""v3.28.45: the manifest of an attached source is format 2; a pdfmd that reads up to 1 refuses it, this one reads 1 and 2.
v3.31.36: format 3 is written only for a source with folder layers (a plain one stays 2); this one reads up to 3."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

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

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_restore_uses_the_target_of_the_requested_root_link(self):
        root = self.root / "chosen"
        root.mkdir()
        out = self.root / "out"
        out.symlink_to(root, target_is_directory=True)
        self.assertEqual(self.restore({**self.manifest, "name": "COM10/doc.md"}, out.name), 0)
        self.assertTrue(out.is_symlink())
        self.assertIn("Text.", (root / "COM10" / "doc.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_restore_refuses_a_destination_link_outside_before_writing(self):
        outside = self.root / "outside"
        outside.mkdir()
        out = self.root / "out"
        out.mkdir()
        (out / "doc.md").symlink_to(outside / "doc.md")
        with self.assertRaisesRegex(SystemExit, r"doc\.md.*outside"):
            self.restore(self.manifest, "out")
        self.assertTrue((out / "doc.md").is_symlink())
        self.assertFalse((outside / "doc.md").exists())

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
