"""The icons of Colophon's file list: one table (gui/web/fileicons.json) for the page and the Mac app."""
import json
import plistlib
import re
import shutil
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
WEB, MAC = ROOT / "gui" / "web", ROOT / "gui" / "mac"


def read(path):
    return path.read_text(encoding="utf-8")


class Table(unittest.TestCase):
    def setUp(self):
        self.table = json.loads(read(WEB / "fileicons.json"))
        self.types = self.table["types"]

    def test_every_drawing_is_plain_svg_without_a_colour(self):
        for name, one in self.types.items():
            for look in ("sign", "page"):
                with self.subTest(name=name, look=look):
                    for part in list(ET.fromstring(self.table["svg"].replace("%s", one[look])).iter())[1:]:
                        self.assertIn(part.tag.split("}")[1], ("g", "path", "rect", "circle"))
                        self.assertLessEqual({part.get("fill", "none"), part.get("stroke", "#000")}, {"none", "#000"})

    def test_an_ending_has_one_type_and_a_type_a_known_group(self):
        endings = [e for one in self.types.values() for e in one["endings"]]
        self.assertEqual(len(endings), len(set(endings)))
        self.assertEqual(endings, [e.lower() for e in endings])
        self.assertEqual({one["colour"] for one in self.types.values()}, {None, *self.table["colours"]})
        for pair in self.table["colours"].values():
            for colour in pair.values():
                self.assertRegex(colour, r"^#[0-9A-F]{6}$")

    def test_finder_and_the_list_know_the_same_types(self):
        entries = plistlib.loads((MAC / "Resources" / "Info.plist").read_bytes())["CFBundleDocumentTypes"]
        named = {one.get("CFBundleTypeIconFile") for one in entries} - {None}
        self.assertEqual(set(self.types) - named, {"mdz"})            # Colophon cannot open one yet
        self.assertEqual(named - set(self.types), set())

    def test_the_setting_and_the_colours_are_the_same_everywhere(self):
        words = '", "'.join(self.table["looks"])
        self.assertIn(f'key: "fileIcons", kind: "choice", choices: ["{words}"]', read(WEB / "js" / "api.js"))
        self.assertRegex(read(MAC / "Sources" / "Settings" / "Settings.swift"), r'key: "fileIcons".*\.options\(\["' + re.escape(words) + r'"\]\)')
        api, words_js, palette = read(WEB / "js" / "api.js"), read(WEB / "js" / "settings.js"), read(MAC / "Sources" / "Settings" / "Palette.swift")
        for key in self.table["colours"]:
            name = re.search(key + r': "([^"]+)"', words_js)[1]
            self.assertIn(f'("{key}", "{name}")', palette)
            self.assertIn(key + ': "', api)

    def test_the_page_carries_it(self):
        text = read(WEB / "fixtures" / "fixtures.js")
        self.assertEqual(json.loads(text[text.index("{"):text.rindex("}") + 1])["fileIcons"], self.table)      # else run gui/web/tools/sync_syntax_fixture.py
        self.assertIn('"fileicons.json"', re.search(r"(?m)^pdfmd_web = \[.*$", read(ROOT / "pyproject.toml"))[0])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_rules_of_the_page(self):
        script = r"""
        const root = process.argv[1]; require(root + "/js/fileicons.js"); const I = AppFileIcons, t = require(root + "/fileicons.json"), assert = require("assert");
        const name = f => Object.keys(t.types).find(k => t.types[k] === I.typeOf(t, f)) || null;
        for (const [file, type] of [["a.MD", "md"], ["r.20261226-184135.md.bak", "bak"], [".kit", "kit"], ["t.latex", "template"], ["p.ltx", "tex"], ["s.yml", "yaml"], ["x.htm", "html"], ["a.png", null], ["d.md/x", null], ["", null], ["md", null]]) assert.strictEqual(name(file), type, file);
        const of = (f, look) => I.icon(t, f, look);
        assert.strictEqual(of("a.md", "simple"), null); assert.strictEqual(of("a.png", "colour"), null); assert.strictEqual(I.icon(undefined, "a.md", "colour"), null);
        assert.strictEqual(of("a.md", "colour").colour, "fileText"); assert.strictEqual(of("a.md", "plain").colour, null); assert.strictEqual(of("a.md", "page").colour, null); assert.strictEqual(of("a.bak", "colour").colour, null);
        assert.strictEqual(of("a.md", "colour").mask, of("a.md", "plain").mask); assert.notStrictEqual(of("a.md", "page").mask, of("a.md", "plain").mask);
        const set = o => k => o[k] || "", key = "fileText", usual = [t.colours[key].light, t.colours[key].dark];
        assert.deepStrictEqual(I.colours(t, key, set({})), usual); assert.deepStrictEqual(I.colours(t, key, set({"color.fileText": "red;}"})), usual);
        assert.deepStrictEqual(I.colours(t, key, set({"color.fileText": "#102030"})), ["#102030", "#102030"]); assert.deepStrictEqual(I.colours(t, key, set({"color.fileText": "#102030, #405060"})), ["#102030", "#405060"]);
        assert.match(I.css(t, set({}), {fileText: ["#000001", "#000002"]}), /^:root \{ --fileText: #000001;.*\[data-look="dark"\] \{ --fileText: #000002;/);
        """
        done = subprocess.run(["node", "-e", script, str(WEB)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
