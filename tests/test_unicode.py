"""Script-aware font fallback (pdfmd_unicode): what the main font lacks, and the LaTeX it becomes.

No real fonts are needed: the tests write tiny sfnt files that carry just a name and a character
table, and name them after the families the registry looks for.
"""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# never read or write the real user's config and state while testing
import os as _os, tempfile as _tempfile  # noqa: E402
_os.environ["PDFMD_CONFIG"] = ""
_os.environ["XDG_CONFIG_HOME"] = _tempfile.mkdtemp(prefix="pdfmd-test-config-")

import pdfmd  # noqa: E402
import pdfmd_unicode as pu  # noqa: E402


def make_font(path: Path, family: str, ranges, style: str = "Regular", wide=()) -> Path:
    """A font file with nothing in it but a name and a `cmap` over the given (first, last) ranges."""
    segments = list(ranges) + [(0xFFFF, 0xFFFF)]
    count = len(segments)
    ends = b"".join(struct.pack(">H", last) for _first, last in segments)
    starts = b"".join(struct.pack(">H", first) for first, _last in segments)
    deltas = b"".join(struct.pack(">H", (1 - first) & 0xFFFF) if first != 0xFFFF else struct.pack(">H", 1)
                      for first, _last in segments)
    offsets = struct.pack(">H", 0) * count
    body = ends + b"\x00\x00" + starts + deltas + offsets
    format4 = struct.pack(">HHHHHHH", 4, 16 + len(body), 0, count * 2, 0, 0, 0) + body
    subtables = [(3, 1, format4)]
    if wide:
        groups = b"".join(struct.pack(">III", first, last, 1) for first, last in wide)
        format12 = struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(wide)) + groups
        subtables.append((3, 10, format12))
    head = struct.pack(">HH", 0, len(subtables))
    position = 4 + 8 * len(subtables)
    directory, data = b"", b""
    for platform, encoding, table in subtables:
        directory += struct.pack(">HHI", platform, encoding, position + len(data))
        data += table
    cmap = head + directory + data

    def record(name_id: int, text: str) -> tuple[bytes, bytes]:
        raw = text.encode("utf-16-be")
        return struct.pack(">6H", 3, 1, 0x409, name_id, len(raw), 0), raw

    entries = [record(1, family), record(2, style)]
    strings, offset, rows = b"", 0, b""
    for row, raw in entries:
        rows += row[:10] + struct.pack(">H", offset)
        strings += raw
        offset += len(raw)
    name = struct.pack(">HHH", 0, len(entries), 6 + 12 * len(entries)) + rows + strings
    tables = {b"cmap": cmap, b"name": name}
    header = struct.pack(">4sHHHH", b"\x00\x01\x00\x00", len(tables), 0, 0, 0)
    position = 12 + 16 * len(tables)
    blob = b""
    for tag, table in tables.items():
        header += struct.pack(">4sIII", tag, 0, position + len(blob), len(table))
        blob += table + b"\x00" * (-len(table) % 4)
    path.write_bytes(header + blob)
    return path


class ScriptTable(unittest.TestCase):
    def test_scripts(self):
        self.assertEqual(pu.script_of(ord("a")), "Latn")
        self.assertEqual(pu.script_of(ord("қ")), "Cyrl")
        self.assertEqual(pu.script_of(ord("ا")), "Arab")
        self.assertEqual(pu.script_of(ord("命")), "Hani")
        self.assertEqual(pu.script_of(ord("ῖ")), "Grek")
        self.assertEqual(pu.script_of(ord("։")), "Zyyy" if pu.script_of(ord("։")) == "Zyyy" else "Armn")
        self.assertEqual(pu.script_of(ord("1")), "Zyyy")
        self.assertEqual(pu.script_of(0x378), "Zzzz")  # unassigned

    def test_urdu_is_set_in_nastaliq_and_other_arabic_script_text_in_naskh(self):
        from pdfmd_unicode.scripts import chain_for

        self.assertEqual(chain_for(0x627, "Arab", "sc", "ur")[0], "Noto Nastaliq Urdu")
        self.assertEqual(chain_for(0x627, "Arab", "sc", "ur-PK")[0], "Noto Nastaliq Urdu")
        self.assertEqual(chain_for(0x627, "Arab", "sc", "ar")[0], "Amiri")
        self.assertEqual(chain_for(0x627, "Arab", "sc", None)[0], "Amiri")

    def test_han_language(self):
        self.assertEqual(pu.han_language("命運", None), "sc")
        self.assertEqual(pu.han_language("命運", "zh-TW"), "tc")
        self.assertEqual(pu.han_language("命運", "ja"), "ja")
        self.assertEqual(pu.han_language("運命の", None), "ja")  # kana in the text
        self.assertEqual(pu.han_language("운명 命", "kk"), "ko")  # hangul in the text

    def test_the_generated_table_is_well_formed(self):
        # (scripts/gen_unicode_scripts.py --check compares it with fontTools' copy of the data, whose
        # Unicode version differs between releases, so that is a development-time check, not a test)
        from pdfmd_unicode import _scripts

        last = -1
        for first, end, code in _scripts.RANGES:
            self.assertTrue(last < first <= end <= 0x10FFFF)
            self.assertTrue(0 <= code < len(_scripts.CODES))
            last = end


class FontFiles(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)

    def test_name_and_coverage_are_read(self):
        path = make_font(self.root / "a.ttf", "Test Serif", [(0x41, 0x5A), (0x600, 0x6FF)], wide=[(0x1F600, 0x1F64F)])
        [face] = pu.fonts.file_faces(path)
        self.assertEqual((face.family, face.style), ("Test Serif", "Regular"))
        covered = pu.coverage(str(path))
        self.assertIn(0x41, covered)
        self.assertIn(0x627, covered)
        self.assertIn(0x1F600, covered)
        self.assertNotIn(0x61, covered)

    def test_mixed_managed_fonts(self):
        import contextlib
        import io
        from unittest import mock

        variables = mock.patch.dict(_os.environ, XDG_DATA_HOME=str(self.root), LOCALAPPDATA=str(self.root))
        variables.start()
        self.addCleanup(variables.stop)
        old = pdfmd.fonts_directory()
        new = self.root / "new"
        for folder in (old, new):
            folder.mkdir(parents=True)
            make_font(folder / "both.ttf", "Shared", [(65, 90)])
        make_font(old / "extra.ttf", "Old", [(65, 90)])
        with mock.patch.object(pdfmd, "_MANAGED_INDEX", None), \
                mock.patch.dict(_os.environ, PDFMD_FONTS_DIR=str(new)), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(Path(pdfmd.managed_face("Shared").path), new / "both.ttf")
            self.assertEqual(Path(pdfmd.managed_face("Old").path), old / "extra.ttf")

    def test_the_regular_face_stands_for_a_family(self):
        make_font(self.root / "a-medium.ttf", "Family", [(0x41, 0x5A)], style="Medium")
        make_font(self.root / "b-regular.ttf", "Family", [(0x41, 0x5A)], style="Regular")
        make_font(self.root / "c-bold.ttf", "Family", [(0x41, 0x5A)], style="Bold")
        index = pu.FontIndex(self.root, use_system=False)
        self.assertEqual(index.regular("Family").style, "Regular")
        self.assertEqual(index.regular("family").path.endswith("b-regular.ttf"), True)
        self.assertEqual(set(index.styles(index.regular("Family"))), {"bold"})
        self.assertIsNone(index.regular("No Such Family"))

    def test_unreadable_files_cover_nothing(self):
        junk = self.root / "junk.ttf"
        junk.write_bytes(b"not a font")
        self.assertEqual(pu.fonts.file_faces(junk), [])
        self.assertEqual(pu.coverage(str(junk)), frozenset())
        self.assertEqual(pu.coverage(str(self.root / "missing.ttf")), frozenset())


class Planning(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        latin = [(0x20, 0x7E), (0xA0, 0x24F)]
        make_font(self.root / "main.ttf", "Main Test", latin + [(0x400, 0x4FF)])
        make_font(self.root / "amiri.ttf", "Amiri", [(0x600, 0x6FF), (0x20, 0x7E)])
        make_font(self.root / "dejavu.ttf", "DejaVu Sans", [(0x2000, 0x2BFF), (0x20, 0x4FF)])
        self.index = pu.FontIndex(self.root, use_system=False)

    def plan(self, text, main="Main Test", lang=None):
        return pu.plan_text(text, main, self.index, lang)

    def test_nothing_missing_is_an_empty_plan(self):
        plan = self.plan("plain text and қазақ")
        self.assertFalse(plan)
        self.assertEqual(plan.uncovered, {})

    def test_unknown_main_font_cannot_be_judged(self):
        self.assertIsNone(self.plan("text", main="No Such Font"))

    def test_arabic_gets_its_own_font_and_direction(self):
        plan = self.plan("word القدر word")
        self.assertEqual([choice.family for choice in plan.choices.values()], ["Amiri"])
        self.assertTrue(plan.choices["A"].rtl)
        header = plan.latex_header()
        self.assertIn("pdfmdfA", header)
        self.assertIn("Script=Arabic", header)
        self.assertIn("Path={", header)  # a font from pdfmd's own folder is loaded by file
        self.assertIn("\\pdfmdrunrtl", header)

    def test_shared_family_keeps_script_and_direction(self):
        make_font(self.root / "ascii.ttf", "ASCII Test", [(0x20, 0x7E)])
        make_font(self.root / "dejavu.ttf", "DejaVu Sans", [(0x20, 0x7E), (0x370, 0x3FF), (0x590, 0x5FF)])
        index = pu.FontIndex(self.root, use_system=False)
        plan = pu.plan_text("αβγ אב", "ASCII Test", index)
        greek = plan.choices[plan.candidates[ord("α")][0]]
        hebrew = plan.choices[plan.candidates[ord("א")][0]]
        self.assertEqual(greek.family, hebrew.family)
        self.assertNotEqual(greek.key, hebrew.key)
        self.assertFalse(greek.rtl)
        self.assertTrue(hebrew.rtl)
        self.assertIn("Script=Hebrew", plan.latex_header())
        code = pu.plan_text("אב", "ASCII Test", index)
        plan.add_code(code)
        self.assertTrue(plan.choices[plan.code_candidates[ord("א")][0]].rtl)

    def test_symbols_and_arabic_punctuation_follow_their_neighbours(self):
        plan = self.plan("القدر، والقضاء ✶")
        comma = ord("،")
        self.assertIn(comma, plan.common)
        self.assertEqual(plan.candidates[comma][0], plan.candidates[ord("ا")][0])

    def test_uncovered_characters_are_reported_not_dropped(self):
        plan = self.plan("a 命 b")
        self.assertEqual(list(plan.uncovered), [ord("命")])
        self.assertIn("U+547D", plan.describe_uncovered())
        self.assertFalse(plan)

    def test_main_font_follows_the_dominant_script(self):
        make_font(self.root / "weak.ttf", "STIX Two Text", [(0x20, 0x7E), (0x410, 0x44F)])
        make_font(self.root / "noto.ttf", "Noto Serif", [(0x20, 0x7E), (0x400, 0x4FF)])
        index = pu.FontIndex(self.root, use_system=False)
        text = "Қазақ тілі " * 20
        self.assertEqual(pu.choose_main_font(text, "STIX Two Text", index), "Noto Serif")
        self.assertEqual(pu.choose_main_font("plain english text", "STIX Two Text", index), "STIX Two Text")
        self.assertEqual(pu.choose_main_font(text, "Noto Serif", index), "Noto Serif")

    def test_lua_filter_wraps_runs(self):
        if not shutil.which("pandoc"):
            self.skipTest("Pandoc not installed")
        plan = self.plan("word القدر والقضاء word")
        filter_file = self.root / "fonts.lua"
        filter_file.write_text(plan.lua_filter(), encoding="utf-8")
        result = subprocess.run(["pandoc", "-f", "markdown", "-t", "latex", "--lua-filter", str(filter_file)],
                                input="Say *القدر والقضاء* now, (plain) و.\n", capture_output=True,
                                text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        # one run across the space, inside the emphasis; the plain parts are untouched
        self.assertIn("\\emph{\\pdfmdrunrtl{A}{القدر والقضاء}}", result.stdout)
        self.assertIn("(plain)", result.stdout)
        self.assertEqual(result.stdout.count("\\pdfmdrunrtl"), 2)
        for target, expected in (("typst", '#text(font: ("Amiri",))[القدر]'),
                                 ("html", "font-family: &#39;Amiri&#39;")):
            other = subprocess.run(["pandoc", "-f", "markdown", "-t", target, "--lua-filter", str(filter_file)],
                                   input="القدر\n", capture_output=True, text=True, encoding="utf-8")
            self.assertIn(expected, other.stdout, target)
        docx = subprocess.run(["pandoc", "-f", "markdown", "-t", "plain", "--lua-filter", str(filter_file)],
                              input="القدر\n", capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("Amiri", docx.stdout)  # formats with their own font fallback are left alone

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc not installed")
    def test_metadata_that_is_a_setting_is_not_wrapped(self):
        # a main font without Latin letters: its own name, in the front matter, has to reach \\setmainfont as it stands
        make_font(self.root / "only.ttf", "Arabic Only", [(0x20, 0x40), (0x600, 0x6FF)])
        make_font(self.root / "latin.ttf", "Noto Serif", [(0x20, 0x7E)])
        index = pu.FontIndex(self.root, use_system=False)
        text = ("---\ntitle: Title القدر\nlang: ar\nmainfont: Arabic Only\nmainfontoptions: [Scale=0.9]\n"
                "geometry: margin=2cm\nlinkcolor: blue\n---\n\nbody القدر\n")
        filter_file = self.root / "fonts.lua"
        filter_file.write_text(pu.plan_text(text, "Arabic Only", index).lua_filter(), encoding="utf-8")
        result = subprocess.run(["pandoc", "-f", "markdown", "-t", "latex", "-s", "--lua-filter", str(filter_file)],
                                input=text, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        written = " ".join(result.stdout.split())
        self.assertIn("\\setmainfont[Scale=0.9]{Arabic Only}", written)
        self.assertIn("margin=2cm", written)
        self.assertIn("\\title{\\pdfmdrun{A}{Title} القدر}", written)
        self.assertIn("\\pdfmdrun{A}{body} القدر", written)


class JoinedLetters(unittest.TestCase):
    """Scripts whose letters join or change places: LuaLaTeX shapes them only through HarfBuzz (SHAPED_SCRIPTS)."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        latin = [(0x20, 0x7E)]
        make_font(self.root / "main.ttf", "Main Test", latin)
        make_font(self.root / "bangla.ttf", "Noto Serif Bengali", latin + [(0x964, 0x965), (0x980, 0x9FF)])
        make_font(self.root / "amiri.ttf", "Amiri", latin + [(0x600, 0x6FF)])
        make_font(self.root / "broad.ttf", "DejaVu Sans", latin + [(0x900, 0x97F), (0x980, 0x9FF), (0x4E00, 0x4E10)])
        self.index = pu.FontIndex(self.root, use_system=False)

    def test_the_fallback_of_such_a_script_asks_for_harfbuzz_where_the_engine_has_it(self):
        header = pu.plan_text("শিক্ষা القدر", "Main Test", self.index).latex_header()
        self.assertRegex(header, r"\\pdfmd@shapedfont\{\\pdfmdf[AB]\}\{Script=Bengali,[^\n]*\}\{bangla\.ttf\}")
        self.assertRegex(header, r"\\newfontfamily\\pdfmdf[AB]\[Script=Arabic,")         # right as it is: left alone
        self.assertEqual(header.count("Renderer=HarfBuzz"), 1)                          # in the macro only ...
        self.assertIn("\\ifnum\\pdfmd@shaper=1 \\newfontfamily#1[Renderer=HarfBuzz,#2]{#3}", header)
        before = header[:header.index("\\directlua{tex.sprint")]
        self.assertIn("\\newcommand{\\pdfmd@shaper}{0}\n\\ifdefined\\directlua", before)  # ... and never in XeTeX

    def test_a_document_without_such_a_script_gets_the_header_it_always_had(self):
        self.assertNotIn("shaper", pu.plan_text("القدر", "Main Test", self.index).latex_header())

    def test_fontspec_has_a_name_for_every_such_script(self):
        self.assertLessEqual(pu.SHAPED_SCRIPTS, set(pu.FONTSPEC_SCRIPTS))

    def test_the_script_a_font_has_to_shape(self):
        shaped = lambda text, family: pu.shaped_script(text, family, self.index)        # noqa: E731
        self.assertEqual(shaped("word শিক্ষা", "Noto Serif Bengali"), "Beng")
        self.assertEqual(shaped("শি हिन्दी", "DejaVu Sans"), "Deva")                       # the one it draws most of
        self.assertEqual(shaped("শি हिन्दी", "Noto Serif Bengali"), "Beng")
        self.assertIsNone(shaped("word শিক্ষা", "Main Test"))                             # the fallback's work
        self.assertIsNone(shaped("word القدر", "Amiri"))
        self.assertEqual(shaped("a শিক্ষা ভাষা", "Mine.ttf"), "Beng")                       # not installed: a Bangla text
        self.assertIsNone(shaped("An English text with one শি", "Mine.ttf"))

    def options(self, front, engine="lualatex", variables=(), main=None, text="শিক্ষা"):
        from unittest import mock
        doc = self.root / "doc.md"
        doc.write_text(f"---\n{front}\n---\n\n{text}\n", encoding="utf-8")
        with mock.patch.object(pdfmd, "font_index", lambda: self.index):
            return pdfmd.shaping_args([doc], [], list(variables), main, engine)[1::2]

    def test_a_document_s_own_font_gets_the_option_too(self):
        plain = ["Renderer=HarfBuzz", "Script=Bengali"]
        bangla = "font: Noto Serif Bengali"
        for kind in ("main", "sans", "mono"):
            self.assertEqual(self.options(kind + bangla), [f"{kind}fontoptions={option}" for option in plain])
        main = [f"mainfontoptions={option}" for option in plain]
        self.assertEqual(self.options("title: x", main="Noto Serif Bengali"), main)     # -f
        self.assertEqual(self.options("title: x", variables=["mainfont=Noto Serif Bengali"]), main)
        self.assertEqual(self.options("main" + bangla, engine=None), main)              # a .tex file that any engine builds

    def test_what_the_document_says_about_its_font_stays(self):
        bangla = "mainfont: Noto Serif Bengali\nmainfontoptions: "
        ours = ["mainfontoptions=Renderer=HarfBuzz", "mainfontoptions=Script=Bengali"]
        self.assertEqual(self.options(bangla + "Scale=0.9"), ["mainfontoptions=Scale=0.9", *ours])
        self.assertEqual(self.options(bangla + "[Scale=0.9, Color=red]"),
                         ["mainfontoptions=Scale=0.9", "mainfontoptions=Color=red", *ours])
        self.assertEqual(self.options(bangla + "Renderer=Node"), [])
        self.assertEqual(self.options(bangla + "Script=Default"), ["mainfontoptions=Script=Default", ours[0]])
        self.assertEqual(self.options(bangla + "Scale=0.9", variables=["mainfontoptions=Scale=2"]), ours)   # -V hides it anyway

    def test_no_option_where_none_is_needed(self):
        self.assertEqual(self.options("mainfont: Noto Serif Bengali", engine="xelatex"), [])
        self.assertEqual(self.options("mainfont: Noto Serif Bengali", engine="tectonic"), [])
        self.assertEqual(self.options("mainfont: Main Test"), [])
        self.assertEqual(self.options("mainfont: Amiri", text="القدر"), [])
        self.assertEqual(self.options("title: x"), [])

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("lualatex"), "Pandoc or LuaLaTeX not installed")
    def test_the_letters_are_joined_in_the_pdf(self):
        """ক্ষ is three characters and one glyph: the page sets a single one, and the PDF says that these three are what it stands for."""
        family = next((name for name in ("Noto Serif Bengali", "Noto Sans Bengali", "Kohinoor Bangla")
                       if pdfmd.font_index().regular(name)), None)
        latin = next((name for name in ("DejaVu Serif", "Noto Serif", "Times New Roman") if pdfmd.font_index().regular(name)), None)
        if family is None or latin is None:
            self.skipTest("no Bangla font installed")
        plain = "\\pdfvariable compresslevel=0 \\pdfvariable objcompresslevel=0"
        for name, main in (("fallback", latin), ("main", family)):
            with self.subTest(name):
                doc = self.root / f"{name}.md"
                doc.write_text(f"---\nmainfont: {main}\npagestyle: empty\nheader-includes: '{plain}'\n---\n\nক্ষ\n",
                               encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "pdfmd.py"), str(doc), "-e", "lualatex", "--no-shrink", "-o",
                                       str(doc.with_suffix(".pdf"))], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                data = doc.with_suffix(".pdf").read_bytes()
                lines = re.findall(rb"\[((?:<[0-9A-Fa-f]+>|[-\d.\s])+)\]\s*TJ|(<[0-9A-Fa-f]+>)\s*Tj", data)
                glyphs = [code[at:at + 4] for line in lines for code in re.findall(rb"<([0-9A-Fa-f]+)>", b"".join(line)) for at in range(0, len(code), 4)]
                self.assertEqual(len(glyphs), 1, (glyphs, sorted(set(re.findall(rb"/BaseFont /\S+", data)))))
                self.assertRegex(data.upper(), rb"<(?:FEFF)?099509CD09B7>")          # in the font's own list of its letters, or beside them on the page


class Emoji(unittest.TestCase):
    def test_emoji_are_not_script_fallback_material(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)] + [(0x2764, 0x2764)])
            index = pu.FontIndex(root, use_system=False)
            plan = pu.plan_text("rocket \U0001F680 flag \U0001F1F0\U0001F1FF heart \u2764\uFE0F", "Main Test", index)
            self.assertIn(0x1F680, plan.emoji)
            self.assertIn(0x1F1F0, plan.emoji)
            self.assertNotIn(0x2764, plan.emoji)  # the main font has it
            self.assertEqual(plan.uncovered, {})
            self.assertFalse(plan)

    def test_keycap_sequences_reach_picture_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)])
            index = pu.FontIndex(root, use_system=False)
            plan = pu.plan_text("1️⃣ #⃣", "Main Test", index)
            self.assertIn(0x20E3, plan.emoji)
            self.assertNotIn(0x20E3, plan.uncovered)
            from pdfmd_unicode import colorfont
            font = make_color_font(root / "emoji.ttf", {1: ColourEmoji.ROCKET})
            from unittest.mock import patch
            with patch.object(colorfont.ColorFont, "png", return_value=ColourEmoji.ROCKET):
                pictures = colorfont.write_pictures("1️⃣ #⃣", plan.emoji, str(font), root / "out")
            self.assertEqual(set(pictures), {"1️⃣", "#⃣"})

    def test_text_symbols_without_a_variation_selector_are_not_emoji(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)])
            plan = pu.plan_text("a \u2764 b \u2764\uFE0F c", "Main Test", pu.FontIndex(root, use_system=False))
            self.assertIn(0x2764, plan.emoji)  # one of them asked for the picture


class Installer(unittest.TestCase):
    def setUp(self):
        from pdfmd_unicode import install

        self.install = install
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        self.blob = b"font bytes"
        self.archive = self._zip({"pkg/ttf/Alpha-Regular.ttf": b"zip font bytes"})
        import hashlib

        sha1 = hashlib.sha1(b"blob %d\0" % len(self.blob) + self.blob).hexdigest()
        self.packages = {
            "alpha": {"title": "Alpha", "scripts": ("Latn",), "license": "OFL-1.1", "homepage": "https://x", "size": 10,
                      "files": ({"url": "https://example.invalid/A.ttf", "name": "A.ttf", "size": 10, "git_sha1": sha1},)},
            "beta": {"title": "Beta", "scripts": ("Arab",), "license": "OFL-1.1", "homepage": "https://x", "size": 14,
                     "files": ({"zip": "https://example.invalid/b.zip", "zip_sha256": hashlib.sha256(self.archive).hexdigest(),
                                "member": "pkg/ttf/Alpha-Regular.ttf", "name": "B.ttf", "size": 14},)},
        }
        self._real = install.PACKAGES
        install.PACKAGES = self.packages
        self.addCleanup(lambda: setattr(install, "PACKAGES", self._real))
        self.served = {"https://example.invalid/A.ttf": self.blob, "https://example.invalid/b.zip": self.archive}

    @staticmethod
    def _zip(members: dict) -> bytes:
        import io
        import zipfile

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            for name, data in members.items():
                bundle.writestr(name, data)
        return buffer.getvalue()

    def opener(self, request, timeout=None):
        import io

        return io.BytesIO(self.served[request.full_url])

    def test_names_groups_and_aliases(self):
        self.assertEqual(self._real is not None and self.install.resolve(["alpha", "alpha"]), ["alpha"])
        with self.assertRaises(self.install.UnknownPackage):
            self.install.resolve(["nonsense"])

    def test_install_checks_pins_and_lists_the_result(self):
        failed = self.install.install(["alpha", "beta"], self.root, log=lambda line: None, opener=self.opener)
        self.assertEqual(failed, [])
        self.assertEqual((self.root / "alpha" / "A.ttf").read_bytes(), self.blob)
        self.assertEqual((self.root / "beta" / "B.ttf").read_bytes(), b"zip font bytes")
        self.assertIn("Licence: OFL-1.1", (self.root / "alpha" / "LICENSE-pdfmd.txt").read_text(encoding="utf-8"))
        self.assertEqual(sorted(self.install.installed(self.root)), ["alpha", "beta"])
        self.install.uninstall(["alpha"], self.root, log=lambda line: None)
        self.assertEqual(sorted(self.install.installed(self.root)), ["beta"])
        self.assertFalse((self.root / "alpha").exists())

    def test_an_overlapping_failed_refresh_leaves_another_install_intact(self):
        from unittest import mock

        target = self.root / "alpha"
        target.mkdir()
        (target / "A.ttf").write_bytes(b"previous font")
        replace = Path.replace

        def overlap(path, destination):
            if destination == target:
                with mock.patch.object(self.install, "_file_bytes", side_effect=OSError("interrupted download")):
                    self.assertFalse(pdfmd.install_extra("fonts:alpha"))
            return replace(path, destination)

        with mock.patch.object(pdfmd, "fonts_directory", return_value=self.root), \
                mock.patch.object(pdfmd, "reset_font_caches"), \
                mock.patch.object(self.install, "_file_bytes", return_value=self.blob), \
                mock.patch.object(Path, "replace", overlap), \
                mock.patch.object(sys, "argv", ["pdfmd", "--install", "fonts:alpha"]):
            with self.assertRaises(SystemExit) as done:
                pdfmd.run_main()
        self.assertEqual(done.exception.code, 0)
        self.assertEqual((target / "A.ttf").read_bytes(), self.blob)
        self.assertIn("alpha", self.install.installed(self.root))

    def test_a_download_that_does_not_match_its_pin_is_refused(self):
        self.served["https://example.invalid/A.ttf"] = b"tampered"
        messages: list[str] = []
        failed = self.install.install(["alpha"], self.root, log=messages.append, opener=self.opener)
        self.assertEqual(failed, ["alpha"])
        self.assertFalse((self.root / "alpha").exists())
        self.assertEqual(list(self.root.glob(".alpha*")), [])
        self.assertTrue(any("mismatch" in message for message in messages))

    def test_overlapping_installs_keep_both_manifest_entries(self):
        from unittest import mock

        def download(item, archives, opener, log, retries, unverified=False):
            if item["name"] == "A.ttf":
                self.assertTrue(pdfmd.install_extra("fonts:beta"))
            return self.blob

        with mock.patch.object(pdfmd, "fonts_directory", return_value=self.root), \
                mock.patch.object(pdfmd, "reset_font_caches"), \
                mock.patch.object(self.install, "_file_bytes", side_effect=download):
            self.assertTrue(pdfmd.install_extra("fonts:alpha"))
        self.assertEqual(sorted(self.install.installed(self.root)), ["alpha", "beta"])

    def test_hints_name_the_package_that_has_the_script(self):
        real = self.install.PACKAGES
        self.install.PACKAGES = self._real
        try:
            self.assertEqual(self.install.packages_for([ord("ا")]), ["arabic"])
            self.assertEqual(self.install.packages_for([ord("命")]), ["cjk-sc"])
            self.assertEqual(self.install.packages_for([ord("命")], "ja"), ["cjk-jp"])
            self.assertEqual(self.install.packages_for([0x1F680]), ["emoji"])
        finally:
            self.install.PACKAGES = real

    def test_groups_cover_the_catalog_without_overlap(self):
        groups = self.install.GROUPS
        self.assertTrue(groups["cjk-sans"])
        every = set(self._real)
        self.assertEqual(set(groups["all"]), every)
        parts = [set(groups[name]) for name in ("core", "scripts", "cjk", "cjk-sans")]
        self.assertFalse(set.intersection(parts[0], parts[1], parts[2], parts[3]))
        self.assertEqual(set.union(*parts) | {"emoji", "dejavu"}, every)

    def test_the_real_catalog_is_well_formed(self):
        for key, package in self._real.items():
            self.assertTrue(package["files"], key)
            for item in package["files"]:
                self.assertTrue(("url" in item and "git_sha1" in item) or ("zip" in item and "zip_sha256" in item), key)
                self.assertTrue(item["url" if "url" in item else "zip"].startswith("https://"), key)


class TypstDefault(unittest.TestCase):
    def setUp(self):
        pdfmd.reset_font_caches()
        self.addCleanup(pdfmd.reset_font_caches)

    def choose(self, options=(), explicit=None):
        from pdfmd_unicode.fonts_choice import typst_families
        families = typst_families(options, Path.cwd()) if not explicit else None
        return pdfmd.mainfont_choice([Path("doc.md")], [], [], explicit, False, True, ["unicode"],
                                     typst_fonts=families)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("typst"), "needs Pandoc and Typst")
    def test_unavailable_preferred_font_is_a_note_under_strict(self):
        import json
        env = {**_os.environ, "TYPST_IGNORE_SYSTEM_FONTS": "true", "TYPST_IGNORE_EMBEDDED_FONTS": "false"}
        env.pop("TYPST_FONT_PATHS", None)
        listed = subprocess.run(["typst", "fonts"], env=env, capture_output=True, encoding="utf-8")
        if listed.returncode or "STIX Two Text" in listed.stdout.splitlines():
            self.skipTest("this Typst cannot isolate the bundled fonts")
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "doc.md").write_text("Short text.\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), "doc.md", "-e", "typst",
                                   "--strict", "--json", "--no-backup", "--no-stamp"],
                                  cwd=folder, env=env, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            record = json.loads(done.stdout)
            self.assertEqual([item["id"] for item in record["notes"]].count("typst-font-fallback"), 1)
            self.assertIn({"name": "mainfont", "value": "Libertinus Serif"}, record["defaults"])

    def test_typst_sees_preferred_family_even_if_the_system_probe_does_not(self):
        from unittest import mock
        answer = subprocess.CompletedProcess([], 0, stdout="stix TWO text\n")
        with mock.patch.object(pdfmd, "which", return_value="typst"), \
                mock.patch.object(pdfmd, "run_probe", return_value=answer) as probe, \
                mock.patch.object(pdfmd, "preferred_font", side_effect=AssertionError), \
                mock.patch.dict(_os.environ, {"TYPST_FONT_PATHS": "my fonts"}):
            options = ["--pdf-engine-opt=--font-path=extra", "--pdf-engine-opt", "--font-path",
                       "--pdf-engine-opt", "other"]
            for _ in range(2):
                self.assertEqual(self.choose(options), "STIX Two Text")
            probe.assert_called_once()
            self.assertEqual(probe.call_args.args[0][:2], ["typst", "fonts"])
            self.assertIn("--font-path=extra", probe.call_args.args[0])
            self.assertIn("--font-path=other", probe.call_args.args[0])

    def test_font_paths_in_defaults_and_changes_of_environment(self):
        from unittest import mock
        from pdfmd_unicode.fonts_choice import typst_families
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(_os.environ, {"TYPST_FONT_PATHS": "local"}), \
                mock.patch.object(pdfmd, "which", return_value="typst"), \
                mock.patch.object(pdfmd, "run_probe", return_value=None) as probe:
            root = Path(folder)
            (root / "style.yaml").write_text("pdf-engine-opts: ['--font-path=my fonts']\n", encoding="utf-8")
            for path in ("local", "local", "another"):
                _os.environ["TYPST_FONT_PATHS"] = path
                self.assertIsNone(typst_families(["-d", "style.yaml"], root))
            self.assertEqual(probe.call_count, 2)
            self.assertIn("--font-path=my fonts", probe.call_args.args[0])
            self.assertEqual(probe.call_args.kwargs["cwd"], root)

    def test_typst_without_stix_selects_bundled_family_and_notes_it_once(self):
        from unittest import mock
        from pdfmd_base import RESULT_LISTENER
        answer = subprocess.CompletedProcess([], 0, stdout="Libertinus Serif\nSTIX Two Math\n")
        events = mock.Mock()
        token = RESULT_LISTENER.set(events)
        self.addCleanup(RESULT_LISTENER.reset, token)
        with mock.patch.object(pdfmd, "which", return_value="typst"), \
                mock.patch.object(pdfmd, "run_probe", return_value=answer) as probe, \
                mock.patch.object(pdfmd, "preferred_font", return_value="STIX Two Text"):
            self.assertEqual(self.choose(explicit="Custom"), "Custom")
            probe.assert_not_called()
            for _ in range(2):
                self.assertEqual(self.choose(), "Libertinus Serif")
            probe.assert_called_once()
        notes = [call.args for call in events.call_args_list if call.args[:3] == ("diagnostic", "note", "typst-font-fallback")]
        self.assertEqual(len(notes), 1)
        for fragment in ("STIX Two Text", "Libertinus Serif", "TYPST_FONT_PATHS", "pdfmd --install fonts"):
            self.assertIn(fragment, notes[0][3])


class ManagedFonts(unittest.TestCase):
    def setUp(self):
        import os

        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self._previous = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = self._directory.name
        self._windows = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._directory.name   # where Windows keeps pdfmd's data folder
        pdfmd.reset_font_caches()
        self.addCleanup(self._restore)
        folder = Path(self._directory.name) / "pdfmd" / "fonts" / "pack"
        folder.mkdir(parents=True)
        make_font(folder / "Only-Regular.ttf", "Only In Pdfmd", [(0x20, 0x7E)])
        make_font(folder / "Only-Bold.ttf", "Only In Pdfmd", [(0x20, 0x7E)], style="Bold")

    def _restore(self):
        import os

        if self._previous is None:
            os.environ.pop("XDG_DATA_HOME", None)
        else:
            os.environ["XDG_DATA_HOME"] = self._previous
        if self._windows is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._windows
        pdfmd.reset_font_caches()

    def test_a_font_only_in_pdfmds_folder_is_named_by_file_for_latex(self):
        args = pdfmd.font_args("mainfont", "Only In Pdfmd")
        self.assertIn("mainfont=Only-Regular.ttf", args)
        self.assertTrue(any(arg.startswith("mainfontoptions=Path={") for arg in args))
        self.assertIn("mainfontoptions=BoldFont={Only-Bold.ttf}", args)
        self.assertFalse(pdfmd.font_missing("Only In Pdfmd"))

    def test_other_engines_and_installed_fonts_are_named_plainly(self):
        self.assertEqual(pdfmd.font_args("mainfont", "Only In Pdfmd", latex=False), ["-V", "mainfont=Only In Pdfmd"])
        self.assertEqual(pdfmd.font_args("mainfont", "No Such Font Anywhere"), ["-V", "mainfont=No Such Font Anywhere"])

    def test_a_font_the_document_names_is_found_by_file_too(self):
        doc = Path(self._directory.name) / "doc.md"
        doc.write_text("---\nmainfont: Only In Pdfmd\nmonofont: Menlo\n---\ntext\n", encoding="utf-8")
        args = pdfmd.document_font_args([doc], [], [])
        self.assertIn("mainfont=Only-Regular.ttf", args)
        self.assertFalse(any(arg.startswith("monofont") for arg in args))  # not a managed font: left to the document
        self.assertEqual(pdfmd.document_font_args([doc], [], ["mainfontoptions=Scale=0.9"]), [])  # its own options win

    def test_the_fonts_folder_is_given_to_typst_and_listed_for_weasyprint(self):
        with pdfmd.managed_fonts_css("weasyprint") as header:
            self.assertIn('font-family: "Only In Pdfmd"', header.read_text(encoding="utf-8"))
            self.assertIn("font-weight: bold", header.read_text(encoding="utf-8"))
        with pdfmd.managed_fonts_css("lualatex") as header:
            self.assertIsNone(header)

    def test_a_missing_glyph_warning_about_unavoidable_characters_is_no_reason_to_retry(self):
        line = "[WARNING] Missing character: There is no X (U+1F680) (U+1F680) in font Y"
        try:
            pdfmd.UNICODE_UNCOVERED.clear()
            self.assertTrue(pdfmd.missing_glyph_warning(line))
            pdfmd.UNICODE_UNCOVERED.add(0x1F680)
            self.assertFalse(pdfmd.missing_glyph_warning(line))
            self.assertTrue(pdfmd.missing_glyph_warning(line + "\nMissing character: There is no (U+0627) in font Y"))
        finally:
            pdfmd.UNICODE_UNCOVERED.clear()


def make_color_font(path: Path, pictures: dict[int, bytes]) -> Path:
    """A CBDT font with a rocket (glyph 1), a man (2), ZWJ (3), a laptop (4) and a ligature
    man+ZWJ+laptop (5); ``pictures`` maps a glyph to its PNG bytes."""
    cmap_groups = [(0x1F680, 1), (0x1F468, 2), (0x200D, 3), (0x1F4BB, 4)]
    groups = b"".join(struct.pack(">III", cp, cp, glyph) for cp, glyph in sorted(cmap_groups))
    format12 = struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(cmap_groups)) + groups
    cmap = struct.pack(">HH", 0, 1) + struct.pack(">HHI", 3, 10, 12) + format12
    coverage = struct.pack(">HHH", 1, 1, 2)
    ligature = struct.pack(">HHHH", 5, 3, 3, 4)
    ligature_set = struct.pack(">HH", 1, 4) + ligature
    # a LigatureSubst: format, offset to the coverage (right after this 8-byte header), set count,
    # the offset of the one ligature set (after the coverage), then both
    subtable = struct.pack(">HHHH", 1, 8, 1, 8 + len(coverage)) + coverage + ligature_set
    lookup = struct.pack(">HHHH", 4, 0, 1, 8) + subtable
    lookup_list = struct.pack(">HH", 1, 4) + lookup
    gsub = struct.pack(">IHHH", 0x00010000, 10, 10, 10) + lookup_list  # the lookup list starts at byte 10
    sbits, offsets, position = b"", [], 0
    for glyph in range(1, 6):
        offsets.append(position)
        if glyph in pictures:
            data = struct.pack(">BBbbB", 1, 1, 0, 0, 1) + struct.pack(">I", len(pictures[glyph])) + pictures[glyph]
            sbits += data
            position += len(data)
    offsets.append(position)
    index_table = struct.pack(">HHI", 1, 17, 4) + b"".join(struct.pack(">I", offset) for offset in offsets)
    array = struct.pack(">HHI", 1, 5, 8)
    size = struct.pack(">IIII", 8 + 48, len(array) + len(index_table), 1, 0) + b"\0" * 24 + struct.pack(">HHBBBB", 1, 5, 109, 109, 32, 1)
    cblc = struct.pack(">II", 0x00030000, 1) + size + array + index_table
    cbdt = struct.pack(">HH", 3, 0) + sbits
    name = struct.pack(">HHH", 0, 0, 6)
    tables = {b"cmap": cmap, b"GSUB": gsub, b"CBLC": cblc, b"CBDT": cbdt, b"name": name}
    header = struct.pack(">4sHHHH", b"\x00\x01\x00\x00", len(tables), 0, 0, 0)
    start, blob = 12 + 16 * len(tables), b""
    for tag, table in sorted(tables.items()):
        header += struct.pack(">4sIII", tag, 0, start + len(blob), len(table))
        blob += table + b"\x00" * (-len(table) % 4)
    path.write_bytes(header + blob)
    return path


class ColourEmoji(unittest.TestCase):
    ROCKET = b"\x89PNG\r\n\x1a\nrocket"
    MAN_AT_COMPUTER = b"\x89PNG\r\n\x1a\ntechnologist"

    def setUp(self):
        from pdfmd_unicode import colorfont

        self.colorfont = colorfont
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        self.font = make_color_font(self.root / "emoji.ttf", {1: self.ROCKET, 5: self.MAN_AT_COMPUTER})

    def test_xetex_engines_use_the_same_emoji_pictures_as_lualatex(self):
        from unittest import mock
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E)])
        index = pu.FontIndex(self.root, use_system=False)
        face = pu.Face("Noto Color Emoji", "Regular", str(self.font))
        doc = self.root / "d.md"
        doc.write_text("go 🚀 now", encoding="utf-8")
        for engine in ("lualatex", "xelatex", "tectonic"):
            with self.subTest(engine=engine), mock.patch.object(pdfmd, "font_index", return_value=index), \
                    mock.patch.object(pdfmd, "managed_face", return_value=face), \
                    mock.patch.object(pdfmd, "document_cache_root", return_value=self.root / "cache"):
                with pdfmd.script_fallback([doc], [], [], [], "Main Test", engine, None, lambda *a: None) as (header, lua):
                    self.assertIsNotNone(header)
                    self.assertIn(r"\providecommand{\pdfmdemoji}", header.read_text(encoding="utf-8"))
                    self.assertIn("1f680.png", lua.read_text(encoding="utf-8"))

    def test_xetex_without_an_extractable_font_names_the_engine_and_emoji(self):
        import contextlib
        import io
        from unittest import mock
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E)])
        index = pu.FontIndex(self.root, use_system=False)
        doc = self.root / "d.md"
        doc.write_text("go 🚀 now", encoding="utf-8")
        for engine in ("xelatex", "tectonic"):
            error = io.StringIO()
            with self.subTest(engine=engine), mock.patch.object(pdfmd, "font_index", return_value=index), \
                    mock.patch.object(pdfmd, "managed_face", return_value=None), contextlib.redirect_stderr(error):
                with pdfmd.script_fallback([doc], [], [], [], "Main Test", engine, None, lambda *a: None) as (header, lua):
                    self.assertIsNone(header)
                    self.assertIsNone(lua)
                self.assertIn("🚀", error.getvalue())
                self.assertIn(engine, error.getvalue())
                self.assertIn("typst", error.getvalue())

    def test_sequences_in_text(self):
        found = self.colorfont.emoji_sequences("a \U0001F680 b \U0001F468\u200D\U0001F4BB c \U0001F1F0\U0001F1FF 1\uFE0F\u20E3 \u2764\uFE0F \u2764")
        self.assertEqual(set(found), {"\U0001F680", "\U0001F468\u200D\U0001F4BB", "\U0001F1F0\U0001F1FF",
                                      "1\uFE0F\u20E3", "\u2764\uFE0F"})  # a bare heart is text
        self.assertEqual(self.colorfont.sequence_name("\U0001F468\u200D\U0001F4BB"), "1f468-200d-1f4bb")
        self.assertEqual(self.colorfont.sequence_name("\u2764\uFE0F"), "2764")

    def test_pictures_are_read_from_the_font(self):
        font = self.colorfont.ColorFont(str(self.font))
        self.assertEqual(font.png("\U0001F680"), self.ROCKET)
        self.assertEqual(font.png("\U0001F468\u200D\U0001F4BB"), self.MAN_AT_COMPUTER)  # through the ligature
        self.assertIsNone(font.png("\U0001F4BB"))  # a glyph with no picture
        self.assertIsNone(font.png("\U0001F525"))  # a character the font does not have

    def test_pictures_are_written_for_what_the_main_font_lacks(self):
        text = "x \U0001F680 y \U0001F468\u200D\U0001F4BB"
        wanted = {0x1F680, 0x1F468, 0x1F4BB}
        pictures = self.colorfont.write_pictures(text, wanted, str(self.font), self.root / "out")
        self.assertEqual(set(pictures), {"\U0001F680", "\U0001F468\u200D\U0001F4BB"})
        self.assertEqual(Path(pictures["\U0001F680"]).read_bytes(), self.ROCKET)
        self.assertEqual(self.colorfont.write_pictures(text, set(), str(self.font), self.root / "none"), {})
        self.assertEqual(self.colorfont.write_pictures(text, wanted, str(self.root / "missing.ttf"), self.root / "x"), {})

    def test_parallel_picture_writers_use_distinct_temporary_files(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from unittest.mock import patch

        barrier = Barrier(2)
        replace = Path.replace

        met, refused = set(), []

        def concurrent_replace(path, target):
            if path not in met:                                 # once for each writer: Windows may refuse one, which then tries again alone
                met.add(path)
                barrier.wait(timeout=10)
                if len(refused) < 1:
                    refused.append(path)                        # as Windows does, on every system
                    raise PermissionError(13, "Access is denied")
            return replace(path, target)

        def write():
            return self.colorfont.write_pictures("🚀", {0x1F680}, str(self.font), self.root / "out")

        with patch.object(Path, "replace", concurrent_replace), ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: write(), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(Path(results[0]["🚀"]).read_bytes(), self.ROCKET)
        self.assertEqual(list((self.root / "out").iterdir()), [Path(results[0]["🚀"])])

    def test_the_filter_replaces_a_sequence_with_its_picture(self):
        if not shutil.which("pandoc"):
            self.skipTest("Pandoc not installed")
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E)])
        index = pu.FontIndex(self.root, use_system=False)
        text = "go \U0001F680 and \U0001F468\u200D\U0001F4BB now"
        plan = pu.plan_text(text, "Main Test", index)
        plan.pictures = self.colorfont.write_pictures(text, plan.emoji, str(self.font), self.root / "out")
        self.assertTrue(plan)
        self.assertIn("\\pdfmdemoji", plan.latex_header())
        filter_file = self.root / "f.lua"
        filter_file.write_text(plan.lua_filter(), encoding="utf-8")
        result = subprocess.run(["pandoc", "-f", "markdown", "-t", "latex", "--lua-filter", str(filter_file)],
                                input=text + "\n", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.stdout.count("\\pdfmdemoji{"), 2, result.stdout + result.stderr)
        self.assertIn("1f468-200d-1f4bb.png", result.stdout)
        self.assertNotIn("\U0001F680", result.stdout)


class FallbackModes(unittest.TestCase):
    """`fallback: char | word | document | off | box | error` and `missing: warn | box | error`."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E), (0x410, 0x44F)])
        make_font(self.root / "noto.ttf", "Noto Serif", [(0x20, 0x7E), (0x400, 0x4FF)])
        self.index = pu.FontIndex(self.root, use_system=False)
        self.text = "plain \u049b\u0430\u0437\u0430\u049b end \u547d"      # a Kazakh word with one letter Main lacks

    def convert(self, plan, target="latex"):
        if not shutil.which("pandoc"):
            self.skipTest("Pandoc not installed")
        filter_file = self.root / "f.lua"
        filter_file.write_text(plan.lua_filter(), encoding="utf-8")
        return subprocess.run(["pandoc", "-f", "markdown", "-t", target, "--lua-filter", str(filter_file)],
                              input=self.text + "\n", capture_output=True, text=True, encoding="utf-8").stdout

    def test_char_sets_only_the_missing_letter(self):
        plan = pu.plan_text(self.text, "Main Test", self.index)
        out = self.convert(plan)
        self.assertIn("\\pdfmdrun{A}{\u049b}\u0430\u0437\u0430\\pdfmdrun{A}{\u049b}", out)

    def test_word_sets_the_whole_word_in_one_font(self):
        plan = pu.plan_text(self.text, "Main Test", self.index, words=True)
        self.assertEqual(plan.words, True)
        out = self.convert(plan)
        self.assertIn("\\pdfmdrun{A}{\u049b\u0430\u0437\u0430\u049b}", out)
        self.assertIn("plain", out)
        self.assertNotIn("\\pdfmdrun{A}{plain", out)  # words with nothing missing stay in the main font

    def test_document_picks_the_font_that_draws_most(self):
        self.assertEqual(pu.choose_document_font(self.text, "Main Test", self.index), "Noto Serif")
        self.assertEqual(pu.choose_document_font("plain text", "Main Test", self.index), "Main Test")

    def test_without_fonts_everything_missing_is_uncovered(self):
        plan = pu.plan_text(self.text, "Main Test", self.index, fonts=False)
        self.assertEqual(set(plan.uncovered), {0x49B, 0x547D})
        self.assertFalse(plan)
        plan.boxes = set(plan.uncovered)
        self.assertTrue(plan)
        self.assertIn("\\pdfmdbox", self.convert(plan))
        self.assertIn("background:#000", self.convert(plan, "html"))
        self.assertIn("fill: black", self.convert(plan, "typst"))
        self.assertIn("\\pdfmdbox", plan.latex_header())

    def test_settings_come_from_the_command_line_then_the_document_then_the_config(self):
        import os

        saved = {key: os.environ.get(key) for key in ("PDFMD_CONFIG",)}
        config = self.root / "config.yaml"
        config.write_text("options:\n  fallback: word\n  missing: box\n", encoding="utf-8")
        os.environ["PDFMD_CONFIG"] = str(config)
        pdfmd.load_config.cache_clear()
        try:
            plain = self.root / "plain.md"
            plain.write_text("text\n", encoding="utf-8")
            own = self.root / "own.md"
            own.write_text("---\npdfmd-options:\n  fallback: off\n---\ntext\n", encoding="utf-8")
            boxed = self.root / "boxed.md"
            boxed.write_text("---\npdfmd-options:\n  fallback: box\n---\ntext\n", encoding="utf-8")
            self.assertEqual(pdfmd.fallback_settings(plain, []), ("word", "box"))     # the config's
            self.assertEqual(pdfmd.fallback_settings(own, []), ("off", "box"))        # YAML `off` is false, still off
            self.assertEqual(pdfmd.fallback_settings(boxed, []), ("box", "box"))
            pdfmd.FALLBACK_CLI, pdfmd.MISSING_CLI = "error", None
            self.assertEqual(pdfmd.fallback_settings(plain, []), ("error", "error"))   # the command line wins
            pdfmd.FALLBACK_CLI = "sideways"
            with self.assertRaises(SystemExit):
                pdfmd.fallback_settings(plain, [])
        finally:
            pdfmd.FALLBACK_CLI = pdfmd.MISSING_CLI = None
            if saved["PDFMD_CONFIG"] is None:
                os.environ.pop("PDFMD_CONFIG", None)
            else:
                os.environ["PDFMD_CONFIG"] = saved["PDFMD_CONFIG"]
            pdfmd.load_config.cache_clear()

    def test_word_is_the_default_and_false_is_off(self):
        plain = self.root / "plain.md"
        plain.write_text("text\n", encoding="utf-8")
        self.assertEqual(pdfmd.fallback_settings(plain, []), ("word", "warn"))
        for written, expected in (("false", "off"), ("no", "off"), ("off", "off"), ("none", "off"),
                                  ("true", "word"), ("on", "word"), ("char", "char")):
            doc = self.root / f"{written}.md"
            doc.write_text(f"---\npdfmd-options:\n  fallback: {written}\n---\ntext\n", encoding="utf-8")
            self.assertEqual(pdfmd.fallback_settings(doc, [])[0], expected, written)

    def test_pdfmds_own_default_font_is_replaced_for_the_documents_script_with_a_note(self):
        make_font(self.root / "weak.ttf", "STIX Two Text", [(0x20, 0x7E), (0x410, 0x44F)])
        make_font(self.root / "noto2.ttf", "Noto Serif", [(0x20, 0x7E), (0x400, 0x4FF)])
        index = pu.FontIndex(self.root, use_system=False)
        doc = self.root / "kk.md"
        doc.write_text("\u049b\u0430\u0437\u0430\u049b \u0442\u0456\u043b\u0456 " * 30 + "\n", encoding="utf-8")
        notes: list[tuple] = []
        saved = pdfmd._FONT_INDEX, pdfmd.preferred_font
        pdfmd._FONT_INDEX, pdfmd.preferred_font = index, (lambda: "STIX Two Text")
        try:
            chosen = pdfmd.mainfont_choice([doc], [], [], None, False, True, None, lambda *a: notes.append(a))
            self.assertEqual(chosen, "Noto Serif")
            self.assertEqual(notes[0][0], "MAINFONT")
            self.assertIn("instead of STIX Two Text", notes[0][1])
            # a font the user names is never replaced (but for fallback: document), nor with the fallback off
            self.assertEqual(pdfmd.mainfont_choice([doc], [], [], "STIX Two Text", False, True, None), "STIX Two Text")
            pdfmd.FALLBACK_CLI = "off"
            self.assertEqual(pdfmd.mainfont_choice([doc], [], [], None, False, True, None), "STIX Two Text")
        finally:
            pdfmd._FONT_INDEX, pdfmd.preferred_font = saved
            pdfmd.FALLBACK_CLI = None

    def test_the_main_font_is_not_changed_for_a_few_characters(self):
        doc = self.root / "d.md"
        doc.write_text("---\nmainfont: Main Test\n---\n" + self.text + "\n", encoding="utf-8")
        pdfmd.FALLBACK_CLI = None
        # the document's own font is left to the document (None): the fallback handles the rest
        self.assertIsNone(pdfmd.mainfont_choice([doc], [], [], None, True, True, None))
        self.assertEqual(pdfmd.mainfont_choice([doc], [], [], "Cli Font", True, True, None), "Cli Font")


class CodeFallback(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E), (0x2190, 0x21FF)])
        make_font(self.root / "mono.ttf", "Mono Test", [(0x20, 0x7E)])
        make_font(self.root / "dejavu.ttf", "DejaVu Sans", [(0x20, 0x7E), (0x2190, 0x21FF)])
        make_font(self.root / "amiri.ttf", "Amiri", [(0x600, 0x6FF)])
        self.index = pu.FontIndex(self.root, use_system=False)

    def plan(self, code_text):
        plan = pu.plan_text("body \u2192 text", "Main Test", self.index)   # the main font draws the arrow
        code = pu.plan_text(code_text, "Mono Test", self.index)           # the monofont does not
        plan.add_code(code)
        return plan

    def convert(self, plan, markdown):
        if not shutil.which("pandoc"):
            self.skipTest("Pandoc not installed")
        filter_file = self.root / "f.lua"
        filter_file.write_text(plan.lua_filter(), encoding="utf-8")
        return subprocess.run(["pandoc", "-f", "markdown", "-t", "latex", "--lua-filter", str(filter_file)],
                              input=markdown, capture_output=True, text=True, encoding="utf-8").stdout

    def test_indented_and_nested_code_is_collected(self):
        if not shutil.which("pandoc"):
            self.skipTest("Pandoc not installed")
        from pdfmd_unicode import fonts_choice
        from unittest.mock import patch
        source = self.root / "code.md"
        source.write_text("    → indented\n\n> ```\n> القدر\n> ```\n", encoding="utf-8")
        with patch.object(fonts_choice, "core", pdfmd):
            text = fonts_choice.unicode_code_text([source])
        self.assertIn("→ indented", text)
        self.assertIn("القدر", text)
        plan = self.plan(text)
        self.assertIn(ord("→"), plan.code_candidates)
        self.assertIn(ord("ا"), plan.code_candidates)

    def test_code_has_its_own_missing_characters(self):
        plan = self.plan("a \u2192 b")
        self.assertEqual(plan.describe(), [])            # the body needs nothing
        self.assertIn("\\usepackage{fancyvrb}", plan.latex_header())
        out = self.convert(plan, "see `a \u2192 b` and \u2192 here\n")
        self.assertIn("\\pdfmdrun{A}{\u2192}", out)
        self.assertEqual(out.count("pdfmdrun"), 1)         # the arrow in the text is the main font's

    def test_code_blocks_become_verbatim_with_the_fallback_inside(self):
        plan = self.plan("x \u2192 {y} \\ z")
        out = self.convert(plan, "```\nx \u2192 {y} \\ z\nplain\n```\n\n```\nnothing special\n```\n")
        self.assertIn("\\begin{Verbatim}[commandchars=\\\\\\{\\}]", out)
        self.assertIn("x \\pdfmdrun{A}{\u2192} \\{y\\} \\textbackslash{} z\nplain", out)
        self.assertEqual(out.count("Verbatim}[") , 1)       # the block without trouble stays a normal one
        self.assertIn("nothing special", out)

    def test_right_to_left_code_gets_its_direction(self):
        plan = self.plan("a \u0627\u0644")
        self.assertIn("\\pdfmdrunrtl{", self.convert(plan, "`a \u0627\u0644`\n"))

    def test_boxes_in_code(self):
        plan = pu.plan_text("body", "Main Test", self.index)
        plan.code_boxes = {0x2192}
        self.assertTrue(plan)
        self.assertIn("\\pdfmdbox", self.convert(plan, "`a \u2192 b`\n"))


class CheckFonts(unittest.TestCase):
    def test_code_emoji_uses_the_colour_font_when_available(self):
        import contextlib
        import io
        from unittest import mock

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)])
            make_font(root / "emoji.ttf", "Noto Color Emoji", [(0x20, 0x7E)])
            doc = root / "d.md"
            doc.write_text("---\nmainfont: Main Test\nmonofont: Main Test\n---\n`🚀`\n", encoding="utf-8")
            pdfmd._FONT_INDEX = pu.FontIndex(root, use_system=False)
            try:
                with mock.patch.object(pdfmd, "managed_face", return_value=None), contextlib.redirect_stdout(io.StringIO()):
                    self.assertTrue(pdfmd.check_fonts(doc, None, []))
                    (root / "emoji.ttf").unlink()
                    pdfmd._FONT_INDEX = pu.FontIndex(root, use_system=False)
                    self.assertFalse(pdfmd.check_fonts(doc, None, []))
            finally:
                pdfmd._FONT_INDEX = None
                pdfmd.reset_font_caches()

    def test_the_report_names_fonts_and_what_is_missing(self):
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)])
            make_font(root / "amiri.ttf", "Amiri", [(0x600, 0x6FF)])
            doc = root / "d.md"
            doc.write_text("---\nmainfont: Main Test\n---\nhello \u0627\u0644 and \u547d\n", encoding="utf-8")
            pdfmd._FONT_INDEX = pu.FontIndex(root, use_system=False)
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    ok = pdfmd.check_fonts(doc, None, [])
            finally:
                pdfmd._FONT_INDEX = None
                pdfmd.reset_font_caches()
        text = out.getvalue()
        self.assertFalse(ok)                                   # the Han character has no font
        self.assertIn("main font: Main Test", text)
        self.assertIn("Arabic takes Amiri", text)
        self.assertIn("U+547D", text)
        self.assertIn("pdfmd --install fonts:cjk-sc", text)


class CodeEmoji(unittest.TestCase):
    def test_emoji_in_code_become_pictures_and_plain_code_is_left_alone(self):
        if not shutil.which("pandoc"):
            self.skipTest("Pandoc not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)])
            make_font(root / "mono.ttf", "Mono Test", [(0x20, 0x7E)])
            font = make_color_font(root / "emoji.ttf", {1: b"\x89PNG\r\n\x1a\nrocket"})
            index = pu.FontIndex(root, use_system=False)
            code_text = "go \U0001F680 now"
            plan = pu.plan_text("body", "Main Test", index)
            code = pu.plan_text(code_text, "Mono Test", index)
            self.assertIn(0x1F680, code.emoji)
            plan.add_code(code)
            plan.pictures = __import__("pdfmd_unicode.colorfont", fromlist=["x"]).write_pictures(code_text, code.emoji, str(font), root / "pics")
            filter_file = root / "f.lua"
            filter_file.write_text(plan.lua_filter(), encoding="utf-8")

            def convert(markdown):
                return subprocess.run(["pandoc", "-f", "markdown", "-t", "latex", "--lua-filter", str(filter_file)],
                                      input=markdown, capture_output=True, text=True, encoding="utf-8").stdout

            self.assertIn("fancyvrb", plan.latex_header())
            self.assertIn("\\pdfmdemojin{0}", convert("`go \U0001F680 now`\n"))
            block = convert("```\ngo \U0001F680 now\n```\n")
            self.assertIn("\\pdfmdemojin{0}", block)
            self.assertIn("Verbatim", block)
            plain = convert("```\n1 + 1\n```\n")             # a digit starts a keycap sequence, but is not one
            self.assertNotIn("Verbatim}[", plain)
            self.assertNotIn("pdfmdemoji", plain)


class CodeFontsForOtherEngines(unittest.TestCase):
    """Typst takes a `codefont` list, WeasyPrint a CSS font-family for code."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E)])
        make_font(self.root / "mono.ttf", "DejaVu Sans Mono", [(0x20, 0x7E)])
        make_font(self.root / "songti.ttf", "Songti SC", [(0x4E00, 0x9FFF)])
        make_font(self.root / "menlo.ttf", "Menlo", [(0x20, 0x7E)])
        self.doc = self.root / "d.md"
        self.doc.write_text("hello\n\n```\nx = '\u547d'\n```\n", encoding="utf-8")
        pdfmd._FONT_INDEX = pu.FontIndex(self.root, use_system=False)
        self.addCleanup(self._reset)

    def _reset(self):
        pdfmd._FONT_INDEX = None
        pdfmd.UNICODE_CODE_FONTS.clear()
        pdfmd.reset_font_caches()

    def run_fallback(self, engine):
        notes = []
        with pdfmd.script_fallback([self.doc], [], [], [], "Main Test", engine, None, lambda *a: notes.append(a)) as made:
            return made, list(pdfmd.UNICODE_CODE_FONTS)

    def test_typst_gets_a_codefont_list(self):
        (header, filter_file), fonts = self.run_fallback("typst")
        self.assertEqual(fonts, ["DejaVu Sans Mono", "Songti SC"])

    def test_weasyprint_gets_a_css_rule(self):
        _, fonts = self.run_fallback("weasyprint")
        self.assertEqual(fonts, ["Menlo", "Songti SC"])
        pdfmd.UNICODE_CODE_FONTS[:] = fonts
        with pdfmd.managed_fonts_css("weasyprint") as header:
            text = header.read_text(encoding="utf-8")
        self.assertIn('font-family: "Menlo", "Songti SC", monospace', text)

    def test_latex_keeps_its_own_way(self):
        (header, filter_file), fonts = self.run_fallback("lualatex")
        self.assertEqual(fonts, [])

    def test_the_code_font_is_asked_for_only_by_a_document_with_code(self):
        """Without the default code font every document was told which font its code gets, one without any code too."""
        import contextlib
        import io
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        code = self.doc.read_text(encoding="utf-8")
        for engine in ("lualatex", None):
            for text, told in ((code, True), ("hello \u547d, `x` here\n", True), ("hello \u547d\n", False), ("hello\n", False)):
                self.doc.write_text(text, encoding="utf-8")
                pdfmd.reset_font_caches()               # the answer about the code font is kept too: each round asks again
                pdfmd._FONT_INDEX = pu.FontIndex(self.root, use_system=False)
                error = io.StringIO()
                with self.subTest(engine=engine, text=text), contextlib.redirect_stderr(error), \
                        mock.patch.object(fonts_choice, "font_missing", lambda family: family == pdfmd.DEFAULT_MONOFONT):
                    self.run_fallback(engine)
                    self.assertEqual("for code (" in error.getvalue(), told, error.getvalue())

    def test_new_fonts_are_seen_in_the_same_run(self):
        """`reset_font_caches` named the two functions that no longer hold a cache, so the old answers stayed."""
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        for name in ("_default_monofont", "_preferred_font", "fallback_font"):
            with self.subTest(name=name), mock.patch.object(fonts_choice, "font_missing", return_value=False):
                getattr(fonts_choice, name)()
                self.assertEqual(getattr(fonts_choice, name).cache_info().currsize, 1)
                pdfmd.reset_font_caches()
                self.assertEqual(getattr(fonts_choice, name).cache_info().currsize, 0)


class FallbackErrors(unittest.TestCase):
    def test_missing_error_stops_the_build_naming_the_characters(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_font(root / "main.ttf", "Main Test", [(0x20, 0x7E)])
            doc = root / "d.md"
            doc.write_text("---\npdfmd-options:\n  fallback: error\n---\nhello \u547d\n", encoding="utf-8")
            pdfmd._FONT_INDEX = pu.FontIndex(root, use_system=False)
            try:
                with self.assertRaises(SystemExit) as caught:
                    with pdfmd.script_fallback([doc], [], [], [], "Main Test", "lualatex", None, lambda *a: None):
                        pass
                self.assertIn("U+547D", str(caught.exception))
            finally:
                pdfmd._FONT_INDEX = None
                pdfmd.reset_font_caches()


class FilterWrittenGlyphs(unittest.TestCase):
    """A glyph a filter writes (the calculator's U+2190) is not in the source text: it is planned as a per-character
    font, so the document's font stays (the whole-document rebuild is the last resort)."""

    ARROW = "---\nmainfont: Main Test\npdfmd-options:\n  calc: {arrow: true}\n---\n\n::: calc\nx <- 2 * 3 = {ans}\n:::\n"

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        make_font(self.root / "main.ttf", "Main Test", [(0x20, 0x7E)])
        make_font(self.root / "math.ttf", "STIX Two Math", [(0x20, 0x7E), (0x2190, 0x21FF)])
        self.doc = self.root / "d.md"
        self.doc.write_text(self.ARROW, encoding="utf-8")
        pdfmd._FONT_INDEX = pu.FontIndex(self.root, use_system=False)
        pdfmd.UNICODE_EXTRA.clear()

        def restore():
            pdfmd._FONT_INDEX = None
            pdfmd.UNICODE_EXTRA.clear()
            pdfmd.reset_font_caches()
        self.addCleanup(restore)

    def codes(self, text=None, *, engine="lualatex", no_auto=None, variables=()):
        if text is not None:
            self.doc.write_text(text, encoding="utf-8")
        return pdfmd.extra_fallback_codes([self.doc], [], list(variables), [], "Main Test", engine, no_auto, [0x2190])

    def test_the_arrow_the_calculator_prints_is_planned_before_the_build(self):
        self.assertEqual(pdfmd.load_package("pdfmd_calc").filter_characters(self.doc, [], self.ARROW), "\u2190")
        text = pdfmd.unicode_filter_text([self.doc], [], pdfmd.unicode_source_text([self.doc], []))
        self.assertIn("\u2190", text)
        plan = pu.plan_text(text, "Main Test", pdfmd.font_index(), None)
        self.assertEqual([choice.family for choice in plan.choices.values()], ["STIX Two Math"])
        self.assertEqual(plan.uncovered, {})
        self.assertIn("math.ttf", plan.latex_header())                      # a font of pdfmd's own folder is loaded by file

    def test_no_arrow_is_planned_when_the_setting_is_off_or_nothing_prints_one(self):
        filter_characters = pdfmd.load_package("pdfmd_calc").filter_characters

        def printed(source):
            self.doc.write_text(source, encoding="utf-8")
            return filter_characters(self.doc, [], source)
        self.assertEqual(printed(self.ARROW), "\u2190")
        self.assertEqual(printed(self.ARROW.replace("arrow: true", "arrow: false")), "")
        self.assertEqual(printed(self.ARROW.replace("<-", "=")), "")                      # no <- to print
        self.assertEqual(printed("text <- here\n"), "")                                  # no calc block
        self.assertEqual(printed(self.ARROW.replace("{arrow: true}", "{enabled: false}")), "")

    def test_a_missing_code_another_font_draws_is_offered_and_one_nothing_draws_is_not(self):
        self.assertEqual(self.codes(), [0x2190])
        self.assertEqual(pdfmd.extra_fallback_codes([self.doc], [], [], [], "Main Test", "lualatex", None, [0x2190, 0x4E2D]),
                         [0x2190])                                         # no installed font draws the Han character
        pdfmd.UNICODE_EXTRA.add(0x2190)
        self.assertEqual(self.codes(), [])                                 # already added once: the whole-document retry is next

    def test_a_second_build_is_worth_it_only_when_a_filter_may_have_written_the_glyph(self):
        may_write = pdfmd.filters_may_write
        source = pdfmd.unicode_source_text([self.doc], [])
        self.assertTrue(may_write([self.doc], [], [], [], None, source))                   # the calculator's planned arrow
        self.doc.write_text("---\nmainfont: Main Test\n---\n\nx \\geq 3\n", encoding="utf-8")
        plain = pdfmd.unicode_source_text([self.doc], [])
        self.assertFalse(may_write([self.doc], [], [], [], None, plain))                   # raw TeX in text mode: no filter
        self.assertFalse(may_write([self.doc], [], [], ["--wrap=none", "--toc", "-V", "a=1", "-s"], None, plain))
        self.assertTrue(may_write([self.doc], [], [Path("own.lua")], [], None, plain))     # a Lua filter of the document's own
        for options in (["--lua-filter", "a.lua"], ["--lua-filter=a.lua"], ["--filter", "tool"], ["-L", "a.lua"], ["-La.lua"],
                        ["-F", "tool"], ["--defaults=d.yaml"], ["--defaults", "d.yaml"], ["-d", "d.yaml"]):
            with self.subTest(options=options):
                self.assertTrue(may_write([self.doc], [], [], options, None, plain))
        self.doc.write_text("---\nmainfont: Main Test\n---\n\n::: {.csv file=\"t.csv\"}\n:::\n", encoding="utf-8")
        csv_text = pdfmd.unicode_source_text([self.doc], [])
        self.assertTrue(may_write([self.doc], [], [], [], None, csv_text))                 # the CSV file is not in the text
        self.assertFalse(may_write([self.doc], [], [], [], ["csvtable"], csv_text))
        self.doc.write_text(self.ARROW.replace("arrow: true", "arrow: false"), encoding="utf-8")
        self.assertFalse(may_write([self.doc], [], [], [], None, pdfmd.unicode_source_text([self.doc], [])))   # no arrow planned

    def test_the_text_a_build_plans_carries_the_extra_codes(self):
        pdfmd.UNICODE_EXTRA.add(0x2192)
        self.assertTrue(pdfmd.unicode_filter_text([self.doc], [], "plain").startswith("plain"))
        self.assertIn("\u2192", pdfmd.unicode_filter_text([self.doc], [], "plain"))

    def test_nothing_is_offered_when_the_fallback_cannot_apply(self):
        self.assertEqual(self.codes(no_auto=["unicode"]), [])
        self.assertEqual(self.codes(engine="pdflatex"), [])
        self.assertEqual(self.codes(engine="typst"), [])
        self.assertEqual(self.codes("---\nmainfont: Main Test\npdfmd-options:\n  fallback: off\n---\nx\n"), [])
        self.assertEqual(self.codes("---\nmainfont: Main Test\npdfmd-options:\n  fallback: document\n---\nx\n"), [])
        self.assertEqual(self.codes("---\nmainfont: Main Test\nheader-includes: |\n  \\usepackage{ucharclasses}\n---\nx\n"), [])
        self.assertEqual(pdfmd.extra_fallback_codes([self.doc], [], [], [], "No Such Font", "lualatex", None, [0x2190]), [])


class GlyphCandidateOrder(unittest.TestCase):
    """The fonts tried for a glyph a filter writes (v3.35.62, D292): the main font (the code points asked for are the
    ones it lacks), the document's math font (its `mathfont`, else the partner of its main font in MATH_COMPANIONS, any
    pair of the table), then pdfmd's ranked symbol list. The first installed font that draws the glyph wins. Fake fonts
    that hold just a name and a character table, so nothing is installed."""

    ARROW = "---\nmainfont: {main}\n{extra}pdfmd-options:\n  calc: {{arrow: true}}\n---\n\n::: calc\nx <- 2 * 3 = {{ans}}\n:::\n"

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        self.doc = self.root / "d.md"
        pdfmd.UNICODE_EXTRA.clear()

        def restore():
            pdfmd._FONT_INDEX = None
            pdfmd.UNICODE_EXTRA.clear()
            pdfmd.reset_font_caches()
        self.addCleanup(restore)

    def fonts(self, **families):
        """Write one fake font per family (name -> ranges) and index them, nothing from the system."""
        self.folder = self.root / f"fonts{len(list(self.root.glob('fonts*')))}"       # a folder of its own: coverage is cached by path
        self.folder.mkdir()
        for number, (family, ranges) in enumerate(families.items()):
            make_font(self.folder / f"font{number}.ttf", family.replace("_", " "), ranges)
        pdfmd._FONT_INDEX = pu.FontIndex(self.folder, use_system=False)

    def document(self, main="Main Test", extra=""):
        self.doc.write_text(self.ARROW.format(main=main, extra=extra), encoding="utf-8")

    def chosen(self, main="Main Test", codes=(0x2190,), no_auto=None, variables=()):
        return pdfmd.extra_fallback_fonts([self.doc], [], list(variables), [], main, "lualatex", no_auto, list(codes))

    ARROWS = [(0x2190, 0x21FF)]
    LATIN = [(0x20, 0x7E)]

    def test_the_math_partner_of_a_pair_that_is_not_the_stix_one_comes_before_the_ranked_list(self):
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=self.ARROWS, STIX_Two_Math=self.ARROWS, DejaVu_Sans=self.ARROWS)
        self.document("Libertinus Serif")
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "Libertinus Math"})   # STIX Two Math heads the ranked list
        for text_font, candidates in pdfmd.load_package("pdfmd_unicode.document").MATH_COMPANIONS:
            with self.subTest(text_font=text_font):
                self.assertTrue(pdfmd.math_font_names(text_font, [self.doc], [], []) == candidates)

    def test_a_pair_the_table_does_not_know_goes_to_the_ranked_list(self):
        self.fonts(Some_Serif=self.LATIN, Libertinus_Math=self.ARROWS, STIX_Two_Math=self.ARROWS)
        self.document("Some Serif")
        self.assertEqual(pdfmd.math_font_names("Some Serif", [self.doc], [], []), ())
        self.assertEqual(self.chosen("Some Serif"), {0x2190: "STIX Two Math"})

    def test_a_spelling_of_the_partner_that_is_installed_is_found(self):
        self.fonts(New_Computer_Modern=self.LATIN, NewComputerModern_Math=self.ARROWS, STIX_Two_Math=self.ARROWS)
        self.document("New Computer Modern")
        self.assertEqual(self.chosen("New Computer Modern"), {0x2190: "NewComputerModern Math"})

    def test_a_math_font_that_lacks_the_glyph_passes_it_on_down_the_list(self):
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=[(0x2200, 0x22FF)], STIX_Two_Math=self.ARROWS, DejaVu_Sans=self.ARROWS)
        self.document("Libertinus Serif")
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "STIX Two Math"})
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=[(0x2200, 0x22FF)], STIX_Two_Math=[(0x2200, 0x22FF)],
                   Noto_Sans_Symbols_2=[(0x2300, 0x23FF)], DejaVu_Sans=self.ARROWS)
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "DejaVu Sans"})          # the last of the ranked list that draws it
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=[(0x2200, 0x22FF)], DejaVu_Serif=self.ARROWS)
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "DejaVu Serif"})         # then the broad list
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=[(0x2200, 0x22FF)])
        self.assertEqual(self.chosen("Libertinus Serif"), {})                               # nothing draws it: the old rebuild is next

    def test_a_math_font_that_is_not_installed_is_skipped(self):
        self.fonts(Libertinus_Serif=self.LATIN, STIX_Two_Math=self.ARROWS)
        self.document("Libertinus Serif")
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "STIX Two Math"})

    def test_the_documents_own_mathfont_is_tried_first_and_the_partner_is_not(self):
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=self.ARROWS, Cambria_Math=self.ARROWS, STIX_Two_Math=self.ARROWS)
        self.document("Libertinus Serif", "mathfont: Cambria Math\n")
        self.assertEqual(pdfmd.math_font_names("Libertinus Serif", [self.doc], [], []), ("Cambria Math",))
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "Cambria Math"})
        self.assertEqual(pdfmd.math_font_names("Libertinus Serif", [self.doc], [], ["mathfont=Other Math"]), ("Other Math",))
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=self.ARROWS, Cambria_Math=[(0x2200, 0x22FF)], STIX_Two_Math=self.ARROWS)
        self.assertEqual(self.chosen("Libertinus Serif"), {0x2190: "STIX Two Math"})          # it lacks the glyph: the ranked list

    def test_only_a_glyph_a_filter_writes_goes_to_the_math_font_first(self):
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=self.ARROWS, STIX_Two_Math=self.ARROWS)
        self.document("Libertinus Serif")
        index = pdfmd.font_index()
        typed = pu.plan_text("a \u2190 b", "Libertinus Serif", index, None, prefer=("Libertinus Math",))
        self.assertEqual([choice.family for choice in typed.choices.values()], ["STIX Two Math"])         # not asked for: as before
        written = pu.plan_text("a \u2190 b", "Libertinus Serif", index, None, prefer=("Libertinus Math",),
                               prefer_codes=frozenset({0x2190}))
        self.assertEqual([choice.family for choice in written.choices.values()], ["Libertinus Math"])
        self.assertEqual(pdfmd.unicode_filter_codes([self.doc], [], pdfmd.unicode_source_text([self.doc], [])), frozenset({0x2190}))
        pdfmd.UNICODE_EXTRA.add(0x2192)
        self.assertEqual(pdfmd.unicode_filter_codes([self.doc], [], "plain"), frozenset({0x2192}))

    def test_the_fonts_a_build_writes_are_the_planned_ones(self):
        self.fonts(Libertinus_Serif=self.LATIN, Libertinus_Math=self.ARROWS, STIX_Two_Math=self.ARROWS)
        self.document("Libertinus Serif")
        notes = []
        with pdfmd.script_fallback([self.doc], [], [], [], "Libertinus Serif", "lualatex", None,
                                   lambda kind, text: notes.append(text)) as (header, filter_file):
            text = header.read_text(encoding="utf-8")
        self.assertIn("font1.ttf", text)                       # Libertinus Math, loaded by file
        self.assertNotIn("font2.ttf", text)                    # not STIX Two Math
        self.assertTrue(any("-> Libertinus Math" in line for line in notes), notes)


class MonaspaceNeonDefault(unittest.TestCase):
    """Monaspace Neon is pdfmd's default code font, with JetBrains Mono as the normal fallback."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)
        pdfmd.reset_font_caches()
        self.addCleanup(pdfmd.reset_font_caches)
        self.addCleanup(pdfmd.UNICODE_CODE_FONTS.clear)

    def _run_default(self, available: set[str]):
        import contextlib
        import io
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        from pdfmd_profile import degraded as degraded_mod
        pdfmd.reset_font_caches()
        stderr = io.StringIO()
        events = []
        orig_emit = fonts_choice.emit

        def capture_emit(level, diag_id, text, **kw):
            events.append((level, diag_id, text))
            return orig_emit(level, diag_id, text, **kw)

        degraded_calls = []
        with contextlib.redirect_stderr(stderr), \
                mock.patch.object(fonts_choice, "font_missing", lambda fam: fam not in available), \
                mock.patch.object(fonts_choice, "emit", capture_emit), \
                mock.patch.object(degraded_mod, "font_substituted", lambda: degraded_calls.append(True)):
            chosen = pdfmd.default_monofont()
        return chosen, events, degraded_calls, stderr.getvalue()

    def test_default_with_neon_installed(self):
        chosen, events, degraded, _ = self._run_default({"Monaspace Neon", "JetBrains Mono", "Menlo"})
        self.assertEqual(chosen, "Monaspace Neon")
        self.assertEqual(events, [])
        self.assertEqual(degraded, [])

    def test_fallback_to_jetbrains_mono_emits_note_and_does_not_degrade(self):
        chosen, events, degraded, text = self._run_default({"JetBrains Mono", "Menlo"})
        self.assertEqual(chosen, "JetBrains Mono")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "note")
        self.assertEqual(events[0][1], "mono-font-fallback")
        self.assertIn("pdfmd --install fonts:neon", text)
        self.assertNotIn("WARN", text)
        self.assertEqual(degraded, [])

    def test_fallback_to_menlo_warns_and_marks_degraded(self):
        chosen, events, degraded, text = self._run_default({"Menlo"})
        self.assertEqual(chosen, "Menlo")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "warning")
        self.assertEqual(events[0][1], "mono-font-missing")
        self.assertIn("WARN", text)
        self.assertEqual(len(degraded), 1)

    def test_latex_options_added_for_default_and_explicit_neon_only(self):
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        doc = self.root / "d.md"
        doc.write_text("`x != y => z`\n", encoding="utf-8")
        with mock.patch.object(pdfmd, "system_font_missing", return_value=False), \
                mock.patch.object(pdfmd, "managed_face", return_value=None), \
                mock.patch.object(fonts_choice, "font_missing", return_value=False):
            pdfmd.reset_font_caches()
            args = pdfmd.monofont_args([doc], [], [], None, True)
            self.assertEqual(args, [
                "-V", "monofont=Monaspace Neon",
                "-V", "monofontoptions=Scale=0.87",
                "-V", "monofontoptions=StylisticSet={1,2,3,6,9}",
            ])
            # Explicit monofont: Monaspace Neon in front matter gets both options
            explicit = self.root / "explicit.md"
            explicit.write_text("---\nmonofont: Monaspace Neon\n---\n`x`\n", encoding="utf-8")
            self.assertEqual(pdfmd.monofont_args([explicit], [], [], None, False), [
                "-V", "monofontoptions=Scale=0.87",
                "-V", "monofontoptions=StylisticSet={1,2,3,6,9}",
            ])
            # Other fonts get nothing extra
            jb = self.root / "jb.md"
            jb.write_text("---\nmonofont: JetBrains Mono\n---\n`x`\n", encoding="utf-8")
            self.assertEqual(pdfmd.monofont_args([jb], [], [], None, False), [])
            self.assertEqual(pdfmd.font_args("monofont", "JetBrains Mono"), ["-V", "monofont=JetBrains Mono"])
            # Switched off by no-auto (including kit no-auto: [monofont] / [font])
            self.assertEqual(pdfmd.monofont_args([doc], [], [], ["monofont"], True), [])
            self.assertEqual(pdfmd.monofont_args([explicit], [], [], ["monofont"], False), [])
            self.assertEqual(pdfmd.monofont_args([explicit], [], [], ["font"], False), [])

    def test_own_monofontoptions_in_front_matter_metadata_kit_or_cli_suppresses_defaults(self):
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        with mock.patch.object(pdfmd, "system_font_missing", return_value=False), \
                mock.patch.object(pdfmd, "managed_face", return_value=None), \
                mock.patch.object(fonts_choice, "font_missing", return_value=False):
            pdfmd.reset_font_caches()
            # Front matter
            fm = self.root / "fm.md"
            fm.write_text("---\nmonofont: Monaspace Neon\nmonofontoptions: Scale=0.9\n---\n`x`\n", encoding="utf-8")
            self.assertEqual(pdfmd.monofont_args([fm], [], [], None, False), [])
            # Front matter monofontoptions with default monofont
            fm_def = self.root / "fm_def.md"
            fm_def.write_text("---\nmonofontoptions: Scale=0.9\n---\n`x`\n", encoding="utf-8")
            self.assertEqual(pdfmd.monofont_args([fm_def], [], [], None, True), ["-V", "monofont=Monaspace Neon"])
            # Metadata file (same mechanism as kit metadata)
            plain = self.root / "plain.md"
            plain.write_text("---\nmonofont: Monaspace Neon\n---\n`x`\n", encoding="utf-8")
            meta = self.root / "meta.yaml"
            meta.write_text("monofontoptions:\n  - Scale=0.92\n", encoding="utf-8")
            self.assertEqual(pdfmd.monofont_args([plain], [meta], [], None, False), [])
            # -V monofontoptions=...
            self.assertEqual(pdfmd.monofont_args([plain], [], ["monofontoptions=Scale=0.85"], None, False), [])

    def test_neon_only_in_managed_folder_combines_path_and_options(self):
        import os
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        fonts_dir = self.root / "data" / "pdfmd" / "fonts" / "monaspace-neon"
        fonts_dir.mkdir(parents=True)
        for style in ("Regular", "Bold", "Italic", "BoldItalic"):
            make_font(fonts_dir / f"MonaspaceNeon-{style}.ttf", "Monaspace Neon", [(0x20, 0x7E)], style=style)
        prev_xdg = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = str(self.root / "data")
        self.addCleanup(lambda: (os.environ.__setitem__("XDG_DATA_HOME", prev_xdg)
                                 if prev_xdg is not None else os.environ.pop("XDG_DATA_HOME", None)))
        pdfmd.reset_font_caches()
        doc = self.root / "m.md"
        doc.write_text("`x != y`\n", encoding="utf-8")
        explicit = self.root / "m_exp.md"
        explicit.write_text("---\nmonofont: Monaspace Neon\n---\n`x`\n", encoding="utf-8")
        own = self.root / "m_own.md"
        own.write_text("---\nmonofont: Monaspace Neon\nmonofontoptions: Scale=0.9\n---\n`x`\n", encoding="utf-8")
        with mock.patch.object(pdfmd, "system_font_missing", lambda fam: fam == "Monaspace Neon"), \
                mock.patch.object(fonts_choice, "font_missing", lambda fam: fam != "Monaspace Neon"):
            pdfmd.reset_font_caches()
            for md, needed in ((doc, True), (explicit, False)):
                args = pdfmd.monofont_args([md], [], [], None, needed)
                self.assertIn("monofont=MonaspaceNeon-Regular.ttf", args)
                self.assertTrue(any(a.startswith("monofontoptions=Path={") for a in args), args)
                self.assertIn("monofontoptions=BoldFont={MonaspaceNeon-Bold.ttf}", args)
                self.assertIn("monofontoptions=ItalicFont={MonaspaceNeon-Italic.ttf}", args)
                self.assertIn("monofontoptions=BoldItalicFont={MonaspaceNeon-BoldItalic.ttf}", args)
                self.assertIn("monofontoptions=Scale=0.87", args)
                self.assertIn("monofontoptions=StylisticSet={1,2,3,6,9}", args)
            # Own monofontoptions keeps Path= and own option, without Neon's Scale/StylisticSet
            own_args = pdfmd.monofont_args([own], [], [], None, False)
            self.assertIn("monofont=MonaspaceNeon-Regular.ttf", own_args)
            self.assertIn("monofontoptions=Scale=0.9", own_args)
            self.assertNotIn("monofontoptions=Scale=0.87", own_args)
            self.assertNotIn("monofontoptions=StylisticSet={1,2,3,6,9}", own_args)

    def test_typst_codefont_order_and_stylistic_set_rule(self):
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        doc = self.root / "t.md"
        doc.write_text("`a != b`\n", encoding="utf-8")
        with mock.patch.object(fonts_choice, "font_missing", return_value=False):
            pdfmd.reset_font_caches()
            # Default code font goes first, before UNICODE_CODE_FONTS
            pdfmd.UNICODE_CODE_FONTS[:] = ["Songti SC", "Noto Sans Mono"]
            args = pdfmd.typst_codefont_args([doc], [], [], None, True)
            self.assertEqual(args, ["-V", "codefont=Monaspace Neon", "-V", "codefont=Songti SC", "-V", "codefont=Noto Sans Mono"])
            # Explicit monofont goes first
            exp = self.root / "t_exp.md"
            exp.write_text("---\nmonofont: Fira Code\n---\n`a`\n", encoding="utf-8")
            self.assertEqual(pdfmd.typst_codefont_args([exp], [], [], None, True),
                             ["-V", "codefont=Fira Code", "-V", "codefont=Songti SC", "-V", "codefont=Noto Sans Mono"])
            # Explicit codefont leaves it alone
            cf = self.root / "t_cf.md"
            cf.write_text("---\ncodefont: JetBrains Mono\n---\n`a`\n", encoding="utf-8")
            self.assertEqual(pdfmd.typst_codefont_args([cf], [], [], None, True), [])
            self.assertEqual(pdfmd.typst_codefont_args([doc], [], ["codefont=Menlo"], None, True), [])
            # Stylistic-set rule only when Neon is active and Typst accepts a list
            cmd_neon = ["pandoc", "-V", "codefont=Monaspace Neon"]
            cmd_jb = ["pandoc", "-V", "codefont=JetBrains Mono"]
            with mock.patch.object(fonts_choice, "typst_accepts_stylistic_set_list", return_value=True):
                self.assertEqual(fonts_choice.typst_codefont_rule(doc, [], None, cmd_neon),
                                 "#show raw: set text(stylistic-set: (1, 2, 3, 6, 9))")
                self.assertEqual(fonts_choice.typst_codefont_rule(doc, [], None, cmd_jb), "")
                self.assertEqual(fonts_choice.typst_codefont_rule(doc, [], ["monofont"], cmd_neon), "")
            with mock.patch.object(fonts_choice, "typst_accepts_stylistic_set_list", return_value=False):
                self.assertEqual(fonts_choice.typst_codefont_rule(doc, [], None, cmd_neon), "")

    def test_install_catalog_has_monaspace_neon_in_core_and_keeps_jetbrains(self):
        from pdfmd_unicode import install
        self.assertIn("monaspace-neon", install.CORE)
        self.assertNotIn("jetbrains-mono", install.CORE)
        self.assertEqual(install.resolve(["neon"]), ["monaspace-neon"])
        self.assertEqual(install.resolve(["mono"]), ["monaspace-neon"])
        self.assertEqual(install.resolve(["jetbrains"]), ["jetbrains-mono"])
        pkg = install.PACKAGES["monaspace-neon"]
        self.assertEqual(pkg["license"], "OFL-1.1")
        self.assertEqual(len(pkg["files"]), 4)
        self.assertEqual(pkg["size"], 354660 + 356984 + 373704 + 380196)
        for item in pkg["files"]:
            self.assertIn("f31794b6e9e65698a062262e2f826f679dcb7070", item["url"])
            self.assertIn("git_sha1", item)
            self.assertNotIn("zip", item)

    def test_box_drawing_in_neon_uses_jetbrains_mono_at_0_899(self):
        from unittest import mock
        from pdfmd_unicode import fonts_choice
        fonts_dir = self.root / "box-fonts"
        fonts_dir.mkdir()
        box_range = [(0x20, 0x7E), (0x2500, 0x257F)]
        make_font(fonts_dir / "main.ttf", "Main Test", [(0x20, 0x7E)])
        make_font(fonts_dir / "neon.ttf", "Monaspace Neon", box_range)
        make_font(fonts_dir / "jb.ttf", "JetBrains Mono", box_range)
        make_font(fonts_dir / "songti.ttf", "Songti SC", [(0x4E00, 0x9FFF)])
        doc = self.root / "box.md"
        doc.write_text("prose\n\n```\n┌──┐\n│hi│\n└──┘\n```\n", encoding="utf-8")
        pdfmd._FONT_INDEX = pu.FontIndex(fonts_dir, use_system=False)
        self.addCleanup(lambda: setattr(pdfmd, "_FONT_INDEX", None))
        with mock.patch.object(fonts_choice, "font_missing", return_value=False):
            pdfmd.reset_font_caches()
            pdfmd._FONT_INDEX = pu.FontIndex(fonts_dir, use_system=False)
            notes = []
            with pdfmd.script_fallback([doc], [], [], [], "Main Test", "lualatex", None,
                                       lambda *a: notes.append(a)) as (header, filter_file):
                self.assertIsNotNone(header)
                self.assertIsNotNone(filter_file)
                tex = header.read_text(encoding="utf-8")
                lua = filter_file.read_text(encoding="utf-8")
            self.assertIn("Scale=0.899", tex)
            self.assertIn("jb.ttf", tex)
            self.assertIn(f"[{0x250C}]=", lua)
            self.assertIn(f"[{0x2502}]=", lua)
            self.assertTrue(any("box-drawing" in msg for _, msg in notes), notes)

            # Own monofontoptions, no-auto monofont, non-Neon monofont, or Typst skips the override
            for vars_in, no_auto_in, engine_in in (
                (["monofontoptions=Scale=0.95"], None, "lualatex"),
                ([], ["monofont"], "lualatex"),
                (["monofont=JetBrains Mono"], None, "lualatex"),
                ([], None, "typst"),
            ):
                with self.subTest(vars=vars_in, no_auto=no_auto_in, engine=engine_in):
                    with pdfmd.script_fallback([doc], [], vars_in, [], "Main Test", engine_in, no_auto_in,
                                               lambda *a: None) as (header, _):
                        self.assertIsNone(header)

            # Coexists with another missing-glyph code fallback (e.g. CJK inside the same code block)
            both = self.root / "both.md"
            both.write_text("prose\n\n```\n┌──┐\n│命│\n└──┘\n```\n", encoding="utf-8")
            with pdfmd.script_fallback([both], [], [], [], "Main Test", "xelatex", None,
                                       lambda *a: None) as (header, filter_file):
                tex = header.read_text(encoding="utf-8")
                lua = filter_file.read_text(encoding="utf-8")
            self.assertIn("Scale=0.899", tex)
            self.assertIn("songti.ttf", tex)
            self.assertIn(f"[{0x250C}]=", lua)
            self.assertIn(f"[{0x547D}]=", lua)

        # Without JetBrains Mono installed, nothing is overridden
        no_jb = self.root / "no-jb"
        no_jb.mkdir()
        make_font(no_jb / "main.ttf", "Main Test", [(0x20, 0x7E)])
        make_font(no_jb / "neon.ttf", "Monaspace Neon", box_range)
        with mock.patch.object(fonts_choice, "font_missing", lambda fam: fam != "Monaspace Neon"):
            pdfmd.reset_font_caches()
            pdfmd._FONT_INDEX = pu.FontIndex(no_jb, use_system=False)
            with pdfmd.script_fallback([doc], [], [], [], "Main Test", "lualatex", None,
                                       lambda *a: None) as (header, _):
                self.assertIsNone(header)


class Integration(unittest.TestCase):
    def test_a_document_with_its_own_script_setup_is_left_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            md = Path(directory) / "doc.md"
            md.write_text("---\nheader-includes: |\n  \\usepackage{ucharclasses}\n---\nقدر\n", encoding="utf-8")
            plain = Path(directory) / "plain.md"
            plain.write_text("قدر\n", encoding="utf-8")
            self.assertTrue(pdfmd.own_script_setup([md], [], [], []))
            self.assertFalse(pdfmd.own_script_setup([plain], [], [], []))
            self.assertTrue(pdfmd.own_script_setup([plain], [], ["CJKmainfont=Songti SC"], []))

    def test_code_is_not_scanned(self):
        text = pdfmd.strip_code_text("a `命` b\n\n```\n運\n```\n\nend\n")
        self.assertNotIn("命", text)
        self.assertNotIn("運", text)
        self.assertIn("end", text)

    def test_no_auto_unicode_is_a_known_kind(self):
        self.assertIn("unicode", pdfmd.NO_AUTO_KINDS)
        self.assertTrue(pdfmd.auto_disabled(["unicode"], "unicode"))


if __name__ == "__main__":
    unittest.main()
