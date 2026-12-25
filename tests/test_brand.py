"""The logo files: what the README links to exists, and each drawing stands on its own."""
import re
import struct
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import isolation_support  # noqa: F401  (scratch folders for every test)

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "docs" / "brand"


class Brand(unittest.TestCase):
    def test_every_picture_the_readme_takes_from_the_repository_is_there(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        names = re.findall(r"raw\.githubusercontent\.com/[^/\s]+/pdfmd/main/([^\"\s)]+)", readme)
        self.assertTrue(names)
        for name in names:
            self.assertTrue((ROOT / name).is_file(), name)

    def test_a_drawing_needs_no_font_and_no_other_file(self):
        drawings = sorted(BRAND.glob("*.svg"))
        self.assertTrue(drawings)
        for path in drawings:
            text = path.read_text(encoding="utf-8")
            tags = {e.tag.rpartition("}")[2] for e in ET.fromstring(text).iter()}
            self.assertFalse(tags & {"text", "image", "use", "style", "script"}, path.name)
            named = set(re.findall(r"url\(#(\w+)\)", text))
            self.assertEqual(named - set(re.findall(r'\bid="(\w+)"', text)), set(), path.name)

    def test_the_small_sizes_stand_on_their_own_pixels(self):
        for name, side in (("mark-16", 16), ("mark-24", 24), ("mark-small", 32)):
            root = ET.fromstring((BRAND / f"{name}.svg").read_text(encoding="utf-8"))
            self.assertEqual(root.get("viewBox"), f"0 0 {side} {side}", name)

    def test_the_animation_goes_round_for_ever(self):
        data = (BRAND / "logo.gif").read_bytes()
        self.assertEqual((data[:6], struct.unpack("<HH", data[6:10])), (b"GIF89a", (256, 256)))
        at = data.index(b"NETSCAPE2.0")
        self.assertEqual(data[at + 11:at + 16], b"\x03\x01\x00\x00\x00")


if __name__ == "__main__":
    unittest.main()
