"""A template may already supply the link around an address from front matter."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]


class Addresses(unittest.TestCase):
    def test_only_a_whole_address_in_the_initial_mapping_changes(self):
        sys.path.insert(0, str(ROOT / "lib"))
        self.addCleanup(sys.path.pop, 0)
        from pdfmd_base.markdown import FRONT_MATTER_RE
        from pdfmd_flavours.addresses import plain_addresses

        before = """---
site: 'https://example.org/a' # a note
publisher: "http://example.org/"
portal: http://www.example.org/
account: https://user@WWW.example.org/
title: See https://example.org/
deliberate: <https://example.org/>
literal: |
  publisher: http://example.org/
---

publisher: https://example.org/
"""
        expected = (before
                    .replace("'https:", "'https&#58;")
                    .replace('"http:', '"http&#58;')
                    .replace("http://www.", "http&#58;//www&#46;")
                    .replace("https://user@WWW.", "https&#58;//user&#64;WWW&#46;"))
        self.assertEqual(plain_addresses(before, FRONT_MATTER_RE), expected)
        self.assertEqual(plain_addresses(expected, FRONT_MATTER_RE), expected)
        self.assertEqual(plain_addresses(before.replace("\n", "\r\n"), FRONT_MATTER_RE),
                         expected.replace("\n", "\r\n"))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_the_template_wraps_a_bare_publisher_once_and_body_links_remain(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            text = "---\npublisher: http://www.example.org/\nlabel: '[site](https://explicit.org/)'\n---\n\nhttps://body.org/\n"
            (root / "doc.md").write_text(text, encoding="utf8")
            for writer, ext, extra, template, body in [
                ("latex", "tex", [], r"\url{$publisher$}", r"\url{https://body.org/}"),
                ("html", "html", [], "$publisher$", 'href="https://body.org/"'),
                ("latex", "gfm.tex", ["--from", "gfm"], r"\url{$publisher$}", r"\url{https://body.org/}"),
            ]:
                with self.subTest(writer=writer, extra=extra):
                    (root / "layout.tpl").write_text(template + "\n$label$\n$body$\n", encoding="utf8")
                    out = "doc." + ext
                    run = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), "doc.md", "--to", writer,
                                          *extra, "--template=layout.tpl", "-o", out, "--no-stamp"],
                                         cwd=root, capture_output=True, stdin=subprocess.DEVNULL, timeout=90)
                    self.assertEqual(run.returncode, 0, run.stderr[-400:])
                    result = (root / out).read_text(encoding="utf8")
                    self.assertIn(body, result)
                    self.assertIn("https://explicit.org/", result)
                    self.assertEqual(result.splitlines()[0], template.replace("$publisher$", "http://www.example.org/"))
                    self.assertEqual((root / "doc.md").read_text(encoding="utf8"), text)
