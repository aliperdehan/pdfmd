"""What Colophon tells macOS about the files it opens (gui/mac/Resources/Info.plist)."""
import plistlib
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "gui" / "mac" / "Resources"
OWN = "io.github.aliperdehan.pdfmd."
SYSTEM = {"md": "net.daringfireball.markdown", "txt": "public.plain-text", "csv": "public.comma-separated-values-text", "tsv": "public.tab-separated-values-text",
          "json": "public.json", "yaml": "public.yaml", "pdf": "com.adobe.pdf", "html": "public.html", "css": "public.css", "svg": "public.svg-image", "mdz": "org.mdzip.mdz"}


class FileTypes(unittest.TestCase):
    def setUp(self):
        self.plist = plistlib.loads((RESOURCES / "Info.plist").read_bytes())
        self.entries = self.plist["CFBundleDocumentTypes"]
        self.own = {ending: one["UTTypeIdentifier"] for one in self.plist["UTExportedTypeDeclarations"] for ending in one["UTTypeTagSpecification"]["public.filename-extension"]}

    def entry(self, ending):
        name = self.own.get(ending, SYSTEM.get(ending))
        return [one for one in self.entries if ending in one.get("CFBundleTypeExtensions", ()) or name in one.get("LSItemContentTypes", ())]

    def test_an_entry_names_types_or_endings_never_both(self):
        """macOS ignores the endings of an entry that has types: so .yaml, .csl, .qmd and .hst were not Colophon's until 0.5.108."""
        for one in self.entries:
            self.assertEqual(("LSItemContentTypes" in one) + ("CFBundleTypeExtensions" in one), 1, one["CFBundleTypeName"])

    def test_every_kind_has_one_entry_and_its_icon(self):
        for ending, icon in {"md": "md", "qmd": "qmd", "tex": "tex", "ltx": "tex", "sty": "sty", "cls": "cls", "css": "css", "typ": "typ", "bib": "bib", "csv": "csv", "tsv": "tsv", "json": "json",
                             "yaml": "yaml", "csl": "csl", "lua": "lua", "hst": "hst", "kit": "kit", "pdf": "pdf", "bak": "bak", "txt": "txt", "html": "html", "svg": "svg", "mdz": "mdz",
                             "latex": "template", "typst": "template", "html5": "template"}.items():
            with self.subTest(ending=ending):
                self.assertEqual([one.get("CFBundleTypeIconFile") for one in self.entry(ending)], [icon])
        for one in self.entries:
            if "CFBundleTypeIconFile" in one:
                self.assertEqual((RESOURCES / "filetypes" / (one["CFBundleTypeIconFile"] + ".icns")).read_bytes()[:4], b"icns")

    def test_only_our_own_types_are_taken(self):
        for one in self.entries:
            self.assertEqual(one["LSHandlerRank"], "Owner" if one.get("LSItemContentTypes", [""])[0].startswith(OWN) else "Alternate", one["CFBundleTypeName"])
        self.assertEqual((self.entry("kitz"), "kitz" in self.own), ([], False))         # Colophon cannot open one yet

    def test_the_version_is_filled_in_by_the_build(self):
        self.assertEqual({self.plist["CFBundleVersion"], self.plist["CFBundleShortVersionString"]}, {"@VERSION@"})
        self.assertIn("s/@VERSION@/$VERSION/", (ROOT / "gui" / "mac" / "build.sh").read_text(encoding="utf-8"))

    def test_every_icon_has_both_drawings(self):
        icons = {path.stem for path in (RESOURCES / "filetypes").glob("*.icns")}
        drawings = {path.stem for path in (RESOURCES / "filetypes" / "svg").glob("*.svg")}
        # a backup of every type has its drawings only: Finder reads the last ending alone, so their .icns wait for the thumbnail extension
        backups = {"bak-" + name for name in icons - {"bak"}}
        self.assertEqual(drawings, {name + size for name in icons | backups for size in ("", "-small")})
        named = set(re.findall(r"CFBundleTypeIconFile</key><string>([^<]+)", (RESOURCES / "Info.plist").read_text(encoding="utf-8")))
        self.assertEqual(icons - named, {"kitz-template", "kitz-engine", "kitz-code", "kitz-theme", "kitz-app"})

    def test_convert_with_colophon_service_is_declared(self):
        services = self.plist.get("NSServices", [])
        hit = next((item for item in services if item.get("NSMessage") == "convertWithColophon"), None)
        self.assertIsNotNone(hit, services)
        self.assertEqual(hit["NSMenuItem"]["default"], "Convert with Colophon")
        self.assertIn("public.file-url", hit["NSSendTypes"])
        for uti in (
            "net.daringfireball.markdown",
            "org.openxmlformats.wordprocessingml.document",
            "org.oasis-open.opendocument.text",
            "public.rtf",
            "org.mdzip.mdz",
            "com.adobe.pdf",
        ):
            self.assertIn(uti, hit["NSSendFileTypes"])


if __name__ == "__main__":
    unittest.main()
